"""Resolve article-and-item citations whose source omits the paragraph."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .asof_probe import has_asof_archive, inspect_response, read_asof_body
from .audit import independent
from .cite import NUM, Edition, number, xml_order
from .crossref_asof import ASOF_MINIMUM
from .crossref_asof_audit import address_paths
from .history_lookup import date_candidates
from .history_target_refresh import verify_source_spans
from .history_text import manifest_checksums, read_history_body
from .index import parse, visible
from .source import API, LAW_ID, REVISION, api_law, json_bytes, write_atomic


TABLE_NODES = {"TableStruct", "Table", "TableHeaderRow", "TableRow", "TableColumn", "Sentence"}
TABLE_LEAD = "次の各号に掲げる"
ORDINAL = re.compile(rf"(?P<number>{NUM}|[イロハニホヘトチリヌルヲ])[ \t\u3000]+(?P<body>\S.*)", re.DOTALL)
SUBITEMS = "イロハニホヘトチリヌルヲ"


def numbered_table_rows(labels):
    numbered = []
    subitem = None
    for path, text in labels:
        match = ORDINAL.fullmatch(text.strip())
        if match is None:
            return []
        token, body = match["number"], match["body"]
        if token in SUBITEMS:
            if subitem is None or subitem >= len(SUBITEMS) or token != SUBITEMS[subitem]:
                return []
            subitem += 1
            continue
        if number(token) != str(len(numbered) + 1):
            return []
        numbered.append({"number": len(numbered) + 1, "path": path.rsplit("/", 2)[0],
                         "label_path": path, "text": text})
        subitem = 0 if body.endswith("次に掲げるもの") else None
    return numbered


def direct_children(nodes, parent, kind):
    return sorted(path for path, node in nodes.items()
                  if node[0] == kind and path.rsplit("/", 1)[0] == parent)


def table_labels(law, paragraph):
    element = law.find("." + paragraph.removeprefix("/Law[1]"))
    if element is None:
        raise ValueError(f"Paragraph is absent from the production XML tree: {paragraph}")
    lead = element.find("ParagraphSentence/Sentence")
    tables = element.findall("TableStruct/Table")
    if (lead is None or TABLE_LEAD not in visible(lead) or len(tables) != 1
            or len(element.findall("TableStruct")) != 1 or element.findall("Item")):
        return []
    table, = tables
    rows = table.findall("TableRow")
    if len(rows) != len(table):
        return []
    table_path = f"{paragraph}/TableStruct[1]/Table[1]"
    labels = []
    for i, row in enumerate(rows, 1):
        cell = row.find("TableColumn")
        sentence = cell.find("Sentence") if cell is not None else None
        if (sentence is None or cell[0] is not sentence
                or any(key.lower() in {"rowspan", "colspan"} for key in cell.attrib)):
            return []
        label_path = f"{table_path}/TableRow[{i}]/TableColumn[1]/Sentence[1]"
        labels.append((label_path, visible(sentence)))
    return labels


def inspect_address(edition, law, audit_nodes, sentences, article, item):
    def active_paths(para, item_number):
        return sorted(path for path, deleted, hidden in edition.targets.get((edition.main, article, para, item_number), ())
                      if not (deleted or hidden))

    article_paths = active_paths("", "")
    if article_paths != address_paths(audit_nodes, (article, "", "")):
        raise ValueError(f"Article paths differ between parsers: {article}")
    context = {"article_paths": article_paths, "paragraphs": []}
    if len(article_paths) != 1:
        return {**context, "status": "article-ambiguous" if article_paths else "article-not-active"}
    path, = article_paths
    article_node = audit_nodes[path]
    context["xml_article"] = {"number": article_node[1], "flags": list(article_node[2:])}
    paragraphs = [{"path": p, "number": edition.paths[p][1], "flags": list(edition.paths[p][4:])}
                  for p in direct_children(edition.paths, path, "Paragraph")]
    audited = [{"path": p, "number": audit_nodes[p][1], "flags": list(audit_nodes[p][2:])}
               for p in direct_children(audit_nodes, path, "Paragraph")]
    if audited != paragraphs:
        raise ValueError(f"Paragraph paths or flags differ between parsers: {article}")
    context["paragraphs"] = paragraphs
    if len(paragraphs) != 1 or paragraphs[0]["number"] != "1" or any(paragraphs[0]["flags"]):
        return {**context, "status": "paragraph-context-unresolved"}

    item_paths = active_paths("1", item)
    if item_paths != address_paths(audit_nodes, (article, "1", item)):
        raise ValueError(f"Item paths differ between parsers: {article}/{item}")
    if len(item_paths) > 1:
        return {**context, "item_paths": item_paths, "status": "item-ambiguous"}
    if item_paths:
        item_path, = item_paths
        xml_nodes = [audit_nodes[p] for p in (path, paragraphs[0]["path"], item_path)]
        return {**context, "item_paths": item_paths, "xml_address": [node[1] for node in xml_nodes],
                "xml_flags": [any(node[flag] for node in xml_nodes) for flag in (2, 3, 4)],
                "status": "xml-item-present"}

    para = paragraphs[0]["path"]
    labels = table_labels(law, para)
    lead = f"{para}/ParagraphSentence[1]/Sentence[1]"
    if labels and (lead not in audit_nodes or any(audit_nodes[lead][2:]) or TABLE_LEAD not in sentences[lead]):
        return {**context, "status": "item-not-structured"}
    if labels:
        rows = direct_children(audit_nodes, f"{para}/TableStruct[1]/Table[1]", "TableRow")
        if sorted(path for path, _ in labels) != [f"{row}/TableColumn[1]/Sentence[1]" for row in rows]:
            raise ValueError(f"Table rows differ between parsers: {para}")
    for label_path, text in labels:
        if sentences.get(label_path) != text:
            raise ValueError(f"Table label differs between parsers: {label_path}")
        if label_path not in audit_nodes or any(audit_nodes[label_path][2:]):
            return {**context, "status": "item-not-structured"}
    rows = numbered_table_rows(labels)
    matching = [row for row in rows if str(row["number"]) == item]
    if not matching:
        return {**context, "status": "item-not-structured"}
    row, = matching
    return {**context, "status": "numbered-table-row", "lead_path": lead,
            "lead_text": sentences[lead], "rows": rows, "row": row}


def prefetch_dates(root, groups, workers):
    requested = [(law, day) for law, day in sorted(groups) if day >= ASOF_MINIMUM
                 and not has_asof_archive(root / "api/asof-text" / law / f"{day}.xml")]

    def retrieve(group):
        try:
            read_asof_body(root, *group)
        except (OSError, ValueError, ET.ParseError) as exc:
            return exc
        return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        errors = {group: error for group, error in zip(requested, pool.map(retrieve, requested), strict=True)
                  if error is not None}
    for group, error in errors.items():
        # A serial re-request recovered official XML in the corpus run.
        if isinstance(error, (ValueError, ET.ParseError)):
            errors[group] = retrieve(group)
    return {group: str(error) for group, error in errors.items() if error is not None}


def evaluate(root, baseline, pre_api_hashes, *, offline=False, workers=1):
    refs = [row for row in baseline["references"] if row["status"] == "paragraph-context-unresolved"]
    checked_sources = verify_source_spans(root, refs, explicit_addresses=True)
    catalogs, hashes, groups = {}, {}, defaultdict(list)
    records, targets, source_keys = [], [], set()
    for ref in refs:
        if (len(ref["law_candidates"]) != 1 or not LAW_ID.fullmatch(ref["law_candidates"][0])
                or ref["address"][1] or not all(xml_order(n) for n in ref["address"][::2])):
            raise ValueError(f"Unexpected unqualified item reference: {ref}")
        key = ref["revision"], ref["path"], tuple(ref["span"])
        if key in source_keys:
            raise ValueError(f"Duplicate source reference: {key}")
        source_keys.add(key)
        if not ref["asof"]:
            records.append({"source": ref, "status": "source-date-unverified"})
            continue
        groups[ref["law_candidates"][0], date.fromisoformat(ref["asof"])].append(ref)

    def catalog(law):
        if law not in catalogs:
            raw = (root / "api/history" / f"{law}.json").read_bytes()
            meta = json.loads(raw)
            entries = meta["revisions"]
            keys = [entry["law_revision_id"] for entry in entries]
            if (meta["law_info"]["law_id"] != law or len(keys) != len(set(keys))
                    or any(not REVISION.fullmatch(key) or key.split("_", 1)[0] != law for key in keys)):
                raise ValueError(f"Invalid history catalog: {law}")
            catalogs[law] = dict(zip(keys, entries, strict=True))
            hashes[law] = sha256(raw).hexdigest()
        return catalogs[law]

    for (_, day), references in groups.items():
        for ref in references:
            source_law = ref["revision"].split("_", 1)[0]
            metadata = catalog(source_law).get(ref["revision"], {})
            if (metadata.get("amendment_enforcement_date") != day.isoformat()
                    or metadata.get("current_revision_status") not in {"CurrentEnforced", "PreviousEnforced"}):
                raise ValueError(f"Source date differs from history catalog: {ref['revision']}")
    prefetch = workers > 1 and not offline
    failures = prefetch_dates(root, groups, workers) if prefetch else {}
    previous_body = None
    for (law, day), references in sorted(groups.items()):
        candidates = date_candidates(catalog(law).values(), day)["latest_dated_candidates"]
        group = {"law": law, "date": day.isoformat(), "candidates": candidates, "citations": len(references)}
        targets.append(group)
        if day < ASOF_MINIMUM and len(candidates) != 1:
            status = "history-ambiguous" if candidates else "before-known-history"
            records.extend({"source": ref, "status": status} for ref in references)
            group["status"] = status
            continue
        try:
            if day >= ASOF_MINIMUM:
                if (law, day) in failures:
                    raise ValueError(failures[law, day])
                raw, revision, url = read_asof_body(root, law, day, offline=offline or prefetch)
                selection = "as-of-api"
            else:
                revision, = candidates
                body = read_history_body(root, revision)
                if body is None or sha256(body[1]).hexdigest() != pre_api_hashes.get(revision):
                    raise ValueError(f"No matching pinned archive for {revision}")
                _, raw = body
                url = f"{API}/law_data/{revision}?response_format=xml"
                selection = "exact-revision-from-history"
        except (OSError, ValueError, ET.ParseError) as exc:
            group.update(status="target-retrieval-failed", error=str(exc))
            records.extend({"source": ref, "status": "target-retrieval-failed"} for ref in references)
            continue
        checksum = sha256(raw).hexdigest()
        group.update(status="body-available", selection=selection, revision=revision, sha256=checksum, url=url)
        if revision not in candidates:
            records.extend({"source": ref, "status": "version-outside-history-candidates"} for ref in references)
            continue
        body = (law, revision, checksum)
        if body != previous_body:
            if inspect_response(raw, law) != revision:
                raise ValueError(f"Target revision differs from archived response: {revision}")
            _, nodes, _ = parse(raw, revision, "api", url, {})
            _, expat_nodes, sentences = independent(raw, extra_kinds=TABLE_NODES)
            edition = Edition(row[1:] for row in nodes)
            tree = api_law(raw, revision)
            items = {}
            previous_body = body
        for ref in references:
            article, _, item = ref["address"]
            if (article, item) not in items:
                items[article, item] = inspect_address(edition, tree, expat_nodes, sentences, article, item)
            records.append({"source": ref, "target_revision": revision, **items[article, item]})
    return {"source_audit": checked_sources, "statuses": dict(Counter(r["status"] for r in records)),
            "history_catalog_sha256": hashes, "target_groups": targets, "references": records,
            "legal_applicability": "unverified"}


def evaluate_files(root, baseline, manifests, *, offline=False, workers=1):
    raw = baseline.read_bytes()
    result = evaluate(root, json.loads(raw), manifest_checksums(manifests), offline=offline, workers=workers)
    result["baseline_sha256"] = sha256(raw).hexdigest()
    result["pre_api_manifest_sha256"] = sorted(sha256(path.read_bytes()).hexdigest() for path in manifests)
    return result


def summarize(result, report_sha256):
    groups = result["target_groups"]
    available = [group for group in groups if group["status"] == "body-available"]
    return {"report_sha256": report_sha256, "baseline_sha256": result["baseline_sha256"],
            "pre_api_manifest_sha256": result["pre_api_manifest_sha256"], "source_audit": result["source_audit"],
            "statuses": result["statuses"], "law_date_groups": len(groups),
            "date_selected_bodies": sum(group["selection"] == "as-of-api" for group in available),
            "distinct_target_editions": len({group["revision"] for group in available}),
            "history_catalog_sha256": result["history_catalog_sha256"],
            "target_groups": groups, "unresolved": [row for row in result["references"]
                        if row["status"] not in {"xml-item-present", "numbered-table-row"}],
            "legal_applicability": result["legal_applicability"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--pre-api-manifest", type=Path, action="append", required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 4), default=1,
                        help="Prefetch uncached official date responses using up to three workers")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, help="Keep edition fingerprints and unresolved locations without all citation rows")
    parser.add_argument("--verify", action="store_true", help="Compare the replay with the retained full report")
    args = parser.parse_args()
    if args.summary and args.summary.resolve() == args.output.resolve():
        parser.error("The full report and summary must have different paths")
    result = evaluate_files(args.data, args.baseline, args.pre_api_manifest, offline=args.offline, workers=args.workers)
    encoded = json_bytes(result)
    artifacts = [(args.output, encoded)]
    if args.summary:
        artifacts.append((args.summary, json_bytes(summarize(result, sha256(encoded).hexdigest()))))
    for path, raw in artifacts:
        if args.verify:
            if path.read_bytes() != raw:
                raise ValueError(f"Unqualified item source and target evidence differs from replay: {path}")
        else:
            write_atomic(path, raw)
    print(result["source_audit"], result["statuses"])
    return bool(result["statuses"].get("target-retrieval-failed"))


if __name__ == "__main__":
    raise SystemExit(main())
