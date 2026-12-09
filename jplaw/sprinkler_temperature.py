"""Replay fractional marked-temperature gaps in the sprinkler test schedule."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.SprinklerTemperatureCertificates"
SPEC = {"revision": "340M50000008002_20250730_507M60000008073",
        "sha256": "ff851ba877bb390f781d279e9c24e635e9cb4fadf343aa189742573d5458c1bc"}
MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
ROW = re.compile(r"/TableRow\[(\d+)\]/TableColumn\[(\d+)\]/Sentence\[1\]")
RANGE = re.compile(rf"(?:({NUM})度以上)?(?:({NUM})度(以下|未満))?")
DIRECT_ARTICLE = re.compile(re.escape(MAIN) + r"/Article\[[1-9]\d*\]")


def interval(text):
    match = RANGE.fullmatch(text)
    if not match or not any(match.groups()):
        raise ValueError(f"Unsupported marked-temperature range: {text}")
    lower, upper, comparison = match.groups()
    return [int(number(lower)) if lower else None, int(number(upper)) if upper else None, comparison == "以下"]


def selected_rows(schedule, twice_value):
    rows = []
    for row in schedule:
        lo, hi, inclusive = row["range"]
        if (lo is None or 2 * lo <= twice_value) and (hi is None or twice_value < 2 * hi or inclusive and twice_value == 2 * hi):
            rows.append(row["value"]["text"])
    return rows


def projection(raw):
    _, nodes, text = independent(raw, extra_kinds={"Sentence"})

    def read(path, expected=None):
        kind, _, deleted, hidden, quoted = nodes[path]
        if kind != "Sentence" or deleted or hidden or quoted:
            raise ValueError(f"Inoperative marked-temperature sentence: {path}")
        if expected is not None and text[path] != expected:
            raise ValueError(f"The reviewed marked-temperature wording changed: {path}")
        return {"path": path, "text": text[path]}

    def schedule(owner, right_header):
        base = f"{owner}/TableStruct[1]/Table[1]"
        rows = {}
        for path in text:
            if not path.startswith(base + "/"):
                continue
            match = ROW.fullmatch(path.removeprefix(base))
            if not match:
                raise ValueError(f"A table cell has unsupported structure: {path}")
            row_number, column_number = map(int, match.groups())
            rows.setdefault(row_number, {})[column_number] = read(path)
        if sorted(rows) != list(range(1, len(rows) + 1)) or any(set(row) != {1, 2} for row in rows.values()):
            raise ValueError("The complete two-column table could not be reconstructed")
        headers = [rows[1][column]["text"] for column in (1, 2)]
        if headers != ["標示温度の区分", right_header]:
            raise ValueError(f"The table addresses distinct dimensions: {owner}")
        return [{"selector": part[1], "range": interval(part[1]["text"]), "value": part[2]}
                for pos, part in sorted(rows.items()) if pos > 1]

    def printed_article(number):
        path, = [p for p, node in nodes.items() if DIRECT_ARTICLE.fullmatch(p)
                 and node == ("Article", number, 0, 0, 0)]
        return {"number": number, "path": path}

    articles = {name: printed_article(number) for name, number in
                (("definition", "2"), ("water", "5"), ("wax", "5_2"), ("marking", "15"))}
    definition = articles["definition"]["path"] + "/Paragraph[1]/Item[8]/ItemSentence[1]"
    water = articles["water"]["path"] + "/Paragraph[1]"
    wax = articles["wax"]["path"] + "/Paragraph[1]"
    marking = articles["marking"]["path"] + "/Paragraph[2]"
    wax_table = schedule(wax + "/Item[1]", "試験温度")
    water_table = schedule(water, "試験温度")
    marking_table = schedule(marking, "色別")
    constraints = []
    for left, right in zip(wax_table, wax_table[1:]):
        _, hi, closed = left["range"]
        lo, _, _ = right["range"]
        if hi is None or lo is None or not closed or hi + 1 != lo:
            raise ValueError("The adjacent integer endpoints differ from the reviewed pattern")
        twice = hi + lo
        wax_selected = selected_rows(wax_table, twice)
        water_selected = selected_rows(water_table, twice)
        marking_selected = selected_rows(marking_table, twice)
        if wax_selected or len(water_selected) != 1 or len(marking_selected) != 1:
            raise ValueError("The half-degree witness is outside the reviewed boundaries")
        constraints.append({"between_degrees": [hi, lo], "twice_marked_temperature": twice,
                            "article_5_2_test_temperatures": wax_selected,
                            "article_5_table_temperatures_before_minimum": water_selected,
                            "article_15_table_colours_before_exception": marking_selected})
    if not constraints:
        raise ValueError("The wax schedule has no adjacent boundaries")
    first_degree = wax_table[0]["range"][0]
    last_degree = wax_table[-1]["range"][1]
    if first_degree is None or last_degree is None or not wax_table[-1]["range"][2]:
        raise ValueError("The wax temperature schedule has a different finite domain")
    if any(len(selected_rows(wax_table, 2 * degree)) != 1 for degree in range(first_degree, last_degree + 1)):
        raise ValueError("The bounded integer temperature schedule differs from the reviewed coverage")
    return {
        "printed_articles": articles,
        "definition": [read(definition + "/Column[1]/Sentence[1]", "標示温度"),
                       read(definition + "/Column[2]/Sentence[1]", "ヘッドが作動する温度又はカバーが離脱する温度としてあらかじめ当該ヘッド又はカバーに表示された温度をいう。")],
        "wax_scope": read(wax + "/ParagraphSentence[1]/Sentence[1]", "ワックスによるコーティングを施したヘッド（第一号において「ワックスヘッド」という。）は、次の各号に適合するものでなければならない。"),
        "wax_test_1": read(wax + "/Item[1]/ItemSentence[1]/Sentence[1]", "ワックスヘッドを次の表の上欄に掲げる標示温度の区分に応じ同表下欄に掲げる試験温度に九十日間放置した後、ワックスに割れ、剝がれ又は流動が生じないこと。"),
        "wax_test_3": read(wax + "/Item[3]/ItemSentence[1]/Sentence[1]", "金属又はガラス製で蓋のない円筒容器に、五十ミリリットルのワックス試験片を置き、第一号の表の上欄に掲げる標示温度の区分に応じ同表下欄に掲げる試験温度で加熱器に九十日間放置し、七日ごとに二時間から四時間放冷した場合、ワックスに割れ又は剝がれが生じないこと。"),
        "water_test": read(water + "/ParagraphSentence[1]/Sentence[1]"),
        "marking_rule": [read(marking + f"/ParagraphSentence[1]/Sentence[{i}]") for i in (1, 2)],
        "wax_table": wax_table, "water_table": water_table, "marking_table": marking_table,
        "fractional_witnesses": constraints,
        "integer_domain": {"first_degree": first_degree, "last_degree": last_degree,
                           "exactly_one_row": last_degree - first_degree + 1},
    }


def run(root, db, *, offline):
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        metadata = dict(connection.execute("SELECT key,value FROM run_metadata"))
        revision, = connection.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced' AND repeal='None'",
                                       (SPEC["revision"].split("_")[0],)).fetchone()
        if revision != SPEC["revision"] or metadata["index_ready"] != "1" or digest(root / "bulk.zip") != metadata["bulk_sha256"]:
            raise ValueError("The pinned source snapshot differs")
        locator, checksum = connection.execute("SELECT locator,sha256 FROM revision WHERE id=? AND source='bulk'", (revision,)).fetchone()
    with ZipFile(root / "bulk.zip") as archive:
        member = archive.read(locator)
    if sha256(member).hexdigest() != checksum:
        raise ValueError("The XML member differs from the pinned edition")
    api_raw, api = xml_record(root, SPEC, offline=offline)
    bulk, comparison = projection(member), projection(api_raw)
    if bulk != comparison:
        raise ValueError("The e-Gov XML distributions disagree")
    return {"asof": metadata["asof"], "bulk_sha256": metadata["bulk_sha256"], "revision": revision,
            "sources": {"bulk_member": {"locator": locator, "sha256": checksum}, "api": api},
            "status": "unassigned-table-input-if-fractional-marked-temperatures-admissible",
            "legal_applicability": "unverified", "projection": bulk,
            "assumptions": ["the witness temperature is admissible and the item is a wax-coated sprinkler head",
                            "apply the temperature selectors exactly as written without rounding",
                            "no verified approval practice or other rule establishes that a fractional marking is permitted",
                            "Article 5 uses the lower of its selected table temperature and the marked temperature minus fifteen degrees",
                            "Article 15 has an exception for a marking that remains recognizable after operation"]}


def encode_row(row):
    low, high, closed = row["range"]
    def optional(bound):
        return "none" if bound is None else f"some {2 * bound}"
    return f"⟨{optional(low)}, {optional(high)}, {str(closed).lower()}, {lean_string(row['value']['text'])}⟩"


def generate(report):
    model = report["projection"]
    fingerprint = sha256(json_bytes(report)).hexdigest()
    bindings, declarations = {}, []
    for row in model["fractional_witnesses"]:
        twice = row["twice_marked_temperature"]
        binding = {"report_sha256": fingerprint, "revision": report["revision"], "twice_marked_temperature": twice,
                   "kind": "half-degree-unassigned"}
        key = sha256(json_bytes(binding)).hexdigest()
        bindings[key] = binding
        water = lean_list(row["article_5_table_temperatures_before_minimum"], lean_string)
        marking = lean_list(row["article_15_table_colours_before_exception"], lean_string)
        declarations.append(f"theorem cert_{key} :\n  pick wax {twice} = [] ∧ pick water {twice} = {water} ∧ pick marking {twice} = {marking} := ⟨rfl, rfl, rfl⟩\n#print axioms cert_{key}")
    domain = model["integer_domain"]
    start, count = domain["first_degree"], domain["exactly_one_row"]
    binding = {"report_sha256": fingerprint, "revision": report["revision"], "integer_domain": domain,
               "kind": "bounded-integer-exactly-one-row"}
    key = sha256(json_bytes(binding)).hexdigest()
    bindings[key] = binding
    declarations.append(f"theorem cert_{key} :\n  (List.range {count}).all (fun i => (pick wax (2 * ({start} + i))).length == 1) = true := rfl\n#print axioms cert_{key}")
    definitions = "\n".join(f"def {name} : List ScheduleRow := {lean_list(model[name + '_table'], encode_row)}" for name in ("wax", "water", "marking"))
    return (f"""namespace {NAMESPACE}
set_option maxRecDepth 8192

structure ScheduleRow where
  lower : Option Nat
  upper : Option Nat
  inclusive : Bool
  value : String

def ScheduleRow.matches (x : Nat) (r : ScheduleRow) : Bool :=
  (r.lower.all (fun lo => lo ≤ x)) &&
  (r.upper.all (fun hi => x < hi || (r.inclusive && x == hi)))

def pick (rows : List ScheduleRow) (x : Nat) : List String :=
  (rows.filter (ScheduleRow.matches x)).map ScheduleRow.value

{definitions}

""" + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = run(args.data, args.db, offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")), "bindings": bindings})
    artifacts = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The law, model or proof bytes differ from the retained replay")
    with TemporaryDirectory() as directory:
        candidate = Path(directory) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(bindings), "axiom-free fractional marked-temperature witness certificates")


if __name__ == "__main__":
    main()
