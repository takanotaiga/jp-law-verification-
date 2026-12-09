"""Trace Local Tax Act read-replacement cells to the wording they quote."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile, TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .analyze import json_text
from .audit import independent
from .cite import NUM, key, number
from .counted_reference_index import source_bytes
from .counted_supplement import STATUS, supplement_attributes
from .counted_supplement_coverage import REFERENCE_FIELDS
from .index import visible
from .prove import check, lean_list, lean_string
from .source import api_law, digest, json_bytes, write_atomic


LAW = "325AC0000000226"
SCOPE = "/Law[1]/LawBody[1]/SupplProvision[1]"
MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
CELL = re.compile(r"(?P<table>.+/TableStruct\[1\]/Table\[1\])/TableRow\[(?P<row>[1-9]\d*)\]"
                  r"/TableColumn\[2\]/Sentence\[1\]")
UPPER = re.compile(rf"第({NUM})条((?:の{NUM})*)(第{NUM}項(?:(?:、|及び)第{NUM}項)*)")
PARAGRAPH = re.compile(rf"第({NUM})項")
READ_REPLACEMENT = re.compile(
    r"次の表の上欄に掲げる規定中同表の中欄に掲げる字句は、それぞれ同表の下欄に掲げる字句"
    r"(?:とする|に読み替えるものとする)。\Z"
)
NAMESPACE = "JPVerify.LocalTaxSubstitutionTableCertificates"
PRESENT = "read-replacement-quotation-present-in-anchored-main-text"
ABSENT = "read-replacement-quotation-missing-in-anchored-main-text"


@dataclass(frozen=True)
class Cell:
    path: str
    text: str
    attributes: dict


def align(table, path, sentences):
    """Project visible table columns using the XML horizontal and vertical spans."""
    grid = {}
    rows = table.findall("TableRow")
    for index, row in enumerate(rows, 1):
        column = 1
        for ordinal, element in enumerate(row.findall("TableColumn"), 1):
            while (index, column) in grid:
                column += 1
            source = f"{path}/TableRow[{index}]/TableColumn[{ordinal}]"
            intro = source + "/Sentence[1]"
            text = visible(element).strip()
            if intro not in sentences or text != sentences[intro].strip():
                raise ValueError(f"The table cell disagrees with the independent sentence: {source}")
            width = int(element.get("colspan", "1"))
            height = int(element.get("rowspan", "1"))
            if not 0 < width <= 3 or not 0 < height <= len(rows) - index + 1:
                raise ValueError(f"Invalid XML table span at {source}")
            cell = Cell(source, text, dict(element.attrib))
            for r in range(index, index + height):
                for c in range(column, column + width):
                    if c > 3 or (r, c) in grid:
                        raise ValueError(f"Overlapping or off-grid XML table cell: {source}")
                    grid[r, c] = cell
            column += width
        if any((index, c) not in grid for c in range(1, 4)):
            raise ValueError(f"The replacement table row has fewer than three columns: {path} row {index}")
    return grid


def upper_cell(grid, row):
    current = grid[row, 1]
    bridge = [current]
    while not current.text:
        earlier = grid.get((row - 1, 1))
        if (earlier is None or current.attributes.get("BorderTop") != "none"
                or earlier.attributes.get("BorderBottom") != "none"):
            raise ValueError(f"An empty upper cell has no verified continuous border: {current.path}")
        bridge.append(earlier)
        current = earlier
        row -= 1
    return current, bridge


def addressing(text):
    match = UPPER.fullmatch(text)
    if match is None:
        raise ValueError(f"Unsupported upper-cell prescription: {text}")
    article = key(match[1], match[2])
    paragraphs = [number(value) for value in PARAGRAPH.findall(match[3])]
    if len(paragraphs) != len(set(paragraphs)):
        raise ValueError(f"Duplicate paragraph in the upper cell: {text}")
    return article, paragraphs


def active_main_paragraphs(nodes, article, paragraphs):
    section, = [path for path, node in nodes.items()
                if path.startswith(MAIN + "/") and node == ("Article", article, 0, 0, 0)]
    prefix = re.compile(re.escape(section) + r"/Paragraph\[[1-9]\d*\]")
    for printed in paragraphs:
        path, = [p for p, node in nodes.items() if node == ("Paragraph", printed, 0, 0, 0) and prefix.fullmatch(p)]
        yield printed, path


def matches(text, scope, nodes, sentences):
    hits = []
    direct = re.compile(re.escape(scope) + r"/ParagraphSentence\[[1-9]\d*\]/Sentence\[[1-9]\d*\]")
    for path, sentence in sentences.items():
        if direct.fullmatch(path) and not any(nodes[path][2:]):
            for match in re.finditer(re.escape(text), sentence):
                hits.append({"path": path, "span": list(match.span()), "text": sentence})
    return hits


def selected_rows(receipt, report):
    fingerprint = sha256()
    observed = 0
    selected = defaultdict(list)
    keys = set()
    for line in receipt:
        fingerprint.update(line)
        observed += 1
        ref = json.loads(line)
        if not (ref["source_hint"]["host_law"] == LAW and ref["source_hint"]["law_number_key"] is None
                and ref["quote"].endswith("条") and ref["xml_observation"]["status"] == "counted-relative-source-unresolved"):
            continue
        identity = (ref["revision"], ref["path"], tuple(ref["span"]))
        if identity in keys or ref["status"] != STATUS or ref["target_scope"] != SCOPE:
            raise ValueError(f"Unexpected citation context in the unnumbered Local Tax Act population: {identity}")
        keys.add(identity)
        selected[ref["revision"]].append(ref)
    if (fingerprint.hexdigest() != report["output_receipt_sha256"] or observed != report["references"]
            or len(keys) != 156 or len(selected) != 26 or any(len(rows) != 6 for rows in selected.values())):
        raise ValueError("The complete unnumbered Local Tax Act group does not match the pinned audit")
    return selected


def observed_row(ref, grid, path, nodes, sentences):
    source = ref["path"]
    row = int(path["row"])
    middle, replacement = grid[row, 2], grid[row, 3]
    if source != middle.path + "/Sentence[1]" or nodes[source][0] != "Sentence" or any(nodes[source][2:]):
        raise ValueError("The selected relative phrase is not in an active middle-column cell")
    start, end = ref["span"]
    if (sentences[source] != ref["source_sentence"] or not 0 <= start < end <= len(middle.text)
            or middle.text[start:end] != ref["quote"] or not replacement.text):
        raise ValueError("The selected middle-cell wording or its replacement differs")
    owner = ref["owner"]
    prose = re.compile(re.escape(owner) + r"/ParagraphSentence\[[1-9]\d*\]/Sentence\[[1-9]\d*\]")
    (context_path, context), = [(path, text) for path, text in sentences.items()
                                if prose.fullmatch(path) and READ_REPLACEMENT.search(text)]
    if any(nodes[context_path][2:]):
        raise ValueError("The read-replacement instruction is inactive")
    heading, bridge = upper_cell(grid, row)
    article, paragraphs = addressing(heading.text)
    target = [{"article": article, "paragraph": number, "path": scope,
               "exact_middle_cell_matches": matches(middle.text, scope, nodes, sentences)}
              for number, scope in active_main_paragraphs(nodes, article, paragraphs)]
    reference = {field: ref[field] for field in REFERENCE_FIELDS}
    return {"reference": reference, "owner_article": owner.rsplit("/", 1)[0],
            "owner_printed_address": [nodes[owner.rsplit("/", 1)[0]][1], nodes[owner][1]],
            "read_replacement_instruction": {"path": context_path, "text": context},
            "upper_cell": {"path": heading.path, "text": heading.text,
                           "scope": "explicit-upper-cell" if len(bridge) == 1 else "open-border-continuation",
                           "border_chain": [{"path": cell.path, "attributes": cell.attributes}
                                            for cell in reversed(bridge)]},
            "quoted_wording": middle.text, "replacement": {"path": replacement.path, "text": replacement.text},
            "target_paragraphs": target,
            "comparison": PRESENT if all(item["exact_middle_cell_matches"] for item in target) else ABSENT,
            "legal_applicability": "unverified"}


def evaluate(root, db, baseline, receipt, outgoing):
    report = json.loads(baseline)
    selected = selected_rows(receipt, report)
    if digest(root / "bulk.zip") != report["bulk_sha256"]:
        raise ValueError("The source archive differs from the supplementary audit")
    counts, layouts, multiplicity = Counter(), Counter(), Counter()
    examples, witnesses = {}, set()
    fingerprint = sha256()
    with ZipFile(root / "bulk.zip") as archive:
        for revision, rows in sorted(selected.items()):
            raw, checksum = source_bytes(root, archive, db, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            meta = supplement_attributes(raw, revision)[SCOPE]
            law = ET.fromstring(raw)
            if law.tag != "Law":
                law = api_law(raw, revision)
            grids = {}
            for ref in rows:
                if ref["supplement"] != meta or meta["amend_law_num"] is not None or ref["source_sha256"] != checksum:
                    raise ValueError("The unnumbered supplement and its source digest do not match the receipt")
                path = CELL.fullmatch(ref["path"])
                if path is None or not path["table"].startswith(ref["owner"] + "/"):
                    raise ValueError("A selected occurrence is not a direct replacement-table cell")
                table = path["table"]
                if table not in grids:
                    element = law.find(table.removeprefix("/Law[1]/"))
                    if element is None:
                        raise ValueError(f"The raw XML lacks the replacement table: {table}")
                    grids[table] = align(element, table, sentences)
                row = observed_row(ref, grids[table], path, nodes, sentences)
                examples.setdefault(ref["path"], row)
                counts[row["comparison"]] += 1
                layouts[row["upper_cell"]["scope"]] += 1
                for target in row["target_paragraphs"]:
                    values = target["exact_middle_cell_matches"]
                    multiplicity[len(values)] += 1
                    for hit in values:
                        start, stop = hit["span"]
                        witnesses.add((hit["text"], start, stop, row["quoted_wording"]))
                encoded = (json_text(row) + "\n").encode()
                outgoing.write(encoded)
                fingerprint.update(encoded)
    return {"supplement_report_sha256": sha256(baseline).hexdigest(),
            "supplement_receipt_sha256": report["output_receipt_sha256"], "publication_receipt_sha256": fingerprint.hexdigest(),
            "bulk_sha256": report["bulk_sha256"], "references": sum(counts.values()), "revisions": len(selected),
            "status_counts": dict(counts), "scope_evidence_counts": dict(layouts),
            "total_target_paragraph_occurrences": sum(multiplicity.values()),
            "target_occurrences_by_exact_match_count": dict(multiplicity),
            "examples_by_source_path": examples, "text_witnesses": sorted(witnesses),
            "limitations": ["This checks the scope and literal text of selected Local Tax Act replacement tables in the pinned XML.",
                            "Upper-cell lookup treats a run of blank cells with explicit open borders as a continuation.",
                            "The middle cells quote the affected main text and are not ordinary relative references in their host supplement.",
                            "The applicable taxpayers, dates, triggering events, and legal effects of substitutions are unverified."]}


def generate(report):
    clauses = [f"⟨{lean_string(text)}, {start}, {stop}, {lean_string(phrase)}⟩"
               for text, start, stop, phrase in report["text_witnesses"]]
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "witness_count": len(clauses),
               "publication_receipt_sha256": report["publication_receipt_sha256"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    lean = f"""namespace {NAMESPACE}

set_option maxRecDepth 8192
set_option maxHeartbeats 0

structure Witness where
  mainText : String
  start : Nat
  stop : Nat
  quotation : String

def matchesText (w : Witness) : Bool :=
  ((w.mainText.toList.drop w.start).take (w.stop - w.start)) == w.quotation.toList

theorem cert_{identifier} :
  ({lean_list(clauses, str)} : List Witness).all matchesText = true := rfl
#print axioms cert_{identifier}

end {NAMESPACE}
""".encode()
    return lean, {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--supplement-report", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--supplement-rows", type=Path, default=Path("data/counted-supplement.jsonl"))
    for name in ("output", "rows", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = (args.db, args.supplement_report, args.supplement_rows, args.output, args.rows, args.lean_output, args.proof_manifest)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("Index, input evidence and generated artifacts require distinct paths")
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          args.supplement_rows.open("rb") as incoming,
          NamedTemporaryFile(dir=args.rows.parent, delete=False) as outgoing):
        temporary = Path(outgoing.name)
        try:
            report = evaluate(args.data, db, args.supplement_report.read_bytes(), incoming, outgoing)
            lean, bindings = generate(report)
            output = json_bytes(report)
            manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings,
                                   "report_sha256": sha256(output).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                                   "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
            artifacts = (args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest)
            if args.verify and any(path.read_bytes() != expected for path, expected in artifacts):
                raise ValueError("The text-scope audit differs from retained evidence")
            with TemporaryDirectory() as work:
                proof = Path(work) / "LocalTaxSubstitutionTableCertificates.lean"
                proof.write_bytes(lean)
                valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
                if not valid:
                    raise SystemExit(diagnostic)
            if not args.verify:
                for path, expected in artifacts:
                    write_atomic(path, expected)
            outgoing.flush()
            temporary.replace(args.rows)
        finally:
            temporary.unlink(missing_ok=True)
    print(report["references"], "Local Tax Act read-replacement cells", report["status_counts"], flush=True)


if __name__ == "__main__":
    main()
