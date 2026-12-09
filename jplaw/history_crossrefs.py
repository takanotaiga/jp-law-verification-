"""Check explicitly numbered cross-law references against dated edition candidates."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3

from .cite import EDITION_CUE, LAW_ONLY, Edition, Titles, citations, normalized_law_number
from .history_lookup import cessation_at, date_candidates
from .history_refs import CONTEXT_CUE
from .history_text import archived_revision_ids, manifest_checksums, read_history_body
from .index import parse
from .source import json_bytes, write_atomic


PRE_CESSATION = re.compile(r"(?:廃止|失効)前の(?P<title>[^。！？、（）()]{1,120})[（(]\Z")


def explicit_pre_cessation(text, start):
    """Bind a preceding repeal or expiration qualifier to the displayed law title."""
    match = PRE_CESSATION.search(text, max(0, start - 126), start)
    if match:
        return {"law_title": match["title"], "span": list(match.span()), "quote": match[0]}
    return None


def evaluate(db, root, manifests):
    numbers = defaultdict(set)
    for law, number in db.execute("SELECT DISTINCT law,number FROM revision WHERE number<>''"):
        numbers[normalized_law_number(number)].add(law)
    expected = manifest_checksums(manifests)
    indexed = dict(db.execute("SELECT id,sha256 FROM revision"))
    available = indexed.keys() | archived_revision_ids(root / "api/historical-text")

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

    @lru_cache(maxsize=12)
    def edition(revision):
        if revision in indexed:
            nodes = db.execute("SELECT path,parent,scope,kind,num,title,deleted,hidden,quoted,article,paragraph "
                               "FROM node WHERE revision=?", (revision,))
            return Edition(nodes), indexed[revision]
        body = read_history_body(root, revision)
        if body is None:
            return None, None
        path, raw = body
        header, nodes, _ = parse(raw, revision, "api", str(path), {})
        return Edition(row[1:] for row in nodes), header[10]

    def target(revision, address):
        # Unavailable bodies must not evict the large cached XML projections.
        projected, checksum = edition(revision) if revision in available else (None, None)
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

    rows = []
    titles = Titles(())
    for revision, checksum in sorted(expected.items()):
        source_law = revision.split("_", 1)[0]
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError(f"Missing archived body: {revision}")
        path, raw = body
        header, _, sentences = parse(raw, revision, "api", str(path), {})
        if header[10] != checksum:
            raise ValueError(f"Acquisition hash mismatch: {revision}")
        metadata = history(source_law).get(revision, {})
        day = metadata.get("amendment_enforcement_date")
        dated = day and metadata.get("current_revision_status") in {"CurrentEnforced", "PreviousEnforced"}
        for _, source_path, _, scope, _, _, _, active, quoted, text in sentences:
            # The accepted law number must be a substring of the source. With no
            # title aliases, the grammar can only obtain it from the explicit law group.
            if (not active or quoted or scope != "/Law[1]/LawBody[1]/MainProvision[1]"
                    or not LAW_ONLY.search(text)):
                continue
            for citation in citations(text, titles):
                if not LAW_ONLY.fullmatch(citation.law) or not citation.article or citation.relative or citation.supplement:
                    continue
                law_ids = sorted(numbers[normalized_law_number(citation.law)])
                if law_ids == [source_law]:
                    continue
                address = [citation.article, citation.paragraph, citation.item]
                events = []
                qualifier = explicit_pre_cessation(text, citation.start)
                if len(law_ids) != 1:
                    choices, state = [], "law-ambiguous" if law_ids else "law-unavailable"
                elif qualifier and any(qualifier["law_title"] == entry.get("law_title")
                                       for entry in history(law_ids[0]).values()):
                    choices, state = [], "pre-cessation-context-unresolved"
                elif citation.inherited or EDITION_CUE.search(text) or CONTEXT_CUE.search(text):
                    choices, state = [], "context-unresolved"
                elif citation.item and not citation.paragraph:
                    choices, state = [], "paragraph-context-unresolved"
                elif not dated:
                    choices, state = [], "source-date-unverified"
                else:
                    candidates, events = dated_context(law_ids[0], date.fromisoformat(day))
                    choices = [target(r, address) for r in candidates]
                    state = "edition-candidates" if choices else "edition-unavailable"
                row = {"revision": revision, "source_sha256": checksum, "path": source_path,
                       "asof": day, "quote": citation.quote, "span": list((citation.start, citation.end)),
                       "law_candidates": law_ids, "address": address, "targets": choices,
                       "status": state, "legal_applicability": "unverified"}
                if events:
                    row.update(status="cessation-context-unresolved", cessation_events=events)
                if state == "pre-cessation-context-unresolved":
                    row["temporal_qualifier"] = qualifier
                rows.append(row)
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
    parser.add_argument("--baseline", type=Path, help="Compare with an earlier report of the same citation set")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = evaluate(db, args.data, args.manifest)
    if args.baseline:
        report["comparison"] = compare_reports(json.loads(args.baseline.read_bytes()), report)
    write_atomic(args.output, json_bytes(report))
    print(report["revisions"], report["statuses"], report["edition_results"])


if __name__ == "__main__":
    main()
