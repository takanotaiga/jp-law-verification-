"""Verify source-bound changes to calendars and coordinates of earlier amending Acts."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_inventory import LEGAL_DATE, general_date
from .article_text_history import load_publication, paragraph
from .cite import NUM, number
from .dated_enactment import xml_record
from .early_commencement import day_window, selected_window
from .index import visible
from .local_government_definition import LAW, bound_document, note_clauses, project_legacy, reaches
from .local_government_transition import direct_region
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.AmendmentCalendarCertificates"
LOCAL_NUMBER = "昭和22年法律第67号"
SUPPLEMENT_SHIFT = re.compile(
    rf"附則(?:中)?第({NUM})条を(?:附則)?第({NUM})条とし、(?:附則)?第({NUM})条から(?:附則)?第({NUM})条までを"
    rf"一条ずつ繰り下げ、(?:附則)?第({NUM})条の次に次の一条を加える。"
)
REPLACEMENT = re.compile(r"附則第一条中「([^」]+)」を「([^」]+)」に改め、"
                         r"同条ただし書中「([^」]+)」を「([^」]+)」に改める。")
PARAGRAPH = re.compile(r"([0-9０-９]+)　(.+)")
RETROACTIVE = re.compile(
    rf"この法律は、({LEGAL_DATE})から施行する。但し、附則第({NUM})項の規定は、({LEGAL_DATE})から適用する。"
)
EXTRACT_CLAUSE = re.compile(rf"但し、附則第({NUM})項の規定は、({LEGAL_DATE})から適用する。")
IIIF_PAGE = re.compile(r"https://dl\.ndl\.go\.jp/api/iiif/(\d+)/R(\d{7})/full/1800,/0/default\.jpg")


def archived_act(root, spec, inventory, *, offline):
    result = lookup(root, spec["law_number"], offline=offline)
    matches = result["matches"]
    if len(matches) != 1 or matches[0]["ndl_id"] != spec["id"] or not matches[0]["promulgated"]:
        raise ValueError("The National Diet Library did not identify one exact law")
    index = matches[0]
    entry = inventory.get(spec["id"])
    if entry:
        publication = entry["house"]
        if index["promulgated"] != entry["record"]["earliest_label"]:
            raise ValueError("The selected publication date contradicts the inventory")
        document, _ = bound_document(root, entry, offline=offline)
    else:
        document, publication = load_publication(root, spec["publication"], spec["id"], offline=offline)
    return document, {"id": spec["id"], "law_number": spec["law_number"], "title": index["title"],
                      "promulgated": index["promulgated"], "catalogue": index["sources"],
                      "publication": publication}


def replace_once(text, old, new):
    if not old or text.count(old) != 1:
        raise ValueError("The replacement needs one exact occurrence")
    return text.replace(old, new, 1)


def parse_shift(text):
    match = SUPPLEMENT_SHIFT.fullmatch(text)
    if not match:
        raise ValueError("Unsupported supplementary renumbering")
    last, moved, first, before_last, prior = [int(number(part)) for part in match.groups()]
    if not (0 < prior == first - 1 and first <= before_last == last - 1 and moved == last + 1):
        raise ValueError("The referenced article shift and inserted position disagree")
    return {"first": first, "last": last, "step": 1}


def fixed_window(day):
    return {"earliest": day, "latest": day}


def next_year(window):
    return {k: date(date.fromisoformat(d).year + 1, 1, 1).isoformat() for k, d in window.items()
            if k in ("earliest", "latest")}


def linked_law(fragment, source):
    match = re.fullmatch(re.escape(source["title"]) + r"（([^）]+)）(.+)", fragment)
    if not match or law_number_key(match[1]) != source["law_number"]:
        raise ValueError("The calendar links to a different source law")
    return match[2]


def supplied_part(text, digest):
    if sha256(text.encode()).hexdigest() != digest:
        raise ValueError("A reviewed clause no longer matches its source")
    return text


def election_schedule(document, changer, update, spec, *, nested):
    start = document.at(spec["schedule"])
    stop = document.at(spec["schedule_stop"])
    lines = [paragraph(document, i) for i in range(start, stop)]
    printed = supplied_part("".join(line["text"] for line in lines), spec["schedule_sha256"])
    if not printed.startswith("第一条　この法律は、") or printed.count("ただし、") != 1:
        raise ValueError("The supplementary calendar is missing its general clause or proviso")
    after = printed.removeprefix("第一条　")
    if nested:
        change = re.fullmatch(r"附則第一条中「([^」]+)」の下に「(.+)」を加える。", update["text"])
        if not change:
            raise ValueError("Unsupported insertion in the commencement proviso")
        after = replace_once(after, change[1], change[1] + change[2])
    else:
        change = REPLACEMENT.fullmatch(update["text"])
        if not change:
            raise ValueError("Unsupported commencement substitution")
        general, proviso = after.split("ただし、")
        after = replace_once(general, change[1], change[2]) + "ただし、" + replace_once(proviso, change[3], change[4])
    main, proviso = after.split("ただし、")
    term = main.removeprefix("この法律は、").removesuffix("から施行する。")
    reference = linked_law(term, changer)
    return {"original": lines, "amendment": update, "general": main, "exception_after": proviso}, reference


def concordance(history, entry, general):
    """Use every edition in the validated upstream evidence to cross-check the general sentence."""
    locations = entry["supplements"]
    editions = {row["xml"]["revision"]: row["xml"] for row in history["editions"]}
    if not locations or locations.keys() != editions.keys():
        raise ValueError("The comparator editions and historical extracts disagree")
    matches = []
    for revision, extract in sorted(locations.items()):
        hits = [line for line in extract["opening_sentences"] if line["text"] == general]
        if len(hits) != 1:
            raise ValueError(f"The general clause differs from the e-Gov edition {revision}")
        xml = editions[revision]
        matches.append({"revision": revision, "url": xml["url"], "sha256": xml["sha256"], "sentence": hits[0]})
    return matches


def election_replay(original_doc, original, change_doc, change, calendar_parent, spec, entry, history):
    if original["id"] == calendar_parent["id"]:
        raise ValueError("A commencement calendar cannot depend on itself")
    update = paragraph(change_doc, spec["update"])
    shift_line = paragraph(change_doc, spec["shift"])
    opening = paragraph(change_doc, spec["change_opening"])
    label = re.search(r"（([^（）]+)）の一部を次のように改正する。$", opening["text"])
    if not label or law_number_key(label[1]) != original["law_number"] or original["title"] not in opening["text"]:
        raise ValueError("The later Act does not identify the original amendment")
    nested = calendar_parent["id"] != change["id"]
    change_start = paragraph(change_doc, spec["change_schedule"])
    if nested:
        change_date = general_date(change_start["text"], change["promulgated"])
    else:
        split = "この法律中、第一条の規定は公布の日から、第二条の規定は"
        base = change_start["text"]
        if not base.startswith(split) or not base.endswith("政令で定める日から施行する。"):
            raise ValueError("The first and second articles of the later Act are not separately dated")
        change_date = fixed_window(change["promulgated"])
    if not change_date or change_date["earliest"] != change_date["latest"]:
        raise ValueError("The amending operation is not independently dated")
    if not change_doc.at(opening["anchor"]) < change_doc.at(update["anchor"]) < change_doc.at(shift_line["anchor"]) < change_doc.at(change_start["anchor"]):
        raise ValueError("The later amendment's source anchors are out of order")
    if not nested:
        stop = paragraph(change_doc, spec["change_stop"])
        if not change_doc.at(shift_line["anchor"]) < change_doc.at(stop["anchor"]) < change_doc.at(change_start["anchor"]) or not stop["text"].startswith("第二条　"):
            raise ValueError("The renumbering and replacement must belong to the immediately effective Article 1")
    shift = parse_shift(shift_line["text"])
    schedule, reference = election_schedule(original_doc, calendar_parent["source"], update, spec, nested=nested)
    if nested:
        if reference != "の施行の日の属する年の翌年の一月一日":
            raise ValueError("Unsupported dependent calendar")
        general_window = next_year(calendar_parent["window"])
    else:
        if reference != "の公布の日から起算して一月を経過した日":
            raise ValueError("Unsupported delay from promulgation")
        general_window, application = day_window(f"この法律は、{reference.removeprefix('の')}から施行する。",
                                                 change["promulgated"])
        if not general_window or application:
            raise ValueError("The reviewed delay could not be parsed")
    location, clause, boundary, start, stop = direct_region(original_doc, *spec["target"], None)
    if not location[0] or shift["first"] > location[1] or location[1] > shift["last"]:
        raise ValueError("The Local Autonomy Act clause is outside the verified supplementary shift")
    moved = location[1] + shift["step"]
    note = entry["record"]["ndl_event"]["note"]
    if note_clauses(note) != [("supplement", "条", moved)] or "註" not in note:
        raise ValueError("NDL catalogue does not support the projected position of the target")
    # The human scope review is pinned to all original schedule lines. Each later
    # edit is parsed above and may change only the named, independently inspected operands.
    named = [match for match in re.finditer(rf"附則第({NUM})条", schedule["exception_after"])
             if int(number(match[1])) == moved]
    judicial = "中最高裁判所裁判官国民審査法"
    if named:
        raise ValueError("The exception may cover the moved Local Autonomy Act amendment")
    if not nested:
        replacement = REPLACEMENT.fullmatch(update["text"])
        label = re.compile(rf"附則第({NUM})条")
        old_label, new_label = label.fullmatch(replacement[3]), label.fullmatch(replacement[4])
        if not old_label or not new_label:
            raise ValueError("The modified exception does not name two numbered articles")
        previous, updated = int(number(old_label[1])), int(number(new_label[1]))
        if (not shift["first"] <= previous <= shift["last"] or previous + shift["step"] != updated
                or schedule["exception_after"].count(replacement[4] + judicial) != 1):
            raise ValueError("The renumbered exception does not identify the separate judicial-review amendment")
    body = [paragraph(original_doc, i) for i in range(start + 1, stop)]
    footprint = project_legacy(body)
    if reaches(footprint):
        raise ValueError("The original clause may change Article 2")
    rules = [{"applies": False, "window": None, "reason": spec["selector_review"]}]
    if not original["promulgated"] <= change_date["latest"] <= general_window["earliest"]:
        raise ValueError("The amending operation was not in effect by the modeled general commencement")
    return {
        "source": original, "later_source": change, "calendar_source_id": calendar_parent["id"],
        "later_effect": {"source": change_start, "window": change_date}, "renumbering": {**shift, "source": shift_line},
        "position": {"promulgated": location[1], "projected": moved, "opening": clause, "catalogue_note": note},
        "target": {"body": body, "boundary": boundary, **footprint},
        "calendar": {**schedule, "general_window": general_window, "rules": rules,
                     "concordance": concordance(history, entry, schedule["general"])},
        "window": selected_window(general_window, rules),
    }


def checked_scan(root, spec, *, offline):
    url = spec["url"]
    match = IIIF_PAGE.fullmatch(url)
    if not match:
        raise ValueError("Expected a National Diet Library scanned gazette page")
    archive = Path("ndl/gazette") / f"{match[1]}-{match[2]}.jpg"
    path = root / archive

    def validate(candidate):
        raw = candidate.read_bytes()
        if not raw.startswith(b"\xff\xd8") or sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("The reviewed gazette page bytes differ")
        return len(raw)

    if not path.exists():
        if offline:
            raise ValueError("The official gazette page is not in the offline archive")
        fetch(url, path, validate)
    return {**spec, "archive": str(archive), "bytes": validate(path)}


def extracted_paragraphs(history, root, identity, *, offline):
    samples = []
    for entry in history["editions"]:
        edition = entry["xml"]
        xml, source = xml_record(root, {k: edition[k] for k in ("revision", "sha256")}, offline=offline)
        supplements = ET.fromstring(xml).findall(".//Law/LawBody/SupplProvision")
        hits = [(pos, elt) for pos, elt in enumerate(supplements, 1)
                if elt.get("AmendLawNum") and law_number_key(elt.get("AmendLawNum")) == identity]
        if len(hits) != 1 or hits[0][1].get("Extract") != "true":
            raise ValueError("The compared e-Gov law lacks one uniquely identified extract")
        pos, extract = hits[0]
        numbered = [(int(p.attrib["Num"]), "".join(visible(s) for s in p.findall("./ParagraphSentence/Sentence")))
                    for p in extract.findall("./Paragraph")]
        if not numbered or [n for n, _ in numbered] != sorted({n for n, _ in numbered}):
            raise ValueError("Expected unique ordered numbers in the extract")
        samples.append({"xml": source, "path": f"/Law[1]/LawBody[1]/SupplProvision[{pos}]",
                        "extract": True, "paragraphs": numbered})
    if not samples or any(sample["paragraphs"] != samples[0]["paragraphs"] for sample in samples):
        raise ValueError("The e-Gov comparison editions disagree")
    return samples


def align_extract(original, extracted, source_ref, extract_ref):
    alignments = []
    for index, text in extracted[1:]:
        matches = [n for n, printed in original.items() if printed == text]
        if len(matches) != 1:
            raise ValueError(f"The extract paragraph {index} has no unique text match")
        alignments.append([matches[0], index])
    offset = source_ref - extract_ref
    if (offset <= 0 or any(before != after + offset for before, after in alignments)
            or not {extract_ref - 1, extract_ref + 1} <= {pair[1] for pair in alignments}
            or extract_ref in dict(extracted) or source_ref not in original):
        raise ValueError("The abridged number cannot be aligned using its adjacent printed clauses")
    return offset, alignments


def retroactive_replay(root, history, docs, spec, *, offline):
    base_doc, base = docs[spec["date_source"]]
    linked_doc, linked = docs[spec["original"]]
    change_doc, change = docs[spec["later"]]
    base_line = paragraph(base_doc, spec["base_schedule"])
    base_match = PARAGRAPH.fullmatch(base_line["text"])
    if not base_match or int(number(base_match[1])) != 1:
        raise ValueError("The referenced Act general commencement paragraph is missing")
    window = general_date(base_match[2], base["promulgated"])
    linked_line = paragraph(linked_doc, spec["original_schedule"])
    if (not window or window["earliest"] != window["latest"] or
            linked_line["text"] != f"この法律は、{base['title']}施行の日から施行する。"
            or linked["promulgated"] != base["promulgated"]):
        raise ValueError("The direct commencement reference is not fully identified")
    schedule = paragraph(change_doc, spec["later_schedule"])
    first = PARAGRAPH.fullmatch(schedule["text"])
    retro = RETROACTIVE.fullmatch(first[2]) if first and int(number(first[1])) == 1 else None
    if not retro:
        raise ValueError("The later source lacks a separately dated application clause")
    original_ref = int(number(retro[2]))
    general, applied = announcement_date(retro[1]), announcement_date(retro[3])
    if not applied < window["earliest"] < change["promulgated"] < general:
        raise ValueError("Application, commencement, and promulgation are out of order")
    original = {}
    for i in range(schedule["paragraph"] - 1, len(change_doc.paragraphs)):
        item = paragraph(change_doc, i)
        result = PARAGRAPH.fullmatch(item["text"])
        if result:
            ordinal = int(number(result[1]))
            if ordinal != len(original) + 1:
                raise ValueError("The numbered paragraphs of the published supplement are not continuous")
            original[ordinal] = result[2]
    extracts = extracted_paragraphs(history, root, change["law_number"], offline=offline)
    printed = extracts[0]["paragraphs"]
    extract_rule = re.search(r"但し、.+", printed[0][1])
    abridged = EXTRACT_CLAUSE.fullmatch(extract_rule[0]) if extract_rule and printed[0][0] == 1 else None
    if not abridged or announcement_date(abridged[2]) != applied or not printed[0][1].startswith(
            f"この法律は、{retro[1]}から施行する。"):
        raise ValueError("The e-Gov extract does not preserve the source dates")
    extract_ref = int(number(abridged[1]))
    offset, pairs = align_extract(original, printed, original_ref, extract_ref)
    target = paragraph(change_doc, spec["later_opening"])
    target_name = re.fullmatch(rf"{re.escape(linked['title'])}（([^）]+)）の一部を次のように改正する。",
                               original[original_ref])
    target_prefix = PARAGRAPH.fullmatch(target["text"])
    if (not target_name or law_number_key(target_name[1]) != linked["law_number"]
            or not target_prefix or int(number(target_prefix[1])) != original_ref
            or target_prefix[2] != original[original_ref]):
        raise ValueError("The reviewed original paragraph is not the named later amendment")
    operation = paragraph(change_doc, spec["later_operation"])
    parsed = re.fullmatch(
        rf"第({NUM})条の規定による地方自治法第({NUM})条及び第({NUM})条の改正規定中「([^」]+)」を「([^」]+)」に改め、「([^」]+)」を削る。",
        operation["text"])
    if not parsed or operation["paragraph"] != target["paragraph"] + 1:
        raise ValueError("The paired replacement and deletion are not linked to the original numbered paragraphs")
    clause, first_article, second_article = [int(number(value)) for value in parsed.groups()[:3]]
    location, opening, boundary, start, stop = direct_region(linked_doc, *spec["original_target"], None)
    expected_title = re.fullmatch(rf"第({NUM})条　地方自治法（([^）]+)）の一部を次のように改正する。", opening["text"])
    if (location != [False, clause] or not expected_title or
            law_number_key(expected_title[2]) != LOCAL_NUMBER):
        raise ValueError("The earlier article does not amend the referenced statute")
    replacements = []
    for article, anchor in zip((first_article, second_article), spec["replaced_articles"], strict=True):
        source = paragraph(linked_doc, anchor)
        heading = re.match(rf"第({NUM})条　", source["text"])
        if not heading or int(number(heading[1])) != article or not start < source["paragraph"] - 1 < stop:
            raise ValueError("An original enactment does not match the replacement's article")
        updated = replace_once(replace_once(source["text"], parsed[4], parsed[5]), parsed[6], "")
        replacements.append({"article": article, "as_promulgated": source, "after_operation": updated})
    scans = [checked_scan(root, page, offline=offline) for page in spec["gazette_pages"]]
    if [page["transcription"] for page in scans] != [
        first[2], target["text"] + operation["text"],
    ]:
        raise ValueError("Reviewed gazette transcriptions differ from the House digital reproduction")
    return {
        "source": linked, "date_source": base, "later_source": change,
        "calendar_reference": linked_line, "date_witness": base_line, "linked_commencement": window["earliest"],
        "later_schedule": schedule, "later_general_commencement": general, "later_application": applied,
        "later_amendment_start": target, "later_amendment_instruction": operation, "text_replacements": replacements,
        "edit": {"before": parsed[4], "after": parsed[5], "delete": parsed[6]},
        "original_clause": opening, "original_boundary": boundary,
        "gazette_scans": scans, "extracted_editions": extracts,
        "paragraph_alignment": {"original_ref": original_ref, "extract_ref": extract_ref, "offset": offset,
                                "matching_present_paragraphs": pairs, "extract_ref_present": False},
    }


def evaluate(root, history, earlier, review, *, offline):
    if history["law"] != LAW or earlier["law"] != LAW:
        raise ValueError("Expected the Local Autonomy Act amendment inventory")
    records = {r["ndl_id"]: r for r in history["amendments"]}
    priority = {r["id"] for r in earlier["records"] if not r["all_own_scheduled_windows_end_before_definition"]
                and r["target_footprint"]["status"] != "projected"}
    docs = {}
    for spec in review["laws"]:
        if spec["id"] in docs:
            raise ValueError("Duplicate archive identity")
        docs[spec["id"]] = archived_act(root, spec, records, offline=offline)
    election = {}
    for spec in review["chronological_amendments"]:
        identity, later, source = spec["original"], spec["later"], spec["calendar_source"]
        if identity in election or identity not in priority or later == identity:
            raise ValueError("Expected a unique previously unverified enactment")
        if source == later:
            parent = {"id": source, "source": docs[source][1]}
        elif source in election:
            parent = {"id": source, "source": docs[source][1], "window": election[source]["window"]}
        else:
            raise ValueError("Calendar dependency is cyclic, unavailable, or out of order")
        original_doc, original = docs[identity]
        later_doc, later_source = docs[later]
        election[identity] = election_replay(original_doc, original, later_doc, later_source, parent,
                                             spec, records[identity], history)
    retro = [retroactive_replay(root, history, docs, spec, offline=offline)
             for spec in review["retroactive_amendments"]]
    covered = set(election) | {r["later_source"]["id"] for r in election.values()}
    for row in retro:
        covered.update((row["source"]["id"], row["later_source"]["id"]))
    return {"law": LAW, "definition": earlier["definition"], "chronological_amendments": election,
            "retroactive_amendments": retro, "priority_ids": sorted(priority),
            "priority_with_new_evidence": sorted(priority & covered),
            "priority_untouched_by_this_audit": sorted(priority - covered),
            "unverified": ["exhaustive-later-authority-search", "comprehensive-footprint-for-the-1950-enactments",
                           "fact-specific-transitional-application", "complete-citation-date-text"]}


def date_key(day):
    return int(date.fromisoformat(day).isoformat().replace("-", ""))


def generate(report):
    bindings, statements = {}, []

    def cert(binding, proposition):
        key = sha256(json_bytes(binding)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate calendar evidence")
        bindings[key] = binding
        statements.append(f"theorem cert_{key} :\n  {proposition} := rfl\n#print axioms cert_{key}")

    def interval(window):
        return f"⟨{date_key(window['earliest'])}, {date_key(window['latest'])}⟩"

    def rule(entry):
        applies = entry["applies"]
        selector = "none" if applies is None else f"(some {str(applies).lower()})"
        return f"⟨{selector}, none⟩"

    chronological = report["chronological_amendments"]
    for law, row in chronological.items():
        scope = {"earlier": row["source"]["publication"], "later": row["later_source"]["publication"]}
        shift, position = row["renumbering"], row["position"]
        cert({**scope, "kind": "renumbering", "source": shift["source"], "target": position["opening"]},
             f"renumber ⟨{shift['first']}, {shift['last']}, {shift['step']}⟩ {position['promulgated']}"
             f" = some {position['projected']}")
        calendar = row["calendar"]
        if row["calendar_source_id"] in chronological:
            parent = chronological[row["calendar_source_id"]]
            cert({**scope, "kind": "first-of-following-calendar-year", "source": calendar["original"],
                  "dependency": parent["calendar"]["amendment"], "upstream": parent["source"]["publication"]},
                 f"nextCalendarYear {interval(parent['window'])} = some {interval(calendar['general_window'])}")
        cert({**scope, "kind": "selected-post-amendment-calendar", "calendar": calendar,
              "target": position["opening"], "later_act_effect": row["later_effect"]},
             f"resolve (some {interval(calendar['general_window'])}) {lean_list(calendar['rules'], rule)}"
             f" = some {interval(row['window'])}")
        end = date_key(report["definition"]["commencement"])
        cert({**scope, "kind": "calendar-change-before-commencement-and-before-definition", "case": law},
             f"(endsBefore {end} (some {interval(row['window'])}) && "
             f"({date_key(row['later_effect']['window']['latest'])} ≤ {date_key(row['window']['earliest'])})) = true")
        target = row["target"]
        articles = lean_list(target["articles"], lambda address: str(address[0]))
        ranges = lean_list(target["ranges"], lambda span: f"({span[0][0]}, {span[1][0]})")
        cert({**scope, "kind": "original-amending-clause-excludes-article-two", "target": position["opening"],
              "body_sha256": sha256(json_bytes(target["body"])).hexdigest()},
             f"JPVerify.AmendmentScope.reaches 2 {articles} {ranges} = false")
    for row in report["retroactive_amendments"]:
        scope = {"earlier": row["source"]["publication"], "later": row["later_source"]["publication"]}
        align = row["paragraph_alignment"]
        pairs = lean_list(align["matching_present_paragraphs"], lambda pair: f"({pair[0]}, {pair[1]})")
        cert({**scope, "kind": "align-abridged-paragraph-number", "source": row["later_schedule"],
              "revisions": [entry["xml"]["revision"] for entry in row["extracted_editions"]]},
             f"originalNumber {align['offset']} {pairs} {align['extract_ref']} = some {align['original_ref']}")
        chronological_order = map(date_key, (row["later_application"], row["linked_commencement"],
                                              row["later_source"]["promulgated"], row["later_general_commencement"]))
        cert({**scope, "kind": "separate-retroactive-application-and-commencement", "source": row["later_schedule"],
              "witness": row["date_witness"], "date_source": row["date_source"]["publication"]},
             "precedingApplication " + " ".join(map(str, chronological_order)) + " = true")
        edit = row["edit"]
        for replacement in row["text_replacements"]:
            original = replacement["as_promulgated"]["text"]
            intermediate = replace_once(original, edit["before"], edit["after"])
            address = f"[{replacement['article']}]"
            operations = []
            for value, old, new in ((original, edit["before"], edit["after"]), (intermediate, edit["delete"], "")):
                before, _, after = value.partition(old)
                terms = ", ".join(map(lean_string, (before, old, new, after)))
                operations.append(f"⟨{address}, {terms}⟩")
            final = lean_string(replacement["after_operation"])
            cert({**scope, "kind": "replay-the-named-text-operations", "article": replacement["article"],
                  "operand": replacement["as_promulgated"], "instruction": row["later_amendment_instruction"]},
                 f"JPVerify.EnactmentReplay.replay {address} {lean_string(original)} "
                 f"[{', '.join(operations)}] = some {final}.toList")
    header = ("import JPVerify.AmendmentCalendar\n"
              "import JPVerify.EnactmentReplay\nimport JPVerify.AmendmentScope\n"
              "open JPVerify.AmendmentCalendar JPVerify.EnactedCommencement\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "earlier", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    payloads = {key: getattr(args, key).read_bytes() for key in ("historical", "earlier", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in payloads.values()), offline=args.offline)
    report["inputs"] = {key: sha256(raw).hexdigest() for key, raw in payloads.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    kernel_paths = ("lean-toolchain", "JPVerify/AmendmentCalendar.lean", "JPVerify/EnactedCommencement.lean",
                    "JPVerify/CommencementSchedule.lean", "JPVerify/EnactmentReplay.lean",
                    "JPVerify/AmendmentScope.lean")
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest()
                                             for path in kernel_paths}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The amendment calendar evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "AmendmentCalendarCertificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, value in artifacts:
            write_atomic(path, value)
    print(f"{len(report['priority_with_new_evidence'])}/{len(report['priority_ids'])} priority records reviewed, "
          f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
