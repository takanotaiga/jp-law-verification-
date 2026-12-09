"""Recheck the Article 31 water-meter citation in every listed e-Gov edition."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import independent
from .counted_reference_witness import FINDINGS, projection
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


LAW = "405M50000400070"
SPEC = FINDINGS[1]
NAMESPACE = "JPVerify.WaterMeterHistoryCertificates"
INVENTORY = Path("evidence/water-meter-history-api-inventory.json")
BASELINE = Path("evidence/counted-reference-witnesses.json")


def table_projection(law):
    article, = law.findall("./LawBody/SupplProvision[1]/Chapter[@Num='7']/Article[@Num='31']")
    data, layout = [], []
    for number in (2, 3):
        table, = article.findall(f"./Paragraph[@Num='1']/Item[@Num='{number}']/TableStruct/Table")
        rows = list(table)

        def cells(row):
            if row.tag != "TableRow" or any(cell.tag != "TableColumn" for cell in row):
                raise ValueError("Unrecognized water-meter table row")
            return ["".join(cell.itertext()).strip() for cell in row]

        header = cells(rows[0])
        if len(header) != 5 or header[1] != "種類":
            raise ValueError("Unrecognized water-meter table header")
        if header[0] == "口径" and all(cell.get("rowspan", "1") == "1" for cell in rows[0]):
            bands, header_rows = rows[1:], 1
        elif (header[0] == "" and cells(rows[1]) == ["口径"] and rows[1][0].get("colspan") == "2"
                and [cell.get("rowspan", "1") for cell in rows[0]] == ["1", "1", "2", "2", "2"]):
            bands, header_rows = rows[2:], 2
        else:
            raise ValueError("Unrecognized diameter-label layout")
        table_rows = []
        for row in bands:
            if ([cell.get("colspan", "1") for cell in row] != ["2", "1", "1", "1"]
                    or any(cell.get("rowspan", "1") != "1" for cell in row)):
                raise ValueError("The diameter and flow columns no longer match the reviewed table")
            table_rows.append(cells(row))
        diameters = {row[0] for row in table_rows}
        if not diameters or len(diameters) != len(table_rows) or "" in diameters:
            raise ValueError("Diameter headings must identify every row exactly once")
        data.append({"item": number, "diameter_heading": "口径", "meter_types": header[2:], "values": table_rows})
        layout.append({"item": number, "header_rows": header_rows, "data_rows": len(table_rows)})
    return data, layout


def observe(raw):
    witness = projection(raw, SPEC)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    article = witness["article"]["path"]
    parent = article + "/Paragraph[1]"
    items = []
    for number in range(1, 6):
        path = parent + f"/Item[{number}]"
        sentence = path + "/ItemSentence[1]/Sentence[1]"
        if nodes.get(path) != ("Item", str(number), 0, 0, 0) or any(nodes[sentence][2:]):
            raise ValueError("The active numbered inspection-method items cannot be reconstructed")
        items.append({"number": number, "path": sentence, "text": sentences[sentence]})
    text = witness["citation"]["text"]
    if (not text.startswith("前項に規定する流量") or "以下この項において" not in text
            or not items[1]["text"].startswith("小流検査における流量は")
            or not items[2]["text"].startswith("大流検査における流量は")):
        raise ValueError("The wording of the candidate and its neighboring items differs")
    subtree = {"nodes": {}, "sentences": {}}
    printed_numbers = []
    for path, node in nodes.items():
        if not (path == article or path.startswith(article + "/")) or "/TableStruct[" in path:
            continue
        relative = path.removeprefix(article)
        if node[0] == "Sentence":
            ordinal = path.rsplit("[", 1)[1][:-1]
            if node[1] not in ("", ordinal):
                raise ValueError("An explicit XML sentence number conflicts with its position")
            printed_numbers.append(node[1])
            subtree["sentences"][relative] = sentences[path]
            node = (node[0], ordinal, *node[2:])
        subtree["nodes"][relative] = node
    return witness, items, sha256(json_bytes(subtree)).hexdigest(), printed_numbers


def evaluate(root, *, offline):
    inventory = INVENTORY.read_bytes()
    listing = json.loads(inventory)
    revisions = sorted(listing["revisions"], key=lambda row: (row["amendment_enforcement_date"], row["law_revision_id"]))
    ids = [row["law_revision_id"] for row in revisions]
    if listing["law_info"]["law_id"] != LAW or not ids or len(ids) != len(set(ids)) or SPEC["revision"] not in ids:
        raise ValueError("The pinned history inventory requires distinct e-Gov revisions of the reviewed ordinance")
    prior = BASELINE.read_bytes()
    reviewed = next(row for row in json.loads(prior)["observations"] if row["api_source"]["revision"] == SPEC["revision"])
    rows = []
    reference = None
    for entry in revisions:
        revision = entry["law_revision_id"]
        if not revision.startswith(LAW + "_"):
            raise ValueError("The inventory contains a revision of another law")
        url = f"{API}/law_data/{revision}?response_format=xml"
        archive = root / "api" / "historical-text" / f"{revision}.xml"
        if not archive.exists():
            if offline:
                raise FileNotFoundError(archive)
            fetch(url, archive, lambda p: api_law(p.read_bytes(), revision))
        raw = archive.read_bytes()
        law = api_law(raw, revision)
        witness, items, subtree, sentence_numbers = observe(raw)
        tables, layout = table_projection(law)
        if any(witness[key] != reviewed[key] for key in witness):
            raise ValueError(f"Reference position or text differs from the reviewed edition in {revision}")
        if reference is None:
            reference = {"witness": witness, "items": items, "prose_projection_sha256": subtree,
                         "normalized_flow_tables": tables}
        elif reference["prose_projection_sha256"] != subtree or reference["normalized_flow_tables"] != tables:
            raise ValueError(f"The Article 31 prose or normalized flow data differs in {revision}")
        rows.append({"revision": revision, "date": entry["amendment_enforcement_date"],
                     "amendment": entry["amendment_law_num"], "source_sha256": sha256(raw).hexdigest(),
                     "url": url, "archive": archive.relative_to(root).as_posix(), "citation": witness["citation"],
                     "preceding_paragraphs": witness["preceding_local_paragraphs"], "table_layout": layout,
                     "raw_prose_sentence_numbers": sentence_numbers})
    return {"law": LAW, "inventory": {"path": INVENTORY.as_posix(), "sha256": sha256(inventory).hexdigest(),
                                      "url": f"{API}/law_revisions/{LAW}?response_format=json"},
            "prior_witness_sha256": sha256(prior).hexdigest(), "revision_count": len(rows),
            "first_date": rows[0]["date"], "last_date": rows[-1]["date"], "observation": reference, "editions": rows,
            "status": "same-citation-and-predecessor-shortage-in-pinned-api-history",
            "limitations": ["The 1993 gazette and original drafting history remain unverified.",
                            "The adjacent small-flow and large-flow items are context for interpretation only.",
                            "Table comparison accepts the verified one- and two-row headers and strips cell-edge whitespace.",
                            "A blank or matching prose sentence Num is canonicalized to its recorded XML ordinal.",
                            "The theorem checks the encoded wording and local locations, without deciding applicability."]}


def generate(report):
    checksum = sha256(json_bytes(report)).hexdigest()
    binding = {"report_sha256": checksum, "kind": "unchanged-text-with-too-few-preceding-paragraphs",
               "edition_count": report["revision_count"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    rows = lean_list(report["editions"], lambda row: f'({len(row["preceding_paragraphs"])}, {lean_string(row["citation"]["text"])})')
    source = report["observation"]["witness"]["citation"]
    text = lean_string(source["text"])
    count = source["required_predecessors"]
    lean = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192
def observations : List (Nat × String) := {rows}
theorem cert_{identifier} :
  observations.length = {report["revision_count"]} ∧
  observations.all (fun row => decide (row.1 < {count}) && row.2 == {text}) = true := ⟨rfl, rfl⟩
#print axioms cert_{identifier}
end {NAMESPACE}
"""
    return lean.encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, offline=args.offline)
    result = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(result).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((Path("evidence/water-meter-history.json"), result),
             (Path("evidence/cases/WaterMeterHistoryCertificates.lean"), lean),
             (Path("evidence/water-meter-history-certificates.json"), manifest))
    if args.verify and any(path.read_bytes() != data for path, data in files):
        raise ValueError("The official edition history differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, data in files:
            write_atomic(path, data)
    print(report["revision_count"], "official editions with the same citation and too few preceding paragraphs")


if __name__ == "__main__":
    main()
