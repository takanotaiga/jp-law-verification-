"""Audit two Company Act electronic-notice references predating e-Gov API coverage."""
import argparse
from datetime import date, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from .dated_enactment import xml_record
from .enactments import house_document
from .history_cessation import catalog
from .history_lookup import date_candidates
from .legacy_egov import captures, capture_time
from .legacy_location import project, statute_path
from .ndl_history import announcement_date, get_json
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


LAW = "417AC0000000086"
AUTHORITY = {"title": "会社法", "announcement": "平成17年7月26日法律第86号", "promulgated": "2005-07-26"}
SUMMARY = Path("evidence/history-source-unqualified-census-summary.json")
SUMMARY_SHA = "aed499210a3e7697ed7d85cb9a5faf3e72921c9aa63f91adac66faa3dc7b648a"
FIRST_XML = {"revision": f"{LAW}_20170401_428AC0000000062",
             "sha256": "1098fa7fe34d2f4eec5756c09a22566f66577c2a1b0341ca5821197eabc1e54e"}
API_FLOOR = "2017-04-01"
CITE = ["2", "", "34"]
ITEM = ["1", "34"]
JST = timezone(timedelta(hours=9))
LATEST = "平成二七年九月四日法律第六三号"
H1 = "60c23d7e2d919831b51df0141f19feffaeb0e57c2caeff23ce0c2cb74ef8b561"
H2 = "22b4c19dab894c54cbeb11591c4f8a5c503dbc1efe80fa8401cff1d9ef4113c6"
BRACKETS = {"2016-04-01": ("20160329190710", "20160420084119"),
            "2016-05-29": ("20160523211120", "20160613005854")}
WINDOW = {"from": "20160329", "through": "20160613",
          "captures": [{"timestamp": timestamp, "sha256": checksum}
                       for timestamp, checksum in zip(sum(BRACKETS.values(), ()), [H1, H1, H1, H2], strict=True)]}
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
ORIGINAL = ("16220050726086.htm", "5fba8e8c89efbd5d31dc3813566566d1a5fbb22fcd46be5b1c1b0c52f5254f94")
SOURCES = {
    "2016-04-01": ("15", "輸出入取引法", "昭和二十七年法律第二百九十九号", "第四百五条", "輸出組合",
                   ("16220050726087.htm", "1418e20943c72fe9b1965319cb980cdd7097466b7e50c0e1c6334ef59289382b"),
                   ("CA18360", "CA18364", "CA18365", "CA18368", "CA18369")),
    "2016-05-29": ("26", "消費生活協同組合法", "昭和二十三年法律第二百号", "第一条", "組合",
                   ("16620070516047.htm", "a0ab1d9cac8db7a442c29857ff1b23c72c58b87bde8bf33c8ee14a323d97ab0d"),
                   ("CA00003", "CA00097", "CA00098", "CA00101", "CA00102")),
}
AMENDMENTS = (
    ("0000136778", "2015-09-04", "18920150904063.htm", "0229757ba1de6eaa44267b46909396ba05eab655128c6e187367ffb1a6e10976",
     "附則九五条", "第九十五条　会社法の一部を次のように改正する。", "DA01213", "DA01214", "DB01215"),
    ("0000139711", "2016-06-03", "19020160603062.htm", "558cd64cfdab2d8b0ed518f7469a36b4a051f1cf8a9cb45e975425830c0c3ca5",
     "附則一二条", "第十二条　会社法（平成十七年法律第八十六号）の一部を次のように改正する。", "DA00441", "DA00442", "DB00443"),
)
NAMESPACE = "JPVerify.CompanyElectronicNoticeHistory"


def read_house(root, spec, *, offline):
    url = HOUSE + spec[0]
    if spec[0] == AMENDMENTS[0][2]:
        url = url.replace("/internet/", "/Internet/")
    return house_document(root, url, expected=spec[1], offline=offline, expanded_layout=True)


def physical_lines(text):
    return text.replace("\r", "").replace("\n", "")


def selected_item(article):
    # An unqualified item citation can use this paragraph only because the
    # whole contemporaneous article has exactly one paragraph or corresponding lead.
    if [row["address"] for row in article if len(row["address"]) == 1] != [["1"]]:
        raise ValueError("Article 2 does not have the reviewed single-paragraph context")
    result, = [row for row in article if row["address"] == ITEM]
    return result


def observations(root, *, offline):
    result = {}
    for raw, source in captures(root, statute_path(LAW), WINDOW, offline=offline):
        projection = project(raw, AUTHORITY, [CITE[0], "", ""])
        if projection.get("latest_amendment") != LATEST:
            raise ValueError("The legacy display has a different printed latest amendment")
        item = selected_item(archive_article(projection, CITE[0]))
        if item["label"] != "三十四" or len(item["anchors"]) != 1:
            raise ValueError("The numbered legacy item witness differs")
        day = capture_time(source["timestamp"]).astimezone(JST).date().isoformat()
        result[source["timestamp"]] = {"capture": source, "date_jst": day, "item": item,
                                       "printed_latest": projection["latest_amendment"]}
    return result


def rejected_asof(root, day, *, offline):
    url = f"{API}/law_data/{LAW}?asof={day}&response_format=xml"
    body_path = root / "api" / "asof-text" / LAW / f"{day}.company-history-rejection.xml"
    if body_path.exists():
        raw = body_path.read_bytes()
    elif offline:
        raise ValueError(f"Missing archived API rejection: {url}")
    else:
        try:
            with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=30):
                raise ValueError("The API now answers a date formerly below its floor")
        except HTTPError as exc:
            with exc:
                if exc.code != 400:
                    raise
                raw = exc.read()
    expected = f"<ErrorInfo><code>400044</code><message>法令の時点（asof）には{API_FLOOR}以降を指定してください。</message></ErrorInfo>"
    if raw.decode("utf-8") != expected or day >= API_FLOOR:
        raise ValueError("The archived API floor rejection differs")
    if not body_path.exists():
        write_atomic(body_path, raw)
    return {"date": day, "status": 400, "url": url, "raw": expected, "sha256": sha256(raw).hexdigest(),
            "archive": body_path.relative_to(root).as_posix()}


def source_clause(root, ref, *, offline):
    day = ref["asof"]
    article, name, law_number, amending_article, subject, public, anchors = SOURCES[day]
    raw, xml = xml_record(root, {"revision": ref["revision"], "sha256": ref["source_sha256"]}, offline=offline)
    item, = [row for row in xml_article(raw, article) if row["address"] == ["3", "3"]]
    text = item["text"]
    start, stop = ref["span"]
    if (xml["date"] != day or xml["law_number"] != law_number or item["sentences"] != [ref["path"]]
            or ref["address"] != CITE or ref["quote"] != "平成十七年法律第八十六号）第二条第三十四号"
            or not 0 <= start < stop <= len(text) or text[start:stop] != ref["quote"]):
        raise ValueError("Historical reference location or quote differs from the fixed census")

    document, public_source = read_house(root, public, offline=offline)
    heading, directive, parent, published_item, end = (document.paragraphs[document.at(a)] for a in anchors)
    scoped = document.section(parent[0], end[0])
    expected_directive = (
        ("第十五条第二項中", "同条に次の五項を加える。") if article == "15"
        else ("第二十六条第一項第十七号中", "同条第三項から第五項までを次のように改める。")
    )
    if (physical_lines(heading[1]) != f"{amending_article}　{name}（{law_number}）の一部を次のように改正する。"
            or not physical_lines(directive[1]).startswith(expected_directive[0])
            or not physical_lines(directive[1]).endswith(expected_directive[1])
            or not document.at(heading[0]) < document.at(directive[0]) < document.at(parent[0])
            or not physical_lines(parent[1]).startswith(f"３　{subject}は、公告方法として、")
            or [row[1].split("　", 1)[0] for row in scoped] != ["３", "一", "二", "三"]
            or not end[1].startswith("４　") or scoped[-1] != published_item
            or physical_lines(published_item[1]) != "三　" + text):
        raise ValueError("The House publication does not contain the reviewed scoped insertion")
    return {"title": name, "reference": ref, "address": [article, *item["address"]], "text": text, "xml": xml,
            "enactment": {"source": public_source, "heading": heading, "directive": directive, "paragraph": parent,
                          "item": published_item, "normalized_item": physical_lines(published_item[1])[2:]}}


def later_publications(root, *, offline):
    index, source = get_json(root, "detail/history", {"lawId": "0000102828"}, offline=offline)
    if source["sha256"] != "f49215848815b5a883148f0525a03f45dccc1e541a249648af25ee65e8a805df":
        raise ValueError("The NDL history differs from the pinned source")
    found = {}
    for event in index["data"]:
        day = announcement_date(event["announcement_disp"])
        if event["recognize_aspect"] == "改正" and day and "2015-01-01" <= day <= "2016-06-13":
            key = (event["revice_law_id"], day)
            if key in found:
                raise ValueError("Duplicate amendment in the NDL review window")
            found[key] = event
    if set(found) != {a[:2] for a in AMENDMENTS}:
        raise ValueError("The NDL amendment window differs from the pinned scope")
    rows = []
    for ndl, day, slug, checksum, note, heading, start, directive, stop in AMENDMENTS:
        doc, public = read_house(root, (slug, checksum), offline=offline)
        scope = doc.section(start, stop)
        event = found[ndl, day]
        if (note not in event["recognize_sentence"] or len(scope) != 2 or scope[0][1] != heading
                or scope[1][0] != directive or not scope[1][1].startswith("第九百四十三条第一号中")
                or not scope[1][1].endswith("に改める。")):
            raise ValueError("The published near-date amendment scope differs")
        rows.append({"date": day, "ndl_record": event, "house": public, "scope": scope, "target": ["943", "", "1"]})
    return {"source": source, "window": ["2015-01-01", "2016-06-13"], "amendments": rows}


def main_item(root, *, offline):
    document, house = read_house(root, ORIGINAL, offline=offline)
    section = document.section("CA00008", "CA00048")
    original = document.paragraphs[document.at("CA00046")]
    if (house["page_title"] != AUTHORITY["title"] or document.paragraphs[0][1] != "法律第八十六号（平一七・七・二六）"
            or section[0][1] != "第二条　この法律において、次の各号に掲げる用語の意義は、当該各号に定めるところによる。"
            or not section[-2] == original or not original[1].startswith("三十四　")):
        raise ValueError("The promulgated target item is outside the reviewed Article 2")
    _, printed = original
    raw, xml = xml_record(root, FIRST_XML, offline=offline)
    item = selected_item(xml_article(raw, CITE[0]))
    if xml["date"] != API_FLOOR or printed[4:] != item["text"]:
        raise ValueError("Original and first modern XML target item differ")
    return {"enactment": {"source": house, "item": original, "normalized_item": printed[4:]},
            "xml": {"source": xml, "item": item}, "text": item["text"]}


def match_definition(source, target):
    start = "電子公告　公告方法のうち、電磁的方法（"
    middle = "）により"
    marker = "であつて同号に規定するものをとる方法をいう。以下同じ。）"
    if not target.startswith(start) or marker not in source:
        raise ValueError("The reviewed definition presentation differs")
    methods, sep, rest = target[len(start):].partition(middle)
    technical, end, tail = rest.partition("であって法務省令で定めるものをとる方法をいう。")
    if (not sep or not end or tail or not methods.endswith("であって法務省令で定めるものをいう。以下同じ。")
            or source != "電子公告（公告方法のうち、電磁的方法（会社法（平成十七年法律第八十六号）第二条第三十四号に規定する電磁的方法をいう。"
                         + middle + technical + marker):
        raise ValueError("The source's two borrowed components do not match the target definition")
    return {"head": "電子公告", "method": {"term": "電磁的方法", "definition": methods, "authority": "法務省令"},
            "measure": {"operative_phrase": technical, "authority": "法務省令", "source_backreference": "同号"}}


def evaluate(root, *, offline):
    report_raw = SUMMARY.read_bytes()
    if sha256(report_raw).hexdigest() != SUMMARY_SHA:
        raise ValueError("The unqualified-item census summary differs from the fixed input")
    summary = json.loads(report_raw)
    unresolved = [row["source"] for row in summary["unresolved"] if row["status"] == "before-known-history"]
    if (summary["statuses"]["before-known-history"] != len(BRACKETS)
            or [r["asof"] for r in unresolved] != list(BRACKETS)
            or any(r["law_candidates"] != [LAW] for r in unresolved)):
        raise ValueError("The fixed unqualified-item census does not contain both reviewed references")
    path = root / "api" / "history" / f"{LAW}.json"
    url = f"{API}/law_revisions/{LAW}?response_format=json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, checksum = catalog(root, LAW)
    if (checksum != summary["history_catalog_sha256"][LAW]
            or date_candidates(rows, date.fromisoformat(API_FLOOR))["latest_dated_candidates"] != [FIRST_XML["revision"]]
            or any(date_candidates(rows, date.fromisoformat(day))["latest_dated_candidates"] for day in BRACKETS)):
        raise ValueError("The captured API catalogue does not have the reviewed date floor")
    target = main_item(root, offline=offline)
    events = later_publications(root, offline=offline)
    archived = observations(root, offline=offline)
    cases = []
    for ref in unresolved:
        day = ref["asof"]
        case = source_clause(root, ref, offline=offline)
        before, after = (archived[t] for t in BRACKETS[day])
        if (not before["date_jst"] < day < after["date_jst"]
                or any(row["item"]["text"] != target["text"] for row in (before, after))):
            raise ValueError("The target text or its historical date bounds do not match")
        cases.append({**case, "date_api": rejected_asof(root, day, offline=offline),
                      "capture_bracket": [before, after], "relationship": match_definition(case["text"], target["text"])})
    return {"law": LAW, "census": {"path": SUMMARY.as_posix(), "sha256": SUMMARY_SHA,
                                  "full_report_sha256": summary["report_sha256"]},
            "history": {"url": url, "sha256": checksum, "api_floor": API_FLOOR},
            "context": events, "resolved_address": [CITE[0], *ITEM], "target": target, "cases": cases,
            "status": "same-numbered-item-on-archived-displays-bracketing-both-citation-dates",
            "legal_applicability": "unverified",
            "limits": ["The dated archive observations and independent enactments establish the scoped item match.",
                       "The modern date-specific API has no selectable body on either date. No historical XML revision is inferred.",
                       "The source imports an electromagnetic-method definition and refers back to the technical measure in the same item.",
                       "Implementing ministerial orders, individual facts, and transitional application are outside this audit."]}


def generate(report):
    binding = {"report_sha256": sha256(json_bytes(report)).hexdigest(), "kind": report["status"], "law": LAW}
    identifier = sha256(json_bytes(binding)).hexdigest()

    def bracket(case):
        before, after = case["capture_bracket"]
        inputs = [str(int(day.replace("-", "")))
                  for day in (before["date_jst"], case["reference"]["asof"], after["date_jst"])]
        article, _, item = case["reference"]["address"]
        inputs += [str(int(article)), str(int(item))]
        inputs += [lean_list(row["item"]["address"], lambda value: str(int(value))) for row in (before, after)]
        inputs += [lean_string(row["item"]["text"]) for row in (before, after)]
        inputs += [lean_string(case["text"]), lean_string(case["enactment"]["normalized_item"])]
        return "⟨" + ", ".join(inputs) + "⟩"

    target = report["target"]
    lean = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192

structure Observation where
  before : Nat
  reference : Nat
  after : Nat
  citedArticle : Nat
  citedItem : Nat
  beforeAddress : List Nat
  afterAddress : List Nat
  beforeText : String
  afterText : String
  sourceXml : String
  sourceEnactment : String

def target : String := {lean_string(target["text"])}
def targetAddress : List Nat := {lean_list(report["resolved_address"], lambda value: str(int(value)))}
def observations : List Observation := {lean_list(report["cases"], bracket)}

theorem cert_{identifier} :
    target = {lean_string(target["enactment"]["normalized_item"])} ∧
    target = {lean_string(target["xml"]["item"]["text"])} ∧
    targetAddress = [2, 1, 34] ∧
    observations.length = 2 ∧
    observations.all (fun row => decide (row.before < row.reference ∧ row.reference < row.after) &&
      [row.citedArticle, 1, row.citedItem] == targetAddress &&
      row.beforeAddress == [1, row.citedItem] && row.afterAddress == [1, row.citedItem] &&
      row.beforeText == target && row.afterText == target && row.sourceXml == row.sourceEnactment) = true :=
  ⟨rfl, rfl, rfl, rfl, rfl⟩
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
    payload = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(payload).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    files = ((Path("evidence/history-company-electronic-notice.json"), payload),
             (Path("evidence/cases/CompanyElectronicNoticeHistoryCertificates.lean"), lean),
             (Path("evidence/history-company-electronic-notice-certificates.json"), manifest))
    if args.verify and any(path.read_bytes() != raw for path, raw in files):
        raise ValueError("The replay differs from the retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(output)
    if not args.verify:
        for path, raw in files:
            write_atomic(path, raw)
    print(f"Lean checked {len(result['cases'])} archived historical item brackets without axioms")


if __name__ == "__main__":
    main()
