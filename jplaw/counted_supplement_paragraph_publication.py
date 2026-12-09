"""Compare relative paragraph windows across published supplements and e-Gov extracts."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile

from .analyze import json_text
from .audit import independent
from .cite import COUNTED_RELATIVE, number
from .counted_reference_index import source_bytes
from .counted_supplement import supplement_attributes
from .counted_supplement_article_publication import (
    AGREEMENT, DIFFERENCE, GRADES, OMISSION, VISIBLE_RANGE, VISIBLE_SHORT, group_rows,
)
from .counted_supplement_coverage import REFERENCE_FIELDS
from .enactments import house_document
from .ndl_history import law_number_key
from .prove import check, lean_list
from .source import digest, json_bytes, write_atomic


HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
PARAGRAPH = re.compile(r"([0-9０-９]+)\s+(.+)")
NAMESPACE = "JPVerify.CountedSupplementParagraphPublications"


def published(root, spec, *, offline):
    path = spec["house_path"]
    if not re.fullmatch(r"(?:housei|houritsu)/[a-z0-9]+\.htm", path):
        raise ValueError("Expected a House enactment path")
    document, source = house_document(root, HOUSE + path, offline=offline, expected=spec["sha256"],
                                      expanded_layout=True)
    start = document.at(spec["supplement_anchor"])
    last = document.at(spec["paragraph_anchors"][-1])
    scope = document.paragraphs[start:last + 1]
    if not scope or "".join(scope[0][1].split()) != "附則":
        raise ValueError("The anchored publication scope is not supplementary text")
    paragraphs = [{"number": int(match[1]), "anchor": anchor, "body": match[2]}
                  for anchor, body in scope[1:] if (match := PARAGRAPH.fullmatch(body))]
    if ([row["anchor"] for row in paragraphs] != spec["paragraph_anchors"]
            or [row["number"] for row in paragraphs] != list(range(1, len(paragraphs) + 1))):
        raise ValueError("The original paragraphs must have consecutive numbers and the expected anchors")
    formula = COUNTED_RELATIVE.fullmatch(spec["relative"])
    if formula is None:
        raise ValueError("The cohort configuration requires a counted relative phrase")
    direction, numeral, kind = formula.groups()
    count = int(number(numeral))
    if direction != "前" or kind != "項" or not 0 < count < len(paragraphs):
        raise ValueError("The original publication does not have the required preceding paragraphs")
    if not paragraphs[-1]["body"].startswith(spec["relative"]):
        raise ValueError("The anchored source paragraph does not begin with the expected phrase")
    return {"source": source, "contiguous_publication": scope, "paragraphs": paragraphs,
            "supplement_anchor": spec["supplement_anchor"], "source_paragraph": paragraphs[-1]["number"],
            "relative": spec["relative"], "count": count, "original_preceding_targets": paragraphs[-count - 1:-1]}


def observe(name, ref, raw_scope, nodes, sentences, checksum, original):
    scope, path, owner = (ref[key] for key in ("target_scope", "path", "owner"))
    origin = raw_scope[scope]
    current = original["source_paragraph"]
    count = original["count"]
    start, stop = ref["span"]
    source_body = original["paragraphs"][-1]["body"]
    tagged_sentence = nodes.get(path, (None,))
    if (origin != ref["supplement"] or law_number_key(origin["amend_law_num"] or "") != name
            or checksum != ref["source_sha256"] or tagged_sentence[0] != "Sentence" or any(tagged_sentence[2:])
            or path != owner + "/ParagraphSentence[1]/Sentence[1]" or nodes.get(owner) != ("Paragraph", str(current), 0, 0, 0)
            or sentences[path] != ref["source_sentence"] or sentences[path] != source_body
            or not 0 <= start < stop <= len(source_body) or source_body[start:stop] != ref["quote"]):
        raise ValueError(f"Original source paragraph differs from the indexed citation: {ref['revision']} {path}")
    direct = re.compile(re.escape(scope) + r"/Paragraph\[([1-9]\d*)\]")
    visible = sorted((int(match[1]), address, values) for address, values in nodes.items()
                     if values[0] == "Paragraph" and (match := direct.fullmatch(address)))
    source_position, = [i for i, (_, address, _) in enumerate(visible) if address == owner]
    preceding = []
    for position, address, values in visible[:source_position]:
        printed = int(values[1])
        if any(values[2:]) or not 0 < printed < current:
            raise ValueError(f"Unsupported preceding paragraph in {ref['revision']} at {address}")
        direct_prose = re.compile(re.escape(address) + r"/ParagraphSentence\[\d+\]/Sentence\[\d+\]")
        prose = [sentence for sentence in sentences if direct_prose.fullmatch(sentence)]
        if not prose or any(any(nodes[sentence][2:]) for sentence in prose):
            raise ValueError(f"The preceding paragraph has no directly comparable prose: {address}")
        body = "".join(sentences[sentence] for sentence in prose)
        equivalent = body == original["paragraphs"][printed - 1]["body"]
        entry = {"position": position, "path": address, "number": printed,
                 "direct_prose_sha256": sha256(body.encode()).hexdigest(), "direct_prose_agrees_with_publication": equivalent}
        if not equivalent:
            entry["xml_direct_prose"] = body
        preceding.append(entry)
    numbers = [row["number"] for row in preceding]
    if numbers != sorted(set(numbers)):
        raise ValueError("Displayed preceding paragraph identities are ambiguous or out of order")
    expected_numbers = [row["number"] for row in original["original_preceding_targets"]]
    window = preceding[-count:] if len(preceding) >= count else []
    window_numbers = [row["number"] for row in window]
    status = VISIBLE_RANGE if window else VISIBLE_SHORT
    disposition = OMISSION if not window else AGREEMENT if window_numbers == expected_numbers else DIFFERENCE
    earlier = ref["xml_observation"]
    if (earlier["status"] != status or earlier["paths"] != [row["path"] for row in window]
            or (disposition == OMISSION and origin["extract"] != "true")):
        raise ValueError("Independent raw XML does not reproduce the verified visible-window classification")
    return {"amendment": name, "reference": {key: ref[key] for key in REFERENCE_FIELDS},
            "raw_supplement": origin, "visible_preceding_paragraphs": preceding, "visible_window_numbers": window_numbers,
            "visible_window_observation": status, "original_target_paragraphs": expected_numbers,
            "omitted_original_target_paragraphs": [n for n in expected_numbers if n not in numbers],
            "comparison": disposition, "legal_applicability": "unverified"}


def evaluate(root, db, config, baseline, receipt, outgoing, *, offline):
    cohorts, report = json.loads(config), json.loads(baseline)
    selected = group_rows(receipt, report, cohorts)
    if digest(root / "bulk.zip") != report["bulk_sha256"]:
        raise ValueError("The publication replay requires the pinned official XML archive")
    originals = {name: published(root, spec, offline=offline) for name, spec in cohorts.items()}
    revisions = defaultdict(list)
    for name, references in selected.items():
        for ref in references:
            revisions[ref["revision"]].append((name, ref))
    outcomes, layouts, body_checks = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    examples, variants = defaultdict(dict), defaultdict(dict)
    fingerprint = sha256()
    with ZipFile(root / "bulk.zip") as archive:
        for revision, cases in sorted(revisions.items()):
            raw, checksum = source_bytes(root, archive, db, revision)
            scopes = supplement_attributes(raw, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            for name, ref in cases:
                row = observe(name, ref, scopes, nodes, sentences, checksum, originals[name])
                disposition = row["comparison"]
                outcomes[name][disposition] += 1
                numbers = tuple(p["number"] for p in row["visible_preceding_paragraphs"])
                omissions = tuple(row["omitted_original_target_paragraphs"])
                layouts[name][(numbers, omissions, disposition)] += 1
                examples[name].setdefault(disposition, row)
                for p in row["visible_preceding_paragraphs"]:
                    equivalent = p["direct_prose_agrees_with_publication"]
                    body_checks[name]["agrees" if equivalent else "differs"] += 1
                    if not equivalent:
                        variant = variants[name].setdefault((p["number"], p["direct_prose_sha256"]), {
                            "number": p["number"], "xml_direct_prose": p["xml_direct_prose"], "occurrences": 0,
                            "first_example": {"revision": revision, "path": p["path"], "source_sha256": checksum}})
                        variant["occurrences"] += 1
                line = (json_text(row) + "\n").encode()
                outgoing.write(line)
                fingerprint.update(line)
    return {"cohorts_sha256": sha256(config).hexdigest(), "supplement_report_sha256": sha256(baseline).hexdigest(),
            "supplement_receipt_sha256": report["output_receipt_sha256"], "publication_receipt_sha256": fingerprint.hexdigest(),
            "references": sum(sum(counter.values()) for counter in outcomes.values()), "audited_revisions": len(revisions),
            "cohorts": {name: {"publication": original, "hosts": cohorts[name]["hosts"], "outcomes": dict(outcomes[name]),
                               "visible_predecessor_prose_comparisons": dict(body_checks[name]), "examples": examples[name],
                               "xml_prose_variants": [row for _, row in sorted(variants[name].items())],
                               "layouts": [{"visible": list(numbers), "omissions": list(omissions), "comparison": grade,
                                            "references": count} for (numbers, omissions, grade), count in sorted(layouts[name].items())]}
                        for name, original in originals.items()},
            "limitations": ["The compared targets are original printed paragraph numbers.",
                            "Direct prose excludes subordinate items and tables; retained text differences remain source observations.",
                            "Commencement, retroactivity, transitional applicability and legal effect remain unverified."]}


def generate(report):
    witnesses = []
    for _, cohort in sorted(report["cohorts"].items()):
        original = cohort["publication"]
        targets = lean_list([row["number"] for row in original["original_preceding_targets"]], str)
        for shape in cohort["layouts"]:
            visible = lean_list(shape["visible"], str)
            omitted = lean_list(shape["omissions"], str)
            grade = GRADES[shape["comparison"]]
            witnesses.append(f"⟨{original['source_paragraph']}, {original['count']}, {visible}, {targets}, {omitted}, {grade}⟩")
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "layout_count": len(witnesses),
               "occurrence_count": report["references"], "publication_receipt_sha256": report["publication_receipt_sha256"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    lean = f"""namespace {NAMESPACE}

structure Witness where
  current : Nat
  count : Nat
  visible : List Nat
  original : List Nat
  omitted : List Nat
  grade : Nat

def verifies (w : Witness) : Bool :=
  let displayed := w.visible.drop (w.visible.length - w.count)
  let earlier := (List.range (w.current - 1)).map Nat.succ
  let expected := earlier.drop (earlier.length - w.count)
  let omitted := expected.filter (fun n => !w.visible.contains n)
  let grade := if w.visible.length < w.count then 0 else if displayed == expected then 1 else 2
  (expected == w.original) && (omitted == w.omitted) && (grade == w.grade)

theorem cert_{identifier} :
  ({lean_list(witnesses, str)} : List Witness).all verifies = true := rfl
#print axioms cert_{identifier}

end {NAMESPACE}
""".encode()
    return lean, {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--cohorts", type=Path, default=Path("evidence/counted-supplement-paragraph-publication-cohorts.json"))
    parser.add_argument("--supplement-report", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--supplement-rows", type=Path, default=Path("data/counted-supplement.jsonl"))
    for name in ("output", "rows", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    paths = (args.db, args.cohorts, args.supplement_report, args.supplement_rows, args.output, args.rows,
             args.lean_output, args.proof_manifest)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("The index, inputs and generated evidence require different paths")
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          args.supplement_rows.open("rb") as incoming,
          NamedTemporaryFile(dir=args.rows.parent, delete=False) as outgoing):
        temporary = Path(outgoing.name)
        try:
            report = evaluate(args.data, db, args.cohorts.read_bytes(), args.supplement_report.read_bytes(), incoming,
                              outgoing, offline=args.offline)
            lean, bindings = generate(report)
            output = json_bytes(report)
            manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(output).hexdigest(),
                                   "lean_sha256": sha256(lean).hexdigest(),
                                   "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
            artifacts = ((args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest))
            if args.verify and any(path.read_bytes() != expected for path, expected in artifacts):
                raise ValueError("The paragraph publication cohorts differ from their retained evidence")
            with TemporaryDirectory() as work:
                proof = Path(work) / "CountedSupplementParagraphPublications.lean"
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
    print(report["references"], "paragraph publication comparisons and one axiom-free ordinal certificate", flush=True)


if __name__ == "__main__":
    main()
