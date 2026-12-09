"""Conservative Japanese citation grammar and auditable resolution states."""
from collections import defaultdict
from dataclasses import dataclass
import re

NUM = r"[〇零一二三四五六七八九十百千万億壱弐参拾0-9０-９]+"
DIGITS = dict(zip("〇一二三四五六七八九", range(10)))
DIGITS.update(zip("零壱弐参", (0, 1, 2, 3)))
UNITS = {"十": 10, "拾": 10, "百": 100, "千": 1000}
LARGE = {"万": 10_000, "億": 100_000_000}
WIDTH = str.maketrans("０１２３４５６７８９", "0123456789")


def number(text):
    total, section, digits = 0, 0, ""
    for char in text.translate(WIDTH):
        if char in DIGITS or char in "0123456789":
            digits += str(DIGITS[char]) if char in DIGITS else char
        elif char in UNITS:
            section += int(digits or "1") * UNITS[char]
            digits = ""
        elif char in LARGE:
            section += int(digits or "0")
            total += (section or 1) * LARGE[char]
            section, digits = 0, ""
        else:
            raise ValueError(f"Unrecognized numeral {text!r}")
    return str(total + section + int(digits or "0"))


def key(base, suffix=""):
    return "_".join([number(base), *(number(n) for n in re.split("[のノ]", suffix) if n)])


def normalized_law_number(text):
    return re.sub(NUM, lambda m: number(m[0]), text)


ERA = r"(?:明治|大正|昭和|平成|令和)"
LAWTYPE = r"(?:(?:[一-龯ぁ-んァ-ヶ・]{0,42})省令|法律|政令|勅令|太政官(?:布告|達)|内閣府令|府令|(?:[一-龯ぁ-んァ-ヶ・]{0,42})規則|(?:[一-龯ぁ-んァ-ヶ・]{0,42})命令)"
LAWNUM = rf"{ERA}(?:元|{NUM})年(?:{LAWTYPE}第{NUM}号|憲法)"
COUNTED_RELATIVE = re.compile(rf"([前次])({NUM})([条項号])")
PROVISION_KIND = {"条": "Article", "項": "Paragraph", "号": "Item"}
CITE = re.compile(
    rf"(?:(?P<law>{LAWNUM})(?:[）)])?(?=附則|付則|第|[前次]{NUM}[条項号])|"
    r"(?P<law_relative>この法律|この政令|この省令|この府令|この命令|この規則|同法|同令|同規則))?"
    r"(?P<suppl>附則|付則)?(?:の)?"
    rf"(?:(?:第(?P<article>{NUM})条(?P<suffix>(?:[のノ]{NUM})*))|(?P<relative>[前次](?:{NUM})?条|同条))?"
    rf"(?:(?:第(?P<para>{NUM})項)|(?P<relative_para>[前次](?:{NUM})?項|同項))?"
    rf"(?:(?:第(?P<item>{NUM})号(?P<item_suffix>(?:[のノ]{NUM})*))|(?P<relative_item>[前次](?:{NUM})?号|同号))?"
)
# Search only at a real anchor. This avoids scanning every character with an empty match.
ANCHOR = re.compile(rf"明治|大正|昭和|平成|令和|この(?:法律|政令|省令|府令|命令|規則)|同(?:法|令|規則|条|項|号)|[附付]則|第|[前次](?:{NUM})?[条項号]")
LAW_ONLY = re.compile(LAWNUM)
RANGE = re.compile(r"(?:から|ないし|乃至|若しくは|又は|及び|並びに|[～〜―・])$")
QUALIFIER = re.compile(r"(?:に規定する|に基づく|による|の規定|に定める|を準用)")
EDITION_CUE = re.compile(
    r"従前|改正前|改正後|旧法|新法|改正規定|改める規定|改正する規定|"
    r"なおその効力|なお、その効力|施行前|読替|読み替"
)
GENERIC = re.compile(r"(?:法|令|条例|別表|別記|様式|付表|附表|規則)[のノ]?$")
EXPLANATORY_END = re.compile(r"以下(?:(?:この|同)[条項節章款目編部](?:において|中)?)?同じ。\Z")
PARENTHETICAL_LAW_HEAD = frozenset("法令律則程約条項号等")
CURRENT_GRAMMAR = "architect-grade-boundary"
LEGACY_GRAMMAR = "legacy"


@dataclass(frozen=True)
class Citation:
    start: int
    end: int
    quote: str
    kind: str
    law: str = ""
    article: str = ""
    paragraph: str = ""
    item: str = ""
    supplement: bool = False
    relative: str = ""
    inherited: bool = False
    closed_aside: bool = False


def explanatory_asides(text):
    """Find balanced outer parentheses with an explicit explanatory ending."""
    closing = {"(": ")", "（": "）", "「": "」", "『": "』"}
    stack, nested, asides = [], [], []
    for index, char in enumerate(text):
        if char in closing:
            stack.append((index, closing[char]))
        elif char in closing.values():
            if not stack or stack[-1][1] != char:
                return [], []
            start, _ = stack.pop()
            if not stack:
                nested.append((start, index))
                head = text[:start].rstrip()
                if (char in ")）" and head and head[-1] not in PARENTHETICAL_LAW_HEAD
                        and EXPLANATORY_END.search(text[start + 1:index])):
                    asides.append((start, index))
    return ([], []) if stack else (nested, asides)


def citations(text, titles, *, grammar=CURRENT_GRAMMAR):
    end = 0
    external_seen = False
    external_end = 0
    exterior_end = 0
    nested, asides = explanatory_asides(text) if COUNTED_RELATIVE.search(text) else ([], [])

    def remember_external(start, stop):
        nonlocal external_seen, external_end, exterior_end
        external_seen = True
        external_end = stop
        if not any(left < start and stop <= right for left, right in asides):
            exterior_end = stop

    for anchor in ANCHOR.finditer(text):
        start = anchor.start()
        if start < end:
            continue
        match = CITE.match(text, start)
        if not match or match.end() == start:
            standalone = LAW_ONLY.match(text, start)
            if standalone:
                end = standalone.end()
                remember_external(start, end)
                yield Citation(start, end, text[start:end], "law-number", law=standalone[0])
            continue
        g = match.groupdict(default="")
        parts = [g[k] for k in ("article", "relative", "para", "relative_para", "item", "relative_item")]
        if not any(parts) and not g["suppl"]:
            continue
        relatives = [rel for rel in (g["relative"], g["relative_para"], g["relative_item"]) if rel]
        counted = next((rel for rel in relatives if COUNTED_RELATIVE.fullmatch(rel)), "")
        relative = counted or next(iter(relatives), "")
        law = g["law"] or g["law_relative"]
        title = ""
        if not law:
            title = titles.suffix(text, start)
        if title and start - len(title) >= end:
            start -= len(title)
            law = title
        end = match.end()
        if (grammar == CURRENT_GRAMMAR and g["suffix"].endswith(("の一", "の二", "ノ一", "ノ二"))
                and match.end("suffix") == end and text.startswith("級建築士", end)
                and (law == "建築士法" or normalized_law_number(law) == "昭和25年法律第202号")):
            # The last numeral begins the architect's grade, leaving earlier article suffixes intact.
            g["suffix"] = g["suffix"][:-2]
            end -= 2
        if g["item"] and not any(parts[:4]) and LAW_ONLY.fullmatch(text[max(0, start-70):end]):
            continue
        left_context = text[max(0, start-12):start]
        inherited = bool(RANGE.search(left_context))
        closed_aside = (counted and external_seen and not exterior_end
                        and not any(left < start <= right for left, right in nested)
                        and any(left < external_end <= right < start for left, right in asides))
        if not law:
            inherited |= (external_seen and not closed_aside) or bool(GENERIC.search(left_context))
        elif not law.startswith("この"):
            remember_external(start, end)
        if g["item"] and not any(parts[:4]) and text[end:].startswith(("施行日", "様式")):
            inherited = True
        if start and text[start-1] in "上下" and not law:
            inherited = True
        kind = "absolute" if not relative else "relative"
        if law:
            kind = "qualified" if not relative else "qualified-relative"
        if counted:
            kind = "counted-relative"
            inherited |= sum(bool(part) for part in parts) != 1
        yield Citation(start, end, text[start:end], kind, law,
                       key(g["article"], g["suffix"]) if g["article"] else "",
                       number(g["para"]) if g["para"] else "",
                       key(g["item"], g["item_suffix"]) if g["item"] else "",
                       bool(g["suppl"]), relative, inherited, bool(closed_aside and not law and not inherited))


def quoted_before(text, start):
    closing = {"「": "」", "『": "』"}
    stack = []
    for char in text[:start]:
        if char in closing:
            stack.append(closing[char])
        elif stack and char == stack[-1]:
            stack.pop()
    return bool(stack)


class Titles:
    def __init__(self, values):
        self.tree = {}
        for title in values:
            if len(title) < 2:
                continue
            node = self.tree
            for char in reversed(title):
                node = node.setdefault(char, {})
            node[""] = title

    def suffix(self, text, offset):
        node, longest = self.tree, ""
        for i in range(offset-1, -1, -1):
            node = node.get(text[i])
            if node is None:
                break
            longest = node.get("", longest)
        return longest


CONSOLIDATED_CONTAINERS = {"MainProvision", "SupplProvision", "Part", "Chapter",
                           "Section", "Subsection", "Division"}


def legal_address_node(path, scope, kind):
    if not scope.startswith(("/Law[1]/LawBody[1]/MainProvision[", "/Law[1]/LawBody[1]/SupplProvision[")):
        return False
    suffix = path[len(scope):]
    if not suffix.startswith("/"):
        return False
    names = [part.split("[", 1)[0] for part in suffix[1:].split("/")]
    leaf_count = 1
    if kind == "Item":
        if len(names) < 2 or names[-2] != "Paragraph":
            return False
        leaf_count += 1
    if (kind == "Paragraph" or kind == "Item") and len(names) > leaf_count and names[-leaf_count-1] == "Article":
        leaf_count += 1
    return all(name in CONSOLIDATED_CONTAINERS for name in names[:-leaf_count])


class Edition:
    def __init__(self, rows):
        self.targets = defaultdict(list)
        self.paths = {}
        self.provision_scopes = set()
        self.main = ""
        self.supplements = []
        for path, parent, scope, kind, num, title, deleted, hidden, quoted, article, para in rows:
            self.paths[path] = (kind, num, title, scope, deleted, hidden, quoted)
            if quoted:
                continue
            if kind == "MainProvision":
                self.main = path
            if kind == "SupplProvision":
                self.supplements.append(path)
            if kind not in {"Article", "Paragraph", "Item"} or not legal_address_node(path, scope, kind):
                continue
            if kind != "Item":
                self.provision_scopes.add(scope)
            if kind == "Article":
                address = (scope, num, "", "")
            elif kind == "Paragraph":
                address = (scope, article, num, "")
            elif kind == "Item":
                address = (scope, article, para, num)
            if num:
                self.targets[address].append((path, deleted, hidden))

    @property
    def main_available(self):
        return self.main in self.provision_scopes

    def relative(self, scope, kind, article, current, direction):
        address = (scope, current, "", "") if kind == "Article" else (scope, article, current, "")
        matches = self.targets.get(address, [])
        if len(matches) != 1:
            return ""
        path = matches[0][0]
        prefix, position = path.rsplit("[", 1)
        target_path = f"{prefix}[{int(position[:-1]) + direction}]"
        if target_path not in self.paths:
            return ""
        target_kind, num, _, _, _, _, quoted = self.paths[target_path]
        return num if target_kind == kind and not quoted else ""

    def counted_relative(self, owner, scope, direction, level, count):
        kind = PROVISION_KIND[level]
        source = self.paths.get(owner)
        if (source is None or source[0] not in PROVISION_KIND.values()
                or source[3] != scope or any(source[4:]) or not legal_address_node(owner, scope, source[0])):
            return "counted-relative-source-unresolved", []
        current = owner
        while current != scope and self.paths.get(current, (None,))[0] != kind:
            current = current.rsplit("/", 1)[0]
        if current == scope:
            return "counted-relative-source-unresolved", []
        if count < 2:
            return "counted-relative-quantity-unresolved", []
        parent, suffix = current.rsplit("/", 1)
        position = int(suffix.split("[", 1)[1][:-1])
        step = -1 if direction == "前" else 1
        # A numbered article may be in a neighbouring chapter or section.
        missing_status = ("counted-relative-container-boundary" if kind == "Article" and parent != scope
                          else "counted-relative-insufficient-siblings")
        if step == -1 and count >= position:
            return missing_status, []
        candidates = []
        for distance in range(1, count + 1):
            candidate = f"{parent}/{kind}[{position + step * distance}]"
            record = self.paths.get(candidate)
            if record is None:
                return missing_status, []
            if record[0] != kind or record[3] != scope or any(record[4:]) or not xml_order(record[1]):
                return "counted-relative-sibling-unavailable", []
            candidates.append(candidate)
        if step == -1:
            candidates.reverse()
        sequence = [*candidates, current] if step == -1 else [current, *candidates]
        numbers = [xml_order(self.paths[path][1]) for path in sequence]
        if not all(numbers) or numbers != sorted(set(numbers)):
            return "counted-relative-numbering-unresolved", []
        return "address-range-resolved", candidates


def xml_order(number_text):
    if re.fullmatch(r"[0-9]+(?:_[0-9]+)*", number_text):
        return tuple(map(int, number_text.split("_")))
    return ()
