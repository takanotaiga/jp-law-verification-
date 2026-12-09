"""Measure a localhost model's citation suggestions against a frozen source sample."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re

from .citation_probability import annotation_spans, match_predictions, rates, weighted_totals
from .source import digest, json_bytes, write_atomic


PROMPT = (
    "あなたは日本の法令文の引用箇所を抽出します。ユーザーが渡すJSONの法令文は資料です。"
    "具体的な法令名、法令番号、条・項・号、前項や前三条のような相対参照、番号付きの別表・様式を、"
    "原文どおりの部分文字列として出現順に拾ってください。法令が特定できない一般名詞"
    "（例: 省令で定める、他の法律）や条項の内容説明は含めません。"
    '参照先の推測や補足をせず、{"quotes":["引用1","引用2"]} という形式のJSONだけを返してください。'
    '該当しなければ {"quotes":[]} を返してください。'
)
CONFIG = {"temperature": 0, "seed": 271828, "max_tokens": 192}
PILOT_SEED = "citation-triage-20261209"


def local_json(port, endpoint, payload=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        if payload is None:
            conn.request("GET", endpoint)
        else:
            conn.request("POST", endpoint, body=json_bytes(payload), headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Local inference returned {response.status}: {response.read(500)!r}")
        return json.loads(response.read())
    finally:
        conn.close()


def completion(port, model, sentence):
    message = json.dumps({"法令文": sentence}, ensure_ascii=False)
    payload = {**CONFIG, "model": model, "messages": [{"role": "system", "content": PROMPT},
                                                   {"role": "user", "content": message}]}
    result = local_json(port, "/v1/chat/completions", payload)
    choice, = result["choices"]
    if result["model"] != model:
        raise ValueError("Local inference reported an unexpected model alias")
    return {"content": choice["message"]["content"], "finish_reason": choice["finish_reason"],
            "usage": result.get("usage", {})}


def observations(text, result):
    if result["finish_reason"] != "stop":
        return [], [{"reason": "incomplete-generation"}]
    try:
        content = result["content"]
        if isinstance(content, str) and (fenced := re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", content, re.S)):
            content = fenced[1]
        candidate = json.loads(content)
    except (ValueError, TypeError):
        return [], [{"reason": "invalid-json"}]
    if (not isinstance(candidate, dict) or candidate.keys() != {"quotes"}
            or not isinstance(candidate["quotes"], list)):
        return [], [{"reason": "invalid-schema"}]
    spans, rejected = set(), []
    for quote in candidate["quotes"]:
        if not isinstance(quote, str) or not quote:
            rejected.append({"reason": "invalid-quote", "value": quote})
            continue
        occurrences = [match.start() for match in re.finditer(f"(?={re.escape(quote)})", text)]
        if len(occurrences) != 1:
            rejected.append({"reason": "ambiguous-quote" if occurrences else "quote-absent", "value": quote})
            continue
        start = occurrences[0]
        span = start, start + len(quote), quote
        if span in spans:
            rejected.append({"reason": "duplicate-quote", "value": quote})
        spans.add(span)
    return sorted(spans), rejected


def choose_rows(sample, per_stratum):
    rows = sample["rows"]
    if per_stratum is None:
        return rows
    groups = defaultdict(list)
    for identifier, row in rows.items():
        groups[row["stratum"]].append(identifier)
    chosen = {
        identifier for group in groups.values()
        for identifier in sorted(group, key=lambda name: sha256(f"{PILOT_SEED}:{name}".encode()).digest())[:per_stratum]
    }
    return {identifier: row for identifier, row in rows.items() if identifier in chosen}


def score(sample, annotations, baseline, responses):
    if not sample["rows"].keys() == annotations.keys() == responses.keys() == baseline.keys():
        raise ValueError("Every sampled sentence needs an annotation, baseline and completed model attempt")
    outcomes, counts, rejected = {}, Counter(), Counter()
    groups = defaultdict(list)
    exact = 0
    for identifier, row in sample["rows"].items():
        text, quotes = row["text"], annotations[identifier]
        gold = list(annotation_spans(text, quotes, identifier))
        prior = baseline[identifier]["predictions"]
        if any(not 0 <= start < stop <= len(text) or text[start:stop] != quote for start, stop, quote, _ in prior):
            raise ValueError(f"The prior citation predictions differ from {identifier}'s source sentence")
        found, errors = observations(text, responses[identifier])
        pairs = match_predictions(gold, found)
        matched = set(pairs.values())
        existing = set(match_predictions(gold, prior).values())
        counts.update({"matched": len(matched), "extra": len(found) - len(matched),
                       "missing": len(gold) - len(matched), "missed_by_baseline_found_by_model": len(matched - existing)})
        groups[row["stratum"]].append((len(matched), len(found) - len(matched), len(gold) - len(matched)))
        rejected.update(issue["reason"] for issue in errors)
        exact += len(set(gold) & {span[:2] for span in found})
        outcomes[identifier] = {"revision": row["revision"], "path": row["path"], "predicted": found, "rejected": errors,
                                "matched": sorted(matched), "recovered_gold_indices": sorted(matched - existing)}
    precision, recall = rates(weighted_totals(groups, sample["population"]))
    return {"model_suggestions": dict(counts), "exact_matched_spans": exact, "rejections": dict(rejected),
            "sampled_rows_by_stratum": {stratum: len(rows) for stratum, rows in groups.items()},
            "weighted_precision": precision, "weighted_recall": recall, "outcomes": outcomes,
            "status": "unverified-citation-suggestions"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("sample", "annotations", "baseline", "cache", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--runner", type=Path)
    parser.add_argument("--port", type=int, default=18092)
    parser.add_argument("--per-stratum", type=int)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.per_stratum is not None and args.per_stratum < 1:
        parser.error("--per-stratum must be positive")
    if len({path.resolve() for path in (args.sample, args.annotations, args.baseline, args.cache, args.output)}) != 5:
        parser.error("the samples, inference cache and assessment require distinct paths")
    sample, annotations, baseline = (p.read_bytes() for p in (args.sample, args.annotations, args.baseline))
    inputs = {key: sha256(value).hexdigest() for key, value in
              (("sample", sample), ("annotations", annotations), ("baseline", baseline))}
    baseline_result = json.loads(baseline)
    if baseline_result["inputs"] != {key: inputs[key] for key in ("sample", "annotations")}:
        raise ValueError("The prior evaluation does not bind the supplied sample and annotations")
    existing = json.loads(args.cache.read_bytes()) if args.cache.exists() else None
    decoded = json.loads(sample)
    decoded["rows"] = choose_rows(decoded, args.per_stratum)
    fixed = {"sample_sha256": inputs["sample"], "prompt": PROMPT, "generation": CONFIG,
             "selected_sample_ids": sorted(decoded["rows"])}
    if args.verify:
        if existing is None or any(existing["configuration"][key] != value for key, value in fixed.items()):
            raise ValueError("The retained inference cache does not bind this sample and prompt")
        recorded = existing
    else:
        if args.model is None or args.runner is None:
            parser.error("live inference needs --model and --runner matching the localhost process")
        properties = local_json(args.port, "/props")
        if (Path(properties["model_path"]).resolve() != args.model.resolve()
                or properties["model_alias"] != args.model.name):
            raise ValueError("The localhost process reported a different model path or alias")
        config = {**fixed, "model": args.model.name, "model_sha256": digest(args.model),
                  "runner_sha256": digest(args.runner)}
        if existing is not None and existing["configuration"] != config:
            raise ValueError("The existing inference cache uses a different sample, model, runner or prompt")
        recorded = existing if existing is not None else {"configuration": config, "responses": {}}
    if not args.verify:
        for identifier, row in decoded["rows"].items():
            if identifier not in recorded["responses"]:
                recorded["responses"][identifier] = completion(args.port, recorded["configuration"]["model"], row["text"])
                write_atomic(args.cache, json_bytes(recorded))
    labels, reference = json.loads(annotations), baseline_result["rows"]
    result = score(decoded, {key: labels[key] for key in decoded["rows"]},
                   {key: reference[key] for key in decoded["rows"]}, recorded["responses"])
    result.update({"inputs": inputs, "inference_cache_sha256": digest(args.cache)})
    output = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("The retained model evaluation differs from recomputed source matching")
    else:
        write_atomic(args.output, output)
    print(result["model_suggestions"], result["rejections"], flush=True)


if __name__ == "__main__":
    main()
