"""Revision-scoped structural checks, citation resolution and review candidates."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from itertools import islice
from pathlib import Path
import argparse
import json
import re
import sqlite3

from .cite import (COUNTED_RELATIVE, Edition, Titles, citations, key, NUM, LAW_ONLY, normalized_law_number,
                   EDITION_CUE, legal_address_node, number, quoted_before, xml_order)
from .index import database
from .semantic import definition_leads, signals

ARTICLE_TITLE = re.compile(rf"第({NUM})条((?:[のノ]{NUM})*)")
ARABIC_TITLE = re.compile(r"[0-9０-９]+")
OWNER_PROSE = re.compile(r"/(?:Article|Paragraph|Item)Sentence\[\d+\](?:/Column\[\d+\])?/Sentence\[\d+\]")
VERSION = "17"


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Analyzer:
    def __init__(self, db, asof):
        self.db = db
        self.asof = asof
        self.revisions = {r[0]: r[1:] for r in db.execute(
            "SELECT id,law,kind,number,title,abbrev,sha256,metadata,source FROM revision")}
        self.inventory = {r[0]: r[1:] for r in db.execute(
            "SELECT law,revision,status,repeal FROM inventory WHERE asof=?", (asof,))}
        self.selected = {row[0]: law for law, row in self.inventory.items()}
        self.law_numbers, self.title_names = defaultdict(set), defaultdict(set)
        for law, _, number, title, abbrev, *_ in self.revisions.values():
            if number:
                self.law_numbers[normalized_law_number(number)].add(law)
            for alias in (title, abbrev):
                if alias:
                    self.title_names[alias].add(law)
        for law, metadata in db.execute("SELECT law,metadata FROM inventory WHERE asof=?", (asof,)):
            entry = json.loads(metadata)
            num = entry["law_info"]["law_num"]
            if num:
                self.law_numbers[normalized_law_number(num)].add(law)
            for field in ("law_title", "abbrev"):
                name = entry["revision_info"].get(field)
                if name:
                    self.title_names[name].add(law)
        self.titles = Titles(self.title_names)
        config = [VERSION, asof, sorted(self.inventory.items()), sorted(
            (revision, values[5]) for revision, values in self.revisions.items())]
        self.context = sha256(json_text(config).encode()).hexdigest()

    @lru_cache(maxsize=96)
    def edition(self, revision):
        return Edition(self.db.execute(
            "SELECT path,parent,scope,kind,num,title,deleted,hidden,quoted,article,paragraph "
            "FROM node WHERE revision=?", (revision,)))

    def resolve(self, citation, source, sentence):
        path, owner, scope, src_article, src_para, src_item, active, quoted, text = sentence
        article, para, item = citation.article, citation.paragraph, citation.item
        target = source
        paths, assumptions = [], []
        is_number = bool(LAW_ONLY.fullmatch(citation.law))
        status = ""
        if quoted or not active:
            status = "quoted-or-inactive-context"
        elif not scope or not scope.startswith(("/Law[1]/LawBody[1]/MainProvision[",
                                                "/Law[1]/LawBody[1]/SupplProvision[")):
            status = "nonoperative-xml-context"
        elif EDITION_CUE.search(text):
            status = "historical-or-substitution-context"
        elif citation.kind == "counted-relative":
            status, paths = self.resolve_counted(citation, source, path, owner, scope, text)
            if citation.closed_aside:
                assumptions.append("Earlier external citations are confined to closed explanatory parentheses.")
            if status == "address-range-resolved":
                assumptions.append("The range follows adjacent active XML siblings of the same kind and parent.")
            return status, target, scope, "", "", "", paths, assumptions
        elif ("/SupplProvision[" in scope and not citation.law and not citation.supplement):
            status = "supplement-context-unresolved"
        elif citation.inherited or citation.law in {"同法", "同令", "同規則"}:
            status = "antecedent-or-range-unresolved"
        elif citation.law and not citation.law.startswith("この"):
            matches = (self.law_numbers.get(normalized_law_number(citation.law), set())
                       if is_number else self.title_names[citation.law])
            if len(matches) != 1:
                target = ""
                status = "law-unknown" if not matches else "law-ambiguous"
            else:
                law = next(iter(matches))
                chosen = self.inventory.get(law)
                if law == self.revisions[source][0]:
                    target = source
                elif source not in self.selected or not chosen:
                    target = ""
                    status = "edition-unresolved"
                else:
                    target, current, repeal = chosen
                    if target not in self.revisions:
                        status = "edition-unavailable"
                    elif current != "CurrentEnforced" or repeal != "None":
                        status = "target-temporal-review"
                assumptions.append("Cross-law resolution uses the requested e-Gov API as-of inventory.")
        if status:
            return status, target, "", article, para, item, paths, assumptions
        edition = self.edition(target)
        if citation.kind == "law-number":
            return "law-identified", target, "", "", "", "", [], assumptions
        if citation.supplement:
            return "supplement-context-unresolved", target, "", article, para, item, [], assumptions
        target_scope = edition.main if citation.law else scope
        if not target_scope:
            return "scope-unavailable", target, "", article, para, item, [], assumptions
        if target_scope == edition.main and not edition.main_available:
            return "main-provision-unavailable", target, target_scope, article, para, item, [], assumptions
        if not citation.law:
            assumptions.append("An unqualified citation is read in its containing XML provision scope.")
        rel = citation.relative
        if rel.endswith("号") or rel in {"同条", "同項"} or (rel and target != source):
            status = "antecedent-or-range-unresolved"
        elif rel.endswith("条"):
            article = edition.relative(scope, "Article", "", src_article, -1 if rel == "前条" else 1)
            if not article:
                status = "relative-context-unresolved"
        elif rel.endswith("項"):
            article = article or src_article
            para = edition.relative(scope, "Paragraph", article, src_para, -1 if rel == "前項" else 1)
            if not para:
                status = "relative-context-unresolved"
        elif not article:
            if target != source or citation.law:
                status = "relative-context-unresolved"
            article = src_article
        if item and not para:
            if not citation.article and not rel and target == source:
                para = src_para
            else:
                # An article-level item citation can denote the sole paragraph's item.
                paragraphs = edition.targets.get((target_scope, article, "1", ""), [])
                other = edition.targets.get((target_scope, article, "2", ""), [])
                if len(paragraphs) == 1 and not other:
                    para = "1"
                else:
                    status = "paragraph-context-unresolved"
        if status:
            return status, target, target_scope, article, para, item, [], assumptions
        matched = edition.targets.get((target_scope, article, para, item), [])
        paths = [p for p, _, _ in matched]
        if not matched:
            status = "address-absent"
        elif len(matched) > 1:
            status = "address-ambiguous"
        elif matched[0][1] or matched[0][2]:
            status = "address-deleted-or-hidden"
        else:
            status = "address-resolved"
        return status, target, target_scope, article, para, item, paths, assumptions

    def resolve_counted(self, citation, source, path, owner, scope, text):
        if quoted_before(text, citation.start):
            return "counted-relative-inline-quotation", []
        if citation.law or citation.supplement or citation.inherited:
            return "antecedent-or-range-unresolved", []
        # Consolidated supplementary text may retain only a subset of its enacting provisions.
        if "/SupplProvision[" in scope:
            return "counted-relative-supplement-context", []
        if not path.startswith(owner) or not OWNER_PROSE.fullmatch(path[len(owner):]):
            return "counted-relative-source-unresolved", []
        siblings = self.db.execute(
            "SELECT path,text FROM sentence WHERE revision=? AND path>=? AND path<? AND owner=? AND path<>?",
            (source, owner + "/", owner + "0", owner, path),
        )
        if any(OWNER_PROSE.fullmatch(p[len(owner):]) and any(mark in sentence for mark in "「」『』")
               for p, sentence in siblings):
            return "counted-relative-sentence-quotation-context", []
        direction, count, level = COUNTED_RELATIVE.fullmatch(citation.relative).groups()
        return self.edition(source).counted_relative(owner, scope, direction, level, int(number(count)))

    def findings(self, revision):
        edition = self.edition(revision)
        for address, entries in sorted(edition.targets.items()):
            active = [p for p, deleted, hidden in entries if not deleted and not hidden]
            if len(active) > 1:
                yield "duplicate-address", "xml-structure", active[0], {
                    "address": address, "paths": active, "claim": ["duplicate", list(address)]
                }
        bullet_parents = defaultdict(int)
        for path, (kind, _, title, _, _, _, quoted) in edition.paths.items():
            if kind == "Item" and title.strip() == "一" and not quoted:
                bullet_parents[path.rsplit("/", 1)[0]] += 1
        by_parent = defaultdict(list)
        for path, (kind, num, title, scope, deleted, hidden, quoted) in edition.paths.items():
            if deleted or hidden or quoted:
                continue
            if kind not in {"Article", "Paragraph", "Item"} or not legal_address_node(path, scope, kind):
                continue
            normalized = None
            printed = title.strip()
            if kind == "Article" and (match := ARTICLE_TITLE.fullmatch(printed)):
                normalized = key(*match.groups())
            elif kind == "Paragraph" and ARABIC_TITLE.fullmatch(printed):
                normalized = key(printed)
            elif kind == "Item" and re.fullmatch(NUM, printed) and not (
                printed == "一" and bullet_parents[path.rsplit("/", 1)[0]] > 1
            ):
                normalized = key(printed)
            if normalized is not None and normalized != num:
                yield "number-label-disagreement", "xml-structure", path, {
                    "xml_num": num, "printed_label": title, "normalized_label": normalized,
                    "claim": ["different", [num], [normalized]]
                }
            parent = path.rsplit("/", 1)[0]
            if xml_order(num):
                by_parent[parent, kind].append((path, num))
        for sequence in by_parent.values():
            sequence.sort(key=lambda row: int(row[0].rsplit("[", 1)[-1][:-1]))
            for (left_path, left), (path, right) in zip(sequence, sequence[1:]):
                if xml_order(left) > xml_order(right):
                    yield "descending-sibling-number", "xml-structure", path, {
                        "prior_path": left_path, "prior_number": left, "number": right,
                        "claim": ["descending", xml_order(left), xml_order(right)]
                    }

    def run_revision(self, revision):
        db = self.db
        references, leads, findings = [], [], []
        definitions = defaultdict(list)

        def add(kind, grade, path, info):
            evidence = json_text(info)
            identifier = sha256(json_text([kind, revision, path, info]).encode()).hexdigest()
            findings.append((identifier, kind, grade, revision, path, evidence))

        for kind, grade, path, info in self.findings(revision):
            add(kind, grade, path, info)
        sentences = db.execute("SELECT path,owner,scope,article,paragraph,item,active,quoted,text "
                               "FROM sentence WHERE revision=?", (revision,))
        for sentence in sentences:
            path, owner, scope, _, _, _, active, quoted, text = sentence
            for citation in citations(text, self.titles):
                status, trg, target_scope, article, para, item, paths, assumptions = self.resolve(
                    citation, revision, sentence)
                references.append((revision, path, citation.start, citation.end, citation.quote,
                                   citation.kind, status, trg, target_scope, article, para, item,
                                   json_text(paths), json_text(assumptions)))
                explicit = bool(citation.law and citation.kind == "qualified" and article)
                if explicit and status in {"address-absent", "address-deleted-or-hidden", "address-ambiguous",
                                           "target-temporal-review", "edition-unavailable"}:
                    info = {"quote": citation.quote, "span": [citation.start, citation.end],
                            "target_revision": trg, "target_scope": target_scope, "article": article,
                            "paragraph": para, "item": item, "target_paths": paths,
                            "assumptions": assumptions,
                            "target_law_kind": self.revisions[trg][1] if trg in self.revisions else ""}
                    if status == "address-absent" and article and not para and not item:
                        info["claim"] = ["absent", [target_scope, article, para, item]]
                    add(status, "citation-review", path, info)
            if not active or quoted:
                continue
            for kind, spans in signals(text).items():
                leads.append((revision, path, kind, json_text(spans)))
                if kind == "definition":
                    for span in spans:
                        definitions[scope].append((path, span))
                if kind == "numeric-interval":
                    for span in spans:
                        if span[3] > span[4]:
                            add("empty-integer-interval", "semantic-review", path, {
                                "span": span, "assumption": "One integer quantity is constrained by both bounds.",
                                "claim": ["empty-interval", span[3], span[4]]
                            })
        for kind, path, info in definition_leads(definitions):
            add(kind, "semantic-review", path, info)
        return revision, references, leads, findings

    def save_revision(self, data):
        revision, references, leads, findings = data
        db = self.db
        with db:
            for table in ("reference", "signal", "finding"):
                db.execute(f"DELETE FROM {table} WHERE revision=?", (revision,))
            db.executemany("INSERT INTO reference VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", references)
            db.executemany("INSERT INTO signal VALUES (?,?,?,?)", leads)
            db.executemany("INSERT INTO finding(id,class,grade,revision,path,evidence) VALUES (?,?,?,?,?,?)", findings)
            db.execute("INSERT OR REPLACE INTO analysis_done VALUES (?,?)", (revision, self.context))


WORKER = None


def init_analyzer(db_path, asof):
    global WORKER
    db = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True, timeout=60)
    WORKER = Analyzer(db, asof)


def analyze_revision(revision):
    return WORKER.run_revision(revision)


def analyze(db_path, workers=3):
    db = database(db_path)
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1":
        raise ValueError("Index is incomplete")
    engine = Analyzer(db, meta["asof"])
    with db:
        contexts = {row[0] for row in db.execute("SELECT DISTINCT context_hash FROM analysis_done")}
        if contexts - {engine.context}:
            for table in ("reference", "signal", "finding", "analysis_done"):
                db.execute(f"DELETE FROM {table}")
        db.execute("INSERT OR REPLACE INTO run_metadata VALUES ('analysis_ready','0')")
    done = {r[0] for r in db.execute("SELECT revision FROM analysis_done WHERE context_hash=?", (engine.context,))}
    revisions = sorted(engine.revisions.keys() - done)
    print(f"Analyzing {len(revisions)}/{len(engine.revisions)} revisions", flush=True)
    if revisions:
        remaining = iter(revisions)
        completed = 0
        with ProcessPoolExecutor(max_workers=workers, initializer=init_analyzer,
                                 initargs=(db_path, meta["asof"])) as pool:
            while batch := list(islice(remaining, 16)):
                for result in pool.map(analyze_revision, batch):
                    engine.save_revision(result)
                completed += len(batch)
                if completed % 512 == 0:
                    print(f"Analyzed {completed}/{len(revisions)}", flush=True)
    with db:
        db.execute("INSERT OR REPLACE INTO run_metadata VALUES ('analysis_ready','1')")
        db.execute("INSERT OR REPLACE INTO run_metadata VALUES ('analysis_sha256',?)", (engine.context,))
    db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    analyze(args.db, args.workers)


if __name__ == "__main__":
    main()
