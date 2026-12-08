"""Bind two historical fee provisions and check their conditions and arithmetic in Lean."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import house_document
from .replacement_baseline import text_at
from .prove import check, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.ElectronicFilingFeeCertificates"
VESSEL = "132M10001000024"
HYDRO = "203M10001000011"
TARGET = "414AC0000000151"
SENTENCE = "/ParagraphSentence[1]/Sentence[1]"
PARAGRAPH = "/Paragraph[1]"
CONTEXT = "第三条第一項ノ規定ニ依リ同項ニ規定スル電子情報処理組織ヲ使用シテ"
EXCLUSION = ("別表の上欄に掲げる法律の同表の中欄に掲げる規定に基づく手続等については、"
             "それぞれ同表の下欄に定めるこの法律の規定は、適用しない。")
VESSEL_AMOUNTS = (rf"({NUM})円（{{reference}}（以下「電子情報処理組織ニ依リ」ト謂フ）"
                  rf"登録ヲ申請スル場合ニ於テハ({NUM})円）")
HYDRO_AMOUNTS = (rf"{{reference}}前条ノ申請ヲ為ス場合ニ於ケル第一項ノ規定ノ適用ニ付テハ"
                 rf"同項中「({NUM})円」トアルハ「({NUM})円」ト、「({NUM})円」トアルハ「({NUM})円」トス")
ACTIVITIES = ("initialVesselRegistration", "fullCalendarYearHydrology", "shorterHydrologyPeriod")


def operation(root, citation, reference, *, offline):
    revision, path = citation["revision"], citation["path"]
    identity = revision.split("_")[0]
    raw, source = xml_record(root, {"revision": revision, "sha256": citation["source_sha256"]}, offline=offline)
    _, nodes, sentences = independent(raw)
    article = path.split("/Paragraph[", 1)[0]
    chapter = article.rsplit("/Article[", 1)[0]
    if not article.startswith("/Law[1]/LawBody[1]/MainProvision[1]/") or citation["asof"] != source["date"]:
        raise ValueError("Fee source does not identify operative main text at the citation date")
    expected_article = "48" if identity == VESSEL else "3"
    if nodes[article] != ("Article", expected_article, 0, 0, 0):
        raise ValueError("Fee citation does not identify the reviewed article")
    paragraph = path.split("/Paragraph[", 1)[1].split("]", 1)[0]
    if nodes[article + f"/Paragraph[{paragraph}]"] != ("Paragraph", paragraph, 0, 0, 0):
        raise ValueError("Fee citation is outside an active paragraph")

    text = sentences[path]
    if text[slice(*citation["span"])] != citation["quote"]:
        raise ValueError("Fee reference span differs from the source binding")
    context = {}

    def anchor(location, expected):
        if sentences.get(location) != expected:
            raise ValueError(f"Unreviewed fee context at {location}")
        context[location] = sentences[location]

    if identity == VESSEL:
        item = article + PARAGRAPH + "/Item[1]"
        column = item + "/ItemSentence[1]/Column"
        if nodes[item] != ("Item", "1", 0, 0, 0) or path != column + "[2]/Sentence[1]":
            raise ValueError("Vessel fee is outside the first registration item")
        anchor(article + PARAGRAPH + SENTENCE, "船舶ノ登録ヲ申請スル者ハ左ノ各号ニ相当スル手数料ヲ納付スベシ")
        anchor(column + "[1]/Sentence[1]", "初メテ登録ヲ申請スルトキ")
        match = re.fullmatch(VESSEL_AMOUNTS.format(reference=reference), text)
    else:
        if path != article + "/Paragraph[2]" + SENTENCE or nodes[chapter + "/Article[2]"] != ("Article", "2", 0, 0, 0):
            raise ValueError("Hydrology fee is outside the reviewed Article 3 and cross-reference to Article 2")
        anchor(chapter + "/Article[2]" + PARAGRAPH + SENTENCE, "調査図表類ノ交付ヲ申請セムトスル者ハ第一号書式ノ申請書ヲ差出スヘシ")
        anchor(article + PARAGRAPH + SENTENCE, "調査図表類ノ交付ヲ申請セムトスル者ハ左ノ手数料ヲ納付スベシ")
        for index, statement in enumerate(("流量ニ関スル調査図表類", "一流量測定地点（又ハ一測水所）"), 1):
            anchor(article + PARAGRAPH + f"/List[{index}]/ListSentence[1]/Sentence[1]", statement)
        match = re.fullmatch(HYDRO_AMOUNTS.format(reference=reference), text)
        if match is not None:
            for index, label, amount in [(3, "一暦年分ニ付", match[1]),
                                         (4, "一暦年ニ於ケル調査期間一年未満ノモノニ付", match[3])]:
                column = article + PARAGRAPH + f"/List[{index}]/ListSentence[1]/Column"
                anchor(column + "[1]/Sentence[1]", label)
                anchor(column + "[2]/Sentence[1]", amount + "円")
        anchor(article + "/Paragraph[3]" + SENTENCE,
               "前二項ノ場合ニ於テ毎日ノ流量ニ関スル図表ノ交付ヲ受ケサルモノノ手数料ハ各其ノ半額トス")
    if match is None:
        raise ValueError("Fee wording does not match the reviewed electronic filing condition")
    rates = [int(number(value)) for value in match.groups()]
    return {"xml": source, "citation_path": path, "citation_text": text, "context": context, "rates_yen": rates}


def exclusion_witness(root, replay, *, offline):
    source = replay["original_publication"]
    document, house = house_document(root, source["url"], expected=source["sha256"], offline=offline,
                                     expanded_layout=True)
    printed = text_at(document, "CA00041")
    raw, xml = xml_record(root, replay["comparison_xml"], offline=offline)
    _, nodes, sentences = independent(raw)
    article = "/Law[1]/LawBody[1]/MainProvision[1]/Article[7]"
    path = article + PARAGRAPH + SENTENCE
    if (nodes[article] != ("Article", "7", 0, 0, 0) or printed != f"第七条　{EXCLUSION}" or
            sentences[path] != EXCLUSION):
        raise ValueError("Historical publications do not support the Article 7 exclusion wording")
    return {"house": {**house, "anchor": "CA00041", "text": printed},
            "egov": {**xml, "path": path, "text": sentences[path]},
            "case_level_schedule_coverage": "unverified"}


def audit(root, replay, *, offline):
    if replay["law"] != TARGET or replay["legal_applicability"] != "unverified":
        raise ValueError("Unexpected target evidence for the former electronic filing provision")
    reference = re.escape(f"{replay['titles']['historical']}（{replay['titles']['law_number']}）{CONTEXT}")
    sources = {VESSEL: [], HYDRO: []}
    for result in replay["results"]:
        citation = result["citation"]
        if citation["address"] != ["3", "1", ""] or result["status"] != "article-text-stable-under-reviewed-inventory":
            raise ValueError("Fee reference is outside the historical Article 3(1) evidence")
        sources[citation["revision"].split("_")[0]].append(operation(root, citation, reference, offline=offline))
    first, second = sources[VESSEL]
    hydro, = sources[HYDRO]
    if (first["xml"]["revision"] == second["xml"]["revision"] or first["xml"]["date"] != second["xml"]["date"] or
            any(first[key] != second[key] for key in ("citation_path", "citation_text", "context", "rates_yen"))):
        raise ValueError("The two vessel editions do not agree on the reviewed fee text")
    original, = [row for row in replay["articles"]["3"]["original"] if row["address"] == [1, 0]]
    return {"target": {"law": TARGET, "address": [3, 1], "source": original,
                       "historical_title": replay["titles"]["historical"], "legal_applicability": "unverified"},
            "schedule_exclusion": exclusion_witness(root, replay, offline=offline),
            "sources": {"vessel": [first, second], "hydrology": hydro},
            "activity_rates_yen": dict(zip(ACTIVITIES, [first["rates_yen"], hydro["rates_yen"][:2], hydro["rates_yen"][2:]])),
            "assumptions": ["edition identity and activity are established independently",
                "former Article 3(1), its exclusions and implementing rules govern the electronic route",
                "hydrology concerns one measurement location or station and one documented period",
                "hydrology paragraph 3 applies independently to the rates under paragraphs 1 and 2"],
            "unverified": ["any other schedule rows and combined or repeated applications",
                "edition applicability to a concrete case or any day outside the reviewed revisions",
                "administrative authorization, applicable implementing rules, exclusions and transitional facts"]}


def oracle(activity, edition, eligible, electronic, no_daily):
    # Independently transcribed yen outcomes, including the four halved amounts.
    if edition is not True or eligible is not True or electronic is None:
        return None
    if activity == ACTIVITIES[0]:
        return 19900 if electronic else 20100
    if no_daily is None:
        return None
    published = {
        ACTIVITIES[1]: {(False, False): 5100, (True, False): 2600, (False, True): 2550, (True, True): 1300},
        ACTIVITIES[2]: {(False, False): 2550, (True, False): 1300, (False, True): 1275, (True, True): 650},
    }
    return published[activity][electronic, no_daily]


def cases():
    return list(product(ACTIVITIES, (None, False, True), (None, False, True), (None, False, True), (None, False, True)))


def generate(report):
    def optional(value):
        return "none" if value is None else f"some {str(value).lower()}"

    rows = cases()
    table = "[\n  " + ",\n  ".join(f"(.{row[0]}, " + ", ".join(map(optional, (*row[1:], oracle(*row)))) + ")"
                                   for row in rows) + "\n]"
    rates = report["activity_rates_yen"]
    schedule = "⟨" + ", ".join(f"⟨{rates[name][0]}, {rates[name][1]}⟩" for name in ACTIVITIES) + "⟩"
    first, second = report["sources"]["vessel"]
    exception = report["schedule_exclusion"]
    statements = [({"kind": "same-day-vessel-edition-agreement",
                    "revisions": [first["xml"]["revision"], second["xml"]["revision"]], "path": first["citation_path"]},
                   f"{lean_string(first['citation_text'])} = {lean_string(second['citation_text'])}", "rfl"),
                  ({"kind": "schedule-exclusion-source-agreement", "article": 7, "egov_path": exception["egov"]["path"],
                    "house_anchor": exception["house"]["anchor"]},
                   f"{lean_string(exception['house']['text'].removeprefix('第七条　'))} = "
                   f"{lean_string(exception['egov']['text'])}", "rfl"),
                  ({"kind": "independent-fee-oracle", "worlds": len(rows)},
                   "worlds.all (fun (activity, edition, eligible, electronic, noDaily, expected) =>\n"
                   "    assess rates activity edition eligible electronic noDaily == expected) = true", "rfl")]
    for name, field in zip(ACTIVITIES, ("vessel", "fullYear", "shorterPeriod")):
        ordinary, electronic = rates[name]
        saving = ordinary - electronic
        statements.append(({"kind": "positive-electronic-fee-reduction", "activity": name, "reduction_yen": saving},
                           f"0 < {saving} ∧ rates.{field}.electronicYen + {saving} = rates.{field}.ordinaryYen",
                           "by decide"))
    bindings, proofs = {}, []
    for binding, statement, proof in statements:
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        proofs.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
    header = ("import JPVerify.ElectronicFilingFees\nopen JPVerify.ElectronicFilingFees\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n"
              f"private def rates : Schedule := {schedule}\n"
              "private def worlds : List (Activity × Option Bool × Option Bool × Option Bool × Option Bool × Option Nat) := ")
    return (header + table + "\n\n" + "\n\n".join(proofs) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("historical", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    historical = args.historical.read_bytes()
    report = audit(args.data, json.loads(historical), offline=args.offline)
    report["historical_sha256"] = sha256(historical).hexdigest()
    report["evaluation"] = {"worlds": len(cases()), "oracle": "independently-transcribed-public-fee-table"}
    raw, (src, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(src).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/ElectronicFilingFees.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, src), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Electronic filing fee artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ElectronicFilingFeeCertificates.lean"
        path.write_bytes(src)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(cases())} abstract fee worlds checked; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
