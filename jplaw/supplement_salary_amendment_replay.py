"""Replay published edits to the 2004 salary Act's supplementary paragraphs."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, number
from .counted_reference_index import source_bytes
from .counted_supplement_1962 import text_variation
from .counted_supplement_paragraph_publication import published
from .enactment_replay import replay, revision_day
from .enactments import house_document
from .ndl_history import announcement_date, law_number_key
from .source import json_bytes, write_atomic


AMENDMENT = "平成16年法律第146号"
TITLE = "特別職の職員の給与に関する法律等の一部を改正する法律"
TARGET = f"{TITLE}（平成十六年法律第百四十六号）の一部を次のように改正する。"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
SOURCES = (
    (114, "16320051107114.htm", "f17c862529a3e3576a49e441b4344d99fa0a6b4e2f229e22b903e58473f1e31a"),
    (115, "16320051107115.htm", "4ece7d6ae0f744c497fa5c704879edb463fbb197c73bdcb66c19243a1adbbced"),
    (96, "18120121126096.htm", "0adf61c89a0741cddd6e62c1dd6e9aa0a0893d7813c3f10faf2040d4147a3bb2"),
)
REPLACE = r"「([^」]+)」を「([^」]+)」に"
FY_DATE = rf"平成{NUM}年{NUM}月{NUM}日"
DEFAULT_MONTH = "公布の日の属する月の翌月の初日（公布の日が月の初日であるときは、その日）"


def read_enactment(root, identity, filename, checksum, *, offline):
    document, metadata = house_document(root, HOUSE + filename, expected=checksum, offline=offline, expanded_layout=True)
    heading = document.paragraphs[0][1]
    printed = re.fullmatch(rf"法律第({NUM})号?（平({NUM})・({NUM})・({NUM})）", heading)
    if printed is None or int(number(printed[1])) != identity:
        raise ValueError("House publication heading does not bind the numbered law")
    era_year, month, day = map(lambda n: int(number(n)), printed.groups()[1:])
    promulgated = date(1988 + era_year, month, day)
    return document, {**metadata, "printed_heading": heading, "promulgated": promulgated.isoformat()}, promulgated


def instruction(text):
    match = re.fullmatch(rf"附則第({NUM})項中((?:{REPLACE})(?:、{REPLACE})*)改める。", text)
    if match:
        return int(number(match[1])), re.findall(REPLACE, match[2])
    deletion = re.fullmatch(rf"附則第({NUM})項中「([^」]+)」を削る。", text)
    if deletion:
        return int(number(deletion[1])), [(deletion[2], "")]
    raise ValueError("Unsupported amendment instruction")


def commencement_114(text, promulgated):
    clause = re.fullmatch(
        rf"第一条　この法律は、{re.escape(DEFAULT_MONTH)}から施行する。"
        rf"ただし、第二条、第四条及び第六条並びに附則第三条から第六条まで及び第八条の規定は、({FY_DATE})から施行する。",
        text)
    if not clause:
        raise ValueError("Unsupported 2005 Act 114 commencement provision")
    next_month = promulgated.month % 12 + 1
    general = promulgated if promulgated.day == 1 else date(promulgated.year + (next_month == 1), next_month, 1)
    return {5: general.isoformat(), 6: announcement_date(clause[1])}


def fixed_commencement(text):
    match = re.fullmatch(rf"第一条　この法律は、({FY_DATE})から施行する。", text)
    if match is None:
        raise ValueError("Unsupported fixed commencement clause")
    return announcement_date(match[1])


def supplementary_exceptions(lines):
    articles = set()
    for _, text in lines:
        scope = text.split("　", 2)[1]
        if scope.startswith("附則"):
            supplement = scope.removeprefix("附則")
        else:
            _, marker, supplement = scope.rpartition("並びに附則")
            if not marker:
                continue
        for first, last in re.findall(rf"第({NUM})条(?:から第({NUM})条まで)?", supplement):
            begin = int(number(first))
            end = int(number(last)) if last else begin
            articles.update(range(begin, end + 1))
    return articles


def amendment_stages(root, *, offline):
    loaded = [read_enactment(root, *spec, offline=offline) for spec in SOURCES]
    (salary, _, promulgated), (retirement, _, _), (rebalance, _, _) = loaded
    clause_114 = salary.paragraphs[salary.at("DA00036")][1]
    dates_114 = commencement_114(clause_114, promulgated)
    clause_115 = retirement.paragraphs[retirement.at("DA00085")][1]
    first_96 = rebalance.at("DA00505")
    clauses_96 = rebalance.paragraphs[first_96:first_96 + 7]
    initial, proviso = clauses_96[0][1].split("ただし、", 1)
    exceptions = supplementary_exceptions(clauses_96[1:])
    if (proviso != "次の各号に掲げる規定は、当該各号に定める日から施行する。"
            or [anchor for anchor, _ in clauses_96] != [f"DA{i:05}" for i in range(505, 512)]
            or not rebalance.paragraphs[first_96 + 7][1].startswith("（")
            or exceptions != {5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20}):
        raise ValueError("The specified commencement exceptions require an independent Article 12 scope review")
    schedules = [(0, 5, "main", "CA00028", ("CA00029", "CA00030"), (2, 3), dates_114[5], "general-next-month",
                  [["DA00036", clause_114]]),
                 (0, 6, "main", "CA00031", ("CA00032", "CA00033"), (2, 3), dates_114[6], "express-main-article-exception",
                  [["DA00036", clause_114]]),
                 (1, 11, "supplement", "DA00140", ("DA00141",), (4,), fixed_commencement(clause_115), "general-fixed",
                  [["DA00085", clause_115]]),
                 (2, 12, "supplement", "DA00535", ("DA00536",), (4,), fixed_commencement(initial), "general-fixed",
                  clauses_96)]
    result, patches = [], {}
    for index, article, scope, heading, anchors, expected, first_day, basis, dates in schedules:
        document, source, _ = loaded[index]
        position = document.at(heading)
        block = document.paragraphs[position:position + 1 + len(anchors)]
        target = re.fullmatch(rf"第({NUM})条　{re.escape(TARGET)}", block[0][1])
        if (target is None or int(number(target[1])) != article
                or tuple(anchor for anchor, _ in block[1:]) != anchors or not heading.startswith("CA" if scope == "main" else "DA")):
            raise ValueError("A numbered amendment block or its target law differs")
        instructions = [instruction(text) for _, text in block[1:]]
        if tuple(n for n, _ in instructions) != expected:
            raise ValueError("A published instruction modifies a different supplementary paragraph")
        key = f"{source['printed_heading']} {scope} {article}"
        patches[key] = [((n,), before, after) for n, changes in instructions for before, after in changes]
        result.append({"id": key, "publication": source, "article": article, "scope": scope, "published_block": block,
                       "commencement_date": first_day, "commencement_basis": basis, "published_commencement": dates,
                       "target_paragraphs": list(expected)})
    result[-1]["excepted_supplementary_articles"] = sorted(exceptions)
    if [row["commencement_date"] for row in result] != sorted(row["commencement_date"] for row in result):
        raise ValueError("Amendment stages are not ordered by their clause-level commencement dates")
    return result, patches


def evaluate(root, db, config, baseline, receipt, *, offline):
    parents = json.loads(baseline)
    spec = json.loads(config)[AMENDMENT]
    if sha256(config).hexdigest() != parents["cohorts_sha256"]:
        raise ValueError("The source configuration differs from the referenced publication audit")
    original = published(root, spec, offline=offline)
    previous = parents["cohorts"][AMENDMENT]
    if json_bytes(original) != json_bytes(previous["publication"]):
        raise ValueError("The original salary Act does not reproduce the earlier original publication")
    stages, patches = amendment_stages(root, offline=offline)
    units = {(row["number"],): {"text": row["body"]} for row in original["paragraphs"] if row["number"] in (2, 3, 4)}
    final, edits = replay(units, patches)
    fingerprint = sha256()
    observations = []
    with ZipFile(root / "bulk.zip") as archive:
        for line in receipt:
            fingerprint.update(line)
            row = json.loads(line)
            if row["amendment"] != AMENDMENT:
                continue
            reference = row["reference"]
            revision = reference["revision"]
            raw, checksum = source_bytes(root, archive, db, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            if (checksum != reference["source_sha256"] or law_number_key(row["raw_supplement"]["amend_law_num"]) != AMENDMENT
                    or nodes.get(reference["owner"]) != ("Paragraph", "5", 0, 0, 0)
                    or sentences[reference["path"]] != original["paragraphs"][-1]["body"]):
                raise ValueError("The raw XML does not reproduce the bound source paragraph")
            for item in row["visible_preceding_paragraphs"]:
                n = item["number"]
                if n not in (2, 3, 4):
                    continue
                path = item["path"]
                if nodes.get(path) != ("Paragraph", str(n), 0, 0, 0) or not path.startswith(reference["target_scope"] + "/"):
                    raise ValueError(f"Raw preceding paragraph {n} has a different structure")
                prefix = re.compile(re.escape(path) + r"/ParagraphSentence\[\d+\]/Sentence\[\d+\]")
                text = "".join(body for address, body in sentences.items() if prefix.fullmatch(address))
                if sha256(text.encode()).hexdigest() != item["direct_prose_sha256"]:
                    raise ValueError("The reproduced direct prose differs from the paragraph receipt")
                replayed = final[n,]
                remaining = [{"replayed_span": change["published_span"], "xml_span": change["xml_span"],
                              "replayed_text": change["published_text"], "xml_text": change["xml_text"]}
                             for change in text_variation(replayed, text)]
                observations.append({"revision": revision, "edition_label_date": revision_day(revision),
                                     "source_path": path, "source_sha256": checksum, "number": n,
                                     "legal_applicability": "unverified", "xml_direct_prose": text,
                                     "matches_replay": replayed == text, "remaining_edits": remaining})
    if fingerprint.hexdigest() != parents["publication_receipt_sha256"]:
        raise ValueError("The original comparison receipt does not match its report")
    if len(observations) != sum(previous["visible_predecessor_prose_comparisons"].values()) - spec["references"]:
        raise ValueError("The amendment replay does not cover the complete numbered prose cohort")
    for stage in stages:
        stage["replayed_edits"] = [edit for edit in edits if edit["amendment"] == stage["id"]]
    return {"amendment": AMENDMENT, "parent_report_sha256": sha256(baseline).hexdigest(),
            "parent_receipt_sha256": parents["publication_receipt_sha256"], "original_publication": original["source"],
            "original_commencement": original["paragraphs"][0],
            "stages": stages,
            "replayed_paragraphs": [{"number": n, "text": content} for (n,), content in final.items()],
            "observations": observations, "matches_replay": sum(row["matches_replay"] for row in observations),
            "legal_applicability": "unverified",
            "limits": ["Printed commencement dates concern the individual amendment clauses.",
                       "The far-future XML label is retained as an edition identifier.",
                       "The remaining renumberings are displayed XML differences with their enactment source unverified."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    prefix = "counted-supplement-paragraph-publication"
    parser.add_argument("--cohorts", type=Path, default=Path(f"evidence/{prefix}-cohorts.json"))
    parser.add_argument("--report", type=Path, default=Path(f"evidence/{prefix}.json"))
    parser.add_argument("--rows", type=Path, default=Path(f"data/{prefix}.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.output.resolve() in {path.resolve() for path in (args.db, args.cohorts, args.report, args.rows)}:
        parser.error("The replay requires a separate output file")
    with (sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db, args.rows.open("rb") as receipt):
        result = evaluate(args.data, db, args.cohorts.read_bytes(), args.report.read_bytes(), receipt, offline=args.offline)
    output = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("The sections and dated textual replay differ from retained evidence")
    else:
        write_atomic(args.output, output)
    print(result["matches_replay"], "matching projected paragraph bodies and",
          len(result["observations"]) - result["matches_replay"], "body with residual differences", flush=True)


if __name__ == "__main__":
    main()
