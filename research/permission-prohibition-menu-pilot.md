# 許可・禁止の両側根拠を指定するローカルモデルの事後診断

先行する義務・禁止の12件の試験では、モデルが異なる適用範囲を提案した3件すべてで、2つの根拠IDが義務側の同一文に属していた。今回の比較は、別の許可・禁止の6件について、両側の原文メニューを見せたときの根拠選択を調べる。6件は全件走査の字句条件と条・法の系列による重複排除で選ばれ、独立注釈の公開後に今回のプロトコルを凍結した。6件の注釈の集計は設計時点で公開済みだった。先行試験の原文と結果、および今回の診断の標本と独立注釈を参照できる。[先行試験の評価](../evidence/addressed-opposition-pilot-evaluation.json) [今回の標本](../evidence/permission-prohibition-diagnostic-sample.json) [独立注釈](permission-prohibition-diagnostic-annotations.json)

固定された e-Gov XML のアーカイブと各版の SHA-256 を確認し、選定済みの許可と禁止の文を原文の XML パスで再読込した。2つの文をそれぞれ `P` と `B` で始まるIDのメニューに分け、各IDを Unicode コードポイントの半開区間に結びつけた。同じ条の残りの文を文脈として提示した。対照条件と順序制約条件では、各事例のモデル入力本文はバイト単位で同一である。対照条件の生成文法では両方の枠が両メニューを受け付け、順序制約条件の文法では1枠目を許可側、2枠目を禁止側に限定した。どちらも明文の優先・例外を表す `E`、適用範囲の区別を表す `D`、留保を表す `U` を許す。`E` と `D` に限り2つのIDを返す。推論が読むファイルは標本、原文、凍結済みプロトコル、モデルと実行器である。注釈は全出力を保存し、ローカル推論サーバーを停止した後に採点に使用した。[プロトコル](../evidence/permission-prohibition-menu-pilot-protocol.json)

検証は、選択したIDの存在と相異、XML文と引用範囲の一致、許可→禁止の順序を確認する。規範関係の採点では、選択した両側の範囲がそれぞれ独立注釈の行為文以外の条件アンカーに重なり、少なくとも一方が関係アンカーにも重なることを要求する。重なりの閾値は4コードポイントとアンカー長の小さい方である。注釈は別の原文再読込でも検証する。原文の位置と側の一致から確定できるのは出典であり、アンカーの重なりは規範関係を再確認するための指標である。

## 結果

| 指標 | 対照 | 順序制約 |
| --- | ---: | ---: |
| 留保 `U` | 6/6 | 6/6 |
| 原文と一致する根拠の組 | 0 | 0 |
| 許可→禁止の順序に合う根拠の組 | 0 | 0 |
| 注釈の分類との一致 | 0/6 | 0/6 |
| 分類と両側の条件・関係アンカーが一致 | 0/6 | 0/6 |

全12応答はEOSで終了した。推論の壁時計時間は152.863秒、サーバーのピークRSSは1,958,076 KiB、クライアントのピークRSSは37,776 KiBだった。注釈の再読込は8版にまたがる54箇所の引用を確認した。独立注釈の分類は優先4件、例外1件、使途による適用範囲の区別1件。根拠IDを選んだ応答がなかったため、生成文法が実際の選択に与える効果は未測定である。先行試験の同一文内の3出力は順序検証で全件棄却され、未知・重複ID、逆順、引用箇所や側を書き換えたテストでも検証が失敗することを確認した。この6件の事後診断から法令全体の性能、比較精度、再現率、確信度の校正は推定できない。[保存した全応答](../evidence/permission-prohibition-menu-pilot-attempts.json) [採点結果](../evidence/permission-prohibition-menu-pilot-report.json)

注釈の条件アンカーと関係アンカーを同時に満たす2つのIDがメニューに存在したのは3件だった。以下の3件では、全候補の組合せを検査しても条件を満たさなかった。各版の原文には必要な記述がある。

- 工業用水法第5条では、第2項の「前項の規定にかかわらず」と地下水の保全などの許可条件が別々のIDになり、許可側の1枠で両方を指せなかった。[対象版](https://laws.e-gov.go.jp/law/331AC0000000146/20250601_504AC0000000068)
- 道路交通法第8条では、第2項の許可条件と「前項の規定にかかわらず」が別々のIDになった。許可条件に関係する第4項の携帯義務と第5項の条件付与も候補IDの対象外だった。[対象版](https://laws.e-gov.go.jp/law/335AC0000000105/20260721_508AC0000000052)
- 公営住宅法施行規則第11条では、禁止側の具体的条件が第1項第1号・第2号の文にあり、本文の禁止文だけから作ったメニューに候補IDがなかった。[対象版](https://laws.e-gov.go.jp/law/326M50004000019/20260331_508M60000800033)

## 再現

原文は標本にハッシュを記録した `data/bulk.zip` を使う。採点の再現にはモデルを起動する必要がない。

```bash
python -m jplaw.permission_prohibition_menu_pilot freeze
python -m jplaw.permission_prohibition_menu_pilot score --verify \
  --annotations research/permission-prohibition-diagnostic-annotations.json
JPLAW_INTEGRATION=1 python -m unittest discover -s tests \
  -p test_permission_prohibition_menu_pilot.py -v
```

生成を再実行する場合は Qwen2.5-1.5B-Instruct Q4_K_M と llama.cpp b6980 (`299f5d782`) を用意する。双方の SHA-256 はプロトコルに記録している。実測はCPUのみで、`libggml-cpu-icelake.so` の SHA-256 は `b1257ab9c076975f7dd86d7bf497e59a87906177cdea4c15f96c9fd8e067c1e2` だった。受け付けた要求は直列で、各事例の2条件の先行順は交互とした。今回のビルドは下記の引数で実効4スロット、実効コンテキスト4096を報告した。新規出力には別のファイル名を用いる。

```bash
"$LLAMA_SERVER" --model "$GGUF" --alias "$(basename "$GGUF")" \
  --host 127.0.0.1 --port 18095 --threads 2 --threads-batch 2 \
  --ctx-size 4096 --parallel 1 --n-gpu-layers 0
# 2番目のシェルで
python -m jplaw.permission_prohibition_menu_pilot infer \
  --model "$GGUF" --runner "$LLAMA_SERVER" \
  --attempts /tmp/permission-prohibition-menu-replay.json
```
