"""Replay a source-grounded probability sample of same-article opposition candidates."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import comb
from pathlib import Path
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .source import digest, json_bytes, write_atomic


CLASSES = {"express-exception", "express-precedence", "sequential-applicability",
           "distinct-objects", "implicit-precedence-unresolved"}


def candidate_key(row):
    return row["revision"], row["article_path"], row["action_fragment"]


def draw(report, seed, size):
    rows = report["candidates"]
    keys = {candidate_key(row) for row in rows}
    if len(keys) != len(rows) or len(rows) != report["candidate_count"] or not 0 < size <= len(keys):
        raise ValueError("The candidate frame must be complete and unique")
    def rank(row):
        packed = json.dumps([seed, *candidate_key(row)], ensure_ascii=False, separators=(",", ":"))
        return sha256(packed.encode()).hexdigest()
    return sorted(((rank(row), row) for row in rows), key=lambda pair: pair[0])[:size]


def exact_interval(population, sample, observed):
    """Invert the two equal hypergeometric tails of size 0.025."""
    denominator = comb(population, sample)
    plausible = []
    for amount in range(population + 1):
        lower = max(0, sample - (population - amount))
        upper = min(sample, amount)
        weights = [(x, comb(amount, x) * comb(population - amount, sample - x))
                   for x in range(lower, upper + 1)]
        if (40 * sum(weight for x, weight in weights if x <= observed) >= denominator
                and 40 * sum(weight for x, weight in weights if x >= observed) >= denominator):
            plausible.append(amount)
    return [min(plausible), max(plausible)]


def anchor(nodes, sentences, path, quote, span=None):
    if nodes.get(path, ("",))[0] != "Sentence" or any(nodes[path][2:]):
        raise ValueError(f"The source anchor is not operative ordinary text: {path}")
    text = sentences[path]
    if span is None:
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            raise ValueError(f"Missing or ambiguous annotation quotation: {path}")
        span = [start, start + len(quote)]
    start, end = span
    if not quote or not 0 <= start < end <= len(text) or text[start:end] != quote:
        raise ValueError(f"The quotation differs from the independent XML text: {path}")
    return {"path": path, "span": span, "quote": quote, "text": text}


def evaluate(root, db, screen, annotations):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (meta.get("index_ready") != "1" or meta["asof"] != screen["asof"]
            or meta["bulk_sha256"] != screen["bulk_sha256"] or digest(root / "bulk.zip") != screen["bulk_sha256"]):
        raise ValueError("The screen requires the same complete pinned e-Gov bundle and source date")
    selected = draw(screen, annotations["seed"], annotations["size"])
    judgements = annotations["reviews"]
    if {rank for rank, _ in selected} != judgements.keys():
        raise ValueError("Annotations must cover exactly the frozen sample")
    reviews = []
    with ZipFile(root / "bulk.zip") as archive:
        for rank, row in selected:
            revision, article, _ = candidate_key(row)
            raw, checksum = source_bytes(root, archive, db, revision)
            law, title, locator = db.execute("SELECT law,title,locator FROM revision WHERE id=?", (revision,)).fetchone()
            witness = screen["source_revisions"][revision]
            if checksum != witness["sha256"] or locator != witness["member"]:
                raise ValueError(f"The source revision differs from the candidate frame: {revision}")
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", row["article_number"], 0, 0, 0):
                raise ValueError(f"Unexpected article in the original XML: {article}")
            candidate_spans = []
            for cited in row["witnesses"]:
                original = anchor(nodes, sentences, cited["path"], cited["quote"], cited["span"])
                if not cited["path"].startswith(article + "/") or cited["text"] != original["text"]:
                    raise ValueError(f"The indexed candidate differs from the containing article: {cited['path']}")
                candidate_spans.append({"mode": cited["mode"], **original})
            review = judgements[rank]
            if review["class"] not in CLASSES or not review["anchors"]:
                raise ValueError(f"Missing supported review class or source anchors: {rank}")
            quotes = [anchor(nodes, sentences, article + local, quote) for local, quote in review["anchors"]]
            reviews.append({"sample_rank": rank, "revision": revision, "law_title": title, "article_path": article,
                            "article_number": row["article_number"], "action_fragment": row["action_fragment"],
                            "source": {"bulk_member": locator, "sha256": checksum,
                                       "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"},
                            "candidates": candidate_spans, "anchors": quotes,
                            **{key: value for key, value in review.items() if key != "anchors"}})
    observed = Counter(row["class"] for row in reviews)
    population, sample = screen["candidate_count"], len(reviews)
    unresolved = observed["implicit-precedence-unresolved"]
    return {"asof": screen["asof"], "bulk_sha256": screen["bulk_sha256"], "seed": annotations["seed"],
            "candidate_population": population, "sample_size": sample, "class_counts": dict(observed),
            "implicit_precedence": {"sample_count": unresolved, "sample_share": unresolved / sample,
                                    "exact_95_interval_in_candidate_population_counts":
                                        exact_interval(population, sample, unresolved)},
            "review": reviews,
            "limitations": [
                "One reviewer interpreted source wording after selection. The sample and annotations did not use automated cues or reviewed outcomes.",
                "The sample targets the 46-case lexical screen; the interval does not estimate corpus-wide defects or classifier recall.",
                "The annotation grades assess harmonization visible within the article. Unresolved priority cases are not confirmed conflicts.",
                "No proof of legal semantics, controlling interpretation, or agency practice is claimed by these annotations.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--screen", type=Path, default=Path("evidence/same-article-opposition.json"))
    parser.add_argument("--annotations", type=Path, default=Path("research/opposition-probability-annotations.json"))
    parser.add_argument("--report", type=Path, default=Path("evidence/opposition-probability-review.json"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    source, annotations = args.screen.read_bytes(), args.annotations.read_bytes()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = evaluate(args.data, db, json.loads(source), json.loads(annotations))
    result["screen_sha256"] = sha256(source).hexdigest()
    result["annotations_sha256"] = sha256(annotations).hexdigest()
    output = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != output:
            raise ValueError("The retained review differs from the source-checked replay")
    else:
        write_atomic(args.report, output)
    print(result["class_counts"], result["implicit_precedence"], flush=True)


if __name__ == "__main__":
    main()
