"""Recover addressable main-provision text from an identified legacy e-Gov display."""
from html import unescape
import re

from .cite import NUM, key, number
from .legacy_egov import LegacyDocument
from .ndl_history import announcement_date, law_number_key


HEADING = re.compile(r"<body[^>]*>\s*<b>\s*([^<]+?)\s*<br\s*/?>\s*[（(]([^<]+?)[）)]\s*</b>", re.I)
ARTICLE = re.compile(rf"第({NUM})条((?:の{NUM})*)")
ITEM = re.compile(rf"({NUM})((?:の{NUM})*)")
PARAGRAPH = re.compile(rf"○?({NUM})")
IROHA = "イロハニホヘトチリヌルヲワカヨタレソツネナラムウヰノオクヤマケフコエテアサキユメミシヱヒモセス"
KANJI_ENUMERATOR = r"[〇零一二三四五六七八九十百千万億]+"
INLINE_SUBITEM = re.compile(rf"([{IROHA}]|[（(][0-9０-９]+[）)]|[（(]{KANJI_ENUMERATOR}[）)])　(.+)", re.S)


def statute_path(law):
    if not re.fullmatch(r"[1-5][0-9]{2}AC[0-9]{10}", law):
        raise ValueError(f"Unsupported legacy law identifier: {law}")
    era = "MTSHR"[int(law[0]) - 1]
    year = law[1:3]
    return f"/htmldata/{era}{year}/{era}{year}HO{law[-3:]}.html"


def address_fields(anchor):
    """The supported layout has a 79-digit anchor and up to two article suffixes."""
    if not re.fullmatch(r"1[0-9]{78}", anchor) or anchor[56:58] != "00" or anchor[61:67] != "000000":
        return None
    article = tuple(int(anchor[a:b]) for a, b in ((46, 50), (50, 53), (53, 56)))
    if not article[0] or (not article[1] and article[2]):
        return None
    paragraph, item, suffix = (int(anchor[a:b]) for a, b in ((58, 61), (67, 70), (70, 73)))
    if not item and suffix:
        return None
    return ("_".join(str(part) for part in article if part), str(paragraph),
            "_".join(str(part) for part in (item, suffix) if part))


def own_text(div):
    return "".join(div["text"]).strip()


def printed_label(div):
    return "".join(div["label"]).strip()


def inline_tree(div):
    if div["class"] != "number" or div["children"] or not div["breaks"]:
        return None
    chunks = div["text"]
    bounds = [0, *div["breaks"], len(chunks)]
    lines = ["".join(chunks[a:b]).strip() for a, b in zip(bounds, bounds[1:])]
    if not lines[1].startswith("イ　"):
        return None
    children = []
    for line in lines[1:]:
        parsed = INLINE_SUBITEM.fullmatch(line)
        if not parsed:
            raise ValueError("A line-broken legacy item has an unsupported enumerator")
        label, text = parsed.groups()
        level = "para1" if label in IROHA else "para2" if label[1:-1].isdecimal() else "para3"
        children.append({"class": level, "label": label, "text": text, "anchors": [], "children": []})
    return lines[0], children


def text_tree(div, *, inline_subitems):
    if inline_subitems and (inline := inline_tree(div)):
        text, children = inline
    else:
        text = own_text(div)
        children = [text_tree(child, inline_subitems=inline_subitems) for child in div["children"]]
    return {"class": div["class"], "label": printed_label(div), "text": text, "anchors": div["anchors"],
            "children": children}


def locate(document, address, *, inline_subitems=False):
    article, paragraph, item = address
    labels = [div for div in document.divs if div["class"] == "item" and
              (heading := ARTICLE.fullmatch(printed_label(div))) and key(*heading.groups()) == article]
    starts = [div for div in labels if any(address_fields(a) == (article, "1", "") for a in div["anchors"])]
    if len(starts) != 1:
        return {"status": ("ambiguous-article-heading" if starts else
                           "unsupported-article-anchor" if labels else "article-heading-absent")}
    start = starts[0]
    first = [anchor for anchor in start["anchors"] if address_fields(anchor) == (article, "1", "")]
    if len(first) != 1:
        return {"status": "unsupported-article-anchor"}
    prefix = first[0][:58]
    series = []
    for div in document.divs:
        if div["class"] != "item":
            continue
        for anchor in div["anchors"]:
            if not anchor.startswith(prefix):
                continue
            fields = address_fields(anchor)
            if fields and fields[1] != "0" and not fields[2]:
                label = PARAGRAPH.fullmatch(printed_label(div))
                if ((div is not start and (not label or number(label[1]) != fields[1]))
                        or len(document.anchors[anchor]) != 1):
                    return {"status": "invalid-paragraph-label-or-anchor"}
                series.append((fields[1], div))
    if (not series or series[0][1] is not start or
            [int(n) for n, _ in series] != sorted({int(n) for n, _ in series})):
        return {"status": "ambiguous-paragraph-order"}
    if not paragraph:
        return {"status": "observed", "article_anchor": first[0],
                "units": [text_tree(div, inline_subitems=inline_subitems) for _, div in series]}
    paragraphs = [div for n, div in series if n == paragraph]
    if len(paragraphs) != 1:
        return {"status": "paragraph-anchor-absent"}
    parent = paragraphs[0]
    if not item:
        return {"status": "observed", "article_anchor": first[0], "units": [text_tree(parent, inline_subitems=inline_subitems)]}
    found = []
    for div in parent["children"]:
        if div["class"] != "number":
            continue
        label = ITEM.fullmatch(printed_label(div))
        anchors = [anchor for anchor in div["anchors"] if anchor.startswith(prefix) and
                   address_fields(anchor) == tuple(address)]
        if label and key(*label.groups()) == item:
            if len(anchors) != 1 or len(document.anchors[anchors[0]]) != 1:
                return {"status": "invalid-item-anchor"}
            found.append(div)
    if len(found) != 1:
        return {"status": "item-anchor-absent" if not found else "ambiguous-item"}
    return {"status": "observed", "article_anchor": first[0], "units": [text_tree(found[0], inline_subitems=inline_subitems)]}


def project(raw, authority, address, *, inline_subitems=False):
    try:
        markup = raw.decode("cp932")
    except UnicodeDecodeError:
        return {"status": "unsupported-source-encoding"}
    heading = HEADING.search(markup)
    if not heading:
        return {"status": "missing-statute-heading"}
    title, printed_number = (unescape(part.strip()) for part in heading.groups())
    if (title != authority["title"] or law_number_key(printed_number) != law_number_key(authority["announcement"])
            or announcement_date(printed_number) != authority["promulgated"]):
        return {"status": "statute-heading-mismatch", "printed_title": title, "printed_number": printed_number}
    try:
        document = LegacyDocument(raw)
    except ValueError:
        return {"status": "unsupported-legacy-layout"}
    amendments = [own_text(div).removeprefix("最終改正：") for div in document.divs
                  if own_text(div).startswith("最終改正：")]
    if len(amendments) != 1:
        return {"status": "ambiguous-latest-amendment-label"}
    pending = [{"printed": "".join(terms).strip(), "law_number": law_number_key("".join(terms).strip()), "href": href}
               for href, terms in document.miseko.items()]
    return {**locate(document, address, inline_subitems=inline_subitems), "printed_title": title, "printed_number": printed_number,
            "html_title": "".join(document.title).strip(), "latest_amendment": amendments[0],
            "printed_uncommenced": pending}


def display_parts(projection):
    """Compare printed hierarchy and wording while retaining anchors in provenance."""

    def flatten(node, parent):
        location = (*parent, node["class"] or "", node["label"])
        return [(location, node["text"]),
                *(part for child in node["children"] for part in flatten(child, location))]

    return [part for node in projection["units"] for part in flatten(node, ())]
