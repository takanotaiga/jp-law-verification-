"""Retrospectively diagnose source-side constraints on six published cases."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from .addressed_opposition import DECISIONS, GENERATION, MODEL_SHA, RUNNER_SHA, option_matches, snippets
from .audit import independent
from .local_citation_triage import local_json
from .permission_prohibition_annotations import verify as verify_annotations
from .permission_prohibition_diagnostic import MODES
from .source import digest, json_bytes, write_atomic


ARMS = ("shared", "side-bound")
SIDES = ("permission", "prohibition")
LABELS = {"express-exception": "express", "express-precedence": "express",
          "purpose-scope-distinction": "distinct", "unresolved": "unresolved"}
PREFIX = {"permission": "P", "prohibition": "B"}
PROMPT = (
    "同じ条の許可と禁止を、示された原文だけで比較する。優先や例外が明文にあれば E、"
    "行為の対象・時点・使途が明確に分かれる場合は D、不明なら U。"
    "E と D は許可側の条件を示す根拠IDを一つ、禁止側の条件を示す根拠IDを一つ、必ずその順で選ぶ。"
    "主体名だけでは条件の根拠にならない。両側の条件を根拠で示せないときは U とする。"
    "回答は U、E P001 B001、D P001 B001 のいずれかの形式の一行だけで、根拠IDは実際の候補から選ぶ。"
)
METRICS = {
    "source_address_pair": "Both distinct identifiers select exact code-point windows in the source article.",
    "side_correct_pair": "The first window belongs to the permission witness and the second to the prohibition witness.",
    "scope_and_relation_support": "Each correctly sided window overlaps a reviewed non-action qualification anchor on that side, and at least one overlaps a reviewed relationship anchor. Minimum overlap is four code points or the whole anchor if shorter.",
    "descriptive_agreement": "Classification matches the previously reviewed E/D/U category. Rejections are counted separately as misses.",
}
OUTPUT = re.compile(r"([ED]) ([PB][0-9]{3,}) ([PB][0-9]{3,})")


def cases_from_xml(bulk, sample):
    if digest(bulk) != sample["pinned_bulk_sha256"] or len(sample["cases"]) != sample["sample_size"]:
        raise ValueError("The sampled diagnostic needs the original pinned archive")
    cases = {}
    with ZipFile(bulk) as archive:
        for row in sample["cases"]:
            case_id, article, source = (row[key] for key in ("case_id", "article_path", "source"))
            raw = archive.read(source["locator"])
            if source["kind"] != "bulk" or sha256(raw).hexdigest() != source["sha256"] or case_id in cases:
                raise ValueError(f"Original source or case identity differs: {case_id}")
            _, nodes, texts = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", row["article_number"], 0, 0, 0):
                raise ValueError(f"Printed article differs for {case_id}")
            lines = {path: text for path, text in texts.items()
                     if path.startswith(article + "/") and not any(nodes[path][2:])}
            by_side = {witness["mode"]: witness for witness in row["witnesses"]}
            if set(by_side) != set(SIDES) or len(row["witnesses"]) != 2:
                raise ValueError(f"Expected exactly two focal modalities at {case_id}")
            if len({witness["path"] for witness in by_side.values()}) != 2:
                raise ValueError(f"The two sides need distinct original witness sentences: {case_id}")
            pieces = []
            for side in SIDES:
                witness = by_side[side]
                path = witness["path"]
                text = lines[path]
                start, end = witness["span"]
                marker_start, marker_end = witness["marker_span"]
                if (not 0 <= start <= marker_start < marker_end == end <= len(text)
                        or text[start:end] != witness["quote"]
                        or MODES.get(text[marker_start:marker_end]) != side):
                    raise ValueError(f"Original modality span differs at {path}")
                for index, (left, right) in enumerate(snippets(text), 1):
                    pieces.append({"id": f"{PREFIX[side]}{index:03d}", "side": side, "path": path,
                                   "span": [left, right], "quote": text[left:right]})
            cases[case_id] = {"edition": row["revision"], "article": article, "source": source,
                              "lines": lines, "witnesses": by_side, "pieces": pieces}
    return cases


def prompt(case):
    sections = ["候補の条文と根拠ID"]
    for side, header in (("permission", "許可側"), ("prohibition", "禁止側")):
        sections.append(header)
        sections.extend(f"{piece['id']} {piece['quote']}" for piece in case["pieces"] if piece["side"] == side)
    paths = {row["path"] for row in case["witnesses"].values()}
    sections.append("同じ条の周辺文")
    sections.extend(text for path, text in case["lines"].items() if path not in paths)
    user = "\n".join(sections)
    if any(marker in user for marker in ("<|im_start|>", "<|im_end|>")):
        raise ValueError("A reserved role marker appears in source text")
    return f"<|im_start|>system\n{PROMPT}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"


def grammar(case, arm):
    first, second = ("anyid", "anyid") if arm == "shared" else ("permitid", "banid")
    def ids(side=None):
        return " | ".join(json.dumps(piece["id"]) for piece in case["pieces"] if side is None or piece["side"] == side)
    rules = f'root ::= "U" | ("E" | "D") " " {first} " " {second}\n'
    if arm == "shared":
        return rules + f"anyid ::= {ids()}\n"
    return rules + f"permitid ::= {ids('permission')}\nbanid ::= {ids('prohibition')}\n"


def identities(case, arm):
    return {"prompt_sha256": sha256(prompt(case).encode()).hexdigest(),
            "grammar_sha256": sha256(grammar(case, arm).encode()).hexdigest()}


def prediction(case, output, arm):
    if output["truncated"]:
        return {"status": "incomplete", "addresses_valid": False, "sides_valid": False}
    line = output["content"].strip()
    if line == "U":
        return {"status": "abstained", "decision": "unresolved", "addresses_valid": False, "sides_valid": False}
    match = OUTPUT.fullmatch(line)
    if not match:
        return {"status": "invalid-output", "addresses_valid": False, "sides_valid": False}
    shown = {piece["id"]: piece for piece in case["pieces"]}
    wanted = match.groups()[1:]
    if len(set(wanted)) != 2 or not all(key in shown for key in wanted):
        return {"status": "unknown-or-duplicate-id", "addresses_valid": False, "sides_valid": False}
    evidence = [shown[key] for key in wanted]
    paths = {witness["path"]: side for side, witness in case["witnesses"].items()}
    for piece in evidence:
        start, stop = piece["span"]
        source = case["lines"].get(piece["path"], "")
        if (not 0 <= start < stop <= len(source) or source[start:stop] != piece["quote"]
                or paths.get(piece["path"]) != piece["side"] or not piece["id"].startswith(PREFIX[piece["side"]])):
            raise ValueError("An evidence ID differs from its original source and side")
    sides = tuple(piece["side"] for piece in evidence) == SIDES
    return {"status": "accepted" if sides or arm == "shared" else "wrong-side",
            "decision": DECISIONS[match[1]], "addresses_valid": True, "sides_valid": sides, "evidence": evidence}


def supports(pieces, review):
    return (
        all(any(option_matches(piece, anchor) for anchor in review[side]["anchors"][1:])
            for side, piece in zip(SIDES, pieces, strict=True))
        and any(option_matches(piece, anchor) for piece in pieces for anchor in review["relationship_anchors"])
    )


def score(cases, responses, reviews):
    if not cases.keys() == responses.keys() == reviews.keys():
        raise ValueError("Every sampled case needs both attempts and its published review")
    metrics = {arm: Counter(abstained=0, valid_source_pairs=0, valid_ordered_side_pairs=0,
                            class_agreement=0, supported_class_agreement=0, wrong_side_source_pairs=0)
               for arm in ARMS}
    outcomes, oracle = {}, 0
    for key, case in cases.items():
        if set(responses[key]) != set(ARMS):
            raise ValueError("Both model arms must have been sealed")
        review = reviews[key]
        expected = LABELS[review["judgment"]]
        menus = [[piece for piece in case["pieces"] if piece["side"] == side] for side in SIDES]
        oracle += any(supports([left, right], review) for left in menus[0] for right in menus[1])
        outcomes[key] = {"expected": expected, "revision": case["edition"], "article": case["article"]}
        for arm in ARMS:
            result = responses[key][arm]
            if any(result[name] != value for name, value in identities(case, arm).items()):
                raise ValueError("A retained attempt differs from the frozen prompt or grammar")
            chosen = prediction(case, result, arm)
            agreement = chosen["status"] in {"abstained", "accepted"} and chosen.get("decision") == expected
            overlap = chosen["sides_valid"] and supports(chosen["evidence"], review)
            count = metrics[arm]
            count["abstained"] += chosen["status"] == "abstained"
            count["valid_source_pairs"] += chosen["addresses_valid"]
            count["valid_ordered_side_pairs"] += chosen["sides_valid"]
            count["wrong_side_source_pairs"] += chosen["addresses_valid"] and not chosen["sides_valid"]
            count["class_agreement"] += agreement
            count["supported_class_agreement"] += agreement and overlap
            outcomes[key][arm] = {**chosen, "scope_and_relation_overlap": overlap}
    return {"sample_size": len(cases), "metrics": metrics, "oracle_cases_with_both_scope_anchors": oracle, "outcomes": outcomes}


def prior_comparison(sample, evaluation):
    old = {row["case_id"]: row for row in sample["cases"]}
    if old.keys() != evaluation["outcomes"].keys():
        raise ValueError("The early held-out outcomes need the corresponding frozen cases")
    distinct = wrong_side = 0
    for key, outcome in evaluation["outcomes"].items():
        result = outcome["model"]
        if result.get("decision") != "distinct":
            continue
        distinct += 1
        paths = {mode: {w["path"] for w in old[key]["witnesses"] if w["mode"] == mode}
                 for mode in ("obligation", "prohibition")}
        evidence = [row["path"] for row in result["evidence"]]
        wrong_side += (len(evidence) != 2 or evidence[0] not in paths["obligation"] or evidence[1] not in paths["prohibition"])
    return {"earlier_distinct_proposals": distinct, "rejected_by_ordered_witness_sides": wrong_side,
            "description": "A structural replay of earlier outputs, not an accuracy comparison across the two cohorts."}


def infer(port, cases, config, destination):
    record = json.loads(destination.read_bytes()) if destination.exists() else {"configuration": config, "responses": {}}
    if record["configuration"] != config:
        raise ValueError("This cache belongs to a different paired diagnostic")
    for i, (key, case) in enumerate(cases.items()):
        stored = record["responses"].setdefault(key, {})
        for arm in ARMS if i % 2 == 0 else reversed(ARMS):
            if arm in stored:
                continue
            raw = local_json(port, "/completion", {**GENERATION, "prompt": prompt(case), "grammar": grammar(case, arm)})
            stored[arm] = {**identities(case, arm), "content": raw["content"], "stop_type": raw["stop_type"],
                           "truncated": raw["truncated"] or not raw["stop"] or raw["stop_type"] != "eos",
                           "timings": raw.get("timings", {}), "tokens_evaluated": raw.get("tokens_evaluated"),
                           "tokens_predicted": raw.get("tokens_predicted")}
            write_atomic(destination, json_bytes(record))
            print(key[:10], arm, prediction(case, stored[arm], arm)["status"], stored[arm]["content"].strip(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "infer", "score"))
    for name, default in {
        "bulk": "data/bulk.zip", "sample": "evidence/permission-prohibition-diagnostic-sample.json",
        "protocol": "evidence/permission-prohibition-menu-pilot-protocol.json",
        "attempts": "evidence/permission-prohibition-menu-pilot-attempts.json",
        "report": "evidence/permission-prohibition-menu-pilot-report.json",
        "old_sample": "evidence/addressed-opposition-sample.json",
        "old_protocol": "evidence/addressed-opposition-pilot-protocol.json",
        "old_score": "evidence/addressed-opposition-pilot-evaluation.json",
    }.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=Path, default=Path(default))
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--runner", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--port", type=int, default=18095)
    args = parser.parse_args()
    if args.mode != "score" and (args.annotations or args.verify):
        parser.error("annotation input and --verify are scoring-only")
    files = [args.sample, args.bulk, args.protocol, args.attempts, args.report,
             args.old_sample, args.old_protocol, args.old_score]
    if args.annotations:
        files.append(args.annotations)
    if len({p.resolve() for p in files}) != len(files):
        parser.error("Source inputs, protocol, cache, annotations and report must be distinct")
    sample_raw = args.sample.read_bytes()
    cases = cases_from_xml(args.bulk, json.loads(sample_raw))
    protocol = {"sample_sha256": sha256(sample_raw).hexdigest(), "raw_source_inputs_sha256": sha256(json_bytes(cases)).hexdigest(),
                "generation": GENERATION, "metrics": METRICS, "prompt": PROMPT, "model_sha256": MODEL_SHA,
                "runner_sha256": RUNNER_SHA, "case_arms": {key: {arm: identities(case, arm) for arm in ARMS}
                                                          for key, case in cases.items()},
                "design": "Retrospective pairing with byte-identical prompts. Only the allowed evidence IDs differ between arms.",
                "prior_scoring_context_known": "The six annotations were published before this experiment. Their case-level labels are not inference inputs."}
    protocol_raw = json_bytes(protocol)
    if args.mode == "freeze":
        if args.protocol.exists() and args.protocol.read_bytes() != protocol_raw:
            raise ValueError("A different protocol is already frozen")
        write_atomic(args.protocol, protocol_raw)
        print(len(cases), "frozen paired cases", flush=True)
        return
    if args.protocol.read_bytes() != protocol_raw:
        raise ValueError("The current prompts, source menus or metrics differ from the frozen protocol")
    config = {"protocol_sha256": sha256(protocol_raw).hexdigest(), "model_sha256": MODEL_SHA, "runner_sha256": RUNNER_SHA}
    if args.mode == "infer":
        if not args.model or not args.runner or digest(args.model) != MODEL_SHA or digest(args.runner) != RUNNER_SHA:
            parser.error("inference needs the pinned model and executable")
        settings = local_json(args.port, "/props")
        if (Path(settings["model_path"]).resolve() != args.model.resolve()
                or settings["model_alias"] != args.model.name):
            raise ValueError("The server does not use the pinned model")
        infer(args.port, cases, config, args.attempts)
        return
    if not args.annotations:
        parser.error("scoring needs the previously published annotations")
    attempts_raw = args.attempts.read_bytes()
    attempts = json.loads(attempts_raw)
    if attempts["configuration"] != config or not all(
        set(attempts["responses"].get(key, ())) == set(ARMS) for key in cases
    ):
        raise ValueError("Expected one sealed attempt per case and arm under the frozen protocol")
    annotation_raw = args.annotations.read_bytes()
    annotations = json.loads(annotation_raw)
    audited = verify_annotations(args.bulk, sample_raw, annotations)
    old_sample_raw, old_score_raw = args.old_sample.read_bytes(), args.old_score.read_bytes()
    old_protocol_raw = args.old_protocol.read_bytes()
    old = json.loads(old_score_raw)
    if (old["protocol_sha256"] != sha256(old_protocol_raw).hexdigest()
            or json.loads(old_protocol_raw)["sample_sha256"] != sha256(old_sample_raw).hexdigest()):
        raise ValueError("The early held-out output does not match its frozen sample")
    result = score(cases, attempts["responses"], annotations["reviews"])
    result.update({"annotation_sha256": sha256(annotation_raw).hexdigest(), "validated_annotations": audited,
                   "attempts_sha256": sha256(attempts_raw).hexdigest(), "protocol_sha256": config["protocol_sha256"],
                   "old_score_sha256": sha256(old_score_raw).hexdigest(),
                   "old_protocol_sha256": sha256(old_protocol_raw).hexdigest(),
                   "old_source_side_replay": prior_comparison(json.loads(old_sample_raw), old),
                   "limits": ["The same six published reviews support retrospective diagnostics only.",
                              "A source-valid or side-valid answer is not a proof of legal interpretation.",
                              "Scope overlap relies on reviewed anchors and may require contextual provisions.",
                              "No ability, accuracy gain, recall or calibration is inferred for other legislation."]})
    output = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != output:
            raise ValueError("Retained paired diagnostic score differs")
    else:
        write_atomic(args.report, output)
    print(result["metrics"], result["old_source_side_replay"], flush=True)


if __name__ == "__main__":
    main()
