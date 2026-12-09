"""Reconcile enacted and XML forms of Civil Procedure Act Article 3-3(7)(ハ)."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .asof_probe import read_asof_body
from .audit import independent
from .cite import NUM, number
from .enactments import house_document
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .prove import check, lean_list, lean_string
from .source import api_law, digest, json_bytes, write_atomic


LAW = "408AC0000000109"
INVESTMENT = "326AC0100000198"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110502036.htm"
HOUSE_SHA256 = "10f8fc9db322ae918a81327a79f8dcf108a01d70f0223341f2428da722a14222"
ADDRESS = ["3_3", "", "7"]
ARTICLE = "/Law[1]/LawBody[1]/MainProvision[1]/Part[1]/Chapter[2]/Section[1]/Article[2]"
TABLE = ARTICLE + "/Paragraph[1]/TableStruct[1]/Table[1]"
TABLE_NODES = {"Sentence", "TableStruct", "Table", "TableRow", "TableColumn"}
NUMBERED = re.compile(rf"({NUM})　(.+)")
SUBITEM = re.compile(r"([イロハニ])　(.+)")
NAMESPACE = "JPVerify.CivilJurisdictionTable"


def house_publication(root, *, offline):
    document, metadata = house_document(root, HOUSE, expected=HOUSE_SHA256, offline=offline, expanded_layout=True)
    first = document.at("CA00022")
    last = document.at("CA00024")
    lead = document.paragraphs[first][1]
    if not lead.startswith("第三条の三　次の各号に掲げる訴えは、") or first >= last:
        raise ValueError("The enacted table is outside its numbered article lead")
    grids = document.paragraph_cells[first + 1:last]
    if not grids or any(cell is None for cell in grids) or len({cell[0] for cell in grids}) != 1:
        raise ValueError("The enacted article must have one continuous jurisdiction table")
    cells = {}
    for (_, text), (_, logical, column) in zip(document.paragraphs[first + 1:last], grids, strict=True):
        cells.setdefault((logical, column), []).append(text)
    if set(cells) != {(i, j) for i in range(1, 14) for j in (1, 2)}:
        raise ValueError("The enacted table does not have the reviewed 13 two-column rows")
    for i in range(1, 14):
        heading = NUMBERED.fullmatch(cells[i, 1][0])
        if (heading is None or int(number(heading[1])) != i
                or len(cells[i, 1]) != (5 if i == 7 else 1) or len(cells[i, 2]) != 1):
            raise ValueError(f"The enacted row {i} has different item numbering or content")
    subitems = subitem_rows(cells[7, 1][1:])
    inserted = [document.paragraphs[document.at(anchor)] for anchor in ("DA00080", "DA00081")]
    expected = (
        "第百八十五条中「（平成八年法律第百九号）」の下に「第三条の三第七号ハ及び」を加え、"
        "「同号ハ」を「これらの規定」に改める。"
    )
    if (not inserted[0][1].startswith("第三条　投資信託及び投資法人に関する法律（昭和二十六年法律第百九十八号）の一部")
            or inserted[1][1] != expected):
        raise ValueError("The enacted source-law amendment does not explicitly introduce the leaf citation")
    rules = [document.paragraphs[document.at(anchor)] for anchor in ("DA00074", "DA00076", "DA00077")]
    if "政令で定める日から施行する。" not in rules[0][1] or "施行の際現に係属している訴訟" not in rules[1][1]:
        raise ValueError("The published temporal context does not repeat the reviewed legislation")
    return {"source": metadata, "lead": ["CA00022", lead],
            "cells": [{"item": i, "left": cells[i, 1], "right": cells[i, 2][0]} for i in range(1, 14)],
            "house_logical_table": grids[0][0], "item_7_subitems": subitems, "investment_act_article_185_edit": inserted,
            "commencement_and_transitional_provisions": rules}


def subitem_rows(texts):
    parsed = [SUBITEM.fullmatch(text) for text in texts]
    if any(row is None for row in parsed) or [row[1] for row in parsed] != list("イロハニ"):
        raise ValueError("The printed 第七号 subitems must appear in the order イ、ロ、ハ、ニ")
    return [{"label": value[1], "body": value[2], "printed": value[0]} for value in parsed]


def source_span(text, ref):
    start, parent_end = ref["span"]
    stop = parent_end + 1
    if (not 0 <= start < parent_end < len(text) or text[start:parent_end] != ref["quote"]
            or not text[parent_end:].startswith("ハ及び") or text[start:stop] != "平成八年法律第百九号）第三条の三第七号ハ"):
        raise ValueError("The recorded parent span does not extend to the enacted ハ citation")
    return {"span": [start, stop], "suffix_span": [parent_end, stop], "quote": text[start:stop], "suffix": text[parent_end:stop]}


def xml_projection(raw, revision, published):
    _, nodes, sentences = independent(raw, extra_kinds=TABLE_NODES)
    law = api_law(raw, revision)
    target, = [item for item in law.find("LawBody/MainProvision").iter("Article") if item.get("Num") == "3_3"]
    lead = ARTICLE + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
    if (nodes.get(ARTICLE) != ("Article", "3_3", 0, 0, 0) or nodes.get(ARTICLE + "/Paragraph[1]") != ("Paragraph", "1", 0, 0, 0)
            or sentences[lead] != published["lead"][1].partition("　")[2] or target.findall("Paragraph")[1:]):
        raise ValueError("The XML numbered article lead or main-provision address differs")
    table, = target.findall("Paragraph/TableStruct/Table")
    rows = list(table)
    if len(rows) != 17 or any(row.tag != "TableRow" for row in rows):
        raise ValueError("Unexpected physical rows in the enacted jurisdiction table")
    physical = []
    for i, row in enumerate(rows, 1):
        expected_columns = 1 if 8 <= i <= 11 else 2
        if len(row) != expected_columns or any(col.tag != "TableColumn" for col in row):
            raise ValueError(f"Unexpected column count in physical row {i}")
        cells = []
        for j, col in enumerate(row, 1):
            address = f"{TABLE}/TableRow[{i}]/TableColumn[{j}]/Sentence[1]"
            if (len(col) != 1 or col[0].tag != "Sentence" or nodes[address][0] != "Sentence" or any(nodes[address][2:])
                    or col.get("colspan", "1") != "1" or col.get("rowspan", "1") != ("5" if (i, j) == (7, 2) else "1")):
                raise ValueError(f"Unexpected active cell or span in physical row {i}, column {j}")
            value = sentences[address]
            if value != "".join(col[0].itertext()):
                raise ValueError(f"Independent raw-text readers disagree at {address}")
            cells.append({"path": address, "text": value})
        physical.append(cells)
    subitems = subitem_rows([row[0]["text"] for row in physical[7:11]])
    logical = []
    for i in range(1, 14):
        physical_index = i - 1 if i <= 7 else i + 3
        row = physical[physical_index]
        left = [row[0]["text"], *[subitem["printed"] for subitem in subitems]] if i == 7 else [row[0]["text"]]
        logical.append({"item": i, "left": left, "right": row[1]["text"]})
    if logical != published["cells"]:
        raise ValueError(f"One or more of the 26 logical cells diverges from the enactment in {revision}")
    anchored_subitems = [{**item, "row": i, "path": physical[i - 1][0]["path"]}
                         for i, item in enumerate(subitems, 8)]
    return {"article_path": ARTICLE, "table_path": TABLE, "physical_rows": len(physical), "logical_rows": len(logical),
            "matched_logical_cells": 26, "item_7_parent": physical[6][0],
            "item_7_condition": physical[6][1], "condition_rowspan": int(rows[6][1].attrib["rowspan"]),
            "item_7_subitems": anchored_subitems}


def evaluate(root, census, *, offline):
    raw = json.loads(census)
    selected = [row for row in raw["references"] if row["status"] == "numbered-table-row"]
    if (len(selected) != 15 or raw["statuses"]["numbered-table-row"] != len(selected)
            or any(row["source"]["law_candidates"] != [LAW] or row["source"]["address"] != ADDRESS
                   or row["source"]["revision"].split("_")[0] != INVESTMENT for row in selected)):
        raise ValueError("The complete source cohort has a different numbered-table address or size")
    target_groups = {(record["law"], record["date"]): record for record in raw["target_groups"]}
    published = house_publication(root, offline=offline)
    verify_source_spans(root, [row["source"] for row in selected], explicit_addresses=True)
    source_rows, editions = [], {}
    by_revision = Counter(row["target_revision"] for row in selected)
    for row in selected:
        ref = row["source"]
        src_path, src_xml = read_history_body(root, ref["revision"])
        _, nodes, sentences = independent(src_xml)
        text = sentences[ref["path"]]
        # Three trailing components follow the containing Article in the reviewed source.
        if nodes.get(ref["path"].rsplit("/", 3)[0]) != ("Article", "185", 0, 0, 0):
            raise ValueError("The citation no longer lies in Article 185 of the source Act")
        full = source_span(text, ref)
        asof = ref["asof"]
        group = target_groups[LAW, asof]
        target_xml, target_id, url = read_asof_body(root, LAW, date.fromisoformat(asof), offline=offline)
        checksum = sha256(target_xml).hexdigest()
        if (target_id != row["target_revision"] or target_id != group["revision"] or checksum != group["sha256"]
                or url != group["url"] or group["selection"] != "as-of-api"):
            raise ValueError("The official as-of response no longer corresponds to the selected citation target")
        if target_id not in editions:
            projection = xml_projection(target_xml, target_id, published)
            editions[target_id] = {"revision": target_id, "sha256": checksum, **projection, "references": by_revision[target_id]}
        edition = editions[target_id]
        if (edition["sha256"] != checksum or edition["item_7_parent"]["path"] != row["row"]["label_path"]
                or edition["item_7_parent"]["text"] != row["row"]["text"]):
            raise ValueError("The independent table disagrees with the generic parent-row result")
        resolved, = [item for item in edition["item_7_subitems"] if item["label"] == full["suffix"]]
        source_rows.append({"reference": ref, "source_sentence": text, "article": "185", "source_archive": src_path.relative_to(root).as_posix(),
                            "leaf_citation": full, "target_revision": target_id, "target_url": url,
                            "leaf_path": resolved["path"], "leaf_text": resolved["printed"], "legal_applicability": "unverified"})
    if len({(r["reference"]["revision"], r["reference"]["path"], tuple(r["leaf_citation"]["span"])) for r in source_rows}) != len(source_rows):
        raise ValueError("The cohort contains duplicate resolved source spans")
    if len(editions) != 8:
        raise ValueError("The retained authority cohort requires eight distinct target revisions")
    return {"census_sha256": sha256(census).hexdigest(), "publication": published,
            "target_editions": list(editions.values()), "references": source_rows, "legal_applicability": "unverified",
            "limits": ["The generic numbered-table-row report binds the parent item.",
                       "This focused audit independently identifies the complete leaf at the recorded address.",
                       "Exact agreement is observed in the eight official XML editions and the 2011 promulgation.",
                       "The enacted transition for litigation already pending at commencement is recorded without deciding any case."]}


def generate(report, fingerprint):
    bindings = {}
    for kind in ("full-citation-spans", "enacted-subitem-order-and-exact-leaf"):
        binding = {"kind": kind, "report_sha256": fingerprint}
        bindings[sha256(json_bytes(binding)).hexdigest()] = binding
    cite, target = bindings
    def span(row):
        citation = row["leaf_citation"]
        start, stop = citation["span"]
        return f"⟨{lean_string(row['source_sentence'])}, {start}, {stop}, {lean_string(citation['quote'])}⟩"

    def layout(row):
        items = row["item_7_subitems"]
        return ("⟨" + lean_list([item["label"] for item in items], lean_string) + ", "
                + lean_list([item["row"] for item in items], str) + f", {row['condition_rowspan']}, "
                + lean_list([item["printed"] for item in items], lean_string) + ", "
                + lean_string(row["item_7_condition"]["text"]) + "⟩")

    source = report["publication"]
    original_leaves = lean_list([r["printed"] for r in source["item_7_subitems"]], lean_string)
    original_condition = lean_string(source["cells"][6]["right"])
    return f"""namespace {NAMESPACE}

structure SourceSpan where
  text : String
  start : Nat
  stop : Nat
  quote : String

def matchesSpan (r : SourceSpan) : Bool :=
  ((r.text.toList.drop r.start).take (r.stop - r.start) == r.quote.toList) &&
  (r.quote.toList.getLast? == some 'ハ')

structure Layout where
  subitems : List String
  rows : List Nat
  span : Nat
  printed : List String
  condition : String

def matchesTable (r : Layout) : Bool :=
  (r.subitems == ["イ", "ロ", "ハ", "ニ"]) && (r.rows == [8, 9, 10, 11]) && (r.span == 5) &&
  (r.printed == {original_leaves}) && (r.condition == {original_condition})

theorem cert_{cite} :
  ({lean_list(report['references'], span)} : List SourceSpan).all matchesSpan = true := rfl
#print axioms cert_{cite}

theorem cert_{target} :
  ({lean_list(report['target_editions'], layout)} : List Layout).all matchesTable = true := rfl
#print axioms cert_{target}

end {NAMESPACE}
""".encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--census", type=Path, default=Path("data/history-source-unqualified-census-final.json"))
    for name in ("output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = (args.census, args.output, args.lean_output, args.proof_manifest)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("The census and evidence require different paths")
    report = evaluate(args.data, args.census.read_bytes(), offline=args.offline)
    output = json_bytes(report)
    fingerprint = sha256(output).hexdigest()
    lean, bindings = generate(report, fingerprint)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": fingerprint,
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = ((args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest))
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The two enacted provisions and all raw observations differ from retained evidence")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "CivilJurisdictionTableCertificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, exact in artifacts:
            write_atomic(path, exact)
    print(len(report["references"]), "full citations in", len(report["target_editions"]),
          "XML editions, and", len(bindings), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
