"""Distinguish annex amendments from main-text operations in House publications."""
import re
from hashlib import sha256

from .amendment_graph import printed
from .cite import ERA, NUM, number
from .ndl_history import law_number_key
from .source import json_bytes


TABLE = r"(?:別表|同表)"
ROW = rf"{TABLE}[^。□（）]+（{ERA}(?:元|{NUM})年(?:法律|政令)第{NUM}号）の項"
INLINE_EDIT = r"(?:□を□に(?:改める?)?|□を削[りる]|□の下に□を(?:加える?)?)"
ROW_EDIT = rf"(?:{ROW}中{INLINE_EDIT}|{ROW}を(?:削[りる]|次のように改める)|{TABLE}に次のように加える)"
ANNEX_COMMAND = re.compile(rf"{ROW_EDIT}(?:、(?:{ROW_EDIT}|{INLINE_EDIT}))*。")
TABLE_PAYLOAD = re.compile(r"次のように(?:改める|加える)。$")
SIGNATURE = re.compile(r"^（.+大臣署名）$")
TARGET_ARTICLE = re.compile(rf"第({NUM})条")
CARRIER_NOTE = re.compile(
    r"附則一一条の二・一一条の三による改正・註この一部改正規定は、"
    r"平成一四年一二月一三日号外法律一五二号一八条により一部改正及び追加された〕$"
)


def without_quotes(text):
    depth = 0
    out = []
    for char in text:
        if char == "「":
            if depth == 0:
                out.append("□")
            depth += 1
        elif char == "」":
            depth -= 1
            if depth < 0:
                raise ValueError("Unbalanced amendment quotations")
        elif depth == 0:
            out.append(char)
    if depth:
        raise ValueError("Unbalanced amendment quotations")
    return "".join(out)


def annex_projection(document, start, body, watched):
    """Project independently delimited table payloads away from main-text locations."""
    position = document.at(start) + 1
    actual = [(a, printed(t)) for a, t in document.paragraphs[position:position + len(body)]]
    if actual != body:
        raise ValueError("Annex review must bind every paragraph to a contiguous official block")
    live, annexes = [], []
    command = None
    for n, (anchor, text) in enumerate(body, position):
        cell = document.paragraph_cells[n]
        if cell is not None:
            if command is None or not TABLE_PAYLOAD.search(command["operation"]):
                raise ValueError(f"Table payload without an annex command at paragraph {n + 1}")
            command["cells"].append({"paragraph": n + 1, "anchor": anchor, "physical_cell": list(cell), "text": text})
            continue
        if text.startswith(("別表", "同表")):
            outside = without_quotes(text)
            if (not ANNEX_COMMAND.fullmatch(outside) or not outside.endswith(("改める。", "削る。", "加える。")) or
                    text.startswith("同表") and not annexes):
                raise ValueError(f"Unclassified annex operation at {anchor}")
            if any(int(number(m[1])) in watched for m in TARGET_ARTICLE.finditer(outside)):
                raise ValueError(f"Possible main-text operation mixed with annex material at {anchor}")
            command = {"anchor": anchor, "paragraph": n + 1, "operation": text, "path": [[5, 0]], "cells": []}
            annexes.append(command)
            continue
        command = None
        if not SIGNATURE.fullmatch(text):
            live.append((anchor, text))
    for operation in annexes:
        if TABLE_PAYLOAD.search(operation["operation"]) and len({c["physical_cell"][0] for c in operation["cells"]}) != 1:
            raise ValueError(f"Expected one physical table at {operation['anchor']}")
    return live, annexes


def inserted_scopes(recipe, catalogue, events, documents, title, law_number, watched):
    """Bind a retrospective catalogue entry to the later law that inserted its instructions."""
    carrier_id, inserter_id = recipe["carrier"], recipe["inserter"]
    carrier = documents[carrier_id][0]
    inserter = documents[inserter_id][0]
    if not CARRIER_NOTE.search(events[carrier_id]["note"]):
        raise ValueError("Catalogue does not establish the carrier insertion relationship")
    if not events[carrier_id]["promulgated"] < catalogue["promulgated"] == events[inserter_id]["promulgated"]:
        raise ValueError("Unexpected carrier and insertion chronology")
    first = carrier.at(recipe["original_supplement"])
    if printed(carrier.paragraphs[first][1]) != "附　則":
        raise ValueError("Carrier review starts outside supplementary provisions")
    absent = [a for a, text in carrier.paragraphs[first + 1:] if re.match(r"^第十一条の[二三]　", printed(text))]
    if absent:
        raise ValueError("An inserted amendment clause is already in the carrier as promulgated")

    base = inserter.at(recipe["inserter_start"])
    bridge = inserter.at(recipe["insert_command"])
    begin = inserter.at(recipe["first_inserted"])
    second = inserter.at(recipe["second_inserted"])
    end = inserter.at(recipe["end"])
    outer = printed(inserter.paragraphs[base][1])
    opening = re.fullmatch(r"第十八条　住民基本台帳法の一部を改正する法律（([^）]+)）の一部を次のように改正する。", outer)
    if (opening is None or law_number_key(opening[1]) != law_number_key(events[carrier_id]["announcement"])
            or not base < bridge < begin < second < end or begin != bridge + 2
            or printed(inserter.paragraphs[bridge][1]) != "附則第十一条の次に次の二条を加える。"
            or not events[inserter_id]["note"].endswith("一八条による改正〕")
            or not printed(inserter.paragraphs[end][1]).startswith("第四章　")):
        raise ValueError("Insertion does not bind the reviewed carrier and its two clauses")
    alias = printed(inserter.paragraphs[inserter.at(recipe["qualification"])][1])
    if f"{title}（{law_number}）" not in alias:
        raise ValueError("Inserted amendment target has no exact law-number witness")

    parts, annexes = [], []
    for start, stop, label in ((begin, second, "二"), (second, end, "三")):
        anchor, text = inserter.paragraphs[start]
        if printed(text) != f"第十一条の{label}　{title}の一部を次のように改正する。":
            raise ValueError("Inserted amendment clause does not identify the historical law")
        body = [(a, printed(t)) for a, t in inserter.paragraphs[start + 1:stop]]
        if not body:
            raise ValueError("Empty inserted amendment instruction")
        live, groups = annex_projection(inserter, anchor, body, watched)
        if live or not groups:
            raise ValueError("Inserted amendment may affect main-provision text")
        parts.extend(body)
        annexes.extend(groups)
    raw = inserter.paragraphs[base:end]
    evidence = {"carrier": carrier_id, "insertion_publication": inserter_id,
                "carrier_supplement": recipe["original_supplement"], "carrier_has_inserted_clauses": False,
                "insertion_directive": [recipe["insert_command"], printed(inserter.paragraphs[bridge][1])],
                "inserted_openings": [recipe["first_inserted"], recipe["second_inserted"]],
                "source_opening": [recipe["inserter_start"], outer],
                "following_heading": list(inserter.paragraphs[end]), "block_paragraphs": len(raw),
                "block_sha256": sha256(json_bytes(raw)).hexdigest()}
    return parts, annexes, evidence


def annex_observation(recipe, reviewed, comparator, sentences):
    amendment, = [row for row in reviewed if row["publication_id"] == recipe["publication_id"]]
    operation, = [row for row in amendment["scope"]["group_operations"] if row["anchor"] == recipe["operation"]]
    cells = [cell for cell in operation["cells"] if cell["physical_cell"][1] == recipe["physical_row"]]
    base = recipe["xml_row"]
    if ([cell["physical_cell"][2] for cell in cells] != [1, 2, 3] or
            not re.fullmatch(r"/Law\[1\]/LawBody\[1\]/AppdxTable\[\d+\]/TableStruct\[\d+\]/Table\[\d+\]/TableRow\[\d+\]", base)):
        raise ValueError("The annex comparison requires a complete three-cell row in each publication")
    xml = [{"path": f"{base}/TableColumn[{index}]/Sentence[1]"} for index in range(1, 4)]
    for cell in xml:
        cell["text"] = sentences[cell["path"]]
    printed_cells = [cell["text"] for cell in cells]
    placeholder = re.fullmatch(r"(.+)（([^（）]+法律第)▼+号）", printed_cells[0])
    actual = re.fullmatch(r"(.+)（([^（）]+)）", xml[0]["text"])
    if (placeholder is None or actual is None or placeholder[1] != actual[1] or
            not actual[2].startswith(placeholder[2]) or
            law_number_key(actual[2]) != law_number_key(amendment["event"]["announcement"]) or
            printed_cells[1:] != [cell["text"] for cell in xml[1:]]):
        raise ValueError("The two annex rows do not substantiate the reviewed publication discrepancy")
    return {"kind": "publication-placeholder-discrepancy", "legal_defect": "unverified",
            "house": {"publication_id": recipe["publication_id"], "operation": recipe["operation"], "cells": cells},
            "egov": {"revision": comparator["revision"], "sha256": comparator["sha256"], "cells": xml},
            "law_number_witness": amendment["event"]}
