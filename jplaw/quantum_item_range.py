"""Verify a cited item range in an article with multiple paragraphs."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from .asof_probe import inspect_response
from .audit import independent
from .crossref_asof_audit import address_paths
from .enactments import house_document
from .history_lookup import cessation_at, date_candidates
from .history_text import read_history_body
from .source import API, api_law, fetch, json_bytes, write_atomic
from .history_source_absence_audit import ancestry, sha


SOURCE = "325AC0000000226"
TARGET = "411AC0000000176"
SOURCE_NUMBER = "昭和二十五年法律第二百二十六号"
TARGET_NUMBER = "平成十一年法律第百七十六号"
TARGET_TITLE = "国立研究開発法人量子科学技術研究開発機構法"
QUOTE = TARGET_NUMBER + "）第十六条第二号"
END = "から第七号まで"
ARTICLE = "16"
START, STOP = 2, 7
BASELINE = Path("data/history-backlog-source-frozen.json")
EVIDENCE = Path("evidence/quantum-item-range.json")
BASELINE_HASH = "4b7b886353dfb2627d680f36e8707463b25bf9f537a565360eb931032c190531"
HISTORY_HASH = "a7a83e9f7a3f8787658a60c948409ec55f3526ab847980a10b07830dad6f6fe1"
HOUSE_URL = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/21120230531038.htm"
HOUSE_HASH = "4f9902ce34b6bef35c44055bd41c0960561da959879eb0eba7e3fc5bd96ff031"
EDITIONS = (
    ("20160401_427AC0000000051", "2cab275427cbbd3194d75c52a3ab6eaee56019a7258d88647c1faa9be0debb64",
     ("2017-06-02",)),
    ("20190117_430AC1000000094", "b094b3bfd65ec2e33203cd8c0426d6b0f575143d10890a9825562ff5bc99663b",
     ("2019-05-17", "2019-10-01", "2020-04-01", "2020-10-01", "2021-02-23", "2021-04-01", "2022-04-01")),
    ("20220617_504AC0000000068", "05cd1b201a5ee0b07cfa482f1fd7774c7e1f911e75644763bfbfcd1331c019fe",
     ("2022-06-17", "2023-04-01", "2023-06-09", "2024-03-01")),
    ("20240401_505AC0000000038", "8d77313cd7ed5a0d2da9bd0567185af054e87cfed3ffc79397487785480f58e9",
     ("2024-04-01",)),
)
CONTROL_REVISION = "325AC0000000226_20240401_504AC0000000001"
PROSE = re.compile(
    r"/Law\[1\]/LawBody\[1\]/MainProvision\[1\](?:/(?:Part|Chapter|Section|Subsection|Division)\[\d+\])*"
    r"/Article\[\d+\]/Paragraph\[\d+\](?:/Item\[\d+\])?/(?:Item|Paragraph)Sentence\[1\]/Sentence\[\d+\]"
)
ALLOWED = {"ParagraphNum", "ParagraphSentence", "Item"}
CONTINUATIONS = (
    ("inclusive-item-range", re.compile(r"から第[一二三四五六七八九十百千]+号まで")),
    ("coordinated-items", re.compile(r"(?:、|又は|若しくは)第[一二三四五六七八九十百千]+号")),
    ("nested-item-label", re.compile(r"[イロハニホヘトチリヌルヲ]")),
    ("refers-to-stipulated-content", re.compile(r"に規定する")),
    ("refers-to-listed-content", re.compile(r"に掲げる")),
    ("connects-cited-content", re.compile(r"の")),
)


def range_projection(law, nodes, article, first, last):
    candidates = address_paths(nodes, (article, "", ""))
    if len(candidates) != 1 or not 1 <= first <= last:
        return {"status": "article-or-range-unresolved", "article_paths": candidates}
    article_path, = candidates
    element = law.find("." + article_path.removeprefix("/Law[1]"))
    if element is None or element.attrib.get("Num") != article:
        raise ValueError("The two XML traversals disagree on the cited article")

    paragraphs = []
    for ordinal, paragraph in enumerate(element.findall("Paragraph"), 1):
        path = f"{article_path}/Paragraph[{ordinal}]"
        raw_num = paragraph.attrib.get("Num", "")
        parsed = nodes[path]
        if parsed[:2] != ("Paragraph", raw_num):
            raise ValueError(f"Independent paragraph identity differs at {path}")
        items = []
        for i, item in enumerate(paragraph.findall("Item"), 1):
            item_path = f"{path}/Item[{i}]"
            item_number = item.attrib.get("Num", "")
            witness = nodes[item_path]
            if witness[:2] != ("Item", item_number):
                raise ValueError(f"Independent item identity differs at {item_path}")
            items.append({"number": item_number, "path": item_path, "flags": list(witness[2:])})
        paragraphs.append({"number": raw_num, "path": path, "flags": list(parsed[2:]), "items": items,
                           "direct_child_kinds": sorted({node.tag for node in paragraph})})

    wanted = [str(n) for n in range(first, last + 1)]
    item_paragraphs = [p for p in paragraphs if p["items"]]
    matching = [p for p in item_paragraphs if not any(p["flags"]) and all(
        sum(item["number"] == n and not any(item["flags"]) for item in p["items"]) == 1 for n in wanted)]
    context = {"article_path": article_path, "article_number": article, "range": [first, last],
               "paragraphs": paragraphs, "matching_paragraphs": [p["number"] for p in matching]}
    if len(matching) > 1:
        return {**context, "status": "multiple-paragraphs-contain-range"}
    if len(item_paragraphs) != 1 or len(matching) != 1:
        return {**context, "status": "unique-item-range-unverified"}
    if ([p["number"] for p in paragraphs] != [str(n) for n in range(1, len(paragraphs) + 1)]
            or any(any(p["flags"]) or set(p["direct_child_kinds"]) - ALLOWED for p in paragraphs)):
        return {**context, "status": "unsupported-paragraph-markup"}
    owner, = matching
    items = owner["items"]
    if ([i["number"] for i in items] != [str(n) for n in range(1, len(items) + 1)]
            or any(any(item["flags"]) for item in items)):
        return {**context, "status": "unsupported-item-numbering-or-markup"}
    selected = items[first - 1:last]
    for item in selected:
        if address_paths(nodes, (article, owner["number"], item["number"])) != [item["path"]]:
            raise ValueError(f"Independent XML item address is ambiguous: {item['path']}")
    status = "unique-multi-paragraph-item-range" if len(paragraphs) > 1 else "unique-single-paragraph-item-range"
    return {**context, "owner": owner["number"], "selected": selected, "status": status}


def validate_source_ref(ref, law, raw, nodes, sentences):
    start, end = ref["span"]
    path = ref["path"]
    text = sentences[path]
    lead = TARGET_TITLE + "（"
    if (law.findtext("LawNum") != SOURCE_NUMBER or sha(raw) != ref["source_sha256"]
            or not PROSE.fullmatch(path) or ref["address"] != [ARTICLE, "", str(START)]
            or ref["quote"] != QUOTE or not len(lead) <= start < end <= len(text)
            or text[start - len(lead):end + len(END)] != lead + QUOTE + END
            or not text[end + len(END):].startswith("に規定する業務")
            or nodes[path][0] != "Sentence"):
        raise ValueError("The pinned citation and the full item range differ from the source XML")
    ancestry(nodes, path)
    return {"revision": ref["revision"], "source_sha256": ref["source_sha256"], "path": path,
            "asof": ref["asof"], "baseline_span": ref["span"], "span": [start - len(lead), end + len(END)],
            "quote": lead + QUOTE + END, "sentence": text, "legal_applicability": "unverified"}


def read_source(root, revision, records):
    body = read_history_body(root, revision)
    if body is None:
        raise FileNotFoundError(f"Missing cited XML revision {revision}")
    _, raw = body
    law = api_law(raw, revision)
    metadata = ElementTree.fromstring(raw).find("revision_info")
    if (metadata.findtext("current_revision_status") not in {"CurrentEnforced", "PreviousEnforced"}
            or any(metadata.findtext("amendment_enforcement_date") != row["asof"] for row in records)):
        raise ValueError(f"The cited source date differs from its official XML revision {revision}")
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    references = [validate_source_ref(ref, law, raw, nodes, sentences) for ref in records]
    control = range_projection(law, nodes, "72_2", START, STOP) if revision == CONTROL_REVISION else None
    return references, control


def target_day(root, day, revision, expected, catalog, *, offline):
    path = root / "api/quantum-item-range" / f"{day}.xml"
    url = f"{API}/law_data/{TARGET}?asof={day}&response_format=xml"

    def validate(raw):
        if sha(raw) != expected or inspect_response(raw, TARGET) != revision:
            raise ValueError(f"The date-selected target body differs: {day}")
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(url, path, lambda downloaded: validate(downloaded.read_bytes()))
    raw = validate(path.read_bytes())
    selected = date_candidates(catalog, date.fromisoformat(day))["latest_dated_candidates"]
    if selected != [revision] or cessation_at(catalog, date.fromisoformat(day), selected):
        raise ValueError(f"Target date differs from the official revision catalogue: {day}")
    return raw, {"date": day, "revision": revision, "sha256": expected, "url": url,
                 "archive": str(path.relative_to(root))}


def enacted_change(root, new_target, *, offline):
    document, source = house_document(root, HOUSE_URL, expected=HOUSE_HASH, offline=offline, expanded_layout=True)
    anchors = ("DA00023", "DA00031", "DA00032", "DA00033", "DA00034")
    original = dict(document.paragraphs[document.at(anchor)] for anchor in anchors)
    if (original["DA00023"] != "第一条　この法律は、令和六年四月一日から施行する。ただし、附則第三条の規定は、公布の日から施行する。"
            or original["DA00031"] != f"第五条　{TARGET_TITLE}（{TARGET_NUMBER}）の一部を次のように改正する。"
            or original["DA00032"] != "第十六条に次の一項を加える。"
            or original["DA00033"] != "２　" + new_target["additional_paragraph_sentence"]
            or original["DA00034"] != "第十八条第一項及び第十九条第一項第二号中「第十六条」を「第十六条第一項」に改める。"):
        raise ValueError("The promulgated amendment does not identify the same added paragraph")
    return {"source": source, "issued_law": "令和五年法律第三十八号", "stated_effective_date": "2024-04-01",
            "paragraphs": original,
            "observation": "The amendment adds Paragraph 2 and makes two internal Article 16 references explicit. The separately archived Local Tax Act citation still omits the paragraph."}


def sample_patterns(root, citations, counts, *, limit=10):
    samples = {}
    for ref in citations:
        samples.setdefault(ref["quote"], ref)
    results = []
    for quote, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:limit]:
        sample = samples[quote]
        revision = sample["revision"]
        body = read_history_body(root, revision)
        if body is None:
            raise FileNotFoundError(f"Missing sampled source revision {revision}")
        raw = body[1]
        if sha(raw) != sample["source_sha256"]:
            raise ValueError(f"Sampled original XML differs: {revision}")
        api_law(raw, revision)
        _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
        start, end = sample["span"]
        path = sample["path"]
        text = sentences[path]
        if not 0 <= start < end <= len(text) or text[start:end] != quote:
            raise ValueError(f"Sampled citation span differs: {revision} {path}")
        ancestry(nodes, path)
        kind = next((kind for kind, pattern in CONTINUATIONS if pattern.match(text, end)), "other-continuation")
        results.append({"quote": quote, "citations_with_this_quote": count, "example": {
            "revision": revision, "source_sha256": sample["source_sha256"], "path": path, "span": [start, end],
            "next_40_characters": text[end:end + 40], "continuation": kind,
        }})
    return results


def review(root, baseline, *, offline):
    if sha(baseline) != BASELINE_HASH:
        raise ValueError("The input must be the pinned historical-source report")
    citations = [r for r in json.loads(baseline)["references"] if r["status"] == "paragraph-context-unresolved"]
    samples = Counter(row["quote"] for row in citations)
    selected = [r for r in citations if r["law_candidates"] == [TARGET]]
    if (len(citations), len(samples), len(selected)) != (2097, 74, 39) or any(
            not r["revision"].startswith(SOURCE + "_") for r in selected):
        raise ValueError("The complete pinned range cohort was not selected")
    source_groups = defaultdict(list)
    for row in selected:
        source_groups[row["revision"]].append(row)
    references, controls = [], []
    for revision, records in sorted(source_groups.items()):
        checked, control = read_source(root, revision, records)
        references.extend(checked)
        if control is not None:
            controls.append(control)
    control, = controls
    if (control["status"] != "multiple-paragraphs-contain-range"
            or control["matching_paragraphs"] != ["8", "10"]):
        raise ValueError("The genuine source-backed ambiguity control failed")

    history_path = root / "api" / "history" / f"{TARGET}.json"
    history_url = f"{API}/law_revisions/{TARGET}?response_format=json"
    if not history_path.exists():
        if offline:
            raise FileNotFoundError(history_path)
        fetch(history_url, history_path)
    history_raw = history_path.read_bytes()
    history = json.loads(history_raw)
    if sha(history_raw) != HISTORY_HASH or history["law_info"]["law_id"] != TARGET:
        raise ValueError("The official target catalogue is not the pinned inventory")

    dates, targets = [], {}
    expected = [(day, f"{TARGET}_{suffix}", digest) for suffix, digest, days in EDITIONS for day in days]
    with ThreadPoolExecutor(4) as pool:
        pending = [pool.submit(target_day, root, day, revision, digest, history["revisions"], offline=offline)
                   for day, revision, digest in expected]
        for task in pending:
            raw, record = task.result()
            revision = record["revision"]
            if revision not in targets:
                law = api_law(raw, revision)
                if law.findtext("LawNum") != TARGET_NUMBER:
                    raise ValueError(f"Unexpected target law number: {revision}")
                _, nodes, sentences = independent(raw)
                target = range_projection(law, nodes, ARTICLE, START, STOP)
                if target["status"] not in {"unique-single-paragraph-item-range", "unique-multi-paragraph-item-range"} or target["owner"] != "1":
                    raise ValueError(f"No uniquely bound item range in {revision}")
                paths = [f"{item['path']}/ItemSentence[1]/Sentence[1]" for item in target["selected"]]
                if any(not sentences.get(path) for path in paths):
                    raise ValueError(f"Target item wording unavailable in {revision}")
                targets[revision] = {**target, "sha256": record["sha256"],
                                     "item_openings": [{"path": p, "text": sentences[p]} for p in paths]}
                if len(target["paragraphs"]) == 2:
                    path = target["paragraphs"][1]["path"] + "/ParagraphSentence[1]/Sentence[1]"
                    targets[revision]["additional_paragraph_sentence"] = sentences[path]
            dates.append(record)
    by_day = {row["date"]: row["revision"] for row in dates}
    for row in references:
        row["target_revision"] = by_day[row["asof"]]
        target = targets[row["target_revision"]]
        row["inferred_address_range"] = [ARTICLE, target["owner"], str(START), str(STOP)]
        row["status"] = target["status"]
    statuses = Counter(row["status"] for row in references)
    if statuses != {"unique-single-paragraph-item-range": 38, "unique-multi-paragraph-item-range": 1}:
        raise ValueError("Unexpected paragraph-structure change in the reviewed editions")
    active_change = enacted_change(root, targets[by_day["2024-04-01"]], offline=offline)

    return {"baseline_sha256": BASELINE_HASH, "cohort_citations": len(citations),
            "cohort_distinct_quotes": len(samples),
            "leading_quote_examples": sample_patterns(root, citations, samples),
            "status_counts": {**statuses, "outside-exact-reviewed-range-cohort": len(citations) - len(references)},
            "target_catalogue": {"url": history_url, "sha256": HISTORY_HASH},
            "dated_responses": dates, "targets": targets, "references": references,
            "published_paragraph_addition": active_change,
            "negative_control": {**control, "revision": CONTROL_REVISION,
                                 "source_sha256": next(row["source_sha256"] for row in references if row["revision"] == CONTROL_REVISION),
                                 "purpose": "A genuine article where the same complete item range occurs in two active paragraphs"},
            "positive_legal_defects": 0, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    result = review(args.data, args.baseline.read_bytes(), offline=args.offline)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored item-range report differs from original-source replay")
    else:
        write_atomic(args.output, raw)
    print(result["status_counts"])


if __name__ == "__main__":
    main()
