"""Replay the 2016 foreign tonnage schedules and their statutory exceptions."""
import argparse
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .dated_enactment import xml_record
from .foreign_measurement_fee import DAY, SOURCES, bind_law, ship_scope
from .numbered_article import xml_article
from .prove import check, lean_list
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.ForeignMeasurementTariffCertificates"
DOMESTIC_SELECTION = (
    "船舶法第四条又ハ第九条ノ規定ニ依リ船舶ノ総トン数ノ測度又ハ改測ヲ受ケタルトキハ"
    "船舶所有者ハ当該管海官庁ノ指定スル所ニ従ヒ別表二船舶総トン数測度手数料表ニ定ムル測度手数料"
    "（電子情報処理組織ニ依リ船舶ノ総トン数ノ測度又ハ改測ヲ申請スル場合ニ於テハ"
    "別表二ノ二船舶総トン数測度手数料表ニ定ムル測度手数料）ヲ納付スヘシ"
)
FOREIGN_SELECTION = (
    "前項ノ測度手数料ハ外国ニ於テ測度又ハ改測ヲ受ケタル場合ニハ別表三外国ニ於ケル船舶総トン数測度手数料表"
    "（電子情報処理組織ニ依リ船舶ノ総トン数ノ測度又ハ改測ヲ申請スル場合ニ於テハ"
    "別表三ノ二外国ニ於ケル船舶総トン数測度手数料表）ノ定ムル所ニ依ル"
)
COLLECT_AFTER_START = (
    "申請人ノ都合ニ依リ測度ノ申請ヲ取下ケ又ハ船舶カ測度ヲ要セサルモノトナリタル場合ト雖"
    "測度著手後ナルトキハ測度手数料ヲ徴収ス改測ノ場合ニ付亦同シ"
)
DEEMED_FULL = "上甲板下全部、区分甲板下全部又は船体主部全部の改測を受けたときは、これを全部改測とみなし、この表に定める手数料を徴収する。"
TONNAGE_FALLBACK = (
    "第５０条第３項の場合において、総トン数を定めることができないときは、"
    "計画総トン数（総トン数の改測の場合にあつては、現に登録されている総トン数）により手数料を徴収する。"
)
UNVERIFIED = (
    "authoritative gross tonnage and exclusion facts for any real vessel",
    "whether a partial remeasurement actually comprised a whole specified part",
    "whether the applicant withdrew for their own reasons or the measurement ceased to be required",
    "whether the currency-payment procedure also applies to an unfinished measurement",
    "amendment history beyond the two dated source editions and legal applicability to any other proceeding",
)
INTERRUPTIONS = ("withdrawnForApplicantReasons", "noLongerRequired")


def selection_rules(raw, tables):
    paragraphs = xml_article(raw, "50")
    if [row["text"] for row in paragraphs] != [DOMESTIC_SELECTION, FOREIGN_SELECTION, COLLECT_AFTER_START]:
        raise ValueError("The foreign tariff selection or collection conditions differ")
    if any([row["text"] for row in table["remarks"]] != [DEEMED_FULL, TONNAGE_FALLBACK] for table in tables):
        raise ValueError("The tariff remarks no longer establish the reviewed rules")
    return paragraphs


def source_projection(root, fee_report, *, offline):
    if fee_report["date"] != DAY or {c["source"]["revision"] for c in fee_report["sources"]} != SOURCES.keys():
        raise ValueError("Unexpected source editions in the underlying fee evidence")
    result = []
    provenance = []
    for binding in fee_report["sources"]:
        revision = binding["source"]["revision"]
        raw, source = xml_record(root, {"revision": revision, "sha256": SOURCES[revision]}, offline=offline)
        tables = bind_law(raw, binding["citation"])["tariffs"]
        if tables != fee_report["tariffs"]:
            raise ValueError("The archived tariff cells differ from independent source replay")
        result.append(selection_rules(raw, tables))
        provenance.append(source)
    first, other = result
    if first != other:
        raise ValueError("The dated selection rules differ across source editions")
    statute = ship_scope(root, offline=offline)
    if statute != fee_report["vessel_scope"]:
        raise ValueError("The statutory exclusion differs from dated source replay")
    return {"sources": provenance, "statute": statute, "tariffs": fee_report["tariffs"], "article50": first}


def quotient(value):
    return None if value is None or value[0] < 0 or value[1] <= 0 else Fraction(*value)


def oracle(report, facts):
    """Return the result and the physical cells establishing the result."""
    if facts["reviewed"] is not True:
        return ["unknown"], []
    statutory = quotient(facts["statutory"])
    stage, started = facts["stage"]
    has_collection_case = stage == "completed" or (stage in INTERRUPTIONS and started is True)
    if (facts["abroad"] is False or facts["excluded"] is True
            or (statutory is not None and statutory < report["statute"]["minimum_tonnage"])
            or (stage in INTERRUPTIONS and started is False)):
        return ["outOfScope"], []
    if (statutory is None or facts["abroad"] is not True or facts["excluded"] is not False
            or not has_collection_case or facts["electronic"] is None or facts["operation"] is None):
        return ["unknown"], []
    operation, deemed = facts["operation"]
    basis = "actual"
    if facts["actualKnown"] is False and stage in INTERRUPTIONS and started is True:
        basis = "planned" if operation == "newMeasurement" else "registered"
    tons = quotient(facts[basis])
    if (basis == "actual" and facts["actualKnown"] is not True) or tons is None:
        return ["unknown"], []
    schedule = report["tariffs"][int(facts["electronic"])]
    candidates = [row for row in schedule["brackets"]
                  if row["tonnage"][0] <= tons and (row["tonnage"][1] is None or tons < row["tonnage"][1])]
    if len(candidates) != 1:
        return ["unknown"], []
    band, = candidates
    columns = {"full", "partial"} if operation == "partialRemeasurement" and deemed is None else {
        "partial" if operation == "partialRemeasurement" and deemed is False else "full"}
    rates = {band[column]["yen"] for column in columns}
    if len(rates) != 1:
        return ["unknown"], []
    amount, = rates
    return ["fee", amount, basis], [band[column]["path"] for column in sorted(columns)]


def worlds(report):
    operations = (("newMeasurement", None), ("fullRemeasurement", None),
                  ("partialRemeasurement", True), ("partialRemeasurement", False))
    for electronic, schedule in enumerate(report["tariffs"]):
        for index, bracket in enumerate(schedule["brackets"], 1):
            start = bracket["tonnage"][0] * 1000
            for offset, (operation, deemed) in product((-1, 0, 1), operations):
                tons = (start + offset, 1000)
                facts = dict(reviewed=True, abroad=True, statutory=tons, excluded=False, electronic=bool(electronic),
                             operation=(operation, deemed), stage=("completed", None),
                             actualKnown=True, actual=tons, planned=None, registered=None)
                yield f"boundary:{electronic}:{index}:{offset}:{operation}:{deemed}", facts

    first, second = report["tariffs"][0]["brackets"][:2]
    actual, planned = (first["tonnage"][0], 1), (second["tonnage"][0], 1)
    registered = (report["tariffs"][0]["brackets"][-1]["tonnage"][0], 1)
    control = dict(reviewed=True, abroad=True, statutory=actual, excluded=False, electronic=False,
                   operation=operations[0], stage=("completed", None), actualKnown=True,
                   actual=actual, planned=planned, registered=registered)
    for stage, started, operation, known in product(
            INTERRUPTIONS, (True, False, None), operations, (True, False, None)):
        yield f"collection:{stage}:{started}:{operation[0]}:{operation[1]}:{known}", {
            **control, "stage": (stage, started), "operation": operation, "actualKnown": known}
    for label, overrides in (
            ("territory", {"abroad": False}), ("territory-unknown", {"abroad": None}),
            ("edition-unknown", {"reviewed": None}), ("boat-excluded", {"excluded": True}),
            ("boat-unknown", {"excluded": None}), ("statutory-unknown", {"statutory": None}),
            ("statutory-invalid", {"statutory": (actual[0], 0)}), ("channel-unknown", {"electronic": None}),
            ("operation-unknown", {"operation": None}), ("status-unknown", {"stage": ("unknown", None)}),
            ("indeterminable-on-completion", {"actualKnown": False}),
            ("invalid-reported-tonnage", {"actual": (actual[0], 0)}),
            ("deeming-unknown", {"operation": ("partialRemeasurement", None)}),
            ("missing-plan", {"actualKnown": False, "stage": (INTERRUPTIONS[0], True), "planned": None}),
            ("missing-registration", {"actualKnown": False, "stage": (INTERRUPTIONS[0], True), "registered": None,
                                      "operation": operations[1]}),
            ("unknown-eligibility-with-plan", {"actualKnown": False, "stage": (INTERRUPTIONS[0], True), "statutory": None}),
    ):
        yield f"control:{label}", {**control, **overrides}


def project(root, base, *, offline):
    report = {"date": DAY, **source_projection(root, base, offline=offline), "unverified": list(UNVERIFIED)}
    counts = {}
    examples = []
    cutoff = report["statute"]["minimum_tonnage"]
    for label, facts in worlds(report):
        kind = label.split(":", 1)[0]
        counts[kind] = counts.get(kind, 0) + 1
        if kind != "boundary" or (quotient(facts["actual"]) == cutoff and facts["operation"][0] != "fullRemeasurement"):
            result, cells = oracle(report, facts)
            examples.append({"case": label, "facts": facts, "result": result, "amount_cells": cells})
    report["case_counts"] = counts
    report["examples"] = examples
    paper, electronic = (t["brackets"] for t in report["tariffs"])
    reports = {}
    for column in ("full", "partial"):
        differentials, minimum_increases = [], []
        for first, second in zip(paper, electronic, strict=True):
            if first["tonnage"] != second["tonnage"]:
                raise ValueError("Paper and electronic schedules have different bracket boundaries")
            differentials.append(first[column]["yen"] - second[column]["yen"])
        for schedule in (paper, electronic):
            minimum_increases.append(min(right[column]["yen"] - left[column]["yen"]
                                         for left, right in zip(schedule, schedule[1:])))
        reports[column] = {"paper_minus_electronic_range": [min(differentials), max(differentials)],
                           "same_fee_in_both_schedules": differentials.count(0),
                           "minimum_increase_by_schedule": minimum_increases}
    report["schedule_comparisons"] = reports
    return report


def lean_input(facts):
    def truth(value):
        return {True: ".yes", False: ".no", None: ".unknown"}[value]

    def tons(value):
        return "none" if value is None else f"some ⟨{value[0]}, {value[1]}⟩"

    operation = "none"
    if facts["operation"] is not None:
        kind, deemed = facts["operation"]
        operation = ("some (." + kind + " " + truth(deemed) + ")") if kind == "partialRemeasurement" else f"some .{kind}"
    status, started = facts["stage"]
    stage = f".{status} {truth(started)}" if status in INTERRUPTIONS else f".{status}"
    actual = {True: ".known ⟨{}, {}⟩", False: ".indeterminable", None: ".unknown"}[facts["actualKnown"]]
    if facts["actualKnown"] is True:
        actual = actual.format(*facts["actual"])
    return ("⟨" + ", ".join((truth(facts["reviewed"]), truth(facts["abroad"]), tons(facts["statutory"]),
                             truth(facts["excluded"]), truth(facts["electronic"]), operation,
                             stage, actual, tons(facts["planned"]), tons(facts["registered"]))) + "⟩")


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    declarations, bindings = [], {}

    def add(statement, cases):
        binding = {"report_sha256": fingerprint, "cases": list(cases)}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := rfl\n#print axioms cert_{identifier}")

    def band(row):
        lower, upper = row["tonnage"]
        maximum = "none" if upper is None else f"some {upper}"
        return f"⟨{lower}, {maximum}, {row['full']['yen']}, {row['partial']['yen']}⟩"

    def term(row):
        _, facts = row
        result, _ = oracle(report, facts)
        outcome = f".fee {result[1]} .{result[2]}" if result[0] == "fee" else f".{result[0]}"
        return f"({lean_input(facts)}, {outcome})"

    schedules = ",\n  ".join(lean_list(table["brackets"], band) for table in report["tariffs"])
    prefix = f"""import JPVerify.ForeignMeasurementTariff

namespace {NAMESPACE}
open ForeignMeasurementTariff
set_option maxRecDepth 8192
set_option maxHeartbeats 0

private def schedules : Schedules :=
  ⟨{report["statute"]["minimum_tonnage"]}, {schedules}⟩

private def checked (cases : List (Facts × Result)) : Bool :=
  cases.all fun (facts, expected) => evaluate schedules facts == expected

"""
    rows = list(worlds(report))
    for offset in range(0, len(rows), 24):
        batch = rows[offset:offset + 24]
        add(f"checked {lean_list(batch, term)} = true", (label for label, _ in batch))
    add("""((schedules.paper.zip schedules.electronic).all
    (fun (paper, electronic) => paper.lower == electronic.lower && paper.upper == electronic.upper &&
      electronic.fullYen < paper.fullYen && electronic.partialYen ≤ paper.partialYen) &&
    ((schedules.paper.zip schedules.electronic).filter
      (fun (paper, electronic) => paper.partialYen == electronic.partialYen)).length == 2) = true""",
        ["compare-paper-and-electronic"])
    add("""([schedules.paper, schedules.electronic].all fun bands =>
    (bands.zip (bands.drop 1)).all (fun (lower, upper) =>
      lower.fullYen < upper.fullYen && lower.partialYen ≤ upper.partialYen)) = true""",
        ["monotone-tariff-amounts"])
    return (prefix + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("fee-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    base = args.fee_report.read_bytes()
    report = project(args.data, json.loads(base), offline=args.offline)
    report["fee_report_sha256"] = sha256(base).hexdigest()
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings,
                           "report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                               "lean-toolchain", "JPVerify/BondAdministration.lean", "JPVerify/ForeignMeasurementFee.lean",
                               "JPVerify/ForeignMeasurementTariff.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The archived tariff findings differ from independent source replay")
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, timeout=160, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in artifacts:
            write_atomic(path, value)
    print(report["case_counts"], len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
