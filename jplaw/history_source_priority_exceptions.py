"""Replay the two target-body exceptions after the 511-body historical refresh."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

from .history_source_absence_audit import asof_body, exact_body, sha, source_reference, unique_address
from .source import json_bytes, write_atomic


DEFAULT = Path("data/history-source-new-revisions-priority-review")
INPUTS = {
    "scan": "ef3975bce6c8d9792d0bdb89f0a3f340f243eec337b7d3f3f5a47f1b3bd3dde7",
    "nonpresent": "c3d424fd228ece914dd0ec47f17b1cd05b66413e9f48b3b121e809b28ebbad95",
    "retry": "d5d0ab23353980c6a779fca7aa61c12a5b1c092f7ed3c5fe275bc161ea6fbcc8",
}
HEALTH = "211AC0000000070"
HEALTH_UNAVAILABLE = f"{HEALTH}_20260401_505AC0000000031"
HEALTH_SELECTED = f"{HEALTH}_20260401_507AC0000000087"
FARM = "405AC0000000072"
FARM_EMPTY = f"{FARM}_20160401_427AC0000000050"
FARM_SELECTED = f"{FARM}_20160401_427AC0000000063"
FARM_SELECTED_HASH = "6c6d224c56ce0148cea8012553f26c11b6829fb6fff5299a644cf30b10cd9fd0"
FARM_EMPTY_HASH = "d21f6e88b16c5191b1be3cb799aaefd10c74c000a9cafa14b64bf058383a95c7"
ASOF_FLOOR = "2017-04-01"
HEALTH_ERROR = "<ErrorInfo><code>404004</code><message>指定のパラメータで取得できる法令本文ファイルは存在しません。</message></ErrorInfo>"
DATE_FLOOR_ERROR = "<ErrorInfo><code>400044</code><message>法令の時点（asof）には2017-04-01以降を指定してください。</message></ErrorInfo>"


def selected(root, law, requests, expected, *, offline):
    views = {}
    for when in sorted(set(requests)):
        record, view = asof_body(root, law, date.fromisoformat(when), offline=offline)
        if record["revision"] != expected:
            raise ValueError(f"Date-selected edition differs from the observed one: {law} {when}")
        views[when] = record, view
    return views


def run(root, paths, *, offline):
    payloads = {}
    for key, path in paths.items():
        raw = path.read_bytes()
        if sha(raw) != INPUTS[key]:
            raise ValueError(f"The exact historical refresh input differs: {key}")
        payloads[key] = json.loads(raw)
    scan, missing, retry = (payloads[key] for key in ("scan", "nonpresent", "retry"))
    failures = [row for row in retry if "error" in row]
    failed, = failures
    if failed["revision"] != HEALTH_UNAVAILABLE or failed["error"] != "HTTP Error 404: Not Found":
        raise ValueError("The exact-revision acquisition failure differs")

    health = [row for row in scan["references"]
              if any(p["revision"] == HEALTH_UNAVAILABLE and p["status"] == "body-unavailable" for p in row["targets"])]
    farm = missing["references"]
    if len(health) != 5 or len(farm) != 11:
        raise ValueError("The review does not cover the observed five and eleven source references")
    health_views = selected(root, HEALTH, (r["asof"] for r in health), HEALTH_SELECTED, offline=offline)
    farm_views = selected(root, FARM, (r["asof"] for r in farm if r["asof"] >= ASOF_FLOOR), FARM_SELECTED, offline=offline)
    selected_exact, exact_view = exact_body(root, FARM_SELECTED, FARM_SELECTED_HASH, offline=offline)
    empty, _ = exact_body(root, FARM_EMPTY, FARM_EMPTY_HASH, offline=offline)
    if empty["metadata"]["main_provision"] != {"present": True, "direct_children": [],
                                                "structural_units": 0, "xml_article_elements": 0}:
        raise ValueError("The raw older projection must contain an empty principal portion")
    if any(r["sha256"] != FARM_SELECTED_HASH for r, _ in farm_views.values()):
        raise ValueError("The exact alternative and all four successful date responses must be byte-identical")

    health_observations, farm_observations, statuses = [], [], Counter()
    for row in health:
        candidates = {r["revision"]: r for r in row["targets"]}
        if HEALTH_SELECTED not in candidates or candidates[HEALTH_UNAVAILABLE]["source_sha256"] is not None:
            raise ValueError("The date-selected and missing Health Insurance Act candidates must both appear in the scan")
        witness = source_reference(root, row, "大正十一年法律第七十号", offline=offline)
        record, view = health_views[row["asof"]]
        health_observations.append({"source": witness, "asof": row["asof"], "target": unique_address(view, row["address"])})
        statuses["health-date-selected-alternative"] += 1

    for row in farm:
        absent, = row["new_nonpresent_targets"]
        if (absent["revision"] != FARM_EMPTY or absent["status"] != "main-provision-unavailable"
                or absent["source_sha256"] != FARM_EMPTY_HASH or row["address"] != ["9", "1", ""]):
            raise ValueError("The new empty-main pair does not match the reviewed revision and cited paragraph")
        witness = source_reference(root, row, "平成五年法律第七十二号", offline=offline)
        before_floor = row["asof"] < ASOF_FLOOR
        view = exact_view if before_floor else farm_views[row["asof"]][1]
        reason = "farm-exact-alternative-before-asof-floor" if before_floor else "farm-date-selected-alternative"
        statuses[reason] += 1
        farm_observations.append({"source": witness, "asof": row["asof"], "status": reason,
                                  "target": unique_address(view, row["address"])})
    if statuses != {"health-date-selected-alternative": 5, "farm-date-selected-alternative": 8,
                    "farm-exact-alternative-before-asof-floor": 3}:
        raise ValueError("Evidence groups changed; a new review is required")
    return {
        "inputs": INPUTS, "counts": dict(statuses), "legal_applicability": "unverified",
        "health": {"exact_failure": failed, "date_selected": [record for record, _ in health_views.values()],
                   "exact_error_observed": {"status": 404, "body": HEALTH_ERROR,
                                            "sha256": sha(HEALTH_ERROR.encode())},
                   "observations": health_observations},
        "farm": {"empty_exact_revision": empty, "same_day_label_exact_alternative": selected_exact,
                 "date_selected": [record for record, _ in farm_views.values()], "observations": farm_observations,
                 "date_api_floor": ASOF_FLOOR,
                 "pre_floor_response_observed": {"status": 400, "body": DATE_FLOOR_ERROR,
                                        "sha256": sha(DATE_FLOOR_ERROR.encode()),
                                        "requested_date": "2016-04-01",
                                        "url": f"https://laws.e-gov.go.jp/api/2/law_data/{FARM}?response_format=xml&asof=2016-04-01"}},
        "limitations": [
            "A dated response or exact alternative proves address presence in that retrieved body. Neither reconstructs the unavailable or empty-body candidate.",
            "Three 2016 citations have only a same-date-label exact alternative, not an official date selection for that day.",
            "No legal applicability, grandfathering or substantive legal conclusion is asserted.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=DEFAULT / "scan.json")
    parser.add_argument("--nonpresent", type=Path, default=DEFAULT / "nonpresent.json")
    parser.add_argument("--retry", type=Path, default=Path("evidence/history-source-new-revisions-priority-retry.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in INPUTS}
    result = run(args.data, paths, offline=args.offline)
    raw = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The source replay differs from retained evidence")
    else:
        write_atomic(args.report, raw)
    print(json.dumps(result["counts"]), flush=True)


if __name__ == "__main__":
    main()
