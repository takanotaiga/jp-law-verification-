"""Audit the numbered units cited by the December 2014 Secured Bond Trust Act."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .article_text_history import ARTICLE, address, paragraph
from .cite import NUM, number
from .dated_enactment import xml_record
from .dependency_scope import qualified_opening, reaches, take_quote
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .may_2015_historical_cohort import (
    COMMON, catalogue_clauses, compared, explicit_suffix_insertions,
    merged_publications, mixed_list_target, relevant_events,
)
from .ndl_history import law_number_key, lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import DIRECT, branches, day_status, direct_scope, identity, opened_block, phase_windows, pinned_rows
from . import local_tax_amendment_relay, social_medical_bond
from .source import json_bytes, write_atomic


DAY = "2014-12-01"
PRECEDING_RECOVERY = "140AC0000000045"
RECOVERED = "numbered-text-stable-under-reviewed-december-2014-amendments"
NAMESPACE = "JPVerify.December2014HistoricalCohortCertificates"


def select_units(units, cite):
    trail = [value for value in cite["address"][1:] if value]
    selected = [row for row in units if row["address"][:len(trail)] == trail]
    if not selected or trail and selected[0]["address"] != trail:
        raise ValueError("The cited numeric address has no unique active unit")
    return selected


def capture_pair(root, authority, reference, earlier, *, offline):
    law, cite = reference["law"], reference["citation"]
    asof = cite["asof"]
    records = {row["source"]["timestamp"]: row for row in reference["observations"]}
    result = {}
    for side in ("before", "after"):
        ts = reference["selected"][side]
        if ts is None and side == "before" and earlier:
            selected, window = earlier["capture"], earlier["window"]
        elif ts in records:
            selected, window = records[ts]["source"], capture_window(asof)
        else:
            raise ValueError("The cohort citation is missing a required archive witness")
        pin = {key: selected[key] for key in ("timestamp", "sha256")}
        raw, source = next(captures(root, statute_path(law), {**window, "captures": [pin]}, offline=offline))
        day = capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat()
        located = project(raw, authority, cite["address"])
        observed = {"source": source, "day_jst": day, "projection": located}
        if ts is not None and observed != records[ts]:
            raise ValueError("The verified archive does not reproduce the recorded citation projection")
        article = archive_article(project(raw, authority, [cite["address"][0], "", ""]), cite["address"][0])
        result[side] = {"source": source, "day": day, "notices": located["printed_uncommenced"],
                        "units": select_units(article, cite)}
    if not result["before"]["day"] < asof <= result["after"]["day"]:
        raise ValueError("The verified archive dates do not bracket the citation")
    return result


def paired_opening(doc, spec, coordinate, title, law_number):
    rows, boundary = pinned_rows(doc, spec)
    previous, join = pinned_rows(doc, spec["previous"])
    opening = rows[0]
    lead = DIRECT.fullmatch(opening["text"])
    predecessor = qualified_opening(previous[0], title, law_number)
    area, unit, ordinal = coordinate
    prefix = "CA" if area == "main" else "DA"
    if (not lead or unit != "条" or int(number(lead[1])) != ordinal or lead[2] != title
            or predecessor != ordinal - 1 or join != opening
            or not opening["anchor"].startswith(prefix) or not previous[0]["anchor"].startswith(prefix)):
        raise ValueError("Unqualified opener has no immediately preceding qualified amendment")
    return rows, boundary, previous[0]


def paired_direct(doc, spec, coordinate, title, law_number):
    rows, boundary, previous = paired_opening(doc, spec, coordinate, title, law_number)
    return {"opening": rows[0], "boundary": boundary, "qualified_predecessor": previous,
            **direct_scope(rows[1:], explicit_suffix_insertions(doc, spec))}


def paragraph_edits(row, address_):
    """Read a restricted chain of substitutions in explicit paragraphs of one article."""
    match = ARTICLE.match(row["text"])
    if not match or address(match[0]) != address_:
        raise ValueError("The reviewed addressed substitution does not name the expected article")
    if not row["text"].endswith("。"):
        raise ValueError("Incomplete paragraph-edit sentence")
    tail = row["text"][match.end():]
    touched = []
    while tail:
        selector = re.match(rf"第({NUM})項中", tail)
        if not selector:
            raise ValueError("Unsupported paragraph selector in chained edit")
        touched.append(int(number(selector[1])))
        tail = tail[selector.end():]
        while True:
            _, tail = take_quote(tail)
            if tail.startswith("を"):
                _, tail = take_quote(tail[1:])
                verb = re.match(r"に改め(?:る。|、)", tail)
            elif tail.startswith("の下に"):
                _, tail = take_quote(tail[3:])
                verb = re.match(r"を加え(?:る。|、)", tail)
            else:
                raise ValueError("Unsupported paragraph-level edit operand")
            if not verb:
                raise ValueError("Unsupported paragraph-level edit command")
            tail = tail[verb.end():]
            if not tail.startswith("「"):
                break
        if tail:
            if not tail.startswith("同条"):
                raise ValueError("The chained paragraph edit may reach a different article")
            tail = tail[2:]
    return touched


def supplementary_only(root, doc, spec, coordinate, parent, original_number, original_title, *, offline):
    source, provenance, record = identity(root, parent, spec["parent"], offline)
    main = paragraph(source, "CA00003" if parent != "平成22年法律第51号" else "CA00002")
    if parent == "平成22年法律第51号":
        preceding = "平成17年法律第38号"
        earlier, earlier_source, earlier_record = identity(root, preceding, spec["earlier"], offline)
        first = paragraph(earlier, "CA00003")
        if (main["text"] != f"{earlier_record['title']}（平成十七年法律第三十八号）の一部を次のように改正する。"
                or qualified_opening(first, original_title, original_number) != 1):
            raise ValueError("The transitional relay does not identify its predecessor")
        lineage = [earlier_source, first]
    elif qualified_opening(main, original_title, original_number) == 1:
        lineage = []
    else:
        raise ValueError("The transitional parent does not amend the cited law")
    if spec.get("previous"):
        rows, boundary, _ = paired_opening(doc, spec, coordinate, record["title"], parent)
    else:
        rows, boundary = pinned_rows(doc, spec)
        if qualified_opening(rows[0], record["title"], parent) != coordinate[2] or not rows[0]["anchor"].startswith("CA"):
            raise ValueError("The transitional clause targets a different parent")
    commands = [row for row in rows[1:] if doc.paragraph_cells[row["paragraph"] - 1] is None]
    inserted = spec.get("supplement_insert")
    if inserted:
        first, last = inserted
        expected = [f"第十条の{label}" for label in ("二", "三", "四", "五", "六", "七", "八", "九")]
        marker = next(row for row in commands if row["anchor"] == first)
        if not re.fullmatch(r"附則第十条の次に次の八条を加える。", marker["text"]):
            raise ValueError("Supplementary insertion has a different scope")
        seen = [m[0] for row in commands if row["paragraph"] > marker["paragraph"] and
                (m := ARTICLE.match(row["text"]))]
        if seen != expected or commands[-1]["anchor"] != last:
            raise ValueError("The inserted supplementary article sequence differs")
        commands = [row for row in commands if row["paragraph"] <= marker["paragraph"]]
    direct = []
    for row in commands:
        if re.match(rf"^附則第{NUM}条", row["text"]):
            direct.append(row)
        elif (not direct or row["paragraph"] != direct[-1]["paragraph"] + 1
              or not direct[-1]["text"].endswith("後段として次のように加える。")
              or not row["text"].startswith("この場合において、")):
            raise ValueError(f"Unbounded transitional command at {row['anchor']}")
    if not direct:
        raise ValueError("No bounded supplementary selector")
    return {"original_parent": provenance, "lineage": lineage, "initial_amendment": main, "text": rows, "boundary": boundary,
            "supplementary_scope": {"main": {"articles": [], "ranges": []}}, "directives": direct}


def review_clauses(root, law, authority, cite, displays, sources, recipe, *, offline):
    expected = relevant_events(authority, displays)
    law_number = law_number_key(authority["announcement"])
    refreshed, = lookup(root, law_number, offline=offline)["matches"]
    events = relevant_events(refreshed, displays)
    if refreshed["ndl_id"] != authority["ndl_id"] or events != expected:
        raise ValueError("The independently refreshed NDL catalogue differs")
    reviewed, unresolved = [], []
    target = tuple(map(int, cite["address"][0].split("_")))
    ordinal_review = None
    if law == local_tax_amendment_relay.LAW:
        ordinal_review = local_tax_amendment_relay.audit(root, events, sources, recipe["local_tax_relay"], DAY, offline=offline)
    for name, event in events.items():
        coordinates = catalogue_clauses(event)
        is_ordinal = ordinal_review is not None and name == local_tax_amendment_relay.ORDINAL_ACT
        if is_ordinal:
            if coordinates:
                raise ValueError("Ordinal catalogue fallback would hide explicit clauses")
            coordinates = ordinal_review["main_clauses"]
        if not coordinates or name not in sources:
            unresolved.append({"amendment": name, "reason": "unbound-catalogue-amendment"})
            continue
        calendar, doc, blocks = sources[name]
        if event["related_ndl_id"] != calendar["ndl_id"]:
            raise ValueError("NDL relationship points to a different promulgated statute")
        prior = None
        for coordinate in coordinates:
            area, _, ordinal = coordinate
            key = f"{law}/{area}/{ordinal}"
            record = {"amendment": name, "clause": coordinate}
            if key not in blocks:
                unresolved.append({**record, "reason": "unreviewed-original-clause"})
                continue
            spec = blocks[key]
            kind = spec["kind"]
            title = authority["title"]
            selected = None
            if kind == "mixed-list":
                check_ = mixed_list_target(doc, spec, coordinate, title, law_number)
            elif kind == "paired-direct":
                check_ = paired_direct(doc, spec, coordinate, title, law_number)
            elif kind == "transitional":
                check_ = {"scope": None, "reason": "transitional-predecessor"}
            else:
                check_, selected = opened_block(doc, explicit_suffix_insertions(doc, spec), coordinate, title, law_number, prior)
            prior = selected if kind == "numbered-list" else None
            windows = []
            if name in COMMON:
                for phase, operands in branches(calendar, coordinate, title).items():
                    window = phase_windows(calendar, phase)
                    windows.append({"phase": phase, "operands": operands, "window": window,
                                    "at_citation": day_status(DAY, window)})
            elif is_ordinal and ordinal == 2:
                windows = [{"phase": row["exception"], "operands": row["source"], "window": row["window"],
                            "at_citation": day_status(DAY, row["window"])}
                           for row in ordinal_review["commencement"]["second_stage"]]
            result = {**record, "review": check_, "date_windows": windows}
            scope = check_["scope"]
            if kind in {"indirect", "transitional"}:
                transition = recipe["transitional"][name][key]
                parent = transition["number"]
                result["indirect"] = supplementary_only(root, doc, {**spec, **transition}, coordinate, parent,
                                                        law_number, title, offline=offline)
                result["status"] = "supplementary-predecessor-only"
            elif scope is not None and any(s["articles"] or s["ranges"] for s in scope.values()) and not reaches(scope, "main", target):
                result["status"] = "article-outside-scope"
            elif windows and all(window["at_citation"] == "pending" for window in windows):
                result["status"] = "all-clause-phases-pending"
            elif scope is not None and spec.get("paragraph_edits") and cite["address"][1]:
                rows, _ = pinned_rows(doc, spec)
                main = scope["main"]
                overlaps = [row for row in check_["operands"] if row["area"] == "main" and target in row["articles"]]
                if (any(low <= target <= high for low, high in main["ranges"])
                        or [row["anchor"] for row in overlaps] != spec["paragraph_edits"]):
                    raise ValueError("Unreviewed overlap in paragraph edit")
                result["paragraph_edits"] = [n for row in rows if row["anchor"] in spec["paragraph_edits"]
                                             for n in paragraph_edits(row, target)]
                if int(cite["address"][1]) in result["paragraph_edits"]:
                    raise ValueError("The chained edit changes the cited paragraph")
                result["status"] = "paragraph-outside-edited-paragraphs"
            else:
                failure = "possible-address-overlap" if scope is not None else check_.get("reason", "unresolved-scope")
                result["status"] = "unverified"
                unresolved.append({**record, "reason": failure})
            reviewed.append(result)
    results = {"events": events, "index": refreshed["sources"], "reviews": reviewed, "unresolved": unresolved}
    if ordinal_review is not None:
        indirect = ordinal_review["early_relay"]["targets"]
        if any(row["area"] == "main" and row["article"] == target for row in indirect):
            unresolved.append({"amendment": local_tax_amendment_relay.EARLY_RELAY, "reason": "indirect-address-overlap"})
        results["ordinal_amendment"] = ordinal_review
    return results


def evaluate(root, ndl, legacy, base, recipe, *, offline):
    all_citations = {law: (authority, cite) for law, authority, cite in cohort(ndl) if cite["asof"] == DAY}
    comparisons = [row for row in legacy["comparisons"] if row["citation"]["asof"] == DAY]
    selected = {row["law"]: row for row in comparisons if row["law"] != PRECEDING_RECOVERY}
    if (len(comparisons) != 6 or len(all_citations) != 12 or len(selected) != 5 or
            not selected.keys() < all_citations.keys() or PRECEDING_RECOVERY not in all_citations or selected.keys() != recipe["comparisons"].keys()):
        raise ValueError("The cohort must cover every legacy citation dated 2014-12-01")
    sources = merged_publications(root, base["amendments"], recipe["publications"], offline=offline)
    _, source = xml_record(root, recipe["source"], offline=offline)
    citations = [cite for _, cite in all_citations.values()]
    if any((cite["revision"], cite["source_sha256"]) != (source["revision"], source["sha256"]) for cite in citations):
        raise ValueError("The citation revision or digest does not agree with the pinned source")
    audit = verify_source_spans(root, citations, explicit_addresses=True)
    results = []
    for law, previous in sorted(selected.items()):
        authority, cite = all_citations[law]
        if previous["citation"] != cite:
            raise ValueError("Archive references a different source citation")
        displays = capture_pair(root, authority, previous, recipe["earlier"].get(law), offline=offline)
        raw, edition = xml_record(root, recipe["comparisons"][law], offline=offline)
        if edition["revision"].split("_")[0] != law or edition["date"] < displays["after"]["day"]:
            raise ValueError("The independent comparator is a different law or precedes the right witness")
        independent = select_units(xml_article(raw, cite["address"][0]), cite)
        left, right = (displays[side]["units"] for side in ("before", "after"))
        differences = {"legacy": compared(left, right), "xml": compared(right, independent)}
        scope = review_clauses(root, law, authority, cite, displays, sources, recipe, offline=offline)
        unresolved = [*scope["unresolved"], *({"reason": key + "-text-mismatch"} for key, values in differences.items() if values)]
        results.append({"law": law, "title": authority["title"], "citation": cite, "displays": displays,
                        "comparison": {"edition": edition, "units": independent}, "differences": differences,
                        "amendments": scope, "unresolved": unresolved, "status": RECOVERED if not unresolved else "unverified",
                        "legal_applicability": "unverified"})
    metrics = {"citations": len(results), "reconstructed": sum(row["status"] == RECOVERED for row in results),
               "numbered_units": sum(len(row["comparison"]["units"]) for row in results),
               "catalogue_events": sum(len(row["amendments"]["events"]) for row in results),
               "reviewed_clauses": sum(len(row["amendments"]["reviews"]) for row in results),
               "unresolved_reasons": dict(Counter(failure["reason"] for row in results for failure in row["unresolved"]))}
    medical, = [case for case in results if case["law"] == social_medical_bond.STATUTE]
    delegated = social_medical_bond.audit(root, medical, recipe["social_medical"], offline=offline)
    return {"day": DAY, "source_revision": source, "citation_spans": audit, "previous_recoveries": sorted(all_citations.keys() - selected.keys()),
            "publications": {name: source[0] for name, source in sources.items()}, "cases": results, "counts": metrics,
            "social_medical_bond": delegated,
            "legal_applicability": "unverified",
            "assumptions": ["left display supplies the baseline numbered wording",
                            "NDL publications within the bracket and printed pending notices supply candidates",
                            "numbered transcriptions remove only HTML line breaks and XML column separators are retained",
                            "certificates check encoded excerpts, date bounds and selector projections"]}


def generate(report):
    declarations, bindings = [], {}
    day = date_key(report["day"])
    report_hash = sha256(json_bytes(report)).hexdigest()

    def numbers(items):
        return lean_list(items, str)

    def scope(value):
        members = lean_list(value["articles"], numbers)
        intervals = lean_list(value["ranges"], lambda span: f"({numbers(span[0])}, {numbers(span[1])})")
        return f"⟨{members}, {intervals}⟩"

    def witness(units):
        return lean_list(units, lambda row: f"({lean_list(row['address'], lean_string)}, {lean_string(row['text'])})")

    def certificate(case, kind, terms, proof=None):
        binding = {"kind": kind, "law": case["law"], "citation": case["citation"],
                   "report_sha256": report_hash}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        if proof is None:
            proof = "⟨" + ", ".join("rfl" for _ in terms) + "⟩" if len(terms) > 1 else "rfl"
        declarations.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(terms) +
                            f" := {proof}\n#print axioms cert_{key}")

    for idx, case in enumerate(report["cases"]):
        before, after = (case["displays"][side] for side in ("before", "after"))
        left, right, xml = (f"units_{idx}_{tag}" for tag in ("left", "right", "xml"))
        for name, units in zip((left, right, xml), (before["units"], after["units"], case["comparison"]["units"]), strict=True):
            declarations.append(f"private def {name} : List (List String × String) := {witness(units)}")
        terms = [f"decide ({date_key(before['day'])} < {day} ∧ {day} ≤ {date_key(after['day'])}) = true",
                 f"{left} = {right}", f"{right} = {xml}"]
        if any(case["differences"].values()):
            continue
        if case["status"] == RECOVERED:
            target = numbers(case["citation"]["address"][0].split("_"))
            checks = case["amendments"]["reviews"]
            clear = [row["review"]["scope"]["main"] for row in checks if row["status"] == "article-outside-scope"]
            supplementary = [row["indirect"]["supplementary_scope"]["main"] for row in checks
                             if row["status"] == "supplementary-predecessor-only"]
            pending = sorted({tuple(branch["window"]) for row in checks if row["status"] == "all-clause-phases-pending"
                              for branch in row["date_windows"]})
            paragraph_edits = [n for row in checks for n in row.get("paragraph_edits", [])]
            terms.extend([
                f"List.all {lean_list(clear + supplementary, scope)} (fun (s : Scope) => s.clear {target}) = true",
                *(f"CommencementSchedule.status {day} (some ⟨{date_key(lo)}, {date_key(hi)}⟩) = .pending" for lo, hi in pending),
            ])
            if paragraph_edits:
                terms.append(f"List.all {numbers(paragraph_edits)} (fun p => p != {case['citation']['address'][1]}) = true")
        certificate(case, "historical-numbered-text-and-encoded-scope" if case["status"] == RECOVERED else "three-observed-transcriptions", terms)
        if ordinal := case["amendments"].get("ordinal_amendment"):
            early = ordinal["early_relay"]
            late = ordinal["late_relay"]
            renumbering = ordinal["renumbering"]
            article = numbers(case["citation"]["address"][0].split("_"))
            first = [row["article"] for row in early["targets"] if row["area"] == "main"]
            supplementary = [row["article"] for row in early["targets"] if row["area"] == "supplement"]
            command = early["insertion"]
            old = early["original_commands"][0]["text"]
            revised = command["left"] + command["new"] + command["right"]
            lo, hi = renumbering["scope"]
            actual, indexed = late["original_number"], late["catalogue_number"]
            later, newer = date_key(late["promulgated"]), date_key(renumbering["promulgated"])
            windows = [row["window"] for row in ordinal["commencement"]["second_stage"]]
            certificate(case, "ordinal-amendment-relay", [
                f"(⟨⟨{lean_list(first, numbers)}, []⟩, ⟨{lean_list(supplementary, numbers)}, []⟩⟩ : ActScope).clear (.main, {article}) = true",
                "Edit.execute (Edit.substitute " + " ".join(lean_string(command[key]) for key in ("left", "old", "new", "right")) +
                f") (some {lean_string(old)}) = some (some {lean_string(revised)})",
                f"decide ({day} < {later} ∧ {later} < {newer}) = true",
                f"decide ({lo} ≤ {actual} ∧ {actual} ≤ {hi} ∧ {indexed} + 1 = {actual}) = true",
                *(f"CommencementSchedule.status {day} (some ⟨{date_key(start)}, {date_key(stop)}⟩) = .pending"
                  for start, stop in windows),
            ])
    delegated = report["social_medical_bond"]
    medical, = [case for case in report["cases"] if case["law"] == social_medical_bond.STATUTE]
    amount, limit = delegated["statutory_inclusive_minimum_yen"], delegated["delegated_exclusive_ratio"]
    left, right = (delegated["legacy_displays"][side] for side in ("before", "after"))
    parsed = delegated["comparison"]["unit"]["text"]
    certificate(medical, "delegated-formula-observed-in-three-editions", [
        f"{lean_string(left['units'][0]['text'])} = {lean_string(parsed)}",
        f"{lean_string(right['units'][0]['text'])} = {lean_string(parsed)}",
        f"decide ({date_key(left['day'])} < {day} ∧ {day} ≤ {date_key(right['day'])}) = true",
    ])
    certificate(medical, "delegated-ratio-exact-integer-equivalence", [
        "∀ total least quotient remainder : Nat, total = quotient * least + remainder → "
        f"remainder < least → (quotient < {limit} ↔ total < {limit} * least)"
    ], "fun _ _ _ _ split proper => noRoundingAtIntegerThreshold split proper")

    def world(row):
        *flags, total, least, expected = row
        truth = {True: ".yes", False: ".no", None: ".unknown"}
        option = lambda value: "none" if value is None else f"some {value}"
        return "(" + ", ".join([*(truth[value] for value in flags), option(total), option(least), truth[expected]]) + ")"

    worlds = lean_list(social_medical_bond.worlds(amount, limit), world)
    declarations.append("private def socialWorlds : List (Truth × Truth × Truth × Truth × Option Nat × Option Nat × Truth) := " + worlds)
    certificate(medical, "social-medical-appointment-oracle", [
        "socialWorlds.all (fun (s, i, e, k, t, m, expected) => "
        f"socialMedicalAppointment s i e k {amount} {limit} t m == expected) = true"
    ])
    source = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\nimport JPVerify.SocialMedicalBond\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory BondAdministration BondDelegation SocialMedicalBond\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 12000000\n\n"
              + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n")
    return source.encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "shared-review", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "shared_review", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(raw).hexdigest() for key, raw in inputs.items()}
    report["laws"] = [{key: case[key] for key in ("law", "citation", "status")} for case in report["cases"] if case["status"] == RECOVERED]
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "kernel_inputs": {
                               name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                                   "lean-toolchain", "JPVerify/ArticleTextHistory.lean", "JPVerify/CommencementSchedule.lean",
                                   "JPVerify/BondAdministration.lean", "JPVerify/BondDelegation.lean", "JPVerify/SocialMedicalBond.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("December cohort evidence differs from reproducible source audit")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, timeout=180, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
