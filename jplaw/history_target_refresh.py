"""Recheck previously unavailable citation targets against archived revision bodies."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from functools import partial
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path

from .audit import independent
from .cite import LAW_ONLY, Edition, Titles, citations as extract_citations
from .crossref_asof_audit import address_paths
from .history_crossrefs import compare_reports
from .history_text import manifest_checksums, read_history_body
from .index import parse
from .source import api_law, json_bytes, write_atomic


def subset(report, before):
    references = [ref for ref in report["references"]
                  if ref["targets"] and (before is None or date.fromisoformat(ref["asof"]) < before)]
    return {"references": references,
            "edition_results": dict(Counter(t["status"] for ref in references for t in ref["targets"]))}


def updated_scan(baseline, rechecked):
    replacements = {(row["revision"], row["path"], *row["span"]): row for row in rechecked["references"]}
    references = [replacements.get((row["revision"], row["path"], *row["span"]), row)
                  for row in baseline["references"]]
    return {**baseline, "references": references,
            "edition_results": dict(Counter(target["status"] for row in references for target in row["targets"]))}


def project_target(root, entry, *, collect_witnesses):
    revision, addresses, checksum = entry
    body = read_history_body(root, revision)
    if body is None:
        if checksum is not None:
            raise ValueError(f"Missing body listed in acquisition manifest: {revision}")
        return revision, {}, {}
    path, raw = body
    if checksum is not None and sha256(raw).hexdigest() != checksum:
        raise ValueError(f"Acquisition hash mismatch: {revision}")
    header, nodes, _ = parse(raw, revision, "api", str(path), {})
    _, audit_nodes, _ = independent(raw, collect_sentences=False)
    edition = Edition(row[1:] for row in nodes)
    checked, witnesses = {}, {}
    for address in addresses:
        matches = edition.targets.get((edition.main, *address), ())
        paths = sorted(path for path, deleted, hidden in matches if not deleted and not hidden)
        if paths != address_paths(audit_nodes, address):
            raise ValueError(f"Independent target reconstruction differs: {revision} {address}")
        status = ("main-provision-unavailable" if not edition.main_available
                  else "address-ambiguous" if len(paths) > 1
                  else "address-present" if paths
                  else "address-deleted-or-hidden" if matches else "address-absent")
        if collect_witnesses and status == "address-present":
            node_path, = paths
            chain = {}
            for _ in filter(None, address):
                chain[node_path] = audit_nodes[node_path]
                node_path = node_path.rsplit("/", 1)[0]
            witnesses[revision, address] = chain
        checked[address] = {"status": status, "paths": paths, "source_sha256": header[10],
                            "verification": "production and independent XML address paths agree"}
    return revision, checked, witnesses


def target_projections(root, pending, checksums, *, collect_witnesses, workers):
    entries = [(revision, sorted({tuple(ref["address"]) for ref, _ in citations}),
                checksums[revision] if checksums is not None else None)
               for revision, citations in pending.items() if checksums is None or revision in checksums]
    project = partial(project_target, root, collect_witnesses=collect_witnesses)
    if workers == 1:
        yield from map(project, entries)
        return
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        yield from pool.map(project, entries)


def refresh(root, prior, checksums=None, *, witness_nodes=None, target_workers=1):
    references = [{**ref, "targets": list(ref["targets"])} for ref in prior["references"]]
    pending = defaultdict(list)
    for ref in references:
        for position, target in enumerate(ref["targets"]):
            if target["status"] == "body-unavailable":
                pending[target["revision"]].append((ref, position))

    for revision, checked, witnesses in target_projections(
            root, pending, checksums, collect_witnesses=witness_nodes is not None, workers=target_workers):
        if witness_nodes is not None:
            witness_nodes.update(witnesses)
        if not checked:
            continue
        for ref, position in pending[revision]:
            ref["targets"][position] = {**ref["targets"][position], **checked[tuple(ref["address"])]}

    return {"references": references,
            "edition_results": dict(Counter(t["status"] for ref in references for t in ref["targets"]))}


def verified_source_texts(root, references, *, explicit_addresses=False):
    by_revision = defaultdict(list)
    for ref in references:
        by_revision[ref["revision"]].append(ref)
    titles = Titles(())
    for revision, citations in by_revision.items():
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError(f"Citation source not archived: {revision}")
        _, raw = body
        if explicit_addresses:
            api_law(raw, revision)
        checksum = sha256(raw).hexdigest()
        _, _, sentences = independent(raw)
        for ref in citations:
            start, end = ref["span"]
            text = sentences.get(ref["path"], "")
            if (checksum != ref["source_sha256"] or not 0 <= start < end <= len(text)
                    or text[start:end] != ref["quote"]):
                raise ValueError(f"Citation source span differs: {revision} {ref['path']} {ref['span']}")
            if explicit_addresses and not any(
                (match.start, match.end) == (start, end)
                and [match.article, match.paragraph, match.item] == ref["address"]
                and LAW_ONLY.fullmatch(match.law) and not (match.relative or match.supplement or match.inherited)
                for match in extract_citations(text, titles)
            ):
                raise ValueError(f"Citation address differs from extraction: {revision} {ref['path']} {ref['span']}")
            yield ref, text


def verify_source_spans(root, references, *, explicit_addresses=False):
    revisions = set()
    spans = 0
    for ref, _ in verified_source_texts(root, references, explicit_addresses=explicit_addresses):
        revisions.add(ref["revision"])
        spans += 1
    return {"revisions": len(revisions), "spans": spans}


def changed_references(prior, result):
    return [new for old, new in zip(prior["references"], result["references"], strict=True)
            if old["targets"] != new["targets"]]


def nonpresent_references(prior, result):
    cases = []
    for old, new in zip(prior["references"], result["references"], strict=True):
        nonpresent = [target for previous, target in zip(old["targets"], new["targets"], strict=True)
                      if previous["status"] == "body-unavailable"
                      and target["status"] not in {"body-unavailable", "address-present"}]
        if nonpresent:
            cases.append({**new, "new_nonpresent_targets": nonpresent})
    return cases


def write_report(path, value, verify):
    encoded = json_bytes(value)
    if verify:
        if path.read_bytes() != encoded:
            raise ValueError(f"Historical target refresh differs from replay: {path}")
    else:
        write_atomic(path, encoded)


def write_bundle(path, data, baseline, prior, result, *, verify, verify_spans):
    summary = {key: value for key, value in result.items() if key != "references"}
    changes = changed_references(prior, result)
    nonpresent = nonpresent_references(prior, result)
    counts = {}
    if verify_spans:
        summary["source_span_audit"] = verify_source_spans(data, changes, explicit_addresses=True)
        counts["source_span_audit"] = {"revisions": len({row["revision"] for row in nonpresent}),
                                       "spans": len(nonpresent)}
    write_report(path / "changes.json", {**summary, "references": changes, "partial_references": True}, verify)
    write_report(path / "nonpresent.json", {**summary, **counts, "references": nonpresent,
                                           "reference_selection": "newly-checked-nonpresent-targets"}, verify)
    write_report(path / "scan.json", updated_scan(baseline, result), verify)
    write_report(path / "summary.json", summary, verify)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--before", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--queue-only", action="store_true",
                      help="Write the selected baseline for history_text --citation-report")
    mode.add_argument("--changes-only", action="store_true",
                      help="Include only references with newly checked targets, plus full comparison counts")
    mode.add_argument("--summary-only", action="store_true",
                      help="Report comparison counts and source coordinates for targets still missing a body")
    mode.add_argument("--counts-only", action="store_true",
                      help="Keep counts and hashes without repeating the source reference rows")
    mode.add_argument("--nonpresent-only", action="store_true",
                      help="Retain newly checked citations whose candidate edition did not supply an active address")
    mode.add_argument("--updated-scan", action="store_true",
                      help="Preserve the full source scan with refreshed targets for a later acquisition batch")
    mode.add_argument("--bundle", action="store_true",
                      help="Write all refresh reports to the output directory in one pass")
    parser.add_argument("--manifest", type=Path, action="append",
                        help="Only read new targets listed in these acquisition manifests and verify their hashes")
    parser.add_argument("--verify-source-spans", action="store_true",
                        help="Independently verify the original citation spans for newly checked targets")
    parser.add_argument("--target-workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--verify", action="store_true", help="Require the retained report to match")
    args = parser.parse_args()
    raw = args.report.read_bytes()
    baseline = json.loads(raw)
    prior = subset(baseline, args.before)
    if args.queue_only:
        if args.manifest or args.verify_source_spans or args.verify:
            parser.error("--manifest, --verify-source-spans and --verify apply only when rechecking targets")
        write_atomic(args.output, json_bytes(prior))
        return
    checksums = manifest_checksums(args.manifest) if args.manifest else None
    result = refresh(args.data, prior, checksums, target_workers=args.target_workers)
    comparison = compare_reports(prior, result)
    result["comparison"] = comparison
    result["source_report_sha256"] = sha256(raw).hexdigest()
    result["date_before"] = args.before.isoformat() if args.before else None
    if args.manifest:
        result["manifests"] = {str(path): sha256(path.read_bytes()).hexdigest() for path in args.manifest}
    if args.bundle:
        write_bundle(args.output, args.data, baseline, prior, result,
                     verify=args.verify, verify_spans=args.verify_source_spans)
        print(comparison)
        return
    if args.nonpresent_only:
        changes = nonpresent_references(prior, result)
    elif args.changes_only or args.verify_source_spans:
        changes = changed_references(prior, result)
    if args.verify_source_spans:
        result["source_span_audit"] = verify_source_spans(args.data, changes, explicit_addresses=args.nonpresent_only)
    if args.changes_only:
        result["references"] = changes
        result["partial_references"] = True
    if args.summary_only:
        unavailable = []
        for ref in result.pop("references"):
            missing = [target["revision"] for target in ref["targets"]
                       if target["status"] == "body-unavailable"]
            if missing:
                unavailable.append({**{key: ref[key] for key in (
                    "revision", "source_sha256", "path", "span", "quote", "asof", "address", "law_candidates"
                )}, "body_unavailable": missing})
        result["body_unavailable"] = unavailable
    if args.counts_only:
        result.pop("references")
    if args.nonpresent_only:
        result["references"] = changes
        result["reference_selection"] = "newly-checked-nonpresent-targets"
    if args.updated_scan:
        result = updated_scan(baseline, result)
    write_report(args.output, result, args.verify)
    print(comparison)


if __name__ == "__main__":
    main()
