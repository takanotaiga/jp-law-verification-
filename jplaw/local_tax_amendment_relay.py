"""Bind the Local Tax Act's 45th catalogue amendment and its numbered relays."""
from hashlib import sha256
import re

from .article_text_history import ARTICLE, address, paragraph
from .cite import NUM, number
from .dependency_scope import qualified_opening, take_quote, text_outside
from .early_commencement import LIST_DAY, NUMBER, day_window, potential_schedule
from .ndl_history import law_number_key, lookup
from .shared_legacy_commencement import DIRECT, identity, interval, pinned_rows


LAW = "325AC0000000226"
ORDINAL_ACT = "平成25年法律第3号"
EARLY_RELAY = "平成26年法律第4号"
LATE_RELAY = "平成27年法律第2号"
RENUMBERING = "平成28年法律第13号"
ORDINAL_NOTE = re.compile(
    r"〔第四五次改正・註この一部改正規定は、"
    r"(?P<early>平成二六年三月三一日号外法律四号)附則(?P<early_clause>二三)条及び"
    r"(?P<late>平成二七年三月三一日号外法律二号)附則(?P<late_clause>二九)条"
    r"（(?P<renumbering>平成二八年三月三一日号外法律一三号)(?P<renumbering_clause>六)条により一部改正された）"
    r"により一部改正された〕$"
)


def ordinal_schedule(document, pin, promulgated, day):
    rows, boundary = pinned_rows(document, pin)
    placement, _ = potential_schedule(document)
    if placement is None or placement[1] + 1 != rows[0]["paragraph"] or len(rows) < 2:
        raise ValueError("The pinned Local Tax Act commencement schedule is displaced")
    general, proviso = NUMBER.sub("", rows[0]["text"], count=1).split("ただし、", 1)
    if proviso != "次の各号に掲げる規定は、当該各号に定める日から施行する。":
        raise ValueError("The Local Tax Act commencement proviso has changed")
    phase2 = []
    for rank, row in enumerate(rows[1:], 1):
        match = LIST_DAY.fullmatch(row["text"])
        if not match or int(number(match[1])) != rank:
            raise ValueError("Unrecognized Local Tax Act commencement exception")
        selector, term = match[2], match[3]
        if selector.startswith("第一条中地方税法"):
            if re.search(r"第二条(?:中地方税法|（次号)", text_outside(selector)):
                raise ValueError("A first-stage exception also modifies the second stage")
            continue
        if not selector.startswith(("第二条中地方税法", "第二条（次号及び第五号に掲げる改正規定を除く。）")):
            raise ValueError("Unbound Local Tax Act commencement exception")
        window = interval(day_window(f"この法律は、{term}から施行する。", promulgated)[0])
        if window is None or not day < window[0] <= window[1]:
            raise ValueError("An enumerated second-stage date is unresolved or already in force")
        phase2.append({"exception": rank, "window": list(window), "source": row})
    if [row["exception"] for row in phase2] != [3, 4, 5]:
        raise ValueError("The second-stage commencement partition differs")
    return {"general": interval(day_window(general, promulgated)[0]), "second_stage": phase2, "source": rows, "boundary": boundary}


def numbered_parent_selectors(rows, original):
    """Project a substitution and a replacement of two commands in original Article 2."""
    first, second, replacement = [row["text"] for row in rows]
    unquoted_edit = re.match(rf"第二条のうち地方税法({ARTICLE.pattern})の改正規定中", first)
    named_replacement = re.fullmatch(rf"第二条中地方税法附則({ARTICLE.pattern})の改正規定を次のように改める。", second)
    if not unquoted_edit or not named_replacement:
        raise ValueError("An indirect amendment lacks its original Article 2 selector")
    operand = first[unquoted_edit.end():]
    entry, separator, tail = operand.partition("」の下に")
    if not separator or not re.fullmatch(r"「[^「」]+」に", entry):
        raise ValueError("Expected a nested insertion in the original amending command")
    entry = entry.removeprefix("「")
    new, end = take_quote(tail)
    if end != "を加える。" or not new:
        raise ValueError("Unbounded nested amending payload")
    selectors = [("main", address(unquoted_edit[1])), ("supplement", address(named_replacement[1]))]
    parents = []
    for area, coordinates in selectors:
        prefix = "附則" if area == "supplement" else ""
        matches = [(row, ARTICLE.match(row["text"].removeprefix(prefix))) for row in original
                   if not prefix or row["text"].startswith(prefix)]
        parent, = [row for row, article in matches if article and address(article[0]) == coordinates and
                   not row["text"].removeprefix(prefix)[article.end():].startswith("　")]
        parents.append(parent)
    old_suffix = re.escape(entry)
    nested_occurrences = list(re.finditer(old_suffix, parents[0]["text"]))
    if len(nested_occurrences) != 1 or not replacement.startswith("附則" + named_replacement[1]):
        raise ValueError("The nested rewriter does not match a unique original command")
    article_operands = {address(m[0]) for m in ARTICLE.finditer(text_outside(replacement))}
    if article_operands != {selectors[1][1]}:
        raise ValueError("Replacement can affect another article outside the supplementary selector")
    match, = nested_occurrences
    return {"targets": [{"area": area, "article": key} for area, key in selectors], "original_commands": parents,
            "insertion": {"left": parents[0]["text"][:match.end()], "old": "", "new": new, "right": parents[0]["text"][match.end():]},
            "replacement": replacement}


def audit(root, candidates, sources, spec, day, *, offline):
    ordinal = candidates[ORDINAL_ACT]
    indexed = ORDINAL_NOTE.search(ordinal["note"])
    if indexed is None or not ordinal["announcement"] or law_number_key(ordinal["announcement"]) != ORDINAL_ACT:
        raise ValueError("The 45th catalogue amendment and its two relay notes differ")
    _, original, blocks = sources[ORDINAL_ACT]
    original_parts = [pinned_rows(original, blocks[f"{LAW}/main/{n}"]) for n in (1, 2)]
    second, main_end = original_parts[-1]
    first, first_end = original_parts[0]
    lead = DIRECT.fullmatch(second[0]["text"])
    if (first_end != second[0] or not main_end or main_end["text"] != "附　則" or not lead or
            qualified_opening(first[0], "地方税法", "昭和25年法律第226号") != 1 or
            lead.groups() != ("二", "地方税法")):
        raise ValueError("The two principal Local Tax Act amendment clauses are unbound")
    schedule = ordinal_schedule(original, spec["calendar"], ordinal["promulgated"], day)
    # Validate every amendment opener in the supplemental region, including those
    # targeting a different statute. Transitional applicability is out of scope.
    observed = [paragraph(original, i) for i in range(main_end["paragraph"], len(original.paragraphs))
                if (row := paragraph(original, i))["anchor"] and row["anchor"].startswith("DA")
                and DIRECT.fullmatch(row["text"])]
    relation_rows = []
    for relation in spec["supplement"]:
        related = relation["related"]
        if related or "house" in relation:
            doc, provenance, record = identity(root, relation["number"], relation["house"], offline,
                                               publication_title=relation.get("publication_title"))
        else:
            record, = lookup(root, relation["number"], offline=offline)["matches"]
            if record["ndl_id"] != relation["ndl_id"]:
                raise ValueError("The separate substantive law's NDL identity differs")
            provenance = record["sources"]
        rows, boundary = pinned_rows(original, relation["block"])
        opening = rows[0]
        coordinate = qualified_opening(opening, record["title"], relation["number"]) if relation["qualified"] else 20
        if coordinate != relation["clause"] or (not relation["qualified"] and
                (boundary is None or opening["text"] != f"第二十条　{record['title']}の一部を次のように改正する。" or
                 relation_rows[-1]["parent"] != relation["number"] or relation_rows[-1]["boundary"] != opening)):
            raise ValueError("The 2013 Act's supplementary amendment target differs")
        targets = []
        if related:
            parent = paragraph(doc, "CA00003")
            if qualified_opening(parent, "地方税法", "昭和25年法律第226号") != 1:
                raise ValueError("Supplementary amendment's predecessor does not amend the Local Tax Act")
            for row in rows[1:]:
                match = re.match(rf"附則({ARTICLE.pattern})", row["text"])
                if not match:
                    raise ValueError("The older amending act's main text could be edited")
                targets.append({"area": "supplement", "article": address(match[1])})
        elif any(not ARTICLE.match(row["text"]) for row in rows[1:]):
            raise ValueError("The separate law has amendments without an explicit article")
        relation_rows.append({"parent": relation["number"], "opening": opening, "boundary": boundary, "source": provenance,
                              "text": rows, "local_tax_directives": targets})
    if [row["opening"] for row in relation_rows] != observed:
        raise ValueError("A supplemental amendatory opening in the 2013 Act is unreviewed")

    _, early, _ = sources[EARLY_RELAY]
    early_rows, early_end = pinned_rows(early, spec["early"])
    ordinal_title = "地方税法の一部を改正する法律"
    if (not early_rows[0]["anchor"].startswith("DA") or
            qualified_opening(early_rows[0], ordinal_title, ORDINAL_ACT) != int(number(indexed["early_clause"]))):
        raise ValueError("The 2014 relay does not modify the 45th catalogue amendment")
    early_review = numbered_parent_selectors(early_rows[1:], second[1:])
    _, early_source, early_record = identity(root, EARLY_RELAY, spec["early"]["house"], offline)
    if early_record["ndl_id"] != candidates[EARLY_RELAY]["related_ndl_id"]:
        raise ValueError("The 2014 relay differs from the indexed Local Tax Act amendment")

    late, late_source, late_record = identity(root, LATE_RELAY, spec["late"]["house"], offline)
    late_rows, late_end = pinned_rows(late, spec["late"])
    old_number = qualified_opening(late_rows[0], ordinal_title, ORDINAL_ACT)
    if not late_rows[0]["anchor"].startswith("DA"):
        raise ValueError("The indexed 2015 relay is not supplementary")
    old_article, = late_rows[1:]
    match = re.fullmatch(rf"第二条のうち地方税法附則({ARTICLE.pattern})の改正規定中「[^「」]+」を「[^「」]+」に改める。", old_article["text"])
    if not match:
        raise ValueError("The later promulgation does not target a single supplementary command")
    late_target = address(match[1])
    original_late = [row for row in second[1:] if (selector := ARTICLE.match(row["text"].removeprefix("附則"))) and
                     row["text"].startswith("附則") and address(selector[0]) == late_target]
    if len(original_late) != 1:
        raise ValueError("The 2015 relay does not have a unique original instruction")

    newer, newer_source, newer_record = identity(root, RENUMBERING, spec["renumbering"]["house"], offline)
    newer_rows, newer_end = pinned_rows(newer, spec["renumbering"])
    if (not newer_rows[0]["anchor"].startswith("CA") or
            qualified_opening(newer_rows[0], late_record["title"], LATE_RELAY) != int(number(indexed["renumbering_clause"]))):
        raise ValueError("Renumbering act targets a different law")
    options = [re.fullmatch(rf"附則中第({NUM})条を削り、第({NUM})条を第({NUM})条とし、第({NUM})条から第({NUM})条までを一条ずつ繰り上げる。", row["text"])
               for row in newer_rows[1:]]
    renumber, = [entry for entry in options if entry]
    removed, separate_old, separate_new, lo, hi = (int(number(n)) for n in renumber.groups())
    indexed_number = int(number(indexed["late_clause"]))
    if not (removed + 1 == separate_old and separate_new == removed and separate_old + 1 == lo <= old_number <= hi
            and old_number - 1 == indexed_number and day < late_record["promulgated"] < newer_record["promulgated"]):
        raise ValueError("The NDL's later clause number does not follow the enacted renumbering")
    return {"main_clauses": [("main", "条", 1), ("main", "条", 2)],
            "ordinal_note_sha256": sha256(ordinal["note"].encode()).hexdigest(), "commencement": schedule,
            "supplementary_enactments": relation_rows,
            "early_relay": {**early_review, "source": early_source, "text": early_rows, "boundary": early_end},
            "late_relay": {"source": late_source, "promulgated": late_record["promulgated"], "text": late_rows,
                           "boundary": late_end, "original_number": old_number, "catalogue_number": indexed_number,
                           "target": late_target, "original_command": original_late[0]},
            "renumbering": {"source": newer_source, "promulgated": newer_record["promulgated"], "scope": [lo, hi],
                            "deleted": removed, "standalone_shift": [separate_old, separate_new],
                            "directive": next(row for row in newer_rows if row["text"] == renumber[0]), "boundary": newer_end}}
