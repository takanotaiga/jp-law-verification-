"""Bind the reviewed Article 45 jurisdiction predicates to original numbered prose."""
from itertools import product
import re

from .cite import NUM, number
from .postal_bank_revenue_model import consensus


GENERAL = "工場財団ノ差押、仮差押又ハ仮処分ハ工場所在地ノ地方裁判所ノ管轄トス"
INCORPORATION = re.compile(
    rf"民事訴訟法（平成八年法律第百九号）第十条第({NUM})項及第({NUM})項ノ規定ハ"
    rf"工場カ数箇ノ地方裁判所ノ管轄地ニ跨カリ又ハ工場財団ヲ組成スル数箇ノ工場カ"
    rf"数箇ノ地方裁判所ノ管轄地内ニ在ル場合ニ之ヲ準用ス"
)
PARAGRAPHS = [
    "管轄裁判所が法律上又は事実上裁判権を行うことができないときは、その裁判所の直近上級の裁判所は、"
    "申立てにより、決定で、管轄裁判所を定める。",
    "裁判所の管轄区域が明確でないため管轄裁判所が定まらないときは、関係のある裁判所に共通する直近上級の裁判所は、"
    "申立てにより、決定で、管轄裁判所を定める。",
    "前二項の決定に対しては、不服を申し立てることができない。",
]


def bind(source, target):
    if [row["address"] for row in source] != [["1"], ["2"]] or source[0]["text"] != GENERAL:
        raise ValueError("The factory clause's proceeding scope or default venue differs")
    reference = INCORPORATION.fullmatch(source[1]["text"])
    expected = [["1"], ["2"], ["3"]]
    if not reference or [number(n) for n in reference.groups()] != ["2", "3"]:
        raise ValueError("The factory incorporation does not name the expected two paragraphs")
    if [row["address"] for row in target] != expected or [row["text"] for row in target] != PARAGRAPHS:
        raise ValueError("The reviewed designation or non-appeal premise changed")
    return {"imported_paragraphs": [2, 3], "direct_nonappeal_predecessors": [1, 2],
            "factory_source": source, "incorporated_text": target[1:],
            "input_scope": "applicable edition, factory preservation proceeding, geographical facts and basis of a rendered decision",
            "unverified": ["the corresponding application of the court designation facts", "the identity of the actual common superior court",
                           "individual legal applicability"], "legal_applicability": "unverified"}


def ordinary_worlds():
    return [(*row, consensus(lambda *facts: all(facts), row)) for row in product((True, False, None), repeat=3)]


def factory_worlds():
    return [(*row, consensus(lambda p, a, b: p and (a or b), row[1:]) if row[0] is True else None)
            for row in product((True, False, None), repeat=4)]


def civil_appeal_worlds():
    return [(*row, consensus(lambda a, b: a or b, row)) for row in product((True, False, None), repeat=2)]


def factory_appeal_worlds():
    return [(*row, consensus(lambda a, b: a and b, row)) for row in product((True, False, None), repeat=2)]
