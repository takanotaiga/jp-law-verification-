"""Bind clause-specific commencement dates to archived enactments and witness XML."""
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_inventory import LEGAL_DATE, PrepublicationCommencement, add_months, general_date
from .article_text_history import paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .index import text_of
from .local_government_history import LAW, PREFIX
from .local_government_transition import book, direct_amendment, direct_region
from .ndl_history import announcement_date, law_number_key
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LocalGovernmentCommencementCertificates"
NUMBERED = re.compile(rf"({NUM})　")
ORDINANCE = r"(?:政令|省令)"
SUPPL_DATE_PATH = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[\d+\](?:/Article\[1\])?/Paragraph\[1\]"
                            r"/ParagraphSentence\[1\]/Sentence\[1\]")
EXCEPTION_DATE_PATH = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[\d+\]/Article\[1\]/Paragraph\[1\]"
                                r"/Item\[\d+\]/ItemSentence\[1\]/Column\[2\]/Sentence\[1\]")
DEFERRED_DESIGNATED_CITY = "0000132740"
IMMIGRATION = "0000118035"
REFERENDUM = "0000110146"
ELAPSED = re.compile(rf"この法律は、公布の日から起算して({NUM})(年|月|箇月|日)を経過した日から施行する。")
DEADLINE_BY_DATE = re.compile(rf"この法律は、({LEGAL_DATE})までの間において政令で定める日から施行する。")
INTRODUCED_ALIAS = re.compile(rf"({LEGAL_DATE})（以下「施行日」という。）から施行する。$")
NEXT_MONTH = "この法律は、公布の日の属する月の翌月の初日（公布の日が月の初日であるときは、その日）から施行する。"
KERNEL_SOURCES = ("lean-toolchain", "JPVerify/CommencementSchedule.lean", "JPVerify/ArticleTextHistory.lean")


def reviewed_opening(document, recipe):
    start, end = (document.at(anchor) for anchor in recipe["commencement"])
    lines = [paragraph(document, index) for index in range(start, end)]
    if (start < 2 or document.paragraphs[start - 2][1] != "附　則"
            or document.paragraphs[start - 1][1] != "（施行期日）" or not lines
            or not lines[0]["text"].startswith("第一条　")
            or sha256(json_bytes(lines)).hexdigest() != recipe["commencement_sha256"]):
        raise ValueError("The entire reviewed commencement clause must match the official enactment")
    general, _, caveat = lines[0]["text"].removeprefix("第一条　").partition("ただし、")
    exceptions = {}
    for ordinal, row in enumerate(lines[1:], 1):
        match = NUMBERED.match(row["text"])
        if match is None or int(number(match[1])) != ordinal:
            raise ValueError("Commencement exceptions are incomplete or not consecutive")
        selector, separator, rule = row["text"][match.end():].partition("　")
        if not separator or not rule:
            raise ValueError("Cannot separate the affected scope and date in a numbered exception")
        exceptions[ordinal] = {**row, "selector_text": selector, "date_text": rule}
    if not caveat or (bool(exceptions) != ("次の各号" in caveat)):
        raise ValueError("An unexpected commencement proviso requires review")
    return lines[0], general, caveat, exceptions


def checked_window(text, published):
    window, _ = census_general([text], published)
    if window is None:
        raise ValueError("Unsupported commencement date expression")
    return window


def exception_window(exception, published):
    date_text = exception["date_text"]
    if date_text == "公布の日":
        return checked_window("この法律は、公布の日から施行する。", published)
    return checked_window(f"この法律は、{date_text.removesuffix('。')}から施行する。", published)


def clause_projection(document, entry, recipe, transition):
    identifier = entry["ndl_id"]
    event = entry["record"]["ndl_event"]
    if identifier == DEFERRED_DESIGNATED_CITY:
        (start, end), = recipe["reviewed_spans"]
        ref = transition["selected_deferred_amendment"]
        clause, opening, _, first, last = direct_region(document, start, end, None)
        lines = [paragraph(document, index) for index in range(first + 1, last)]
        if (clause != [True, 4] or ref["publication"] != entry["house"]
                or ref["opening"] != opening or lines != [ref["directive"], ref["inserted"]]):
            raise ValueError("Previously reviewed Article 252-19 insertion cannot be rebound to the source")
        return {clause[1]: {"clause": clause, "opening": opening, "operations": [{"kind": "main-item-insertion",
                     "articles": [[252, 19]], "ranges": [], "directive": lines[0], "inserted": lines[1]}]}}
    projected = direct_amendment(document, recipe["reviewed_spans"], event)
    blocks = {block["clause"][1]: block for block in projected["blocks"]}
    if any(not block["clause"][0] for block in blocks.values()) or len(blocks) != len(projected["blocks"]):
        raise ValueError("This commencement audit requires unique reviewed supplementary clauses")
    return blocks


def match_witness(root, witness, title, phases, *, offline):
    raw, meta = xml_record(root, witness["xml"], offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence", "Column"})
    alias_path = witness["alias_path"]
    alias = sentences[alias_path]
    mode = witness["alias_kind"]
    if mode == "named":
        marker = (rf"{re.escape(title)}"
                  r"(?:（(?:以下|次項において)「改正法」という。）)?の施行の日")
    elif mode == "law-alias":
        marker = "法の施行の日"
    elif mode == "amendment-alias":
        marker = "改正法施行日"
    else:
        raise ValueError("Unknown date witness binding mode")
    if mode != "named":
        label = "法" if mode == "law-alias" else "改正法"
        if (not alias_path.startswith(PREFIX + "/") or f"{title}（以下「{label}」という。）" not in alias
                or any(nodes[alias_path][2:])):
            raise ValueError("The witness's alias does not identify the reviewed amending law")
    evidence = {}
    for selector, path in witness["bindings"].items():
        rule = int(selector)
        sentence = sentences[path]
        if rule not in phases or any(nodes[path][2:]):
            raise ValueError("Witness references an unreviewed or inactive date scope")
        if rule == 0:
            if not SUPPL_DATE_PATH.fullmatch(path) or mode == "named" and alias_path != path:
                raise ValueError("General commencement must use the first sentence of the supplementary clause")
            match = re.fullmatch(rf"この{ORDINANCE}は、{marker}（({LEGAL_DATE})）から施行する。", sentence)
            applied_to = None
        else:
            if mode != "amendment-alias" or not EXCEPTION_DATE_PATH.fullmatch(path):
                raise ValueError("The numbered date witness must identify an exception in a date column")
            match = re.fullmatch(rf"改正法附則第一条第({NUM})号に掲げる規定の施行の日（({LEGAL_DATE})）", sentence)
            if match and int(number(match[1])) != rule:
                raise ValueError("Witness and reviewed commencement exception numbers differ")
            sibling = path.replace("/Column[2]/", "/Column[1]/")
            applied_to = {"path": sibling, "text": sentences[sibling]}
        day = announcement_date(match[match.lastindex]) if match else None
        if day is None:
            raise ValueError(f"Unreviewed witness date syntax or law identity at {path}")
        current = phases[rule]
        if not current["earliest"] <= day <= current["latest"]:
            raise ValueError("Witness date is outside the interval enacted for the selected scope")
        evidence[rule] = {"xml": meta, "path": path, "text": sentence, "alias_path": alias_path, "alias": alias,
                          "date": day, "witness_scope_column": applied_to}
    return evidence


def refinement(window, witnesses):
    values = {item["date"] for item in witnesses}
    if len(values) > 1:
        raise ValueError("Authoritative commencement witnesses disagree within the statutory window")
    if not values:
        return window
    day, = values
    return {"kind": "attested-date", "earliest": day, "latest": day}


def calendar_report(root, row, recipe, transitions, *, offline):
    document, publication = book(root, row, offline=offline)
    date_line, date_text, caveat, exceptions = reviewed_opening(document, recipe)
    anchors = sorted(recipe["exceptions_reaching_reviewed_clauses"].items(), key=lambda pair: int(pair[0]))
    published = row["record"]["earliest_label"]
    phases = {0: checked_window(date_text, published)}
    targets, selected = {}, {}
    edits = clause_projection(document, row, recipe, transitions)
    for key, projection in anchors:
        idx = int(key)
        clause = exceptions[idx]
        if (clause["anchor"] != projection["anchor"] or clause["selector_text"].count(projection["selector"]) != 1
                or not projection["clauses"]):
            raise ValueError("The reviewed clause-level exception selector differs from the promulgated text")
        selected[idx] = projection
        phases[idx] = exception_window(clause, published)
        for affected in projection["clauses"]:
            if affected not in edits or affected in targets:
                raise ValueError("Exception scope has an unreviewed or duplicate supplementary clause")
            targets[affected] = idx
    incoming = defaultdict(list)
    title = row["house"]["page_title"]
    for witness in recipe["date_witnesses"]:
        for selector, evidence in match_witness(root, witness, title, phases, offline=offline).items():
            incoming[selector].append(evidence)
    schedules = []
    for selector, window in phases.items():
        schedules.append({"index": selector, "window": window, "witnesses": incoming[selector],
                          "selected": refinement(window, incoming[selector]),
                          "covered_supplementary": [c for c in edits if targets.get(c, 0) == selector]})
    clauses = [{"number": n, "rule": targets.get(n, 0), **edit} for n, edit in edits.items()]
    return {"id": row["ndl_id"], "statute": row["record"]["law_number"], "promulgated": published,
            "publication": publication, "general_clause": date_line, "exception_text": caveat,
            "numbered_exceptions": [exceptions[i] for i in sorted(exceptions)], "reviewed_selectors": selected,
            "schedules": schedules, "amending_clauses": clauses,
            "scope": "commencement of the listed amendment instructions; application in individual cases unverified"}


def annex_row(raw, name):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    rows = [(path.rsplit("/TableColumn[", 1)[0], path) for path, text in sentences.items()
            if path.startswith("/Law[1]/LawBody[1]/AppdxTable[1]/") and text == name
            and path.endswith("/TableColumn[1]/Sentence[1]")]
    row, label = rows[0] if len(rows) == 1 else (None, None)
    if not row:
        raise ValueError("Expected one authoritative Annex I row")
    right = row + "/TableColumn[2]/Sentence[1]"
    if any(nodes[key][2:] != (0, 0, 0) for key in (label, right)):
        raise ValueError("The official annex row is missing, inactive or quoted")
    table, = ET.fromstring(raw).findall(".//Law/LawBody/AppdxTable[1]/TableStruct/Table")
    matching, = [cols for element in table.findall("TableRow") if (cols := element.findall("TableColumn"))
                 and text_of(cols[0], "Sentence") == name]
    if (len(matching) != 2 or any(len(col.findall("Sentence")) != 1 for col in matching)
            or text_of(matching[1], "Sentence") != sentences[right]):
        raise ValueError("The independent legal XML traversals disagree on the selected Annex I row")
    return {"label_path": label, "text_path": right, "text": sentences[right]}


def immigration_replay(root, history, case, *, offline):
    first, second = case["amending_clauses"]
    insertion, = first["operations"]
    initial, qualifier = insertion["payload"]
    replacement, = [op for op in second["operations"] if op["anchor"] == "DA00566"]
    label, old = initial["text"], qualifier["text"]
    change, = re.finditer(r"の項中「([^」]+)」を「([^」]+)」に改める。", replacement["text"])
    if (first["number"] != 42 or second["number"] != 43 or qualifier["cell"] != [initial["cell"][0], initial["cell"][1], 2]
            or initial["cell"][2] != 1 or not replacement["text"].endswith(f"{label}{change[0]}")
            or old.count(change[1]) != 1):
        raise ValueError("Second phase does not edit the row inserted in the first phase")
    before, after = old.split(change[1])
    final = before + change[2] + after
    confirmations = []
    for edition in history["editions"]:
        raw, xml = xml_record(root, edition["xml"], offline=offline)
        row = annex_row(raw, label)
        if row["text"] != final:
            raise ValueError("The two enacted edits do not agree with the e-Gov comparator")
        confirmations.append({"xml": xml, **row})
    calendar = {row["index"]: row["selected"] for row in case["schedules"]}
    first_day, second_day = (calendar[clause["rule"]]["earliest"] for clause in (first, second))
    if first["rule"] != 4 or second["rule"] != 0 or not first_day < second_day:
        raise ValueError("The insertion and subsequent replacement must have ordered dates")
    return {"label": label, "initial_inserted": old, "directive": insertion, "replacement_directive": replacement,
            "edit": {"left": before, "old": change[1], "new": change[2], "right": after}, "result": final,
            "inserted_on": first_day, "replaced_on": second_day,
            "confirmed_comparisons": confirmations, "assumption": "this row is initially absent in the isolated replay"}


def referendum_record(root, history, case, *, offline):
    clause, = case["amending_clauses"]
    operation, = clause["operations"]
    title, payload = operation["payload"]
    printed = re.fullmatch(r"(日本国憲法の改正手続に関する法律)（(平成十九年法律第)▼+号）", title["text"])
    if not printed or title["cell"][:2] != payload["cell"][:2] or [title["cell"][2], payload["cell"][2]] != [1, 2]:
        raise ValueError("The reviewed legacy two-cell referendum entry differs")
    projections = []
    for edition in history["editions"]:
        raw, source = xml_record(root, edition["xml"], offline=offline)
        _, _, sentences = independent(raw)
        label, = [text for path, text in sentences.items()
                  if path.startswith("/Law[1]/LawBody[1]/AppdxTable[1]/")
                  and path.endswith("/TableColumn[1]/Sentence[1]") and text.startswith(f"{printed[1]}（{printed[2]}")]
        if law_number_key(label[len(printed[1]):]) != case["statute"]:
            raise ValueError("The e-Gov referendum entry is assigned to a different amending law")
        projected = annex_row(raw, label)
        if projected["text"] != payload["text"]:
            raise ValueError("The referendum entry differs beyond its promulgation-number placeholder")
        projections.append({"xml": source, "label": label, **projected})
    return {"publication": case["publication"], "directive": operation["anchor"], "printed_title": title,
            "printed_payload": payload, "official_law_number": case["statute"], "comparisons": projections,
            "legal_defect": "unverified"}


def census_general(statements, published):
    """Read the separately delimited general sentence without applying later conditions."""
    if not statements:
        return None, None
    head = statements[0].partition("ただし、")[0]
    match = re.fullmatch(r"(この法律は、.+?から)(?:、?これを)?施行し、(.+適用する。)", head)
    application = None
    if match:
        head, application = match[1] + "施行する。", match[2]
    head = re.sub(r"から、?これを施行する。$", "から施行する。", head)
    head = INTRODUCED_ALIAS.sub(r"\g<1>から施行する。", head)
    if head.startswith("この法律の施行期日は、") or head.startswith("この法律は、"):
        head = re.sub(r"(?:この法律)?公布の日から起算して", "公布の日から起算して", head)
        head = re.sub(r"範囲内で、?政令で定める", "範囲内において政令で定める", head)
    parsed = general_date(head, published)
    if parsed:
        return parsed, application
    initial = date.fromisoformat(published)
    elapsed = ELAPSED.fullmatch(head)
    cap = DEADLINE_BY_DATE.fullmatch(head)
    if elapsed:
        count = int(number(elapsed[1]))
        amount = {"年": 12, "月": 1, "箇月": 1}.get(elapsed[2])
        day = initial + timedelta(days=count) if amount is None else add_months(initial, amount * count)
        if amount is not None and day.day != initial.day:
            # A missing calendar anniversary needs a separately attested date.
            return None, application
        kind = "fixed-elapsed-calendar-time"
    elif cap:
        boundary = announcement_date(cap[1])
        if boundary is None or boundary < published:
            raise ValueError("Commencement deadline precedes promulgation")
        return {"kind": "statutory-calendar-deadline", "earliest": published, "latest": boundary}, application
    elif head == NEXT_MONTH:
        day = initial if initial.day == 1 else add_months(initial.replace(day=1), 1)
        kind = "fixed-month-boundary"
    else:
        return None, application
    endpoint = day.isoformat()
    return {"kind": kind, "earliest": endpoint, "latest": endpoint}, application


def inventory_calendar(history):
    references = sorted({ref["asof"] for ref in history["citations"]})
    levels = {day: Counter() for day in references}
    rows = []
    for event in history["amendments"]:
        record = event["record"]
        day = record["earliest_label"]
        grouping = defaultdict(list)
        for edition, supplement in event["supplements"].items():
            grouping[tuple(sent["text"] for sent in supplement["opening_sentences"])].append(edition)
        observation, parsed, application = None, None, None
        if not grouping or not any(grouping):
            state = "no-general-clause"
        elif len(grouping) > 1:
            state = "different-edition-openings"
        else:
            statements, = grouping
            try:
                parsed, application = census_general(statements, day)
                state = "classified-general-clause" if parsed else "unsupported-general-clause"
            except PrepublicationCommencement as exc:
                observation = exc.stated_date
                state = "stated-date-before-promulgation"
        for reference in references:
            if day > reference:
                levels[reference]["published-after-query"] += 1
            elif parsed:
                relation = "general-window-not-after-query" if parsed["latest"] <= reference else "general-window-may-extend-after-query"
                levels[reference][relation] += 1
            else:
                levels[reference][state] += 1
        rows.append({"id": event["ndl_id"], "law_number": record["law_number"], "promulgated": day, "general_source_status": state,
                     "observed_date": observation, "general_window": parsed,
                     "application_tail": application,
                     "opening_groups": [{"text": list(key), "editions": sorted(value)} for key, value in sorted(grouping.items())]})
    return {"records": rows, "counts_by_query_date": {day: dict(tally) for day, tally in levels.items()},
            "scope": "general clause only; the date of a specific amendment requires a scope review"}


def evaluate(root, history, transitions, recipe, *, offline):
    if history["law"] != LAW or transitions["law"] != LAW or transitions["legal_applicability"] != "unverified":
        raise ValueError("Wrong source cohort or review status")
    entries = {row["ndl_id"]: row for row in history["amendments"]}
    studied = {}
    for identifier, case in recipe["enactments"].items():
        if identifier not in entries:
            raise ValueError(f"No source publication for {identifier}")
        try:
            studied[identifier] = calendar_report(root, entries[identifier], case, transitions, offline=offline)
        except ValueError as exc:
            raise ValueError(f"Commencement review for {identifier}: {exc}") from exc
    annex = immigration_replay(root, history, studied[IMMIGRATION], offline=offline)
    survey = inventory_calendar(history)
    referendum = referendum_record(root, history, studied[REFERENDUM], offline=offline)
    divergences = []
    for case in studied.values():
        phases = {row["index"]: row["selected"] for row in case["schedules"]}
        for clause in case["amending_clauses"]:
            chosen, general = phases[clause["rule"]], phases[0]
            day = min(chosen["earliest"], general["earliest"])
            actual, default = date_status(day, chosen), date_status(day, general)
            if actual != default:
                divergences.append({"law_number": case["statute"], "supplementary_article": clause["number"],
                                    "query_date": day, "clause_specific": actual, "general_date_only": default})
    return {"law": LAW, "source_comparisons": [e["xml"] for e in history["editions"]],
            "citation_dates": sorted({ref["asof"] for ref in history["citations"]}),
            "calendar": list(studied.values()), "calendar_inventory": survey, "immigration_annex_replay": annex,
            "referendum_annex_comparison": referendum,
            "general_date_counterexamples": divergences,
            "counts": {"reviewed_enactments": len(studied), "reviewed_clauses": sum(len(x["amending_clauses"]) for x in studied.values()),
                       "numbered_exceptions_bound": sum(len(x["reviewed_selectors"]) for x in studied.values())},
            "whole_citation_date_text_recovery": "unverified", "legal_applicability": "unverified"}


def ordinal(day):
    return date.fromisoformat(day).toordinal()


def date_status(day, interval):
    if interval["earliest"] > interval["latest"]:
        return "unresolved"
    if day < interval["earliest"]:
        return "pending"
    return "commenced" if day >= interval["latest"] else "unresolved"


def evaluation_days(citation_dates, span):
    actual = {date.fromisoformat(day) for day in citation_dates}
    for key in ("earliest", "latest"):
        day = date.fromisoformat(span[key])
        actual.update((day - timedelta(days=1), day, day + timedelta(days=1)))
    return sorted(day.isoformat() for day in actual)


def generate(report):
    statements, declarations, bindings = [], [], {}

    def certificate(binding, proposition, proof="rfl"):
        key = sha256(json_bytes(binding)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate commencement certificate")
        bindings[key] = binding
        statements.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    def interval(span):
        return f"⟨{ordinal(span['earliest'])}, {ordinal(span['latest'])}⟩"

    def scope(case, phase, clause):
        return {"statute": case["statute"], "house_sha256": case["publication"]["sha256"],
                "commencement_anchor": case["general_clause"]["anchor"], "clause": clause["number"],
                "amendment_anchor": clause["opening"]["anchor"], "rule": phase["index"],
                "witnesses": [{"revision": w["xml"]["revision"], "path": w["path"]} for w in phase["witnesses"]]}

    for index, case in enumerate(report["calendar"]):
        rules = {row["index"]: row for row in case["schedules"]}
        valid_general = rules[0]["selected"]
        identifier = f"case{index}"
        declarations.append(f"private def {identifier}General : Interval := {interval(valid_general)}")

        def exception(row):
            return f"⟨{lean_list(row['covered_supplementary'], str)}, {interval(row['selected'])}⟩"

        declarations.append(f"private def {identifier}Exceptions : List Exception := "
                            + lean_list(list(rules.values())[1:], exception))
        for clause in case["amending_clauses"]:
            chosen = rules[clause["rule"]]
            selected = chosen["selected"]
            selection = f"select {identifier}General {identifier}Exceptions {clause['number']}"
            source = scope(case, chosen, clause)
            certificate({**source, "kind": "select-reviewed-commencement-rule"},
                        f"{selection} = some {interval(selected)}")
            for day in evaluation_days(report["citation_dates"], selected):
                result = date_status(day, selected)
                certificate({**source, "kind": "evaluate-commencement-at-date", "date": day,
                             "query_date": day in report["citation_dates"], "expected": result},
                            f"status {ordinal(day)} ({selection}) = .{result}")
            if clause["rule"]:
                day = min(selected["earliest"], valid_general["earliest"])
                actual = date_status(day, selected)
                default = date_status(day, valid_general)
                if actual != default:
                    certificate({**source, "kind": "general-date-only-produces-a-different-result", "date": day},
                                f"status {ordinal(day)} ({selection}) ≠ status {ordinal(day)} (some {identifier}General)",
                                "by decide")
    annex = report["immigration_annex_replay"]
    ed = annex["edit"]
    inserted_day, replaced_day = map(ordinal, (annex["inserted_on"], annex["replaced_on"]))
    inserted_text = lean_string(annex["initial_inserted"])
    replacement = " ".join(lean_string(ed[key]) for key in ("left", "old", "new", "right"))
    declarations.append(
        "private def annexReviews : List JPVerify.ArticleTextHistory.Review := [\n"
        f"  ⟨\"{annex['directive']['anchor']}\", ⟨[], []⟩, some ⟨{inserted_day}, {inserted_day}, .insert {inserted_text}⟩⟩,\n"
        f"  ⟨\"{annex['replacement_directive']['anchor']}\", ⟨[], []⟩, "
        f"some ⟨{replaced_day}, {replaced_day}, .substitute {replacement}⟩⟩\n]"
    )
    source = {"kind": "isolated-immigration-annex-replay", "row_label": annex["label"],
              "insertion": annex["directive"]["anchor"], "replacement": annex["replacement_directive"]["anchor"]}
    certificate({**source, "phase": "before-insertion"}, f"JPVerify.ArticleTextHistory.asOf {inserted_day - 1} none annexReviews = some none")
    for phase, day in (("first-day", inserted_day), ("last-day-before-replacement", replaced_day - 1)):
        certificate({**source, "phase": phase},
                    f"JPVerify.ArticleTextHistory.asOf {day} none annexReviews = some (some {inserted_text})")
    certificate({**source, "phase": "replacement-first-day"},
                f"JPVerify.ArticleTextHistory.asOf {replaced_day} none annexReviews = some (some {lean_string(annex['result'])})")
    for edition in annex["confirmed_comparisons"]:
        xml = edition["xml"]
        certificate({**source, "phase": "comparison", "revision": xml["revision"], "xml_path": edition["text_path"]},
                    f"JPVerify.ArticleTextHistory.asOf {ordinal(xml['date'])} none annexReviews = some (some {lean_string(edition['text'])})")
    referendum = report["referendum_annex_comparison"]
    for edition in referendum["comparisons"]:
        certificate({"kind": "referendum-annex-payload-preserved", "revision": edition["xml"]["revision"],
                     "xml_path": edition["text_path"], "printed_directive": referendum["directive"],
                     "printed_house_sha256": referendum["publication"]["sha256"]},
                    f"{lean_string(referendum['printed_payload']['text'])} = {lean_string(edition['text'])}")
    header = ("import JPVerify.CommencementSchedule\nimport JPVerify.ArticleTextHistory\n"
              "open JPVerify.CommencementSchedule\n"
              + f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n".join(declarations) + "\n\n" + "\n\n".join(statements)
            + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "transitions", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = [(key, getattr(args, key).read_bytes()) for key in ("historical", "transitions", "review")]
    result = evaluate(args.data, *(json.loads(raw) for _, raw in inputs), offline=args.offline)
    result["inputs"] = {key + "_sha256": sha256(raw).hexdigest() for key, raw in inputs}
    raw, (lean, bindings) = json_bytes(result), generate(result)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in KERNEL_SOURCES},
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != body for path, body in artifacts):
        raise ValueError("Local Autonomy Act commencement evidence or proof bindings differ")
    with TemporaryDirectory() as directory:
        target = Path(directory) / "LocalGovernmentCommencementCertificates.lean"
        target.write_bytes(lean)
        valid, log = check(target, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, body in artifacts:
            write_atomic(path, body)
    print(result["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
