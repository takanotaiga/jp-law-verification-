"""Deterministic held-out sentence sample and exact-anchor extraction scoring."""
from collections import Counter
from itertools import count
from pathlib import Path
from random import Random
import argparse
import json
import re
import sqlite3

from .source import json_bytes, write_atomic

# Broad anchor rule deliberately omits the production parser and title dictionary.
ORDINAL = re.compile(r"第.{1,12}?[条項号]|(?:前|次|同)[条項号]|附則")
SEED = 20261208
SAMPLE_SIZE = {"anchor": 24, "other": 8}


def sample(db):
    reservoirs = {name: [] for name in SAMPLE_SIZE}
    counts = Counter()
    random = Random(SEED)
    query = """
      SELECT s.revision,s.path,s.text FROM sentence s
      JOIN inventory i ON i.revision=s.revision
      WHERE i.status='CurrentEnforced' AND i.repeal='None' AND s.quoted=0 AND s.active=1
      AND (s.scope GLOB '/Law*/*/MainProvision*' OR s.scope GLOB '/Law*/*/SupplProvision*')
      AND length(s.text) BETWEEN 18 AND 135
      ORDER BY s.revision,s.path
    """
    for rev, path, text in db.execute(query):
        key = "anchor" if ORDINAL.search(text) else "other"
        counts[key] += 1
        rows = reservoirs[key]
        value = {"revision": rev, "path": path, "text": text}
        if len(rows) < SAMPLE_SIZE[key]:
            rows.append(value)
        elif (index := random.randrange(counts[key])) < len(rows):
            rows[index] = value
    numbered = {}
    for name, rows in reservoirs.items():
        for index, row in zip(count(1), sorted(rows, key=lambda r: (r["revision"],r["path"]))):
            numbered[f"{name}-{index:02d}"] = dict(row, stratum=name)
    return {"seed": SEED, "population": dict(counts), "rows": numbered}


def evaluate(db, data, labels):
    if labels.keys() != data["rows"].keys():
        raise ValueError("Every sampled row needs an annotation")
    outcomes, by_stratum = {}, {}
    for identifier, row in data["rows"].items():
        text = row["text"]
        gold = []
        labels_end = 0
        for quote in labels[identifier]:
            start = text.find(quote, labels_end)
            if start < 0:
                raise ValueError(f"Missing or out-of-order gold quote for {identifier}: {quote}")
            labels_end = start + len(quote)
            gold.append((start, labels_end))
        predictions = list(db.execute(
            "SELECT start,end,quote,status FROM reference WHERE revision=? AND path=? ORDER BY start",
            (row["revision"], row["path"])))
        matched, extras = set(), []
        for start, end, quote, status in predictions:
            # A reference may include its title. A labeled ordinal must occur
            # wholly within the recognized token to count as detected.
            match = next((i for i,(a,b) in enumerate(gold) if start <= a and b <= end and i not in matched), None)
            if match is None:
                extras.append(quote)
            else:
                matched.add(match)
        misses = [labels[identifier][i] for i in range(len(gold)) if i not in matched]
        outcomes[identifier] = {"recognized": list(map(list,predictions)), "missing": misses,
                                "extras": extras, "matched": len(matched)}
        by_stratum.setdefault(row["stratum"], Counter()).update(
            {"tp": len(matched), "fp": len(extras), "fn": len(misses)})
    counts = {field: sum(value[field] for value in by_stratum.values()) for field in ("tp","fp","fn")}
    def safe_rate(numerator, denominator):
        return numerator / denominator if denominator else None
    return {"counts": counts, "strata": {k: dict(v) for k,v in by_stratum.items()},
            "descriptive_precision": safe_rate(counts["tp"],counts["tp"]+counts["fp"]),
            "descriptive_recall": safe_rate(counts["tp"],counts["tp"]+counts["fn"]),
            "method": "Single-reader annotation of numbered citations and a directly named act, drawn from text before inspecting outputs for these rows. Stratified, short sentences only. "
                      "Raw pooled rates are sample descriptions and have no corpus-wide interpretation.",
            "rows": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/citation-sample.json"))
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--out", type=Path, default=Path("evidence/citation-evaluation.json"))
    args = parser.parse_args()
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        if args.labels:
            result = evaluate(db,json.loads(args.sample.read_bytes()),json.loads(args.labels.read_bytes()))
            write_atomic(args.out,json_bytes(result))
        else:
            write_atomic(args.sample,json_bytes(sample(db)))


if __name__ == "__main__":
    main()
