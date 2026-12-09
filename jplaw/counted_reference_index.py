"""Replay the production counted-reference resolver across a pinned corpus."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from .analyze import Analyzer, json_text
from .audit import independent
from .cite import COUNTED_RELATIVE, PROVISION_KIND, citations, number
from .source import digest, json_bytes, write_atomic


CANDIDATE_SENTENCES = """
SELECT revision,path,owner,scope,article,paragraph,item,active,quoted,text FROM sentence
WHERE (instr(text,'前')>0 OR instr(text,'次')>0)
AND (instr(text,'項')>0 OR instr(text,'条')>0 OR instr(text,'号')>0)
ORDER BY revision,path
"""
SUFFIX = re.compile(r"/([A-Za-z]+)\[([1-9]\d*)\]")


def source_bytes(root, archive, db, revision):
    source, locator, expected = db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?",
                                          (revision,)).fetchone()
    if source == "bulk":
        raw = archive.read(locator)
    elif source == "api":
        raw = (root / "api" / "text" / f"{revision}.xml").read_bytes()
    else:
        raise ValueError(f"Unknown revision source: {source}")
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Source digest differs for {revision}")
    return raw, expected


def independent_targets(nodes, parents, ref):
    direction, quantity, unit = COUNTED_RELATIVE.fullmatch(ref["relative"]).groups()
    kind = PROVISION_KIND[unit]
    count = int(number(quantity))
    ancestor = ref["owner"]
    while ancestor and nodes.get(ancestor, (None,))[0] != kind:
        ancestor = ancestor.rsplit("/", 1)[0]
    parent = ancestor.rsplit("/", 1)[0]
    siblings = sorted(parents[parent, kind])
    position, = [i for i, (_, path, _) in enumerate(siblings) if path == ancestor]
    earlier = siblings[max(0, position - count):position]
    later = siblings[position + 1:position + count + 1]
    selected = earlier if direction == "前" else later
    if len(selected) != count or any(flags for _, _, flags in selected):
        raise ValueError(f"Independent preceding or following group is invalid: {ref['path']}")
    return [path for _, path, _ in selected]


def review_xml(raw, references):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    parents = defaultdict(list)
    if any(ref["status"] == "address-range-resolved" for ref in references):
        for path, (tag, _, deleted, hidden, quoted) in nodes.items():
            if tag not in PROVISION_KIND.values() or "/" not in path:
                continue
            parent, ending = path.rsplit("/", 1)
            match = SUFFIX.fullmatch("/" + ending)
            if match:
                parents[parent, tag].append((int(match[2]), path, deleted or hidden or quoted))
    siblings_cache = {}
    for ref in references:
        text = sentences.get(ref["path"], "")
        start, end = ref["span"]
        if not 0 <= start < end <= len(text) or text[start:end] != ref["quote"]:
            raise ValueError(f"Original XML span differs for {ref['revision']} {ref['path']}")
        if ref["status"] == "address-range-resolved":
            node = nodes.get(ref["path"])
            if node is None or any(node[2:]) or node[0] != "Sentence":
                raise ValueError(f"Resolved source is not an active unquoted sentence: {ref['path']}")
            key = (ref["owner"], ref["relative"])
            if key not in siblings_cache:
                siblings_cache[key] = independent_targets(nodes, parents, ref)
            if siblings_cache[key] != ref["target_paths"]:
                raise ValueError(f"Independent target group differs for {ref['revision']} {ref['path']}")


def evaluate(root, db, receipt):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("A completed index with the same official bundle is required")
    engine = Analyzer(db, meta["asof"])
    status_counts, finite_counts, active_words, current_status = Counter(), Counter(), Counter(), Counter()
    explanatory_status = Counter()
    examples = defaultdict(list)
    shortage_candidates = []
    indexed = db.execute("SELECT count(*) FROM revision").fetchone()[0]
    expected = db.execute("SELECT count(*) FROM sentence").fetchone()[0]
    raw_revisions = 0
    input_rows = 0
    candidate_sentences = 0
    literal_phrases = 0
    receipt_digest = sha256()
    with ZipFile(root / "bulk.zip") as archive:
        for revision, rows in groupby(db.execute(CANDIDATE_SENTENCES), lambda row: row[0]):
            result = []
            law = engine.revisions[revision][0]
            current = engine.inventory.get(law) == (revision, "CurrentEnforced", "None")
            for row in rows:
                input_rows += 1
                _, path, owner, scope, article, paragraph, item, active, quoted, text = row
                literal = len(COUNTED_RELATIVE.findall(text))
                if not literal:
                    continue
                candidate_sentences += 1
                literal_phrases += literal
                context = row[1:]
                for token in citations(text, engine.titles):
                    if token.kind != "counted-relative":
                        continue
                    status, target, target_scope, _, _, _, target_paths, assumptions = engine.resolve(
                        token, revision, context)
                    ref = {"revision": revision, "path": path, "owner": owner, "span": [token.start, token.end],
                           "quote": token.quote, "relative": token.relative, "status": status, "target_revision": target,
                           "target_scope": target_scope, "target_paths": target_paths, "assumptions": assumptions}
                    result.append(ref)
                    status_counts[status] += 1
                    if token.closed_aside:
                        explanatory_status[status] += 1
                    finite_counts[token.relative[-1], status] += 1
                    if active and not quoted:
                        active_words[token.relative] += 1
                        if current and scope.startswith(("/Law[1]/LawBody[1]/MainProvision[",
                                                         "/Law[1]/LawBody[1]/SupplProvision[")):
                            current_status[status] += 1
            if not result:
                continue
            raw_revisions += 1
            raw, checksum = source_bytes(root, archive, db, revision)
            review_xml(raw, result)
            for ref in result:
                ref["source_sha256"] = checksum
                encoded = (json_text(ref) + "\n").encode("utf-8")
                receipt.write(encoded)
                receipt_digest.update(encoded)
                if len(examples[ref["status"]]) < 3:
                    examples[ref["status"]].append(ref)
                if ref["status"] == "counted-relative-insufficient-siblings":
                    shortage_candidates.append(ref)
    return {"asof": meta["asof"], "index_bulk_sha256": meta["bulk_sha256"], "analysis_context_sha256": engine.context,
            "indexed_revisions": indexed, "indexed_sentences": expected, "sql_prefilter_sentences": input_rows,
            "lexical_candidate_sentences": candidate_sentences, "lexical_phrases": literal_phrases,
            "audited_source_revisions": raw_revisions, "production_references": sum(status_counts.values()),
            "status_counts": dict(status_counts), "status_by_level": {
                level: {status: count for (key, status), count in finite_counts.items() if key == level}
                for level in PROVISION_KIND},
            "active_unquoted_phrase_counts": dict(active_words), "examples": dict(examples),
            "status_in_force_main_and_supplement": dict(current_status),
            "after_closed_explanatory_parentheses": dict(explanatory_status),
            "shortage_candidates": shortage_candidates,
            "receipt_sha256": receipt_digest.hexdigest(),
            "limitations": ["resolved targets are ordered XML siblings in the source edition",
                            "consolidated supplementary texts can omit parts of the original enacting provisions",
                            "legal effect, older editions and scopes outside the containing structure require review",
                            "a grouped production token can contain multiple literal anchor phrases"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        with NamedTemporaryFile(dir=args.rows.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                result = evaluate(args.data, db, handle)
                handle.flush()
                output = json_bytes(result)
                if args.verify and args.output.read_bytes() != output:
                    raise ValueError("Counted-reference corpus results differ from the archived evidence")
                if not args.verify:
                    write_atomic(args.output, output)
                temporary.replace(args.rows)
            finally:
                temporary.unlink(missing_ok=True)
    print(result["production_references"], "counted references", result["status_counts"], flush=True)


if __name__ == "__main__":
    main()
