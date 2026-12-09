"""Independently reconstruct citation and target paths from archived responses."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from .asof_probe import archived_asof_url, asof_urls, inspect_response, read_asof_archive
from .audit import independent
from .crossref_asof import group_references
from .history_lookup import date_candidates
from .history_text import read_history_body
from .source import LAW_ID, REVISION, json_bytes, write_atomic

MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
CONTAINERS = r"(?:/(?:Part|Chapter|Section|Subsection|Division)\[[1-9]\d*\])*"
MAIN_CONTAINERS = re.escape(MAIN) + CONTAINERS
ARTICLE_PATH = re.compile(MAIN_CONTAINERS + r"/Article\[[1-9]\d*\]")
MAIN_UNIT_PATH = re.compile(MAIN_CONTAINERS + r"/(?:Article|Paragraph)\[[1-9]\d*\]")
SUPPLEMENT_PATH = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[[1-9]\d*\]")


def main_unit_paths(nodes):
    return [path for path, (kind, _, _, _, quoted) in nodes.items()
            if kind in {"Article", "Paragraph"} and not quoted and MAIN_UNIT_PATH.fullmatch(path)]


def address_paths(nodes, address, *, scope=MAIN, include_inactive=False):
    if scope != MAIN and not SUPPLEMENT_PATH.fullmatch(scope):
        raise ValueError(f"Unsupported consolidated address scope: {scope}")
    article_path = ARTICLE_PATH if scope == MAIN else re.compile(re.escape(scope) + CONTAINERS + r"/Article\[[1-9]\d*\]")
    article, paragraph, item = address
    parents = {p for p, (kind, number, deleted, hidden, quoted) in nodes.items()
               if kind == "Article" and number == article and not quoted and (include_inactive or not (deleted or hidden))
               and article_path.fullmatch(p)}
    for key, level in ((paragraph, "Paragraph"), (item, "Item")):
        if key:
            parents = {p for p, (kind, number, deleted, hidden, quoted) in nodes.items()
                       if kind == level and number == key and not quoted and (include_inactive or not (deleted or hidden))
                       and p.rsplit("/", 1)[0] in parents}
    return sorted(parents)


def audit(root, report):
    mismatches = []
    counts = {"api_bodies": 0, "citation_spans": 0, "target_paths": 0, "api_failures": 0}
    sources = defaultdict(list)
    previous_response = None

    for group in report["observations"]:
        if "error" in group:
            counts["api_failures"] += 1
            continue
        law, day = group["law"], group["date"]
        if not LAW_ID.fullmatch(law) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("Malformed law or date")
        path = root / "api/asof-text" / law / f"{day}.xml"
        raw = read_asof_archive(path)
        checksum = sha256(raw).hexdigest()
        if checksum != group["sha256"]:
            mismatches.append({"law": law, "date": day, "reason": "target response hash differs"})
            continue
        if archived_asof_url(path, raw, *asof_urls(law, day)) != group["url"]:
            mismatches.append({"law": law, "date": day, "reason": "target response origin differs"})
            continue
        identity = law, checksum
        if identity != previous_response:
            revision = inspect_response(raw, law)
            _, nodes, _ = independent(raw)
            main_available = bool(main_unit_paths(nodes))
            previous_response = identity
        if revision != group["edition"]:
            mismatches.append({"law": law, "date": day, "reason": "target response edition differs"})
            continue
        counts["api_bodies"] += 1
        for row in group["results"]:
            sources[row["source_revision"]].append(row)
            paths = address_paths(nodes, row["address"])
            status = ("main-provision-unavailable" if not main_available
                      else "address-present" if len(paths) == 1
                      else "address-ambiguous" if paths else "address-not-active")
            if paths != sorted(row["paths"]) or status != row["status"]:
                mismatches.append({"edition": group["edition"], "address": row["address"],
                                   "reason": "target address or status differs"})
            else:
                counts["target_paths"] += 1
    for revision, rows in sources.items():
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError(f"Missing citation source: {revision}")
        _, raw = body
        source_hash, sentences = sha256(raw).hexdigest(), independent(raw)[2]
        for row in rows:
            first, last = row["span"]
            text = sentences.get(row["source_path"], "")
            if (source_hash != row["source_sha256"] or not 0 <= first < last <= len(text)
                    or text[first:last] != row["quote"]):
                mismatches.append({"path": row["source_path"], "reason": "source citation differs"})
            else:
                counts["citation_spans"] += 1
    return {"counts": counts, "mismatches": mismatches}


def audit_census(report, baseline):
    if report["sample_seed"] is not None:
        raise ValueError("Coverage audit requires an all-groups report")
    if report["legal_applicability"] != "unverified":
        raise ValueError("Census report cannot establish legal applicability")
    groups, before_floor = group_references(baseline, report.get("edition_count", "multiple"))
    totals, statuses = Counter(), Counter()
    by_candidate_count = defaultdict(Counter)
    seen_groups = set()
    for group in report["observations"]:
        identity = group["law"], date.fromisoformat(group["date"])
        references = groups.get(identity)
        if references is None or identity in seen_groups or group["citations"] != len(references):
            raise ValueError(f"Duplicate, unexpected or incomplete query group: {identity}")
        seen_groups.add(identity)
        if "error" in group:
            totals.update(failed_groups=1, citations_in_failed_groups=len(references))
            for ref in references:
                bucket = "single" if len(ref["targets"]) == 1 else "multiple"
                by_candidate_count[bucket]["query_failed"] += 1
            continue

        pending = {(ref["revision"], ref["path"], tuple(ref["span"])): ref for ref in references}
        if len(pending) != len(references):
            raise ValueError(f"Duplicate citation in baseline: {identity}")
        for row in group["results"]:
            key = row["source_revision"], row["source_path"], tuple(row["span"])
            source = pending.pop(key, None)
            if source is None or any(source[field] != row[field] for field in ("quote", "address", "source_sha256")):
                raise ValueError(f"Duplicate, missing or altered citation in query result: {key}")
            target = next((t for t in source["targets"] if t["revision"] == group["edition"]), None)
            is_candidate = target is not None
            local_status = target["status"] if is_candidate else None
            if row["catalog_match"] is not is_candidate or row["local_status"] != local_status:
                raise ValueError(f"Recorded candidate match differs from baseline: {key}")
            statuses[row["status"]] += 1
            bucket = "single" if len(source["targets"]) == 1 else "multiple"
            by_candidate_count[bucket]["checked"] += 1
            by_candidate_count[bucket][row["status"]] += 1
            by_candidate_count[bucket]["catalog_matches" if is_candidate else "outside_catalog"] += 1
            if target is None:
                totals["outside_catalog"] += 1
                continue
            totals["catalog_matches"] += 1
            if target["status"] == "body-unavailable":
                totals["candidate_body_previously_unavailable"] += 1
            if target.get("source_sha256"):
                totals["candidate_body_hash_available"] += 1
                if target["source_sha256"] == group["sha256"]:
                    totals["candidate_body_hash_matches"] += 1
                    if target["status"] == "address-present" and sorted(target["paths"]) != sorted(row["paths"]):
                        raise ValueError(f"Target paths differ for identical XML: {key}")
                else:
                    totals["candidate_body_hash_differs"] += 1
        if pending:
            raise ValueError(f"Missing citations in query result: {identity}")

    if (seen_groups != groups.keys() or report["eligible_groups"] != len(groups)
            or report["groups_sampled"] != len(groups)
            or report["citations_before_api_date_floor"] != before_floor
            or report["citations_checked"] != sum(statuses.values())
            or report["failed_queries"] != totals["failed_groups"]
            or report["edition_in_catalog"] != totals["catalog_matches"]
            or report["address_statuses"] != dict(statuses)):
        raise ValueError("Census coverage or aggregate counts differ from observations")
    return {**totals, "eligible_groups": len(groups), "eligible_citations": sum(map(len, groups.values())),
            "checked_citations": sum(statuses.values()), "address_statuses": dict(statuses),
            "by_candidate_count": dict(by_candidate_count)}


def audit_catalog_dates(root, baseline, edition_count):
    groups, _ = group_references(baseline, edition_count)
    catalogs, catalog_hashes, source_dates = {}, {}, set()

    def catalog(law):
        if law not in catalogs:
            raw = (root / "api/history" / f"{law}.json").read_bytes()
            data = json.loads(raw)
            if data["law_info"]["law_id"] != law:
                raise ValueError(f"History catalog identity differs: {law}")
            rows = {}
            for entry in data["revisions"]:
                revision = entry["law_revision_id"]
                parsed = REVISION.fullmatch(revision)
                if not parsed or parsed[1] != law or revision in rows:
                    raise ValueError(f"Invalid or duplicate revision in history catalog: {revision}")
                rows[revision] = entry
            catalogs[law] = rows
            catalog_hashes[law] = sha256(raw).hexdigest()
        return catalogs[law]

    for (law, day), references in groups.items():
        candidates = date_candidates(catalog(law).values(), day)["latest_dated_candidates"]
        for ref in references:
            if sorted(target["revision"] for target in ref["targets"]) != candidates:
                raise ValueError(f"Candidate editions differ from historical catalog: {law} {day}")
            source = REVISION.fullmatch(ref["revision"])
            if not source:
                raise ValueError(f"Invalid source revision: {ref['revision']}")
            entry = catalog(source[1]).get(ref["revision"], {})
            if (entry.get("amendment_enforcement_date") != day.isoformat()
                    or entry.get("current_revision_status") not in {"CurrentEnforced", "PreviousEnforced"}):
                raise ValueError(f"Query date differs from source edition history: {ref['revision']} {day}")
            source_dates.add(ref["revision"])
    return {"catalogs": len(catalogs), "candidate_groups": len(groups), "source_revision_dates": len(source_dates),
            "catalog_sha256": sha256(json_bytes(catalog_hashes)).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Audit all-groups coverage and joins against this baseline")
    parser.add_argument("--verify-history-catalogs", action="store_true",
                        help="Check the baseline's dates and candidates against saved official history metadata")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.verify_history_catalogs and not args.baseline:
        parser.error("--verify-history-catalogs requires --baseline")
    raw = args.report.read_bytes()
    report = json.loads(raw)
    result = audit(args.data, report)
    if args.baseline:
        baseline = args.baseline.read_bytes()
        baseline_sha = sha256(baseline).hexdigest()
        if report["report_sha256"] != baseline_sha:
            raise ValueError("Baseline hash differs from the report input hash")
        result["baseline_sha256"] = baseline_sha
        source_report = json.loads(baseline)
        result["census"] = audit_census(report, source_report)
        if args.verify_history_catalogs:
            result["history_catalog_audit"] = audit_catalog_dates(args.data, source_report,
                                                                   report.get("edition_count", "multiple"))
    result["report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["counts"], len(result["mismatches"]), "mismatches")
    return bool(result["mismatches"] or (args.baseline and result["counts"]["api_failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
