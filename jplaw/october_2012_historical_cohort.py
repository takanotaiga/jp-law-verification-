"""Reconstruct the two open October 2012 citation targets for postal revenue."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import postal_bank_revenue_model as model
from .amendment_calendar import date_key
from .amendment_inventory import xml_supplements
from .appendix_scope import SIGNATURE
from .article_text_history import paragraph
from .audit import independent
from .dated_enactment import date_witness, xml_record
from .december_2014_historical_cohort import capture_pair, select_units
from .dependency_scope import candidate_scope, qualified_opening, reaches
from .early_commencement import NUMBER, day_window, potential_schedule
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .may_2015_historical_cohort import catalogue_clauses, compared, relevant_events
from .ndl_history import law_number_key, lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import (
    ORDINAL, QUALIFIED, branches, day_status, identity, interval, opened_block, phase_windows, pinned_rows, publication,
)
from .cite import number
from .source import json_bytes, write_atomic


DAY = "2012-10-01"
BANK = "356AC0000000059"
POSTAL = "417AC0000000097"
RECOVERED = "numbered-text-stable-under-reviewed-october-2012-amendments"
NAMESPACE = "JPVerify.October2012HistoricalCohortCertificates"
REFORM = "平成24年法律第30号"
NONCONTENTIOUS = "平成23年法律第53号"
INSURANCE = "平成24年法律第23号"
FOREST = "平成24年法律第42号"
FINANCIAL = "平成24年法律第86号"
SOURCE_ORDINANCE = "平成24年財務省令第56号"
POSTAL_NUMBER = "平成17年法律第97号"
POSTAL_TITLE = "郵政民営化法"
ORDER = "平成24年政令第201号"
OLD_PREFIX = ("郵政改革法（平成二十三年法律第▼▼▼号）第五十三条第三項の規定によりなおその効力を有するものとされる"
              "郵政改革法及び日本郵政株式会社法の施行に伴う関係法律の整備等に関する法律"
              "（平成二十三年法律第▼▼▼号）第一条の規定による廃止前の")


def bound_publications(root, base, recipe, *, offline):
    result = {}
    for name, pin in recipe["amendments"].items():
        doc, source, identity_row = identity(root, name, pin["house"], offline)
        result[name] = {"document": doc, "record": identity_row, "source": source, "blocks": pin["blocks"]}
    shared, doc = publication(root, FINANCIAL, base["amendments"][FINANCIAL], offline=offline)
    if set(result) != {NONCONTENTIOUS, INSURANCE, REFORM, FOREST, "平成21年法律第59号"}:
        raise ValueError("Unexpected number of original amending instruments")
    result[FINANCIAL] = {"document": doc, "record": {"ndl_id": shared["ndl_id"]}, "source": shared["house"],
                         "blocks": base["amendments"][FINANCIAL]["blocks"], "calendar": shared}
    return result


def bind_calendar(root, sources, recipe, raw, *, offline):
    reform = sources[REFORM]
    doc = reform["document"]
    record = reform["record"]
    rows, end = pinned_rows(doc, recipe["reform_calendar"])
    location, _ = potential_schedule(doc)
    if (location is None or location[1] + 1 != rows[0]["paragraph"] or
            not rows[1]["text"].startswith("ただし、第一条の規定（")):
        raise ValueError("The Postal Privatization Act reform's commencement provision differs")
    general, _ = day_window(NUMBER.sub("", rows[0]["text"], count=1), record["promulgated"])
    bound = interval(general)
    resumed = rows[-1]["text"]
    if not resumed.endswith("附則第四十六条及び第四十七条の規定は、公布の日から施行する。") or "附則第四十条から第四十四条までの規定" not in resumed:
        raise ValueError("The three intermediary amendment clauses are not bound to promulgation")
    ordinance = xml_supplements(raw)[SOURCE_ORDINANCE]
    clause, = ordinance["opening_sentences"]
    if clause["text"] != "この省令は、郵政民営化法等の一部を改正する等の法律の施行の日（平成二十四年十月一日）から施行する。":
        raise ValueError("The Ministry of Finance source does not identify the wider reform commencement")
    order, = lookup(root, ORDER, offline=offline)["matches"]
    if (order["ndl_id"] != recipe["reform_order_ndl_id"] or
            order["title"] != record["title"] + "の施行期日を定める政令" or
            not bound[0] <= order["promulgated"] <= DAY <= bound[1]):
        raise ValueError("Indexed Cabinet Order does not match the reform and its documented commencement")
    other = sources[NONCONTENTIOUS]
    linked, following = pinned_rows(other["document"], recipe["noncontentious_calendar"])
    if (linked[0]["text"] != "この法律は、新非訟事件手続法の施行の日から施行する。" or
            any(not SIGNATURE.fullmatch(row["text"]) for row in linked[1:])):
        raise ValueError("The linked Non-Contentious Cases commencement clause differs")
    act, provenance, ndl = identity(root, "平成23年法律第51号", recipe["noncontentious_parent"]["house"], offline)
    evidence = date_witness(root, recipe["noncontentious_parent"]["xml"], offline=offline)
    original, _ = potential_schedule(act)
    parent_line = paragraph(act, original[1])
    body = NUMBER.sub("", parent_line["text"], count=1)
    parent_bound = interval(day_window(body, ndl["promulgated"])[0])
    if (ndl["title"] != "非訟事件手続法" or not DAY < evidence["date"] or
            not parent_bound[0] <= evidence["date"] <= parent_bound[1] or
            body != "この法律は、公布の日から起算して二年を超えない範囲内において政令で定める日から施行する。"):
        raise ValueError("Expected original Non-Contentious Cases Act commencement benchmark")
    return {"reform": {"window": bound, "date": DAY, "rows": rows, "boundary": end, "order_index": order,
                       "date_attestation": clause, "dated_supplement": ordinance["law_number"],
                       "intermediary_promulgation": record["promulgated"]},
            "noncontentious": {"date": evidence["date"], "rows": linked, "boundary": following,
                               "parent_schedule": parent_line, "parent_publication": provenance, "parent_edition": evidence}}


def ordinal_forest_list(rows, start=1):
    result = []
    for i, row in enumerate(rows, start):
        lead = ORDINAL.fullmatch(row["text"])
        selector = QUALIFIED.fullmatch(lead[2]) if lead else None
        if not lead or not selector or int(number(lead[1])) != i:
            raise ValueError("The enacted forestry indirect-amendment list has an unsupported entry")
        result.append({"law_number": law_number_key(selector[2]), "title": selector[1], "selector": selector[3], "text": row})
    return result


def postal_relay(name, coordinate, sources, recipe):
    parent = sources[name]
    reform = sources[REFORM]
    original, original_boundary = pinned_rows(parent["document"], parent["blocks"][f"{POSTAL}/{coordinate[0]}/{coordinate[2]}"])
    rows, boundary = pinned_rows(reform["document"], recipe["postal_relays"][name])
    details = {}
    if name == NONCONTENTIOUS:
        if qualified_opening(rows[0], parent["record"]["title"], name) != 40:
            raise ValueError("The revised non-contentious amendment identifies another parent")
        heading_change = f"第百五十六条の見出しを「（郵政民営化法の一部改正）」に改め、同条中「{OLD_PREFIX}」を削る。"
        if (rows[1]["text"] != heading_change or original[0]["text"].count(OLD_PREFIX) != 1 or qualified_opening(
                {**original[0], "text": original[0]["text"].replace(OLD_PREFIX, "", 1)}, POSTAL_TITLE, POSTAL_NUMBER) != 156 or
                [r["text"] for r in rows[2:]] != ["第百五十七条を次のように改める。", "第百五十七条　削除"]):
            raise ValueError("The substituted Postal Privatization Act opening changes more than its target qualifier")
        effective_rows = original[1:]
    elif name == INSURANCE:
        if qualified_opening(rows[0], parent["record"]["title"], name) != 42:
            raise ValueError("The substituted insurance amendment identifies another parent")
        if (original[0]["text"] != "第十一条　郵政改革法（平成二十四年法律第▼▼▼号）の一部を次のように改正する。" or
                [r["text"] for r in rows[1:3]] != ["附則第十一条を次のように改める。", "（郵政民営化法の一部改正）"] or
                qualified_opening(rows[3], POSTAL_TITLE, POSTAL_NUMBER) != 11):
            raise ValueError("The replacement is not confined to supplementary Article 11")
        effective_rows = rows[4:]
    else:
        placeholder = f"第四十四条　{parent['record']['title']}（平成二十四年法律第▼▼▼号）の一部を次のように改正する。"
        if (rows[0]["text"] != placeholder or not original[0]["text"].startswith("第二十八条　次に掲げる法律の規定中") or
                rows[1]["text"] != "附則第二十八条第四号を同条第五号とし、同条第三号の次に次の一号を加える。"):
            raise ValueError("The forestry insertion does not identify the same draft-numbered act and original list")
        entries = ordinal_forest_list(original[1:])
        inserted, = ordinal_forest_list(rows[2:], start=4)
        if len(entries) != 4 or any(r["law_number"] == POSTAL_NUMBER for r in entries) or (
                not rows[2]["text"].startswith("四　") or (inserted["law_number"], inserted["title"]) != (POSTAL_NUMBER, POSTAL_TITLE)):
            raise ValueError("The original list or added postal target differs")
        details["insertion"] = {"old_items": len(entries), "position": 4, "former_fourth_moved_to": 5, "source_item": rows[2]}
        effective_rows = [{**rows[2], "text": inserted["selector"]}]
    scope, operands = candidate_scope(effective_rows)
    if not scope["main"]["articles"] or scope["main"]["ranges"]:
        raise ValueError("The indirect postal rewrite lacks a bounded main-article target")
    return {"scope": scope, "operands": operands, "original": original, "original_boundary": original_boundary,
            "relay": rows, "relay_boundary": boundary, "relay_details": details}


def postal_origin(root, recipe, expected, *, offline):
    document, source, record = identity(root, POSTAL_NUMBER, recipe["postal_original"], offline)
    chapter = paragraph(document, "CA00353")
    excerpt = paragraph(document, "CA00356")
    if chapter["text"] != "第八章　郵便貯金銀行" or excerpt["text"] != "第九十四条　" + expected:
        raise ValueError("The original Postal Privatization Act's text or chapter differs")
    return {"source": source, "index": record["sources"], "chapter": chapter, "article": excerpt}


def audit_case(root, cite, law, authority, comparison, recipe, publications, calendars, *, offline):
    captures = capture_pair(root, authority, comparison, recipe["earlier"].get(law), offline=offline)
    raw, edition = xml_record(root, recipe["comparisons"][law], offline=offline)
    if edition["revision"].split("_")[0] != law or edition["date"] < captures["after"]["day"]:
        raise ValueError("The independent 2017 comparison has the wrong identity or date")
    units = select_units(xml_article(raw, cite["address"][0]), cite)
    first, last = (captures[side]["units"] for side in ("before", "after"))
    differences = {"archive": compared(first, last), "xml": compared(last, units)}
    number_ = law_number_key(authority["announcement"])
    refreshed, = lookup(root, number_, offline=offline)["matches"]
    inventory = relevant_events(refreshed, captures)
    if refreshed["ndl_id"] != authority["ndl_id"] or inventory != relevant_events(authority, captures):
        raise ValueError("The refreshed catalogue and printed amendment notices do not agree")
    reviews, unresolved = [], []
    target = (int(cite["address"][0]),)
    for name, event in inventory.items():
        review = publications[name]
        if review["record"]["ndl_id"] != event["related_ndl_id"]:
            raise ValueError("The catalogue relation points to a different House enactment")
        previous = None
        for coordinate in catalogue_clauses(event):
            area, _, n = coordinate
            pin = review["blocks"][f"{law}/{area}/{n}"]
            if law == POSTAL and name in recipe["postal_relays"]:
                evidence = postal_relay(name, coordinate, publications, recipe)
            elif law == POSTAL and name == REFORM and area == "supplement":
                if n != 40:
                    raise ValueError("Unexpected direct catalogue supplementary Postal Privatization Act relay")
                prior = catalogue_clauses(inventory[NONCONTENTIOUS])
                [original_coordinate] = prior
                evidence = postal_relay(NONCONTENTIOUS, original_coordinate, publications, recipe)
            else:
                evidence, previous = opened_block(review["document"], pin, coordinate, authority["title"], number_, previous)
            scope = evidence["scope"]
            phases = []
            if name == NONCONTENTIOUS:
                phases = [[calendars["noncontentious"]["date"]] * 2]
            elif name == FINANCIAL:
                calendar = review["calendar"]
                phases = [phase_windows(calendar, key) for key in branches(calendar, coordinate, authority["title"])]
            elif name == REFORM and area == "supplement":
                phases = [[calendars["reform"]["intermediary_promulgation"]] * 2]
            elif name == REFORM:
                phases = [[calendars["reform"][key]] * 2 for key in ("intermediary_promulgation", "date")]
            complete = scope is not None and any(part["articles"] or part["ranges"] for part in scope.values())
            if not complete or reaches(scope, "main", target):
                unresolved.append({"amendment": name, "clause": coordinate, "reason": evidence.get("reason", "target-overlap")})
            reviews.append({"amendment": name, "clause": coordinate, "scope": evidence,
                            "commencement": [{"window": phase, "status": day_status(DAY, phase)} for phase in phases]})
    if len({(r["amendment"], r["clause"]) for r in reviews}) != len(reviews) or set(inventory) != {r["amendment"] for r in reviews}:
        raise ValueError("An indexed amendment is missing or duplicated in the review")
    if law == POSTAL and not differences["archive"]:
        original = postal_origin(root, recipe, first[0]["text"], offline=offline)
    else:
        original = None
    unresolved += [{"reason": reason + "-difference"} for reason, rows in differences.items() if rows]
    return {"law": law, "title": authority["title"], "citation": cite, "displays": captures, "independent": {"edition": edition, "units": units},
            "inventory": inventory, "index": refreshed["sources"], "reviews": reviews, "unresolved": unresolved, "original_postal_enactment": original,
            "differences": differences, "status": RECOVERED if not unresolved else "unverified", "legal_applicability": "unverified"}


def evaluate(root, ndl, archive, base, recipe, *, offline):
    candidates = [(law, a, c) for law, a, c in cohort(ndl) if c["asof"] == DAY]
    current = {law: (a, c) for law, a, c in candidates if law in {BANK, POSTAL}}
    prior = [c for law, _, c in candidates if law not in current]
    if len(candidates) != 4 or len(current) != 2 or set(recipe["comparisons"]) != set(current):
        raise ValueError("October cohort is incomplete")
    captures = [row for row in archive["comparisons"] if row["citation"]["asof"] == DAY and row["law"] in current]
    if sorted(row["law"] for row in captures) != sorted(current):
        raise ValueError("The archive does not have a unique observation row per remaining citation")
    raw, source = xml_record(root, recipe["source"], offline=offline)
    if any((c["revision"], c["source_sha256"]) != (source["revision"], source["sha256"]) for _, c in current.values()):
        raise ValueError("The two citation spans have another source")
    _, previous = xml_record(root, recipe["prior_source"], offline=offline)
    spans = verify_source_spans(root, [c for _, _, c in candidates], explicit_addresses=True)
    sources = bound_publications(root, base, recipe, offline=offline)
    schedule = bind_calendar(root, sources, recipe, raw, offline=offline)
    cases = []
    for row in sorted(captures, key=lambda r: r["law"]):
        law = row["law"]
        authority, cite = current[law]
        if cite != row["citation"]:
            raise ValueError("A legacy comparison identifies a different citation span")
        cases.append(audit_case(root, cite, law, authority, row, recipe, sources, schedule, offline=offline))
    bank, postal = cases
    _, _, sentences = independent(raw)
    citation_path = bank["citation"]["path"]
    if citation_path != postal["citation"]["path"]:
        raise ValueError("The referenced definitions occur in different sections of the source ordinance")
    semantic = model.audit(sentences[citation_path], bank["displays"]["before"]["units"], postal["displays"]["before"]["units"])
    semantic["status"] = "reviewed-encoded-sentence" if all(r["status"] == RECOVERED for r in cases) else "unverified"
    semantic["oracle_worlds"] = {"definition": len(model.definition_worlds()), "postal_definition": len(model.postal_worlds()),
                                 "office": len(model.office_worlds()), "receipt": len(model.receipt_worlds())}
    return {"day": DAY, "cases": cases, "source": source, "prior_source": previous, "source_spans": spans, "previous_citations": prior,
            "publications": {name: data["source"] for name, data in sources.items()}, "calendar": schedule, "receipt_model": semantic,
            "counts": {"targets": len(cases), "reconstructed": sum(c["status"] == RECOVERED for c in cases),
                       "events": sum(len(c["inventory"]) for c in cases), "clauses": sum(len(c["reviews"]) for c in cases),
                       "units": sum(len(c["independent"]["units"]) for c in cases)},
            "legal_applicability": "unverified",
            "assumptions": ["the left displayed edition supplies the scoped text at the beginning of the bracket",
                            "NDL bracket publications and printed pending notices supply the bounded inventory",
                            "certificates recheck the numbered scopes and the entered model of the cited scope"]}


def generate(report):
    statements, bindings = [], {}
    report_sha = sha256(json_bytes(report)).hexdigest()
    day = date_key(report["day"])

    def certificate(kind, law, terms, proof=None):
        binding = {"kind": kind, "law": law, "asof": report["day"], "source_revision": report["source"]["revision"],
                   "report_sha256": report_sha}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        if proof is None:
            proof = "rfl" if len(terms) == 1 else "⟨" + ", ".join("rfl" for _ in terms) + "⟩"
        statements.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{key}")

    def scope(node):
        def numbers(seq):
            return lean_list(seq, str)
        return f"⟨{lean_list(node['articles'], numbers)}, " + lean_list(
            node["ranges"], lambda seq: f"({numbers(seq[0])}, {numbers(seq[1])})") + "⟩"

    def witness(units):
        return lean_list(units, lambda row: f"({lean_list(row['address'], lean_string)}, {lean_string(row['text'])})")

    for index, case in enumerate(report["cases"]):
        before, after = (case["displays"][side] for side in ("before", "after"))
        left, right, xml = (f"units_{index}_{label}" for label in ("left", "right", "xml"))
        if all(not rows for rows in case["differences"].values()):
            for name, source in zip((left, right, xml), (before["units"], after["units"], case["independent"]["units"]), strict=True):
                statements.append(f"private def {name} : List (List String × String) := {witness(source)}")
            terms = [f"decide ({date_key(before['day'])} < {day} ∧ {day} ≤ {date_key(after['day'])}) = true",
                     f"{left} = {right}", f"{right} = {xml}"]
            if case["status"] == RECOVERED:
                clear = lean_list([r["scope"]["scope"]["main"] for r in case["reviews"]], scope)
                terms.append(f"List.all {clear} (fun (s : Scope) => s.clear [{case['citation']['address'][0]}]) = true")
                if original := case["original_postal_enactment"]:
                    body = original["article"]["text"].split("　", 1)[1]
                    terms.append(f"{left} = [([\"1\"], {lean_string(body)})]")
            certificate("reviewed-reference-text" if case["status"] == RECOVERED else "matching-observations", case["law"], terms)
    calendar = report["calendar"]
    general = calendar["reform"]
    original = calendar["noncontentious"]
    lo, hi = map(date_key, general["window"])
    certificate("reform-commencement-bounds", POSTAL, [
        f"decide ({lo} ≤ {day} ∧ {day} ≤ {hi}) = true",
        f"decide ({date_key(general['intermediary_promulgation'])} < {day} ∧ {day} < {date_key(original['date'])}) = true"
    ])
    pending = sorted({tuple(w["window"]) for c in report["cases"] for r in c["reviews"]
                      for w in r["commencement"] if w["window"] and w["status"] == "pending"})
    if pending:
        certificate("pending-statutory-amendments", BANK, [
            f"decide ({day} < {date_key(start)} ∧ {date_key(start)} ≤ {date_key(end)}) = true" for start, end in pending
        ])
    if report["receipt_model"]["status"] == "reviewed-encoded-sentence":
        bank, postal = report["cases"]
        combined = [x["scope"]["relay_details"]["insertion"] for x in postal["reviews"]
                    if "relay_details" in x["scope"] and "insertion" in x["scope"]["relay_details"]]
        insertion, = combined
        certificate("qualified-forestry-insertion", POSTAL, [
            f"decide ({insertion['position']} ≤ {insertion['old_items']} ∧ "
            f"{insertion['former_fourth_moved_to']} = {insertion['old_items']} + 1) = true"
        ])
        values = {True: ".yes", False: ".no", None: ".unknown"}

        def truth_tuple(flags):
            return "(" + ", ".join(values[value] for value in flags) + ")"

        def office(flags):
            return "⟨" + ", ".join(values[value] for value in flags) + "⟩"

        cases = [
            ("definition", model.definition_worlds(), "Truth × Truth × Truth × Truth × Truth × Truth", truth_tuple,
             "fun (a, b, c, d, e, out) => bankingAgency ⟨a, b, c, d, e⟩ == out"),
            ("postal_definition", model.postal_worlds(), "Truth × Truth × Truth × Truth × Truth", truth_tuple,
             "fun (a, b, c, d, out) => postalSavingsBank a b c d == out"),
            ("office", model.office_worlds(), "Office × Truth",
             lambda row: f"({office(row[:-1])}, {values[row[-1]]})",
             "fun (o, out) => receiptOffice o == out"),
            ("receipt", model.receipt_worlds(), "Truth × Office × Truth × Truth × Truth",
             lambda row: f"({values[row[0]]}, {office(row[1])}, {values[row[2]]}, {values[row[3]]}, {values[row[4]]})",
             "fun (s, o, a, f, out) => receiptMark s o a f == out"),
        ]
        for label, worlds, type_, render, comparison in cases:
            terms = []
            for offset in range(0, len(worlds), 96):
                name = f"examples_{label}_{offset}"
                statements.append(f"private def {name} : List ({type_}) := {lean_list(worlds[offset:offset + 96], render)}")
                terms.append(f"{name}.all ({comparison}) = true")
            certificate(f"oracle-{label}", bank["law"] if label == "definition" else postal["law"], terms)
        certificate("limited-receipt-obligation-outside-exclusion", POSTAL, [
            "∀ (o : Office) (a f : Truth), o.centralBranchOrAgent = .yes → receiptMark .yes o a f = a.both f"
        ], "fun o a f h => headBranchOrAgent o a f h")
    header = (
        "import JPVerify.ArticleTextHistory\nimport JPVerify.PostalBankRevenue\n\n"
        f"namespace {NAMESPACE}\nopen ArticleTextHistory BondAdministration PostalBankRevenue\n"
        "set_option maxRecDepth 8192\nset_option maxHeartbeats 16000000\n\n"
    )
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("ndl-report", "captures", "shared-review", "review", "output", "lean-output", "proof-manifest"):
        p.add_argument(f"--{flag}", required=True, type=Path)
    p.add_argument("--data", default=Path("data"), type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    source_files = {name: getattr(args, name).read_bytes() for name in ("ndl_report", "captures", "shared_review", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in source_files.values()), offline=args.offline)
    report["inputs"] = {name: sha256(data).hexdigest() for name, data in source_files.items()}
    report["laws"] = [{k: c[k] for k in ("law", "citation", "status")} for c in report["cases"] if c["status"] == RECOVERED]
    lean, bindings = generate(report)
    raw = json_bytes(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in
                                             ("lean-toolchain", "JPVerify/ArticleTextHistory.lean",
                                              "JPVerify/BondAdministration.lean", "JPVerify/PostalBankRevenue.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != data for path, data in artifacts):
        raise ValueError("October cohort audit does not reproduce the versioned evidence")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, timeout=180, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, data in artifacts:
            write_atomic(path, data)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
