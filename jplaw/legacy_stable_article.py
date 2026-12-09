"""Recover a single-paragraph historical article using a closed, reviewed archive bracket."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .audit import independent
from .cite import NUM
from .early_commencement import LIST_INTRO, NUMBER, day_window
from .legacy_location import display_parts
from .ndl_history import law_number_key
from .prove import check, lean_list, lean_string
from .shared_legacy_commencement import (
    ORDINAL, article_selectors, day_status, event_clauses,
    interval, identity, opened_block, pinned_rows, selector_mask,
)
from .enactments import cohort
from .dated_enactment import xml_record
from .dependency_scope import reaches
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.LegacyStableArticleCertificates"
RECOVERED = "whole-article-stable-under-reviewed-legacy-bracket"


def supplement_exceptions(rows, promulgated):
    general, separator, intro = NUMBER.sub("", rows[0]["text"], count=1).partition("ただし、")
    bounds = interval(day_window(general, promulgated)[0])
    if not bounds or not separator or not LIST_INTRO.fullmatch(intro):
        raise ValueError("Unsupported general commencement rule for a stability bracket")
    selectors = []
    for expected, source in enumerate(rows[1:], 1):
        item = ORDINAL.fullmatch(selector_mask(source["text"]))
        if not item or item[1] not in "一二三四五六七八九" or "一二三四五六七八九".index(item[1]) + 1 != expected:
            raise ValueError("Nonconsecutive commenced exception list")
        selector, term = item[2].rsplit("　", 1)
        if not term or not selector.endswith("の規定"):
            raise ValueError("Unsupported exception list entry")
        selector = selector.removesuffix("の規定")
        relative = selector.startswith("次条並びに")
        selector = selector.removeprefix("次条並びに")
        if not selector.startswith("附則") or "附則" in selector[2:]:
            raise ValueError("Unsupported exception selector scope")
        articles = article_selectors(selector[2:])
        selectors.append({"source": source, "articles": ([(2,)] if relative else []) + articles})
    if not selectors:
        raise ValueError("The commencement rule has no recorded exception selectors")
    return bounds, selectors


def evaluate(root, ndl, legacy, spec, *, offline):
    law, address = spec["law"], spec["address"]
    row, = [r for r in legacy["comparisons"] if r["law"] == law and r["citation"]["address"] == address
            and r["citation"]["asof"] == spec["day"]]
    authority, = [record for target, record, citation in cohort(ndl)
                  if target == law and citation == row["citation"]]
    target, _, _ = address
    if not re.fullmatch(r"[1-9][0-9]*", target) or address[1:] != ["", ""]:
        raise ValueError("A whole main article number is required")
    selected = {r["source"]["timestamp"]: r for r in row["observations"]}
    before, after = (selected[row["selected"][key]] for key in ("before", "after"))
    left, right = before["day_jst"], after["day_jst"]
    uncatalogued = [event for event in authority["events"]
                   if event["promulgated"] is None or left <= event["promulgated"] <= right]
    pending = {spec["amendment"]}
    if (row["status"] != "bracketing-displays-agree" or uncatalogued or
            row["catalogue"]["promulgated_in_bracket_or_undated"] != uncatalogued or
            not left < spec["day"] <= right or
            any({notice["law_number"] for notice in capture["projection"]["printed_uncommenced"]} != pending
                for capture in (before, after))):
        raise ValueError("Incomplete historical stability bracket or unresolved precommencement notice")
    before_text, after_text = [display_parts(capture["projection"]) for capture in (before, after)]
    if len(before_text) != 1 or before_text != after_text:
        raise ValueError("Both captures must exhibit the same complete one-paragraph article")

    document, source, record = identity(root, spec["amendment"], spec["house"], offline)
    event, clauses = event_clauses(authority, {"ndl_id": record["ndl_id"]})
    clause, = clauses
    if clause[0] != "supplement":
        raise ValueError("Only supplementary amending-article selectors are supported here")
    review, _ = opened_block(document, spec["block"], clause, authority["title"],
                             law_number_key(authority["announcement"]), None)
    if not review["scope"] or reaches(review["scope"], "main", (int(target),)):
        raise ValueError("The deferred amendment may reach the selected article")
    schedule, boundary = pinned_rows(document, spec["schedule"])
    window, selectors = supplement_exceptions(schedule, record["promulgated"])
    if any((clause[2],) in entry["articles"] for entry in selectors) or day_status(right, window) != "pending":
        raise ValueError("The amending clause is separately timed or already commenced")

    xml, edition = xml_record(root, spec["comparison"], offline=offline)
    if edition["revision"].split("_")[0] != law:
        raise ValueError("The independent e-Gov comparison names another law")
    _, nodes, sentences = independent(xml)
    article, = [path for path, node in nodes.items() if path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/")
                and node == ("Article", target, 0, 0, 0)]
    parts = [{"path": path, "text": line} for path, line in sentences.items() if path.startswith(article + "/")]
    if len(parts) != 1 or before_text[0][1] != parts[0]["text"]:
        raise ValueError("The independently parsed e-Gov article does not match both captures")
    return {"law": law, "citation": row["citation"], "catalogue": row["catalogue"], "status": RECOVERED,
            "legal_applicability": "unverified", "before": before, "after": after, "amendment": spec["amendment"],
            "publication": source, "review": {**review, "clause": clause, "ndl_event": event},
            "schedule": {"source": schedule, "boundary": boundary, "window": window, "exceptions": selectors},
            "xml_comparison": {"edition": edition, "source_sentences": parts},
            "assumptions": ["both-captures-state-their-visible-provision-completely",
                            "stable-under-ndls-closed-publication-interval-and-printed-deferred-candidates",
                            "matching-captures-may-share-payload-and-are-not-independent-editions",
                            "no-claim-about-unlisted-changes-or-historical-fact-patterns"]}


def generate(report):
    scope, schedule = report["review"]["scope"]["main"], report["schedule"]
    target, = report["citation"]["address"][:1]
    before, after = (report[key] for key in ("before", "after"))
    nats = lambda values: lean_list(values, str)
    articles = lean_list(scope["articles"], nats)
    ranges = lean_list(scope["ranges"], lambda r: f"({nats(r[0])}, {nats(r[1])})")
    exceptions = lean_list([a for selection in schedule["exceptions"] for a in selection["articles"]], nats)
    left, day, right = map(date_key, (before["day_jst"], report["citation"]["asof"], after["day_jst"]))
    lo, hi = map(date_key, schedule["window"])
    prior, later = [lean_string(display_parts(capture["projection"])[0][1]) for capture in (before, after)]
    xml = lean_string(report["xml_comparison"]["source_sentences"][0]["text"])
    binding = report
    name = sha256(json_bytes(binding)).hexdigest()
    source = f"""import JPVerify.ArticleTextHistory
import JPVerify.CommencementSchedule

namespace {NAMESPACE}

theorem cert_{name} :
  decide ({left} < {day} ∧ {day} ≤ {right}) = true ∧
  (List.contains {exceptions} [{report['review']['clause'][2]}]) = false ∧
  CommencementSchedule.status {right} (some ⟨{lo}, {hi}⟩) = .pending ∧
  ArticleTextHistory.Scope.clear ⟨{articles}, {ranges}⟩ [{target}] = true ∧
  {prior} = {later} ∧
  {later} = {xml} :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩

#print axioms cert_{name}

end {NAMESPACE}
"""
    return source.encode(), {name: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = {k: getattr(args, k).read_bytes() for k in ("ndl_report", "captures", "review")}
    report = evaluate(args.data, *(json.loads(s) for s in paths.values()), offline=args.offline)
    report["inputs"] = {k: sha256(s).hexdigest() for k, s in paths.items()}
    raw, (lean, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in
                               ("lean-toolchain", "JPVerify/ArticleTextHistory.lean",
                                "JPVerify/CommencementSchedule.lean")}})
    outputs = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in outputs):
        raise ValueError("Historical stability evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in outputs:
            write_atomic(path, content)
    print(f"{report['law']} Article {report['citation']['address'][0]} at {report['citation']['asof']}: "
          f"{len(bindings)} axiom-free certificate")


if __name__ == "__main__":
    main()
