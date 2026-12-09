"""Compare numbered appendix audits at identical source occurrences."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from .source import digest, json_bytes, write_atomic


KEY_FIELDS = ("revision", "path", "span", "quote", "kind", "number", "source_sha256")
MATCHES = {"displayed-appendix-present", "displayed-nested-table-present"}
ABSENT = "displayed-appendix-name-absent"


def compare(previous, previous_rows, current, current_rows):
    old, new = (json.loads(report.read_bytes()) for report in (previous, current))
    if any(old[field] != new[field] for field in ("asof", "bulk_sha256", "indexed_revisions", "indexed_sentences", "reference_count")):
        raise ValueError("The reports must use the same snapshot and reference count")
    if digest(previous_rows) != old["receipt_sha256"] or digest(current_rows) != new["receipt_sha256"]:
        raise ValueError("An appendix receipt does not match its report")
    changes, formerly_absent = Counter(), Counter()
    examples = defaultdict(list)
    moved_targets, total = 0, 0
    with previous_rows.open(encoding="utf-8") as before, current_rows.open(encoding="utf-8") as after:
        for left_line, right_line in zip(before, after, strict=True):
            left, right = json.loads(left_line), json.loads(right_line)
            if any(left[key] != right[key] for key in KEY_FIELDS):
                raise ValueError("Appendix occurrence identity changed between snapshots")
            total += 1
            was, became = left["status"], right["status"]
            if was == ABSENT:
                formerly_absent[became] += 1
            if was != became:
                changes[was, became] += 1
                if len(examples[was, became]) < 2:
                    examples[was, became].append({"before": left, "after": right})
            elif left["target_paths"] != right["target_paths"]:
                moved_targets += 1
    if total != old["reference_count"] or sum(formerly_absent.values()) != old["status_counts"][ABSENT]:
        raise ValueError("The receipt does not cover the recorded reference counts")
    return {"baseline_report_sha256": digest(previous), "baseline_receipt_sha256": old["receipt_sha256"],
            "current_report_sha256": digest(current), "current_receipt_sha256": new["receipt_sha256"],
            "compared_references": total, "changed_status": sum(changes.values()),
            "same_status_changed_paths": moved_targets,
            "formerly_absent": sum(formerly_absent.values()),
            "formerly_absent_now_with_structural_match": sum(formerly_absent[status] for status in MATCHES),
            "formerly_absent_outcomes": dict(formerly_absent),
            "transitions": [{"from": prior, "to": next_status, "count": count, "examples": examples[prior, next_status]}
                            for (prior, next_status), count in sorted(changes.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous-report", "previous-rows", "current-report", "current-rows", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = compare(args.previous_report, args.previous_rows, args.current_report, args.current_rows)
    encoded = json_bytes(result)
    if args.verify:
        if encoded != args.output.read_bytes():
            raise ValueError("Appendix replay delta differs from the retained evidence")
    else:
        write_atomic(args.output, encoded)
    print(result["compared_references"], "compared;", result["formerly_absent_now_with_structural_match"],
          "formerly absent references now have a structural match", flush=True)


if __name__ == "__main__":
    main()
