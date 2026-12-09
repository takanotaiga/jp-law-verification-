"""Replay the published 1962 administrative-appeal transition across its XML excerpts."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .counted_supplement import STATUS, supplement_attributes
from .enactments import house_document
from .prove import check, lean_list
from .source import json_bytes, write_atomic


AMENDMENT = "昭和三七年九月一五日法律第一六一号"
HOUSE_URL = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04119620915161.htm"
HOUSE_SHA256 = "327848373aaf7f6bb9d7569268d279358d2abdb5d5f081beb16ce179b1157f4d"
PARAGRAPH_NINE = "前八項に定めるもののほか、この法律の施行に関して必要な経過措置は、政令で定める。"
NAMESPACE = "JPVerify.CountedSupplement1962Certificates"


def matching_references(receipt, census):
    fingerprint = sha256()
    count, matches, keys = 0, [], set()
    for line in receipt:
        fingerprint.update(line)
        count += 1
        row = json.loads(line)
        if row["supplement"]["amend_law_num"] != AMENDMENT:
            continue
        key = (row["revision"], row["path"], tuple(row["span"]))
        if (key in keys or row["status"] != STATUS or row["source_sentence"] != PARAGRAPH_NINE
                or row["quote"] != "前八項"):
            raise ValueError("The 1962 cohort contains a duplicate or an unverified citation formula")
        keys.add(key)
        matches.append(row)
    if fingerprint.hexdigest() != census["output_receipt_sha256"] or count != census["references"] or not matches:
        raise ValueError("The input receipt differs from the pinned supplementary census")
    return matches


def published_supplement(root, *, offline):
    document, source = house_document(root, HOUSE_URL, offline=offline, expected=HOUSE_SHA256, expanded_layout=True)
    heading = document.at("DA02393")
    if document.paragraphs[heading][1] != "附　則":
        raise ValueError("Supplementary heading differs from the anchored House transcription")
    original = []
    for number in range(1, 11):
        anchor = f"DA{2393 + number:05}"
        position = document.at(anchor)
        printed, _, body = document.paragraphs[position][1].partition("　")
        if position != heading + number or int(printed) != number or not body:
            raise ValueError(f"Unexpected supplementary paragraph at {anchor}")
        original.append({"number": number, "anchor": anchor, "text": body})
    if heading + len(original) + 1 != len(document.paragraphs) or original[8]["text"] != PARAGRAPH_NINE:
        raise ValueError("The anchored supplement is incomplete or its counted citation differs")
    return source, original


def text_variation(published, xml):
    return [{"published_span": [i, j], "xml_span": [a, b], "published_text": published[i:j], "xml_text": xml[a:b]}
            for operation, i, j, a, b in SequenceMatcher(None, published, xml, autojunk=False).get_opcodes()
            if operation != "equal"]


def project(raw, checksum, ref, original):
    scope, path, owner = ref["target_scope"], ref["path"], ref["owner"]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    attrs = supplement_attributes(raw, ref["revision"])[scope]
    if attrs != ref["supplement"] or attrs["amend_law_num"] != AMENDMENT:
        raise ValueError(f"Supplement attributes differ for {ref['revision']}")
    direct_paragraph = re.compile(re.escape(scope) + r"/Paragraph\[([1-9]\d*)\]")
    direct_sentence = re.compile(re.escape(scope) + r"(/Paragraph\[[1-9]\d*\])/ParagraphSentence\[\d+\]/Sentence\[\d+\]")
    bodies = {}
    for sentence_path, text in sentences.items():
        match = direct_sentence.fullmatch(sentence_path)
        if match:
            bodies.setdefault(scope + match[1], []).append(text)
    retained = []
    for node_path, (kind, printed, *flags) in nodes.items():
        match = direct_paragraph.fullmatch(node_path)
        if not match:
            continue
        if kind != "Paragraph" or any(flags) or node_path not in bodies:
            raise ValueError(f"Unsupported direct paragraph structure at {node_path}")
        number = int(printed)
        xml = "".join(bodies[node_path])
        if not 1 <= number <= len(original):
            raise ValueError(f"Unmatched printed paragraph {number}")
        published = original[number - 1]["text"]
        row = {"number": number, "path": node_path, "text_sha256": sha256(xml.encode()).hexdigest()}
        if xml != published:
            row["variation"] = text_variation(published, xml)
        retained.append(row)
    numbers = [row["number"] for row in retained]
    start, stop = ref["span"]
    if (numbers != sorted(set(numbers)) or nodes.get(owner) != ("Paragraph", "9", 0, 0, 0)
            or not direct_paragraph.fullmatch(owner) or "".join(bodies[owner]) != PARAGRAPH_NINE
            or not path.startswith(owner + "/") or nodes.get(path, (None,))[0] != "Sentence" or any(nodes[path][2:])
            or not 0 <= start < stop <= len(PARAGRAPH_NINE) or checksum != ref["source_sha256"]
            or sentences[path] != PARAGRAPH_NINE or sentences[path][start:stop] != ref["quote"]):
        raise ValueError(f"Raw XML does not repeat supplementary paragraph 9 at {path}")
    preceding = [n for n in numbers if n < 9]
    missing = [item["number"] for item in original[:8] if item["number"] not in preceding]
    expected = "counted-relative-insufficient-siblings" if missing else "address-range-resolved"
    prior = ref["xml_observation"]
    if (prior["status"] != expected or (missing and attrs["extract"] != "true")
            or (not missing and prior["paths"] != [r["path"] for r in retained if r["number"] < 9])):
        raise ValueError("The result differs from the original XML-only classification")
    return {"supplement": attrs, "reference": {key: ref[key] for key in (
        "revision", "path", "owner", "target_scope", "source_sha256", "span", "quote", "status")},
        "retained_paragraphs": retained, "omitted_preceding_numbers": missing, "xml_only_status": prior["status"],
        "classification": "extract-omits-original-targets" if missing else "extract-retains-all-original-target-numbers",
        "legal_applicability": "unverified"}


def evaluate(root, db, report, receipt, *, offline):
    census = json.loads(report)
    references = matching_references(receipt, census)
    publication, original = published_supplement(root, offline=offline)
    projections = []
    with ZipFile(root / "bulk.zip") as archive:
        for ref in references:
            revision = ref["revision"]
            raw, checksum = source_bytes(root, archive, db, revision)
            law, date, title, distribution, locator = db.execute(
                "SELECT law,label_date,title,source,locator FROM revision WHERE id=?", (revision,)
            ).fetchone()
            row = project(raw, checksum, ref, original)
            row["source"] = {"law": law, "edition_label_date": date, "title": title,
                             "distribution": distribution, "locator": locator, "sha256": checksum,
                             "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"}
            projections.append(row)
    missing = [row for row in projections if row["omitted_preceding_numbers"]]
    variations = [row for row in projections if any("variation" in p for p in row["retained_paragraphs"])]
    patterns = Counter(tuple(row["omitted_preceding_numbers"]) for row in projections)
    return {"supplement_report_sha256": sha256(report).hexdigest(),
            "supplement_receipt_sha256": census["output_receipt_sha256"], "amendment": AMENDMENT,
            "publication": publication, "published_preceding_numbers": list(range(1, 9)),
            "promulgated_paragraphs": original, "projections": projections,
            "edition_count": len({r["reference"]["revision"] for r in projections}),
            "host_laws": len({r["source"]["law"] for r in projections}),
            "short_projections": len(missing), "host_laws_with_short_projections": len({r["source"]["law"] for r in missing}),
            "omission_patterns": [{"omitted": list(key), "count": count} for key, count in sorted(patterns.items())],
            "projected_paragraph_text_variation_count": sum("variation" in p for r in variations for p in r["retained_paragraphs"]),
            "text_variation_revisions": [r["reference"]["revision"] for r in variations],
            "legal_applicability": "unverified",
            "limitations": ["The House HTML is an official transcription; its differences from XML are not adjudicated here.",
                            "The numerical checks concern physically retained XML paragraphs and the source scope.",
                            "This comparison leaves transitional applicability and legal effect unverified."]}


def certificate_source(report, report_hash):
    original = lean_list(report["published_preceding_numbers"], str)
    bindings, declarations = {}, []
    groups = {}
    for row in report["projections"]:
        present = tuple(p["number"] for p in row["retained_paragraphs"] if p["number"] < 9)
        omissions = tuple(row["omitted_preceding_numbers"])
        groups.setdefault((present, omissions), []).append(row["reference"])
    for (present, omissions), references in sorted(groups.items()):
        binding = {"report_sha256": report_hash, "visible_preceding_numbers": list(present),
                   "omitted_preceding_numbers": list(omissions), "references_sha256": sha256(json_bytes(references)).hexdigest(),
                   "projections": len(references)}
        certificate = sha256(json_bytes(binding)).hexdigest()
        bindings[certificate] = binding
        expected = lean_list(omissions, str)
        shown = lean_list(present, str)
        declarations.append(
            f"theorem cert_{certificate} :\n"
            f"  ({original} : List Nat).filter (fun n => !({shown} : List Nat).contains n) = {expected} := rfl\n"
            f"#print axioms cert_{certificate}\n"
        )
    return (f"namespace {NAMESPACE}\n\n" + "\n".join(declarations) + f"\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--supplement-report", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--supplement-rows", type=Path, default=Path("data/counted-supplement.jsonl"))
    for name in ("output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = (args.db, args.supplement_report, args.supplement_rows, args.output, args.lean_output, args.proof_manifest)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("All database, input and output paths must be distinct")
    with (args.supplement_rows.open("rb") as receipt,
          sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db):
        report = evaluate(args.data, db, args.supplement_report.read_bytes(), receipt, offline=args.offline)
    raw = json_bytes(report)
    report_hash = sha256(raw).hexdigest()
    lean, bindings = certificate_source(report, report_hash)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": report_hash,
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": sha256(Path("lean-toolchain").read_bytes()).hexdigest()})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The 1962 comparison or its proof manifest differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(report["projections"]), "published paragraph projections,", report["short_projections"],
          "omitting predecessors,", len(bindings), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
