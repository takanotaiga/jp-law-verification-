"""Recheck held-out opposition annotations against the archived source, independent of classifier outputs."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .opposition_sample import CLASSES, anchor
from .source import digest


def verify(root, db, sample_raw, annotations):
    sample = json.loads(sample_raw)
    bulk = root / "bulk.zip"
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (annotations["sample_sha256"] != sha256(sample_raw).hexdigest()
            or annotations["asof"] != sample["asof"] or metadata.get("asof") != sample["asof"]
            or metadata.get("index_ready") != "1" or metadata.get("bulk_sha256") != sample["pinned_bulk_sha256"]
            or digest(bulk) != sample["pinned_bulk_sha256"]):
        raise ValueError("Annotation sample or e-Gov snapshot differs from the retained inputs")

    cases = {case["case_id"]: case for case in sample["cases"]}
    reviews = annotations["reviews"]
    if len(cases) != len(sample["cases"]) or len(cases) != sample["sample_size"] or cases.keys() != reviews.keys():
        raise ValueError("Annotations must cover exactly the retained held-out candidates")

    checked, class_counts = 0, Counter()
    with ZipFile(bulk) as archive:
        for identity, case in cases.items():
            review = reviews[identity]
            revision, article, number = (case[field] for field in ("revision", "article_path", "article_number"))
            if any(review[field] != case[field] for field in ("revision", "article_path", "article_number")):
                raise ValueError(f"Annotation source address differs from the sample: {identity}")
            category = review["class"]
            if category not in CLASSES or not review["reasoning_ja"]:
                raise ValueError(f"Annotation class or rationale is incomplete: {identity}")

            raw, checksum = source_bytes(root, archive, db, revision)
            law, title, member = db.execute("SELECT law,title,locator FROM revision WHERE id=?", (revision,)).fetchone()
            source = {"law_title": title, "bulk_member": member, "sha256": checksum,
                      "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"}
            if source != review["source"] or (member, checksum) != (case["source_member"], case["source_sha256"]):
                raise ValueError(f"Annotation e-Gov source metadata differs from the held-out candidate: {identity}")
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", number, 0, 0, 0):
                raise ValueError(f"Held-out article differs from the archived source structure: {identity}")

            witnesses = {witness["mode"]: witness for witness in case["witnesses"]}
            roles = {citation["purpose"]: citation for citation in review["anchors"]}
            paired_role = "priority" if category in {"express-exception", "express-precedence"} else "prohibition-condition"
            if (len(roles) != len(review["anchors"])
                    or roles.keys() != {"obligation", "prohibition", "duty-condition", paired_role}
                    or len(witnesses) != len(case["witnesses"]) or witnesses.keys() != {"obligation", "prohibition"}):
                raise ValueError(f"Both normative modes and their evidence must be annotated: {identity}")
            for mode, witness in witnesses.items():
                if any(roles[mode][field] != witness[field] for field in ("path", "span")):
                    raise ValueError(f"Normative anchor differs from the held-out span: {identity}")
            for citation in roles.values():
                if not citation["path"].startswith(article + "/"):
                    raise ValueError(f"Normative anchor falls outside the reviewed article: {identity}")

            context, = review["context_anchors"]
            prefix, position = re.fullmatch(r"(.*/Article)\[(\d+)\]", article).groups()
            if (context["purpose"] != "registration-identity"
                    or not context["path"].startswith(f"{prefix}[{int(position) - 1}]/")):
                raise ValueError(f"Shared registration anchor must cite the preceding application article: {identity}")
            for evidence in [*roles.values(), context]:
                anchor(nodes, sentences, evidence["path"], evidence["quote"], evidence["span"])
                checked += 1
            class_counts[category] += 1

    if class_counts != annotations["class_counts"]:
        raise ValueError("Annotation summary differs from the source-checked classes")
    return {"cases": len(cases), "anchors": checked, "classes": dict(class_counts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/addressed-opposition-sample.json"))
    parser.add_argument("--annotations", type=Path, default=Path("research/opposition-address-heldout-annotations.json"))
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        print(verify(args.data, db, args.sample.read_bytes(), json.loads(args.annotations.read_bytes())))


if __name__ == "__main__":
    main()
