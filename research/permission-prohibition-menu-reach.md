# 許可・禁止の根拠候補の収録範囲

既に独立注釈を公開した6件を使い、許可・禁止の双方の適用条件と、規範の関係を表す箇所を一緒に選べるかを調べた。先行診断の12応答は全て留保だった。ここでは固定原文から作れる候補の組合せを列挙した。注釈入力は採点コマンドだけが受け付け、推論は行っていない。拡張方法は先行診断で明らかになった欠落に対応しているため、同じ6件での改善は事後診断である。[先行診断](permission-prohibition-menu-pilot.md) [原文メニュー](../evidence/permission-prohibition-menu-reach-source.json) [採点結果](../evidence/permission-prohibition-menu-reach-report.json)

最初の拡張では、許可条件と禁止条件のIDに加えて、関係を示すIDを独立に指定できるようにした。関係IDの候補は許可・禁止の既存候補の和集合から選び、条件IDと同一の引用も許す。次の拡張では、許可・禁止を含む項の文中に「次の各号のいずれかに該当する場合」等の列挙の手掛かりが括弧の外に一度だけあり、当該項の直下に条件形で終わる有効な号が2つ以上あるときに限り、列挙する側に各号の文を追加した。兄弟の項と、号より深い階層は対象外とした。各追加IDは、版、原文のSHA-256、XMLパス、コードポイント範囲、原文引用を記録する。親の列挙を示す引用と接続経路も保存した。[抽出コード](../jplaw/permission_prohibition_menu_reach.py)

| 根拠候補の構成 | 従来の重なり条件 | 感度分析でアンカー長の半分以上も要求 |
| --- | ---: | ---: |
| 両側の条件に2枠 | 3/6 | 1/6 |
| 独立の関係IDを追加 | 5/6 | 2/6 |
| 関係IDと明示された直下の号を追加 | 6/6 | 3/6 |

従来の重なり条件は、4コードポイントまたはそれより短いアンカーの全長を閾値とする。道路交通法第8条では、従来の閾値を満たす最初の候補として「車両は、」も選ばれる。この具体例を確認した後に、感度分析として一致する各アンカーの長さの半分以上も要求した。両指標とも、注釈に対応する選択肢の存在を測る。引用が示す条件の完全性と解釈の妥当性には別の検証が要る。別の標本への一般化とモデルへの効果は未測定である。

- 工業用水法第5条では関係ID `P002` が「前項の規定にかかわらず」を、許可の `P004` が地下水の保全条件を指す。従来条件では独立の関係枠で回復した。感度分析では、技術上の基準を説明する禁止側の長いアンカーに対し、個別の候補の重なりが半分に達しない。[対象版](https://laws.e-gov.go.jp/law/331AC0000000146/20250601_504AC0000000068)
- 道路交通法第8条では、感度分析でも `P002` の警察署長による許可条件、`B002` の標識等による禁止対象、関係ID `P003` の「前項の規定にかかわらず」を同時に選べる。第4項の許可証携帯や第5項の条件付与については、この候補構成の範囲外である。[対象版](https://laws.e-gov.go.jp/law/335AC0000000105/20260721_508AC0000000052)
- 公営住宅法施行規則第11条では、第1項の明示列挙により第1号と第2号の2文が禁止側に接続された。追加IDは第1号から `B004` と `B005`、第2号から `B006` の3つである。従来条件と感度分析の双方で、禁止側の条件に対応する候補が得られた。[対象版](https://laws.e-gov.go.jp/law/326M50004000019/20260331_508M60000800033)

残りの3件では、原メニューだけで従来の重なり条件を満たし、拡張で新たに接続した号はなかった。対象は納税貯蓄組合法第10条、重要経済安保情報の保護及び活用に関する法律第10条、航空法第17条である。[納税貯蓄組合法](https://laws.e-gov.go.jp/law/326AC1000000145/20211122_503AC0000000046) [重要経済安保情報の保護及び活用に関する法律](https://laws.e-gov.go.jp/law/506AC0000000027/20261102_508AC0000000062) [航空法](https://laws.e-gov.go.jp/law/327AC0000000231/20251201_507AC0000000055)

## 再現

```bash
python -m jplaw.permission_prohibition_menu_reach freeze
python -m jplaw.permission_prohibition_menu_reach score --verify \
  --annotations research/permission-prohibition-diagnostic-annotations.json
JPLAW_INTEGRATION=1 python -m unittest discover -s tests \
  -p 'test_permission_prohibition_menu_*.py' -v
```

感度分析は保存したメニューと注釈だけから再計算できる。

```bash
python - <<'PY'
import json
from pathlib import Path

menus = json.loads(Path('evidence/permission-prohibition-menu-reach-source.json').read_bytes())['menus']
reviews = json.loads(Path('research/permission-prohibition-diagnostic-annotations.json').read_bytes())['reviews']

def matches(piece, anchors):
    start, stop = piece['span']
    for anchor in anchors:
        left, right = anchor['span']
        size = right - left
        overlap = min(stop, right) - max(start, left)
        if piece['path'] == anchor['path'] and overlap >= min(4, size) and 2 * overlap >= size:
            return True
    return False

scores = [0, 0, 0]
for key, menu in menus.items():
    review = reviews[key]
    for stage, separate, options in (
        (0, False, menu['original']),
        (1, True, menu['original']),
        (2, True, menu['original'] + menu['added']),
    ):
        permission, prohibition = (
            [piece['id'] for piece in options
             if piece['side'] == side and matches(piece, review[side]['anchors'][1:])]
            for side in ('permission', 'prohibition')
        )
        relation = {piece['id'] for piece in options if matches(piece, review['relationship_anchors'])}
        scores[stage] += any(relation if separate else relation.intersection({p, b})
                             for p in permission for b in prohibition)
assert scores == [1, 2, 3], scores
print(scores)
PY
```
