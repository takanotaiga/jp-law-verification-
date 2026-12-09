"""Reproduce the 2014 Gazette amendment's direct Article 55 footprint."""
import argparse
from base64 import b32encode
from collections import Counter
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from subprocess import run
from unicodedata import normalize
from urllib.parse import urlencode, urlsplit

from .dated_enactment import xml_record
from .legacy_egov import ARCHIVE, CDX_FIELDS
from .ndl_history import announcement_date, get_json
from .numbered_article import xml_article
from .source import fetch, json_bytes, write_atomic


SOURCE_NDL = "0000084012"
AMENDMENT_NDL = "0000133018"
ORIGINAL_DAY = "1998-03-31"
AMENDMENT_DAY = "2014-07-01"
ISSUE = "20140701g00147"
CDX_DOMAIN = "kanpou.npb.go.jp"
PAGES = {
    38: ("20140911164158", "ZBNTJK3LQ2VWXZ6BX4D3GGJ3Y2O7XIGS",
         "e9b4502deee988b75b69bb0e9fbd968889b81f6988692d1e20ca347d329f1812"),
    39: ("20140911175642", "ZEO6AWO7NKKO65CXPFOHL5MCQQK2OPVL",
         "f3ebe2b06c4051b7ff8b398f252745e842e7ed6a0f4d1178669d97c8def1a2b4"),
}
PRECISION = {
    "2005-03-28": "b1371e5772dc05473139f8fcb897bbb3caf5d36e3c1e2fe74f1300d6b88de454",
    "2008-10-29": "adbd26be77dafe9b750d0facb937475657f576518fd108398d5bbb50b2482e38",
}
FRAME_OBSERVATIONS = {
    "2005-03-28": ("20050328g000660163", "20050330004955", "b09a2d85cb76d4751006de388f944e77a4d2a9205a883172404529dbbafe06fb"),
    "2008-10-29": ("20081029g002360024", "20081101031822", "9628e2be0ac9e348b16afa045a3f48be9ec3a734c0047078b5ed1ec372120b6f"),
}
NO_CDX_SHA = "37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570"
PROBE_CDX_SHA = "0bbaf773da656b5bb44c0cc901f192a7d54628e5a6f4166476aac04d7d97f109"
HEAD = "〇国土交通省令第六十二号"
TITLE = "船舶消防設備規則等の一部を改正する省令"
BASE = "船舶安全法(昭和八年法律第十一号)第二条第一項及び第二十九条ノ八の規定に基づき、"
PROMULGATION = "平成二十六年七月一日国土交通大臣太田昭宏"
EFFECTIVE = "附則(施行期日)第一条この省令は、平成二十六年七月一日(以下「施行日」という。)から施行する。"
SHIP_SCOPE = "(船舶構造規則の一部改正)第七条船舶構造規則(平成十年運輸省令第十六号)の一部を次のように改正する。"
EDIT = "第五十五条中「第十六条」を「第五条第五号」に改める。"
ACCESS_SERVICE = "https://search.npb.go.jp/kanpou/"
ACCESS_TERMS = "https://search.npb.go.jp/pdf/202503riyokiyaku.pdf"
ACCESS_SHA = "cceb151bcb9dca11b9325c41baaff2e0bc70367fe30cb1081d1c24e112eb9458"


def cdx(root, day, *, official_pages=False, offline):
    compact = day.replace("-", "")
    suffix = "/*" if official_pages else "*"
    query = urlencode({"url": f"{CDX_DOMAIN}/{compact}{suffix}", "filter": "statuscode:200",
                      "output": "json", "collapse": "urlkey", "limit": 300 if official_pages else 800})
    url = f"{ARCHIVE}/cdx/search/cdx?{query}"
    archive = root / "ship-gazette" / f"{compact}.{'pages' if official_pages else 'search'}.json"
    expected = PROBE_CDX_SHA if official_pages else PRECISION.get(day, NO_CDX_SHA)

    def inspect(path):
        raw = path.read_bytes()
        rows = json.loads(raw)
        if sha256(raw).hexdigest() != expected:
            raise ValueError("The captured CDX index differs from its pinned response")
        if not rows:
            return []
        if rows[0] != CDX_FIELDS or len(rows) - 1 >= (300 if official_pages else 800):
            raise ValueError("The CDX result has unexpected or potentially truncated columns")
        records = [dict(zip(CDX_FIELDS, row, strict=True)) for row in rows[1:]]
        for record in records:
            origin = urlsplit(record["original"])
            if (origin.hostname != CDX_DOMAIN or not origin.path.startswith("/" + compact)
                    or record["statuscode"] != "200"):
                raise ValueError("The index contains a different origin or status")
        return records

    if not archive.exists() and not offline:
        fetch(url, archive, inspect)
    result = inspect(archive)
    return result, {"url": url, "sha256": expected, "archive": archive.relative_to(root).as_posix(),
                    "rows": len(result), "media_types": dict(Counter(row["mimetype"] for row in result))}


def pdf_text(path):
    return run(["pdftotext", "-raw", str(path), "-"], capture_output=True, check=True).stdout.decode("utf-8")


def read_page(root, number, index, *, offline):
    timestamp, raw_digest, checksum = PAGES[number]
    filename = f"{ISSUE}{number:04d}.pdf"
    original = f"http://{CDX_DOMAIN}/20140701_old/{ISSUE}/pdf/{filename}"
    row, = [item for item in index if item["original"] == original and item["timestamp"] == timestamp]
    if row["mimetype"] != "application/pdf" or row["digest"] != raw_digest:
        raise ValueError("The archived Gazette page does not match the expected CDX row")
    replay = f"{ARCHIVE}/web/{timestamp}id_/{original}"
    path = root / "ship-gazette" / filename

    def validate(candidate):
        raw = candidate.read_bytes()
        if (not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != checksum
                or b32encode(sha1(raw).digest()).decode("ascii") != raw_digest):
            raise ValueError("The Gazette PDF differs from the published capture")
        return len(raw)

    if not path.exists() and not offline:
        fetch(replay, path, validate)
    count = validate(path)
    return pdf_text(path), {"page": number, "cdx_row": row, "url": replay, "sha256": checksum, "bytes": count,
                            "archive": path.relative_to(root).as_posix()}


def transcript(raw):
    return re.sub(r"\s+", "", normalize("NFKC", raw))


def published_scope(first, second):
    _, marker, opening = transcript(first).partition(HEAD)
    _, header, closing = transcript(second).partition("官報")
    _, heading, directive = closing.partition(SHIP_SCOPE)
    if (not marker or not opening.startswith(BASE + TITLE + "を次のように定める。" + PROMULGATION + TITLE)
            or not header or not closing.startswith(EFFECTIVE) or not heading
            or closing.count(SHIP_SCOPE) != 1 or directive != EDIT + "š"):
        raise ValueError("The pages do not match the bounded promulgation and terminal Article 55 directive")
    # Raw extraction places the legacy font's page-number glyph after the
    # last column. The original page is otherwise blank after this directive.
    return {"title": TITLE, "promulgated": AMENDMENT_DAY, "effective": AMENDMENT_DAY,
            "promulgation_anchor": HEAD + BASE + TITLE + "を次のように定める。" + PROMULGATION,
            "commencement": EFFECTIVE, "scope_anchor": SHIP_SCOPE, "directive": EDIT,
            "scope": "supplementary-article-7", "amended_article": "55",
            "extraction": "Poppler pdftotext -raw, NFKC presentation forms, whitespace removed. Page 39 ends after the directive and the page-number glyph."}


def representative_frame(root, rows, day, *, offline):
    page, timestamp, checksum = FRAME_OBSERVATIONS[day]
    row, = [item for item in rows if item["original"].endswith(page + "f.html") and item["timestamp"] == timestamp]
    if any(item["mimetype"] != "text/html" for item in rows):
        raise ValueError("A historical archive search returned non-HTML content")
    referenced_pdf = f"./pdf/{page}.pdf"
    url = f"{ARCHIVE}/web/{timestamp}id_/{row['original']}"
    path = root / "ship-gazette" / f"{page}f.html"

    def validate(candidate):
        raw = candidate.read_bytes()
        if (sha256(raw).hexdigest() != checksum or b32encode(sha1(raw).digest()).decode("ascii") != row["digest"]
                or f'<FRAME SRC="{referenced_pdf}" NAME="Simen"'.encode() not in raw):
            raise ValueError("The archived historical sample is not the expected display frame")

    if not path.exists() and not offline:
        fetch(url, path, validate)
    validate(path)
    return {"url": url, "cdx_row": row, "sha256": checksum, "linked_pdf": referenced_pdf}


def historical_window(root, *, offline):
    data, provenance = get_json(root, "detail/history", {"lawId": SOURCE_NDL}, offline=offline)
    if provenance["sha256"] != "92c7d9695acdc6496d6d621cea07e3f53cdf8c999a6e39bccbbe4ded33d8784b":
        raise ValueError("The NDL Ship Structure Regulations amendment catalogue differs")
    candidates = {ORIGINAL_DAY: [{"source": SOURCE_NDL, "relation": "promulgation"}]}
    matching = []
    for row in data["data"]:
        day = announcement_date(row["announcement_disp"] or row["recognize_sentence"])
        if row["recognize_aspect"] != "改正" or not day:
            raise ValueError("Unclassified amendment relation in the pinned source catalogue")
        if day < AMENDMENT_DAY:
            candidates.setdefault(day, []).append({"source": row["revice_law_id"], "relation": row["recognize_sentence"]})
        elif day == AMENDMENT_DAY and row["revice_law_id"] == AMENDMENT_NDL:
            matching.append(row)
    amendment, = matching
    if len(candidates) != 14 or "附則七条" not in amendment["recognize_sentence"]:
        raise ValueError("The 2014 catalogue relation or earlier search window differs")
    searches = []
    for day, entries in sorted(candidates.items()):
        rows, observed = cdx(root, day, offline=offline)
        frame = {"representative_frame": representative_frame(root, rows, day, offline=offline)} if rows else {}
        searches.append({"date": day, "candidates": entries, "archive_observation": observed, **frame})
    return {"inventory": provenance, "earlier_dates": searches, "2014_relation": amendment}


def evaluate(root, *, offline):
    index, provenance = cdx(root, AMENDMENT_DAY, official_pages=True, offline=offline)
    first, p38 = read_page(root, 38, index, offline=offline)
    second, p39 = read_page(root, 39, index, offline=offline)
    scope = published_scope(first, second)
    history = historical_window(root, offline=offline)
    raw, consolidated = xml_record(root, {"revision": "410M50000800016_20140701_426M60000800062",
                                          "sha256": "2a39ddd72d037a88b686f56f400133285366cf011a5bdd5d3d81e83d8fe7f4ee"}, offline=offline)
    article, = xml_article(raw, scope["amended_article"])
    if "第五条第五号の固定式加圧水噴霧装置をいう。" not in article["text"]:
        raise ValueError("The official consolidated Article 55 does not contain the published wording")
    return {"status": "gazette-confirms-2014-edit-of-article-55-only",
            "issues": {"print_issue": 147, "edition": "extra", "original_cdx_index": provenance, "pages": [p38, p39]},
            "publication": scope, "consolidated_comparison": {"source": consolidated, "article_55": article},
            "earlier_archive_search": history,
            "access": {"source_law_index": f"https://hourei.ndl.go.jp/simple/detail?lawId={SOURCE_NDL}",
                       "archival_service": ACCESS_SERVICE,
                       "observed_login": "https://search.npb.go.jp/kanpou/auth/login/LoginStartUp.form",
                       "subscription_terms": ACCESS_TERMS, "terms_sha256": ACCESS_SHA},
            "limits": ["The authenticated two pages establish the 2014 ordinance's direct edit to Article 55.",
                       "The page does not reproduce Article 41. The earlier Gazette wording and first occurrence remain unverified.",
                       "A zero-row CDX result is an archive-search observation. The two nonempty results contain only HTML. Verified display frames reference PDFs missing from the retained CDX results.",
                       "The NDL catalogue provides amendment candidates and the historical service offers contracted access. Neither was used as a substitute for promulgated text."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = Path("evidence/history-ship-gazette-scope.json")
    report = json_bytes(evaluate(args.data, offline=args.offline))
    if args.verify:
        if output.read_bytes() != report:
            raise ValueError("The archived evidence differs")
    else:
        write_atomic(output, report)
    print("Verified the authenticated 2014 Gazette amendment of Article 55")


if __name__ == "__main__":
    main()
