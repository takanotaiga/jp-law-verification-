"""Query complete stored findings by grade, class, law, revision or text."""
from pathlib import Path
import argparse
import json
import sqlite3

from .report import permalink


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--grade")
    parser.add_argument("--class", dest="kind")
    parser.add_argument("--law")
    parser.add_argument("--revision")
    parser.add_argument("--text")
    parser.add_argument("--id")
    parser.add_argument("--proved", action="store_true")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000 or args.offset < 0:
        parser.error("Limit must be 1–10000 and offset must be nonnegative")
    filters = [(field, user) for field, user in (("f.grade", args.grade), ("f.class", args.kind),
               ("r.law", args.law), ("f.revision", args.revision), ("f.id", args.id)) if user is not None]
    statements = [f"{field}=?" for field, _ in filters]
    values = [user for _, user in filters]
    if args.proved:
        statements.append("f.certificate<>''")
    if args.text:
        statements.append("(instr(r.title,?) OR instr(f.evidence,?) OR instr(s.text,?))")
        values.extend([args.text]*3)
    where = " WHERE " + " AND ".join(statements) if statements else ""
    query = """SELECT f.id,f.class,f.grade,f.revision,f.path,f.evidence,f.certificate,
               r.title,r.sha256,r.source,r.locator,s.text FROM finding f JOIN revision r ON r.id=f.revision
               LEFT JOIN sentence s ON s.revision=f.revision AND s.path=f.path""" + where + """
               ORDER BY f.grade,f.class,f.revision,f.path,f.id LIMIT ? OFFSET ?
    """
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        for identifier, kind, grade, rev, path, evidence, cert, title, sha, source, locator, sentence in db.execute(
            query, (*values,args.limit,args.offset)
        ):
            print(json.dumps({"id": identifier, "class": kind, "grade": grade, "revision": rev,
                              "path": path, "source_url": permalink(rev), "source_sha256": sha,
                              "source_type": source, "source_locator": locator,
                              "title": title, "certificate": cert or None, "evidence": json.loads(evidence),
                              "sentence": sentence}, ensure_ascii=False))


if __name__ == "__main__":
    main()
