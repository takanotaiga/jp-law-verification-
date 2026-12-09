"""Verify the whole historical Penal Code Article 2 across editions and amendments."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import xml_supplements
from .article_text_history import ARTICLE, LABEL, address, paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import comparison_articles, xml_record
from .dependency_scope import qualified_opening, text_outside
from .early_commencement import NUMBER, extract_schedule, outer_text
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import address_fields, display_parts, project, statute_path
from .local_government_definition import legal_area, note_clauses
from .ndl_history import law_number_key
from .penal_provision_history import LAW, LAW_NUMBER, TITLE, direct_residue, region
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import day_status, identity, interval, pinned_rows
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.PenalArticleTwoHistoryCertificates"
RECOVERED = "whole-article-stable-under-reviewed-numbered-amendments"
TARGET = (2,)
SOURCES = (["4_2", "", ""], ["2", "", ""])
MOTOR = "平成25年法律第86号"
OLDER_MOTOR = "平成19年法律第54号"
PENDING = "平成25年法律第49号"
UPPER = "平成28年法律第54号"
DIVISION_INSERTION = re.compile(
    rf"^({LABEL}).+、第({NUM})編第({NUM})章中"
    rf"(?:同条を({LABEL})とし、({LABEL})の次に|同条の次に)次の({NUM})条を加える。$"
)
PRINTED_ARTICLE = re.compile(rf"({LABEL})　.+")
PLAIN_ARTICLE = re.compile(rf"第({NUM})条")


def projected_article(raw, authority):
    result = project(raw, authority, list(SOURCES[1]))
    if result["status"] != "observed":
        raise ValueError("The archived display does not identify Penal Code Article 2")
    main, = result["units"]
    parts = display_parts(result)
    if len(parts) != 9 or parts[0][0] != ("item", "第二条") or not parts[0][1]:
        raise ValueError("The bracket must contain the complete one-paragraph, eight-item article")
    units = [{"address": [1, 0], "text": parts[0][1], "anchor": result["article_anchor"]}]
    for i, (child, (path, text)) in enumerate(zip(main["children"], parts[1:], strict=True), 1):
        if (len(path) != 4 or path[:3] != ("item", "第二条", "number")
                or number(path[3]) != str(i) or not text):
            raise ValueError("Archived item labels, numbering or hierarchy differ")
        anchor, = child["anchors"]
        if address_fields(anchor) != ("2", "1", str(i)):
            raise ValueError("Archived item label differs from its authoritative anchor")
        units.append({"address": [1, i], "text": text, "anchor": anchor})
    return {"units": units, "printed_uncommenced": result["printed_uncommenced"],
            "latest_amendment": result["latest_amendment"]}


def archived_displays(root, authority, legacy, *, offline):
    pairs = []
    for address_ in SOURCES:
        row, = [r for r in legacy["comparisons"] if r["law"] == LAW and r["citation"]["address"] == address_]
        if row["status"] != "bracketing-displays-agree":
            raise ValueError("The legacy comparison does not contain a matching bracket")
        selected = {r["source"]["timestamp"]: r for r in row["observations"]
                    if r["source"]["timestamp"] in row["selected"].values()}
        window = {**capture_window(row["citation"]["asof"]), "captures": [
            {"timestamp": stamp, "sha256": obs["source"]["sha256"]} for stamp, obs in selected.items()
        ]}
        if len(selected) != 2:
            raise ValueError("Each historical bracket must contain two selected captures")
        observations = {}
        for raw, source in captures(root, statute_path(LAW), window, offline=offline):
            observed = selected[source["timestamp"]]
            day = capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat()
            if (source != observed["source"] or day != observed["day_jst"] or
                    project(raw, authority, address_) != observed["projection"]):
                raise ValueError("The selected archive capture differs from the pinned comparison")
            observations[source["timestamp"]] = {
                "day": day, "source": source, **projected_article(raw, authority),
            }
        before, after = [observations[row["selected"][key]] for key in ("before", "after")]
        if not before["day"] < row["citation"]["asof"] <= after["day"]:
            raise ValueError("Archive capture dates do not bracket the cited date")
        pairs.append({"citation": row["citation"], "before": before, "after": after, "catalogue": row["catalogue"]})
    return pairs


def numbered_clause(document, spec, *, title=TITLE, legal_number=LAW_NUMBER):
    source, body = region(document, spec)
    opening = source["opening"]
    clause = qualified_opening(opening, title, legal_number)
    area = legal_area(document, opening["paragraph"] - 1)
    return {**source, "coordinate": [area, "条", clause]}, body


def bounded_insertions(document, body, reviewed):
    projected, changes = [], []
    confirmations = {row["start"]: row for row in reviewed}
    for line in body:
        if line["anchor"] not in confirmations:
            projected.append(line)
            continue
        spec = confirmations.pop(line["anchor"])
        match = DIVISION_INSERTION.fullmatch(text_outside(line["text"]))
        if not match:
            raise ValueError("Compound article insertion does not match the supported structure")
        base, part, chapter, renamed_to, explicit_after, count = match.groups()
        if match[0].count("編") != 1 or match[0].count("章") != 1:
            raise ValueError("Multiple division scopes in one combined amendment are unresolved")
        target = address(explicit_after or base)
        start = line["paragraph"]
        stop = document.at(spec["end"])
        if stop <= start or stop > body[-1]["paragraph"]:
            raise ValueError("Inserted provisions do not stay in the reviewed amending clause")
        payload = [paragraph(document, i) for i in range(start, stop)]
        headings = [address(inserted[1]) for row in payload
                    if (inserted := PRINTED_ARTICLE.fullmatch(row["text"]))]
        expected = [(*target[:-1], target[-1] + i) if len(target) > 1 else (*target, i + 1)
                    for i in range(1, int(number(count)) + 1)]
        if headings != expected:
            raise ValueError("Inserted article numbers do not match the compound command")
        normalized = "、".join(m[0] for m in ARTICLE.finditer(match[0]))
        projected.append({**line, "text": normalized})
        changes.append({"command": line, "containing_divisions": [int(number(part)), int(number(chapter))],
                        "predecessor": target, "inserted_articles": headings,
                        "renumbered_to": address(renamed_to) if renamed_to else None,
                        "payload_boundary": paragraph(document, stop)})
    if confirmations:
        raise ValueError("Reviewed compound operation is not in the source region")
    return projected, changes


def older_supplement(document, block, predecessor, spec):
    publication, body = numbered_clause(document, block, title="刑法の一部を改正する法律", legal_number=OLDER_MOTOR)
    directive, = body
    selector = re.match(rf"附則({LABEL})中「", directive["text"])
    lines, stop = pinned_rows(predecessor, spec)
    older, = lines
    old = {"opening": older, "boundary": stop, "sha256": spec["sha256"]}
    expected = address(selector[1]) if selector else None
    prior = re.match(rf"({LABEL})　", old["opening"]["text"])
    if (not selector or not prior or expected != address(prior[1]) or
            legal_area(predecessor, old["opening"]["paragraph"] - 1) != "supplement" or
            "道路交通法" not in old["opening"]["text"]):
        raise ValueError("Cannot bind the indirect amendment to the prior traffic-law transition")
    return {**publication, "directive": directive, "older_supplement": old,
            "retained_publisher_placeholder": "法律第▼▼▼号" in directive["text"],
            "scope": {"main": {"articles": [], "ranges": []},
                      "supplement": {"articles": [expected], "ranges": []}}}


def selector_main_operands(selector):
    # Inside passages quote provisions of another enactment, so preserve the outer
    # area border. Unrecognized relative main-clause selectors are rejected.
    scope = outer_text(selector)
    outer = re.split(r"並びに(?:附則|次条)", scope, maxsplit=1)[0]
    if outer.startswith(("附則", "次条")):
        return []
    if "次条" in outer or "前条" in outer or "各条" in outer or "から第" in outer:
        raise ValueError("An exception main-clause range or relative selector stays unresolved")
    return sorted({int(number(m[1])) for m in PLAIN_ARTICLE.finditer(outer)})


def calendar_for(document, event, amendment):
    schedule = extract_schedule(document, event["promulgated"])
    if schedule.get("reason") or schedule.get("separate_application") or not schedule["general"]:
        raise ValueError("The enacted commencement schedule has an unsupported branch")
    phase = []
    for case in schedule["exceptions"]:
        case["main_operands"] = selector_main_operands(case["selector"])
        if amendment[0] == "main" and amendment[2] in case["main_operands"]:
            main = outer_text(case["selector"]).split("並びに附則", 1)[0]
            label = rf"第({NUM})条(?=、|及び|の規定|$)"
            explicitly_whole = [int(number(m[1])) for m in re.finditer(label, main)]
            if amendment[2] not in explicitly_whole or not case["window"]:
                raise ValueError("The identified main clause uses an unsupported partial or linked exception")
            phase.append(case)
    if len(phase) > 1 or amendment[0] == "supplement" and schedule["exceptions"]:
        raise ValueError("The schedule does not uniquely determine commencement for this clause")
    return {**schedule, "phase": phase[0]["number"] if phase else None,
            "selected_window": interval(phase[0]["window"] if phase else schedule["general"])}


def observed_date(root, number_, spec, consolidated, *, offline):
    if spec["kind"] == "consolidated-amendment":
        if law_number_key(consolidated["amendment"]) != number_:
            raise ValueError("The comparator XML does not identify this amendment")
        return {"edition": consolidated, "date": consolidated["date"], "kind": spec["kind"]}
    raw, source = xml_record(root, spec["xml"], offline=offline)
    if not source["revision"].endswith("_000000000000000"):
        raise ValueError("Commencement corroboration must use an original e-Gov revision")
    _, _, sentences = independent(raw)
    text = sentences[spec["path"]]
    if spec["kind"] == "own-original":
        if law_number_key(source["law_number"]) != number_ or "政令で定める日から施行する。" not in text:
            raise ValueError("Original e-Gov revision is not the designated delegated instrument")
    else:
        link = re.fullmatch(r"この法律は、刑法等の一部を改正する法律（([^（）]+)）の施行の日から施行する。", text)
        if spec["kind"] != "dependent-original" or not link or law_number_key(link[1]) != number_:
            raise ValueError("The e-Gov witness is not tied to the target act's commencement")
    return {"edition": source, "date": source["date"], "path": spec["path"], "kind": spec["kind"], "text": text}


def revisions(root, authority, review, earliest, comparator, supplements, *, offline):
    events = [ev for ev in authority["events"] if ev["promulgated"] is None
              or earliest < ev["promulgated"] <= comparator["date"]]
    recipes = review["amendments"]
    if [ev["related_ndl_id"] for ev in events] != [r["house"]["ndl_id"] for r in recipes]:
        raise ValueError("The review does not cover the complete NDL amendment interval")
    xml_inventory = sorted(n for n, part in supplements.items() if part["dated_label"]
                           and earliest < part["dated_label"] <= comparator["date"])
    if xml_inventory != sorted(r["law_number"] for r in recipes):
        raise ValueError("The comparator supplementary inventory differs from the NDL interval")
    older, older_source, _ = identity(root, OLDER_MOTOR, review["earlier_act"]["house"], offline)
    previous, body = region(older, review["earlier_act"]["main"])
    if previous["opening"]["text"] != "刑法（明治四十年法律第四十五号）の一部を次のように改正する。":
        raise ValueError("The previous incorporated amendment names another statute")
    earlier = {"publication": older_source, "source_block": previous, "scope": direct_residue(body, target=TARGET)}
    output = []
    for event, spec in zip(events, recipes, strict=True):
        name = spec["law_number"]
        document, source, record = identity(root, name, spec["house"], offline)
        if record["promulgated"] != event["promulgated"] or event["relation"] != "改正":
            raise ValueError("The enacted instrument and its indexed legal identity disagree")
        main, body = numbered_clause(document, spec["main"])
        body, insertions = bounded_insertions(document, body, spec.get("compound_insertions", []))
        indirect = older_supplement(document, spec["indirect"], older, review["earlier_act"]["supplement"]) if "indirect" in spec else None
        clauses = [main["coordinate"], *([indirect["coordinate"]] if indirect else [])]
        if clauses != [list(c) for c in note_clauses(event["note"])]:
            raise ValueError("Indexed amendment coordinates and legal source blocks disagree")
        direct = direct_residue(body, target=TARGET)
        calendar = calendar_for(document, event, main["coordinate"])
        window, evidence = calendar["selected_window"], None
        if "date" in spec:
            evidence = observed_date(root, name, spec["date"], comparator, offline=offline)
            if not window or not window[0] <= evidence["date"] <= window[1]:
                raise ValueError("Observed date lies outside the enacted commencement window")
            window = [evidence["date"]] * 2
        if not window or window[0] != window[1]:
            raise ValueError("This audit requires a corroborated fixed date for the operative amendment clause")
        if indirect and calendar_for(document, event, indirect["coordinate"])["selected_window"] != calendar["selected_window"]:
            raise ValueError("The direct and indirect traffic-law provisions have different schedules")
        xml = supplements[name]
        general = NUMBER.sub("", calendar["source"]["text"], count=1).partition("ただし、")[0]
        if (xml["dated_label"] != event["promulgated"] or not xml["opening_sentences"]
                or xml["opening_sentences"][0]["text"] != general):
            raise ValueError("The House schedule and comparator supplementary metadata disagree")
        output.append({"law_number": name, "publication": source, "ndl_event": event,
                       "main": {**main, **direct, "compound_insertions": insertions}, "indirect": indirect,
                       "calendar": {**calendar, "fixed_window": window, "corroboration": evidence},
                       "comparison_supplement": xml})
    return output, xml_inventory, earlier


def units_value(row):
    return [(tuple(p["address"]), p["text"]) for p in row]


def evaluate(root, ndl, legacy, spec, *, offline):
    refs = {tuple(c["address"]): (authority, c) for law, authority, c in cohort(ndl)
            if law == LAW and c["address"] in SOURCES}
    authority, citation = refs[tuple(SOURCES[1])]
    if refs[tuple(SOURCES[0])][0] != authority:
        raise ValueError("The legacy comparisons are associated with different legal identities")
    early, later = archived_displays(root, authority, legacy, offline=offline)
    if early["citation"] != refs[tuple(SOURCES[0])][1] or later["citation"] != citation:
        raise ValueError("Pinned source citations differ from the NDL comparisons")
    _, source = xml_record(root, {"revision": citation["revision"], "sha256": citation["source_sha256"]},
                           offline=offline)
    citation_audit = {"source": source, **verify_source_spans(root, [citation], explicit_addresses=True)}
    if early["catalogue"]["promulgated_in_bracket_or_undated"] or later["catalogue"]["promulgated_in_bracket_or_undated"]:
        raise ValueError("The archive brackets contain unreviewed publications or undated amendments")
    witnesses = [pair[point] for pair in (early, later) for point in ("before", "after")]
    if witnesses[1]["day"] >= witnesses[2]["day"]:
        raise ValueError("Ordered early and late archive brackets are required")
    for pos, witness in enumerate(witnesses):
        pending = {n["law_number"] for n in witness["printed_uncommenced"]}
        if pending != (set() if pos < 2 else {PENDING}):
            raise ValueError("The selected displays carry unmatched deferred amendments")
    raw, era = xml_record(root, spec["comparison"], offline=offline)
    if era["revision"].split("_")[0] != LAW or law_number_key(era["law_number"]) != LAW_NUMBER or era["date"] <= witnesses[-1]["day"]:
        raise ValueError("The comparator XML must be a later independently indexed Penal Code revision")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    encoded = comparison_articles(nodes, sentences, ["2"])["2"]
    if units_value(encoded) != [((1, i), unit["text"]) for i, unit in enumerate(encoded)] or len(encoded) != 9:
        raise ValueError("The comparator numbering no longer identifies all eight items")
    if any(units_value(wit["units"]) != units_value(encoded) for wit in witnesses):
        raise ValueError("An archived provision slice disagrees with the independently parsed XML")
    amendments, xml_list, earlier = revisions(root, authority, spec, witnesses[0]["day"], era,
                                               xml_supplements(raw), offline=offline)
    current = [a for a in amendments if day_status(citation["asof"], a["calendar"]["fixed_window"]) == "commenced"]
    if [a["law_number"] for a in current] != ["平成22年法律第26号", "平成23年法律第74号", MOTOR]:
        raise ValueError("The reconstructed calendar does not match the reviewed enacted chronology")
    for amendment in amendments:
        date_window = amendment["calendar"]["fixed_window"]
        amendment["asof_status"] = day_status(citation["asof"], date_window)
        amendment["archive_statuses"] = [
            {"timestamp": w["source"]["timestamp"], "status": day_status(w["day"], date_window)}
            for w in witnesses
        ]
        if amendment["law_number"] == PENDING and any(a["status"] != "pending"
                                                       for a in amendment["archive_statuses"]):
            raise ValueError("The printed deferred amendment conflicts with a reviewed capture date")
    return {"law": LAW, "citation": citation, "status": RECOVERED, "legal_applicability": "unverified",
            "citation_audit": citation_audit, "early_bracket": early, "citation_bracket": later,
            "comparison": {"edition": era, "units": encoded, "supplementary_amendments": xml_list},
            "amendments": amendments, "earlier_act": earlier,
            "counts": {"captures": len(witnesses), "distinct_payloads": len({w["source"]["sha256"] for w in witnesses}),
                       "units": len(encoded), "amendment_enactments": len(amendments),
                       "direct_clauses": len(amendments),
                       "indirect_clauses": sum(r["indirect"] is not None for r in amendments)},
            "assumptions": ["complete-within-pinned-ndl-and-comparator-supplementary-inventories",
                            "capture-day-is-not-a-statutory-enforcement-day",
                            "printed-placeholder-retained-and-not-classified-as-a-statutory-defect",
                            "article-2-wording-does-not-adjudicate-amendment-of-referenced-offenses",
                            "no-individual-legal-applicability-determination"]}


def generate(report):
    def nums(values):
        return lean_list(values, str)

    def as_scope(scope):
        explicit = lean_list(scope["articles"], nums)
        ranges = lean_list(scope["ranges"], lambda r: f"({nums(r[0])}, {nums(r[1])})")
        return f"⟨{explicit}, {ranges}⟩"

    def as_units(units):
        return lean_list(units, lambda unit: f"({unit['address'][1]}, {lean_string(unit['text'])})")

    def as_interval(window):
        a, b = map(date_key, window)
        return f"(some ⟨{a}, {b}⟩)"

    publications, bindings = [], {}

    def cert(kind, proposition, proof):
        binding = {"kind": kind, "citation": report["citation"], "law": report["law"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        publications.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    cite = date_key(report["citation"]["asof"])
    left, right = (date_key(report["citation_bracket"][side]["day"]) for side in ("before", "after"))
    current = report["amendments"]
    source_numbers = lean_list([r["law_number"] for r in current], lean_string)
    comparison_order = lean_list(report["comparison"]["supplementary_amendments"], lean_string)
    scopes = lean_list([report["earlier_act"]["scope"]["scope"], *(r["main"]["scope"] for r in current)], as_scope)
    groups = [g["path"] for a in current for g in a["main"]["divisions"]]
    groups.extend([[index, component] for index, component in enumerate(command["containing_divisions"])]
                  for row in current for command in row["main"]["compound_insertions"])
    division_paths = lean_list(groups, lambda path: lean_list(path, lambda p: f"({p[0]}, {p[1]})"))
    cert("complete-inventory-and-direct-scopes",
         f"{source_numbers} = {comparison_order} ∧\n  "
         f"List.all {scopes} (fun (s : Scope) => s.clear [2]) = true ∧\n  "
         f"HistoricalStability.divisionsSeparate [[(0, 1), (1, 1)]] {division_paths} = true",
         "⟨rfl, rfl, rfl⟩")
    indirect, = [r["indirect"] for r in current if r["indirect"]]
    main, supplement = (as_scope(indirect["scope"][area]) for area in ("main", "supplement"))
    cert("indirect-amendment-hits-only-supplementary-article",
         f"(ActScope.clear ⟨{main}, {supplement}⟩ (.main, [2]), "
         f"ActScope.clear ⟨{main}, {supplement}⟩ (.supplement, [5])) = (true, false)", "rfl")
    cert("complete-article-numbering-and-edition-agreement",
         " ∧\n  ".join([
             f"decide ({left} < {cite} ∧ {cite} ≤ {right}) = true",
             "xmlUnits.map Prod.fst = [0, 1, 2, 3, 4, 5, 6, 7, 8]",
             *(f"{label} = xmlUnits" for label in ("earlyBefore", "earlyAfter", "citationBefore", "citationAfter")),
         ]), "⟨rfl, rfl, rfl, rfl, rfl, rfl⟩")
    statements = [f"CommencementSchedule.status {cite} {as_interval(a['calendar']['fixed_window'])} = .{a['asof_status']}"
                  for a in current]
    pending, = [r for r in current if r["law_number"] == PENDING]
    statements.extend(f"CommencementSchedule.status {date_key(report['citation_bracket'][side]['day'])} "
                      f"{as_interval(pending['calendar']['fixed_window'])} = .pending" for side in ("before", "after"))
    cert("chronology-and-pending-display", " ∧\n  ".join(statements), "⟨" + ", ".join("rfl" for _ in statements) + "⟩")
    xml_units = as_units(report["comparison"]["units"])
    archived_units = {f"{prefix}{side.title()}": as_units(report[key][side]["units"])
                      for prefix, key in (("early", "early_bracket"), ("citation", "citation_bracket"))
                      for side in ("before", "after")}
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\n"
              "import JPVerify.HistoricalStability\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory\nset_option maxRecDepth 8192\n\n"
              f"private def xmlUnits : List (Nat × String) := {xml_units}\n"
              + "".join(f"private def {label} : List (Nat × String) := {unit}\n"
                        for label, unit in archived_units.items()))
    return (header + "\n" + "\n\n".join(publications) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    sources = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in sources.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in sources.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest()
                               for path in ("lean-toolchain", "JPVerify/ArticleTextHistory.lean",
                                            "JPVerify/CommencementSchedule.lean", "JPVerify/HistoricalStability.lean",
                                            "JPVerify/AmendmentScope.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("Penal Code Article 2 history evidence differs")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "Certificates.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
