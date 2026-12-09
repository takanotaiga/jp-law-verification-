"""Verify foreign ship measurement fee conversion against the dated Japanese texts."""

import argparse
from fractions import Fraction
from hashlib import sha256
from html.parser import HTMLParser
from itertools import product
import json
from math import ceil
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import cohort
from .history_target_refresh import verify_source_spans
from .numbered_article import xml_article
from .prove import check, lean_list
from .source import fetch, json_bytes, write_atomic


DAY = "2016-04-01"
FEE_LAW = "132M10001000024"
BUDGET_ORDER = "322IO0000000165"
SHIP_LAW = {"revision": "132AC0000000046_20160401_426AC0000000069",
            "sha256": "4b2aca1e687b0bb1b9c929c8bed1bc362ac31642ef5caf4103b7e672c908cf1e"}
SOURCES = {
    "132M10001000024_20160401_428M60000800024": "040f56a69d252e5861eedd2407b4a51a744c00281cfd13db97ef195042dd363b",
    "132M10001000024_20160401_428M60000800025": "81d5de5c4ab37ad833887f9107fb540c4c1062ce31693037cafb2e76106efd9e",
}
MOF = {
    "html": ("69290a76e5887108bf33d64e972ba638fe8b07dc1521434b2e5876870020af67", "html"),
    "pdf": ("f680e2df715a4ca7c8ba27aa61b9c658b7c241070244b6c01fdd5ad86d2f7902", "pdf"),
}
RATE_PAGE = "https://www.mof.go.jp/about_mof/act/kokuji_tsuutatsu/kokuji/KO-20160311-0080."
# The HTML transport can append an Imperva resource immediately before the
# closing body. Only accept removal if the entire page then matches the pin.
NOTICE_TRAILER = re.compile(
    rb'<script type="text/javascript" src="/_Incapsula_Resource\?SWJIYLWA=[0-9a-f]+'
    rb'&ns=[0-9]+&cb=[0-9]+" async></script>(?=</body>\s*</html>\s*\Z)'
)
NAMESPACE = "JPVerify.ForeignMeasurementFeeCertificates"
RATE_PREFIX = "出納官吏事務規程（昭和二十二年大蔵省令第九十五号）第十四条及び第十六条に規定する外国貨幣換算率を定める等の件"
RATE_AMENDMENT = RATE_PREFIX + "（平成二十七年十二月財務省告示第四百号）の一部を次のように改正し、平成二十八年四月一日から適用する。"
RATE_EDIT = re.compile(rf"({NUM})中「([^」]+)」を「([^」]+)」に改める。")
RATE_WORDS = re.compile(rf"((?:{NUM}|○)+)([^○円]+?)につき本邦通貨((?:{NUM}|○)+)円")
CURRENCY_TEXT = re.compile(
    r"(?P<scope>外国ニ於テ測度又ハ改測ヲ受ケタル場合)ニ於ケル前条ノ測度手数料ハ"
    r"(?P<rate>外国貨幣換算率（予算決算及び会計令（昭和二十二年勅令第百六十五号）第百十四条ノ規定ニ基キ財務大臣ガ定ムル外国貨幣換算率ヲ謂フ以下同ジ）)"
    r"(?P<equivalence>ニ依リ換算シタル邦貨額ガ当該手数料ノ額ニ相当スル額ノ)"
    r"(?P<currency>当該領事館所在国ノ通貨)ヲ(?P<document>測度手数料納付書ニ添ヘテ)納付スベシ"
    r"此場合ニ於テ(?P<minimum>当該領事館所在国ノ通貨ノ最低単位ニ満タザル端数)アルトキハ"
    r"(?P<rounding>当該端数ヲ切捨テテ)当該手数料ヲ納付スルモノトス"
)
TABLE_TITLE = "外国における船舶総トン数測度手数料表（第五十条関係）"
TABLES = ("別表三", "別表三ノ二")
TONS = re.compile(r"([0-9０-９，,]+)トン(以上|未満)")
YEN = re.compile(r"([0-9０-９，,]+)円")
VESSEL_EXCLUSION = re.compile(
    rf"第四条乃至前条ノ規定ハ総トン数(?P<tonnage>{NUM})トン未満ノ船舶及ヒ"
    r"(?P<boat>端舟其他櫓櫂ノミヲ以テ運転シ又ハ主トシテ櫓櫂ヲ以テ運転スル舟)ニハ之ヲ適用セス"
)
UNVERIFIED = (
    "which currency and smallest payable unit apply to the individual payment",
    "which fee inputs and exceptions apply to an individual measurement",
    "full currency notice schedule beyond the two rows replaced on the given date",
    "citation-date text of Budget Order Article 114 and legal effect of transitional provisions",
)


class NoticeParagraphs(HTMLParser):
    """Read the legal-text block of the Ministry of Finance notice."""

    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.active = None
        self.paragraphs = []
        self.feed(raw.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            self.depth += 1 if self.depth or dict(attrs).get("id") == "main-base" else 0
        elif tag == "p" and self.depth:
            self.active = []

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
        elif tag == "p" and self.active is not None:
            self.paragraphs.append("".join(self.active).strip())
            self.active = None

    def handle_data(self, data):
        if self.active is not None:
            self.active.append(data)


def parse_quote(text):
    match = RATE_WORDS.fullmatch(text)
    if match is None:
        raise ValueError("Unsupported unit or currency quote in the notice")
    units, currency, yen = match.groups()
    quantities = [int(number(value.replace("○", "〇"))) for value in (units, yen)]
    if min(quantities) <= 0:
        raise ValueError("Exchange quote must state two positive amounts")
    return {"currency": currency, "currency_units": quantities[0], "yen": quantities[1], "text": text}


def parse_notice(raw, pdf_text):
    parts = NoticeParagraphs(raw).paragraphs
    required = ("平成２８年３月１１日財務省告示第８０号", "平成２８年４月１日適用", RATE_AMENDMENT)
    plain_pdf = re.sub(r"\s", "", pdf_text)
    if len(parts) != 7 or parts[2] != RATE_AMENDMENT or any(term not in plain_pdf for term in required):
        raise ValueError("The Ministry HTML and PDF do not establish the same amending notice")
    if any(term not in parts[1] for term in required[:2]):
        raise ValueError("The Ministry HTML does not establish the date and notice number")
    rows = []
    for line in parts[5:]:
        parsed = RATE_EDIT.fullmatch(line)
        if not parsed or line not in plain_pdf:
            raise ValueError("The HTML and PDF do not establish the same rate substitution")
        rows.append({"ordinal": int(number(parsed[1])), "directive": line,
                     "before": parse_quote(parsed[2]), "after": parse_quote(parsed[3])})
    if len(rows) != 2 or rows[0]["ordinal"] >= rows[1]["ordinal"]:
        raise ValueError("Unexpected or duplicated amended notice rows")
    return rows


def checked_notice_bytes(path, role, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() == expected:
        return raw
    if role == "html":
        canonical, removed = NOTICE_TRAILER.subn(b"", raw)
        if removed == 1 and sha256(canonical).hexdigest() == expected:
            return canonical
    raise ValueError(f"Ministry notice {role} digest mismatch")


def ministry_notice(root, *, offline):
    files = {}
    provenance = {}
    for role, (expected, extension) in MOF.items():
        dest = root / "mof" / f"KO-20160311-0080.{extension}"
        url = RATE_PAGE + extension

        if role == "html":
            received = dest.with_suffix(".html.raw")
            if not received.exists() and not dest.exists():
                if offline:
                    raise FileNotFoundError(dest)
                fetch(url, received, lambda path: checked_notice_bytes(path, role, expected))
            if received.exists():
                canonical = checked_notice_bytes(received, role, expected)
                if not dest.exists():
                    write_atomic(dest, canonical)
        elif not dest.exists():
            if offline:
                raise FileNotFoundError(dest)
            fetch(url, dest, lambda path: checked_notice_bytes(path, role, expected))
        if sha256(dest.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Stored ministry notice {role} digest mismatch")
        files[role] = dest
        provenance[role] = {"url": url, "sha256": expected, "local": dest.relative_to(root).as_posix()}
        if role == "html":
            provenance[role].update({
                "transport_local": received.relative_to(root).as_posix(),
                "canonicalization": "Only a single trailing Incapsula resource is removable, with exact whole-page digest replay.",
            })
    pdf = subprocess.run(["pdftotext", "-layout", str(files["pdf"]), "-"], check=True, capture_output=True,
                         text=True, encoding="utf-8", timeout=30)
    return {"authority": "Ministry of Finance Notice No. 80 of 2016", "date": DAY,
            "files": provenance, "quoted_rows": parse_notice(files["html"].read_bytes(), pdf.stdout)}


def printed(element):
    return "".join(element.itertext()).strip()


def integer(text, grammar, label=None):
    parsed = grammar.fullmatch(text)
    if not parsed or (label is not None and parsed[2] != label):
        raise ValueError(f"Unrecognized tariff quantity {text!r}")
    return int(parsed[1].replace("，", "").replace(",", ""))


def tariff_tables(raw):
    body = ET.fromstring(raw).find(".//Law/LawBody")
    _, _, sentences = independent(raw)
    output = []
    for index, table in enumerate(body.findall("AppdxTable"), 1):
        title = table.findtext("AppdxTableTitle")
        if title not in TABLES:
            continue
        path = f"/Law[1]/LawBody[1]/AppdxTable[{index}]/TableStruct[1]"
        structure = table.find("TableStruct")
        if table.findtext("RelatedArticleNum", "").strip() != TABLE_TITLE or structure is None:
            raise ValueError("Unbound foreign fee schedule")
        rows = list(structure.find("Table"))
        header = [printed(cell) for cell in rows[0]]
        if header != ["", "測度の種類", "新規測度又は全部改測", "一部改測"]:
            raise ValueError("Operation labels differ in fee schedule")

        result = []
        last_end = None
        carried = None
        end_of_partial_span = 0
        for row_index, row in enumerate(rows[2:], 3):
            within_span = row_index <= end_of_partial_span
            if row.tag != "TableRow" or len(row) != (3 if within_span else 4):
                raise ValueError("Fee schedule row is missing a logical column")
            cells = []
            for column, cell in enumerate(row, 1):
                sentence_path = f"{path}/Table[1]/TableRow[{row_index}]/TableColumn[{column}]/Sentence[1]"
                text = printed(cell)
                if (cell.tag != "TableColumn" or cell.get("colspan") is not None or
                        len(cell.findall("Sentence")) != 1 or sentences.get(sentence_path, "").strip() != text or
                        (column != 4 and cell.get("rowspan") is not None)):
                    raise ValueError("The fee schedule projection disagrees with its physical text")
                cells.append({"text": text, "path": sentence_path})
            lower = integer(cells[0]["text"], TONS, "以上")
            upper = integer(cells[1]["text"], TONS, "未満") if cells[1]["text"] else None
            if ((result and lower != last_end) or (upper is None) != (row_index == len(rows))
                    or (upper is not None and upper <= lower)):
                raise ValueError("Unexpected gap, overlap, or unbounded intermediate fee bracket")
            last_end = upper
            if not within_span:
                rowspan = int(row[3].get("rowspan", "1"))
                end_of_partial_span = row_index + rowspan - 1
                if rowspan < 1 or end_of_partial_span > len(rows):
                    raise ValueError("Partial measurement amount extends outside the table")
                carried = {**cells[3], "yen": integer(cells[3]["text"], YEN)}
            result.append({"tonnage": [lower, upper], "limits": cells[:2],
                           "full": {**cells[2], "yen": integer(cells[2]["text"], YEN)}, "partial": carried})
        if not result:
            raise ValueError("No foreign tonnage fee brackets")
        notes = [{"path": p, "text": v} for p, v in sentences.items() if p.startswith(path + "/Remarks[")]
        if not notes:
            raise ValueError("Related tariff remarks are missing")
        output.append({"title": title, "path": path, "brackets": result, "remarks": notes})
    if tuple(table["title"] for table in output) != TABLES:
        raise ValueError("Expected the two original foreign fee tables in article order")
    return output


def bind_law(raw, citation):
    row, = [row for row in xml_article(raw, "50_2") if row["address"] == ["2"]]
    matches = CURRENCY_TEXT.fullmatch(row["text"])
    if not matches or row["sentences"] != [citation["path"]]:
        raise ValueError("Article 50-2(2) or the cited passage differs from the reviewed scope")
    fee_authority, antecedent, _ = xml_article(raw, "50")
    if (not fee_authority["text"].startswith("船舶法第四条又ハ第九条ノ規定ニ依リ船舶ノ総トン数ノ測度又ハ改測ヲ受ケタルトキハ")
            or any(phrase not in antecedent["text"] for phrase in ("外国ニ於テ測度又ハ改測", "別表三外国", "別表三ノ二外国"))):
        raise ValueError("Article 50 no longer binds Ship Law Articles 4 and 9 to the foreign schedules")
    phrases = {role: {"span": list(matches.span(role)), "text": value} for role, value in matches.groupdict().items()}
    return {"clause": row, "fee_authority": fee_authority, "antecedent": antecedent,
            "phrases": phrases, "tariffs": tariff_tables(raw)}


def ship_scope(root, *, offline):
    raw, source = xml_record(root, SHIP_LAW, offline=offline)
    exclusion, = xml_article(raw, "20")
    text = VESSEL_EXCLUSION.fullmatch(exclusion["text"])
    measurement = xml_article(raw, "4")
    remeasurement = xml_article(raw, "9")
    predecessor = xml_article(raw, "19")
    prior_article = predecessor[0]["path"].rsplit("/", 1)[0]
    prior_parent, prior_index = prior_article.rsplit("[", 1)
    next_article = f"{prior_parent}[{int(prior_index[:-1]) + 1}]"
    if (source["date"] != DAY or not text or len(measurement) != 3 or len(remeasurement) != 2
            or exclusion["path"].rsplit("/", 1)[0] != next_article
            or not measurement[2]["text"].endswith("日本ノ領事ニ其船舶ノ総トン数ノ測度ヲ申請スルコトヲ得")
            or remeasurement[1]["text"] != "第四条第二項及ヒ第三項ノ規定ハ前項ノ場合ニ之ヲ準用ス"):
        raise ValueError("The concurrent statute does not establish the reviewed exclusions and foreign measurement route")
    return {"source": source, "exclusion": exclusion, "measurement": measurement, "remeasurement": remeasurement,
            "predecessor": predecessor, "exclusion_range": [4, 19], "minimum_tonnage": int(number(text["tonnage"])),
            "excluded_boat_description": text["boat"]}


def oracle(scope, fee, quote, minimum):
    """Independent evaluation of the encoded rule, using exact rational arithmetic."""
    edition, abroad, measuring = scope
    if edition is not True:
        return ["unknown"]
    if False in (abroad, measuring):
        return ["outOfScope"]
    if None in (abroad, measuring, fee, quote, minimum):
        return ["unknown"]
    currency_units, yen = quote
    minor, per_currency = minimum
    if min(currency_units, yen, minor, per_currency) <= 0:
        return ["unknown"]
    converted = Fraction(fee, 1) / Fraction(yen, currency_units)
    minimum_size = Fraction(minor, per_currency)
    exact_units = converted / minimum_size
    units = int(exact_units)
    left = exact_units - units
    remainder = left * (yen * minor)
    if not units * minimum_size <= converted < (units + 1) * minimum_size or remainder.denominator != 1:
        raise ValueError("Independent exact monetary calculation failed")
    return ["payment", units, remainder.numerator]


def matrix(report):
    for table in report["tariffs"]:
        for i, band in enumerate(table["brackets"], 1):
            for action in ("full", "partial"):
                for rate in report["rate_notice"]["quoted_rows"]:
                    quote = rate["after"]
                    for minimum in report["synthetic_minimum_units"]:
                        yield (f"{table['title']}:{i}:{action}:{rate['ordinal']}:{minimum}",
                               (True, True, True), band[action]["yen"], (quote["currency_units"], quote["yen"]), minimum)


def gates(report):
    band = report["tariffs"][0]["brackets"][0]
    quote = report["rate_notice"]["quoted_rows"][0]["after"]
    rate = (quote["currency_units"], quote["yen"])
    base = (band["full"]["yen"], rate, (1, 100))
    for i, scope in enumerate(product((True, False, None), repeat=3), 1):
        yield (f"scope:{i}", scope, *base)
    for i, (fee, rate, minimum) in enumerate((
            (None, rate, base[2]), (base[0], None, base[2]), (base[0], rate, None),
            (base[0], (0, rate[1]), base[2]), (base[0], (rate[0], 0), base[2]),
            (base[0], rate, (0, 100)), (base[0], rate, (1, 0))), 1):
        yield (f"missing-or-invalid:{i}", (True, True, True), fee, rate, minimum)


def vessel_cases(report):
    cutoff = report["vessel_scope"]["minimum_tonnage"]
    amounts = ((1000 * cutoff - 1, 1000), (cutoff, 1), (1000 * cutoff + 1, 1000), None, (cutoff, 0))
    band = report["tariffs"][0]["brackets"][0]
    quote = report["rate_notice"]["quoted_rows"][0]["after"]
    base = ((True, True, True), band["full"]["yen"], (quote["currency_units"], quote["yen"]), (1, 100))
    for index, (tonnage, boat) in enumerate(product(amounts, (True, False, None)), 1):
        if tonnage is None or tonnage[1] <= 0:
            size_allowed = None
        else:
            size_allowed = Fraction(*tonnage) >= cutoff
        if boat is True or size_allowed is False:
            allowed = False
        else:
            allowed = True if boat is False and size_allowed is True else None
        label = f"vessel-threshold:{index}"
        yield (label, cutoff, tonnage, boat, (label, *base), oracle((True, True, allowed), *base[1:]))


def project(root, index, *, offline):
    cites = [citation for law, _, citation in cohort(index) if law == BUDGET_ORDER and citation["asof"] == DAY
             and citation["revision"].startswith(FEE_LAW + "_")]
    actual_sources = {row["revision"]: row["source_sha256"] for row in cites}
    if actual_sources != SOURCES or len(cites) != len(SOURCES) or any(row["address"] != ["114", "", ""] for row in cites):
        raise ValueError("The expected source revisions and Article 114 citations do not match the index")
    bindings = []
    sources = []
    for citation in cites:
        raw, evidence = xml_record(root, {"revision": citation["revision"], "sha256": citation["source_sha256"]}, offline=offline)
        bindings.append(bind_law(raw, citation))
        sources.append({"source": evidence, "citation": citation})
    verify_source_spans(root, cites, explicit_addresses=True)
    left, right = bindings
    if left != right:
        raise ValueError("The two contemporary fee schedules or clauses disagree")
    notice = ministry_notice(root, offline=offline)
    scope = ship_scope(root, offline=offline)
    if any(table["brackets"][0]["tonnage"][0] != scope["minimum_tonnage"] for table in left["tariffs"]):
        raise ValueError("The tariff's lower boundary differs from the statutory tonnage threshold")
    report = {"date": DAY, "sources": sources, "rate_notice": notice, **left,
              "vessel_scope": scope,
              "synthetic_minimum_units": [[1, 100], [1, 20], [1, 1]], "unverified": list(UNVERIFIED),
              "legal_applicability": "unverified"}
    groups = list(matrix(report))
    controls = list(gates(report))
    vessels = list(vessel_cases(report))
    exact_count = 0
    floor_diffs = {"nearest_ties_up": 0, "ceiling": 0}
    for _, scope, fee, quote, minimum in groups:
        _, paid, remainder = oracle(scope, fee, quote, minimum)
        if remainder == 0:
            exact_count += 1
        denominator = quote[1] * minimum[0]
        exact = Fraction(fee * quote[0] * minimum[1], denominator)
        floor_diffs["nearest_ties_up"] += int(int(exact + Fraction(1, 2)) != paid)
        floor_diffs["ceiling"] += int(ceil(exact) != paid)
    report["checks"] = {
        "concurrent_official_xml_editions": len(sources),
        "tariff_values_from_distinct_cells": len({band[op]["path"] for tariff in left["tariffs"] for band in tariff["brackets"]
                                                  for op in ("full", "partial")}),
        "tariff_brackets": sum(len(table["brackets"]) for table in left["tariffs"]),
        "numerical_cases": len(groups), "scope_and_invalid_input_cases": len(controls), "exact_cases": exact_count,
        "statutory_vessel_threshold_cases": len(vessels),
        "rounded_cases": len(groups) - exact_count, "hypothetical_algorithm_counterexamples": floor_diffs,
    }
    report["examples"] = [{"case": label, "fee_yen": fee, "notice_quote": quote, "assumed_minimum_currency_unit": minimum,
                           "calculated": oracle(scope, fee, quote, minimum)}
                          for label, scope, fee, quote, minimum in groups[:len(notice["quoted_rows"]) * 3]]
    report["vessel_examples"] = [
        {"case": label, "gross_tonnage": tonnage, "excluded_boat": boat, "fee_yen": fee, "notice_quote": quote,
         "assumed_minimum_currency_unit": minimum, "calculated": expected}
        for label, _, tonnage, boat, (_, _, fee, quote, minimum), expected in vessels
    ]
    return report


def generate(report):
    declarations, proofs = [], {}
    fingerprint = sha256(json_bytes(report)).hexdigest()

    def add(kind, statement, proof="rfl", cases=()):
        binding = {"kind": kind, "date": report["date"], "report_sha256": fingerprint, "cases": list(cases)}
        identifier = sha256(json_bytes(binding)).hexdigest()
        if identifier in proofs:
            raise ValueError("Duplicate measurement fee certificate")
        proofs[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")

    def pair_lean(value):
        return "none" if value is None else f"some ⟨{value[0]}, {value[1]}⟩"

    def truth_lean(fact):
        return "." + {True: "yes", False: "no", None: "unknown"}[fact]

    def facts_lean(row):
        _, scope, fee, quote, minimum = row
        parts = [truth_lean(fact) for fact in scope]
        parts += ["none" if fee is None else f"some {fee}", pair_lean(quote), pair_lean(minimum)]
        return f"⟨{', '.join(parts)}⟩"

    def outcome_lean(outcome):
        case, *payload = outcome
        return f".{case}" if not payload else f".payment ⟨{payload[0]}, {payload[1]}⟩"

    def term(row):
        return f"({facts_lean(row)}, {outcome_lean(oracle(*row[1:]))})"

    add("universal-floor-bounds",
        "∀ {n d q r : Nat}, n = q * d + r → r < d → q * d ≤ n ∧ n < (q + 1) * d",
        "floorBounds")
    add("universal-maximal-payment",
        "∀ {n d q r x : Nat}, n = q * d + r → r < d → x * d ≤ n → x ≤ q",
        "maximumUnits")
    add("accepted-remainder-witness-establishes-bounds",
        "∀ {a : Floor} {n d : Nat}, a.certifies n d = true → a.units * d ≤ n ∧ n < (a.units + 1) * d",
        "certifiedBounds")
    rows = list(matrix(report))
    for first in range(0, len(rows), 48):
        batch = rows[first:first + 48]
        add(f"official-fees-and-amended-quotes-{first // 48 + 1}",
            f"checked {lean_list(batch, term)} = true", cases=(row[0] for row in batch))
    tests = list(gates(report))
    add("scope-and-invalid-inputs", f"checked {lean_list(tests, term)} = true", cases=(row[0] for row in tests))
    vessels = list(vessel_cases(report))
    vessel_terms = [f"(evaluateUnderShipLaw {cutoff} ({pair_lean(tonnage)}) {truth_lean(boat)} {facts_lean(row)}"
                    f" == {outcome_lean(expected)})" for _, cutoff, tonnage, boat, row, expected in vessels]
    add("ship-law-article-20-tonnage-and-boat-exclusions",
        f"(List.all {lean_list(vessel_terms, str)} id) = true", cases=(row[0] for row in vessels))
    prefix = f"""import JPVerify.ForeignMeasurementFee

namespace {NAMESPACE}
open ForeignMeasurementFee
set_option maxRecDepth 8192
set_option maxHeartbeats 0

private def checked (cases : List (Facts × Result)) : Bool :=
  cases.all fun (facts, expected) => evaluate facts == expected

"""
    return (prefix + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), proofs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    index = args.ndl_report.read_bytes()
    report = project(args.data, json.loads(index), offline=args.offline)
    report["inputs"] = {"ndl_report_sha256": sha256(index).hexdigest()}
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest()
                                             for name in ("lean-toolchain", "JPVerify/BondAdministration.lean",
                                                          "JPVerify/ForeignMeasurementFee.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("The archived foreign fee report and certificates differ from independent source replay")
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, timeout=160, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["checks"], len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
