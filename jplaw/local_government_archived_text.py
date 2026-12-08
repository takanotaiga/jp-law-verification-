"""Compare archived e-Gov displays to enacted Local Autonomy Act item changes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from .amendment_calendar import date_key
from .cite import NUM, number
from .legacy_egov import LegacyDocument, capture_time, captures
from .local_government_definition import LAW
from .ndl_history import law_number_key
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LocalGovernmentArchivedTextCertificates"
JAPAN = ZoneInfo("Asia/Tokyo")
FIRST_PARAGRAPH = "1000000000000000000000000000000000000000000000025201900000001000000000000000000"
DEFINITION_PARAGRAPH = "1000000000000000000000000000000000000000000000000200000000009000000000000000000"
ORIGINAL_LAW = "（昭和二十二年四月十七日法律第六十七号）"
ITEM_LABEL = re.compile(rf"({NUM})(?:の({NUM}))?")


def body(div):
    return "".join(div["text"]).strip()


def items(document, parent, anchor):
    rows = []
    for div in parent["children"]:
        label = "".join(div["label"]).strip()
        numeral = ITEM_LABEL.fullmatch(label)
        if not numeral or len(div["anchors"]) != 1 or div["children"]:
            raise ValueError(f"Unsupported legacy item shape at {anchor}")
        item_anchor = div["anchors"][0]
        if (not re.fullmatch(r"[0-9]{79}", item_anchor) or item_anchor[:61] != anchor[:61]
                or document.at(item_anchor, kind="number", label=label) is not div or not body(div)):
            raise ValueError(f"Legacy item is not uniquely bound to its parent at {anchor}")
        components = tuple(int(number(part)) for part in numeral.groups() if part)
        if components[0] != int(item_anchor[67:70]) or (components[1:] or (0,)) != (int(item_anchor[70:73]),):
            raise ValueError(f"Printed item number differs from its legacy anchor {item_anchor}")
        rows.append({"item": "_".join(map(str, components)), "text": body(div), "anchor": item_anchor})
    addresses = [tuple(map(int, row["item"].split("_"))) for row in rows]
    if not rows or addresses != sorted(set(addresses)):
        raise ValueError(f"Missing, repeated, or disordered legacy items at {anchor}")
    return rows


def extract(raw, origin):
    document = LegacyDocument(raw)
    if "".join(document.title).strip() != "地方自治法" or ORIGINAL_LAW not in raw.decode("cp932"):
        raise ValueError("The legacy capture is not the Local Autonomy Act")
    authority = document.at(FIRST_PARAGRAPH, kind="item", label="第二百五十二条の十九")
    definition = document.at(DEFINITION_PARAGRAPH, kind="item", label="○９")
    lead = body(definition)
    if lead != "この法律において「法定受託事務」とは、次に掲げる事務をいう。":
        raise ValueError("The definition is detached from Article 2(9)")
    observed_items = items(document, definition, DEFINITION_PARAGRAPH)
    original_items = [row for row in observed_items if row["item"] == "1"]
    if len(original_items) != 1:
        raise ValueError("Missing first item of Article 2(9)")
    amendments = [body(div).removeprefix("最終改正：") for div in document.divs if body(div).startswith("最終改正：")]
    if len(amendments) != 1:
        raise ValueError("The latest-amendment label is absent or duplicated")
    pending = [{"printed": "".join(terms).strip(), "law": law_number_key("".join(terms).strip()), "href": href}
               for href, terms in document.miseko.items()]
    return {"source": origin, "capture_day_jst": capture_time(origin["timestamp"]).astimezone(JAPAN).date().isoformat(),
            "printed_latest_amendment": amendments[0], "printed_uncommenced_amendments": pending,
            "unmatched_div_ends_in_supplements": document.unmatched_div_ends,
            "definition": original_items[0], "authority": {"anchor": FIRST_PARAGRAPH, "text": body(authority),
                                                             "items": items(document, authority, FIRST_PARAGRAPH)}}


def item_pairs(rows):
    return [(row["item"], row["text"]) for row in rows]


def replay(day, baseline, changes):
    rows = list(baseline)
    for change in changes:
        if change["clause_date"] <= day:
            matches = [i for i, row in enumerate(rows) if row[0] == change["predecessor"]]
            if len(matches) != 1 or any(row[0] == change["item"] for row in rows):
                raise ValueError("The item insertion has no unique predecessor or repeats an item")
            rows.insert(matches[0] + 1, (change["item"], change["inserted_text"]))
    return rows


def selection(history, before, complete):
    checks = [row for row in history["dated_item_changes"] if row["item"] in {"8_2", "9_2"}]
    if {row["item"] for row in checks} != {"8_2", "9_2"} or len(checks) != 2:
        raise ValueError("The authoritative item insertions are missing or duplicated")
    changes = [{**row, "predecessor": row["item"].split("_")[0]} for row in checks]
    if not before["capture_day_jst"] < min(c["clause_date"] for c in changes):
        raise ValueError("The selected baseline was captured after the reviewed insertions")
    expected = item_pairs(complete["authority"]["items"])
    projected = replay(complete["capture_day_jst"], item_pairs(before["authority"]["items"]), changes)
    if projected != expected or complete["authority"]["text"] != before["authority"]["text"]:
        raise ValueError("The complete later display differs from the two enacted insertions")
    return changes


def evaluate(root, history, definition, transitions, spec, *, offline):
    if any(report["law"] != LAW for report in (history, definition, transitions)):
        raise ValueError("Mismatched source law in archived text review")
    observed = {}
    for window in spec["windows"]:
        for raw, origin in captures(root, spec["source_path"], window, offline=offline):
            if origin["timestamp"] in observed:
                raise ValueError("Duplicate capture across selected CDX windows")
            observed[origin["timestamp"]] = extract(raw, origin)
    before, restored = (observed[spec[k]] for k in ("before_insertions", "later_display"))
    changes = selection(history, before, restored)
    deferred = transitions["selected_deferred_amendment"]
    complete = item_pairs(restored["authority"]["items"])
    comparators = [{"edition": {k: row["xml"][k] for k in ("revision", "sha256", "date", "url")},
                    "authority": row["authority"], "items": row["functions"]} for row in history["editions"]]
    if any(restored["authority"]["text"] != row["authority"]["text"] or complete != item_pairs(row["items"])
           for row in comparators):
        raise ValueError("The complete later legacy display disagrees with an official XML comparator")
    findings = []
    for row in observed.values():
        for c in changes:
            if row["capture_day_jst"] >= c["clause_date"] and not any(
                    e["item"] == c["item"] for e in row["authority"]["items"]):
                findings.append({"timestamp": row["source"]["timestamp"], "capture_day_jst": row["capture_day_jst"],
                                 "item": c["item"], "enacted_date": c["clause_date"],
                                 "printed_as_uncommenced": c["amendment"] in {
                                     entry["law"] for entry in row["printed_uncommenced_amendments"]
                                 }, "kind": "capture-omits-enacted-insertion"})
    if any(row["definition"]["text"] != definition["introduction"]["text"] for row in observed.values()):
        raise ValueError("An observed definition differs from its enacted wording")
    deferred_date = deferred["commencement"]["specific_date"]
    prior_meanings = {}
    for timestamp, capture in observed.items():
        if capture["capture_day_jst"] >= deferred_date:
            raise ValueError("The deferred insertion comparison must precede commencement")
        matching = [row for row in capture["authority"]["items"] if row["item"] == deferred["item"]]
        if any(row["text"] == deferred["text"] for row in matching):
            raise ValueError("The later deferred wording unexpectedly appears before commencement")
        if matching:
            prior_meanings[timestamp] = matching[0]
    compared = []
    for citation in history["citations"]:
        day = citation["asof"]
        prev, nxt = (
            max((k for k, row in observed.items() if row["capture_day_jst"] < day), default=None),
            min((k for k, row in observed.items() if row["capture_day_jst"] >= day), default=None),
        )
        if prev is None or nxt is None:
            raise ValueError("Missing a bracketing legacy capture for the citation")
        def_target = citation["address"] == ["2", "9", "1"]
        projected = ({"text": definition["introduction"]["text"]} if def_target else
                     {"text": before["authority"]["text"],
                      "items": [{"item": item, "text": text} for item, text in
                                replay(day, item_pairs(before["authority"]["items"]), changes)]})
        compared.append({"citation": citation, "before_capture": prev, "after_capture": nxt, "candidate": projected,
                         "date_text_status": "unverified", "legal_applicability": "unverified"})
    return {"law": LAW, "comparisons": compared, "captures": observed, "omission_observations": findings,
            "reviewed_insertions": changes, "baseline": spec["before_insertions"], "later_display": spec["later_display"],
            "modern_comparators": comparators,
            "deferred_insertion": {"item": deferred["item"], "date": deferred_date, "text": deferred["text"],
                                   "source": deferred["publication"], "directive": deferred["directive"],
                                   "commencement": deferred["commencement"]["specific"],
                                   "earlier_address_uses": prior_meanings},
            "unverified": ["complete-temporal-amendment-coverage", "case-level-applicability",
                           "legacy-source-coverage-for-other-laws", "supplementary-html-text"]}


def generate(report):
    declarations, bindings = [], {}

    def cert(binding, proposition):
        name = sha256(json_bytes(binding)).hexdigest()
        if name in bindings:
            raise ValueError("Duplicate legacy e-Gov certificate")
        bindings[name] = binding
        declarations.append(f"theorem cert_{name} :\n  {proposition} := rfl\n#print axioms cert_{name}")

    def entries(rows):
        return lean_list(rows, lambda pair: f"({lean_string(pair[0])}, {lean_string(pair[1])})")

    def insertion(row):
        fields = ", ".join(lean_string(row[k]) for k in ("predecessor", "item", "inserted_text"))
        return f"⟨{date_key(row['clause_date'])}, {fields}⟩"

    observed = report["captures"]
    changes = report["reviewed_insertions"]
    initial = observed[report["baseline"]]
    baseline = entries(item_pairs(initial["authority"]["items"]))
    operations = lean_list(changes, insertion)
    for finding in report["omission_observations"]:
        capture = observed[finding["timestamp"]]
        item = next(row for row in changes if row["item"] == finding["item"])
        cert({**finding, "capture": capture["source"], "insertion": item},
             f"omitsDueInsertion {date_key(capture['capture_day_jst'])}"
             f" {entries(item_pairs(capture['authority']['items']))} {insertion(item)} = true")
    for timestamp, capture in sorted(observed.items()):
        if timestamp < report["later_display"]:
            continue
        expected = entries(item_pairs(capture["authority"]["items"]))
        cert({"kind": "reviewed-insertions-match-later-display", "source": capture["source"], "baseline": initial["source"],
              "insertions": changes},
             f"replay {date_key(capture['capture_day_jst'])} {baseline} {operations} = some {expected}")
    restored = observed[report["later_display"]]
    for comparator in report["modern_comparators"]:
        actual = restored["authority"]
        cert({"kind": "complete-legacy-paragraph-matches-xml", "source": restored["source"],
              "anchor": actual["anchor"], "edition": comparator["edition"],
              "paths": [comparator["authority"]["path"], *(row["path"] for row in comparator["items"])]},
             f"({lean_string(actual['text'])}, {entries(item_pairs(actual['items']))}) = "
             f"({lean_string(comparator['authority']['text'])}, {entries(item_pairs(comparator['items']))})")
    for row in report["comparisons"]:
        result = row["candidate"]
        if "items" not in result:
            for label in ("before_capture", "after_capture"):
                capture = observed[row[label]]
                cert({"kind": "enacted-definition-matches-display", "citation": row["citation"],
                      "source": capture["source"], "anchor": capture["definition"]["anchor"]},
                     f"{lean_string(capture['definition']['text'])} = {lean_string(result['text'])}")
            continue
        cert({"kind": "conditional-insertion-replay-at-citation-date", "citation": row["citation"],
              "baseline": initial["source"], "insertions": changes},
             f"replay {date_key(row['citation']['asof'])} {baseline} {operations} = some {entries(item_pairs(result['items']))}")
    deferred = report["deferred_insertion"]
    for timestamp, previous in sorted(deferred["earlier_address_uses"].items()):
        capture = observed[timestamp]
        cert({"kind": "same-address-different-wording", "earlier": capture["source"], "item": previous,
              "later_amendment": deferred["source"], "effective_date": deferred["date"]},
             f"({lean_string(previous['text'])} == {lean_string(deferred['text'])}) = false")
    lead = ("import JPVerify.LegacyEgov\nopen JPVerify.LegacyEgov\n"
            f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (lead + "\n" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("history", "definition", "transitions", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    sources = {name: getattr(args, name).read_bytes() for name in ("history", "definition", "transitions", "review")}
    report = evaluate(args.data, *(json.loads(raw) for raw in sources.values()), offline=args.offline)
    report["inputs"] = {name: sha256(raw).hexdigest() for name, raw in sources.items()}
    evidence, (lean, bindings) = json_bytes(report), generate(report)
    kernel = ("lean-toolchain", "JPVerify/LegacyEgov.lean")
    manifest = json_bytes({"report_sha256": sha256(evidence).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {path: sha256(Path(path).read_bytes()).hexdigest() for path in kernel}})
    outputs = [(args.output, evidence), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("Legacy e-Gov evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(f"{len(report['captures'])} captures, {len(report['omission_observations'])} omissions, {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
