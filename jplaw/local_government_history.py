"""Archive and audit the amendment evidence for three Local Autonomy Act citations."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re

from .amendment_inventory import general_date, PrepublicationCommencement, reconcile, xml_supplements
from .article_text_history import paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import HOUSE_SITE, cohort, house_document
from .history_target_refresh import verify_source_spans
from .ndl_history import announcement_date, get_json, law_number_key, lookup
from .source import json_bytes, write_atomic


LAW = "322AC0000000067"
LAW_NUMBER = "昭和22年法律第67号"
TARGETS = ((2,), (252, 19))
QUALIFIED_NAME = r"地方自治法（(?P<number>[^）。]+)(?:。[^）]+)?）"
CLAUSE_PREFIX = rf"(?:(?:第{NUM}条(?:の{NUM})*|[０-９]+)[ 　]+)?"
OPENING = re.compile(rf"{CLAUSE_PREFIX}{QUALIFIED_NAME}の一部を次のように改正する。")
SHORT_OPENING = re.compile(rf"{CLAUSE_PREFIX}地方自治法の一部を次のように改正する。")
LIST_ENTRY = re.compile(rf"{NUM}[ 　]+{QUALIFIED_NAME}(?P<address>第.+)?")
TOP_LEVEL = re.compile(rf"第{NUM}条(?:の{NUM})*[ 　]+|附[ 　]*則$")
HEADING = re.compile(r"（(?:[^）]+の(?:一部)?改正|[^）]+経過措置|政令への委任)）")
ARTICLE = rf"第{NUM}条(?:の{NUM})*"
RANGE = re.compile(rf"({ARTICLE})から({ARTICLE})まで")
NUMBERED = re.compile(ARTICLE)
PREFIX = "/Law[1]/LawBody[1]/MainProvision[1]"
AMENDMENT_1999 = "平成11年法律第87号"
AMENDMENT_1956 = "昭和31年法律第147号"
EXCEPTIONS = {
    "平成20年法律第22号": ("DA00087", "DA00096", "DB00098", "appended-table"),
    "平成20年法律第23号": ("DA00660", "DA01008", "DB01011", "article-260-2-paragraph-16"),
}
EDIT_MARK = re.compile(r"「([^」]+)」を(?:「([^」]+)」に|削り)")
ITEM_CHANGES = {
    "平成25年法律第105号": ("8_2", "DA00105", "DB00108", "DA00099", "DB00100"),
    "平成26年法律第28号": ("6", "DA00265", "DB00267", "DA00235", "DB00239"),
    "平成26年法律第51号": ("9_2", "DA00341", "DB00345", "DA00316", "DB00321"),
}


def citation_inputs(root, report, *, offline):
    rows = [(catalog, row) for law, catalog, row in cohort(report) if law == LAW]
    catalog = rows[0][0]
    if any(c != catalog for c, _ in rows):
        raise ValueError("Different NDL records for Local Autonomy Act citations")
    current = lookup(root, LAW_NUMBER, offline=offline)
    if current["matches"] != [catalog]:
        raise ValueError("Local Autonomy Act NDL catalogue differs")
    citations = [row for _, row in rows]
    for row in citations:
        xml_record(root, {"revision": row["revision"], "sha256": row["source_sha256"]}, offline=offline)
    return catalog, citations, verify_source_spans(root, citations, explicit_addresses=True)


def edition_text(raw):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})

    def child(base, kind, num):
        result, = [path for path, node in nodes.items()
                   if path.rsplit("/", 1)[0] == base and node == (kind, num, 0, 0, 0)]
        return result

    def article(num):
        result, = [path for path, node in nodes.items()
                   if path.startswith(PREFIX + "/") and node == ("Article", num, 0, 0, 0)]
        return result

    def text(path):
        if nodes[path] != ("Sentence", "", 0, 0, 0):
            raise ValueError("Unexpected sentence status")
        return {"path": path, "text": sentences[path]}

    definition = child(child(article("2"), "Paragraph", "9"), "Item", "1")
    delegated = child(article("252_19"), "Paragraph", "1")
    population = child(article("254"), "Paragraph", "1")
    children = [num for path, (kind, num, *flags) in nodes.items()
                if kind == "Item" and path.rsplit("/", 1)[0] == delegated and not any(flags)]
    if (not all(re.fullmatch(r"[1-9]\d*(?:_[1-9]\d*)*", key) for key in children)
            or len(children) != 19 or children != sorted(set(children), key=lambda key: list(map(int, key.split("_"))))):
        raise ValueError("Unexpected enumeration in Article 252-19(1)")
    return {
        "definition": text(definition + "/ItemSentence[1]/Sentence[1]"),
        "authority": text(delegated + "/ParagraphSentence[1]/Sentence[1]"),
        "functions": [{"item": item, **text(child(delegated, "Item", str(item)) + "/ItemSentence[1]/Sentence[1]")}
                      for item in children],
        "population": text(population + "/ParagraphSentence[1]/Sentence[1]"),
    }


def comparisons(root, spec, *, offline):
    editions, inventory, locations = [], {}, defaultdict(dict)
    for revision, edition in sorted(spec["comparison_editions"].items()):
        raw, xml = xml_record(root, edition, offline=offline)
        if (xml["revision"] != revision or xml["revision"].split("_")[0] != LAW
                or law_number_key(xml["law_number"]) != LAW_NUMBER):
            raise ValueError("Unexpected comparison edition")
        editions.append({"xml": xml, **edition_text(raw)})
        supplements = xml_supplements(raw)
        inventory.update(supplements)
        for key, value in supplements.items():
            locations[key][revision] = value
    meanings = [{k: [(row["item"], row["text"]) for row in value] if isinstance(value, list) else value["text"]
                 for k, value in edition.items() if k != "xml"} for edition in editions]
    dates = {e["xml"]["date"] for e in editions}
    if not editions or len(dates) != 1 or any(m != meanings[0] for m in meanings):
        raise ValueError("Comparison editions disagree on the watched provisions")
    return editions, dates.pop(), inventory, locations


def address(text):
    return tuple(int(number(part)) for part in re.findall(NUM, text))


def is_target(match):
    return match is not None and law_number_key(match["number"]) == LAW_NUMBER


def opening_kind(text, previous):
    if is_target(OPENING.fullmatch(text)):
        return "law-number"
    if SHORT_OPENING.fullmatch(text) and previous == "（地方自治法の一部改正）":
        return "unqualified-title-and-heading"
    return None


def scan(paragraphs, relation, title):
    """Produce source candidates, never an absence or no-change determination."""
    paragraphs = [(anchor, text.replace("\n", "").replace("\r", "")) for anchor, text in paragraphs]
    blocks, entries = [], []
    for index, (anchor, text) in enumerate(paragraphs):
        opening = opening_kind(text, paragraphs[index - 1][1] if index else "")
        if (not opening and blocks and blocks[-1]["next"] == [anchor, text]
                and SHORT_OPENING.fullmatch(text)):
            opening = "adjacent-same-target"
        if opening:
            stop = next((j for j in range(index + 1, len(paragraphs))
                         if TOP_LEVEL.match(paragraphs[j][1]) or HEADING.fullmatch(paragraphs[j][1])), len(paragraphs))
            lines = paragraphs[index + 1:stop]
            markers = []
            for key, line in lines:
                mentions = [a[0] for a in NUMBERED.finditer(line) if address(a[0]) in TARGETS]
                intervals = [r[0] for r in RANGE.finditer(line)
                             if any(address(r[1]) <= t <= address(r[2]) for t in TARGETS)]
                if mentions or intervals:
                    markers.append({"anchor": key, "text": line, "mentions": mentions, "ranges": intervals})
            blocks.append({"opening": [anchor, text], "qualification": opening, "parsed_lines": len(lines), "markers": markers,
                           "next": list(paragraphs[stop]) if stop < len(paragraphs) else None})
        if is_target(LIST_ENTRY.fullmatch(text)):
            entries.append([anchor, text])
    whole = title in {"地方自治法の一部を改正する法律", "地方自治法の一部を改正する法律の一部を改正する法律"}
    status = ("named-block" if blocks else "named-list-entry" if entries else
              "indirect-in-ndl" if relation and relation != "改正" else
              "act-title-match" if whole else "unclassified")
    return {"routing": status, "blocks": blocks, "entries": entries,
            "effect_on_watched_provisions": "unverified"}


def inspect_source(root, record, supplement_editions, pinned, *, offline):
    event = record["ndl_event"]
    if event:
        identifier = event["related_ndl_id"]
    else:
        current = lookup(root, record["law_number"], offline=offline)
        match, = current["matches"]
        identifier = match["ndl_id"]
    routes, metadata = get_json(root, "detail/relationUrl", {"lawId": identifier}, offline=offline)
    url, = sorted({link["disp_uri"] for link in routes["relation_url_law_list"]
                   if link["site_nm"] == HOUSE_SITE and link["disp_uri"]})
    key = record["law_number"]
    doc, source = house_document(root, url, offline=offline, expected=pinned.get(key), expanded_layout=True)
    if not doc.paragraphs:
        raise ValueError(f"No parsed source paragraphs: {key}")
    record = {k: v for k, v in record.items()
              if k not in {"egov_supplement", "general_rule", "commencement_observation"}}
    openings = {rev: {"path": e["path"], "dated_label": e["dated_label"], "extract": e["extract"],
                      "opening_sentences": e["opening_sentences"]} for rev, e in supplement_editions.items()}
    return {"record": record, "ndl_id": identifier, "link_source": metadata, "house": source,
            "supplements": openings, "scope": scan(doc.paragraphs, event["relation"] if event else None, doc.title.strip())}


def block(doc, start, stop):
    lines = doc.section(start, stop)
    index = doc.at(start)
    if (not opening_kind(lines[0][1], doc.paragraphs[index - 1][1] if index else "")
            or not HEADING.fullmatch(paragraph(doc, stop)["text"])):
        raise ValueError("Unexpected boundaries in the reviewed amendment")
    return [{"anchor": anchor, "text": text} for anchor, text in lines]


def prepublication(row, doc, spec):
    commencement, start, stop, target = spec
    clauses = block(doc, start, stop)
    opening = paragraph(doc, commencement)
    stated = row["record"]["earliest_label"]
    try:
        general_date(opening["text"].partition("　")[2], stated)
    except PrepublicationCommencement as observation:
        date = observation.stated_date
    else:
        raise ValueError("Expected earlier date in the general clause")
    if not row["supplements"] or any("".join(sentence["text"] for sentence in edition["opening_sentences"])
                                     != opening["text"].partition("　")[2] for edition in row["supplements"].values()):
        raise ValueError("Comparison supplements disagree with the House date clause")
    directive = clauses[1]["text"]
    syntax_address = None
    if target == "appended-table":
        valid = len(clauses) == 2 and re.fullmatch(r"別表第一[^「]+中「[^」]+」を「[^」]+」に改める。", directive)
    else:
        candidate = re.match(ARTICLE, directive)
        valid = (candidate is not None and len(clauses) == 3
                 and directive == "第二百六十条の二第十六項後段を次のように改める。"
                 and clauses[2]["text"].startswith("この場合において、同法第三十七条の規定を適用する場合には"))
        if valid:
            syntax_address = list(address(candidate[0]))
    if not valid:
        raise ValueError("Unreviewed prepublication amendment scope")
    return {"law_number": row["record"]["law_number"], "house": row["house"], "promulgated": stated,
            "stated_general_date": date, "general_clause": opening, "clauses": clauses,
            "syntactic_target": target, "syntactic_article": syntax_address, "clause_legal_effect": "unverified"}


def apply_edits(original, edits):
    text = original
    for edit in edits:
        if text.count(edit["old"]) != edit["count"] or edit["count"] < 1:
            raise ValueError("Amendment occurrence count differs from the reviewed text")
        text = text.replace(edit["old"], edit["new"])
    return text


def enacted_forms(rows, documents, editions):
    old = paragraph(documents[AMENDMENT_1956], "CA00158")
    changed = paragraph(documents[AMENDMENT_1999], "CA00447")
    directive = changed["text"]
    markers = list(EDIT_MARK.finditer(directive))
    gaps = [directive[a.end():b.start()] for a, b in zip(markers, markers[1:])]
    if (len(markers) != 5 or directive[:markers[0].start()] != "第二百五十二条の十九第一項中"
            or gaps != ["、", "、", "、", "、"]
            or directive[markers[-1].end():] != "改め、同項第八号を次のように改める。"):
        raise ValueError("Unexpected Article 252-19 editing instruction")
    edits = [{"old": marker[1], "new": marker[2] or "", "count": 2 if i == 4 else 1}
             for i, marker in enumerate(markers)]
    old_article, separator, body = old["text"].partition("　")
    if old_article != "第二百五十二条の十九" or not separator:
        raise ValueError("Original Article 252-19 heading differs")
    definition_lead = paragraph(documents[AMENDMENT_1999], "CA00016")
    definition = paragraph(documents[AMENDMENT_1999], "CA00017")
    if (not definition["text"].startswith("一　") or
            definition_lead["text"] != "この法律において「法定受託事務」とは、次に掲げる事務をいう。"):
        raise ValueError("Original item 1 is outside the statutory definition")
    rewritten = apply_edits(body, edits)
    if any(e["definition"]["text"] != definition["text"][2:] or e["authority"]["text"] != rewritten for e in editions):
        raise ValueError("Enacted forms differ from the comparison editions")
    return {
        "original": {"publication": rows[AMENDMENT_1956]["house"], "provision": old, "leader": body},
        "reform": {"publication": rows[AMENDMENT_1999]["house"], "leader_directive": changed,
                   "definition_lead": definition_lead, "definition": definition,
                   "general_commencement": paragraph(documents[AMENDMENT_1999], "DA06179"),
                   "leader_edits": edits, "replayed_leader": rewritten},
        "projection": "promulgated text and later comparison; intervening effectiveness unverified",
    }


def item_change(row, doc, spec, editions):
    item, start, stop, onset_start, onset_stop = spec
    clauses = block(doc, start, stop)
    commencement = [{"anchor": key, "text": text} for key, text in doc.section(onset_start, onset_stop)]
    general = commencement[0]["text"].partition("　")[2]
    first_sentence = general.partition("ただし、")[0]
    rule = general_date(first_sentence, row["record"]["earliest_label"])
    if rule is None or rule["kind"] != "fixed" or any(
            not edition["opening_sentences"] or edition["opening_sentences"][0]["text"] != first_sentence
            for edition in row["supplements"].values()):
        raise ValueError("Unreviewed general commencement for an item change")
    comparator = [entry for e in editions for entry in e["functions"] if entry["item"] == item]
    expected, = {entry["text"] for entry in comparator}
    operative = rule["earliest"]
    if item == "6":
        chosen = commencement[2]["text"]
        match = re.fullmatch(r"二　第二条並びに附則第三条、第七条から第十条まで、第十二条及び第十五条から第十八条までの規定　(.+日)", chosen)
        edit = re.fullmatch(r"第二百五十二条の十九第一項第六号中「([^」]+)」の下に「([^」]+)」を加える。", clauses[1]["text"])
        if (len(clauses) != 2 or len(commencement) != 4 or match is None or edit is None
                or not clauses[0]["text"].startswith("第七条　") or expected.count(edit[1] + edit[2]) != 1):
            raise ValueError("Clause-specific date or wording of the amendment to item 6 differs")
        operative = announcement_date(match[1])
        inserted_text = None
        basis = {"kind": "supplementary-clause-in-dated-range", "anchor": commencement[2]["anchor"]}
    else:
        prior, _, expected_suffix = item.partition("_")
        directive = re.fullmatch(rf"第二百五十二条の十九第一項第({NUM})号の次に次の一号を加える。", clauses[1]["text"])
        payload = re.fullmatch(rf"({NUM})の({NUM})　(.+)", clauses[2]["text"])
        if (directive is None or payload is None or number(directive[1]) != prior or number(payload[1]) != prior
                or number(payload[2]) != expected_suffix or payload[3] != expected):
            raise ValueError("Item insertion disagrees with later official wording")
        if item == "8_2":
            valid = (len(clauses) == 3 and len(commencement) == 1 and clauses[0]["text"].startswith("第四条　") and
                     general.endswith("ただし、附則第三条及び第十一条の規定は、公布の日から施行する。"))
        else:
            valid = (len(clauses) == 4 and len(commencement) == 5 and clauses[0]["text"].startswith("第十条　")
                     and clauses[3]["text"].startswith("別表第一")
                     and [e["text"].partition("　")[2].partition("　")[0] for e in commencement[1:]] == [
                         "第四十五条の規定並びに附則第六条、第十七条及び第十八条の規定",
                         "第十条（児童福祉法第十八条の六第一号及び第十八条の七第一項の改正規定に限る。）の規定",
                         "第一条から第三条まで、第三十四条及び第三十五条の規定並びに附則第十六条（登録免許税法（昭和四十二年法律第三十五号）別表第一第八十六号の改正規定に限る。）の規定",
                         "第五条、第八条及び第九条の規定並びに附則第三条、第四条、第十四条、第十五条及び第二十一条の規定",
                     ])
        if not valid:
            raise ValueError("Item insertion may fall within a commencement exception")
        inserted_text = payload[3]
        basis = {"kind": "general-clause-after-scope-check", "anchor": commencement[0]["anchor"]}
    if not row["record"]["earliest_label"] <= operative <= editions[0]["xml"]["date"]:
        raise ValueError("Item change outside the date range being reviewed")
    return {"item": item, "amendment": row["record"]["law_number"], "publication": row["house"],
            "clauses": clauses, "commencement": commencement, "general_date": rule["earliest"],
            "clause_date": operative, "date_basis": basis, "inserted_text": inserted_text,
            "comparisons": comparator, "scope": "this enacted change; intervening changes and delegated effect unverified"}


def evaluate(root, ndl, comparison, *, offline, workers=8, pinned=None):
    catalog, citations, source_audit = citation_inputs(root, ndl, offline=offline)
    editions, cutoff, supplements, locations = comparisons(root, comparison, offline=offline)
    inventory, undated = reconcile(catalog, supplements, cutoff)
    if undated or any(row["labels_disagree"] or row["earliest_label"] > cutoff for row in inventory):
        raise ValueError("Inventory has undated, inconsistent, or later records")
    pinned = pinned or {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(lambda row: inspect_source(root, row, locations[row["law_number"]], pinned,
                                                           offline=offline), inventory))
    by_number = {row["record"]["law_number"]: row for row in records}
    documents = {}
    for key in (AMENDMENT_1956, AMENDMENT_1999, *EXCEPTIONS, *ITEM_CHANGES):
        source = by_number[key]["house"]
        documents[key], _ = house_document(root, source["url"], expected=source["sha256"], offline=offline,
                                           expanded_layout=True)
    return {"law": LAW, "cutoff": cutoff, "citations": citations, "source_audit": source_audit,
            "catalog": {"id": catalog["ndl_id"], "sources": catalog["sources"]},
            "counts": {"inventory": dict(Counter(row["inventory_status"] for row in inventory)),
                       "routing": dict(Counter(row["scope"]["routing"] for row in records)),
                       "with_watched_markers": sum(any(b["markers"] for b in row["scope"]["blocks"]) for row in records)},
            "editions": editions, "amendments": records,
            "prepublication_observations": [prepublication(by_number[key], documents[key], spec)
                                            for key, spec in EXCEPTIONS.items()],
            "text_evidence": enacted_forms(by_number, documents, editions),
            "dated_item_changes": [item_change(by_number[key], documents[key], spec, editions)
                                   for key, spec in ITEM_CHANGES.items()],
            "citation_date_text_recovery": "unverified",
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "bridges", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    ndl = args.ndl_report.read_bytes()
    bridges = args.bridges.read_bytes()
    old = args.output.read_bytes() if args.verify else None
    pinned = {row["record"]["law_number"]: row["house"]["sha256"]
              for row in json.loads(old)["amendments"]} if old else None
    result = evaluate(args.data, json.loads(ndl), json.loads(bridges)["laws"][LAW],
                      offline=args.offline, workers=args.workers, pinned=pinned)
    result["inputs"] = {"ndl_sha256": sha256(ndl).hexdigest(), "bridges_sha256": sha256(bridges).hexdigest()}
    raw = json_bytes(result)
    if args.verify:
        if raw != old:
            raise ValueError("Local Autonomy Act archive evidence differs")
    else:
        write_atomic(args.output, raw)
    print(result["counts"])


if __name__ == "__main__":
    main()
