"""Replay fee schedule cell references in the 2025 integrated-resort fee regulation."""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from .appendix_row_references import EVIDENCE as ROW_REPORT
from .audit import independent
from .cite import NUM, number
from .crossref_asof_audit import MAIN
from .local_tax_substitution_table import align, upper_cell
from .source import API, api_law, fetch, json_bytes, write_atomic


REVISION = "503M62000000002_20250401_507M62000000001"
TITLE = "特定複合観光施設区域整備法関係手数料規則"
LAW_NUMBER = "令和三年カジノ管理委員会規則第二号"
BULK_XML_SHA = "14aa281bf3e1a307fc78bd090d5ea670a6a1c5baa8180eb19af6f04d817be4d4"
API_XML_SHA = "4a1e4f073331bd2f691669bbfa76c24dfd83ddf6e5c93160626bab56a2e2c252"
EVIDENCE = Path("evidence/ir-fee-cell-references.json")
URL = f"{API}/law_data/{REVISION}?response_format=xml"
TABLE = "/Law[1]/LawBody[1]/AppdxTable[1]/TableStruct[1]/Table[1]"
SENTENCE = "/Sentence[1]"
HEADINGS = ("電磁的カジノ関連機器等の種別", "試験項目", "試験項目別費用額")
GROUP = re.compile(r"(?P<number>[一二三四五六七八九十]+)　(?P<name>\S.+)")
TEST = re.compile(r"(?P<number>[０-９]+)　(?P<name>\S.+)")
SELECTOR = re.compile(
    r"別表(?P<group>[一二三四五]+)の項試験項目の欄(?P<test>[０-９]+)"
    r"の同表試験項目別費用額の欄に掲げるもの"
)
FEE = re.compile(rf"当該試験に要する時間(?P<hours>{NUM})時間までごとに(?P<yen>{NUM})円")
SOURCE_PATH = re.compile(
    rf"{re.escape(MAIN)}/Article\[(?P<article>\d+)\]/Paragraph\[(?P<paragraph>\d+)\]"
    r"/Item\[(?P<item>\d+)\]/ItemSentence\[1\]/Column\[2\]/Sentence\[1\]"
)
TAGS = {"TableStruct", "Table", "TableRow", "TableColumn", "Column", "Sentence"}
INTRO = ("令第二条ただし書のカジノ管理委員会規則で定める場合は、次の各号に掲げる電磁的カジノ関連機器等の区分に応じ、"
         "それぞれ当該各号に定める手数料を納付する場合及び令第一条第三項（同条第四項において準用する場合を含む。）"
         "の規定により加える手数料を納付する場合とする。")


def fingerprint(raw):
    return sha256(raw).hexdigest()


def normalized_schedule(law, nodes, sentences):
    appendix, = law.findall("LawBody/AppdxTable")
    direct, = appendix.findall("TableStruct")
    table, = direct.findall("Table")
    title, relation = appendix.findtext("AppdxTableTitle"), appendix.findtext("RelatedArticleNum")
    if (title != "別表" or relation != "（第一条関係）"
            or any(nodes[TABLE][2:]) or len(table) != 194 or any(row.tag != "TableRow" for row in table)):
        raise ValueError("The original main appendix or its 194-row physical layout differs")
    for row in table:
        if any(cell.tag != "TableColumn" or [child.tag for child in cell] != ["Sentence"] for cell in row):
            raise ValueError("Each physical fee schedule cell must contain a single sentence")
    grid = align(table, TABLE, sentences)

    def visible_cell(row, column):
        cell = grid[row, column]
        if nodes[cell.path + SENTENCE][0] != "Sentence" or any(nodes[cell.path + SENTENCE][2:]):
            raise ValueError(f"Non-active cell in the official schedule: {cell.path}")
        return cell

    headers = [visible_cell(1, column) for column in range(1, 4)]
    if tuple(cell.text for cell in headers) != HEADINGS:
        raise ValueError("The selected logical three-column headings differ")
    remarks = [visible_cell(194, column) for column in range(1, 4)]
    if (not remarks[0].text.startswith("備考　") or remarks[0].attributes.get("colspan") != "3"
            or not all(cell == remarks[0] for cell in remarks)):
        raise ValueError("The terminal colspan row is not the appendix remark")

    groups, references, modes = {}, {}, Counter()
    for row in range(2, 194):
        owner, bridge = upper_cell(grid, row)
        group = GROUP.fullmatch(owner.text)
        test, fee = visible_cell(row, 2), visible_cell(row, 3)
        parsed = TEST.fullmatch(test.text)
        if group is None or len({visible_cell(row, 1).path, test.path, fee.path}) != 3:
            raise ValueError(f"Unsupported logical group or overlapping columns at physical row {row}")
        index = int(number(group["number"]))
        mode = ("open-border" if len(bridge) > 1 else "rowspan"
                if owner.path != TABLE + f"/TableRow[{row}]/TableColumn[1]" else "explicit")
        modes[mode] += 1
        entries = groups.setdefault(index, {"group": index, "name": group["name"], "printed_number": group["number"],
                                            "heading_path": owner.path + SENTENCE, "physical_rows": [], "test_numbers": []})
        if entries["heading_path"] != owner.path + SENTENCE:
            raise ValueError("A group number labels multiple distinct XML group headings")
        entries["physical_rows"].append(row)
        if parsed is None:
            if index != 8 or not test.text:
                raise ValueError(f"Missing printed test number for numbered group {index}, physical row {row}")
            entries["test_numbers"].append(None)
            continue
        ordinal = int(parsed["number"])
        if ordinal != len(entries["test_numbers"]) + 1:
            raise ValueError(f"The printed tests are duplicated, missing or unordered in group {index}")
        entries["test_numbers"].append(ordinal)
        references[index, ordinal] = {"group": index, "test_number": ordinal, "physical_row": row,
                                      "logical_test_column": 2, "logical_fee_column": 3,
                                      "test": {"path": test.path + SENTENCE, "text": test.text, "name": parsed["name"]},
                                      "fee": {"path": fee.path + SENTENCE, "text": fee.text},
                                      "group_carry": {"kind": mode,
                                                      "logical_rows": [row - len(bridge) + 1, row],
                                                      "origin_path": owner.path + SENTENCE,
                                                      "cell_paths": [cell.path for cell in reversed(bridge)]}}
    if (list(groups) != list(range(1, 11)) or groups[8]["test_numbers"] != [None]
            or any(g["physical_rows"] != list(range(g["physical_rows"][0], g["physical_rows"][-1] + 1))
                   for g in groups.values())):
        raise ValueError("Unexpected numbered group inventory or non-contiguous groups")
    return references, {"path": TABLE, "title": title, "related_article_label": relation,
                        "physical_rows": len(table), "test_rows": sum(modes.values()),
                        "row_scope_modes": dict(modes), "headings": [asdict(cell) for cell in headers],
                        "groups": list(groups.values()), "terminal_remark": asdict(remarks[0]),
                        "grid_sha256": fingerprint(json_bytes([(row, column, asdict(cell))
                                                               for (row, column), cell in sorted(grid.items())]))}


def bind(normalized, table, rows, nodes, sentences):
    observations = []
    for ref in rows:
        path = ref["path"]
        if not SOURCE_PATH.fullmatch(path):
            raise ValueError("The complete fee selector must be the second column of a main-provision item")
        item = path.split("/ItemSentence[")[0]
        para = item.rsplit("/", 1)[0]
        article = para.rsplit("/", 1)[0]
        category_path = item + "/ItemSentence[1]/Column[1]/Sentence[1]"
        opener = para + "/ParagraphSentence[1]/Sentence[1]"
        source = sentences[path]
        match = SELECTOR.fullmatch(source)
        if (match is None or nodes[article] != ("Article", "4", 0, 0, 0)
                or nodes[para] != ("Paragraph", "1", 0, 0, 0)
                or sentences[opener] != INTRO or any(nodes[opener][2:])
                or any(nodes[path][2:]) or any(nodes[category_path][2:])):
            raise ValueError(f"Unverified Article 4 item selector or governing paragraph: {path}")
        group, test = int(number(match["group"])), int(match["test"])
        start, stop = ref["row_span"]
        binding = normalized.get((group, test))
        if (nodes[item] != ("Item", str(group), 0, 0, 0) or ref["number"] != [str(group)]
                or (start, stop) != (0, source.find("試験項目")) or source[start:stop] != ref["row_quote"] or not binding):
            raise ValueError(f"The selected group and test have no exact target: {path}")
        group_header = table["groups"][group - 1]
        if (group_header["name"] != sentences[category_path]
                or binding["group_carry"]["origin_path"] != ref["group"]["label_path"]):
            raise ValueError("The source category and printed group heading do not match")
        fee = FEE.fullmatch(binding["fee"]["text"])
        if fee is None:
            raise ValueError("The selected fee uses an unsupported unit or payment formula")
        observations.append({"source": {"path": path, "printed_address": ["4", "1", str(group)],
                                        "span": [0, len(source)], "text": source,
                                        "category_path": category_path, "category": sentences[category_path]},
                             "target": binding, "printed_rate": {"period_hours": int(number(fee["hours"])),
                                                                "yen": int(number(fee["yen"])),
                                                                "rounding_wording": "までごとに"},
                             "legal_applicability": "unverified"})
    if len(observations) != 5 or [x["target"]["group"] for x in observations] != list(range(1, 6)):
        raise ValueError("Expected the five distinct source items in article order")
    return {"table": table, "references": observations,
            "governing_paragraph": {"path": opener, "text": INTRO}}


def projection(raw, rows):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in official fee schedule")
    tree = ElementTree.fromstring(raw)
    law = tree if tree.tag == "Law" else api_law(raw, REVISION)
    if law.findtext("LawNum") != LAW_NUMBER or law.findtext("LawBody/LawTitle") != TITLE:
        raise ValueError("Unexpected fee regulation")
    _, nodes, sentences = independent(raw, extra_kinds=TAGS)
    targets, table = normalized_schedule(law, nodes, sentences)
    return bind(targets, table, rows, nodes, sentences)


def evaluate(data, parent_raw, *, offline):
    parent = json.loads(parent_raw)
    rows = [r for r in parent["references"] if r["revision"] == REVISION
            and r["status"] == "row-group-label-present-cell-reference-unverified"]
    if len(rows) != 5 or any(r["target_revision"] != REVISION or r["source_sha256"] != BULK_XML_SHA
                             or r["target_sha256"] != BULK_XML_SHA for r in rows):
        raise ValueError("The retained parent report does not bind all five unresolved grouped citations")
    member = f"{REVISION}/{REVISION}.xml"
    with ZipFile(data / "bulk.zip") as archive:
        bulk = archive.read(member)
    if fingerprint(bulk) != BULK_XML_SHA:
        raise ValueError("Unexpected original bulk member bytes")
    path = data / "api" / "ir-fee-cell-case" / f"{REVISION}.xml"

    def validate(raw):
        if fingerprint(raw) != API_XML_SHA:
            raise ValueError("Unexpected exact-revision API response bytes")
        api_law(raw, REVISION)
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(URL, path, lambda downloaded: validate(downloaded.read_bytes()))
    result = projection(bulk, rows)
    if result != projection(validate(path.read_bytes()), rows):
        raise ValueError("Exact-revision API and bulk XML projections disagree")
    return {**result, "parent_row_evidence_sha256": fingerprint(parent_raw),
            "source": {"revision": REVISION, "title": TITLE, "law_number": LAW_NUMBER,
                       "bulk_member": member, "bulk_member_sha256": BULK_XML_SHA,
                       "api_url": URL, "api_xml_sha256": API_XML_SHA,
                       "effective_date_label": "2025-04-01"},
            "confirmed_cell_references": len(result["references"]), "positive_legal_defects": 0,
            "legal_applicability": "unverified",
            "scope": "Matching source category, printed test number and literal fee cell in the fixed edition"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--parent-report", type=Path, default=ROW_REPORT)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.parent_report.read_bytes(), offline=args.offline)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored fee cell evidence differs from official XML replay")
    else:
        write_atomic(args.output, raw)
    print(result["confirmed_cell_references"], "exact test fee cells")


if __name__ == "__main__":
    main()
