"""Verify the reviewed Article 374 conditions with a complete-world oracle."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .article_text_history import paragraph
from .audit import independent
from .dated_enactment import comparison_articles, xml_record
from .enactments import house_document
from .prove import check
from .source import digest, json_bytes, write_atomic
from .whole_article_replacement import TEXT_STATUS


NAMESPACE = "JPVerify.CivilMortgagePriorityCertificates"
PARAGRAPHS = [
    "抵当権の順位は、各抵当権者の合意によって変更することができる。ただし、利害関係を有する者があるときは、その承諾を得なければならない。",
    "前項の規定による順位の変更は、その登記をしなければ、その効力を生じない。",
]


def audit(root, history, *, offline):
    if history["law"] != "129AC0000000089" or history["legal_applicability"] != "unverified":
        raise ValueError("Unexpected source for Civil Code Article 374")
    reviewed, = [row for row in history["results"] if row["citation"]["address"] == ["374", "", ""]]
    if reviewed["status"] != TEXT_STATUS or [u["text"] for u in reviewed["units"]] != PARAGRAPHS:
        raise ValueError("Unreviewed Article 374 wording")
    source = history["baseline"]["publication"]
    main, publication = house_document(root, source["url"], expected=source["sha256"], offline=offline, expanded_layout=True)
    printed = [paragraph(main, anchor) for anchor in ("CA01238", "CA01239")]
    if [p["text"] for p in printed] != [f"第三百七十四条　{PARAGRAPHS[0]}", f"２　{PARAGRAPHS[1]}"]:
        raise ValueError("Enacted Article 374 differs from the reviewed rule")
    raw, comparison = xml_record(root, history["inventory"]["comparator"], offline=offline)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    compared = comparison_articles(nodes, sentences, [374])[374]
    if [p["address"] for p in compared] != [[1, 0], [2, 0]] or [p["text"] for p in compared] != PARAGRAPHS:
        raise ValueError("Official comparator disagrees on the Article 374 conditions")
    convention = paragraph(main, "DA02656")
    if (convention not in history["baseline"]["transition"] or
            "この法律による改正前の民法の規定によって生じた効力を妨げない。" not in convention["text"]):
        raise ValueError("Preservation of effect under the old law is not supported by the cited transition clause")
    return {"law": history["law"], "article": 374, "edition": {"from": history["baseline"]["date"],
             "through_comparator": comparison["date"], "citation_date": reviewed["citation"]["asof"]},
            "house": {"publication": publication, "paragraphs": printed, "transition": convention},
            "egov": {"xml": comparison, "paragraphs": compared}, "citation": reviewed["citation"],
            "conditions": ["all mortgagees agree", "if interested parties exist, obtain their consent",
                           "register the same priority change"],
            "unverified": ["applicability of Article 374 to a concrete transaction", "validity and parties to agreement",
                           "identity of interested parties", "effect already produced under the former law",
                           "scope of special statutes and validity of the registration"]}


def oracle(applies, agreement, interest, consent, registered):
    if applies is not True:
        return None
    completions = product(*[(False, True) if fact is None else (fact,)
                            for fact in (agreement, interest, consent, registered)])
    results = {confirmed and recorded and (not relevant or accepted)
               for confirmed, relevant, accepted, recorded in completions}
    return results.pop() if len(results) == 1 else None


def worlds():
    return list(product((False, True, None), repeat=5))


def generate(report):
    def verdict(value):
        return ".unknown" if value is None else ".yes" if value else ".no"

    rows = worlds()
    examples = "[\n  " + ",\n  ".join("(⟨" + ", ".join(map(verdict, row)) + f"⟩, {verdict(oracle(*row))})"
                                       for row in rows) + "\n]"
    source_paths = [p for unit in report["egov"]["paragraphs"] for p in unit["paths"]]
    scope = {"article": 374, "revision": report["egov"]["xml"]["revision"], "paths": source_paths}
    obligations = [
        ({"kind": "complete-world-oracle", "worlds": len(rows)},
         "examples.all (fun (facts, expected) => effective facts == expected) = true", "rfl"),
        ({"kind": "registration-necessary", "paragraph": 2},
         "∀ agreement interest consent, effective ⟨.yes, agreement, interest, consent, .no⟩ = .no", "registrationRequired"),
        ({"kind": "interested-party-consent-necessary", "paragraph": 1},
         "effective ⟨.yes, .yes, .yes, .no, .yes⟩ = .no", "interestedPartyConsentRequired"),
        ({"kind": "consent-condition-when-an-interested-party-exists", "paragraph": 1},
         "∀ consent, effective ⟨.yes, .yes, .no, consent, .yes⟩ = .yes", "consentIrrelevantWithoutInterestedParty"),
    ]
    statements, bindings = [], {}
    for item, proposition, proof in obligations:
        binding = {**scope, **item}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        statements.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n#print axioms cert_{identifier}")
    header = ("import JPVerify.CivilMortgagePriority\nopen JPVerify.CivilMortgagePriority\nopen JPVerify.BondAdministration (Truth)\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\nprivate def examples : List (Facts × Truth) := ")
    return (header + examples + "\n\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("historical", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    history = args.historical.read_bytes()
    report = audit(args.data, json.loads(history), offline=args.offline)
    report["historical_sha256"] = sha256(history).hexdigest()
    report["evaluation"] = {"worlds": len(worlds()), "oracle": "consensus-over-complete-boolean-assignments"}
    raw, (source, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/CivilMortgagePriority.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Civil Code mortgage-priority artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "CivilMortgagePriorityCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(worlds())} abstract mortgage-priority worlds checked; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
