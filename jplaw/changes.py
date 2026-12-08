"""Inventory structural deltas and delegation leads without presuming legal priority."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import sqlite3


LOWER = {"CabinetOrder", "MinisterialOrdinance", "Rule", "ImperialOrder"}


def changes(db, output):
    editions = defaultdict(list)
    for rev, law, label in db.execute("SELECT id,law,label_date FROM revision ORDER BY law,label_date,id"):
        editions[law].append((rev, label))

    def article_map(rev):
        return {num: (path, bool(deleted or hidden)) for num, path, deleted, hidden in db.execute(
            "SELECT num,path,deleted,hidden FROM node WHERE revision=? AND kind='Article' AND quoted=0 "
            "AND scope='/Law[1]/LawBody[1]/MainProvision[1]' AND num<>'' ORDER BY path", (rev,))}

    with output.open("w", encoding="utf-8") as out:
        for law, revisions in editions.items():
            if len(revisions) < 2:
                continue
            old_rev, old_date = revisions[0]
            old = article_map(old_rev)
            for new_rev, new_date in revisions[1:]:
                new = article_map(new_rev)
                for num in sorted(old.keys() | new.keys()):
                    if num in old and num in new and old[num][1] == new[num][1]:
                        continue
                    row = {"law": law, "old_revision": old_rev, "new_revision": new_rev,
                           "ordered_by_distinct_date_label": old_date < new_date, "article": num,
                           "before": old.get(num), "after": new.get(num),
                           "assumption": "Adjacent available XML editions by revision label. Missing historical editions may intervene."}
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                old_rev, old_date, old = new_rev, new_date, new


def authority(db, output):
    query = """
    SELECT ref.revision,ref.path,ref.quote,ref.target_revision,ref.target_paths,s.text,
           source.kind,target.kind
    FROM reference AS ref
    JOIN revision AS source ON source.id=ref.revision
    JOIN revision AS target ON target.id=ref.target_revision
    JOIN sentence AS s ON s.revision=ref.revision AND s.path=ref.path
    WHERE source.law<>target.law AND ref.status IN ('address-resolved','law-identified')
      AND (s.text LIKE '%に基づ%' OR s.text LIKE '%に基き%' OR s.text LIKE '%の規定により%')
    ORDER BY ref.revision,ref.path,ref.start
    """
    with output.open("w", encoding="utf-8") as out:
        for rev, path, quote, target, targets, text, source_kind, target_kind in db.execute(query):
            if source_kind not in LOWER:
                continue
            row = {"revision": rev, "path": path, "quote": quote, "source_sentence": text,
                   "target_revision": target, "target_paths": json.loads(targets),
                   "source_kind": source_kind, "target_kind": target_kind,
                   "evidence": "Lexical enabling-language lead. Sufficiency and scope of delegation are unverified."}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")


def reference_regressions(db, output):
    editions = defaultdict(list)
    for rev, law, label in db.execute("SELECT id,law,label_date FROM revision ORDER BY law,label_date,id"):
        editions[law].append((rev, label))
    query = """
      SELECT new.path,new.start,new.end,new.quote,new.article,new.paragraph,new.item,
             old.target_paths,s.text
      FROM reference new
      JOIN reference old ON old.revision=? AND old.path=new.path AND old.start=new.start
      JOIN sentence s ON s.revision=new.revision AND s.path=new.path
      JOIN sentence p ON p.revision=old.revision AND p.path=old.path
      WHERE new.revision=? AND new.status='address-absent' AND old.status='address-resolved'
        AND new.target_revision=new.revision AND old.target_revision=old.revision
        AND new.quote=old.quote AND new.end=old.end AND s.text=p.text
        AND new.article=old.article AND new.paragraph=old.paragraph AND new.item=old.item
        AND new.target_scope='/Law[1]/LawBody[1]/MainProvision[1]'
      ORDER BY new.path,new.start
    """
    with output.open("w", encoding="utf-8") as out:
        for law, revisions in editions.items():
            for (old, old_date), (new, new_date) in zip(revisions,revisions[1:]):
                if old_date >= new_date:
                    continue
                for path, start, end, quote, a, p, i, targets, text in db.execute(query,(old,new)):
                    row = {"law": law, "old_revision": old, "new_revision": new, "path": path,
                           "quote": quote, "span": [start,end], "sentence": text,
                           "address": [a,p,i], "old_target_paths": json.loads(targets),
                           "evidence": "Candidate amendment regression. The same extracted local address "
                                       "resolves in the earlier available edition and is absent in the later index."}
                    out.write(json.dumps(row,ensure_ascii=False)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--out", type=Path, default=Path("data/derived"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        ready = db.execute("SELECT value FROM run_metadata WHERE key='analysis_ready'").fetchone()
        if ready != ("1",):
            raise ValueError("Analysis is incomplete")
        for name, action in (("revision-deltas", changes), ("authority-leads", authority),
                             ("reference-regressions", reference_regressions)):
            tmp = args.out / f"{name}.tmp"
            action(db, tmp)
            tmp.replace(args.out / f"{name}.jsonl")


if __name__ == "__main__":
    main()
