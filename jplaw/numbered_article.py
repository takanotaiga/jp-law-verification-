"""Project matching numbered article trees without using XML sibling offsets as legal numbers."""
import re

from .audit import independent
from .cite import NUM, key, number
from .legacy_location import IROHA, ITEM, KANJI_ENUMERATOR, address_fields


ROOT = "/Law[1]/LawBody[1]/MainProvision[1]"
ARTICLE_PATH = re.compile(re.escape(ROOT) + r"(?:/(?:Part|Chapter|Section|Subsection|Division)\[\d+\])*/Article\[\d+\]")
ROUTE = re.compile(r"/Paragraph\[\d+\](?:/Item\[\d+\](?:/Subitem\d+\[\d+\])*)?")
SENTENCE = re.compile(r"(.+)/(Paragraph|Item|Subitem\d+)Sentence\[1\](?:/Column\[(\d+)\])?/Sentence\[(\d+)\]")
LEGAL_NUMBER = re.compile(r"[1-9]\d*(?:_[1-9]\d*)*")
PAREN_NUMBER = re.compile(rf"[（(]({NUM})[）)]")
PAREN_KANJI_NUMBER = re.compile(rf"[（(]({KANJI_ENUMERATOR})[）)]")
LEGACY_SUBITEM_DEPTH = {"para1": 3, "para2": 4, "para3": 5}


def check_order(units):
    addresses = [tuple(tuple(map(int, part.split("_"))) for part in row["address"]) for row in units]
    if not addresses or addresses != sorted(set(addresses)):
        raise ValueError("Legal numbers are duplicated or out of order")
    parents = set(addresses)
    if any(len(addr) > 1 and addr[:-1] not in parents for addr in addresses):
        raise ValueError("A numbered unit lacks its parent")


def archive_article(projection, article):
    if projection["status"] != "observed":
        raise ValueError("The legal article is missing from the legacy display")
    result = []
    active = {}

    def visit(row, prefix):
        depth = len(prefix)
        anchors = row["anchors"]
        if depth <= 1:
            numbers = [address_fields(anchor) for anchor in anchors]
            article_marker = (article, "0", "")
            identities = [identity for identity in numbers if not (depth == 0 and identity == article_marker)]
            if len(identities) != 1 or len(numbers) != len(set(numbers)) or identities[0] is None or identities[0][0] != article:
                raise ValueError("Legacy address points to another legal article")
            _, paragraph, item = identities[0]
            if article_marker in numbers and paragraph != "1":
                raise ValueError("The article marker must accompany the first paragraph")
            if depth == 0 and row["class"] == "item" and not item:
                address = [paragraph]
            elif depth == 1 and row["class"] == "number" and paragraph == prefix[0]:
                match = ITEM.fullmatch(row["label"])
                if not match or key(*match.groups()) != item:
                    raise ValueError("Legacy item label differs from numbered anchor")
                address = [paragraph, item]
            else:
                raise ValueError("Legacy article has an unexpected paragraph or item class")
        else:
            label = row["label"]
            level = row["class"]
            if not anchors and level == "para1" and len(label) == 1 and label in IROHA:
                suffix = IROHA.index(label) + 1
            elif not anchors and level == "para2" and (match := PAREN_NUMBER.fullmatch(label)):
                suffix = int(number(match[1]))
            elif not anchors and level == "para3" and (match := PAREN_KANJI_NUMBER.fullmatch(label)):
                suffix = int(number(match[1]))
            else:
                raise ValueError("Unsupported printed legacy subitem label")
            depth = LEGACY_SUBITEM_DEPTH[level]
            parent = active.get(depth - 1)
            if not parent or len(prefix) >= depth or parent[:len(prefix)] != prefix:
                raise ValueError("A legacy subitem has no preceding parent at its printed level")
            address = [*parent, str(suffix)]
        if not all(LEGAL_NUMBER.fullmatch(part) for part in address):
            raise ValueError("Invalid legacy legal number")
        result.append({"address": address, "label": row["label"], "anchors": anchors, "original": row["text"],
                       "text": row["text"].replace("\r", "").replace("\n", "")})
        # Retired e-Gov sometimes flattens several printed indentation levels
        # into siblings. Only preceding ancestors in the current branch apply.
        active[len(address)] = address
        for obsolete in tuple(level for level in active if level > len(address)):
            del active[obsolete]
        for child in row["children"]:
            visit(child, address)

    for row in projection["units"]:
        visit(row, [])
    check_order(result)
    return result


def xml_article(raw, article):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    matches = [path for path, info in nodes.items() if info == ("Article", article, 0, 0, 0) and ARTICLE_PATH.fullmatch(path)]
    if len(matches) != 1:
        raise ValueError("The XML does not contain exactly one active main-provision article with this number")
    base, = matches
    units = {}
    for path, (tag, numeric, deleted, hidden, quoted) in nodes.items():
        if not path.startswith(base + "/") or not (tag in {"Paragraph", "Item"} or tag.startswith("Subitem")):
            continue
        suffix = path.removeprefix(base)
        if deleted or hidden or quoted or not ROUTE.fullmatch(suffix) or not LEGAL_NUMBER.fullmatch(numeric):
            raise ValueError(f"Unsupported archived XML provision node at {path}")
        if tag.startswith("Subitem") and int(tag[7:]) != suffix.count("/") - 2:
            raise ValueError(f"Unexpected XML subitem depth at {path}")
        parent = path.rsplit("/", 1)[0]
        address = [numeric] if parent == base else [*units[parent]["address"], numeric]
        units[path] = {"address": address, "path": path, "cells": {}}
    for path, text in sentences.items():
        if not path.startswith(base + "/"):
            continue
        match = SENTENCE.fullmatch(path)
        if not match or match[1] not in units or nodes[match[1]][0] != match[2] or any(nodes[path][2:]):
            raise ValueError(f"Unsupported archived XML sentence at {path}")
        _, _, column, serial = match.groups()
        units[match[1]]["cells"].setdefault(int(column or 0), []).append((int(serial), path, text))
    result = []
    for unit in units.values():
        cells = unit.pop("cells")
        if cells and list(cells) not in ([0], list(range(1, len(cells) + 1))):
            raise ValueError(f"Unsupported XML column numbering at {unit['path']}")
        if any([ordinal for ordinal, _, _ in rows] != list(range(1, len(rows) + 1)) for rows in cells.values()):
            raise ValueError(f"Unsupported XML sentence numbering at {unit['path']}")
        result.append({**unit, "sentences": [p for rows in cells.values() for _, p, _ in rows],
                       "text": "　".join("".join(text for _, _, text in rows) for rows in cells.values())})
    check_order(result)
    return result
