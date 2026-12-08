"""Review the 1999–2010 Local Autonomy Act amendment footprint at Article 2(9)(1)."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_inventory import add_months, general_date, xml_supplements
from .amendment_graph import printed
from .appendix_scope import SIGNATURE, without_quotes
from .article_text_history import paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .decentralization_amendment import review as review_decentralization_amendment
from .dependency_scope import (
    candidate_scope, pinned_region, qualified_opening, reaches as dependency_reaches, replacement_pairs, textual_edits,
)
from .enactments import EnactedLaw
from .history_target_refresh import verify_source_spans
from .local_government_history import LAW, LAW_NUMBER, OPENING, SHORT_OPENING, edition_text, is_target
from .local_government_transition import NUMBERED_ITEM, address_set, book, direct_amendment, list_count
from .ndl_history import law_number_key
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LocalGovernmentDefinitionCertificates"
INAUGURAL = "0000085746"
ELECTION_CHANGE = "0000085819"
LAY_JUDGES = "0000098254"
LAY_JUDGES_RENUMBERING = "0000110266"
AMEND_START = "1999-07-16"
QUERY = "2010-04-01"
TARGET = (2,)
CLAUSE = re.compile(rf"^(?:第({NUM})条|({NUM}))[ 　]+")
LISTED_LAW = re.compile(rf"^({NUM})[ 　]+(.+?)（([^）]+)）(.*)$")
NUMBERED_ROW = re.compile(rf"^({NUM})[ 　]+(.+)$")
HEAD = re.compile(r"^（[^（）]+）$")
ANNEX = re.compile(rf"^(?:地方自治法)?別表(?:第{NUM})")
NOT_TOC = re.compile(r"^(?:地方自治法)?目次")
OUTSIDE_TEXT = re.compile(rf"^(?:地方自治法)?附則(?:第{NUM}(?:条|項))")
GLOBAL = re.compile(r"^(?:地方自治法)?(?:本則中|本文中|全(?:文|条)|各条)")
DIVISION = re.compile(rf"(?:^|、)(?:(?:地方自治法)?第{NUM}[編章節款目])")
RANGE_ALIAS = re.compile(r"乃至|ないし|から同条|全条")


def source_paragraphs(document, start, stop):
    first = start if isinstance(start, int) else document.at(start)
    last = len(document.paragraphs) if stop is None else stop if isinstance(stop, int) else document.at(stop)
    if not 0 <= first < last <= len(document.paragraphs):
        raise ValueError("Invalid older enactment region")
    return [paragraph(document, i) for i in range(first, last)], first, last


def legal_area(document, position):
    anchor, _text = document.paragraphs[position]
    if anchor and anchor.startswith("DA"):
        return "supplement"
    for i, (heading, text) in enumerate(document.paragraphs[:position]):
        if document.paragraph_cells[i] is None and re.fullmatch(r"附[ 　]*則", printed(text)):
            if heading and heading.startswith("DA"):
                return "supplement"
            if i + 1 < position and printed(document.paragraphs[i + 1][1]) == "（施行期日）":
                return "supplement"
    return "main"


def qualifier(document, opening, first):
    text = opening["text"]
    numeric_prefix = CLAUSE.match(text)
    remainder = text[numeric_prefix.end():] if numeric_prefix else text
    if is_target(OPENING.fullmatch(remainder)):
        return "law-number"
    if SHORT_OPENING.fullmatch(remainder) and first:
        adjacent = printed(document.paragraphs[first - 1][1])
        if adjacent == "（地方自治法の一部改正）":
            return "unqualified-title-and-direct-heading"
    return None


def note_clauses(note):
    note = note.split("・註", 1)[0].removesuffix("〕")
    clause = rf"(附則)?({NUM}(?:・{NUM})*)(条|項)"
    match = re.search(rf"({clause}(?:・{clause})*)による改正$", note)
    if match is None:
        return []
    return [("supplement" if supplemental else "main", unit, int(number(address)))
            for supplemental, numbers, unit in re.findall(clause, match[1]) for address in numbers.split("・")]


def read_clause(document, position, opening):
    area = legal_area(document, position)
    match = CLAUSE.match(opening["text"])
    if match is None:
        return (area, "whole", 0)
    if match[1]:
        return area, "条", int(number(match[1]))
    if area != "supplement":
        raise ValueError("Standalone paragraph number outside supplementary provisions")
    return area, "項", int(number(match[2]))


def reasonable_boundary(document, last, region):
    if last == len(document.paragraphs):
        return None
    following = paragraph(document, last)
    line = following["text"]
    if (HEAD.fullmatch(line) or SIGNATURE.fullmatch(line) or re.fullmatch(r"附[ 　]*則", line)
            or re.match(rf"第{NUM}章[ 　]", line)
            or CLAUSE.match(line) and ("の一部を次のように改正する。" in line or line.startswith("次"))):
        return following
    if line == region.get("special_boundary"):
        return following
    raise ValueError(f"The reviewed region stops inside a possible provision: {following['anchor']}")


def listed_addresses(body, target_law=LAW_NUMBER, title="地方自治法"):
    selected = []
    for position, row in enumerate(body, 1):
        ordinal = NUMBERED_ROW.fullmatch(row["text"])
        if not ordinal or int(number(ordinal[1])) != position:
            raise ValueError("The entire listed law group must remain consecutively numbered")
        match = LISTED_LAW.fullmatch(row["text"])
        if match and match[2] == title and law_number_key(match[3]) == target_law:
            selected.append({**row, "selector": match[4]})
        elif re.match(rf"{re.escape(title)}(?:（|第{NUM}条|附則|別表|$)", ordinal[2]):
            raise ValueError("Listed target contains a missing or conflicting law number")
    if len(selected) != 1:
        raise ValueError("The law list must identify the Local Autonomy Act exactly once")
    chosen = selected[0]
    if not re.match(rf"(?:附則|別表|第{NUM}条)", chosen["selector"]):
        raise ValueError("The listed amendment has no verified target selector")
    return chosen


def project_legacy(body, *, isolate_table=False, cells=(), reviewed=None):
    """Project numeric scopes conservatively, retaining any possible Article 2 match."""
    explicit, ranges, global_pairs, excluded = set(), set(), [], []
    reviewed = reviewed or {}
    consumed = set()
    retained_annex, pending_items = False, 0
    for index, row in enumerate(body):
        line = row["text"]
        if SIGNATURE.fullmatch(line):
            if index != len(body) - 1:
                raise ValueError("A signature interrupts the region")
            continue
        if isolate_table and cells[index] is not None:
            if not retained_annex:
                raise ValueError("Unbound legacy table payload")
            continue
        if HEAD.fullmatch(line):
            continue
        try:
            outside = without_quotes(line)
        except ValueError:
            outside = line
        identifier = row["anchor"] or str(row["paragraph"])
        exception = reviewed.get(identifier)
        if exception is not None:
            if sha256(line.encode()).hexdigest() != exception["sha256"] or identifier in consumed:
                raise ValueError(f"Reviewed legacy exclusion differs at {identifier}")
            excluded.append({**row, "reason": exception["reason"]})
            consumed.add(identifier)
            continue
        if pending_items:
            if not NUMBERED_ITEM.match(outside):
                raise ValueError(f"Unbound legacy annex item at {identifier}")
            pending_items -= 1
            continue
        if GLOBAL.match(outside):
            pairs = re.findall(r"「([^」]+)」を「([^」]+)」に(?:改める)?", line)
            if not pairs or re.sub(r"「[^」]+」を「[^」]+」に(?:改める)?", "", line) not in ("本則中、。", "本則中。"):
                raise ValueError(f"Unsupported global amendment at {identifier}")
            global_pairs.extend({"old": a, "new": b, "source": row} for a, b in pairs)
        elif NOT_TOC.match(outside):
            if outside.count("。") != 1 or not outside.endswith("改める。"):
                raise ValueError(f"Multiline table of contents requires a reviewed region: {identifier}")
        elif ANNEX.match(outside):
            nums, bands = address_set(outside)
            if any(tuple(q) == TARGET for q in nums) or any(tuple(lo) <= TARGET <= tuple(hi) for lo, hi in bands):
                raise ValueError(f"Annex operation might include Article 2 at {identifier}")
            retained_annex = True
            pending_items = list_count(outside)
        elif OUTSIDE_TEXT.match(outside) and outside in {"附則第五条の二を削る。", "附則第五条の次に次の一条を加える。"}:
            retained_annex = False
        else:
            retained_annex = False
            if DIVISION.search(outside) or RANGE_ALIAS.search(outside):
                raise ValueError(f"Unreviewed division or range scope at {identifier}")
            nums, bands = address_set(outside)
            explicit.update(map(tuple, nums))
            ranges.update((tuple(lo), tuple(hi)) for lo, hi in bands)
    if pending_items:
        raise ValueError("The projected range truncates an inserted annex item")
    if consumed != reviewed.keys():
        raise ValueError("The scope recipe contains an exclusion outside the reviewed region")
    return {"articles": sorted(explicit), "ranges": sorted(ranges), "global": global_pairs, "exclusions": excluded}


def manual_region(document, region, prior=None):
    lines, first, last = source_paragraphs(document, region["start"], region.get("end"))
    first_row = lines[0]
    if len(lines) < 2:
        raise ValueError("The opened amendment instruction has no reviewed content")
    following = reasonable_boundary(document, last, region)
    if region.get("sha256") != sha256(json_bytes(lines)).hexdigest():
        raise ValueError("The pinned House region differs")
    position = read_clause(document, first, first_row)
    mode = region["kind"]
    if mode == "list":
        if not re.search(r"次に掲げる法律[（の]", first_row["text"]) or not first_row["text"].endswith("。"):
            raise ValueError("The registered law list has no operative amending instruction")
        chosen = listed_addresses(lines[1:])
        footprint = project_legacy([{**chosen, "text": chosen["selector"]}])
        verified = {"selected_row": chosen}
    else:
        qualified = qualifier(document, first_row, first)
        if (qualified is None and prior and prior["boundary"] == first_row
                and SHORT_OPENING.fullmatch(first_row["text"]) and prior.get("qualification")):
            qualified = {"kind": "consecutive-same-target-opening", "prior": prior["opening"]}
        if qualified is None:
            qualifier_anchor = region.get("prior_qualification")
            if not qualifier_anchor or not SHORT_OPENING.fullmatch(first_row["text"]):
                raise ValueError("Reviewed body does not identify the Local Autonomy Act")
            prior = paragraph(document, qualifier_anchor)
            if (prior["paragraph"] >= first_row["paragraph"]
                    or not is_target(OPENING.fullmatch(prior["text"]))):
                raise ValueError("Prior amendment opener fails law-number qualification")
            qualified = {"kind": "earlier-qualified-opening-in-same-act", **prior}
        if mode == "annex":
            outside_table = [row for row in lines[1:] if document.paragraph_cells[row["paragraph"] - 1] is None]
            if not outside_table or not ANNEX.match(outside_table[0]["text"]):
                raise ValueError("A verified annex-only region must begin with a table operation")
        if mode not in {"body", "annex"}:
            raise ValueError("Unknown older scope route")
        footprint = project_legacy(lines[1:], isolate_table=(mode == "annex"),
                                   cells=document.paragraph_cells[first + 1:last], reviewed=region.get("exclusions"))
        verified = {"qualification": qualified}
    return {"kind": mode, "coordinate": position, "opening": first_row, "boundary": following,
            "paragraphs": len(lines), "sha256": region["sha256"], **verified, **footprint}


def reaches(projected):
    return TARGET in projected["articles"] or any(lo <= TARGET <= hi for lo, hi in projected["ranges"])


def introduction(root, history, row, document, *, offline):
    principal = paragraph(document, "CA00005")
    intro = paragraph(document, "CA00014")
    deletion = paragraph(document, "CA00021")
    item = paragraph(document, "CA00017")
    paragraph_9 = paragraph(document, "CA00016")
    if (not is_target(OPENING.fullmatch(principal["text"]))
            or intro["text"] != "第二条第十一項の次に次の四項を加える。"
            or deletion["text"] != "第二条第三項及び第八項から第十項までを削る。"
            or paragraph_9["paragraph"] != intro["paragraph"] + 2
            or item["paragraph"] != paragraph_9["paragraph"] + 1 or not item["text"].startswith("一　")
            or paragraph_9["text"] != "この法律において「法定受託事務」とは、次に掲げる事務をいう。"):
        raise ValueError("The original Article 2(9)(1) is not bound to its replacement directive")
    lines, first, last = source_paragraphs(document, "DA06179", "DB06186")
    calendar = general_date(lines[0]["text"].removeprefix("第一条　"), row["record"]["earliest_label"])
    if calendar is None or calendar["kind"] != "fixed" or len(lines) != 7:
        raise ValueError("Decentralization Act commencement or exception group differs")
    # Exceptions to operative Article 1 specifically select Article 250-9, four unrelated articles and an annex entry.
    selected = [line for line in lines[1:] if "第一条中地方自治法" in line["text"]]
    if [line["anchor"] for line in selected] != ["DA06180", "DA06183", "DA06184"]:
        raise ValueError("An additional commencement exception may apply to Article 2")
    selectors = [
        ("一　第一条中地方自治法", "の次に五条"),
        ("四　第一条中地方自治法", "の改正規定"),
    ]
    exceptions = set()
    for line, (prefix, suffix) in zip(selected[:2], selectors, strict=True):
        if not line["text"].startswith(prefix) or suffix not in line["text"]:
            raise ValueError("The enactment exception lost its clause selector")
        numbers, ranges = address_set(line["text"].removeprefix(prefix).split(suffix, 1)[0])
        if ranges or not numbers or list(TARGET) in numbers:
            raise ValueError("An enacted commencement exception includes Article 2")
        exceptions.update(map(tuple, numbers))
    if not selected[2]["text"].startswith("五　第一条中地方自治法別表第一の改正規定（外国人登録法"):
        raise ValueError("The 1999 annex exception has an unexpected operative selector")
    source_text = item["text"].removeprefix("一　")
    comparators = []
    for comparator in history["editions"]:
        raw, xml = xml_record(root, comparator["xml"], offline=offline)
        reference = edition_text(raw)["definition"]
        if reference["text"] != source_text:
            raise ValueError("Original definition does not agree with a later official edition")
        comparators.append({"xml": xml, **reference})
    return {"status": "original-enacted-text-with-commencement", "publication": row["house"],
            "opening": principal, "insertion": intro, "deletion": deletion,
            "definition_lead": paragraph_9, "original": item, "enacted_paragraph_number": 9,
            "text": source_text, "general_commencement": calendar["earliest"], "commencement_scope": lines,
            "commencement_exception_articles": sorted(exceptions),
            "start_line": first + 1, "stop_line": last + 1, "comparisons": comparators}


def inaugural_followup(root, entries, *, offline):
    """Verify the specific inaugural-Act change cross-indexed in the NDL catalogue."""
    row = entries[INAUGURAL]
    later = entries[ELECTION_CHANGE]
    note = row["record"]["ndl_event"]["note"]
    if "平成一一年八月一三日号外法律一二二号附則八条により一部改正" not in note:
        raise ValueError("The original amendment's NDL note no longer anchors the follow-up")
    document, publication = book(root, later, offline=offline)
    opening, annex, election = [paragraph(document, key) for key in ("DA00059", "DA00060", "DA00061")]
    valid_opening = ("第八条　地方分権の推進を図るための関係法律の整備等に関する法律"
                     "（平成十一年法律第八十七号）の一部を次のように改正する。")
    annex_prefix = "第一条のうち地方自治法別表第一及び別表第二の改正規定のうち同法別表第一公職選挙法"
    if (opening["text"] != valid_opening or not annex["text"].startswith(annex_prefix)
            or set(re.findall(r"地方自治法別表第[一二]", without_quotes(annex["text"]))) !=
            {"地方自治法別表第一", "地方自治法別表第二"}
            or len(without_quotes(annex["text"]).split("。")) != 2
            or not election["text"].startswith("第四百六十条のうち公職選挙法")
            or (opening["paragraph"] + 1, annex["paragraph"] + 1, election["paragraph"])
            != (annex["paragraph"], election["paragraph"], len(document.paragraphs))):
        raise ValueError("The 1999 follow-up is no longer confined to the enacted annex and election law")
    return {"publication": publication, "opening": opening, "clauses": [annex, election],
            "original_act_sha256": row["house"]["sha256"], "original_clause": [1, 460],
            "local_government_sections": ["Annex I", "Annex II"]}


def numbered_spans(row):
    return [(block["opening"][0], block["next"][0] if block["next"] else None) for block in row["scope"]["blocks"]]


def historical_footprint(document, row, manual, *, renumbering=None, dependency=None):
    event = row["record"]["ndl_event"]
    if not event or event["relation"] != "改正":
        raise ValueError("No direct NDL amendment relation")
    if manual is None:
        spans = numbered_spans(row)
        if not spans or any(start is None or stop is None and block["next"]
                            for (start, stop), block in zip(spans, row["scope"]["blocks"], strict=True)):
            raise ValueError(f"No uniquely anchored direct scope ({row['scope']['routing']})")
        projected = direct_amendment(document, spans, event)
        return {**projected, "global": []}
    blocks = []
    for region in manual["regions"]:
        blocks.append(manual_region(document, region, blocks[-1] if blocks else None))
    expected = note_clauses(event["note"])
    observed = sorted(block["coordinate"] for block in blocks)
    if not expected and re.search(r"〔第[〇零一二三四五六七八九十]+次改正〕$", event["note"]):
        if document.title.strip() == "地方自治法の一部を改正する法律":
            expected = [("main", "whole", 0)]
    if renumbering:
        old = ("supplement", "条", renumbering["before"])
        new = ("supplement", "条", renumbering["after"])
        if old not in observed or new not in expected or len(observed) != 1:
            raise ValueError("Later renumbering disagrees with the target clause")
        expected = [old if item == new else item for item in expected]
    mismatch = {}
    if manual.get("catalogue_omissions"):
        extras = [tuple(coordinate) for coordinate in manual["catalogue_omissions"]]
        if any(coord in expected or coord not in observed for coord in extras):
            raise ValueError("The documented missing NDL selectors do not match the House regions")
        for block in blocks:
            if block["coordinate"] in extras and (block["kind"] != "annex" or block["articles"] or
                                                   block["ranges"] or block["global"]):
                raise ValueError("An unlisted House clause must be independently confined to annexes")
        mismatch = {"catalogue_omissions": sorted(extras),
                    "catalogue_note": event["note"], "house_coordinates": observed}
        expected = [*expected, *extras]
    if dependency:
        observed.append(tuple(dependency["child_coordinate"]))
        observed.sort()
    if not blocks or observed != sorted(expected):
        raise ValueError(f"House blocks {observed} differ from NDL selectors {expected}")
    return {"kind": "legacy-direct-scope", "blocks": blocks, **mismatch,
            "articles": sorted({a for block in blocks for a in block["articles"]}),
            "ranges": sorted({r for block in blocks for r in block["ranges"]}),
            "global": [pair for block in blocks for pair in block["global"]]}


def bound_dependency(document, row, parent_document, parent, spec, parent_footprint):
    parent_name = spec["parent_title"]
    parent_number = parent["record"]["law_number"]
    if not any(printed(text).removeprefix("◎").strip() == parent_name
               for _anchor, text in parent_document.paragraphs[:16]):
        raise ValueError("The parent statute title is absent from its publication")
    rows, following = pinned_region(document, spec)
    opening = rows[0]
    coordinate = (legal_area(document, opening["paragraph"] - 1), "条",
                  qualified_opening(opening, parent_name, parent_number))
    event, parent_event = row["record"]["ndl_event"], parent["record"]["ndl_event"]
    if (event is None or event["relation"] not in {"改正", "改正附則への改正"}
            or coordinate not in note_clauses(event["note"])
            or parent_event["relation"] != "改正"):
        raise ValueError("The dependency disagrees with the dated amendment catalogue")
    child_day, parent_day = event["promulgated"], parent_event["promulgated"]
    timing = {"child_promulgated": child_day, "parent_promulgated": parent_day,
              "status": "commencement-unverified"}
    if child_day < parent_day:
        commencement_anchor = spec.get("on_parent_promulgation")
        if not commencement_anchor:
            raise ValueError("A pre-promulgation dependency requires a specific commencement clause")
        clause = paragraph(document, commencement_anchor)
        enacted = re.fullmatch(rf"第一条　この法律は、[^。]+から施行する。ただし、次条の規定は、"
                               rf"{re.escape(parent_name)}（([^）]+)）の公布の日から施行する。", clause["text"])
        if (enacted is None or law_number_key(enacted[1]) != parent_number or coordinate != ("supplement", "条", 2)
                or clause["paragraph"] + 2 != opening["paragraph"]
                or paragraph(document, clause["paragraph"] - 2)["text"] != "（施行期日）"):
            raise ValueError("The earlier Act does not bind this clause to the named parent's promulgation")
        timing.update(status="commences-on-parent-promulgation", effective=parent_day, clause=clause)
    protected = note_clauses(parent_event["note"])
    if not protected or any(unit != "条" for _area, unit, _nr in protected):
        raise ValueError("Unsupported parent catalogue coordinates")
    scope, operands = candidate_scope(rows[1:], supplement_only=all(a == "supplement" for a, _, _ in protected),
                                      allow_append=spec.get("allow_append", ()))
    mode = spec["kind"]
    contact = [(a, (nr,)) for a, _, nr in protected if dependency_reaches(scope, a, [nr])]
    if (reaches(parent_footprint) or parent_footprint["global"]):
        raise ValueError("Parent projection may reach the watched provision")
    detail = {}
    if mode in {"disjoint-parent-clauses", "transitional-annex"}:
        if contact:
            raise ValueError(f"Dependency may reach parent clauses {contact}")
        if mode == "transitional-annex":
            detail = {"transitional_annex": transitional_annex(rows, parent_document, spec)}
        elif spec.get("parent_commencement"):
            detail = {"parent_commencement": parent_commencement(parent_document, rows, parent_day, spec)}
    elif mode == "delete-confined-parent-clause":
        instruction = next((line for line in rows if line["anchor"] == spec["deletion"]), None)
        match = re.match(rf"^附則第({NUM})条から附則第({NUM})条までを削り、",
                         instruction["text"] if instruction else "")
        if (match is None or not contact or any(a != "supplement" or not
               int(number(match[1])) <= nr[0] <= int(number(match[2])) for a, nr in contact)
                or any("地方自治法" in line["text"] for line in rows)):
            raise ValueError("The selected parent clause deletion is not confined to verified clauses")
    else:
        raise ValueError(f"Unknown dependency type {mode}")
    return {"kind": mode, "child_coordinate": coordinate, "opening": opening, "boundary": following,
            "sha256": spec["sha256"], "paragraphs": len(rows), "directives": operands,
            "parent": {"id": parent["ndl_id"], "publication": parent["house"], "title": parent_name,
                       "law_number": parent_number, "catalogue_note": parent_event["note"],
                       "protected": [(a, [n]) for a, _, n in protected],
                       "text_projection": {"articles": parent_footprint["articles"],
                                           "ranges": parent_footprint["ranges"]}},
            "parent_scope": scope, "contacts": contact, "commencement": timing, **detail}


def parent_commencement(document, rows, published, spec):
    cal = spec["parent_commencement"]
    initial = paragraph(document, cal["original"])
    marker = paragraph(document, initial["paragraph"] - 2)
    statement = re.fullmatch(
        rf"第一条　この法律は、公布の日から起算して({NUM})年を超えない範囲内において政令で定める日"
        r"（以下「施行日」という。）から施行する。ただし、(.+)", initial["text"])
    paired = {row["anchor"]: row for row in rows}
    command, substitute = paired[cal["command"]], paired[cal["replacement"]]
    revised = re.fullmatch(rf"ただし、附則第({NUM})条第{NUM}項から第{NUM}項までの規定は、"
                           r"会社法（平成十七年法律第八十六号）の施行の日から施行する。", substitute["text"])
    if (marker["text"] != "（施行期日）" or statement is None or revised is None
            or command["text"] != "附則第一条ただし書を次のように改める。"
            or substitute["paragraph"] != command["paragraph"] + 1):
        raise ValueError("The parent commencement rule or the replacement of its proviso differs")
    _lead, separator, selectors = statement[2].partition("第四条から第七条までの規定、")
    if not separator or not selectors.startswith("附則第三条から第二十九条まで、"):
        raise ValueError("Cannot isolate the original supplementary commencement selectors")
    references, intervals = address_set(without_quotes(selectors.partition("は、公布の日")[0]))
    old = {"articles": references, "ranges": intervals}
    target = cal["parent_supplement"]
    new = {"articles": [[int(number(revised[1]))]], "ranges": []}
    if any(dependency_reaches({"supplement": scope}, "supplement", [target]) for scope in (old, new)):
        raise ValueError("A replacement commencement exception may reach the reviewed parent clause")
    deadline = add_months(date.fromisoformat(published), 12 * int(number(statement[1]))).isoformat()
    return {"original": initial, "command": command, "replacement": substitute,
            "old_exception_scope": old, "new_exception_scope": new, "supplement": target,
            "statutory_latest": deadline, "exact_commencement": "unverified"}


def transitional_annex(rows, parent_document, spec):
    """Replay the selected paragraph of the Urban Renaissance Agency Act."""
    surface_item = spec["transition"]
    anchor = surface_item["directive"]
    directive, = [row for row in rows[1:] if row["anchor"] == anchor]
    parent_paragraph = paragraph(parent_document, surface_item["original"])
    match = re.fullmatch(rf"附則第二十六条第({NUM})項中(.*)", directive["text"])
    paragraph_num = surface_item["paragraph"]
    if match is None or int(number(match[1])) != paragraph_num:
        raise ValueError("The reviewed amendment no longer identifies Article 26")
    if paragraph_num == 1:
        expected_start = "第二十六条　"
        if any("地方自治法" in row["text"] for row in rows[1:]):
            raise ValueError("The amending region adds an unbound Local Autonomy Act reference")
    else:
        expected_start = "２　"
        if [row["anchor"] for row in rows[1:] if "地方自治法" in row["text"]] != [anchor]:
            raise ValueError("Unexpected Local Autonomy Act references in the amending region")
    law_ref = "地方自治法別表第一"
    original = parent_paragraph["text"]
    if not original.startswith(expected_start) or original.count(law_ref) != 1:
        raise ValueError("The parent transitional paragraph is no longer confined to the first annex")
    pairs, remainder = replacement_pairs(match[2])
    after, edits = textual_edits(original, pairs)
    if remainder == "改め、同項後段を削る。":
        split = "。この場合において、"
        if after.count(split) != 1:
            raise ValueError("Cannot uniquely identify the later sentence of the transitional paragraph")
        after, deletion = textual_edits(after, [(split[1:] + after.split(split, 1)[1], "")])
        edits.extend(deletion)
    elif remainder != "改める。":
        raise ValueError("Unknown operation on the transitional paragraph")
    if after.count(law_ref) != 1 or after.count("地方自治法") != 1:
        raise ValueError("An altered Local Autonomy Act reference leaves the first annex")
    return {"parent_article": [26, paragraph_num], "directive": directive, "source": parent_paragraph,
            "edits": edits, "output": after, "refers_to": law_ref,
            "preserved_version_before": "改正前の地方自治法" in original,
            "preserved_version_after": "改正前の地方自治法" in after}


def lay_judge_renumbering(root, entries, *, offline):
    later = entries[LAY_JUDGES_RENUMBERING]
    original = entries[LAY_JUDGES]
    event = later["record"]["ndl_event"]
    note = original["record"]["ndl_event"]["note"]
    if (event["relation"] != "改正附則への改正" or note_clauses(event["note"]) != [("main", "条", 1)]
            or "平成一九年五月三〇日号外法律六〇号一条" not in note):
        raise ValueError("The lay judge catalogue cross-reference differs")
    document, publication = book(root, later, offline=offline)
    opening = paragraph(document, "CA00003")
    required = ("第一条　裁判員の参加する刑事裁判に関する法律"
                "（平成十六年法律第六十三号）の一部を次のように改正する。")
    directives, first, stop = source_paragraphs(document, "CA00178", "CB00182")
    mapping = re.fullmatch(rf"附則第六条を附則第七条とし、附則第({NUM})条を附則第({NUM})条とし、"
                           r"附則第四条の次に次の一条を加える。", directives[0]["text"])
    if (opening["text"] != required or mapping is None or mapping.groups() != ("五", "六") or len(directives) != 4
            or directives[1]["text"] != "（調整規定）"
            or not directives[2]["text"].startswith("第五条　この法律の施行の日")
            or any("地方自治法" in line["text"] for line in directives[1:])):
        raise ValueError("The later instruction is not the reviewed renumbering and coordination clause")
    preceding = document.paragraphs[document.at("CA00003") + 1:first]
    if any(re.match(r"^附則(?:第五条|第四条から)", printed(text)) for _key, text in preceding):
        raise ValueError("An earlier directive may also amend the original provision")
    before, after = mapping.groups()
    return {"publication": publication, "opening": opening, "directives": directives,
            "boundary": paragraph(document, stop), "parent": original["house"], "before": int(number(before)),
            "after": int(number(after))}


def cohort(history):
    if history["law"] != LAW:
        raise ValueError("Unexpected edition history")
    rows = [r for r in history["amendments"] if AMEND_START <= r["record"]["earliest_label"] <= QUERY]
    if len({r["ndl_id"] for r in rows}) != len(rows):
        raise ValueError("The promulgation cohort repeats an amendment")
    return rows


def bound_document(root, entry, *, offline):
    document, source = book(root, entry, offline=offline)
    raw = (root / source["archive"]).read_bytes()
    if sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("House bytes changed during alternate layout verification")
    expanded = EnactedLaw(raw, expanded_layout=True, unstyled_legal_paragraphs=True)
    if expanded.paragraphs == document.paragraphs:
        return document, []
    base = set(document.paragraphs)
    additions = [paragraph(expanded, i) for i, row in enumerate(expanded.paragraphs) if row not in base]
    return expanded, additions


def reviewed_projection(root, document, row, entries, recipe, *, renumbering, offline, ancestors=()):
    identifier = row["ndl_id"]
    if identifier in ancestors:
        raise ValueError("Circular amendment review dependency")
    manual = recipe.get(identifier)
    dependency = None
    if manual and "dependency" in manual:
        spec = manual["dependency"]
        parent = entries.get(spec["parent"])
        if parent is None:
            raise ValueError("Amendment dependency leaves the pinned inventory")
        parent_document, _ = bound_document(root, parent, offline=offline)
        parent_scope = reviewed_projection(root, parent_document, parent, entries, recipe,
                                           renumbering=renumbering, offline=offline,
                                           ancestors=(*ancestors, identifier))
        dependency = bound_dependency(document, row, parent_document, parent, spec, parent_scope)
        if not manual.get("regions"):
            if [tuple(dependency["child_coordinate"])] != note_clauses(row["record"]["ndl_event"]["note"]):
                raise ValueError("An indirect-only review leaves catalogue coordinates unmatched")
            return {"kind": "dependency-only", "articles": [], "ranges": [], "global": [],
                    "dependency": dependency}
    projection = historical_footprint(document, row, manual,
                                      renumbering=renumbering if identifier == LAY_JUDGES else None,
                                      dependency=dependency)
    if dependency:
        projection["dependency"] = dependency
    return projection


def supplement_chain(root, document, row, entries, recipe, *, original, renumbering, offline):
    review = recipe[row["ndl_id"]]["supplement_chain"]
    parents = {}
    for identifier in review["indexed_parents"]:
        parent = entries[identifier]
        parent_document, _ = bound_document(root, parent, offline=offline)
        footprint = reviewed_projection(root, parent_document, parent, entries, recipe,
                                        renumbering=renumbering, offline=offline)
        if reaches(footprint) or any(pair["old"] in original["text"] for pair in footprint["global"]):
            raise ValueError("A parent amendment may affect the watched article")
        protected = note_clauses(parent["record"]["ndl_event"]["note"])
        if not protected or any(unit != "条" for _area, unit, _num in protected):
            raise ValueError("The parent amendments lack a complete numbered catalogue entry")
        parents[identifier] = (parent_document,
                               {"publication": parent["house"], "title": parent["house"]["page_title"],
                                "law_number": parent["record"]["law_number"]},
                               [(area, [n]) for area, _unit, n in protected])
    return review_decentralization_amendment(root, document, row, review, parents, offline=offline)


def compare_supplement_entry(root, original, row, document, *, offline):
    """Compare the e-Gov-retained supplementary extract with the House publication."""
    if row["record"]["ndl_event"] is not None or row["record"]["inventory_status"] != "egov-only":
        raise ValueError("The supplementary extraction audit expects an e-Gov-only record")
    matches = [paragraph(document, i) for i, (_anchor, text) in enumerate(document.paragraphs)
               if re.fullmatch(r"第一条　この法律は、公布の日から施行する。", printed(text))]
    if len(matches) != 1:
        raise ValueError("The enactment must have a unique first commencement clause")
    commencement = matches[0]
    number_key = row["record"]["law_number"]
    editions = []
    for comparator in original["comparisons"]:
        raw, metadata = xml_record(root, comparator["xml"], offline=offline)
        extracted = xml_supplements(raw)[number_key]
        path = extracted["path"]
        recorded = row["supplements"][metadata["revision"]]
        _, nodes, sentences = independent(raw)
        articles = [(p, node) for p, node in nodes.items() if p.startswith(path + "/") and node[0] == "Article"]
        lines = [(p, text) for p, text in sentences.items() if p.startswith(path + "/")]
        if (recorded["path"] != path or not extracted["extract"] or len(articles) != 1
                or articles[0][1] != ("Article", "1", 0, 0, 0)
                or len(lines) != 1 or commencement["text"] != "第一条　" + lines[0][1]):
            raise ValueError("The retained XML supplement is not the isolated House commencement clause")
        editions.append({"xml": metadata, "source_path": path, "sentence_path": lines[0][0], "text": lines[0][1],
                         "article": articles[0][0], "status": "commencement-extract"})
    return {"house": row["house"], "commencement": commencement, "editions": editions,
            "legal_effect_of_indirect_amendments": "unverified"}


def evaluate(root, history, recipe, *, offline):
    citations = [c for c in history["citations"] if c["asof"] == QUERY and c["address"] == ["2", "9", "1"]
                 and c["law_candidates"] == [LAW]]
    cite, = citations
    xml_record(root, {"revision": cite["revision"], "sha256": cite["source_sha256"]}, offline=offline)
    verify_source_spans(root, citations, explicit_addresses=True)
    rows = cohort(history)
    entries = {r["ndl_id"]: r for r in rows}
    if set(recipe) - (entries.keys() - {INAUGURAL}):
        raise ValueError("The review recipe includes a document outside the target interval")
    original = introduction(root, history, entries[INAUGURAL],
                            book(root, entries[INAUGURAL], offline=offline)[0], offline=offline)
    followup = inaugural_followup(root, entries, offline=offline)
    renumbering = lay_judge_renumbering(root, entries, offline=offline)
    results = []
    for identifier, row in entries.items():
        publication = row["house"]
        result = {"id": identifier, "record": row["record"], "publication": publication}
        if identifier == INAUGURAL:
            result["status"] = "introducing-act-reviewed-at-definition"
        elif identifier == LAY_JUDGES_RENUMBERING and LAY_JUDGES in recipe:
            result.update(status="selected-indirect-renumbering-reviewed", transition=renumbering)
        else:
            document, additions = bound_document(root, row, offline=offline)
            if additions:
                result["unstyled_source_paragraphs"] = additions
            if recipe.get(identifier, {}).get("supplement_chain"):
                result["retained_supplement"] = compare_supplement_entry(root, original, row, document, offline=offline)
                result.update(status="encoded-scope-excludes-item",
                              projection=supplement_chain(root, document, row, entries, recipe,
                                                          original=original, renumbering=renumbering, offline=offline))
                results.append(result)
                continue
            try:
                projected = reviewed_projection(root, document, row, entries, recipe,
                                                renumbering=renumbering, offline=offline)
            except ValueError as exc:
                if identifier in recipe:
                    raise ValueError(f"Reviewed amendment {identifier}: {exc}") from exc
                result.update(status="unresolved", reason=str(exc), candidate_scope=row["scope"])
                if row["record"]["inventory_status"] == "egov-only":
                    result["retained_supplement"] = compare_supplement_entry(root, original, row, document, offline=offline)
            else:
                clear = not reaches(projected) and all(pair["old"] not in original["text"]
                                                      for pair in projected["global"])
                result.update(status="encoded-scope-excludes-item" if clear else "possible-effect",
                              projection=projected)
        results.append(result)
    return {"law": LAW, "provision": ["2", "9", "1"], "citation": cite, "introduction": original,
            "cross_indexed_inaugural_followup": followup,
            "promulgation_interval": [AMEND_START, QUERY], "expected": list(entries), "publications": results,
            "counts": dict(Counter(row["status"] for row in results)),
            "proof_scope": "Proofs check encoded amendment footprints and independent source comparators.",
            "unverified": ["citation-date-text", "legal-applicability", "pre-interval-deferred-amendments",
                           "indirect-amending-effects-outside-reviewed-blocks",
                           "commencement-order-for-unresolved-or-possibly-affecting-amendments"]}


def generate(report):
    header = ("import JPVerify.ArticleTextHistory\nopen JPVerify.ArticleTextHistory\n"
              + f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    bindings, sections = {}, []

    def certificate(source, proposition, proof="rfl"):
        key = sha256(json_bytes(source)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate definition certificate source")
        bindings[key] = source
        sections.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    def array(values):
        return lean_list(values, str)

    def lean_scope(data):
        ranges = lean_list(data["ranges"], lambda pair: f"({array(pair[0])}, {array(pair[1])})")
        return f"⟨{lean_list(data['articles'], array)}, {ranges}⟩"

    def lean_act_scope(data):
        return f"⟨{lean_scope(data['main'])}, {lean_scope(data['supplement'])}⟩"

    def lean_coordinates(targets):
        return lean_list(targets, lambda target: f"(.{target[0]}, {array(target[1])})")

    def replay(edit):
        terms = lean_list(edit["edits"], lambda change: "Edit.substitute " + " ".join(
            lean_string(change[key]) for key in ("left", "old", "new", "right")))
        return (f"{terms}.foldlM (fun text op => op.execute text) "
                f"(some {lean_string(edit['source']['text'])}) = some (some {lean_string(edit['output'])})")

    original = report["introduction"]
    source = {"house_sha256": original["publication"]["sha256"], "anchor": original["original"]["anchor"]}
    sections.append(f"private def enacted : String := {lean_string(original['text'])}")
    edited_number = original["enacted_paragraph_number"]
    certificate({**source, "kind": "insertion-and-deletion-renumbering", "insertion": original["insertion"],
                 "deletion": original["deletion"]},
                f"(11 + 2 - ([3, 8, 9, 10] : List Nat).length : Nat) = {edited_number}")
    onset = date.fromisoformat(original["general_commencement"]).toordinal()
    day = date.fromisoformat(report["citation"]["asof"]).toordinal()
    certificate({**source, "kind": "general-commencement-before-citation", "date": report["citation"]["asof"],
                 "commencement": original["commencement_scope"][0]},
                f"({onset} : Nat) < {day}", "by decide")
    exceptions = lean_list(original["commencement_exception_articles"], array)
    certificate({**source, "kind": "projected-introduction-exception-scope-separate",
                 "commencement_scope": original["commencement_scope"]}, f"Scope.clear ⟨{exceptions}, []⟩ [2] = true")
    for comparison in original["comparisons"]:
        certificate({**source, "kind": "enacted-text-matches-comparator", "xml": comparison["xml"],
                     "path": comparison["path"]}, f"enacted = {lean_string(comparison['text'])}")
    for row in report["publications"]:
        retained = row.get("retained_supplement")
        if retained:
            house = retained["commencement"]
            for edition in retained["editions"]:
                certificate({"kind": "isolated-supplementary-extract-matches-house", "id": row["id"],
                             "house": retained["house"], "house_anchor": house["anchor"], **edition},
                            f"{lean_string(house['text'])} = \"第一条　\" ++ {lean_string(edition['text'])}")
        if row["status"] == "selected-indirect-renumbering-reviewed":
            transition = row["transition"]
            certificate({"kind": "subsequent-supplementary-renumbering", "transition": transition},
                        f"({transition['before']} + 1 : Nat) = {transition['after']}")
            continue
        if row["status"] != "encoded-scope-excludes-item":
            continue
        projection = row["projection"]
        scope = lean_scope(projection)
        binding = {"id": row["id"], "house_sha256": row["publication"]["sha256"],
                   "projection_sha256": sha256(json_bytes(projection)).hexdigest()}
        if projection["kind"] not in {"dependency-only", "egov-supplement-chain"}:
            certificate({**binding, "kind": "projected-main-article-scope-separate"},
                        f"Scope.clear {scope} [2] = true")
        if projection["kind"] == "egov-supplement-chain":
            source_coverage = projection["source_coverage"]
            paragraphs = [*source_coverage["layout_only"],
                          *(n for section in projection["sections"] for n in section["paragraphs"])]
            certificate({**binding, "kind": "complete-multitarget-publication-layout", "layout": source_coverage},
                        f"{array(sorted(paragraphs))} = (List.range {source_coverage['paragraphs']}).map (· + 1)")
            for section in projection["sections"]:
                edge = {**binding, "opening": section["opening"], "parent": section["parent"]}
                if section["protected"]:
                    encoded = lean_act_scope(section["scope"])
                    certificate({**edge, "kind": "multitarget-parent-clause-scope-separate"},
                                f"{lean_coordinates(section['protected'])}.all (ActScope.clear {encoded}) = true")
                for edit in [*section.get("transitions", []), *([section["expiry"]] if "expiry" in section else [])]:
                    reference_check = edit.get("local_autonomy_references_before")
                    consequence = replay(edit)
                    if reference_check is not None:
                        before = lean_list(reference_check, array)
                        after = lean_list(edit["local_autonomy_references_after"], array)
                        consequence = f"({consequence}) ∧ ({before} : List ArticleNumber) = {after}"
                    certificate({**edge, "kind": "multitarget-parent-text-replay",
                                 "source": edit["source"], "directive": edit["directive"]},
                                consequence, "⟨rfl, rfl⟩" if reference_check is not None else "rfl")
        if "catalogue_omissions" in projection:
            def coordinate_value(a):
                return f"({lean_string(a[0])}, {lean_string(a[1])}, {a[2]})"

            noted = lean_list(note_clauses(projection["catalogue_note"]), coordinate_value)
            recorded = lean_list(projection["house_coordinates"], coordinate_value)
            extras = lean_list(projection["catalogue_omissions"], coordinate_value)
            certificate({**binding, "kind": "house-amendment-coordinates-absent-from-catalogue"},
                        f"{recorded}.filter (fun clause => !({noted} : List (String × String × Nat)).contains clause)"
                        f" = {extras}")
        dependency = projection.get("dependency")
        if dependency:
            parent = dependency["parent"]
            parent_scope = dependency["parent_scope"]
            terms = lean_act_scope(parent_scope)
            protected = lean_coordinates(parent["protected"])
            if dependency["kind"] in {"disjoint-parent-clauses", "transitional-annex"}:
                consequence = f"{protected}.all (ActScope.clear {terms}) = true"
            else:
                contacts = lean_coordinates(dependency["contacts"])
                consequence = f"{protected}.filter (fun a => !(ActScope.clear {terms} a)) = {contacts}"
            certificate({**binding, "kind": dependency["kind"], "parent": parent, "anchor": dependency["opening"]},
                        f"({consequence}) ∧ Scope.clear {lean_scope(parent['text_projection'])} [2] = true",
                        "⟨rfl, rfl⟩")
            timing = dependency["commencement"]
            if timing["status"] == "commences-on-parent-promulgation":
                child_day = date.fromisoformat(timing["child_promulgated"]).toordinal()
                parent_day = date.fromisoformat(timing["parent_promulgated"]).toordinal()
                effective = date.fromisoformat(timing["effective"]).toordinal()
                certificate({**binding, "kind": timing["status"], **timing},
                            f"({child_day} : Nat) < {parent_day} ∧ ({parent_day} : Nat) = {effective}", "by decide")
            annex = dependency.get("transitional_annex")
            if annex:
                certificate({**binding, "kind": "transitional-annex-text-replay",
                             "source": annex["source"], "directive": annex["directive"]},
                            replay(annex))
            calendar = dependency.get("parent_commencement")
            if calendar:
                normal = date.fromisoformat(calendar["statutory_latest"]).toordinal()
                address_ = array([calendar["supplement"]])
                certificate({**binding, "kind": "former-and-revised-provisos-exclude-parent-clause",
                             "calendar": calendar},
                            f"Scope.clear {lean_scope(calendar['old_exception_scope'])} {address_} = true ∧ "
                            f"Scope.clear {lean_scope(calendar['new_exception_scope'])} {address_} = true ∧ "
                            f"({normal} : Nat) < {day}", "⟨rfl, rfl, by decide⟩")
        pairs = projection["global"]
        if pairs:
            # Compare the effect of each replacement on code points with the original item.
            # String.replace uses implementation details opaque to reduction in Lean 4.19.
            encoded = lean_list(pairs, lambda pair: f"(({lean_string(pair['old'])}).toList, "
                                                    f"({lean_string(pair['new'])}).toList)")
            certificate({**binding, "kind": "global-substitution-has-no-matching-token", "terms": pairs},
                        f"{encoded}.all (fun pair => !(List.range enacted.length).any "
                        "(fun ix => ((enacted.toList.drop ix).take pair.1.length) == pair.1)) = true")
    status_pairs = [(r["id"], r["status"]) for r in report["publications"]]
    sections.append("private def disposition : List (String × String) := " + lean_list(
        status_pairs, lambda pair: f"({lean_string(pair[0])}, {lean_string(pair[1])})"))
    certificate({"kind": "all-inventory-records-have-dispositions", "interval": report["promulgation_interval"],
                 "inventory": report["expected"]},
                f"disposition.map Prod.fst = {lean_list(report['expected'], lean_string)}")
    return (header + "\n\n" + "\n\n".join(sections) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    historical, review = args.historical.read_bytes(), args.review.read_bytes()
    report = evaluate(args.data, json.loads(historical), json.loads(review), offline=args.offline)
    report["inputs"] = {"history_sha256": sha256(historical).hexdigest(), "review_sha256": sha256(review).hexdigest()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    proof = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                        "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, proof)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The Local Autonomy Act definition evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "LocalGovernmentDefinitionCertificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
