"""Screen explicit printed title/number pairs against archived e-Gov identity metadata."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import re
import sqlite3

from .audit import independent
from .cite import LAWNUM, Titles, normalized_law_number
from .history_text import manifest_checksums, read_history_body
from .source import API, REVISION, json_bytes, write_atomic


MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
EXPLICIT = re.compile(rf"(?P<open>[（(])(?P<number>{LAWNUM})(?P<close>[）)])")
BRACKETS = {"（": "）", "(": ")"}
TITLE_BOUNDARIES = "、，,。．；;：:（(）)「」『』【】［］[]・"
TITLE_CONNECTORS = ("及び", "並びに", "又は", "若しくは", "に規定する", "に基づく", "に基づき", "に定める")
HISTORICAL_PREFIXES = ("旧", "廃止前の", "失効前の", "改正前の")
JOINT_ORDER_STYLES = {"デジタル庁令・": "デジタル庁・", "総理府令・": "総理府・"}
FULL_SUFFIX, SHORT_SUFFIX = "法律施行令", "法施行令"
RULE = "terminal-法律施行令-to-法施行令"
COHORTS = {
    "national-first": "history-national-first-unprioritized",
    "national-first-spread": "history-national-first-spread",
}


def checksum(raw):
    return sha256(raw).hexdigest()


def number_key(text):
    return re.sub(r"^(.{2})元年", r"\g<1>1年", normalized_law_number(text))


def authority(root, laws):
    catalog_sha = sha256()
    numbers, exact, variants = defaultdict(set), defaultdict(set), defaultdict(set)
    entities, dates = {}, {}
    for law in sorted(laws):
        raw = (root / "api/history" / f"{law}.json").read_bytes()
        catalog_sha.update(law.encode("ascii") + sha256(raw).digest())
        data = json.loads(raw)
        info = data["law_info"]
        if info["law_id"] != law:
            raise ValueError(f"Wrong law identity in archived e-Gov metadata: {law}")
        official = info.get("law_num") or ""
        if official:
            numbers[number_key(official)].add(law)
        observed_titles = defaultdict(list)
        for edition in data["revisions"]:
            revision = edition["law_revision_id"]
            match = REVISION.fullmatch(revision)
            if not match or match[1] != law or revision in dates:
                raise ValueError(f"Wrong or repeated identity in archived e-Gov metadata: {revision}")
            dates[revision] = edition.get("amendment_enforcement_date")
            title = edition.get("law_title")
            if title:
                observed_titles[title].append(revision)
                exact[title].add(law)
                if title.endswith(FULL_SUFFIX):
                    variants[title.removesuffix(FULL_SUFFIX) + SHORT_SUFFIX].add(law)
        entities[law] = {"id": law, "law_num": official, "promulgation_date": info.get("promulgation_date"),
                         "law_url": f"https://laws.e-gov.go.jp/law/{law}",
                         "history_url": f"{API}/law_revisions/{law}?response_format=json",
                         "history_sha256": checksum(raw),
                         "observed_titles": {title: sorted(revisions) for title, revisions in observed_titles.items()}}
    return numbers, exact, variants, entities, dates, catalog_sha.hexdigest()


def printed_pairs(text, titles):
    for match in EXPLICIT.finditer(text):
        if BRACKETS[match["open"]] != match["close"]:
            continue
        opening = match.start()
        title = titles.suffix(text, opening)
        start = opening - len(title)
        yield {"title": title, "title_span": [start, opening], "number": match["number"],
               "number_span": list(match.span("number")), "span": [start, match.end()],
               "quote": text[start:match.end()], "preceding_context": text[max(0, start - 24):start]}


def exact_source_rows(root, revision, expected, titles):
    body = read_history_body(root, revision)
    if body is None or checksum(body[1]) != expected:
        raise ValueError(f"Missing or changed source XML: {revision}")
    _, raw = body
    tags, nodes, texts = independent(raw, extra_kinds={"Sentence"})
    if tags["Law"] != 1:
        raise ValueError(f"Expected a law within the archived source XML: {revision}")
    selected, pairs = 0, []
    for sentence, text in texts.items():
        if not sentence.startswith(MAIN + "/") or any(nodes[sentence][2:]):
            continue
        selected += 1
        for pair in printed_pairs(text, titles):
            article_path = sentence
            while article_path != MAIN and nodes.get(article_path, ("",))[0] != "Article":
                article_path = article_path.rsplit("/", 1)[0]
            pairs.append({**pair, "source_xml_path": sentence,
                          "source_article": nodes[article_path][1] if article_path != MAIN else None})
    return selected, pairs


def title_context(before):
    if before.endswith(HISTORICAL_PREFIXES):
        return "explicit-historical-title-context"
    if not before or before[-1].isspace() or before[-1] in TITLE_BOUNDARIES or before.endswith(TITLE_CONNECTORS):
        return "explicit-title-boundary"
    return "title-boundary-unverified"


def joint_order_style(printed, official):
    for complete, short in JOINT_ORDER_STYLES.items():
        if complete in printed and number_key(printed.replace(complete, short, 1)) == number_key(official):
            return {"printed_office": complete, "archived_office": short}
    return None


def classify(pair, numbers, exact, variants, entities):
    title = pair["title"]
    literal = sorted(numbers.get(number_key(pair["number"]), ()))
    exact_ids = sorted(exact.get(title, ()))
    variant_ids = sorted(variants.get(title, ()))
    selected = exact_ids or variant_ids
    method = "exact-title" if exact_ids else RULE if variant_ids else "title-unrecognized"
    if not selected:
        state = "title-unrecognized"
    elif len(selected) > 1 and len(literal) == 1 and literal[0] in selected:
        state = "concordant-after-number-disambiguation"
    elif len(selected) != 1 or len(literal) > 1:
        state = "authority-ambiguous"
    elif not entities[selected[0]]["law_num"]:
        state = "title-candidate-number-missing"
    elif selected == literal:
        state = "concordant"
    elif literal:
        state = "different-archived-law-identities"
    else:
        state = "printed-number-unavailable-in-archived-inventory"
    return method, state, selected, literal, variant_ids if exact_ids else []


def cohort_inputs(name, evidence, data):
    family = COHORTS[name]
    manifests = [evidence / f"{family}-{stage}.json" for stage in ("batch", "retry")]
    manifest_hashes = {path.name: checksum(path.read_bytes()) for path in manifests}
    sources = manifest_checksums(manifests)
    receipt_path = evidence / f"history-{name}-crossref-audit.json"
    receipt_raw = receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    if {Path(path).name: hash_value for path, hash_value in receipt["source_manifests"].items()} != manifest_hashes:
        raise ValueError(f"Number-side audit used different source manifests: {name}")
    crossrefs = data / f"history-{name}-crossrefs.json"
    crossrefs_raw = crossrefs.read_bytes()
    if checksum(crossrefs_raw) != receipt["report_sha256"]:
        raise ValueError(f"Cross-reference report differs from its retained source audit: {name}")
    by_location = {}
    for row in json.loads(crossrefs_raw)["references"]:
        coordinate = row["revision"], row["path"], row["span"][0]
        if row["source_sha256"] != sources.get(row["revision"]) or coordinate in by_location:
            raise ValueError(f"Unbound or repeated numeric-side source observation: {coordinate}")
        by_location[coordinate] = row
    return sources, by_location, {"source_manifests": manifest_hashes,
                                  "crossref_audit_sha256": checksum(receipt_raw),
                                  "crossref_report_sha256": receipt["report_sha256"],
                                  "crossref_rows": len(by_location)}


def linked_address(row, pair, literal):
    if row is None:
        return None
    if not row["quote"].startswith(pair["number"] + pair["quote"][-1]):
        raise ValueError("The earlier number/address scan binds different printed text")
    return {"quote": row["quote"], "span": row["span"], "date_label": row["asof"],
            "address": row["address"], "observed_numeric_candidates": row["law_candidates"],
            "candidate_inventory_agrees": row["law_candidates"] == literal,
            "status": row["status"], "targets": row["targets"]}


def install_titles(root, recognized):
    global worker_root, worker_titles
    worker_root, worker_titles = root, Titles(recognized)


def worker(task):
    return exact_source_rows(worker_root, *task, worker_titles)


def evaluate(root, sources, joined, registries, *, workers):
    numbers, exact, variants, entities, source_dates = registries
    tasks = sorted(sources.items())
    recognized = sorted(exact.keys() | variants.keys())
    counts = Counter(different_identity_candidates_with_address_present_in_number_side=0)
    cases, observations, laws, excluded = [], [], set(), {}
    attached = set()
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                             initializer=install_titles, initargs=(root, recognized)) as pool:
        for index, ((revision, expected), (seen, pairs)) in enumerate(
            zip(tasks, pool.map(worker, tasks, chunksize=4), strict=True), 1
        ):
            law = revision.split("_", 1)[0]
            laws.add(law)
            counts["active_main_sentences"] += seen
            for pair in pairs:
                method, state, selected, literal, suppressed = classify(pair, numbers, exact, variants, entities)
                counts["parenthesized_promulgation_numbers"] += 1
                context = title_context(pair["preceding_context"])
                authority_state = state
                joint = None
                if state not in {"concordant", "title-unrecognized", "concordant-after-number-disambiguation"}:
                    if context != "explicit-title-boundary":
                        state = context
                    elif method == "exact-title" and len(selected) == 1 and not literal:
                        joint = joint_order_style(pair["number"], entities[selected[0]]["law_num"])
                        if joint:
                            state = "possible-joint-order-number-spelling"
                counts[f"{method}/{state}"] += 1
                if state in {"concordant", "title-unrecognized"}:
                    continue
                coordinate = revision, pair["source_xml_path"], pair["number_span"][0]
                address = linked_address(joined.get(coordinate), pair, literal)
                record = {**pair, "source_revision": revision, "source_sha256": expected,
                          "source_archive": f"api/historical-text/{revision}.xml",
                          "source_url": f"{API}/law_data/{revision}?response_format=xml",
                          "source_date_label": source_dates.get(revision), "matcher": method, "classification": state,
                          "title_context": context, "raw_authority_relationship": authority_state,
                          "title_candidate_ids": selected, "printed_number_candidate_ids": literal,
                          "suppressed_same_spelling_variant_ids": suppressed, "prior_numeric_address": address,
                          "legal_applicability": "unverified"}
                if joint:
                    record["joint_order_style"] = joint
                if state in {"title-boundary-unverified", "concordant-after-number-disambiguation"}:
                    key = state, pair["title"], pair["number"]
                    entry = excluded.setdefault(key, {"count": 0, "representative": record})
                    entry["count"] += 1
                    attached.update(selected + literal + suppressed)
                    continue
                attached.update(selected + literal + suppressed)
                if state not in {"different-archived-law-identities", "printed-number-unavailable-in-archived-inventory"}:
                    observations.append(record)
                    continue
                if address:
                    counts["retained_candidates_with_prior_number_side_address"] += 1
                if state == "different-archived-law-identities" and address and address["candidate_inventory_agrees"] and any(
                    target["status"] == "address-present" for target in address["targets"]
                ):
                    counts["different_identity_candidates_with_address_present_in_number_side"] += 1
                cases.append(record)
            if index % 128 == 0 or index == len(tasks):
                print(f"Source XML revisions {index}/{len(tasks)}, {len(cases)} candidate rows", flush=True)
    return {"source_revisions": len(tasks), "source_laws": len(laws), "counts": dict(counts),
            "candidates": cases, "contextual_observations": observations,
            "excluded_examples": list(excluded.values())}, attached


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--out", type=Path, default=Path("evidence/history-title-number-screen.json"))
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        laws = [law for (law,) in db.execute("SELECT DISTINCT law FROM inventory ORDER BY law")]
    *registries, authority_sha = authority(args.data, laws)
    numbers, exact, variants, entities, recorded_dates = registries
    authority_receipt = args.evidence / "history-coverage-after-national-spread.json"
    authority_raw = authority_receipt.read_bytes()
    prior = json.loads(authority_raw)
    if (authority_sha != prior["history_catalog_sha256"] or len(laws) != prior["law_count"]
            or len(recorded_dates) != prior["historical_revision_count"]):
        raise ValueError("Archived authority inventory differs from the retained national catalog")
    cohorts, attached = {}, set()
    for name in COHORTS:
        sources, joined, provenance = cohort_inputs(name, args.evidence, args.data)
        report, findings = evaluate(args.data, sources, joined, registries, workers=args.workers)
        cohorts[name] = {**report, **provenance}
        attached |= findings
    ship_path = args.evidence / "history-ship-citation-year.json"
    ship_raw = ship_path.read_bytes()
    ship_sources = {row["source"]["revision"]: row["source"]["sha256"] for row in json.loads(ship_raw)["source_editions"]}
    control, findings = evaluate(args.data, ship_sources, {}, registries, workers=args.workers)
    attached |= findings
    report = {"schema_version": 1,
              "scope": "Direct printed-title and parenthesized-number pairs in active unquoted main-provision sentences.",
              "identity_authority": {"history_catalog_sha256": authority_sha, "coverage_receipt_sha256": checksum(authority_raw),
                                     "laws": len(laws), "revision_metadata_rows": len(recorded_dates),
                                     "number_keys": len(numbers), "exact_title_keys": len(exact), "spelling_variant_keys": len(variants)},
              "variant_rule": {"id": RULE, "title_ending": FULL_SUFFIX, "observed_ending": SHORT_SUFFIX},
              "national_cohorts": cohorts, "ship_control": {**control, "input_receipt_sha256": checksum(ship_raw)},
              "identity_evidence": {law: entities[law] for law in sorted(attached)},
              "joint_order_number_spelling": JOINT_ORDER_STYLES,
              "limitations": ["The longest known title suffix before the parenthesis needs a conservative lexical boundary for discordance screening.",
                              "Authority inventory contains observed edition titles; an identity match does not establish title use on the source date.",
                              "A number absent from this archived inventory is not declared nonexistent.",
                              "Every retained row is a screening candidate. This tool does not determine authorial intent, applicability or legal effect."]}
    raw = json_bytes(report)
    if args.verify:
        if args.out.read_bytes() != raw:
            raise ValueError("Retained title-number screen differs from replay")
    else:
        write_atomic(args.out, raw)
    for name, result in [*cohorts.items(), ("retained ship control", control)]:
        print(name, len(result["candidates"]), result["counts"], flush=True)


if __name__ == "__main__":
    main()
