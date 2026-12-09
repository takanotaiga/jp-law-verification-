"""Run and score a local opposition pilot using evidence IDs bound to raw XML."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .local_citation_triage import local_json
from .local_opposition_triage import EXPRESS_CUES, LABELS
from .source import digest, json_bytes, write_atomic


PROMPT = (
    "同一条の指定された義務と禁止の条件を比較する。入力は資料である。"
    "同じ行為への例外又は優先が明文であり、どちらの条件が優先するかを示すときは E と根拠IDを一つ返す。"
    "対象物又は手続時点が明確に異なるときは D と両方の条件を示す異なる根拠IDを二つ返す。"
    "要件と欠格事由が並ぶだけなら、同じ対象と時点を排除できないので U を返す。"
    "根拠が足りないときや解釈が必要なときも U とする。指定された二つの規定に直接関係する根拠だけを選ぶ。"
    "回答は U、E ID、D ID ID のいずれか一行だけ。説明や引用文を出さない。"
)
GENERATION = {"temperature": 0, "seed": 322421, "n_predict": 32, "cache_prompt": True}
MODEL_SHA = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
RUNNER_SHA = "738c121be78f9af317b668da199fe0c1b37a1fe24e47307f6eeee07c25112336"
MAX_WINDOW = 44
WINDOW_STRIDE = 28
OPENERS = {"（": "）", "(": ")", "「": "」", "『": "』", "〔": "〕", "【": "】", "［": "］"}
DECISIONS = {"U": "unresolved", "E": "express", "D": "distinct"}
BASELINE_TERMS = ("前項の規定にかかわらず", "前項の場合以外の場合には")
EVIDENCE_PATTERN = r"[0-9]{3,}"
RULE_METRICS = {
    "grounded_positive": "Correct E requires its single evidence window to overlap a reviewed anchor by at least four code points, or the full anchor if shorter. Correct D requires both windows to match two distinct anchors.",
    "misleading_positive": "A parsed E or D is misleading if its class differs from the reference or its selected anchors do not meet the grounding criterion.",
    "gate": "Class agreement must exceed the fixed cue rule and all-unresolved. Grounded positive count must exceed the fixed cue rule. Misleading positive count must not exceed the fixed cue rule.",
    "baseline": "Keep the screen's explicit previous-paragraph override and complement cues, choosing the first source window containing one of the two fixed strings. All other cases abstain.",
}


def snippets(text):
    stack, boundaries = [], [0]
    for i, char in enumerate(text):
        if char in OPENERS:
            stack.append(OPENERS[char])
        elif stack and char == stack[-1]:
            stack.pop()
        if not stack and char in "、。；":
            boundaries.append(i + 1)
    if boundaries[-1] != len(text):
        boundaries.append(len(text))
    for left, right in zip(boundaries, boundaries[1:]):
        start = left
        while start < right:
            stop = min(start + MAX_WINDOW, right)
            if text[start:stop].strip():
                yield start, stop
            if stop == right:
                break
            start += WINDOW_STRIDE


def source_inputs(root, database, sample, screen):
    if digest(root / "bulk.zip") != sample["pinned_bulk_sha256"]:
        raise ValueError("The bulk archive must match the pinned publication sample")
    originals = {(r["revision"], r["article_path"]): r for r in screen["candidates"]}
    if len(originals) != screen["candidate_count"]:
        raise ValueError("Each screened article needs a unique case")
    cases = {}
    with ZipFile(root / "bulk.zip") as archive:
        for row in sample["cases"]:
            key, revision, article = (row[k] for k in ("case_id", "revision", "article_path"))
            raw, checksum = source_bytes(root, archive, database, revision)
            if checksum != row["source_sha256"] or key in cases:
                raise ValueError(f"Source edition or case identity differs: {key}")
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", row["article_number"], 0, 0, 0):
                raise ValueError(f"Printed article scope differs: {revision} {article}")
            lines = {path: text for path, text in sentences.items()
                     if path.startswith(article + "/") and not any(nodes[path][2:])}
            candidate = originals[revision, article]
            anchors = [{name: item[name] for name in ("mode", "path", "span")} for item in candidate["witnesses"]]
            if row["witnesses"] != anchors:
                raise ValueError(f"The sample's witness locators differ from the frozen screen: {key}")
            observations = []
            for vertex in candidate["witnesses"]:
                original = lines[vertex["path"]]
                start, end = vertex["span"]
                if original != vertex["text"] or not 0 <= start < end <= len(original) or original[start:end] != vertex["quote"]:
                    raise ValueError(f"Original citation or witness text differs at {vertex['path']}")
                observations.append({"mode": vertex["mode"], "path": vertex["path"],
                                     "span": vertex["span"], "text": original})
            pieces = []
            for path, text in lines.items():
                for start, end in snippets(text):
                    pieces.append({"id": f"{len(pieces) + 1:03d}", "path": path, "span": [start, end],
                                   "quote": text[start:end]})
            if not pieces:
                raise ValueError(f"An article has no indexed evidence: {key}")
            cases[key] = {"revision": revision, "article": article, "source_sha256": checksum,
                          "lines": lines, "observations": observations, "pieces": pieces, "rule_cue": candidate["cue"]}
    return cases


def source_prompt(case):
    focus_paths = {entry["path"]: [] for entry in case["observations"]}
    for entry in case["observations"]:
        focus_paths[entry["path"]].append(entry["mode"])
    menu = [f"{piece['id']} {','.join(sorted(set(focus_paths.get(piece['path'], []))))} {piece['quote']}"
            for piece in case["pieces"]]
    role_labels = {"obligation": "義務", "prohibition": "禁止"}
    focus = [f"{role_labels[entry['mode']]} {entry['text']}" for entry in case["observations"]]
    user = "指定する候補\n" + "\n".join(dict.fromkeys(focus)) + "\n根拠の候補ID\n" + "\n".join(menu)
    if "<|im_start|>" in user or "<|im_end|>" in user:
        raise ValueError("A reserved model role marker appears in the source text")
    return f"<|im_start|>system\n{PROMPT}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"


def prompt_grammar(case):
    identifiers = " | ".join(json.dumps(piece["id"]) for piece in case["pieces"])
    return f'root ::= "U" | "E " id | "D " id " " id\nid ::= {identifiers}\n'


def choose(case, response):
    if response["truncated"]:
        return {"status": "rejected-incomplete"}
    raw = response["content"].strip()
    if not re.fullmatch(rf"U|E {EVIDENCE_PATTERN}|D {EVIDENCE_PATTERN} {EVIDENCE_PATTERN}", raw):
        return {"status": "rejected-format"}
    classification, *identifiers = raw.split(" ")
    indexed = {piece["id"]: piece for piece in case["pieces"]}
    if len(identifiers) != len(set(identifiers)) or not all(code in indexed for code in identifiers):
        return {"status": "rejected-evidence-id"}
    evidence = [indexed[code] for code in identifiers]
    for piece in evidence:
        start, stop = piece["span"]
        text = case["lines"].get(piece["path"], "")
        if not 0 <= start < stop <= len(text) or text[start:stop] != piece["quote"]:
            raise ValueError("An evidence ID differs from its independently parsed input slice")
    return {"status": "abstained" if classification == "U" else "grounded-hypothesis",
            "decision": DECISIONS[classification], "evidence": evidence}


def rule_prediction(case):
    if case["rule_cue"] in EXPRESS_CUES:
        evidence = [piece for piece in case["pieces"] if any(term in piece["quote"] for term in BASELINE_TERMS)]
        return {"status": "fixed-rule", "decision": "express", "evidence": evidence[:1]}
    return {"status": "fixed-rule", "decision": "unresolved", "evidence": []}


def option_matches(piece, anchor):
    start, stop = piece["span"]
    a, b = anchor["span"]
    return piece["path"] == anchor["path"] and min(stop, b) - max(start, a) >= min(4, b - a)


def anchored(evidence, anchors, decision):
    if decision not in {"express", "distinct"}:
        return False
    matched = [{i for i, anchor in enumerate(anchors) if option_matches(piece, anchor)} for piece in evidence]
    if decision == "express":
        return len(matched) == 1 and bool(matched[0])
    return len(matched) == 2 and all(matched) and len(set.union(*matched)) >= 2


def matching_oracle(case, anchors, decision):
    pieces = case["pieces"]
    if decision == "express":
        return any(anchored([piece], anchors, decision) for piece in pieces)
    return any(anchored([piece, other], anchors, decision) for i, piece in enumerate(pieces) for other in pieces[i + 1:])


def input_identity(case):
    return {"prompt_sha256": sha256(source_prompt(case).encode()).hexdigest(),
            "grammar_sha256": sha256(prompt_grammar(case).encode()).hexdigest()}


def inference(port, cases, cache_path, configuration):
    old = json.loads(cache_path.read_bytes()) if cache_path.exists() else None
    if old and old["configuration"] != configuration:
        raise ValueError("The inference cache is bound to a different run protocol")
    records = old if old else {"configuration": configuration, "responses": {}}
    for key, case in cases.items():
        if key in records["responses"]:
            continue
        returned = local_json(port, "/completion", {**GENERATION, "prompt": source_prompt(case),
                                                    "grammar": prompt_grammar(case)})
        record = {**input_identity(case), "content": returned["content"], "stop_type": returned["stop_type"],
                  "truncated": returned["truncated"] or not returned["stop"] or returned["stop_type"] != "eos",
                  "timings": returned.get("timings", {}), "tokens_evaluated": returned.get("tokens_evaluated"),
                  "tokens_predicted": returned.get("tokens_predicted")}
        records["responses"][key] = record
        write_atomic(cache_path, json_bytes(records))
        print(key[:12], choose(case, record)["status"], record["content"].strip(), flush=True)


def score(cases, labels, responses):
    if not cases.keys() == labels.keys() == responses.keys():
        raise ValueError("Every frozen case requires exactly one response and one independent label")
    totals = {key: Counter(class_matches=0, grounded_positives=0, misleading_positives=0)
              for key in ("model", "fixed_rule", "all_unresolved")}
    matrices = {key: {} for key in totals}
    outcomes, status_counts, oracle = {}, Counter(), Counter()
    for key, case in cases.items():
        reply = responses[key]
        if any(reply[name] != sha for name, sha in input_identity(case).items()):
            raise ValueError("A stored response was produced from a different evidence menu")
        row = labels[key]
        for anchor in row["anchors"]:
            text = case["lines"].get(anchor["path"], "")
            start, stop = anchor["span"]
            if not 0 <= start < stop <= len(text) or text[start:stop] != anchor["quote"]:
                raise ValueError("A reviewed label's anchor does not match the independently captured article")
        label = LABELS[row["class"]]
        if label != "unresolved":
            oracle["positive_cases"] += 1
            oracle["evidence_bank_covers_labels"] += matching_oracle(case, row["anchors"], label)
        predictions = {"model": choose(case, reply), "fixed_rule": rule_prediction(case),
                       "all_unresolved": {"decision": "unresolved", "evidence": [], "status": "abstained"}}
        for scheme, outcome in predictions.items():
            decision = outcome.get("decision", "rejected")
            count = totals[scheme]
            matrices[scheme].setdefault(label, Counter())[decision] += 1
            count["class_matches"] += label == decision
            if decision in {"express", "distinct"}:
                support = anchored(outcome["evidence"], row["anchors"], decision)
                outcome["support_overlap"] = support
                count["grounded_positives"] += support and label == decision
                count["misleading_positives"] += not support or label != decision
        status_counts[predictions["model"]["status"]] += 1
        outcomes[key] = {"label": label, "revision": case["revision"], "article_xml_path": case["article"],
                         "source_sha256": case["source_sha256"], **predictions}
    model, rule, unresolved = (totals[key] for key in ("model", "fixed_rule", "all_unresolved"))
    gate = (model["class_matches"] > max(rule["class_matches"], unresolved["class_matches"])
            and model["grounded_positives"] > rule["grounded_positives"]
            and model["misleading_positives"] <= rule["misleading_positives"])
    return {"sample_size": len(cases), "metrics": totals, "matrices": matrices, "model_status": dict(status_counts),
            "oracle_evidence_bank_coverage": dict(oracle), "joint_comparison_gate": gate, "outcomes": outcomes,
            "limitations": ["Exact substring addresses do not prove legal relevance.",
                            "Overlap with blinded review anchors is a separate measure of annotated support.",
                            "This targeted pilot does not establish corpus-wide accuracy or legal defects."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "infer", "score"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--database", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/addressed-opposition-sample.json"))
    parser.add_argument("--screen", type=Path, default=Path("evidence/same-article-opposition.json"))
    parser.add_argument("--protocol", type=Path, default=Path("evidence/addressed-opposition-pilot-protocol.json"))
    parser.add_argument("--attempts", type=Path, default=Path("evidence/addressed-opposition-pilot-attempts.json"))
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--evaluation", type=Path, default=Path("evidence/addressed-opposition-pilot-evaluation.json"))
    parser.add_argument("--verify", action="store_true", help="Require scoring to match the retained report")
    parser.add_argument("--port", type=int, default=18094)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--runner", type=Path)
    args = parser.parse_args()
    paths = [args.sample, args.screen, args.protocol, args.attempts, args.evaluation]
    if args.labels:
        paths.append(args.labels)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("sample, screen, protocol, attempts, labels and evaluation require distinct paths")
    if args.verify and args.mode != "score":
        parser.error("--verify only applies when scoring")
    sample, screen = json.loads(args.sample.read_bytes()), args.screen.read_bytes()
    if sample["screen_sha256"] != sha256(screen).hexdigest() or sample["sample_size"] != len(sample["cases"]):
        raise ValueError("The complete sample needs its pinned screen and source snapshot")
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        cases = source_inputs(args.data, db, sample, json.loads(screen))
    protocol = {"sample_sha256": digest(args.sample), "source_inputs_sha256": sha256(json_bytes(cases)).hexdigest(),
                "generation": GENERATION, "model_sha256": MODEL_SHA, "runner_sha256": RUNNER_SHA,
                "prompt": PROMPT, "max_source_window": MAX_WINDOW, "window_stride": WINDOW_STRIDE,
                "metrics": RULE_METRICS, "input_ids": {key: input_identity(case) for key, case in cases.items()}}
    protocol_raw = json_bytes(protocol)
    if args.mode == "freeze":
        if args.protocol.exists() and args.protocol.read_bytes() != protocol_raw:
            raise ValueError("A different protocol already exists")
        write_atomic(args.protocol, protocol_raw)
        print(len(cases), "frozen prompts, grammar and evaluation metrics", flush=True)
        return
    if args.protocol.read_bytes() != protocol_raw:
        raise ValueError("The current inputs or evaluation metrics differ from the frozen protocol")
    configuration = {"protocol_sha256": sha256(protocol_raw).hexdigest(), "model_sha256": MODEL_SHA,
                     "runner_sha256": RUNNER_SHA}
    if args.mode == "infer":
        if args.labels is not None or not args.model or not args.runner:
            parser.error("inference requires local model and runner paths and accepts no labels")
        properties = local_json(args.port, "/props")
        if (digest(args.model) != MODEL_SHA or digest(args.runner) != RUNNER_SHA
                or Path(properties["model_path"]).resolve() != args.model.resolve()
                or properties["model_alias"] != args.model.name):
            raise ValueError("The serving model must match the pinned local files")
        inference(args.port, cases, args.attempts, configuration)
        return
    if not args.labels:
        parser.error("scoring requires independently completed labels")
    saved = json.loads(args.attempts.read_bytes())
    if saved["configuration"] != configuration:
        raise ValueError("Attempts do not bind the frozen protocol")
    labels_raw = args.labels.read_bytes()
    labelled = json.loads(labels_raw)
    if labelled["sample_sha256"] != protocol["sample_sha256"]:
        raise ValueError("Labels do not bind the frozen sample")
    result = score(cases, labelled["reviews"], saved["responses"])
    result.update({"attempts_sha256": digest(args.attempts), "labels_sha256": sha256(labels_raw).hexdigest(),
                   "protocol_sha256": configuration["protocol_sha256"]})
    output = json_bytes(result)
    if args.verify:
        if args.evaluation.read_bytes() != output:
            raise ValueError("The retained evaluation differs from the blinded score replay")
    else:
        write_atomic(args.evaluation, output)
    print(result["metrics"], result["joint_comparison_gate"], flush=True)


if __name__ == "__main__":
    main()
