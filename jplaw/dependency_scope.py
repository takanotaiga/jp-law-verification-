"""Project numbered amendment targets in a reviewed, contiguous source region."""
from hashlib import sha256
import re

from .appendix_scope import SIGNATURE, without_quotes
from .article_text_history import ARTICLE, RELATIVE_RANGE, LABEL, address, paragraph
from .cite import NUM, number
from .ndl_history import law_number_key
from .source import json_bytes


OPEN = re.compile(rf"第({NUM})条　(.+?)（([^）]+)）の一部を次のように改正する。")
HEAD = re.compile(r"（[^（）]+）")
SUPPLEMENT = re.compile(rf"附則\s*(?:中)?(?={LABEL})")
WIDE = re.compile(r"^(?:本則中|本文中|附則中(?!第)|附則を|全条|全文|全部|各条)")
RANGE = re.compile(rf"({LABEL})(?:から|乃至|ないし)(?:附則)?({LABEL})(?:まで)?")
INSERT = re.compile(rf"({LABEL})の次に次の({NUM})条を加える。$")
UNSUPPORTED_ORDER = re.compile(r"前条まで|次条まで|の次に.{0,12}全条|第[一二三四五六七八九十]+編")


def pinned_region(document, spec):
    start = document.at(spec["start"])
    stop = document.at(spec["end"]) if spec["end"] else len(document.paragraphs)
    if not start + 1 < stop:
        raise ValueError("The dependency block has no contiguous body")
    rows = [paragraph(document, n) for n in range(start, stop)]
    if sha256(json_bytes(rows)).hexdigest() != spec["sha256"]:
        raise ValueError("The reviewed dependency block differs from the House source")
    boundary = paragraph(document, stop) if stop < len(document.paragraphs) else None
    if boundary:
        text = boundary["text"]
        if not (HEAD.fullmatch(text) or SIGNATURE.fullmatch(text) or re.fullmatch(r"附[ 　]*則", text)):
            raise ValueError("The dependency block does not end at a heading, signature or supplement")
    return rows, boundary


def qualified_opening(opening, title, law_number):
    match = OPEN.fullmatch(opening["text"])
    if match is None or match[2] != title or law_number_key(match[3]) != law_number:
        raise ValueError("Dependency opener does not identify the reviewed law")
    return int(number(match[1]))


def text_outside(line):
    try:
        return without_quotes(line)
    except ValueError:
        # Legacy nested quotation markup can span paragraphs. Retain everything
        # in that case so that an uncertain quotation cannot hide an address.
        return line


def candidate_scope(rows, *, supplement_only=False, allow_append=()):
    """Overapproximate article-number operands, including incidental references."""
    articles = {"main": set(), "supplement": set()}
    ranges = {"main": set(), "supplement": set()}
    provenance, append = [], set(allow_append)
    for row in rows:
        outside = text_outside(row["text"])
        supplement = SUPPLEMENT.match(outside)
        append_command = re.search(rf"附則に次の{NUM}条を加える。$", outside)
        if WIDE.match(outside) or outside.startswith("附則に") or append_command:
            if row["anchor"] not in append:
                raise ValueError(f"Unbounded change at {row['anchor']}")
            if not append_command or not supplement:
                raise ValueError("Append exception requires bounded supplementary renumbering in the same instruction")
            append.remove(row["anchor"])
        if supplement:
            area = "supplement"
            text = outside[supplement.end():]
        elif supplement_only:
            # Includes supplementary references inside unquoted nested text.
            # This may overinclude, for instance if the '附則' belongs to
            # a different law being amended by the parent.
            match = SUPPLEMENT.search(outside)
            if not match:
                continue
            area = "supplement"
            text = outside[match.end():]
        elif ARTICLE.match(outside):
            area, text = "main", outside
        else:
            continue
        if (supplement or area == "main") and (UNSUPPORTED_ORDER.search(text) or RELATIVE_RANGE.search(text)):
            raise ValueError(f"Unsupported relative or division-wide selection at {row['anchor']}")
        mention = {address(match[0]) for match in ARTICLE.finditer(text)}
        interval = {(address(match[1]), address(match[2])) for match in RANGE.finditer(text)}
        if any(lo > hi for lo, hi in interval):
            raise ValueError(f"Reversed dependency range at {row['anchor']}")
        insertion = INSERT.search(text)
        if insertion:
            base = address(insertion[1])
            amount = int(number(insertion[2]))
            if len(base) != 1 or not 0 < amount < 1000:
                raise ValueError(f"Unsupported insertion arithmetic at {row['anchor']}")
            interval.add((base, (base[0] + amount + 1,)))
        articles[area].update(mention)
        ranges[area].update(interval)
        if mention or interval:
            provenance.append({"anchor": row["anchor"], "paragraph": row["paragraph"], "area": area,
                               "articles": sorted(mention), "ranges": sorted(interval)})
    if append:
        raise ValueError("A declared appendix insertion is absent from the source block")
    return {area: {"articles": sorted(articles[area]), "ranges": sorted(ranges[area])} for area in articles}, provenance


def reaches(scope, area, address_):
    projected = scope[area]
    address_ = tuple(address_)
    return (any(tuple(item) == address_ for item in projected["articles"]) or
            any(tuple(lo) <= address_ <= tuple(hi) for lo, hi in projected["ranges"]))


def take_quote(source):
    """Read a Japanese nested quotation starting at the first character."""
    if not source.startswith("「"):
        raise ValueError("Expected the beginning of an amending quotation")
    depth = 0
    for position, char in enumerate(source):
        if char == "「":
            depth += 1
        elif char == "」":
            depth -= 1
            if depth == 0:
                return source[1:position], source[position + 1:]
    raise ValueError("Unclosed amending quotation")


def replacement_pairs(command):
    pairs = []
    remainder = command
    while remainder.startswith("「"):
        old, remainder = take_quote(remainder)
        if not remainder.startswith("を"):
            raise ValueError("Expected a replacement operand")
        new, remainder = take_quote(remainder[1:])
        pairs.append((old, new))
        if not remainder.startswith("に、"):
            break
        remainder = remainder[2:]
    if not pairs or not remainder.startswith("に改め"):
        raise ValueError("Expected the end of an amending substitution")
    return pairs, remainder[1:]


def textual_edits(text, pairs):
    edits = []
    for old, new in pairs:
        if not old or text.count(old) != 1:
            raise ValueError("The replaced text must occur exactly once in the selected source")
        left, right = text.split(old, 1)
        edits.append({"left": left, "old": old, "new": new, "right": right})
        text = left + new + right
    return text, edits
