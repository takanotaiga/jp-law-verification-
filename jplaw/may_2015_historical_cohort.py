"""Audit the historical citations on the 2015 Companies Act amendment day."""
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
from .dependency_scope import candidate_scope, qualified_opening, reaches, replacement_pairs, textual_edits
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .legacy_citation_comparison import JAPAN, capture_window
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .local_government_definition import note_clauses
from .may_2015_followup import FINANCIAL, NORINCHUKIN, publications as closure_publications, resolve
from .ndl_history import law_number_key, lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import ORDINAL, QUALIFIED, branches, day_status, direct_scope, identity, opened_block, phase_windows, pinned_rows, publication
from .source import json_bytes, write_atomic


DAY = "2015-05-01"
EXPECTED_COHORT = 11
NAMESPACE = "JPVerify.May2015HistoricalCohortCertificates"
RECOVERED = "whole-article-stable-under-reviewed-may-2015-amendments"
COMPANIES = "平成26年法律第91号"
EARLIER_COMPANIES = "平成17年法律第87号"
COMMON = {"平成24年法律第86号", "平成26年法律第44号", COMPANIES}
CATALOGUE_RANGE = re.compile(rf"(附則)?({NUM})[―–－]({NUM})(条|項)による改正$")


def view(root, law, authority, citation, window, selected, *, offline):
    spec = {key: selected[key] for key in ("timestamp", "sha256")}
    raw, source = next(captures(root, statute_path(law), {**window, "captures": [spec]}, offline=offline))
    day = capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat()
    projection = project(raw, authority, citation["address"])
    article, _, _ = citation["address"]
    return {"source": source, "day_jst": day, "projection": projection}, archive_article(projection, article)


def bracket(root, authority, previous, earlier, *, offline):
    law, cite = previous["law"], previous["citation"]
    observations = {row["source"]["timestamp"]: row for row in previous["observations"]}
    result = {}
    for side, stamp in previous["selected"].items():
        if stamp is None:
            if side != "before" or not earlier:
                raise ValueError("No verified left witness for the cohort citation")
            observed, units = view(root, law, authority, cite, {"from": "20120101", "through": "20161231"}, earlier, offline=offline)
        else:
            original = observations[stamp]
            observed, units = view(root, law, authority, cite, capture_window(DAY), original["source"], offline=offline)
            if observed != original:
                raise ValueError("Legacy display regeneration differs from its archival observation")
        result[side] = {"source": observed["source"], "day": observed["day_jst"], "units": units,
                        "notices": observed["projection"]["printed_uncommenced"],
                        "latest_amendment": observed["projection"]["latest_amendment"]}
    if not result["before"]["day"] < DAY <= result["after"]["day"]:
        raise ValueError("The legacy witnesses do not bracket the citation date")
    return result


def compared(before, after):
    left = {tuple(row["address"]): row["text"] for row in before}
    right = {tuple(row["address"]): row["text"] for row in after}
    return [{"address": addr, "left": left.get(addr), "right": right.get(addr)}
            for addr in sorted(left.keys() | right.keys(), key=lambda a: tuple(tuple(map(int, x.split("_"))) for x in a))
            if left.get(addr) != right.get(addr)]


def merged_publications(root, base, extra, *, offline):
    sources = {}
    for law in sorted(set(extra) | COMMON):
        if law in COMMON:
            schedule, doc = publication(root, law, base[law], offline=offline)
            spec = {**base[law], "blocks": {**base[law]["blocks"], **extra.get(law, {}).get("blocks", {})}}
            if law in extra and spec["house"] != extra[law]["house"]:
                raise ValueError("A shared House edition cannot be replaced implicitly")
        else:
            spec = extra[law]
            doc, provenance, index = identity(root, law, spec["house"], offline)
            schedule = {"number": law, "ndl_id": index["ndl_id"], "index": index["sources"], "house": provenance}
        sources[law] = schedule, doc, spec["blocks"]
    return sources


def relevant_events(record, witnesses):
    left, right = (witnesses[key]["day"] for key in ("before", "after"))
    printed = {notice["law_number"] for view in witnesses.values() for notice in view["notices"]}
    selected = [row for row in record["events"] if row["promulgated"] is None or left <= row["promulgated"] <= right or
                (row["announcement"] and law_number_key(row["announcement"]) in printed)]
    keyed = {law_number_key(row["announcement"]): row for row in selected if row["announcement"]}
    if len(keyed) != len(selected) or printed - keyed.keys():
        raise ValueError("Unnumbered catalogue event, duplicated event or unmatched pending notice")
    return keyed


def catalogue_clauses(event):
    note = event["note"].split("・註", 1)[0].removesuffix("〕")
    match = CATALOGUE_RANGE.search(note)
    if match:
        area = "supplement" if match[1] else "main"
        first, last = (int(number(match[i])) for i in (2, 3))
        if not 0 < first <= last < 10000:
            raise ValueError("Invalid catalogue clause range")
        return [(area, match[4], n) for n in range(first, last + 1)]
    return note_clauses(event["note"])


def commercial_relay(root, spec, document, block, *, offline):
    original, provenance, record = identity(root, EARLIER_COMPANIES, spec["house"], offline)
    rows, next_section = pinned_rows(document, block)
    if qualified_opening(rows[0], record["title"], EARLIER_COMPANIES) != 14:
        raise ValueError("Commercial Code relay clause has the wrong predecessor")
    footprint, _ = candidate_scope(rows[1:])
    clauses = [paragraph(original, anchor) for anchor in spec["anchors"]]
    addressed = [int(number(match[1])) for entry in clauses
                 if (match := re.match(rf"第({NUM})条　", entry["text"]))]
    opener, = [entry for i, (anchor, raw) in enumerate(original.paragraphs) if anchor and anchor.startswith("CA")
               and raw.endswith("商法の一部を次のように改正する。") and (entry := paragraph(original, i))["text"] ==
               "第六十四条　商法の一部を次のように改正する。"]
    if ([list(n) for n in footprint["main"]["articles"]] != [[n] for n in addressed] or footprint["main"]["ranges"] or
            reaches(footprint, "main", (64,))):
        raise ValueError("Commercial Code indirect scope is no longer bounded away from its parent amendment")
    return {"source": provenance, "targeted_earlier_articles": clauses, "parent_amendment": opener,
            "parent_footprint": footprint, "text": rows, "boundary": next_section,
            "interpretation": "earlier-transitional-rules-and-company-law-references; no-main-text-rewrite"}


def mixed_list_target(doc, block, coordinate, title, law_number):
    rows, boundary = pinned_rows(doc, block)
    area, _, clause = coordinate
    opener = re.fullmatch(rf"第({NUM})条　次に掲げる法律の規定中.+。", rows[0]["text"])
    if not opener or int(number(opener[1])) != clause or not rows[0]["anchor"].startswith("DA" if area == "supplement" else "CA"):
        raise ValueError("The mixed-scope list does not match the catalogue clause")
    selected = []
    for n, row in enumerate(rows[1:], 1):
        item = ORDINAL.fullmatch(row["text"])
        qual = QUALIFIED.fullmatch(item[2]) if item and int(number(item[1])) == n else None
        if not qual:
            raise ValueError("Unnumbered or unidentified amendment list entry")
        if (qual[1], law_number_key(qual[2])) == (title, law_number):
            selected.append({**row, "text": qual[3]})
    entry, = selected
    scope, operands = candidate_scope([entry])
    if not any(section["articles"] for section in scope.values()):
        raise ValueError("The mixed-scope list lacks a supported article operand")
    return {"scope": scope, "opening": rows[0], "boundary": boundary, "operands": operands, "selected_row": entry}


def explicit_suffix_insertions(doc, block):
    rows, _ = pinned_rows(doc, block)
    reviewed = dict(block.get("reviewed", {}))
    for i, row in enumerate(rows):
        match = re.fullmatch(rf"({ARTICLE.pattern})の次に次の一条を加える。", row["text"])
        if not match or len(base := address(match[1])) < 2 or row["anchor"] in reviewed:
            continue
        definition = next((child for child in rows[i + 1:] if not child["text"].startswith("（")), None)
        label = ARTICLE.match(definition["text"]) if definition else None
        if not label or address(label[0]) not in ((*base, 2), (*base[:-1], base[-1] + 1)) or not definition["text"][label.end():].startswith("　"):
            raise ValueError("A new branch article does not follow the bounded insertion instruction")
        reviewed[row["anchor"]] = {"sha256": sha256(row["text"].encode()).hexdigest(), "main_articles": [base, address(label[0])],
                                   "definition": definition, "reason": "Numbered branch immediately after the insertion directive."}
    return {**block, "reviewed": reviewed}


def insurance_transitional(root, spec, doc, block, coordinate, law_number, *, offline):
    old_act = "平成17年法律第38号"
    earlier = "平成22年法律第51号" if law_number == "平成26年法律第45号" and coordinate[2] == 3 else old_act
    parent, provenance, identity_row = identity(root, earlier, spec[earlier], offline)
    original, _, original_row = identity(root, old_act, spec[old_act], offline)
    rows, boundary = pinned_rows(doc, block)
    if qualified_opening(rows[0], identity_row["title"], earlier) != coordinate[2]:
        raise ValueError("The insurance transitional directive identifies a different parent enactment")
    main = paragraph(original, "CA00003")
    if qualified_opening(main, "保険業法", "平成7年法律第105号") != 1 or (
            earlier != old_act and paragraph(parent, "CA00002")["text"] != f"{original_row['title']}（平成十七年法律第三十八号）の一部を次のように改正する。"):
        raise ValueError("The identified insurance predecessor does not bound its direction to the Insurance Business Act")
    commands = [row for row in rows[1:] if doc.paragraph_cells[row["paragraph"] - 1] is None]
    if not commands or not all(re.match(rf"^附則第{NUM}条", row["text"]) for row in commands):
        raise ValueError("The indirect insurance amendments are not confined to the predecessor's supplementary text")
    scope, operands = candidate_scope(commands, supplement_only=True)
    return {"source": provenance, "text": rows, "boundary": boundary, "main_amendment_in_2005_act": main,
            "supplementary_scope": scope, "operands": operands,
            "interpretation": "changes-to-transitional-text-without-main-text-rewrite"}


def inspect_amendments(root, law, authority, cite, witnesses, sources, spec, *, offline):
    old_events = relevant_events(authority, witnesses)
    refreshed, = lookup(root, law_number_key(authority["announcement"]), offline=offline)["matches"]
    events = relevant_events(refreshed, witnesses)
    if refreshed["ndl_id"] != authority["ndl_id"] or events != old_events:
        raise ValueError("Fresh catalogue extraction disagrees with the pinned publication bracket")
    article = tuple(map(int, cite["address"][0].split("_")))
    checks = []
    exceptions = []
    for number_, event in events.items():
        clauses = catalogue_clauses(event)
        if number_ not in sources or not clauses:
            exceptions.append({"number": number_, "reason": "unbound-catalogue-amendment"})
            continue
        calendar, doc, blocks = sources[number_]
        if event["related_ndl_id"] != calendar["ndl_id"]:
            raise ValueError("The authoritative amendment index identifies a different enactment")
        prior = None
        for coordinate in clauses:
            key = f"{law}/{coordinate[0]}/{coordinate[2]}"
            block = blocks.get(key)
            if block is None:
                exceptions.append({"number": number_, "clause": coordinate, "reason": "unreviewed-original-clause"})
                continue
            title, original_number = authority["title"], law_number_key(authority["announcement"])
            if (number_, key) == (COMPANIES, "407AC0000000105/main/43"):
                block = explicit_suffix_insertions(doc, block)
            if (number_, key) == ("平成26年法律第42号", "132AC0000000048/supplement/5"):
                reviewed, selected = mixed_list_target(doc, block, coordinate, title, original_number), None
            elif block["kind"] == "transitional":
                reviewed, selected = {"scope": None}, None
            else:
                reviewed, selected = opened_block(doc, block, coordinate, title, original_number, prior)
            prior = selected if block["kind"] == "numbered-list" else None
            scope = reviewed["scope"]
            bounds = []
            if number_ in COMMON:
                for window, selected in branches(calendar, coordinate, authority["title"]).items():
                    span = phase_windows(calendar, window)
                    bounds.append({"phase": window, "operands": selected, "window": span,
                                   "at_citation": day_status(DAY, span),
                                   "at_display": {side: day_status(w["day"], span) for side, w in witnesses.items()}})
            result = {"number": number_, "clause": coordinate, "review": reviewed, "date_windows": bounds}
            if scope is None and (number_, key) == (COMPANIES, "132AC0000000048/main/14"):
                result["indirect"] = commercial_relay(root, spec["commercial_intermediary"], doc, block, offline=offline)
            elif scope is None and law == "407AC0000000105" and (block["kind"] == "transitional" or (number_, coordinate[2]) == (COMPANIES, 54)):
                result["indirect"] = insurance_transitional(root, spec["insurance_intermediaries"], doc, block,
                                                             coordinate, number_, offline=offline)
            elif scope is None or reaches(scope, "main", article):
                exceptions.append({"number": number_, "clause": coordinate,
                                   "reason": "possible-target-overlap" if scope is not None else reviewed.get("reason", "unresolved-scope")})
            checks.append(result)
    return {"index": refreshed["sources"], "events": events, "checks": checks, "unresolved": exceptions}


def later_credit_bank(root, authority, spec, after, edition, differences, *, offline):
    law = "平成28年法律第62号"
    doc, publication_data, record = identity(root, law, spec["house"], offline)
    rows, boundary = pinned_rows(doc, spec["region"])
    downstream = [r for r in authority["events"] if r["promulgated"] and after < r["promulgated"] <= edition["date"]]
    event, = downstream
    if (law_number_key(edition["amendment"]) != law or record["promulgated"] != event["promulgated"] or
            event["related_ndl_id"] != record["ndl_id"] or catalogue_clauses(event) != [("main", "条", 6)] or
            qualified_opening(rows[0], authority["title"], law_number_key(authority["announcement"])) != 6):
        raise ValueError("Later Long-Term Credit Bank Act comparison has a different enactment history")
    edit, = differences
    instruction = re.fullmatch(r"第六条第三項第五号の二中(.+)", rows[1]["text"])
    residual = direct_scope(rows[2:], {})
    if (edit["address"] != ("3", "5_2") or not instruction or not residual["scope"] or reaches(residual["scope"], "main", (6,))):
        raise ValueError("Unbounded additional edits to the later Long-Term Credit Bank Act edition")
    substitutions, tail = replacement_pairs(instruction[1])
    replayed, steps = textual_edits(edit["left"], substitutions)
    if replayed != edit["right"] or tail != "改める。":
        raise ValueError("The later amendment does not reproduce the comparator text")
    return {"publication": publication_data, "catalogue": event, "directive": rows[1], "boundary": boundary,
            "residual_scope": residual["scope"], "address": edit["address"], "edits": steps,
            "date": edition["date"], "older_text": edit["left"], "later_text": replayed}


def evaluate(root, ndl, legacy, base, spec, *, offline):
    historical = [record for record in legacy["comparisons"] if record["citation"]["asof"] == DAY]
    cohort_rows = [(law, record, cite) for law, record, cite in cohort(ndl) if cite["asof"] == DAY]
    comparisons = {record["law"]: record for record in historical}
    all_citations = {law: (record, cite) for law, record, cite in cohort_rows}
    chosen = {law: value for law, value in all_citations.items() if law in comparisons}
    if (len(chosen) != EXPECTED_COHORT or len(historical) != len(comparisons) or len(cohort_rows) != len(all_citations) or
            chosen.keys() != comparisons.keys() or chosen.keys() != spec["comparison"].keys()):
        raise ValueError("The cohort recipe must account for every citation on the selected date")
    sources = merged_publications(root, base["amendments"], spec["extra_publications"], offline=offline)
    closure_sources = closure_publications(root, spec["closures"], offline=offline)
    _, citation_xml = xml_record(root, spec["source"], offline=offline)
    citations = [cite for _, cite in chosen.values()]
    if any((c["revision"], c["source_sha256"]) != (citation_xml["revision"], citation_xml["sha256"]) for c in citations):
        raise ValueError("Cohort citation source is not the pinned revision and content")
    citation_audit = verify_source_spans(root, citations, explicit_addresses=True)
    results = []
    for law, (authority, cite) in sorted(chosen.items()):
        previous = comparisons[law]
        if previous["citation"] != cite or cite["address"][1:] != ["", ""]:
            raise ValueError("The batch is a cohort of whole articles with verified source coordinates")
        captured = bracket(root, authority, previous, spec["extended_brackets"].get(law), offline=offline)
        raw, edition = xml_record(root, spec["comparison"][law], offline=offline)
        if edition["revision"].split("_")[0] != law or edition["date"] < DAY:
            raise ValueError("The independent comparator identifies a different law or is too early")
        compared_article = xml_article(raw, cite["address"][0])
        left, right = (captured[k]["units"] for k in ("before", "after"))
        differences = {"archival": compared(left, right), "later_xml": compared(right, compared_article)}
        amendments = inspect_amendments(root, law, authority, cite, captured, sources, spec, offline=offline)
        closure = resolve(root, law, authority, spec["closures"], closure_sources, captured, compared_article, raw,
                          edition, differences, DAY, offline=offline)
        unresolved = [key for key, values in differences.items() if values]
        later_replay = None
        if law == "327AC0000000187" and differences["later_xml"]:
            later_replay = later_credit_bank(root, authority, spec["later_long_term_credit_bank"], captured["after"]["day"],
                                             edition, differences["later_xml"], offline=offline)
            unresolved.remove("later_xml")
        if "late" in closure or "width" in closure:
            unresolved.remove("later_xml")
        if "early" in closure:
            if law != NORINCHUKIN or amendments["unresolved"] != [{"number": FINANCIAL, "clause": ("main", "条", 19),
                                                                   "reason": "possible-target-overlap"}]:
                raise ValueError("The early amendment replay can only resolve its verified catalogue clause")
            amendments["resolved_by_explicit_replay"] = amendments["unresolved"]
            amendments["unresolved"] = []
            unresolved.remove("archival")
        if amendments["unresolved"]:
            unresolved.append("amendment-scope")
        if edition["date"] < captured["after"]["day"]:
            # The independent edition may fall inside the bracket after citation day.
            comparison_relation = "within-display-bracket"
        else:
            comparison_relation = "at-or-after-later-display"
        results.append({"law": law, "title": authority["title"], "citation": cite, "displays": captured,
                        "comparison": {"edition": edition, "article": compared_article, "relationship": comparison_relation},
                        "differences": differences, "later_replay": later_replay, "reconciliation": closure,
                        "scope": amendments, "unresolved": unresolved,
                        "status": RECOVERED if not unresolved else "unverified", "legal_applicability": "unverified"})
    metrics = {"citations": len(results), "reconstructed": sum(c["status"] == RECOVERED for c in results),
               "numbered_units": sum(len(c["comparison"]["article"]) for c in results),
               "catalogue_events": sum(len(c["scope"]["events"]) for c in results),
               "clause_reviews": sum(len(c["scope"]["checks"]) for c in results),
               "unresolved_causes": dict(Counter(cause for row in results for cause in row["unresolved"]))}
    return {"day": DAY, "cases": results, "counts": metrics, "source_revision": citation_xml, "citation_audit": citation_audit,
            "previous_recoveries": sorted(all_citations.keys() - chosen.keys()),
            "publications": {k: v[0] for k, v in sources.items()}, "legal_applicability": "unverified",
            "assumptions": ["legacy first display includes previously operative texts except for discrepancies under review",
                            "amendment candidates are the union of NDL bracket publications and printed pending notices",
                            "strict comparisons remove archive CR and LF only; a decimal width variant requires a separate verified reference",
                            "the independent XML is an additional text witness, and does not determine individual legal applicability"]}


def generate(report):
    declarations, bindings = [], {}
    day = date_key(report["day"])

    def certificate(case, kind, terms):
        binding = {"kind": kind, "law": case["law"], "citation": case["citation"],
                   "report_sha256": sha256(json_bytes(report)).hexdigest()}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        proof = "⟨" + ", ".join("rfl" for _ in terms) + "⟩" if len(terms) > 1 else "rfl"
        declarations.append(f"theorem cert_{identifier} :\n  " + " ∧\n  ".join(terms) + f" := {proof}\n#print axioms cert_{identifier}")

    def nums(values):
        return lean_list(values, str)

    def scope(value):
        articles = lean_list(value["articles"], nums)
        ranges = lean_list(value["ranges"], lambda span: f"({nums(span[0])}, {nums(span[1])})")
        return f"⟨{articles}, {ranges}⟩"

    def addr(values):
        return lean_list(values, lean_string)

    def rows(units):
        return lean_list(units, lambda u: f"({addr(u['address'])}, {lean_string(u['text'])})")

    def edits(steps):
        return lean_list(steps, lambda edit: "Edit.substitute " + " ".join(
            lean_string(edit[key]) for key in ("left", "old", "new", "right")))

    def rewrite(phase, first, last):
        changes = phase["changes"]
        terms = [f"changed {first} {last} = {lean_list([entry['address'] for entry in changes], addr)}"]
        for entry in changes:
            key = addr(entry["address"])
            before, after = (lean_string(entry[name]) for name in ("before", "after"))
            terms.extend([f"transcribed {first} {key} = some {before}", f"transcribed {last} {key} = some {after}",
                          f"List.foldlM (fun t e => Edit.execute e t) (some {before}) {edits(entry['edits'])} = some (some {after})"])
        return terms

    for index, case in enumerate(report["cases"]):
        a, b = (case["displays"][side] for side in ("before", "after"))
        read_names = [f"article_{index}_{name}" for name in ("before", "after", "xml")]
        for name, units in zip(read_names, (a["units"], b["units"], case["comparison"]["article"]), strict=True):
            declarations.append(f"private def {name} : List UnitText := {rows(units)}")
        left, right, xml = read_names
        d = case["differences"]
        x, y = date_key(a["day"]), date_key(b["day"])
        terms = [f"decide ({x} < {day} ∧ {day} ≤ {y}) = true",
                 f"({left}.map Prod.fst) = ({right}.map Prod.fst)",
                 f"({right}.map Prod.fst) = ({xml}.map Prod.fst)",
                 f"changed {left} {right} = {lean_list([op['address'] for op in d['archival']], addr)}",
                 f"changed {right} {xml} = {lean_list([op['address'] for op in d['later_xml']], addr)}"]
        if case["status"] == RECOVERED:
            reconciled = case["reconciliation"]
            early = reconciled.get("early")
            direct = []
            for checked in case["scope"]["checks"]:
                value = checked["review"]["scope"]
                if early and checked["number"] == FINANCIAL and list(checked["clause"]) == ["main", "条", 19]:
                    value = early["residual_scope"]
                if value is not None:
                    direct.append(value["main"])
            target = nums(case["citation"]["address"][0].split("_"))
            terms.append(f"List.all {lean_list(direct, scope)} (fun (s : Scope) => s.clear {target}) = true")
            if early:
                lo, hi = map(date_key, early["window"])
                terms.extend([f"decide ({x} < {lo} ∧ {lo} ≤ {hi} ∧ {hi} ≤ {day}) = true", *rewrite(early, left, right)])
            else:
                terms.append(f"{left} = {right}")
            later = case["later_replay"]
            closure = reconciled.get("late")
            width = reconciled.get("width")
            if later:
                address = addr(later["address"])
                terms.extend([f"decide ({y} ≤ {date_key(later['date'])} ∧ {day} < {date_key(later['date'])}) = true",
                              f"transcribed {right} {address} = some {lean_string(later['older_text'])}",
                              f"transcribed {xml} {address} = some {lean_string(later['later_text'])}",
                              f"List.foldlM (fun t e => Edit.execute e t) (transcribed {right} {address}) {edits(later['edits'])} = some (transcribed {xml} {address})"])
            elif closure:
                lo, hi = map(date_key, closure["window"])
                terms.extend([f"decide ({y} < {lo} ∧ {lo} ≤ {hi} ∧ {hi} ≤ {date_key(case['comparison']['edition']['date'])}) = true",
                              *rewrite(closure, right, xml)])
                if post := closure.get("post_effective_display"):
                    postname = f"article_{index}_post_effective"
                    declarations.append(f"private def {postname} : List UnitText := {rows(post['units'])}")
                    terms.extend([f"decide ({hi} ≤ {date_key(post['day'])}) = true", f"{postname} = {xml}"])
            elif width:
                related = addr(width["referred_address"])
                sibling = addr(width["changes"][0]["address"])
                latin = width["reference_num"]
                change, = width["changes"][0]["edits"]
                references = (width["legacy_label"], width["xml_label"], change["old"], change["new"])
                terms.extend([*rewrite(width, right, xml),
                              f"({related} : List String).dropLast = ({sibling} : List String).dropLast",
                              f"({related} : List String).getLast? = some {lean_string(str(latin))}",
                              f"transcribed {right} {related} = some {lean_string(width['legacy_ref_text'])}",
                              f"transcribed {xml} {related} = some {lean_string(width['legacy_ref_text'])}",
                              *(f"JPVerify.NumberedReference.parenthesizedDecimal {lean_string(text)} = some {latin}" for text in references)])
            else:
                terms.append(f"{right} = {xml}")
        certificate(case, "whole-article-provenance-and-scope" if case["status"] == RECOVERED else "observed-numbered-text-differences", terms)
        phases = sorted({(tuple(row["window"]), row["at_citation"]) for check in case["scope"]["checks"]
                         for row in check["date_windows"] if row["window"]})
        if phases:
            certificate(case, "enacted-commencement-window-at-citation", [
                f"CommencementSchedule.status {day} (some ⟨{date_key(lo)}, {date_key(hi)}⟩) = .{status}"
                for (lo, hi), status in phases])
        for reviewed in case["scope"]["checks"]:
            indirect = reviewed.get("indirect")
            if not indirect:
                continue
            if "parent_footprint" in indirect:
                parent = scope(indirect["parent_footprint"]["main"])
                certificate(case, "commercial-intermediary-scope", [f"({parent} : Scope).clear [64] = true"])
            else:
                certificate(case, f"insurance-intermediary-{reviewed['number']}-{reviewed['clause'][2]}", [
                    f"{nums(indirect['supplementary_scope']['main']['articles'])} = ([] : List (List Nat))"])
    header = ("import JPVerify.ArticleTextHistory\nimport JPVerify.CommencementSchedule\nimport JPVerify.NumberedReference\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory\n"
              "set_option maxRecDepth 8192\nset_option maxHeartbeats 12000000\n\n"
              "private abbrev UnitText := List String × String\n"
              "private def changed (left right : List UnitText) : List (List String) :=\n"
              "  (left.zip right).filterMap fun (a, b) => if a.2 == b.2 then none else some a.1\n"
              "private def transcribed (units : List UnitText) (address : List String) : Option String :=\n"
              "  (units.find? fun row => row.1 == address).map Prod.snd\n\n")
    return (header + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "shared-review", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {name: getattr(args, name).read_bytes() for name in ("ndl_report", "captures", "shared_review", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in inputs.values()), offline=args.offline)
    report["inputs"] = {name: sha256(content).hexdigest() for name, content in inputs.items()}
    report["laws"] = [{"law": case["law"], "citation": case["citation"], "status": RECOVERED} for case in report["cases"]
                      if case["status"] == RECOVERED]
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "kernel_inputs": {
                               name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                                   "lean-toolchain", "JPVerify/ArticleTextHistory.lean", "JPVerify/CommencementSchedule.lean",
                                   "JPVerify/NumberedReference.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != data for path, data in artifacts):
        raise ValueError("The cohort source recomputation differs from its proof bundle")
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
