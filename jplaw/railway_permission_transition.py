"""Source-bind the two railway permission deeming rules and replay their Lean model."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .amendment_inventory import xml_supplements
from .article_text_history import paragraph
from .audit import independent
from .dated_enactment import xml_record
from .enactments import house_document
from .prove import check, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.RailwayPermissionTransitionCertificates"
FIRST = ("この法律の施行の際現にこの法律による改正前の鉄道事業法（以下「旧法」という。）第三条第一項の免許を受けている者は、"
         "この法律による改正後の鉄道事業法（以下「新法」という。）第三条第一項の許可を受けたものとみなす。")
SECOND = "この法律の施行の際現にされている旧法第三条第一項の免許の申請は、新法第三条第一項の許可の申請とみなす。"


def audit(root, replay, *, offline):
    if replay["law"] != "361AC0000000092" or replay["legal_applicability"] != "unverified":
        raise ValueError("Historical text evidence must identify the railway law without deciding case applicability")
    record, = [row for row in replay["reviews"] if row["event"]["related_ndl_id"] == "0000085546"]
    publication = record["publication"]
    document, source = house_document(root, publication["url"], expected=publication["sha256"], offline=offline,
                                     expanded_layout=True)
    opening, following = paragraph(document, "DA00106"), paragraph(document, "DA00107")
    if (opening["text"] != "第二条　" + FIRST or following["text"] != "２　" + SECOND or
            following["paragraph"] != opening["paragraph"] + 1 or
            document.paragraphs[opening["paragraph"] - 2][1] != "（経過措置）"):
        raise ValueError("The enacted text does not establish the two successive transitional paragraphs")
    change = record["articles"]["3"]["change"]
    if change["edit"]["old"] != "免許" or change["edit"]["new"] != "許可":
        raise ValueError("Transition targets another Article 3(1) change")
    comparisons = {}
    for edition, spec in replay["comparison_editions"].items():
        raw, metadata = xml_record(root, spec, offline=offline)
        amendment = xml_supplements(raw)["平成11年法律第49号"]
        path = amendment["path"] + "/Article[2]"
        _, nodes, sentences = independent(raw)
        paths = [f"{path}/Paragraph[{p}]/ParagraphSentence[1]/Sentence[1]" for p in (1, 2)]
        if nodes[path] != ("Article", "2", 0, 0, 0) or [sentences[p] for p in paths] != [FIRST, SECOND]:
            raise ValueError("Enacted and archived e-Gov transitional paragraphs disagree")
        comparisons[edition] = {"xml": metadata, "supplement": amendment,
                                "paragraphs": [{"path": p, "text": sentences[p]} for p in paths]}
    return {"law": replay["law"], "amendment": record["event"], "commencement_window": record["timing"],
            "article_3_1_change": change, "house": {"publication": source, "paragraphs": [opening, following]},
            "egov_comparisons": comparisons,
            "semantics": {"licence_held_at_commencement": "deemed-permission",
                          "application_pending_at_commencement": "deemed-application",
                          "other_grounds_for_permission": "out-of-scope",
                          "specific_licence_or_application_history": "unverified",
                          "exact_commencement_from_cabinet_order": "unverified"}}


def worlds():
    truth = (None, False, True)
    expected = {None: (None, False, None), False: (False, False, False), True: truth}
    return [(boundary, licence, application, expected[boundary][truth.index(licence)],
             expected[boundary][truth.index(application)]) for boundary, licence, application in product(truth, repeat=3)]


def generate(report):
    def truth(value):
        return "none" if value is None else f"some {str(value).lower()}"

    rows = worlds()
    data = "[\n  " + ",\n  ".join("(" + ", ".join(map(truth, values)) + ")" for values in rows) + "\n]"
    statements = [({"kind": "independent-transition-oracle", "worlds": len(rows)},
                   "worlds.all (fun (boundary, licence, application, permitted, pending) =>\n"
                   "    evaluate boundary licence application == ⟨permitted, pending⟩) = true", "rfl"),
                  ({"kind": "pending-licence-application-does-not-confer-permission", "article": [2, 2]},
                   "∀ boundary, (evaluate boundary (some false) (some true)).deemedPermission = some false",
                   "applicationAlone")]
    for index, material in enumerate(report["house"]["paragraphs"]):
        official = [r["paragraphs"][index]["text"] for r in report["egov_comparisons"].values()]
        first, second = official
        enacted = material["text"].split("　", 1)[1]
        statements.append(({"kind": "supplementary-source-agreement", "paragraph": index + 1,
                             "house_anchor": material["anchor"], "egov_editions": list(report["egov_comparisons"])},
                           f"{lean_string(enacted)} = {lean_string(first)} ∧ {lean_string(enacted)} = {lean_string(second)}",
                           "⟨rfl, rfl⟩"))
    bindings, proofs = {}, []
    for binding, statement, proof in statements:
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        proofs.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")
    source = ("import JPVerify.RailwayPermissionTransition\nopen JPVerify.RailwayPermissionTransition\n"
              f"namespace {NAMESPACE}\n"
              "private def worlds : List (Option Bool × Option Bool × Option Bool × Option Bool × Option Bool) := "
              + data + "\n\n" + "\n\n".join(proofs) + f"\n\nend {NAMESPACE}\n").encode()
    return source, bindings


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
    report["evaluation"] = {"worlds": len(worlds()), "oracle": "independent-deeming-truth-table"}
    raw, (source, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/RailwayPermissionTransition.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, source), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Railway permission transition artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "RailwayPermissionTransitionCertificates.lean"
        path.write_bytes(source)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(worlds())} abstract transition worlds checked; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
