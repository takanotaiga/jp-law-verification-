"""Replay the complete Gazette text of METI ordinance 52 and delimit the amendment search."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from .cite import ERA, NUM, number
from .ndl_history import announcement_date, get_json
from .prove import check, lean_list
from .source import digest, fetch, json_bytes, write_atomic


NAMESPACE = "JPVerify.CountedMETIOrdinanceCertificates"
ORIGINAL = "http://kanpou.npb.go.jp/20150630/20150630h06564/pdf/20150630h065640002.pdf"
CAPTURE = "https://web.archive.org/web/20150630132627id_/" + ORIGINAL
PDF_SHA256 = "285028eda93ccd3eea13787f1cc7b64ea4b5e2f7f59532e8d9506d7fc2e9473a"
LAW_NDL = "0000088857"
ORDINANCE_NDL = "0000136384"
WINDOW = ("2015-06-30", "2016-12-22")
REVIEWED_ARTICLES = [307, 314]
JAPANESE_DATE = rf"{ERA}{NUM}年{NUM}月{NUM}日"
VERTICAL_PUNCTUATION = str.maketrans("︵︶︑︒﹁﹂", "（）、。「」")
# Coordinates are PDF points. Read left of the ordinance heading in the middle
# band, then restart at the right edge in the lower band. The lower band ends
# with the next publisher heading and its regulation number.
READING_BANDS = ((47, 227, 230, 419), (350, 554, 419, 602))
PUBLICATION = re.compile(
    rf"〇経済産業省令第(?P<ordinance>{NUM})号"
    r"(?P<authority>経済産業省組織令[^。]+。)"
    rf"(?P<promulgated>{JAPANESE_DATE})経済産業大臣宮沢洋一"
    r"経済産業省組織規則の一部を改正する省令"
    r"経済産業省組織規則（平成十三年経済産業省令第一号）の一部を次のように改正する。"
    r"(?P<directives>.+)附則"
    rf"(?P<commencement>この省令は、(?P<effective>{JAPANESE_DATE})から施行する。)"
    r"規則〇公正取引委員会規則第七号"
)
DIRECTIVES = re.compile(
    rf"(?P<addition>第(?P<change>{NUM})条第(?P<paragraph>{NUM})項中"
    r"「(?P<after>[^」]+)」の下に「(?P<inserted>[^」]+)」を加える。)"
    rf"(?P<insertion>第(?P<anchor>{NUM})条の次に次の一条を加える。"
    rf"(?P<new_article>（[^）]+）第(?P<added>{NUM})条の(?P<suffix>{NUM})[^。]+。"
    r"２[^。]+。一[^。]+。二[^。]+。３[^。]+。))"
)


def transcribe(pdf):
    """Read the two contiguous vertical bands of the pinned Gazette page."""
    if digest(pdf) != PDF_SHA256:
        raise ValueError("Unexpected National Printing Bureau PDF hash")
    output = run(["pdftotext", "-bbox-layout", str(pdf), "-"], capture_output=True, check=True).stdout
    page, = ET.fromstring(output).findall(".//{*}page")
    if (float(page.get("width")), float(page.get("height"))) != (595, 842):
        raise ValueError("Unexpected Gazette page dimensions")
    fragments = []
    for left, right, top, bottom in READING_BANDS:
        words = []
        for word in page.findall(".//{*}word"):
            x = (float(word.get("xMin")) + float(word.get("xMax"))) / 2
            y = float(word.get("yMin"))
            if left <= x <= right and top <= y < bottom:
                words.append((round(-x, 2), y, "".join(word.itertext())))
        if not words or len(words) != len({(x, y) for x, y, _ in words}):
            raise ValueError("The Gazette reading band is empty or contains overlapping words")
        fragments.append("".join(text for _, _, text in sorted(words)).translate(VERTICAL_PUNCTUATION))
    return "".join(fragments)


def parse_publication(text):
    publication = PUBLICATION.fullmatch(text)
    if publication is None:
        raise ValueError("The ordinance does not reach its heading, commencement, and following regulation")
    change = DIRECTIVES.fullmatch(publication["directives"])
    if change is None or change["anchor"] != change["added"]:
        raise ValueError("The complete ordinance body must consist of a paragraph edit and one adjacent insertion")
    return {
        "ordinance_number": int(number(publication["ordinance"])),
        "authority": publication["authority"],
        "promulgated": announcement_date(publication["promulgated"]),
        "effective": announcement_date(publication["effective"]),
        "commencement": publication["commencement"],
        "directives": [
            {"operation": "insert-text", "article": int(number(change["change"])),
             "paragraph": int(number(change["paragraph"])), "after": change["after"],
             "inserted": change["inserted"], "text": change["addition"]},
            {"operation": "insert-article", "after_article": int(number(change["anchor"])),
             "article": int(number(change["added"])), "suffix": int(number(change["suffix"])),
             "new_article": change["new_article"], "text": change["insertion"]},
        ],
    }


def amendment_inventory(root, *, offline):
    history, evidence = get_json(root, "detail/history", {"lawId": LAW_NDL}, offline=offline)
    rows = []
    for event in history["data"]:
        promulgated = announcement_date(event["announcement_disp"])
        if promulgated and WINDOW[0] <= promulgated <= WINDOW[1] and event["recognize_aspect"] == "改正":
            rows.append({"promulgated": promulgated, "announcement": event["announcement_disp"],
                         "source_id": event["revice_law_id"], "relation": event["recognize_sentence"]})
    if len({row["source_id"] for row in rows}) != len(rows):
        raise ValueError("A dated ordinance appears more than once in the NDL inventory")
    return sorted(rows, key=lambda row: (row["promulgated"], row["source_id"])), evidence


def project(root, *, offline):
    path = root / "counted-reference-review" / "20150630h065640002.pdf"
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        fetch(CAPTURE, path, transcribe)
    transcript = transcribe(path)
    publication = parse_publication(transcript)
    inventory, inventory_source = amendment_inventory(root, offline=offline)
    known, = [row for row in inventory if row["source_id"] == ORDINANCE_NDL]
    if (publication["ordinance_number"] != 52 or publication["promulgated"] != known["promulgated"]
            or not known["announcement"].endswith("経済産業省令第52号")):
        raise ValueError("The Gazette and the NDL do not identify the same dated ordinance")
    affected = sorted({directive["article"] for directive in publication["directives"]})
    if set(affected) & set(REVIEWED_ARTICLES):
        raise ValueError("The published ordinance contains an edit to a reviewed article")
    return {
        "source": {"original_url": ORIGINAL, "capture": CAPTURE, "sha256": PDF_SHA256,
                   "bytes": path.stat().st_size, "archive": str(path.relative_to(root)), "issue": 6564,
                   "printed_page": 2, "reading_bands_points": [list(band) for band in READING_BANDS]},
        "publication": publication, "transcript": transcript,
        "directive_article_base_numbers": affected, "reviewed_article_numbers": REVIEWED_ARTICLES,
        "status": "gazette-directives-exclude-reviewed-articles",
        "inventory": {"window": list(WINDOW), "source": inventory_source, "candidates": inventory,
                      "verified_source_id": ORDINANCE_NDL,
                      "unreviewed_source_ids": [row["source_id"] for row in inventory if row != known]},
        "limitations": [
            "The verified footprint is of direct edits in the complete ordinance on the Gazette page.",
            "The NDL inventory supplies candidates and does not resolve their amendment text.",
            "No inference about the cause of the cited change or the effect in individual cases is made.",
        ],
    }


def generate(report):
    binding = {"kind": report["status"], "report_sha256": sha256(json_bytes(report)).hexdigest(),
               "gazette_sha256": report["source"]["sha256"]}
    cert = sha256(json_bytes(binding)).hexdigest()
    touched = lean_list(report["directive_article_base_numbers"], str)
    reviewed = lean_list(report["reviewed_article_numbers"], str)
    source = f"""namespace {NAMESPACE}

theorem cert_{cert} :
    ({reviewed} : List Nat).all (fun number => !({touched} : List Nat).contains number) = true := rfl
#print axioms cert_{cert}

end {NAMESPACE}
""".encode()
    return source, {cert: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("evidence/counted-meti-ordinances.json"))
    parser.add_argument("--lean-output", type=Path, default=Path("evidence/cases/CountedMETIOrdinanceCertificates.lean"))
    parser.add_argument("--proof-manifest", type=Path, default=Path("evidence/counted-meti-ordinances-certificates.json"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = project(args.data, offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": sha256(raw).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = [(args.output, raw), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Replayed Gazette ordinance differs from retained evidence")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "Certificates.lean"
        path.write_bytes(lean)
        valid, diagnostic = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(len(bindings), "axiom-free Gazette scope certificate;",
          len(report["inventory"]["unreviewed_source_ids"]), "unreviewed ordinances")


if __name__ == "__main__":
    main()
