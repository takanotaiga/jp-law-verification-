"""Replay non-grade article-suffix boundary judgments against official source text."""

import argparse
from collections import Counter
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .audit import independent
from .cite import CITE, NUM, Titles, citations, key, quoted_before
from .counted_reference_index import source_bytes
from .enactments import house_document
from .history_lookup import date_candidates
from .numbered_article import ARTICLE_PATH
from .source import digest, json_bytes, write_atomic
from .supplement_window_crosscheck import prose, resolve_path


INPUT = Path("evidence/architect-grade-citation-boundary.json")
REPORT = Path("evidence/citation-lexical-neighbor-review.json")
INPUT_SHA = "c218729863df74d52caaf88ebc1efd2aae3eab31e2b60da4df9682a72df800b0"
MAIN = "/Law[1]/LawBody[1]/MainProvision[1]"
SUPPLEMENT = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[[0-9]+\]")
ARTICLE_PREFIX = re.compile(rf"第(?P<base>{NUM})条(?P<real>(?:[のノ]{NUM})*)(?P<word>[のノ](?P<n>{NUM}))")
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
PUBLICATIONS = {
    "defense-1973": ("houritsu/07119731016116.htm", "e6e81ba83498f07d26174ac5930d98f0a84c7c1c76f1b6923904debb2e14ab5f"),
    "pension-2004": ("housei/15920040611104.htm", "3175d28ac8e3b3f41fb74bd7a27a7e5a13936175952f205ab1cba308ee51dcb1"),
    "pension-2012": ("housei/18020120822063.htm", "f3e13319be00baed555a15937f1a75e701e26ac058f9908d7e462fc9a7e282e8"),
}
AMENDMENTS = {
    "昭和四八年一〇月一六日法律第一一六号": ("329AC0000000165", "20_7", "1973-06-30"),
    "昭和六〇年七月二〇日総理府令第三五号": ("335M50000002060", "7", "1985-07-24"),
    "平成一四年三月二六日国家公安委員会規則第三号": ("360M50400000001", "20_2", "2002-06-30"),
}
CURRENT = {
    "municipal-combination": ("322AC0000000067", "285", "一部事務組合"),
    "child-allowance-partial-stoppage": ("336AC0000000238", "13_3", "その一部を支給しない"),
    "sports-sales-percentage": ("414AC0000000162", "19", "百分の十五を超えない範囲内において文部科学省令で定める金額"),
}
CURRENT_PROPOSALS = {
    ("322AC0000000067", "285"): "の一部事務組合",
    ("336AC0000000238", "13_3"): "の一部支給停止",
    ("414AC0000000162", "19"): "の百分の十五を超えない範囲内において文部科学省令で定める金額",
}


def bounded_proposal(text, start, legacy_end, *, law, source_scope, reviewed_paths, legacy_paths):
    """Offer a split only after the caller binds the law and its current target edition."""
    if source_scope != "main" or len(reviewed_paths) != 1 or legacy_paths or quoted_before(text, start):
        return None
    match = ARTICLE_PREFIX.fullmatch(text, start, legacy_end)
    if not match:
        return None
    article = key(match["base"], match["real"])
    beginning = CURRENT_PROPOSALS.get((law, article))
    stop = match.start("word")
    if beginning and text.startswith(beginning, stop):
        return {"address": article, "span": [start, stop], "quote": text[start:stop]}
    return None


def lexical_reading(text, span, following):
    start, end = span
    numeral_end = end - len(following)
    if not 0 <= start < numeral_end < end <= len(text) or text[numeral_end:end] != following:
        raise ValueError("The source neighbor span differs")
    match = ARTICLE_PREFIX.fullmatch(text, start, numeral_end)
    if match is None:
        raise ValueError("Expected a numbered article and a final の/ノ numeral")
    clean_end = match.start("word")
    article = key(match["base"], match["real"])
    legacy = key(match["base"], match["real"] + match["word"])
    production = CITE.match(text, start)
    if (production is None or production.end() != numeral_end or production.end("suffix") != numeral_end
            or key(production["article"], production["suffix"]) != legacy):
        raise ValueError("The raw production matcher no longer consumes exactly the reviewed numeral")
    return {"legacy_article": legacy, "legacy_span": [start, numeral_end], "legacy_quote": text[start:numeral_end],
            "reviewed_article": article, "reviewed_span": [start, clean_end], "reviewed_quote": text[start:clean_end],
            "retained_genuine_suffix": match["real"], "remaining_start": clean_end}


def publication_witnesses(root, *, offline):
    result = {}
    anchors = {"defense-1973": ("CA00043", "DA00071"), "pension-2004": ("DA01249", "DA01431"),
               "pension-2012": ("DA01369", "DA01373", "DA01374")}
    for name, (path, expected) in PUBLICATIONS.items():
        doc, evidence = house_document(root, HOUSE + path, expected=expected, offline=offline, expanded_layout=True)
        rows = [doc.paragraphs[doc.at(anchor)] for anchor in anchors[name]]
        if name == "pension-2004":
            index = doc.at("DA01431")
            heading = next((a for a, text in reversed(doc.paragraphs[:index]) if "".join(text.split()) == "附則"), None)
            if (heading, rows[-1][1].partition("　")[0]) != ("DA01249", "第四十一条"):
                raise ValueError("The age clause does not belong to original supplementary Article 41")
        result[name] = {**evidence, "paragraphs": dict(rows)}
    defense = result["defense-1973"]["paragraphs"]
    original = result["pension-2004"]["paragraphs"]
    deletion = result["pension-2012"]["paragraphs"]
    if (not defense["CA00043"].startswith("第二十条の七中「航空方面隊」の下に")
            or "同条を第二十条の八とし" not in defense["CA00043"]
            or "七十歳以上の使用される者" not in original["DA01431"]
            or "平成十六年法律第百四号" not in deletion["DA01369"]
            or deletion["DA01373"] != "附則第四十一条を次のように改める。"
            or deletion["DA01374"] != "第四十一条　削除"):
        raise ValueError("The original amendments do not corroborate the lexical referents")
    return result


def current_identity(db, law):
    revision, title, number, locator, kind = db.execute(
        "SELECT DISTINCT r.id,r.title,r.number,r.locator,r.source FROM inventory AS i JOIN revision AS r ON r.id=i.revision "
        "WHERE i.law=? AND i.status='CurrentEnforced' AND i.repeal='None'", (law,)
    ).fetchone()
    return {"law": law, "revision": revision, "title": title, "law_number": number, "locator": locator, "kind": kind,
            "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"}


def paths_for(nodes, article):
    return [path for path, item in nodes.items()
            if item == ("Article", article, 0, 0, 0) and ARTICLE_PATH.fullmatch(path)]


def current_target(db, source, law, article, legacy, phrase=None):
    evidence = current_identity(db, law)
    checksum, _, nodes, sentences = source(evidence["revision"])
    paths, rejected = paths_for(nodes, article), paths_for(nodes, legacy)
    result = {**evidence, "sha256": checksum, "article": article, "article_paths": paths,
              "legacy_article": legacy, "legacy_article_paths": rejected}
    if phrase:
        path, = paths
        matches = [{"xml_path": key, "text": text} for key, text in sentences.items()
                   if key.startswith(path + "/") and phrase in text and not any(nodes[key][2:])]
        if rejected or not matches:
            raise ValueError(f"The dated current body does not support the reviewed article in {law}")
        result["corroborating_sentences"] = matches
    return result


def amendment_history(root, law, prior_day):
    raw = (root / "api/history" / f"{law}.json").read_bytes()
    catalog = json.loads(raw)
    if catalog["law_info"]["law_id"] != law:
        raise ValueError("Mismatched e-Gov history identity")
    result = date_candidates(catalog["revisions"], date.fromisoformat(prior_day))
    return {"url": f"https://laws.e-gov.go.jp/api/2/law_revisions/{law}?response_format=json",
            "sha256": sha256(raw).hexdigest(), "prior_day_probe": prior_day,
            "catalog_candidates": result["latest_dated_candidates"], "metadata_revision_count": len(catalog["revisions"])}


def before_quote_anchor(text, stop, required):
    start = text.rfind(required, 0, stop)
    if start < 0:
        raise ValueError(f"Missing contextual referent anchor before the citation: {required}")
    return {"quote": required, "span": [start, start + len(required)]}


def referent_reading(row, reading, law, law_xml, nodes, sentences):
    text, start, tail = row["source_text"], row["span"][0], reading["remaining_start"]
    lexical, article = text[tail:], reading["reviewed_article"]
    if article == "285" and lexical.startswith("の一部事務組合"):
        target = "322AC0000000067"
        attestation = {"same_source_law": True} if law == target else before_quote_anchor(text, start, "地方自治法")
        return "municipal-combination", "の一部事務組合", attestation
    if article == "13_3" and lexical.startswith("の一部支給停止"):
        return "child-allowance-partial-stoppage", "の一部支給停止", before_quote_anchor(text, start, "児童扶養手当法")
    if article == "19" and lexical.startswith("の百分の十五を超えない範囲内において文部科学省令で定める金額") and law == "415M60000080051":
        lead = "独立行政法人日本スポーツ振興センター法（以下「法」という。）"
        path, = [key for key, sentence in sentences.items() if key.startswith(MAIN + "/Article[1]/")
                 and not any(nodes[key][2:]) and lead in sentence]
        if text[:start] != "法":
            raise ValueError("The rate provision must invoke the defined 法 shorthand")
        return "sports-sales-percentage", "の百分の十五", {"alias_source_path": path, "alias_quote": lead,
                                                              "alias_span": [sentences[path].index(lead), sentences[path].index(lead) + len(lead)]}
    if article == "41" and lexical.startswith("の七十歳以上の使用される者") and law == "427M60000100135":
        lead = "平成二十四年一元化法改正前の平成十六年改正法附則"
        if text[start - len(lead):start] != lead or "平成十六年法律第百四号" not in text:
            raise ValueError("The pension shorthand is not scoped to the retained pre-amendment supplementary act")
        return "pension-age", "の七十歳以上の使用される者", before_quote_anchor(text, start, lead)
    supplement = SUPPLEMENT.match(row["path"])
    if supplement and lexical.startswith("の一部を改め、"):
        root = resolve_path(law_xml, supplement[0])
        amendment = root.attrib["AmendLawNum"]
        target, target_article, _ = AMENDMENTS[amendment]
        if article != target_article:
            raise ValueError("The amendment names a different original article")
        if amendment.startswith("昭和四八年"):
            endpoint = "第二条中自衛隊法第二十条の改正規定、同法"
            qualifier = before_quote_anchor(text, start, endpoint)
            if "同条を同法第二十条の八とし" not in lexical:
                raise ValueError("Missing the same-article renumbering after the partial amendment")
        elif amendment.startswith("昭和六〇年") and law == target:
            item = row["path"].split("/Column[", 1)[0]
            date_path = item + "/Column[2]/Sentence[1]"
            date_quote = sentences[date_path]
            if date_quote != "昭和六十年七月二十五日" or not lexical.startswith("の一部を改め、第七条の三を第七条の五とし"):
                raise ValueError("The traffic amendment clause and paired effective-date table cell differ")
            qualifier = {"date_quote": date_quote, "date_path": date_path}
        elif amendment.startswith("平成一四年") and law == target:
            qualifier = before_quote_anchor(text, start, "第一条中風俗営業等の規制及び業務の適正化等に関する法律施行規則")
            if "は、平成十四年七月一日から施行する。" not in lexical:
                raise ValueError("The rule's partial amendment is outside the original effective-date clause")
        else:
            raise ValueError("Unknown target scope in partially amending language")
        return "partial-amendment", "の一部を改め", {"amendment": amendment, "scope": supplement[0], "target_basis": qualifier}
    raise ValueError(f"No independently reviewed lexical reading: {row['revision']} {row['path']}")


def evaluate(root, db, report_raw, *, offline):
    if sha256(report_raw).hexdigest() != INPUT_SHA:
        raise ValueError("The predecessor lexical inventory differs")
    basis = json.loads(report_raw)
    if digest(root / "bulk.zip") != basis["bulk_sha256"]:
        raise ValueError("The official bulk snapshot differs from the original candidate screen")
    pubs = publication_witnesses(root, offline=offline)
    receipts, targets, counts, controls = [], {}, Counter(), []
    with ZipFile(root / "bulk.zip") as archive:
        @lru_cache(maxsize=32)
        def source(revision):
            raw, checksum = source_bytes(root, archive, db, revision)
            _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
            elem = ET.fromstring(raw)
            law = elem if elem.tag == "Law" else elem.find(".//Law")
            return checksum, law, nodes, sentences

        for ordinal, row in enumerate(basis["current"]["observations"], 1):
            following = row["following_word_start"]
            if following == "級":
                continue
            revision = row["revision"]
            source_id = revision.split("_", 1)[0]
            checksum, law, nodes, sentences = source(revision)
            source_receipt = basis["current"]["source_editions"][revision]
            text, path = row["source_text"], row["path"]
            start, end = row["span"]
            if (checksum != source_receipt["sha256"] or any(nodes[path][2:]) or sentences[path] != text
                    or prose(resolve_path(law, path)) != text or text[start:end] != row["quote"]
                    or row["in_text_quotation"] != quoted_before(text, start)):
                raise ValueError(f"The official source differs from the original frozen candidate: {ordinal}")
            reading = lexical_reading(text, row["span"], following)
            if reading["legacy_article"] != row["existing_article"]:
                raise ValueError("The old article differs from the frozen observation")
            rule, lexeme, attestation = referent_reading(row, reading, source_id, law, nodes, sentences)
            article, legacy = reading["reviewed_article"], reading["legacy_article"]
            source_scope = "main" if path.startswith(MAIN + "/") else "supplement" if SUPPLEMENT.match(path) else None
            if not source_scope:
                raise ValueError("Unexpected source branch outside main or supplementary provisions")
            contexts = [source_scope] + (["text-quotation"] if row["in_text_quotation"] else [])
            if rule in CURRENT:
                law_id, expected, phrase = CURRENT[rule]
                if article != expected:
                    raise ValueError("The source points to the wrong law title/address context")
                if rule not in targets:
                    targets[rule] = {"status": "current-target-confirmed", **current_target(db, source, law_id, article, legacy, phrase)}
                target = rule
            elif rule == "partial-amendment":
                target = attestation["amendment"]
                law_id, _, prior_day = AMENDMENTS[target]
                if target not in targets:
                    history = amendment_history(root, law_id, prior_day)
                    if history["catalog_candidates"]:
                        raise ValueError("A newly available pre-amendment edition requires direct review")
                    targets[target] = {"status": "original-amendment-confirmed" if law_id == "329AC0000000165"
                                       else "original-target-body-unavailable-in-catalog",
                                       "current_identity_only": current_target(db, source, law_id, article, legacy),
                                       "prior_target_history": history}
                    if law_id == "329AC0000000165":
                        targets[target]["publication"] = "defense-1973"
                if law_id == "329AC0000000165" and text not in pubs["defense-1973"]["paragraphs"]["DA00071"]:
                    raise ValueError("The two current supplementary extracts diverge from the original signed-law text transcription")
            else:
                target = "pension-age"
                targets[target] = {"status": "original-supplementary-article-and-later-deletion-confirmed",
                                   "egov_id_from_number_candidate": "416AC0000000104",
                                   "law_number": "平成十六年法律第百四号",
                                   "title": "国民年金法等の一部を改正する法律", "article": article,
                                   "scope": "originating supplementary provisions", "original_publication": "pension-2004",
                                   "later_deletion_publication": "pension-2012", "complete_intermediate_consolidation": "unverified"}
            counts[(following, rule)] += 1
            counts[("source_scope", source_scope)] += 1
            counts[("target_evidence", targets[target]["status"])] += 1
            proposal = None
            if rule in CURRENT:
                target_evidence = targets[target]
                proposal = bounded_proposal(text, start, reading["legacy_span"][1], law=target_evidence["law"],
                                            source_scope=source_scope, reviewed_paths=target_evidence["article_paths"],
                                            legacy_paths=target_evidence["legacy_article_paths"])
                if proposal and (proposal["address"], proposal["span"], proposal["quote"]) != (
                        article, reading["reviewed_span"], reading["reviewed_quote"]):
                    raise ValueError("The current bounded rule proposes a different article boundary")
            tail = reading.pop("remaining_start")
            receipts.append({"ordinal": ordinal, "source_revision": revision, "source_sha256": checksum,
                             "source_law": source_id, "source_title": source_receipt["title"], "source_xml_path": path,
                             "source_law_number": law.findtext("LawNum"),
                             "source_url": f"https://laws.e-gov.go.jp/law/{source_id}/{revision.split('_', 1)[1]}",
                             "source_text": text, "original_screen_span": row["span"], "original_screen_quote": row["quote"],
                             "classification": "terminal-numeral-lexical", "contexts": contexts,
                             "rule": rule, "target_evidence_key": target, **reading,
                             "current_bounded_proposal": proposal,
                             "lexical_quote": lexeme, "lexical_span": [tail, tail + len(lexeme)], "binding": attestation})
        for row in basis["current"]["authenticated_controls"]:
            checksum, _, _, sentences = source(row["revision"])
            control = row["unchanged_parse"]
            lo, hi = control["span"]
            text = sentences[row["path"]]
            if checksum != row["source_sha256"] or text[lo:hi] != control["quote"] or text != row["source_text"]:
                raise ValueError("The matched numbered-article control differs from the official source")
            hit, = [hit for hit in citations(text, Titles((control["law"],))) if hit.start == lo]
            if (hit.end, hit.article, hit.paragraph, hit.law) != (hi, control["article"], control["paragraph"], control["law"]):
                raise ValueError("The genuine article or paragraph suffix differs from the retained control")
            controls.append({**row, "disposition": "preserve-genuine-suffix"})
    return {"input_sha256": INPUT_SHA, "bulk_sha256": basis["bulk_sha256"], "asof": basis["asof"],
            "reviewed_occurrences": len(receipts), "source_editions": len({row["source_revision"] for row in receipts}),
            "text_quotations": sum("text-quotation" in row["contexts"] for row in receipts),
            "genuine_prefix_suffixes_preserved": sum(bool(row["retained_genuine_suffix"]) for row in receipts),
            "current_bounded_proposals": sum(row["current_bounded_proposal"] is not None for row in receipts),
            "counts": {f"{family}/{value}": count for (family, value), count in sorted(counts.items())},
            "publications": pubs, "target_evidence": targets, "cases": receipts, "negative_controls": controls,
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--out", type=Path, default=REPORT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.out.resolve() in {INPUT.resolve(), args.db.resolve()}:
        parser.error("Use a distinct output path for the new source and target review")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        report = evaluate(args.data, db, INPUT.read_bytes(), offline=args.offline)
    raw = json_bytes(report)
    if args.verify:
        if args.out.read_bytes() != raw:
            raise ValueError("Retained lexical neighbor review differs from replay")
    else:
        write_atomic(args.out, raw)
    print(report["reviewed_occurrences"], "lexical boundaries", report["counts"])


if __name__ == "__main__":
    main()
