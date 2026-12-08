"""Replay the dated change to Civil Preservation Act Article 56."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .amendment_calendar import date_key
from .amendment_inventory import LEGAL_DATE
from .article_text_history import paragraph
from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import house_document
from .facility_text import NoticeParagraph, substitution
from .legacy_location import display_parts
from .linked_commencement import catalogue
from .ndl_history import announcement_date
from .prove import check, lean_list, lean_string
from .source import fetch, json_bytes, write_atomic


LAW = "401AC0000000091"
NAMESPACE = "JPVerify.CivilPreservationLegacyCertificates"
RECOVERED = "whole-article-reconstructed-from-dated-legacy-bracket"
ASSOCIATIONS = "一般社団法人及び一般財団法人に関する法律"
DATE_SOURCE = "https://www.mhlw.go.jp/web/t_doc?dataId=74aa2163&dataType=0&pageNo=1"
CHANGE = re.compile(r"第五十六条中「([^」]+)」を「([^」]+)」に改める。")


def published(root, spec, *, offline):
    return house_document(root, spec["url"], expected=spec["sha256"],
                          expanded_layout=True, offline=offline)


def commenced(root, document, witness, *, offline):
    alias = paragraph(document, "CA00009")
    schedule = paragraph(document, "DA06187")
    general, _, exception = schedule["text"].partition("ただし、")
    if (f"{ASSOCIATIONS}（平成十八年法律第四十八号。以下「一般社団・財団法人法」という。）" not in alias["text"]
            or general != "１　この法律は、一般社団・財団法人法の施行の日から施行する。"):
        raise ValueError("The commencement link names another law")
    selector, separator, tailored = exception.partition("の規定は、")
    outer = re.sub(r"（[^（）]*）", "", selector)
    numbers = [int(number(match)) for match in re.findall(rf"第({NUM})条", outer)]
    if (not separator or not numbers or max(numbers) >= 236 or any(k in outer for k in ("附則", "まで", "（", "）"))
            or tailored != "公益法人認定法附則第一項第二号に掲げる規定の施行の日から施行する。"):
        raise ValueError("The commencement exception may include Article 236")
    path = root / "mhlw" / "74aa2163.html"

    def notice(candidate):
        raw = candidate.read_bytes()
        if sha256(raw).hexdigest() != witness["ministry_sha256"]:
            raise ValueError("The ministry's text snapshot differs")
        rows = NoticeParagraph("e000000046", raw).paragraphs
        if len(rows) != 1:
            raise ValueError("The ministry's commencement paragraph is not unique")
        stated = re.fullmatch(rf"第一条　この省令は、{ASSOCIATIONS}の施行の日\(({LEGAL_DATE})\)から施行する。", rows[0])
        if not stated:
            raise ValueError("The ministry's commencement paragraph names another law")
        return {"url": DATE_SOURCE + "#e000000046", "sha256": witness["ministry_sha256"],
                "text": rows[0], "date": announcement_date(stated[1])}

    if not path.exists():
        if offline:
            raise ValueError("Missing ministry text for the commencement link")
        fetch(DATE_SOURCE, path, notice)
    ministry = notice(path)
    xml, edition = xml_record(root, witness["implementation"], offline=offline)
    _, _, sentences = independent(xml)
    day_path = "/Law[1]/LawBody[1]/SupplProvision[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
    if ministry["date"] != edition["date"] or sentences.get(day_path) != "この政令は、法の施行の日から施行する。":
        raise ValueError("The ministry and implementation decree disagree about commencement")
    order = catalogue(root, witness["setting_order"], offline=offline)
    if order["title"] != ASSOCIATIONS + "の施行期日を定める政令" or not order["promulgated"] <= ministry["date"]:
        raise ValueError("The setting order names another law or postdates commencement")
    return {"date": ministry["date"], "alias": alias, "source": schedule, "excluded_exception_articles": sorted(set(numbers)),
            "ministry": ministry, "implementation_order": {"edition": edition, "path": day_path, "text": sentences[day_path]},
            "setting_order_catalogue": {"id": order["ndl_id"], "title": order["title"], "sources": order["sources"]}}


def parallel_change(root, spec, *, offline):
    early, source = published(root, spec["pending"], offline=offline)
    indirect, parent = published(root, spec["indirect"], offline=offline)
    opening, rule, following = (paragraph(early, a) for a in ("DA02229", "DA02230", "DB02231"))
    if (not opening["text"].startswith("第百五条　民事保全法（平成元年法律第九十一号）")
            or not re.fullmatch(r"第四条第一項中「[^」]+」を「[^」]+」に、「[^」]+」を「[^」]+」に、「[^」]+」を「[^」]+」に改める。", rule["text"])
            or following["paragraph"] != opening["paragraph"] + 2):
        raise ValueError("The pending companion enactment may reach Article 56")
    section, end = indirect.at("CA12888"), indirect.at("CB14151")
    text = indirect.paragraphs[section:end]
    reviewed = [paragraph(indirect, i) for i in range(section, end)]
    if (sha256(json_bytes(reviewed)).hexdigest() != spec["indirect"]["scope_sha256"]
            or [a for a, line in text if re.search(r"^附則[^　、。]*第百五条", line)] != ["CA14137"]):
        raise ValueError("The reviewed indirect amendment to the companion enactment differs")
    changed = paragraph(indirect, "CA14137")
    if changed["text"] != "附則第百五条及び第百六条中「第三百条第一項」を「第二百七十八条第一項」に改める。" or "「第三百条第一項」" not in rule["text"]:
        raise ValueError("The indirect amendment does not preserve the target of the earlier directive")
    return {"pending_source": source, "opening": opening, "directive": rule, "boundary": following,
            "indirect_source": parent, "indirect_directive": changed, "operated_article": "4",
            "indirect_review_sha256": spec["indirect"]["scope_sha256"], "indirect_reviewed_paragraphs": len(text)}


def evaluate(root, captures, spec, *, offline):
    rows = [r for r in captures["comparisons"] if r["law"] == LAW and r["citation"]["address"] == ["56", "", ""]]
    row, = rows
    selected = {v["source"]["timestamp"]: v for v in row["observations"]}
    prior, later = (selected[row["selected"][key]] for key in ("before", "after"))
    if (row["status"] != "bracketing-displays-differ" or row["catalogue"]["promulgated_in_bracket_or_undated"]
            or {x["law_number"] for x in prior["projection"]["printed_uncommenced"]} !=
            {"平成16年法律第88号", "平成18年法律第50号"} or later["projection"]["printed_uncommenced"]):
        raise ValueError("The catalogue and the two legacy brackets do not support this review")
    prior_text, after_text = [display_parts(v["projection"]) for v in (prior, later)]
    if len(prior_text) != 1 or len(after_text) != 1 or prior_text[0][0] != after_text[0][0]:
        raise ValueError("The comparison is not a complete one-paragraph article")
    root_doc, publication = published(root, spec["amending"], offline=offline)
    opened, operation, closed = (paragraph(root_doc, key) for key in ("CA02071", "CA02072", "CB02073"))
    operands = CHANGE.fullmatch(operation["text"])
    if (not opened["text"].startswith("第二百三十六条　民事保全法（平成元年法律第九十一号）")
            or closed["paragraph"] != opened["paragraph"] + 2 or not operands):
        raise ValueError("The original amendment is not the expected Article 56 substitution")
    date = commenced(root, root_doc, spec["date"], offline=offline)
    parallel = parallel_change(root, spec, offline=offline)
    if not prior["day_jst"] < date["date"] <= row["citation"]["asof"] <= later["day_jst"]:
        raise ValueError("The substitution date does not cross the two captures and precede the citation")
    edit, amended = substitution(prior_text[0][1], *operands.groups(), operation)
    xml, edition = xml_record(root, spec["comparison"], offline=offline)
    _, nodes, sentences = independent(xml)
    article, = [p for p, node in nodes.items() if p.startswith("/Law[1]/LawBody[1]/MainProvision[1]/")
                and node == ("Article", "56", 0, 0, 0)]
    parts = [{"path": p, "text": line} for p, line in sentences.items() if p.startswith(article + "/")]
    if amended != after_text[0][1] or amended != "".join(r["text"] for r in parts):
        raise ValueError("Replayed Article 56 does not agree with the later legacy and XML editions")
    return {"law": LAW, "citation": row["citation"], "status": RECOVERED, "legal_applicability": "unverified",
            "prior": prior, "later": later, "amending": {"opening": opened, "publication": publication, "edit": edit},
            "date": date, "parallel_change": parallel, "catalogue": row["catalogue"], "text": amended,
            "xml_comparison": {"edition": edition, "source_sentences": parts},
            "assumptions": ["bounded-by-matched-captures-and-reviewed-commencement-materials",
                            "unlisted-changes-to-statutory-text-not-inferred", "no-case-applicability-conclusion"]}


def generate(report):
    source = report["amending"]
    edit = source["edit"]
    operation = " ".join(lean_string(edit[key]) for key in ("left", "old", "new", "right"))
    day = date_key(report["date"]["date"])
    terms = f"[⟨\"平成18年法律第50号\", ⟨[], []⟩, some ⟨{day}, {day}, .substitute {operation}⟩⟩]"
    old = lean_string(edit["left"] + edit["old"] + edit["right"])
    new = lean_string(report["text"])
    entries = {
        "before-commencement": f'asOf {date_key(report["prior"]["day_jst"])} (some {old}) {terms} = some (some {old})',
        "as-of-citation": f'asOf {date_key(report["citation"]["asof"])} (some {old}) {terms} = some (some {new})',
        "agrees-with-xml": f'{new} = {lean_string("".join(r["text"] for r in report["xml_comparison"]["source_sentences"]))}',
        "companion-amendment-excludes-article-56":
            f'Scope.clear ⟨[[{int(report["parallel_change"]["operated_article"])}]], []⟩ [56] = true',
    }
    premises = sha256(json_bytes(report)).hexdigest()
    bindings, lines = {}, []
    for kind, proposition in entries.items():
        binding = {"kind": kind, "report_sha256": premises, "citation": report["citation"]}
        name = sha256(json_bytes(binding)).hexdigest()
        bindings[name] = binding
        lines.append(f"theorem cert_{name} :\n  {proposition} := rfl\n#print axioms cert_{name}")
    header = ("import JPVerify.ArticleTextHistory\nopen JPVerify.ArticleTextHistory\n"
              f"namespace {NAMESPACE}\nset_option maxRecDepth 8192\n")
    return (header + "\n" + "\n\n".join(lines) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    for name in ("captures", "review", "output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    captures_raw, spec_raw = args.captures.read_bytes(), args.review.read_bytes()
    result = evaluate(args.data, json.loads(captures_raw), json.loads(spec_raw), offline=args.offline)
    result["inputs"] = {"captures": sha256(captures_raw).hexdigest(), "review": sha256(spec_raw).hexdigest()}
    report, (lean, bindings) = json_bytes(result), generate(result)
    paths = ("lean-toolchain", "JPVerify/ArticleTextHistory.lean")
    manifest = json_bytes({"report_sha256": sha256(report).hexdigest(), "lean_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "bindings": bindings,
                           "kernel_inputs": {p: sha256(Path(p).read_bytes()).hexdigest() for p in paths}})
    outputs = [(args.output, report), (args.lean_output, lean), (args.proof_manifest, manifest)]
    if args.verify and any(path.read_bytes() != value for path, value in outputs):
        raise ValueError("Civil preservation historical evidence differs")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Certificates.lean"
        path.write_bytes(lean)
        valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(log)
    if not args.verify:
        for path, value in outputs:
            write_atomic(path, value)
    print(f"Article 56 recovered for {result['citation']['asof']}; {len(bindings)} axiom-free certificates")


if __name__ == "__main__":
    main()
