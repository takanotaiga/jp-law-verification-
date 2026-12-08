"""Bind Companies Act Enforcement Regulation Article 169 and verify its numerical test."""
import argparse
from fractions import Fraction
from hashlib import sha256
from html import unescape
from http.cookiejar import CookieJar
from itertools import product
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.request import HTTPCookieProcessor, Request, build_opener

from .amendment_inventory import xml_supplements
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .ndl_history import law_number_key, lookup
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


SITE = "https://www.japaneselawtranslation.go.jp"
NAMESPACE = "JPVerify.BondDelegationCertificates"
EDITION = re.compile(r'<span class="label">最終更新：</span>\s*([^<]+?)\s*</div>')
DOWNLOAD = re.compile(r'<a id="textDownload" href="([^"]+)">')
FORMULA = re.compile(
    rf"法第七百二条に規定する法務省令で定める場合は、ある種類（法第六百八十一条第一号に規定する種類をいう。"
    rf"以下この条において同じ。）の社債の総額を当該種類の各社債の金額の最低額で除して得た数が({NUM})を下回る場合とする。"
)


def read_edition(root, spec, *, offline):
    identifier = str(spec["id"])
    if not identifier.isdecimal() or not re.fullmatch(rf"/ja/laws/download/{identifier}/13/[A-Za-z0-9._-]+\.txt",
                                                     spec["download"]):
        raise ValueError("Unexpected Ministry of Justice publication path")
    view = f"/ja/laws/view/{identifier}"
    folder = root / "moj" / "translation"
    html_path = folder / f"{identifier}.html"
    text_path = folder / f"{identifier}.txt"

    def parse(raw):
        html = raw.decode("utf-8")
        labels = EDITION.findall(html)
        if len(labels) != 1 or law_number_key(unescape(labels[0])) != spec["last_amendment"]:
            raise ValueError("Ministry of Justice edition metadata differs")
        if DOWNLOAD.findall(html) != [spec["download"]]:
            raise ValueError("Ministry of Justice edition links another downloadable file")

    if not html_path.exists() or not text_path.exists():
        if offline:
            raise ValueError("Missing Ministry of Justice archive")
        session = build_opener(HTTPCookieProcessor(CookieJar()))

        def read(path, referer):
            request = Request(SITE + path, headers={"Referer": SITE + referer, "User-Agent": "Mozilla/5.0"})
            with session.open(request, timeout=25) as response:
                if response.geturl() != SITE + path:
                    raise ValueError("Ministry of Justice publication address changed")
                return response.read()

        read("/ja", "/")
        view_bytes = read(view, "/ja")
        parse(view_bytes)
        text_bytes = read(spec["download"], view)
        if sha256(text_bytes).hexdigest() != spec["text_sha256"]:
            raise ValueError("Ministry of Justice downloadable text hash differs")
        write_atomic(html_path, view_bytes)
        write_atomic(text_path, text_bytes)
    parse(html_path.read_bytes())
    raw = text_path.read_bytes()
    if sha256(raw).hexdigest() != spec["text_sha256"]:
        raise ValueError("Archived Ministry of Justice text hash differs")
    return raw, {"view_url": SITE + view, "text_url": SITE + spec["download"],
                 "archive": str(text_path.relative_to(root)), "text_sha256": spec["text_sha256"],
                 "last_amendment": spec["last_amendment"]}


def audit(root, spec, *, offline):
    jlt, ministry = read_edition(root, spec["ministry"], offline=offline)
    raw, comparator = xml_record(root, spec["comparison"], offline=offline)
    regulation = law_number_key(spec["regulation_number"])
    if law_number_key(comparator["law_number"]) != regulation or comparator["revision"].split("_")[0] != spec["law"]:
        raise ValueError("Comparator identifies another regulation")
    inventory = lookup(root, regulation, offline=offline)
    authority, = [row for row in inventory["matches"] if row["ndl_id"] == spec["ndl_id"]]
    if ministry["view_url"] not in {row["url"] for row in authority["links"]}:
        raise ValueError("Ministry of Justice edition is not indexed to the regulation")
    lines = jlt.decode("utf-8-sig").splitlines()
    reads = [(i, text.removeprefix("第百六十九条　")) for i, text in enumerate(lines, 1) if text.startswith("第百六十九条　")]
    (line_no, paragraph), = reads
    _, nodes, sentences = independent(raw)
    path = spec["path"]
    if (not path.startswith("/Law[1]/LawBody[1]/MainProvision[1]/") or
            nodes[path.split("/Paragraph[", 1)[0]] != ("Article", "169", 0, 0, 0) or sentences[path] != paragraph):
        raise ValueError("Ministry of Justice and e-Gov disagree on Article 169")
    match = FORMULA.fullmatch(paragraph)
    if match is None:
        raise ValueError("Unsupported calculation in the referenced delegated exception")
    upper = int(number(match[1]))
    if upper < 2:
        raise ValueError("Malformed regulated ratio threshold")
    last = ministry["last_amendment"]
    enacted, = [event for event in authority["events"] if law_number_key(event["announcement"]) == last]
    subjects = xml_supplements(raw)[last]
    _, _, all_lines = independent(raw)
    temporal = [{"path": p, "text": t} for p, t in all_lines.items() if p.startswith(subjects["path"] + "/")]
    later = [event for event in authority["events"] if event["promulgated"] and
             enacted["promulgated"] < event["promulgated"] <= comparator["date"]]
    return {
        "statutory_reference": [702], "regulation": {"law": spec["law"], "article": 169,
            "paragraph": paragraph, "ministry": {**ministry, "line": line_no},
            "comparison": {**comparator, "path": path, "paragraph": sentences[path]}},
        "formula": {"per": "identified-bond-kind", "exclusive_limit": upper,
                    "operator": "total-amount < limit × minimum-individual-amount",
                    "operands_require_positive_minimum": True},
        "commencement_evidence": {"ndlsources": authority["sources"], "ministry_edition_amendment": enacted,
            "egov_supplement": subjects, "egov_supplement_sentences": temporal, "subsequent_ndl_events": later,
            "omitted_egov_sentences": [row["path"] for row in temporal if row["text"] == "略"],
            "edition_specific_case_applicability": "unverified"},
        "model": {"verified_edition_is_required": True, "identified_kind_is_required": True,
                  "legacy_and_transition_determined_separately": True},
    }


def oracle(case, limit):
    date_evidence, kind, total, minimum = case
    if date_evidence is not True or kind is not True or total is None or minimum is None or minimum <= 0 or total < minimum:
        return None
    return Fraction(total, minimum) < limit


def comparison_cases(report):
    limit = report["formula"]["exclusive_limit"]
    return list(product((True, False, None), (True, False, None),
                        (None, 0, 1, 3 * limit - 1, 3 * limit, 3 * limit + 1), (None, 0, 3)))


def generate(report):
    def truth(value):
        return ".unknown" if value is None else ".yes" if value else ".no"

    def option(value):
        return "none" if value is None else f"some {value}"

    cases = comparison_cases(report)
    limit = report["formula"]["exclusive_limit"]

    def term(row):
        edition, kind, total, minimum = row
        return f"({truth(edition)}, {truth(kind)}, {option(total)}, {option(minimum)}, {truth(oracle(row, limit))})"

    terms = list(map(term, cases))
    table = "[\n  " + ",\n  ".join(terms) + "\n]"
    theorems = [
        ({"kind": "arithmetic-equivalence", "regulation_article": 169},
         "∀ total minimum quotient remainder : Nat, total = quotient * minimum + remainder →\n"
         f"  remainder < minimum → (quotient < {limit} ↔ total < {limit} * minimum)",
         "fun _ _ _ _ decomposition properRemainder => noRoundingAtIntegerThreshold decomposition properRemainder"),
        ({"kind": "numeric-oracle-replay", "worlds": len(cases)},
         f"examples.all (fun (e, k, t, m, expected) => delegatedException e k {limit} t m == expected) = true", "rfl"),
        ({"kind": "historical-source-agreement", "egov_path": report["regulation"]["comparison"]["path"]},
         f"{lean_string(report['regulation']['paragraph'])} = "
         f"{lean_string(report['regulation']['comparison']['paragraph'])}", "rfl"),
    ]
    bindings, source = {}, []
    for binding, proposition, proof in theorems:
        identifier = sha256(json_bytes(binding)).hexdigest()
        bindings[identifier] = binding
        source.append(f"theorem cert_{identifier} :\n  {proposition} := {proof}\n#print axioms cert_{identifier}")
    header = ("import JPVerify.BondDelegation\nopen JPVerify.BondDelegation JPVerify.BondAdministration\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n"
              "private def examples : List (Truth × Truth × Option Nat × Option Nat × Truth) := ")
    return (header + table + "\n\n" + "\n\n".join(source) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for flag in ("review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    reviewed = args.review.read_bytes()
    report = audit(args.data, json.loads(reviewed), offline=args.offline)
    cases = comparison_cases(report)
    report["review_sha256"] = sha256(reviewed).hexdigest()
    report["evaluation"] = {"worlds": len(cases), "oracle": "independent-rational-division"}
    raw, (src, bindings) = json_bytes(report), generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "lean_sha256": sha256(src).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/BondDelegation.lean")),
                           "namespace": NAMESPACE, "bindings": bindings})
    artifacts = [(args.output, raw), (args.lean_output, src), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("Delegated bond exception artifacts differ")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "BondDelegationCertificates.lean"
        path.write_bytes(src)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not valid:
        raise SystemExit(log)
    if not args.verify:
        for path, content in artifacts:
            write_atomic(path, content)
    print(f"{len(cases)} abstract worlds checked; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
