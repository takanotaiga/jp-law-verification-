"""Replay the published procedure for the sampled aviation registration case."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from subprocess import run
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .opposition_sample import anchor
from .source import digest, fetch, json_bytes, write_atomic


AVIATION = "327AC0000000231_20251201_507AC0000000055"
ORDINANCE = "504M60000800059_20240313_506M60000800019"
ORDINANCE_PATH = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[2]/Article[1]"
PDFS = [
    {"filename": "001977738.pdf", "title": "登録講習機関の登録等に関する取扱要領",
     "date": "2026-01-20", "sha256": "7554b184697f1ee5f9224e24574722257b4df7f04b1f62f02d54bf91bf40e070",
     "anchors": [
         (1, "表題", "登録講習機関の登録等に関する取扱要領"),
         (1, "改正日", "令和8年1月20日改正（国空無機第308240号）"),
         (1, "第2節(1)", "法第132条の70に規定する登録の要件等に適合する場合は、同条第３項各号に掲げる事項を登録講習機関登録簿に記載することにより登録講習機関として登録を行う。"),
         (2, "第2節(2)", "法第132条の70に規定する登録の要件及び省令第３条に規定する登録の手続に適合する場合"),
         (3, "第2節(4)④", "講師の条件への適合宣誓書（様式３）等"),
         (4, "第2節(4)⑥", "登録申請者の役員が法第132条の70第２項の規定に該当しないことを説明した書類（様式６）"),
     ]},
    {"filename": "001859642.pdf", "title": "登録講習機関の登録等の事務処理に関するガイドライン",
     "date": "2026-05-29", "sha256": "8eb109acf52a77e779c194d846b4dbaa98b0a01b7d01d104780c25f293c9c26c",
     "anchors": [
         (1, "表題", "登録講習機関の登録等の事務処理に関するガイドライン"),
         (1, "最終改定日", "令和８年５月２９日最終改定"),
         (4, "第5節(3)補足事項①", "役員が法第132条の70第２項の規定に該当しないことを"),
         (5, "第5節(3)補足事項①の続き", "説明した書類（取扱要領様式６）"),
         (5, "第5節(3)補足事項④", "講師の条件への適合宣誓書等"),
     ]},
]


def normalized(text):
    return re.sub(r"\s+", "", text)


def locate_pages(pages, specifications):
    hits = []
    for page, section, quote in specifications:
        if not 1 <= page <= len(pages):
            raise ValueError(f"The official PDF page is missing: p. {page}, {section}")
        plain = normalized(pages[page - 1])
        offset = plain.find(quote)
        if offset < 0 or plain.find(quote, offset + 1) >= 0:
            raise ValueError(f"Missing or ambiguous official PDF text: p. {page}, {section}, {quote}")
        hits.append({"pdf_page": page, "section": section, "normalized_span": [offset, offset + len(quote)],
                     "quote": quote, "normalized_page_sha256": sha256(plain.encode()).hexdigest()})
    return hits


def pdf_source(root, spec, *, offline):
    relative = Path("opposition-aviation") / spec["filename"]
    pdf = root / relative
    url = "https://www.mlit.go.jp/koku/content/" + spec["filename"]
    def validate(path):
        if digest(path) != spec["sha256"]:
            raise ValueError(f"The ministry PDF differs from the pinned version: {url}")
    if not pdf.is_file():
        if offline:
            raise FileNotFoundError(pdf)
        fetch(url, pdf, validate)
    validate(pdf)
    body = run(["pdftotext", "-enc", "UTF-8", "-layout", str(pdf), "-"], capture_output=True,
               text=True, encoding="utf-8", timeout=30, check=True).stdout
    spans = locate_pages(body.split("\f"), spec["anchors"])
    return {"title": spec["title"], "revision_date": spec["date"], "url": url, "sha256": spec["sha256"],
            "archive": relative.as_posix(), "spans": spans}


def ordinance_source(root, db, archive, asof):
    law = ORDINANCE.split("_", 1)[0]
    if db.execute("SELECT revision FROM inventory WHERE law=? AND asof=? AND status='CurrentEnforced' AND repeal='None'",
                  (law, asof)).fetchone() != (ORDINANCE,):
        raise ValueError("The relevant ministerial ordinance revision is not the one in force on the sample date")
    raw, checksum = source_bytes(root, archive, db, ORDINANCE)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    if nodes.get(ORDINANCE_PATH) != ("Article", "3", 0, 0, 0):
        raise ValueError("The original ordinance does not contain the reviewed article")
    quote_paths = [
        ("/Paragraph[2]/ParagraphSentence[1]/Sentence[1]", "前項の申請書には、次に掲げる書類を添付しなければならない。"),
        ("/Paragraph[2]/Item[6]/ItemSentence[1]/Sentence[1]",
         "その役員が法第百三十二条の七十第二項各号のいずれにも該当しない者であることを信じさせるに足る書類"),
    ]
    parts = [anchor(nodes, sentences, ORDINANCE_PATH + path, quote) for path, quote in quote_paths]
    source, locator = db.execute("SELECT source,locator FROM revision WHERE id=?", (ORDINANCE,)).fetchone()
    return {"revision": ORDINANCE, "sha256": checksum, "locator": locator, "source": source, "spans": parts,
            "url": f"https://laws.e-gov.go.jp/law/{law}/{ORDINANCE.split('_', 1)[1]}"}


def evaluate(root, db, sample_bytes, *, offline):
    sample = json.loads(sample_bytes)
    row, = [row for row in sample["review"] if row["revision"] == AVIATION and row["article_number"] == "132_70"]
    if row["class"] != "implicit-precedence-unresolved":
        raise ValueError("The follow-up must refer to the frozen source-only review grade")
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (meta.get("index_ready") != "1" or meta["asof"] != sample["asof"]
            or meta["bulk_sha256"] != sample["bulk_sha256"] or digest(root / "bulk.zip") != sample["bulk_sha256"]):
        raise ValueError("The official snapshot must match the sampled baseline")
    with ZipFile(root / "bulk.zip") as archive:
        ordinance = ordinance_source(root, db, archive, sample["asof"])
    publications = [pdf_source(root, spec, offline=offline) for spec in PDFS]
    if any(item["revision_date"] > sample["asof"] for item in publications):
        raise ValueError("A future publication cannot support this sample date")
    return {"asof": sample["asof"], "bulk_sha256": sample["bulk_sha256"],
            "sample_report_sha256": sha256(sample_bytes).hexdigest(), "sample_rank": row["sample_rank"],
            "act": {"revision": row["revision"], "article_path": row["article_path"], "source": row["source"]},
            "ordinance": ordinance, "ministry_publications": publications,
            "status": "published-procedure-checks-absence-of-officer-disqualification",
            "finding_ja": "国土交通省の公表手続は、講師の資格等の資料と別に、申請法人の役員が航空法第132条の70第2項に該当しないことを示す書類を求める。取扱要領は同条の登録要件と省令第3条の申請手続への適合を登録の条件とする。",
            "limitations": ["The ordinance and published ministry procedure establish stated documentation requirements, not the outcome of an actual application.",
                            "The materials support the agency's operational treatment; controlling legal interpretation under the statute and case law remains unverified.",
                            "The earlier 12-case article-only annotations are retained unchanged. No general inference about other registration regimes is made.",
                            "PDF offsets are Unicode code-point indices after removing whitespace from each pdftotext -layout page."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/opposition-probability-review.json"))
    parser.add_argument("--report", type=Path, default=Path("evidence/opposition-aviation-procedure.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report = evaluate(args.data, db, args.sample.read_bytes(), offline=args.offline)
    output = json_bytes(report)
    if args.verify:
        if args.report.read_bytes() != output:
            raise ValueError("The source-based procedure replay differs from the retained report")
    else:
        write_atomic(args.report, output)
    print(report["status"], len(report["ministry_publications"]), "official PDFs", flush=True)


if __name__ == "__main__":
    main()
