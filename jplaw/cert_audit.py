"""Check certificate source bindings against independently parsed authoritative bytes."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from xml.dom import minidom
import argparse
import json
import re
import sqlite3
import zipfile

from .source import json_bytes, write_atomic

INDEX = re.compile(r"^private def index_([0-9a-f]{24}) : List Nat := (\[.*\])$", re.M)
ADDRESS = re.compile(r"^theorem cert_([0-9a-f]{64}) : absentArticle (\d+) index_([0-9a-f]{24}) = true :=", re.M)
XML_STEP = re.compile(r"([^/\[\]]+)\[([1-9][0-9]*)\]")
JAPANESE_ADDRESS = re.compile(r"第[〇零一二三四五六七八九千百十万0-9０-９]+条(?:[のノ][〇零一二三四五六七八九千百十万0-9０-９]+)*")
NARROW = str.maketrans("０１２３４５６７８９", "0123456789")
SMALL = "〇一二三四五六七八九"


def children(node, name=None):
    return [child for child in node.childNodes
            if child.nodeType == child.ELEMENT_NODE and (name is None or child.tagName == name)]


def node_at(law, path):
    node = law.parentNode
    for name, ordinal in XML_STEP.findall(path):
        node = children(node, name)[int(ordinal)-1]
    return node


def assigned_scope(node):
    parts = []
    current = node
    while current.tagName != "Law":
        siblings = children(current.parentNode, current.tagName)
        parts.append(f"{current.tagName}[{siblings.index(current)+1}]")
        if current.tagName in {"MainProvision", "SupplProvision"}:
            break
        current = current.parentNode
    head = "/Law[1]/LawBody[1]/" + parts[-1] if parts else ""
    return head


def text(node):
    fragments = []
    for child in node.childNodes:
        if child.nodeType in {child.TEXT_NODE, child.CDATA_SECTION_NODE}:
            fragments.append(child.data)
        elif child.nodeType == child.ELEMENT_NODE and child.tagName != "Rt":
            fragments.append(text(child))
    return "".join(fragments)


def simple_number(token):
    token = token.translate(NARROW)
    if token.isascii() and token.isdigit():
        return str(int(token))
    if not re.fullmatch("[〇一二三四五六七八九千百十]+", token):
        return None
    total = 0
    for unit, knot in [("千", 1000), ("百", 100), ("十", 10)]:
        if unit in token:
            prefix, token = token.split(unit, 1)
            if prefix and (len(prefix) != 1 or prefix not in SMALL):
                return None
            total += (SMALL.index(prefix) if prefix else 1) * knot
    if token and (len(token) != 1 or token not in SMALL):
        return None
    return str(total + (SMALL.index(token) if token else 0))


def normalized_label(label):
    label = label.strip()
    if label.startswith("第"):
        label = label[1:].replace("条", "")
    values = [simple_number(x) for x in re.split("[のノ]", label)]
    return "_".join(values) if all(x is not None for x in values) else None


def natural_key(text):
    result = 1
    for byte in text.encode():
        result = 256 * result + byte
    return result


def audit(data, db_path, certs, output):
    db = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    archive = zipfile.ZipFile(data / "bulk.zip")
    manifest = json.loads((certs / "manifest.json").read_bytes())
    errors = []
    attempted, verified, normalized_unknown = 0, 0, 0

    @lru_cache(maxsize=12)
    def load(revision):
        source, locator, digest = db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?",
                                             (revision,)).fetchone()
        raw = archive.read(locator) if source == "bulk" else (data / "api/text" / f"{revision}.xml").read_bytes()
        if sha256(raw).hexdigest() != digest or b"<!DOCTYPE" in raw.upper():
            raise ValueError(f"Unaccepted source {revision}")
        document = minidom.parseString(raw)
        return document.getElementsByTagName("Law")[0]

    @lru_cache(maxsize=1024)
    def scope_numbers(revision, scope):
        root = node_at(load(revision), scope)
        out = []
        consolidated = False
        for unit in root.getElementsByTagName("*"):
            if unit.tagName not in {"Article", "Paragraph"}:
                continue
            parent = unit.parentNode
            while parent is not root and parent.tagName in {"Part","Chapter","Section","Subsection","Division"}:
                parent = parent.parentNode
            if parent is root:
                consolidated = True
                if unit.tagName == "Article" and unit.getAttribute("Num"):
                    out.append(unit.getAttribute("Num"))
        if root.tagName == "MainProvision" and not consolidated:
            raise ValueError("Cannot audit absence in an unavailable main provision")
        return {natural_key(number) for number in out}

    for module in manifest["modules"]:
        if not module["verified"]:
            continue
        raw = (certs / module["module"]).read_bytes()
        if sha256(raw).hexdigest() != module["sha256"]:
            errors.append([module["module"], "module checksum"])
            continue
        lean = raw.decode()
        indexes = {key: set(json.loads(numbers)) for key,numbers in INDEX.findall(lean)}
        absences = {identifier: (int(n), key) for identifier,n,key in ADDRESS.findall(lean)}
        for identifier in module["findings"]:
            attempted += 1
            rev, path, encoded, certificate = db.execute(
                "SELECT revision,path,evidence,certificate FROM finding WHERE id=?", (identifier,)).fetchone()
            e = json.loads(encoded)
            claim = e["claim"][0]
            try:
                if certificate != module["module"] or not re.search(rf"^theorem cert_{identifier} :", lean, re.M):
                    raise ValueError("certificate binding")
                node = node_at(load(rev), path)
                if claim == "absent":
                    number, k = absences[identifier]
                    a,b = e["span"]
                    if text(node)[a:b] != e["quote"] or number != natural_key(e["article"]):
                        raise ValueError("citation text or target number")
                    citation_number = JAPANESE_ADDRESS.findall(e["quote"])
                    if citation_number:
                        normal = normalized_label(citation_number[-1])
                        if normal is None:
                            normalized_unknown += 1
                        elif normal != e["article"]:
                            raise ValueError("independent citation ordinal disagreement")
                    else:
                        normalized_unknown += 1
                    full = scope_numbers(e["target_revision"], e["target_scope"])
                    if number in full or indexes[k] != full:
                        raise ValueError("incomplete article index")
                elif claim == "different":
                    tag = {"Paragraph": "ParagraphNum"}.get(node.tagName, node.tagName+"Title")
                    printed = text(children(node, tag)[0])
                    if node.getAttribute("Num") != e["xml_num"] or printed != e["printed_label"]:
                        raise ValueError("number or printed label mismatch")
                    normal = normalized_label(printed)
                    if normal is None:
                        normalized_unknown += 1
                    elif normal != e["normalized_label"]:
                        raise ValueError("independent numeral disagreement")
                elif claim == "duplicate":
                    address = e["address"]
                    nodes = [node_at(load(rev), p) for p in e["paths"]]
                    if len({id(n) for n in nodes}) < 2:
                        raise ValueError("duplicate addresses need distinct XML nodes")
                    for item in nodes:
                        if assigned_scope(item) != address[0]:
                            raise ValueError("address scope mismatch")
                        nums = {"Article": "", "Paragraph": "", "Item": ""}
                        while item.tagName not in {"MainProvision", "SupplProvision"}:
                            if item.tagName in nums:
                                nums[item.tagName] = item.getAttribute("Num")
                            item = item.parentNode
                        if list(nums.values()) != address[1:]:
                            raise ValueError("independent address disagreement")
                elif claim == "descending":
                    prior = node_at(load(rev), e["prior_path"])
                    if prior.parentNode is not node.parentNode or prior.getAttribute("Num") != e["prior_number"] or node.getAttribute("Num") != e["number"]:
                        raise ValueError("sibling evidence disagreement")
                elif claim == "empty-interval":
                    start,end,quote,*_ = e["span"]
                    if text(node)[start:end] != quote:
                        raise ValueError("interval source mismatch")
                else:
                    raise ValueError("unknown claim")
            except (ValueError, IndexError, KeyError, AttributeError) as error:
                errors.append([identifier, str(error)])
            else:
                verified += 1
    # A Check can report source binding even when a linguistic assumption is open.
    result = {"attempted": attempted, "source_bindings_verified": verified, "errors": errors,
              "numbers_outside_independent_normalizer": normalized_unknown}
    write_atomic(output, json_bytes(result))
    print(f"Independent proof provenance: {verified}/{attempted}")
    return bool(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--certs", type=Path, default=Path("data/certificates"))
    parser.add_argument("--out", type=Path, default=Path("evidence/certificate-audit.json"))
    args = parser.parse_args()
    raise SystemExit(audit(args.data,args.db,args.certs,args.out))


if __name__ == "__main__":
    main()
