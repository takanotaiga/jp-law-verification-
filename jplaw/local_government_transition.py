"""Audit amendment footprints and deferred commencement for Local Autonomy Act citations."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .amendment_inventory import general_date
from .appendix_scope import SIGNATURE, without_quotes
from .article_text_history import paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import HOUSE_SITE, house_document
from .historical_stability import DIVISION, LEVELS, XML_DIVISIONS
from .index import text_of
from .local_government_history import LAW, LAW_NUMBER, OPENING, PREFIX, RANGE, SHORT_OPENING, TARGETS, address, is_target
from .ndl_history import announcement_date, law_number_key, lookup
from .prove import check, lean_list, lean_string
from .replacement_baseline import catalogue_clauses
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LocalGovernmentTransitionCertificates"
CLAUSE_NUMBER = re.compile(rf"第({NUM})条　")
ARTICLE = re.compile(rf"第{NUM}条(?:の{NUM})*")
NUMBERED_ITEM = re.compile(rf"({NUM})(?:の{NUM})*　")
LIST_INSERT = re.compile(rf"(?:次に|項に)次の({NUM})号を加える。$")
CHAPTER_OPERATION = re.compile(rf"第{NUM}[編章節款目]|同[編章節款目]|本則|目次")
WIDE_OPERATION = re.compile(r"全(?:文|条)|全部を改正|各条|ないし|乃至")
ANNEX = re.compile(r"別表(?:第一|第二)(?:[^。]*)(?:改める|削る|加える)。")
SUPPLEMENT_OPERATION = re.compile(rf"附則第{NUM}条(?:の{NUM})*[^。]*(?:改める|削る|加える)。")
OTHER_HEADING = re.compile(r"（[^）]+の(?:一部改正|一部を改正する法律の一部改正|一部改正に伴う経過措置)）")
CITY_REFORM = "0000132759"
EDUCATION_REFORM = "0000132901"
PARENTS = {"personal-information": "0000132759", "tax-deferral": "0000138956", "tax-revision": "0000138956"}
ASYMMETRIC_QUOTATION = {"DA00142": ("267a0988df82f920188ae8d24e7ee4c848c9496ed56e51b478dc4b82ef811971", (291, 6))}


def book(root, entry, *, offline):
    source = entry["house"]
    document, publication = house_document(root, source["url"], expected=source["sha256"],
                                           offline=offline, expanded_layout=True)
    return document, publication


def cited_days(history):
    return sorted({c["asof"] for c in history["citations"] if c["address"] == ["252_19", "1", ""]})


def lead(text):
    return is_target(OPENING.fullmatch(text)) or SHORT_OPENING.fullmatch(text) is not None


def enclosing_supplement(document, start):
    return any(t == "附　則" and a is not None for a, t in document.paragraphs[:start])


def direct_region(document, first, last, prior_stop):
    start = document.at(first)
    stop = document.at(last) if last else len(document.paragraphs)
    opening = paragraph(document, first)
    next_text = paragraph(document, last) if last else None
    if start + 1 >= stop or not lead(opening["text"]):
        raise ValueError(f"Unexpected amendment region: {first} through {last}")
    if (SHORT_OPENING.fullmatch(opening["text"]) and prior_stop != first and
            (start == 0 or document.paragraphs[start - 1][1] != "（地方自治法の一部改正）")):
        raise ValueError(f"Unqualified amendment opener outside the target heading: {first}")
    if next_text and not (lead(next_text["text"]) or OTHER_HEADING.fullmatch(next_text["text"])
                          or (stop == len(document.paragraphs) - 1 and SIGNATURE.fullmatch(next_text["text"]))
                          or CLAUSE_NUMBER.match(next_text["text"]) and "の一部を次のように改正する。" in next_text["text"]):
        raise ValueError(f"Unexpected amendment region boundary: {last}")
    clause = CLAUSE_NUMBER.match(opening["text"])
    if clause is None:
        raise ValueError(f"Missing numbered amendment clause: {first}")
    return [enclosing_supplement(document, start), int(number(clause[1]))], opening, next_text, start, stop


def list_count(command):
    found = LIST_INSERT.search(command)
    return int(number(found[1])) if found else 0


def address_set(text):
    ranges = [(address(m[1]), address(m[2])) for m in RANGE.finditer(text)]
    if any(lo > hi for lo, hi in ranges):
        raise ValueError("Reversed legislative article range")
    return [list(a) for a in sorted({address(m[0]) for m in ARTICLE.finditer(text)})], [
        [list(lo), list(hi)] for lo, hi in ranges]


def project_body(document, start, stop, *, external_heading=False):
    operations = []
    pending_items, group = 0, None
    for index in range(start, stop):
        anchor, _ = document.paragraphs[index]
        item = paragraph(document, index)
        cell = document.paragraph_cells[index]
        if cell is not None:
            if group is None or not group["table_payload"] or pending_items:
                raise ValueError(f"Unbound annex matrix cell: {index + 1}")
            group["payload"].append({**item, "cell": list(cell)})
            continue
        literal = item["text"]
        if pending_items:
            if not NUMBERED_ITEM.match(literal) or group is None:
                raise ValueError(f"Incomplete annex item payload at {index + 1}")
            group["payload"].append(item)
            pending_items -= 1
            continue
        if external_heading and index == stop - 1 and OTHER_HEADING.fullmatch(literal):
            break
        try:
            outside = without_quotes(literal)
        except ValueError:
            checksum, selector = ASYMMETRIC_QUOTATION.get(anchor, (None, ()))
            window = ARTICLE.match(literal)
            if checksum != sha256(literal.encode()).hexdigest() or not window or address(window[0]) != selector:
                raise
            operations.append({"kind": "main", **item, "articles": [list(selector)], "ranges": [],
                               "method": "exact reviewed nested-quotation sentence"})
            group = None
            continue
        if outside != outside.strip() or not outside.endswith("。") or outside.count("。") != 1:
            raise ValueError(f"Unsupported amendment sentence ending: {anchor}")
        if ANNEX.fullmatch(outside):
            explicit, ranges = address_set(outside)
            if (CHAPTER_OPERATION.search(outside) or WIDE_OPERATION.search(outside) or any(
                    list(t) in explicit or any(tuple(lo) <= t <= tuple(hi) for lo, hi in ranges) for t in TARGETS)):
                raise ValueError(f"An annex instruction may contain a main-text operation: {anchor}")
            group = {"kind": "annex", **item, "table_payload": outside.endswith(("次のように加える。", "次のように改める。")),
                     "payload": []}
            pending_items = list_count(outside)
            operations.append(group)
        elif SUPPLEMENT_OPERATION.fullmatch(outside) and len(list(ARTICLE.finditer(outside))) == 1:
            group = None
            operations.append({"kind": "supplement", **item})
        elif (ARTICLE.match(outside) and not CHAPTER_OPERATION.search(outside) and not WIDE_OPERATION.search(outside)
              and re.search(r"(?:改める|削る|加える)。$", outside)
              and (not outside.endswith(("次のように加える。", "次のように改める。")))):
            group = None
            explicit, ranges = address_set(outside)
            operations.append({"kind": "main", **item, "articles": explicit, "ranges": ranges})
        else:
            raise ValueError(f"Unsupported amendment scope: {anchor}: {outside[:130]}")
    if (pending_items or not operations or any(
            op.get("table_payload") and (not op["payload"] or
             len({payload["cell"][0] for payload in op["payload"]}) != 1) for op in operations)):
        raise ValueError("Incomplete amendment scope projection")
    return operations


def direct_amendment(document, spans, event):
    blocks = []
    prior = None
    for first, last in spans:
        clause, opening, following, start, stop = direct_region(document, first, last, prior)
        blocks.append({"clause": clause, "opening": opening, "following": following,
                       "operations": project_body(document, start + 1, stop, external_heading=True)})
        prior = last
    note = event["note"].split("・註", 1)[0].removesuffix("〕") + "〕"
    if sorted(tuple(b["clause"]) for b in blocks) != sorted(catalogue_clauses({**event, "note": note})):
        raise ValueError("The reviewed amendment blocks differ from the NDL amendment clause list")
    all_main = [op for block in blocks for op in block["operations"] if op["kind"] == "main"]
    return {"kind": "direct-scope", "blocks": blocks,
            "articles": sorted({tuple(a) for op in all_main for a in op["articles"]}),
            "ranges": sorted({tuple(tuple(a) for a in interval) for op in all_main for interval in op["ranges"]})}


def item_text(raw, item):
    _, nodes, sentences = independent(raw)
    article, = [p for p, info in nodes.items() if p.startswith(PREFIX + "/") and info == ("Article", "252_19", 0, 0, 0)]
    parent, = [p for p, info in nodes.items()
               if p.rsplit("/", 1)[0] == article and info == ("Paragraph", "1", 0, 0, 0)]
    addresses = [p for p, info in nodes.items()
                 if p.rsplit("/", 1)[0] == parent and info[:2] == ("Item", item)]
    main, = ET.fromstring(raw).findall(".//Law/LawBody/MainProvision")
    tree_rows = main.findall(f".//Article[@Num='252_19']/Paragraph[@Num='1']/Item[@Num='{item}']")
    if len(tree_rows) != len(addresses):
        raise ValueError("XML tree and independent address traversal disagree on the item")
    if not addresses:
        return {"address": ["252_19", "1", item], "parent_path": parent, "text": None}
    path, = addresses
    if any(nodes[path][2:]):
        raise ValueError("An item with a hidden or deletion flag requires separate review")
    sentence, = [p for p in sentences if p.startswith(path + "/ItemSentence[1]/Sentence[")]
    tree_item, = tree_rows
    if text_of(tree_item, "ItemSentence/Sentence") != sentences[sentence]:
        raise ValueError("XML tree and independent text traversal disagree on the item")
    return {"address": ["252_19", "1", item], "parent_path": parent, "path": sentence, "text": sentences[sentence]}


def deferred_item(root, history, document, publication, recipe, *, offline):
    clause, opening, following, first, last = direct_region(document, recipe["opening"], recipe["end"], None)
    directive, inserted = [paragraph(document, index) for index in range(first + 1, last)]
    if clause != [True, 4] or directive["text"] != "第二百五十二条の十九第一項第十一号の次に次の一号を加える。":
        raise ValueError("Unreviewed enabling amendment to Article 252-19(1)")
    item = NUMBERED_ITEM.match(inserted["text"])
    if item is None or item[0] != "十一の二　":
        raise ValueError("Unreviewed inserted Article 252-19 item number")
    value = inserted["text"][item.end():]
    start, stop = map(document.at, (recipe["commencement"], recipe["commencement_end"]))
    general, first_exception, specific = [paragraph(document, index) for index in range(start, stop)]
    if not enclosing_supplement(document, start) or not first_exception["text"].startswith("一　"):
        raise ValueError("Unreviewed supplementary commencement block")
    law = general_date(general["text"].split("　", 1)[1], "2014-05-30")
    match = re.fullmatch(r"二　第四十条及び附則第四条の規定　(.+日)", specific["text"])
    if not law or law["kind"] != "fixed" or match is None:
        raise ValueError("Unreviewed general or clause-specific commencement")
    effective = announcement_date(match[1])
    if effective is None or effective <= law["latest"]:
        raise ValueError("The review expects a later specific commencement")
    absent, present = [], []
    comparator_specs = [e["xml"] for e in history["editions"]]
    for spec in [*comparator_specs, *recipe["pre_editions"], *recipe["post_editions"]]:
        raw, xml = xml_record(root, spec, offline=offline)
        if xml["revision"].split("_")[0] != LAW or law_number_key(xml["law_number"]) != LAW_NUMBER:
            raise ValueError("Edition does not belong to the Local Autonomy Act")
        observed = item_text(raw, "11_2")
        before = xml["date"] < effective
        if (before and observed["text"] is not None or not before and observed["text"] != value):
            raise ValueError("Official XML does not match the reviewed commencement")
        (absent if before else present).append({"xml": xml, **observed})
    if (len(absent) != len(comparator_specs) + len(recipe["pre_editions"]) or not present
            or any(p["xml"]["date"] != effective for p in present)
            or not any(p["xml"]["amendment"] == "平成二十六年法律第五十号" for p in present)):
        raise ValueError("No exact comparison at the clause-specific date")
    days = cited_days(history)
    if not days or any(not law["latest"] < day < effective for day in days):
        raise ValueError("Expected citation days after the general date and before the clause-specific date")
    return {"item": "11_2", "publication": publication, "opening": opening, "directive": directive,
            "inserted": inserted, "text": value, "following": following, "scope": "reviewed insertion only",
            "commencement": {"general": general, "general_date": law["latest"], "prior_exception": first_exception,
                             "specific": specific, "specific_date": effective},
            "citations": days, "earlier_editions": absent, "commencement_date_editions": present}


def bound_act(root, number_key, identifier, checksum, *, offline):
    match, = lookup(root, number_key, offline=offline)["matches"]
    if match["ndl_id"] != identifier:
        raise ValueError("An amendment-chain source points to a different enactment")
    url, = [value["url"] for value in match["links"] if value["site"] == HOUSE_SITE]
    doc, publication = house_document(root, url, expected=checksum, offline=offline, expanded_layout=True)
    return doc, {**publication, "ndl_id": identifier, "index": match["sources"], "promulgated": match["promulgated"]}


def later_inserted(root, document, history, comparator, *, offline):
    original = paragraph(document, "DA00563")
    if original["text"] != "附　則":
        raise ValueError("Cannot locate the carrier's original supplementary provisions")
    initial = document.paragraphs[document.at(original["anchor"]) + 1:]
    if any(re.match(r"第十条の二[ 　]", text) for _, text in initial):
        raise ValueError("The carrier already includes the later insertion")
    insertion, source = bound_act(root, "平成29年法律第60号", "0000142598",
                                  "b2a53867c67012f183b2dcff016e1a37734ad9af8f689135b093659d0c4923f6",
                                  offline=offline)
    changed, changing_source = bound_act(root, "平成30年法律第70号", "0000145561",
                                        "f62bcfe0b2f377f5ab796b38b2c38804be3492b83a90a371fb50d7d5a3f2a610",
                                        offline=offline)
    outer, command, heading, new = [paragraph(insertion, key) for key in
                                    ("DA00217", "DA00277", "DB00278", "DA00279")]
    amendment_start = insertion.at(command["anchor"])
    exact_carrier = ("第十七条　環太平洋パートナーシップ協定の締結に伴う関係法律の整備に関する法律"
                     "（平成二十八年法律第百八号）の一部を次のように改正する。")
    if (outer["text"] != exact_carrier or insertion.at(outer["anchor"]) >= amendment_start
            or not enclosing_supplement(insertion, insertion.at(outer["anchor"]))
            or command["text"] != "附則第十条の次に次の一条を加える。"
            or heading["text"] != "（地方自治法の一部改正）"
            or new["text"] != "第十条の二　地方自治法（昭和二十二年法律第六十七号）の一部を次のように改正する。"
            or [heading["paragraph"], new["paragraph"]] != [amendment_start + 2, amendment_start + 3]):
        raise ValueError("Cannot bind the inserted Local Autonomy Act amendment to the carrier")
    payload = project_body(insertion, insertion.at(new["anchor"]) + 1, insertion.at("DA00281"))
    if [op["kind"] for op in payload] != ["annex"] or not payload[0]["text"].startswith(
            "別表第一畜産経営の安定に関する法律（昭和三十六年法律第百八十三号）の項中"):
        raise ValueError("Inserted amendment is not the reviewed annex operation")
    commencement = paragraph(insertion, "DA00178")
    date_expr = re.fullmatch(r"二　附則第十七条及び第十八条の規定　(.+日)", commencement["text"])
    amendment_date = announcement_date(date_expr[1]) if date_expr else None
    if not (amendment_date is not None and history["cutoff"] < source["promulgated"] <= amendment_date == comparator["date"] and
            law_number_key(comparator["amendment"]) == "平成28年法律第108号"):
        raise ValueError("The carrier's effective amendment is outside the reviewed chronology")
    source_2018 = paragraph(changed, "CA00017")
    if not source_2018["text"].startswith(
            "附則第一条中「環太平洋パートナーシップ協定」を「環太平洋パートナーシップに関する包括的及び先進的な協定」に改め"):
        raise ValueError("Unexpected subsequent amendment of the parent commencement provision")
    return {"kind": "later-inserted-annex", "articles": [], "ranges": [], "original_supplement": original,
            "original_supplement_length": len(initial), "insertion_publication": source, "outer": outer,
            "insertion": command, "inserted_opening": new, "operations": payload, "comparison": comparator,
            "insertion_date_clause": commencement, "insertion_date": amendment_date,
            "later_publication": changing_source, "later_parent_commencement_edit": source_2018,
            "treaty_effect_in_concrete_cases": "unverified"}


def indirect_scope(document, parent, kind, event):
    parent_number = law_number_key(parent["record"]["law_number"])
    parent_title = parent["house"]["page_title"]
    lead, clause, lines, supplements = {
        "personal-information": ("DA00520", "第三十条", ["DA00521"], True),
        "tax-deferral": ("CA00036", "第三条", ["CA00097", "CA00098", "CA00125"], False),
        "tax-revision": ("DA01025", "第四十九条", ["DA01026", "DA01045", "DA01046", "DA01047"], True),
    }[kind]
    opening = paragraph(document, lead)
    match = re.fullmatch(rf"{clause}　{re.escape(parent_title)}（([^）]+)）の一部を次のように改正する。", opening["text"])
    note = event["note"].split("・註", 1)[0].removesuffix("〕") + "〕"
    if (match is None or law_number_key(match[1]) != parent_number or
            enclosing_supplement(document, document.at(lead)) != supplements or
            catalogue_clauses({**event, "note": note}) != [(supplements, int(number(clause[1:-1])))]):
        raise ValueError("Cannot bind the indirect amendment opening to its parent law")
    sources = [paragraph(document, key) for key in lines]
    if kind == "personal-information":
        if sources[0]["text"] != "附則第六十六条第二号中「第六十二条第一項」を「第四十六条第一項」に改める。":
            raise ValueError("Personal-information amendment does not identify the reviewed supplementary clause")
        following = paragraph(document, "DB00522")
        if [opening["paragraph"] + 1, opening["paragraph"] + 2] != [sources[0]["paragraph"], following["paragraph"]]:
            raise ValueError("The indirect amendment includes more than the reviewed clause")
        effect = "parent-supplement-66-second-item"
    elif kind == "tax-deferral":
        if (not sources[0]["text"].startswith("五の四　第二条（第四号及び第五号の二に掲げる改正規定を除く。）")
                or "第三十五条（次号に掲げる改正規定を除く。）" not in sources[0]["text"]
                or sources[1]["text"]
                != "五の五　第七条の二並びに附則第三十二条第二項から第五項まで、第三十五条（地方自治法（昭和二十二年法律第六十七号）第二百八十二条の改正規定に限る。）、第三十六条、第三十七条の二及び第三十八条の規定　平成三十二年四月一日"
                or sources[2]["text"] != "附則第三十五条中「（昭和二十二年法律第六十七号）」を削る。"):
            raise ValueError("Tax deferral does not match the named Article 282 and parent title edit")
        block = document.section(lead, "DA00160")
        expected = "85f33c87c783840808952c68b18e0584eef9087664bfb9a6e42274b6954dcbc4"
        if sha256(json_bytes(block)).hexdigest() != expected:
            raise ValueError("Indirect tax deferral differs from the reviewed entire block")
        following = paragraph(document, "DA00160")
        effect = "parent-supplement-35-law-number-removal-and-article-282-commencement"
    else:
        block = document.paragraphs[document.at(lead):]
        expected = "b4f408ed6160f8a7862dc5b3767513b82bcde55be0ccbe24d825a44132b4b7d4"
        if sha256(json_bytes(block)).hexdigest() != expected:
            raise ValueError("Indirect tax revision differs from the reviewed entire block")
        following = None
        effect = "parent-main-2-and-supplements-18-36-44"
    return {"kind": "indirect-scope", "effect": effect, "parent_publication": parent["house"],
            "parent_law_number": parent_number, "opening": opening, "following": following, "lines": sources,
            "articles": [], "ranges": []}


def ancestor_evidence(document, summary, parent_scope):
    effect = summary["effect"]
    if effect == "parent-supplement-66-second-item":
        provision = [paragraph(document, a) for a in ("DA00372", "DA00373", "DA00374", "DB00375")]
        if ([p["paragraph"] for p in provision] != list(range(provision[0]["paragraph"], provision[0]["paragraph"] + 4))
                or not provision[0]["text"].startswith("第六十六条　次に掲げる法律の規定中")
                or provision[2]["text"] != "二　行政手続における特定の個人を識別するための番号の利用等に関する法律（平成二十五年法律第二十七号）第六十二条第一項"):
            raise ValueError("Parent's second listed item does not identify the same outside law")
        return {"parent_provision": provision, "target_kind": "other-law-in-parent-supplement"}
    if parent_scope is None or parent_scope["articles"] != [(282,)] or parent_scope["ranges"]:
        raise ValueError("Tax amendment parent must retain its independently verified Article 282 projection")
    return {"parent_amendment_opening": parent_scope["blocks"][0]["opening"],
            "parent_scope_main_addresses": [[282]], "parent_scope_annex": any(
                op["kind"] == "annex" for op in parent_scope["blocks"][0]["operations"])}


def edition_divisions(raw):
    _, nodes, _ = independent(raw)
    result = []
    for target in TARGETS:
        article, = [p for p, info in nodes.items()
                    if p.startswith(PREFIX + "/") and info == ("Article", "_".join(map(str, target)), 0, 0, 0)]
        ancestors = ("/".join(article.split("/")[:step]) for step in range(4, len(article.split("/"))))
        result.append([[XML_DIVISIONS.index(info[0]), int(info[1])] for path in ancestors
                       if (info := nodes.get(path)) and info[0] in XML_DIVISIONS])
    return result


def city_reform_scope(root, history, entries, city, education, *, offline):
    block = city.section("CA00002", "DA00139")
    if (sha256(json_bytes(block)).hexdigest() != "07f817b6f65062ce10edb8a5a0d55cdb1ea78a95e3b72c04084e8d4052d7702a"
            or not is_target(OPENING.fullmatch(block[0][1]))
            or paragraph(city, "DA00139")["text"] != "附　則"):
        raise ValueError("The 2014 Local Autonomy Act amendment's complete main instruction differs")
    controls = ("CA00010", "CA00011", "CA00012", "CA00013", "CA00014", "CA00015", "CA00016", "CA00019",
                "CA00022", "CA00030", "CA00032", "CA00033", "CA00048", "CA00049", "CA00051", "CA00052",
                "CA00053", "CA00064", "CA00066", "CA00122", "CA00124", "CA00125", "CA00126", "CA00138")
    explicit = set()
    for key in controls:
        text = paragraph(city, key)["text"]
        # This source selects Article 291-6 and quotes fragments with unmatched brackets.
        if key == "CA00138":
            explicit.add(address(ARTICLE.match(text)[0]))
        else:
            referenced, ranges = address_set(without_quotes(text))
            if not referenced or ranges:
                raise ValueError(f"Unreviewed 2014 reform projection: {key}")
            explicit.update(map(tuple, referenced))
    groups = [paragraph(city, key) for key in ("CA00021", "CA00031", "CA00034", "CA00050", "CA00054", "CA00123")]
    division_selectors = [[[LEVELS.index(m[2]), int(number(m[1]))] for m in DIVISION.finditer(group["text"])]
                          for group in groups]
    lead = paragraph(city, "CA00086")
    if lead["text"] != "第二編第十二章第一節中第二百五十二条の二十一の次に次の四条を加える。":
        raise ValueError("The designated-city section addition is outside its reviewed position")
    inserted = [paragraph(city, key) for key in ("CA00088", "CA00105", "CA00114", "CA00121")]
    roots = [address(ARTICLE.match(item["text"])[0]) for item in inserted]
    if roots != [(252, 21, n) for n in range(2, 6)]:
        raise ValueError("The four inserted articles have a different address series")
    other_inserted = [paragraph(city, key) for key in ("CA00024", "CA00037", "CA00041", "CA00047", "CA00057",
                                                       "CA00068", "CA00127", "CA00136")]
    explicit.update(address(ARTICLE.match(item["text"])[0]) for item in [*inserted, *other_inserted])
    raw, comparator = xml_record(root, history["editions"][0]["xml"], offline=offline)
    protected = edition_divisions(raw)
    if not protected[0] or protected[1] != [[0, 2], [1, 12], [2, 1]]:
        raise ValueError("Watched division paths differ in the independent comparator")

    original = entries[EDUCATION_REFORM]
    direct = direct_amendment(education, [("DA00093", "DB00102")], original["record"]["ndl_event"])
    altered_block = education.section("DA00158", "DB00160")
    clause = paragraph(education, "DA00081")
    attachment = paragraph(education, "DA00159")
    if (sha256(json_bytes(altered_block)).hexdigest()
            != "d0641f73b3ff706974374a1c8aa37274d5d9ac6995a2342bb8cde34b8ac7c031"
            or "地方自治法の一部を改正する法律（平成二十六年法律第四十二号）" not in clause["text"]
            or not attachment["text"].startswith("第二編第十二章第一節中第二百五十二条の二十一の次に四条を加える改正規定")
            or [address(value[0]) for value in ARTICLE.finditer(without_quotes(attachment["text"]))]
            != [(252, 21), roots[0]]):
        raise ValueError("Education-reform edit cannot be bound to the inserted, non-watched article")
    return {"source": entries[CITY_REFORM]["house"], "education_source": original["house"], "comparator": comparator,
            "watched_divisions": protected, "whole_main_region": [paragraph(city, "CA00002"), paragraph(city, "DA00139")],
            "whole_main_region_sha256": sha256(json_bytes(block)).hexdigest(), "direct_operation_anchors": list(controls),
            "main_addresses": sorted(explicit), "changed_divisions": division_selectors, "group_operations": groups,
            "section_insertion": lead, "inserted_articles": [*inserted, *other_inserted], "education_direct_scope": direct,
            "education_parent_link": clause, "education_indirect_instruction": attachment,
            "education_indirect_addresses": [roots[0]], "case_level_effect": "unverified"}


def candidate_evaluation(history, entries, direct, results, deferred_key):
    positives = {deferred_key} | {
        key for key, entry in entries.items()
        if any(change["amendment"] == entry["record"]["law_number"] for change in history["dated_item_changes"])
    }
    negatives = {row["id"] for row in results}
    if positives & negatives or len(positives) != 1 + len(history["dated_item_changes"]):
        raise ValueError("Unexpected overlap or duplication in the independently reviewed evaluation cases")
    labels = []
    for identifier in sorted(positives | negatives):
        scope = entries[identifier]["scope"]
        labels.append({"id": identifier, "amends_watched_article": identifier in positives,
                       "watch_marker_detected": any(block["markers"] for block in scope["blocks"]),
                       "label_basis": "independently reviewed clause-specific insertion or item edit" if
                       identifier in positives else "independently reviewed promulgation-window scope"})
    table = Counter((label["amends_watched_article"], label["watch_marker_detected"]) for label in labels)
    covered, missed = [], []
    for identifier, regions in direct.items():
        recognized = {block["opening"][0] for block in entries[identifier]["scope"]["blocks"]}
        for start, _ in regions:
            (covered if start in recognized else missed).append([identifier, start])
    return {"design": "purposive source audit; a marker is a review candidate, not a legal defect",
            "rows": labels, "verify_direct_clause_starts": {"detected": covered, "missed": missed},
            "counts": {"true_positive": table[True, True], "false_positive": table[False, True],
                       "true_negative": table[False, False], "false_negative": table[True, False]}}


def evaluate(root, history, recipe, *, offline):
    days = cited_days(history)
    if history["law"] != LAW or recipe["first_query"] != days[0] or days[-1] > history["cutoff"]:
        raise ValueError("Inconsistent Local Autonomy Act citation window")
    entries = {entry["ndl_id"]: entry for entry in history["amendments"]}
    if len(entries) != len(history["amendments"]):
        raise ValueError("A source publication appears more than once")
    queried = {identifier for identifier, row in entries.items()
               if days[0] <= row["record"]["earliest_label"] <= history["cutoff"]}
    direct, indirect = recipe["direct"], recipe["indirect"]
    if direct.keys() & indirect.keys() or direct.keys() | indirect.keys() != queried:
        raise ValueError("The reviewed scope does not cover the full promulgation interval")
    docs = {}

    def document(key):
        if key not in docs:
            docs[key] = book(root, entries[key], offline=offline)[0]
        return docs[key]

    direct_scopes = {}
    for key, spans in direct.items():
        event = entries[key]["record"]["ndl_event"]
        if not event or event["relation"] != "改正":
            raise ValueError(f"Missing direct catalogue relation at {key}")
        try:
            direct_scopes[key] = direct_amendment(document(key), spans, event)
        except ValueError as exc:
            raise ValueError(f"Direct amendment {key}: {exc}") from exc
    special = recipe["deferred_item"]
    deferred = deferred_item(root, history, document(special["id"]), entries[special["id"]]["house"], special,
                             offline=offline)
    reform = city_reform_scope(root, history, entries, document(CITY_REFORM), document(EDUCATION_REFORM), offline=offline)
    for key, kind in indirect.items():
        event = entries[key]["record"]["ndl_event"]
        if kind == "later-inserted-treaty-amendment":
            if not event or "平成二九年六月一六日号外法律六〇号附則一七条により追加" not in event["note"]:
                raise ValueError("The NDL link no longer identifies the later insertion")
            comparator, = [row["xml"] for row in deferred["earlier_editions"] if
                           law_number_key(row["xml"]["amendment"]) == "平成28年法律第108号"]
            direct_scopes[key] = later_inserted(root, document(key), history, comparator, offline=offline)
        else:
            parent = PARENTS[kind]
            scoped = indirect_scope(document(key), entries[parent], kind, event)
            scoped["parent"] = ancestor_evidence(document(parent), scoped, direct_scopes.get(parent))
            direct_scopes[key] = scoped
    results = []
    for key, row in entries.items():
        if key not in direct_scopes:
            continue
        projected = direct_scopes[key]
        if any(w in projected["articles"] or any(lo <= w <= hi for lo, hi in projected["ranges"]) for w in TARGETS):
            raise ValueError(f"Projected amendment may reach a watched article: {key}")
        results.append({"id": key, "law_number": row["record"]["law_number"], "record": row["record"],
                        "publication": row["house"], "projection": projected})
    counts = Counter(row["projection"]["kind"] for row in results)
    return {"law": LAW, "protected_main_articles": [list(target) for target in TARGETS],
            "promulgation_review_interval": [days[0], history["cutoff"]], "reviewed_publications": results,
            "expected_publications": [key for key in entries if key in queried], "counts": dict(counts),
            "selected_deferred_amendment": deferred, "selected_earlier_reform": reform, "legal_applicability": "unverified",
            "candidate_evaluation": candidate_evaluation(history, entries, direct, results, special["id"]),
            "remaining_coverage": {"pre_interval_commencement_or_prior_history": len(entries) - len(queried),
                                   "whole_citation_date_text_recovery": "unverified",
                                   "sources_after_comparison": "only the named insertion and corroborating editions"}}


def generate(report):
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.HistoricalStability\nopen JPVerify.ArticleTextHistory\n"
              + f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n\n")
    bindings, statements = {}, []
    declarations = []

    def certificate(source, proposition, proof="rfl"):
        key = sha256(json_bytes(source)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate proof source binding")
        bindings[key] = source
        statements.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    def array(values):
        return lean_list(values, str)

    def addresses(values):
        return lean_list(values, array)

    terms = []
    for ordinal, row in enumerate(report["reviewed_publications"]):
        scope = row["projection"]
        name = f"scope{ordinal}"
        ranges = lean_list(scope["ranges"], lambda pair: f"({array(pair[0])}, {array(pair[1])})")
        declarations.append(f"private def {name} : Scope := ⟨{addresses(scope['articles'])}, {ranges}⟩")
        terms.append(f"({lean_string(row['id'])}, {name})")
        certificate({"kind": "scope-separate-from-watched-articles", "id": row["id"], "sha256": row["publication"]["sha256"],
                     "projection": scope["kind"]},
                    f"{addresses(report['protected_main_articles'])}.all {name}.clear = true")
    declarations.append("private def reviewed : List (String × Scope) := " + lean_list(terms, str))
    certificate({"kind": "complete-promulgation-window", "interval": report["promulgation_review_interval"],
                 "law": report["law"], "records": len(terms)},
                f"reviewed.map Prod.fst = {lean_list(report['expected_publications'], lean_string)}")

    reform = report["selected_earlier_reform"]
    for kind, projection, publication in (
            ("main", reform["main_addresses"], reform["source"]),
            ("education-direct", reform["education_direct_scope"]["articles"], reform["education_source"]),
            ("education-indirect", reform["education_indirect_addresses"], reform["education_source"])):
        certificate({"kind": "2014-reform-scope-separation", "sha256": publication["sha256"], "projection": kind},
                    f"let scope : Scope := ⟨{addresses(projection)}, []⟩; "
                    f"{addresses(report['protected_main_articles'])}.all scope.clear = true")

    def divisions(paths):
        return lean_list(paths, lambda path: lean_list(path, lambda pair: f"({pair[0]}, {pair[1]})"))

    certificate({"kind": "2014-reform-division-separation", "sha256": reform["source"]["sha256"],
                 "comparator": reform["comparator"]["revision"],
                 "operation_anchors": [row["anchor"] for row in reform["group_operations"]]},
                f"JPVerify.HistoricalStability.divisionsSeparate {divisions(reform['watched_divisions'])} "
                f"{divisions(reform['changed_divisions'])} = true")

    late = report["selected_deferred_amendment"]
    normal = date.fromisoformat(late["commencement"]["general_date"]).toordinal()
    starts = date.fromisoformat(late["commencement"]["specific_date"]).toordinal()
    enacted = lean_string(late["text"])
    declarations.append(f"private def enactedText : String := {enacted}")
    declarations.append(f"private def insertion : Review := ⟨{lean_string(late['publication']['sha256'])}, "
                        f"⟨[], []⟩, some ⟨{starts}, {starts}, .insert enactedText⟩⟩")
    prefix = {"item": late["item"], "source_sha256": late["publication"]["sha256"],
              "scope_anchor": late["commencement"]["specific"]["anchor"]}
    for day in late["citations"]:
        n = date.fromisoformat(day).toordinal()
        certificate({**prefix, "kind": "citation-after-general-date-before-item-commencement", "date": day},
                    f"({normal} : Nat) < {n} ∧ ({n} : Nat) < {starts}", "by decide")
        certificate({**prefix, "kind": "insert-directive-pending", "date": day},
                    f"asOf {n} none [insertion] = some none")
    for official in [*late["earlier_editions"], *late["commencement_date_editions"]]:
        xml = official["xml"]
        n = date.fromisoformat(xml["date"]).toordinal()
        resulting = "none" if official["text"] is None else f"(some {lean_string(official['text'])})"
        certificate({**prefix, "kind": "edition-agrees-with-isolated-insertion",
                     "revision": xml["revision"], "xml_sha256": xml["sha256"],
                     "path": official.get("path", official["parent_path"])},
                    f"asOf {n} none [insertion] = some {resulting}")
    inserted, = [row for row in report["reviewed_publications"] if row["projection"]["kind"] == "later-inserted-annex"]
    carrier = inserted["projection"]
    original_label = date.fromisoformat(inserted["record"]["earliest_label"]).toordinal()
    cutoff = date.fromisoformat(report["promulgation_review_interval"][1]).toordinal()
    insertion_label = date.fromisoformat(carrier["insertion_publication"]["promulgated"]).toordinal()
    insertion_date = date.fromisoformat(carrier["insertion_date"]).toordinal()
    certificate({"kind": "carrier-promulgation-before-cutoff-insertion-after-cutoff", "carrier": inserted["id"],
                 "insertion_sha256": carrier["insertion_publication"]["sha256"],
                 "insertion_anchor": carrier["insertion"]["anchor"]},
                f"({original_label} : Nat) ≤ {cutoff} ∧ ({cutoff} : Nat) < {insertion_label} ∧ "
                f"({insertion_label} : Nat) ≤ {insertion_date}", "by decide")
    source = header + "\n\n".join([*declarations, *statements]) + f"\n\nend {NAMESPACE}\n"
    return source.encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    historical, review = args.historical.read_bytes(), args.review.read_bytes()
    result = evaluate(args.data, json.loads(historical), json.loads(review), offline=args.offline)
    result["inputs"] = {"history_sha256": sha256(historical).hexdigest(), "review_sha256": sha256(review).hexdigest()}
    raw, (lean, bindings) = json_bytes(result), generate(result)
    proof = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                        "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, proof)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("Local Autonomy Act scope or proof evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "LocalGovernmentTransitionCertificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(result["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
