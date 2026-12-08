"""Rebuildable, revision-level SQLite projection of preserved official XML."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import islice
from pathlib import Path
import argparse
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile

from .source import REVISION, api_law, digest, manifest

STRUCTURES = frozenset(("MainProvision", "SupplProvision", "Preamble", "Part", "Chapter", "Section",
                        "Subsection", "Division", "Article", "Paragraph", "Item",
                        *(f"Subitem{i}" for i in range(1, 11))))
TITLE_TAG = {"SupplProvision": "SupplProvisionLabel", "Paragraph": "ParagraphNum"}
INGEST_VERSION = "2"
ARCHIVE = None


def database(path):
    db = sqlite3.connect(path, timeout=60)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript(Path(__file__).with_name("schema.sql").read_text())
    return db


def visible(node):
    """Retain the base spelling and inline text with pronunciation omitted."""
    parts = [node.text or ""]
    for child in node:
        if child.tag != "Rt":
            parts.append(visible(child))
        parts.append(child.tail or "")
    return "".join(parts)


def text_of(node, selector):
    child = node.find(selector)
    return visible(child) if child is not None else ""


def parse(raw, revision_id, source, locator, metadata):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in law XML")
    law = api_law(raw, revision_id) if source == "api" else ET.fromstring(raw)
    if law.tag != "Law" or len(law.findall("LawBody")) != 1:
        raise ValueError("Expected one LawBody in Law")
    identifier = REVISION.fullmatch(revision_id)
    if identifier is None:
        raise ValueError("Invalid revision ID")
    tags = Counter()
    nodes, sentences = [], []

    def walk(element, path, owner, scope, article, paragraph, item, deleted, hidden, quoted):
        tag = element.tag
        tags[tag] += 1
        number = element.get("Num", "")
        deleted = deleted or element.get("Delete") in {"true", "1"}
        hidden = hidden or element.get("Hide") in {"true", "1"}
        quoted = quoted or tag in {"AmendProvision", "NewProvision"}
        if tag in {"MainProvision", "Preamble", "SupplProvision"} or (
            tag.startswith(("Appdx", "SupplProvisionAppdx")) and scope == ""
        ):
            scope = path
            article = paragraph = item = ""
        if tag == "Article":
            article, paragraph, item = number, "", ""
        if tag == "Paragraph":
            paragraph, item = number, ""
        if tag == "Item":
            item = number
        if tag in STRUCTURES or tag.startswith(("Appdx", "SupplProvisionAppdx")):
            parent, owner = owner, path
            title = text_of(element, TITLE_TAG.get(tag, tag + "Title"))
            nodes.append((revision_id, path, parent, scope, tag, number, title,
                          int(deleted), int(hidden), int(quoted), article, paragraph))
        if tag == "Sentence":
            sentences.append((revision_id, path, owner, scope, article, paragraph, item,
                              int(not deleted and not hidden), int(quoted), visible(element)))
        counts = Counter()
        for child in element:
            counts[child.tag] += 1
            walk(child, f"{path}/{child.tag}[{counts[child.tag]}]", owner, scope,
                 article, paragraph, item, deleted, hidden, quoted)

    walk(law, "/Law[1]", "", "", "", "", "", False, False, False)
    header = (revision_id, *identifier.groups(), law.get("LawType", ""), text_of(law, "LawNum"),
              text_of(law, "LawBody/LawTitle"), law.find("LawBody").find("LawTitle").get("Abbrev", "")
              if law.find("LawBody/LawTitle") is not None else "", source, locator,
              sha256(raw).hexdigest(), json.dumps(metadata, ensure_ascii=False),
              json.dumps(tags, ensure_ascii=False), sum(tags.values()))
    return header, nodes, sentences


def init_worker(archive_path):
    global ARCHIVE
    ARCHIVE = zipfile.ZipFile(archive_path)


def work(task):
    revision, source, locator, metadata, path = task
    try:
        raw = ARCHIVE.read(locator) if source == "bulk" else Path(path).read_bytes()
        return revision, parse(raw, revision, source, locator, metadata), ""
    except (OSError, ET.ParseError, ValueError, zipfile.BadZipFile) as exc:
        return revision, None, str(exc)


def build(root, db_path, asof, workers):
    bulk = root / "bulk.zip"
    bulk_hash = digest(bulk)
    with zipfile.ZipFile(bulk) as archive:
        members, metadata = manifest(archive)
    inventory_file = root / "api" / asof / "inventory.json"
    inventory = json.loads(inventory_file.read_bytes()) if inventory_file.exists() else {}
    api_by_revision = {r["revision_info"]["law_revision_id"]: r for r in inventory.values()}
    tasks = [(rev, "bulk", name, metadata[rev], "") for rev, name in sorted(members.items())]
    for revision in sorted(api_by_revision.keys() - members.keys()):
        path = root / "api" / "text" / f"{revision}.xml"
        if path.exists():
            locator = f"/law_data/{revision}?response_format=xml"
            tasks.append((revision, "api", locator, api_by_revision[revision], str(path)))
    db = database(db_path)
    prior = dict(db.execute("SELECT key,value FROM run_metadata"))
    if prior.get("ingest_version", INGEST_VERSION) != INGEST_VERSION:
        raise ValueError("Index format changed. Use a fresh database path.")
    existing = {r[0]: (r[1], r[2]) for r in db.execute("SELECT id,source,sha256 FROM revision")}
    expected = {task[0] for task in tasks}
    pending = []
    for task in tasks:
        revision, source, _, _, path = task
        previous = existing.get(revision)
        current = previous and previous[0] == source
        if current and source == "bulk":
            current = prior.get("bulk_sha256") == bulk_hash
        elif current:
            current = digest(Path(path)) == previous[1]
        if not current:
            pending.append(task)
    with db:
        db.execute("DELETE FROM inventory")
        db.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?)",
                       ((law, r["revision_info"]["law_revision_id"], asof,
                         r["revision_info"]["current_revision_status"],
                         r["revision_info"]["repeal_status"], json.dumps(r, ensure_ascii=False))
                        for law, r in inventory.items()))
        stale = [(rev,) for rev in existing.keys() - expected]
        db.executemany("DELETE FROM revision WHERE id=?", stale)
        db.executemany("DELETE FROM ingestion_error WHERE id=?", stale)
        if pending or stale or prior.get("asof") != asof:
            db.execute("INSERT OR REPLACE INTO run_metadata VALUES ('analysis_ready','0')")
        db.executemany("INSERT OR REPLACE INTO run_metadata VALUES (?,?)",
                       (("asof", asof), ("ingest_version", INGEST_VERSION),
                        ("expected_revisions", str(len(tasks))),
                        ("bulk_expected", str(len(members))), ("index_ready", "0")))
    print(f"Expected {len(tasks)} revisions. Parsing {len(pending)}.", flush=True)
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker, initargs=(bulk,)) as pool:
        remaining = iter(pending)
        done = 0
        while batch := list(islice(remaining, 16)):
            for revision, parsed, error in pool.map(work, batch):
                with db:
                    db.execute("DELETE FROM revision WHERE id=?", (revision,))
                    if parsed is None:
                        db.execute("INSERT OR REPLACE INTO ingestion_error VALUES (?,?)", (revision, error))
                        continue
                    row, nodes, sentences = parsed
                    db.execute("INSERT INTO revision VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
                    db.executemany("INSERT INTO node VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", nodes)
                    db.executemany("INSERT INTO sentence VALUES (?,?,?,?,?,?,?,?,?,?)", sentences)
                    db.execute("DELETE FROM ingestion_error WHERE id=?", (revision,))
            done += len(batch)
            if done % 512 == 0:
                print(f"Indexed attempts: {done}/{len(pending)}", flush=True)
    good = db.execute("SELECT count(*) FROM revision").fetchone()[0]
    with db:
        db.executemany("INSERT OR REPLACE INTO run_metadata VALUES (?,?)",
                       (("bulk_sha256", bulk_hash), ("index_ready", str(int(good == len(tasks))))))
    db.close()
    print(f"Indexed {good}/{len(tasks)} revisions", flush=True)
    return good != len(tasks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--asof", required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    raise SystemExit(build(args.data, args.db, args.asof, args.workers))


if __name__ == "__main__":
    main()
