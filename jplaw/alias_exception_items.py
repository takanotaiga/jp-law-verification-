"""Audit explicit 法 aliases in parenthetical single-item exceptions."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .analyze import Analyzer, json_text
from .audit import independent
from .cite import EDITION_CUE, LAWNUM, NUM, citations, key, number, quoted_before
from .counted_reference_index import source_bytes
from .crossref_asof_audit import MAIN, address_paths, main_unit_paths
from .history_refs import CONTEXT_CUE
from .index import visible
from .ndl_history import law_number_key
from .source import api_law, digest, json_bytes, write_atomic


MAIN_PROSE = re.compile(
    re.escape(MAIN) + r"(?:/(?:Part|Chapter|Section|Subsection|Division)\[[1-9]\d*\])*"
    r"(?:/Article\[[1-9]\d*\])?"
    r"/Paragraph\[[1-9]\d*\](?:/Item\[[1-9]\d*\])?"
    r"/(?:Paragraph|Item)Sentence\[[1-9]\d*\]/Sentence\[[1-9]\d*\]"
)
EXCEPTION = re.compile(
    rf"(?<![^\s、。])(?P<head>法第(?P<article>{NUM})条(?P<suffix>(?:[のノ]{NUM})*)"
    rf"第(?P<paragraph>{NUM})項(?:の)?各号)"
    rf"（(?P<item>第(?P<number>{NUM})号(?P<item_suffix>(?:[のノ]{NUM})*))を除く。）"
)
ALIAS_MENTION = re.compile(r"以下[^「」。]*「法」と(?:いう|称する|略称する|総称する)")
DECLARATION = re.compile(rf"（(?:(?P<law_number>{LAWNUM})。)?(?P<mention>以下「法」という)。）")
BRACKETS = {"（": "）", "(": ")", "「": "」", "『": "』", "［": "］", "[": "]"}
SOURCE_QUERY = """
SELECT revision,path,owner,scope,article,paragraph,item,active,quoted,text FROM sentence
WHERE instr(text,'法第')>0 AND instr(text,'各号（第')>0 AND instr(text,'を除く。）')>0
ORDER BY revision,path
"""
ITEM_PRESENT = "alias-exception-item-present"
ANCHOR_06_REVISION = "326M50010000035_20261001_508M60000200047"
ANCHOR_06_PATH = (MAIN + "/Chapter[5]/Article[14]/Paragraph[1]/Item[2]/ItemSentence[1]/Sentence[1]")


def outside_group(text, position):
    stack = []
    closing = set(BRACKETS.values())
    for character in text[:position]:
        if character in BRACKETS:
            stack.append(BRACKETS[character])
        elif character in closing:
            if not stack or stack.pop() != character:
                return False
    return not stack


def declarations(engine, number_identities, sentences, nodes):
    result = []
    for position, (path, text) in enumerate(sentences.items()):
        if not path.startswith(MAIN + "/") or not (node := nodes.get(path)) or any(node[2:]):
            continue
        candidates = {match.start("mention"): match for match in DECLARATION.finditer(text)}
        for mention in ALIAS_MENTION.finditer(text):
            if quoted_before(text, mention.start()):
                continue
            declaration = {"path": path, "sentence": text, "position": position, "span": list(mention.span()),
                           "quote": mention[0], "status": "unverified-declaration-scope"}
            form = candidates.get(mention.start())
            if form and MAIN_PROSE.fullmatch(path) and outside_group(text, form.start()):
                name = engine.titles.suffix(text, form.start())
                law_number = form["law_number"] or ""
                start = form.start() - len(name)
                # Treat a title as a complete token, rather than the suffix of a longer name.
                if name and (not start or (text[start - 1].isspace() or text[start - 1] in "、。")):
                    laws = sorted(engine.title_names[name])
                    cited_number = number_identities.get(law_number_key(law_number), set()) if law_number else None
                    if len(laws) != 1:
                        status = "ambiguous-declared-title"
                    elif cited_number is not None and cited_number != set(laws):
                        status = "title-and-number-not-independently-coincident"
                    else:
                        status = "explicit-unique-main-provision-alias"
                    declaration.update({"title": name, "law_number": law_number, "law_candidates": laws,
                                        "span": [start, form.end()], "quote": text[start:form.end()], "status": status})
            result.append(declaration)
    return result


def anchor_address(match):
    return (key(match["article"], match["suffix"]), number(match["paragraph"]), key(match["number"], match["item_suffix"]))


def source_decision(engine, revision, context, match, declaration_list, sentence_position):
    path, _, scope, _, _, _, active, quoted, text = context
    if not active or quoted or not outside_group(text, match.start()):
        return "quoted-inactive-or-embedded-context", ""
    if scope != MAIN or not MAIN_PROSE.fullmatch(path):
        return "outside-main-provision-prose", ""
    if EDITION_CUE.search(text) or CONTEXT_CUE.search(text):
        return "historical-or-substitution-context", ""
    if len(declaration_list) != 1:
        return ("multiple-alias-declarations" if declaration_list else "alias-declaration-unavailable"), ""
    declaration, = declaration_list
    if declaration["status"] != "explicit-unique-main-provision-alias":
        return declaration["status"], ""
    if (declaration["position"], declaration["span"][1]) > (sentence_position, match.start()):
        return "alias-declaration-follows-use", ""
    law, = declaration["law_candidates"]
    source_law = engine.revisions[revision][0]
    if law == source_law:
        return "pending-target-address-check", revision
    selected = engine.inventory.get(source_law)
    if selected != (revision, "CurrentEnforced", "None"):
        return "source-not-the-in-force-snapshot-edition", ""
    target = engine.inventory.get(law)
    if target is None:
        return "target-edition-unavailable", ""
    target_revision, state, repeal = target
    if state != "CurrentEnforced" or repeal != "None":
        return "target-temporal-review", target_revision
    if target_revision not in engine.revisions:
        return "target-body-unavailable", target_revision
    return "pending-target-address-check", target_revision


def legacy_observation(engine, revision, context, span):
    text = context[-1]
    matches = [token for token in citations(text, engine.titles) if (token.start, token.end) == tuple(span)]
    if not matches:
        return {"status": "span-not-in-existing-citation-grammar"}
    token, = matches
    status, target, _, article, paragraph, item, paths, _ = engine.resolve(token, revision, context)
    return {"status": status, "target_revision": target, "address": [article, paragraph, item], "paths": paths}


def audit_targets(engine, root, bundle, awaiting):
    for revision, rows in sorted(awaiting.items()):
        raw, checksum = source_bytes(root, bundle, engine.db, revision)
        _, nodes, _ = independent(raw)
        law = ET.fromstring(raw)
        if law.tag != "Law":
            law = api_law(raw, revision)
        heading = law.find("LawBody/LawTitle")
        identity = {"title": visible(heading) if heading is not None else "",
                    "abbreviation": heading.get("Abbrev", "") if heading is not None else "",
                    "law_number": law.findtext("LawNum", "")}
        edition = engine.edition(revision)
        active_main = bool(main_unit_paths(nodes))
        evidence = {}
        for row in rows:
            declaration, = row["declarations"]
            row["target_identity"] = identity
            if (declaration["title"] not in {identity["title"], identity["abbreviation"]}
                    or (declaration["law_number"] and law_number_key(declaration["law_number"])
                        != law_number_key(identity["law_number"]))):
                row.update({"status": "declared-name-or-number-differs-from-target-xml", "target_sha256": checksum})
                continue
            address = tuple(row["address"])
            if address not in evidence:
                parents = (address[:1] + ("", ""), address[:2] + ("",), address)
                tree = [{"address": list(projection), "active_paths": address_paths(nodes, projection)}
                        for projection in parents]
                for entry, projection in zip(tree, parents, strict=True):
                    paths = sorted(p for p, deleted, hidden in edition.targets.get((edition.main, *projection), ())
                                   if not deleted and not hidden)
                    if paths != entry["active_paths"]:
                        raise ValueError(f"Target projection differs from original XML: {revision} {projection}")
                if active_main != edition.main_available:
                    raise ValueError(f"Main-provision availability differs from original XML: {revision}")
                if not active_main:
                    status = "target-main-provision-unavailable"
                elif any(len(entry["active_paths"]) > 1 for entry in tree):
                    status = "ambiguous-active-target-address"
                elif all(entry["active_paths"] for entry in tree):
                    status = ITEM_PRESENT
                else:
                    status = "active-target-address-path-absent"
                evidence[address] = {"status": status, "target_sha256": checksum, "target_hierarchy": tree}
            row.update(evidence[address])


def evaluate(root, db, receipt):
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The complete pinned corpus must match the indexed archive")
    engine = Analyzer(db, meta["asof"])
    number_identities = defaultdict(set)
    for law, printed in db.execute("SELECT DISTINCT law,number FROM revision WHERE number<>''"):
        number_identities[law_number_key(printed)].add(law)
    for law, printed in db.execute("SELECT law,json_extract(metadata,'$.law_info.law_num') FROM inventory WHERE asof=?",
                                   (meta["asof"],)):
        if printed:
            number_identities[law_number_key(printed)].add(law)
    grouped = defaultdict(list)
    prefilter = 0
    for revision, *context in db.execute(SOURCE_QUERY):
        prefilter += 1
        if occurrences := list(EXCEPTION.finditer(context[-1])):
            grouped[revision].extend((context, match) for match in occurrences)
    rows, awaiting = [], defaultdict(list)
    with ZipFile(root / "bulk.zip") as bundle:
        for revision, cases in sorted(grouped.items()):
            raw, checksum = source_bytes(root, bundle, db, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            bindings = declarations(engine, number_identities, sentences, nodes)
            positions = {path: offset for offset, path in enumerate(sentences)}
            for context, match in cases:
                path, _, _, _, _, _, active, quoted, text = context
                node = nodes[path]
                if (node[0] != "Sentence" or sentences[path] != text or bool(active) != (not (node[2] or node[3]))
                        or bool(node[4]) != bool(quoted)):
                    raise ValueError(f"Source text or flags differ in the original XML: {revision} {path}")
                status, target = source_decision(engine, revision, context, match, bindings, positions[path])
                row = {"revision": revision, "source_sha256": checksum, "path": path, "sentence": text,
                       "head": {"span": list(match.span("head")), "quote": match["head"]},
                       "span": list(match.span("item")), "quote": match["item"], "address": list(anchor_address(match)),
                       "declarations": bindings, "status": status, "target_revision": target,
                       "legal_applicability": "unverified"}
                if status == "pending-target-address-check":
                    row["legacy"] = legacy_observation(engine, revision, context, row["span"])
                    awaiting[target].append(row)
                rows.append(row)
        audit_targets(engine, root, bundle, awaiting)
    counts, examples = Counter(), {}
    legacy_outcomes = Counter()
    earlier_links = Counter()
    output_digest = sha256()
    for row in rows:
        counts[row["status"]] += 1
        examples.setdefault(row["status"], row)
        if row["status"] == ITEM_PRESENT:
            previous = row["legacy"]
            legacy_outcomes[previous["status"]] += 1
            if previous["status"] == "address-resolved":
                agreement = (previous["target_revision"] == row["target_revision"] and previous["address"] == row["address"]
                             and previous["paths"] == row["target_hierarchy"][-1]["active_paths"])
                earlier_links["same-address" if agreement else "different-address"] += 1
        encoded = (json_text(row) + "\n").encode()
        receipt.write(encoded)
        output_digest.update(encoded)
    anchor = next((row for row in rows if row["revision"] == ANCHOR_06_REVISION and row["path"] == ANCHOR_06_PATH
                   and row["span"] == [40, 43]), None)
    return {"asof": meta["asof"], "index_bulk_sha256": meta["bulk_sha256"],
            "analysis_context_sha256": engine.context, "indexed_revisions": len(engine.revisions),
            "indexed_sentences": db.execute("SELECT count(*) FROM sentence").fetchone()[0],
            "prefilter_sentences": prefilter, "exception_occurrences": len(rows),
            "source_revisions_with_occurrences": len(grouped),
            "source_laws_with_occurrences": len({engine.revisions[revision][0] for revision in grouped}),
            "target_revisions_audited": len(awaiting),
            "status_counts": dict(counts), "legacy_status_of_present_items": dict(legacy_outcomes),
            "legacy_resolved_link_comparisons": dict(earlier_links),
            "receipt_sha256": output_digest.hexdigest(), "anchor_06": anchor, "examples": examples,
            "limitations": ["The counted grammar requires an explicitly numbered article and paragraph followed by 各号 and one parenthesized item exclusion.",
                            "Only a unique earlier operative main-provision declaration supplies the alias.",
                            "Cross-law targets are chosen only when the source is the in-force edition in the pinned inventory.",
                            "The target checks establish source-bound XML addresses and leave legal applicability unverified."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if len({path.resolve() for path in (args.db, args.report, args.rows)}) != 3:
        parser.error("Database, report and receipt require distinct paths")
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          NamedTemporaryFile(dir=args.rows.parent, delete=False) as output):
        path = Path(output.name)
        try:
            report = evaluate(args.data, db, output)
            raw = json_bytes(report)
            if args.verify and args.report.read_bytes() != raw:
                raise ValueError("Alias-exception results differ from the retained audit")
            if not args.verify:
                write_atomic(args.report, raw)
            output.flush()
            path.replace(args.rows)
        finally:
            path.unlink(missing_ok=True)
    print(report["exception_occurrences"], "alias exception occurrences", report["status_counts"], flush=True)


if __name__ == "__main__":
    main()
