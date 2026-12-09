"""Replay whole publication cohorts of relative article references in e-Gov extracts."""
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
from .cite import COUNTED_RELATIVE, NUM, number
from .counted_reference_index import source_bytes
from .counted_supplement import STATUS, supplement_attributes
from .enactments import house_document
from .ndl_history import law_number_key
from .prove import check, lean_list
from .source import digest, json_bytes, write_atomic


HEADING = re.compile(rf"^第({NUM})条\s+(.+)$")
VISIBLE_SHORT = "counted-relative-insufficient-siblings"
VISIBLE_RANGE = "address-range-resolved"
OMISSION = "visible-shortage-omits-original-targets"
DIFFERENCE = "visible-window-differs-from-publication"
AGREEMENT = "visible-window-agrees-with-publication"
GRADES = {OMISSION: 0, AGREEMENT: 1, DIFFERENCE: 2}
NAMESPACE = "JPVerify.CountedSupplementArticlePublications"


def published_reference(headings, source_article, relative):
    direction, numeral, kind = COUNTED_RELATIVE.fullmatch(relative).groups()
    count = int(number(numeral))
    if direction != "前" or kind != "条" or not 0 < count < source_article <= len(headings):
        raise ValueError("The published cohort requires an ordinary preceding-article range")
    source = headings[source_article - 1]
    if not source["opening"].startswith(relative):
        raise ValueError("The anchored reference does not have the printed relative phrase")
    return {"source_article": source_article, "relative": relative, "count": count,
            "original_preceding_targets": headings[source_article - 1 - count:source_article - 1]}


def published(root, spec, *, offline):
    document, source = house_document(root, spec["url"], offline=offline,
                                      expected=spec["sha256"], expanded_layout=True)
    start = document.at(spec["supplement_anchor"])
    last = document.at(spec["article_anchors"][-1])
    marker = document.paragraphs[start][1]
    if re.sub(r"\s+", "", marker) != "附則":
        raise ValueError("The selected House scope does not begin at its supplementary heading")
    positions = [document.at(anchor) for anchor in spec["article_anchors"]]
    if not start < positions[0] or positions != sorted(set(positions)):
        raise ValueError("Published article headings must be unique, in textual order")
    article_headings = [(i, re.fullmatch(HEADING, line)) for i, (anchor, line)
                        in enumerate(document.paragraphs[start + 1:last + 1], start + 1)
                        if anchor and anchor.startswith("DA") and HEADING.fullmatch(line)]
    if [i for i, _ in article_headings] != positions:
        raise ValueError("The retained supplementary publication has intervening article headings")
    headings = [{"article": int(number(match[1])), "anchor": document.paragraphs[i][0],
                 "offset_from_supplement_heading": i - start, "opening": match[2]} for i, match in article_headings]
    if [row["article"] for row in headings] != list(range(1, len(headings) + 1)):
        raise ValueError("The supplementary publication does not have consecutive original article numbers")
    if "citation_articles" in spec:
        references = {"citations": {relative: published_reference(headings, source_article, relative)
                                    for relative, source_article in spec["citation_articles"].items()}}
    else:
        references = published_reference(headings, len(headings), spec["relative"])
    return {"source": source, "supplement_anchor": spec["supplement_anchor"],
            "contiguous_publication": document.paragraphs[start:last + 1], "article_headings": headings, **references}


def citation_binding(publication, relative):
    if "citations" in publication:
        return publication["citations"][relative]
    return publication


def group_rows(receipt, report, cohorts):
    selected = defaultdict(list)
    formulas = {name: set(spec["citation_articles"]) if "citation_articles" in spec else {spec["relative"]}
                for name, spec in cohorts.items()}
    fingerprint = sha256()
    count = 0
    keys = set()
    for line in receipt:
        fingerprint.update(line)
        count += 1
        row = json.loads(line)
        name = row["source_hint"]["law_number_key"]
        if name not in cohorts:
            continue
        locator = row["revision"], row["path"], tuple(row["span"])
        if locator in keys or row["status"] != STATUS or row["quote"] not in formulas[name]:
            raise ValueError(f"An occurrence is repeated or has a different formula: {locator}")
        keys.add(locator)
        selected[name].append(row)
    if fingerprint.hexdigest() != report["output_receipt_sha256"] or count != report["references"]:
        raise ValueError("The input receipt differs from the pinned supplement census")
    if any(len(selected[name]) != spec["references"]
           or len({row["revision"][:15] for row in selected[name]}) != spec["hosts"]
           or {row["quote"] for row in selected[name]} != formulas[name]
           for name, spec in cohorts.items()):
        raise ValueError("All occurrences and hosts of each configured amendment number are required")
    return selected


def observe(name, ref, raw_scope, nodes, sentences, checksum, original):
    scope, path = ref["target_scope"], ref["path"]
    origin = raw_scope[scope]
    if (origin != ref["supplement"] or law_number_key(origin["amend_law_num"] or "") != name
            or checksum != ref["source_sha256"] or nodes.get(path) is None or any(nodes[path][2:])):
        raise ValueError("The original XML does not repeat the indexed supplement and source occurrence")
    prefix = re.compile(re.escape(scope) + r"/Article\[([1-9]\d*)\]")
    visible = sorted((int(match[1]), address, values) for address, values in nodes.items()
                     if values[0] == "Article" and (match := prefix.fullmatch(address)))
    position, = [offset for offset, (_, address, _) in enumerate(visible) if path.startswith(address + "/")]
    article_path = visible[position][1]
    owner = article_path + "/Paragraph[1]"
    intro = owner + "/ParagraphSentence[1]/Sentence[1]"
    start, stop = ref["span"]
    binding = citation_binding(original, ref["quote"])
    source_article = binding["source_article"]
    published_opening = original["article_headings"][source_article - 1]["opening"]
    if (any(any(values[2:]) for _, _, values in visible) or path != intro or ref["owner"] != owner
            or visible[position][2][1] != str(source_article)
            or not 0 <= start < stop <= len(sentences[path])
            or ref["source_sentence"] != sentences[path] or sentences[path][start:stop] != ref["quote"]
            or sentences[path] != published_opening):
        raise ValueError("The extract and promulgated source article differ")
    preceding = []
    for offset, address, values in visible[:position]:
        printed = int(values[1])
        opening = re.compile(re.escape(address) + r"/Paragraph\[1\]/ParagraphSentence\[1\]/Sentence\[[1-9]\d*\]")
        body = "".join(text for sentence_path, text in sentences.items() if opening.fullmatch(sentence_path))
        if not 0 < printed < source_article:
            raise ValueError("The display contains an unreviewed earlier original heading")
        preceding.append({"offset": offset, "path": address, "article": printed,
                          "opening_agrees_with_publication": body == original["article_headings"][printed - 1]["opening"]})
    preceding_numbers = [row["article"] for row in preceding]
    if preceding_numbers != sorted(set(preceding_numbers)):
        raise ValueError("Earlier displayed article numbers require a separate order review")
    expected = [row["article"] for row in binding["original_preceding_targets"]]
    count = binding["count"]
    observed = ref["xml_observation"]
    window = preceding[-count:] if len(preceding) >= count else []
    if not window:
        expected_status = VISIBLE_SHORT
        status = OMISSION
    else:
        expected_status = VISIBLE_RANGE
        status = AGREEMENT if [row["article"] for row in window] == expected else DIFFERENCE
    if observed["status"] != expected_status or observed["paths"] != [row["path"] for row in window]:
        raise ValueError("Independent raw XML does not reproduce the earlier visible-window observation")
    reference = {key: ref[key] for key in (
        "revision", "path", "span", "quote", "source_sha256", "target_scope", "owner", "status")}
    return {"amendment": name, "reference": reference, "raw_supplement": origin,
            "visible_preceding_articles": preceding, "visible_window_numbers": [row["article"] for row in window],
            "visible_window_observation": expected_status, "original_target_articles": expected,
            "omitted_original_target_articles": sorted(set(expected) - set(preceding_numbers)),
            "comparison": status, "legal_applicability": "unverified"}


def evaluate(root, db, config, baseline, receipt, outgoing, *, offline):
    cohorts = json.loads(config)
    report = json.loads(baseline)
    selected = group_rows(receipt, report, cohorts)
    if digest(root / "bulk.zip") != report["bulk_sha256"]:
        raise ValueError("The supplement provenance audit requires the same official archive")
    originals = {name: published(root, spec, offline=offline) for name, spec in cohorts.items()}
    grouped = defaultdict(list)
    for name, references in selected.items():
        for ref in references:
            grouped[ref["revision"]].append((name, ref))
    results, layouts, examples, marks = defaultdict(Counter), defaultdict(Counter), defaultdict(dict), defaultdict(Counter)
    opening_counts = defaultdict(Counter)
    output_digest = sha256()
    with ZipFile(root / "bulk.zip") as archive:
        for revision, cases in sorted(grouped.items()):
            raw, checksum = source_bytes(root, archive, db, revision)
            scopes = supplement_attributes(raw, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            for name, ref in cases:
                row = observe(name, ref, scopes, nodes, sentences, checksum, originals[name])
                disposition = row["comparison"]
                results[name][disposition] += 1
                marks[name][row["raw_supplement"]["extract"] or "unmarked"] += 1
                layout = tuple(item["article"] for item in row["visible_preceding_articles"])
                formula = ref["quote"] if "citations" in originals[name] else ""
                layouts[name][(formula, layout, disposition)] += 1
                examples[name].setdefault(disposition, row)
                for earlier in row["visible_preceding_articles"]:
                    outcome = "agrees" if earlier["opening_agrees_with_publication"] else "differs"
                    opening_counts[name][outcome] += 1
                encoded = (json_text(row) + "\n").encode()
                outgoing.write(encoded)
                output_digest.update(encoded)
    return {"cohorts_sha256": sha256(config).hexdigest(), "supplement_report_sha256": sha256(baseline).hexdigest(),
            "supplement_receipt_sha256": report["output_receipt_sha256"], "publication_receipt_sha256": output_digest.hexdigest(),
            "references": sum(sum(values.values()) for values in results.values()), "audited_revisions": len(grouped),
            "cohorts": {name: {"publication": original, "hosts": cohorts[name]["hosts"],
                               "outcomes": dict(results[name]), "extract_markings": dict(marks[name]),
                               "visible_predecessor_opening_comparisons": dict(opening_counts[name]),
                               "layouts": [{**({"relative": formula} if formula else {}), "visible": list(layout),
                                            "comparison": grade, "references": count}
                                           for (formula, layout, grade), count in sorted(layouts[name].items())],
                               "examples": examples[name]} for name, original in originals.items()},
            "limitations": ["the relative ranges refer to the original supplementary article order",
                            "the independently verified printed numbers are structural lookup evidence",
                            "opening-text agreement is recorded separately and is not full article equivalence",
                            "commencement wording is retained without evaluating operative dates or legal applicability"]}


def generate(report):
    items = []
    for _, cohort in sorted(report["cohorts"].items()):
        publication = cohort["publication"]
        for shape in cohort["layouts"]:
            original = citation_binding(publication, shape.get("relative", ""))
            targets = lean_list([row["article"] for row in original["original_preceding_targets"]], str)
            visible = lean_list(shape["visible"], str)
            grade = GRADES[shape["comparison"]]
            items.append(f"⟨{original['source_article']}, {original['count']}, {visible}, {targets}, {grade}⟩")
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "layout_count": len(items),
               "occurrence_count": report["references"], "publication_receipt_sha256": report["publication_receipt_sha256"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    lean = f"""namespace {NAMESPACE}

structure Witness where
  current : Nat
  count : Nat
  visible : List Nat
  original : List Nat
  grade : Nat

def verifies (w : Witness) : Bool :=
  let displayed := w.visible.drop (w.visible.length - w.count)
  let earlier := (List.range (w.current - 1)).map Nat.succ
  let expected := earlier.drop (earlier.length - w.count)
  let grade := if w.visible.length < w.count then 0 else if displayed == w.original then 1 else 2
  (expected == w.original) && (grade == w.grade)

theorem cert_{identifier} :
  ({lean_list(items, str)} : List Witness).all verifies = true := rfl
#print axioms cert_{identifier}

end {NAMESPACE}
""".encode()
    return lean, {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--cohorts", type=Path, default=Path("evidence/counted-supplement-article-publication-cohorts.json"))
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
        parser.error("Index, input evidence and generated artifacts require distinct paths")
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          args.supplement_rows.open("rb") as incoming,
          NamedTemporaryFile(dir=args.rows.parent, delete=False) as outgoing):
        temporary = Path(outgoing.name)
        try:
            report = evaluate(args.data, db, args.cohorts.read_bytes(), args.supplement_report.read_bytes(),
                              incoming, outgoing, offline=args.offline)
            lean, bindings = generate(report)
            output = json_bytes(report)
            manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings,
                                   "report_sha256": sha256(output).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                                   "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
            artifacts = (args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest)
            if args.verify and any(path.read_bytes() != expected for path, expected in artifacts):
                raise ValueError("The publication cohorts differ from the retained audit")
            with TemporaryDirectory() as work:
                proof = Path(work) / "CountedSupplementArticlePublications.lean"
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
    print(report["references"], "publication comparisons and one axiom-free ordinal certificate", flush=True)


if __name__ == "__main__":
    main()
