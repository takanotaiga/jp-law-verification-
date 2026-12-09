"""Reconstruct the import declaration cited by the former tax investigation ordinance."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .appendix_scope import without_quotes
from .article_text_history import ARTICLE
from .cite import NUM, number
from .dated_enactment import xml_record
from .december_2014_historical_cohort import capture_pair, select_units
from .dependency_scope import candidate_scope, qualified_opening, reaches
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .may_2015_historical_cohort import catalogue_clauses, compared, relevant_events
from .ndl_history import lookup
from .numbered_article import xml_article
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import DIRECT, identity, opened_block, pinned_rows
from .source import json_bytes, write_atomic


DAY = "2009-04-01"
LAW = "363AC0000000108"
LAW_NUMBER = "昭和63年法律第108号"
TITLE = "消費税法"
RECOVERED = "numbered-import-declaration-stable-under-reviewed-2009-amendments"
NAMESPACE = "JPVerify.ConsumptionCustomsHistoryCertificates"
DISABILITY = "平成17年法律第123号"
EARLIER = "平成20年法律第23号"
RELAY = "平成21年法律第13号"
TABLE_ADDRESS = rf"(?:別表第{NUM}|同表)第{NUM}号(?:[イロハニホヘトチリヌルヲワカヨタレソツネナラム])?"
TABLE_ROW = rf"別表第{NUM}第{NUM}号の表[^。□、]+?の項"
INLINE = r"(?:□を□に改め|□を削り|□の下に□を加え)"
FINAL = r"(?:□を□に改める|□を削る|□の下に□を加える)"
INLINE_COMMAND = re.compile(rf"(?:{TABLE_ADDRESS}|{TABLE_ROW})中(?:{INLINE}、)*{FINAL}。")
REPLACE_SUBITEM = re.compile(rf"{TABLE_ADDRESS}中(?:{INLINE}、)+(同表第{NUM}号)([イロハニホヘト])を次のように改める。")
PHYSICAL_TABLE = re.compile(rf"{TABLE_ROW}(?:を次のように改める|の前に次のように加える)。")
TABLE_NUMBER = re.compile(rf"別表第({NUM})")
BODY_PAYLOAD = re.compile(rf"^[0-9０-９]+　")


def annex_scope(doc, rows):
    result = []
    i = 0
    while i < len(rows):
        row = rows[i]
        masked = without_quotes(row["text"])
        target = TABLE_NUMBER.match(masked)
        if not target or doc.paragraph_cells[row["paragraph"] - 1] is not None:
            raise ValueError("The annex region has an unclassified leading selector")
        cells = []
        captured = None
        i += 1
        if INLINE_COMMAND.fullmatch(masked):
            pass
        elif replacement := REPLACE_SUBITEM.fullmatch(masked):
            if i == len(rows):
                raise ValueError("The annex subitem replacement payload is missing")
            captured = rows[i]
            if not captured["text"].startswith(replacement[2] + "　") or doc.paragraph_cells[captured["paragraph"] - 1] is not None:
                raise ValueError("The replacement text does not have the expected annex subitem label")
            i += 1
        elif PHYSICAL_TABLE.fullmatch(masked):
            while i < len(rows) and (cell := doc.paragraph_cells[rows[i]["paragraph"] - 1]) is not None:
                cells.append({**rows[i], "physical_cell": cell})
                i += 1
            if (len(cells) != 2 or len({tuple(x["physical_cell"][:2]) for x in cells}) != 1 or
                    [x["physical_cell"][2] for x in cells] != [1, 2]):
                raise ValueError("The annex replacement does not delimit one two-column row")
        else:
            raise ValueError("The annex performs an unsupported operation")
        result.append({"annex": int(number(target[1])), "directive": row, "row": cells, "subitem": captured})
    if not result:
        raise ValueError("An annex amendment may not be empty")
    return result


def supplementary_relay(doc, block, parent, parent_id):
    rows, boundary = pinned_rows(doc, block)
    if qualified_opening(rows[0], parent_id["title"], EARLIER) != 7:
        raise ValueError("The 2009 tax relay targets a different amendment")
    commands, extra = [], []
    for row in rows[1:]:
        text = row["text"]
        if re.match(rf"附則{ARTICLE.pattern}", text):
            commands.append(row)
        elif (not commands or row["paragraph"] != commands[-1]["paragraph"] + 1 or
              not commands[-1]["text"].endswith(("を次のように改める。", "の次に次の一項を加える。", "の次に次の一号を加える。")) or
              not (BODY_PAYLOAD.match(text) or text.startswith("三の二　附則第三十三条"))):
            raise ValueError("At least one indirect directive may reach an original main provision")
        else:
            extra.append(row)
    scope, operands = candidate_scope(commands, supplement_only=True)
    original = parent["review"]["opening"]
    if (qualified_opening(original, TITLE, LAW_NUMBER) != 6 or not scope["supplement"]["articles"] or
            scope["main"]["articles"] or scope["main"]["ranges"]):
        raise ValueError("The tax relay is not confined to the original amending statute's supplement")
    return {"original_consumption_clause": original, "relay": rows, "boundary": boundary,
            "supplement_only": scope, "operands": operands, "payloads": extra}


def evaluate(root, ndl, legacy, recipe, *, offline):
    citations = [(law, a, c) for law, a, c in cohort(ndl) if c["asof"] == DAY]
    _, authority, cite = next(x for x in citations if x[0] == LAW)
    prior, = [c for law, _, c in citations if law != LAW]
    if cite["address"] != ["47", "2", ""]:
        raise ValueError("Expected the consumption-tax import declaration citation")
    source_raw, source = xml_record(root, recipe["source"], offline=offline)
    if any((c["revision"], c["source_sha256"]) != (source["revision"], source["sha256"]) for _, _, c in citations):
        raise ValueError("Unexpected citation-source edition in the 2009 case")
    audit = verify_source_spans(root, [c for _, _, c in citations], explicit_addresses=True)
    source_item = select_units(xml_article(source_raw, "1"), {"address": ["1", "1", "1"]})[0]
    if (source_item["sentences"] != [cite["path"]] or
            source_item["text"] != "消費税法（昭和六十三年法律第百八号）第四十七条第二項ニ規定スル課税貨物ニ課サルル消費税"):
        raise ValueError("The numbered tax-investigation scope differs")
    existing, = [row for row in legacy["comparisons"] if row["law"] == LAW and row["citation"] == cite]
    displays = capture_pair(root, authority, existing, None, offline=offline)
    before, after = (displays[side]["units"] for side in ("before", "after"))
    raw, edition = xml_record(root, recipe["comparison"], offline=offline)
    if edition["revision"].split("_")[0] != LAW or edition["date"] < displays["after"]["day"]:
        raise ValueError("Incorrect independent consumption-tax edition")
    units = select_units(xml_article(raw, "47"), cite)
    differences = {"archives": compared(before, after), "xml": compared(after, units)}
    refreshed, = lookup(root, LAW_NUMBER, offline=offline)["matches"]
    events = relevant_events(refreshed, displays)
    if refreshed["ndl_id"] != authority["ndl_id"] or events != relevant_events(authority, displays) or events.keys() != recipe["amendments"].keys():
        raise ValueError("The renewed NDL catalogue and the bracketed amendment inventory disagree")
    originals = {}
    for name, spec in recipe["amendments"].items():
        doc, provenance, item = identity(root, name, spec["house"], offline,
                                         publication_title=spec.get("publication_title"))
        if item["ndl_id"] != events[name]["related_ndl_id"]:
            raise ValueError("The reviewed publication identifies another enactment")
        originals[name] = doc, provenance
    reviews = []
    unresolved = [k for k, rows in differences.items() if rows]
    for name, event in events.items():
        doc, provenance = originals[name]
        prior_ordinal = None
        for coordinate in catalogue_clauses(event):
            area, _, ordinal = coordinate
            block = recipe["amendments"][name]["blocks"][str(ordinal)]
            if name == RELAY:
                parent, = [row for row in reviews if row["amendment"] == EARLIER]
                identity_row, = lookup(root, EARLIER, offline=offline)["matches"]
                reviewed = supplementary_relay(doc, block, parent, identity_row)
                scope = {"main": {"articles": [], "ranges": []}, "supplement": {"articles": [], "ranges": []}}
                kind = "predecessor-supplement-only"
            elif block["kind"] == "annex":
                rows, boundary = pinned_rows(doc, block)
                label = rows[0]
                if not label["anchor"].startswith("DA" if area == "supplement" else "CA"):
                    raise ValueError("The annex clause is in a different legal area")
                lead = DIRECT.fullmatch(label["text"])
                if name == DISABILITY and ordinal != 109:
                    if (not lead or int(number(lead[1])) != ordinal or lead[2] != TITLE or prior_ordinal != ordinal - 1 or
                            reviews[-1]["review"]["boundary"] != label):
                        raise ValueError("The annex-only phase is not a contiguous continuation of the qualified phase")
                elif qualified_opening(label, TITLE, LAW_NUMBER) != ordinal:
                    raise ValueError("The annex clause address does not match the amendment inventory")
                reviewed = {"opening": label, "boundary": boundary, "annexes": annex_scope(doc, rows[1:])}
                scope = {"main": {"articles": [], "ranges": []}, "supplement": {"articles": [], "ranges": []}}
                prior_ordinal = ordinal
                kind = "annex-only"
            else:
                reviewed, _ = opened_block(doc, block, coordinate, TITLE, LAW_NUMBER, None)
                scope = reviewed["scope"]
                kind = "numbered-direct"
            if not scope or (kind == "numbered-direct" and not any(part["articles"] or part["ranges"] for part in scope.values())) or reaches(scope, "main", (47,)):
                unresolved.append({"amendment": name, "clause": coordinate, "reason": "unbound-or-overlapping-scope"})
            reviews.append({"amendment": name, "coordinate": coordinate, "source": provenance, "promulgated": event["promulgated"],
                            "kind": kind, "scope": scope, "review": reviewed})
    if set(events) != {r["amendment"] for r in reviews}:
        raise ValueError("At least one candidate is missing a reviewed clause")
    return {"law": LAW, "citation": cite, "previous_citation": prior, "source_revision": source, "source_spans": audit,
            "source_item": source_item, "displays": displays, "comparison": {"edition": edition, "units": units},
            "amendments": events, "catalogue_source": refreshed["sources"], "reviews": reviews,
            "differences": differences, "unresolved": unresolved, "status": RECOVERED if not unresolved else "unverified",
            "legal_applicability": "unverified",
            "assumptions": ["catalogue entries and printed notices bound the archive interval",
                            "annex edits and an earlier instrument's supplementary rules are separate address areas",
                            "the independent XML corroborates the Japanese wording"]}


def generate(report):
    statements, bindings = [], {}
    digest = sha256(json_bytes(report)).hexdigest()

    def certificate(kind, clauses):
        binding = {"kind": kind, "law": LAW, "citation": report["citation"], "report_sha256": digest}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        proof = "rfl" if len(clauses) == 1 else "⟨" + ", ".join("rfl" for _ in clauses) + "⟩"
        statements.append(f"theorem cert_{key} :\n  " + " ∧\n  ".join(clauses) + f" := {proof}\n#print axioms cert_{key}")

    def nums(items):
        return lean_list(items, str)

    def scope(section):
        return f"⟨{lean_list(section['articles'], nums)}, " + lean_list(
            section["ranges"], lambda interval: f"({nums(interval[0])}, {nums(interval[1])})") + "⟩"

    if report["status"] == RECOVERED:
        first, last = (report["displays"][side] for side in ("before", "after"))
        a, b, edition = [u[0]["text"] for u in (first["units"], last["units"], report["comparison"]["units"])]
        asof = date_key(report["citation"]["asof"])
        direct = [r["scope"]["main"] for r in report["reviews"] if r["kind"] == "numbered-direct"]
        certificate("import-declaration-numbered-provenance", [
            f"decide ({date_key(first['day'])} < {asof} ∧ {asof} ≤ {date_key(last['day'])}) = true",
            f"{lean_string(a)} = {lean_string(b)}", f"{lean_string(b)} = {lean_string(edition)}",
            f"List.all {lean_list(direct, scope)} (fun (s : Scope) => s.clear [47]) = true",
            f"{nums(report['comparison']['units'][0]['address'])} = [2]"
        ])
        confined = [(kind, n) for r in report["reviews"] if r["kind"] != "numbered-direct" for kind, n in (
            [("annex", v["annex"]) for v in r["review"]["annexes"]] if r["kind"] == "annex-only" else
            [("earlierSupplement", value[0]) for value in r["review"]["supplement_only"]["supplement"]["articles"]])]
        quantified = lean_list(confined, lambda entry: f"(.{entry[0]}, {entry[1]})")
        certificate("separate-annex-and-predecessor-supplement-addresses", [
            f"List.all {quantified} (fun (target : AddressArea × Nat) => target.1 != .main) = true",
            f"decide ({asof} < {date_key(report['amendments']['平成21年法律第74号']['promulgated'])}) = true"
        ])
    header = ("import JPVerify.ArticleTextHistory\n\n"
              f"namespace {NAMESPACE}\nopen ArticleTextHistory\n"
              "private inductive AddressArea where\n  | main\n  | annex\n  | earlierSupplement\n  deriving DecidableEq\n\n")
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=Path("data"), type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    for option in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    args = parser.parse_args()
    inputs = {key: getattr(args, key).read_bytes() for key in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(value) for value in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(value).hexdigest() for key, value in inputs.items()}
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest()
                                                                                  for name in ("lean-toolchain", "JPVerify/ArticleTextHistory.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != data for path, data in artifacts):
        raise ValueError("Consumption-tax history artifacts differ from the source replay")
    if bindings:
        with TemporaryDirectory() as tmp:
            proof = Path(tmp) / "Certificates.lean"
            proof.write_bytes(lean)
            valid, diagnostic = check(proof, bindings, timeout=120, axiom_free=True, namespace=NAMESPACE)
            if not valid:
                raise SystemExit(diagnostic)
    if not args.verify:
        for path, data in artifacts:
            write_atomic(path, data)
    print(report["status"], f"{len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
