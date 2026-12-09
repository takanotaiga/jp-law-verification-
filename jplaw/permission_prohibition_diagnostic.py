"""Screen a disjoint permission/prohibition scope diagnostic from official XML."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .addressed_opposition_sample import article_key
from .audit import independent
from .citation_probability import SENTENCES
from .counted_reference_index import source_bytes
from .same_article_opposition import ARTICLE_PATH, CLAUSE_SEPARATOR
from .source import digest, json_bytes, write_atomic


SEED = "5046849673c59512845e1c3a161f59a0f5c28395"
MIN_FAMILIES = 8
MAX_FAMILIES = 12
MODES = {"することができる": "permission", "してはならない": "prohibition"}
MODAL = re.compile("|".join(MODES))
TOPIC = re.compile(r"^(?:ただし[、，])?([^、，。；;「」]{1,45}?)は[、，]")
FUNDING_TERMS = ("使用人の給料", "帳簿書類の購入費", "事務所の使用料")
FUNDING_RESTRICTION = "報酬の支払に充てるため"
FUNDING_FORMULA = "grants-for-administrative-costs-excluding-remuneration"


def lexical_occurrences(text):
    terminal = len(text.rstrip("。．\r\n\t "))
    initial = TOPIC.match(text)
    for mark in MODAL.finditer(text):
        action = CLAUSE_SEPARATOR.split(text[:mark.start()])[-1]
        if len(action) < 5:
            continue
        start, end = mark.start() - len(action), mark.end()
        yield action, {"mode": MODES[mark[0]], "span": [start, end], "quote": text[start:end], "text": text,
                       "marker_span": list(mark.span()), "sentence_final": end == terminal,
                       "printed_topic": ({"quote": initial[1], "span": list(initial.span(1))} if initial else None)}


def rank(revision, path, action):
    key = json.dumps([SEED, revision, path, action], ensure_ascii=False, separators=(",", ":")).encode()
    return sha256(key).hexdigest()


def candidates(db, excluded):
    base = SENTENCES.rsplit("ORDER BY", 1)[0]
    population, = db.execute(f"SELECT count(*) FROM ({base})").fetchone()
    marked = (base + " AND (instr(s.text,'することができる') > 0 OR instr(s.text,'してはならない') > 0) "
              "ORDER BY s.revision,s.path")
    counts, occurrences = Counter(marker_bearing_sentences=0), defaultdict(list)
    for revision, path, text in db.execute(marked):
        counts["marker_bearing_sentences"] += 1
        headings = list(ARTICLE_PATH.finditer(path))
        if not headings:
            continue
        article = path[:headings[-1].end()]
        for action, witness in lexical_occurrences(text):
            occurrences[revision, article, action].append({**witness, "path": path})
            counts["lexical_occurrences"] += 1
    rows = []
    for (revision, article, action), witnesses in sorted(occurrences.items()):
        if {row["mode"] for row in witnesses} != set(MODES.values()):
            continue
        counts["lexical_pairs"] += 1
        printed, = db.execute("SELECT num FROM node WHERE revision=? AND path=?", (revision, article)).fetchone()
        row = {"case_id": rank(revision, article, action), "revision": revision, "article_path": article,
               "article_number": printed, "action_fragment": action, "witnesses": witnesses}
        terminal = [witness for witness in witnesses if witness["sentence_final"]]
        final_modes = {witness["mode"] for witness in terminal}
        if article_key(row) in excluded:
            reason = "previously-reviewed-or-modeled-article"
        elif final_modes != set(MODES.values()):
            reason = "embedded-modal-phrase-without-sentence-final-pair"
        else:
            reason = None
        verbatim_topics = {mode: sorted({entry["printed_topic"]["quote"] for entry in terminal
                                        if entry["mode"] == mode and entry["printed_topic"]})
                           for mode in MODES.values()}
        rows.append({**row, "exclusion": reason, "printed_topics": verbatim_topics})
        counts[reason or "eligible_sentence_final_pairs"] += 1
    return population, counts, rows


def corroborate(root, db, rows):
    with ZipFile(root / "bulk.zip") as archive:
        for row in rows:
            revision, article = row["revision"], row["article_path"]
            raw, checksum = source_bytes(root, archive, db, revision)
            _, nodes, texts = independent(raw, extra_kinds={"Sentence"})
            if nodes.get(article) != ("Article", row["article_number"], 0, 0, 0):
                raise ValueError(f"Unexpected printed article: {revision} {article}")
            for witness in row["witnesses"]:
                path = witness["path"]
                begin, end = witness["span"]
                marker_start, marker_end = witness["marker_span"]
                original = texts.get(path, "")
                if (not path.startswith(article + "/") or nodes.get(path, (None,))[0] != "Sentence"
                        or any(nodes[path][2:]) or witness["text"] != original
                        or not 0 <= begin <= marker_start < marker_end == end <= len(original)
                        or original[begin:end] != witness["quote"]
                        or MODES.get(original[marker_start:marker_end]) != witness["mode"]
                        or witness["sentence_final"] != (marker_end == len(original.rstrip("。．\r\n\t ")))):
                    raise ValueError(f"Candidate differs from the original XML span: {revision} {path}")
            source, locator, title = db.execute("SELECT source,locator,title FROM revision WHERE id=?", (revision,)).fetchone()
            law, edition = revision.split("_", 1)
            row["title"] = title
            row["source"] = {"kind": source, "locator": locator, "sha256": checksum,
                             "url": f"https://laws.e-gov.go.jp/law/{law}/{edition}"}


def dependencies(row):
    tokens = {("law", row["revision"][:15])}
    permission = [w["text"] for w in row["witnesses"] if w["mode"] == "permission" and w["sentence_final"]]
    prohibition = [w["text"] for w in row["witnesses"] if w["mode"] == "prohibition" and w["sentence_final"]]
    if (any(all(term in text for term in FUNDING_TERMS) for text in permission)
            and any(FUNDING_RESTRICTION in text for text in prohibition)):
        tokens.add(("formula", FUNDING_FORMULA))
    return tokens


def family_sample(rows):
    """Select at most one from each connected component of shared formula/law."""
    pending = {row["case_id"]: dependencies(row) for row in rows if row["exclusion"] is None}
    families = []
    while pending:
        first = min(pending)
        component, terms = {first}, pending.pop(first)
        while linked := {key for key, other in pending.items() if other & terms}:
            component.update(linked)
            for key in linked:
                terms |= pending.pop(key)
        families.append({"representative": first, "members": sorted(component),
                         "dependence_keys": [list(token) for token in sorted(terms)]})
    return families, {group["representative"] for group in families[:MAX_FAMILIES]}


def evaluate(root, db, screen_raw, prior_raw, addressed_raw):
    screen, prior, addressed = (json.loads(raw) for raw in (screen_raw, prior_raw, addressed_raw))
    screen_hash = sha256(screen_raw).hexdigest()
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (prior["screen_sha256"] != screen_hash or addressed["screen_sha256"] != screen_hash
            or meta["asof"] != screen["asof"] or meta["index_ready"] != "1"
            or meta["bulk_sha256"] != screen["bulk_sha256"] or digest(root / "bulk.zip") != meta["bulk_sha256"]):
        raise ValueError("A completed official corpus and the matching frozen exclusion frame are required")
    excluded = {article_key(row) for row in [*prior["review"], *addressed["cases"], *screen["reviewed_cases"]]}
    population, counts, rows = candidates(db, excluded)
    corroborate(root, db, rows)
    families, chosen = family_sample(rows)
    report = {
        "asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "active_sentence_population": population,
        "source_frame_hashes": {"original_screen": screen_hash, "old_review": sha256(prior_raw).hexdigest(),
                                "addressed_pilot": sha256(addressed_raw).hexdigest()},
        "excluded_prior_law_article_units": len(excluded), "scan_counts": dict(counts),
        "eligible_laws": len({r["revision"][:15] for r in rows if r["exclusion"] is None}),
        "families": families, "requested_minimum_families": MIN_FAMILIES, "selection_limit": MAX_FAMILIES,
        "sample_size": len(chosen), "shortfall": max(0, MIN_FAMILIES - len(chosen)),
        "scope": "Replace the original obligation marker by the exact permission marker することができる, while retaining the same article, unchanged action fragments and exact prohibition marker. Admit only sentence-final occurrences of both. Confirm all lexical candidates in an independent raw XML parse.",
        "cases": rows,
        "limits": ["The morphology does not cover other verb endings, cross-article relationships or actor identity.",
                   "Printed topic wording is a source observation. Different topic phrases can denote overlapping actors.",
                   "Shared law and the observed funding formula define conservative dependence clusters.",
                   "Neither a semantic label nor model output has been provided for this diagnostic."],
        "review_protocol": [
            "Give annotators the sampled revision, article and sentence spans without extracted topic or family labels.",
            "Review each paired actor, action, object and time, and any explicit exceptions or priority in that article.",
            "Anchor separately one text span for each norm and the language indicating relation or uncertainty.",
            "Missing scope information remains unresolved. A quotation within a single norm cannot support separation by itself.",
            "Score a later sealed prediction at the family level. Report class counts, no-proposal cases and supported versus unsupported distinct claims. Do not estimate corpus-wide performance from this diagnostic.",
        ],
    }
    sample = {
        "diagnostic_sha256": sha256(json_bytes(report)).hexdigest(), "seed_commit": SEED,
        "initial_candidate_pairs": counts["lexical_pairs"], "eligible_family_count": len(families),
        "sample_size": len(chosen), "shortfall": report["shortfall"], "pinned_bulk_sha256": meta["bulk_sha256"],
        "cases": [
            {**{key: row[key] for key in ("case_id", "revision", "article_path", "article_number", "source")},
             "witnesses": [{key: witness[key] for key in ("mode", "path", "span", "quote", "marker_span")}
                           for witness in row["witnesses"] if witness["sentence_final"]]}
            for row in sorted(rows, key=lambda row: row["case_id"]) if row["case_id"] in chosen
        ],
    }
    return report, sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = {"data": "data", "db": "data/law.db", "screen": "evidence/same-article-opposition.json",
              "prior": "evidence/opposition-probability-review.json", "addressed": "evidence/addressed-opposition-sample.json",
              "report": "evidence/permission-prohibition-diagnostic.json",
              "sample": "evidence/permission-prohibition-diagnostic-sample.json"}
    for name, value in inputs.items():
        parser.add_argument(f"--{name}", type=Path, default=Path(value))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    files = [getattr(args, name) for name in inputs]
    if len({path.resolve() for path in files}) != len(files):
        parser.error("Inputs and outputs must be distinct")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        report, sample = evaluate(args.data, db, args.screen.read_bytes(), args.prior.read_bytes(), args.addressed.read_bytes())
    for path, row in ((args.report, report), (args.sample, sample)):
        output = json_bytes(row)
        if args.verify:
            if path.read_bytes() != output:
                raise ValueError("The retained scope diagnostic differs from raw-corpus replay")
        else:
            write_atomic(path, output)
    print(report["scan_counts"], report["sample_size"], "family representatives", report["shortfall"], "under minimum")


if __name__ == "__main__":
    main()
