"""Check explicitly numbered cross-law references against dated edition candidates."""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import date
from functools import lru_cache
from hashlib import sha256
from inspect import getsource
import json
from multiprocessing import get_context
from pathlib import Path
import re
import sqlite3

from .cite import (CURRENT_GRAMMAR, EDITION_CUE, LAW_ONLY, LEGACY_GRAMMAR, Citation, Edition, Titles,
                   citations, normalized_law_number)
from .history_lookup import cessation_at, date_candidates
from .history_refs import CONTEXT_CUE
from .history_text import archived_revision_ids, manifest_checksums, read_history_body
from .index import parse
from .source import digest, json_bytes, write_atomic


PRE_CESSATION = re.compile(r"(?:廃止|失効)前の(?P<title>[^。！？、（）()]{1,120})[（(]\Z")
MAIN_SCOPE = "/Law[1]/LawBody[1]/MainProvision[1]"


def explicit_pre_cessation(text, start):
    """Bind a preceding repeal or expiration qualifier to the displayed law title."""
    match = PRE_CESSATION.search(text, max(0, start - 126), start)
    if match:
        return {"law_title": match["title"], "span": list(match.span()), "quote": match[0]}
    return None


def source_witnesses(root, revision, checksum, cache, extractor, grammar=CURRENT_GRAMMAR):
    body = read_history_body(root, revision)
    if body is None:
        raise ValueError(f"Missing archived body: {revision}")
    path, raw = body
    if sha256(raw).hexdigest() != checksum:
        raise ValueError(f"Acquisition hash mismatch: {revision}")
    receipt = cache / f"{revision}.json" if cache else None
    if receipt and receipt.is_file():
        try:
            saved = json.loads(receipt.read_bytes())
            if (saved["source_sha256"] == checksum and saved["extractor"] == extractor
                    and sha256(json_bytes(saved["witnesses"])).hexdigest() == saved["witnesses_sha256"]):
                return [(locator, text, Citation(**cite)) for locator, text, cite in saved["witnesses"]], True
        except (OSError, ValueError, KeyError, TypeError):
            pass
    _, _, sentences = parse(raw, revision, "api", str(path), {})
    witnesses, titles = [], Titles(())
    for _, locator, _, scope, _, _, _, active, quoted, text in sentences:
        # A number accepted by the empty title registry must occur in the source.
        if active and not quoted and scope == MAIN_SCOPE and LAW_ONLY.search(text):
            witnesses.extend((locator, text, cite) for cite in citations(text, titles, grammar=grammar)
                             if LAW_ONLY.fullmatch(cite.law) and cite.article and not cite.relative and not cite.supplement)
    if receipt:
        encoded = [(locator, text, asdict(cite)) for locator, text, cite in witnesses]
        write_atomic(receipt, json_bytes({"source_sha256": checksum, "extractor": extractor, "witnesses": encoded,
                                         "witnesses_sha256": sha256(json_bytes(encoded)).hexdigest()}))
    return witnesses, False


def iter_source_witnesses(root, expected, cache, extractor, workers, grammar=CURRENT_GRAMMAR):
    revisions = iter(sorted(expected.items()))
    if workers == 1:
        for revision, checksum in revisions:
            yield revision, checksum, *source_witnesses(root, revision, checksum, cache, extractor, grammar)
        return

    # Keep only a bounded set of projections in memory and emit catalogue order.
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        pending = deque()
        for revision, checksum in revisions:
            pending.append((revision, checksum, pool.submit(source_witnesses, root, revision, checksum, cache, extractor, grammar)))
            if len(pending) >= workers * 2:
                earliest, expected_hash, future = pending.popleft()
                yield earliest, expected_hash, *future.result()
        for revision, checksum, future in pending:
            yield revision, checksum, *future.result()


def target_edition(db, indexed, revision, archive):
    if revision in indexed:
        nodes = db.execute("SELECT path,parent,scope,kind,num,title,deleted,hidden,quoted,article,paragraph "
                           "FROM node WHERE revision=?", (revision,))
        return Edition(nodes), indexed[revision]
    if archive is None:
        return None, None
    path, raw = archive
    header, nodes, _ = parse(raw, revision, "api", str(path), {})
    return Edition(row[1:] for row in nodes), header[10]


def target_result(revision, address, projected, checksum):
    state, paths = "body-unavailable", []
    if projected is not None:
        if not projected.main_available:
            state = "main-provision-unavailable"
        else:
            matching = projected.targets.get((projected.main, *address), ())
            paths = [p for p, deleted, hidden in matching if not deleted and not hidden]
            state = ("address-ambiguous" if len(paths) > 1 else "address-present" if paths
                     else "address-deleted-or-hidden" if matching else "address-absent")
    return {"revision": revision, "source_sha256": checksum, "paths": paths, "status": state}


def target_observations(db, root, indexed, revision, addresses, cache, projector):
    archive = None if revision in indexed else read_history_body(root, revision)
    if cache is None or (revision not in indexed and archive is None):
        edition, checksum = target_edition(db, indexed, revision, archive)
        return {address: target_result(revision, address, edition, checksum) for address in addresses}, checksum, False

    checksum = indexed[revision] if revision in indexed else sha256(archive[1]).hexdigest()
    context = {"projection": projector, "source_sha256": checksum, "addresses": sorted(map(list, addresses))}
    receipt = cache / f"{revision}.json"
    if receipt.is_file():
        try:
            saved = json.loads(receipt.read_bytes())
            results = saved["observations"]
            if (saved["context"] == context and len(results) == len(addresses)
                    and sha256(json_bytes(results)).hexdigest() == saved["observations_sha256"]):
                return dict(zip(sorted(addresses), results, strict=True)), checksum, True
        except (OSError, ValueError, KeyError, TypeError):
            pass

    edition, projected_hash = target_edition(db, indexed, revision, archive)
    if projected_hash != checksum:
        raise ValueError(f"Target projection hash differs: {revision}")
    results = [target_result(revision, address, edition, checksum) for address in sorted(addresses)]
    write_atomic(receipt, json_bytes({"context": context, "observations": results,
                                     "observations_sha256": sha256(json_bytes(results)).hexdigest()}))
    return dict(zip(sorted(addresses), results, strict=True)), checksum, False


def evaluate(db, root, manifests, *, source_cache=None, source_workers=1, target_cache=None,
             target_checksums=None, grammar=CURRENT_GRAMMAR, metrics=None, progress=None):
    numbers = defaultdict(set)
    for law, number in db.execute("SELECT DISTINCT law,number FROM revision WHERE number<>''"):
        numbers[normalized_law_number(number)].add(law)
    expected = manifest_checksums(manifests)
    indexed = dict(db.execute("SELECT id,sha256 FROM revision"))
    archive_ids = (target_checksums.keys() if target_checksums is not None
                   else archived_revision_ids(root / "api/historical-text"))
    available = indexed.keys() | archive_ids

    @lru_cache(maxsize=256)
    def history(law):
        path = root / "api/history" / f"{law}.json"
        if not path.is_file():
            return {}
        data = json.loads(path.read_bytes())
        if data["law_info"]["law_id"] != law:
            raise ValueError(f"History identity mismatch: {law}")
        return {entry["law_revision_id"]: entry for entry in data["revisions"]}

    @lru_cache(maxsize=2048)
    def dated_context(law, day):
        catalog = tuple(history(law).values())
        candidates = date_candidates(catalog, day)["latest_dated_candidates"]
        return candidates, cessation_at(catalog, day, candidates)

    dependencies = [digest(Path(__file__).with_name(module)) for module in ("cite.py", "history_text.py", "index.py", "source.py")]
    extractor = sha256(json_bytes([MAIN_SCOPE, grammar, getsource(source_witnesses), *dependencies])).hexdigest() if source_cache else None
    projector = None
    if target_cache:
        index_context = [list(row) for row in db.execute("SELECT key,value FROM run_metadata ORDER BY key")]
        inputs = [getsource(target_edition), getsource(target_result), getsource(target_observations), index_context, *dependencies]
        projector = sha256(json_bytes(inputs)).hexdigest()
    rows, pending, reused = [], defaultdict(list), 0
    projections = iter_source_witnesses(root, expected, source_cache, extractor, source_workers, grammar)
    for position, (revision, checksum, witnesses, reused_source) in enumerate(projections, 1):
        source_law = revision.split("_", 1)[0]
        reused += int(reused_source)
        metadata = history(source_law).get(revision, {})
        day = metadata.get("amendment_enforcement_date")
        dated = day and metadata.get("current_revision_status") in {"CurrentEnforced", "PreviousEnforced"}
        for source_path, text, citation in witnesses:
            law_ids = sorted(numbers[normalized_law_number(citation.law)])
            if law_ids == [source_law]:
                continue
            address = [citation.article, citation.paragraph, citation.item]
            candidates, events = [], []
            qualifier = explicit_pre_cessation(text, citation.start)
            if len(law_ids) != 1:
                state = "law-ambiguous" if law_ids else "law-unavailable"
            elif qualifier and any(qualifier["law_title"] == entry.get("law_title")
                                   for entry in history(law_ids[0]).values()):
                state = "pre-cessation-context-unresolved"
            elif citation.inherited or EDITION_CUE.search(text) or CONTEXT_CUE.search(text):
                state = "context-unresolved"
            elif citation.item and not citation.paragraph:
                state = "paragraph-context-unresolved"
            elif not dated:
                state = "source-date-unverified"
            else:
                candidates, events = dated_context(law_ids[0], date.fromisoformat(day))
                state = "edition-candidates" if candidates else "edition-unavailable"
            row = {"revision": revision, "source_sha256": checksum, "path": source_path,
                   "asof": day, "quote": citation.quote, "span": list((citation.start, citation.end)),
                   "law_candidates": law_ids, "address": address, "targets": [None] * len(candidates),
                   "status": state, "legal_applicability": "unverified"}
            if events:
                row.update(status="cessation-context-unresolved", cessation_events=events)
            if state == "pre-cessation-context-unresolved":
                row["temporal_qualifier"] = qualifier
            rows.append(row)
            for column, candidate in enumerate(candidates):
                pending[candidate].append((len(rows) - 1, column))
        if progress and (position % 64 == 0 or position == len(expected)):
            progress(f"Source revisions: {position}/{len(expected)}, {reused} resumed, {len(rows)} references")
    projected_editions, resumed_targets = 0, 0
    for position, (candidate, requests) in enumerate(sorted(pending.items()), 1):
        addresses = {tuple(rows[row_index]["address"]) for row_index, _ in requests}
        if candidate in available:
            observations, checksum, resumed = target_observations(db, root, indexed, candidate, addresses, target_cache, projector)
            resumed_targets += int(resumed)
        else:
            observations = {address: target_result(candidate, address, None, None) for address in addresses}
            checksum = None
        if target_checksums is not None and candidate in target_checksums and checksum != target_checksums[candidate]:
            raise ValueError(f"Missing or changed target listed in pinned manifest: {candidate}")
        projected_editions += int(checksum is not None)
        for row_index, column in requests:
            row = rows[row_index]
            row["targets"][column] = observations[tuple(row["address"])]
        if progress and (position % 256 == 0 or position == len(pending)):
            progress(f"Candidate editions: {position}/{len(pending)}, {projected_editions} projected, {resumed_targets} resumed")
    if metrics is not None:
        metrics.update(source_revisions=len(expected), source_cache_hits=reused, candidate_editions=len(pending),
                       candidate_editions_projected=projected_editions, candidate_cache_hits=resumed_targets,
                       citation_edition_pairs=sum(len(requests) for requests in pending.values()))
    return {"revisions": len(expected), "statuses": dict(Counter(row["status"] for row in rows)),
            "edition_results": dict(Counter(target["status"] for row in rows for target in row["targets"])),
            "references": rows}


def compare_reports(before, after):
    def keyed(report):
        return {(row["revision"], row["path"], *row["span"]): row
                for row in report["references"]}

    earlier, later = keyed(before), keyed(after)
    if earlier.keys() != later.keys() or len(earlier) != len(before["references"]) or len(later) != len(after["references"]):
        raise ValueError("Citation sets are not identical")
    changes = Counter()
    newly_present = 0
    for key, old in earlier.items():
        new = later[key]
        if old["quote"] != new["quote"] or old["source_sha256"] != new["source_sha256"]:
            raise ValueError(f"Citation source changed: {key}")
        for field in ("address", "asof", "law_candidates", "status", "legal_applicability"):
            if old[field] != new[field]:
                raise ValueError(f"Citation context changed ({field}): {key}")
        for field in ("cessation_events", "temporal_qualifier"):
            if old.get(field) != new.get(field):
                raise ValueError(f"Citation context changed ({field}): {key}")
        old_states = {target["revision"]: target["status"] for target in old["targets"]}
        new_states = {target["revision"]: target["status"] for target in new["targets"]}
        if (old_states.keys() != new_states.keys() or len(old_states) != len(old["targets"])
                or len(new_states) != len(new["targets"])):
            raise ValueError(f"Edition candidates changed: {key}")
        for revision, prior in old_states.items():
            current = new_states[revision]
            if prior != current:
                changes[f"{prior} -> {current}"] += 1
        if ("address-present" not in old_states.values() and
                "address-present" in new_states.values()):
            newly_present += 1
    return {"citations": len(earlier), "before": before["edition_results"],
            "after": after["edition_results"], "changed_pairs": dict(changes),
            "citations_newly_present_in_at_least_one_candidate": newly_present}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-cache", type=Path, help="Resume completed source XML work from this directory")
    parser.add_argument("--source-workers", type=int, choices=range(1, 5), default=1,
                        help="Parse archived source XML with up to four processes")
    parser.add_argument("--target-cache", type=Path, help="Resume checked addresses from completed target editions")
    parser.add_argument("--target-manifest", type=Path, action="append",
                        help="Use only these archived candidate bodies, in addition to the baseline index")
    parser.add_argument("--baseline", type=Path, help="Compare with an earlier report of the same citation set")
    parser.add_argument("--grammar", choices=(CURRENT_GRAMMAR, LEGACY_GRAMMAR), default=CURRENT_GRAMMAR,
                        help="Use the original grammar only when replaying an earlier scan")
    args = parser.parse_args()
    if args.source_cache and args.target_cache and args.source_cache.resolve() == args.target_cache.resolve():
        parser.error("Use distinct paths for source and target checkpoints")
    pinned = manifest_checksums(args.target_manifest) if args.target_manifest is not None else None
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        report = evaluate(db, args.data, args.manifest, source_cache=args.source_cache, source_workers=args.source_workers,
                          target_cache=args.target_cache,
                          target_checksums=pinned, grammar=args.grammar,
                          progress=lambda message: print(message, flush=True))
    if args.baseline:
        report["comparison"] = compare_reports(json.loads(args.baseline.read_bytes()), report)
    write_atomic(args.output, json_bytes(report))
    print(report["revisions"], report["statuses"], report["edition_results"])


if __name__ == "__main__":
    main()
