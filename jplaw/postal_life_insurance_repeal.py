"""Reconstruct the Local Tax Act's explicit pre-repeal postal insurance reference."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .audit import independent
from .cite import NUM, number
from .dated_enactment import xml_record
from .enactments import gazette_manifest, house_document
from .history_cessation import catalog
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .ndl_history import announcement_date, lookup
from .prove import check, lean_list, lean_string
from .source import api_law, digest, fetch, json_bytes, write_atomic


LAW = "324AC0000000068"
TITLE = "簡易生命保険法"
OLD_NUMBER = "昭和24年法律第68号"
GAZETTE = "http://dl.ndl.go.jp/info:ndljp/pid/2963240/10"
IMAGE = "https://dl.ndl.go.jp/api/iiif/2963240/R0000010/full/full/0/default.jpg"
IMAGE_SHA256 = "73878f27fb74a66a5aa4f9f7a00a1f792f83062260da5f8bcfb49ba3ac21eb1e"
NAMESPACE = "JPVerify.PostalLifeInsuranceRepeal"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/"
EDITION_PATH = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[1]/Article[3]"
EDITION_SENTENCE = EDITION_PATH + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
SOURCE = {
    "original": ("houritsu/00519490516068.htm", "117ca0fc14fafa30cf48b4064feca4f6998484df50bfb80c1650e204ddf0ba72"),
    "guarantee": ("houritsu/01019510331100.htm", "4084c355f7ab302f5bc8a2a728233b63164e89a634d009700c82def38465916f"),
    "renumbering": ("houritsu/11819900627050.htm", "bad503352270937caf47d0c3db8145d73049d79ab2ae4523b97855016f016212"),
    "corporation": ("housei/15420020731098.htm", "897a583f1c888e280a78f1d361cfa6d356a81b0ccf9b5d8e6bd0de97eeb6c10e"),
    "corporation_date": ("housei/15420020731097.htm", "a6aa7a1536e49bf63886275befce44f1a773e97eaffd584adc7eb161893b9649"),
    "bankruptcy": ("housei/15920040602076.htm", "c7b47f88aefb178c576f7a3ea21c804012e49fa6895fc0e030cedbc983f53fa5"),
    "repeal": ("housei/16320051021102.htm", "dc9c82aa04b3e0b43a4f548bf66e43f5d74a8f40c38e87bb5b706a2e3c0c67c2"),
    "repeal_date": ("housei/16320051021097.htm", "07a5f2fda0ce37917195334684b66d1d8f03526081653a71daacd6ff25a72fc2"),
    "successor": ("housei/16320051021101.htm", "4f66618568cde5b7a5059dfa05360e2974332af6eca161d139e91f1ff1a07387"),
    "retained_amendment": ("housei/19320170602045.htm", "4895cef8bb4280d64382ce552bc651870b54037ce63b94305afe71c1b6feb5f9"),
    "successor_rename": ("housei/19620180608041.htm", "d94c2ac08dc998082bdedbdc183673c9c6ae044c46ce56d92cf871d61939d224"),
}
XML = {
    "324AC0000000068_20071001_417AC0000000102": "980706406bfd0bb9fe6b4184fbd0531192212c6d168bb432910af9522043eeab",
    "324AC0000000068_20170602_429AC0000000045": "9d78ea9b14a6f0dc7f490c4d5b15ed7ee32677fcca6b93224b47cde9e562567e",
    "324AC0000000068_20180820_430AC1000000041": "7d4f37c8d1c347fbde392eb6535583e7776f0c788adca54fb3266f169a9f820b",
    "324AC0000000068_20190401_430AC1000000041": "bdd2fb82d27e79dbe466443edf1fcd7208566bf545147b727dd7fe05fe051020",
    "324AC0000000068_20200401_429AC0000000045": "a852a3897ef46ea93de489d118fb59f9d56b259e980e00a10c14689469cb33b1",
}
FIXED_DATE = re.compile(rf"この法律は、((?:昭和|平成){NUM}年{NUM}月{NUM}日)から施行する。")
OLD_SCOPE = "この法律の施行前に効力が生じた旧簡易生命保険契約については、"


def anchored(doc, *anchors):
    return [doc.paragraphs[doc.at(anchor)] for anchor in anchors]


def fixed_day(row):
    match = FIXED_DATE.search(row[1])
    if match is None:
        raise ValueError(f"No fixed commencement date at {row[0]}")
    return announcement_date(match[1])


def replaces(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Amendment source span is absent or nonunique: {before}")
    return text.replace(before, after, 1)


def reconstruct(docs):
    original = anchored(docs["original"], "CB00008", "CA00009", "CA00010")
    if (original[0][1] != "（代表機関）" or not original[1][1].startswith("第三条　")
            or not original[2][1].startswith("２　郵政省簡易保険局長は、")):
        raise ValueError("The original Article 3 edition does not match the Gazette-era heading")
    first = anchored(docs["guarantee"], "DA00095", "DA00097", "DA00098", "DA00099", "DA00070")
    if ([row[1] for row in first[:2]] != ["18　簡易生命保険法の一部を次のように改正する。", "第二条の次に次の一条を加える。"]
            or not first[3][1].startswith("第二条の二　")):
        raise ValueError("The introduced guarantee does not belong to the old law's Article 2-2")
    move = anchored(docs["renumbering"], "CA00002", "CA00023", "CA00024", "DA00234")
    renumber = re.fullmatch(
        r"第二条の二の見出し中「([^」]+)」を削り、同条中「([^」]+)」を「([^」]+)」に改め、同条を第三条とする。",
        move[2][1])
    if (move[0][1] != "簡易生命保険法（昭和二十四年法律第六十八号）の一部を次のように改正する。"
            or move[1][1] != "第三条を削る。" or renumber is None):
        raise ValueError("The printed replacement and renumbering of Article 3 differ")
    original_body = first[3][1].removeprefix("第二条の二　")
    heading = replaces(first[2][1], renumber[1], "")
    intermediate = replaces(original_body, renumber[2], renumber[3])
    corporate = anchored(docs["corporation"], "CA00087", "CA00650", "CA00657", "DA01639", "DA01640", "DA01641")
    reform = re.fullmatch(
        r"第三条の見出しを「([^」]+)」に改め、同条中「([^」]+)」を「([^」]+)」に改め、「([^」]+)」の下に「([^」]+)」を加える。",
        corporate[2][1])
    if (not corporate[0][1].startswith("第二章　") or corporate[1][1] != "第四十八条　簡易生命保険法の一部を次のように改正する。"
            or reform is None or not corporate[3][1].startswith("第一条　この法律は、公社法の施行の日から施行する。")
            or not corporate[4][1].startswith("一　第一章第一節") or not corporate[5][1].startswith("二　第五十六条中")):
        raise ValueError("The corporate-reform instruction or its commencement scope differs")
    corporate_date, = anchored(docs["corporation_date"], "DA00379")
    body = replaces(intermediate, reform[2], reform[3])
    body = replaces(body, reform[4], reform[4] + reform[5])
    subsequent = anchored(docs["bankruptcy"], "CA02041", "CA02042", "CB02043")
    if (not subsequent[0][1].startswith("第三十一条　簡易生命保険法（昭和二十四年法律第六十八号）の一部")
            or not subsequent[1][1].startswith("第五十条の見出しを") or subsequent[2][1] != "（建設業法の一部改正）"):
        raise ValueError("The 2004 amendment must be confined to Article 50")
    return {"original_article_3": original,
            "stages": [{"publication": "guarantee", "effective": fixed_day(first[-1]), "article": "2_2",
                        "sources": first, "caption": first[2][1], "body": original_body},
                       {"publication": "renumbering", "effective": fixed_day(move[-1]), "article": "3",
                        "sources": move, "caption": heading, "body": intermediate},
                       {"publication": "corporation", "effective": fixed_day(corporate_date), "article": "3",
                        "sources": corporate, "commencement_link": corporate_date, "caption": reform[1], "body": body}],
            "later_pre_repeal_amendment": subsequent, "caption": reform[1], "body": body}


def transition(docs):
    document = docs["repeal"]
    repeal = anchored(document, "CA00005", "CA00009", "DA01050", "DA01059", "DA01066", "DA01139")
    if ([line[1] for line in repeal[:2]] != ["第二条　次に掲げる法律は、廃止する。", "四　簡易生命保険法（昭和二十四年法律第六十八号）"]
            or not repeal[2][1].startswith("第一条　この法律は、郵政民営化法の施行の日から施行する。ただし、第六十二条中")
            or repeal[3][1] != "四　旧簡易生命保険法　第二条の規定による廃止前の簡易生命保険法をいう。"
            or repeal[4][1] != "十一　旧簡易生命保険契約　旧簡易生命保険法第三条に規定する簡易生命保険契約をいう。"):
        raise ValueError("The repeal or definition clause differs from Act 102")
    date_lines = anchored(docs["repeal_date"], "DA00965", "DA00966", "DA00967", "DA00968")
    day = fixed_day(date_lines[0])
    if day != "2007-10-01" or not repeal[5][1].startswith("第十六条　" + OLD_SCOPE):
        raise ValueError("The verified repeal day or saved-contract condition differs")
    exceptions = re.match(r"旧簡易生命保険法（([^）]+)を除く。）の規定は、なおその効力を有する。", repeal[5][1].split(OLD_SCOPE, 1)[1])
    if exceptions is None:
        raise ValueError("The saved provisions do not have the expected exclusions")
    articles = [int(number(item)) for item in re.findall(rf"第({NUM})条", exceptions[1])]
    if 3 not in articles:
        raise ValueError("The enacted saving must explicitly exclude Article 3")
    follow = anchored(docs["successor_rename"], "DA00109", "DA00114")
    rename = re.match(r"附則第十六条第一項中「([^」]+)」を「([^」]+)」に改め", follow[1][1])
    if rename is None:
        raise ValueError("The institutional rename is not bound to Article 16(1)")
    updated = replaces(repeal[5][1], rename[1], rename[2])
    if updated.split(OLD_SCOPE, 1)[1].partition("）")[0] != repeal[5][1].split(OLD_SCOPE, 1)[1].partition("）")[0]:
        raise ValueError("The rename unexpectedly changes the exclusion list")
    successor = anchored(docs["successor"], "CA00069", "CA00090", "CA00092")
    if not successor[0][1].startswith("第十六条　") or successor[-1][1] != "二　旧簡易生命保険契約に基づく保険金、年金等の支払":
        raise ValueError("The separate successor scheme does not match its government guarantee")
    retained = anchored(docs["retained_amendment"], "CA00607", "CA00608")
    if ("附則第十六条第一項の規定によりなおその効力を有するものとされる" not in retained[0][1]
            or not retained[1][1].startswith("第八十七条中")):
        raise ValueError("The later amendment is not confined to a retained provision")
    return {"repeal_day": day, "printed_repeal_and_saving": repeal,
            "printed_postal_privatization_commencement": date_lines, "excluded_articles": articles,
            "read_as_pre_commencement_contract_effective_date": True,
            "separate_successor_guarantee": successor, "later_retained_amendment": retained,
            "later_institution_rename": follow, "renamed_saving": updated}


def source_reference(root, context):
    report = json.loads(context)
    entry, = [item for item in report["changed_references"] if item["reference"]["law_candidates"] == [LAW]
              and item["reference"]["address"] == ["3", "", ""]]
    ref = entry["reference"]
    verify_source_spans(root, [ref], explicit_addresses=True)
    location, raw = read_history_body(root, ref["revision"])
    _, nodes, sentences = independent(raw)
    qualifier = ref["temporal_qualifier"]
    start, stop = qualifier["span"]
    source = sentences[ref["path"]]
    path = ref["path"]
    owners = [path.rsplit("/", steps)[0] for steps in (5, 4, 3, 2)]
    if (source[start:stop] != qualifier["quote"] or qualifier["law_title"] != TITLE
            or qualifier["quote"] != "廃止前の簡易生命保険法（" or stop != ref["span"][0]
            or source != entry["source_sentence"] or "第二条の規定による廃止前の" not in source
            or [nodes[p][:2] for p in owners] != [("Article", "34"), ("Paragraph", "7"), ("Item", "1"), ("Subitem1", "2")]):
        raise ValueError("The Local Tax Act source text or its statutory address differs")
    return entry, {"reference": ref, "printed_address": ["34", "7", "1", "2"], "source_sentence": source,
                   "archived_file": location.relative_to(root).as_posix(), "status": "explicit-pre-repeal-definitional-reference",
                   "legal_applicability": "unverified"}


def editions(root, context, wording, repeal, *, offline):
    history, history_hash = catalog(root, LAW)
    events = context["prior_context"]["cessation_events"]
    by_id = {row["law_revision_id"]: row for row in history}
    if history_hash != context["target_history_sha256"] or set(by_id) != XML.keys():
        raise ValueError("The complete pinned old-law XML cohort differs")
    for event in events:
        record = by_id[event["revision"]]
        if any(record[key] != value for key, value in event.items() if key != "revision"):
            raise ValueError("The independently pinned catalogue differs from the reported cessation labels")
    results = []
    for revision, checksum in XML.items():
        raw, info = xml_record(root, {"revision": revision, "sha256": checksum}, offline=offline)
        _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
        title = api_law(raw, revision).findtext("LawBody/MainProvision/Chapter/Article[@Num='3']/ArticleCaption")
        row = by_id[revision]
        labels = ET.fromstring(raw).find("revision_info")
        if (title != wording["caption"] or nodes[EDITION_PATH] != ("Article", "3", 0, 0, 0)
                or sentences[EDITION_SENTENCE] != wording["body"] or row["repeal_status"] != "Repeal"
                or any(labels.findtext(key) != row[key] for key in ("repeal_status", "repeal_date"))
                or labels.findtext("remain_in_force") != str(row["remain_in_force"]).lower()):
            raise ValueError("An XML observation does not corroborate the primary-source reconstruction")
        actual_path, _ = read_history_body(root, revision)
        results.append({**info, "archive": actual_path.relative_to(root).as_posix(), "article": "3", "caption": title,
                        "path": EDITION_SENTENCE, "body": sentences[EDITION_SENTENCE],
                        "repeal_status": row["repeal_status"], "repeal_date": row["repeal_date"],
                        "remain_in_force": row["remain_in_force"], "legal_applicability": "unverified"})
    if results[0]["date"] != repeal["repeal_day"] or results[0]["remain_in_force"] or not all(
        row["remain_in_force"] for row in results[1:]
    ):
        raise ValueError("The original repeal and later retained XML observations differ")
    return results, history_hash


def evaluate(root, context, *, offline):
    entry, citation = source_reference(root, context)
    pairing = {key: house_document(root, HOUSE + filename, offline=offline, expected=checksum, expanded_layout=True)
               for key, (filename, checksum) in SOURCE.items()}
    documents = {key: document for key, (document, _) in pairing.items()}
    sources = {key: record for key, (_, record) in pairing.items()}
    restored = reconstruct(documents)
    saved = transition(documents)
    observations, history_hash = editions(root, entry, restored, saved, offline=offline)
    ndl = lookup(root, OLD_NUMBER, offline=offline)
    record, = ndl["matches"]
    event, = [row for row in record["events"] if row["relation"] == "廃止"]
    if ({"site": "国立国会図書館デジタルコレクション_『官報』", "url": GAZETTE} not in record["links"]
            or record["promulgated"] != "1949-05-16" or "施行平成一九年一〇月一日" not in event["note"]
            or "平成17年10月21日法律第102号" != event["announcement"]):
        raise ValueError("The NDL archive binding or repeal record differs")
    issue = gazette_manifest(root, GAZETTE, offline=offline)
    image = root / "ndl/gazette/2963240-10.jpg"
    if not image.exists() and not offline:
        def verify_image(path):
            if digest(path) != IMAGE_SHA256:
                raise ValueError("Original Gazette facsimile hash differs")
        fetch(IMAGE, image, verify_image)
    if digest(image) != IMAGE_SHA256:
        raise ValueError("Original Gazette facsimile hash differs")
    return {"source_context_sha256": sha256(context).hexdigest(), "citation": citation, "publications": sources,
            "original_gazette": {**issue, "image_url": IMAGE, "image_sha256": IMAGE_SHA256,
                                 "image_archive": image.relative_to(root).as_posix(),
                                 "review": "Original image manually corroborates the Article 3 代表機関 heading and its two paragraphs."},
            "ndl_index": {"id": record["ndl_id"], "entry": record["sources"], "repeal_event": event},
            "reconstructed_article_3": restored, "transition": saved, "target_history_sha256": history_hash,
            "target_editions": observations, "legal_applicability": "unverified",
            "limitations": ["The five XML observations corroborate the source-derived text; later catalogue labels do not identify a new repeal.",
                            "The saving rule treats when a contract took effect as the date predicate.",
                            "The exclusion is scoped to Act 102 Supplementary Article 16(1). Tax treatment and individual applicability remain unverified."]}


def generate(report, fingerprint):
    earlier = report["reconstructed_article_3"]
    body = lean_string(earlier["body"])
    equations = [f"{body} = {lean_string(row['body'])}" for row in report["target_editions"]]
    eqs = " ∧ ".join(equations)
    repeal_day = date.fromisoformat(report["transition"]["repeal_day"])
    day = int(repeal_day.strftime("%Y%m%d"))
    eve = int((repeal_day - timedelta(days=1)).strftime("%Y%m%d"))
    excluded = lean_list(report["transition"]["excluded_articles"], str)
    kinds = ("exact-text-five-xml-observations", "Article-3-excluded-by-Article-16",
             "illustrative-encoded-effective-date-boundary")
    bindings = {}
    for kind in kinds:
        binding = {"report_sha256": fingerprint, "kind": kind}
        bindings[sha256(json_bytes(binding)).hexdigest()] = binding
    originals, scope, boundary = bindings
    lean = f"""namespace {NAMESPACE}

def article16 (legacy : Bool) (takeEffect : Nat) (article : Nat) : Bool :=
  if ({excluded} : List Nat).contains article then false
  else legacy && decide (takeEffect < {day})

theorem cert_{originals} : {eqs} :=
  ⟨rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_{originals}

theorem cert_{scope} (legacy : Bool) (takeEffect : Nat) : article16 legacy takeEffect 3 = false :=
  rfl
#print axioms cert_{scope}

theorem cert_{boundary} :
  article16 true {eve} 87 = true ∧ article16 true {day} 87 = false :=
  ⟨rfl, rfl⟩
#print axioms cert_{boundary}

end {NAMESPACE}
""".encode()
    return lean, bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--context", type=Path, default=Path("evidence/history-source-context-audit.json"))
    for name in ("output", "lean-output", "proof-manifest"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    paths = (args.context, args.output, args.lean_output, args.proof_manifest)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("The citation context and evidence require separate paths")
    report = evaluate(args.data, args.context.read_bytes(), offline=args.offline)
    output = json_bytes(report)
    fingerprint = sha256(output).hexdigest()
    lean, bindings = generate(report, fingerprint)
    manifest = json_bytes({"namespace": NAMESPACE, "bindings": bindings, "report_sha256": fingerprint,
                           "lean_sha256": sha256(lean).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    artifacts = ((args.output, output), (args.lean_output, lean), (args.proof_manifest, manifest))
    if args.verify and any(path.read_bytes() != content for path, content in artifacts):
        raise ValueError("The postal life insurance audit differs from retained evidence")
    with TemporaryDirectory() as directory:
        proof = Path(directory) / "PostalLifeInsuranceRepeal.lean"
        proof.write_bytes(lean)
        valid, diagnostic = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
        if not valid:
            raise SystemExit(diagnostic)
    if not args.verify:
        for path, exact in artifacts:
            write_atomic(path, exact)
    print(len(report["target_editions"]), "matching XML editions and", len(bindings), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
