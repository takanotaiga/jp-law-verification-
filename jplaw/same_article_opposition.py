"""Screen apparently opposed wording and replay two source-grounded scopes."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .audit import independent
from .citation_probability import SENTENCES
from .dated_enactment import xml_record
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.SameArticleOppositionCertificates"
MARKERS = {"しなければならない": "obligation", "してはならない": "prohibition"}
MARKER = re.compile("|".join(MARKERS))
ARTICLE_PATH = re.compile(r"/Article\[[1-9]\d*\]")
CLAUSE_SEPARATOR = re.compile(r"[、，。；;「」『』（）：:]|ときは|者は|ものは|機関は|場合は|場合には|あつては|あっては|ては|については|おいては")
DRIVER = "一般乗用旅客自動車運送事業者の事業用自動車の運転者"
REFUSAL = "食事若しくは休憩のため運送の引受けをすることができない場合"
RETURN = "乗務の終了等のため車庫若しくは営業所に回送しようとする場合"
TAXI_REVISION = "331M50000800044_20261001_508M60000800083"
TAXI_API = {"revision": TAXI_REVISION, "sha256": "a67fc2c5a86652241cbaaba6a1cc26947df51c0f65f3fa03e9ff2eb90a25a309"}
MEDICAL_REVISION = "335AC0000000145_20260521_505AC0000000063"
MEDICAL_API = {"revision": MEDICAL_REVISION, "sha256": "d99b41754c00ad30be800158e3706e5ea7ebad99ee891da5275b1314faf7a127"}
MEDICAL_ACTION = "第二十三条の二の二十三第一項の登録を"
MEDICAL_QUALIFICATION = "次に掲げる要件の全てに適合しているとき"
MEDICAL_DISQUALIFICATION = "次の各号のいずれかに該当するとき"


def sentences(db):
    return db.execute(SENTENCES)


def leads(db):
    groups = defaultdict(list)
    counts = Counter()
    for revision, path, text in sentences(db):
        counts["sentences"] += 1
        if not any(marker in text for marker in MARKERS):
            continue
        counts["sentences_with_markers"] += 1
        articles = list(ARTICLE_PATH.finditer(path))
        if not articles:
            continue
        article = path[:articles[-1].end()]
        for marker in MARKER.finditer(text):
            action = CLAUSE_SEPARATOR.split(text[:marker.start()])[-1]
            if len(action) < 5:
                counts["markers_with_short_or_missing_action"] += 1
                continue
            start = marker.start() - len(action)
            groups[revision, article, action].append({"path": path, "text": text,
                "span": [start, marker.end()], "quote": text[start:marker.end()],
                "mode": MARKERS[marker[0]]})
            counts["markers_grouped_by_article_and_action"] += 1
    rows = []
    for (revision, article, action), witnesses in sorted(groups.items()):
        if {w["mode"] for w in witnesses} != set(MARKERS.values()):
            continue
        number, = db.execute("SELECT num FROM node WHERE revision=? AND path=?", (revision, article)).fetchone()
        if any(w["mode"] == "prohibition" and "前項の規定にかかわらず、" + w["quote"] in w["text"] for w in witnesses):
            cue = "explicit-previous-paragraph-override"
        elif any(w["mode"] == "prohibition" and "前項の場合以外の場合には、" + w["quote"] in w["text"] for w in witnesses):
            cue = "explicit-complement-of-previous-paragraph"
        else:
            cue = "scope-and-priority-unreviewed"
        rows.append({"revision": revision, "article_path": article, "article_number": number,
                     "action_fragment": action, "witnesses": witnesses, "cue": cue, "disposition": "unreviewed"})
    return rows, counts


def validate_witness(projection, expected):
    nodes, text = projection
    path = expected["path"]
    start, end = expected["span"]
    if (nodes.get(path, (None,))[0] != "Sentence" or any(nodes[path][2:]) or
            text.get(path) != expected["text"] or text[path][start:end] != expected["quote"]):
        raise ValueError(f"Independently parsed source differs at {path}")


def project(raw):
    _, nodes, text = independent(raw, extra_kinds={"Sentence"})
    return nodes, text


def review_pair(row, projection, *, asof):
    revision = row["revision"]
    article = row["article_path"]
    if (revision, row["article_number"], row["action_fragment"]) == (TAXI_REVISION, "50", "回送板を掲出"):
        head = f"{DRIVER}は、"
        first = f"{head}{REFUSAL}又は{RETURN}には、回送板を掲出しなければならない。"
        second = f"{head}前項の場合以外の場合には、回送板を掲出してはならない。"
        selectors = {"obligation": 6, "prohibition": 7}
        source_patterns = {"obligation": re.escape(first), "prohibition": re.escape(second)}
        interpretation = {"kind": "explicit-condition-complement", "actor": DRIVER, "action": "回送板の掲出",
                          "conditions": {"cannot-accept-hire-for-meal-or-break": REFUSAL,
                                         "returning-to-garage-or-depot": RETURN}}
    elif (revision, row["article_number"], row["action_fragment"]) == (MEDICAL_REVISION, "23_7", MEDICAL_ACTION):
        selectors = {"obligation": 1, "prohibition": 2}
        source_patterns = {
            "obligation": re.escape("厚生労働大臣は、前条第一項の規定により登録を申請した者（以下この条において「登録申請者」という。）が"
                                    + MEDICAL_QUALIFICATION + "は、" + MEDICAL_ACTION + "しなければならない。"),
            "prohibition": re.escape("厚生労働大臣は、登録申請者が" + MEDICAL_DISQUALIFICATION
                                     + "は、前項の規定にかかわらず、" + MEDICAL_ACTION + "してはならない。"),
        }
        interpretation = {"kind": "explicit-disqualification-precedence", "actor": "厚生労働大臣",
                          "action": MEDICAL_ACTION.removesuffix("を"),
                          "conditions": {"meets-all-registration-requirements": MEDICAL_QUALIFICATION,
                                         "has-any-disqualifying-condition": MEDICAL_DISQUALIFICATION}}
    else:
        return None

    checked = {}
    for mode, paragraph in selectors.items():
        expected_path = f"{article}/Paragraph[{paragraph}]/ParagraphSentence[1]/Sentence[1]"
        match, = [w for w in row["witnesses"] if w["mode"] == mode and w["path"] == expected_path]
        validate_witness(projection, match)
        if not re.fullmatch(source_patterns[mode], match["text"]):
            raise ValueError(f"Reviewed wording or scope changed at {expected_path}")
        prefix = f"{article}/Paragraph[{paragraph}]/"
        nodes, texts = projection
        direct = [p for p in texts if p.startswith(prefix)]
        if any(any(nodes[p][2:]) for p in direct):
            raise ValueError(f"Inactive or quoted text requires further review at {expected_path}")
        if interpretation["kind"] == "explicit-condition-complement" and direct != [expected_path]:
            raise ValueError(f"A new sentence requires review at {expected_path}")
        checked[mode] = [{"path": p, "text": texts[p]} for p in direct]
    condition_order = list(interpretation["conditions"])
    return {**interpretation, "asof": asof, "revision": revision, "article_number": row["article_number"],
            "source_context": checked, "condition_order": condition_order,
            "results": truth_table(interpretation["kind"], condition_order)}


def truth_table(kind, conditions):
    records = []
    for first, second in product((False, True), repeat=2):
        enabled = [condition for condition, yes in zip(conditions, (first, second)) if yes]
        if kind == "explicit-condition-complement":
            expected = ["obligation" if first or second else "prohibition"]
            mutation = first or second
        elif kind == "explicit-disqualification-precedence":
            expected = ["prohibition"] if second else (["obligation"] if first else [])
            mutation = first and second
        else:
            raise ValueError(f"Unknown model {kind}")
        records.append({"enabled": enabled, "expected_modes": expected, "opposition_without_guard": mutation})
    return records


def run(root, database, *, offline):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        meta = dict(db.execute("SELECT key,value FROM run_metadata"))
        if meta["index_ready"] != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
            raise ValueError("A complete and provenance-pinned corpus is required")
        rows, counts = leads(db)
        revisions = dict(db.execute("SELECT id,source || ' ' || locator FROM revision"))
        hashes = dict(db.execute("SELECT id,sha256 FROM revision"))
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["revision"]].append(row)
    audited = {}
    cases = []
    with ZipFile(root / "bulk.zip") as archive:
        for revision, pairs in grouped.items():
            source, locator = revisions[revision].split(" ", 1)
            if source != "bulk":
                raise ValueError(f"No pinned bulk witness for {revision}")
            raw = archive.read(locator)
            if sha256(raw).hexdigest() != hashes[revision]:
                raise ValueError(f"Bulk digest differs for {revision}")
            bulk = project(raw)
            audited[revision] = {"member": locator, "sha256": hashes[revision]}
            for pair in pairs:
                for witness in pair["witnesses"]:
                    validate_witness(bulk, witness)
                if revision in (TAXI_REVISION, MEDICAL_REVISION):
                    candidate = review_pair(pair, bulk, asof=meta["asof"])
                    if candidate is None:
                        continue
                    spec = TAXI_API if revision == TAXI_REVISION else MEDICAL_API
                    api_raw, api = xml_record(root, spec, offline=offline)
                    compared = review_pair(pair, project(api_raw), asof=meta["asof"])
                    if candidate != compared:
                        raise ValueError(f"Bulk and API representations disagree for {revision}")
                    cases.append({**candidate, "api": api})
                    pair["disposition"] = candidate["kind"]
    if {case["revision"] for case in cases} != {TAXI_REVISION, MEDICAL_REVISION} or len(cases) != 2:
        raise ValueError("The pinned source-linked evaluations cannot be reconstructed")
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "screen_counts": dict(counts),
            "candidate_count": len(rows), "cue_counts": dict(Counter(p["cue"] for p in rows)),
            "status_counts": dict(Counter(p["disposition"] for p in rows)),
            "source_revisions": audited, "candidates": rows, "reviewed_cases": cases,
            "limitations": ["only two exact morphology markers in active unquoted main and supplementary sentences",
                            "an equal action fragment in the same article does not establish a common actor or action",
                            "the two interpretations fix the reviewed actor and action and cover the snapshot day",
                            "eligibility and each disqualifying condition are treated as supplied Boolean inputs",
                            "the legal meaning of the remaining candidates and full-corpus semantic precision are unmeasured"]}


def generated_norm(identifier, mode, actor, action, day, scope, overrides=()):
    return ("⟨" + ", ".join([lean_string(identifier), lean_string(actor), lean_string(action), f".{mode}",
                               str(day), str(day + 1), scope, "[]", lean_list(overrides, lean_string)]) + "⟩")


def tables(case):
    first, second = (f"(.atom {lean_string(key)})" for key in case["condition_order"])
    if case["kind"] == "explicit-condition-complement":
        effective = f"(.either {first} {second})"
        duty_scope, ban_scope, hypothetical_scope = effective, f"(.negate {effective})", ".truth"
        overrides = ()
    else:
        duty_scope, ban_scope, hypothetical_scope = first, second, second
        overrides = ("duty",)
    subject, action = case["actor"], case["action"]
    day = date.fromisoformat(case["asof"]).toordinal()
    duty = generated_norm("duty", "obligation", subject, action, day, duty_scope)
    ban = generated_norm("ban", "prohibition", subject, action, day, ban_scope, overrides)
    unguarded = generated_norm("ban", "prohibition", subject, action, day, hypothetical_scope)
    def render_world(row):
        return f"⟨{lean_list(row['enabled'], lean_string)}, [], {day}⟩"
    def modes(row):
        return lean_list(row["expected_modes"], lambda mode: f".{mode}")
    worlds = lean_list(case["results"], render_world)
    expected = lean_list(case["results"], modes)
    counterfactual = lean_list(case["results"], lambda row: str(row["opposition_without_guard"]).lower())
    return {
        "source-scope-effects": f"({worlds} : List World).map (fun w => (effective [{ban}, {duty}] w).map Norm.mode) = {expected}",
        "source-scope-no-opposition": f"({worlds} : List World).any (contradictoryAt [{ban}, {duty}]) = false",
        "counterfactual-omitting-protection": f"({worlds} : List World).map (contradictoryAt [{unguarded}, {duty}]) = {counterfactual}",
    }


def generate(report):
    fingerprint = sha256(json_bytes(report)).hexdigest()
    bindings, declarations = {}, []
    for case in report["reviewed_cases"]:
        for kind, statement in tables(case).items():
            binding = {"report_sha256": fingerprint, "revision": case["revision"],
                       "article_number": case["article_number"], "kind": kind}
            key = sha256(json_bytes(binding)).hexdigest()
            bindings[key] = binding
            declarations.append(f"theorem cert_{key} :\n  {statement} := rfl\n#print axioms cert_{key}")
    return (f"import JPVerify.Core\n\nnamespace {NAMESPACE}\n\n" + "\n\n".join(declarations)
            + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    for name in ("report", "lean-output", "manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = run(args.data, args.db, offline=args.offline)
    raw = json_bytes(report)
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "lean_toolchain_sha256": digest(Path("lean-toolchain")),
                           "lean_core_sha256": digest(Path("JPVerify/Core.lean")), "bindings": bindings})
    artifacts = [(args.report, raw), (args.lean_output, lean), (args.manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The screened evidence or source-bound certificates differ from the retained run")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(output)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(report["candidate_count"], "wording candidates", report["status_counts"], len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
