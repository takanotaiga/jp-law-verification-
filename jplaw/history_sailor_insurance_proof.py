"""Kernel-check finite structural claims about the audited sailors' insurance table."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from .history_candidate_proof import check_files
from .history_sailor_insurance_citation import NAMED, SUFFIX, validate_replacement
from .prove import lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.SailorInsuranceCitation"
NAMES = {name: sha256(f"{NAMESPACE}.{name}".encode()).hexdigest()
         for name in ("amendmentScope", "displayMismatch", "literalAddressAbsent", "namedDatedAddresses", "citationDatePartition")}


def specialize(report):
    previous, amended = (report["gazette"]["2017_comparative_columns"][key] for key in ("previous", "amended"))
    validate_replacement({"previous": previous, "amended": amended})
    texts = {"displayed": report["source_text"], "before": previous["cell"], "after": amended["cell"],
             "oldMark": previous["underlined"], "newMark": amended["underlined"], "addressAndObject": SUFFIX}
    dates = [int(row["date"].replace("-", "")) for row in report["source_rows"]]
    parsed_paths = [row["paths"] for row in report["date_observations"] if row["law"] == NAMED]
    return "\n".join([f"namespace {NAMESPACE}"] + [f"def {label} : String := {lean_string(text)}" for label, text in texts.items()] + [
        f"def printedAddressPaths : List String := {lean_list(report['literal_candidate']['paths'], lean_string)}",
        f"def namedAddressPaths : List (List String) := {lean_list(parsed_paths, lambda ps: lean_list(ps, lean_string))}",
        f"def observedSourceDates : List Nat := {lean_list(dates, str)}",
        "",
        f"theorem cert_{NAMES['amendmentScope']} :",
        "    before = oldMark ++ addressAndObject ∧ after = newMark ++ addressAndObject := by decide",
        f"theorem cert_{NAMES['displayMismatch']} : displayed ≠ before ∧ displayed ≠ after := by decide",
        f"theorem cert_{NAMES['literalAddressAbsent']} : printedAddressPaths = [] := rfl",
        f"theorem cert_{NAMES['namedDatedAddresses']} :",
        "    namedAddressPaths.length = 59 ∧ namedAddressPaths.all (fun paths => paths.length == 1) = true := by decide",
        f"theorem cert_{NAMES['citationDatePartition']} :",
        "    (observedSourceDates.filter (· < 20170801)).length = 4 ∧",
        "    (observedSourceDates.filter (· ≥ 20170801)).length = 84 := by decide",
        "",
        *[f"#print axioms cert_{identifier}" for identifier in NAMES.values()],
        f"end {NAMESPACE}", "",
    ]).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("evidence/history-sailor-insurance-citation.json"))
    parser.add_argument("--lean", type=Path, default=Path("evidence/cases/SailorInsuranceCitationCertificates.lean"))
    parser.add_argument("--manifest", type=Path, default=Path("evidence/history-sailor-insurance-citation-certificates.json"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report_raw = args.report.read_bytes()
    source = specialize(json.loads(report_raw))
    check_files([(args.lean, source, list(NAMES.values()))], verify=args.verify, workers=1, namespace=NAMESPACE)
    manifest = json_bytes({"namespace": NAMESPACE, "theorems": NAMES,
                           "source_report_sha256": sha256(report_raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "scope": "Retained source projections, table replacement boundaries, and date counts",
                           "legal_applicability": "unverified"})
    if args.verify:
        if args.manifest.read_bytes() != manifest:
            raise ValueError("Retained proof manifest does not bind this audit report")
    else:
        write_atomic(args.lean, source)
        write_atomic(args.manifest, manifest)
    print(f"Lean checked {len(NAMES)} axiom-free certificates at trust 0")


if __name__ == "__main__":
    main()
