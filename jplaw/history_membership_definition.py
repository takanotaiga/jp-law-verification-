"""Reconcile two 2016 historical citations to the Article 2 No. 6 membership definition."""

import argparse
from datetime import date, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .amendment_graph import numbered_footprint, printed
from .dated_enactment import xml_record
from .enactment_replay import parse_printed_article
from .enactments import house_document
from .history_cessation import catalog
from .history_gap_audit import observe
from .history_lookup import date_candidates
from .history_target_refresh import verify_source_spans
from .legacy_egov import capture_time, captures
from .legacy_location import project, statute_path
from .ndl_history import lookup
from .numbered_article import archive_article, xml_article
from .prove import check, lean_list, lean_string
from .source import API, digest, fetch, json_bytes, write_atomic


DAY = "2016-04-01"
LAW = "403AC0000000077"
NUMBER = "平成3年法律第77号"
LONG_NAME = "暴力団員による不当な行為の防止等に関する法律"
QUOTE = "平成三年法律第七十七号）第二条第六号"
ADDRESS = ["2", "", "6"]
SUMMARY = Path("evidence/history-source-new-unqualified-census-summary.json")
SUMMARY_HASH = "0d37fed44601fec8ed340e15d5f251df8c1afea0a4355e57f32dfa574a77dd83"
CAPTURE_HASH = "d02db2fc13937240d9372a42b90f082d3958899901e5465314cca9656f94cdae"
WINDOW = {"from": "20160201", "through": "20160630",
          "captures": [{"timestamp": t, "sha256": CAPTURE_HASH} for t in ("20160327072032", "20160412131937")]}
FIRST = {"revision": "403AC0000000077_20160601_425AC0000000049",
         "sha256": "a74fdb5fa20d28137dc3363e33e887be8426e001c19b17fc0578f8a75c82ac12"}
PUBLICATIONS = {
    "target": ("internet/itdb_housei.nsf/html/houritsu/12019910515077.htm", "758dc8d834050c0e837732b1f051bcee96c1af220558baa8ee39ea3a30c4c733"),
    "adr": ("internet/itdb_housei.nsf/html/housei/16120041201151.htm", "453beac159f2fc3ae484434db6b5c4184d9b16806bd348c1f26a80688fd91116"),
    "detention": ("internet/itdb_housei.nsf/html/housei/16220050525050.htm", "d6aecee4e71cede2ddc73fee75138feea5e81dccced60d430dfa5cc0a66c2672"),
    "renumbering": ("internet/itdb_housei.nsf/html/housei/16420060608058.htm", "6bba633b23e100c9f99629bdca47cfd02e0490a5f85ce56d86e2f80da273ee00"),
    "act49": ("internet/itdb_housei.nsf/html/housei/18320130619049.htm", "f4c0f6158670ed943e191ec19258ff4c1161b2ec5c97e9a14da20e89e631ac79"),
    "act69": ("Internet/itdb_housei.nsf/html/housei/18620140613069.htm", "6b42c295f68bc1a878643df6e4936309b02920364ac357adcb99e9d99d297e93"),
}
SOURCES = {
    "416AC0000000151_20160401_426AC0000000069": ("adr", "7", ["1", "8"], "平成十六年法律第百五十一号", "CA00041", "CA00049"),
    "417AC0000000050_20160401_426AC0000000069": ("detention", "103", ["2", "2"], "平成十七年法律第五十号", "CA00395", "CA00397"),
}
PENDING = {"平成25年法律第49号", "平成26年法律第69号"}
NAMESPACE = "JPVerify.HistoricalMembershipDefinition"
BASE = "history-membership-definition"
REPORT = Path(f"evidence/{BASE}.json")
MANIFEST = Path(f"evidence/{BASE}-certificates.json")
LEAN = Path("evidence/cases/HistoricalMembershipDefinitionCertificates.lean")
LEADS = {
    "adr": "前条の規定にかかわらず、次の各号のいずれかに該当する者は、第五条の認証を受けることができない。",
    "detention": "次に掲げる事情を有することにより改善更生及び円滑な社会復帰に支障があると認められる受刑者に対し前項の指導を行うに当たっては、その事情の改善に資するよう特に配慮しなければならない。",
}
FULL_REFERENCE = LONG_NAME + "（" + QUOTE + "に規定する暴力団員"
SUFFIXES = {
    "adr": "（以下この号において「暴力団員」という。）又は暴力団員でなくなった日から五年を経過しない者（以下「暴力団員等」という。）",
    "detention": "であること。",
}


def source_roles(kind, lead, text, reference):
    start, stop = reference["span"]
    if (lead != LEADS[kind] or text != FULL_REFERENCE + SUFFIXES[kind]
            or not 0 <= start < stop <= len(text) or text[start:stop] != reference["quote"] or reference["quote"] != QUOTE):
        raise ValueError("The named definition, receiving scope, or exact citation span differs")
    return {"role": "certification-disqualification" if kind == "adr" else "conditional-rehabilitation-consideration",
            "article_lead": lead, "named_status": FULL_REFERENCE, "local_status_tail": SUFFIXES[kind]}


def scope_block(doc, start, stop, heading, protected):
    lines = doc.section(start, stop)
    if printed(lines[0][1]) != heading:
        raise ValueError("The primary amendment block names a different law or article")
    footprint = numbered_footprint(lines[1:], [])
    if footprint.reaches(protected):
        raise ValueError("The bounded amendment could reach the cited article")
    return {"block": lines, "protected_article": protected, "candidate_articles": list(footprint.articles),
            "candidate_ranges": [list(span) for span in footprint.ranges]}


def publications(root, *, offline):
    return {key: house_document(root, f"https://www.shugiin.go.jp/{path}", expected=checksum,
                                offline=offline, expanded_layout=True) for key, (path, checksum) in PUBLICATIONS.items()}


def sources(root, refs, documents, *, offline):
    result = []
    for ref in refs:
        kind, article, target, number, lead_anchor, item_anchor = SOURCES[ref["revision"]]
        raw, xml = xml_record(root, {"revision": ref["revision"], "sha256": ref["source_sha256"]}, offline=offline)
        if xml["date"] != ref["asof"] or xml["date"] != DAY or xml["law_number"] != number or xml["amendment"] != "平成二十六年法律第六十九号":
            raise ValueError("Unexpected source law identity, source revision day, or enabling amendment")
        rows = xml_article(raw, article)
        item, = [row for row in rows if row["address"] == target]
        para, = [row for row in rows if row["address"] == target[:1]]
        if item["sentences"] != [ref["path"]]:
            raise ValueError("The census citation is outside the active numbered source item")
        doc, pub = documents[kind]
        old_lead = doc.paragraphs[doc.at(lead_anchor)]
        old_item = doc.paragraphs[doc.at(item_anchor)]
        original = [printed(unit[1]).partition("　")[2] for unit in (old_lead, old_item)]
        if original != [para["text"], item["text"]]:
            raise ValueError("The dated source rule and numbered item do not agree with their original publication")
        record = {"kind": kind, "xml": xml, "reference": ref, "source_article": article, "paragraph": para, "item": item,
                  "source_role": source_roles(kind, para["text"], item["text"], ref),
                  "original": {"publication": pub, "lead": old_lead, "item": old_item, "body_texts": original}}
        if kind == "detention":
            first = doc.paragraphs[doc.at("CA00394")]
            original_instruction = printed(first[1]).removeprefix("第八十二条　")
            if len(original_instruction) == len(printed(first[1])) or original_instruction != rows[0]["text"]:
                raise ValueError("The detention lead belongs to a different historical article")
            rename, metadata = documents["renumbering"]
            title = rename.paragraphs[rename.at("CA00004")]
            directive = rename.paragraphs[rename.at("CA00908")]
            if (title[1] != "刑事収容施設及び被収容者等の処遇に関する法律"
                    or directive[1] != "第八十三条を第百四条とし、第八十二条を第百三条とする。"):
                raise ValueError("The published renumbering does not bind old Article 82 to Article 103")
            record["renumbering"] = {"publication": metadata, "directive": directive, "title": title, "old_instruction": first,
                                     "dated_instruction": rows[0]}
        result.append(record)
    verify_source_spans(root, refs, explicit_addresses=True)
    return result


def target_rows(original, recent, archived):
    if ([r["address"] for r in recent] != [["1"], *[["1", str(i)] for i in range(1, 9)]]
            or [r["label"] for r in archived] != ["第二条", *list("一二三四五六七八")]
            or [(r["address"], r["text"]) for r in recent] != [(r["address"], r["text"]) for r in archived]):
        raise ValueError("The complete numbered target differs between legacy display and comparison XML")
    item = recent[6]
    if original["text"] != item["text"] or item["address"] != ["1", "6"] or not item["text"].startswith("暴力団員　"):
        raise ValueError("The original and later numbered membership definition differ")
    return item


def target(root, documents, *, offline):
    authority_record = lookup(root, NUMBER, offline=offline)
    authority, = authority_record["matches"]
    if (authority["ndl_id"] != "0000077297" or authority["title"] != LONG_NAME or authority["promulgated"] != "1991-05-15"
            or authority["sources"]["history"]["sha256"] != "6697b66f076ce20957032f483f498582f9992bab5ef35dd83576ae7ab1f618b4"):
        raise ValueError("The National Diet Library target index identity or history differs")
    url = f"{API}/law_revisions/{LAW}?response_format=json"
    path = root / "api" / "history" / f"{LAW}.json"
    if not path.exists() and not offline:
        fetch(url, path)
    rows, checksum = catalog(root, LAW)
    candidacy = date_candidates(rows, date.fromisoformat(DAY))
    if (checksum != "069fd069aaa52526b160bd7cda31d2c01c230196a6293184b3b94940683b1ffc" or candidacy["latest_dated_candidates"]
            or min(rows, key=lambda row: row["amendment_enforcement_date"])["law_revision_id"] != FIRST["revision"]):
        raise ValueError("The target's earliest e-Gov catalogue edition differs")
    primary, published = documents["target"]
    original = parse_printed_article(primary.section("CA00007", "CB00015"), 2)[2, 1, 6]
    raw, source = xml_record(root, FIRST, offline=offline)
    recent = xml_article(raw, "2")
    retained = []
    for raw, receipt in captures(root, statute_path(LAW), WINDOW, offline=offline):
        projection = project(raw, authority, ["2", "", ""])
        if {row["law_number"] for row in projection["printed_uncommenced"]} != PENDING:
            raise ValueError("The legacy pending-amendment inventory differs")
        article = archive_article(projection, "2")
        target_rows(original, recent, article)
        local_day = capture_time(receipt["timestamp"]).astimezone(timezone(timedelta(hours=9))).date().isoformat()
        retained.append({"receipt": receipt, "date_jst": local_day, "units": article, "pending": projection["printed_uncommenced"],
                         "last_amendment_label": projection["latest_amendment"]})
    before, after = retained
    if not before["date_jst"] < DAY < after["date_jst"] < source["date"]:
        raise ValueError("The source date is outside the actual archive bracket")
    asof, asof_response = observe(root, LAW, date.fromisoformat(DAY), "asof", offline=offline)
    filtered, revisions_response = observe(root, LAW, date.fromisoformat(DAY), "revisions", offline=offline)
    if (asof_response["http_status"] != 400 or asof["code"] != "400044" or revisions_response["http_status"] != 200
            or filtered["revisions"] != []):
        raise ValueError("The date endpoint or date-filtered catalogue no longer has the recorded gap")
    return {"authority": {"search": authority_record["search"], **authority["sources"]},
            "original": {"publication": published, "item": original}, "legacy": retained,
            "catalogue": {"url": url, "sha256": checksum, "candidates": candidacy},
            "first_exact_xml": {"source": source, "units": recent}, "item": recent[6],
            "date_api_gap": {"asof": {**asof_response, "error": asof}, "revisions": {**revisions_response, "count": 0}}}


def evaluate(root, *, offline):
    raw = SUMMARY.read_bytes()
    if sha256(raw).hexdigest() != SUMMARY_HASH:
        raise ValueError("The fixed historical citation census differs")
    refs = [row["source"] for row in json.loads(raw)["unresolved"] if row["status"] == "before-known-history"
            and row["source"]["law_candidates"] == [LAW] and row["source"]["address"] == ADDRESS]
    if len(refs) != 2 or {row["revision"] for row in refs} != SOURCES.keys():
        raise ValueError("The fixed historical membership-definition cohort differs")
    docs = publications(root, offline=offline)
    act69, metadata = docs["act69"]
    commencement = act69.paragraphs[act69.at("DA02340")]
    if commencement[1] != "第一条　この法律は、行政不服審査法（平成二十六年法律第六十八号）の施行の日から施行する。":
        raise ValueError("The 2014 Act names a different commencement condition")
    batches = [
        ("act69-target", act69, metadata, "CA00110", "CB00113", f"第十七条　{LONG_NAME}（平成三年法律第七十七号）", 2),
        ("act69-adr", act69, metadata, "CA00627", "CB00631", "第八十六条　裁判外紛争解決手続の利用の促進に関する法律（平成十六年法律第百五十一号）", 7),
        ("act69-detention", act69, metadata, "CA00632", "CB00655", "第八十七条　刑事収容施設及び被収容者等の処遇に関する法律（平成十七年法律第五十号）", 103),
        ("act49-target", *docs["act49"], "DA00167", "DB00169", f"第十二条　{LONG_NAME}（平成三年法律第七十七号）", 2),
    ]
    amendment_blocks = [{"kind": kind, "publication": source,
                         **scope_block(doc, start, stop, heading + "の一部を次のように改正する。", protected)}
                        for kind, doc, source, start, stop, heading, protected in batches]
    return {"status": "two-dated-sources-and-bracketed-common-definition", "date": DAY, "cohort_sha256": SUMMARY_HASH,
            "sources": sources(root, refs, docs, offline=offline), "target": target(root, docs, offline=offline),
            "act69_commencement": commencement, "amendment_blocks": amendment_blocks, "legal_applicability": "unverified",
            "limits": ["The two legacy capture URLs have identical bodies. Their dates bracket the source date, and both list the two reviewed Acts as pending in the display.",
                       "The reviewed blocks for the pending Acts do not reach target Article 2. Edition-wide currency and uninterrupted historical continuity since 1991 are unverified.",
                       "The ADR rule expressly includes a former-member interval. The detention rule lists current membership and separately specifies an obstruction and the context of instruction.",
                       "Membership status, elapsed time, qualification, and duties in any individual case are unverified."]}


def generate(report):
    ids = {}
    for kind in ("source-context-and-address", "definition-and-archival-bracket", "bounded-amendment-scope"):
        bind = {"kind": kind, "report_sha256": sha256(json_bytes(report)).hexdigest()}
        ids[sha256(json_bytes(bind)).hexdigest()] = bind
    references, target_id, scope_id = ids
    target = report["target"]

    def source_term(row):
        text = row["item"]["text"]
        start, stop = row["reference"]["span"]
        return (f"⟨{lean_string(row['paragraph']['text'])}, {lean_string(text)}, "
                f"{lean_list(row['original']['body_texts'], lean_string)}, {start}, {stop}, {lean_string(row['reference']['quote'])}⟩")

    def scope(row):
        arts = lean_list(row["candidate_articles"], str)
        ranges = lean_list(row["candidate_ranges"], lambda pair: f"({pair[0]}, {pair[1]})")
        return f"JPVerify.AmendmentScope.separate [{row['protected_article']}] {arts} {ranges}"

    def texts(rows):
        return lean_list(rows, lambda row: lean_string(row["text"]))

    before, after = [row["date_jst"].replace("-", "") for row in target["legacy"]]
    day = report["date"].replace("-", "")
    comparison_day = target["first_exact_xml"]["source"]["date"].replace("-", "")
    return f"""import JPVerify.AmendmentScope

namespace {NAMESPACE}
set_option maxRecDepth 8192

private structure Witness where
  lead : String
  item : String
  original : List String
  start : Nat
  stop : Nat
  quote : String

private def matchesSpan (r : Witness) : Bool :=
  ([r.lead, r.item] == r.original) &&
  (((r.item.toList.drop r.start).take (r.stop - r.start)) == r.quote.toList)

theorem cert_{references} :
  ({lean_list(report['sources'], source_term)} : List Witness).all matchesSpan = true := rfl
#print axioms cert_{references}

private def before : List String := {texts(target['legacy'][0]['units'])}
private def after : List String := {texts(target['legacy'][1]['units'])}
private def exact : List String := {texts(target['first_exact_xml']['units'])}

theorem cert_{target_id} :
  before = after ∧ after = exact ∧
  exact[6]? = some {lean_string(target['original']['item']['text'])} ∧
  {before} < {day} ∧ {day} < {after} ∧ {after} < {comparison_day} :=
  ⟨rfl, rfl, rfl, by decide, by decide, by decide⟩
#print axioms cert_{target_id}

theorem cert_{scope_id} :
  ({lean_list(report['amendment_blocks'], scope)} : List Bool).all id = true := rfl
#print axioms cert_{scope_id}

end {NAMESPACE}
""".encode(), ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=Path("data"), type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, offline=args.offline)
    payload = json_bytes(report)
    lean, ids = generate(report)
    manifest = json_bytes({"bindings": ids, "report_sha256": sha256(payload).hexdigest(),
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    outputs = [(REPORT, payload), (LEAN, lean), (MANIFEST, manifest)]
    if args.verify and any(path.read_bytes() != data for path, data in outputs):
        raise ValueError("The historical membership definition replay differs from retained evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / LEAN.name
        path.write_bytes(lean)
        valid, diagnostic = check(path, ids, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise ValueError(diagnostic)
    if not args.verify:
        for path, data in outputs:
            write_atomic(path, data)
    print("Two dated source citations, common historical definition, four amendment scopes and three axiom-free Lean certificates")


if __name__ == "__main__":
    main()
