"""Extract reviewed premises of the Ministry of Finance receipt-marking rule."""
from itertools import product


BANK_TEXT = {
    ("14",): "この法律において「銀行代理業」とは、銀行のために次に掲げる行為のいずれかを行う営業をいう。",
    ("14", "1"): "預金又は定期積金等の受入れを内容とする契約の締結の代理又は媒介",
    ("14", "2"): "資金の貸付け又は手形の割引を内容とする契約の締結の代理又は媒介",
    ("14", "3"): "為替取引を内容とする契約の締結の代理又は媒介",
}
POSTAL_TEXT = "この章において「郵便貯金銀行」とは、銀行業を営ませるために次条の定めるところに従い日本郵政株式会社が設立する株式会社をいう。"
POSTAL_BANK = "郵便貯金銀行（郵政民営化法（平成十七年法律第九十七号）第九十四条ニ規定スル郵便貯金銀行ヲ謂フ以下同ジ）ノ営業所"
POSTAL_COUNTER = (
    "郵便局（簡易郵便局法（昭和二十四年法律第二百十三号）第二条ニ規定スル郵便窓口業務ヲ行フ日本郵便株式会社ノ営業所デ"
    "郵便貯金銀行ヲ所属銀行トスル銀行代理業（銀行法（昭和五十六年法律第五十九号）第二条第十四項ニ規定スル銀行代理業ヲ謂フ以下此ノ項ニ於テ同ジ）"
    "ノ業務ヲ行フモノヲ謂フ以下同ジ）"
)
SIMPLE_COUNTER = (
    "簡易郵便局（簡易郵便局法第七条第一項ニ規定スル施設デ郵便貯金銀行ヲ所属銀行トスル銀行代理業ノ業務ヲ行フモノヲ謂フ第四項及ビ第五項ニ於テ同ジ）"
)
OFFICES = f"日本銀行（本店、支店、代理店又ハ歳入代理店（{POSTAL_BANK}、{POSTAL_COUNTER}及ビ{SIMPLE_COUNTER}ヲ除ク））"
PAYMENT = (
    "ニ於テ納人ヨリ歳入徴収官事務規程（昭和二十七年大蔵省令第百四十一号以下「歳入規程」ト称ス）"
    "第二十一条の六第一項第一号乃至第六号及ビ第九号ニ掲グル納入告知書又ハ納付書並ニ同条第二項第二号及ビ第三号ニ掲グル納付書ヲ添ヘ"
    "証券ヲ以テ納付ヲ受ケタル場合ニ於テ"
)
RECEIPT = "納人ニ交付スベキ領収証書"
ALTERNATE_OFFICIAL_NOTICE = (
    "及ビ日本銀行国庫金取扱規程（昭和二十二年大蔵省令第九十三号以下「国庫金規程」ト称ス）"
    "第十四条の二第一項本文若ハ日本銀行の歳入金等の受入に関する特別取扱手続（昭和二十四年大蔵省令第百号以下「特別手続」ト称ス）"
    "第三条第二項本文ノ規定ニ依リ日本銀行統轄店ニ送付スベキ領収済通知書又ハ国庫金規程第十四条の二第一項但書若ハ特別手続第三条第二項但書ノ規定ニ依リ"
    "代行機関ニ送信スベキ領収済通知情報"
)
MARK = "ニ納付スベキ金額ノ全部又ハ一部ヲ証券ヲ以テ受領シタル旨ノ記載又ハ記録ヲ為スベシ"
REVIEWED = (OFFICES, PAYMENT, RECEIPT, ALTERNATE_OFFICIAL_NOTICE, MARK)


def audit(sentence, banking, postal):
    bank = {tuple(row["address"]): row["text"] for row in banking}
    if bank != BANK_TEXT or len(bank) != len(banking) or [r["text"] for r in postal] != [POSTAL_TEXT]:
        raise ValueError("The referenced banking or postal definition no longer matches the verified semantic premises")
    if sentence != "".join(REVIEWED):
        raise ValueError("The reviewed receipt rule's wording or parenthetical scope has changed")
    spans = {}
    start = 0
    for key, text in zip(("offices", "payment", "receipt", "official_notice", "mark"), REVIEWED, strict=True):
        stop = start + len(text)
        spans[key] = {"span": [start, stop], "text": sentence[start:stop]}
        start = stop
    return {"source_operands": spans, "activities": [row["text"] for row in banking[1:]],
            "written_exclusions": [POSTAL_BANK, POSTAL_COUNTER, SIMPLE_COUNTER],
            "coverage": "receipt mark in this paragraph for accepted securities and qualifying form; "
                        "official notification alternatives retained as text",
            "inputs": ["scope of the edition", "business and principal classifications", "postal office type",
                       "affiliation with the postal savings bank", "qualifying accompanying form and accepted securities"],
            "legal_applicability": "unverified"}


def consensus(rule, facts):
    domain = [(False, True) if f is None else (f,) for f in facts]
    result = {rule(*row) for row in product(*domain)}
    return result.pop() if len(result) == 1 else None


def bank_oracle(for_bank, business, deposits, lending, exchange):
    return for_bank and business and any((deposits, lending, exchange))


def office_oracle(ordinary, revenue, postal_bank, postal, simple, postal_agency):
    return ordinary or (revenue and not (postal_bank or ((postal or simple) and postal_agency)))


def definition_worlds():
    return [(*flags, consensus(bank_oracle, flags)) for flags in product((True, False, None), repeat=5)]


def postal_worlds():
    return [(*flags, consensus(lambda *known: all(known), flags)) for flags in product((True, False, None), repeat=4)]


def office_worlds():
    return [(*flags, consensus(office_oracle, flags)) for flags in product((True, False, None), repeat=6)]


def receipt_worlds():
    offices = ((True, False, True, True, False, True), (False, True, True, False, False, False),
               (False, True, False, True, False, None), (False, True, False, False, True, False))
    result = []
    for scope, accepted, form in product((True, False, None), repeat=3):
        for office in offices:
            expected = None if scope is not True else consensus(
                lambda a, f, *flags: a and f and office_oracle(*flags), (accepted, form, *office))
            result.append((scope, office, accepted, form, expected))
    return result
