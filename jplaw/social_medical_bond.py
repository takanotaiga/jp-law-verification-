"""Bind the observed delegated exception for social medical corporation bonds."""
from itertools import product
import re

from .cite import NUM, number
from .dated_enactment import xml_record
from .delegated_bond_exception import oracle as ratio_oracle
from .legacy_citation_comparison import JAPAN
from .legacy_egov import capture_time, captures
from .legacy_location import project
from .may_2015_historical_cohort import compared, relevant_events
from .ndl_history import announcement_date, law_number_key, lookup
from .numbered_article import archive_article, xml_article


REGULATION = "323M40000100050"
REGULATION_NUMBER = "昭和23年厚生省令第50号"
STATUTE = "323AC0000000205"
STATUTORY = re.compile(
    rf"社会医療法人は、社会医療法人債を発行する場合には、社会医療法人債管理者を定め、社会医療法人債権者のために、"
    rf"弁済の受領、債権の保全その他の社会医療法人債の管理を行うことを委託しなければならない。"
    rf"ただし、各社会医療法人債の金額が({NUM})円以上である場合その他社会医療法人債権者の保護に欠けるおそれがない"
    rf"ものとして厚生労働省令で定める場合は、この限りでない。"
)
REGULATORY = re.compile(
    rf"法第五十四条の五に規定する厚生労働省令で定める場合は、ある種類（法第五十四条の四第一号に規定する種類をいう。"
    rf"以下この条において同じ。）の社会医療法人債の総額を当該種類の各社会医療法人債の金額の最低額で除して得た数が"
    rf"({NUM})を下回る場合とする。"
)


def thresholds(statute_text, regulation_text):
    statute, rule = STATUTORY.fullmatch(statute_text), REGULATORY.fullmatch(regulation_text)
    if not statute or not rule:
        raise ValueError("Unsupported wording in the reviewed statutory or delegated calculation")
    amount, cutoff = (int(number(m[1])) for m in (statute, rule))
    if amount <= 0 or cutoff < 2:
        raise ValueError("Invalid threshold in the cited provision")
    return amount, cutoff


def audit(root, case, spec, *, offline):
    authority, = lookup(root, REGULATION_NUMBER, offline=offline)["matches"]
    if authority["ndl_id"] != spec["ndl_id"]:
        raise ValueError("Indexed Medical Care Act Enforcement Regulation identity differs")
    result = {}
    for side, selected in spec["captures"].items():
        raw, source = next(captures(root, "/htmldata/S23/S23F03601000050.html",
                                   {**spec["window"], "captures": [selected]}, offline=offline))
        located = project(raw, authority, ["33_6", "", ""])
        result[side] = {"source": source, "day": capture_time(source["timestamp"]).astimezone(JAPAN).date().isoformat(),
                        "notices": located["printed_uncommenced"], "last_amendment": located["latest_amendment"],
                        "units": archive_article(located, "33_6")}
    before, after = (result[k] for k in ("before", "after"))
    raw, xml = xml_record(root, spec["comparison"], offline=offline)
    if (not before["day"] < case["citation"]["asof"] <= after["day"] <= xml["date"]
            or xml["revision"].split("_")[0] != REGULATION or law_number_key(xml["law_number"]) != REGULATION_NUMBER):
        raise ValueError("The ordinance witnesses are out of order or identify another enactment")
    units = xml_article(raw, "33_6")
    if compared(before["units"], after["units"]) or compared(after["units"], units):
        raise ValueError("The numbered delegated calculation changes across the witnesses")
    statute_unit, = case["displays"]["before"]["units"]
    rule_unit, = units
    amount, cutoff = thresholds(statute_unit["text"], rule_unit["text"])
    undated = [row for row in authority["events"] if row["promulgated"] is None]
    if any((date := announcement_date(row["note"])) is None or date >= before["day"] for row in undated):
        raise ValueError("A catalogue-only amendment date could fall within the ordinance bracket")
    catalogue = {**authority, "events": [row for row in authority["events"] if row["promulgated"] is not None]}
    candidates = relevant_events(catalogue, result)
    if set(candidates) != set(spec["unreviewed"]):
        raise ValueError("The printed and NDL ordinance amendment candidates changed")
    return {"statute_text": statute_unit, "statute_text_status": case["status"],
            "regulation_number": REGULATION_NUMBER, "regulation_article": "33_6", "regulation_ndl_id": authority["ndl_id"],
            "regulation_catalogue": authority["sources"],
            "statutory_inclusive_minimum_yen": amount, "delegated_exclusive_ratio": cutoff,
            "legacy_displays": result, "comparison": {"edition": xml, "unit": rule_unit},
            "amendment_candidates": candidates, "unlinked_catalogue_notes_before_bracket": len(undated),
            "unresolved": spec["unreviewed"],
            "historical_regulation_applicability": "unverified",
            "legal_applicability": "unverified",
            "model_scope": "Single identified bond kind; statutory minimum is the observed minimum of its bonds. "
                           "Amounts are in yen. Applicable statutory and ordinance editions remain separate inputs."}


def expected_duty(statute, issuing, edition, kind, amount, cutoff, total, least):
    if statute is not True or (total is not None and least is not None and (least == 0 or total < least)):
        return None
    direct = None if least is None else least >= amount
    delegated = ratio_oracle((edition, kind, total, least), cutoff)
    options = lambda value: (False, True) if value is None else (value,)
    outcomes = {issue and not (statutory or ratio)
                for issue, statutory, ratio in product(options(issuing), options(direct), options(delegated))}
    return outcomes.pop() if len(outcomes) == 1 else None


def worlds(amount, cutoff):
    cases = [(None, None), (None, amount), (None, amount - 1), (0, 0), (2, 3), (3, 3),
             (cutoff * 3 - 1, 3), (cutoff * 3, 3), (cutoff * 3 + 1, 3),
             (cutoff * (amount - 1), amount - 1), (cutoff * amount, amount)]
    for flags, (total, least) in product(product((True, None), (True, False, None), (True, None), (True, None)), cases):
        yield (*flags, total, least, expected_duty(*flags, amount, cutoff, total, least))
