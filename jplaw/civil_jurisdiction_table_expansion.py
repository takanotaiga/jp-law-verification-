"""Replay the nine numbered-table resolutions in the expanded history census."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from .asof_probe import read_asof_body
from .audit import independent
from .civil_jurisdiction_table_publication import (
    ADDRESS, INVESTMENT, LAW, TABLE_NODES, house_publication, source_span, subitem_rows, xml_projection,
)
from .enactments import house_document
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .source import API, api_law, json_bytes, write_atomic


LAYOUT_ACT = "360AC0000000043"
ARTICLE_FIVE = "/Law[1]/LawBody[1]/MainProvision[1]/Part[1]/Chapter[2]/Section[2]/Article[2]"
TABLE_FIVE = ARTICLE_FIVE + "/Paragraph[1]/TableStruct[1]/Table[1]"
HOUSE_1996 = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13619960626109.htm"
HOUSE_2005 = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm"
LAYOUT_ORIGINAL = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10219850531043.htm"
LAYOUT_CITATION_CHANGE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13619960626110.htm"
LAYOUT_MINISTRY_CHANGE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h146160.htm"
SEQUENCE = re.compile("及び(第五条第八号(ハ))の規定は、投資法人について準用する。")
EXACT_SELECTION = "exact-revision-from-history"
ASOF_SELECTION = "as-of-api"


def layout_act_publications(root, *, offline):
    original, original_source = house_document(
        root, LAYOUT_ORIGINAL, expected="479a8650045c145ab2284473562258df0c51eba7144da92a91fe22be175160a5",
        offline=offline, expanded_layout=True,
    )
    citation, citation_source = house_document(
        root, LAYOUT_CITATION_CHANGE, expected="95498258c5dd25a0d92aacd20792803cc91471d866a0f0ba99d8fe6f0a450dfa",
        offline=offline, expanded_layout=True,
    )
    ministry, ministry_source = house_document(
        root, LAYOUT_MINISTRY_CHANGE, expected="48f3cf20c8e8aa1623891db920990f143333d51103fd17e133c9ca9e4c08f2f0",
        offline=offline, expanded_layout=True,
    )
    original_text = original.paragraphs[original.at("CA00192")][1]
    lead, edit = citation.section("CA00301", "CB00303")
    ministry_lead = "第九百六十六条　半導体集積回路の回路配置に関する法律（昭和六十年法律第四十三号）の一部を次のように改正する。"
    ministry_position, = [i for i, (_, text) in enumerate(ministry.paragraphs) if text == ministry_lead]
    ministry_edit = ministry.paragraphs[ministry_position + 1][1]
    old_citation = "民事訴訟法（明治二十三年法律第二十九号）第八条"
    new_citation = "民事訴訟法（平成八年法律第百九号）第五条第四号"
    if (not lead[1].startswith("第四十六条　半導体集積回路の回路配置に関する法律（昭和六十年法律第四十三号）")
            or edit[1] != f"第四十七条中「{old_citation}」を「{new_citation}」に改める。"
            or not ministry_edit.startswith("本則中") or "「通商産業省の」を「経済産業省の」に" not in ministry_edit
            or not original_text.startswith("第四十七条　") or old_citation not in original_text or "通商産業省の" not in original_text):
        raise ValueError("The reviewed Article 47 enactment and two exact amendments do not correspond")
    reconstructed = original_text.partition("　")[2].replace(old_citation, new_citation).replace("通商産業省の", "経済産業省の")
    return {"original": {"source": original_source, "anchor": "CA00192", "text": original_text},
            "citation_amendment": {"source": citation_source, "article_lead": lead, "directive": edit},
            "ministry_amendment": {"source": ministry_source, "article_lead": ministry_lead, "directive": ministry_edit},
            "reconstructed_article_47": reconstructed}


def publications(root, *, offline):
    art3_3 = house_publication(root, offline=offline)
    document, metadata = house_document(
        root, HOUSE_1996, expected="ff197f6b423e144c34742f58c37e674f503ef2972c6b64246f86d76ab4296102",
        offline=offline, expanded_layout=True,
    )
    start = document.at("CA00021")
    table = document.paragraph_cells[start + 1][0]
    cells = {coord[1:]: text for (_, text), coord in zip(document.paragraphs, document.paragraph_cells, strict=True)
             if coord and coord[0] == table}
    lead = document.paragraphs[start][1].partition("　")
    if (lead[0] != "第五条" or not cells[4, 1].startswith("四　") or not cells[8, 1].startswith("八　")
            or not cells[13, 1].startswith("九　")):
        raise ValueError("The printed Article 5 does not bind the numbered parent items")
    art5 = {"source": metadata, "anchor": "CA00021", "lead": lead[2],
            "item_4": [cells[4, i] for i in (1, 2)], "item_8": [cells[8, i] for i in (1, 2)],
            "item_8_subitems": subitem_rows([cells[i, 1] for i in range(9, 13)])}
    document, metadata = house_document(
        root, HOUSE_2005, expected="1418e20943c72fe9b1965319cb980cdd7097466b7e50c0e1c6334ef59289382b",
        offline=offline, expanded_layout=True,
    )
    anchor, wording = document.paragraphs[document.at("CA04864")]
    if wording != ("第百八十五条　民事訴訟法（平成八年法律第百九号）第五条第八号ハの規定は、投資法人について準用する。"
                   "この場合において、同号ハ中「発起人」とあるのは、「設立企画人」と読み替えるものとする。"):
        raise ValueError("The 2005 Article 185 wording does not bind the expected Civil Procedure Act leaf")
    investment = wording.partition("　")[2].replace("（平成八年法律第百九号）", "（平成八年法律第百九号）第三条の三第七号ハ及び")
    investment = investment.replace("同号ハ", "これらの規定")
    return {"article_3_3": art3_3, "article_5": art5,
            "investment_article_185_before_2011": {"source": metadata, "anchor": anchor, "text": wording},
            "reconstructed_investment_article_185": investment, "layout_act_article_47": layout_act_publications(root, offline=offline)}


def article_five(raw, revision, publication):
    _, nodes, sentences = independent(raw, extra_kinds=TABLE_NODES)
    law = api_law(raw, revision)
    article, = [a for a in law.find("LawBody/MainProvision").iter("Article") if a.get("Num") == "5"]
    if (nodes.get(ARTICLE_FIVE) != ("Article", "5", 0, 0, 0)
            or nodes.get(ARTICLE_FIVE + "/Paragraph[1]") != ("Paragraph", "1", 0, 0, 0)
            or sentences[ARTICLE_FIVE + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"] != publication["lead"]):
        raise ValueError("Article 5 is not the active numbered article in the printed context")
    table, = article.findall("Paragraph/TableStruct/Table")
    rows = list(table)

    def cell(row, column, sentence=1, rowspan="1"):
        col = rows[row - 1][column - 1]
        element = col[sentence - 1]
        path = f"{TABLE_FIVE}/TableRow[{row}]/TableColumn[{column}]/Sentence[{sentence}]"
        if (rows[row - 1].tag != "TableRow" or col.tag != "TableColumn" or element.tag != "Sentence"
                or nodes[path][0] != "Sentence" or any(nodes[path][2:]) or col.get("rowspan", "1") != rowspan
                or col.get("colspan", "1") != "1" or sentences[path] != "".join(element.itertext())):
            raise ValueError(f"Unexpected or non-active Article 5 cell at {path}")
        return {"path": path, "text": sentences[path]}

    if len(rows) == 15 and len(rows[3]) == len(rows[7]) == 3 and len(rows[7][0]) == 5:
        layout = "subitems-in-cell"
        item4 = [cell(4, 1), cell(4, 3)]
        item8 = [cell(8, 1), cell(8, 3)]
        subitems = [cell(8, 1, i) for i in range(2, 6)]
        spacers = [cell(4, 2), cell(8, 2)]
        next_item = cell(9, 1)
    elif len(rows) == 19 and [len(r) for r in rows[7:12]] == [2, 2, 1, 1, 1] and len(rows[3]) == 2:
        layout = "subitems-in-rows"
        item4 = [cell(4, 1), cell(4, 2)]
        item8 = [cell(8, 1), cell(8, 2)]
        subitems = [cell(i, 1) for i in range(9, 13)]
        spacers = [cell(9, 2, rowspan="4")]
        next_item = cell(13, 1)
    else:
        raise ValueError("Unrecognized Article 5 table layout")
    if (any(blank["text"].strip() for blank in spacers) or not next_item["text"].startswith("九　")
            or [value["text"] for value in item4] != publication["item_4"]
            or [value["text"] for value in item8] != publication["item_8"]):
        raise ValueError("Article 5 printed parent or condition differs from the publication")
    for cell_value, parsed, printed in zip(subitems, subitem_rows([s["text"] for s in subitems]),
                                          publication["item_8_subitems"], strict=True):
        cell_value.update(label=parsed["label"], publication_text=printed["printed"])
        if (cell_value["text"] != cell_value["publication_text"]
                and not (parsed["label"] == "ロ" and printed["printed"].replace("財団から役員", "財団からの役員", 1)
                         == parsed["printed"] and "財団から役員" in printed["printed"])):
            raise ValueError("Article 5 subitem diverges unexpectedly from the published wording")
    return {"layout": layout, "rows": len(rows), "item_4": item4, "item_8": item8, "item_8_subitems": subitems}


def source_addresses(text, reference):
    if reference["address"] == ADDRESS:
        primary = source_span(text, reference)
        chained = SEQUENCE.match(text, primary["span"][1])
        if chained is None or chained.end() != len(text):
            raise ValueError("Article 185 lost the coordinated Article 5 No. 8 ハ citation")
        return [{**primary, "address": ["3_3", "7", "ハ"]},
                {"address": ["5", "8", "ハ"], "span": list(chained.span(1)), "quote": chained[1],
                 "suffix": chained[2], "suffix_span": list(chained.span(2))}]
    if (reference["address"] != ["5", "", "4"] or reference["quote"] != "平成八年法律第百九号）第五条第四号"
            or text[reference["span"][1]:] != "の財産の所在地とみなす。"):
        raise ValueError("Article 47 lost the explicit Article 5 No. 4 reference")
    return [{"address": ["5", "4"], "span": reference["span"], "quote": reference["quote"]}]


def target_response(root, group, *, offline):
    if group["selection"] == ASOF_SELECTION:
        raw, revision, url = read_asof_body(root, LAW, date.fromisoformat(group["date"]), offline=offline)
    elif group["selection"] == EXACT_SELECTION and group["date"] < "2017-04-01":
        revision = group["revision"]
        _, raw = read_history_body(root, revision)
        api_law(raw, revision)
        url = f"{API}/law_data/{revision}?response_format=xml"
    else:
        raise ValueError("Unexpected as-of or pre-API target selection method")
    if (revision, url, sha256(raw).hexdigest()) != (group["revision"], group["url"], group["sha256"]):
        raise ValueError("Target API response differs from the census receipt")
    return raw


def evaluate(root, census, *, offline):
    document = json.loads(census)
    selected = [row for row in document["references"] if row["status"] == "numbered-table-row"]
    source_owners = {(INVESTMENT, tuple(ADDRESS)): "185", (LAYOUT_ACT, ("5", "", "4")): "47"}
    if (document["statuses"]["numbered-table-row"] != len(selected)
            or Counter(row["source"]["revision"].split("_")[0] for row in selected) != {INVESTMENT: 6, LAYOUT_ACT: 3}):
        raise ValueError("Expanded numbered-table census differs from the complete nine-row scope")
    groups = {(g["law"], g["date"]): g for g in document["target_groups"]}
    printed = publications(root, offline=offline)
    verify_source_spans(root, [row["source"] for row in selected], explicit_addresses=True)
    editions, observations = {}, []
    for row in selected:
        ref = row["source"]
        source_law = ref["revision"].split("_")[0]
        owner = source_owners[source_law, tuple(ref["address"])]
        archive, raw = read_history_body(root, ref["revision"])
        _, nodes, sentences = independent(raw)
        text = sentences[ref["path"]]
        if nodes.get(ref["path"].rsplit("/", 3)[0]) != ("Article", owner, 0, 0, 0) or ref["law_candidates"] != [LAW]:
            raise ValueError("Unexpected source law, active article, or named target")
        group = groups[LAW, ref["asof"]]
        if group["revision"] != row["target_revision"]:
            raise ValueError("Census revision does not bind the date-specific receipt")
        target = target_response(root, group, offline=offline)
        revision = group["revision"]
        art5 = article_five(target, revision, printed["article_5"])
        edition = editions.setdefault(revision, {"revision": revision, "article_5": art5})
        if edition["article_5"] != art5:
            raise ValueError("One revision has inconsistent Article 5 observations")
        cites = source_addresses(text, ref)
        context = {}
        if owner == "185":
            second = ref["path"].removesuffix("Sentence[1]") + "Sentence[2]"
            companion = sentences[second]
            if text + companion != printed["reconstructed_investment_article_185"]:
                raise ValueError("Article 185 differs from the two enacted sources of its complete text")
            context["source_companion_sentence"] = {"path": second, "text": companion}
            art3_3 = xml_projection(target, revision, printed["article_3_3"])
            if edition.setdefault("article_3_3", art3_3) != art3_3:
                raise ValueError("One revision has inconsistent Article 3-3 observations")
            parent = art3_3["item_7_parent"]
            target_3_3, = [sub for sub in art3_3["item_7_subitems"] if sub["label"] == "ハ"]
            target_5, = [sub for sub in art5["item_8_subitems"] if sub["label"] == "ハ"]
            targets = [{"path": target_3_3["path"], "text": target_3_3["printed"]}, target_5]
        else:
            if text != printed["layout_act_article_47"]["reconstructed_article_47"]:
                raise ValueError("Article 47 differs from its original after applying both exact amendments")
            parent = art5["item_4"][0]
            targets = [parent]
        if (parent["path"], parent["text"]) != (row["row"]["label_path"], row["row"]["text"]):
            raise ValueError("The independent target disagrees with the generic numbered row projection")
        observations.append({"reference": ref, "source_article": owner, "source_sentence": text,
                             "source_archive": archive.relative_to(root).as_posix(), "target_revision": revision,
                             "target_receipt": {key: group[key] for key in ("date", "sha256", "url", "selection")},
                             "citations": [{**cite, "target": value} for cite, value in zip(cites, targets, strict=True)],
                             "legal_applicability": "unverified", **context})
    if len({(ref["revision"], ref["path"], tuple(ref["span"])) for ref in (o["reference"] for o in observations)}) != len(selected):
        raise ValueError("The expanded census has duplicate source spans")
    return {"census_sha256": sha256(census).hexdigest(), "publications": printed, "target_editions": list(editions.values()),
            "observations": observations, "address_bindings": sum(len(obs["citations"]) for obs in observations),
            "legal_applicability": "unverified", "method": "independent publication and XML replay",
            "limits": ["Article 185 contributes two address observations per census hit, as its sentence cites both leaves.",
                       "Article 185 expressly reads 発起人 as 設立企画人 in both referenced provisions. Article 47 deems the ministry location to be the property location for the rights in its sentence.",
                       "Article 5 scope covers No. 4, No. 8 and its ordered labels. Its neighboring ロ wording differs by の; the official publication and XML readings are retained without attributing the change.",
                       "Eight receipts are date endpoint responses. The 2016 selection is an exact archived revision and inherits the earlier census selection basis.",
                       "The observations establish citation addresses and printed text, without encoding case-specific applicability."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--census", type=Path, default=Path("data/history-source-new-unqualified-census.json"))
    parser.add_argument("--output", type=Path, default=Path("evidence/civil-jurisdiction-table-expansion.json"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.output.resolve() == args.census.resolve():
        parser.error("Use a different path for the source census and report")
    report = evaluate(args.data, args.census.read_bytes(), offline=args.offline)
    result = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != result:
            raise ValueError("The nine-row authority replay differs from retained evidence")
    else:
        write_atomic(args.output, result)
    print(len(report["observations"]), "census rows,", report["address_bindings"], "citations in",
          len(report["target_editions"]), "target revisions")


if __name__ == "__main__":
    main()
