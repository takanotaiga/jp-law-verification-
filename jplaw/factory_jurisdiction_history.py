"""Recheck the Factory Mortgage Act's incorporation of Civil Procedure Code Article 10."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import factory_jurisdiction_model as model
from .amendment_calendar import date_key
from .article_text_history import paragraph
from .civil_execution_registration_history import BOND, COMPANIES, CRIMINAL
from .dated_enactment import xml_record
from .december_2014_historical_cohort import capture_pair, select_units
from .dependency_scope import candidate_scope, qualified_opening, reaches, take_quote
from .early_commencement import extract_schedule, selector_membership
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_location import project
from .may_2015_historical_cohort import catalogue_clauses, compared, relevant_events
from .ndl_history import law_number_key, lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import day_status, identity, interval, opened_block, pinned_rows
from .source import json_bytes, write_atomic


DAY = "2011-06-30"
LAW = "408AC0000000109"
LAW_NUMBER = "平成8年法律第109号"
TITLE = "民事訴訟法"
RECONSTRUCTED = "numbered-jurisdiction-text-stable-under-reviewed-2011-amendments"
NAMESPACE = "JPVerify.FactoryJurisdictionHistoryCertificates"
CIVIL = "平成23年法律第36号"
TRADE = "平成17年法律第75号"


def binary_quoted_replacement(text, prefix):
    if not text.startswith(prefix):
        raise ValueError("A relay is addressed to a different original clause")
    old, rest = take_quote(text.removeprefix(prefix))
    if not rest.startswith("を"):
        raise ValueError("Expected a replacement operand")
    new, closing = take_quote(rest[1:])
    if closing != "に改める。":
        raise ValueError("Unexpected end of the relay amendment")
    return old, new


def civil_revision(root, event, spec, *, offline):
    doc, provenance, record = identity(root, CIVIL, spec["house"], offline)
    coordinate, = catalogue_clauses(event)
    if record["ndl_id"] != event["related_ndl_id"] or coordinate != ("main", "条", 1):
        raise ValueError("The 2011 jurisdiction amendment differs from the indexed enactment")
    result, _ = opened_block(doc, spec["block"], coordinate, TITLE, LAW_NUMBER, None)
    edit = paragraph(doc, spec["adjacent"][0])
    insertion = paragraph(doc, spec["adjacent"][1])
    if (edit["text"] != "第十条の次に次の一条を加える。" or insertion["paragraph"] != edit["paragraph"] + 2 or
            not insertion["text"].startswith("第十条の二　前節の規定により日本の裁判所が管轄権を有する訴えについて")):
        raise ValueError("The neighboring article number or enactment instruction differs")
    general = extract_schedule(doc, record["promulgated"])
    if general.get("reason") or general["exceptions"]:
        raise ValueError("The 2011 amendment has an unbound commencement exception")
    return {"number": CIVIL, "passage": provenance, "coordinate": coordinate, "scope": result,
            "neighbor": {"directive": edit, "inserted": insertion, "former": [10], "new": [10, 2]},
            "commencement": general}


def criminal_schedule(doc, record, pin, coordinates):
    original, boundary = pinned_rows(doc, pin)
    calendar = extract_schedule(doc, record["promulgated"])
    exceptions = calendar["exceptions"]
    if (calendar.get("reason") or len(exceptions) != 5 or original != [calendar["source"], *(row["source"] for row in exceptions)]
            or not calendar["general"]["earliest"] == calendar["general"]["latest"]):
        raise ValueError("The criminal-procedure amendments have an unbound date")
    first = re.search(r"並びに(附則第十条から第十二条まで)及び(第十六条の規定)$", exceptions[0]["selector"])
    if not first:
        raise ValueError("The first criminal-procedure exception differs")
    selectors = [first[1] + "の規定", "附則" + first[2], *(row["selector"] for row in exceptions[1:])]
    if any(selector_membership(selector, coordinate) is not False for selector in selectors for coordinate in coordinates):
        raise ValueError("A reviewed supplementary clause may have a separate effective date")
    return {"calendar": calendar, "rows": original, "boundary": boundary, "scope_selectors": selectors,
            "date": calendar["general"]["earliest"]}


def trade_relay(root, doc, spec, *, offline):
    original, provenance, identity_row = identity(root, TRADE, spec["house"], offline)
    rows, boundary = pinned_rows(doc, spec["relay"])
    direct, direct_end = pinned_rows(original, spec["direct"])
    if (qualified_opening(rows[0], identity_row["title"], TRADE) != 31 or
            qualified_opening(direct[0], TITLE, LAW_NUMBER) != 12 or not direct[0]["anchor"].startswith("DA")):
        raise ValueError("The Trade Secrets Act relay joins a different original enactment")
    expected = [
        "附則第一条ただし書を削る。",
        "附則第三条及び第四条を次のように改める。",
        "第三条及び第四条　削除",
        "附則第五条中",
        "附則第六条中",
        "附則第十三条及び第十四条を削る。",
    ]
    if len(rows[1:]) != len(expected) or not all(row["text"].startswith(s) for row, s in zip(rows[1:], expected, strict=True)):
        raise ValueError("The expected Trade Secrets Act supplementary footprint has changed")
    supplementary, _ = candidate_scope([r for r in rows[1:] if r["text"].startswith("附則")], supplement_only=True)
    targets = supplementary["supplement"]
    if reaches(supplementary, "supplement", (12,)) or not targets["articles"]:
        raise ValueError("The relay can change the original Civil Procedure Code amendment command")
    direct_scope, operands = candidate_scope(direct[1:])
    return {"publication": provenance, "relay": rows, "boundary": boundary, "predecessor_scope": supplementary,
            "earlier_civil_clause": direct, "earlier_boundary": direct_end, "scope": direct_scope, "operands": operands,
            "changed_commencement_proviso": rows[1]}


def company_relay(root, doc, spec, earlier, *, offline):
    company, company_source, company_id = identity(root, COMPANIES, earlier["companies"]["house"], offline)
    bond, bond_source, bond_id = identity(root, BOND, earlier["bond_parent"]["house"], offline)
    rows, boundary = pinned_rows(doc, spec["relay"])
    parent, parent_end = pinned_rows(bond, spec["bond_civil_clause"])
    renamed, renamed_end = pinned_rows(company, earlier["companies"]["amendment"])
    schedule, after_schedule = pinned_rows(company, earlier["companies"]["schedule"])
    if (qualified_opening(rows[0], company_id["title"], COMPANIES) != 32 or
            qualified_opening(renamed[0], bond_id["title"], BOND) != 242 or
            qualified_opening(parent[0], TITLE, LAW_NUMBER) != 113):
        raise ValueError("The companies and securities relay joins a different amendment")
    if (len(rows) != 4 or not rows[1]["text"].startswith(
            "第百四十四条中組織的な犯罪の処罰及び犯罪収益の規制等に関する法律別表第二") or
            [r["text"] for r in rows[2:]] != ["第百四十五条第二項を削る。", "附則第三号を削る。"] or
            not schedule[3]["text"].startswith("三　第百四十四条中組織的な犯罪の処罰及び犯罪収益の規制等に関する法律別表") or
            schedule[1]["text"] != "一　第二百四十二条の規定　この法律の公布の日"):
        raise ValueError("The indirect changes no longer exclude the underlying securities relay and its protected phase")
    assert_anchor = paragraph(company, spec["directive"])
    if assert_anchor not in renamed or "第二百四十二条" in rows[1]["text"] or not assert_anchor["text"].startswith("附則第百十三条中"):
        raise ValueError("The old Civil Procedure Code amendment is no longer in the isolated securities relay")
    old, new = binary_quoted_replacement(assert_anchor["text"], "附則第百十三条中")
    original, = parent[1:]
    if original["text"].count(old) != 1:
        raise ValueError("The earlier article command no longer contains one matching reference")
    prefix, suffix = original["text"].split(old)
    rewritten = {**original, "text": prefix + new + suffix}
    scope, operands = candidate_scope([rewritten])
    return {"company": company_source, "bond": bond_source, "relay": rows, "boundary": boundary,
            "directive": assert_anchor, "bond_parent": parent, "bond_boundary": parent_end,
            "company_boundary": renamed_end, "scope": scope, "operands": operands,
            "rewrite": {"left": prefix, "old": old, "new": new, "right": suffix, "result": rewritten["text"]},
            "commencement": {"preserved": schedule[1], "removed": schedule[3], "boundary": after_schedule,
                             "publication": company_id["promulgated"]}, "amended_company_operands": [144, 145]}


def full_archival_units(root, authority, citation, displays):
    result = {}
    for name, side in displays.items():
        data = (root / side["source"]["archive"]).read_bytes()
        if sha256(data).hexdigest() != side["source"]["sha256"]:
            raise ValueError("The independently verified archive was replaced")
        whole = archive_article(project(data, authority, ["10", "", ""]), "10")
        if select_units(whole, citation) != side["units"]:
            raise ValueError("The whole article projection and citation slice disagree")
        result[name] = {**side, "whole_article": whole}
    return result


def evaluate(root, ndl, legacy, earlier, recipe, *, offline):
    references = [(law, authority, cite) for law, authority, cite in cohort(ndl) if cite["asof"] == DAY]
    _, authority, cite = next(row for row in references if row[0] == LAW)
    if len(references) != 3 or cite["address"] != ["10", "2", ""]:
        raise ValueError("The factory jurisdiction citation no longer identifies the intended paragraph")
    previous, = [row for row in legacy["comparisons"] if row["law"] == LAW and row["citation"]["asof"] == DAY]
    if previous["citation"] != cite:
        raise ValueError("The historic archive references another source span")
    raw, revision = xml_record(root, recipe["source"], offline=offline)
    if any((c["revision"], c["source_sha256"]) != (revision["revision"], revision["sha256"]) for _, _, c in references):
        raise ValueError("The cited Factory Mortgage Act edition or digest differs")
    source_audit = verify_source_spans(root, [c for _, _, c in references], explicit_addresses=True)
    views = full_archival_units(root, authority, cite, capture_pair(root, authority, previous, recipe["earlier"], offline=offline))
    target_raw, target_edition = xml_record(root, recipe["comparison"], offline=offline)
    if target_edition["revision"].split("_")[0] != LAW or target_edition["date"] < views["after"]["day"]:
        raise ValueError("The independent Civil Procedure Code edition has the wrong law or date")
    units = xml_article(target_raw, "10")
    neighbor, = xml_article(target_raw, "10_2")
    initial, provenance, _ = identity(root, LAW_NUMBER, recipe["original"]["house"], offline)
    rows, after_original = pinned_rows(initial, recipe["original"]["block"])
    opening, second, third = [r["text"].split("　", 1) for r in rows]
    if (opening[0], second[0], third[0]) != ("第十条", "２", "３"):
        raise ValueError("Original promulgation does not contain the same article and paragraphs")
    original = [{"address": [str(i)], "text": row[1]} for i, row in enumerate((opening, second, third), 1)]
    before, after = (views[side]["whole_article"] for side in ("before", "after"))
    differences = {name: compared(a, b) for name, a, b in (
        ("original", original, before), ("archival", before, after), ("xml", after, units))}
    events = relevant_events(authority, views)
    latest, = lookup(root, LAW_NUMBER, offline=offline)["matches"]
    if (events != relevant_events(latest, views) or latest["ndl_id"] != authority["ndl_id"] or set(events) != {CIVIL, CRIMINAL}):
        raise ValueError("The citation's archive and renewed NDL amendment inventory disagree")
    civil = civil_revision(root, events[CIVIL], recipe["civil"], offline=offline)
    if civil["neighbor"]["inserted"]["text"].split("　", 1)[1] != neighbor["text"]:
        raise ValueError("The neighboring article's enacted wording differs from the later comparison edition")
    detail = earlier["criminal_procedure"]
    criminal, criminal_pub, criminal_id = identity(root, CRIMINAL, detail["house"], offline)
    coordinates = catalogue_clauses(events[CRIMINAL])
    if criminal_id["ndl_id"] != events[CRIMINAL]["related_ndl_id"] or coordinates != [("supplement", "条", 31), ("supplement", "条", 32)]:
        raise ValueError("Unexpected intermediary clauses in the criminal-procedure Act")
    crime_calendar = criminal_schedule(criminal, criminal_id, detail["schedule"], coordinates)
    if not DAY < crime_calendar["date"] <= views["after"]["day"]:
        raise ValueError("The scheduled relay falls outside the expected interval")
    trade = trade_relay(root, criminal, recipe["trade"], offline=offline)
    companies = company_relay(root, criminal, recipe["companies"], earlier, offline=offline)
    projection = [civil["scope"]["scope"], trade["scope"], companies["scope"]]
    unresolved = [key for key, unequal in differences.items() if unequal]
    if any(scope is None or not scope["main"]["articles"] or reaches(scope, "main", (10,)) for scope in projection):
        unresolved.append("unbound-or-overlapping-amendment")
    factory = xml_article(raw, "45")
    source_line = factory[1]
    if cite["path"] not in source_line["sentences"]:
        raise ValueError("The index citation is not the factory article's incorporated paragraph")
    legal = model.bind(factory, before)
    legal["status"] = "verified-numbered-premises" if not unresolved else "unverified"
    legal["oracle_worlds"] = {"ordinary": len(model.ordinary_worlds()), "factory": len(model.factory_worlds()),
                              "appeal": len(model.civil_appeal_worlds()), "imported_appeal": len(model.factory_appeal_worlds())}
    return {"law": LAW, "citation": cite, "citation_audit": source_audit, "source": revision, "displays": views,
            "original": {"publication": provenance, "text": rows, "following": after_original, "units": original},
            "comparison": {"edition": target_edition, "article": units, "adjacent": neighbor},
            "inventory": events, "index": latest["sources"], "civil": civil,
            "criminal": {"publication": criminal_pub, "calendar": crime_calendar, "trade": trade, "companies": companies},
            "model": legal, "differences": differences, "unresolved": unresolved,
            "status": RECONSTRUCTED if not unresolved else "unverified", "legal_applicability": "unverified",
            "assumptions": ["the dated left display and original promulgation provide the baseline for the numbered text",
                            "bracket publications and printed notices provide the amendment inventory",
                            "the reviewed model does not determine the appropriate court or apply the analogy to case facts"]}


def generate(report):
    statements, bindings = [], {}
    digest = sha256(json_bytes(report)).hexdigest()

    def certificate(kind, terms, proof=None):
        binding = {"kind": kind, "law": LAW, "citation": report["citation"], "report_sha256": digest}
        name = sha256(json_bytes(binding)).hexdigest()
        bindings[name] = binding
        if proof is None:
            proof = "rfl" if len(terms) == 1 else "⟨" + ", ".join("rfl" for _ in terms) + "⟩"
        statements.append(f"theorem cert_{name} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{name}")

    def nats(values):
        return lean_list(values, str)

    def encoded_scope(scope):
        return f"⟨{lean_list(scope['articles'], nats)}, " + lean_list(
            scope["ranges"], lambda span: f"({nats(span[0])}, {nats(span[1])})") + "⟩"

    views = report["displays"]
    if report["status"] == RECONSTRUCTED:
        for name, units in (("promulgated", report["original"]["units"]), ("left", views["before"]["whole_article"]),
                            ("right", views["after"]["whole_article"]), ("comparison", report["comparison"]["article"])):
            table = lean_list(units, lambda row: f"({lean_list(row['address'], lean_string)}, {lean_string(row['text'])})")
            statements.append(f"private def {name} : List (List String × String) := {table}")
        day = date_key(report["citation"]["asof"])
        first, last = (date_key(views[s]["day"]) for s in ("before", "after"))
        crime = report["criminal"]
        parent = crime["trade"]
        relay = crime["companies"]
        certificate("numbered-text-across-authorities", [
            f"decide ({first} < {day} ∧ {day} ≤ {last}) = true",
            "promulgated = left", "left = right", "right = comparison",
            f"List.all {lean_list([entry['main'] for entry in (report['civil']['scope']['scope'], parent['scope'], relay['scope'])], encoded_scope)} "
            "(fun (s : Scope) => s.clear [10]) = true",
        ])
        branch = report["civil"]["neighbor"]
        enacted = branch["inserted"]["text"].split("　", 1)[1]
        certificate("independent-numbered-neighbor", [
            f"decide (({nats(branch['former'])} : List Nat) ≠ {nats(branch['new'])}) = true",
            f"{lean_string(enacted)} = {lean_string(report['comparison']['adjacent']['text'])}"
        ])
        command = relay["rewrite"]
        original = relay["bond_parent"][1]["text"]
        shifted = date_key(crime["calendar"]["date"])
        certificate("numbered-criminal-amendment-chain", [
            f"decide ({day} < {shifted} ∧ {shifted} ≤ {last}) = true",
            f"({encoded_scope(parent['predecessor_scope']['supplement'])} : Scope).clear [12] = true",
            f"List.all {nats(relay['amended_company_operands'])} (fun n => n != 242) = true",
            "Edit.execute (Edit.substitute " + " ".join(lean_string(command[k]) for k in ("left", "old", "new", "right")) +
            f") (some {lean_string(original)}) = some (some {lean_string(command['result'])})"
        ])
        bind = report["model"]
        certificate("incorporated-and-relative-paragraphs", [
            f"{nats(bind['imported_paragraphs'])} = [2, 3]",
            f"{nats(bind['direct_nonappeal_predecessors'])} = [1, 2]",
            "(left.drop 1).map Prod.fst = [[\"2\"], [\"3\"]]",
        ])
        atom = {True: ".yes", False: ".no", None: ".unknown"}
        cases = [
            ("ordinary", model.ordinary_worlds(), 4, "fun (a, b, c, out) => ordinaryDesignation a b c == out"),
            ("factory", model.factory_worlds(), 5, "fun (s, p, a, b, out) => factoryIncorporation s p a b == out"),
            ("civil_appeal", model.civil_appeal_worlds(), 3, "fun (a, b, out) => civilNonAppeal a b == out"),
            ("factory_appeal", model.factory_appeal_worlds(), 3, "fun (a, b, out) => factoryNonAppeal a b == out"),
        ]
        for name, worlds, arity, predicate in cases:
            type_ = " × ".join(["Truth"] * arity)
            data = lean_list(worlds, lambda flags: "(" + ", ".join(atom[value] for value in flags) + ")")
            statements.append(f"private def worlds_{name} : List ({type_}) := {data}")
            certificate("oracle-" + name, [f"worlds_{name}.all ({predicate}) = true"])
        certificate("factory-nonappeal-needs-the-imported-basis", [
            "∀ (scope : Truth), factoryNonAppeal scope .no = .no"
        ], "noNonAppealInferenceWithoutImportedBasis")
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.FactoryJurisdiction\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory BondAdministration FactoryJurisdiction\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 3000000\n\n")
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=Path("data"), type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    for flag in ("ndl-report", "captures", "earlier-review", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    args = parser.parse_args()
    sources = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "earlier_review", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in sources.values()), offline=args.offline)
    report["inputs"] = {key: sha256(raw).hexdigest() for key, raw in sources.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {key: sha256(Path(key).read_bytes()).hexdigest() for key in (
                               "lean-toolchain", "JPVerify/ArticleTextHistory.lean",
                               "JPVerify/BondAdministration.lean", "JPVerify/FactoryJurisdiction.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != datum for path, datum in artifacts):
        raise ValueError("Factory-jurisdiction artifacts differ from verified sources")
    if bindings:
        with TemporaryDirectory() as directory:
            proof = Path(directory) / "Certificates.lean"
            proof.write_bytes(lean)
            valid, diagnostic = check(proof, bindings, timeout=120, axiom_free=True, namespace=NAMESPACE)
            if not valid:
                raise SystemExit(diagnostic)
    if not args.verify:
        for path, datum in artifacts:
            write_atomic(path, datum)
    print(report["status"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
