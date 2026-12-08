"""Compare retired e-Gov captures for unresolved citation targets."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from .amendment_calendar import date_key
from .enactments import cohort
from .legacy_egov import capture_time, captures
from .legacy_location import display_parts, project, statute_path
from .local_government_history import LAW as LOCAL_GOVERNMENT
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LegacyCitationComparisonCertificates"
JAPAN = ZoneInfo("Asia/Tokyo")


def citation_key(law, citation):
    return (law, citation["asof"], tuple(citation["address"]))


def capture_window(day):
    reference = date.fromisoformat(day)
    return {"from": (reference - timedelta(days=366)).strftime("%Y%m%d"),
            "through": (reference + timedelta(days=366)).strftime("%Y%m%d")}


def comparisons(root, ndl, review, *, offline, workers=2):
    expected = {(row["law"], row["day"], tuple(row["address"])) for row in review}
    sources = {}
    for law, authority, citation in cohort(ndl):
        key = citation_key(law, citation)
        if key not in expected:
            continue
        if key in sources:
            raise ValueError("Ambiguous law, date and address in the historical citation cohort")
        sources[key] = authority, citation
    if len(expected) != len(review) or not expected <= sources.keys() or any(k[0] == LOCAL_GOVERNMENT for k in expected):
        raise ValueError("Unexpected or duplicated legacy archive review target")

    def compare(spec):
        law, day, address = spec["law"], spec["day"], spec["address"]
        authority, citation = sources[(law, day, tuple(address))]
        window = {**capture_window(day), "captures": spec["captures"]}
        observations = []
        for raw, origin in captures(root, statute_path(law), window, offline=offline):
            observed_day = capture_time(origin["timestamp"]).astimezone(JAPAN).date().isoformat()
            observations.append({"source": origin, "day_jst": observed_day, "projection": project(raw, authority, address)})
        recognized = [row for row in observations if row["projection"]["status"] == "observed"]
        before = max((row for row in recognized if row["day_jst"] < day),
                     key=lambda row: row["source"]["timestamp"], default=None)
        after = min((row for row in recognized if row["day_jst"] >= day),
                    key=lambda row: row["source"]["timestamp"], default=None)
        if before is None or after is None:
            status = "one-sided" if recognized else "no-verified-target-display"
            publications = None
        else:
            status = ("bracketing-displays-agree" if display_parts(before["projection"]) ==
                      display_parts(after["projection"]) else "bracketing-displays-differ")
            publications = [event for event in authority["events"]
                            if event["promulgated"] is None or before["day_jst"] <= event["promulgated"] <= after["day_jst"]]
        return {"law": law, "title": authority["title"], "citation": citation, "status": status,
                "observations": observations, "selected": {key: row["source"]["timestamp"] if row else None
                    for key, row in (("before", before), ("after", after))},
                "catalogue": {"id": authority["ndl_id"], "history": authority["sources"]["history"],
                              "promulgated_in_bracket_or_undated": publications},
                "citation_date_text": "unverified", "legal_applicability": "unverified"}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(compare, review))


def evaluate(root, ndl, review, *, offline, workers):
    rows = comparisons(root, ndl, review, offline=offline, workers=workers)
    observations = [capture for row in rows for capture in row["observations"]]
    return {"comparisons": rows, "counts": {"citation_targets": len(rows),
            "capture_observations": len(observations),
            "distinct_verified_html_payloads": len({c["source"]["sha256"] for c in observations}),
            "target_display_status": dict(Counter(c["projection"]["status"] for c in observations)),
            "comparison_status": dict(Counter(r["status"] for r in rows))},
            "limitations": ["capture-time-is-not-effective-date", "recorded-amending-enactments-can-have-delayed-effect",
                            "a-missing-display-is-not-proof-of-statutory-absence"]}


def generate(report):
    declarations, bindings = [], {}

    def string(value):
        chunks = re.split(r"([\x00-\x1f])", value)
        if len(chunks) == 1:
            return lean_string(value)
        terms = [f"String.singleton (Char.ofNat {ord(chunk)})" if i % 2 else lean_string(chunk)
                 for i, chunk in enumerate(chunks) if chunk]
        return "(" + " ++ ".join(terms) + ")"

    def term(capture):
        def row(part):
            path, text = part
            return f"({lean_list(path, string)}, {string(text)})"
        return lean_list(display_parts(capture["projection"]), row)

    for row in report["comparisons"]:
        pair = row["selected"]
        if not pair["before"] or not pair["after"]:
            continue
        sources = {v["source"]["timestamp"]: v for v in row["observations"]}
        left, right = sources[pair["before"]], sources[pair["after"]]
        same = str(row["status"] == "bracketing-displays-agree").lower()
        bound = f"(decide ({date_key(left['day_jst'])} < {date_key(row['citation']['asof'])} " \
                f"∧ {date_key(row['citation']['asof'])} ≤ {date_key(right['day_jst'])}))"
        binding = {"law": row["law"], "citation": row["citation"], "status": row["status"],
                   "before": left["source"], "after": right["source"],
                   "before_anchor": left["projection"]["article_anchor"],
                   "after_anchor": right["projection"]["article_anchor"]}
        name = sha256(json_bytes(binding)).hexdigest()
        if name in bindings:
            raise ValueError("Duplicate legacy comparison proof")
        bindings[name] = binding
        declarations.append(f"theorem cert_{name} :\n  ({bound}, {term(left)} == {term(right)}) = (true, {same}) := rfl"
                            f"\n#print axioms cert_{name}")
    header = f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 0\n"
    return (header + "\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    source, recipe = args.ndl_report.read_bytes(), args.review.read_bytes()
    report = evaluate(args.data, json.loads(source), json.loads(recipe), offline=args.offline, workers=args.workers)
    report["inputs"] = {"ndl_report": sha256(source).hexdigest(), "review": sha256(recipe).hexdigest()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "lean_toolchain_sha256": sha256(Path("lean-toolchain").read_bytes()).hexdigest()})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("Legacy citation comparison evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
