"""Export traceable findings and quantitative coverage from a completed run."""
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import quote
import argparse
import json
import sqlite3

from .source import json_bytes, write_atomic

RESOLVED = {"address-resolved", "address-range-resolved", "law-identified"}


def one(db, query, args=()):
    return db.execute(query, args).fetchone()[0]


def histogram(db, query):
    return dict(db.execute(query).fetchall())


def summarize(db, root, proofs):
    meta = histogram(db, "SELECT key,value FROM run_metadata")
    if meta.get("index_ready") != "1" or meta.get("analysis_ready") != "1":
        raise ValueError("Analysis is incomplete")
    history = Counter()
    history_errors = []
    history_ids = set()
    for path in (root / "api" / "history").glob("*.json"):
        try:
            data = json.loads(path.read_bytes())
            if data["law_info"]["law_id"] != path.stem:
                raise ValueError("Metadata has the wrong law ID")
            history.update({"laws": 1, "revision_records": len(data["revisions"])})
            history_ids.update(row["law_revision_id"] for row in data["revisions"])
        except (KeyError, OSError, ValueError) as exc:
            history_errors.append([path.name, str(exc)])
    indexed = {row[0] for row in db.execute("SELECT id FROM revision")}
    history["distinct_revision_ids"] = len(history_ids)
    history["indexed_revision_ids"] = len(history_ids & indexed)
    link_outcomes = histogram(db, "SELECT status,count(*) FROM reference GROUP BY status")
    findings = {}
    for grade, category, n, proved in db.execute(
        "SELECT grade,class,count(*),sum(certificate<>'') FROM finding GROUP BY grade,class"):
        findings.setdefault(grade, {})[category] = {"rows": n, "certificates": proved}
    missing = list(db.execute("SELECT law,revision,status FROM inventory "
                              "WHERE revision NOT IN (SELECT id FROM revision) ORDER BY law"))
    tags = Counter()
    for (tag_json,) in db.execute("SELECT tags FROM revision"):
        tags.update(json.loads(tag_json))
    proof_manifest = proofs / "manifest.json"
    proof_summary = {}
    if proof_manifest.exists():
        source = json.loads(proof_manifest.read_bytes())
        if source["analysis"] == meta["analysis_sha256"]:
            proof_summary = {k: v for k, v in source.items() if k not in {"modules", "deferred_title_only_ids"}}
            proof_summary["modules"] = len(source["modules"])
    inventory_count = one(db, "SELECT count(*) FROM inventory")
    return {
        "asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"],
        "index_ready": meta["index_ready"] == "1", "analysis_sha256": meta["analysis_sha256"],
        "sources": histogram(db, "SELECT source,count(*) FROM revision GROUP BY source"),
        "bulk_expected": int(meta["bulk_expected"]), "distinct_laws": one(db, "SELECT count(DISTINCT law) FROM revision"),
        "api_laws": inventory_count, "api_revision_missing": missing,
        "api_revision_states": histogram(db, "SELECT status,count(*) FROM inventory GROUP BY status"),
        "api_laws_without_history": [law for (law,) in db.execute("SELECT law FROM inventory ORDER BY law")
                                     if not (root / "api/history" / f"{law}.json").exists()],
        "history": dict(history), "history_errors": history_errors,
        "history_revisions_without_index": sorted(history_ids - indexed),
        "revisions_analyzed": one(db, "SELECT count(*) FROM analysis_done WHERE context_hash=?",
                                 (meta["analysis_sha256"],)),
        "node_counts": histogram(db, "SELECT kind,count(*) FROM node GROUP BY kind"),
        "element_counts": dict(tags),
        "sentences": one(db, "SELECT count(*) FROM sentence"),
        "active_unquoted_sentences": one(db, "SELECT count(*) FROM sentence WHERE active=1 AND quoted=0"),
        "reference_status_counts": link_outcomes,
        "reference_tokens": sum(link_outcomes.values()),
        "reference_resolved_tokens": sum(v for k, v in link_outcomes.items() if k in RESOLVED),
        "lexical_signal_counts": histogram(db, "SELECT class,count(*) FROM signal GROUP BY class"),
        "sentences_with_signals": one(db, "SELECT count(*) FROM (SELECT DISTINCT revision,path FROM signal)"),
        "semantic_interpretations_reviewed": 0,
        "findings": findings,
        "proofs": proof_summary,
        "invalid_reference_spans": one(db,
            "SELECT count(*) FROM reference r LEFT JOIN sentence s USING(revision,path) "
            "WHERE s.path IS NULL OR r.start<0 OR r.end>length(s.text) OR r.end<=r.start "
            "OR substr(s.text,r.start+1,r.end-r.start)<>r.quote"),
        "database_bytes": Path(db.execute("PRAGMA database_list").fetchone()[2]).stat().st_size,
    }


def permalink(rev):
    law, label = rev.split("_", 1)
    return f"https://laws.e-gov.go.jp/law/{quote(law)}/{quote(label)}"


def rows(db):
    sources = {rev: {"sha256": sha, "source_type": source, "locator": locator, "url": permalink(rev)}
               for rev, sha, source, locator in db.execute("SELECT id,sha256,source,locator FROM revision")}
    query = """SELECT f.id,f.class,f.grade,f.revision,f.path,f.evidence,f.certificate,
                      r.title,r.sha256,r.source,r.locator,s.text
               FROM finding f JOIN revision r ON r.id=f.revision
               LEFT JOIN sentence s ON s.revision=f.revision AND s.path=f.path
               ORDER BY f.grade,f.class,f.revision,f.path,f.id"""
    for identifier, kind, grade, rev, path, evidence, cert, title, digest, source, locator, text in db.execute(query):
        evidence = json.loads(evidence)
        target_source = sources.get(evidence.get("target_revision"))
        yield {"id": identifier, "class": kind, "grade": grade, "revision": rev, "path": path,
               "evidence": evidence, "target_source": target_source, "certificate": cert or None, "title": title,
               "source_sha256": digest, "source_type": source, "source_locator": locator,
               "source_url": permalink(rev), "sentence": text}


def export(db, dest, metrics):
    dest.mkdir(parents=True, exist_ok=True)
    lines = [
        "<!doctype html><html lang='en'><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'><title>Japanese law verification</title>",
        """<style>
        body{font:16px/1.55 system-ui,sans-serif;max-width:1100px;margin:38px auto;padding:0 18px;color:#172729}
        h1,h2{line-height:1.2} table{width:100%;border-collapse:collapse} th,td{text-align:left;vertical-align:top;
        padding:9px;border-bottom:1px solid #d4dfdb} th{color:#255a50} pre{white-space:pre-wrap;overflow-wrap:anywhere}
        input{font:inherit;padding:8px;width:min(560px,90%);border:1px solid #567d72;border-radius:3px}
        small{overflow-wrap:anywhere} summary{cursor:pointer}
        </style>""",
        "<h1>Japanese law verification</h1>",
        f"<p>e-Gov snapshot {escape(metrics['asof'])} · {metrics['revisions_analyzed']:,} revisions "
        f"· {metrics['reference_tokens']:,} extracted citation tokens</p>",
        "<p>Display includes up to 200 findings per grade and class. "
        "Refer to the grade and assumptions for each finding. A Lean certificate proves the encoded proposition.</p>",
        "<p><a href='findings.jsonl'>Full findings export</a> · <a href='metrics.json'>Coverage and counts</a></p>",
        "<label>Filter findings <input type='search' id='filter' placeholder='Law title, revision, class, or Japanese wording'></label>",
        "<p id='count' aria-live='polite'></p>",
        "<table><thead><tr><th>Class and grade</th><th>Law and source</th><th>Evidence</th></tr></thead><tbody>",
    ]
    displayed = Counter()
    with (dest / "findings.jsonl.tmp").open("w", encoding="utf-8") as out:
        for row in rows(db):
            out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            group = (row["grade"], row["class"])
            if displayed[group] >= 200:
                continue
            displayed[group] += 1
            detail = escape(json.dumps(row["evidence"], ensure_ascii=False, indent=2))
            sentence = escape(row["sentence"] or "")
            proof = escape(row["certificate"] or "—")
            lines.append(f"<tr><td>{escape(row['class'])}<br><small>{escape(row['grade'])}</small></td>"
                         f"<td><a href='{escape(row['source_url'])}'>{escape(row['title'])}</a>"
                         f"<br><small>{escape(row['revision'])}</small></td>"
                         f"<td><details><summary>Source location and evidence</summary><p lang='ja'>{sentence}</p>"
                         f"<small>{escape(row['path'])}</small><pre>{detail}</pre>"
                         f"<small>Certificate {proof}</small></details></td></tr>")
    (dest / "findings.jsonl.tmp").replace(dest / "findings.jsonl")
    lines.append("""</tbody></table><script>
    const input = document.querySelector('#filter');
    const rows = [...document.querySelectorAll('tbody tr')].map(row => [row,row.textContent.toLowerCase()]);
    function apply(){const q=input.value.trim().toLowerCase();let n=0;
    for(const [row,text] of rows){row.hidden=!text.includes(q); if(!row.hidden)n++;}
    document.querySelector('#count').textContent=n.toLocaleString()+' findings';}
    input.addEventListener('input',apply);apply();
    </script></html>""")
    write_atomic(dest / "findings.html", "\n".join(lines).encode())
    write_atomic(dest / "metrics.json", json_bytes(metrics))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--proofs", type=Path, default=Path("data/certificates"))
    parser.add_argument("--out", type=Path, default=Path("evidence"))
    args = parser.parse_args()
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        metrics = summarize(db, args.data, args.proofs)
        export(db, args.out, metrics)
    print(f"Exported {sum(m['rows'] for group in metrics['findings'].values() for m in group.values())} findings")
    if metrics["invalid_reference_spans"]:
        raise SystemExit("Invalid source spans")


if __name__ == "__main__":
    main()
