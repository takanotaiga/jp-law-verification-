"""Replay the remaining substantive and typographic variants in the May 2015 cohort."""
import re
import xml.etree.ElementTree as ET

from .article_text_history import ARTICLE, address, paragraph
from .cite import NUM, WIDTH, number
from .dependency_scope import RANGE, WIDE, qualified_opening, reaches, text_outside, textual_edits
from .early_commencement import extract_schedule
from .legacy_egov import capture_time, captures
from .legacy_citation_comparison import JAPAN
from .legacy_location import project, statute_path
from .local_government_definition import note_clauses
from .ndl_history import law_number_key, lookup
from .numbered_article import archive_article
from .shared_legacy_commencement import direct_scope, identity, interval, pinned_rows


AGRICULTURE = "322AC0000000132"
NORINCHUKIN = "413AC0000000093"
SHOKO = "419AC0000000074"
REORGANIZATION = "平成27年法律第63号"
MEDICAL = "平成27年法律第74号"
BANKING = "平成28年法律第62号"
FINANCIAL = "平成25年法律第45号"


def texts(units):
    return {tuple(row["address"]): row["text"] for row in units}


def enactment(sources, law, region):
    document, spec, provenance, record = sources[law]
    rows, boundary = pinned_rows(document, spec[region])
    return document, provenance, record, rows, boundary


def calendar(document, record, rows):
    schedule = extract_schedule(document, record["promulgated"])
    if (schedule.get("reason") or not schedule["general"] or
            rows != [schedule["source"], *(p["source"] for p in schedule["exceptions"])]):
        raise ValueError("The reviewed source does not contain the complete commencement clause")
    return schedule


def after_inventory(root, authority, after, end, sources, expected, *, offline):
    refreshed, = lookup(root, law_number_key(authority["announcement"]), offline=offline)["matches"]

    def selected(record):
        return {event["related_ndl_id"]: event for event in record["events"]
                if event["promulgated"] and after < event["promulgated"] <= end}

    actual = selected(refreshed)
    identifiers = {sources[law][3]["ndl_id"] for law in expected}
    if refreshed["ndl_id"] != authority["ndl_id"] or set(actual) != identifiers or actual != selected(authority):
        raise ValueError("The independently acquired post-bracket catalogue differs from the replay inventory")
    return {"after": after, "through": end, "sources": refreshed["sources"], "events": {
        law: actual[sources[law][3]["ndl_id"]] for law in expected}}


def retained_scope(rows, target):
    result = direct_scope(rows, {})
    if result["scope"] is None or reaches(result["scope"], "main", target):
        raise ValueError(f"The remaining amendment footprint may reach Article {target}")
    return result["scope"]


def directive(sources, law, region, authority, expected_clause):
    _, publication, record, rows, boundary = enactment(sources, law, region)
    if qualified_opening(rows[0], authority["title"], law_number_key(authority["announcement"])) != expected_clause:
        raise ValueError("The original amending clause targets a different statute")
    return publication, record, rows, boundary


def apply_edits(before, after, commands):
    initial, result = texts(before), texts(after)
    if list(initial) != list(result):
        raise ValueError("A text substitution cannot amend legal numbering or structure")
    updated = dict(initial)
    changes = []
    for addr, pairs in commands.items():
        changed, operations = textual_edits(initial[addr], pairs)
        updated[addr] = changed
        changes.append({"address": addr, "before": initial[addr], "after": changed, "edits": operations})
    if updated != result:
        raise ValueError("The promulgated substitutions do not reproduce the complete comparator article")
    return changes


def agriculture_links(sources, events, authority):
    _, _, _, relay, boundary = enactment(sources, REORGANIZATION, "civil_relay")
    _, _, _, med_rows, med_end = enactment(sources, REORGANIZATION, "medical_relay")
    civil = relay[1:]
    if (not relay[0]["text"].startswith("第百十二条　民法の一部を改正する法律の施行に伴う関係法律の整備等に関する法律") or
            not civil[0]["text"].startswith("第二百三十九条のうち、農業協同組合法第十一条の十一第四項") or
            not med_rows[0]["text"].startswith("第百十三条　医療法の一部を改正する法律") or
            [row["anchor"] for row in med_rows[3:5]] != ["DA01306", "DA01307"] or
            med_rows[4]["text"] != "第十一条の二　農業協同組合法の一部を次のように改正する。"):
        raise ValueError("The two legislative relays lack their expected published boundaries")
    relay_refs = sorted({address(match[0]) for row in civil for match in ARTICLE.finditer(text_outside(row["text"]))})
    if any(r == (10,) for r in relay_refs):
        raise ValueError("The Civil Code relay may itself reach Agriculture Act Article 10")
    med_scope = retained_scope(med_rows[5:], (10,))
    med_doc, _, med_provenance, med_index = sources[MEDICAL]
    if (med_index["title"] != "医療法の一部を改正する法律" or events[MEDICAL]["related_ndl_id"] != med_index["ndl_id"] or
            "附則一一条の二による改正・註" not in events[MEDICAL]["note"] or not any(
                "附　則" == paragraph(med_doc, i)["text"] for i in range(len(med_doc.paragraphs))) or
            law_number_key(authority["announcement"]) != "昭和22年法律第132号"):
        raise ValueError("The supplementary Medical Care Act addition cannot be traced to the official publications")
    return {"civil_code_relay": {"original": relay, "boundary": boundary, "visible_addresses": relay_refs},
            "medical_relay": {"original": med_rows, "boundary": med_end, "scope": med_scope,
                              "identified_promulgation": med_provenance}}


def agriculture(root, sources, authority, right, comparison, edition, capture, day, *, offline):
    inventory = after_inventory(root, authority, right["day"], edition["date"], sources,
                                (REORGANIZATION, MEDICAL, BANKING), offline=offline)
    events = inventory["events"]
    publication, record, rows, boundary = directive(sources, REORGANIZATION, "agriculture", authority, 1)
    if note_clauses(events[REORGANIZATION]["note"]) != [("main", "条", 1), ("supplement", "条", 112), ("supplement", "条", 113)]:
        raise ValueError("The Agriculture Act revision contains an unreviewed related clause")
    source = {row["anchor"]: row for row in rows if row["anchor"]}
    command = source["CA00045"]
    structure = [source[key] for key in ("CA00046", "CA00047", "CA00048")]
    if (rows[1]["text"] != "目次を次のように改める。" or source["CA00031"]["text"] != "附則" or
            not structure[0]["text"].endswith("同条を第十条の三とする。") or
            structure[1]["text"] != "第十条の次に次の一条を加える。" or not structure[2]["text"].startswith("第十条の二　")):
        raise ValueError("The new branch of Article 10 must follow and preserve the existing article address")
    # Check the complete set of Article 10 commands after the replacement table of contents.
    for row in rows[source["CA00031"]["paragraph"] - rows[0]["paragraph"] + 1:]:
        outside = text_outside(row["text"])
        lead = ARTICLE.match(outside)
        if (WIDE.match(outside) or any(address(r[1]) <= (10,) <= address(r[2]) for r in RANGE.finditer(outside)) or
                (lead and address(lead[0]) == (10,) and row not in [command, structure[1]])):
            raise ValueError(f"Unreviewed rewrite of Agriculture Act Article 10 at {row['anchor']}")
    syntax = re.fullmatch(
        r'第十条第([一二三四五六七八九十]+)項第([一二三四五六七八九十]+)号中「([^」]+)」を「([^」]+)」に改め、'
        r'同項第([一二三四五六七八九十]+)号中「([^」]+)」を「([^」]+)」に改め、'
        r'同条第([一二三四五六七八九十]+)項第([一二三四五六七八九十]+)号中「([^」]+)」を「([^」]+)」に改め、'
        r'同条第([一二三四五六七八九十]+)項第([一二三四五六七八九十]+)号中「([^」]+)」を「([^」]+)」に改める。',
        command["text"])
    if not syntax:
        raise ValueError("An Agriculture Act substitution or its relative address is unsupported")
    operands = {(number(syntax[i]), number(syntax[j])): [(syntax[old], syntax[new])]
                for i, j, old, new in ((1, 2, 3, 4), (1, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15))}
    changes = apply_edits(right["units"], comparison, operands)
    doc, _, _, schedule, _ = enactment(sources, REORGANIZATION, "calendar")
    enacted = calendar(doc, record, schedule)
    fixed = interval(enacted["general"])
    for phase in enacted["exceptions"]:
        if not phase["selector"].startswith("附則") or re.search(r"第一条(?:中|の規定)", phase["selector"]):
            raise ValueError("An early phase may include the Agriculture Act main amendment")
    followup = agriculture_links(sources, events, authority)
    late_src, late_record, later_rows, late_boundary = directive(sources, BANKING, "agriculture", authority, 2)
    later_doc, _, _, later_calendar, _ = enactment(sources, BANKING, "calendar")
    last_schedule = calendar(later_doc, late_record, later_calendar)
    last_window = interval(last_schedule["general"])
    if law_number_key(edition["amendment"]) != BANKING or note_clauses(events[BANKING]["note"]) != [("main", "条", 2)]:
        raise ValueError("Unexplained final Agriculture Act XML edition")
    passage = retained_scope(later_rows[1:], (10,))
    html, acquisition = next(captures(root, statute_path(AGRICULTURE), {
        "from": "20150502", "through": "20170401", "captures": [capture]}, offline=offline))
    observed_day = capture_time(acquisition["timestamp"]).astimezone(JAPAN).date().isoformat()
    projection = project(html, authority, ["10", "", ""])
    after_reform = archive_article(projection, "10")
    if (not right["day"] < events[REORGANIZATION]["promulgated"] <= fixed[0] == fixed[1] <= observed_day < edition["date"] or
            last_schedule["exceptions"] or not last_window[0] <= edition["date"] <= last_window[1] or
            texts(after_reform) != texts(comparison)):
        raise ValueError("The independent post-reform archive does not corroborate the Agriculture Act replay")
    return {"phase": "subsequent-enactments", "window": fixed, "changes": changes, "directive": command,
            "neighboring_insertions": structure, "publication": publication, "boundary": boundary, "calendar": enacted,
            "catalogue": inventory, "relays": followup, "later_amendment": {"source": late_src, "scope": passage, "boundary": late_boundary,
                                                                          "calendar": last_schedule, "window": last_window},
            "post_effective_display": {"source": acquisition, "day": observed_day, "units": after_reform}, "citation_day": day}


def norinchukin(root, sources, authority, left, right, comparison, edition, day, *, offline):
    prior_source, prior_record, old_rows, old_end = directive(sources, FINANCIAL, "norinchukin", authority, 19)
    document, _, _, old_calendar, _ = enactment(sources, FINANCIAL, "calendar")
    control = calendar(document, prior_record, old_calendar)
    old_window = interval(control["general"])
    exceptions = control["exceptions"]
    first, second, third = [item["selector"] for item in exceptions]
    first_selection = re.search(r"第十九条のうち農林中央金庫法(.+?)改正規定", first)
    third_selection = re.search(r"第十九条中農林中央金庫法(.+?)改正規定", third)
    if (not first_selection or first_selection[1] != "第五十八条中第五項を第六項とし、第四項の次に一項を加える" or
            not third_selection or third_selection[1] != "第五十八条第一項及び第三項並びに第八十三条第二項の" or
            "第十九条" in second.partition("並びに附則")[0] or
            any("第五十四条" in selector for selector in (first, second, third)) or
            not left["day"] < old_window[0] <= old_window[1] <= day <= right["day"]):
        raise ValueError("The complete staged commencement does not bound the Article 54 change before citation")
    target = ("4", "10_2")
    amend, = [i for i, row in enumerate(old_rows) if row["text"] == "第五十四条第四項第十号の二を次のように改める。"]
    operative, inserted = old_rows[amend:amend + 2]
    label, separator, replacement = inserted["text"].partition("　")
    if not separator or label != "十の二" or not replacement:
        raise ValueError("The published replacement item's own number is not the target number")
    old_residual = retained_scope(old_rows[1:amend] + old_rows[amend + 2:], (54,))
    older = texts(left["units"])[target]
    early_changes = apply_edits(left["units"], right["units"], {target: [(older, replacement)]})
    prior_event, = [r for r in authority["events"] if r["related_ndl_id"] == prior_record["ndl_id"]]
    if prior_event["promulgated"] != prior_record["promulgated"] or note_clauses(prior_event["note"]) != [("main", "条", 19)]:
        raise ValueError("The earlier Act source does not identify the Norinchukin Bank amendment")

    inventory = after_inventory(root, authority, right["day"], edition["date"], sources, (BANKING,), offline=offline)
    late_source, late_record, new_rows, new_end = directive(sources, BANKING, "norinchukin", authority, 8)
    later, = [i for i, row in enumerate(new_rows) if row["text"].startswith("第五十四条第四項第十号中")]
    digital = new_rows[later]
    edits = re.fullmatch(r'第五十四条第四項第十号中「([^」]+)」を削り、「([^」]+)」を「([^」]+)」に改める。', digital["text"])
    if (not edits or note_clauses(inventory["events"][BANKING]["note"]) != [("main", "条", 8)] or
            law_number_key(edition["amendment"]) != BANKING):
        raise ValueError("The later source does not isolate the Norinchukin Bank Act amendment")
    late_doc, _, _, late_calendar, _ = enactment(sources, BANKING, "calendar")
    late_schedule = calendar(late_doc, late_record, late_calendar)
    late_window = interval(late_schedule["general"])
    if late_schedule["exceptions"] or not right["day"] < late_window[0] <= edition["date"] <= late_window[1]:
        raise ValueError("The e-Gov edition is outside the published date window for the later changes")
    late_residual = retained_scope(new_rows[1:later] + new_rows[later + 1:], (54,))
    late_changes = apply_edits(right["units"], comparison, {("4", "10"): [(edits[1], ""), (edits[2], edits[3])]})
    return {"early": {"phase": "commenced-by-citation", "window": old_window, "changes": early_changes,
                      "publication": prior_source, "catalogue": prior_event, "boundary": old_end,
                      "calendar": control, "directive": operative, "replacement": inserted, "residual_scope": old_residual},
            "late": {"phase": "subsequent-enactments", "window": [edition["date"], edition["date"]], "changes": late_changes,
                     "publication": late_source, "catalogue": inventory, "boundary": new_end, "calendar": late_schedule,
                     "directive": digital, "residual_scope": late_residual}}


def xml_title(raw, path, address_):
    doc = ET.fromstring(raw)
    law = doc if doc.tag == "Law" else doc.find(".//Law")
    cursor = law
    for step in path.removeprefix("/Law[1]/").split("/"):
        tag, index = re.fullmatch(r"([A-Za-z0-9]+)\[(\d+)\]", step).groups()
        cursor = cursor.findall(tag)[int(index) - 1]
    if cursor.tag != "Subitem2" or cursor.attrib.get("Num") != address_[-1]:
        raise ValueError("The XML orthographic witness is not the identified level-two subitem")
    return cursor.findtext("Subitem2Title")


def orthography(right, comparator, raw, differences):
    difference, = differences
    one, two = difference["left"], difference["right"]
    wide, = re.findall(r"（([０-９]+)）(?=の)", one)
    compact = wide.translate(WIDTH)
    if (not re.fullmatch(r"[1-9][0-9]*", compact) or one.count(f"（{wide}）") != 1 or
            one.replace(f"（{wide}）", f"（{compact}）", 1) != two or len(difference["address"]) != 4):
        raise ValueError("The discrepancy is not a single decimal reference written in the other character width")
    reference = (*difference["address"][:-1], compact)
    if int(reference[-1]) >= int(difference["address"][-1]):
        raise ValueError("The adjudicated reference must refer to an earlier sibling")
    legacy, = [row for row in right["units"] if tuple(row["address"]) == reference]
    xml, = [row for row in comparator if tuple(row["address"]) == reference]
    xml_label = xml_title(raw, xml["path"], reference)
    xml_digits = re.fullmatch(r"[（(]([0-9０-９]+)[）)]", xml_label or "")
    if (legacy["label"] != f"（{wide}）" or not xml_digits or xml_digits[1].translate(WIDTH) != compact or
            legacy["text"] != xml["text"] or not legacy["text"].startswith("元本の償還について")):
        raise ValueError("The characters must identify the same numbered sibling and substantive text")
    text, changes = textual_edits(one, [(f"（{wide}）", f"（{compact}）")])
    return {"phase": "verified-decimal-reference-width", "referred_address": reference, "reference_num": int(compact),
            "legacy_label": legacy["label"], "xml_label": xml_label, "xml_path": xml["path"],
            "legacy_ref_text": legacy["text"], "xml_ref_text": xml["text"],
            "changes": [{"address": difference["address"], "before": one, "after": text, "edits": changes}]}


def publications(root, spec, *, offline):
    output = {}
    for law, row in spec["publications"].items():
        document, evidence, record = identity(root, law, row["house"], offline)
        output[law] = (document, row, evidence, record)
    return output


def resolve(root, law, authority, spec, sources, views, comparator, raw, edition, differences, day, *, offline):
    if law == AGRICULTURE:
        return {"late": agriculture(root, sources, authority, views["after"], comparator, edition,
                                    spec["agricultural_capture"], day, offline=offline)}
    if law == NORINCHUKIN:
        return norinchukin(root, sources, authority, views["before"], views["after"], comparator, edition, day, offline=offline)
    if law == SHOKO:
        return {"width": orthography(views["after"], comparator, raw, differences["later_xml"])}
    return {}
