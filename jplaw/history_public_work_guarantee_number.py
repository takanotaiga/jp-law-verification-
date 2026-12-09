"""Verify the missing 百 in the 2017 public-work advance-guarantee citation."""
import argparse
from base64 import b32encode
from datetime import date
from hashlib import sha1, sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from .asof_probe import read_asof_body
from .dated_enactment import xml_record
from .enactments import HOUSE_SITE, house_document
from .history_cessation import catalog
from .history_lookup import date_candidates
from .legacy_egov import ARCHIVE, CDX_FIELDS
from .ndl_history import get_json, law_number_key, linked_egov_ids, lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


LAW = "337M5000008A001"
TITLE = "地方公務員等共済組合法施行規程"
TARGET = "327AC0000000184"
TARGET_TITLE = "公共工事の前払金保証事業に関する法律"
LITERAL_TITLE = "夏時刻法を廃止する法律"
PRINTED = "昭和二十七年法律第八十四号"
CORRECT = "昭和二十七年法律第百八十四号"
SPAN = (19, 39)
CITED = PRINTED + "）第二条第四項"
SCREEN_SHA = "21a8ab58cacdbe3fdcc931676537e3d0cb2bc0ca3bab242b16e229fe909ee79d"
BOUNDARY = "2017-08-01"
SOURCE_PATH = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[2]/Section[2]/Subsection[6]/Article[18]/Paragraph[1]/Item[9]/ItemSentence[1]/Sentence[1]"
SOURCE_DATES = ("2017-04-01", "2017-07-31", BOUNDARY)
ORDER_1 = "平成二九年三月三一日内閣府・総務省・文部科学省令第一号"
ORDER_2 = "平成二九年七月三一日内閣府・総務省・文部科学省令第二号"
SCHEDULE_1 = (
    ("一", "別表第一号表及び附則別表第一の改正規定並びに附則第三条の規定", "平成二十九年四月一日"),
    ("二", "第百二十条の改正規定及び次条の規定", "平成二十九年八月一日"),
    ("三", "目次の改正規定及び第四章第二節中第百十九条の四の次に一条を加える改正規定", "平成三十年一月一日"),
)
EDITIONS = (
    ("20170401_429M6000008A001", "86bbf0ed522c627a16eb99a830a2d80bd1733beebed280c83637bfc5666e6ac4"),
    ("20170801_429M6000008A001", "07267bfbc998f57efc893aa546eac76708d9fbb151e5dabc5a6433b7f3585fb4"),
    ("20170801_429M6000008A002", "0b38dd79c0e53676d6f2bdb6383bc3acdecc9d5d14eaf376ac96a02efe066301"),
    ("20261001_508M6000008A005", "f473f318fe0c647a0649917793a4e9936c915564e44a00aa4bcdce8f3c14755a"),
)
TARGET_REVISION = f"{TARGET}_20150501_426AC0000000091"
TARGET_SHA = "65027cfed08b59b25aaeffadd494ea9c09e8850bbba0e8ff21905c147676ad1f"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/"
PUBLISHED = (
    (PRINTED, LITERAL_TITLE, "0000044609", "1952-04-11", "01319520411084.htm",
     "6253531c923dce9a267370fd49bf63fc3a7ba0027340bda15c60d459e4ed7b91"),
    (CORRECT, TARGET_TITLE, "0000044829", "1952-06-12", "01319520612184.htm",
     "fa0bac57913c6e1d038341a7585a1b6be22cebc97a0c5e4b69008453c1f81e31"),
)
NAMESPACE = "JPVerify.PublicWorkGuaranteeNumber"
REPORT = Path("evidence/history-public-work-guarantee-number.json")


def candidate_correction(text):
    if (text[slice(*SPAN)] != CITED or not text.startswith(f"{TARGET_TITLE}（{CITED}")
            or text.count(PRINTED) != 1
            or not text.endswith("に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価")):
        raise ValueError("The printed title, number, address or linked definitions differ")
    return text.replace(PRINTED, CORRECT, 1)


def read_catalogue(root, law, checksum, *, offline):
    path = root / "api" / "history" / f"{law}.json"
    url = f"{API}/law_revisions/{law}?response_format=json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, actual = catalog(root, law)
    if actual != checksum:
        raise ValueError(f"The retained official history differs: {law}")
    return rows, {"url": url, "sha256": checksum}


def laws_at_publication(root, *, offline):
    evidence = []
    for number, title, ndl, day, slug, checksum in PUBLISHED:
        record = lookup(root, law_number_key(number), offline=offline)
        match, = record["matches"]
        source_url = HOUSE + slug
        if (match["ndl_id"] != ndl or match["title"] != title or match["promulgated"] != day
                or {row["url"].replace("http:", "https:", 1) for row in match["links"] if row["site"] == HOUSE_SITE} != {source_url}
                or (linked_egov_ids(match) != {TARGET} if number == CORRECT else bool(linked_egov_ids(match)))):
            raise ValueError("The official index does not link the expected law identity to its enacted text")
        doc, source = house_document(root, source_url, offline=offline, expected=checksum, expanded_layout=True)
        if doc.paragraphs[0][1] != {PRINTED: "法律第八十四号（昭二七・四・一一）", CORRECT: "法律第百八十四号（昭二七・六・一二）"}[number] or doc.paragraphs[doc.at("AA00001")][1] != "◎" + title:
            raise ValueError("The promulgated title or number does not agree with the index")
        if number == PRINTED:
            clauses = doc.paragraphs[2:]
            if clauses != [("CA00002", "夏時刻法（昭和二十三年法律第二十九号）は、廃止する。"),
                           ("DA00003", "附　則"), ("DA00004", "この法律は、公布の日から施行する。")]:
                raise ValueError("The enacted Act No. 84 no longer has the reviewed repeal scope")
        else:
            clauses = doc.section("CA00007", "CA00011")
            if (len(clauses) != 4 or not clauses[1][1].startswith("２　この法律において「前払金の保証」とは、")
                    or not clauses[3][1].startswith("４　この法律において「保証事業会社」とは、")):
                raise ValueError("The promulgated Act No. 184 does not define both cited terms")
        evidence.append({"title": title, "number": number, "ndlid": ndl, "promulgated": day,
                         "search": record["search"], "ndl": match["sources"], "house": source, "clauses": clauses})
    return evidence


def source_schedule(law):
    result = {}
    for index, node in enumerate(law.findall("LawBody/SupplProvision"), 1):
        label = node.get("AmendLawNum")
        if label not in {ORDER_1, ORDER_2}:
            continue
        lead = node.find("Article[@Num='1']/Paragraph[@Num='1']")
        clauses = [line.text for line in lead.findall("./ParagraphSentence/Sentence")]
        items = []
        for item in lead.findall("Item"):
            columns = [column.findtext("Sentence") for column in item.findall("ItemSentence/Column")]
            items.append((item.findtext("ItemTitle"), *columns))
        result[label] = {"path": f"/Law[1]/LawBody[1]/SupplProvision[{index}]/Article[1]/Paragraph[1]",
                         "clauses": clauses, "items": items, "extract_flag": node.get("Extract")}
    if result[ORDER_1]["clauses"] != ["この命令は、次の各号に掲げる区分に応じ、それぞれ当該各号に定める日から施行する。"] or result[ORDER_1]["items"] != list(SCHEDULE_1):
        raise ValueError("The first joint order's exhaustive wording for phased commencement differs")
    if ORDER_2 in result and result[ORDER_2]["clauses"] != [
        "この命令は、平成二十九年八月一日から施行する。",
        "ただし、別紙様式第二十五号の二の改正規定は、平成二十九年十月一日から施行する。",
    ]:
        raise ValueError("The second joint order's commencement wording differs")
    return result


def source_observations(root, *, offline):
    history, catalogue = read_catalogue(root, LAW, "85f20ea2d634d5766ae46059dce69053ca0fab5e4524cc741ed0bd0e342952b0", offline=offline)
    editions = {}
    article_views = []
    for label, checksum in EDITIONS:
        revision = f"{LAW}_{label}"
        raw, provenance = xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
        law = api_law(raw, revision)
        article = xml_article(raw, "53")
        article_views.append(article)
        groups = {tuple(row["address"]): row for row in article}
        item, lead = groups["1", "9"], groups["1",]
        if (law.findtext("LawBody/LawTitle") != TITLE or item["sentences"] != [SOURCE_PATH]
                or lead["text"] != "会計単位の長は、次の各号に掲げる経費については、前金払をすることができる。"):
            raise ValueError("The source's legal address, title or payment permission scope differs")
        editions[revision] = {"source": provenance, "item": item, "permission": lead,
                              "consolidated_supplementary_schedules": source_schedule(law)}
    early, *later = editions.values()
    corrected = candidate_correction(early["item"]["text"])
    if any(entry["item"]["text"] != corrected for entry in later):
        raise ValueError("The later source sentences do not reproduce the single-character difference")
    altered = [old["address"] for old, new in zip(*article_views[:2], strict=True) if old != new]
    if (altered != [["1", "9"]] or len(article_views[0]) != 18
            or ORDER_2 in early["consolidated_supplementary_schedules"]
            or ORDER_2 in later[0]["consolidated_supplementary_schedules"]
            or ORDER_2 not in later[1]["consolidated_supplementary_schedules"]):
        raise ValueError("The first-order phase comparison differs from the reviewed Article 53 footprint")
    boundary_candidates = date_candidates(history, date.fromisoformat(BOUNDARY))["latest_dated_candidates"]
    if boundary_candidates != [f"{LAW}_{label}" for label, _ in EDITIONS[1:3]]:
        raise ValueError("The archived catalogue does not have the two same-day source candidates")
    selected = []
    for day in SOURCE_DATES:
        instant = date.fromisoformat(day)
        raw, revision, url = read_asof_body(root, LAW, instant, offline=offline)
        expected = EDITIONS[2 if day == BOUNDARY else 0]
        candidates = date_candidates(history, instant)["latest_dated_candidates"]
        if (revision != f"{LAW}_{expected[0]}" or sha256(raw).hexdigest() != expected[1]
                or candidates != (boundary_candidates if day == BOUNDARY else [revision])):
            raise ValueError("The date-selected source differs from its exact revision")
        selected.append({"date": day, "revision": revision, "url": url, "sha256": expected[1],
                         "catalogue_candidates": candidates,
                         "printed_number": CORRECT if day == BOUNDARY else PRINTED})
    if any(SOURCE_DATES[0] < (row.get("amendment_enforcement_date") or "") < BOUNDARY for row in history):
        raise ValueError("An intervening source revision is outside the reviewed citation sequence")
    return {"catalogue": catalogue, "exact_editions": list(editions.values()), "asof": selected,
            "boundary_candidates": boundary_candidates,
            "order_1_phase_comparison": {"units_compared": len(article_views[0]),
                                         "changed_legal_addresses": [["53", *address] for address in altered],
                                         "article_53_in_consolidated_order_1_commencement_scope": False}}


def target_observations(root, *, offline):
    history, catalogue = read_catalogue(root, TARGET, "051333732ce9d5cbc242f98b75109707c4d00574ce72aafc74d571f5657f7926", offline=offline)
    targets = []
    for day in (SOURCE_DATES[0], BOUNDARY):
        instant = date.fromisoformat(day)
        raw, revision, url = read_asof_body(root, TARGET, instant, offline=offline)
        law = api_law(raw, revision)
        if (revision != TARGET_REVISION or sha256(raw).hexdigest() != TARGET_SHA
                or law.findtext("LawNum") != CORRECT or law.findtext("LawBody/LawTitle") != TARGET_TITLE
                or date_candidates(history, instant)["latest_dated_candidates"] != [revision]):
            raise ValueError("The official selected target does not match its title, number and revision")
        targets.append({"date": day, "revision": revision, "url": url, "sha256": TARGET_SHA})
    terms = [unit for unit in xml_article(raw, "2") if unit["address"] in (["2"], ["4"])]
    for witness, paragraph, term in zip(terms, ["2", "4"], ["前払金の保証", "保証事業会社"], strict=True):
        if witness["address"] != [paragraph] or not witness["text"].startswith(f"この法律において「{term}」とは、"):
            raise ValueError("The selected legal target does not define the cited term at its address")
    return {"catalogue": catalogue, "asof": targets, "definitions": terms}


def ordinance_scope_catalogue(root, *, offline):
    history, meta = get_json(root, "detail/history", {"lawId": "0000054171"}, offline=offline)
    specs = (("0000142065", "平成29年3月31日内閣府、総務省、文部科学省令第1号",
              "866503123014791dcc95fd3cca75b3629f944c8fa50ebba73c9fd8d28d781154"),
             ("0000142965", "平成29年7月31日内閣府、総務省、文部科学省令第2号",
              "4e621a037077dbd84f501195bf88ad25cbedc2ece5febe43684194e30486feb6"))
    rows = []
    for ndl, announcement, checksum in specs:
        doc, source = get_json(root, "detail/lawDetail", {"lawId": ndl}, offline=offline)
        linked, relations = get_json(root, "detail/relationUrl", {"lawId": ndl}, offline=offline)
        event, = [row for row in history["data"] if row["revice_law_id"] == ndl]
        found, = doc["data"]
        if (source["sha256"] != checksum or event["announcement_disp"] != announcement
                or found["announcement_disp"] != announcement or found["law_id"] != ndl
                or any(row.get("disp_uri") for row in linked["relation_url_law_list"])):
            raise ValueError("The official catalogue evidence about the 2017 amending orders differs")
        rows.append({"detail": source, "relations": relations, "title": found["law_nm"], "event": event})
    return {"source": meta, "orders": rows}


def gazette_access(root, *, offline):
    origin = "http://kanpou.npb.go.jp:80/20170331/20170331g00070/20170331g000700114f.html"
    timestamp = "20170415111921"
    frame_url = f"{ARCHIVE}/web/{timestamp}id_/{origin}"
    folder = root / "public-work-guarantee"
    queries = {
        "20170331": ("kanpou.npb.go.jp/20170331*", 1500, True,
                     "d0c5222c261235e378ea8914d94b0c30cfd2574392e3fd2f91a98bac206294db"),
        "20170331-pdf": ("kanpou.npb.go.jp/20170331/20170331g00070/pdf/*", 1000, False,
                         "37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570"),
        "20170731": ("kanpou.npb.go.jp/20170731*", 1500, True,
                     "37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570"),
    }

    def read(path, url, checksum):
        if not path.exists() and not offline:
            fetch(url, path)
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != checksum:
            raise ValueError("The Gazette acquisition receipt differs")
        return raw

    links, found = {}, None
    for label, (pattern, limit, collapse, checksum) in queries.items():
        params = {"url": pattern, "filter": "statuscode:200", "output": "json"}
        if collapse:
            params["collapse"] = "urlkey"
        params["limit"] = limit
        url = f"{ARCHIVE}/cdx/search/cdx?{urlencode(params)}"
        rows = json.loads(read(folder / f"{label}.cdx.json", url, checksum))
        if rows:
            if rows[0] != CDX_FIELDS or any(row[3] != "text/html" for row in rows[1:]):
                raise ValueError("The CDX response contains different columns or document media")
            found, = [row for row in rows[1:] if row[1:3] == [timestamp, origin]]
        links[label] = {"url": url, "sha256": checksum, "captures": max(len(rows) - 1, 0)}
    frame_hash = "fe40b3c0dad1cfb25068ceacbc67833ffd607c36929bace421cafb347bb0f9b0"
    frame = read(folder / "20170331g000700114f.html", frame_url, frame_hash)
    pdf = "./pdf/20170331g000700114.pdf"
    if (not found or b32encode(sha1(frame).digest()).decode("ascii") != found[5]
            or pdf.encode() not in frame):
        raise ValueError("The Gazette capture does not verify as the expected frame")
    return {"cdx_queries": links, "representative_frame": {"url": frame_url, "sha256": frame_hash,
            "cdx_digest": found[5], "relative_pdf": pdf},
            "official_historical_service": "https://search.npb.go.jp/kanpou/",
            "printed_2017_source_directives": "unverified"}


def evaluate(root, *, offline):
    return {"status": "historical-printed-law-number-mismatch-with-corrected-later-consolidation",
            "screen_observation_sha256": SCREEN_SHA,
            "finding_count": 1, "source_law": LAW, "source_address": ["53", "1", "9"], "span": SPAN, "quote": CITED,
            "printed_number": PRINTED, "correct_number": CORRECT, "conflicting_law_title": LITERAL_TITLE,
            "source": source_observations(root, offline=offline), "target": target_observations(root, offline=offline),
            "original_acts": laws_at_publication(root, offline=offline),
            "source_amendment_catalogue": ordinance_scope_catalogue(root, offline=offline),
            "gazette_access": gazette_access(root, offline=offline), "legal_applicability": "unverified",
            "limits": ["The earlier exact and as-of consolidated XML directly encode the shortened number before citation parsing.",
                       "The change is bounded by selected July 31 and August 1 responses. Both listed August 1 exact candidates carry the correct number.",
                       "The consolidated commencement schedule of the first 2017 order specifies other provisions. The before/after Article 53 comparison isolates the number change in the first order's own projections.",
                       "NDL records identify the amending orders. The retained open Gazette archive search did not provide relevant page images.",
                       "The host's original promulgation, its first occurrence, and any printed correction or specific amending instruction remain unverified.",
                       "Legal effect in a particular payment or dispute remains unverified."]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "kind": report["status"]}
    identifier = sha256(json_bytes(binding)).hexdigest()
    early, *later = report["source"]["exact_editions"]
    source = lean_string(early["item"]["text"])
    readings = lean_list(later, lambda row: lean_string(row["item"]["text"]))
    quote = lean_string(report["quote"])
    pos, stop = report["span"]
    corrected = lean_string(candidate_correction(early["item"]["text"]))
    old_number = lean_string(report["printed_number"])
    new_number = lean_string(report["correct_number"])
    inserted_at = early["item"]["text"].index(PRINTED) + PRINTED.index("八")
    proof = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192
def sourceText : String := {source}
def laterTexts : List String := {readings}
def correctedText : String := {corrected}
theorem cert_{identifier} :
    (sourceText.toList.drop {pos}).take {stop - pos} = ({quote} : String).toList ∧
    ({old_number} == {new_number}) = false ∧
    sourceText.toList.take {inserted_at} ++ ['百'] ++ sourceText.toList.drop {inserted_at} = correctedText.toList ∧
    laterTexts = [correctedText, correctedText, correctedText] :=
  ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_{identifier}
end {NAMESPACE}
"""
    return proof.encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, offline=args.offline)
    payload = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(payload).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((REPORT, payload), (Path("evidence/cases/PublicWorkGuaranteeNumberCertificates.lean"), lean),
             (Path("evidence/history-public-work-guarantee-number-certificates.json"), manifest))
    if args.verify and any(path.read_bytes() != expected for path, expected in files):
        raise ValueError("The official source citation audit differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, expected in files:
            write_atomic(path, expected)
    print("Lean checked the single-character historical law-number discrepancy without axioms")


if __name__ == "__main__":
    main()
