"""Audit accounting, cash and consular applicability for dated conversion examples."""
import argparse
from base64 import b32encode
from datetime import date
from fractions import Fraction
from hashlib import sha1, sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .foreign_measurement_fee import oracle, project as fee_project
from .prove import check, lean_list
from .source import fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.CurrencyPaymentBasisCertificates"
NOTICE_DAY = "2016-04-01"
ARCHIVE = "https://web.archive.org/web/"
SOURCES = {
    "peru-law-30381.pdf": {
        "url": ARCHIVE + "20180219161604id_/http://www.leyes.congreso.gob.pe:80/Documentos/Leyes/30381.pdf",
        "sha256": "4210ba65b8fd5784aa7f4eb5b12df75a08e264f507070a12b8e07b48f55b9bde",
        "archive_sha1": "YMJNTXYJUPJGV4WZNDXIUDNQLVTLGPDT", "issuer": "Congreso de la República del Perú",
    },
    "peru-circular-002-2011.pdf": {
        "url": ARCHIVE + ("20120816100056id_/http://www.bcrp.gob.pe:80/docs/Transparencia/Normas-Legales/"
                          "Circulares/2011/Circular-002-2011-BCRP.pdf"),
        "sha256": "bca7cc46cfc214489d9534f5009d7ac6c3f3d01e74eaa91badc387e07d36bf4e",
        "archive_sha1": "B7ZQLGXF6BQPFHUNKE3Q5NJN7JT6EXDS", "issuer": "Banco Central de Reserva del Perú",
    },
    "peru-circular-033-2018.pdf": {
        "url": ARCHIVE + ("20190717190401id_/http://www.bcrp.gob.pe:80/docs/Transparencia/Normas-Legales/"
                          "Circulares/2018/circular-033-2018-bcrp.pdf"),
        "sha256": "3280cbe4521f0c62ea0645247ed14c11c5fe6fa85c6ccc8069d3b806bc871f46",
        "archive_sha1": "NEZAWPXIUXLIDI7FGWQPHZOD3NOVV46J", "issuer": "Banco Central de Reserva del Perú",
    },
    "peru-cusco-consular-2016.html": {
        "url": "https://www.pe.emb-japan.go.jp/itprtop_ja/00_000004.html",
        "sha256": "e839c19db2d8700cdc33ef48a41d0d2ad97aeac8e7d757a9f20fba725e9bb3f9",
        "issuer": "Embassy of Japan in Peru",
    },
    "south-sudan-bank-act-2011.pdf": {
        "url": ARCHIVE + "20210812215509id_/http://www.boss.gov.ss/reg/2011/TheBankofSouthSudanAct.2011.pdf",
        "sha256": "497eee7a3e1f8ff3510f70f6ba641f22c5cb754a8c32b208f5647aa02f2102bc",
        "archive_sha1": "JGOXAIQNZEIQ675CIHHBJCGAKRUDKCQU", "issuer": "Bank of South Sudan",
    },
    "south-sudan-consular-2025.pdf": {
        "url": "https://www.ss.emb-japan.go.jp/files/100875102.pdf",
        "sha256": "dc0451ddb676c23d0948a73c091c63cb14c7fdb5ffb9dab09a20c103fc61a77b",
        "issuer": "Embassy of Japan in South Sudan",
    },
}


class PageText(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.fragments = []
        self.feed(raw.decode("utf-8"))
        self.close()

    def handle_data(self, data):
        self.fragments.append(data)

    def text(self):
        return " ".join(" ".join(self.fragments).split())


def source_records(root, *, offline):
    def checked(path, record):
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != record["sha256"]:
            raise ValueError(f"Currency source SHA-256 differs for {record['url']}")
        expected_archive = record.get("archive_sha1")
        if expected_archive and b32encode(sha1(raw).digest()).decode("ascii") != expected_archive:
            raise ValueError(f"Currency source archive digest differs for {record['url']}")

    paths, records = {}, {}
    for name, source in SOURCES.items():
        path = root / "currency" / name
        if not path.exists():
            if offline:
                raise FileNotFoundError(path)
            fetch(source["url"], path, lambda candidate: checked(candidate, source))
        checked(path, source)
        paths[name] = path
        records[name] = {**source, "archive": path.relative_to(root).as_posix(), "bytes": path.stat().st_size}
    return paths, records


def pdf_text(path):
    return " ".join(subprocess.check_output(
        ["pdftotext", "-f", "1", "-l", "1", "-layout", str(path), "-"], text=True, encoding="utf-8", timeout=30
    ).split())


def scan_text(path, page, dpi, crop):
    coordinates = [value for flag, size in zip(("-x", "-y", "-W", "-H"), crop) for value in (flag, str(size))]
    picture = subprocess.check_output(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile",
                                       "-r", str(dpi), *coordinates, "-gray", str(path)], timeout=30)
    scanned = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"], input=picture,
                             check=True, capture_output=True, timeout=30, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    return " ".join(scanned.stdout.decode().split())


def excerpt(text, pattern):
    match = re.search(pattern, text)
    if match is None:
        raise ValueError(f"No exact source excerpt matches {pattern!r}")
    return match


def circulars(older, later, when):
    first = excerpt(older, r"Artículo 1\. Retirar de circulación las monedas de la denominación de S/\. (0,\d+) "
                    r"a partir del (\d+) de mayo de (\d{4})\.")
    accounts = excerpt(older, r"Artículo 2\. Mantener la denominación de S/\. (0,\d+) como unidad de cuenta, "
                       r"para efectos contables y para las transacciones que se pagan con medios diferentes al efectivo\.")
    exchange = excerpt(older, r"Artículo 3\. A partir del 1 de mayo de 2011 las monedas de S/\. 0,01 sólo podrán ser "
                       r"canjeadas, por su valor facial, por un plazo ilimitado, en las oficinas del Banco Central de Reserva "
                       r"del Perú o de las empresas del sistema financiero \(ESF\), en múltiplos de S/\. (0,\d+)\.")
    second = excerpt(later, r"Artículo 1\. Retirar de circulación las monedas de la denominación de S/ (0,\d+) a partir "
                     r"del (\d+) de enero de (\d{4})\.")
    retained = excerpt(later, r"Artículo 5\. El retiro de circulación previsto en la presente Circular no afecta el uso del "
                       r"céntimo de Sol y sus múltiplos como unidad de cuenta, ni para el pago de transacciones con medios diferentes al efectivo\.")
    cash_scope = excerpt(older, r"Artículo 4\. A partir del 1 de mayo de 2011, sólo para los pagos en efectivo y sobre el monto "
                         r"total a pagar, se procederá al redondeo tomando como referencia lo dispuesto en el Artículo 44° "
                         r"de la Ley N° 29571, Código de Protección y Defensa del Consumidor, que a la letra dice: "
                         r"“Se encuentra prohibido que los proveedores redondeen los precios en perjuicio del consumidor, "
                         r"salvo que éste manifieste expresamente su aceptación al momento de efectuar el pago del producto o servicio\.”")
    first_day = date(int(first[3]), 5, int(first[2]))
    second_day = date(int(second[3]), 1, int(second[2]))
    if not first_day <= date.fromisoformat(when) < second_day or first[1] != accounts[1] or exchange[1] != second[1]:
        raise ValueError("The circulars do not support the dated accounting and coin comparison")
    values = [[int(v.partition(",")[2]), 10 ** len(v.partition(",")[2])] for v in (accounts[1], exchange[1])]
    return {"one_cent_withdrawal_date": first_day.isoformat(), "five_cent_withdrawal_date": second_day.isoformat(),
            "accounting_unit": values[0], "cash_grid_comparison": values[1], "measurement_fee_minimum_unit": None,
            "2011_excerpts": [match[0] for match in (first, accounts, exchange, cash_scope)],
            "2018_excerpts": [match[0] for match in (second, retained)]}


def records(root, *, offline):
    paths, provenance = source_records(root, offline=offline)
    peruvian_law = "peru-law-30381.pdf"
    sudanese_law = "south-sudan-bank-act-2011.pdf"
    peru_crop = (140, 770, 575, 340)
    sudan_crop = (85, 450, 1020, 310)
    peru_scan = scan_text(paths[peruvian_law], 1, 180, peru_crop)
    sudan_scan = scan_text(paths[sudanese_law], 29, 145, sudan_crop)
    excerpt(peru_scan, r"(?i)divisible en 100 [“\"‘']?c[ée]ntimos")
    excerpt(sudan_scan, r"(?i)monetary unit is the South Sudanese pound")
    peru = circulars(pdf_text(paths["peru-circular-002-2011.pdf"]),
                     pdf_text(paths["peru-circular-033-2018.pdf"]), NOTICE_DAY)
    peru["law_30381"] = {
        "source": peruvian_law, "page": 1, "article": "2", "dpi": 180, "pixels": list(peru_crop),
        "publication_page": 568476, "method": "visually reviewed transcription with independent OCR cue",
        "excerpt": "el “Nuevo Sol” divisible en 100 “céntimos”, cuyo símbolo será “S/.”, de manera tal que toda referencia al Nuevo Sol se debe entender como Sol, cuyo símbolo es “S/”.",
    }
    cusco = PageText(paths["peru-cusco-consular-2016.html"].read_bytes()).text()
    peru["cusco_consular_event"] = {
        "source": "peru-cusco-consular-2016.html", "event": "2016-08-03", "scope": "passports and certificates",
        "date_excerpt": excerpt(cusco, r"2016年8月3日（水）").group(),
        "fee_excerpt": excerpt(cusco, r"旅券，証明書の\s*手数料\s*は，以下のとおりです。").group(),
        "tender_excerpt": excerpt(cusco, r"現金（ソル）のみの取り扱いとなります。.*?釣り銭が要らないよう予めご用意ください").group(),
    }
    juba = pdf_text(paths["south-sudan-consular-2025.pdf"])
    south_sudan = {
        "accounting_unit": None, "cash_grid_comparison": None, "measurement_fee_minimum_unit": None,
        "bank_act_2011": {
            "source": sudanese_law, "page": 29, "printed_page": 23, "section": "39", "dpi": 145,
            "pixels": list(sudan_crop), "method": "visually reviewed transcription with independent OCR cue",
            "excerpt": "The currency of South Sudan and its monetary unit is the South Sudanese pound, the symbol of which shall be “SSP.” The South Sudanese pound shall be issued and put into circulation by the Bank.",
        },
        "consular_listing_2025": {
            "source": "south-sudan-consular-2025.pdf", "page": 1,
            "heading": excerpt(juba, r"2025年度\(令和7年\)領事手数料一覧（南スーダン）").group(),
            "currency_label": excerpt(juba, r"単位：南－ダンポンド（SSP）").group(),
        },
    }
    return provenance, peru, south_sudan


def comparisons(fee, peru):
    quote, = [row["after"] for row in fee["rate_notice"]["quoted_rows"] if row["after"]["currency"] == "ソル"]
    rate = (quote["currency_units"], quote["yen"])
    fine, coarse = (peru[key] for key in ("accounting_unit", "cash_grid_comparison"))
    for table in fee["tariffs"]:
        for i, band in enumerate(table["brackets"], 1):
            for kind in ("full", "partial"):
                amount = band[kind]["yen"]
                account = oracle((True, True, True), amount, rate, fine)
                cash = oracle((True, True, True), amount, rate, coarse)
                difference = (account[1] * Fraction(*fine) - cash[1] * Fraction(*coarse)) / Fraction(*fine)
                if difference.denominator != 1 or not 0 <= difference < Fraction(*coarse) / Fraction(*fine):
                    raise ValueError("The independently computed loss exceeds the coarser unit")
                yield {"id": f"{table['title']}:{i}:{kind}", "amount_source": band[kind], "quote": list(rate),
                       "accounting_scenario_result": account, "cash_scenario_result": cash,
                       "difference_accounting_units": difference.numerator}


def project(root, index, prior, *, offline):
    fee = fee_project(root, index, offline=offline)
    if json_bytes(fee) != json_bytes({key: value for key, value in prior.items() if key != "inputs"}):
        raise ValueError("The baseline fee audit differs from its original dated sources")
    sources, peru, south_sudan = records(root, offline=offline)
    cases = list(comparisons(fee, peru))
    sudan_quote, = [row["after"] for row in fee["rate_notice"]["quoted_rows"] if row["after"]["currency"] == "南スーダン・ポンド"]
    south_sudan["measurement_example"] = {
        "amount_source": fee["tariffs"][0]["brackets"][0]["full"],
        "quote": [sudan_quote["currency_units"], sudan_quote["yen"]],
        "measurement_result": ["unknown"],
    }
    return {"date": NOTICE_DAY, "sources": sources, "peru": peru, "south_sudan": south_sudan, "cases": cases,
            "summary": {"schedule_rows": len(cases), "different_truncated_amount": sum(
                row["difference_accounting_units"] != 0 for row in cases),
                "largest_difference_in_accounting_units": max(row["difference_accounting_units"] for row in cases)},
            "limitations": ["the five-cent grid is a conditional comparison, supported by the exchange and withdrawal notices",
                            "the ordinary scope of the Peruvian consumer rounding rule in this consular procedure is unverified",
                            "the later and differently scoped consular publications do not establish the ship fee rule",
                            "South Sudanese fractional units and payable tender as of April 2016 are unverified"]}


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    declarations, bindings = [], {}

    def add(statement, case_ids, proof="rfl"):
        binding = {"report_sha256": fingerprint, "cases": list(case_ids)}
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        declarations.append(f"theorem cert_{identifier} :\n  {statement} := {proof}\n#print axioms cert_{identifier}")

    def pair(value):
        return "none" if value is None else f"some ⟨{value[0]}, {value[1]}⟩"

    def result(row):
        return f".payment ⟨{row[1]}, {row[2]}⟩"

    def facts(row):
        return f"⟨.yes, .yes, .yes, some {row['amount_source']['yen']}, {pair(row['quote'])}, none⟩"

    def scenario(row):
        return f"({facts(row)}, {result(row['accounting_scenario_result'])}, {result(row['cash_scenario_result'])})"

    def units(country):
        return "⟨" + ", ".join(pair(country[key]) for key in (
            "accounting_unit", "cash_grid_comparison", "measurement_fee_minimum_unit")) + "⟩"

    peru, south_sudan = (report[country] for country in ("peru", "south_sudan"))
    prefix = f"""import JPVerify.CurrencyPaymentBasis

namespace {NAMESPACE}
open ForeignMeasurementFee CurrencyPaymentBasis
set_option maxRecDepth 8192
set_option maxHeartbeats 0

private def peruvianUnits : Units := {units(peru)}

private def checked (cases : List (Facts × Result × Result)) : Bool :=
  cases.all fun (facts, expectedAccounting, expectedCash) =>
    accountingScenario peruvianUnits facts == expectedAccounting &&
    cashScenario peruvianUnits facts == expectedCash &&
    shipFee peruvianUnits facts == .unknown

"""
    cases = report["cases"]
    for start in range(0, len(cases), 18):
        batch = cases[start:start + 18]
        add(f"checked {lean_list(batch, scenario)} = true", (row["id"] for row in batch))
    sudan = south_sudan["measurement_example"]
    add(f"shipFee {units(south_sudan)} {facts(sudan)} = .{sudan['measurement_result'][0]}",
        ["south-sudan-measurement-unit-unverified"])
    add("""∀ (left right : Units) (facts : Facts), left.shipFeeRule = right.shipFeeRule →
    shipFee left facts = shipFee right facts""", ["independent-ship-fee-rule"], "shipFeeDependsOnItsOwnRule")
    add("""∀ {n d factor fine fineRest coarse coarseRest : Nat}, n = fine * d + fineRest → fineRest < d →
    n = coarse * (factor * d) + coarseRest → coarseRest < factor * d →
    coarse * factor ≤ fine ∧ fine < (coarse + 1) * factor""", ["nested-grid-bounds"], "nestedGridBounds")
    return (prefix + "\n\n".join(declarations) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("ndl-report", "fee-report", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    ndl, fee = (p.read_bytes() for p in (args.ndl_report, args.fee_report))
    report = project(args.data, json.loads(ndl), json.loads(fee), offline=args.offline)
    report["inputs"] = {"ndl_report": sha256(ndl).hexdigest(), "fee_report": sha256(fee).hexdigest()}
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "kernel_inputs": {name: sha256(Path(name).read_bytes()).hexdigest() for name in (
                               "lean-toolchain", "JPVerify/BondAdministration.lean", "JPVerify/ForeignMeasurementFee.lean",
                               "JPVerify/CurrencyPaymentBasis.lean")}})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in artifacts):
        raise ValueError("Currency payment basis evidence differs from independent replay")
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "Certificates.lean"
        candidate.write_bytes(lean)
        valid, diagnostic = check(candidate, bindings, timeout=160, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, value in artifacts:
            write_atomic(path, value)
    print(report["summary"], len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
