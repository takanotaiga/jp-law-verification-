"""Verify the two explicitly named columns of a cross-law appendix-row citation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from .appendix_row_references import EVIDENCE as ROW_REPORT
from .asof_probe import inspect_response
from .audit import independent
from .cite import NUM, number
from .index import visible
from .numbered_appendix import MAIN, ROOT
from .source import API, api_law, fetch, json_bytes, write_atomic


SOURCE = "334M50400000002"
TARGET = "407CO0000000192"
SOURCE_NO = "昭和三十四年国家公安委員会規則第二号"
TARGET_NO = "平成七年政令第百九十二号"
EVIDENCE = Path("evidence/appendix-column-references.json")
REQUESTS = (
    ("source", SOURCE, "2019-03-31", "20120406_424M60400000005",
     "7cdeddd5a3caa6a7d520fcfedf92bbd4da1649639ca7d558f15b23d76c7d7b3a"),
    ("source", SOURCE, "2019-04-01", "20190401_431M60400000005",
     "45b0dd3c9f18895c2cb9a1f736bdb1d3b4b3e214d4f204993ad0bed612f17d11"),
    ("source", SOURCE, "2026-12-08", "20190401_431M60400000005",
     "45b0dd3c9f18895c2cb9a1f736bdb1d3b4b3e214d4f204993ad0bed612f17d11"),
    ("target", TARGET, "2019-04-01", "20000401_411CO0000000321",
     "f73947f0e86ae52bc49b229724120d0aa052c8c588abad6f0a114c5efef28758"),
    ("target", TARGET, "2020-06-06", "20000401_411CO0000000321",
     "f73947f0e86ae52bc49b229724120d0aa052c8c588abad6f0a114c5efef28758"),
    ("target", TARGET, "2020-06-07", "20200607_502CO0000000176",
     "959d22d822096b07658f8d7c3ca0a53dfd94080e2b772a1327996682c3419977"),
    ("target", TARGET, "2026-12-08", "20200607_502CO0000000176",
     "959d22d822096b07658f8d7c3ca0a53dfd94080e2b772a1327996682c3419977"),
)
SOURCE_GRAMMAR = re.compile(
    rf"（{TARGET_NO}）(?P<row_label>別表(?P<row>{NUM})の項)の"
    rf"第(?P<first>{NUM})欄(?P<join>又は)第(?P<second>{NUM})欄に掲げる物質"
)
SIBLING = "及び同表二の項又は三の項の第三欄又は第四欄に掲げる物質"
EXCEPTION = "（化学第三研究室の所掌に属するものを除く。）"
TABLE = ROOT + "AppdxTable[1]/TableStruct[1]/Table[1]"
TABLE_KINDS = {"Table", "TableRow", "TableColumn", "Sentence"}
HEADINGS = ("", "", "毒性物質", "原料物質")


def sha(raw):
    return sha256(raw).hexdigest()


def law_body(raw, revision):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in official XML")
    element = ElementTree.fromstring(raw)
    return element if element.tag == "Law" else api_law(raw, revision)


def source_projection(raw, revision, ref):
    law = law_body(raw, revision)
    path = ref["path"]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    para = path.rsplit("/ParagraphSentence", 1)[0]
    art = para.rsplit("/", 1)[0]
    text = sentences[path]
    matches = list(SOURCE_GRAMMAR.finditer(text))
    if (law.findtext("LawNum") != SOURCE_NO or not path.startswith(MAIN + "/")
            or nodes[art] != ("Article", "18", 0, 0, 0) or nodes[para] != ("Paragraph", "1", 0, 0, 0)
            or any(nodes[path][2:]) or len(matches) != 1):
        raise ValueError("The single operative Article 18(1) table selector is not verified")
    match, = matches
    if (list(match.span("row_label")) != ref["row_span"] or match["row_label"] != ref["row_quote"]
            or not text[match.end():].startswith(SIBLING) or EXCEPTION not in text[match.end():]):
        raise ValueError("The original row phrase or its surrounding legal clause differs")
    row = number(match["row"])
    columns = [int(number(match[k])) for k in ("first", "second")]
    if ref["number"] != [row] or len(set(columns)) != len(columns):
        raise ValueError("The cited row or the two distinct column ordinals do not match")
    return {"path": path, "printed_address": ["18", "1"], "text": text,
            "selector_span": list(match.span()), "selector_text": match[0], "row": row,
            "columns": columns, "connector": match["join"], "related_clause_text": SIBLING, "exception": EXCEPTION}


def target_projection(raw, revision, source):
    law = law_body(raw, revision)
    appendix, = law.findall("LawBody/AppdxTable")
    table, = appendix.findall("TableStruct/Table")
    _, nodes, sentences = independent(raw, extra_kinds=TABLE_KINDS)
    title, relation = appendix.findtext("AppdxTableTitle"), appendix.findtext("RelatedArticleNum")
    if (law.findtext("LawNum") != TARGET_NO or title != "別表" or relation != "（第一条、第三条関係）"
            or len(table) != 4 or nodes[TABLE][0] != "Table" or any(nodes[TABLE][2:])):
        raise ValueError("Expected the one unnumbered main appendix and its four physical rows")

    headers, row_labels, selected = [], [], []
    seen_row = None
    for i, row in enumerate(table, 1):
        if row.tag != "TableRow" or len(row) != 4:
            raise ValueError("Physical and logical columns must agree in all appendix rows")
        values = []
        for j, cell in enumerate(row, 1):
            path = f"{TABLE}/TableRow[{i}]/TableColumn[{j}]"
            if (cell.tag != "TableColumn" or not len(cell)
                    or any(key.lower() in {"rowspan", "colspan"} for key in cell.attrib)
                    or nodes[path][0] != "TableColumn" or any(nodes[path][2:])):
                raise ValueError(f"Spanning, hidden or unsupported logical column: {path}")
            value = []
            for ordinal, sentence in enumerate(cell, 1):
                sentence_path = f"{path}/Sentence[{ordinal}]"
                if (sentence.tag != "Sentence" or nodes[sentence_path][0] != "Sentence"
                        or any(nodes[sentence_path][2:]) or visible(sentence) != sentences[sentence_path]):
                    raise ValueError(f"Independent sentence path or text differs: {sentence_path}")
                value.append(sentences[sentence_path])
            values.append((path, value))
        first = "".join(values[0][1]).strip()
        if i == 1:
            headers = [{"logical_column": j, "path": path, "label": "".join(parts).strip()}
                       for j, (path, parts) in enumerate(values, 1)]
            if tuple(h["label"] for h in headers) != HEADINGS:
                raise ValueError("The original four column headings differ")
            continue
        if not re.fullmatch(NUM, first) or number(first) != str(i - 1):
            raise ValueError("The appendix does not contain distinct sequential printed row labels")
        row_labels.append(first)
        if number(first) == source["row"]:
            seen_row = i
            for j in source["columns"]:
                if not 1 <= j <= len(values):
                    raise ValueError("The source names an unavailable logical column")
                path, parts = values[j - 1]
                if not all(value.strip() for value in parts):
                    raise ValueError(f"The alternative column has an empty sentence: {path}")
                selected.append({"logical_column": j, "physical_column": j, "header": headers[j - 1]["label"],
                                 "path": path, "sentence_count": len(parts), "sentences_sha256": sha(json_bytes(parts))})
    if seen_row is None:
        raise ValueError("The source row label has no active XML target")
    return {"appendix_title": title, "related_article_label": relation, "table_path": TABLE,
            "physical_rows": len(table), "printed_row_labels": row_labels, "headers": headers,
            "cited_row": {"printed_number": row_labels[seen_row - 2], "physical_row": seen_row,
                          "path": f"{TABLE}/TableRow[{seen_row}]"},
            "alternative_columns": selected}


def official_response(data, spec, *, offline):
    role, law, day, suffix, expected = spec
    revision = f"{law}_{suffix}"
    url = f"{API}/law_data/{law}?asof={day}&response_format=xml"
    path = data / "api" / "appendix-column-case" / f"{role}-{day}.xml"

    def validate(raw):
        if sha(raw) != expected or inspect_response(raw, law) != revision:
            raise ValueError(f"Unexpected date-selected original: {role} {day}")
        return raw

    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(url, path, lambda p: validate(p.read_bytes()))
    return validate(path.read_bytes()), {"role": role, "date": day, "revision": revision,
                                         "url": url, "sha256": expected, "archive": str(path.relative_to(data))}


def evaluate(data, parent_raw, *, offline):
    parent = json.loads(parent_raw)
    ref, = [r for r in parent["references"] if r["status"] == "printed-row-match-cited-column-unverified"]
    members = {}
    with ZipFile(data / "bulk.zip") as bundle:
        for revision, expected in ((ref["revision"], ref["source_sha256"]), (ref["target_revision"], ref["target_sha256"])):
            path = f"{revision}/{revision}.xml"
            raw = bundle.read(path)
            if sha(raw) != expected:
                raise ValueError("Unexpected pinned bulk law member")
            members[revision] = raw
    source = source_projection(members[ref["revision"]], ref["revision"], ref)
    target = target_projection(members[ref["target_revision"]], ref["target_revision"], source)
    if target["cited_row"]["path"] != ref["row"]["path"]:
        raise ValueError("The independently bound row differs from the earlier row-only review")

    responses, by_date = [], {}
    for spec in REQUESTS:
        raw, receipt = official_response(data, spec, offline=offline)
        role, day, revision = (receipt[k] for k in ("role", "date", "revision"))
        observed = source_projection(raw, revision, ref) if role == "source" else target_projection(raw, revision, source)
        if role == "source" and observed != source:
            raise ValueError("The source selector differs within the documented dated samples")
        if role == "target":
            by_date[day] = observed
        responses.append({**receipt, "projection_sha256": sha(json_bytes(observed))})
    past, before, reform, snapshot = (by_date[day] for day in ("2019-04-01", "2020-06-06", "2020-06-07", "2026-12-08"))
    if not (past == before and reform == snapshot == target):
        raise ValueError("Expected the official date-selection pair around the 2020 edition change")
    for key in ("headers", "printed_row_labels", "cited_row"):
        if past[key] != reform[key]:
            raise ValueError("The cited row or column layout differs across the two editions")
    differences = []
    for old, new in zip(past["alternative_columns"], reform["alternative_columns"], strict=True):
        differences.append({"logical_column": old["logical_column"], "old_sentences": old["sentence_count"],
                            "new_sentences": new["sentence_count"],
                            "projected_words_or_sentence_structure_changed": old["sentences_sha256"] != new["sentences_sha256"]})
    return {"parent_row_report_sha256": sha(parent_raw), "official_asof_responses": responses,
            "source": {"revision": ref["revision"], "bulk_member_sha256": ref["source_sha256"], **source},
            "target_frozen": {"revision": ref["target_revision"], "bulk_member_sha256": ref["target_sha256"], **target},
            "target_at_citing_revision_date": {"date": "2019-04-01", **past},
            "edition_comparison": {"prior_date": "2020-06-06", "later_date": "2020-06-07",
                                   "unchanged_row_and_column_layout": True, "changes": differences},
            "scope": "Two grammatically alternative named columns of one row in each official observed edition",
            "target_payload_recording": "Columns preserve paths, sentence counts and hashes of exact projected sentence arrays",
            "legal_applicability": "unverified", "positive_legal_defects": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--parent-report", type=Path, default=ROW_REPORT)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, args.parent_report.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored column reference differs from the official source replay")
    else:
        write_atomic(args.output, raw)
    print(len(report["target_frozen"]["alternative_columns"]), "alternative logical columns across two editions")


if __name__ == "__main__":
    main()
