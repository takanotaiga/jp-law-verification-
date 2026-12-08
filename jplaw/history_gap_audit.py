"""Audit the e-Gov coverage limits behind missing historical edition candidates."""
import argparse
from base64 import b64decode, b64encode
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .crossref_asof import ASOF_MINIMUM
from .history_target_refresh import verify_source_spans
from .prove import check, lean_list, lean_string
from .source import API, LAW_ID, REVISION, digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalGapCertificates"
ENFORCED = {"CurrentEnforced", "PreviousEnforced"}


def observe(root, law, day, kind, *, offline):
    endpoint, query = ("law_data", "asof") if kind == "asof" else ("law_revisions", "amendment_date_to")
    url = f"{API}/{endpoint}/{law}?{urlencode({query: day.isoformat(), 'response_format': 'json'})}"
    archive = root / "api" / "historical-gap" / law / f"{day.isoformat()}-{kind}.json"
    if archive.exists():
        envelope = json.loads(archive.read_bytes())
        raw = b64decode(envelope["raw_base64"], validate=True)
        status = envelope["http_status"]
        if envelope["url"] != url or sha256(raw).hexdigest() != envelope["sha256"]:
            raise ValueError(f"Archived HTTP response differs from its provenance: {url}")
    else:
        if offline:
            raise ValueError(f"No archived HTTP response: {url}")
        request = Request(url, headers={"User-Agent": "jp-law-verify/0.1", "Accept": "application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                status, raw = response.status, response.read()
        except HTTPError as exc:
            if exc.code not in {400, 404}:
                raise
            with exc:
                status, raw = exc.code, exc.read()
    parsed = json.loads(raw)
    if not isinstance(parsed, dict) or status not in {200, 400, 404}:
        raise ValueError(f"Unexpected endpoint response: {url}")
    if status == 200:
        if parsed.get("law_info", {}).get("law_id") != law:
            raise ValueError(f"Endpoint law identity differs: {url}")
        if kind == "revisions" and not isinstance(parsed.get("revisions"), list):
            raise ValueError(f"Endpoint did not return a revision list: {url}")
    elif not isinstance(parsed.get("code"), str):
        raise ValueError(f"Endpoint did not return an error code: {url}")
    evidence = {"url": url, "http_status": status, "sha256": sha256(raw).hexdigest()}
    if not archive.exists():
        write_atomic(archive, json_bytes({**evidence, "raw_base64": b64encode(raw).decode("ascii")}))
    return parsed, {**evidence, "archive": str(archive.relative_to(root))}


def evaluate(root, baseline, *, offline):
    references = [ref for ref in baseline["references"] if ref["status"] == "edition-unavailable"]
    source_audit = verify_source_spans(root, references, explicit_addresses=True)
    catalogs, groups, source_keys = {}, defaultdict(list), set()

    def catalog(law):
        if law not in catalogs:
            path = root / "api" / "history" / f"{law}.json"
            raw = path.read_bytes()
            doc = json.loads(raw)
            if doc["law_info"]["law_id"] != law:
                raise ValueError(f"Catalog law identity differs: {law}")
            entries = {}
            for row in doc["revisions"]:
                revision = row["law_revision_id"]
                parsed = REVISION.fullmatch(revision)
                if not parsed or parsed[1] != law or revision in entries:
                    raise ValueError(f"Invalid or duplicate catalog entry: {revision}")
                entries[revision] = row
            catalogs[law] = entries, sha256(raw).hexdigest()
        return catalogs[law]

    for ref in references:
        law, = ref["law_candidates"]
        source_law = ref["revision"].split("_", 1)[0]
        if not LAW_ID.fullmatch(law) or not LAW_ID.fullmatch(source_law):
            raise ValueError("Invalid citation law identity")
        key = ref["revision"], ref["path"], tuple(ref["span"])
        if key in source_keys:
            raise ValueError(f"Duplicate citation: {key}")
        source_keys.add(key)
        day = date.fromisoformat(ref["asof"])
        source_entry = catalog(source_law)[0].get(ref["revision"], {})
        if (source_entry.get("amendment_enforcement_date") != day.isoformat()
                or source_entry.get("current_revision_status") not in ENFORCED):
            raise ValueError(f"Citation query date differs from catalog: {key}")
        groups[law, day].append(ref)
        catalog(law)

    def process(key):
        law, day = key
        entries, sha = catalogs[law]
        dated = sorted({date.fromisoformat(row["amendment_enforcement_date"]) for row in entries.values()
                        if row.get("current_revision_status") in ENFORCED and row.get("amendment_enforcement_date")})
        group = {"law": law, "date": day.isoformat(), "catalog_sha256": sha,
                 "catalog_dates": [d.isoformat() for d in dated], "references": groups[key]}
        try:
            asof, asof_evidence = observe(root, law, day, "asof", offline=offline)
            filtered, filtered_evidence = observe(root, law, day, "revisions", offline=offline)
        except (OSError, ValueError) as exc:
            return {**group, "status": "endpoint-observation-failed", "error": str(exc)}
        ids = [r["law_revision_id"] for r in filtered.get("revisions", [])]
        asof_error = asof.get("code")
        asof_revision = (asof.get("revision_info") or {}).get("law_revision_id")
        verified = (day < ASOF_MINIMUM and dated and day < dated[0]
                    and asof_evidence["http_status"] == 400 and asof_error == "400044"
                    and filtered_evidence["http_status"] == 200 and not ids)
        status = "confirmed-dated-edition-gap" if verified else "requires-version-review"
        return {**group, "status": status, "asof_error": asof_error, "asof_revision": asof_revision,
                "filtered_revisions": ids, "asof_response": asof_evidence, "revisions_response": filtered_evidence}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(process, sorted(groups)))
    groups_by_status, refs_by_status = Counter(), Counter()
    for group in results:
        groups_by_status[group["status"]] += 1
        refs_by_status[group["status"]] += len(group["references"])
    return {"asof_floor": ASOF_MINIMUM.isoformat(), "source_audit": source_audit,
            "source_and_target_catalog_sha256": {law: digest for law, (_, digest) in catalogs.items()},
            "groups": results, "groups_by_status": dict(groups_by_status), "citations_by_status": dict(refs_by_status),
            "legal_applicability": "unverified"}


def generate(report):
    def day_number(value):
        return str(date.fromisoformat(value).year * 10_000 + int(value[5:7]) * 100 + int(value[8:10]))

    statements, bindings = [], {}
    for row in report["groups"]:
        if row["status"] != "confirmed-dated-edition-gap":
            continue
        identifier = sha256(json_bytes([row["law"], row["date"], row["catalog_sha256"]])).hexdigest()
        dates = lean_list(row["catalog_dates"], day_number)
        error = lean_string(row["asof_error"])
        revisions = lean_list(row["filtered_revisions"], lean_string)
        statements.append(f"theorem cert_{identifier} :\n  VerifiedCatalogGap {day_number(row['date'])} "
                          f"{day_number(report['asof_floor'])} {dates} {error} {revisions} :=\n"
                          f"  ⟨by decide, by decide, by decide, rfl, rfl⟩\n#print axioms cert_{identifier}")
        bindings[identifier] = {"law": row["law"], "date": row["date"], "catalog_sha256": row["catalog_sha256"],
                                "asof_sha256": row["asof_response"]["sha256"],
                                "filtered_history_sha256": row["revisions_response"]["sha256"],
                                "citation_count": len(row["references"])}
    header = f"import JPVerify.HistoricalAvailability\nopen JPVerify.HistoricalAvailability\nnamespace {NAMESPACE}\n\n"
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lean-output", type=Path, required=True)
    parser.add_argument("--proof-manifest", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    baseline = args.baseline.read_bytes()
    report = evaluate(args.data, json.loads(baseline), offline=args.offline or args.verify)
    report["baseline_sha256"] = sha256(baseline).hexdigest()
    raw = json_bytes(report)
    source, bindings = generate(report)
    if not bindings or report["groups_by_status"].get("endpoint-observation-failed"):
        if not args.verify:
            write_atomic(args.output, raw)
        raise SystemExit("Incomplete endpoint evidence. See the audit report for unresolved groups.")
    metadata = json_bytes({"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/HistoricalAvailability.lean")),
                           "namespace": NAMESPACE, "certificates": len(bindings), "bindings": bindings})
    if args.verify:
        if (args.output.read_bytes() != raw or args.lean_output.read_bytes() != source
                or args.proof_manifest.read_bytes() != metadata):
            raise ValueError("Audit or certificate artifacts differ from the archived evidence")
        ok, log = check(args.lean_output, bindings, axiom_free=True, namespace=NAMESPACE)
    else:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "HistoricalGap.lean"
            path.write_bytes(source)
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        write_atomic(args.output, raw)
        write_atomic(args.lean_output, source)
        write_atomic(args.proof_manifest, metadata)
    print(report["citations_by_status"], len(bindings), "gap certificates passed at trust 0 without axioms")


if __name__ == "__main__":
    main()
