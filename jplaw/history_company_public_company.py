"""Audit the two 2016 Fishery Act editions that cite the public-company definition."""
import argparse
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .dated_enactment import xml_record
from .history_cessation import catalog
from .history_company_electronic_notice import (
    AUTHORITY, FIRST_XML, H2, LAW, ORIGINAL, JST, physical_lines, read_house, rejected_asof,
)
from .history_lookup import date_candidates
from .legacy_egov import captures, capture_time
from .legacy_location import project, statute_path
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


DAY = "2016-06-19"
FISHERY = "324AC0000000267"
FISHERY_NUMBER = "昭和二十四年法律第二百六十七号"
COHORT = "ef6feb976854af99ad664c06e5852d15a72bbf0ebcb7ae6696d03c0b046cc5f4"
QUOTE = "平成十七年法律第八十六号）第二条第五号"
SENTENCE_PATH = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[2]/Article[10]/Paragraph[9]/ParagraphSentence[1]/Sentence[1]"
SOURCE_SPAN = (81, 100)
TARGET = ["1", "5"]
LEGACY = {"from": "20160613", "through": "20160620",
          "captures": [{"timestamp": t, "sha256": H2} for t in ("20160613005854", "20160620125304")]}
INTRODUCING = ("16220050726087.htm", "1418e20943c72fe9b1965319cb980cdd7097466b7e50c0e1c6334ef59289382b")
SOURCES = (
    (f"{FISHERY}_20160619_427AC1000000043", "e9f99a7048c8dc5f97ed0b9463079206dca3143d78ab4b181c80d7b60f95d2a3",
     ("18920150619043.htm", "d524828889167a8067310a1b5d8d8300dfb05abc88ac94d8da6ae94e1fda601d"),
     ("CA00010", "CB00012", "DA00017", "DA00020"), "第八十七条"),
    (f"{FISHERY}_20160619_428AC0000000024", "fa2dde025300d935d3893fd42ff9f9d88a2d3706fb18d474218d84d72f423fd5",
     ("19020160411024.htm", "f0e808515f61bcdb337239025c6666b2b014cdfe4f8c79daff965fac8c8c499b"),
     ("DA00186", "DB00190", "DA00171", "DA00175"), "第九十四条"),
)
NAMESPACE = "JPVerify.CompanyPublicCompanyHistory"


def numbered_target(article):
    if [row["address"] for row in article if len(row["address"]) == 1] != [["1"]]:
        raise ValueError("The archived definitions do not have a single paragraph")
    item, = [row for row in article if row["address"] == TARGET]
    return item


def published_exclusion(source, substitution):
    match = re.fullmatch(r"第十四条第九項中「([^」]+)」を「([^」]+)」に改める。", substitution)
    if not match:
        raise ValueError("The original Fishery Act substitution has a different scope")
    before, after = match.groups()
    expected = "公開会社（会社法（" + QUOTE + "に規定する公開会社をいう。以下同じ。）でない"
    if (before != "定款に株式の譲渡につき取締役会の承認を要する旨の定めがある" or after != expected
            or source.count(after + "ものに限る。") != 1 or f"株式会社にあつては、{after}" not in source):
        raise ValueError("The published public-company exclusion differs from the source text")
    return {"before": before, "after": after, "role": "explicit-exclusion-in-household-counting-clause"}


def historic_target(root, *, offline):
    document, public = read_house(root, ORIGINAL, offline=offline)
    section = document.section("CA00008", "CA00048")
    original = document.paragraphs[document.at("CA00013")]
    if original not in section or not original[1].startswith("五　公開会社　"):
        raise ValueError("The promulgated definition is outside Article 2 item 5")
    text = original[1][2:]
    raw, modern = xml_record(root, FIRST_XML, offline=offline)
    modern_item = numbered_target(xml_article(raw, "2"))
    bracketing = []
    for raw, source in captures(root, statute_path(LAW), LEGACY, offline=offline):
        placement = project(raw, AUTHORITY, ["2", "", ""])
        item = numbered_target(archive_article(placement, "2"))
        if item["label"] != "五" or len(item["anchors"]) != 1 or item["text"] != text:
            raise ValueError("The legacy item differs from the promulgated definition")
        local_day = capture_time(source["timestamp"]).astimezone(JST).date().isoformat()
        bracketing.append({"source": source, "date_jst": local_day, "item": item})
    before, after = bracketing
    if not before["date_jst"] < DAY < after["date_jst"] or modern_item["text"] != text:
        raise ValueError("The verified definition does not bracket the selected historical day")
    return {"definition": text, "original": {"source": public, "item": original},
            "later_comparison": {"source": modern, "item": modern_item}, "captures": bracketing,
            "historical_date_api": rejected_asof(root, DAY, offline=offline)}


def source_edition(root, spec, *, offline):
    revision, checksum, house, (start, stop, start_date, transition), affected = spec
    raw, source = xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
    item, = [row for row in xml_article(raw, "14") if row["address"] == ["9"]]
    left, right = SOURCE_SPAN
    if (source["date"] != DAY or source["law_number"] != FISHERY_NUMBER or item["sentences"] != [SENTENCE_PATH]
            or item["text"][left:right] != QUOTE):
        raise ValueError("The exact dated Fishery Act source or omitted-paragraph citation differs")
    document, publication = read_house(root, house, offline=offline)
    scope = document.section(start, stop)
    expected_heading = (f"第三条　漁業法（{FISHERY_NUMBER}）の一部を次のように改正する。" if affected == "第八十七条"
                        else "第五条　漁業法の一部を次のように改正する。")
    commencement = document.paragraphs[document.at(start_date)]
    application = document.paragraphs[document.at(transition)]
    if (scope[0][1] != expected_heading or not scope[1][1].startswith(affected)
            or any("第十四条第九項" in row[1] for row in scope)
            or (affected == "第八十七条" and "公布の日から起算して一年を経過した日" not in commencement[1])
            or (affected == "第九十四条" and "（平成二十七年法律第四十三号）の施行の日" not in commencement[1])
            or "なお従前の例による。" not in application[1]):
        raise ValueError("The enacted same-day amendment scope or timing differs")
    return {"source": source, "item": item, "reference": {"path": SENTENCE_PATH, "span": SOURCE_SPAN, "quote": QUOTE,
                                                         "address": ["2", "", "5"]},
            "publication": {"source": publication, "fishery_scope": scope, "affected_article": affected,
                            "commencement": commencement, "application": application}}


def evaluate(root, *, offline):
    law_histories = {}
    for law, checksum in ((FISHERY, "b78b23c3037607c9e72a347ac82c0677a5149f555abc3deee46d8c54678d5f3c"),
                          (LAW, "ce8650a54e8e57b8d61f197c7a7adbea3beddfa4297139455fdf54dce3918d63")):
        url = f"{API}/law_revisions/{law}?response_format=json"
        path = root / "api" / "history" / f"{law}.json"
        if not path.exists() and not offline:
            fetch(url, path)
        rows, observed_hash = catalog(root, law)
        selected = date_candidates(rows, date.fromisoformat(DAY))
        expected = [row[0] for row in SOURCES] if law == FISHERY else []
        if checksum != observed_hash or selected["latest_dated_candidates"] != expected:
            raise ValueError("The pinned source or target date catalogue differs")
        law_histories[law] = {"url": url, "sha256": observed_hash, "date_candidates": selected}
    source = [source_edition(root, spec, offline=offline) for spec in SOURCES]
    first, second = source
    if first["item"] != second["item"]:
        raise ValueError("The same-day Fishery Act editions disagree in the cited source paragraph")
    introduced, publication = read_house(root, INTRODUCING, offline=offline)
    heading, clause, *_ = introduced.section("CA16178", "CB16181")
    if heading[1] != f"第三百五十七条　漁業法（{FISHERY_NUMBER}）の一部を次のように改正する。" or clause[0] != "CA16179":
        raise ValueError("Original House source is not the Fishery Act consequential amendment")
    exclusion = published_exclusion(first["item"]["text"], physical_lines(clause[1]))
    return {"status": "same-source-paragraph-and-bracketed-numbered-target",
            "corpus_observation_sha256": COHORT, "date": DAY, "source_editions": source,
            "target": historic_target(root, offline=offline), "catalogues": law_histories,
            "published_exclusion": {"source": publication, "heading": heading, "directive": clause, **exclusion},
            "legal_applicability": "unverified",
            "limits": ["Both recorded Fishery Act editions preserve the same paragraph. A unique applicable edition for the whole statute is unverified.",
                       "The Company Act item is bracketed by matching archived displays, with no same-date target XML.",
                       "The exclusion is local to the printed household-counting clause. Fishery licence eligibility and particular facts are unverified."]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "kind": report["status"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    capture_text = lean_list(report["target"]["captures"], lambda row: lean_string(row["item"]["text"]))
    source_text = lean_list(report["source_editions"], lambda row: lean_string(row["item"]["text"]))
    definition = lean_string(report["target"]["definition"])
    original = lean_string(report["target"]["original"]["item"][1][2:])
    modern = lean_string(report["target"]["later_comparison"]["item"]["text"])
    edition_text = lean_string(report["source_editions"][0]["item"]["text"])
    lean = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192
def legacyDefinitions : List String := {capture_text}
def fisheryParagraphs : List String := {source_text}
theorem cert_{identifier} :
    legacyDefinitions = [{definition}, {definition}] ∧
    {definition} = {original} ∧ {definition} = {modern} ∧
    fisheryParagraphs = [{edition_text}, {edition_text}] :=
  ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_{identifier}
end {NAMESPACE}
"""
    return lean.encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, offline=args.offline)
    report = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(report).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((Path("evidence/history-company-public-company.json"), report),
             (Path("evidence/cases/CompanyPublicCompanyHistoryCertificates.lean"), lean),
             (Path("evidence/history-company-public-company-certificates.json"), manifest))
    if args.verify and any(path.read_bytes() != raw for path, raw in files):
        raise ValueError("The replay differs from the retained historical evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, raw in files:
            write_atomic(path, raw)
    print("Lean checked matching Fishery Act paragraphs and legacy public-company definitions without axioms")


if __name__ == "__main__":
    main()
