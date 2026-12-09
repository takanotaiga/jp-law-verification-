"""Screen the complete indexed corpus for selected currency fraction clauses."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .source import digest, json_bytes, write_atomic


RATE = ("外国貨幣換算率", "外國貨幣換算率")
CURRENCY = ("通貨", "貨幣")
FRACTION = ("端数", "端數")
MINIMUM_UNIT = re.compile(r"(?:最低|最小|最少)単位[にニ]満(?:たない|たざる|タナイ|タザル)")
PAYMENT_FLOOR = re.compile(
    r"(?:端[数數]ヲ切捨テテ当該手数料ヲ納付スルモノトス|端[数數]を切り捨てて当該手数料を納めるものとする|端[数數]は切り捨てるものとする)"
)
PERMITTED_FLOOR = re.compile(r"端[数數]を切り捨てて当該給与を支給することができる")
ROUND_RATE = re.compile(r"当該平均値に一円未満の端[数數]があるときは、その端[数數]を四捨五入して得た値")


def wording_cues(text):
    cues = []
    if any(term in text for term in RATE):
        cues.append("exchange-rate-mention")
    if any(term in text for term in CURRENCY) and any(term in text for term in FRACTION):
        cues.append("currency-and-fraction")
    return cues


def rounding_cue(text):
    if MINIMUM_UNIT.search(text):
        if PERMITTED_FLOOR.search(text):
            return "permitted-salary-truncation"
        if PAYMENT_FLOOR.search(text):
            return "required-fee-truncation"
    if ROUND_RATE.search(text):
        return "nearest-yen-rounding-of-rate-average"
    return "unclassified"


def locate_candidates(db):
    predicates = ["(" + " OR ".join("instr(s.text, ?) > 0" for _ in terms) + ")"
                  for terms in (RATE, CURRENCY, FRACTION)]
    rate, currency, fraction = predicates
    return db.execute(
        "SELECT r.law,r.title,r.source,r.locator,r.sha256,s.revision,s.path,s.owner,s.article,s.paragraph,s.text "
        "FROM sentence AS s JOIN revision AS r ON r.id=s.revision "
        f"WHERE s.active=1 AND s.quoted=0 AND ({rate} OR ({currency} AND {fraction})) "
        "ORDER BY s.revision,s.path",
        (*RATE, *CURRENCY, *FRACTION),
    )


def audit_candidates(root, candidates, source_metadata):
    audited = {}
    pending = defaultdict(list)
    for row in candidates:
        pending[row["revision"]].append(row)
    with ZipFile(root / "bulk.zip") as archive:
        for revision, rows in pending.items():
            source, locator, expected = source_metadata[revision]
            if source == "bulk":
                raw = archive.read(locator)
            elif source == "api":
                raw = (root / "api" / "text" / f"{revision}.xml").read_bytes()
            else:
                raise ValueError(f"Unrecognized law source for {revision}")
            if sha256(raw).hexdigest() != expected:
                raise ValueError(f"Source digest mismatch for {revision}")
            _, nodes, text = independent(raw, extra_kinds={"Sentence"})
            for row in rows:
                targets = [row, *row["paragraph_context"]]
                for ref in targets:
                    node = nodes.get(ref["path"])
                    if not node or any(node[2:]) or text.get(ref["path"]) != ref["text"]:
                        raise ValueError(f"Independent source text or flags differ: {revision} {ref['path']}")
            audited[revision] = {"raw_sha256": expected, "source": source, "locator": locator}
    return audited


def run(root, database):
    candidates, source_metadata = [], {}
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        meta = dict(db.execute("SELECT key,value FROM run_metadata"))
        if meta.get("index_ready") != "1" or meta.get("analysis_ready") != "1":
            raise ValueError("A completed full corpus index is required")
        total_revisions, = db.execute("SELECT count(*) FROM revision").fetchone()
        if total_revisions != int(meta["expected_revisions"]):
            raise ValueError("Full corpus revision count differs from the ingest manifest")
        total_sentences, = db.execute("SELECT count(*) FROM sentence WHERE active=1 AND quoted=0").fetchone()
        for law, title, source, locator, checksum, revision, path, owner, article, paragraph, text in locate_candidates(db):
            signals = wording_cues(text)
            if not signals:
                raise ValueError("SQL and independent Python cues differ")
            rounding = rounding_cue(text)
            context = []
            if rounding != "unclassified":
                context = [{"path": p, "text": t} for p, t in db.execute(
                    "SELECT path,text FROM sentence WHERE revision=? AND owner=? AND path<>? AND active=1 AND quoted=0 ORDER BY path",
                    (revision, owner, path))]
            source_metadata[revision] = (source, locator, checksum)
            candidates.append({"law": law, "title": title, "revision": revision, "path": path, "address": [article, paragraph],
                               "text": text, "wording_cues": signals, "rounding_cue": rounding, "paragraph_context": context})
    if digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The downloaded e-Gov bundle differs from the indexed corpus")
    audited = audit_candidates(root, candidates, source_metadata)
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "analysis_sha256": meta["analysis_sha256"],
            "indexed_revisions": total_revisions, "active_unquoted_sentences": total_sentences,
            "candidate_sentences": len(candidates), "source_revisions": audited,
            "wording_counts": dict(Counter(cue for candidate in candidates for cue in candidate["wording_cues"])),
            "rounding_counts": dict(Counter(candidate["rounding_cue"] for candidate in candidates)),
            "candidates": candidates,
            "limitations": ["lexical screening does not establish exhaustive semantic coverage or legal applicability",
                            "required fee truncation and permitted salary truncation have different modalities",
                            "intermediate exchange-rate rounding has a different operand from final payment rounding",
                            "the amount of any real payment and its ruling legal edition are unverified"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = run(args.data, args.db)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Currency clause census does not match the archived report")
    else:
        write_atomic(args.output, raw)
    print(result["active_unquoted_sentences"], "active unquoted sentences", result["candidate_sentences"],
          "candidates", result["rounding_counts"])


if __name__ == "__main__":
    main()
