"""Blindly triage a frozen same-article sample with a localhost model and verify quotations."""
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
from .opposition_sample import candidate_key
from .source import digest, json_bytes, write_atomic


PROMPT = (
    "同じ条の義務と禁止の候補を、提示された日本語原文だけで仮分類します。"
    "指定された候補に適用する優先又は例外が条文上明示される場合は express、"
    "対象物又は手続の時点が明確に異なる場合は distinct、"
    "先後・優先・例外を確定できない場合は unresolved とします。"
    "単に要件と欠格事由が別々に書かれているだけなら unresolved です。条文外の知識や推測を使いません。"
    "express と distinct では、根拠となる入力行番号と、その一行にある連続した原文4～40字をそのまま引用してください。"
    '回答は {"decision":"express","line":1,"quote":"原文の部分文字列"} の形式のJSONのみです。'
    '根拠を確定できないときは {"decision":"unresolved","line":0,"quote":""} と回答してください。'
)
CONFIG = {"temperature": 0, "seed": 322421, "max_tokens": 100}
LABELS = {"express-exception": "express", "express-precedence": "express",
          "sequential-applicability": "distinct", "distinct-objects": "distinct",
          "implicit-precedence-unresolved": "unresolved"}
EXPRESS_CUES = {"explicit-previous-paragraph-override", "explicit-complement-of-previous-paragraph"}


def frozen_rules(sample, screen_bytes):
    if sha256(screen_bytes).hexdigest() != sample["screen_sha256"]:
        raise ValueError("The unchanged rules need the original frozen screen")
    screen = json.loads(screen_bytes)
    by_identity = {candidate_key(candidate): candidate for candidate in screen["candidates"]}
    if (len(by_identity) != len(screen["candidates"]) or len(by_identity) != sample["candidate_population"]
            or len(by_identity) != screen["candidate_count"]
            or any(screen[key] != sample[key] for key in ("asof", "bulk_sha256"))):
        raise ValueError("The original screening frame must contain every unique candidate")
    rules = {}
    for row in sample["review"]:
        candidate = by_identity.get(candidate_key(row))
        source = screen["source_revisions"].get(row["revision"])
        if (candidate is None or candidate["article_number"] != row["article_number"]
                or candidate["witnesses"] != row["candidates"]
                or source is None or source["sha256"] != row["source"]["sha256"]
                or source["member"] != row["source"]["bulk_member"]):
            raise ValueError(f"The frozen candidate and reviewed source spans differ: {row['sample_rank']}")
        rank = row["sample_rank"]
        if rank in rules:
            raise ValueError(f"Duplicate review identifier: {rank}")
        cue = candidate["cue"]
        rules[rank] = {"cue": cue, "decision": "express" if cue in EXPRESS_CUES else "unresolved"}
    return rules


def source_cases(root, db, sample):
    if sample["sample_size"] != len(sample["review"]) or digest(root / "bulk.zip") != sample["bulk_sha256"]:
        raise ValueError("Use the complete frozen sample with its pinned official bundle")
    cases = {}
    with ZipFile(root / "bulk.zip") as archive:
        for row in sample["review"]:
            revision, article, key = row["revision"], row["article_path"], row["sample_rank"]
            if key in cases:
                raise ValueError("Two reviews share a sample identifier")
            raw, checksum = source_bytes(root, archive, db, revision)
            if checksum != row["source"]["sha256"]:
                raise ValueError(f"The source digest differs for {revision}")
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", row["article_number"], 0, 0, 0):
                raise ValueError(f"The printed article differs for {revision}")
            article_lines = [{"path": path, "text": text} for path, text in sentences.items()
                             if path.startswith(article + "/") and not any(nodes[path][2:])]
            lines = {line["path"]: i for i, line in enumerate(article_lines, 1)}
            focuses = []
            for candidate in row["candidates"]:
                path = candidate["path"]
                start, stop = candidate["span"]
                if (path not in lines or sentences[path] != candidate["text"]
                        or not 0 <= start < stop <= len(sentences[path])
                        or sentences[path][start:stop] != candidate["quote"]):
                    raise ValueError(f"The focus line differs from official XML: {path}")
                focuses.append(lines[path])
            cases[key] = {"revision": revision, "article_path": article, "source_sha256": checksum,
                          "focus_lines": sorted(set(focuses)), "lines": article_lines}
    return cases


def message(case):
    return json.dumps({"候補の行": case["focus_lines"],
                       "原文": [[i, row["text"]] for i, row in enumerate(case["lines"], 1)]}, ensure_ascii=False)


def completion(port, model, input_case):
    user = message(input_case)
    payload = {**CONFIG, "model": model, "messages": [{"role": "system", "content": PROMPT},
                                                   {"role": "user", "content": user}]}
    returned = local_json(port, "/v1/chat/completions", payload)
    choice, = returned["choices"]
    if returned["model"] != model:
        raise ValueError("The local model alias changed during the audit")
    return {"content": choice["message"]["content"], "finish_reason": choice["finish_reason"],
            "usage": returned.get("usage", {}), "user_sha256": sha256(user.encode()).hexdigest()}


def validate_prediction(case, result):
    if result["finish_reason"] != "stop":
        return {"status": "incomplete-generation"}
    raw = result["content"]
    if isinstance(raw, str) and (fenced := re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", raw, re.S)):
        raw = fenced[1]
    def unique_keys(fields):
        items = dict(fields)
        if len(items) != len(fields):
            raise ValueError("duplicate key")
        return items
    try:
        parsed = json.loads(raw, object_pairs_hook=unique_keys)
    except (ValueError, TypeError):
        return {"status": "invalid-json"}
    if not isinstance(parsed, dict) or parsed.keys() != {"decision", "line", "quote"}:
        return {"status": "invalid-structure"}
    decision, line, quote = (parsed[name] for name in ("decision", "line", "quote"))
    if decision not in ("express", "distinct", "unresolved") or type(line) is not int or not isinstance(quote, str):
        return {"status": "invalid-structure"}
    if decision == "unresolved" and line == 0 and not quote:
        return {"status": "abstained", "decision": decision}
    if not 1 <= line <= len(case["lines"]) or not 4 <= len(quote) <= 40:
        return {"status": "invalid-evidence-bounds", "raw_decision": decision}
    source = case["lines"][line - 1]
    matches = [found.start() for found in re.finditer(rf"(?={re.escape(quote)})", source["text"])]
    if len(matches) != 1:
        return {"status": "ambiguous-quote" if matches else "quote-absent-from-cited-line", "raw_decision": decision}
    start, = matches
    return {"status": "grounded-hypothesis" if decision != "unresolved" else "abstained", "decision": decision,
            "evidence": {"line": line, "path": source["path"], "span": [start, start + len(quote)], "quote": quote}}


def score(cases, review, responses, rules):
    if not cases.keys() == review.keys() == responses.keys() == rules.keys():
        raise ValueError("Every held-out case needs a source article, reference label, model response and fixed rule")
    outcomes, status_counts, matrix, rule_matrix = {}, Counter(), {}, {}
    overlaps = 0
    for key, case in cases.items():
        if responses[key]["user_sha256"] != sha256(message(case).encode()).hexdigest():
            raise ValueError("Stored inference does not bind its source-only input")
        reference = LABELS[review[key]["class"]]
        model = validate_prediction(case, responses[key])
        actual = model.get("decision", "rejected")
        lines = {line["path"]: line["text"] for line in case["lines"]}
        for annotation in review[key]["anchors"]:
            start, stop = annotation["span"]
            if (annotation["path"] not in lines or not 0 <= start < stop <= len(lines[annotation["path"]])
                    or lines[annotation["path"]][start:stop] != annotation["quote"]):
                raise ValueError("The reference annotation span differs from independently retrieved source text")
        if "evidence" in model:
            evidence = model["evidence"]
            start, stop = evidence["span"]
            model["reference_anchor_overlap"] = any(annotation["path"] == evidence["path"]
                    and start < annotation["span"][1] and annotation["span"][0] < stop
                    for annotation in review[key]["anchors"])
            overlaps += model["reference_anchor_overlap"] and actual in ("express", "distinct")
        status_counts[model["status"]] += 1
        matrix.setdefault(reference, Counter())[actual] += 1
        rule = rules[key]
        rule_matrix.setdefault(reference, Counter())[rule["decision"]] += 1
        outcomes[key] = {"revision": case["revision"], "article_path": case["article_path"],
                         "source_sha256": case["source_sha256"], "reference_class": reference,
                         "existing_rule": rule, **model}
    matched = sum(c.get(k, 0) for k, c in matrix.items())
    usable = sum(c.get("express", 0) + c.get("distinct", 0) for c in matrix.values())
    true = sum(matrix.get(k, {}).get(k, 0) for k in ("express", "distinct"))
    tokens = {kind: sum(response.get("usage", {}).get(kind, 0) for response in responses.values())
              for kind in ("prompt_tokens", "completion_tokens")}
    return {"status": "unverified-local-model-triage", "cases": len(cases),
            "status_counts": dict(status_counts), "reference_by_model": {k: dict(v) for k, v in matrix.items()},
            "agreement_including_rejections_as_misses": {"matched": matched, "total": len(cases)},
            "always_unresolved_agreement": {"matched": sum(matrix.get("unresolved", {}).values()), "total": len(cases)},
            "existing_rule_comparison": {
                "express_cues": sorted(EXPRESS_CUES), "default_decision": "unresolved",
                "agreement": {"matched": sum(row.get(ref, 0) for ref, row in rule_matrix.items()), "total": len(cases)},
                "reference_by_rule": {ref: dict(row) for ref, row in rule_matrix.items()},
            },
            "token_counts": tokens,
            "nonabstained_grounded_hypotheses": {"matched": true, "total": usable}, "outcomes": outcomes,
            "nonabstained_quotes_overlapping_reference_anchor": {"overlaps": overlaps, "total": usable},
            "limitations": ["article-only wording and one independent annotator supply a narrow reference",
                            "exact substrings verify textual anchoring; semantic relevance of each quotation remains unreviewed",
                            "the fixed comparison maps existing screening cues to categories without a new legal inference",
                            "classification suggests review categories and does not establish a legal conflict or an interpretation",
                            "this small frozen sample does not support corpus-wide performance estimates"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/opposition-probability-review.json"))
    parser.add_argument("--screen", type=Path, default=Path("evidence/same-article-opposition.json"))
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runner", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--port", type=int, default=18093)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if len({path.resolve() for path in (args.sample, args.screen, args.cache, args.output)}) != 4:
        parser.error("sample, screen, cache and output must have distinct paths")
    sample = json.loads(args.sample.read_bytes())
    rules = frozen_rules(sample, args.screen.read_bytes())
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        cases = source_cases(args.data, db, sample)
    fixed = {"sample_sha256": digest(args.sample), "source_inputs_sha256": sha256(json_bytes(cases)).hexdigest(),
             "prompt": PROMPT, "generation": CONFIG}
    existing = json.loads(args.cache.read_bytes()) if args.cache.exists() else None
    if args.verify:
        if existing is None or any(existing["configuration"][k] != v for k, v in fixed.items()):
            raise ValueError("The stored inference cache does not bind this frozen source and prompt")
        cached = existing
    else:
        if not args.model or not args.runner:
            parser.error("live inference needs the model and runner files for the localhost process")
        properties = local_json(args.port, "/props")
        if (Path(properties["model_path"]).resolve() != args.model.resolve()
                or properties["model_alias"] != args.model.name):
            raise ValueError("The localhost process reports a different model path or alias")
        config = {**fixed, "model": args.model.name, "model_sha256": digest(args.model),
                  "runner_sha256": digest(args.runner), "total_context": properties["default_generation_settings"]["n_ctx"]}
        if existing is not None and existing["configuration"] != config:
            raise ValueError("Cannot continue the inference cache with a different run setup")
        cached = existing or {"configuration": config, "responses": {}}
        for key, case in cases.items():
            if key not in cached["responses"]:
                cached["responses"][key] = completion(args.port, config["model"], case)
                write_atomic(args.cache, json_bytes(cached))
                print(key[:12], cached["responses"][key]["finish_reason"], flush=True)
    result = score(cases, {row["sample_rank"]: row for row in sample["review"]}, cached["responses"], rules)
    output = json_bytes({**result, "inference_cache_sha256": digest(args.cache),
                         "sample_sha256": fixed["sample_sha256"], "screen_sha256": sample["screen_sha256"]})
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("The retained model assessment differs")
    else:
        write_atomic(args.output, output)
    print(result["reference_by_model"], result["status_counts"], flush=True)


if __name__ == "__main__":
    main()
