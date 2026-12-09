"""Verify the date-selected address of the freight efficiency planning provision."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess

from .asof_probe import read_asof_body
from .enactments import house_document
from .history_national_second_spread_inventory import address_observations, inspect
from .history_source_absence_audit import sha
from .source import json_bytes, write_atomic


RULE = "413M60000002004"
ACT = "410AC0000000092"
START = "2017-04-01"
BEFORE = "2018-01-03"
CHANGE = "2018-01-04"
ORDER = "429M60000002052"
AMENDMENT = "429AC0000000050"
SUBJECT = "貨物運送効率化事業"
PREFIX = "中心市街地の活性化に関する法律（平成十年法律第九十二号）"
RULE_ITEM = ("83", "1", "4")
RULE_LEAD = "企画室は、次に掲げる事務をつかさどる。"
HOUSE = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19320170602050.htm"
HOUSE_SHA = "446b38590a0ae330831692659d6b6650f327f90da1cd958df78b5b971cf53072"
HOUSE_2014 = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140425030.htm"
HOUSE_2014_SHA = "4434dfb5edb376563e8d092e6ce5dda53ab004748641658f5f43c6bafad95917"
GAZETTE_PAGE = "20171201g002600007.pdf"
GAZETTE_URL = "https://www.kanpo.go.jp/old/20171201/20171201g00260/pdf/" + GAZETTE_PAGE
GAZETTE_SHA = "199b96ff7541666e3d1f73102efd25a3379ba822942b916e54b1e97c2cc5ce90"
GAZETTE_HEADER = "内閣府令第五十二号内閣府本府組織令（平成十二年政令第二百四十五号）第五十四条第四項の規定に基づき、沖縄総合事務局組織規則の一部を改正する内閣府令を次のように定める。"
GAZETTE_ENFORCE = "附則この府令は、平成二十九年十二月一日から施行する。ただし、第八十三条の改正規定及び附則第十二条を削る改正規定は、平成三十年一月四日から施行する。"
DECREE_PAGE = "20170818h070840002.pdf"
DECREE_URL = "https://www.kanpo.go.jp/old/20170818/20170818h07084/pdf/" + DECREE_PAGE
DECREE_SHA = "c2478ca6e3a195a6ec92ef035c76610ce45afe418e7cbc1294cd7c52f45bc18e"
DECREE_TEXT = "政令第二百二十六号通訳案内士法及び旅行業法の一部を改正する法律の施行期日を定める政令内閣は、通訳案内士法及び旅行業法の一部を改正する法律（平成二十九年法律第五十号）附則第一条の規定に基づき、この政令を制定する。通訳案内士法及び旅行業法の一部を改正する法律の施行期日は、平成三十年一月四日とする。"
RENUMBER = "第七条中第十項を削り、第十一項を第十項とし、第十二項を第十一項とし、同条第十三項中「第十一項第一号」を「第十項第一号」に改め、同項を同条第十二項とする。"
ENFORCE = "第一条　この法律は、公布の日から起算して九月を超えない範囲内において政令で定める日から施行する。ただし、次条並びに附則第四条及び第二十四条の規定は、公布の日から施行する。"
ARTICLE_ELEVEN = "第十一条　中心市街地の活性化に関する法律（平成十年法律第九十二号）の一部を次のように改正する。"
RELATED_AMENDMENT = "第五十七条第五項中「第七条第十一項第四号ロ」を「第七条第十項第四号ロ」に改める。"
OLD_SCOPE = "（旧中心市街地活性化法第七条第十項に規定する中心市街地特例通訳案内士育成等事業を定めたものに限る。）"
OLD_PENDING = "第三条　新法第九条第五項の規定は、この法律の施行後に認定又は変更の認定の申請がされた基本計画に適用し、この法律の施行前に認定又は変更の認定の申請がされた基本計画については、なお従前の例による。"
AUTHORITY = "主務大臣は、第一項の認定の申請があった場合において、その特定民間中心市街地活性化事業計画が次の各号のいずれにも該当するものであると認めるときは、その認定をするものとする。"


def one_sentence(view, address):
    observed = address_observations(view, address)
    paths = observed["main_live_paths"]
    node, = [unit for unit in observed["matching_units"] if unit["path"] in paths]
    sentence, = node["direct_sentences"]
    return sentence


def check_rule(view, order_paragraph):
    lead = one_sentence(view, ("83", "1", ""))
    item = one_sentence(view, RULE_ITEM)
    quote = PREFIX + f"第七条第{order_paragraph}項第四号"
    if (lead["text"] != RULE_LEAD or item["text"] != f"{quote}に規定する{SUBJECT}に関する計画の認定に関すること。"):
        raise ValueError("The planning office's exact allocation sentence or citation changed")
    return {"lead": lead, "source_text": item["text"], "path": item["path"], "span": [0, len(quote)], "quote": quote}


def check_act(view, definition_paragraph, literal_paragraph, legal_number):
    definition = one_sentence(view, ("7", definition_paragraph, "4"))
    same_subject = one_sentence(view, ("57", "5", ""))
    matched = address_observations(view, ("7", literal_paragraph, "4"))
    if not definition["text"].endswith(f"（以下「{SUBJECT}」という。）"):
        raise ValueError("The exact subject definition differs")
    if not same_subject["text"].startswith(f"{SUBJECT}を実施する認定特定民間中心市街地活性化事業者のうち第七条第{legal_number}項第四号ロに掲げる事業を実施する者"):
        raise ValueError("The Act's own subject-specific citation differs")
    if matched["live_supplement_paths"] or bool(matched["main_live_paths"]) != (literal_paragraph == definition_paragraph):
        raise ValueError("The printed address's main and supplementary resolution differs")
    eligibility = one_sentence(view, ("48", "1", ""))
    authority = one_sentence(view, ("48", "4", ""))
    if (f"同条第{legal_number}項各号に掲げる事業" not in eligibility["text"]
            or "（認定基本計画に記載されたものに限る。）" not in eligibility["text"]
            or "協議会における協議を経て" not in eligibility["text"] or authority["text"] != AUTHORITY):
        raise ValueError("The Act's contemporaneous planning and recognition conditions differ")
    return {"definition": definition, "definition_address": ["7", definition_paragraph, "4"],
            "act_own_reference": same_subject, "literal_address_evidence": matched,
            "literal_paragraph_lead": one_sentence(view, ("7", literal_paragraph, "")),
            "approval_application": eligibility, "approval_authority": authority}


def date_xml(root, law, effective_day, *, offline):
    raw, revision, url = read_asof_body(root, law, date.fromisoformat(effective_day), offline=offline)
    metadata, view = inspect(raw, revision=revision, official_xml=True)
    return {"revision": revision, "sha256": sha(raw), "url": url, "metadata": metadata}, view


def dates(root):
    rows = []
    authority = []
    for law in (RULE, ACT):
        raw = (root / "api/history" / f"{law}.json").read_bytes()
        value = json.loads(raw)
        if value["law_info"]["law_id"] != law:
            raise ValueError("Official edition catalogue identity differs")
        in_scope = [row for row in value["revisions"] if START <= (row["amendment_enforcement_date"] or "") <= CHANGE]
        rows.extend(row["amendment_enforcement_date"] for row in in_scope)
        authority.append({"law": law, "sha256": sha(raw), "transitions": in_scope})
    selected = sorted(set(rows) | {START, BEFORE, CHANGE})
    if len(selected) != 8:
        raise ValueError("Expected all known transitions and the sampled pre-amendment date")
    return selected, authority


def gazette_text(pdf, checksum):
    if sha(pdf.read_bytes()) != checksum:
        raise ValueError("Gazette amendment PDF hash differs")
    raw = subprocess.run(["pdftotext", "-raw", str(pdf), "-"], check=True, capture_output=True).stdout.decode()
    return re.sub(r"\s+", "", raw).translate(str.maketrans("︵︶︑︒﹁﹂", "（）、。「」"))


def printed_order(pdf):
    text = gazette_text(pdf, GAZETTE_SHA)
    clause = f"四{PREFIX}第七条第{{}}項第四号に規定する{SUBJECT}に関する計画の認定に関すること。"
    new, old = (clause.format(num) for num in ("十", "九"))
    header = "府令改正後改正前"
    actor = ("第八十三条" + RULE_LEAD) * 2
    ordered = (header, actor, new, old, GAZETTE_ENFORCE, GAZETTE_HEADER)
    offsets = [text.find(witness) for witness in ordered]
    if offsets != sorted(set(offsets)) or min(offsets) < 0 or any(text.count(witness) != 1 for witness in ordered):
        raise ValueError("Official Gazette comparison columns or commencement differ")
    return {"url": GAZETTE_URL, "file": pdf.name, "sha256": GAZETTE_SHA, "issuing_clause": GAZETTE_HEADER,
            "column_headings": ["改正後", "改正前"], "as_printed_after": new, "as_printed_before": old,
            "commencement": GAZETTE_ENFORCE}


def printed_decree(pdf):
    if gazette_text(pdf, DECREE_SHA).count(DECREE_TEXT) != 1:
        raise ValueError("Official Gazette commencement for Act 50 differs")
    return {"url": DECREE_URL, "file": pdf.name, "sha256": DECREE_SHA, "commencement": DECREE_TEXT}


def run(root, gazette, *, offline):
    document, receipt = house_document(root, HOUSE, offline=offline, expected=HOUSE_SHA)
    published = {anchor: document.paragraphs[document.at(anchor)][1]
                 for anchor in ("DA00402", "DA00489", "DA00491", "DA00499")}
    if list(published.values()) != [ENFORCE, ARTICLE_ELEVEN, RENUMBER, RELATED_AMENDMENT]:
        raise ValueError("The promulgated commencement and cargo paragraph wording differs")
    transition = {anchor: document.paragraphs[document.at(anchor)][1] for anchor in ("DA00546", "DA00549")}
    if "地域通訳案内士育成等計画であって同条第三項の同意を得たものとみなす。" not in transition["DA00546"] or not transition["DA00549"].endswith(OLD_SCOPE):
        raise ValueError("Act 50's scoped transition for existing guide-training plans differs")
    previous, receipt_2014 = house_document(root, HOUSE_2014, offline=offline, expected=HOUSE_2014_SHA, expanded_layout=True)
    former = {anchor: previous.paragraphs[previous.at(anchor)][1] for anchor in ("CA00006", "CA00055", "DA00164")}
    if ("同条第九項第二号中「第四十四条」を「第五十四条」に改め、同項を同条第十一項とし" not in former["CA00006"]
            or "「第七条第九項第四号ロ」を「第七条第十一項第四号ロ」に改め" not in former["CA00055"]
            or former["DA00164"] != OLD_PENDING):
        raise ValueError("Act 30's original renumbering and limited pending-plan transition differ")
    selected, catalogues = dates(root)
    observations = []
    for day in selected:
        source, rule = date_xml(root, RULE, day, offline=offline)
        target, act = date_xml(root, ACT, day, offline=offline)
        after = day == CHANGE
        if after and (source["revision"] != f"{RULE}_20180104_{ORDER}" or target["revision"] != f"{ACT}_20180104_{AMENDMENT}"):
            raise ValueError("Date-selected revisions do not identify the delayed correction and linked amendment")
        witness = check_rule(rule, "十" if after else "九")
        remote = check_act(act, "10" if after else "11", "10" if after else "9", "十" if after else "十一")
        observations.append({"asof": day, "source_reference": {**source, **witness, "source_sha256": source["sha256"]},
                             "exact_target": {**target, **remote},
                             "disposition": "literal-resolves-to-subject" if after else "historical-literal-address-absent"})
    return {"observations": observations, "catalogues": catalogues,
            "promulgated_act": {**receipt, "anchored_paragraphs": published, "transition_paragraphs": transition},
            "promulgated_2014_act": {**receipt_2014, "anchored_paragraphs": former},
            "promulgated_order": printed_order(gazette),
            "promulgated_decree": printed_decree(gazette.with_name(DECREE_PAGE)),
            "limits": ["Eight date checks cover the retained e-Gov catalogue transitions between April 1, 2017 and January 4, 2018 and the day before correction.",
                       "The 2014 Act proves prior renumbering. The date-selected archive does not establish the first date on which the organizational rule's address diverged.",
                       "Case-specific interpretations, administrative practice and effects on the validity of an individual approval remain unverified."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--gazette", type=Path, default=Path("evidence/archive/official-gazette") / GAZETTE_PAGE)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    raw = json_bytes(run(args.data, args.gazette, offline=args.offline))
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("Historical cargo reference replay differs")
    else:
        write_atomic(args.report, raw)


if __name__ == "__main__":
    main()
