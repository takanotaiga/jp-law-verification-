"""Reconstruct the recovery-tax substitution table and bind its 40-3-3 selectors."""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, key, number
from .counted_reference_index import source_bytes
from .enactment_replay import revision_day
from .enactments import house_document
from .history_text import read_history_body
from .index import visible
from .local_tax_substitution_table import Cell, active_main_paragraphs, upper_cell
from .prove import check, lean_list, lean_string
from .source import API, api_law, digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.ReconstructionTaxSubstitutionCertificates"
HOST = "423AC0000000117"
TARGET = "332AC0000000026"
TARGET_NAME = "租税特別措置法"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/22120260331012.htm"
HOUSE_HASH = "3aa477858c316dc2a465e1cf5dc42c72021080c7a3a31b060bff837b40ee23bd"
INTRO = "この章の規定の適用がある場合における次の表の第一欄に掲げる法律の適用については、同表の第二欄に掲げる規定中同表の第三欄に掲げる字句は、同表の第四欄に掲げる字句とする。"
HEADINGS = ["第一欄", "第二欄", "第三欄", "第四欄"]
ARTICLE_PARAGRAPH = re.compile(rf"第({NUM})条((?:[のノ]{NUM})*)第({NUM})項")
ITEM = re.compile(rf"第({NUM})号")
PARAGRAPH = re.compile(rf"第({NUM})項")
CONNECTOR = re.compile(r"及び|並びに|、")
PATH_ROW = re.compile(r"/TableRow\[(\d+)\]/TableColumn\[\d+\]$")
ARTICLE_TARGET = "40_3_3"
TARGET_PARAGRAPHS = ("22", "23", "25", "26")
DAYS = ("20261201", "20270101", "20280101")
AMENDMENT = "508AC0000000012"
API_HASHES = {
    f"{HOST}_20261201_{AMENDMENT}": "90edc60d03fdb4575415e90ede654273f4e40d919f1269261cbad6e27664cc70",
    f"{HOST}_20270101_{AMENDMENT}": "c3ce19eb660cd4255d6627503aa49284e8554ddc9c83e3854a163ec2b64d0e5c",
    f"{HOST}_20280101_{AMENDMENT}": "b24618d4b824d73912dbff0b5ff3e6e7db9ae87a4c57e0061a964e1ae41ca137",
    f"{TARGET}_20261201_{AMENDMENT}": "dd81fe15cf555a4530864a64c2250eb1aa2e0a9cecd57f6cc5ca35c07795a275",
    f"{TARGET}_20270101_{AMENDMENT}": "fce36ae3f1af7762f0cd48aa7b5e71e68479a5978db44fc5772a163cf58c183e",
    f"{TARGET}_20280101_{AMENDMENT}": "73bfed7862ded9735f136e1eaed827118d60acf5b84a377a2305e4413b361609",
}


def align_four_columns(table, path, nodes, sentences):
    grid, physical = {}, []
    rows = list(table)
    if not rows or any(row.tag != "TableRow" for row in rows):
        raise ValueError(f"Expected an ordinary row-based substitution table: {path}")
    for row_number, row in enumerate(rows, 1):
        column = 1
        for ordinal, element in enumerate(row, 1):
            if element.tag != "TableColumn" or tuple(item.tag for item in element) != ("Sentence",):
                raise ValueError(f"Only one sentence in each raw table column is supported: {path} row {row_number}")
            while (row_number, column) in grid:
                column += 1
            source = f"{path}/TableRow[{row_number}]/TableColumn[{ordinal}]"
            intro = source + "/Sentence[1]"
            node = nodes.get(intro)
            text = visible(element[0])
            if node is None or node[0] != "Sentence" or any(node[2:]) or text != sentences[intro]:
                raise ValueError(f"Independent XML sentence or active flags differ: {source}")
            width, height = (int(element.get(key, "1")) for key in ("colspan", "rowspan"))
            if not 0 < width <= 4 or not 0 < height <= len(rows) - row_number + 1:
                raise ValueError(f"Invalid table span at {source}")
            cell = Cell(source, text, dict(element.attrib))
            physical.append(cell)
            for target_row in range(row_number, row_number + height):
                for target_column in range(column, column + width):
                    position = target_row, target_column
                    if target_column > 4 or position in grid:
                        raise ValueError(f"The grid cell overlaps or exceeds four columns: {source}")
                    grid[position] = cell
            column += width
        if any((row_number, c) not in grid for c in range(1, 5)):
            raise ValueError(f"An uncovered logical table cell remains: {path}, row {row_number}")
    if [grid[1, i].text for i in range(1, 5)] != HEADINGS:
        raise ValueError(f"The four-column reading/substitution headings differ: {path}")
    return grid, physical, len(rows)


def selectors(text):
    root = ARTICLE_PARAGRAPH.match(text)
    if root is None:
        raise ValueError(f"An explicit article and paragraph must establish the sequence: {text}")
    article, paragraph = key(root[1], root[2]), number(root[3])
    position, item = root.end(), ""
    if text.startswith("各号", position):
        item, position = "each-item", position + len("各号")
    elif leading := ITEM.match(text, position):
        item, position = number(leading[1]), leading.end()
    result = [{"span": [0, position], "quote": text[:position], "article": article, "paragraph": paragraph, "item": item}]
    while position < len(text):
        connector = CONNECTOR.match(text, position)
        if connector is None:
            raise ValueError(f"Unsupported selector connector: {text[position:]}")
        start = connector.end()
        if followed := PARAGRAPH.match(text, start):
            paragraph, item = number(followed[1]), ""
        elif (followed := ITEM.match(text, start)) and item and item != "each-item" and connector[0] == "及び":
            item = number(followed[1])
        else:
            raise ValueError(f"The omitted hierarchy remains ambiguous: {text[start:]}")
        position = followed.end()
        result.append({"span": [start, position], "quote": text[start:position],
                       "article": article, "paragraph": paragraph, "item": item})
    return result


def projection(raw, revision):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    law = ET.fromstring(raw)
    if law.tag != "Law":
        law = api_law(raw, revision)
    intro, = [path for path, text in sentences.items() if text == INTRO and not any(nodes[path][2:])]
    owner = intro.split("/ParagraphSentence[")[0]
    article = owner.rsplit("/", 1)[0]
    if nodes.get(article) != ("Article", "33", 0, 0, 0) or nodes.get(owner) != ("Paragraph", "1", 0, 0, 0):
        raise ValueError("The reading-substitution instruction must be Article 33(1)")
    table_path = owner + "/TableStruct[1]/Table[1]"
    table = law.find(table_path.removeprefix("/Law[1]/"))
    if table is None:
        raise ValueError("The raw table is absent from the instruction's XML paragraph")
    grid, physical, rows = align_four_columns(table, table_path, nodes, sentences)
    groups, modes, selected, unresolved_scopes = Counter(), Counter(), [], []
    for row in range(2, rows + 1):
        try:
            heading, bridge = upper_cell(grid, row)
        except ValueError:
            unresolved_scopes.append({"row": row, "column_1_path": grid[row, 1].path})
            continue
        groups[heading.text] += 1
        origin = int(PATH_ROW.search(heading.path)[1])
        mode = "open-border" if len(bridge) > 1 else ("rowspan" if row != origin else "explicit")
        modes[mode] += 1
        if heading.text != TARGET_NAME:
            continue
        source = grid[row, 2]
        if not source.text.startswith("第四十条の三の三"):
            continue
        selected.append({"row": row, "column_1_title": heading.text, "scope_mode": mode,
                         "border_chain": [asdict(cell) for cell in reversed(bridge)],
                         "column_2": {"path": source.path + "/Sentence[1]", "text": source.text},
                         "column_3": asdict(grid[row, 3]), "column_4": asdict(grid[row, 4]),
                         "selectors": selectors(source.text)})
    if sum(groups.values()) + len(unresolved_scopes) != rows - 1:
        raise ValueError("First-column scope accounting does not cover the raw table")
    if len(selected) != 2:
        raise ValueError("The pinned Article 40-3-3 selector cohort has changed")
    return {"instruction": {"path": intro, "quote": INTRO}, "table_path": table_path, "table_rows_with_header": rows,
            "physical_cell_count": len(physical), "physical_rowspan_count": sum("rowspan" in cell.attributes for cell in physical),
            "geometry_sha256": sha256(json_bytes([asdict(cell) for cell in physical])).hexdigest(),
            "first_column_groups": dict(groups), "row_scope_modes": dict(modes), "unverified_scopes": unresolved_scopes,
            "article_40_3_3_rows": selected}


def target_addresses(raw):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    found = {}
    for number_, paragraph in active_main_paragraphs(nodes, ARTICLE_TARGET, TARGET_PARAGRAPHS):
        prefix = re.compile(re.escape(paragraph) + r"/Item\[[1-9]\d*\]")
        items = [(node[1], path) for path, node in nodes.items() if node[0] == "Item" and prefix.fullmatch(path)]
        if any(any(nodes[path][2:]) or not n.isdigit() for n, path in items) or len({n for n, _ in items}) != len(items):
            raise ValueError("A hidden, deleted, duplicate or compound target item requires separate review")
        found[number_] = {"path": paragraph, "items": dict(items)}
    return found, nodes, sentences


def resolved_row(row, found, nodes, sentences):
    result = []
    for source in row["selectors"]:
        para = found[source["paragraph"]]
        item = source["item"]
        targets = (list(para["items"].items()) if item == "each-item" else [(item, para["items"][item])] if item else [("", para["path"])])
        if not targets:
            raise ValueError("An each-item selector requires a nonempty direct, active item list")
        for item_number, target in targets:
            prefix = re.compile(re.escape(target) + r"/(?:Paragraph|Item)Sentence\[1\](?:/Column\[[1-9]\d*\])?/Sentence\[[1-9]\d*\]")
            literal = row["column_3"]["text"]
            hits = [{"path": path, "span": list(hit.span())} for path, text in sentences.items()
                    if prefix.fullmatch(path) and not any(nodes[path][2:])
                    for hit in re.finditer(re.escape(literal), text)]
            result.append({"selector": source, "target": [ARTICLE_TARGET, source["paragraph"], item_number],
                           "target_path": target, "literal_matches": hits})
    return result


def primary_publication(root, before, after, *, offline):
    doc, source = house_document(root, HOUSE, offline=offline, expected=HOUSE_HASH, expanded_layout=True)
    anchors = {anchor: doc.paragraphs[doc.at(anchor)][1] for anchor in ("CA01241", "CA01267", "DA01610", "DA01614")}
    article = re.compile(r"^第[一二三四五六七八九十百]+条\s")
    latest, = [(a, t) for a, t in reversed(doc.paragraphs[:doc.at("CA01267")]) if article.match(t)][:1]
    replacement = re.search(r"「(第四十条の三の三[^」]+)」を「(第四十条の三の三[^」]+)」に", anchors["CA01267"])
    if (latest != ("CA01241", anchors["CA01241"]) or not latest[1].startswith("第十二条　東日本大震災からの復興のため")
            or not replacement or not before.startswith(replacement[1]) or before.replace(*replacement.groups(), 1) != after
            or anchors["DA01610"] != "五　次に掲げる規定　令和九年一月一日"
            or not anchors["DA01614"].startswith("ニ　第十二条の規定（同条中東日本大震災からの復興のため")
            or "特別措置法第六条第七号の改正規定を除く。" not in anchors["DA01614"]):
        raise ValueError("The official 2027 wording substitution and commencement must explain the projected difference")
    return {"source": source, "anchors": anchors, "affecting_act": AMENDMENT, "source_printed_article": "12",
            "old_fragment": replacement[1], "new_fragment": replacement[2], "effective_date_for_this_text_change": "2027-01-01"}


def revision_metadata(db, revision, checksum):
    source, locator, raw = db.execute("SELECT source,locator,metadata FROM revision WHERE id=?", (revision,)).fetchone()
    meta = json.loads(raw)
    return {"revision": revision, "source": source, "locator": locator, "sha256": checksum,
            "catalogue_date": meta.get("施行日"), "catalogue_remarks": meta.get("施行日備考"), "unenforced": meta.get("未施行")}


def api_record(root, revision, *, offline):
    url = f"{API}/law_data/{revision}?response_format=xml"
    expected = API_HASHES[revision]

    def validate(raw):
        api_law(raw, revision)
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"The exact official API revision differs: {revision}")
        meta = ET.fromstring(raw).find("revision_info")
        actual, scheduled, comment, status = (meta.findtext(key) or None for key in
            ("amendment_enforcement_date", "amendment_scheduled_enforcement_date",
             "amendment_enforcement_comment", "current_revision_status"))
        label = revision_day(revision)
        if actual != label and (actual or scheduled != label or not comment or status != "UnEnforced"):
            raise ValueError(f"The edition label has neither matching enforcement nor a stated scheduled date: {revision}")
        return {"enforcement_date": actual, "scheduled_date": scheduled, "enforcement_comment": comment,
                "revision_status": status}

    stored = read_history_body(root, revision)
    if stored is None:
        if offline:
            raise FileNotFoundError(revision)
        path = root / "api" / "historical-text" / f"{revision}.xml"
        fetch(url, path, lambda p: validate(p.read_bytes()))
        stored = path, path.read_bytes()
    path, raw = stored
    return raw, {"revision": revision, "sha256": expected, "url": url,
                 "archive": path.relative_to(root).as_posix(), **validate(raw)}


def run(root, db, raw_sample, raw_labels, *, offline):
    sample, labels = json.loads(raw_sample)["rows"]["anchor-19"], json.loads(raw_labels)["anchor-19"]
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta["index_ready"] != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
        raise ValueError("The pinned official corpus is required")
    current = {}
    for law in (HOST, TARGET):
        current[law], = db.execute("SELECT revision FROM inventory WHERE law=? AND asof=? AND status='CurrentEnforced' AND repeal='None'",
                                   (law, meta["asof"])).fetchone()
    if sample["revision"] != current[HOST] or current[HOST] != f"{HOST}_{DAYS[0]}_{AMENDMENT}" or current[TARGET] != f"{TARGET}_{DAYS[0]}_{AMENDMENT}":
        raise ValueError("The anchor must match the in-force source and target pair at the pinned snapshot")
    host_results, target_results = [], {}
    with ZipFile(root / "bulk.zip") as archive:
        host_ids = [r for r, in db.execute("SELECT id FROM revision WHERE law=? ORDER BY id", (HOST,))]
        if host_ids != [f"{HOST}_{day}_{AMENDMENT}" for day in DAYS]:
            raise ValueError("The source table edition census changed")
        for revision in host_ids:
            raw, checksum = source_bytes(root, archive, db, revision)
            table = projection(raw, revision)
            api_raw, api = api_record(root, revision, offline=offline)
            if table != projection(api_raw, revision):
                raise ValueError("Source table geometry or wording differs across official XML distributions")
            host_results.append({"source": revision_metadata(db, revision, checksum), "api": api, **table})
        target_ids = [r for r, in db.execute("SELECT id FROM revision WHERE law=? ORDER BY id", (TARGET,))]
        for revision in target_ids:
            raw, checksum = source_bytes(root, archive, db, revision)
            found, nodes, texts = target_addresses(raw)
            answers = [[resolved_row(row, found, nodes, texts) for row in version["article_40_3_3_rows"]] for version in host_results]
            reduced = [[[[hit["target"], hit["target_path"], len(hit["literal_matches"])] for hit in row]
                        for row in edition] for edition in answers]
            target_results[revision] = {"source": revision_metadata(db, revision, checksum), "target_paths": found,
                                        "host_cited_scope_and_match_counts": reduced}
            if revision in API_HASHES:
                raw_api, api = api_record(root, revision, offline=offline)
                api_found, api_nodes, api_texts = target_addresses(raw_api)
                api_answers = [[resolved_row(row, api_found, api_nodes, api_texts) for row in version["article_40_3_3_rows"]] for version in host_results]
                if api_found != found or api_answers != answers:
                    raise ValueError("The active target paths or literal matches differ across official distributions")
                host_id = f"{HOST}_{revision.split('_')[1]}_{AMENDMENT}"
                for i, host in enumerate(host_results):
                    if host["source"]["revision"] == host_id:
                        host["paired_target"] = {"revision": revision, "catalogue_pair_is_in_force": revision == current[TARGET],
                                                 "matches_by_row": answers[i]}
                target_results[revision]["api"] = api
    initial_row = host_results[0]["article_40_3_3_rows"][0]
    if (initial_row["column_2"] != {"path": sample["path"], "text": sample["text"]}
            or [s["quote"] for s in initial_row["selectors"]] != labels or initial_row["row"] != 73
            or int(PATH_ROW.search(initial_row["border_chain"][0]["path"])[1]) != 20):
        raise ValueError("The original fixed sample's source spans and first-column chain differ")
    original = primary_publication(root, initial_row["column_2"]["text"],
                                   host_results[1]["article_40_3_3_rows"][0]["column_2"]["text"], offline=offline)
    if host_results[1]["article_40_3_3_rows"] != host_results[2]["article_40_3_3_rows"]:
        raise ValueError("The two later source table layouts differ in the reviewed group")
    coverage = {str(i): dict(Counter(len(row["selectors"]) for row in host["article_40_3_3_rows"]))
                for i, host in enumerate(host_results)}
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "sample_sha256": sha256(raw_sample).hexdigest(),
            "sample_labels_sha256": sha256(raw_labels).hexdigest(), "source_editions": host_results,
            "target_editions": target_results, "target_scope_lexical_group_count_by_host_row": coverage,
            "official_wording_change": original,
            "limitations": ["only Article 33(1)'s four-column table and direct Article 40-3-3 selectors under the carried Tax Special Measures Act heading",
                            "future indexed editions are retained as projections with their catalogue remarks",
                            "crossing all indexed target revisions checks address sensitivity; only the current pair is asserted as operative on the snapshot",
                            "literal text matches and expanded each-item scope do not decide eligibility or the legal effect of a particular transaction"]}


MODEL = """structure Edge where
  row : Nat
  text : String
  topOpen : Bool
  bottomOpen : Bool

def follows (previous current : Edge) : Bool :=
  current.row == previous.row + 1 && current.text == "" && previous.bottomOpen && current.topOpen

def walk : Edge → List Edge → Bool
  | _, [] => true
  | previous, current :: rest => follows previous current && walk current rest

def carried (title : String) : List Edge → Bool
  | [] => false
  | first :: rest => first.text == title && walk first rest

def exact (text : String) (first last : Nat) (quote : String) : Bool :=
  ((text.toList.drop first).take (last - first)) == quote.toList
"""


def generate(report):
    clauses, bindings = {}, {}
    for index, edition in enumerate(report["source_editions"]):
        row = edition["article_40_3_3_rows"][0]
        chain = []
        for edge in row["border_chain"]:
            attributes = edge["attributes"]
            number_ = int(PATH_ROW.search(edge["path"])[1])
            top = str(attributes.get("BorderTop") == "none").lower()
            bottom = str(attributes.get("BorderBottom") == "none").lower()
            chain.append(f"⟨{number_}, {lean_string(edge['text'])}, {top}, {bottom}⟩")
        clauses[f"host-{index}-scope"] = f"carried {lean_string(row['column_1_title'])} {lean_list(chain, str)} = true"
        exact_spans = []
        for row in edition["article_40_3_3_rows"]:
            original = lean_string(row["column_2"]["text"])
            for s in row["selectors"]:
                start, stop = s["span"]
                exact_spans.append(f"exact {original} {start} {stop} {lean_string(s['quote'])}")
        clauses[f"host-{index}-spans"] = f"({lean_list(exact_spans, str)} : List Bool).all id = true"
    def addresses(rows):
        return lean_list(rows, lambda hit: lean_list(hit[0], lean_string))
    equality = []
    for edition in report["target_editions"].values():
        source, next_, later = [host[0] for host in edition["host_cited_scope_and_match_counts"]]
        item_numbers = lean_list(sorted(edition["target_paths"]["22"]["items"], key=int), lean_string)
        expected = lean_list([["40_3_3", "22", "1"], ["40_3_3", "22", "2"], ["40_3_3", "23", ""],
                              ["40_3_3", "25", ""]], lambda path: lean_list(path, lean_string))
        equality.append(f"decide (({item_numbers} : List String) = [\"1\", \"2\"] ∧ {addresses(source)} = {expected} ∧ "
                        f"{addresses(source)} = {addresses(next_)} ∧ {addresses(source)} = {addresses(later)})")
    clauses["explicit-items-and-each-item-scope-agree-in-target-census"] = f"({lean_list(equality, str)} : List Bool).all id = true"
    declarations = []
    fingerprint = sha256(json_bytes(report)).hexdigest()
    for kind, statement in clauses.items():
        binding = {"report_sha256": fingerprint, "kind": kind}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := rfl\n#print axioms cert_{identifier}")
    return (f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n\n{MODEL}\n"
            + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/citation-sample.json"))
    parser.add_argument("--labels", type=Path, default=Path("evidence/citation-labels.json"))
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = run(args.data, db, args.sample.read_bytes(), args.labels.read_bytes(), offline=args.offline)
    report = json_bytes(result)
    lean, bindings = generate(result)
    manifest = json_bytes({"report_sha256": sha256(report).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    artifacts = [(args.report, report), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The source and target table audit differs from the retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        restored, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not restored:
            raise SystemExit(output)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(result["source_editions"]), "source editions;", len(result["target_editions"]), "target editions;",
          len(bindings), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
