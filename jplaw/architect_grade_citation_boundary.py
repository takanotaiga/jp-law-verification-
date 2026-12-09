"""Measure article suffixes that consume the grade of an architect in the original XML."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .citation_probability import SENTENCES
from .cite import CITE, LEGACY_GRAMMAR, NUM, Titles, citations, key, number, quoted_before
from .counted_reference_index import source_bytes
from .history_national_second_spread_inventory import INPUT_SHA, architect_reading, inspect
from .history_source_absence_audit import ancestry, exact_body, sha, source_reference
from .history_text import read_history_body
from .next_paragraph_exclusion import article_parts
from .source import digest, json_bytes, write_atomic


ARCHITECT = "325AC1000000202"
STAFF_ORDER = "426M6000000A005"
TITLES = Titles(("建築士法",))
GRADE = re.compile(rf"第(?P<base>{NUM})条(?P<real>(?:[のノ]{NUM})*)(?P<grade>[のノ](?P<n>{NUM})級)")
NEIGHBOR = re.compile(rf"第{NUM}条(?:[のノ]{NUM})*[のノ]{NUM}(?P<following>分の|箇月|か月|カ月|部|人|回|歳|級|以上|以下)")


def observed_parse(text, start):
    matches = [entry for entry in citations(text, TITLES, grammar=LEGACY_GRAMMAR)
               if entry.start <= start < entry.end and entry.article]
    if len(matches) != 1:
        raise ValueError("Expected one parser article at the witnessed offset")
    citation = matches[0]
    return {"span": [citation.start, citation.end], "quote": citation.quote,
            "article": citation.article, "paragraph": citation.paragraph, "law": citation.law}


def grade_boundary(text, match, *, law_number):
    parsed = observed_parse(text, match.start())
    lexeme = f"{match['n']}級建築士"
    reading = key(match["base"], match["real"])
    grade = number(match["n"])
    if (grade not in ("1", "2") or not text[match.end():].startswith("建築士")
            or parsed["law"] not in {law_number, "建築士法"}
            or parsed["article"] != reading + "_" + grade):
        raise ValueError("The reviewed architect compound and the captured terminal article suffix differ")
    stop = match.start("grade")
    return {"existing_parse": parsed,
            "bounded_proposal": {"article": reading, "quote": text[parsed["span"][0]:stop],
                                 "span": [parsed["span"][0], stop], "following_occupational_grade": lexeme}}


def unchanged_control(tree, nodes, revision, checksum, path, article, paragraph, wording, target_path):
    text = tree[path]
    hit, = [entry for entry in citations(text, TITLES, grammar=LEGACY_GRAMMAR) if entry.law == "建築士法"]
    if (any(nodes[path][2:]) or hit.article != article or hit.paragraph != paragraph
            or GRADE.search(text) or wording not in text):
        raise ValueError("A negative control must retain its genuine article suffix")
    return {"revision": revision, "source_sha256": checksum, "path": path, "source_text": text,
            "unchanged_parse": observed_parse(text, hit.start), "lawful_target": target_path}


def corpus(root, db):
    rows = db.execute(SENTENCES.replace("ORDER BY", "AND (instr(s.text,'条の')>0 OR instr(s.text,'条ノ')>0) ORDER BY"))
    by_edition = defaultdict(list)
    for rev, path, text in rows:
        for match in NEIGHBOR.finditer(text):
            by_edition[rev].append((path, text, match))
    results, public_sources = [], {}
    with ZipFile(root / "bulk.zip") as archive:
        current, = db.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced' AND repeal='None'", (ARCHITECT,)).fetchone()
        raw, target_sha = source_bytes(root, archive, db, current)
        architect_articles = article_parts(raw, ("8_2", "5_2", "10_19", "10_21"))
        _, architect_nodes, _ = independent(raw, extra_kinds={"Sentence"})
        wrong_nodes = [p for p, witness in architect_nodes.items()
                       if witness[0] == "Article" and witness[1] in {"8_2_1", "8_2_2"} and not any(witness[2:])]
        death_notice = architect_articles["8_2"]["sentence_rows"]["Paragraph[1]/ParagraphSentence[1]/Sentence[1]"]
        if wrong_nodes or "一級建築士、二級建築士又は木造建築士" not in death_notice or "届け出なければならない" not in death_notice:
            raise ValueError("The architect licence categories and absence of invented digit suffixes must match raw XML")
        target = {"revision": current, "sha256": target_sha, "articles": architect_articles, "wrong_article_paths": wrong_nodes}
        for rev, entries in sorted(by_edition.items()):
            raw, checksum = source_bytes(root, archive, db, rev)
            _, n, s = independent(raw, extra_kinds={"Sentence"})
            label, = db.execute("SELECT title FROM revision WHERE id=?", (rev,)).fetchone()
            public_sources[rev] = {"sha256": checksum, "title": label}
            for path, text, match in entries:
                if s[path] != text or any(n[path][2:]):
                    raise ValueError("A corpus snippet or its active scope disagrees with the original XML")
                taken = CITE.match(text, match.start())
                numeral_end = match.end("following") - len(match["following"])
                if not taken or taken.end("suffix") != numeral_end:
                    raise ValueError("The expected suffix collision differs from the active grammar")
                result = {"revision": rev, "path": path, "source_text": text, "span": list(match.span()),
                          "quote": match[0], "following_word_start": match["following"],
                          "existing_article": key(taken["article"], taken["suffix"]),
                          "in_text_quotation": quoted_before(text, match.start()),
                          "status": "lexical-lead-not-individually-adjudicated"}
                if match["following"] == "級":
                    grade, = [g for g in GRADE.finditer(text) if g.span() == match.span()]
                    reviewed = grade_boundary(text, grade, law_number="昭和二十五年法律第二百二号")
                    relation = ancestry(n, path)
                    article, = [k["number"] for k in relation if k["kind"] == "Article"]
                    if rev.split("_", 1)[0] != STAFF_ORDER or article not in ("15_3", "15_4") or "死亡等の届出の受理" not in text:
                        raise ValueError("The current case's licence role, source scope and death-notice subject do not match")
                    result.update(reviewed, source_article=article, status="confirmed-architect-grade-token-boundary")
                results.append(result)

        order_revision, = db.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced'", (STAFF_ORDER,)).fetchone()
        b, checksum = source_bytes(root, archive, db, order_revision)
        _, n, tree = independent(b, extra_kinds={"Sentence"})
        order = article_parts(b, ("15_3", "15_4"))
        controls = []
        for article in ("15_3", "15_4"):
            path = order[article]["path"] + "/Paragraph[1]/Item[3]/ItemSentence[1]/Sentence[1]"
            controls.append(unchanged_control(tree, n, order_revision, checksum, path, "5_2", "1",
                                              "住所等の届出の受理", architect_articles["5_2"]["path"]))
        for law, relative_path, wording in (
                ("414M60000008013", "Article[1]/Paragraph[260]/Item[5]/ItemSentence[1]/Sentence[1]",
                 "建築士法第八条の二の届出の受理"),
                ("506M60004008009", "Article[54]/Paragraph[1]/Item[3]/ItemSentence[1]/Column[1]/Sentence[1]",
                 "建築士法第八条の二（第一号に限る。）の一級建築士")):
            revision, = db.execute("SELECT revision FROM inventory WHERE law=? AND status='CurrentEnforced'", (law,)).fetchone()
            raw, checksum = source_bytes(root, archive, db, revision)
            _, control_nodes, control_tree = independent(raw, extra_kinds={"Sentence"})
            path = "/Law[1]/LawBody[1]/MainProvision[1]/" + relative_path
            controls.append(unchanged_control(control_tree, control_nodes, revision, checksum, path, "8_2", "",
                                              wording, architect_articles["8_2"]["path"]))
    return {"scope": "Current enforced, active, unquoted XML path stream under MainProvision and SupplProvision.",
            "screened_sentences": db.execute(f"SELECT count(*) FROM ({SENTENCES})").fetchone()[0],
            "counts_by_following_token": dict(Counter(r["following_word_start"] for r in results)),
            "reviewed_architect_grade_hits": sum(row["status"] == "confirmed-architect-grade-token-boundary" for row in results),
            "target": target, "source_editions": public_sources, "observations": results, "authenticated_controls": controls}


def historical(root, baseline, *, offline):
    if sha(baseline) != INPUT_SHA:
        raise ValueError("The historic cohort used for the lexical regression differs")
    report = json.loads(baseline)
    row, = [r for r in report["references"] if r["law_candidates"] == [ARCHITECT]
            and r["address"] == ["12_1", "", ""] and any(t["status"] == "address-absent" for t in r["targets"])]
    source = source_reference(root, row, "昭和二十五年法律第二百二号", offline=offline)
    alternate, = row["targets"]
    receipt, _ = exact_body(root, alternate["revision"], alternate["source_sha256"], offline=offline)
    _, raw = read_history_body(root, receipt["revision"])
    _, view = inspect(raw, revision=receipt["revision"], official_xml=True)
    corrected = architect_reading(source["source_text"], row["span"][1], view)
    marker, = [m for m in GRADE.finditer(source["source_text"]) if row["span"][0] <= m.start() < row["span"][1]]
    lexical = grade_boundary(source["source_text"], marker, law_number="昭和二十五年法律第二百二号")
    if lexical["bounded_proposal"]["article"] != corrected["corrected_address"][0]:
        raise ValueError("The historical architecture compound must resolve to unsuffixed Article 12")
    return {"source": source, "exact_target": receipt, "lexical_evidence": lexical, "witness": corrected}


def run(root, db, baseline, *, offline):
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if metadata.get("index_ready") != "1" or digest(root / "bulk.zip") != metadata["bulk_sha256"]:
        raise ValueError("The exact archive must match the current index")
    current = corpus(root, db)
    return {"asof": metadata["asof"], "bulk_sha256": metadata["bulk_sha256"], "historical_scan_sha256": INPUT_SHA,
            "current": current, "historical_case": historical(root, baseline, offline=offline),
            "proposed_rule": "Inside a reference explicitly bound to the Architect Act, treat its final の/ノ followed by the recognized lexical grade 一級建築士 or 二級建築士 as the start of the occupational phrase. Preserve any true earlier article suffixes and do not truncate an ordinary provision citation followed by a paragraph or item marker.",
            "limits": [
                "The neighbor scan counts only the specified character continuations. Its non-grade matches are leads and remain unadjudicated.",
                "The source pipeline and its frozen historical scans were not modified.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--historical-scan", type=Path, default=Path("data/history-national-second-spread-crossrefs.json"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = run(args.data, db, args.historical_scan.read_bytes(), offline=args.offline)
    raw = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The source-bound lexical inventory differs")
    else:
        write_atomic(args.report, raw)
    print(json.dumps({"grade_matches": result["current"]["reviewed_architect_grade_hits"],
                      "neighbor_counts": result["current"]["counts_by_following_token"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
