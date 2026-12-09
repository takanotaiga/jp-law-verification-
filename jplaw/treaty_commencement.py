"""Compare a UN Treaty Series deposit record with the UN online treaty register."""
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re
from subprocess import run

from .ndl_history import lookup
from .source import fetch, json_bytes


SERIES = "https://treaties.un.org/doc/Publication/UNTS"
REGISTER = "https://treaties.un.org/Pages/showDetails.aspx?objid={}&clang=_en"
RECORD = re.compile(r"08000002[0-9a-f]{8}")
COUNTRY = "Japan"
COLUMNS = ["Participant", "Action", "Date of Notification/Deposit", "Date of Effect"]
PDF_RECORD = re.compile(
    r"^(?P<action>ACCESSION|RATIFICATION)\s{2,}[^\n]+\n\s*\n"
    r"\s*Instrument deposited on:\s{2,}[^\n]+\n"
    r"(?P<deposit>[0-9]+ [A-Za-z]+ [0-9]{4})\s{2,}(?P<fr_deposit>[0-9]+ [a-zûé]+ [0-9]{4})\s*\n"
    r"\s*JAPAN\s{2,}JAPON\s*\n"
    r"\s*\(With effect from (?P<effect>[0-9]+ [A-Za-z]+ [0-9]{4})\.\)\s{2,}"
    r"\(Avec effet au (?P<fr_effect>[0-9]+ [a-zûé]+(?: [0-9]{4})?)\.\)\s*$",
    re.M,
)
MONTHS = "January February March April May June July August September October November December".split()


FRENCH_MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def written_date(value, months, implied_year=None):
    day, month, *year = value.split()
    return date(int(year[0]) if year else implied_year, months.index(month) + 1, int(day)).isoformat()


def register_date(value):
    day, month, year = map(int, value.split("/"))
    return date(year, month, day).isoformat()


class RegisterRows(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = self.cell = None
        self.feed(raw.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"th", "td"} and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = self.cell = None


def find_register_row(raw, title, action):
    parser = RegisterRows(raw)
    titles = [cell for row in parser.rows for cell in row if cell.casefold() == title.casefold()]
    if not titles:
        raise ValueError("UN treaty register title differs from the identified instrument")
    header, = [i for i, row in enumerate(parser.rows) if row == COLUMNS]
    matches = [row for row in parser.rows[header + 1:] if row[:2] == [COUNTRY, action]]
    row, = matches
    if len(row) != len(COLUMNS):
        raise ValueError("Japanese action does not use the expected deposit/effect columns")
    return row


def cache_source(root, url, suffix, validate, *, offline):
    path = root / "un-treaty-series" / (sha256(url.encode()).hexdigest() + suffix)
    if not path.exists():
        if offline:
            raise ValueError(f"Missing cached UN treaty source: {url}")
        fetch(url, path, validate)
    return path, validate(path)


def witness(root, spec, title, *, offline):
    authority, = lookup(root, spec["japanese_number"], offline=offline)["matches"]
    if authority["title"] != title or authority["ndl_id"] != spec["ndl_id"]:
        raise ValueError("Treaty identity differs from the domestic statutory reference")
    volume, number_, registration = (spec[key] for key in ("volume", "registration", "register"))
    if not isinstance(volume, int) or not isinstance(number_, int) or min(volume, number_) <= 0 or not RECORD.fullmatch(registration):
        raise ValueError("Invalid identified treaty publication")
    pdf_url = f"{SERIES}/Volume%20{volume}/volume-{volume}-A-{number_}-English_French.pdf"

    def inspect_pdf(candidate):
        data = candidate.read_bytes()
        if not data.startswith(b"%PDF-") or sha256(data).hexdigest() != spec["pdf_sha256"]:
            raise ValueError("UN Treaty Series deposit document hash differs")
        try:
            output = run(["pdftotext", "-layout", "-f", "1", "-l", "1", "-enc", "UTF-8",
                          str(candidate), "-"], check=True, capture_output=True, timeout=30).stdout.decode("utf-8")
        except FileNotFoundError as exc:
            raise ValueError("UN Treaty Series validation requires Poppler pdftotext") from exc
        if f"No. {number_}." not in output or f"{spec['printed_page']}\n" not in output:
            raise ValueError("UN Treaty Series printed page or treaty registration number differs")
        match, = PDF_RECORD.finditer(output)
        fields = match.groupdict()
        if fields["action"].lower() != spec["action"].lower():
            raise ValueError("UN Treaty Series deposit action differs")
        deposit = written_date(fields["deposit"], MONTHS)
        effect = written_date(fields["effect"], MONTHS)
        french = (written_date(fields["fr_deposit"], FRENCH_MONTHS),
                  written_date(fields["fr_effect"], FRENCH_MONTHS, date.fromisoformat(deposit).year))
        if french != (deposit, effect):
            raise ValueError("English and French dates in the deposit record differ")
        return {"deposit": deposit, "effect": effect, "french_date_labels": [fields["fr_deposit"], fields["fr_effect"]],
                "excerpt": [" ".join(line.split()) for line in match[0].splitlines() if line.strip()]}

    pdf, primary = cache_source(root, pdf_url, ".pdf", inspect_pdf, offline=offline)
    html_url = REGISTER.format(registration)
    html, table = cache_source(root, html_url, ".html",
                               lambda p: find_register_row(p.read_bytes(), spec["register_title"], spec["action"]),
                               offline=offline)
    online = {"title": spec["register_title"], "columns": COLUMNS, "row": table, "url": html_url,
              "archive": str(html.relative_to(root)), "projection_sha256": sha256(json_bytes(table)).hexdigest(),
              "deposit": register_date(table[2]), "effect": register_date(table[3])}
    if primary["deposit"] != online["deposit"] or primary["effect"] < primary["deposit"]:
        raise ValueError("Primary deposit date is inconsistent with the online register")
    return {"title": title, "law_number": spec["japanese_number"], "ndl": {"id": authority["ndl_id"],
                "sources": authority["sources"], "domestic_publication_date": authority["promulgated"]},
            "series": {**primary, "url": pdf_url, "archive": str(pdf.relative_to(root)),
                       "volume": volume, "printed_page": spec["printed_page"], "registration": number_,
                       "sha256": spec["pdf_sha256"]}, "register": online,
            "effect_disagrees": primary["effect"] != online["effect"]}
