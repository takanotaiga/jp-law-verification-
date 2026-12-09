"""Verify the dated electronic-notice delegations and distinct interruption provisions."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_inventory import xml_supplements
from .audit import independent
from .dated_enactment import xml_record
from .delegated_bond_exception import read_edition
from .history_cessation import catalog
from .history_company_electronic_notice import (
    AUTHORITY, ORIGINAL, evaluate as evaluate_base, physical_lines, read_house,
)
from .history_lookup import date_candidates
from .legacy_location import project
from .ndl_history import announcement_date, get_json
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


BASELINE = Path("evidence/history-company-electronic-notice.json")
BASELINE_SHA = "d827f55c0acef2136a178664f5494f63f9817958dc051f7ca477c909777d99af"
RULE = "418M60000010012"
RULE_EDITION = ("会社法施行規則", f"{RULE}_20160301_427M60000010061",
                "6bb9ba21d794e8d8f9052a8a0f1f4b2dbfe805d59d4d975a024388a85255a970",
                "93a46e01e59d9e4cba1c569c3737852fa3f996a35473ee4753a7cf4fa77b412f")
SURVEY = ("電子公告規則", "418M60000010014_20160301_427M60000010061",
          "ce9851c57c789b2b815fddf54175964a3100a312d77d64d6b285e2b4aba77118",
          "516e4c78dd897418dd7931a822563b994957ec66d5bac48f6204fde543456f0d")
ORDERS = (
    ("会社法施行令", "417CO0000000364_20080401_420CO0000000100",
     "a6af1654acea9170de034ad09f9e960473b61f150a3cb03ed6ce4edd42478d34",
     "8d4c9d81d5db72810a1b768f46c3ffd1187a3674c367ddb01442e1c31eb98ebf"),
    ("輸出入取引法施行令", "330CO0000000244_20071001_419CO0000000235",
     "520b3dd724e1afc3c3621514769fec1b5446531af2dad999413b2a9f4f538da2",
     "1e7dc0cbdc341b35d0217fe6e91197472a0ff20d3b729d7fc6fc63e84608c300"),
    ("消費生活協同組合法施行令", "419CO0000000373_20150501_427CO0000000036",
     "093497f7abb19c147886521779eb7717dc1e761164b14bcc423f3e1073b531a6",
     "576520e93dcf50fbdae2226201d2bc85fdb49cb0869b879cb03b80418052ea4c"),
)
JLT_SPEC = {
    "id": 3253, "last_amendment": "平成27年法務省令第6号",
    "download": "/ja/laws/download/3253/13/h18Cod00120203je13.0_h27O6.txt",
    "text_sha256": "cf4ec8b30f3269ed4bfa0511880ff3790c58539d43515e9ab07966a5819e59cb",
}
NOTICE_AUTHORITY = ("会社法（平成十七年法律第八十六号）及び会社法施行令（平成十七年政令第三百六十四号）"
                    "の規定に基づき、会社法施行規則を次のように定める。")
DELEGATION_LEAD = "法第二条第三十四号に規定する"
METHOD_DELEGATION = "電子情報処理組織を使用する方法その他の情報通信の技術を利用する方法であって法務省令で定めるもの"
PUBLIC_DEVICE = "インターネットに接続された自動公衆送信装置を使用するもの"
FORMER_ARTICLE = "前条第一項第一号ロ"
PRINTABILITY = "前項各号に掲げる方法は、受信者がファイルへの記録を出力することにより書面を作成することができるものでなければならない。"
SAFE_HARBOR = (
    "公告の中断が生ずることにつき会社が善意でかつ重大な過失がないこと又は会社に正当な事由があること。",
    "公告の中断が生じた時間の合計が公告期間の十分の一を超えないこと。",
    "会社が公告の中断が生じたことを知った後速やかにその旨、公告の中断が生じた時間及び公告の中断の内容を当該公告に付して公告したこと。",
)
TECHNICAL = "必要な技術的読替えは、政令で定める。"
NAMESPACE = "JPVerify.CompanyElectronicNoticeDelegation"


def select_edition(root, spec, days, *, offline):
    title, revision, checksum, history_sha = spec
    law = revision.split("_")[0]
    path = root / "api" / "history" / f"{law}.json"
    url = f"{API}/law_revisions/{law}?response_format=json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, catalog_sha = catalog(root, law)
    dates = [date_candidates(rows, date.fromisoformat(day)) for day in days]
    if catalog_sha != history_sha or any(item["latest_dated_candidates"] != [revision] for item in dates):
        raise ValueError(f"The captured history selects another edition of {title}")
    raw, metadata = xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
    instrument = api_law(raw, revision)
    if instrument.findtext("LawBody/LawTitle") != title:
        raise ValueError(f"The XML title differs: {title}")
    return raw, instrument, {"title": title, "catalogue": {"url": url, "sha256": catalog_sha, "dates": dates},
                             "xml": metadata}


def use_terms(article_222, article_223):
    if ([row["address"] for row in article_222] != [["1"], ["1", "1"], ["1", "1", "1"],
                                                   ["1", "1", "2"], ["1", "2"], ["2"]]
            or [row["address"] for row in article_223] != [["1"]]):
        raise ValueError("The delegated rule has a different numbered structure")
    lead, systems, send, browse, medium, printable = (row["text"] for row in article_222)
    measure, = (row["text"] for row in article_223)
    if (lead != DELEGATION_LEAD + METHOD_DELEGATION + "は、次に掲げる方法とする。"
            or systems != "電子情報処理組織を使用する方法のうちイ又はロに掲げるもの"
            or not send.endswith("を通じて送信し、受信者の使用に係る電子計算機に備えられたファイルに記録する方法")
            or not browse.endswith("閲覧に供し、当該情報の提供を受ける者の使用に係る電子計算機に備えられたファイルに当該情報を記録する方法")
            or not medium.startswith("磁気ディスクその他これに準ずる方法により")
            or not medium.endswith("に情報を記録したものを交付する方法")
            or printable != PRINTABILITY
            or measure != DELEGATION_LEAD + f"措置であって法務省令で定めるものは、{FORMER_ARTICLE}に掲げる方法のうち、{PUBLIC_DEVICE}による措置とする。"):
        raise ValueError("The delegation, qualification or relative method reference differs")
    return {"statutory_address": ["2", "1", "34"], "method_paths": [["222", *row["address"]] for row in (article_222[2], article_222[3], article_222[4])],
            "all_methods_qualification": ["222", "2"], "measure": ["223", "1"],
            "measure_requires_method_branch": ["222", "1", "1", "2"], "relative_expression": FORMER_ARTICLE,
            "measure_additional_condition": PUBLIC_DEVICE}


def ministry_comparison(root, article_222, article_223, *, offline):
    raw, source = read_edition(root, JLT_SPEC, offline=offline)
    lines = raw.decode("utf-8-sig").splitlines()
    prefixes = ("第二百二十二条　", "一　", "イ　", "ロ　", "二　", "２　", "第二百二十三条　")
    start, = [index for index, text in enumerate(lines) if text.startswith(prefixes[0])]
    offsets = (0, 2, 4, 6, 8, 10, 14)
    results = []
    for offset, prefix, xml in zip(offsets, prefixes, (*article_222, *article_223), strict=True):
        index = start + offset
        line = lines[index]
        if line != prefix + xml["text"]:
            raise ValueError("The Ministry's earlier Japanese edition differs from the e-Gov clause")
        results.append({"line": index + 1, "printed": line, "text": line.removeprefix(prefix)})
    return {"source": source, "japanese_lines": results}


def commencement(root, raw, instrument, *, offline):
    supplement = instrument.find("LawBody/SupplProvision")
    initial = supplement.findtext("Article/Paragraph/ParagraphSentence/Sentence")
    edition = xml_supplements(raw)["平成27年法務省令第61号"]
    amendment, = edition["opening_sentences"]
    historical_xml, wire = xml_record(root, {"revision": "414CO0000000362_20260401_507CO0000000234",
                                           "sha256": "f877ee4d2f79992fb965bc7cfcfcdb277669b48064fdd7cc0e52d0b9ef34ed01"}, offline=offline)
    confirming = xml_supplements(historical_xml)["平成18年政令第174号"]
    attestation, = confirming["opening_sentences"]
    ndl, ndl_source = get_json(root, "detail/lawDetail", {"lawId": "0000105354"}, offline=offline)
    order, = ndl["data"]
    if (initial != "この省令は、法の施行の日から施行する。"
            or amendment["text"] != "この省令は、平成二十八年三月一日から施行する。"
            or attestation["text"] != "この政令は、会社法の施行の日（平成十八年五月一日）から施行する。"
            or ndl_source["sha256"] != "599b65a57f55a93a79cde1d1a3cb55102558f80ee3bb5d410aa43aef720f6b71"
            or order["announcement_disp"] != "平成18年3月29日政令第77号" or order["law_nm"] != "会社法の施行期日を定める政令"):
        raise ValueError("The commencement clauses or setting-order inventory differ")
    return {"initial_clause": initial, "initial_date": announcement_date("平成十八年五月一日"),
            "effective_amendment": edition, "edition_date": announcement_date("平成二十八年三月一日"),
            "date_attestation": {"xml": wire, "clause": confirming},
            "setting_order": {**ndl_source, "announcement": order["announcement_disp"], "title": order["law_nm"]},
            "setting_order_original_text": "not-acquired"}


def scoped_interruptions(root, base, *, offline):
    seen = {}
    projected = {}
    for capture in (row for case in base["cases"] for row in case["capture_bracket"]):
        source = capture["capture"]
        checksum = source["sha256"]
        if checksum not in projected:
            raw = (root / source["archive"]).read_bytes()
            if sha256(raw).hexdigest() != checksum:
                raise ValueError("Archive changed after the baseline replay")
            body = archive_article(project(raw, AUTHORITY, ["940", "", ""]), "940")
            items = [row for row in body if row["address"][0] == "3"]
            recognized = archive_article(project(raw, AUTHORITY, ["943", "", ""]), "943")
            recognized_item, = [row for row in recognized if row["address"] == ["1", "1"]]
            projected[checksum] = {"article_940_3": items, "article_943_1": recognized_item}
        seen[source["timestamp"]] = {"source": source, "date_jst": capture["date_jst"], **projected[checksum]}
    observations = list(seen.values())
    items = observations[0]["article_940_3"]
    head = items[0]["text"]
    document, house = read_house(root, ORIGINAL, offline=offline)
    enacted = document.section("CA05601", "CA05605")
    if ([row["address"] for row in items] != [["3"], ["3", "1"], ["3", "2"], ["3", "3"]]
            or any(row["article_940_3"] != items for row in observations)
            or not head.startswith("前二項の規定にかかわらず、これらの規定により")
            or not head.endswith("次のいずれにも該当するときは、その公告の中断は、当該公告の効力に影響を及ぼさない。")
            or [row["text"] for row in items[1:]] != list(SAFE_HARBOR)
            or [row[1].split("　", 1)[1] for row in enacted] != [row["text"] for row in items]):
        raise ValueError("The interruption safeguard differs from the bracketing and enacted readings")
    return {"capture_projections": observations, "original": {"source": house, "paragraph": enacted},
            "condition_count": len(SAFE_HARBOR), "maximum_interruption_fraction": [1, 10]}


def host_scopes(root, base, interruption, *, offline):
    hosts = []
    item_texts = [r["article_943_1"]["text"] for r in interruption["capture_projections"]]
    for case in base["cases"]:
        article, _, _ = case["address"]
        ref = case["reference"]
        raw, source = xml_record(root, {"revision": ref["revision"], "sha256": ref["source_sha256"]}, offline=offline)
        units = [row for row in xml_article(raw, article) if row["address"][0] in {"3", "4", "5", "6"}]
        by_address = {tuple(row["address"]): row["text"] for row in units}
        fallback = by_address[("4",)]
        continuation = by_address[("5",)]
        adoption = by_address[("6",)]
        rewrites = re.findall(r"「([^」]+)」とあるのは[、]?「([^」]+)」と読み替える", adoption)
        before, after = rewrites[0] if len(rewrites) == 1 else ("", "")
        lead = interruption["capture_projections"][0]["article_940_3"][0]["text"]
        recognized = {"15": "輸出入取引法（昭和二十七年法律第二百九十九号）第十五条第六項",
                      "26": "消費生活協同組合法（昭和二十三年法律第二百号）第二十六条第六項"}[article]
        if (by_address[("3", "1")] != "官報に掲載する方法"
                or by_address[("3", "2")] != "時事に関する事項を掲載する日刊新聞紙に掲載する方法"
                or by_address[("3", "3")] != case["text"] or "いずれかを定款で定めることができる。" not in by_address[("3",)]
                or "事故その他やむを得ない事由によつて電子公告による公告をすることができない場合" not in fallback
                or not fallback.endswith("同項第一号又は第二号に掲げる方法のいずれかを定めることができる。")
                or not continuation.endswith("継続して電子公告による公告をしなければならない。")
                or not by_address[("5", "1")].endswith("当該期間を経過する日")
                or not by_address[("5", "2")].endswith("当該公告の開始後一月を経過する日")
                or "会社法第九百四十条第三項" not in adoption or "の規定を準用する。" not in adoption
                or not adoption.endswith(TECHNICAL) or not before or not lead.startswith(before)
                or not after.startswith(case["title"] + {"15": "第十五条", "26": "第二十六条"}[article] + "第五項")
                or any(recognized not in text or "電子公告関係規定」と総称する。" not in text for text in item_texts)):
            raise ValueError("A source's permission, continuity rule, recognized scope or substitution differs")
        hosts.append({"source": source, "title": case["title"], "article": article, "units": units,
                      "interruption_substitution": {"before": before, "after": after, "result": after + lead[len(before):]},
                      "recognized_in_company_943": recognized, "technical_substitution_delegation": TECHNICAL})
    return hosts


def survey_scope(root, days, *, offline):
    raw, instrument, source = select_edition(root, SURVEY, days, offline=offline)
    purpose, = xml_article(raw, "1")
    definition, = [row for row in xml_article(raw, "2") if row["address"] == ["1", "1"]]
    disclosure, = [row for row in xml_article(raw, "3") if row["address"] == ["2"]]
    if (not instrument.findtext("LawBody/EnactStatement").endswith("電子公告規則を次のように定める。")
            or "法第九百四十三条第一号に規定する電子公告関係規定" not in purpose["text"]
            or not definition["text"].startswith("電子公告　法第二条第三十四号（電子公告関係規定を定める法律において引用する場合を含む。")
            or "電磁的方法（法第二条第三十四号に規定する電磁的方法をいう。）" not in disclosure["text"]):
        raise ValueError("The investigation regulation's dependent scope differs")
    return {"source": source, "purpose": purpose, "definition": definition, "submission": disclosure}


def compare_orders(root, days, *, offline):
    result = []
    for spec in ORDERS:
        raw, instrument, source = select_edition(root, spec, days, offline=offline)
        _, _, sentences = independent(raw)
        signatures = ("法第二条第三十四号に規定する", "法第十五条第六項", "法第二十六条第六項",
                      "第九百四十条第三項", PUBLIC_DEVICE)
        mentions = [{"path": path, "text": text} for path, text in sentences.items()
                    if any(signature in text for signature in signatures)]
        result.append({**source, "enactment_statement": instrument.findtext("LawBody/EnactStatement"),
                       "examined_sentences": len(sentences), "search_fragments": signatures, "exact_mentions": mentions})
    return result


def evaluate(root, *, offline):
    base_bytes = BASELINE.read_bytes()
    if sha256(base_bytes).hexdigest() != BASELINE_SHA or json_bytes(evaluate_base(root, offline=offline)) != base_bytes:
        raise ValueError("The primary historical citation audit does not reproduce")
    base = json.loads(base_bytes)
    days = [case["reference"]["asof"] for case in base["cases"]]
    raw, instrument, source = select_edition(root, RULE_EDITION, days, offline=offline)
    authority = instrument.findtext("LawBody/EnactStatement")
    if authority != NOTICE_AUTHORITY:
        raise ValueError("The Ministry of Justice regulation has a different enabling recital")
    article_222, article_223 = [xml_article(raw, number) for number in ("222", "223")]
    conditions = use_terms(article_222, article_223)
    alternate = ministry_comparison(root, article_222, article_223, offline=offline)
    dates = commencement(root, raw, instrument, offline=offline)
    interruption = scoped_interruptions(root, base, offline=offline)
    hosts = host_scopes(root, base, interruption, offline=offline)
    return {"status": "dated-delegations-and-conditional-relationships-source-bound", "legal_applicability": "unverified",
            "base": {"path": BASELINE.as_posix(), "sha256": BASELINE_SHA}, "dates": days,
            "regulation": {"source": source, "recital": authority, "method": article_222, "measure": article_223},
            "relationships": conditions, "ministry_comparison": alternate, "commencement": dates,
            "host_scopes": hosts, "interruption": interruption, "investigation_regulation": survey_scope(root, days, offline=offline),
            "cabinet_orders": compare_orders(root, days, offline=offline),
            "limits": ["The exact pre-catalogue Company Act body remains unavailable from the modern as-of selector.",
                       "The method rule and the public-measure branch are checked independently. A technical branch match alone does not establish qualification under the method rule.",
                       "The categorical method flags abstract the source phrases, including receiver recording. The model requires a printable capability, not actual printing.",
                       "The dated host statutes authorize a distinct fallback and incorporate an interruption safe harbor, subject to the printed qualifiers.",
                       "The interruption model applies its printed conditions after an interruption has been established. Its durations are aggregate nonnegative integers in a common unit and its notice period is positive.",
                       "The source-specific rewrites substitute only the printed text and preserve other terms, including 会社. The checked orders and signature scan do not establish corpus-wide absence of any further technical substitutions or determine their effect.",
                       "The setting order is indexed by NDL and the date is attested by a separate published order's commencement clause. The original setting order text is unverified.",
                       "Facts, valid bylaw adoption, individual notice effectiveness and unexamined transitional measures are outside this audit."]}


def generate(report):
    report_sha = sha256(json_bytes(report)).hexdigest()
    bindings = {}
    for claim in ("two-delegations-and-relative-address", "conditional-method-and-interruption-boundaries"):
        binding = {"report_sha256": report_sha, "kind": claim}
        bindings[sha256(json_bytes(binding)).hexdigest()] = binding
    structural, semantic = bindings
    rule = report["regulation"]
    relation = report["relationships"]
    method, measure = rule["method"], rule["measure"]
    ministry = report["ministry_comparison"]["japanese_lines"]
    def numbers(items):
        return lean_list(items, lambda part: str(int(part)))

    attempts = lean_list(relation["method_paths"], numbers)
    ministry_text = lean_list(ministry, lambda row: lean_string(row["text"]))
    xml_text = lean_list(method + measure, lambda row: lean_string(row["text"]))
    numerator, denominator = report["interruption"]["maximum_interruption_fraction"]
    lean = f"""namespace {NAMESPACE}
set_option maxRecDepth 8192

def statutoryAddress : List Nat := {numbers(relation["statutory_address"])}
def methodAddresses : List (List Nat) := {attempts}
def measureAddress : List Nat := {numbers(relation["measure"])}
def relativeReference : List Nat := {numbers(relation["measure_requires_method_branch"])}
def qualificationAddress : List Nat := {numbers(relation["all_methods_qualification"])}
def regulation : List String := {xml_text}
def ministryComparison : List String := {ministry_text}

theorem cert_{structural} :
    statutoryAddress = [2, 1, 34] ∧
    methodAddresses = [[222, 1, 1, 1], [222, 1, 1, 2], [222, 1, 2]] ∧
    measureAddress = [223, 1] ∧ qualificationAddress = [222, 2] ∧
    relativeReference = [222, 1, 1, 2] ∧
    methodAddresses.contains relativeReference = true ∧ regulation = ministryComparison :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_{structural}

structure Method where
  directAndRecorded : Bool
  viewAndRecorded : Bool
  deliveredRecord : Bool
  outputCapable : Bool
  onlinePublicDevice : Bool

def methodQualification (facts : Method) : Bool :=
  (facts.directAndRecorded || facts.viewAndRecorded || facts.deliveredRecord) && facts.outputCapable

def measureBranch (facts : Method) : Bool :=
  facts.viewAndRecorded && facts.onlinePublicDevice

def scopedPublication (facts : Method) : Bool :=
  methodQualification facts && measureBranch facts

def interruptionWithinLimit (period interruption : Nat) : Bool :=
  decide (0 < period ∧ {denominator} * interruption ≤ {numerator} * period)

def safeInterruption (period interruption : Nat) (goodFaith noGrossNegligence justCause promptDisclosure : Bool) : Bool :=
  ((goodFaith && noGrossNegligence) || justCause) && interruptionWithinLimit period interruption && promptDisclosure

def permittedFallback (electedElectronic unableForUnavoidableCause fallbackInBylaws : Bool) : Bool :=
  electedElectronic && unableForUnavoidableCause && fallbackInBylaws

theorem cert_{semantic} :
    (∀ facts : Method, scopedPublication facts = true →
      methodQualification facts = true ∧ measureBranch facts = true) ∧
    methodQualification ⟨false, false, true, true, false⟩ = true ∧
    measureBranch ⟨false, false, true, true, false⟩ = false ∧
    measureBranch ⟨false, true, false, false, true⟩ = true ∧
    scopedPublication ⟨false, true, false, false, true⟩ = false ∧
    scopedPublication ⟨false, true, false, true, true⟩ = true ∧
    safeInterruption 100 10 true true false true = true ∧
    safeInterruption 100 10 false false true true = true ∧
    safeInterruption 100 11 true true true true = false ∧
    safeInterruption 100 10 true false false true = false ∧
    safeInterruption 100 10 true true true false = false ∧
    permittedFallback true true false = false ∧ permittedFallback true true true = true := by
  refine ⟨?_, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
  intro facts qualifies
  change (methodQualification facts && measureBranch facts) = true at qualifies
  generalize methodQualification facts = method at qualifies ⊢
  generalize measureBranch facts = measure at qualifies ⊢
  cases method <;> cases measure
  · cases qualifies
  · cases qualifies
  · cases qualifies
  · exact ⟨rfl, rfl⟩
#print axioms cert_{semantic}
end {NAMESPACE}
"""
    return lean.encode(), bindings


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
    files = ((Path("evidence/history-company-notice-delegation.json"), payload),
             (Path("evidence/cases/CompanyElectronicNoticeDelegationCertificates.lean"), lean),
             (Path("evidence/history-company-notice-delegation-certificates.json"), manifest))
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
    print(f"Lean checked {len(bindings)} delegated relationship and interruption certificates without axioms")


if __name__ == "__main__":
    main()
