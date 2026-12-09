"""Bind shared legacy e-Gov amendment notices to enacted scope and commencement."""
import argparse
from collections import Counter
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_calendar import date_key
from .amendment_inventory import LEGAL_DATE
from .article_text_history import ARTICLE, LABEL, address, load_publication, paragraph
from .cite import NUM, normalized_law_number, number
from .dated_enactment import date_witness, xml_record
from .dependency_scope import candidate_scope, qualified_opening, reaches, take_quote, text_outside
from .early_commencement import LIST_INTRO, NUMBER, day_window, outer_text
from .enactments import HOUSE_SITE, cohort
from .local_government_definition import note_clauses
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.SharedLegacyCommencementCertificates"
ORDINAL = re.compile(rf"^({NUM})　(.+)$")
SELECTORS = re.compile(
    rf"{LABEL}(?:第{NUM}項)?(?:第{NUM}号)?(?:(?:、|及び|並びに){LABEL}(?:第{NUM}項)?(?:第{NUM}号)?)*"
)
QUALIFIED = re.compile(r"^(.+?)（([^（）]+)）(.+)$")
MAIN_OPERAND = re.compile(rf"第({NUM})条")
HEAD = re.compile(r"（[^（）]+）")
FSA_NOTICE = re.compile(r"https://www\.fsa\.go\.jp/news/\d{2}/syouken/\d{8}-\d+\.html")
DIRECT = re.compile(rf"第({NUM})条　([^　]+)の一部を次のように改正する。")


def pinned_rows(document, spec):
    start = document.at(spec["start"])
    end = document.at(spec["end"]) if spec["end"] is not None else len(document.paragraphs)
    rows = [paragraph(document, pos) for pos in range(start, end)]
    boundary = paragraph(document, end) if end < len(document.paragraphs) else None
    if not rows or sha256(json_bytes(rows)).hexdigest() != spec["sha256"]:
        raise ValueError(f"House source region differs at {spec['start']}")
    if boundary and not (HEAD.fullmatch(boundary["text"]) or DIRECT.fullmatch(boundary["text"]) or
            re.fullmatch(rf"第{NUM}条　次に掲げる法律.+", boundary["text"]) or
            boundary["text"] == "附　則"):
        raise ValueError(f"Unrecognized House source boundary: {spec['end']}")
    return rows, boundary


def selector_mask(literal):
    """Mask complete quotations before parsing outside parentheses."""
    masked = []
    depth = 0
    for char in literal:
        if char == "「":
            depth += 1
        masked.append("□" if depth else char)
        if char == "」":
            depth -= 1
            if depth < 0:
                raise ValueError("Closing a quotation outside the published selector")
    if depth:
        raise ValueError("Unclosed quotation in the published selector")
    return outer_text("".join(masked))


def interval(value):
    return [value["earliest"], value["latest"]] if value else None


def published_rules(rows, promulgated):
    general = NUMBER.sub("", rows[0]["text"], count=1)
    general, separator, proviso = general.partition("ただし、")
    window = interval(day_window(general, promulgated)[0])
    if not separator:
        if len(rows) != 1 or window is None:
            raise ValueError("Unsupported single commencement rule")
        return window, {}, None
    if not LIST_INTRO.fullmatch(proviso):
        if len(rows) != 1 or window is not None:
            raise ValueError("Unsupported inline linked commencement rule")
        return None, {}, (general, proviso)

    phases = {}
    starts = [i for i, row in enumerate(rows[1:], 1) if ORDINAL.match(row["text"])]
    for i, (start, stop) in enumerate(zip(starts, starts[1:] + [len(rows)]), 1):
        literal = "".join(row["text"] for row in rows[start:stop])
        match = ORDINAL.fullmatch(selector_mask(literal))
        if match is None or int(number(match[1])) != i:
            raise ValueError("Nonconsecutive commencement phase")
        at = selector_mask(literal).rfind("　")
        if at <= match.start(2):
            raise ValueError("A phased rule has no commencement term")
        term = literal[at + 1:]
        bound = interval(day_window(f"この法律は、{term}から施行する。", promulgated)[0])
        if bound is None:
            raise ValueError("Unsupported phased commencement term")
        phases[str(i)] = {"selector": literal[match.start(2):at], "term": term,
                          "window": bound, "source": rows[start:stop]}
    if not starts or starts[0] != 1:
        raise ValueError("Unbound phase source")
    return window, phases, None


def article_selectors(text):
    if not SELECTORS.fullmatch(text):
        raise ValueError(f"Cannot bind explicit target article selectors: {text}")
    return [address(match[0]) for match in ARTICLE.finditer(text)]


def select_list(rows, *, previous=None):
    entries = []
    for i, row in enumerate(rows[1:], 1):
        match = ORDINAL.fullmatch(row["text"])
        if match is None or int(number(match[1])) != i:
            raise ValueError("Amending law list is not consecutively numbered")
        if previous is not None:
            if i > len(previous):
                raise ValueError("Trailing unqualified law in paired list")
            title, law_number, selector, _ = previous[i - 1]
            if match[2] != title + selector:
                raise ValueError("Paired list selector differs from its qualified predecessor")
        else:
            qualified = QUALIFIED.fullmatch(match[2])
            if qualified is None:
                raise ValueError("Missing promulgation number in amending list")
            title, raw_law_number, selector = qualified.groups()
            law_number = law_number_key(raw_law_number)
        article_selectors(selector)
        entries.append((title, law_number, selector, row))
    if not entries or previous is not None and len(entries) != len(previous):
        raise ValueError("Incomplete paired law list")
    return entries


def identity(root, number_, spec, offline, *, publication_title=None):
    matches = lookup(root, number_, offline=offline)["matches"]
    if len(matches) != 1 or matches[0]["ndl_id"] != spec["ndl_id"]:
        raise ValueError(f"Amending law is absent or ambiguous in the NDL index: {number_}")
    record, = matches
    document, source = load_publication(root, spec, record["ndl_id"], offline=offline,
        indexed_links=[link["url"] for link in record["links"] if link["site"] == HOUSE_SITE])
    expected_title = publication_title or record["title"]
    if document.title.strip() != expected_title:
        headings = [paragraph(document, i)["text"].removeprefix("◎")
                    for i, (anchor, _) in enumerate(document.paragraphs) if anchor and anchor.startswith("AA")]
        if headings != [expected_title]:
            raise ValueError(f"Expected statutory title missing in House document: {number_}")
    return document, source, record


def publication(root, number_, spec, *, offline):
    document, source, record = identity(root, number_, spec["house"], offline)
    rows, boundary = pinned_rows(document, spec["schedule"])
    general, phases, inline = published_rules(rows, record["promulgated"])
    calendar = {"number": number_, "ndl_id": record["ndl_id"], "index": record["sources"], "house": source,
                "schedule": rows, "schedule_boundary": boundary, "general": general, "phases": phases,
                "inline": inline}
    dates = {}
    for key, witness in spec.get("dates", {}).items():
        observed = date_witness(root, witness["witness"], offline=offline)
        baseline = general if key == "general" else phases[key]["window"]
        if baseline is not None and not baseline[0] <= observed["date"] <= baseline[1]:
            raise ValueError("XML date evidence contradicts the enacted commencement bound")
        dates[key] = {**observed, "corroborating_scope": verify_date_scope(document, calendar, witness, observed, key)}
    for key, notice in spec.get("regulator_dates", {}).items():
        if key in dates:
            raise ValueError("Duplicate authorities for an already dated phase")
        dates[key] = regulator_phase_date(root, number_, record, phases[key], notice, offline=offline)
    linked, parent = {}, {}
    if inline:
        parent = parent_commencement(root, document, inline[0], spec["parent"], offline=offline)
        if parent["date"] != dates["general"]["date"]:
            raise ValueError("Parent commencement and direct amendment revision disagree")
        alias = paragraph(document, spec["link"]["definition"])
        citation = re.search(r"（([^。]+)。以下「([^」]+)」という。）", alias["text"])
        if (citation is None or law_number_key(citation[1]) != spec["link"]["law_number"] or
                f"{citation[2]}附則第一条第三号" not in inline[1] or
                not inline[1].endswith("この法律の施行の日のいずれか遅い日から施行する。")):
            raise ValueError("Could not establish the linked commencement date's statutory identity")
        target, target_source, target_record = identity(root, spec["link"]["law_number"], spec["link"]["house"], offline)
        target_rows, target_boundary = pinned_rows(target, spec["link"]["schedule"])
        _, target_phases, _ = published_rules(target_rows, target_record["promulgated"])
        target_date = date_witness(root, spec["link"]["witness"], offline=offline)
        lo, hi = target_phases["3"]["window"]
        if not lo <= target_date["date"] <= hi:
            raise ValueError("Linked date conflicts with the enacted phase-three bound")
        linked_calendar = {"number": spec["link"]["law_number"], "phases": target_phases, "inline": None}
        target_scope = verify_date_scope(target, linked_calendar, spec["link"], target_date, "3")
        linked = {"alias_definition": alias, "law_number": spec["link"]["law_number"],
                  "house": target_source, "schedule": target_rows, "schedule_boundary": target_boundary,
                  "phase": target_phases["3"], "date_evidence": {**target_date, "corroborating_scope": target_scope}}
    return {**calendar, "date_evidence": dates, "parent": parent, "linked": linked}, document


def regulator_phase_date(root, number_, record, phase, spec, *, offline):
    """Read a regulator notice that gives the date and restates the statutory deadline."""
    url = spec["url"]
    if not FSA_NOTICE.fullmatch(url):
        raise ValueError("Unexpected financial regulator notice URL")
    path = root / "fsa" / (sha256(url.encode()).hexdigest() + ".html")
    statement = re.compile(
        rf"{re.escape(record['title'])}（([^（）]+)）の一部の施行日は、"
        rf"「公布の日（({LEGAL_DATE})）([^「」]+)」とされており、具体的には、"
        rf"({LEGAL_DATE})（[月火水木金土日]）です。[^<>]*"
    )

    def inspect(candidate):
        raw = candidate.read_bytes()
        if sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("Financial Services Agency notice hash differs")
        paragraphs = [unescape(text) for text in re.findall(r"<p[^>]*>([^<>]*)</p>", raw.decode("utf-8"))]
        matches = [(text, match) for text in paragraphs if (match := statement.fullmatch(text))]
        (text, matched), = matches
        date = announcement_date(matched[4])
        bound, end = phase["window"]
        if (law_number_key(matched[1]) != number_ or announcement_date(matched[2]) != record["promulgated"]
                or normalized_law_number("公布の日" + matched[3]) != normalized_law_number(phase["term"])
                or not date or not bound <= date <= end):
            raise ValueError("Regulator notice differs from the enacted commencement selector")
        return {"kind": "FSA-announced-phase-date", "date": date, "url": url, "sha256": spec["sha256"],
                "archive": str(path.relative_to(root)), "source_paragraph": text, "statutory_bound": phase["window"]}

    if not path.exists():
        if offline:
            raise ValueError("Missing pinned Financial Services Agency notice")
        fetch(url, path, inspect)
    return inspect(path)


def parent_commencement(root, document, opening, spec, *, offline):
    """Check an expressly dated commencement reference in an independent e-Gov enactment."""
    definition = paragraph(document, spec["numbered_reference"])
    references = re.findall(r"([^、（）]+)（([^（）]+法律第[^（）]+号)）", definition["text"])
    if (spec["title"] + "（" not in definition["text"] or
            not any(title.endswith(spec["title"]) and law_number_key(number_) == spec["law_number"]
                    for title, number_ in references) or
            opening != f"この法律は、{spec['title']}の施行の日から施行する。"):
        raise ValueError("Parent commencement law is not identified in the House text")
    raw, source = xml_record(root, spec["xml"], offline=offline)
    pattern = re.compile(rf"{re.escape(spec['title'])}（([^（）]+)）の施行の日（([^（）]+)）")
    candidates = []
    for sentence in ET.fromstring(raw).findall(".//SupplProvision//Sentence"):
        text = "".join(sentence.itertext())
        for match in pattern.finditer(text):
            day = announcement_date(match[2])
            if law_number_key(match[1]) == spec["law_number"] and day:
                candidates.append({"date": day, "sentence": text, "numbered_reference": definition,
                                   "law_number": spec["law_number"], "xml": source})
    observed, = candidates
    return observed


def verify_date_scope(document, calendar, spec, observed, phase):
    """Link a date-bearing e-Gov revision to the House clause modifying that law."""
    witness = spec["corroborating_scope"]
    area, index = witness["clause"]
    clause = (area, "条", index)
    prior = None
    if "prior" in witness:
        prior_rows, _ = pinned_rows(document, witness["prior"])
        prior = select_list(prior_rows)
    review, _ = opened_block(document, witness["block"], clause, witness["title"],
                             law_number_key(observed["law_number"]), prior)
    applicable = branches(calendar, clause, witness["title"])
    if list(applicable) != [phase] or review["scope"] is None:
        raise ValueError("Date-bearing amendment does not have the required commencement branch")
    return {**review, "clause": clause, "phase": phase}


def phase_windows(calendar, slot):
    if slot == "linked":
        fixed = calendar["parent"]["date"]
        return [max(fixed, calendar["linked"]["date_evidence"]["date"])] * 2
    if slot in calendar["date_evidence"]:
        return [calendar["date_evidence"][slot]["date"]] * 2
    if slot == "general":
        return calendar["general"]
    return calendar["phases"][slot]["window"]


def branches(calendar, clause, title):
    area, _, index = clause
    if calendar["inline"]:
        # Restrictions in the enacted proviso are article-scoped within named amending clauses.
        exceptions = calendar["inline"][1].split("改正規定は、", 1)[0].split("改正規定並びに")
        for part in exceptions:
            match = re.fullmatch(rf"第({NUM})条中{re.escape(title)}(.+)", part)
            if match and area == "main" and index == int(number(match[1])):
                selected = article_selectors(match[2].removesuffix("の"))
                return {"general": None, "linked": selected}
        return {"general": None}
    for ordinal, phase in calendar["phases"].items():
        literal = phase["selector"]
        outside = selector_mask(literal)
        if ordinal == "3" and calendar["number"] == "平成25年法律第45号" and area == "supplement":
            if not outside.endswith("並びに附則第七条から第十三条まで、第十五条、第十六条及び第二十六条の規定"):
                raise ValueError("Unexpected third-phase supplemental selector in linked commencement")
            if index in {*range(7, 14), 15, 16, 26}:
                return {ordinal: None}
        if ordinal == "3" and calendar["number"] == "平成24年法律第86号":
            if outside != "第三条並びに附則第七条、第九条から第十一条まで及び第十六条の規定":
                raise ValueError("Unexpected third-phase supplement selector")
            if area == "supplement" and index in {7, 9, 10, 11, 16}:
                return {ordinal: None}
        if ordinal == "2" and calendar["number"] == "平成26年法律第44号" and area == "main":
            matches = [m for m in MAIN_OPERAND.finditer(outside.split("の規定並びに附則", 1)[0])
                       if int(number(m[1])) == index]
            if len(matches) > 1:
                raise ValueError("Ambiguous primary article selector in financial-instruments phase")
            if matches:
                after = matches[0].end()
                if not literal.startswith("（", after):
                    return {ordinal: None}
                close = after + (len(outside[after:]) - len(outside[after:].lstrip("□")))
                exclusion = literal[after + 1:close - 1]
                if not exclusion.startswith(title) or not exclusion.endswith("の改正規定を除く。"):
                    raise ValueError("Unsupported partial financial-instruments phase selector")
                remainder = exclusion[len(title):-len("の改正規定を除く。")]
                # Capture supplementary selectors as well, keeping the article test separate.
                if remainder.endswith("及び附則第二十条"):
                    remainder = remainder.removesuffix("及び附則第二十条")
                selected = article_selectors(remainder)
                return {ordinal: None, "general": selected}
    return {"general": None}


def day_status(day, window):
    if not window or window[1] < window[0]:
        return "unresolved"
    if day < window[0]:
        return "pending"
    return "commenced" if window[1] <= day else "unresolved"


def opened_block(document, spec, clause, title, law_number, prior):
    rows, boundary = pinned_rows(document, spec)
    opening = rows[0]
    match = DIRECT.fullmatch(opening["text"])
    prefix = "DA" if clause[0] == "supplement" else "CA"
    if not opening["anchor"].startswith(prefix) or clause[1] != "条":
        raise ValueError("Amending clause area or unit differs")
    result = {"opening": opening, "boundary": boundary, "sha256": spec["sha256"]}
    if spec["kind"] == "paired-list" or spec["kind"] == "numbered-list":
        lead = re.fullmatch(rf"第({NUM})条　次に掲げる法律の規定中.+。", opening["text"])
        if lead is None or int(number(lead[1])) != clause[2]:
            raise ValueError("Amending list clause differs")
        selected = select_list(rows, previous=prior)
        matches = [(selector, row) for name, identifier, selector, row in selected
                   if (name, identifier) == (title, law_number)]
        (selector, row), = matches
        scope, operands = candidate_scope([{**row, "text": selector}])
        return {**result, "scope": scope, "operands": operands, "selected_row": row}, selected
    if match is None or int(number(match[1])) != clause[2]:
        raise ValueError("Amending clause number differs")
    if spec["kind"] == "indirect":
        qualified_opening(opening, spec["intermediary"]["title"], spec["intermediary"]["law_number"])
        return {**result, "scope": None, "reason": "amendment-of-intermediary-act",
                "intermediary": spec["intermediary"]}, None
    if spec["kind"] == "title-and-heading":
        if match[2] != title or paragraph(document, opening["paragraph"] - 2)["text"] != f"（{title}の一部改正）":
            raise ValueError("Unqualified opener does not have the corroborating statutory heading")
    elif qualified_opening(opening, title, law_number) != clause[2]:
        raise ValueError("Amending clause number differs")
    return {**result, **direct_scope(rows[1:], spec)}, None


def separate_leading_toc(rows):
    """Exclude a complete sequence of quoted edits at the table-of-contents address."""
    if not rows or not rows[0]["text"].startswith("目次中"):
        return [], rows
    for i, row in enumerate(rows):
        if not row["text"].endswith(("改める。", "加える。", "削る。")):
            continue
        command = "".join(p["text"] for p in rows[:i + 1]).removeprefix("目次中")
        try:
            if complete_toc_edits(command):
                return rows[:i + 1], rows[i + 1:]
        except ValueError:
            continue
    raise ValueError("Unresolved table-of-contents operation")


def complete_toc_edits(command):
    masked = []
    while command:
        if command.startswith("「"):
            _, command = take_quote(command)
            masked.append("Q")
        else:
            char, command = command[0], command[1:]
            masked.append(char if char != "Q" else "\\")
    substitute = r"QをQに(?:、QをQに)*改め(?:る。|、)"
    insert = r"Qの(?:上|下)にQを加え(?:る。|、)"
    remove = r"Qを削(?:る。|り、)"
    return re.fullmatch(rf"(?:{substitute}|{insert}|{remove})+", "".join(masked)) is not None


def direct_scope(rows, spec):
    reviewed = spec.get("reviewed", {})
    by_anchor = {p["anchor"]: p for p in rows if p["anchor"]}
    additions, ignored = [], []
    for anchor, review in reviewed.items():
        line = by_anchor[anchor]
        if sha256(line["text"].encode()).hexdigest() != review["sha256"]:
            raise ValueError(f"Reviewed exceptional scope line differs at {anchor}")
        ignored.append({**line, **review})
        additions.extend(review.get("main_articles", []))
    remaining = [p for p in rows if p["anchor"] not in reviewed]
    try:
        toc, remaining = separate_leading_toc(remaining)
        for p in remaining:
            outside = text_outside(p["text"])
            if re.match(rf"^(?:第{NUM}(?:[編章節款目]|条の{NUM}[編章節款目])|本則に|附則に)", outside):
                raise ValueError(f"Unbounded division or append operation at {p['anchor']}")
        scope, operands = candidate_scope(remaining)
    except ValueError as exc:
        return {"scope": None, "reason": str(exc), "reviewed_exceptions": ignored}
    scope["main"]["articles"] = sorted({*scope["main"]["articles"], *map(tuple, additions)})
    return {"scope": scope, "operands": operands, "reviewed_exceptions": ignored, "table_of_contents": toc}


def event_clauses(authority, calendar):
    events = [event for event in authority["events"] if event["related_ndl_id"] == calendar["ndl_id"]]
    event, = events
    clauses = note_clauses(event["note"])
    if not clauses or len(set(clauses)) != len(clauses):
        raise ValueError("Unresolved NDL amending clause identification")
    return event, clauses


def evaluate(root, ndl, comparisons, recipe, *, offline):
    catalogue = {(law, ref["asof"], tuple(ref["address"])): authority for law, authority, ref in cohort(ndl)}
    publications = {law: publication(root, law, spec, offline=offline)
                    for law, spec in recipe["amendments"].items()}
    rows, used = [], set()
    for row in comparisons["comparisons"]:
        if row["status"] != "bracketing-displays-agree":
            continue
        law, citation = row["law"], row["citation"]
        day = citation["asof"]
        authority = catalogue[law, day, tuple(citation["address"])]
        if row["title"] != authority["title"]:
            raise ValueError("Legacy archive title differs from the NDL identification")
        target = tuple(map(int, citation["address"][0].split("_")))
        captures = [c for c in row["observations"] if c["source"]["timestamp"] in row["selected"].values()]
        notices = {}
        for capture in captures:
            for notice in capture["projection"]["printed_uncommenced"]:
                if notice["law_number"] in publications:
                    notices.setdefault(notice["law_number"], []).append(
                        {"source": capture["source"], "day": capture["day_jst"], "notice": notice})
        for law_number, appearances in sorted(notices.items()):
            calendar, document = publications[law_number]
            event, clauses = event_clauses(authority, calendar)
            reviews, prior = [], None
            for clause in clauses:
                key = "/".join((law, clause[0], str(clause[2])))
                used.add((law_number, key))
                spec = recipe["amendments"][law_number]["blocks"][key]
                reviewed, prior = opened_block(document, spec, clause, authority["title"],
                                                law_number_key(authority["announcement"]), prior)
                scope = reviewed["scope"]
                if scope is None:
                    relation = "unresolved"
                else:
                    relation = "possible-overlap" if reaches(scope, "main", target) else "outside-projected-scope"
                windows = branches(calendar, clause, authority["title"])
                statuses = [{"phase": slot, "selector_articles": selected,
                             "article_in_selector": None if selected is None else target in selected,
                             "window": phase_windows(calendar, slot),
                             "citation_day_status": day_status(day, phase_windows(calendar, slot)),
                             "capture_day_status": [day_status(c["day"], phase_windows(calendar, slot))
                                                    for c in appearances]}
                            for slot, selected in windows.items()]
                reviews.append({**reviewed, "clause": clause, "scope_status": relation, "phases": statuses})
            late = [c["source"]["timestamp"] for i, c in enumerate(appearances)
                    if all(p["capture_day_status"][i] == "commenced" for r in reviews for p in r["phases"])]
            rows.append({"law": law, "citation": citation, "amendment": law_number, "notices": appearances,
                         "printed_after_reviewed_clauses_commenced": late,
                         "ndl_event": event, "reviews": reviews, "citation_date_text": "unverified",
                         "legal_applicability": "unverified"})
    expected = {(law, key) for law, spec in recipe["amendments"].items() for key in spec["blocks"]}
    if used != expected:
        raise ValueError("A reviewed amending scope has no corresponding archive notice")
    reviews = [r for row in rows for r in row["reviews"]]
    return {"publications": {law: calendar for law, (calendar, _) in publications.items()}, "comparisons": rows,
            "counts": {"citation_amendment_edges": len(rows),
                       "citations": len({(r["law"], r["citation"]["asof"], tuple(r["citation"]["address"])) for r in rows}),
                       "amending_clause_checks": len(reviews),
                       "printed_after_reviewed_clauses_commenced": sum(
                           len(r["printed_after_reviewed_clauses_commenced"]) for r in rows),
                       "scope_status": dict(Counter(r["scope_status"] for r in reviews)),
                       "citation_phase_status": dict(Counter(p["citation_day_status"] for r in reviews for p in r["phases"]))},
            "limitations": ["projected-article-scope-includes-incidental-article-addresses",
                            "branch-dates-do-not-establish-application-to-historical-facts",
                            "only-listed-amendments-reviewed-no-historical-body-recovery"]}


def generate(report):
    bindings, declarations = {}, []
    nats = lambda nums: lean_list(nums, str)
    for row in report["comparisons"]:
        target = list(map(int, row["citation"]["address"][0].split("_")))
        calendar = report["publications"][row["amendment"]]
        for review in row["reviews"]:
            statements = []
            if review["scope"] is not None:
                scope = review["scope"]["main"]
                articles = lean_list(scope["articles"], nats)
                ranges = lean_list(scope["ranges"], lambda pair: f"({nats(pair[0])}, {nats(pair[1])})")
                clear = str(review["scope_status"] == "outside-projected-scope").lower()
                statements.append(f"ArticleTextHistory.Scope.clear ⟨{articles}, {ranges}⟩ {nats(target)} = {clear}")
            for phase in review["phases"]:
                window = phase["window"]
                span = f"(some ⟨{date_key(window[0])}, {date_key(window[1])}⟩)" if window else "none"
                if phase["selector_articles"] is not None:
                    candidates = lean_list(phase["selector_articles"], nats)
                    present = str(phase["article_in_selector"]).lower()
                    statements.append(f"List.contains {candidates} {nats(target)} = {present}")
                if phase["phase"] == "linked":
                    fixed = date_key(calendar["parent"]["date"])
                    other = date_key(calendar["linked"]["date_evidence"]["date"])
                    statements.append(f"(CommencementSchedule.Interval.laterOf {fixed} ⟨{other}, {other}⟩).first "
                                      f"= {date_key(window[0])}")
                days = [row["citation"]["asof"], *(c["day"] for c in row["notices"])]
                statuses = [phase["citation_day_status"], *phase["capture_day_status"]]
                statements.extend(f"CommencementSchedule.status {date_key(d)} {span} = .{status}"
                                  for d, status in zip(days, statuses, strict=True))
            binding = {"law": row["law"], "citation": row["citation"], "amendment": row["amendment"],
                       "ndl_id": calendar["ndl_id"], "house": calendar["house"], "clause": review["clause"],
                       "review_sha256": sha256(json_bytes(review)).hexdigest(),
                       "schedule_sha256": sha256(json_bytes(calendar)).hexdigest(), "notices": row["notices"]}
            name = sha256(json_bytes(binding)).hexdigest()
            if name in bindings:
                raise ValueError("Duplicate shared commencement proof")
            bindings[name] = binding
            conjunction = " ∧\n  ".join(statements)
            proof = "⟨" + ", ".join("rfl" for _ in statements) + "⟩" if len(statements) > 1 else "rfl"
            declarations.append(f"theorem cert_{name} :\n  {conjunction} := {proof}\n#print axioms cert_{name}")
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\n"
              f"namespace {NAMESPACE}\n")
    return (header + "\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = {k: getattr(args, k).read_bytes() for k in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(s) for s in paths.values()), offline=args.offline)
    report["inputs"] = {k: sha256(s).hexdigest() for k, s in paths.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in
                               ("lean-toolchain", "JPVerify/ArticleTextHistory.lean",
                                "JPVerify/CommencementSchedule.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("Shared legacy commencement evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
