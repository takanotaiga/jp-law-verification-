"""Audit the express Article 702 exclusion and its source-bound applicability model."""
import argparse
from collections import Counter
from datetime import date, timedelta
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
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.BondAdministrationCertificates"
ISSUER_MANDATE = (
    "会社は、社債を発行する場合には、社債管理者を定め、社債権者のために、"
    "弁済の受領、債権の保全その他の社債の管理を行うことを委託しなければならない。"
)
ISSUER_EXCEPTION = re.compile(
    rf"ただし、各社債の金額が({NUM})円以上である場合その他"
    r"社債権者の保護に欠けるおそれがないものとして法務省令で定める場合は、この限りでない。"
)
TRUST_MANDATE = "前項の場合において、信託会社は、社債権者のために社債の管理をしなければならない。"
EXPRESS_EXCLUSION = "第一項の場合には、会社法（平成十七年法律第八十六号）第七百二条の規定は、適用しない。"
FACTS = ("legacy", "issues", "secured_trust_case", "delegated_exception")


def xml_passages(root, evidence, units, *, offline):
    raw, source = xml_record(root, evidence, offline=offline)
    _, nodes, words = independent(raw)
    numbered = []
    for unit in units:
        paths = unit["paths"]
        if not paths or "".join(words[path] for path in paths) != unit["text"]:
            raise ValueError("Rule passage differs from the independent XML text")
        for path in paths:
            fields = path.split("/")
            article = next(i for i, part in enumerate(fields) if part.startswith("Article["))
            para = next(i for i, part in enumerate(fields) if part.startswith("Paragraph["))
            art_node = nodes["/".join(fields[:article + 1])]
            para_node = nodes["/".join(fields[:para + 1])]
            if not path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/") or art_node[2:] != (0, 0, 0):
                raise ValueError("Rule passage is outside main-provision source text")
            if para_node != ("Paragraph", str(unit["address"][0]), 0, 0, 0) or unit["address"][1] != 0:
                raise ValueError("Rule passage has a different source address")
            numbered.append({"article": int(art_node[1]), "paragraph": unit["address"][0], "path": path,
                             "text": words[path], "character_span": [0, len(words[path])]})
    return {"xml": source, "passages": numbered}


def audit(root, company, secured, *, offline):
    if (company["law"] != "417AC0000000086" or secured["law"] != "138AC0000000052" or
            secured["status"] != "article-reconstructed-under-reviewed-inventory"):
        raise ValueError("Incorrect source cohorts for bond administration")
    article = next(r for r in company["results"] if r["citation"]["address"] == ["702", "", ""])
    if article["status"] != "article-text-stable-under-reviewed-inventory":
        raise ValueError("Company Act Article 702 has no reviewed text interval")
    company_source = xml_passages(root, company["comparison_xml"], company["articles"]["702"]["comparison"],
                                  offline=offline)
    secured_source = xml_passages(root, secured["comparison_xml"], secured["comparison"], offline=offline)

    requirement, exception = company_source["passages"]
    scope, condition, trust, exclusion = secured_source["passages"]
    match = ISSUER_EXCEPTION.fullmatch(exception["text"])
    if (requirement["text"] != ISSUER_MANDATE or match is None or
            [r["article"] for r in company_source["passages"]] != [702, 702]):
        raise ValueError("Issuer obligation or its exceptions differ from the reviewed formulation")
    if (not scope["text"].startswith("社債に担保を付そうとする場合には、") or
            not condition["text"].endswith("信託契約は、発行会社の同意がなければ、その効力を生じない。") or
            trust["text"] != TRUST_MANDATE or exclusion["text"] != EXPRESS_EXCLUSION or
            [r["article"] for r in secured_source["passages"]] != [2, 2, 2, 2] or
            [r["paragraph"] for r in secured_source["passages"]] != [1, 1, 2, 3]):
        raise ValueError("Secured trust obligation or non-application directive differs")
    cite = article["citation"]
    if (cite["revision"] != secured_source["xml"]["revision"] or cite["path"] != exclusion["path"] or
            exclusion["text"][cite["span"][0]:cite["span"][1]] != cite["quote"]):
        raise ValueError("Source cross-reference does not connect the two reviewed instruments")

    source_act = secured["publications"]["0000108344"]
    document, source = house_document(root, source_act["url"], expected=source_act["sha256"], offline=offline,
                                      expanded_layout=True)
    transition = next(t for t in secured["transition"]["units"] if t["address"] == [2, 0])
    line = document.paragraphs[document.at(transition["anchor"])][1]
    prefix, _, text = line.partition("　")
    if prefix != "２" or text != transition["text"] or not text.startswith(
            "施行日前に旧担保付社債信託法第二条第一項に規定する信託契約"):
        raise ValueError("The reviewed transition passage differs from its publication")

    first = max(company["commencement"]["source"]["date"], secured["commencement"]["replacement"]["date"])
    last = min(company_source["xml"]["date"], secured_source["xml"]["date"])
    if not first <= cite["asof"] <= last:
        raise ValueError("The linked citation date is outside the common verified text interval")
    limit = int(number(match[1]))
    if limit <= 0:
        raise ValueError("Negative or zero statutory threshold")
    return {
        "parameters": {"first_day": first, "last_day": last, "minimum_exempt_amount_yen": limit},
        "sources": {"company": company_source, "secured_bonds": secured_source,
                    "linked_citation": cite,
                    "legacy_transition": {**source, "anchor": transition["anchor"], "text": text}},
        "case_facts": {
            "legacy": "Whether older or transitional treatment remains relevant. Only an established no is covered.",
            "issues": "Whether the company issues bonds within the rule's reviewed domain.",
            "secured_trust_case": "Whether the case under Secured Bonds Trust Act Article 2(1) applies. "
                                  "This premise requires review of the trust contract and any required issuer consent.",
            "delegated_exception": "Whether the separate Ministerial Order exception in Company Act Article 702 applies.",
            "minimum_bond_yen": "Minimum individual amount of the bonds in the issuance, in yen, when established.",
        },
        "scope": {"text_interval": "closed-calendar-days", "unverified": [
            "The adjudication of Article 2(1) on case facts",
            "The historical content and application of all Ministerial Order exceptions",
            "The application of transitional rules to a legacy trust",
            "Actors and duties under additional instruments",
        ]},
        "proof_scope": "reviewed-model-applicability",
        "legal_applicability": "unverified-for-individual-cases",
    }


def completions(value):
    return (False, True) if value is None else (value,)


def oracle(parameters, facts):
    """Enumerate independent Boolean completions of the unresolved case predicates."""
    if not parameters["first_day"] <= facts["day"] <= parameters["last_day"] or facts["legacy"] is not False:
        return [None, None]
    amount = facts["minimum_bond_yen"]
    qualifies = None if amount is None else amount >= parameters["minimum_exempt_amount_yen"]
    concrete = product(*(completions(facts[key]) for key in FACTS[1:]), completions(qualifies))
    outcomes = [(issue and not secured and not delegated and not above, secured)
                for issue, secured, delegated, above in concrete]
    return [options.pop() if len(options) == 1 else None for options in (set(answers) for answers in zip(*outcomes))]


def matrix(parameters):
    first = date.fromisoformat(parameters["first_day"])
    last = date.fromisoformat(parameters["last_day"])
    days = (first - timedelta(days=1), first, last, last + timedelta(days=1))
    limit = parameters["minimum_exempt_amount_yen"]
    combinations = list(product(product((False, True, None), repeat=len(FACTS)),
                                (None, limit - 1, limit, limit + 1)))
    return {
        day.isoformat(): [dict(zip((*FACTS, "minimum_bond_yen"), (*states, amount), strict=True), day=day.isoformat())
                          for states, amount in combinations]
        for day in days
    }


def assessment(report):
    p = report["parameters"]
    total = {}
    for day, facts in matrix(p).items():
        tuples = [oracle(p, row) for row in facts]
        code = {False: "does-not-attach", True: "attaches", None: "unknown"}
        total[day] = {"worlds": len(facts),
                      "combinations": dict(Counter("/".join(code[value] for value in decisions) for decisions in tuples))}
    cases = {}
    limit = p["minimum_exempt_amount_yen"]
    base = {"day": p["last_day"], "legacy": False, "issues": True, "secured_trust_case": False,
            "delegated_exception": False, "minimum_bond_yen": limit - 1}
    for label, changes in {
        "ordinary_issuance_below_threshold": {},
        "amount_equals_threshold": {"minimum_bond_yen": limit},
        "express_exclusion_for_secured_trust": {"secured_trust_case": True},
        "delegated_exception_unresolved": {"delegated_exception": None},
        "existing_trust_requires_transition_review": {"legacy": True},
    }.items():
        facts = {**base, **changes}
        cases[label] = {"facts": facts, "duty_status": dict(zip(
            ("issuer_appoint_and_entrust", "trust_company_administer"),
            ["unverified" if value is None else "attaches" if value else "does-not-attach" for value in oracle(p, facts)],
            strict=True,
        ))}
    return {"method": "independent-enumeration-of-Boolean-completions", "rows": total,
            "worlds": sum(day["worlds"] for day in total.values()), "cases": cases}


def generate(report):
    def day(value):
        return value.replace("-", "")

    def truth(value):
        return ".unknown" if value is None else ".yes" if value else ".no"

    def facts_literal(facts):
        states = ", ".join(truth(facts[key]) for key in FACTS)
        amount = facts["minimum_bond_yen"]
        option = "none" if amount is None else f"(some {amount})"
        return f"⟨{day(facts['day'])}, {states}, {option}⟩"

    def result_literal(verdict):
        return "⟨" + ", ".join(map(truth, verdict)) + "⟩"

    statements, bindings = [], {}

    def add(binding, prop, proof):
        identifier = sha256(json_bytes(binding)).hexdigest()
        statements.append(f"theorem cert_{identifier} :\n  {prop} := {proof}\n#print axioms cert_{identifier}")
        bindings[identifier] = binding

    p = report["parameters"]
    params = f"⟨{day(p['first_day'])}, {day(p['last_day'])}, {p['minimum_exempt_amount_yen']}⟩"
    statements.append(f"private def parameters : Parameters := {params}")
    for iso, worlds in matrix(p).items():
        symbol = f"worlds_{day(iso)}"
        line = lambda facts: f"({facts_literal(facts)}, {result_literal(oracle(p, facts))})"
        statements.append(f"private def {symbol} : List (Facts × Duties) := [\n    " +
                          ",\n    ".join(map(line, worlds)) + "\n  ]")
        add({"kind": "oracle-replay", "day": iso, "worlds": len(worlds)},
            f"checked parameters {symbol} = true", "rfl")
    for label, case in sorted(report["assessment"]["cases"].items()):
        facts = case["facts"]
        add({"kind": "reviewed-applicability-scenario", "case": label, "day": facts["day"]},
            f"evaluate parameters {facts_literal(facts)} = {result_literal(oracle(p, facts))}", "rfl")
    add({"kind": "symbolic-reviewed-exclusion", "company_article": 702, "secured_article": [2, 3]},
        "∀ facts : Facts, inReviewedScope parameters facts = true → facts.securedTrustCase = .yes →\n"
        "  evaluate parameters facts = ⟨.no, .yes⟩", "explicitExclusion parameters")
    add({"kind": "source-path-binding", "cross_reference": report["sources"]["linked_citation"]["path"]},
        f"{lean_string(report['sources']['secured_bonds']['passages'][-1]['text'])} = {lean_string(EXPRESS_EXCLUSION)}",
        "rfl")

    header = ("import JPVerify.BondAdministration\nopen JPVerify.BondAdministration\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nset_option maxHeartbeats 6000000\n\n")
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("company", "secured", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    inputs = {"company": args.company.read_bytes(), "secured": args.secured.read_bytes()}
    report = audit(args.data, json.loads(inputs["company"]), json.loads(inputs["secured"]), offline=args.offline)
    report["inputs"] = {name: sha256(raw).hexdigest() for name, raw in inputs.items()}
    report["assessment"] = assessment(report)
    raw = json_bytes(report)
    source, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/BondAdministration.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    files = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in files):
        raise ValueError("Bond administration audit artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "BondAdministrationCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in files:
            write_atomic(path, content)
    print(f"{report['assessment']['worlds']} abstract worlds checked; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
