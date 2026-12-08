"""Independently reconstruct citation and target paths from archived responses."""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from .audit import independent
from .history_text import read_history_body
from .source import LAW_ID, json_bytes, write_atomic

MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
ARTICLE_PATH = re.compile(
    re.escape(MAIN) + r"(?:/(?:Part|Chapter|Section|Subsection|Division)\[[1-9]\d*\])*/Article\[[1-9]\d*\]"
)


def address_paths(nodes, address):
    article, paragraph, item = address
    parents = {p for p, (kind, number, deleted, hidden, quoted) in nodes.items()
               if kind == "Article" and number == article and not (deleted or hidden or quoted)
               and ARTICLE_PATH.fullmatch(p)}
    for key, level in ((paragraph, "Paragraph"), (item, "Item")):
        if key:
            parents = {p for p, (kind, number, deleted, hidden, quoted) in nodes.items()
                       if kind == level and number == key and not (deleted or hidden or quoted)
                       and p.rsplit("/", 1)[0] in parents}
    return sorted(parents)


def audit(root, report):
    mismatches = []
    counts = {"api_bodies": 0, "citation_spans": 0, "target_paths": 0, "api_failures": 0}

    @lru_cache(maxsize=32)
    def load_source(revision):
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError("Missing citation source")
        _, raw = body
        return sha256(raw).hexdigest(), independent(raw)[2]

    for group in report["observations"]:
        if "error" in group:
            counts["api_failures"] += 1
            continue
        law, day = group["law"], group["date"]
        if not LAW_ID.fullmatch(law) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("Malformed law or date")
        path = root / "api/asof-text" / law / f"{day}.xml"
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != group["sha256"]:
            mismatches.append({"law": law, "date": day, "reason": "target response hash differs"})
            continue
        _, nodes, _ = independent(raw)
        counts["api_bodies"] += 1
        for row in group["results"]:
            source_hash, sentences = load_source(row["source_revision"])
            first, last = row["span"]
            text = sentences.get(row["source_path"], "")
            if (source_hash != row["source_sha256"] or not 0 <= first < last <= len(text)
                    or text[first:last] != row["quote"]):
                mismatches.append({"path": row["source_path"], "reason": "source citation differs"})
            else:
                counts["citation_spans"] += 1
            if address_paths(nodes, row["address"]) != sorted(row["paths"]):
                mismatches.append({"edition": group["edition"], "address": row["address"],
                                   "reason": "target address differs"})
            else:
                counts["target_paths"] += 1
    return {"counts": counts, "mismatches": mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.report.read_bytes()
    result = audit(args.data, json.loads(raw))
    result["report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["counts"], len(result["mismatches"]), "mismatches")
    return bool(result["mismatches"])


if __name__ == "__main__":
    raise SystemExit(main())
