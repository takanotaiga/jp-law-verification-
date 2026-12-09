"""Match an unnumbered e-Gov supplement to the host law's published original."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, number
from .counted_reference_index import source_bytes
from .counted_supplement import supplement_attributes
from .counted_supplement_article_publication import OMISSION, VISIBLE_SHORT
from .counted_supplement_coverage import REFERENCE_FIELDS, census_rows
from .enactment_replay import revision_day
from .enactments import house_document
from .prove import check, lean_list
from .source import digest, json_bytes, write_atomic


LAW = "332AC0000000166"
HOUSE_URL = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02619570610166.htm"
HOUSE_SHA256 = "b4bbf37f2b1120f3ac3e311314dadb906701b5021e3d5b1fff646f85575afc30"
SCOPE = "/Law[1]/LawBody[1]/SupplProvision[1]"
EXTRACT = {"amend_law_num": None, "extract": "true", "label": "附　則"}
NAMESPACE = "JPVerify.CountedSupplementUnnumberedNuclear"
ARTICLE = re.compile(rf"第({NUM})条\s+(.+)")


def publication(root, *, offline):
    document, provenance = house_document(root, HOUSE_URL, expected=HOUSE_SHA256, expanded_layout=True, offline=offline)
    heading = document.at("DA00380")
    source = document.at("DA00393")
    if document.paragraphs[heading][1] != "附　則" or heading >= source:
        raise ValueError("The original supplementary scope does not have the reviewed heading")
    section = document.paragraphs[heading:source + 1]
    articles = [{"number": int(number(line[1])), "anchor": anchor, "opening": line[2]}
                for anchor, text in section[1:] if (line := ARTICLE.fullmatch(text))]
    if ([row["number"] for row in articles] != list(range(1, 8))
            or articles[-1]["anchor"] != "DA00393" or not articles[-1]["opening"].startswith("前五条")):
        raise ValueError("The published relative phrase and its original preceding article order differ")
    return {"source": provenance, "supplement_heading": section[0], "articles": articles,
            "source_article": 7, "original_target_articles": [row["number"] for row in articles[-6:-1]]}


def unnumbered_findings(db, records):
    if not all(row["target_scope"] == SCOPE and row["supplement"]["label"] == "附　則" for row in records):
        raise ValueError("The unnumbered cohort now includes other scopes or printed headings")
    counts = Counter(row["source_hint"]["host_law"] for row in records)
    title, kinds, shapes = {}, Counter(), Counter()
    for law in counts:
        name, kind = db.execute(
            "SELECT title,kind FROM revision WHERE law=? ORDER BY label_date DESC,id DESC LIMIT 1", (law,)
        ).fetchone()
        title[law] = name
        kinds[kind] += counts[law]
    for row in records:
        shapes[re.sub(r"\[\d+\]", "", row["owner"].removeprefix(SCOPE))] += 1
    return {"references": len(records), "host_laws": len(counts), "revisions": len({row["revision"] for row in records}),
            "first_supplement_scope": SCOPE, "printed_heading": "附　則",
            "extract_marking": dict(Counter(row["supplement"]["extract"] or "unmarked" for row in records)),
            "visible_xml": dict(Counter(row["xml_observation"]["status"] for row in records)),
            "host_law_types": dict(kinds), "source_owner_shapes": dict(shapes),
            "largest_host_cohorts": [{"law": law, "title": title[law], "references": count}
                                      for law, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10]]}


def observe(raw, checksum, ref, original):
    path, owner, revision = (ref[key] for key in ("path", "owner", "revision"))
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    attrs = supplement_attributes(raw, revision)[SCOPE]
    start, stop = ref["span"]
    original_source = original["articles"][-1]["opening"]
    sentence_node = nodes.get(path, (None,))
    if (checksum != ref["source_sha256"] or attrs != EXTRACT or attrs != ref["supplement"] or ref["target_scope"] != SCOPE
            or nodes.get(owner) != ("Paragraph", "1", 0, 0, 0) or not path.startswith(owner + "/")
            or sentence_node[0] != "Sentence" or any(sentence_node[2:])
            or sentences[path] != original_source or ref["source_sentence"] != original_source
            or not 0 <= start < stop <= len(original_source) or original_source[start:stop] != ref["quote"]):
        raise ValueError(f"The independent source does not reproduce the original Article 7 citation: {revision}")
    direct = re.compile(re.escape(SCOPE) + r"/Article\[([1-9]\d*)\]")
    indexed = sorted((int(match[1]), address, values) for address, values in nodes.items()
                     if values[0] == "Article" and (match := direct.fullmatch(address)))
    articles = []
    for _, address, (_, printed, *flags) in indexed:
        n = int(printed)
        if any(flags) or not 0 < n <= original["source_article"]:
            raise ValueError(f"Unsupported printed article in the XML extract: {address}")
        prefix = re.compile(re.escape(address) + r"/Paragraph\[1\]/ParagraphSentence\[\d+\]/Sentence\[\d+\]")
        body = "".join(text for sentence_path, text in sentences.items() if prefix.fullmatch(sentence_path))
        articles.append({"number": n, "path": address, "opening": body,
                         "opening_matches_publication": body == original["articles"][n - 1]["opening"]})
    printed = [row["number"] for row in articles]
    if (not articles or printed != sorted(set(printed)) or printed[-1] != original["source_article"]
            or owner != articles[-1]["path"] + "/Paragraph[1]" or not articles[-1]["opening_matches_publication"]):
        raise ValueError("The raw first supplementary scope does not place the citation in its printed article")
    targets = original["original_target_articles"]
    visible = printed[:-1]
    missing = [n for n in targets if n not in visible]
    if (len(visible) >= len(targets) or not missing or ref["xml_observation"]["status"] != VISIBLE_SHORT
            or ref["xml_observation"]["paths"]):
        raise ValueError("The raw XML does not reproduce the cited predecessor shortage")
    return {"reference": {field: ref[field] for field in REFERENCE_FIELDS}, "raw_supplement": attrs,
            "displayed_articles": articles, "visible_predecessors": visible, "original_target_articles": targets,
            "omitted_original_target_articles": missing, "comparison": OMISSION, "visible_window_observation": VISIBLE_SHORT,
            "edition_label_date": revision_day(revision), "legal_applicability": "unverified"}


def evaluate(root, db, baseline, receipt, *, offline):
    census = json.loads(baseline)
    records = [row for row in census_rows(receipt, census).values() if row["supplement"]["amend_law_num"] is None]
    selected = [row for row in records if row["source_hint"]["host_law"] == LAW]
    if (len(selected) != 2 or len({row["revision"] for row in selected}) != 2
            or any(row["quote"] != "前五条" or row["supplement"] != EXTRACT for row in selected)):
        raise ValueError("The whole unnumbered cohort of the selected host law has changed")
    if digest(root / "bulk.zip") != census["bulk_sha256"]:
        raise ValueError("The raw source archive does not match the supplement census")
    original = publication(root, offline=offline)
    projections = []
    with ZipFile(root / "bulk.zip") as archive:
        for ref in selected:
            revision = ref["revision"]
            law, distribution, locator = db.execute("SELECT law,source,locator FROM revision WHERE id=?", (revision,)).fetchone()
            if law != LAW:
                raise ValueError("The source revision belongs to a different host law")
            raw, checksum = source_bytes(root, archive, db, revision)
            row = observe(raw, checksum, ref, original)
            row["source"] = {"law": law, "distribution": distribution, "locator": locator, "sha256": checksum,
                             "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"}
            projections.append(row)
    return {"supplement_report_sha256": sha256(baseline).hexdigest(),
            "supplement_receipt_sha256": census["output_receipt_sha256"], "unnumbered_summary": unnumbered_findings(db, records),
            "host_law": LAW, "publication": original, "projections": projections,
            "limitations": ["The missing attribute identifies an unnumbered XML block; it does not identify a complete enactment.",
                            "Host-law identity is verified separately for this published case.",
                            "The far-future XML label is retained as an edition identifier.",
                            "Opening comparisons concern direct text only. Transitional applicability and legal effect are unverified."]}


def generate(report, fingerprint):
    statements, bindings = [], {}
    for row in report["projections"]:
        reference = row["reference"]
        original = lean_list(row["original_target_articles"], str)
        shown = lean_list(row["visible_predecessors"], str)
        missing = lean_list(row["omitted_original_target_articles"], str)
        binding = {"report_sha256": fingerprint, "revision": reference["revision"], "span": reference["span"],
                   "source_path": reference["path"]}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        statements.append(
            f"theorem cert_{identifier} :\n"
            f"  ({original} : List Nat).filter (fun n => !({shown} : List Nat).contains n) = {missing} := rfl\n"
            f"#print axioms cert_{identifier}\n")
    return (f"namespace {NAMESPACE}\n\n" + "\n".join(statements) + f"\nend {NAMESPACE}\n").encode(), bindings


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
        parser.error("The index, receipt and evidence require separate paths")
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          args.supplement_rows.open("rb") as receipt):
        report = evaluate(args.data, db, args.supplement_report.read_bytes(), receipt, offline=args.offline)
    output = json_bytes(report)
    report_hash = sha256(output).hexdigest()
    lean, bindings = generate(report, report_hash)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": report_hash,
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = ((args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest))
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The unnumbered original-publication audit differs from retained evidence")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "CountedSupplementUnnumberedNuclear.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["unnumbered_summary"]["references"], "unnumbered XML references counted,",
          len(bindings), "published citation comparisons certified", flush=True)


if __name__ == "__main__":
    main()
