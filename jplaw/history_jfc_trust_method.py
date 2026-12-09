"""Replay the pre-catalogue Trust Act reference in Japan Finance Corporation Act 54(1)."""

import argparse
from datetime import date, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .amendment_graph import numbered_footprint, printed
from .audit import independent
from .dated_enactment import chronological_bound, comparison_articles, original_articles, reviewed_events, xml_record
from .enactment_replay import load_document
from .enactments import house_document
from .history_cessation import catalog
from .history_lookup import date_candidates
from .history_target_refresh import verify_source_spans
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .ndl_history import lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


DAY = "2015-05-29"
LAW = "418AC0000000108"
SOURCE_LAW = "419AC0000000057"
SOURCE_REVISION = f"{SOURCE_LAW}_20150529_426AC0000000044"
TARGET_ADDRESS = ["3", "", "1"]
TARGET_NUMBER = "平成18年法律第108号"
SUMMARY = Path("evidence/history-source-new-unqualified-census-summary.json")
SUMMARY_HASH = "0d37fed44601fec8ed340e15d5f251df8c1afea0a4355e57f32dfa574a77dd83"
REVIEW = Path("research/trust-and-corporations-replay.json")
REVIEW_HASH = "b519553b248906d4a7b77a371454748ccc3835c01ac9767e46cc863807714f4d"
CATALOGUE_HASH = "e3cc4904a9ab69255ec7215223b0816f746f376a603ca8bad0a2de44b1e943ae"
CAPTURE = {"timestamp": "20150214055704", "sha256": "97f452619d67ed0093957b2f391f3e83513fad55496e30c425bf134b804080ad"}
CAPTURE_WINDOW = {"from": "20150101", "through": "20151005", "captures": [CAPTURE]}
ORIGINAL = ("16620070525057.htm", "eee267e4b36f98c3e74f131163eeadaf040761f5cc11086ab2cb601e82d7df2f")
AMENDMENT = ("18620140530044.htm", "6343899d3b806fa04cb201884dab05c89bb0866d88a00838fa3802516edd0860")
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/"
API_REJECTION = "e5425e1395f3a362aebfff0390b1e8cb7b396b2b3090f6cbaf5b6ec6c46c377d"
NAMESPACE = "JPVerify.JFCTrustMethodHistory"
REPORT = Path("evidence/history-jfc-trust-method.json")
LEAN = Path("evidence/cases/JFCTrustMethodHistoryCertificates.lean")
MANIFEST = Path("evidence/history-jfc-trust-method-certificates.json")
SCOPE = re.compile(
    r"公庫は、(?P<authorization>前条の規定による認可を受けて)(?P<assets>貸付債権等)について"
    r"信託法（(?P<quote>平成十八年法律第百八号）第三条第一号)に掲げる方法による信託"
    r"（(?P<restriction>信託会社等（別表第二の注（１１）に規定する信託会社等をいう。）との間で"
    r"(?P<relative>同号)に規定する信託契約を締結する方法によるものに限る。)）"
    r"(?P<trigger>をし、又は譲渡するときは、)"
    r"(?P<duty>当該信託の受託者又は当該貸付債権等の譲受人から当該貸付債権等に係る元利金の回収"
    r"その他回収に関する業務の全部を受託しなければならない。)"
)


def source_reference(raw):
    if sha256(raw).hexdigest() != SUMMARY_HASH:
        raise ValueError("The retained before-catalogue census has a different hash")
    row, = [entry for entry in json.loads(raw)["unresolved"]
            if entry["status"] == "before-known-history" and entry["source"]["revision"] == SOURCE_REVISION
            and entry["source"]["law_candidates"] == [LAW] and entry["source"]["address"] == TARGET_ADDRESS]
    return row["source"]


def source_scope(text, ref):
    match = SCOPE.fullmatch(text)
    if match is None or list(match.span("quote")) != ref["span"] or match["quote"] != ref["quote"]:
        raise ValueError("Article 54(1) named reference, local narrow scope, or collection duty differs")
    return {key: {"span": list(match.span(key)), "text": value} for key, value in match.groupdict().items()}


def source_article(root, ref, *, offline):
    raw, xml = xml_record(root, {"revision": ref["revision"], "sha256": ref["source_sha256"]}, offline=offline)
    verify_source_spans(root, [ref], explicit_addresses=True)
    para, = [row for row in xml_article(raw, "54") if row["address"] == ["1"]]
    if (xml["date"] != DAY or ref["asof"] != DAY or para["sentences"] != [ref["path"]]
            or xml["law_number"] != "平成十九年法律第五十七号" or xml["amendment"] != "平成二十六年法律第四十四号"):
        raise ValueError("Source edition date, title number, or active paragraph differs")
    source, edit = [house_document(root, HOUSE + filename, expected=checksum, offline=offline, expanded_layout=True)
                    for filename, checksum in (ORIGINAL, AMENDMENT)]
    doc, original = source
    anchor, enacted = doc.paragraphs[doc.at("CA00269")]
    head, separator, body = printed(enacted).partition("　")
    if head != "第五十四条" or not separator or body.count("注(11)") != 1:
        raise ValueError("Unexpected original Article 54 heading or display format")
    normalized = body.replace("注(11)", "注（１１）", 1)
    if normalized != para["text"]:
        raise ValueError("The named citation differs from the original Article 54(1) after display normalization")
    doc, amendment = edit
    block = doc.section("DA00590", "DB00592")
    if (block[0][1] != "第十四条　株式会社日本政策金融公庫法の一部を次のように改正する。"
            or len(block) != 2 or not block[1][1].startswith("第六十三条第二項中")):
        raise ValueError("Source-edition amendment does not have the reviewed Article 63(2) scope")
    return {"xml": xml, "reference": ref, "paragraph": para, "scope": source_scope(para["text"], ref),
            "original": {"publication": original, "anchor": anchor, "printed": enacted, "comparison": normalized},
            "amendment": {"publication": amendment, "block": block}}


def asof_rejection(root, *, offline):
    url = f"{API}/law_data/{LAW}?asof={DAY}&response_format=xml"
    path = root / "api" / "asof-text" / LAW / f"{DAY}.trust-catalogue-rejection.xml"
    if not path.exists():
        if offline:
            raise ValueError("The pinned e-Gov date-endpoint rejection is absent")
        try:
            with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=30) as response:
                raise ValueError(f"The pre-floor as-of query unexpectedly returned HTTP {response.status}")
        except HTTPError as error:
            body = error.read()
            if error.code != 400 or sha256(body).hexdigest() != API_REJECTION:
                raise ValueError("Unexpected e-Gov HTTP error response") from error
            write_atomic(path, body)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != API_REJECTION:
        raise ValueError("The date-endpoint rejection bytes differ")
    return {"url": url, "archive": path.relative_to(root).as_posix(), "sha256": API_REJECTION,
            "http_status": 400, "body": raw.decode()}


def reconcile_target(original, archived, comparison):
    addresses = [[1, 0], [1, 1], [1, 2], [1, 3]]
    if ([r["address"] for r in original] != addresses or [r["address"] for r in comparison] != addresses
            or [r["address"] for r in archived] != [["1"], ["1", "1"], ["1", "2"], ["1", "3"]]
            or [r["label"] for r in archived] != ["第三条", "一", "二", "三"]):
        raise ValueError("Trust Act Article 3 does not have one paragraph and three ordered items")
    matched = [row["text"] for row in original]
    if [row["text"] for row in archived] != matched or [row["text"] for row in comparison] != matched:
        raise ValueError("Trust Act Article 3 wording differs between its three sources")
    if "（以下「信託契約」という。）を締結する方法" not in matched[1]:
        raise ValueError("The numbered target no longer defines the contractual trust method")
    return {"address": TARGET_ADDRESS, "paragraph": 1, "item": 1, "text": matched[1]}


def target_article(root, *, offline):
    if digest(REVIEW) != REVIEW_HASH:
        raise ValueError("The reused Trust Act publication index changed")
    configs = json.loads(REVIEW.read_bytes())
    review, = [row for row in configs["laws"] if row["law"] == LAW]
    docs = {key: load_document(root, configs["publications"][key], offline=offline)
            for key in [review["ndl_id"], *[event["ndl_id"] for event in review["events"]]]}
    ndl = lookup(root, TARGET_NUMBER, offline=offline)
    authority, = ndl["matches"]
    if (authority["ndl_id"] != review["ndl_id"] or authority["promulgated"] != "2006-12-15"
            or authority["sources"]["history"]["sha256"] != "10dc926ff6e32504baef99505737026d3eb38e9b6b5156fe85c3eef66e32c398"):
        raise ValueError("The pinned NDL identity and amendment inventory differ")
    doc, original_source = docs[authority["ndl_id"]]
    originals = original_articles(doc, {"3": ["CA00023", "CB00027"]})[3]
    commencement = doc.paragraphs[doc.at(review["commencement_anchor"])]
    latest_commencement = chronological_bound(authority["promulgated"], commencement[1])
    transition = doc.paragraphs[doc.at("DA01493")]
    if not transition[1].startswith("２　第三条第三号の規定は、この法律の施行の日から起算して一年を経過する日まで"):
        raise ValueError("The original delayed application is specific to Article 3(3)")
    history_url = f"{API}/law_revisions/{LAW}?response_format=json"
    history_path = root / "api" / "history" / f"{LAW}.json"
    if not history_path.exists() and not offline:
        fetch(history_url, history_path)
    rows, history_hash = catalog(root, LAW)
    candidacy = date_candidates(rows, date.fromisoformat(DAY))
    raw, xml = xml_record(root, review["comparison"], offline=offline)
    earliest = min(rows, key=lambda row: row["amendment_enforcement_date"])["law_revision_id"]
    if history_hash != CATALOGUE_HASH or candidacy["latest_dated_candidates"] or earliest != xml["revision"]:
        raise ValueError("The dated target selection does not match the first pinned catalogue edition")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    comparison = comparison_articles(nodes, sentences, [3])[3]
    # Retain the existing source bindings for the complete NDL inventory. No
    # amendment step in that inventory acts on Article 3 in the scoped blocks.
    selected = {**review, "events": [{key: value for key, value in event.items() if key != "patch"}
                                    for event in review["events"]]}
    edges, operations = reviewed_events(selected, authority, xml["date"], docs, {}, {3: originals})
    if operations:
        raise ValueError("The target replay unexpectedly contains an amendment operation")
    amendments = []
    for edge in edges:
        footprint = numbered_footprint(edge["source_block"][1:], [])
        if footprint.reaches(3):
            raise ValueError("A target amendment can reach Article 3 during the observation window")
        source = docs[edge["catalog_event"]["related_ndl_id"]][1]
        amendments.append({**edge, "publication": source, "candidate_articles": list(footprint.articles),
                           "candidate_ranges": [list(bounds) for bounds in footprint.ranges]})
    (legacy_raw, legacy_source), = captures(root, statute_path(LAW), CAPTURE_WINDOW, offline=offline)
    legacy_day = capture_time(legacy_source["timestamp"]).astimezone(timezone(timedelta(hours=9))).date().isoformat()
    legacy = project(legacy_raw, authority, ["3", "", ""])
    archived = archive_article(legacy, "3")
    if not latest_commencement < legacy_day < DAY < xml["date"]:
        raise ValueError("The historical date is outside the independently bracketed period")
    return {"item": reconcile_target(originals, archived, comparison),
            "original": {"publication": original_source, "units": originals, "commencement": commencement,
                         "commenced_by": latest_commencement, "separate_item_3_transition": transition},
            "legacy": {"capture": legacy_source, "date_jst": legacy_day, "units": archived,
                       "latest_amendment": legacy["latest_amendment"], "pending_amendments": legacy["printed_uncommenced"]},
            "comparison": {"xml": xml, "units": comparison}, "amendments": amendments,
            "ndl_sources": {"search": ndl["search"], **authority["sources"]},
            "catalogue": {"url": history_url, "sha256": history_hash, "candidates": candidacy},
            "unavailable_exact_date_api": asof_rejection(root, offline=offline)}


def evaluate(root, *, offline):
    ref = source_reference(SUMMARY.read_bytes())
    return {"status": "bracketed-numbered-reference-with-explicit-contract-restriction", "date": DAY,
            "source": source_article(root, ref, offline=offline), "target": target_article(root, offline=offline),
            "census_summary_sha256": SUMMARY_HASH, "amendment_review_sha256": REVIEW_HASH,
            "legal_applicability": "unverified",
            "limits": ["The dated source XML and original Article 54(1) contain the same authorization condition, explicit restriction and collection-duty clause.",
                       "The target article is reconstructed from promulgation, captured legacy display, first retained XML and the reviewed NDL amendment inventory. No date-specific API body exists for the requested date.",
                       "The recorded wording applies only to the named trust or assignment clause. Qualifying counterparties, authorization facts, exemptions and applicability to a particular transaction are unverified."]}


def generate(report):
    source, target = report["source"], report["target"]
    report_hash = sha256(json_bytes(report)).hexdigest()
    kinds = ("numbered-source-spans", "three-source-target-and-bracket", "amendment-number-scope")
    bindings = {}
    for kind in kinds:
        binding = {"kind": kind, "report_sha256": report_hash}
        bindings[sha256(json_bytes(binding)).hexdigest()] = binding
    reference, matching, scope = bindings

    def span(row):
        left, right = row["span"]
        return f"({left}, {right}, {lean_string(row['text'])})"

    def scope_test(row):
        articles = lean_list(row["candidate_articles"], str)
        ranges = lean_list(row["candidate_ranges"], lambda pair: f"({pair[0]}, {pair[1]})")
        return f"JPVerify.AmendmentScope.separate [3] {articles} {ranges}"

    def texts(place):
        return lean_list(target[place]["units"], lambda unit: lean_string(unit["text"]))

    before, middle, after = (value.replace("-", "") for value in
                             (target["legacy"]["date_jst"], report["date"], target["comparison"]["xml"]["date"]))
    spans = sorted(source["scope"].values(), key=lambda row: row["span"])
    return f"""import JPVerify.AmendmentScope

namespace {NAMESPACE}
set_option maxRecDepth 8192

private def matchesSpan (text : String) (span : Nat × Nat × String) : Bool :=
  ((text.toList.drop span.1).take (span.2.1 - span.1)) == span.2.2.toList

theorem cert_{reference} :
  {lean_string(source['original']['comparison'])} = {lean_string(source['paragraph']['text'])} ∧
  (List.all {lean_list(spans, span)} (matchesSpan {lean_string(source['paragraph']['text'])})) = true :=
  ⟨rfl, rfl⟩
#print axioms cert_{reference}

private def publication : List String := {texts('original')}
private def archived : List String := {texts('legacy')}
private def laterXml : List String := {texts('comparison')}

theorem cert_{matching} :
  publication = archived ∧ archived = laterXml ∧
  publication[1]? = some {lean_string(target['item']['text'])} ∧ {before} < {middle} ∧ {middle} < {after} :=
  ⟨rfl, rfl, rfl, by decide, by decide⟩
#print axioms cert_{matching}

theorem cert_{scope} :
  ({lean_list(target['amendments'], scope_test)} : List Bool).all id = true := rfl
#print axioms cert_{scope}

end {NAMESPACE}
""".encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = ((REPORT, raw), (LEAN, lean), (MANIFEST, manifest))
    if args.verify and any(path.read_bytes() != data for path, data in artifacts):
        raise ValueError("The source and historical Trust Act replay differ from the retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / LEAN.name
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(log)
    if not args.verify:
        for path, data in artifacts:
            write_atomic(path, data)
    print("One addressed historical Trust Act citation, four units from three sources, five amendment scopes and three axiom-free Lean certificates")


if __name__ == "__main__":
    main()
