"""Replay a published amendment and a title/number conflict in a sailors' insurance table."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import gzip
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .asof_probe import read_asof_body
from .audit import independent
from .crossref_asof_audit import address_paths, main_unit_paths
from .history_lookup import date_candidates
from .history_text import read_history_body
from .opposition_sample import anchor
from .source import API, api_law, digest, json_bytes, write_atomic


SOURCE = "315M10000100005"
LITERAL = "419CO0000000038"
NAMED = "419CO0000000318"
EXACT = LITERAL + "_20081201_000000000000000"
AMENDMENT = "2017-08-01"
ADDRESS = ("16_2", "1", "1")
SUBJECT = "高齢者医療確保法の規定による被保険者であった期間"
TITLE = "高齢者の医療の確保に関する法律施行令"
SHORT_TITLE = "高齢者の医療の確保に関する法施行令"
NUMBER = "平成十九年政令第三十八号"
CORRECT_NUMBER = "平成十九年政令第三百十八号"
SUFFIX = "第十六条の二第一項第一号に規定する合算額"
SOURCE_TEXT = f"{SHORT_TITLE}（{NUMBER}）{SUFFIX}"
AMENDED_TEXT = TITLE + SUFFIX
REPORT_SHA = "a324db291f78c917925758388eb275a56cdaa03e0678495c0cab4b8e46ecee00"
BULK_SHA = "4f8bcec405f4fe9611eeefcc91a6884d4f442a0172f6d435fdb4aae603c28d15"


def checked_citation(ref, raw):
    if sha256(raw).hexdigest() != ref["source_sha256"]:
        raise ValueError(f"Citation source XML digest differs: {ref['revision']}")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    path = ref["path"]
    expected_suffix = "/Paragraph[1]/TableStruct[1]/Table[1]/TableRow[9]/TableColumn[3]/Sentence[1]"
    owner = path.removesuffix(expected_suffix)
    if (not path.endswith(expected_suffix) or owner not in address_paths(nodes, ("100", "", ""))
            or ref["address"] != list(ADDRESS) or ref["quote"] != NUMBER + "）" + SUFFIX.removesuffix("に規定する合算額")):
        raise ValueError(f"Citation moved outside the Article 100 table row: {path}")
    witness = anchor(nodes, sentences, path, ref["quote"], ref["span"])
    row = path.rsplit("/", 2)[0]
    row_label = row + "/TableColumn[1]/Sentence[1]"
    row_subject = row + "/TableColumn[2]/Sentence[1]"
    anchor(nodes, sentences, row_label, "八", [0, 1])
    anchor(nodes, sentences, row_subject, SUBJECT, [0, len(SUBJECT)])
    if witness["text"] != SOURCE_TEXT:
        raise ValueError(f"Table source sentence differs: {path}")
    return {"revision": ref["revision"], "date": ref["asof"], "path": path, "span": ref["span"],
            "sha256": ref["source_sha256"], "matches_amended_table": witness["text"] == AMENDED_TEXT}


def catalogue(data, law):
    file = data / "api/history" / f"{law}.json"
    raw = file.read_bytes()
    parsed = json.loads(raw)
    if parsed["law_info"]["law_id"] != law:
        raise ValueError(f"Law history identity differs: {law}")
    rows = parsed["revisions"]
    revisions = {row["law_revision_id"]: row for row in rows}
    if len(rows) != len(revisions) or any(not rid.startswith(law + "_") for rid in revisions):
        raise ValueError(f"Dated catalogue is inconsistent: {law}")
    return {"sha256": sha256(raw).hexdigest(), "law_info": parsed["law_info"]}, revisions


def source_witnesses(data, baseline, source_catalogue):
    rows = [ref for ref in baseline["references"] if ref["revision"].startswith(SOURCE + "_")
            and LITERAL in ref["law_candidates"]]
    observations, seen = [], set()
    for ref in rows:
        key = ref["revision"], ref["path"], tuple(ref["span"])
        if (key in seen or ref["law_candidates"] != [LITERAL] or ref["status"] != "edition-candidates"
                or len(ref["targets"]) != 1 or ref["targets"][0]["revision"] != EXACT
                or ref["targets"][0]["status"] != "address-absent" or ref["targets"][0]["paths"]):
            raise ValueError(f"Unexpected or repeated case in the frozen citation scan: {key}")
        row = source_catalogue[ref["revision"]]
        if (row["amendment_enforcement_date"] != ref["asof"]
                or row["current_revision_status"] not in {"CurrentEnforced", "PreviousEnforced"}):
            raise ValueError(f"Source date differs from edition catalogue: {ref['revision']}")
        body = read_history_body(data, ref["revision"])
        if body is None:
            raise FileNotFoundError(ref["revision"])
        observations.append(checked_citation(ref, body[1]))
        seen.add(key)
    if len(observations) != 88:
        raise ValueError("The frozen scan requires all 88 cited editions")
    return observations, {ref["targets"][0]["source_sha256"] for ref in rows}


def main_projection(raw, law):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    if not main_unit_paths(nodes):
        raise ValueError("The target XML does not supply a substantive main provision")
    paths = address_paths(nodes, ADDRESS)
    if law == LITERAL and paths:
        raise ValueError("The formally cited order unexpectedly supplies this address")
    texts = []
    if law == NAMED:
        path, = paths
        texts = [text for key, text in sentences.items() if key.startswith(path + "/ItemSentence[1]/")]
        if not any("合算額" in text and "後期高齢者医療広域連合" in text for text in texts):
            raise ValueError("The named order's item no longer contains the referenced aggregation")
    return paths, texts


def asof_observations(data, days, catalogs, *, offline):
    groups = [(law, day) for day in days for law in (LITERAL, NAMED)]
    if not offline:
        def retrieve(group):
            law, day = group
            try:
                read_asof_body(data, law, day)
            except (OSError, ValueError, ET.ParseError):
                return group
            return None
        with ThreadPoolExecutor(max_workers=3) as pool:
            failures = [group for group in pool.map(retrieve, groups) if group is not None]
        for group in failures:
            retrieve(group)

    results, projections = [], {}
    for law, day in groups:
        candidates = date_candidates(catalogs[law].values(), day)["latest_dated_candidates"]
        try:
            raw, revision, url = read_asof_body(data, law, day, offline=True)
        except ValueError as error:
            if (law, day) != (LITERAL, date(2017, 7, 1)) or not str(error).startswith("No archived response"):
                raise
            endpoint = data / "api/asof-text" / law / day.isoformat()
            rejected = [json.loads(endpoint.with_suffix(f".{mode}").read_bytes())
                        for mode in ("rejected.json", "alternate.rejected.json")]
            if not all(receipt["attempts"] and all(a["shape"] == "html-doctype" for a in receipt["attempts"])
                       for receipt in rejected):
                raise ValueError("Unavailability differs from retained rejection receipts")
            results.append({"law": law, "date": day.isoformat(), "candidate_editions": candidates,
                            "status": "date-response-unavailable", "rejected_responses": rejected})
            continue
        checksum = sha256(raw).hexdigest()
        law_xml = api_law(raw, revision)
        expected = NUMBER if law == LITERAL else CORRECT_NUMBER
        if law_xml.findtext("LawNum") != expected or revision not in candidates:
            raise ValueError(f"Official dated body conflicts with its catalogue: {law} on {day}")
        key = law, checksum
        if key not in projections:
            projections[key] = main_projection(raw, law)
        paths, item = projections[key]
        results.append({"law": law, "date": day.isoformat(), "candidate_editions": candidates,
                        "revision": revision, "url": url, "sha256": checksum, "paths": paths, "item_text": item,
                        "status": "address-present" if paths else "address-absent"})
    return results


class MhlwAnchors(HTMLParser):
    """Read the original government document's rendered table and revision notes."""

    def __init__(self, raw, keys):
        super().__init__(convert_charrefs=True)
        self.keys, self.content, self.open = keys, {}, None
        self.feed(raw.decode())
        self.close()

    def handle_starttag(self, tag, attrs):
        key = dict(attrs).get("id")
        if key in self.keys:
            if self.open or key in self.content:
                raise ValueError(f"Duplicate or nested MHLW witness: {key}")
            self.open = tag, key
            self.content[key] = ""

    def handle_data(self, text):
        if self.open:
            self.content[self.open[1]] += text

    def handle_endtag(self, tag):
        if self.open and tag == self.open[0]:
            self.open = None


def mhlw(archive):
    result = []
    keys_and_hashes = [
        (2, "a7b612ce2f099273a7eae915e2a0c04675384b56f29a93265f0253caf653b9b5",
         {"e000005381": "八", "e000005383": SUBJECT, "e000005386": SOURCE_TEXT,
          "e000004189": f"{TITLE}（{CORRECT_NUMBER}）第十四条の二第一項第一号に規定する合算額"}),
        (3, "d3adca3440568235a3614afee1444f8384ecf839c37652a63f7bfe70e62d0df5",
         {"l000000921": "（平二一厚労令一六八・追加、平二二厚労令七〇・平二九厚労令八六・令八厚労令一一七・一部改正）"}),
    ]
    for page, checksum, expected in keys_and_hashes:
        path = archive / "mhlw" / (checksum + ".html.gz")
        raw = gzip.decompress(path.read_bytes())
        if checksum != sha256(raw).hexdigest():
            raise ValueError("MHLW original archive digest differs")
        observed = MhlwAnchors(raw, expected.keys()).content
        if {key: text.strip().replace("(", "（").replace(")", "）") for key, text in observed.items()} != expected:
            raise ValueError("MHLW table or history anchors disagree with the retained review")
        result.append({"url": f"https://www.mhlw.go.jp/web/t_doc?dataId=85058000&dataType=0&pageNo={page}",
                       "archive": str(path), "sha256": checksum, "anchor_text": {k: v.strip() for k, v in observed.items()}})
    return result


def gazette_text(path):
    raw = subprocess.run(["pdftotext", "-raw", str(path), "-"], check=True, capture_output=True).stdout.decode()
    return re.sub(r"\s+", "", raw).translate(str.maketrans("︵︶︑︒﹁﹂", "（）、。「」"))


def amended_cell(path):
    import pymupdf

    with pymupdf.open(path) as pdf:
        spans = [span for block in pdf[0].get_text("dict")["blocks"] for line in block.get("lines", [])
                 for span in line["spans"]]
    sections = {}
    for name, top, bottom in [("amended", 266, 414), ("previous", 626, 771)]:
        glyphs = []
        for span in spans:
            x, y = span["origin"]
            if 46 < x < 88 and top < y < bottom:
                glyphs.append((round(x, 2), round(y, 2), span["font"], span["text"]))
        text = sorted((g for g in glyphs if g[2].startswith("DFHSMincho")), key=lambda g: (-g[0], g[1]))
        lines = [g for g in glyphs if g[2] == "MFHSLine-W3"]
        underlined = [g for g in text if any(abs(x - g[0] - 5.5) < 0.02 and abs(y - g[1]) <= 4.2
                                             for x, y, _, _ in lines)]
        sections[name] = {"cell": "".join(g[3] for g in text), "underlined": "".join(g[3] for g in underlined),
                          "highlight_font": "MFHSLine-W3", "underlined_glyph_coordinates_pt": [list(g[:2]) for g in underlined]}
    return sections


def validate_replacement(sections):
    expected_old = f"{SHORT_TITLE}（{CORRECT_NUMBER}）"
    for key, prefix in (("previous", expected_old), ("amended", TITLE)):
        if sections[key]["cell"] != prefix + SUFFIX or sections[key]["underlined"] != prefix:
            raise ValueError(f"The Gazette comparison table does not support the scoped replacement: {key}")


def gazette(archive):
    path = archive / "official-gazette"
    pages = [
        ("20091228g002760093", "7511cc624f9226ab60f47e41b1314f99c661dffaa6e1087c7aff1092e88744a5",
         "第一条船員保険法施行規則（昭和十五年厚生省令第五号）の一部を次のように改正する。"),
        ("20091228g002760107", "e13bd4acbeb68d2697972c363e3623e63bc522752058505d91d6294ee6214a84", "八" + SUBJECT + SOURCE_TEXT),
        ("20100512g000980004", "252497bc49f6e5736b80f57b1dfe024b670360556bf2e72af49d310ec4563cd4",
         "第百条の表七の項中「第二十九の四の二第一項第一号」を「第二十九条の四の二第一項第一号」に改める。"),
        ("20170731g001660083", "0a66b99eb089e2efab9a5b677d0bb1b8bef290cfd3fd77f923e4dddec9bf6479",
         "第二条船員保険法施行規則（昭和十五年厚生省令第五号）の一部を次のように改正する。次の表により、改正前欄に掲げる規定の傍線を付した部分をこれに順次対応する改正後欄に掲げる規定の傍線を付した部分のように改め"),
        ("20170731g001660089", "b3b41fdb4727c276ff2d484ea2448f287df5e9b947c002c185fbd869e1a4977c", "第百条令第十一条第一項第三号"),
        ("20170731g001660090", "71dc37d010273e52e883ad1f638315409edf6a024bfee2e84eaaa97909e2895d", AMENDED_TEXT),
        ("20170731g001660115", "35cb5cd3b3d5532b54e37a8ae5089533a6527bdfb0cf5b7f2fb40a2b7bd70c21",
         "附則この省令は、平成二十九年八月一日から施行する。"),
        ("20260729g001690163", "51fbd977ae278e7b66135e2c138998b66db6c175f52bbeb1ff6d47c622f498a4",
         "二日雇特例被保険者であった期間健康保険法施行令第四十四条第七項において準用"),
    ]
    result = []
    for name, checksum, quote in pages:
        source = path / (name + ".pdf")
        if digest(source) != checksum:
            raise ValueError(f"Original Gazette PDF digest differs: {source}")
        text = gazette_text(source)
        if quote not in text:
            raise ValueError(f"Official Gazette citation differs: {source}")
        result.append({"url": f"https://www.kanpo.go.jp/old/{name[:8]}/{name[:14]}/pdf/{name}.pdf",
                       "archive": str(source), "sha256": checksum, "witness": quote})
    sections = amended_cell(path / "20170731g001660090.pdf")
    validate_replacement(sections)
    return {"pages": result, "2017_comparative_columns": sections, "effective_date": AMENDMENT}


def evaluate(data, report_raw, archive, *, offline):
    if sha256(report_raw).hexdigest() != REPORT_SHA or digest(data / "bulk.zip") != BULK_SHA:
        raise ValueError("The national scan or its e-Gov inventory has changed")
    baseline = json.loads(report_raw)
    catalogs = {law: catalogue(data, law) for law in (SOURCE, LITERAL, NAMED)}
    observations, expected = source_witnesses(data, baseline, catalogs[SOURCE][1])
    with ZipFile(data / "bulk.zip") as bulk:
        member = f"{EXACT}/{EXACT}.xml"
        literal = bulk.read(member)
    checksum = sha256(literal).hexdigest()
    if expected != {checksum} or ET.fromstring(literal).findtext("LawNum") != NUMBER:
        raise ValueError("Frozen literal candidate differs from the exact e-Gov bulk member")
    paths, _ = main_projection(literal, LITERAL)
    exact_meta = {"revision": EXACT, "bulk_member": member, "sha256": checksum, "paths": paths,
                  "law_title": ET.fromstring(literal).findtext("LawBody/LawTitle")}
    days = sorted({date.fromisoformat(row["date"]) for row in observations})
    responses = asof_observations(data, days, {law: record[1] for law, record in catalogs.items()}, offline=offline)
    stats = defaultdict(Counter)
    for response in responses:
        stats[response["law"]][response["status"]] += 1
    return {"baseline_sha256": REPORT_SHA, "bulk_sha256": BULK_SHA, "source_text": SOURCE_TEXT, "scope": SUBJECT,
            "catalogues": {law: record[0] for law, record in catalogs.items()}, "source_rows": observations,
            "literal_candidate": exact_meta, "date_observations": responses, "date_groups": len(days),
            "date_statuses": {law: dict(counts) for law, counts in stats.items()},
            "before_2017_amendment": sum(row["date"] < AMENDMENT for row in observations),
            "on_or_after_2017_amendment": sum(row["date"] >= AMENDMENT for row in observations),
            "gazette": gazette(archive), "mhlw_publication": mhlw(archive),
            "classification": "thematic-title-and-printed-number-disagree; consolidated-table-unreconciled-with-2017-publication",
            "open": ["The 2009 published number is 38 and the 2017 comparison's previous side gives 318. An intervening Gazette corrigendum has not been identified.",
                     "The exact body and date responses concern the displayed text. Applicability to specific benefit calculations and transitional cases is unverified."],
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--scan", type=Path, default=Path("data/history-national-first-crossrefs.json"))
    parser.add_argument("--archive", type=Path, default=Path("evidence/archive"))
    parser.add_argument("--output", type=Path, default=Path("evidence/history-sailor-insurance-citation.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.scan.read_bytes(), args.archive, offline=args.offline)
    encoded = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("The source-bound historical citation audit differs from the recorded result")
    else:
        write_atomic(args.output, encoded)
    print(len(result["source_rows"]), result["date_groups"], result["date_statuses"])


if __name__ == "__main__":
    main()
