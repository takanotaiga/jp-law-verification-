"""Verify the source paths behind the e-Gov-only Decentralization Act supplement."""
from hashlib import sha256
import re

from .article_text_history import address, load_publication, paragraph
from .cite import NUM
from .dependency_scope import candidate_scope, pinned_region, qualified_opening, reaches, textual_edits
from .enactments import HOUSE_SITE
from .ndl_history import law_number_key, lookup
from .source import json_bytes


TARGET = re.compile(rf"地方自治法第{NUM}条(?:の{NUM})*")
INSERTION = re.compile(rf"第({NUM})条(第一項)?中「([^」]+)」の下に「([^」]+)」を加える。")


def external_parent(root, spec, *, offline):
    catalogue = lookup(root, spec["law_number"], offline=offline)
    matches = [match for match in catalogue["matches"] if match["ndl_id"] == spec["id"]
               and match["title"] == spec["title"]]
    if len(matches) != 1:
        raise ValueError("The parent law is not uniquely identified in the National Diet Library")
    match = matches[0]
    links = [link["url"] for link in match["links"] if link["site"] == HOUSE_SITE]
    doc, source = load_publication(root, spec["publication"], spec["id"], offline=offline, indexed_links=links)
    rows = [paragraph(doc, i) for i in range(len(doc.paragraphs))]
    if (sha256(json_bytes(rows)).hexdigest() != spec["body_sha256"]
            or any("地方自治法" in row["text"] for row in rows)
            or not any(row["text"].removeprefix("◎") == spec["title"] for row in rows[:4])):
        raise ValueError("The reviewed external parent body or legal identity differs")
    return doc, {"publication": source, "catalogue": match["sources"], "title": spec["title"],
                 "law_number": spec["law_number"], "body_sha256": spec["body_sha256"], "paragraphs": len(rows)}


def transition_edits(body, parent_document, locators):
    if len(body) != len(locators):
        raise ValueError("The bound parent transitions do not cover the entire amendment block")
    terminal = []
    for directive, locator in zip(body, locators, strict=True):
        match = INSERTION.fullmatch(directive["text"])
        source = paragraph(parent_document, locator)
        if match is None or not source["text"].startswith(f"第{match[1]}条　"):
            raise ValueError("A parent transition locator differs from its amendment selector")
        old, add = match[3], match[4]
        after, edits = textual_edits(source["text"], [(old, old + add)])
        before_references = [address(item[0]) for item in TARGET.finditer(source["text"])]
        after_references = [address(item[0]) for item in TARGET.finditer(after)]
        if not before_references or before_references != after_references or (2,) in after_references:
            raise ValueError("The edited transition changes the selected Local Autonomy Act citation targets")
        terminal.append({"source": source, "directive": directive, "edits": edits, "output": after,
                         "local_autonomy_references_before": before_references,
                         "local_autonomy_references_after": after_references})
    return terminal


def review(root, document, row, spec, parents, *, offline):
    if row["record"]["ndl_event"] is not None or row["record"]["inventory_status"] != "egov-only":
        raise ValueError("An e-Gov-only supplement requires the reviewed missing catalogue relation")
    declared = [paragraph(document, i) for i in range(len(document.paragraphs))]
    if (sha256(json_bytes(declared)).hexdigest() != spec["publication_sha256"]
            or any("地方自治法" in line["text"] for line in declared)):
        raise ValueError("The amendment publication is outside the reviewed all-block layout")
    external = {parent["id"]: external_parent(root, parent, offline=offline) for parent in spec["external_parents"]}
    covered, output = set(), []
    for segment in spec["sections"]:
        identifier = segment["parent"]
        region, boundary = pinned_region(document, segment)
        opening, body = region[0], region[1:]
        numbers = {line["paragraph"] for line in region}
        if covered & numbers:
            raise ValueError("An amendment block is duplicated in the publication")
        covered.update(numbers)
        archived = identifier in external
        if archived:
            parent_document, parent = external[identifier]
            protected = []
        else:
            parent_document, parent, protected = parents[identifier]
        title, law = parent["title"], parent["law_number"]
        if segment["clause"] == 0:
            whole = re.fullmatch(rf"{re.escape(title)}（([^）]+)）の一部を次のように改正する。", opening["text"])
            if not whole or law_number_key(whole[1]) != law:
                raise ValueError("The whole-act opening identifies a different legal identity")
        elif qualified_opening(opening, title, law) != segment["clause"]:
            raise ValueError("Incorrect numbered opening for the selected parent")
        scope, directives = candidate_scope(body)
        if any(reaches(scope, area, number) for area, number in protected):
            raise ValueError("A projected change reaches a parent clause that edits the watched law")
        nested = [line for line in body if line["text"].endswith("の一部を次のように改正する。")]
        leaf = {}
        if "nested_parent" in segment:
            target = segment["nested_parent"]
            _, nested_source = external[target]
            name = re.escape(nested_source["title"])
            match = re.fullmatch(rf"第二十六条の二　{name}（([^）]+)）の一部を次のように改正する。",
                                 nested[0]["text"]) if len(nested) == 1 else None
            if match is None or law_number_key(match[1]) != nested_source["law_number"]:
                raise ValueError("The nested amendment address is not Article 26-2")
            leaf = {"nested": {"opening": nested[0], "target": nested_source}}
        elif nested:
            raise ValueError("A newly introduced nested amendment has no reviewed target")
        if "transitions" in segment:
            leaf["transitions"] = transition_edits(body, parent_document, segment["transitions"])
        if "expiry_paragraph" in segment:
            expiry = paragraph(parent_document, segment["expiry_paragraph"])
            if ([line["text"] for line in body] != ["附則第三項中「五年」を「六年」に改める。"]
                    or not expiry["text"].startswith("３　") or not expiry["text"].endswith("日にその効力を失う。")):
                raise ValueError("The expiry amendment does not select the reviewed supplementary paragraph")
            after, edits = textual_edits(expiry["text"], [("五年", "六年")])
            leaf["expiry"] = {"source": expiry, "directive": body[0], "edits": edits, "output": after}
        output.append({"id": identifier, "opening": opening, "boundary": boundary, "parent": parent,
                       "protected": protected, "scope": scope, "directives": directives,
                       "source_region_sha256": segment["sha256"], "paragraphs": sorted(numbers), **leaf})
    layout = [paragraph(document, locator) for locator in spec["layout_only"]]
    if any(not re.fullmatch(rf"(?:法律第{NUM}号（[^）]+）|◎[^（）]+|附[ 　]*則|"
                            r"（施行期日）|（[^（）]+の一部改正）|第一条　この法律は、公布の日から施行する。)",
                            line["text"]) for line in layout):
        raise ValueError("An operative paragraph cannot be assigned to the publication layout")
    layout_only = {line["paragraph"] for line in layout}
    if covered & layout_only or covered | layout_only != {line["paragraph"] for line in declared}:
        raise ValueError("The amended-law blocks and enactment layout do not exhaust the publication")
    return {"kind": "egov-supplement-chain", "articles": [], "ranges": [], "global": [],
            "source_coverage": {"sha256": spec["publication_sha256"], "paragraphs": len(declared),
                                "layout_only": sorted(layout_only)}, "sections": output}
