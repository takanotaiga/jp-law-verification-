"""Replay permission/prohibition diagnostic annotations against the pinned e-Gov XML."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from .audit import independent
from .opposition_sample import anchor
from .source import REVISION, digest


JUDGMENTS = {"express-exception", "express-precedence", "purpose-scope-distinction", "unresolved"}


def verify(bulk, sample_raw, annotations):
    sample = json.loads(sample_raw)
    if (annotations["sample_sha256"] != sha256(sample_raw).hexdigest()
            or digest(bulk) != sample["pinned_bulk_sha256"]):
        raise ValueError("Diagnostic sample or source archive differs from the retained inputs")
    cases = {case["case_id"]: case for case in sample["cases"]}
    reviews = annotations["reviews"]
    if (len(cases) != len(sample["cases"]) or len(cases) != sample["sample_size"]
            or annotations["sample_size"] != len(cases) or cases.keys() != reviews.keys()):
        raise ValueError("Annotations must cover exactly the frozen diagnostic sample")

    checked, counts, editions = 0, Counter(), {}
    with ZipFile(bulk) as archive:
        def load(revision, source):
            identity = REVISION.fullmatch(revision)
            if (not identity or source["kind"] != "bulk" or source["locator"] != f"{revision}/{revision}.xml"
                    or source["url"] != f"https://laws.e-gov.go.jp/law/{identity[1]}/{identity[2]}_{identity[3]}"):
                raise ValueError(f"Inconsistent archive provenance: {revision}")
            if revision not in editions:
                raw = archive.read(source["locator"])
                _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
                editions[revision] = sha256(raw).hexdigest(), nodes, sentences
            checksum, nodes, sentences = editions[revision]
            if checksum != source["sha256"]:
                raise ValueError(f"Archive body differs from the stated SHA-256: {revision}")
            return nodes, sentences

        for identity, case in cases.items():
            review = reviews[identity]
            if any(review[key] != case[key] for key in ("revision", "article_path", "article_number", "source")):
                raise ValueError(f"Annotation refers to a different candidate: {identity}")
            if review["judgment"] not in JUDGMENTS or not review["relationship_ja"] or not review["open_ja"]:
                raise ValueError(f"Missing diagnostic judgment, relationship, or uncertainty: {identity}")
            article = case["article_path"]
            nodes, sentences = load(case["revision"], case["source"])
            if nodes.get(article) != ("Article", case["article_number"], 0, 0, 0):
                raise ValueError(f"Unexpected article in the original XML: {identity}")
            witnesses = {witness["mode"]: witness for witness in case["witnesses"]}
            if len(case["witnesses"]) != 2 or witnesses.keys() != {"permission", "prohibition"}:
                raise ValueError(f"Expected one permission and one prohibition: {identity}")
            for mode, witness in witnesses.items():
                side = review[mode]
                if any(not side[name] for name in ("actor_ja", "action_ja", "scope_ja", "timing_ja")):
                    raise ValueError(f"Actor, action, scope and timing are required for {mode}: {identity}")
                if len(side["anchors"]) < 2 or side["anchors"][0] != {key: witness[key] for key in ("path", "quote", "span")}:
                    raise ValueError(f"Annotation must cite the selected {mode} and its scope: {identity}")
            for evidence in [*review["permission"]["anchors"], *review["prohibition"]["anchors"], *review["relationship_anchors"]]:
                if not evidence["path"].startswith(article + "/"):
                    raise ValueError(f"Normative evidence is outside the sampled article: {identity}")
                anchor(nodes, sentences, evidence["path"], evidence["quote"], evidence["span"])
                checked += 1
            if not review["relationship_anchors"]:
                raise ValueError(f"Relationship requires an original source anchor: {identity}")
            for evidence in review["related_context"]:
                extra_nodes, extra_sentences = load(evidence["revision"], evidence["source"])
                if not evidence["relation_ja"]:
                    raise ValueError(f"Related context requires a stated connection: {identity}")
                anchor(extra_nodes, extra_sentences, evidence["path"], evidence["quote"], evidence["span"])
                checked += 1
            counts[review["judgment"]] += 1
    if counts != annotations["judgment_counts"]:
        raise ValueError("Judgment counts differ from the annotated cases")
    return {"cases": len(cases), "editions": len(editions), "anchors": checked, "judgments": dict(counts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bulk", type=Path, default=Path("data/bulk.zip"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/permission-prohibition-diagnostic-sample.json"))
    parser.add_argument("--annotations", type=Path, default=Path("research/permission-prohibition-diagnostic-annotations.json"))
    args = parser.parse_args()
    print(verify(args.bulk, args.sample.read_bytes(), json.loads(args.annotations.read_bytes())))


if __name__ == "__main__":
    main()
