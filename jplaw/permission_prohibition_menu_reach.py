"""Replay the evidence availability of a structurally connected witness menu."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from .addressed_opposition import OPENERS, option_matches, snippets
from .permission_prohibition_annotations import verify as verify_annotations
from .permission_prohibition_menu_pilot import PREFIX, SIDES, cases_from_xml, supports
from .source import json_bytes, write_atomic


PARAGRAPH_WITNESS = re.compile(r"(.+/Paragraph\[[0-9]+\])/ParagraphSentence\[[0-9]+\]/Sentence\[[0-9]+\]")
CHILD_SENTENCE = re.compile(r"(Item\[[0-9]+\])/ItemSentence\[[0-9]+\]/Sentence\[[0-9]+\]")
ENUMERATION = re.compile(r"次の各号(?:のいずれかに該当する|に掲げる)(?:場合|とき)")
CONDITION_END = re.compile(r"(?:場合|とき)[。．]?\s*\Z")
DESIGN = {
    "qualifiers": "One source option each from the permission and prohibition witness, optionally connected to direct enumerated child items.",
    "relation": "A separate option from the union of both menus. It may reuse a selected qualifier option with sufficient overlap.",
    "attachment": "A top-level explicit following-items case cue must precede the witness marker in its paragraph sentence. Attach all active direct item sentences only if at least two child items have condition-shaped endings. Nested items and neighboring paragraphs are excluded.",
    "reach_proxy": "One overlap per reviewed side qualifier and one separate relationship overlap. The threshold is four code points or the whole shorter reviewed anchor.",
}


def enumeration_cue(text, stop):
    marks, stack = [], []
    for offset, char in enumerate(text[:stop]):
        if char in OPENERS:
            stack.append(OPENERS[char])
        elif stack and char == stack[-1]:
            stack.pop()
        elif not stack:
            match = ENUMERATION.match(text, offset, stop)
            if match:
                marks.append(match)
    if not stack and len(marks) == 1:
        match, = marks
        return {"span": list(match.span()), "quote": match[0]}
    return None


def connected_children(witness, lines):
    path = witness["path"]
    paragraph = PARAGRAPH_WITNESS.fullmatch(path)
    if not paragraph:
        return None
    marker_start = witness["marker_span"][0]
    cue = enumeration_cue(lines[path], marker_start)
    if not cue:
        return None
    parent = paragraph[1] + "/"
    groups = {}
    for candidate, text in lines.items():
        if candidate.startswith(parent):
            item = CHILD_SENTENCE.fullmatch(candidate[len(parent):])
            if item:
                groups.setdefault(item[1], []).append((candidate, text))
    if len(groups) < 2 or not all(CONDITION_END.search(sentences[-1][1]) for sentences in groups.values()):
        return None
    return {"parent": paragraph[1], "witness_path": path, "cue": cue,
            "items": [{"path": parent + item, "sentences": [sentence for sentence, _ in sentences]}
                      for item, sentences in groups.items()]}


def source_menu(case):
    additions, attachments = [], {}
    for side in SIDES:
        attachment = connected_children(case["witnesses"][side], case["lines"])
        if not attachment:
            continue
        attachments[side] = attachment
        offset = sum(piece["side"] == side for piece in case["pieces"])
        for item in attachment["items"]:
            for path in item["sentences"]:
                line = case["lines"][path]
                for start, end in snippets(line):
                    offset += 1
                    additions.append({"id": f"{PREFIX[side]}{offset:03d}", "side": side, "path": path,
                                      "span": [start, end], "quote": line[start:end]})
    pieces = case["pieces"] + additions
    return {key: case[key] for key in ("source", "article", "edition")} | {
        "attachments": attachments, "original": case["pieces"], "added": additions,
        "relationship_ids": [piece["id"] for piece in pieces],
    }


def first_match(pieces, anchors):
    return next((piece["id"] for piece in pieces if any(option_matches(piece, anchor) for anchor in anchors)), None)


def selection(pieces, review):
    answer = {side: first_match([piece for piece in pieces if piece["side"] == side], review[side]["anchors"][1:])
              for side in SIDES}
    answer["relation"] = first_match(pieces, review["relationship_anchors"])
    return answer if all(answer.values()) else None


def measure(cases, menus, reviews):
    if not cases.keys() == menus.keys() == reviews.keys():
        raise ValueError("Menu and reviews must bind to exactly the original six cases")
    stages = ("original_two_slots", "separate_relation_slot", "relation_and_connected_children")
    counts = dict.fromkeys(stages, 0)
    outcomes = {}
    for key, case in cases.items():
        review, menu = reviews[key], menus[key]
        p, b = [[piece for piece in case["pieces"] if piece["side"] == side] for side in SIDES]
        before = next(([a["id"], z["id"]] for a in p for z in b if supports([a, z], review)), None)
        separate = selection(case["pieces"], review)
        attached = selection(case["pieces"] + menu["added"], review)
        if (before and not separate) or (separate and not attached):
            raise ValueError("A candidate expansion unexpectedly reduced reach")
        results = dict(zip(stages, (before, separate, attached), strict=True))
        for stage, result in results.items():
            counts[stage] += result is not None
        outcomes[key] = {**results, "revision": case["edition"], "article_path": case["article"],
                         "connected_items": sum(len(side["items"]) for side in menu["attachments"].values())}
    return {"cases": len(cases), "reachable_cases": counts, "outcomes": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "score"))
    for name, default in {
        "bulk": "data/bulk.zip", "sample": "evidence/permission-prohibition-diagnostic-sample.json",
        "prior_protocol": "evidence/permission-prohibition-menu-pilot-protocol.json",
        "prior_report": "evidence/permission-prohibition-menu-pilot-report.json",
        "menu": "evidence/permission-prohibition-menu-reach-source.json",
        "report": "evidence/permission-prohibition-menu-reach-report.json",
    }.items():
        parser.add_argument(f"--{name.replace('_', '-')}", default=Path(default), type=Path)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if (args.mode == "score") != bool(args.annotations) or (args.verify and args.mode != "score"):
        parser.error("annotations are required for scoring and excluded from source menu generation")
    paths = [args.bulk, args.sample, args.prior_protocol, args.prior_report, args.menu, args.report]
    if args.annotations:
        paths.append(args.annotations)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("retain distinct paths for original inputs, the source menu and the score")
    sample_raw = args.sample.read_bytes()
    cases = cases_from_xml(args.bulk, json.loads(sample_raw))
    prior_raw = args.prior_protocol.read_bytes()
    prior = json.loads(prior_raw)
    if (prior["sample_sha256"] != sha256(sample_raw).hexdigest()
            or prior["raw_source_inputs_sha256"] != sha256(json_bytes(cases)).hexdigest()):
        raise ValueError("Expanded choices require unchanged cases and exact first-menu inputs")
    menus = {key: source_menu(case) for key, case in cases.items()}
    frozen = json_bytes({"previous_protocol_sha256": sha256(prior_raw).hexdigest(), "design": DESIGN, "menus": menus})
    if args.mode == "freeze":
        if args.menu.exists() and args.menu.read_bytes() != frozen:
            raise ValueError("The retained source-only menu differs")
        write_atomic(args.menu, frozen)
        print(f"{len(menus)} frozen source menus, {sum(len(menu['attachments']) for menu in menus.values())} attached sides")
        return
    if args.menu.read_bytes() != frozen:
        raise ValueError("Source menu replay differs from the frozen menus")
    annotation_raw, old_raw = args.annotations.read_bytes(), args.prior_report.read_bytes()
    annotations, old = json.loads(annotation_raw), json.loads(old_raw)
    checked = verify_annotations(args.bulk, sample_raw, annotations)
    if (old["protocol_sha256"] != sha256(prior_raw).hexdigest()
            or old["annotation_sha256"] != sha256(annotation_raw).hexdigest()):
        raise ValueError("Prior score used different menus or reviews")
    result = measure(cases, menus, annotations["reviews"])
    if result["reachable_cases"]["original_two_slots"] != old["oracle_cases_with_both_scope_anchors"]:
        raise ValueError("The original menu availability estimate did not reproduce")
    result.update({"source_menu_sha256": sha256(frozen).hexdigest(), "validated_annotations": checked,
                   "previous_report_sha256": sha256(old_raw).hexdigest(), "annotation_sha256": sha256(annotation_raw).hexdigest(),
                   "scope": "Retrospective enumeration of selectable evidence against six previously reviewed examples, without model inference."})
    output = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != output:
            raise ValueError("Evidence-reach report differs from replay")
    else:
        write_atomic(args.report, output)
    print(result["reachable_cases"])


if __name__ == "__main__":
    main()
