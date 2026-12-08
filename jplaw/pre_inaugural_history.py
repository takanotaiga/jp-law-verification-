"""Audit earlier enactments that can overlap the introduction of a cited definition."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_inventory import LEGAL_DATE
from .article_text_history import paragraph
from .dependency_scope import pinned_region, qualified_opening, textual_edits
from .local_government_commencement import checked_window, inventory_calendar, reviewed_opening
from .local_government_definition import (
    AMEND_START, INAUGURAL, LAW, bound_document, introduction, manual_region, project_legacy, reaches,
    source_paragraphs,
)
from .local_government_transition import direct_amendment
from .ndl_history import announcement_date
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.PreInauguralHistoryCertificates"


def general_screen(history, commencement, floor):
    independent_calendar = inventory_calendar(history)
    if commencement["law"] != LAW or independent_calendar != commencement["calendar_inventory"]:
        raise ValueError("The date census does not agree with the pinned amendment inventory")
    result = []
    for row in independent_calendar["records"]:
        if row["promulgated"] >= AMEND_START:
            continue
        window = row["general_window"]
        if window and window["latest"] >= floor:
            priority = "general-window-reaches-introduction"
        elif window:
            priority = "general-window-ends-before-introduction"
        else:
            priority = row["general_source_status"]
        result.append({"id": row["id"], "promulgated": row["promulgated"], "law_number": row["law_number"],
                       "general_window": window, "priority": priority, "separate_application": row["application_tail"]})
    return result


def forward_reference(document, row, spec, first_day):
    published = row["record"]["ndl_event"]["promulgated"]
    source = paragraph(document, spec["citation"])
    exact = ("地方自治法（昭和二十二年法律第六十七号）"
             "第二条第九項第一号に規定する第一号法定受託事務")
    if (not source["text"].startswith("第二十三条　") or source["text"].count(exact) != 1
            or not published < AMEND_START):
        raise ValueError("Cannot bind a forward reference to the introducing enactment")
    entry, general, caveat, exceptions = reviewed_opening(document, spec)
    if caveat != "次の各号に掲げる規定は、当該各号に定める日から施行する。" or set(exceptions) != {1, 2, 3, 4}:
        raise ValueError("The complete commencement schedule must be numbered one through four")
    earlier, later = exceptions[3], exceptions[4]
    match = re.fullmatch(rf"({LEGAL_DATE})又は前号に定める日のいずれか遅い日", later["date_text"])
    if (later["selector_text"] != "第二十三条及び附則第四条の規定" or match is None
            or any("第二十三条" in exceptions[n]["selector_text"] for n in (1, 2, 3))):
        raise ValueError("The later-of rule no longer selects the cited main article and the annex insertion")
    fixed = announcement_date(match[1])
    if fixed is None:
        raise ValueError("The later-of rule has an invalid fixed date")
    variable = checked_window(f"この法律は、{earlier['date_text']}から施行する。", published)
    dates = {key: max(fixed, value) for key, value in variable.items() if key in ("earliest", "latest")}
    if dates["earliest"] < first_day:
        raise ValueError("The cited definition may start after the citing provision")
    spans, = spec["annex_span"]
    projection = direct_amendment(document, [spans], row["record"]["ndl_event"])
    operations = projection["blocks"][0]["operations"]
    if (len(operations) != 1 or operations[0]["kind"] != "annex"
            or operations[0]["text"] != "別表第一に次のように加える。"):
        raise ValueError("The paired supplementary instruction does not solely add an annex row")
    return {"kind": "timed-forward-reference", "publication": row["house"], "published": published,
            "citation": source, "general_clause": entry, "general_window": checked_window(general, published),
            "third": earlier, "fourth": later, "fixed_floor": fixed, "third_window": variable,
            "resolved_bounds": dates, "exact_commencement": "unverified", "annex_amendment": projection,
            "availability_after_introduction": "unverified"}


def annex_leaf(document, spec):
    rows, start, stop = source_paragraphs(document, spec["start"], spec["end"])
    if (sha256(json_bytes(rows)).hexdigest() != spec["sha256"] or len(rows) < 2
            or rows[0]["text"] != spec["opening"] or not rows[1]["text"].startswith("別表第一")
            or any(document.paragraph_cells[index] is None for index in range(start + 2, stop))):
        raise ValueError("The nested amendment changed from a single reviewed Annex I operation")
    scope = project_legacy(rows[1:], isolate_table=True, cells=document.paragraph_cells[start + 1:stop])
    if scope["articles"] or scope["ranges"] or scope["global"]:
        raise ValueError("The nested operation is not confined to the annex")
    return {"clause": spec["clause"], "opening": rows[0], "operation": rows[1],
            "payload": rows[2:], "boundary": paragraph(document, stop), "sha256": spec["sha256"],
            "scope": scope}


def compact_scope(explicit, ranges):
    return {"articles": explicit, "ranges": ranges}


def changed_annex_schedule(document, parent, row, carrier, spec):
    block, boundary = pinned_region(document, spec["carrier"])
    slot = qualified_opening(block[0], row["house"]["page_title"], row["record"]["law_number"])
    if slot != spec["carrier_clause"] or spec["note_excerpt"] not in row["record"]["ndl_event"]["note"]:
        raise ValueError("The later insertion is not linked to the parent by source and catalogue")
    directive, = [line for line in block if line["anchor"] == spec["calendar_edit"]]
    original = paragraph(parent, spec["original_calendar"])
    published = row["record"]["earliest_label"]
    leaves = [annex_leaf(document, recipe) for recipe in spec["leaves"]]
    new_numbers = [leaf["clause"] for leaf in leaves]
    if slot == 240:
        required = "附則第一条中「第十二条まで」を「第十一条まで、第十二条」に改める。"
        pattern = (r"第一条　(.+?。)ただし、第一条の規定は公布の日から、第二条並びに次条から附則第六条まで、"
                   r"第八条から第十二条まで、第十四条及び第十五条の規定は(.+)から施行する。")
        old_scope = compact_scope([[14], [15]], [[[2], [6]], [[8], [12]]])
        new_scope = compact_scope([[12], [14], [15]], [[[2], [6]], [[8], [11]]])
        pair = "第十二条まで", "第十一条まで、第十二条"
        insertion = "附則第十一条の次に次の一条を加える。"
        if new_numbers != [[11, 2]] or len(spec["direct"]) != 1:
            raise ValueError("The Annex I change is not the added supplementary Article 11-2")
    elif slot == 243:
        required = "附則第一条ただし書中「及び附則第四条」を「並びに附則第四条及び第十一条」に改める。"
        pattern = r"第一条　(.+?。)ただし、第二条から第四条までの規定及び附則第四条の規定は、(.+)から施行する。"
        old_scope = compact_scope([[4]], [])
        new_scope = compact_scope([[4], [11]], [])
        pair = "及び附則第四条", "並びに附則第四条及び第十一条"
        insertion = "附則に次の二条を加える。"
        if new_numbers != [[10], [11]] or spec["direct"]:
            raise ValueError("The two reorganization clauses do not match the added annex amendments")
    else:
        raise ValueError("No reviewed commencement selector for this inserted annex scope")
    initial = re.fullmatch(pattern, original["text"])
    matching = [line for line in block if line["text"] == insertion]
    if (directive["text"] != required or initial is None or boundary is None or len(matching) != 1
            or not all(block[0]["paragraph"] < leaf["opening"]["paragraph"] < boundary["paragraph"] for leaf in leaves)):
        raise ValueError("The carrier does not bind each inserted annex and the change to the commencement exception")
    if slot == 243 and any(re.search(r"地方自治法.*の一部を次のように改正する。", text)
                           for _, text in parent.paragraphs):
        raise ValueError("Another parent amendment to the Local Autonomy Act may precede the later insertion")
    after, edits = textual_edits(original["text"], [pair])
    direct = [manual_region(parent, recipe) for recipe in spec["direct"]]
    if any(reaches(projection) or projection["global"] for projection in direct):
        raise ValueError("The parent has another amendment that may reach the definition")
    for leaf in leaves:
        leaf["was_in_exception"] = slot == 240
        leaf["is_in_exception"] = slot == 243 and leaf["clause"] == [11]
    return {"kind": "inserted-annex-schedule", "publication": row["house"], "carrier": carrier["house"],
            "carrier_opening": block[0], "carrier_boundary": boundary, "calendar_directive": directive,
            "source": original, "edits": edits, "output": after, "insertion": matching[0],
            "old_exception_scope": old_scope, "new_exception_scope": new_scope,
            "scheduled_general": checked_window(initial[1].replace("から、施行する。", "から施行する。"), published),
            "scheduled_exception": checked_window(f"この法律は、{initial[2]}から施行する。", published),
            "inserted": leaves, "direct": direct, "operative_application": "unverified"}


def same_day_review(root, document, row, entries, spec, *, first_day, offline):
    main = manual_region(document, spec["direct"])
    lines, following = pinned_region(document, spec["indirect"])
    parent = entries[spec["parent"]]
    if qualified_opening(lines[0], "地方自治法の一部を改正する法律", parent["record"]["law_number"]) != 17:
        raise ValueError("Unexpected amendment to the 1974 parent enactment")
    parent_doc, _ = bound_document(root, parent, offline=offline)
    retired = paragraph(parent_doc, spec["parent_retired"])
    marker = paragraph(document, spec["commencement"])
    match = re.fullmatch(rf"第一条　この法律は、({LEGAL_DATE})から施行する。ただし、(.+)", marker["text"])
    if (len(lines) != 2 or lines[1]["text"] != "附則第二十四条を削る。"
            or not retired["text"].startswith("第二十四条　前条の規定による改正後の廃棄物の処理及び清掃に関する法律")
            or "地方自治法" in retired["text"] or match is None or announcement_date(match[1]) != first_day
            or "地方自治法別表第一から別表第四まで" not in match[2]
            or reaches(main) or main["global"]
            or len(main["exclusions"]) != 2):
        raise ValueError("The same-day amendment is no longer confined to the reviewed articles and waste-law transition")
    return {"kind": "same-date-separate-scope", "publication": row["house"], "direct": main, "indirect": lines,
            "indirect_boundary": following, "parent_publication": parent["house"], "retired": retired,
            "commencement": marker, "general_date": announcement_date(match[1]),
            "same_day_priority": "unverified"}


def evaluate(root, history, commencement, definition, recipe, *, offline):
    entries = {row["ndl_id"]: row for row in history["amendments"]}
    if (definition["law"] != LAW or definition["provision"] != ["2", "9", "1"]
            or "citation-date-text" not in definition["unverified"]):
        raise ValueError("The definition history does not match this pre-introduction screen")
    carrier = entries[INAUGURAL]
    doc, _ = bound_document(root, carrier, offline=offline)
    initial = introduction(root, history, carrier, doc, offline=offline)
    if json_bytes(initial) != json_bytes(definition["introduction"]):
        raise ValueError("Cannot rebind the archived definition and its commencement")
    floor = initial["general_commencement"]
    screened = general_screen(history, commencement, floor)
    priority = {row["id"] for row in screened if row["priority"] == "general-window-reaches-introduction"}
    if priority != set(recipe):
        raise ValueError("The detailed source review does not cover the entire late-window priority set")
    results = {}
    for identifier, spec in recipe.items():
        row = entries[identifier]
        source, _ = bound_document(root, row, offline=offline)
        if spec["kind"] == "timed-forward-reference":
            results[identifier] = forward_reference(source, row, spec, floor)
        elif spec["kind"] == "inserted-annex-schedule":
            results[identifier] = changed_annex_schedule(doc, source, row, carrier, spec)
        elif spec["kind"] == "same-date-separate-scope":
            results[identifier] = same_day_review(root, source, row, entries, spec, first_day=floor, offline=offline)
        else:
            raise ValueError("Unknown pre-introduction review mode")
    return {"law": LAW, "definition": {"publication": carrier["house"], "promulgated": AMEND_START,
                                        "commencement": floor, "source": initial["original"]},
            "screen": screened, "findings": results, "counts": dict(Counter(row["priority"] for row in screened)),
            "unverified": ["all-other-clause-specific-delays", "complete-citation-date-text", "legal-applicability"]}


def generate(report):
    statements, bindings = [], {}

    def add(binding, proposition, proof="rfl"):
        key = sha256(json_bytes(binding)).hexdigest()
        if key in bindings:
            raise ValueError("Duplicate pre-introduction proof binding")
        bindings[key] = binding
        statements.append(f"theorem cert_{key} :\n  {proposition} := {proof}\n#print axioms cert_{key}")

    def ordinal(value):
        return date.fromisoformat(value).toordinal()

    def numbers(values):
        return lean_list(values, str)

    def scope(data):
        spans = lean_list(data["ranges"], lambda span: f"({numbers(span[0])}, {numbers(span[1])})")
        return f"⟨{lean_list(data['articles'], numbers)}, {spans}⟩"

    target = report["definition"]
    floor = ordinal(target["commencement"])
    ready = [(case["id"], ordinal(case["general_window"]["latest"]))
             for case in report["screen"] if case["general_window"]]
    those_due = lean_list(sorted(ready), lambda item: f"({lean_string(item[0])}, {item[1]})")
    selected = lean_list(sorted(report["findings"]), lean_string)
    add({"kind": "all-screened-late-window-candidates-reviewed", "definition": target,
         "screen_sha256": sha256(json_bytes(report["screen"])).hexdigest()},
        f"(({those_due} : List (String × Nat)).filter (fun row => {floor} ≤ row.2)).map Prod.fst = {selected}")
    for identifier, case in sorted(report["findings"].items()):
        source = {"id": identifier, "publication": case["publication"],
                  "case_sha256": sha256(json_bytes(case)).hexdigest()}
        mode = case["kind"]
        if mode == "timed-forward-reference":
            published, created = ordinal(case["published"]), ordinal(target["promulgated"])
            fixed = ordinal(case["fixed_floor"])
            third = case["third_window"]
            start, stop = ordinal(third["earliest"]), ordinal(third["latest"])
            lower, upper = (ordinal(case["resolved_bounds"][field]) for field in ("earliest", "latest"))
            add({**source, "kind": "promulgation-precedes-the-target-enactment"},
                f"({published} : Nat) < {created}", "by decide")
            add({**source, "kind": "citing-clause-cannot-commence-before-the-definition", "target": target,
                 "citing_clause": case["citation"], "fourth_rule": case["fourth"]},
                f"∀ arbitrary : Interval, ({floor} : Nat) ≤ (arbitrary.laterOf {fixed}).first",
                "fun arbitrary => Interval.laterOf_first_at_least _ arbitrary")
            add({**source, "kind": "later-of-window-uses-the-preceding-numbered-rule", "third_rule": case["third"]},
                f"(Interval.laterOf {fixed} ⟨{start}, {stop}⟩).first = {lower} ∧ "
                f"(Interval.laterOf {fixed} ⟨{start}, {stop}⟩).last = {upper}", "⟨rfl, rfl⟩")
        elif mode == "same-date-separate-scope":
            day = ordinal(case["general_date"])
            add({**source, "kind": "same-commencement-day-and-projected-scope-separation", "definition": target},
                f"({day} : Nat) = {floor} ∧ Scope.clear {scope(case['direct'])} [2] = true", "⟨rfl, rfl⟩")
        else:
            change, = case["edits"]
            term = "Edit.substitute " + " ".join(lean_string(change[key]) for key in ("left", "old", "new", "right"))
            add({**source, "kind": "parent-calendar-literal-substitution", "input": case["source"],
                 "direction": case["calendar_directive"]},
                f"({term}).execute (some {lean_string(case['source']['text'])}) = "
                f"some (some {lean_string(case['output'])})")
            former, revised = scope(case["old_exception_scope"]), scope(case["new_exception_scope"])
            for leaf in case["inserted"]:
                clause = numbers(leaf["clause"])
                before, after = (str(not leaf[key]).lower() for key in ("was_in_exception", "is_in_exception"))
                add({**source, "kind": "numbered-exception-membership-before-and-after", "annex": leaf},
                    f"Scope.clear {former} {clause} = {before} ∧ Scope.clear {revised} {clause} = {after} ∧ "
                    f"Scope.clear {scope(leaf['scope'])} [2] = true", "⟨rfl, rfl, rfl⟩")
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\n"
              "open JPVerify.ArticleTextHistory JPVerify.CommencementSchedule\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("historical", "commencement", "definition", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    names = ("historical", "commencement", "definition", "review")
    payloads = {name: getattr(args, name).read_bytes() for name in names}
    report = evaluate(args.data, *(json.loads(payloads[name]) for name in names), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in payloads.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The pre-introduction history evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "PreInauguralHistoryCertificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, value in artifacts:
            write_atomic(path, value)
    print(report["counts"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
