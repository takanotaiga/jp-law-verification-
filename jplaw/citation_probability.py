"""Draw and score whole-sentence citation annotations from a pinned corpus."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from random import Random
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .source import digest, json_bytes, write_atomic


SEED = 20261209
SIZE = {"absolute": 30, "relative": 22, "legal-name-cue": 18, "other": 18}
ABSOLUTE = re.compile(r"第[〇零一二三四五六七八九十百千万壱弐参0-9０-９]+[条項号]")
RELATIVE = re.compile(r"(?:前|次|同)[〇零一二三四五六七八九十百0-9０-９]*[条項号]")
LEGAL_NAME = re.compile(r"法律|政令|勅令|省令|内閣府令|規則|告示|条約|附則")
TITLE_END = re.compile(r"(?:法|法律|令|規則|条約|告示)$")
ADJACENT_ISSUANCE = re.compile(
    r"[（(]((?:明治|大正|昭和|平成|令和)[^、。　（）()]{1,60}?年[^、。　（）()]{1,60}?第[〇零一二三四五六七八九十百千万0-9０-９]+号)"
)
BOOTSTRAP_REPLICATES = 10000
SENTENCES = """
    SELECT s.revision, s.path, s.text FROM sentence AS s
    JOIN inventory i ON i.revision=s.revision
    WHERE i.status='CurrentEnforced' AND i.repeal='None' AND s.quoted=0 AND s.active=1
    AND (s.scope GLOB '/Law*/*/MainProvision*' OR s.scope GLOB '/Law*/*/SupplProvision*')
    ORDER BY s.revision, s.path
"""


def stratum(text):
    for key, pattern in (("absolute", ABSOLUTE), ("relative", RELATIVE), ("legal-name-cue", LEGAL_NAME)):
        if pattern.search(text):
            return key
    return "other"


def validate_sources(root, database, result):
    rows = defaultdict(list)
    for row in result["rows"].values():
        rows[row["revision"]].append(row)
    hashes = {}
    if digest(root / "bulk.zip") != result["snapshot"]["bulk_sha256"]:
        raise ValueError("The raw bundle does not match the sampled corpus snapshot")
    with ZipFile(root / "bulk.zip") as archive:
        for revision, members in rows.items():
            source, locator, checksum = database.execute(
                "SELECT source,locator,sha256 FROM revision WHERE id=?", (revision,)).fetchone()
            if source == "bulk":
                raw = archive.read(locator)
            elif source == "api":
                raw = (root / "api" / "text" / f"{revision}.xml").read_bytes()
            else:
                raise ValueError(f"Unknown revision source: {source}")
            if sha256(raw).hexdigest() != checksum:
                raise ValueError(f"Source hash differs for {revision}")
            _, nodes, text = independent(raw, extra_kinds={"Sentence"})
            for row in members:
                source_node = nodes.get(row["path"])
                if (not source_node or source_node[0] != "Sentence" or any(source_node[2:])
                        or text.get(row["path"]) != row["text"]):
                    raise ValueError(f"Independent XML text or flags differ for {revision} {row['path']}")
            hashes[revision] = {"source": source, "locator": locator, "sha256": checksum}
    return hashes


def draw(root, database):
    meta = dict(database.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or meta.get("analysis_ready") != "1":
        raise ValueError("The complete corpus index and its extraction run are required")
    counts = Counter()
    generators = {key: Random(f"{SEED}:{key}") for key in SIZE}
    reservoirs = {key: [] for key in SIZE}
    for revision, path, text in database.execute(SENTENCES):
        key = stratum(text)
        counts[key] += 1
        instances = reservoirs[key]
        row = {"revision": revision, "path": path, "text": text, "stratum": key}
        if len(instances) < SIZE[key]:
            instances.append(row)
        elif (index := generators[key].randrange(counts[key])) < SIZE[key]:
            instances[index] = row
    rows = {f"{key}:{index:02}": row for key, reservoir in reservoirs.items() for index, row in
            enumerate(sorted(reservoir, key=lambda r: (r["revision"], r["path"])), 1)}
    result = {"seed": SEED, "snapshot": {name: meta[name] for name in ("asof", "bulk_sha256", "analysis_sha256")},
              "population": dict(counts), "sample_size": SIZE, "rows": rows}
    result["audited_sources"] = validate_sources(root, database, result)
    return result


def annotation_spans(text, quotes, identifier):
    offset = 0
    for quote in quotes:
        start = text.find(quote, offset)
        if not quote or start < 0:
            raise ValueError(f"Missing, empty or out-of-order annotation {identifier}: {quote!r}")
        offset = start + len(quote)
        yield start, offset


def match_predictions(gold, predictions, alternatives=None):
    """Maximum one-to-one containment matching, counting disjoint anchors."""
    prediction_for = {}
    extra_spans = alternatives or {}

    def place(index, visited):
        spans = (gold[index], *extra_spans.get(index, ()))
        for i, (start, end, *_) in enumerate(predictions):
            if i in visited or not any(start <= a <= b <= end for a, b in spans):
                continue
            visited.add(i)
            if i not in prediction_for or place(prediction_for[i], visited):
                prediction_for[i] = index
                return True
        return False

    for index in range(len(gold)):
        place(index, set())
    return prediction_for


def title_number_alternatives(text, anchors):
    alternatives = {}
    for index, (start, end) in enumerate(anchors):
        quote = text[start:end]
        if TITLE_END.search(quote) and not ABSOLUTE.search(quote) and not RELATIVE.search(quote):
            match = ADJACENT_ISSUANCE.match(text, end)
            if match:
                alternatives[index] = [match.span(1)]
    return alternatives


def rates(totals):
    tp, fp, fn = totals
    return (tp / (tp + fp) if tp + fp else None, tp / (tp + fn) if tp + fn else None)


def weighted_totals(groups, population):
    return [sum(population[group] * sum(row[field] for row in observations) / len(observations)
                for group, observations in sorted(groups.items())) for field in range(3)]


def bootstrap(groups, population):
    rng = Random(f"{SEED}:sentence-bootstrap")
    results = defaultdict(list)
    for _ in range(BOOTSTRAP_REPLICATES):
        drawn = {group: rng.choices(observations, k=len(observations)) for group, observations in sorted(groups.items())}
        for metric, value in zip(("precision", "recall"), rates(weighted_totals(drawn, population))):
            if value is not None:
                results[metric].append(value)
    output = {}
    for metric, values in results.items():
        values.sort()
        low, high = (values[round(q * (len(values) - 1))] for q in (0.025, 0.975))
        output[metric] = {"interval": [low, high], "valid_replicates": len(values)}
    return output


def wilson(events, count):
    z = 1.959963984540054
    observed = events / count
    correction = z * z / count
    center = (observed + correction / 2) / (1 + correction)
    radius = z * sqrt((observed * (1 - observed) + correction / 4) / count) / (1 + correction)
    return [max(0, center - radius), min(1, center + radius)]


def evaluate(database, sample, annotations):
    if sample["rows"].keys() != annotations.keys():
        raise ValueError("Every sampled sentence requires a frozen annotation")
    metadata = dict(database.execute("SELECT key,value FROM run_metadata"))
    if any(metadata[key] != value for key, value in sample["snapshot"].items()):
        raise ValueError("The citation outputs differ from the sample snapshot")
    outcomes = {}
    groups = defaultdict(list)
    alternate_groups = defaultdict(list)
    for identifier, single in sorted(sample["rows"].items()):
        text = single["text"]
        quotes = annotations[identifier]
        anchors = list(annotation_spans(text, quotes, identifier))
        predictions = list(database.execute("SELECT start,end,quote,status FROM reference "
                                           "WHERE revision=? AND path=? ORDER BY start,end,quote",
                                           (single["revision"], single["path"])))
        if any(not 0 <= a < b <= len(text) or text[a:b] != quote for a, b, quote, _ in predictions):
            raise ValueError(f"Stored extraction does not match the source sentence: {identifier}")
        matched = match_predictions(anchors, predictions)
        observed = set(matched.values())
        extras = [row[2] for i, row in enumerate(predictions) if i not in matched]
        misses = [quote for i, quote in enumerate(quotes) if i not in observed]
        counts = (len(matched), len(extras), len(misses))
        groups[single["stratum"]].append(counts)
        alternatives = title_number_alternatives(text, anchors)
        alternate_matches = match_predictions(anchors, predictions, alternatives)
        additional = len(alternate_matches) - len(matched)
        alternate_groups[single["stratum"]].append((counts[0] + additional, counts[1] - additional, counts[2] - additional))
        outcomes[identifier] = {"gold": quotes, "predictions": predictions, "missing": misses,
                                "extras": extras, "matched": len(matched),
                                "additional_matches_allowing_adjacent_law_number": additional}
    weighted = weighted_totals(groups, sample["population"])
    precision, recall = rates(weighted)
    keys = ("tp", "fp", "fn")
    strata = {}
    for group, values in groups.items():
        affected = sum(fp > 0 or fn > 0 for _, fp, fn in values)
        strata[group] = {"sampled": len(values), "counts": dict(zip(keys, map(sum, zip(*values)))),
                         "sentences_with_extraction_error": affected,
                         "sentence_with_error_wilson_95": wilson(affected, len(values))}
    alternate_precision, alternate_recall = rates(weighted_totals(alternate_groups, sample["population"]))
    sensitivity = {"weighted_precision": alternate_precision, "weighted_recall": alternate_recall,
                   "additional_matches": sum(row["additional_matches_allowing_adjacent_law_number"] for row in outcomes.values()),
                   "status": "exploratory secondary scoring defined after inspecting baseline mismatches"}
    return {"strata": strata,
            "weighted_token_totals": dict(zip(keys, weighted)),
            "weighted_precision": precision, "weighted_recall": recall,
            "approximate_stratified_sentence_bootstrap_95": bootstrap(groups, sample["population"]),
            "bootstrap_replicates": BOOTSTRAP_REPLICATES, "rows": outcomes,
            "adjacent_law_number_sensitivity": sensitivity,
            "limitations": ["single reader annotated raw text without seeing the extractor's predictions",
                            "intervals quantify sample variation conditional on labels and observed strata",
                            "a stratum with no observed errors does not exclude unseen errors",
                            "the measured population is active, unquoted main and supplementary sentences of in-force revisions",
                            "scores concern citation anchor detection, without validating target selection or legal meaning"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if bool(args.annotations) != bool(args.output):
        parser.error("--annotations and --output must be supplied together")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as database:
        if args.annotations:
            sample, labels = (path.read_bytes() for path in (args.sample, args.annotations))
            result = evaluate(database, json.loads(sample), json.loads(labels))
            result["inputs"] = {"sample": sha256(sample).hexdigest(), "annotations": sha256(labels).hexdigest()}
            output = args.output
        else:
            result = draw(args.data, database)
            output = args.sample
    raw = json_bytes(result)
    if args.verify:
        if output.read_bytes() != raw:
            raise ValueError("The citation probability evidence differs from replay")
    else:
        write_atomic(output, raw)


if __name__ == "__main__":
    main()
