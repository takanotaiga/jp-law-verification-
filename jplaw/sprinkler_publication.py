"""Reproduce the published origin and cross-provision scope of the wax test table."""
import argparse
from pathlib import Path
import re
import subprocess

from .audit import independent
from .dated_enactment import xml_record
from .source import digest, fetch, json_bytes, write_atomic
from .sprinkler_temperature import SPEC, projection


PDF_ORIGIN = "https://www.fdma.go.jp/pressrelease/houdou/items/"
PUBLICATIONS = {
    "draft": ("250404_yobou_1.pdf", "2e1d88577134c58b96435a0a23eb5ece8faffec65dd2929424099fdd5b970849", 14, 15, 10),
    "promulgation": ("250730_yobou_1.pdf", "cfbfd551016ac317eb091b903439c19634ef0f762b29c5ebd3793bb59c5b345c", 11, 12, 7),
}
EARLIER = (
    {"revision": "340M50000008002_20081226_420M60000008157", "sha256": "0e1e6061bc0b3366b5a9fa4231ba4bcc4c68616a7bdad91b8239d34ee7561d27"},
    {"revision": "340M50000008002_20190701_501M60000008019", "sha256": "089f9894a059163bf126b276736f39bfcfd258210a7bb33bf2ba1a74efdf1635"},
)
INSTALLATION = {"revision": "336M50000008006_20260626_508M60000008081", "sha256": "6ff42f9d479fd62252a8f6e7e68774004cd8e6643c113c4a881766cc6ef3ab86"}
MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
DIRECT_ARTICLE = re.compile(re.escape(MAIN) + r"/Article\[[1-9]\d*\]")
NOTATION = "標示温度の表示を既定色に限らず、数字等で表示する方法も採用する。"
WAX = "ワックスによるコーティングを施したヘッド"


def pdf_record(root, filename, checksum, *, offline):
    path = root / "sprinkler-publication" / filename
    url = PDF_ORIGIN + filename
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(url, path)
    if digest(path) != checksum:
        raise ValueError(f"Official PDF changed: {url}")
    extracted = subprocess.run(["pdftotext", "-layout", str(path), "-"], check=True, stdout=subprocess.PIPE).stdout
    return extracted.decode().split("\f"), {"url": url, "sha256": checksum, "archive": path.relative_to(root).as_posix()}


def pdf_rows(page):
    lines = page.splitlines()
    start, = [i + 1 for i, line in enumerate(lines) if "".join(line.split()) == "標示温度の区分試験温度"]
    end, = [i for i, line in enumerate(lines) if i >= start and line.startswith("二 前号の試験後")]
    return [re.split(r" {2,}", line.strip()) for line in lines[start:end] if line.strip()]


def publication(pages, title_page, table_page, summary_page, expected):
    change = "".join(pages[title_page - 1].split())
    if f"第五条の二{WAX}（第一号において「ワックスヘッ［新設］" not in change:
        raise ValueError("The numbered wax-head provision is not displayed as added")
    projection = pdf_rows(pages[table_page - 1])
    if projection != expected:
        raise ValueError("The printed wax test rows differ from current consolidated XML")
    if NOTATION not in "".join(pages[summary_page - 1].split()):
        raise ValueError("The marking-notation summary differs")
    return {"new_article": "5_2", "article_page": title_page, "table_page": table_page,
            "marking_summary_page": summary_page, "marking_summary": NOTATION, "rows": projection}


def run(root, *, offline):
    latest, latest_source = xml_record(root, SPEC, offline=offline)
    current = projection(latest)
    expected = [[r["selector"]["text"], r["value"]["text"]] for r in current["wax_table"]]
    releases = {}
    for name, (filename, checksum, title_page, table_page, summary_page) in PUBLICATIONS.items():
        pages, record = pdf_record(root, filename, checksum, offline=offline)
        releases[name] = {"source": record, **publication(pages, title_page, table_page, summary_page, expected)}
    earlier = []
    for spec in EARLIER:
        raw, source = xml_record(root, spec, offline=offline)
        _, nodes, sentences = independent(raw)
        numbers = [node[1] for path, node in nodes.items() if node[0] == "Article" and DIRECT_ARTICLE.fullmatch(path)]
        if "5_2" in numbers or any(WAX in sentence for sentence in sentences.values()):
            raise ValueError("An older wax-head provision requires primary source review")
        earlier.append({"source": source, "main_article_numbers": numbers, "wax_rule_present": False})
    install, install_source = xml_record(root, INSTALLATION, offline=offline)
    _, nodes, sentences = independent(install)
    path, = [p for p, s in sentences.items() if s == "閉鎖型スプリンクラーヘッドは、その取り付ける場所の正常時における最高周囲温度に応じて次の表で定める標示温度を有するものを設けること。"]
    item = path.split("/ItemSentence[")[0]
    article = item.split("/Paragraph[")[0]
    if nodes[item] != ("Item", "7", 0, 0, 0) or nodes[article] != ("Article", "14", 0, 0, 0):
        raise ValueError("The installation provision address has changed")
    table = item + "/TableStruct[1]/Table[1]"
    install_cells = [{"path": p, "text": s} for p, s in sentences.items() if p.startswith(table + "/TableRow[")]
    if [r["text"] for r in install_cells] != ["取り付ける場所の最高周囲温度", "標示温度", "三十九度未満", "七十九度未満",
                                              "三十九度以上六十四度未満", "七十九度以上百二十一度未満", "六十四度以上百六度未満",
                                              "百二十一度以上百六十二度未満", "百六度以上", "百六十二度以上"]:
        raise ValueError("The complete comparative installation table differs")
    return {"current_xml": latest_source, "current_printed_articles": current["printed_articles"],
            "earlier_xml": earlier, "publications": releases,
            "installation_rule": {"source": install_source, "article": "14", "paragraph": "1", "item": "7",
                                  "source_path": path, "source_text": sentences[path], "table_cells": install_cells},
            "status": "wax-table-new-in-2025-fractional-mark-admissibility-unverified",
            "limitations": ["the installation conditions concern allowed placements and do not establish type approval",
                            "a numerical marking method does not establish permitted resolution or rounding",
                            "the drafting and promulgation PDFs show identical adjacent endpoints"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = json_bytes(run(args.data, offline=args.offline))
    if args.verify:
        if args.report.read_bytes() != result:
            raise ValueError("Sprinkler publication evidence differs")
    else:
        write_atomic(args.report, result)
    print("Two official publications and three equipment-rule revisions agree on the introduction of the table")


if __name__ == "__main__":
    main()
