"""Audit numbered table and form references against pinned e-Gov revisions."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from xml.parsers.expat import ParserCreate
from zipfile import ZipFile

from .analyze import Analyzer, json_text
from .cite import EDITION_CUE, LAWNUM, NUM, RANGE, citations, normalized_law_number, number, quoted_before
from .counted_reference_index import source_bytes
from .source import digest, json_bytes, write_atomic


ROOT = "/Law[1]/LawBody[1]/"
MAIN = ROOT + "MainProvision[1]"
SUPPLEMENT = re.compile(rf"{re.escape(ROOT)}SupplProvision\[[1-9]\d*\]")
APPENDIX_TAGS = {"AppdxTable": "table", "AppdxStyle": "form", "AppdxNote": "form"}
KINDS = ("table", "form")
TARGET = re.compile(rf"{re.escape(ROOT)}({'|'.join(APPENDIX_TAGS)})\[[1-9]\d*\]")
LABEL_WRAPPER = re.compile(r"(?:（([^（）]*)）|\(([^()]*)\))")
TAIL = rf"(?:[のノ]{NUM})*"
ADDRESS = re.compile(
    rf"(?P<table>別表\s*第?(?P<t>{NUM})(?P<ts>{TAIL}))"
    rf"|(?P<form>別記(?:[のノ])?\s*様式\s*第?(?P<f1>{NUM})(?P<s1>{TAIL})(?:号(?P<u1>{TAIL}))?"
    rf"|様式\s*第?(?P<f2>{NUM})(?P<s2>{TAIL})(?:号(?P<u2>{TAIL}))?"
    rf"|(?:別記(?:[のノ])?\s*)?第(?P<f3>{NUM})(?P<s3>{TAIL})号(?P<u3>{TAIL})\s*様式(?P<v3>{TAIL}))"
)
TITLE_REMAINDER = re.compile(r"^\s*(?:$|[（(〔［\[])")
SOURCE_REMAINDER = re.compile(r"^(?:条|項|号|式|の様式)")
SUBTABLE_NUMBER = re.compile(rf"^({NUM})(?=$|\s|[（(])")
TABLE_CELL_OR_TARIFF = re.compile(rf"^(?:類|[・.．]{NUM})")
LOCAL = re.compile(r"この(?:法律|政令|省令|府令|命令|規則)(?:[のノ])?\Z")
LAW_NUMBER_SUFFIX = re.compile(rf"(?P<number>{LAWNUM})[）)]?(?:[のノ])?\Z")
OTHER_ANTECEDENT = re.compile(r"(?:同法|同令|同規則|同表|右|左|附則|付則|法|令|規則|様式)(?:[のノ])?\Z")
SOURCE_QUERY = """
SELECT revision,path,scope,active,quoted,text FROM sentence
WHERE instr(text,'別表')>0 OR instr(text,'様式')>0
ORDER BY revision,path
"""


@dataclass(frozen=True)
class Address:
    kind: str
    number: tuple[str, ...]


def address(match):
    if match["table"]:
        return Address("table", tuple(number(piece) for piece in re.findall(NUM, match["t"] + match["ts"])))
    base, tail = next((match[f"f{i}"], "".join(match[key] or "" for key in tails))
                      for i, tails in ((1, ("s1", "u1")), (2, ("s2", "u2")), (3, ("s3", "u3", "v3"))) if match[f"f{i}"])
    return Address("form", tuple(number(piece) for piece in re.findall(NUM, base + tail)))


def label_address(title, kind=None):
    stripped = title.strip()
    if wrapped := LABEL_WRAPPER.fullmatch(stripped):
        stripped = (wrapped[1] or wrapped[2] or "").strip()
    match = ADDRESS.match(stripped)
    if match and TITLE_REMAINDER.match(stripped[match.end():]):
        key = address(match)
        if kind is None or key.kind == kind:
            return key
    return None


class Holdings:
    def __init__(self, nodes):
        self.labels, self.targets, self.unsupported = defaultdict(list), defaultdict(list), Counter()
        self.label_counts, self.parsed_by_xml_kind = Counter(), Counter()
        for revision, path, tag, num, title, deleted, hidden, quoted in nodes:
            if not TARGET.fullmatch(path):
                continue
            key = label_address(title)
            live = not (deleted or hidden or quoted)
            self.labels[revision].append((path, tag, num, title, deleted, hidden, quoted))
            if key:
                self.targets[revision, key].append((path, live))
                if live:
                    self.label_counts[key.kind, "eligible-label"] += 1
                    self.parsed_by_xml_kind[tag, key.kind] += 1
            elif live:
                stripped = title.lstrip(" （(　")
                kind = "table" if stripped.startswith("別表") else APPENDIX_TAGS[tag]
                self.label_counts[kind, "unsupported-label"] += 1
                self.unsupported[revision, kind] += 1

    def resolve(self, revision, key):
        candidates = self.targets[revision, key]
        paths = [path for path, live in candidates if live]
        if len(paths) == 1:
            return "displayed-appendix-present", paths
        if len(paths) > 1:
            return "normalized-appendix-label-collision", paths
        if candidates:
            return "appendix-inactive", [path for path, _ in candidates]
        if self.unsupported[revision, key.kind]:
            return "unparsed-target-labels", []
        return "displayed-appendix-name-absent", []

    def resolve_subtable(self, revision, key, tables, status, paths):
        """Recognize a separately labelled TableStruct inside a numbered appendix."""
        if key.kind != "table" or len(key.number) < 2:
            return status, paths
        parents = [path for path, live in self.targets[revision, Address("table", key.number[:-1])] if live]
        if not parents:
            return status, paths
        eligible = [(path, values) for parent in parents for path, values in tables.get(parent, {}).items() if not any(values[1:])]
        matches = []
        for path, (title, *_) in eligible:
            if (label := SUBTABLE_NUMBER.match(title.strip())) and number(label[1]) == key.number[-1]:
                matches.append(path)
        if matches and status in {"displayed-appendix-present", "normalized-appendix-label-collision"}:
            return "appendix-target-shape-ambiguous", [*paths, *matches]
        if len(matches) > 1:
            return "normalized-subtable-label-collision", matches
        if matches:
            return "displayed-nested-table-present", matches
        if status == "displayed-appendix-name-absent" and eligible:
            return "nested-table-label-requires-review", []
        return status, paths


def qualification(engine, revision, text, start, prior_citations):
    """Only assume a bare name is local at the beginning of a sentence."""
    prefix = text[:start]
    window = prefix[-110:]
    if LOCAL.search(window):
        return "explicit-local", revision
    if numbered := LAW_NUMBER_SUFFIX.search(window):
        laws = engine.law_numbers.get(normalized_law_number(numbered["number"]), ())
    else:
        title_end = len(prefix.rstrip("のノ"))
        title = engine.titles.suffix(prefix, title_end)
        if title and prefix[:title_end - len(title)].endswith("旧"):
            return "historical-or-substitution-appendix-context", ""
        laws = engine.title_names.get(title, ()) if title else None
    if laws is None:
        if OTHER_ANTECEDENT.search(window) or RANGE.search(window):
            return "antecedent-or-range-unresolved", ""
        if not prefix.strip():
            return "sentence-start-local-assumption", revision
        if any(token.end <= start and token.law and not token.law.startswith("この") for token in prior_citations):
            return "antecedent-or-range-unresolved", ""
        return "implicit-appendix-owner-unverified", ""
    if len(laws) != 1:
        return ("appendix-law-ambiguous" if laws else "appendix-law-unidentified"), ""
    law, = laws
    if law == engine.revisions[revision][0]:
        return "named-local", revision
    current_source = engine.inventory.get(engine.revisions[revision][0])
    if current_source != (revision, "CurrentEnforced", "None") or law not in engine.inventory:
        return "cross-law-edition-unverified", ""
    target, status, repeal = engine.inventory[law]
    if status != "CurrentEnforced" or repeal != "None":
        return "cross-law-temporal-review", ""
    if target not in engine.revisions:
        return "cross-law-xml-unavailable", ""
    return "named-law-as-of-inventory", target


def references(engine, holdings, row):
    revision, path, scope, active, quoted, text = row
    previous = None
    for match in ADDRESS.finditer(text):
        key = address(match)
        start, end = match.span()
        basis, target = "", ""
        paths = []
        if not active or quoted or quoted_before(text, start):
            status = "quoted-or-inactive-appendix-reference"
        elif SUPPLEMENT.fullmatch(scope) or re.search(r"(?:附則|付則)(?:の)?\Z", text[:start]):
            status = "supplementary-appendix-owner-unverified"
        elif scope != MAIN:
            status = "nonoperative-appendix-reference"
        elif EDITION_CUE.search(text):
            status = "historical-or-substitution-appendix-context"
        elif key.kind == "table" and (TABLE_CELL_OR_TARIFF.match(text[end:])
                                      or (len(key.number) > 1 and text.startswith(("の項", "ノ項"), end))):
            status = "table-row-or-tariff-address-unverified"
        elif SOURCE_REMAINDER.match(text[end:]):
            status = "numbered-appendix-address-requires-review"
        else:
            if previous is None:
                previous = tuple(citations(text, engine.titles))
            basis, target = qualification(engine, revision, text, start, previous)
            status, paths = holdings.resolve(target, key) if target else (basis, [])
        yield {"revision": revision, "path": path, "span": [start, end], "quote": match[0],
               "kind": key.kind, "number": list(key.number), "status": status, "basis": basis,
               "target_revision": target, "target_paths": paths}


def source_projection(raw):
    """Project sentence text and direct target labels with independent Expat event handling."""
    parser = ParserCreate()
    frames, collectors = [], []
    nodes, sentences, subtables = {}, {}, defaultdict(dict)
    seen_law = False

    def reject_dtd(*_):
        raise ValueError("DTD in appendix source XML")

    def start(tag, attributes):
        nonlocal seen_law
        if not frames:
            if tag != "Law" or seen_law:
                return
            seen_law = True
            path, flags = "/Law[1]", (0, 0, 0)
        else:
            parent_path, children, flags, _ = frames[-1]
            children[tag] += 1
            path = f"{parent_path}/{tag}[{children[tag]}]"
        flags = (int(flags[0] or attributes.get("Delete") in {"1", "true"}),
                 int(flags[1] or attributes.get("Hide") in {"1", "true"}),
                 int(flags[2] or tag in {"AmendProvision", "NewProvision"}))
        frames.append((path, Counter(), flags, tag))
        if TARGET.fullmatch(path):
            nodes[path] = [tag, attributes.get("Num", ""), "", *flags]
        parent = frames[-2][0] if len(frames) >= 2 else ""
        if tag == "TableStruct" and parent in nodes:
            subtables[parent][path] = ["", *flags]
        if tag == "Sentence":
            collectors.append((len(frames), path, sentences, []))
        elif parent in nodes and tag == nodes[parent][0] + "Title":
            collectors.append((len(frames), parent, None, []))
        elif tag == "TableStructTitle" and len(frames) >= 3 and parent in subtables.get(frames[-3][0], {}):
            collectors.append((len(frames), parent, subtables[frames[-3][0]], []))

    def text(value):
        if collectors and not any(frame[3] == "Rt" for frame in frames):
            for _, _, _, parts in collectors:
                parts.append(value)

    def end(_):
        if not frames:
            return
        if collectors and collectors[-1][0] == len(frames):
            _, path, destination, parts = collectors.pop()
            if destination is None:
                nodes[path][2] = "".join(parts)
            elif destination is not sentences:
                destination[path][0] = "".join(parts)
            else:
                destination[path] = "".join(parts)
        frames.pop()

    parser.StartDoctypeDeclHandler = reject_dtd
    parser.StartElementHandler = start
    parser.CharacterDataHandler = text
    parser.EndElementHandler = end
    parser.Parse(raw, True)
    if not seen_law:
        raise ValueError("No Law element in appendix source")
    return {path: tuple(values) for path, values in nodes.items()}, sentences, subtables


def check_projection(revision, raw, labels, expected_sentences):
    targets, sentences, subtables = source_projection(raw)
    if targets != {path: tuple(values) for path, *values in labels}:
        raise ValueError(f"Appendix labels, flags or paths differ from original XML in {revision}")
    for path, expected in expected_sentences.items():
        if sentences.get(path) != expected:
            raise ValueError(f"Source sentence differs from original XML in {revision} {path}")
    return subtables


def evaluate(root, db, receipt):
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if metadata.get("index_ready") != "1" or metadata["bulk_sha256"] != digest(root / "bulk.zip"):
        raise ValueError("A complete index of the pinned XML bundle is required")
    engine = Analyzer(db, metadata["asof"])
    placeholders = ",".join("?" for _ in APPENDIX_TAGS)
    holdings = Holdings(db.execute(
        "SELECT revision,path,kind,num,title,deleted,hidden,quoted FROM node "
        f"WHERE kind IN ({placeholders}) AND path GLOB '/Law[[]1]/LawBody[[]1]/Appdx*' "
        "ORDER BY revision,path", tuple(APPENDIX_TAGS)))
    counts, by_kind, by_basis, current, inputs = Counter(), Counter(), Counter(), Counter(), Counter()
    examples, named_exceptions, projected = defaultdict(list), [], defaultdict(dict)
    pending, subtables = [], {}
    out_digest = sha256()
    for row in db.execute(SOURCE_QUERY):
        revision, path, _, _, _, text = row
        inputs["prefilter_sentences"] += 1
        candidate = False
        for ref in references(engine, holdings, row):
            candidate = True
            ref["source_sha256"] = engine.revisions[revision][5]
            target = ref["target_revision"]
            if target:
                ref["target_sha256"] = engine.revisions[target][5]
                projected[target]
            projected[revision][path] = text
            pending.append(ref)
        inputs["numbered_candidate_sentences"] += int(candidate)
    with ZipFile(root / "bulk.zip") as bundle:
        for revision, expected in sorted(projected.items()):
            raw, _ = source_bytes(root, bundle, db, revision)
            subtables[revision] = check_projection(revision, raw, holdings.labels[revision], expected)
    for ref in pending:
        revision, target, status, kind, basis = (ref[field] for field in ("revision", "target_revision", "status", "kind", "basis"))
        if target:
            key = Address(kind, tuple(ref["number"]))
            status, paths = holdings.resolve_subtable(target, key, subtables[target], status, ref["target_paths"])
            ref["status"], ref["target_paths"] = status, paths
        counts[status] += 1
        by_kind[kind, status] += 1
        if basis:
            by_basis[basis, status] += 1
        if engine.inventory.get(engine.revisions[revision][0]) == (revision, "CurrentEnforced", "None"):
            current[status] += 1
        text = projected[revision][ref["path"]]
        if target and not status.endswith("-present") and basis != "sentence-start-local-assumption":
            named_exceptions.append({**ref, "source_text": text})
        if len(examples[status]) < 2:
            examples[status].append({**ref, "source_text": text})
        encoded = (json_text(ref) + "\n").encode("utf-8")
        receipt.write(encoded)
        out_digest.update(encoded)
    return {"asof": metadata["asof"], "bulk_sha256": metadata["bulk_sha256"],
            "indexed_revisions": len(engine.revisions),
            "indexed_sentences": db.execute("SELECT count(*) FROM sentence").fetchone()[0],
            "audited_revisions": len(projected), "audited_source_sentences": sum(map(len, projected.values())),
            **inputs, "reference_count": sum(counts.values()), "status_counts": dict(counts),
            "current_status_counts": dict(current),
            "by_kind": {kind: {status: count for (key, status), count in by_kind.items() if key == kind}
                        for kind in KINDS},
            "by_basis": {basis: {status: count for (key, status), count in by_basis.items() if key == basis}
                         for basis in sorted({basis for basis, _ in by_basis})},
            "top_level_active_targets": {kind: {status: count for (key, status), count in holdings.label_counts.items()
                                                     if key == kind} for kind in KINDS},
            "parsed_targets_by_xml_element": {tag: {kind: count for (element, kind), count in holdings.parsed_by_xml_kind.items()
                                                           if element == tag} for tag in APPENDIX_TAGS},
            "named_exceptions": named_exceptions, "examples": dict(examples), "receipt_sha256": out_digest.hexdigest(),
            "limitations": ["numbered 別表 and 様式 references only, using printed labels on AppdxTable, AppdxStyle or AppdxNote",
                            "explicit nested table titles and unambiguous wrapped labels are eligible across the supported XML elements",
                            "supplements, unnumbered appendices, names inside images, and unresolved antecedents are not resolved",
                            "table rows, tariff codes and range endpoints without repeated appendix labels require separate resolution",
                            "bare sentence-initial names are local only under the recorded assumption",
                            "the chosen as-of cross-law edition and XML matches are evidence of display, not legal applicability",
                            "absence refers to supported labels in the indexed revision; it does not prove a legal defect"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        with NamedTemporaryFile(dir=args.rows.parent, delete=False) as stream:
            pending = Path(stream.name)
            try:
                result = evaluate(args.data, db, stream)
                stream.flush()
                report = json_bytes(result)
                if args.verify:
                    if args.report.read_bytes() != report:
                        raise ValueError("Appendix reference audit differs from the pinned result")
                else:
                    write_atomic(args.report, report)
                pending.replace(args.rows)
            finally:
                pending.unlink(missing_ok=True)
    print(result["reference_count"], "numbered appendix references", result["status_counts"], flush=True)


if __name__ == "__main__":
    main()
