# Acceptance criteria and execution state

The unit of source coverage is an official revision, identified by the e-Gov revision ID and content hash. The unit of structural coverage is an addressable XML node, including provisions quoted by amendments. The unit of semantic coverage is a source sentence whose interpretation, surrounding scope, temporal applicability, exceptions and precedence have been reviewed together.

| Gate | Falsifiable acceptance criterion |
| --- | --- |
| Acquisition | Match every bulk manifest row to one readable member, preserve exact input bytes, reconcile a pinned-date API list by revision ID, and enumerate and explain every remaining missing revision. For historical coverage, enumerate API revision metadata and identify which historical texts are available. |
| Structural completeness | Independently reparse all acquired revisions and reconcile every indexed provision and sentence count. Preserve structural context, original strings, edition status, deleted and hidden flags, and amendment quotations. |
| References | Record source spans and resolution outcomes. Evaluate precision and recall against independently annotated probability samples with confidence intervals. Review unresolved forms and report class-specific coverage. |
| Semantics | Extract and quantify candidates separately from verified interpretations. Encode reviewed rules including complete exception, precedence, actor, time and scope information. Audit source correspondence and evaluate all requested defect classes against independent data. |
| Proofs | Replay every issued certificate in pinned Lean with no added axioms, validate that certificate inputs agree with source evidence, and reject mutations that invalidate claims. |
| Operations | Repeat corpus-scale analysis with matching result counts and evidence, test interrupted/resumed execution, and automate builds and checks. Publish run timing, peak memory, and all residual failures. |

## Execution order

Acquire raw sources and reconcile inventories. Build the lossless source store and searchable projection. Evaluate citation and structural checks on the full corpus. Add scoped semantic reasoning and certificate replay. Independently audit coverage, provenance and interpretation, and record objective gaps in the run report.

## Scope decisions

- Include all XML from the requested bulk archive, including marked future revisions. Use API as-of metadata separately for point-in-time resolution and supplement the archive with available API text.
- Preserve attachments references. The XML-only archive cannot verify the text of external image/PDF attachments.
- Treat citation absence as absence from an explicitly identified edition index. Amendment wording, supplementary provisions, transitional applicability, editorial conventions and cross-document context require distinct treatment.
- Keep lexical semantic extraction and validation of interpretation separate. A kernel-checked proposition about an encoding cannot certify that an interpretation is correct.

## Recorded outcome

The 2026-12-08 bulk and as-of API acquisition, full structural scan, source audit, and replay of the certified subset passed. All acquired inputs and all proof modules are content-addressed. The final [run report](evidence/RUN.md) records 10,955 indexed revisions, 9,549,006 extracted citation tokens, 125 verified propositions and eight XML structure observations.

The historical-text, population-wide reference accuracy, independent semantic review and legal-defect precision/recall gates remain open. The latest historical ledger records saved text for 25,862 of 54,429 catalogued revisions, with 28,567 missing. Independent source and proof audits establish the covered XML properties. The annotated samples and finite model tests do not establish population-wide semantic coverage. [Latest revision ledger](evidence/history-coverage-after-national-third-spread.json)

## 参照解決で残る再現可能な文脈の問題

家畜伝染病予防法施行規則の標本 `anchor-06` では、第1条が「法」を家畜伝染病予防法と定義する。括弧内の「第九号を除く」に先行する引用は「法第四十六条の六第二項」で、同法の対象版に第46条の6第2項第9号がある。現行の抽出はその号を施行規則内の項に割り当てている。回帰検査では、略称の宣言、括弧内の先行する引用、対象版の原XMLの三者を照合し、省略が同一法令と同一項に限られる場合を確認する。 [固定した標本文](evidence/citation-sample.json) · [対象法令](https://laws.e-gov.go.jp/law/326AC1000000166)

「法第…条第…項各号（第…号を除く。）」の固定した語形を索引10,955版の7,687,724文で監査した。48件のうち14件で有効な法令略称の宣言、引用先の法令、括弧内で除外される号を原XMLから確認した。既存の抽出結果ではこの14件中8件が欠落扱い、6件が別の自法の号に誤帰属していた。27件は基準日の現行版でないため、7件は本則の通常本文外のため保留した。`make alias-exception-audit` で候補と原文を再検査できる。 [全件の分類](evidence/alias-exception-items.json)

復興財源確保法第33条第1項の読替表は、索引の3版すべてで四欄を再構成した。本文526行の第1欄を11の法令群に帰属できた。現行版の標本 `anchor-19` は第73行第2欄にあり、53箇所の開いた罫線を第20行までたどると租税特別措置法の表示がある。同法第40条の3の3第22項第1・2号、第23項、第25項を原XMLで確認した。令和8年法律第12号が2027年1月1日から指定する「第二十二項各号」は、索引の対象12版すべてで同じ四つの参照先になった。2028年表示版のAPIの日付は施行予定日。`make reconstruction-tax-substitution-audit` で公布文、表の罫線、参照先と公理依存ゼロのLean証明7件を再検査できる。 [四欄表の原文照合](evidence/reconstruction-tax-substitution-table.json)

## 次の反復で着手した作業

民法と特許法を先行対象とし、基準索引に含まれていなかった履歴本文59件を e-Gov API から取得した。取得処理は応答内の版IDを照合し、本文と対応する履歴メタデータの SHA-256 を保存する。保存済みデータのみを使う再実行と、独立した XML パーサーによる全59件の読込を確認した。

再現コマンドは `python -m jplaw.history_text --law 129AC0000000089 --law 334AC0000000121 --output evidence/history-text-pilot.json`。今回の本文は基準索引とは別に `data/api/historical-text/` に保存した。次の受入項目は、参照先の版を絞り込む処理へ履歴本文を接続し、旧法参照の判定を原文に基づく評価データで測定すること。

## 履歴本文を使った条項照合

`history_lookup` で、基準索引と追加取得した履歴本文を横断して、本則の条・項・号を版ごとに照合できるようにした。施行日が判明している施行済みの版を日付で絞り込み、同日の版はすべて候補に残す。

民法第95条第4項を37版で照合し、27版で存在、10版で不存在を確認した。独立した Expat パーサーから復元した条項の XML パスは37版すべてで一致した。2019年4月1日の候補1版では不存在、2021年4月1日の候補4版ではすべて存在した。Lean ビルドと統合テスト12件が通過した。

再現コマンドは `python -m jplaw.history_lookup --law 129AC0000000089 --article 95 --paragraph 4 --asof 2019-04-01 --asof 2021-04-01 --output evidence/history-civil-95-4.json`。この照合結果は、引用文からの対象版の推定や経過措置の適用を検証する前段階に当たる。

## 改正法に結び付いた旧法・新法参照

本則の版照合に加え、統合本文の附則にある「旧民法」「新民法」「旧特許法」「新特許法」に続く明示的な条・項を抽出し、附則の XML に記録された改正法令番号を e-Gov の沿革に照合した。旧式の公布日付き番号と漢数字の表記差を正規化する。同一改正法に複数の施行日がある場合、条項別の施行根拠を得るまで版を確定しない。

民法・特許法から228件を抽出した。179件は対応する改正法が手元の沿革に存在せず、49件は複数の施行日が該当した。例えば、令和3年法律第24号の沿革には2021年4月28日と2023年4月1日があり、附則にある旧民法第918条第2項の引用を改正法番号だけで解決できない。日付の検証には、改正法の施行期日・適用除外の条文と、必要に応じて施行期日を定める政令が必要になる。引用語の定義と省略された引用、条項別の施行日は未検証。Lean ビルドおよび統合テスト13件が通過した。

再現コマンドは `python -m jplaw.transition_refs --law 129AC0000000089 --law 334AC0000000121 --output evidence/transition-ref-candidates.json`。

## 旧民法第918条第2項の切替えを e-Gov の時点指定本文で確認

令和3年法律第24号の附則第2条は、施行日前に旧民法第918条第2項によりされた相続財産の保存に必要な処分を、施行日以後に新民法第897条の2による処分とみなすと定める。第2項は、施行日前の請求について、施行日前に審判が確定したものを除外する。衆議院の掲載原文で確認した。附則第1条は本則の施行日を政令に委任しており、個別の施行期日を定める政令本文の照合は未了。 [衆議院掲載の改正法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/20420210428024.htm)

e-Gov の民法時点指定本文では、2023年3月31日版に第918条第2項があり、第897条の2がない。4月1日版では逆になった。独立した Expat による4件の条項パス検証は全件一致。4月1日の結果が返す版IDは同日に効力を持つ別改正の番号 `503AC0000000061` を含む。版IDに含まれる改正法番号だけを根拠に、特定の改正が未反映と判断できない事例を確認した。

再現コマンドは `python -m jplaw.asof_probe --law 129AC0000000089 --asof 2023-03-31 --asof 2023-04-01 --address 918:2 --address 897_2 --output evidence/civil-2023-asof.json`。取得時のXML応答を保存し、版ID、本文 SHA-256 および条項パスを出力する。統合テスト13件が通過した。

## 附則の経過措置を Lean で検証

令和3年法律第24号の附則第2条第2項を対象に、旧民法第918条第2項による請求と特定済みの事案について、施行日前の請求、施行日以後の判定、施行日前の確定審判の除外を `JPVerify.CivilTransition.classify` に表した。結果は新法による請求とみなす、当該項の対象外、確定時期の証拠が不足、の三つ。施行日当日に確定した審判には「施行日前」の除外を適用しない。対象外の場合にどの法が適用されるかはここでは判定しない。

二つの定理と七つの境界例を trust 0 で再検査した。定理の公理依存は Lean 標準の `propext` のみ。統合テスト13件も通過。施行日そのものの根拠、旧法上の請求に当たるかどうか、個別事案の事実はモデルへの入力であり、証明の対象外。再現は `JPLAW_INTEGRATION=1 make check`。 [衆議院掲載の改正法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/20420210428024.htm)

## 経過措置モデルと原文の対応を検査

附則第2条第2項の e-Gov 版ID、本文ハッシュ、XML パス、改正法令番号および四つの原文区間を、Lean ソースのハッシュとともに記録した。独立した Expat パーサーを使って原文と各区間を検査する。原文、Lean ソース、XML パス、改正法令番号、例外文言を個別に変えた五つの変異がすべて拒否され、統合テスト14件が通過した。法的解釈と Lean の対応付けは手作業であり、独立した法律専門家による確認は未了。

再現は `python -m jplaw.model_binding evidence/civil-transition-model-binding.json`。この検査は `make audit` にも含めた。

## 履歴候補選定と時点指定 API の比較

民法と特許法それぞれについて、施行済みの履歴にある施行日を時系列で8点選び、最初の点を除いて前日も調べた。計30件のうち、23件は履歴から選んだ唯一の版と時点指定 API が一致した。5件は履歴上の候補が複数あり、API が返した版はいずれも候補に含まれていた。残る2件は2016年の照会で、e-Gov がエラー400044を返し、時点指定 API は2017年4月1日以降のみ受け付けることを確認した。この比較は二法令での版選定を評価したものであり、経過措置の法的適用を評価したものではない。

再現は `python -m jplaw.history_evaluation --law 129AC0000000089 --law 334AC0000000121 --through 2026-12-08 --output evidence/history-asof-evaluation.json`。履歴と成功した応答のハッシュを照合し、統合テスト15件が通過した。

## 履歴本文の可逆圧縮と対象拡張

`history_text --compress` で API 応答を gzip で保存し、展開した原文の SHA-256 と保存サイズを記録する。履歴照合は圧縮済みと従来の非圧縮データに対応する。民法・特許法の既存59版と、新たに取得した会社法26版・破産法23版の計108版を検査した。原文165,788,235バイトを15,972,966バイトに圧縮し、全108版で展開後のハッシュ一致と独立した XML 読込を確認した。既存データの非圧縮ファイルは保管中のため、比率は保存形式の比較である。民法第95条第4項の37版照合を再実行し、保存先の表記以外の全結果が一致した。統合テスト15件が通過した。

新規取得の再現は `python -m jplaw.history_text --compress --law 417AC0000000086 --law 416AC0000000075 --output evidence/history-compressed-expansion.json`。全法令の履歴本文取得、全バッチの再開管理、歴史本文に対する構造監査は今後の検証項目。

### 保存済みの時点指定XMLを可逆圧縮

時点指定APIの保存済み応答4,152件を可逆圧縮し、本文格納量を3,010,881,314バイトから300,568,989バイトへ減らした。圧縮は105.415秒。各ファイルを展開して原文バイト列と照合した後、重複する非圧縮ファイルを削除した。別の読み取り実行で全件の本文ハッシュ、取得元URL、応答版ID、照会日が一致した。代替URLから取得した7件の実URLも再現した。圧縮済みデータだけを使い、版ID指定で404だった12版に対応する24引用の時点指定結果も再検査し、全24件で対象条項を確認した。 [圧縮前後の台帳](evidence/asof-archive-compaction.json) · [取得不能版と代替応答](evidence/history-source-expanded-exact-tail-audit.json)

保存済み応答の再照合は `make asof-archive-audit` で実行する。追加応答を圧縮する場合は `python -m jplaw.asof_compaction --apply --output data/asof-archive-compaction-next.json` を使う。

## 全法令の履歴本文を小分けに取得して再開

`history_text --all --batch-size 32` は基準索引の法令一覧を対象とし、既に索引化した版、保存済みXML、前回までに失敗した版を通常バッチから除いて、未取得の版を版ID順で取得する。失敗は理由付きの台帳に保持し、`--retry-failures` で再試行対象に含められる。全法令バッチ同士はファイルロックで排他する。保存済みファイルの検証と再取得は法令ID指定の取得処理でも実施できる。

実データのバッチを2回実行し、各32版、計64版を新規取得した。2回の版IDに重複はなく、全64版で展開後のハッシュと独立 XML パーサーでの読込を確認した。追加の履歴本文は計172版になった。Lean ビルドと統合テスト15件が通過した。全履歴本文の取得と全履歴版の構造・参照検証は未了。 [第1バッチ](evidence/history-batch-001.json) · [第2バッチ](evidence/history-batch-002.json)

再現は `python -m jplaw.history_text --all --batch-size 32 --output evidence/history-next-batch.json`。完了したバッチの実行後は次の版へ進むため、同じ取得結果を照合する場合は各バッチの版IDとハッシュを使う。

### 取得処理の中断と再開

`--all` は取得前に選んだ版IDと履歴一覧のハッシュを履歴キャッシュの `.pending-batch.json` に保存する。処理が途中で終了した場合は、同じ `--output` で再開し、一覧の先頭から順に取得記録を復元する。取得済みの本文は版IDを再検証して再利用する。結果を確定した後に出力の書き込みが中断した場合は、確定済みの記録を再発行する。

e-Govの8版を選択し、1版をキャッシュした時点で取得プロセスを `SIGKILL` で終了した。再開後の記録には当初の8版が同じ順序と履歴一覧ハッシュで含まれ、独立XML監査で差異は0件だった。中断と再開は計7.27秒。空の本文キャッシュから8版を再取得したところ、3.51秒で全本文のハッシュが再現した。取得記録の出力直前に中断する回帰テストも通過した。保存済み本文を用いた構造の再検査は `python -m jplaw.history_audit --verify --manifest evidence/history-resumed-batch.json --output evidence/history-resumed-batch-audit.json` で実行できる。 [取得記録](evidence/history-resumed-batch.json) · [構造監査](evidence/history-resumed-batch-audit.json)

### 引用先の優先順位を使わない履歴本文の取得

引用先としての頻度によらず版ID順で124法令の1,024版を要求し、再試行を含めて1,022版を保存した。残る2版は再試行でもHTTP 404だった。独立XML監査で9,057,723要素、1,868,582の構造節点、2,320,172文を照合し、差異は0件。履歴一覧54,429版のうち本文保存済みは18,796版。本文がない35,633版の内訳は、失敗記録あり14版、記録なし35,619版。取得順の偏りを減らすため、次の通常バッチでは `--spread-laws` で保存・索引化・取得試行した版が少ない法令を優先する。 [初回取得記録](evidence/history-national-first-unprioritized-batch.json) · [再試行記録](evidence/history-national-first-unprioritized-retry.json) · [構造監査](evidence/history-national-first-unprioritized-xml-audit.json) · [再試行の構造監査](evidence/history-national-first-unprioritized-retry-xml-audit.json) · [履歴本文台帳](evidence/history-coverage-after-national-first.json)

基準索引と履歴一覧を取得した環境で `python -m jplaw.history_text --replay-manifest evidence/history-national-first-unprioritized-batch.json --replay-manifest evidence/history-national-first-unprioritized-retry.json --output data/history-national-first-unprioritized-replay.json` を実行し、成功応答を再取得してハッシュを照合する。続けて `make history-national-first-xml-audit` で独立XML監査を再生する。

続く `--spread-laws` では、直前の124法令と重ならない1,024法令から1版ずつ保存した。初回に取得できなかった27版では、XMLを要求したのにHTTP 200のHTML応答が返った。直列再試行で27版すべてのXMLを取得した。2回の独立監査で1,582,886要素、281,478構造節点、453,046文を照合し、差異は0件。履歴一覧54,429版のうち、本文保存済みは19,820版（36.41%）、本文がないのは34,609版だった。 [取得記録](evidence/history-national-first-spread-batch.json) · [再試行記録](evidence/history-national-first-spread-retry.json) · [独立XML監査](evidence/history-national-first-spread-xml-audit.json) · [再試行の独立XML監査](evidence/history-national-first-spread-retry-xml-audit.json) · [履歴本文台帳](evidence/history-coverage-after-national-spread.json)

両バッチの本則から法令番号と条項が明示された36,099引用を抽出し、独立XML解析で全件の原文範囲を照合した。候補版との組で表示上の条項が存在するものは26,183、対象条項が本則に見つからないものは102、本則が空のものは110、候補版の本文が未保存のものは11,064だった。内訳は取得順に依存する。抽出対象外の参照を含めた漏れの評価と個々の条項の法的適用は未検証。 [版ID順の監査](evidence/history-national-first-crossref-audit.json) · [法令の分散取得の監査](evidence/history-national-first-spread-crossref-audit.json)

分散取得分の対象本文744版をe-Govの応答または公式配布XMLから読み直し、2,448組の条項パスと状態を独立に確認した。条項がある2,402組を、5モジュールのLean証明で公理依存ゼロとして再検査した。この証明は候補版での表示上の条項の存在を確認する。原文から再検査するには各取得台帳と対象版台帳を `history_text --replay-manifest` に指定し、`make history-national-spread-audit` を実行する。取得済みの本文と解析キャッシュを使用した全再検査は84.093秒、子プロセス単体の最大RSSは328,776 KiB。版ID順の引用範囲の再検査は `make history-national-first-crossref-audit`。 [版ID順の対象版台帳](evidence/history-national-first-crossref-target-bodies.json) · [分散取得の対象版台帳](evidence/history-national-first-spread-crossref-target-bodies.json) · [分散取得の証明台帳](evidence/history-national-first-spread-target-certificates.json)

分散取得で本則が空だった40組は、10引用と9つの本則・附則とも空の候補版に対応した。36組では時点指定XML、3組では時点指定JSONが参照先のある候補版を選んだ。地方交付税法の時点指定JSONでは、タグ・属性・子要素の順序と空白のみを除く本文が版ID指定XMLと一致した。残る2016年4月20日の1組は時点指定APIの対応期間より前で、特定農山村地域活性化法第8条第4項・第5項の挿入指示と同日施行版を照合した。第6項を第7項へ移す際の4つの置換も公布原文から再生した。空のキャッシュからの取得と変異試験4件を含め、原文および公理依存ゼロのLean証明を再検査した。個別事案に適用する経過措置は未検証。 [全40組の原文・日付・根拠](evidence/history-national-first-spread-empty-main.json) · [証明台帳](evidence/history-national-first-spread-empty-main-certificates.json)

分散取得で対象条項が本則に現れなかった6組も原文で確認した。労災保険法第59条第3項の3組では、各候補版と時点指定版の附則に対象があり、引用元の隣接欄にある給付名も一致した。教育標準法第11条第1項第8号の1組は、2017年4月1日の改番と引用元の同時改正を公布文で確認した。時点指定XML・JSONと版ID指定の本文でも第8号を確認した。残りは企業合理化促進法第4条を引用する従前の減価償却の扱いと、削除済みの商法第53条の番号が2020年版にも残る漁船法施行規則の引用。個別事案への適用と旧会社の経過措置は未判定。 [6組の根拠](evidence/history-national-first-spread-absence-adjudication.json) · [時点指定XML取得失敗の記録](evidence/history-national-first-spread-education-attempts.json)

版ID順のバッチでは、会計検査院法が引用する個人情報保護法第105条第1項の1組と、労働基準法施行規則が引用する労働安全衛生法第66条の8の4第1項の3組が、いずれも公式の時点指定版に存在した。労働基準法施行規則が旧売春防止法第17条を指す4組は、2024年4月1日の時点指定版で引用元の婦人補導院への収容という選択肢も削除され、同日の参照先の削除に対応した。施行前の個別の処分と補償への適用は未判定。 [8組の原文と公布時の改正](evidence/history-national-first-scope-adjudications.json)

同バッチで本則が空だった70組は、地方税法の同じ7候補版への10引用に対応した。引用元は地方自治法施行令第142条第1項第1号、地方自治法第231条の3第6項、支出官事務規程第6条第2項。2017年4月1日・4月10日・6月1日の時点指定XMLは、引用された第20条の5、第19条の4、第41条第1項を含む同一の本文だった。地方自治法施行令では、第20条の5を適用しないとした場合を計算に使うという引用元の条件も保持した。 [全70組と日付選択](evidence/history-national-first-tax-empty-main.json)

最初の取得で版ID指定が404だった健康保険法・船員保険法について、令和6年法律第52号による改正を調べた。金融庁が公表する施行日は2026年5月25日。同日から6月4日まで2法令の全22時点指定応答には、健康保険法第172条と船員保険法第131条第1項の企業価値担保権に関する文言がなかった。公布文の改正指示を直前の本文に適用すると、6月5日版の両条の全構造単位と一致した。同日公布の令和8年法律第31号の関連改正指示は両条に及ばない。2つの版ID指定全文は未取得で、再生は当該条に限る。公理依存ゼロのLean証明2件と原本再検査を `make history-insurance-collateral-rollout-audit` で再現できる。 [全原文と22時点の取得記録](evidence/history-insurance-collateral-rollout.json) · [証明台帳](evidence/history-insurance-collateral-rollout-certificates.json) · [金融庁の施行案内](https://www.fsa.go.jp/news/r7/sonota/20260518/20260518.html)

次の分散取得で、前2バッチと重ならない2,048法令から1版ずつ保存した。最初の78版はHTTP 200のHTMLを返し、再試行で77版、もう一度の再試行で最後の大規模地震対策特別措置法施行規則1版のXMLを取得した。独立XML監査は2,162,378要素、411,868構造節点、585,147文の全件で差異ゼロ。基準索引を含めると保存本文21,868版（54,429版の40.18%）、未保存32,561版。追加バッチから抽出した9,656引用の原文範囲は全件一致し、候補版との組のうち表示上の条項があったのは4,486、本則に対象がなかったのは37、本則が得られなかったのは118、本文未保存は913だった。 [取得記録](evidence/history-national-second-spread-batch.json) · [再試行](evidence/history-national-second-spread-retry.json) · [最後の再試行](evidence/history-national-second-spread-final-retry.json) · [本文台帳](evidence/history-coverage-after-national-second-spread.json) · [引用範囲の照合](evidence/history-national-second-spread-crossref-audit.json)

このバッチでも候補本文1,162版から4,641組の条項パスと状態を再構成し、表示上の条項がある4,486組を9モジュールの公理依存ゼロのLean証明で検査した。`make history-national-second-spread-crossref-audit` が保存対象版を固定して再生する。 [対象版台帳](evidence/history-national-second-spread-crossref-target-bodies.json) · [証明台帳](evidence/history-national-second-spread-target-certificates.json)

版ID順のバッチでは、候補本文2,979版から23,947組の条項パスと状態を独立に再構成した。23,781組に対象条項があり、47モジュールの公理依存ゼロのLean証明で検査した。3バッチでは45,755の引用位置と43,013の引用・候補版の組を調べ、候補版で条項がある30,669組に証明を生成した。履歴参照の公開証明は以前の65モジュールと合わせて126モジュール、59,746件。法的な版選定と経過措置を含む個別事案への適用は証明の対象外。 [版ID順の証明台帳](evidence/history-national-first-target-certificates.json) · [原文照合と公開証明の再生](Makefile)

3番目のバッチで本則が得られなかった118組を再検査した。28引用のうち21引用に対応する111組は、引用日の公式XML・JSONが選んだ版で対象条項を確認した。残り7引用は2017年4月1日のAPI対応開始日より前で、対象条項を含む同日施行候補まで確認した。以前は本文がなかった4候補版を追加取得し、うち3版で新たに7組の対象条項を確認し、1版は本則・附則とも空だった。照合した空の版は計13版。公式XML・JSONの10組は空白のみの文字列を除く要素、属性、順序、本文が一致した。 [原文と状態の台帳](evidence/history-national-second-spread-empty-main.json) · [公式応答の取得記録](evidence/history-national-second-spread-empty-main-responses.json)

### 法令名・公布番号の不一致

最初の2バッチの2,046版について、本則の1,614,754文から括弧内に公布番号を示す54,477箇所を見つけた。e-Govの履歴情報で、法令名が示す法令と番号が示す法令が異なる表記差の候補は88件で、すべて船員保険法施行規則第100条表の第8行だった。法令名が完全一致し、番号を収録履歴で確認できなかった11件は別扱いとした。日本法令索引では、同じ名称の廃止済み金管理法の正しい引用と、異なる法令を指す公共工事の前払金保証事業に関する法律の番号を確認した。語境界が確認できない箇所と「旧法」等の文脈は別に記録した。この観測から全文の検出精度は推定していない。 [照合結果と原文位置](evidence/history-title-number-screen.json) · [日本法令索引による再確認](evidence/history-title-number-review.json) · [評価の限定と再現](research/history-title-number-screen.md)

船員保険法施行規則第100条表の「平成十九年政令第三十八号」は、一般社団法人及び一般財団法人に関する法律施行令の番号であり、表が示す高齢者の医療の確保に関する法律施行令は第三百十八号。第三百十八号の第16条の2第1項第1号には表が引用する「合算額」がある。調べた59日すべての時点指定XMLで確認した。2009年12月28日官報の初出にも第三十八号がある。2017年7月31日官報の改文は、表の同じ行で正式題名を掲げ、公布番号を含まない。2017年8月1日の施行当日以降の対象84版の統合本文では旧表記が残っていた。2017年官報の改正前欄が第三百十八号となった経緯と、個別の給付算定への影響は未検証。 [官報原本・傍線・88版の引用](evidence/history-sailor-insurance-citation.json)

官報の傍線範囲、統合本文の不一致、対象条項の有無と日付別の件数を公理依存ゼロのLean証明5件で再検査した。原典は官報8頁と厚生労働省の2ページ。 `make history-sailor-insurance-citation-audit` の実行に必要なPDF処理系と原文の再取得手順を記録した。 [証明台帳](evidence/history-sailor-insurance-citation-certificates.json) · [再現手順](research/history-sailor-insurance-citation.md)

### 版ID順バッチで不足した参照先の追加取得

参照先を確認できていない引用を優先し、版ID指定で1,024候補版を要求した。XML応答の再試行を含めて1,023版を取得し、12,974,524要素、1,985,094構造節点、4,242,624文を独立に再解析して差異はなかった。住民基本台帳法の1版は再試行でもHTTP 404だった。別の個別調査で取得した8版を含め、保存済み本文は54,429版中22,899版（42.07%）。未保存31,530版は失敗記録あり15版、記録なし31,515版。 [取得台帳](evidence/history-national-first-target-priority-batch.json) · [再試行](evidence/history-national-first-target-priority-retry.json) · [独立XML監査](evidence/history-national-first-target-priority-xml-audit.json) · [再試行の独立XML監査](evidence/history-national-first-target-priority-retry-xml-audit.json) · [履歴本文台帳](evidence/history-coverage-after-national-first-target-priority.json)

固定した版ID順バッチの参照結果では、7,135引用で初めて候補版に対象条項を確認した。新規照合の7,141組のうち本則が空の5組、対象条項が見つからない1組は個別審査に回した。本文がない引用・候補版の組は10,478から3,337に減った。`make history-national-first-target-priority-audit` が原XMLと照会元の該当範囲から再生する。 [比較と引用範囲の照合](evidence/history-national-first-target-priority-summary.json)

この7,135組すべてに14モジュールの公理依存ゼロのLean証明を生成して再検査した。履歴参照の証明は140モジュールで66,881件。本則が空だった5組は、2017年4月1日の時点指定版で防衛省の職員の給与等に関する法律施行令第17条の3第1項の「自衛官等」の定義を確認した。残り1組は船員法施行規則に旧条番号が残る同日候補で、2024年4月1日の時点指定版では引用の条番号と参照先の条番号がいずれも第12条の2の43だった。公布時の改正文と個別適用は未検証。 [追加の証明台帳](evidence/history-national-first-target-priority-certificates.json) · [6組の時点照合](evidence/history-national-first-target-nonpresent.json)

住民基本台帳法の版ID指定で取得できなかった1版に対する2引用は、2026年6月1日の時点指定版と取得済みの同日2版で第30条の7第4項を確認した。比較した前後の版を含め、第30条の7の全4項は一致した。引用は両規則の前日版にもあった。令和4年法律第96号の住民基本台帳法に関する改正が及ぶ範囲は別表で、附則が日程を共有する規定から、厚労省の施行通知の日付と照合した。欠けている版の全文と経過措置の個別適用は未検証。 [2引用と同日版の照合](evidence/history-resident-register-same-day.json) · [厚労省の施行通知](https://www.mhlw.go.jp/content/10900000/001706819.pdf)

次の優先取得では未取得の913候補版を選び、初回のHTML応答6件を再試行して全件取得した。18,040,549要素、3,065,379構造節点、5,434,660文の独立XML監査で差異はなかった。並行した個別調査で取得した2版を含め、保存済み本文は54,429版中23,814版（43.75%）。未保存30,615版のうち取得失敗の記録は15版。 [取得台帳](evidence/history-national-first-target-second-priority-batch.json) · [再試行](evidence/history-national-first-target-second-priority-retry.json) · [XML監査](evidence/history-national-first-target-second-priority-xml-audit.json) · [再試行のXML監査](evidence/history-national-first-target-second-priority-retry-xml-audit.json) · [履歴本文台帳](evidence/history-coverage-after-national-first-target-second-priority.json)

この取得で2,818組の対象条項が確認できた。別の取得・個別調査で既に保存していた54版を同じ走査に反映すると、429組で対象条項が確認できた。計3,247組の公理依存ゼロのLean証明を7モジュールで検査した。履歴参照の公開証明は計70,128件、147モジュール。XML監査を3プロセスに分けた再実行では、907版分の監査台帳が直列実行とバイト単位で一致した。再実行は104.199秒、最大子プロセスRSSは234,988 KiB。 [追加の対象条項証明](evidence/history-national-first-target-second-priority-certificates.json) · [既保存版の対象条項証明](evidence/history-national-first-retained-target-certificates.json)

版ID順の固定走査34,425組では、34,163組で対象条項を確認した。残る262組すべてについて、引用元の版、文字位置、原文と候補版のハッシュを個別の監査に結び付けた。内訳は本則に対象条項がない98組、本則が空の75組、版ID指定本文がない89組。最後の89組は14版、40引用に対応し、照会した13の法令・日付グループではすべての引用に時点指定の参照先があった。2引用では時点指定APIが候補一覧にない版を返したため、欠けている候補版が再現されたとは扱わない。 [全262組と照合先](evidence/history-national-first-exception-index.json) · [14版の取得失敗と時点指定結果](evidence/history-national-first-exact-tail-audit.json)

次の分散取得でも2,048版を保存した。初回にHTMLを返した66版は再試行で全件取得した。独立XML監査は1,614,330要素、314,822構造節点、429,572文で差異ゼロ。保存本文は54,429版中25,862版（47.52%）になった。この取得群の7,162引用はすべて原文範囲と一致した。候補版との組の内訳は表示上存在する4,993組、条項が本則に見つからない22組、本則が得られない81組、本文未保存777組。 [取得台帳](evidence/history-national-third-spread-batch.json) · [再試行](evidence/history-national-third-spread-retry.json) · [独立XML監査](evidence/history-national-third-spread-xml-audit.json) · [再試行の独立XML監査](evidence/history-national-third-spread-retry-xml-audit.json) · [履歴本文台帳](evidence/history-coverage-after-national-third-spread.json) · [引用原文の照合](evidence/history-national-third-spread-crossref-audit.json)

この取得群の対象本文2,222版を原文から独立に確認し、表示上存在する4,993組を10モジュールのLean証明で検査した。履歴参照の公開証明は累計75,121件、157モジュールで、公理依存ゼロ。 `make history-national-third-spread-crossref-audit` は同じ版と文法を固定して結果と証明を再検査する。 [対象本文台帳](evidence/history-national-third-spread-crossref-target-bodies.json) · [公開証明](evidence/history-national-third-spread-target-certificates.json)

### 建築士の等級と条番号の境界

本則・附則の現行2,184,745文を対象に、条番号に連続する数詞と後続の文字を監査した。確認した25箇所のうち「級」が後続する2箇所は、建築士法第8条の2を参照する「の一級建築士」「の二級建築士」で、「一」「二」は条番号に含まれない。履歴本文では「建築士法…第十二条の一級建築士試験」の1箇所で同じ誤りを確認した。4件の原文対照では、本来の枝番号や項番号を保持した。残る23箇所の後続語は候補の集計にとどめた。 [現行と履歴の原文・取得元](evidence/architect-grade-citation-boundary.json)

建築士法への明示参照で「の一級建築士」「の二級建築士」と続く場合に限り、引用範囲の終端を修正した。2,048履歴版の9,656引用を両文法で再実行し、変わったのは前記の第12条への1引用だった。同一候補版のXMLで条項が見つからない結果は37組から36組に減り、修正された引用を公理依存ゼロのLean証明で再検査した。既存の記録は旧文法でバイト単位に再現した。 [全件差分と修正後の原文](evidence/history-architect-grade-grammar-replay.json) · [証明台帳](evidence/history-architect-grade-grammar-replay-certificates.json)

残る23箇所も原文から全件検査し、「一部事務組合」「一部を改め」「一部支給停止」「百分の十五」「七十歳以上」の数詞を誤って末尾の枝番号に取り込むことを確認した。17箇所は現行XML、4箇所は衆議院の制定原文で参照先を確認した。残る2箇所は改正指示から対象条を特定し、施行前本文は未検証。参照先が一意に確定した本則の通常引用に限る試験用の修正規則は16箇所に該当した。本番の文法には未反映。 [23箇所の原文と範囲](evidence/citation-lexical-neighbor-review.json) · [適用条件と再現手順](research/citation-lexical-neighbor-review.md)

3番目のバッチの本則で未検出だった37組は、30引用・29の法令と文字列の組に対応した。独立原文照合では、時点指定版でも字面どおりの条項がなかった12組、時点指定版で引用元の字面が変わった6組、時点指定版に参照先があった3組、日付APIの対応開始日前の15組、前記の抽出誤り1組だった。法的な参照欠陥の有無はこの分類だけでは判定していない。 [全37組の引用元と時点指定版](evidence/history-national-second-spread-scope-inventory.json)

沖縄総合事務局組織規則第83条第1項第4号は、2017年4月1日から2018年1月3日までに照合した7時点で、貨物運送効率化事業の定義を中心市街地活性化法第7条第9項第4号として引用していた。対応する法律本文では同事業を第7条第11項第4号で定義し、同法第57条第5項も第11項を引用していた。平成26年法律第30号の改番指示は第9項を第11項に移し、関連する法律内の引用を更新している。2018年1月4日、法律と組織規則の改正で第7条第10項第4号に一致した。施行日を政令と府令の官報原本で確認し、旧計画に関する条項の適用範囲を記録した。不整合の発生初日と個々の認定への法的影響は未検証。 [8時点の本文と官報原本](evidence/history-okinawa-freight-reference.json) · [平成26年法律第30号の改番](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140425030.htm#CA00006)

### 公共工事の前払金保証の引用番号

地方公務員等共済組合法施行規程第53条第1項第9号の2017年4月1日・7月31日の日付指定本文は、公共工事の前払金保証事業に関する法律の番号を「昭和二十七年法律第八十四号」と記した。衆議院の制定原文では第84号は夏時刻法を廃止する法律で、保証事業会社と前払金を定める法律は第184号。8月1日の版ID指定2版および時点指定本文では「百」が入っていた。第53条の18構造単位では当該号だけが変わった。関連省令の施行日程に第53条の改文は見つからず、官報原本と別立ての訂正有無は未検証。 [全版の引用・原公布文・書誌照会](evidence/history-public-work-guarantee-number.json) · [証明台帳](evidence/history-public-work-guarantee-number-certificates.json)

### 履歴参照の候補版を全件照合

以前の履歴参照レポートで版候補を得た2,400引用を対象に、手元になかった本文をe-Govの版ID指定で取得した。新たに86法令809版を保存した。独立XML監査で11,569,383要素、2,611,266構造ノード、2,801,042文を照合し、差異は0件だった。新規本文の照合で940引用の原文範囲を再検査し、1,161の引用・候補版の組に対象条項があることを確認した。新規1,161組の証明は Lean の trust 0 で公理依存ゼロだった。独立解析で照合した対象節点と祖先の情報を証明生成に再利用し、224.88秒で保存済み証明書の再生成と検査を終えた。 [各版の構造監査](evidence/history-backlog-batch-audit.json) · [追加分の原文照合](evidence/history-backlog-target-changes.json) · [証明書台帳](evidence/history-backlog-certificates.json)

既に保存していた228候補版もハッシュで固定し、この比較対象の全2,814組を再集計した。2,811組で対象条項を確認し、残る3組は2026年4月1日の地方税法第1条第1項第14号に対する同じ1引用の候補版だった。XML検査で拒否した11応答は再取得できた。これら3版の版ID指定は再試行後もHTTP 404を返した。同日の時点指定APIが返す別の候補版には対象条項が存在する。候補版の日付と条項の存否はXMLに基づくもので、個別事案の適用法と経過措置は未検証。 [全候補の集計](evidence/history-backlog-summary.json) · [失敗と再試行](evidence/history-priority-retry.json) · [時点指定APIの照合](evidence/historical-crossrefs-asof-full.json)

履歴一覧54,429版のうち、10,949版は基準索引、1,361版は追加保存の対象として集計した。残る42,119版の内訳は未保存・失敗台帳に記録なし42,116版、取得失敗3版。`python -m jplaw.history_coverage --missing-revisions data/history-missing-revisions-20261209.jsonl --output data/history-coverage-replay.json` で、履歴一覧のハッシュ、本文がない版ID、失敗理由を出力できる。件数は当時のキャッシュから集計した。 [取得率と残件台帳のハッシュ](evidence/history-coverage-after-backlog.json)

再現は固定した索引と履歴一覧を使い、[履歴128版の手順](#履歴128版の追加取得と参照照合の再現)に列挙した引用元の取得記録に加えて、次の版を復元する。

```sh
python -m jplaw.history_text \
  --replay-manifest evidence/history-backlog-prior-bodies.json \
  --replay-manifest evidence/history-192-priority-batch.json \
  --replay-manifest evidence/history-resumed-batch.json \
  --replay-manifest evidence/history-remaining-priority-batch.json \
  --replay-manifest evidence/history-priority-retry.json \
  --output data/history-backlog-replay.json
make history-backlog-audit
```

809版すべてを引用元として本則の明示的な法令番号付き参照を走査した。25,336引用の位置・原文・条項番号が従来と一致し、独立XML解析でも全件の文字範囲を確認した。引用先を版ごとにまとめて読み込み、実行時間は1,772.19秒から249.42秒、最大RSSは315,808 KiBから277,940 KiBになった。二つの実測では並行負荷、保存済み本文、廃止前引用の分類が異なる。保存済みの引用元8版で処理を1版の結果の保存直後に強制終了し、再開後はその1版を再利用して中断なしの走査と同じ報告を得た。 [全件走査の結果](evidence/history-backlog-source-audit.json) · [性能と中断再開の記録](evidence/history-backlog-source-performance.json)

`make history-backlog-source-scan` は実行時のキャッシュで走査する。`make history-backlog-source-audit` は取得記録と参照先の保存履歴1,039版を固定して結果のSHA-256と全引用範囲を再検査する。保存した参照先の復元には `python -m jplaw.history_text --replay-manifest evidence/history-backlog-source-target-bodies.json --output data/history-backlog-source-target-replay.json` を使う。 [参照先の版IDと原文ハッシュ](evidence/history-backlog-source-target-bodies.json) · [再現コマンド](Makefile)

この固定走査の候補版では、12,672組で参照先が存在し、13,527組は本文未保存、35組は利用可能な本則なし、4組は対象条項なしだった。「廃止前の」と明記された106引用と、その他の廃止・失効境界を要確認とした6引用は分類を分けた。対象条項がなかった4組は同一引用の同日候補だった。令和5年法律第19号の公布文と施行日前後の公式XMLで、地方自治法第243条の2第2項の第243条の2の7第2項への改番と引用元の同時改正を確認した。35組は本則が空の地方税法7版に集中し、時点指定APIが返した同日の別候補には4種類の対象条項がすべて存在した。 [同日候補と公布文の監査](evidence/history-source-absences.json)

この809版の走査を使って未保存の参照先を優先取得した。256版に続き、512版の試行では初回502版と再試行9版を保存し、計767版の独立XML監査で差異はなかった。再試行後も1版はHTTP 404。全履歴台帳の集計時点では54,429版中41,339版が未保存だった。 [256版の監査](evidence/history-source-256-priority-xml-audit.json) · [502版の監査](evidence/history-source-512-priority-xml-audit.json) · [再試行](evidence/history-source-512-retry.json) · [残件台帳のハッシュ](evidence/history-coverage-after-source-priority.json)

追加取得分と別途取得した時点指定の候補を使い、当初未保存だった9,242組を再照合した。9,234組で参照先が存在し、8組では対象条項が見つからなかった。8,856引用で初めて少なくとも1版の参照先を確認した。合計の本文未保存は4,285組。最初の256版の5,345組をLeanで一括検査するとスタック上限に達した。この5,345組を11ファイルに分け、続く3,889組を8ファイルに分けた。全9,234組がtrust 0で公理依存ゼロだった。証明が確認するのは記録した候補版での条項の存在である。 [全体の再照合集計](evidence/history-source-priority-target-summary.json) · [対象条項が見つからなかった8組](evidence/history-source-priority-nonpresent.json) · [最初の証明台帳](evidence/history-source-256-target-certificates.json) · [後続の証明台帳](evidence/history-source-512-target-certificates.json)

`make check` は履歴参照の公開証明65ファイルに収めた29,077件をLeanで再検査する。履歴データベースなしでも証明ファイルのハッシュ、各台帳内での証明識別子の重複と欠落、述語のソースハッシュ、公理依存を検査できる。 `make history-source-priority-audit` と `make history-source-third-priority-audit` は原XMLを使って引用と対象条項を再照合し、証明ファイルを同じ内容に生成できることを検査する。 [公開証明の検査](jplaw/history_retained_proof.py) · [実行コマンド](Makefile)

対象条項が見つからなかった8組のうち5組は、社会保険労務士法から障害者雇用促進法第74条の7第1項を参照する。2016年4月1日付の対象3版のうち1版に条がなく、残り2版には同文がある。公布した平成25年法律第46号は、引用の追加と対象条項の新設をともに2016年4月1日施行と定める。e-Govは2016年の時点指定照会を受け付けず、2017年5月31日の照会では対象のある版を返した。Leanの構造命題11件を公理依存ゼロで検査した。 [版選定と公布資料](evidence/employment-mediation-history.json) · [証明](evidence/employment-mediation-history-certificates.json)

残る3組が指した農業経営基盤強化促進法第11条の14は、令和元年法律第12号により2020年4月1日に削除された。時点指定APIの同日版を公布文と照合すると、農業協同組合法と地方税法の本則に残って見えた参照も、同日版では削除または書換え済みだった。地方税法の附則には、旧法に基づく一定の移転を明示して扱う規定がある。改文と条項の存否をLeanの5証明で検査した。施行期日政令の原本は未取得で、日付は公布資料、農林水産省の年次報告、e-Govの境界前後の応答で確認した。 `make history-edition-corrections-audit` で公布文と施行時点の両事例を再検査する。 [同日版と経過措置](evidence/agricultural-land-consolidation.json) · [農林水産省の年次報告](https://www.maff.go.jp/j/pr/annual/attach/pdf/r01mokuzi-6.pdf#page=5)

さらに優先取得した512候補のうち、初回505版と再試行6版が成功し、全511版が独立XML監査を通過した。新たに1,631組で参照先を確認し、2組は取得できたXMLに利用可能な本則がなかった。1,631組を4ファイルに分け、全件がLean trust 0で公理依存ゼロだった。後続の時点指定で確認した2版を含めると未保存は2,645組。全履歴台帳の集計時点で54,429版中40,824版が未保存だった。 [追加版の監査](evidence/history-source-third-priority-xml-audit.json) · [照合結果](evidence/history-source-third-priority-target-summary.json) · [追加分の証明](evidence/history-source-third-priority-target-certificates.json) · [本則のない2組](evidence/history-source-third-priority-nonpresent.json) · [全履歴の残件台帳](evidence/history-coverage-after-third-source-priority.json)

本則のなかった2組は、地方交付税法第14条第2項の同じ版を指す。2017年6月2日の時点指定APIが返した別の候補版に第14条第2項があり、版ID指定で取得した原XMLと独立解析の位置が一致した。 [日付指定の照合](evidence/history-source-third-priority-date-selection.json) · [別候補版の独立XML監査](evidence/history-source-third-priority-date-selected-xml-audit.json)

第4・第5取得では未保存の候補本文を合計1,238版保存し、独立XML監査で差異はなかった。最初の取得でDTD検査に触れた第4の8版と第5の12版は、1件ずつの再取得で本文を得た。初回応答の種類は記録されていないため原因は未特定。新しい取得処理は拒否した応答のメディア型、判別した形式、バイト数、SHA-256を記録する。DTD検査は維持する。第4取得の684組と第5取得の1,919組に加え、別途取得済みの旧行政機関個人情報保護法の参照先1組をLeanで公理依存ゼロで検査した。1回のXML再照合で証明用の差分、集計、要確認の参照、次回の索引を保存でき、旧方式で生成した第4の差分とバイト単位で一致した。 [第4の再試行](evidence/history-source-fourth-retry-observations.json) · [第4の証明](evidence/history-source-fourth-priority-target-certificates.json) · [第5の集計](evidence/history-source-fifth-priority-target-summary.json) · [第5の証明](evidence/history-source-fifth-priority-target-certificates.json)

809版の固定した参照調査の26,238組中、26,148組で対象条項が存在し、12組で対象なし、37組で利用可能な本則なし、41組で本文を取得できなかった。本文未取得の41組は、地方税法、住民基本台帳法、番号利用法の計7版への17引用だった。7版はすべて版ID指定の取得でHTTP 404が記録され、17引用は時点指定APIが選んだ別版に対象条項が存在した。`make history-source-exact-tail-audit` は原XMLに再結合し、時点指定本文のキャッシュがない場合は、記録済みの応答とSHA-256が一致した版ID指定の保存本文から再現する。取得できなかった7版の本文と具体的な法的適用は未検証。全履歴台帳の集計時点では54,429版中39,586版が未保存だった。 [41組の版IDと時点指定比較](evidence/history-source-exact-tail-audit.json) · [全履歴の残件](evidence/history-coverage-after-fifth-source-priority.json)

項番号が省略された引用のうち、量子科学技術研究開発機構法第16条第2号から第7号までを参照する39件を、13時点・4版で照合した。全件で第1項が唯一の構造上の一致であり、法令が第2項を新設した2024年4月1日以降の1件も含む。対照の地方税法第72条の2では第8項と第10項の両方に同じ号範囲があり、一意に判定できなかった。`make quantum-item-range-audit` で全範囲のLean証明5件と原文を再検査できる。 [39件と曖昧例の原文](evidence/quantum-item-range.json) · [証明](evidence/quantum-item-range-certificates.json)

項番号が省略された本則の明示的な法令横断引用2,097件を、589版の原XMLと独立照合した。法令と日付の842組のうち839組はe-Govの時点指定本文、1組は版ID指定で保存した2017年以前の本文を使った。取得した参照先は353版。2,079件をXMLの号、15件を番号のある表の行に照合し、2,094件のLean証明を5ファイルで公理依存ゼロとして検査した。汎用照合で保留した3件のうち1件は上記の第16条の範囲照合で確認した。残る2件はe-Govの時点指定と版一覧の範囲外。`make history-source-unqualified-census-audit` で固定走査、原文の照合、証明と台帳を再検査する。初回の時点指定でDTD検査に触れた12組は個別の再試行で全件取得した。 [全件の出典・状態・保留](evidence/history-source-unqualified-census-summary.json) · [証明台帳](evidence/history-source-unqualified-certificates.json) · [再試行の記録](evidence/history-source-unqualified-date-retry.json)

2017年より前の2引用は、輸出入取引法第15条第3項第3号と消費生活協同組合法第26条第3項第3号にある。各時点の前後に保存された旧e-Gov本文4件、会社法の公布文と2017年の最初のXMLで、第2条第34号の本文が一致した。引用元2法の公布文と原XMLも一致し、「電子公告」の号が定義内で電磁的方法と法務省令への委任を扱うことを確認した。証明は原文から抽出した文字列、条号、保存日の前後関係を検査する。引用日そのもののAPI本文と個別事案での法的適用は未確認。 [原文と保存日の照合](evidence/history-company-electronic-notice.json) · [Lean証明](evidence/history-company-electronic-notice-certificates.json)

会社法施行規則第222条と第223条を2016年3月施行版で照合した。第222条は電磁的方法と書面への出力要件を定める。第223条の電子公告の措置は第222条第1項第1号ロを指定し、インターネットに接続された自動公衆送信装置を条件にする。引用元2法について、会社法第940条第3項を準用する際の読替語句と、公告の中断が期間の10分の1を超えない等の条件を分けて検査した。法務省の公開版とe-Govの省令本文を照合し、Leanで委任先と境界条件の2証明を再検査した。政令による読替の網羅性と個別事案の判断は未検証。 [委任・読替・原文](evidence/history-company-notice-delegation.json) · [Lean証明](evidence/history-company-notice-delegation-certificates.json)

番号のある表の15引用は、投資信託及び投資法人に関する法律第185条から民事訴訟法第3条の3第7号ハを指す。汎用抽出の末尾1字を原XMLで照合した。平成23年法律第36号の公布文は引用元に「第三条の三第七号ハ」を加え、引用先の二欄表に第7号のイ・ロ・ハ・ニを定める。同じ表の26論理セルが時点指定の8版で一致し、「ハ」はXMLの物理10行目だった。公理依存ゼロの2証明が引用末尾と罫線を再検査し、「ハ」の欠落や順序変更を拒否した。施行期日政令の本文と経過措置の個別適用は未検証。 [公刊資料と8版の照合](evidence/civil-jurisdiction-table-publication.json) · [Lean証明](evidence/civil-jurisdiction-table-publication-certificates.json)

拡張調査の表の9引用では、引用先15箇所を別途照合した。投資信託及び投資法人に関する法律第185条の6版は、民事訴訟法第3条の3第7号ハと第5条第8号ハの双方を明記する。半導体集積回路の回路配置に関する法律第47条の3版は、財産の所在地を定めるため第5条第4号を引用する。民事訴訟法の6版と公布文を読み合わせ、第5条第8号ハが版によって独立の行とセル内の第4文に現れることを確認した。隣接する第8号ロでは、平成8年の公布文の「財団から役員」が照合したXMLの「財団からの役員」と異なった。差が生じた経緯と法的効果は未検証。 [15箇所の原文と版差](evidence/civil-jurisdiction-table-expansion.json)

固定調査の対象条項を通常の候補版で確認できなかった90組すべてを、重複なく資料に結び付けた。83組は時点指定の別版で対象条項を確認した。3組は時点指定の対象にも旧条項がなく、引用元を同時改正した公布文と時点指定本文を確認した。4組は時点指定を利用できず、公布文の施行日と対象条項のある同日版2件を確認した。再検査は `make history-source-exact-tail-audit`。 [90組の出典と検査区分](evidence/history-source-nonpresent-coverage.json)

履歴の引用元XMLを最大4プロセスで読み込めるようにし、出力順序と本文ハッシュ検査を維持した。新規取得1,238版のソート順で5件に1件を選んだ248版では、1プロセスの2回が42.687秒と46.400秒、3プロセスの2回が31.112秒と28.613秒だった。自法引用を含む抽出候補7,673件の並びと内容は4回ともハッシュが一致した。この実測は参照先の照合を含まず、他の監査とローカル推論が並行した。 `--source-workers` がプロセス数を指定する。時点指定の並行取得でも、検証で拒否された応答は直列で再取得する。 [計測条件と4回の結果](evidence/history-source-parallel-projection.json) · [再計測コード](research/benchmark_history_source_projection.py)

`--target-cache` は照合済みの候補版を、本文ハッシュ・照合した条項の集合・処理の版に結び付けて保存する。新規取得から一定間隔で抽出した13版の418引用では、427候補版のうち本文を読めた269版をすべて再利用し、本文の集合を固定した報告がキャッシュなしの場合とバイト単位で一致した。同じ並行負荷下で54.468秒の初回実行に対して、固定したキャッシュ再生は3.295秒だった。その間に取得した本文を含めると45組で対象条項が現れ、1組で空の本則を確認した。未取得状態がキャッシュに固定されないことをこの取得の前後で検査した。 [照合結果のハッシュと再現用台帳](evidence/history-target-cache-sample.json)

追加取得した1,238版を引用元として、従来の809版とは別に再走査した。引用のあった1,228版から抽出した35,895件すべてで原XMLの文字範囲が一致した。候補37,513組のうち26,296組に対象条項があり、18組で対象なし、57組で利用できる本則なし、11,142組で候補本文が未保存だった。初回走査は14分23.600秒で、他の監査と並行した。`make history-source-new-revisions-audit` は参照先の版と本文ハッシュを固定して再検査する。 [拡張調査と出典](evidence/history-source-new-revisions-audit.json) · [参照先の固定台帳](evidence/history-source-new-revisions-target-bodies.json)

18組の対象不在を調査し、11組は同日の時点指定版で対象条項を確認した。4組は農業保険と私立学校に関する同日施行の改文で引用元と引用先が置き換わった。残る3組は戦傷病者等への療養に係る旧一部負担金で、1960年改正が施行前の療養に係る徴収を経過措置で残した。現在の個別債権の存続、時効や免除の可否は未検証。利用できる本則のなかった57組は地方税法・地方交付税法の空の8版に対応し、時点指定が選んだ本文で9引用すべての条項を確認した。 [18組の公布文と原XML](evidence/history-source-new-address-adjudication.json) · [本則が空の57組](evidence/history-source-empty-main-audit.json)

拡張調査を使って512候補を優先取得した。505版は初回、6版は再試行で得られ、511版すべての独立XML監査で差異はなかった。当初XML検査に失敗した6版のHTTP 200応答は、今回の診断ではHTMLだった。健康保険法の候補1版は再試行もHTTP 404。取得時点の全履歴台帳では54,429版中39,055版が未保存で、そのうち8版に取得失敗の記録がある。 [取得記録](evidence/history-source-new-revisions-priority-batch.json) · [再試行](evidence/history-source-new-revisions-priority-retry.json) · [全履歴の残件](evidence/history-coverage-after-new-revisions-priority.json)

511版の再照合で5,374組に対象条項が見つかり、Lean trust 0で公理依存ゼロの11ファイルに検査結果を保存した。拡張調査の候補37,513組中31,670組で対象が存在し、18組で対象なし、68組で利用可能な本則なし、5,757組で本文未保存になった。新たに利用可能な本則がなかった11組は、特定農山村法第9条第1項への引用だった。8件は時点指定の別版、3件はAPI対象外の2016年の同日ラベルを持つ別の版に条項を確認した。健康保険法のHTTP 404候補への5引用も、すべて日付指定の別版で条項を確認した。2016年の別版を保存した後、全履歴台帳の未保存数は39,054版だった。 `make history-source-new-revisions-priority-audit` で独立XML照合とLeanを再生できる。 [再照合と未保存数](evidence/history-source-new-revisions-priority-target-summary.json) · [証明台帳](evidence/history-source-new-revisions-priority-target-certificates.json) · [新たな例外の原文](evidence/history-source-priority-exceptions.json) · [全履歴の残件](evidence/history-coverage-after-priority-exceptions.json)

拡張調査で未取得の候補を再優先し、次の512版中511版を保存した。503版は初回、8版は再試行で取得し、独立XML監査で差異はなかった。新たに1,884組で参照先を確認し、公理依存ゼロのLean証明4ファイルを保存した。拡張調査の候補37,513組中、対象条項ありは33,554組、本文未保存は3,873組になった。健康保険法の同日候補にもう1件のHTTP 404が残った。全履歴台帳の未保存数は38,533版で、そのうち9版に取得失敗の記録がある。`make history-source-new-revisions-second-priority-audit` は原文と証明を再検査する。 [再照合結果](evidence/history-source-new-revisions-second-priority-target-summary.json) · [証明台帳](evidence/history-source-new-revisions-second-priority-target-certificates.json) · [全履歴台帳](evidence/history-coverage-after-second-expanded-priority.json)

続く512候補は初回506版、再試行6版を取得し、全版の独立XML監査で差異はなかった。新たに1,123組の参照先を確認し、公理依存ゼロのLean証明3ファイルを保存した。候補37,513組のうち対象条項ありは34,677組、本文未保存は2,750組となった。取得時点の全履歴台帳では38,021版が未保存だった。 [再照合結果](evidence/history-source-new-revisions-third-priority-target-summary.json) · [証明台帳](evidence/history-source-new-revisions-third-priority-target-certificates.json) · [全履歴台帳](evidence/history-coverage-after-third-expanded-priority.json)

次の512候補のうち510版を取得し、独立XML監査を行った。546組で本則の参照先を確認してLean証明2ファイルを保存した。再試行した2版はHTTP 404を返した。候補37,513組のうち本則に対象条項があるのは35,223組、候補本文未保存は2,203組となった。全履歴台帳の未保存数は37,510版だった。 [再照合結果](evidence/history-source-new-revisions-fourth-priority-target-summary.json) · [証明台帳](evidence/history-source-new-revisions-fourth-priority-target-certificates.json) · [全履歴台帳](evidence/history-coverage-after-fourth-expanded-priority.json)

本則のアドレスを確認できなかった87組・17版で、附則の同番号も原XMLから再検査した。5組に生存する附則アドレスがあり、4組は国税通則法第157条第1項と同番号の平成19年改正附則だった。この4組では時点指定の別版に本則第157条第1項があることを確認済みで、附則の同番号だけを使うと誤って結び付く。残る1組は当せん金付証票法から地方財政法第32条への引用で、2017年の候補版の原始附則に条項がある。両XML解析のパスが一致した候補を提示し、同番号の改正附則や隠れた条項を使って確定しないことを変異テストで検査した。 [87組と附則候補5組](evidence/history-source-expanded-supplement-alternatives.json) · [国税通則法の時点指定](evidence/history-source-new-address-adjudication.json)

当せん金付証票法第4条第1項と地方財政法第32条は、1948年公布文、2017年前後と後年の時点指定6組、委任省令2版で相互に対応した。地方財政法の現行版には改正附則にも第32条があり、原始附則の所属を確認して照合した。「緊急に推進」する公共事業などの条文上の条件を確認した。個別の市指定・事業・年度区分や発売許可への適用は未判定。 [原始附則と相互参照](evidence/lottery-finance-supplement-reference.json)

続く512候補のうち511版は独立XML監査を通り、1版は再試行でもHTTP 404だった。937組で本則の参照先を確認し、公理依存ゼロのLean証明2ファイルを保存した。候補37,513組のうち対象条項ありは36,160組、本文未保存は1,264組となった。全履歴台帳で未保存は36,999版だった。 [再照合結果](evidence/history-source-new-revisions-fifth-priority-target-summary.json) · [証明台帳](evidence/history-source-new-revisions-fifth-priority-target-certificates.json) · [全履歴台帳](evidence/history-coverage-after-fifth-expanded-priority.json)

新たに本則で参照先がなかった2組では、租税特別措置法第80条の3第1項が医療・介護総合確保促進法の改番後の番号を掲げていた。税改正法附則第76条第3項は、2021年5月28日から9月30日までは「第12条の2第1項」を「第11条の2第1項」に、関係する第12条の6も第11条の6に読み替える。当時のXMLと公布文で両方の読替を確認した。10月1日の改番を複数のXML版で確認し、施行期日政令の本文と個別の認定・税率への適用は未検証。拡張調査の候補で本則を確認できなかった89組を、引用元の文字範囲と候補版のハッシュで各根拠資料に結び付けた。 [公布文と時点別本文](evidence/medical-reorg-tax-temporal-addresses.json) · [89組の照合台帳](evidence/history-source-expanded-nonpresent-review.json)

拡張調査で取得できる残りの344版を保存し、別の調査で取得済みだった8版と併せて独立XML監査を通した。1,219組で本則の参照先を新たに確認し、Lean trust 0で公理依存ゼロの証明3ファイルを保存した。候補37,513組は、本則の対象条項あり37,379組、本則の該当アドレスなし22組、利用可能な本則なし68組、厳密な候補版がHTTP 404を返した44組だった。44組は12版への24引用で、日付指定が返す別版で全24引用の参照先を確認した。`make history-source-new-revisions-final-priority-audit` で原文・証明・代替版を再検査する。この時点の全履歴台帳で未保存は36,655版だった。 [352版の再照合](evidence/history-source-new-revisions-final-priority-target-summary.json) · [Lean証明台帳](evidence/history-source-new-revisions-final-priority-target-certificates.json) · [44組の代替版](evidence/history-source-expanded-exact-tail-audit.json) · [全履歴台帳](evidence/history-coverage-after-final-expanded-priority.json)

最後の取得で増えた本則不在1組は、著作権法第34条第1項の電波法への参照だった。2025年10月1日付の別改正を反映したXML同士を組み合わせると、改番前の「第14条第3項第2号」が改番後の電波法から見つからない。日付指定版と令和7年法律第27号の公布文で、両法が同日に「第14条第2項第2号」に揃うことを確認した。拡張調査で本則の対象条項を確認できなかった90組は、すべて根拠資料と候補版のハッシュを結び付けた。施行期日政令本文と個別配信への適用は未検証。 [同日改正の原文](evidence/copyright-broadcast-area-renumbering.json) · [90組の照合台帳](evidence/history-source-expanded-final-nonpresent-review.json)

日本法令索引で、拡張調査の法令を特定できなかった668件と該当日までの版がなかった265件を照合した。146の法令番号に対応する933件のうち931件で書誌を特定した。e-Govで法令を特定できなかった668件は119版の原XMLから再照合した。238件には引用直後に「の規定による改正前の」などの時点を指定する表現があり、241件には書誌の題名直前に「旧」「廃止前の」があった。残る189件では認識対象の表現がなかった。書誌と文言の照合後も、引用時点の条文本文と個別の法的適用には確認が必要となる。`make history-source-expanded-ndl-context-audit` で照合を再現できる。 [933件の集計と668件の原文照合](evidence/history-source-expanded-unavailable-context.json)

書誌検索で法令番号が一致しなかった2件は、船舶構造規則第41条第1項の同一引用だった。同項は「限定近海船」を定義する船舶救命設備規則第1条の2第7項を引用し、公布番号の年を「昭和三十八年」と記載する。対象の原XML、日本法令索引、満載喫水線規則の同じ条項への引用はいずれも「昭和四十年」で一致した。取得可能な2014年から2025年の船舶構造規則4版で同じ不一致があり、第42条もこの定義を引き継ぐ。引用箇所の文字列と年の不一致をLeanで検査した。官報原文での初出と法的効果は未検証。 [4版・公布番号・定義](evidence/history-ship-citation-year.json) · [Lean証明](evidence/history-ship-citation-year-certificates.json)

2014年7月1日の官報号外第147号38–39頁を保存資料のダイジェストと照合した。国土交通省令第62号の附則第7条は船舶構造規則第55条だけを改めている。2014年以前の関連14日付について公開保存索引を調べ、刊行本文の該当箇所には到達できなかった。第41条の年号がいつ現在の表記になったかは未確定。 [官報の改文と保存資料](evidence/history-ship-gazette-scope.json)

拡張調査の項番号省略2,453引用を、767版の原XMLで照合した。時点指定を使える1,430組すべての本文を取得し、時点指定の範囲外を含めて666版を調べた。2,422件はXMLの号、9件は表の行で確認し、対象日が既知の版一覧より前の22件を保留した。照合した2,431件すべてで原XMLから証明を生成し、Lean trust 0で公理依存ゼロを確認した。APIの時点指定範囲より前の44引用には、未保存だった候補10版の版ID指定取得が必要だった。全10版の独立XML監査で差異がなく、その時点で全履歴台帳の未保存数は39,044版だった。`make history-source-new-unqualified-audit` は原文の照合とLean証明を再生する。 [拡張2,453件の結果](evidence/history-source-new-unqualified-census-summary.json) · [証明台帳](evidence/history-source-new-unqualified-certificates.json) · [追加取得の独立XML監査](evidence/history-source-new-unqualified-pre-api-xml-audit.json) · [履歴台帳](evidence/history-coverage-after-new-unqualified-pre-api.json)

その22件のうち2件は2016年6月19日付の漁業法第14条第9項の2版にあり、会社法第2条第5号の公開会社を同項の世帯数の算定から除外する。漁業法の両版で同じ文言を確認し、会社法の定義は引用日の前後に保存された旧e-Gov本文、公布文、後年のXMLで一致した。`make history-company-public-company-audit` で公理依存ゼロの1証明と原文を再検査する。個別事案への適用は未検証。 [原文と保存日の照合](evidence/history-company-public-company.json)

2015年5月29日付の日本政策金融公庫法第54条第1項が引用する信託法第3条第1号を照合した。信託法の公布文、2015年2月の保存された旧e-Gov、同年10月のXMLで第3条の全4単位が一致し、書誌に載る改正5件の改正指示も確認した。日本政策金融公庫法の原文は、契約先を特定の信託会社等に限定し、対象の信託・譲渡に係る回収業務の受託を求める。原文との対応を公理依存ゼロのLean証明3件で検査した。既知の版一覧より前の22件のうち、保存資料で確認したのは累計3件になった。 [原文と改正の照合](evidence/history-jfc-trust-method.json)

2016年4月1日付の2引用について、暴力団対策法第2条第6号の定義を、公布原文、3月27日と4月12日の旧e-Gov保存本文、6月1日付のe-Gov XMLで照合した。裁判外紛争解決手続利用促進法第7条第8号は離脱後5年未満も含む。刑事収容施設法第103条第2項第2号は現役の構成員であることを、改善更生や社会復帰への支障が認められる受刑者の指導で配慮すべき事情として掲げる。公布時の第82条から第103条への改番も確認した。空の保存先からの再取得、原文照合、変異試験4件、公理依存ゼロのLean証明3件が通過した。固定22件のうち照合済みは5件。残る17件と個別事案への適用は未検証。 [引用元・参照先の版と公布原文](evidence/history-membership-definition.json) · [証明台帳](evidence/history-membership-definition-certificates.json)

時点指定APIでHTMLしか返らなかった照会は、`asof` と `response_format` の順を入れ替えた公式URLでも取得できるようにした。拡張調査中の6照会で、元のURLが4回ずつHTMLを返した後に、順を入れ替えたURLから検査を通るXMLを取得した。保存本文のハッシュと実際に取得したURLを監査し、一致を失ったキャッシュから証拠を作れないことを変異テストで検査した。 [6照会とHTTP応答の記録](evidence/asof-alternate-transport-observations.json) · [取得と出典検査](jplaw/asof_probe.py) · [改変テスト](tests/test_pipeline.py)

この取得で再試行後も404004だった番号利用法の1版について、2026年4月1日と5月21日の時点指定APIが返した別候補には、地方税法の5引用が指す第2条第5項が存在した。別候補を版ID指定で取得し、独立構造監査で差異はなかった。404だった版の本文は未確認。 [公式応答と5引用](evidence/history-source-individual-number-availability.json) · [別候補のXML監査](evidence/individual-number-date-selected-xml-audit.json)

再試行後に残った住民基本台帳法の1版について、版IDを指定したXML・JSONはともに404004だった。同じ2026年4月1日と5月21日の時点指定APIが返した別の候補版には、地方税法の5引用が指す第33条が存在した。この候補版は版ID指定でも同じ原XMLを取得でき、独立構造監査で差異はなかった。404だった版の本文は未確認。 [公式応答と5引用](evidence/history-source-resident-register-availability.json) · [別候補版の取得記録](evidence/resident-register-date-selected-body.json) · [構造監査](evidence/resident-register-date-selected-xml-audit.json)

先行取得192版を版ID順に読み、本則の有効な引用外の先頭10万文で抽出部分を比較した。事前の法令番号検索を加えると、詳細な文法を適用する文は1,686文になり、該当する1,432引用の本文・文字位置・番号は旧方式と一致した。この部分の処理時間は3.247秒から0.207秒に短縮した。本文の展開と解析、候補版の照合はこの計測に含まない。 [先行取得記録](evidence/history-192-priority-batch.json) · [抽出処理](jplaw/history_crossrefs.py)

### 廃止・失効の境界と履歴一覧の施行ラベル

全9,585法令の履歴一覧には廃止・失効等を表す `Repeal` 版が612件ある。基準日には廃止・失効版が選択される一方、履歴一覧に `CurrentEnforced` と表示された旧版を持つ4省令を抽出した。4省令とも、e-Govの時点指定APIは境界前日に直前の施行版を返し、当日と基準日には廃止・失効版を返した。12応答のメタデータは履歴一覧と一致し、廃止・失効版XMLにも3〜18条の本則条項が存在した。従来の履歴本文候補だけだと、境界当日以降の8照会でAPIが返した版を候補に含めなかった。 [時点指定の実測と原XMLパス](evidence/history-cessation-boundaries.json)

明示番号による履歴参照では、本文候補と同日かそれより後の廃止日が照会日までに記録されている場合、`cessation-context-unresolved` を記録する。廃止日が不明な場合も、施行日の情報で後の事象と判別できないときは保留する。本文候補の構造上の対象位置、廃止等の種別、`remain_in_force` の値を保存する。個別事案への経過措置の適用は未検証。 [履歴参照の照合処理](jplaw/history_crossrefs.py)

追加取得の8法令各1版から抽出した404引用のうち、地方税法の2引用には「廃止前の簡易生命保険法」と「廃止前の農業機械化促進法」の指定があった。法令番号の直前の法令名を対象の履歴一覧に照合し、`pre-cessation-context-unresolved` に分類した。2引用の原文と文字位置を独立XML解析で確認した。残る402引用の結果は同一だった。この2引用が指す具体的な旧版と、経過措置の個別適用は未検証。 `JPLAW_INTEGRATION=1 python -m unittest discover -s tests -p test_history_cessation.py` で再検査できる。 [固定した8版](evidence/history-source-context-cohort.json) · [分類の比較と原文](evidence/history-source-context-audit.json)

8版の計測では、候補版の投影取得が60.695秒のうち50.594秒を占めた。本文が保存されている版IDを実行開始時に取得し、本文未保存の候補に対する投影キャッシュの検索を除いた。分類更新前の比較では404引用の結果が一致し、投影関数のキャッシュ未命中呼出しは416回から186回になった。並行実行下では総処理時間の改善を確認できなかった。 [呼出しの変更](jplaw/history_crossrefs.py)

地方税法第73条の4第1項第32号が参照する、廃止前の農業機械化促進法第16条第1項第1・3〜5号を原文で特定した。2018年4月1日の廃止版にも4号の本文が残っている。公布文から地方税法の改文を再現すると2018年の施行日版と2024年版に一致した。施行令第37条の9の5も同じ旧法の範囲を指定し、事務所用・宿舎用の不動産を除外する。施行令の3版を照合し、公理依存ゼロのLean証明6件を再検査した。政令の改正文原本と個々の取得事案への適用は未検証。 [本文・委任先・証明](evidence/agricultural-mechanization-repeal.json)

地方税法第34条第7項第1号ロの参照先である廃止直前の簡易生命保険法第3条を公布文から復元した。2007年の廃止版と2017〜2020年の4版の「政府保証」の本文は復元結果と一致した。整備法附則第2条は旧契約の定義に第3条を引用し、附則第16条第1項は施行前に効力を生じた旧契約のために存続する規定から第3条を除く。公理依存ゼロのLean証明3件で原文からの改文と経過措置の範囲を照合した。 `make history-pre-repeal-audit` で両方を再検査できる。 [復元本文と保存条件](evidence/postal-life-insurance-repeal.json) · [公布文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16320051021102.htm#DA01139)

固定走査で廃止前の法令を明示した106引用すべてについて、その原文を上記の二つの照合済み本文と比較した。54版の原XMLにある簡易生命保険法への54引用と農業機械化促進法への52引用は、対応する照合済み本文と一字ずつ一致した。 `make history-pre-repeal-coverage-audit` で、法令番号と「廃止前の」の原文位置を含めて再検査できる。照合版ごとの個別適用は未検証。 [全文一致と範囲](evidence/history-pre-repeal-coverage.json)

廃止・失効境界を要確認とした残る6引用は、原文で3箇所だった。4引用は地方税法第586条第2項第1号の5の同じ規定で、令和3年法律第19号の改正と2021年4月1日の時点指定XMLが後継法への差替えを示す。2引用は個人情報保護法の同じ旧版にあり、令和3年法律第37号と2022年4月1日の時点指定XMLで、統合後の定義と内部参照を確認した。旧法本文の未保存だった2版は版ID指定で取得し、独立XML監査で差異はなかった。 [6引用と改正文](evidence/history-source-cessation-cases.json) · [追加取得](evidence/history-source-cessation-bodies.json) · [構造監査](evidence/history-source-cessation-xml-audit.json)

この4省令のうち本文が未保存だった3省令の7版を版ID指定で取得した。独立XML解析で全7版に差異はなかった。給与法の時点別再現で保存した1版と合わせ、未保存は42,111版になった。再現は `python -m jplaw.history_text --replay-manifest evidence/history-cessation-predecessors.json --output data/history-cessation-replay.json` と `make history-cessation-audit`。 [取得記録](evidence/history-cessation-predecessors.json) · [独立XML監査](evidence/history-cessation-predecessors-audit.json) · [残件台帳のハッシュ](evidence/history-coverage-after-cessation.json)

## 追加履歴版の構造監査

取得記録にある172版すべてについて、展開したXMLのハッシュを検証し、本番パーサーと独立したExpatパーサーで照合した。XML要素1,659,368件、条項・構造ノード414,299件、文358,967件を確認し、要素数、パス、番号、削除・非表示・引用フラグおよび本文の差異は0件だった。取得ハッシュの改変を拒否するケースを含め、統合テスト16件が通過した。未取得の履歴版と、法的な参照先・適用範囲の検証はこの監査の範囲外。

再現は `python -m jplaw.history_audit --manifest evidence/history-compression.json --manifest evidence/history-compressed-expansion.json --manifest evidence/history-batch-001.json --manifest evidence/history-batch-002.json --output evidence/history-structure-audit.json`。 [監査結果](evidence/history-structure-audit.json)

## 履歴本文の明示的な自己参照

監査済みの172版の本則から、「この法律」「この政令」などに続く明示的な条項参照を抽出した。該当した28版から112件を得て、112件すべてで同じ版の本則に対象条項を確認した。独立した Expat パーサーでも引用位置と対象パスが一致した。省略された引用、附則、他の法令への引用、個別事案での適用は今回の指標に含まれない。統合テスト16件が通過した。

再現は `python -m jplaw.history_refs --manifest evidence/history-compression.json --manifest evidence/history-compressed-expansion.json --manifest evidence/history-batch-001.json --manifest evidence/history-batch-002.json --output evidence/historical-self-references.json`。

## 履歴本文の取得率と第3バッチ

基準の9,585法令すべてに履歴一覧があることを確認した。履歴一覧の54,429版のうち10,949版が基準索引にあり、268版が追加取得済み、43,212版が未取得。基準索引にのみ存在する6版は別に記録した。法令種別・履歴ステータス別の内訳を集計し、各内訳の合計が全体件数と一致した。第3バッチの96版は独立構造監査済みで差異は0件。Lean ビルドと統合テスト16件が通過した。

集計の再現は `python -m jplaw.history_coverage --output evidence/history-coverage.json`。集計は保存の有無を測る。構造の一致は別途 `python -m jplaw.history_audit --manifest evidence/history-batch-003.json --output evidence/history-batch-003-audit.json` で検証する。 [取得率](evidence/history-coverage.json) · [第3バッチの監査](evidence/history-batch-003-audit.json)

## 履歴版の日付を使った他法令参照の照合

追加取得した268版の本則から、法令番号と条が明記された他法令への参照2,607件を抽出した。引用元の版の施行日を検索時点に使うと、2,400件で参照先の版候補を得られた。同日に複数版がある参照を含むため、引用と候補版の組は2,814件となった。604組は対象条項が存在し、2,210組は参照先の版の本文が未取得だった。残る207件では、引用先法令や版が見つからないか、項や文脈の特定が必要だった。

条項が見つかった組から乱数種331で20件を無作為抽出し、独立 Expat 解析で引用位置と対象条項の XML パスが全件一致した。統合テスト16件が通過した。検索時点は引用元の版の施行日であり、事案の日付や経過措置を反映した適用日とは別である。本文未取得の候補を今後の取得対象として識別できる。

再現は `python -m jplaw.history_crossrefs --manifest evidence/history-compression.json --manifest evidence/history-compressed-expansion.json --manifest evidence/history-batch-001.json --manifest evidence/history-batch-002.json --manifest evidence/history-batch-003.json --output evidence/historical-cross-references.json`。 [照合結果](evidence/historical-cross-references.json) · [標本検査](evidence/historical-cross-reference-audit.json)

## 引用頻度を使った履歴本文の優先取得

他法令参照で本文未取得だった候補1,040版を、引用件数の多い順、同数なら版ID順に並べ、上位24版をすべて取得した。独立構造監査で差異は0件。前回と同一の2,607引用・2,814候補組を再照合し、候補版を固定した比較で、本文未取得だった283組の対象条項を確認できた。少なくとも一つの候補版で対象条項を確認できる引用は257件増加した。既存の候補と引用元の版は比較中に変更していない。法的適用は未検証。統合テスト18件が通過した。

取得は `python -m jplaw.history_text --all --batch-size 24 --citation-report evidence/historical-cross-references.json --output evidence/history-citation-priority-batch.json`。比較は前回と同じ五つの取得記録を指定して `jplaw.history_crossrefs` を再実行し、`--baseline evidence/historical-cross-references.json` を付ける。 [取得記録](evidence/history-citation-priority-batch.json) · [比較結果](evidence/history-citation-priority-evaluation.json)

## 同日施行の候補を時点指定APIと照合

複数版候補のある他法令参照を参照先法令と日付の組で集約した。APIの下限日以降の185組から、乱数種424で32組を選んだ。該当する49引用すべてで、時点指定APIが返した版が履歴候補に含まれ、その本文に対象条項が存在した。うち42引用では、選ばれた版の本文がローカルで未取得だった。保存したAPI応答のハッシュと、49件の条項パス・番号・有効フラグを独立Expatパーサーで検証した。これは標本の結果であり、候補版が複数ある全引用の成績や経過措置の適用を示すものではない。

実行時に分割HTTP応答が途中で途切れたため、未完了の応答を公開せずに再試行するよう取得処理を修正した。再試行テストを含む19件が通過した。再現は前回の優先取得後レポートを入力とし、`python -m jplaw.crossref_asof --report data/historical-cross-references-after-priority.json --output evidence/historical-crossrefs-asof-sample.json`。 [照合結果](evidence/historical-crossrefs-asof-sample.json)

## 同日施行候補の時点指定API全件照合

前回の履歴参照レポートにおいて候補版が複数ある248引用のうち、APIが対応する2017年4月1日以降の246引用をすべて照合した。185組の法令・日付についてAPI取得が成功し、246引用すべてでAPIが返した版が履歴候補に含まれ、対象条項が存在した。160引用は照会前に選択版の本文がローカルで未取得だった。残る2引用はAPIの対応下限前。独立監査で185応答のハッシュ、246引用の文字位置、246対象パスがすべて一致した。隠し要素と表内の同番号を除外するテストも追加し、統合テスト20件が通過した。対象は今回のレポートの候補複数ケースに限る。

再現は前回の優先取得後レポートに対し、`python -m jplaw.crossref_asof --sample-size 185 --report data/historical-cross-references-after-priority.json --output evidence/historical-crossrefs-asof-full.json`、続いて `python -m jplaw.crossref_asof_audit --report evidence/historical-crossrefs-asof-full.json --output evidence/historical-crossrefs-asof-full-audit.json`。 [照合結果](evidence/historical-crossrefs-asof-full.json) · [独立監査](evidence/historical-crossrefs-asof-full-audit.json)

## 時点指定で確認した246引用の Lean 証明書

時点指定 API で対象条項を確認した246引用について、応答版が記録済み候補に含まれ、引用の条・項・号が XML から独立に復元した番号と一致し、参照先に削除・非表示・引用の各フラグがないことを Lean で検証した。証明書の生成前に Expat で全件の原文と対象パスを確認する。各証明は引用元・参照先の版、パス、原文ハッシュに対応する。番号、候補版、有効フラグを変えた変異は Lean が拒否した。証明の対象は記録した版と XML の構造であり、経過措置を含む法的適用は別途検証が必要。

独立した再検査は `JPLAW_INTEGRATION=1 make check`。再生成は、優先取得後の比較用レポートの元JSONを使って `python -m jplaw.crossref_proof --report evidence/historical-crossrefs-asof-full.json --baseline data/historical-cross-references-after-priority.json --lean-output evidence/cases/HistoricalCitationTargets.lean --output evidence/historical-crossrefs-certificates.json`。 [証明書](evidence/cases/HistoricalCitationTargets.lean) · [原文対応](evidence/historical-crossrefs-certificates.json)

証明書の再検査を含む統合テスト22件が通過した。

## 履歴から一意に選ばれる版の標本評価

時点指定 API に対応する単一候補1,768組から、乱数種781で64組を抽出した。API が返した版は84引用すべてで履歴上の唯一の候補と一致し、対象条項が存在した。うち58引用は照会前に該当版の本文がローカルで未取得だった。下限より前の31引用と、標本外の組はこの評価に含まれない。64応答と84引用・対象パスの独立監査、および84件の Lean 証明書の再検査が通過した。テストは23件。個別事案への適用は未検証。

再現は `python -m jplaw.crossref_asof --edition-count single --sample-size 64 --seed 781 --report data/historical-cross-references-after-priority.json --output evidence/historical-crossrefs-asof-single-sample.json`。監査と証明生成は同じ標本レポートを `jplaw.crossref_asof_audit` と `jplaw.crossref_proof` に渡す。 [標本](evidence/historical-crossrefs-asof-single-sample.json) · [監査](evidence/historical-crossrefs-asof-single-audit.json) · [証明書](evidence/cases/HistoricalSingleCandidateTargets.lean)

## 時点指定APIの対応開始日より前の参照

2017年4月1日より前の33引用に対応する候補本文を版IDで直接照会した。未取得だった本文のうち20版を新規取得し、残りは前回のレポート作成後に既に保存されていた。全35候補組で対象条項を確認し、従来未確認だった25組を解消した。新規取得20版の独立構造監査で差異は0件。2引用には依然として複数の候補版がある。APIによる時点別の版選定と、個別事案への経過措置の適用は未確認。

追加取得した本文だけを対象に、既存レポートの候補と引用を維持して再照合する `history_target_refresh` を実装した。本番・独立パーサーで対象パスを比較する。既存レポート全体にも適用し、未取得だった55組で対象条項を確認した。今回の全体再照合は約1.1秒。対象更新の再現は `python -m jplaw.history_target_refresh --report data/historical-cross-references-after-priority.json --before 2017-04-01 --output evidence/historical-crossrefs-before-asof-floor.json`。`--queue-only` は選定した引用を取得用レポートとして保存する。 [対応開始日前の照合](evidence/historical-crossrefs-before-asof-floor.json) · [全体の再照合結果](evidence/history-target-refresh-summary.json)

Lean 証明書の再検査を含む統合テスト24件が通過した。

## 未確認の引用を優先した取得

既に対象条項を確認できている引用は優先度の計算から外し、候補版を追加するたびに、他の候補版と重なる未確認引用を差し引く。32版の取得枠では、この方法が未確認209引用を含む版を選び、延べ引用件数順は199引用を含む版を選ぶと推計した。両方式で30版が共通。今回取得した32版はすべて取得・構造監査に成功し、新たに209引用で少なくとも一つの候補版に対象条項を確認した。延べ引用件数順の199件は取得前に算出した見込み値で、別バッチの実測値ではない。

再現は保存した取得前レポートを用いて `python -m jplaw.history_text --all --citation-report data/historical-crossrefs-before-first-confirmation.json --prioritize-unconfirmed --batch-size 32 --output evidence/history-first-confirmation-batch.json`。取得後に同じレポートを `jplaw.history_target_refresh` に渡して比較する。 [比較結果](evidence/history-first-confirmation-evaluation.json) · [独立構造監査](evidence/history-first-confirmation-audit.json)

Lean 証明書の再検査を含む統合テスト25件が通過した。

## 令和3年法律第24号の施行日と政令の資料照合

国立国会図書館「日本法令索引」で、令和3年12月17日政令第332号「民法等の一部を改正する法律の施行期日を定める政令」の書誌を取得した。同名の政令が複数あるため、法令名と法令番号を別々に保持する。取得した書誌には政令本文がなく、e-Gov の本文取得も HTTP 404 だった。したがって、この書誌だけで附則第2条の施行期日を確定したとは扱わない。 [日本法令索引](https://hourei.ndl.go.jp/#/detail?lawId=0000156559)

e-Gov の民法沿革で令和3年法律第24号に対応する2021年4月28日版と2023年4月1日版を直接比較した。2021年4月28日版と直前の2022年12月16日版には旧第918条第2項があり、新第897条の2はない。2023年4月1日版では関係が逆転し、同日施行の別改正を含む版も同じだった。四版・二条項の8件すべてを独立Expatで照合した。2023年4月1日は本文の切替えを確認した日付とし、政令本文で確認済みの施行日とは区別する。Leanモデルの施行日は引き続き入力とする。 [根拠の対応](evidence/civil-commencement-source-trace.json)

再現は `jplaw.history_lookup` に民法の法令IDと `--article 918 --paragraph 2` または `--article 897_2` を指定し、根拠の対応にある四つの版IDを `--revision` で指定する。

## 保存処分と保存処分の請求を区別した経過措置モデル

令和3年法律第24号附則第2条の第1項を Lean モデルに追加した。旧民法第918条第2項に基づくと特定済みの保存処分を入力とし、施行日前に行われた処分が施行日以後に新法上の処分とみなされる条件を証明した。第2項の請求とは結果型を分け、同日前に審判が確定した請求を除外しても、条件を満たす既発の処分は第1項の対象になり得ることを別の定理で確認した。

四つの定理と11の境界例を trust 0 で再検査した。定理の公理依存は Lean 標準の `propext` のみ。第1項・第2項の両方で、根拠となる原文区間とモデルのハッシュを照合した。個々の処分が引用条項や準用条項に基づくかどうかは、モデルへの入力として残る。 [第1項の原文対応](evidence/civil-disposition-model-binding.json) · [第2項の原文対応](evidence/civil-transition-model-binding.json)

原文との対応を独立に照合し、統合テスト25件が通過した。

## 保存処分の経過措置で列挙された準用経路

2023年3月31日の e-Gov 民法本文から、旧第918条第2項、第926条第2項、第936条第3項、第940条第2項の原文を版IDとXMLパスで確認した。令和3年法律第24号附則第2条第1項の括弧書きが挙げる、直接適用、第926条第2項を経由、第936条第3項から第926条第2項を経由、第940条第2項を経由、の四経路をモデル化した。「次項において同じ」に従い、第2項にも同じ経路の照合器を使う。

Lean の二つの追加定理は公理依存なし。四経路のほか、第936条第3項から第926条を飛ばした経路と、根拠が不明な状態を含む六例を検査した。モデルは確認済みの経路を入力とし、何が実際に準用されるかという事案の事実認定は行わない。原文と経路の対応付けは手作業であり、法律専門家による独立レビューは未了。

原文は `python -m jplaw.basis_binding evidence/civil-former-basis-binding.json` で監査できる。取得時の応答ハッシュ、条項番号、XMLパス、文言を照合し、モデルのハッシュも確認する。 [旧法の根拠資料](evidence/civil-former-basis-binding.json)

Lean の境界例と統合テスト25件が通過した。

## 相続財産の管理人を清算人とみなす経過措置

令和3年法律第24号附則第4条第1項を Lean モデルに追加した。旧民法第936条第1項に基づく施行日前の選任を確認できると、施行日以後に同じ人物を新民法第936条第1項の清算人とみなす。選任の根拠が異なる場合と、根拠・日時が分からない場合は区別する。旧版と新版の同一条項は、それぞれ「相続財産の管理人」と「相続財産の清算人」と記載していた。

旧版・新版の第936条第1項、附則第4条第1項、Lean モデルをハッシュと原文区間で結び付けた。二つの定理と六つの境界例を trust 0 で検査し、公理依存は標準の `propext` のみ。附則第4条の他の項、選任の取消し、事実認定はこのモデルの対象外。 [旧版・新版](evidence/civil-estate-role-editions.json) · [経過措置の原文](evidence/civil-estate-role-supplement.json)

ハッシュ・原文監査と統合テスト25件が通過した。

## 適用条項が限定された清算人のみなし

附則第4条第2項を Lean モデルに追加した。旧第952条第1項による施行日前の選任を入力とし、新第940条第1項または第953条から第956条までを適用する場合に、同じ人物を清算人とみなすことを証明した。第940条第2項や第957条では第2項の対象外となる。どの規定を適用するか分からない場合は証拠不足として扱う。

e-Gov の旧版・新版について、選任根拠と適用対象を含む9箇所を独立パーサーで照合し、附則第4条第2項の原文とモデルをハッシュで結び付けた。二つの追加定理と八つの境界例を trust 0 で検査した。附則第4条第3項以降の経過措置、個別の選任や適用規定の事実認定は引き続き範囲外。 [根拠法令](evidence/civil-estate-role-editions.json) · [適用範囲の原文](evidence/civil-estate-role-limited-supplement.json)

Lean の境界例と統合テスト25件が通過した。

## 相続財産の清算に関する附則第4条の第3項から第5項

第3項では、旧民法第952条第1項による選任請求について、第2条第2項と同じ確定審判の境界を再利用した。第4項では、施行日前に同条に基づく選任が行われた事案について、公告、弁済、換価、責任、権利など原文が列挙する九事項で従前の扱いを返す。第5項の特別縁故者への分与は、新第958条の2第2項にかかわらず従前の扱いを返す別の結果とした。対象事項が分からない場合と列挙外の場合は区別する。

附則第4条の全五項と、参照される新民法第958条の2第2項を、版ID・本文ハッシュ・XMLパスでモデルと照合した。三つの追加定理と十の追加例を trust 0 で再検査した。モデルは各事案が列挙された事項に当たるかどうかを入力とする。「従前の例」の内容、他の附則との優先関係、実務・判例に基づく個別事案の判断は未検証。 [Leanモデル](JPVerify/CivilEstateRole.lean) · [第3項](evidence/civil-estate-role-paragraph-3.json) · [第4項](evidence/civil-estate-role-paragraph-4.json) · [第5項](evidence/civil-estate-role-paragraph-5.json)

原文監査と統合テスト25件が通過した。

## 「従前の例」の根拠候補と準用の明示的な除外

改正前の民法本文を照合し、附則第4条第4項の九事項と第5項の特別縁故者への分与について、旧法上の根拠候補21条項を対応付けた。29文の位置と原文を独立パーサーで確認した。第4項の公告・弁済・換価などには旧第957条第2項による準用があり、第5項の分与には旧第958条の3が関係する。ただし各事項と旧法の対応付けは手作業で、旧法の規定や適用事例を網羅した結論ではない。

旧第957条第2項の準用範囲を Lean に記述した。旧第932条の本文が範囲に含まれ、鑑定額の弁済で競売を止めることを定めた同条ただし書は明示的に除外されることを証明した。二つの定理と七つの境界例を trust 0 で検査した。準用範囲を示す証明であり、個々の引用が現実の事案に適用されるかは別に検証する必要がある。 [旧法の対応表と原文](evidence/civil-estate-former-treatment.json)

原文監査と統合テスト25件が通過した。

## 履歴128版の追加取得と参照照合の再現

本文が確認できていない引用を優先し、e-Govから128版を追加取得した。原文118,420,996バイトを可逆圧縮し、独立パーサーで1,006,127要素、245,254条項・構造ノード、227,612文を照合した。差異は0件。履歴一覧54,429版の内訳は基準索引10,949版、追加保存472版、未取得43,008版。 [取得記録](evidence/history-128-next-batch.json) · [構造監査](evidence/history-128-next-batch-audit.json) · [履歴本文の取得率](evidence/history-coverage.json)

既存の2,400引用を同じ候補版の集合で再照合し、469引用で新たに候補版の対象条項を確認した。前回の状態との比較では候補組の本文未取得が1,663組から1,194組に減った。公開済みの最初の参照レポートを起点に今回の128版だけを追加しても同じ469引用が確認でき、引用元109版の原文から469の引用位置と文言を独立に照合した。別途、128版を引用元として走査し、対象の形式に合う他法令参照2,162件を抽出した。1,932件は候補版があり、直接照合で対象条項を確認した候補は923組、本文未取得は1,404組。残る230引用は項の文脈、法令・版、または適用文脈の特定が必要。引用の法的適用と抽出の適合率・再現率は未検証で、追加469件のLean証明書は未発行。 [今回確認した参照](evidence/history-128-target-changes.json)

同じ2,400引用を対象としたローカル測定では、版ごとに処理することで独立XML解析が319回から128回、独立条項検索が469回から184回に減った。変更前29.13秒、変更後10.59秒で、結果は全件一致した。取得記録を指定した再実行では保存済みの別の版を参照しない。記録にある本文が欠けている場合やハッシュが違う場合は失敗する。

空の履歴本文キャッシュからe-Govに再照会したところ、128版すべてで取得時と同じ本文ハッシュを得た。Leanの既発行証明書の再検査を含め、統合テスト28件が通過した。

再現には基準索引とe-Govの履歴一覧を準備し、引用元268版と今回の参照先128版を取得記録から復元する。出力先は作業用ディレクトリに置く。

```sh
python -m jplaw.history_text \
  --replay-manifest evidence/history-compression.json \
  --replay-manifest evidence/history-compressed-expansion.json \
  --replay-manifest evidence/history-batch-001.json \
  --replay-manifest evidence/history-batch-002.json \
  --replay-manifest evidence/history-batch-003.json \
  --replay-manifest evidence/history-128-next-batch.json \
  --output data/history-128-repro-acquisition.json
python -m jplaw.history_audit --manifest evidence/history-128-next-batch.json \
  --output data/history-128-repro-audit.json
python -m jplaw.history_target_refresh --report evidence/historical-cross-references.json \
  --manifest evidence/history-128-next-batch.json --verify-source-spans --changes-only \
  --output data/history-128-repro-targets.json
cmp evidence/history-128-target-changes.json data/history-128-repro-targets.json
```

次の受入項目は、今回の469件について、時点指定APIによる版選定とは区別した候補版の存在証明書を生成し、すべてを trust 0 で再検査すること。引用元の文字位置、本文ハッシュ、対象版のIDまたは条項番号を変えた場合に証明書生成・検査が拒否することも確認する。

## 履歴候補版の対象条項を示す469件のLean証明書

引用元109版と参照先128版を使い、追加で確認した469組すべての証明書を生成した。各定理は記録された候補集合に版IDが含まれ、XMLから復元した条・項・号が引用の番号と一致し、対象に削除・非表示・改正文中の引用のフラグがないことを示す。Lean 4.19.0で trust 0、全469件の公理依存はゼロ。うち22件は先行の時点指定APIの証明書と同じ引用元・参照先の組で、候補版の取得根拠を区別して保持する。 [Lean証明書](evidence/cases/HistoricalCandidateTargets.lean) · [原文との対応](evidence/history-128-candidate-certificates.json)

検査は固定の取得記録と本文ハッシュで対象を復元し、独立Expatパーサーで引用元の文字位置と対象パスを照合する。引用元の正規化番号は既存の引用文法でも再抽出する。版候補の選定は履歴参照レポートを前提とする。経過措置を考慮した法的適用、引用文法の全集合での正確性、候補が複数ある場合の法的な選択は引き続き未検証。

引用元の文字位置・本文ハッシュ・正規化番号、参照先の版ID・本文ハッシュ・XMLパス、証明対象の記録欠落を変えたテストで生成が拒否された。Leanの証明項に異なる版ID・条番号・非表示フラグを与えた場合も拒否された。前節の手順で本文を復元した後、`make history-candidate-audit` で証明書と根拠の対応を再構築し、公開済み成果物とバイト単位で照合してからLeanで再検査できる。

再検査は約36秒、子プロセスの最大RSSは316,884 KiBだった。先行の証明書も再生成して公開済みファイルとの完全一致を確認し、3モジュールを同時にインポートできた。統合テスト29件が通過した。

## 履歴版で確認した469引用の時点指定APIによる全件照合

引用元の版の施行日を検索日に使い、469引用を参照先法令・日付の378組に集約した。照会は全組成功し、全469引用でe-Gov APIが返した版IDが履歴候補に含まれ、XMLに対象条項が存在した。435引用は既存の候補本文と応答全体のSHA-256が一致し、34引用は前回の保存記録で本文未確認だった別の候補版が返った。独立Expatで378応答、469引用の文言と位置、469対象パスを照合し、差異は0件だった。 [全件結果](evidence/history-128-asof-census.json) · [独立監査](evidence/history-128-asof-census-audit.json)

別の候補版が返った34引用は、すべて先行の時点指定評価にも存在していた。今回の469引用との対応を追跡できるよう、この34組の証明書を生成し直した。Lean 4.19.0、trust 0、全定理の公理依存はゼロ。APIが返した版と引用番号のXML上の一致が検証対象であり、観測日より前の事実に対する経過措置や個別事案の法的適用は未検証。 [証明書](evidence/cases/HistoricalAsOfRecoveredTargets.lean) · [原文対応](evidence/history-128-asof-recovered-certificates.json)

再現には前節の履歴本文を復元して次を実行する。時点指定の応答が保存済みであれば `--offline` でネットワークなしの再検査ができる。照会が失敗した場合も取得済みの本文が残る。全件照会の再実行は未取得の応答だけを取得し、失敗した組を出力して終了コードで知らせる。

```sh
python -m jplaw.crossref_asof --report evidence/history-128-target-changes.json \
  --edition-count any --all-groups --output data/history-128-asof-census.json
cmp evidence/history-128-asof-census.json data/history-128-asof-census.json
python -m jplaw.crossref_asof_audit --report data/history-128-asof-census.json \
  --baseline evidence/history-128-target-changes.json --output data/history-128-asof-census-audit.json
python -m jplaw.crossref_proof --recovered-only --report data/history-128-asof-census.json \
  --baseline evidence/history-128-target-changes.json --lean-output data/HistoricalAsOfRecoveredTargets.lean \
  --output data/history-128-asof-recovered-certificates.json
cmp evidence/cases/HistoricalAsOfRecoveredTargets.lean data/HistoricalAsOfRecoveredTargets.lean
cmp evidence/history-128-asof-recovered-certificates.json data/history-128-asof-recovered-certificates.json
```

保存済み応答で全件結果を再現し、34件の証明書と原文対応も再生成して公開ファイルとの完全一致を確認した。照合結果の欠落、誤った候補判定、版ID・条項パス・有効状態の改変を拒否し、統合テスト32件が通過した。

## 先行の履歴参照2,607件に対する時点指定APIの検証範囲

268履歴版から抽出した先行データの2,607引用のうち、版候補があり時点指定APIの対象日付を満たす2,367引用を全件照会した。参照先107法令・68日付の1,953組を照会し、全2,367引用でAPIの版IDが候補に含まれ、対象条項のXMLパスを確認した。内訳は単一候補2,121引用、複数候補246引用。元の比較レポートでは、APIが選んだ版の本文は1,853件で未確認だった。この数は元レポート作成時点の本文確認状況を示す。 [照会と照合結果](evidence/historical-crossrefs-asof-census.json)

初回に9照会の応答がDTD検査で拒否された。再照会で9組すべてのXMLを取得し、それらに対応する12引用も照合できた。保存済み応答から全件再計算し、初回成功の1,944組と先行の469引用の照会版・ハッシュが一致した。初回は約5分52秒、ネットワークなしの再計算は約2分16秒。1,953応答の原文は合計1,583,250,228バイトで、異なるSHA-256は984件だった。 [再取得記録](evidence/historical-crossrefs-asof-recovery.json)

独立Expat監査で1,953応答、2,367引用の原文と位置、2,367の対象パスを確認し、差異は0件だった。保存済み123法令のe-Gov履歴カタログから、引用元181版の施行日と全1,953組の候補版を再検証した。履歴一覧との照合を含む監査は約88秒、最大RSSは145,604 KiBだった。統合テスト33件が通過し、候補版や引用元の版を変えると履歴照合が拒否されることを確認した。 [監査結果](evidence/historical-crossrefs-asof-census-audit.json)

既存の本文ハッシュと比較できた514引用は、284件で応答全体のハッシュが一致した。ハッシュが異なる230引用はすべて一括取得XMLとの比較で、該当する46版について、Expatで復元した要素種別別件数、索引対象ノードのパス・番号・フラグ、および文のパスと抽出文字列が一致した。 [一括取得版とAPI版の照合](evidence/historical-crossrefs-asof-bulk-comparison.json)

APIの対応開始日より前の33引用は版IDによる直接取得の対象とした。残り207引用は、項の文脈134件、版候補の未特定61件、法令の未特定6件、適用文脈の特定が必要な6件。今回の測定はこの入力集合に対する全件照合であり、全国の法令の引用抽出精度や個別事案への法的適用は未検証。

```sh
python -m jplaw.crossref_asof --report evidence/historical-cross-references.json \
  --edition-count any --all-groups --output data/historical-crossrefs-asof-census.json
cmp evidence/historical-crossrefs-asof-census.json data/historical-crossrefs-asof-census.json
python -m jplaw.crossref_asof_audit --report data/historical-crossrefs-asof-census.json \
  --baseline evidence/historical-cross-references.json --verify-history-catalogs \
  --output data/historical-crossrefs-asof-census-audit.json
cmp evidence/historical-crossrefs-asof-census-audit.json data/historical-crossrefs-asof-census-audit.json
```

## 項を明記しない条・号参照134件の再照合

従来 `paragraph-context-unresolved` だった134引用について、引用元88版の原文、文字位置、法令番号・条番号・号番号を保存済みXMLから再検査した。引用表記は8種類。参照先112組のうち、105組は時点指定APIが返した履歴候補版、2組は時点指定APIの対応開始日前に履歴一覧から一意に選んだ版IDの原文を使った。残る5件は引用日の版が保存済みの公式履歴一覧にない。内訳は民事執行法3件、不動産登記法1件、国税通則法1件。 [照合結果](evidence/historical-unqualified-items.json) · [開始日前の取得記録](evidence/historical-unqualified-items-pre-api-manifest.json)

101引用では、一意の条、直接の第1項だけを持つ構造、一意に該当する `Item` ノードを確認した。民事訴訟法第5条第4号への28引用では、同条の直接の第1項の本文が「次の各号に掲げる」と記載し、続く表の左端列が「一」から「十五」までの番号を持つことを確認した。「四」の原文、表の行と見出し文のXMLパスを保存した。旧版の表では、親の号に続く「イ」「ロ」等の枝番を一連の号番号から除いた。番号の欠落や重複、別の直接項、非表示の見出しを認めず、XML構文木とExpatの文・パスを照合する。 [e-Gov掲載の民事訴訟法](https://laws.e-gov.go.jp/law/408AC0000000109)

129件のLean証明書は、版が履歴候補に含まれることと、照合済みのXMLにおける一意の条・直接項を共通に検証する。`Item` と表の行には別型の述語を使い、表では抽出された番号列の連続性と指定された行の所属を検証する。本文の見出しから号の候補を抽出する規則と日本語番号の正規化は、XML照合側の前提として記録した。経過措置を含む個別事案への法的適用は未検証。 [Lean証明書](evidence/cases/HistoricalUnqualifiedItems.lean) · [証明書と原文の対応](evidence/historical-unqualified-items-certificates.json)

前節までの手順で引用元の履歴本文を復元したうえで、開始日前2版の本文も取得記録から復元する。手元に時点指定APIの応答があれば、照合コマンドに `--offline` を加えられる。再検査コマンドは保存済みXMLから証明書と原文対応を再構築し、公開ファイルとの一致を確認してからLeanカーネルで再検査する。

```sh
python -m jplaw.history_text \
  --replay-manifest evidence/historical-unqualified-items-pre-api-manifest.json \
  --output data/historical-unqualified-items-replay-manifest.json
python -m jplaw.history_unqualified_items \
  --baseline evidence/historical-cross-references.json \
  --pre-api-manifest evidence/historical-unqualified-items-pre-api-manifest.json \
  --output data/historical-unqualified-items-replay.json
cmp evidence/historical-unqualified-items.json data/historical-unqualified-items-replay.json
make history-unqualified-item-audit
```

全129件をLean 4.19.0のtrust 0で再検査し、公理依存はゼロだった。表の番号・対象条番号の改変、項や見出しの非表示、別の直接項の追加を使った変異試験を含め、統合テスト36件が通過した。先行469引用の時点指定API照合も、保存済み応答から再生成した結果が公開済みファイルとバイト単位で一致した。

## 版候補が得られなかった61引用と廃止法令への参照

前回の `edition-unavailable` 61引用は、引用元21版、参照先38法令、日付と法令の組で57件だった。57組すべてで、時点指定本文APIがHTTP 400・エラー `400044` を返した。同日までの施行日で絞った法令履歴一覧は、57組すべてでHTTP 200・空の履歴配列を返した。保存済みの公式履歴一覧から抽出した日付付き施行済み版は、各組とも照会日より後だった。Lean 4.19.0のtrust 0で57証明書を再検査し、公理依存はゼロ。証明の対象は保存済みの一覧とAPI応答に基づく取得範囲の判定であり、官報など他資料に当時の本文が存在するかは別途確認が必要。 [e-Gov調査記録](evidence/historical-egov-edition-gaps.json) · [Lean証明書](evidence/cases/HistoricalEditionGaps.lean)

国立国会図書館の日本法令索引で、上記61引用と従来 `law-unavailable` だった6引用、計67引用の法令を特定した。引用元23版の原文と文字位置を再照合した。59引用は同じe-Gov法令IDへのリンクで照合し、リンクのID表記が異なる2引用は法令番号・公布日・題名で照合した。残る6引用は、公布表記を使って3省令に対応付けた。61引用すべてで照会日以前に公布された改正等の記録があり、制定時本文だけで照会日の版を決める根拠は得られていない。日本法令索引の改正記録は公布や立法関係を示す目録であり、条項ごとの施行日は別資料を要する。 [日本法令索引の照合記録](evidence/historical-ndl-index-gaps.json)

従来法令未特定だった6引用は、明治27年大蔵省令第2号の2005年版と2019年版に繰り返し現れる3箇所だった。e-Govの現行版 `127M10000040002_20190701_501M60000040005` にも、同省令第5条の預金取扱規程第9条・供託物取扱規程第9条への参照と、第6条の保管物取扱規程第12条への参照が残る。官報原画像で、後続の3省令が当該規程を廃止し、施行日を大正11年4月1日と定めた附則を確認した。隣接する経過規定があるため、調査結果は旧法令参照のレビュー候補として記録する。旧第9条・第12条の本文と、現行規定が個々の手続に及ぼす効力は未検証。 [参照候補と原文](evidence/historical-repeal-reference-candidates.json) · [官報原画像の出典と確認箇所](research/official-gazette-1922-repeals.json)

```sh
python -m jplaw.history_gap_audit --baseline evidence/historical-cross-references.json \
  --output data/historical-egov-edition-gaps.json --lean-output data/HistoricalEditionGaps.lean \
  --proof-manifest data/historical-egov-edition-gaps-certificates.json
cmp evidence/historical-egov-edition-gaps.json data/historical-egov-edition-gaps.json
make history-gap-audit
python -m jplaw.ndl_history --baseline evidence/historical-cross-references.json \
  --output data/historical-ndl-index-gaps.json
cmp evidence/historical-ndl-index-gaps.json data/historical-ndl-index-gaps.json
python -m jplaw.historical_repeal_refs --ndl-report data/historical-ndl-index-gaps.json \
  --output data/historical-repeal-reference-candidates.json
cmp evidence/historical-repeal-reference-candidates.json data/historical-repeal-reference-candidates.json
```

`--offline` を指定すると、保存した応答だけを使う。官報画像の確認は目視で行い、画像URL、SHA-256、画像内の座標を別記録に保存した。

API応答の改変、照会日と一致する版、空でないフィルタ済み履歴を使った変異試験を含め、統合テスト40件が通過した。e-Govの欠落範囲とLean証明書の再検査は約4秒、日本法令索引の照合と現行版の参照候補は保存済み応答から再生成し、公開済みファイルとバイト単位で一致した。

## 現行省令から参照される明治期3省令の官報本文

現行版 `127M10000040002_20190701_501M60000040005` の第5条・第6条をExpatで抽出した。両条の7参照を、制定時官報の預金取扱規程第9条、保管物取扱規程第10条・第12条・第15条、供託物取扱規程第9条・第13条に対応付けた。法令番号の明示が3箇所、前出の年を継承する「同年」が1箇所、直前の参照の法令番号を継承するものが3箇所。省略形の4箇所は引用元の版・文・前後の文字列を固定して照合した。官報画像7点のSHA-256、紙面番号、対象箇所の座標、引用元XMLの版・パス・文字位置を保存した。 [照合結果](evidence/historical-gazette-citations.json) · [転記と官報画像の出典](research/official-gazette-cited-provisions.json)

大正11年大蔵省令第6号第34条には、施行前に金庫から交付された預金通帳を新令による預金部預金帳とみなす規定がある。同年第5号第23条の寄託金のみなし規定と、第24条第1項の本文・但書の3文は、官報の転記を限定した字形置換で正規化するとe-Gov本文と一致した。第24条の本文が従前の規定によるとする範囲は、対象の保管金について列挙された事項に関する通知の手続であり、金庫で領収証書を発行した場合の但書がある。同年司法省令第2号は官報の附則に施行日と廃止対象を記載している。委任元や関連法令を含む経過規定の網羅性、差押え事案への第5条・第6条の適用、各参照について法的に適用される版は未検証。 [後継省令の官報出典](research/official-gazette-1922-repeals.json) · [保管金取扱規程](https://laws.e-gov.go.jp/law/211M10000040005)

7件のLean証明は、e-Govの引用周辺と官報から転記した抜粋に共通の用語が含まれることを、3字の置換（收→収、證→証、拂→払）と文字列の分解によって示す。官報は目視で転記し、独立の法務レビューを経ていない。法令番号を省略した参照の結び付けは監査入力の判断として明示した。いずれの参照も法的欠陥として確定していない。 [Lean証明書](evidence/cases/ArchivalCitationCertificates.lean) · [証明と引用箇所の対応](evidence/historical-gazette-certificates.json)

再検査は `make archival-citation-audit`。未保存の官報とXMLは記載した公的URLから取得し、SHA-256を検査する。上流の本文が更新された場合に同じ検査を行うには、照合時に保存したハッシュ一致の原本が必要。完全にオフラインで再検査する場合はMakefile記載のコマンドに `--offline` を付ける。

空の保存先で官報7画像とe-Gov XML 2応答を取得し、公開した照合結果・Leanソース・証明対応表のバイト一致を確認した。取得と証明再検査は約13.1秒、既取得原本を使う再検査は約1.8秒。Lean 4.19.0のtrust 0で7件すべて公理依存ゼロ。画像バイト、引用位置、省略形の先行参照、経過規定のXML位置、証明命題中の用語の変異を拒否した。統合テスト44件が通過した。

## 制定法律の所在調査と信書便法第2条の復元

e-Govで照会日の版が得られなかった61引用を、21の引用元XML版で再照合した。参照先38法令のうち、30法令は衆議院の制定法律HTMLを取得し、14法令は国立国会図書館の官報マニフェストで日本法令索引が指す画像の位置を確認した。両方に該当する7法令を含め、制定時の資料を確認できたのは37法令。船舶安全法施行規則（昭和38年運輸省令第41号）は、この索引のリンクからは制定時の資料に到達できなかった。衆議院HTMLのうち19件は今回の抽出器で利用できるアンカー付き段落を持たない。照会期限までの目録上の改正等は延べ3,242件あり、同一の改正法が複数の参照先に現れる。画面の位置や制定時HTMLの取得だけでは、照会日の本文を確認済みとは扱わない。 [取得記録](evidence/historical-enactment-inventory.json)

民間事業者による信書の送達に関する法律について、衆議院の制定本文と2005年・2014年・2015年の改正法律を照合した。2005年改正の第2条への変更は第1項の参照条番号。2014年改正の対象条は第39条で、2015年改正の附則が改正対象を第40条に変更した。2015年の第2条への変更は第7項第1号の「九十センチメートル」から「七十三センチメートル」への置換と、同項第3号の「千円」から「八百円」への置換。2009年4月1日、2012年10月1日、2014年12月1日の4引用について、第2条第3項と第6項の本文を復元した。比較用の2016年4月1日施行版では、第2条の9項・5号すべてで再構成した本文とe-Gov XMLが一致した。内訳は制定時から変更された3箇所と同一の11箇所。 [原文と復元結果](evidence/historical-postal-replay.json) · [衆議院の制定本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15420020731099.htm)

Leanは引用4件の照会日と文字置換の再実行、変更箇所3件の再構成を検査する。条の追加・削除・繰下げなどを一般に解釈する機能と、第2条以外を含む法律全体の版の復元は別途検証が必要。改正法律から第2条に影響する箇所を選ぶ際のレビュー判断は、対象の全改正文、HTMLアンカー、原本ハッシュとともに保存した。日本法令索引の改正履歴を証拠範囲としており、法的適用、独立の法務レビュー、他の57引用の本文は未検証。 [レビュー入力](research/postal-enactment-replay.json) · [Lean証明書](evidence/cases/EnactmentReplayCertificates.lean) · [証明と原文の対応](evidence/historical-postal-certificates.json)

```sh
python -m jplaw.enactments --ndl-report evidence/historical-ndl-index-gaps.json \
  --output data/historical-enactment-inventory.json
cmp evidence/historical-enactment-inventory.json data/historical-enactment-inventory.json
make postal-enactment-audit
```

引用元のe-Gov XMLは [先行取得の記録](evidence/historical-cross-references.json) にある版IDとSHA-256を用いる。比較用版の取得URLとSHA-256は [優先取得記録](evidence/history-citation-priority-batch.json) にある。両方とも `data/api/historical-text/<版ID>.xml` または `.xml.gz` に保存する。未取得の衆議院HTMLと官報マニフェストは公的URLから取得する。`--offline` は保存済み原本のみを使用する。

空の出版資料キャッシュへの一括取得は約8.6秒で、公開した取得記録とバイト一致した。信書便法では、引用元4版と比較用1版のe-Gov応答、衆議院HTML 5件を空の保存先から取得し直して照合結果を再現した。保存済み資料での証明再検査は約2.0秒。Lean 4.19.0のtrust 0で証明7件の公理依存はゼロだった。改正指示、引用日、対象号、旧文言の重複、段落番号、証明中の改正語句の変異を対象にしたテストを含め、統合テスト48件が通過した。

## 信託法と一般法人法の履歴復元

版が得られなかった61引用のうち、信託法第2条第9項、第54条、第258条第1項と、一般社団法人及び一般財団法人に関する法律第13条への4引用を追加で復元した。信書便法と合わせて8引用の本文復元を記録し、残る53引用は未検証。両法の5条、計41の項本文・号を再構成し、信託法2015年10月5日版、一般法人法2015年5月1日版のe-Gov XMLと全単位で一致した。信託法第2条第2項に含まれる二列の号は、XMLの列間に全角空白を入れ、衆議院HTMLの表記と比較した。 [引用、本文、原文パス](evidence/historical-trust-and-corporations-replay.json)

信託法第104条では、2013年1月1日に第5項の即時抗告に関する文言を置換し、2015年5月1日に第9項を挿入して旧第9〜12項を第10〜13項へ移した。第9項の新設と旧第9項の移動を4月30日と5月1日で比較し、旧文が新第10項に残ることを確認した。施行日は、非訟事件手続法の制定版と、同じ会社法整備法による一般法人法の2015年5月1日版からそれぞれ採った。両対象法の制定時の施行日は本則の検証に必要な上限を附則から算出した。信託法2008年6月15日、一般法人法2008年12月2日はその上限であり、施行期日を定める政令の原文から確認した実際の施行日ではない。 [改正文と日付の根拠](evidence/historical-trust-and-corporations-replay.json)

衆議院の信託法掲載ページでは、附則第3項に「当分の間」が残り、附則第4項の本文が見当たらなかった。参議院の議案記録が示す可決済み修正案PDFでは、第3項の文言を「別に法律で定める日までの間」で始まる文言に改め、第4項を追加している。PDFから取得した指示を適用すると、e-Govの附則第1〜4項の本文すべてと一致した。修正の対象は公益目的を除く受益者の定めのない信託に関する経過措置であり、条文の適用判断には目的や受託者等の事実の確認を要する。この差異は資料の版に関する確認結果で、法令の欠陥として確定していない。 [衆議院掲載本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16520061215108.htm) · [参議院議案記録](https://www.sangiin.go.jp/japanese/joho1/kousei/gian/165/meisai/m16503164083.htm) · [可決済み修正案](https://www.sangiin.go.jp/japanese/joho1/kousei/gian/165/pdf/h031640831650010.pdf)

`make dated-enactment-audit` は、e-Gov XML、衆議院HTML、参議院の議案記録とPDFを取得し、記録済みのハッシュを検査する。PDF抽出には Poppler の `pdftotext` を使う。`jplaw.dated_enactment` に `--offline` を渡すと保存済み資料を使う。Lean証明13件の内訳は引用4件、比較版5条、施行日の境界3件、可決済み修正案の反映1件。改正の影響範囲の選定は目視レビューを含み、同日に別の改正法が同じ条を変える場合の適用順序、別形式の改正命令、個別事案への法的適用は未検証。 [レビュー入力](research/trust-and-corporations-replay.json) · [Lean証明書](evidence/cases/DatedAmendmentCertificates.lean)

空の保存先に原本16件を再取得した照合は約25秒、保存済み資料での再検査は約3.8秒。公開した照合結果・証明ソース・対応表のバイト一致を確認し、Lean 4.19.0のtrust 0で13件すべて公理依存ゼロを確認した。改正日、移動範囲、挿入項番号、改正前の項数、修正案PDFのハッシュを変えた検査を含め、統合テスト52件が通過した。

## 最古の比較版と地方税法の本文取得差

e-Govで照会日までの版が得られなかった61引用について、日本法令索引との対応と引用元21版の原文を再検査した。参照先38法令ごとに、保存済みのe-Gov沿革で施行済みと記録された最古の日付を選び、同日の候補をすべて保持して50版を取得した。比較日は照会日の10〜4,598日後。引用と候補版の組は81件あり、74組で対象条項の現存を確認し、7組は本則本文の取得不可と分類した。公布日の記録は施行日や条項への影響と区別して保存した。この比較で照会日時点の本文を追加確定した引用は0件。先行復元済みの8件を除く53件は引き続き未検証。 [最古の比較版の全件記録](evidence/historical-earliest-edition-bridges.json)

本則の取得不可は、地方税法第1条第1項第14号を引用する破産法の2014年12月1日版の1箇所に集中した。地方税法の比較日2017年4月1日には8版あり、7版の版ID指定応答はXMLとJSONのどちらも `MainProvision` が空だった。残る1版 `325AC0000000226_20170401_429AC0000000002` には両形式に本則1,339単位があり、第14号に「地方団体の徴収金」の定義があった。同日の時点指定APIもこの版を選び、版ID指定のXMLとバイト単位で一致した。2014年12月1日に同じ定義が適用されたかは未検証。 [形式別照合と参照先の原文](evidence/historical-body-availability.json) · [2017年4月1日のe-Gov応答](https://laws.e-gov.go.jp/api/2/law_data/325AC0000000226?asof=2017-04-01&response_format=xml)

現行索引、履歴参照、時点指定の照合で、本則に本文単位がない取得版を条項の不存在から区別するよう修正した。不在証明の生成と独立監査でも、本文が取得できない本則を拒否する。索引済みの10,955版を読み取り専用で調べた結果、本則要素がありながら本則本文単位を持たない版は0件だった。既存の全件分析結果を保持し、今回の改修に対しては統合テストと履歴比較を実行した。地方税法の7組のLean証明は、保存した版ID、施行日、XML・JSONの本文単位数に基づく取得状況の差を示す。 [Lean証明書](evidence/cases/HistoricalBodyCertificates.lean) · [原本ハッシュと証明の対応](evidence/historical-body-certificates.json)

再検査は `make historical-body-audit`。先行のe-Gov沿革と引用元XMLの保存先を利用する。欠けている比較版XML、地方税法のJSONと時点指定のXMLを公的APIから取得し、公開済み記録とバイト比較する。オフラインではMakefile記載の二つのPythonコマンドに `--offline` を付ける。

61引用すべてで、同日候補の少なくとも1版に対象条項があった。比較版XMLの総量は47,751,292バイト。比較版50件の再取得と照合は約13.8秒、地方税法のJSONと時点指定XMLの再取得と証明再検査は約5.5秒。保存済み資料の再検査は `make historical-body-audit` で約9.6秒。Pythonによる照合のみの測定は約7.6秒、最大RSS 253,464 KiBだった。公理依存ゼロの追加証明7件、既存の履歴欠落証明57件、既存の証明125件の原文監査を再検査した。統合テスト56件が通過した。

不動産登記法の第59条と第83条は、衆議院の制定時本文と最古の比較版XMLで一致した。途中の日本法令索引15件には、同法を直接変える10件と、他の改正法の附則に関する5件がある。照会時点の復元として扱う前に、後者の連鎖と各改正範囲を原文に結び付ける。

## 不動産登記法の改正附則をたどる履歴復元

不動産登記法第59条への2011年6月30日の引用と、第83条第1項第1号への2015年5月1日の引用を追加で復元した。e-Govで照会日の版が得られなかった61引用のうち、本文復元は累計10件、残る51件は未検証。対象2条の項本文・号16単位は、衆議院の制定箇所から再構成した結果と、2016年4月1日のe-Gov比較版が一致した。第83条第1項第1号の「債権額（一定の金額を目的としない債権については、その価額）」も一致した。 [復元結果と原文パス](evidence/historical-real-property-replay.json)

日本法令索引の15件を衆議院の改正文に結び付けた。直接改正10件には、特別会計に関する法律附則第372条による不動産登記法第119条第4項の改正が含まれる。残る5件は改正法の附則への改正で、日本年金機構法附則第64条が特別会計に関する法律を改める1件と、日本年金機構法の附則を変える4件に分かれた。改正条の所属（本則・附則）、公布順、直近の対象法令、明示された条番号と範囲を照合した。2005年改正と2011年改正にある第59条の文字列は、それぞれ新設文中の持分への参照と、第108条第5項へ入れる準用除外の引用文として原文中の箇所を記録した。 [改正グラフとレビュー入力](research/real-property-enactment-replay.json) · [特別会計に関する法律の制定本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16620070331023.htm)

不動産登記法の制定時附則第1条から対象2条の施行期限を2005年6月18日と算出した。不動産登記令のe-Gov原文には、第1条で「法」を不動産登記法と定義し、制定時附則第1条でその施行日を2005年3月7日と記す規定がある。Leanの照会日検査は制定法から算出した上限を使う。 [日付の根拠](evidence/historical-real-property-replay.json) · [不動産登記令](https://laws.e-gov.go.jp/law/416CO0000000379)

`make real-property-audit` で、衆議院の制定・改正HTMLと引用元・比較用のe-Gov XMLを取得し、原本ハッシュ、照合結果とLean証明を検査できる。証明19件は、改正文15件の明示的な条番号・範囲と照合対象の分離、および比較版2条と照会日2件の本文の一致を扱う。改正命令の境界、同じ条番号が引用に使われる場合の判定、章単位・間接的な影響の判断には目視レビューを含む。個別事案への適用や、独立の法務レビューは未検証。 [Lean証明書](evidence/cases/RealPropertyAmendmentCertificates.lean) · [原文対応](evidence/historical-real-property-certificates.json)

空の保存先に公的原本20件を再取得した照合は約24.6秒、保存済み資料での再検査は約1.6秒。取得原本は約3.9 MBで、公開した照合結果・証明ソース・対応表のバイト一致を確認した。Lean 4.19.0のtrust 0で19件すべて公理依存ゼロ。改正範囲の拡大、引用箇所の誤除外、改正命令の切り詰め、間接改正先の取り違えを拒否し、先行の信託法・一般法人法の証明も再現した。統合テスト60件が通過した。

## 民事再生法第239条第1項の新設時本文からの復元

2014年12月1日時点の民事再生法第239条第1項への引用を復元した。引用元は破産法第252条第1項第10号ロの履歴XMLで、日本語原文と文字位置を再検査した。平成12年法律第128号第1条が新設した第13章第2節の本文と、2015年5月1日のe-Gov比較版の当該項は一致する。照会日のe-Gov版が得られなかった61引用のうち、累計11件の本文を復元し、50件が未検証。 [復元結果と原文パス](evidence/historical-civil-rehabilitation-replay.json) · [衆議院の新設本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15020001129128.htm#CA00172)

比較日までの日本法令索引23件を再取得し、衆議院HTMLの26改正箇所と照合した。新設命令1か所、後続の直接改正20か所、間接改正5か所を確認した。平成23年法律第74号附則第32条が対象とする整備法には民事再生法に関わる改正箇所が2つあり、第148条と第242条の両方を検査した。平成16年法律第76号は第239条第5項第2号の「十年」を「七年」に改めている。新設時の第2号本文にこの置換を適用し、2015年のXMLに一致することを確認した。同法が置換した章は第14章で、復元対象は第13章に属する。 [改正箇所と審査記録](research/civil-rehabilitation-insertion.json) · [破産法整備法の改正文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040602076.htm#CA00472)

`make civil-rehabilitation-audit` は公式原本のハッシュ、引用元の文字位置、日本法令索引で確認できる改正箇所、比較版の本文を再取得または保存資料から照合する。Lean 4.19.0のtrust 0で、公理依存ゼロの証明28件を検査する。内訳は改正範囲の分離26件、引用日の範囲と本文の一致1件、変更された第2号の照合1件。変異試験は改正範囲の第1項への移動、条全体への拡大、対象を覆う条番号範囲、索引の改正箇所の欠落、他法令との区別に使う資料の欠落を拒否する。 [Lean証明書](evidence/cases/CivilRehabilitationCertificates.lean) · [証明と原文の対応](evidence/historical-civil-rehabilitation-certificates.json)

空の保存先からの取得・照合・証明再検査は26.39秒、同じ原本を使うオフライン再検査は4.26秒。原本は29ファイルで、両実行の最大RSSは288,332 KiB。統合テスト66件が通過した。

施行日の検査は、新設法附則第1条の公布から6か月という上限の2001年5月29日を使う。施行期日を定める平成13年政令第49号は日本法令索引で特定した。e-Govの本文APIは当該政令の本文を返さず、今回の証明は実際の施行日を確定していない。改正文の境界、間接改正の対象、同じ条番号が他法令を参照する箇所、章単位の影響には原文を使った目視レビューを含む。照会日の第239条全体、経過措置による個別事案への適用、独立の法務レビューは未検証。 [施行期日政令の索引](https://hourei.ndl.go.jp/simple/detail?lawId=0000089224) · [新設法の施行期日条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15020001129128.htm#DA00423)

次の候補である担保付社債信託法第2条は、平成18年法律第109号による全面改正の本文と2015年5月1日の比較版で一致した。全面改正より前に公布された改正記録35件と、全面改正の公布日以降、比較日までの記録6件がある。先行改正の段階施行や改正附則を調べ、照会日までに同条へ適用される改正を確定してから復元件数へ加える。 [全面改正本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16520061215109.htm#CA00084) · [索引の照合記録](evidence/historical-ndl-index-gaps.json)

## 衆議院の旧書式と担保付社債信託法の先行改正資料

制定時資料の調査でアンカー付き段落が0件だった19ページを再取得し、19ページすべてから段落を抽出した。旧書式は `hj1pj`・`hj4pj` の段落と、本文領域にある `align=justify` の段落に対応した。計15,531段落のうち14,624段落に原サイトのアンカーが付いていた。原サイトに同じアンカーが複数あった1ページでは58種類を記録した。先行改正資料で法令名を検出した箇所に、原本ハッシュ、アンカー、段落の抽出順、文字位置を記録する。 [取得・抽出結果](evidence/historical-house-legacy-audit.json)

担保付社債信託法第2条の2006年全面改正に先行する35件のうち、衆議院本文28件、官報の掲載画像位置10件を確認した。重複3件を含めて35件すべてにいずれかの資料があった。衆議院本文28件は法令名の新旧表記を原文上で特定できた。うち19件は今回追加した旧書式だった。たとえば1958年の企業担保法附則第4項には旧表記の「担保附社債信託法」があり、附則第1項は1958年7月1日を施行日と定めている。2007年にこの改正附則が削除されたため、当初の改正指示と後日の削除は別の出来事として扱う。 [改正資料一覧](evidence/historical-house-legacy-audit.json) · [企業担保法の施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02819580430106.htm#DA00171) · [同法の改正規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02819580430106.htm#DA00179)

`make house-legacy-audit` で同じ資料一覧を再生成し、記録と照合できる。空の保存先からの取得と照合は17.00秒、同じ原本でのオフライン照合は1.46秒だった。統合テスト68件が通過した。官報だけの7件は画像の位置までを確認した。先行改正35件の施行・失効の順序と2006年改正との関係を確認してから、第2条第1項の引用日の本文を判定する。

## 担保付社債信託法の改正目録の突合と第2条の比較

2015年5月1日版のe-Gov附則と、日本法令索引の同日までに公布された改正記録を、法令番号で突き合わせた。和集合42件のうち38件が両方にあり、日本法令索引だけの3件とe-Govだけの1件を保持した。両方にある明治42年法律第29号の日付は、日本法令索引が1909年4月13日、e-Govの附則ラベルが4月12日で、法令番号で結合したうえで差異を記録した。施行期日の一般条項から算出した候補日には、当該改正条項への適用が未確認であることを付記した。 [和集合と原文パス](evidence/historical-secured-bonds-inventory.json)

e-Govにだけ記録された平成9年法律第121号は、金融監督庁設置法整備法を改正する。附則第2条の命令は同整備法第58条の次への条の追加と同整備法附則第2条第1項の変更であり、担保付社債信託法への改正命令を置く同整備法第6条を含まない。平成18年法律第109号第73条や平成19年法律第85号附則第40条も、親法令の該当する改正文までたどり、対象を照合した。 [衆議院の平成9年法律第121号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/14119971212121.htm#DA00074) · [改正範囲の記録](evidence/historical-secured-bonds-comparison.json)

平成18年法律第109号第10条が第1章を置き換えた際の第2条3項と、2015年5月1日版のe-Gov XMLが全文一致した。照会日は2014年12月1日。2005年整備法の第2条には「社債ニ物上担保ヲ付セムトスルトキハ」があり、2006年整備法では「社債に担保を付そうとする場合には」となっている。会社法の施行日は2006年5月1日と記載した政令を、信託法の施行日は「信託法の施行の日から施行する」と定める貸付信託法施行規則の制定版の施行日2007年9月30日を確認した。両整備法の施行期日例外に対象の改正条が含まれないことも照合した。 [原文・日付・条項の記録](evidence/historical-secured-bonds-comparison.json)

`make secured-bonds-audit` は資料を再照合し、公理依存ゼロのLean証明9件を検査する。証明は本文一致、施行日の順序、旧本文との差異、改正範囲の分離を扱う。この段階では先行する34記録に施行日か改正範囲の確認が残った。 [Lean証明書](evidence/cases/SecuredBondsReplacementCertificates.lean) · [証明と原文の対応](evidence/historical-secured-bonds-certificates.json)

空の保存先からの取得・照合・証明再検査は39.77秒、オフライン再検査は1.86秒で、最大RSSは270,756 KiBだった。統合テスト75件は、旧表記の条範囲、同番号の本則と附則、全面改正前の照会日を使う変異試験を含めて通過した。

## 担保付社債信託法第2条の先行改正を含む復元

破産法第150条第6項第1号が参照する担保付社債信託法第2条第1項について、2014年12月1日時点の本文を復元した。照会日のe-Gov版が得られなかった61引用のうち、累計12件が復元済みで49件が未検証。2007年9月30日に施行された第1章の全面改正から第2条3項を取り出し、2015年5月1日のe-Gov比較版と照合した。 [復元本文と引用元の原文位置](evidence/historical-secured-bonds-comparison.json)

全面改正より前の36記録は、日本法令索引とe-Gov附則の和集合から列挙した。7件は施行日または施行期限が全面改正の施行日より前であることを確認した。残る29件は直接改正28件と間接改正1件の対象範囲を照合し、第2条に及ばないことを確認した。明治42年法律第29号の施行日は明治44年4月1日、昭和8年法律第44号の施行日は昭和8年5月20日で、いずれも官報掲載の施行勅令を使用した。官報資料7件では画像のハッシュと該当箇所の座標を保持し、日付や改正命令の冒頭は画像から読んで記録した。 [先行改正の審査入力](research/secured-bonds-predecessors.json) · [明治44年勅令第32号](https://dl.ndl.go.jp/pid/2951682/1/2) · [昭和8年勅令第114号](https://dl.ndl.go.jp/pid/2958383/1/2)

`make secured-bonds-audit` は原本を照合し、先行36件と後続改正の検査を含む公理依存ゼロのLean証明10件を再検査する。履歴復元の証明には、照合した先行改正目録の全要素、対象と分離できる範囲または施行上限、照会日と比較日の順序、本文の一致を含めた。変異試験では改正根拠の欠落、全面改正と同日の先行施行、全面改正より前の照会日を拒否した。 [Lean証明書](evidence/cases/SecuredBondsReplacementCertificates.lean) · [証明と原文の対応](evidence/historical-secured-bonds-certificates.json)

復元は、記録した比較資料と改正範囲のレビューを前提とする。平成18年法律第109号第11条第2項は、施行前に旧第2条第1項に基づいて設定された信託について、社債権者集会の決議による新法信託への変更を規定する。同条の経過措置を原文付きで保存した。個別の信託契約に適用される条文の判定と、原文レビューの独立した法務確認は未検証。 [経過措置の原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16520061215109.htm#CA00284)

空の保存先から公的資料106ファイルを取得して照合・証明再検査するのに81.90秒、同じ資料でのオフライン再検査は2.16秒。最大RSSは300,072 KiBで、統合テスト76件が通過した。未検証49引用の参照先は32法令。最多は会社法の4引用で、2017年4月1日の比較版と、今回確認した会社法の施行日資料を利用して、引用ごとの時点と対象条項を追う。 [後年比較版の目録](evidence/historical-earliest-edition-bridges.json)

## 会社法4引用の履歴復元

会社法第30条第1項への2013年1月1日、第939条への2014年4月1日、第879条第3項への2014年12月1日、第702条への2015年5月1日の引用を復元した。照会日のe-Gov版を取得できなかった61引用のうち累計16件が復元済みで、45件が未検証。衆議院の制定本文と2017年4月1日のe-Gov比較版で、対象4条の14項・号が一致した。会社法の施行日は、その日を2006年5月1日と記す政令から確認した。 [引用元、復元本文、資料](evidence/historical-company-act-replay.json)

日本法令索引とe-Gov附則に記録された18改正は両資料で揃った。直接改正16件と、改正法に対する間接改正2件を衆議院の原文に結び付けた。条番号や範囲のほか、編・章・節・款を対象にした12の改正指示を検査した。階層の照合には制定本文と比較版の双方を使った。地方自治法の改正は列挙された会社法第21条第1項、2014年整備法第55条の間接改正は親改正法第206条を対象とするため、今回の引用先への改正から分離した。 [改正根拠](research/company-act-stability.json) · [地方自治法改正の列挙規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140530042.htm#DA00154)

`make company-act-audit` で原本、引用位置、改正範囲を照合し、公理依存ゼロのLean証明22件を再検査できる。空の保存先から29の公的原本ファイルを取得して証明まで再検査するのに35.59秒、オフラインでの再検査は5.57秒、最大RSSは326,244 KiBだった。変異試験では目録にある改正根拠の脱落、対象を含む階層への変更を拒否した。証明は記録した改正範囲のレビューを前提とし、個別事案の経過措置の適用は未検証。 [証明書](evidence/cases/CompanyActHistoricalCertificates.lean) · [出典対応](evidence/historical-company-act-certificates.json)

## 会社法第702条の適用除外の形式検証

会社法第702条の発行会社に対する社債管理者の選任・委託義務と、担保付社債信託法第2条第2項の信託会社に対する管理義務を、別々の主体に付く義務として符号化した。同条第3項が第1項の場合に第702条を適用しないことは、発行会社への当該義務の適用を除く条件として表した。モデルは、対象の信託事案が確認でき、旧法の経過措置が関係しない場合に、対象期間内の発行会社の当該義務が生じず、信託会社の管理義務が生じることを証明した。 [公的原文とモデルの結果](evidence/bond-administration-applicability.json)

会社法第702条が定める「各社債の金額が一億円以上」を、各社債の最低額が1億円以上という条件にした。境界前後と同額、原則義務、担保付社債信託の適用除外、未確定の省令例外、旧法が関係する場合を検査した。対象は両法の本文を裏付けた2007年9月30日から2015年5月1日まで。個別契約が担保付社債信託法第2条第1項に当たるか、委任先の法務省令の各要件が歴史的にどう適用されるか、旧法上の経過措置がどう働くかは未検証として残した。 [原文パス、数値条件、未検証範囲](evidence/bond-administration-applicability.json)

`make bond-administration-audit` は前提となる両法の履歴を再検査し、本文から確認した例外と適用条件を符号化したモデルについて、公理依存ゼロの証明11件を再検査する。Leanの実装とは別に、未確定の条件のすべての真偽補完を列挙し、1,296通りの抽象入力の判定と照合した。適用除外の一般性は対象期間とその適用条件を前提とする別の定理で検査した。個別契約での適用判断と、法令体系全体の矛盾の有無は未検証。 [Lean証明書](evidence/cases/BondAdministrationCertificates.lean) · [原文との対応](evidence/bond-administration-certificates.json)

両法の履歴監査と適用モデルの再検査は、保存済みの原本を使って24.19秒、最大RSSは417,700 KiBだった。統合テスト82件が通過した。原文から信託会社を別の主体に変える操作、1億円の境界を1円動かす操作、未確定の省令例外を放置する場合を検査した。

## 会社法施行規則第169条の数値条件

法務省の日本法令外国語訳DBシステムが収録した平成27年法務省令第6号までの日本語版と、e-Govの2016年3月1日版で、会社法施行規則第169条の日本語本文が一致した。第169条は、ある種類について、社債総額をその種類の各社債の最低額で割った値が50未満の場合を、会社法第702条の省令で定める例外とする。 [法務省の日本語掲載資料](https://www.japaneselawtranslation.go.jp/ja/laws/view/3253) · [本文、版情報、原文位置](evidence/bond-delegation-applicability.json)

検査器は、最低額が正で、総額と社債の種類が確認されている場合に、総額と最低額の50倍を整数で比較する。総額を商と余りに分けたとき、商が50未満であることとこの乗算による判定が等価であることをLeanで証明した。独立した有理数の計算で162通りの入力を照合し、比がちょうど50なら例外条件を満たさないこと、境界を50から51に動かす変異、最低額がゼロの場合、種類や版情報が未確認の場合を検査した。 [証明書](evidence/cases/BondDelegationCertificates.lean)

e-Gov比較版の同省令附則は2015年5月1日を一般施行日と記載する。例外の一部が「略」と表示される箇所を証拠に保持した。個別の照会日への適用は検証を継続し、上記の会社法第702条モデルでは省令例外の適用事実を独立の入力として保持する。 `make bond-delegation-audit` で7つの公的資料を新規取得して照合・証明再検査するのに8.32秒、オフラインでの再検査に1.86秒かかった。最大RSSは296,484 KiBで、公理依存ゼロの証明3件を検査した。統合テスト85件が通過した。 [施行と省略の記録](evidence/bond-delegation-applicability.json)

## 旧行政手続オンライン化法第3条の履歴復元

発電水力調査図表類交付規則の2004年3月31日版と船舶法施行細則の2016年4月1日付の2版が参照する、行政手続等における情報通信の技術の利用に関する法律第3条第1項を復元した。制定時と2016年11月1日版を比較し、第3条全4項が一致した。施行令の附則に記された施行日は2003年2月3日。令和元年法律第16号第1条の題名改正が、法令番号を保持したまま現行の「情報通信技術を活用した行政の推進等に関する法律」に改めたことを、衆議院の制定法律で確認した。 [復元本文と出典](evidence/historical-digital-procedures-replay.json) · [題名改正の原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19820190531016.htm#CA00003)

比較日までの37改正は日本法令索引とe-Gov附則の両方にある36件と、日本法令索引だけにある間接改正1件からなる。平成11年法律第133号の附則第11条の2と第11条の3は、平成14年法律第152号第18条による挿入から追跡した。別表の命令は限定した文法で読み取り、表の各セルの物理位置と引用文を保存した。目録に含まれる各改正の対象範囲と第3条を照合した。 `make digital-procedures-audit` は原文を再照合し、公理依存ゼロの証明40件を再検査する。改正指示の意味と対象範囲にはレビュー済みの投影を使用しており、別表による手続ごとの適用除外と経過措置は引き続き要確認。 [改正目録と投影](research/digital-procedures-stability.json) · [証明と出典の結合](evidence/historical-digital-procedures-certificates.json)

平成19年法律第51号附則第10条による別表追加では、衆議院HTMLの法令番号が「平成十九年法律第▼▼▼号」、e-Govの対応する行が「平成十九年法律第五十一号」だった。行の中欄「第三十六条第一項」と下欄「第三条」は両資料で一致し、日本法令索引は平成19年法律第51号と記載する。公表資料間の差異を、セル位置と原本ハッシュ付きで記録した。官報による当該行の再確認および法令自体への評価は未検証。 [差異の照合記録](evidence/historical-digital-procedures-replay.json) · [衆議院の別表追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16620070518051.htm#DA00596)

照会日のe-Gov版が取得できなかった61引用について、本文復元済み19件と、未検証42件・30法令を確認した。 `make historical-recovery-status` は復元記録を版ID、XMLパス、文字範囲で照合し、重複を拒否する。時点引用を確認できた範囲と、個別事案での適用判定は別の状態として保持する。 [履歴引用の台帳](evidence/historical-recovery-status.json)

## 電子申請手数料の数値条件

船舶法施行細則の対象2版では、初回登録手数料が20,100円、旧法第3条第1項に基づく電子申請では19,900円と一致した。発電水力調査図表類交付規則の対象版では、1測定地点または1測水所の1暦年分が5,100円から2,600円、調査期間が1年未満の場合が2,550円から1,300円になる。第3条第3項に該当して毎日の流量図表の交付を受けない場合は、それぞれ半額とした。第7条が別表による適用除外を定める文言を、旧法の制定資料とe-Gov比較版から再確認した。 [省令3版、別表の適用除外、手数料](evidence/electronic-filing-fees.json)

対象版、申請内容、旧法第3条第1項に基づく申請かどうか、毎日の流量図表の有無について、未確定値も含む243通りを独立転記した期待値で検査した。 `make electronic-filing-fee-audit` は公理依存ゼロの証明6件を再検査する。手数料の数値を変えた変異はLeanが拒否した。電子申請が省令の実施条件を満たすか、別表による除外を受けるか、個別に経過措置が適用されるかは入力として扱い、現実の事案は未判定。 [Lean証明書](evidence/cases/ElectronicFilingFeeCertificates.lean) · [証明と出典の結合](evidence/electronic-filing-fee-certificates.json)

空の保存先から取得した公的資料49ファイルを使い、履歴復元と手数料の再検査は46.47秒、同じ資料を使うオフライン再検査は5.30秒。子プロセスの最大RSSは319,180 KiBだった。統合テスト92件と、既存の会社法・民事再生法の履歴監査が通過した。

## 鉄道事業法の履歴復元に向けた原文照合

残る履歴引用から鉄道事業法の第3条第1項、第18条の2、第62条第1項を調査した。2016年4月1日のe-Gov同日2版で、いずれも対象文が一致した。平成11年法律第49号の第3条の「免許」から「許可」への置換、平成11年法律第160号第1227条の所管大臣の変更と第62条の項移動、平成18年法律第19号第1条の第18条の2の挿入を、衆議院の改正文で特定した。比較日までの和集合24記録には、どちらのe-Gov版の附則にもない平成3年法律第45号を含む。照会日ごとの施行、枝番号付きの挿入、経過措置、全改正の範囲を検査してから復元件数へ加える。 [後年比較版の目録](evidence/historical-earliest-edition-bridges.json) · [平成11年法律第49号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145049.htm#CA00004) · [平成11年法律第160号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h146160.htm) · [平成18年法律第19号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060331019.htm#CA00005)

次の履歴調査では、現在の「情報通信技術を活用した行政の推進等に関する法律」の旧題名「行政手続等における情報通信の技術の利用に関する法律」への3引用を扱う。制定時の第3条全4項は2016年11月1日のe-Gov比較版に一致した。同日までの改正記録の和集合は37件で、36件が日本法令索引とe-Govの双方にあり、平成23年法律第74号は日本法令索引だけに現れる。改正範囲、旧題名の同一性、2004年・2016年の照会日を確認するまで、復元件数には加えない。 [制定時の第3条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15520021213151.htm#CA00024) · [比較版の目録](evidence/historical-earliest-edition-bridges.json)

## 鉄道事業法3引用の履歴復元

鉄道抵当法の2009年1月5日版が参照する第3条第1項、鉄道抵当法施行規則の2014年4月1日版が参照する第62条第1項、軌道法の2006年10月1日版が準用する第18条の2を復元した。2016年4月1日のe-Gov同日2版と各本文が一致した。第18条の2は1項で条全体を復元した。ほかの2件は引用された第1項を復元した。履歴本文を取得できなかった61引用は復元済み22件、未検証39件・29法令となった。 [引用と復元本文](evidence/historical-railway-replay.json) · [履歴復元台帳](evidence/historical-recovery-status.json)

比較日までの改正24件を日本法令索引・衆議院とe-Gov同日2版で照合した。平成3年法律第45号は日本法令索引と衆議院で確認でき、e-Gov同日2版の附則一覧にはなかった。平成28年法律第19号の附則は一方のe-Gov版に収録され、対象の3条項は両版で一致した。平成11年法律第49号の免許から許可への置換、平成11年法律第160号第1227条の所管大臣の変更、平成18年法律第19号の枝番号付き挿入を旧本文と照合した。置換は旧文との一致を確認してから実行し、枝番号を含む範囲は条番号と枝番号の順に比較する。 [改正資料と比較版](evidence/historical-railway-replay.json) · [改正の対象範囲を確認した入力](research/railway-history.json)

第18条の2を新設した平成18年法律第19号第1条と、準用を追加した同法第2条は同じ一般施行条項に従う。軌道法の2006年10月1日版は同法第2条の変更を収録する。平成18年政令第239号の附則も、軌道法の権限委任政令および道路運送法施行令のe-Gov版で、平成18年法律第19号の施行日を2006年10月1日と記している。これらの資料と改正法の施行日例外を確認し、挿入前日と照会日の状態をLeanで検査した。 [施行根拠・例外・証明](evidence/historical-railway-replay.json) · [衆議院の施行期日条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060331019.htm#DA00341)

`make railway-history-audit` は原文を再取得・照合して、公理依存ゼロの証明7件を再検査する。欠けた改正、誤った旧文、照会日より後に移した新設日、枝番号を含む範囲の変異を拒否した。本文復元は、記録した改正指示の読解と照合した目録を前提とする。軌道法による準用の個別適用、鉄道抵当権の実行条件、対象外の項は未検証。 [証明と出典の結合](evidence/historical-railway-certificates.json)

## 鉄道事業の免許から許可への経過措置

平成11年法律第49号附則第2条第1項は、施行時に旧法第3条第1項の免許を受けていた者に、新法の許可を受けたものとみなす。第2項は、施行時に係属していた旧法の免許申請を新法の許可申請とみなす。衆議院の両項とe-Gov同日2版の附則が一致した。モデルは、施行時点の該当性、旧免許の保有、旧免許申請の係属について、未確認を含む27通りを独立した期待値で検査した。旧免許を保有しないことが確認された場合、申請の係属から同条の許可みなしは導かれない。 [経過措置の原文とモデル](evidence/railway-permission-transition.json)

`make railway-permission-audit` は公理依存ゼロの証明4件を再検査する。平成11年法律第49号の本文復元には、附則第1条の公布から1年という上限を使用した。同法の施行期日政令は日本法令索引で平成11年政令第400号を確認した。今回の資料では同政令本文による日付の確認と個別事案の免許・申請履歴の確認は残っている。 [証明と原文の対応](evidence/railway-permission-transition-certificates.json) · [施行期日政令の索引](https://hourei.ndl.go.jp/simple/detail?lawId=0000086196)

空の保存先から公的資料60ファイルを取得して履歴復元と経過措置を再検査するのに38.95秒、保存済み資料によるオフライン再検査に4.06秒かかった。子プロセスの最大RSSは325,556 KiB。統合テスト97件が通過した。

## 民法3引用の履歴復元に向けた原文照合

残る民法第348条・第374条・第423条の3引用について、平成16年法律第147号が民法第1編から第3編までを改めた際の本文を、2016年10月13日のe-Gov比較版と照合した。第348条は1項、第374条と第423条は各2項で、引用元はいずれも条全体を指定する。5項すべての本文が一致した。比較日までの改正目録には57記録があり、平成16年法律第147号以降の13記録のうち、平成18年法律第114号と平成26年法律第69号はe-Gov附則のみにあった。照会日ごとの復元に向け、両資料の改正記録の差と経過措置の調査を始めた。 [比較版の目録](evidence/historical-earliest-edition-bridges.json) · [平成16年法律第147号による改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041201147.htm#CA00001)

## 民法3引用の履歴復元

担保付社債信託法の2015年5月1日版が参照する第348条、鉄道抵当法の2009年1月5日版が参照する第374条、破産法の2014年12月1日版が参照する第423条を復元した。平成16年法律第147号が民法第1編から第3編までを書き換えた際の全5項と、2016年10月13日のe-Gov版が一致した。附則にある公布から6か月の上限と、平成17年政令第37号が記す2005年4月1日の施行日を、不動産登記令と航空機燃料税法施行令のe-Gov版から照合した。61引用のうち本文復元済み25件、未検証36件・28法令となった。 [復元本文と施行資料](evidence/historical-civil-modernization-replay.json) · [履歴復元台帳](evidence/historical-recovery-status.json)

日本法令索引とe-Gov附則の和集合57記録のうち、48件は両方にあり、7件は日本法令索引、2件はe-Gov附則だけにあった。基準改正を除く56件は、35件の施行日・施行上限と、21件の条項範囲を確認した。後者には明治期の官報画像と、親改正法の附則だけを変更する間接改正が含まれる。官報は原画像のハッシュと目視転記した箇所の座標を保持した。明治34年法律第36号は旧法例の一般施行規則から保守的な施行上限を求めた。当時の地域別特則と個別事案への適用は未検証。 [改正範囲の審査入力](research/civil-modernization-history.json) · [復元の証明書](evidence/historical-civil-modernization-certificates.json)

明治34年法律第36号は、当時の第374条の被担保債権に損害賠償の最後の2年分を加えた。平成16年法律第147号附則第5条は、民法施行法第50条の参照番号を第374条から第375条に変更した。改正後の第374条は抵当権の順位変更を定める。条番号の再利用と参照先の移動を、官報原文と改正指示に結び付けた。 `make civil-modernization-audit` は公的原本を再照合し、引用3件の公理依存ゼロの証明を再検査する。 [改正前後の記録](evidence/historical-civil-modernization-replay.json) · [参照番号の改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041201147.htm#DA02674)

## 民法第374条の抵当権順位変更

各抵当権者の合意、利害関係人がいる場合の承諾、順位変更の登記を、制定本文とe-Gov版で確認した。適用条文を含む5条件について、確認済み、否定済み、未確認の243通りを、未知の事実を真偽で補完した独立評価で照合した。Leanは、適用が確認できても順位変更の登記がなければ効力が生じず、利害関係人がいる場合に承諾を欠けば効力の条件を満たさないことを検査した。個別取引の利害関係人や登記の有効性、旧法の下で生じた効力は未判定。 [原文、経過措置、評価方法](evidence/civil-mortgage-priority.json)

`make civil-mortgage-priority-audit` は公理依存ゼロの証明4件を再検査する。空の保存先から公的資料147ファイルを取得した再検査は87.31秒、保存済み資料によるオフライン再検査は6.94秒。子プロセスの最大RSSは352,604 KiBだった。 [証明と原文の対応](evidence/civil-mortgage-priority-certificates.json)

## 地方自治法の履歴復元に向けた施行期日の調査

地方自治法第2条第9項第1号と第252条の19第1項を参照する3引用について、2017年4月1日のe-Gov同日4版で対象文が一致した。日本法令索引と4版のe-Gov附則の和集合は475件。平成20年法律第22号と同第23号は、2008年4月30日に公布され、両附則の一般施行条項が同年4月1日を記載する。4版と衆議院の両公布資料でこの日付を確認した。目録の突合処理は、この記載を原文付きで保持し、当該改正条項への施行日と法的効果の判定を未検証のまま残す。 [比較版の目録](evidence/historical-earliest-edition-bridges.json) · [平成20年法律第22号附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16920080430022.htm#DA00087) · [平成20年法律第23号附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16920080430023.htm#DA00660)

## 地方自治法の改正文と指定都市の形式検証

地方自治法の3引用のため、2017年4月1日までの改正目録475件を確定した。内訳は日本法令索引とe-Gov附則の双方に載る451件、索引のみ17件、附則のみ7件。全475件の衆議院掲載原文を取得し、個別の索引リンクとSHA-256を記録した。改正箇所の自動調査では407件から411の改正ブロックを抽出した。監視対象の条番号や範囲を含む50件は優先点検の候補で、引用や引用文中の参照を含む。改正ブロックを抽出しなかった68件のうち13件は索引上の間接改正、9件は法令を列挙する形式、1件は改正法の題名で特定し、45件の形式は未分類。これらの数値は資料と抽出処理の被覆率を示す。改正指示が対象条項に及ばないと判断するには各指示の原文審査が必要。 [改正目録と全原文の所在](evidence/local-government-history.json)

平成11年法律第87号が掲げる第2条第9項第1号の定義と、第252条の19第1項の冒頭文を、2017年4月1日のe-Gov同日4版に結び付けた。冒頭文は昭和31年法律第147号の制定文から5種類の置換で一致し、そのうち1種類は2箇所に適用した。平成20年法律第22号の直接の改正指示は別表第一、同第23号は第260条の2第16項後段を対象とすることを確認した。両法に見られる公布前の日付について、日付の順序と当該改正指示の対象を証明し、法的効力は未判定とした。 [昭和31年法律第147号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02419560612147.htm#CA00158) · [平成11年法律第87号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#CA00447) · [日付の突合](evidence/local-government-history.json)

第252条の19第1項の事務区分は2017年4月1日の同日4版で19号の枝番号と本文が一致した。このうち第6号を改める平成26年法律第28号附則第7条は、附則第1条第2号が定める2014年10月1日に施行された。同法が掲げる一般施行日は2015年4月1日。第8号の2を加える平成25年法律第105号附則第4条と第9号の2を加える平成26年法律第51号附則第10条はいずれも2015年4月1日。第51号の本則第10条にある児童福祉法の例外は、ここで検査した附則第10条の地方自治法改正とは別の規定。これら3件の日付を2015年と2016年の照会日に照らし、追加された2号の文言を4版と比較した。 [第6号の公布資料](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140423028.htm#DA00235) · [第8号の2の公布資料](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18520131213105.htm#DA00099) · [第9号の2の公布資料](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140604051.htm#DA00316)

指定都市を列挙した政令の2012年4月1日版は、2015年4月と2016年4月の照会日についてe-Govの版目録と日本法令索引の履歴で裏づけた。政令の20市をe-Statの2010年国勢調査786市、2015年国勢調査790市と照合した。各調査で政令に載る全20市が人口50万人以上。政令に載らず50万人以上の市は両調査とも宇都宮、川口、船橋、八王子、東大阪、姫路、松山、鹿児島の8市だった。統計上の特別区部の合計は市から除き、同名の市は自治体コードで保持した。8市は「人口要件を満たせば指定される」という推論に対する資料上の反例であり、違法性の指摘には含めない。第254条が参照する官報公示と都市別人口の照会日時点での選択、事務の移譲を定める個別の政令は未検証。 [指定都市を指定する政令](https://laws.e-gov.go.jp/law/331CO0000000254) · [2010年国勢調査の表](https://www.e-stat.go.jp/stat-search/file-download?statInfId=000012777573&fileKind=0) · [2015年国勢調査の表](https://www.e-stat.go.jp/stat-search/file-download?statInfId=000031594311&fileKind=0) · [市町村コード、セル、人口の突合](evidence/municipal-designation.json)

Lean 4で、指定と個別事務の移譲が必要であること、および第一号法定受託事務の定義が法律又はこれに基づく政令で特に定めることを求める点を形式化した。指定都市の事務に関する972通りと第一号法定受託事務の81通りを、未知の事実を全て真偽に補完する独立評価で照合し、56件の証明を公理依存ゼロで再検査した。50万人ちょうどを排除する変異と、2015年4月施行の規定を前日に適用する変異はLeanが拒否した。モデルの入力には根拠の確認が必要で、抽出した文言やモデルの評価は個別事案の適法性を確定しない。 [モデル](JPVerify/MunicipalDesignation.lean) · [証明の原文対応](evidence/municipal-designation-certificates.json) · [変異テスト](tests/test_municipal_designation.py)

依存ライブラリを固定した上で `python -m pip install --require-hashes -r requirements-census.txt`、`make municipal-designation-audit` を実行する。Pythonのe-Stat読取と日本語の条文・改正操作の紐付けを検証対象の前処理として扱い、Leanカーネルが確かめる範囲は生成された命題と証明項とする。3引用の照会日での本文全体は未復元。次回は未分類・間接改正と施行期日の例外を優先し、該当日の19号全体の版と第2条の定義を照会日に結び付ける。履歴の受入台帳は61引用中25件を復元済み、36件を未検証のまま保持する。 [受入台帳](evidence/historical-recovery-status.json)

空の保存先から990ファイルを取得する再検査は77.46秒。保存済み資料の再検査は20.66秒。子プロセスの最大RSSは空の保存先で406,588 KiB、保存済み資料で405,304 KiBだった。3引用は台帳の未検証件数に含め、各行から調査資料を参照できる。 [受入台帳](evidence/historical-recovery-status.json)

## 地方自治法の施行日の例外と間接改正

2015年4月1日から2017年4月1日までに公布日がある全22件を審査した。地方自治法を直接改めた18件は20条項の改正指示を原文で確認した。残る4件のうち3件は親改正法の条項を照合し、1件は後年に附則へ改正指示を追加した経路をたどった。これらの改正指示には地方自治法の本則第2条と第252条の19の変更が含まれなかった。比較版より前の改正について、施行留保と経過措置が及ぶ範囲は引き続き確認する。 [22件の審査結果と原文](evidence/local-government-transition.json)

平成26年法律第50号附則第4条は、第252条の19第1項第11号の2として「難病の患者に対する医療等に関する事務」を追加した。同法の一般施行日は2015年1月1日だが、附則第1条第2号はこの改正の施行日を2018年4月1日と定める。2017年4月1日の4版と2018年3月31日版では当該号が見つからず、2018年4月1日の2版では公布資料と同じ文言を確認した。e-Govの号番号と本文は、XMLの木構造と独立したストリーミング解析の両方で照合した。Leanの証明対象はこの追加指示の適用と照会日との前後関係で、個別の医療事務の適用や移譲は未判定。 [施行期日の例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140530050.htm#DA00209) · [追加指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140530050.htm#DA00229) · [2018年4月1日のe-Gov版](https://laws.e-gov.go.jp/api/2/law_data/322AC0000000067_20180401_426AC0000000050?response_format=xml)

日本法令索引は、平成28年法律第108号を地方自治法の改正法として載せる。第108号の2016年公布時本文には該当の附則第10条の2がなく、平成29年法律第60号附則第17条が2017年6月16日の公布で追加を指示した。追加された改正指示は地方自治法別表第一の畜産経営の安定に関する法律の項に及ぶ。第60号附則第1条第2号と2018年3月31日のe-Gov版で、当該附則の施行日を照合した。条約の発効を参照する一般施行条項には後続改正があり、条約関連の個別適用は未判定。 [2016年の公布資料](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19220161216108.htm#DA00563) · [2017年の追加指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19320170616060.htm#DA00277) · [2018年3月31日のe-Gov版](https://laws.e-gov.go.jp/api/2/law_data/322AC0000000067_20180331_428AC0000000108?response_format=xml)

平成26年法律第42号の本則改正の全152段落を原文に固定し、条番号を指定する指示、挿入される条の番号、章節款を対象にした指示を点検した。同法が第252条の21の次に加えた4条と、それを改める平成26年法律第76号附則第21条を結び付けた。同附則が改めたのは挿入される第252条の21の2の一部で、指定都市の事務区分を定める第252条の19第1項の列挙とは区別できる。 [第42号の挿入指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140530042.htm#CA00086) · [第76号の間接改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140620076.htm#DA00159)

連続条項の抽出を修正し、475件の資料から改正ブロックを425件抽出した。前回の411件に14件を追加した。22件の陰性例と別途原文で確認した4件の陽性例で条番号マーカーを評価したところ、真陽性4件、偽陽性2件、真陰性20件、偽陰性0件だった。偽陽性は別の条を改める指示に書かれた引用。今回の22件に含まれる直接改正の20条項は抽出器でも全て把握できた。この評価は目的に合わせて選んだ26件の範囲に限り、全国の法令に対する精度は推定しない。 [評価ラベルと集計](evidence/local-government-transition.json)

`make local-government-transition-audit` で取得資料と39件の公理依存ゼロのLean証明を再検査できる。改正の除外、施行日の前倒し、監視対象条を含む範囲、監視対象条を含む章への改正を混入した変異を拒否した。照会期間より前に公布された453件には未審査の条項や施行規定が残る。地方自治法の3引用は履歴台帳で未検証とし、第252条の19の2引用に施行監査の証拠を追記した。 [証明の原文対応](evidence/local-government-transition-certificates.json) · [履歴台帳](evidence/historical-recovery-status.json)

空の保存先から公的資料995ファイルを取得して39件の証明まで再検査した実行は70.06秒。保存済み資料のオフライン再検査は22.02秒。両実行を通した子プロセス最大RSSは287,032 KiBだった。 [再検査コマンド](Makefile)

次の照会期日には2010年4月1日と2015年4月1日を優先する。照会日前の目録のうち、e-Gov附則の一般条項から計算した固定日または施行上限が照会日より後になるものは、2010年に2件、2015年に5件あった。平成21年法律第47号と第79号の地方自治法改正指示は別表第一を対象にする。一般条項の上限は施行日の確定に使えず、一般施行日前後に別日が指定される条項、附則に日付を持たない記録、未対応の記述も審査対象に含める。 [自然公園法等改正法附則第10条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17120090603047.htm#DA00308) · [入管法等改正法附則第42条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17120090715079.htm#DA00559)

## 地方自治法の施行日を条項ごとに照合

475件の改正について、e-Govの4版に載る附則の冒頭文を版IDと位置情報に結び付け、一般施行条項を調べた。417件で固定日または施行の上限を抽出できた。一般条項を解釈できなかった39件、一般条項の情報がない17件、公布前の日付を記す2件を区別した。施行日と別に適用条件を記す15件では、適用に関する文言を原文のまま保持した。一般条項の集計から個別の改正指示の施行日は推定しない。 [475件の仕分けと照会日別の内訳](evidence/local-government-commencement.json)

10の改正法の12条項について、衆議院の改正指示と施行期日の例外を照合した。自然公園法等改正法による別表の変更は2010年4月1日、食品表示法による別表の変更は2015年4月1日。いずれも照会日と同日で、関連する施行令から確認した。がん登録推進法による別表への追加は2016年1月1日、地方公務員法等改正法による第138条と第172条の変更は2016年4月1日。後者は教育公務員特例法施行令と災害対策基本法施行令が同じ日付を記す。 [自然公園法施行令](https://laws.e-gov.go.jp/law/332CO0000000298) · [食品表示法の委任政令](https://laws.e-gov.go.jp/law/427CO0000000068) · [がん登録等の推進に関する法律施行令](https://laws.e-gov.go.jp/law/427CO0000000323) · [教育公務員特例法施行令](https://laws.e-gov.go.jp/law/324CO0000000006) · [災害対策基本法施行令](https://laws.e-gov.go.jp/law/337CO0000000288)

入管法等改正法（平成21年法律第79号）は、附則第42条で地方自治法別表第一に当該法律の行を加え、附則第43条で同じ行の事務の列を改めた。関連政令と法務省令は、第42条を含む例外の日付を2012年1月13日、第43条に及ぶ一般施行日を2012年7月9日と記す。1月13日から7月8日まで、この追加指示が掲げる文言は「附則第二十七条第一項の規定により市町村が処理することとされている事務」。7月9日の置換を再生すると、2017年4月1日のe-Gov同日4版の事務欄と一致した。Leanの再生は当該行が初めは存在しないという前提を明示しており、対象期間における別表全体や個々の行政処理は未検証。 [附則第42条・第43条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17120090715079.htm#DA00559) · [関連政令](https://laws.e-gov.go.jp/law/423CO0000000421) · [関連省令](https://laws.e-gov.go.jp/law/423M60000010043)

一般施行日だけを使うと結果が変わる実例を3件確認した。入管法等改正では第42条の追加が遅れて反映され、難病医療の事務を掲げる第11号の2は本来の施行日より早く反映される。社会福祉法等改正法の附則第36条による別表改正は2016年4月1日に施行され、2017年4月1日の一般施行日まで保留すると判定を誤る。 [3件の比較と論証](evidence/local-government-commencement-certificates.json) · [社会福祉法等改正法の附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160331021.htm#DA00854)

日本国憲法の改正手続に関する法律の附則第5条による別表の追加は、2010年4月1日の照会より後の2010年5月18日に施行された。衆議院原文の法令番号欄には「▼▼▼」が残り、e-Govの4版には平成19年法律第51号が入る。事務欄の文言は4版とも一致した。資料間の表記差として記録し、法的欠陥の認定は保留した。 [衆議院原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16620070518051.htm#DA00579) · [施行令](https://laws.e-gov.go.jp/law/422CO0000000135) · [別表の照合](evidence/local-government-commencement.json)

`make local-government-commencement-audit` は施行日割当と境界、別表行の挿入と文字列置換、資料間の本文一致に関する94件のLean証明を再検査する。例外の条番号を取り違えた場合、同じ条項に例外を二重に割り当てた場合、置換対象を変更した場合を変異テストで拒否した。照会日に使われた地方自治法本文の全体は3引用とも未復元で、履歴台帳の復元件数は61件中25件、未検証36件を維持する。 [証明、版の対応、Lean入力ハッシュ](evidence/local-government-commencement-certificates.json) · [履歴台帳](evidence/historical-recovery-status.json)

空の保存先から公的資料1,004ファイルを取得し、目録・変更範囲・施行日の監査を再検査した実行は75.81秒。保存済み資料のオフライン再検査は25.37秒。子プロセスの最大RSSは299,024 KiBだった。次の作業では、平成11年法律第87号の公布から2010年4月1日の照会までに公布された176件を優先する。目録にある規定が本文全体に及ぶかを検証するため、後に追加された条を含む改正範囲と、公布時期が早い改正の施行・適用の例外を追跡する。 [監査コマンド](Makefile) · [照会と改正目録](evidence/local-government-history.json)

## 地方自治法第2条第9項第1号の改正履歴

1999年7月16日から2010年4月1日までの改正目録176件を、対応する衆議院本文のハッシュとともに再点検した。e-Govと日本法令索引の両方にあるものが173件、日本法令索引のみに2件、e-Govのみに1件。165件では確認した公布時の改正指示の対象が第2条第9項第1号の文言と重ならなかった。121件は既存の限定的な改正構文で処理し、44件は原文の開始・終了位置とハッシュを固定して、附則の項、適用する法令の列挙、表の置換、章節見出しなどを審査した。別に定義の追加1件と附則条番号の移動1件を確認し、9件を未解決として各理由を保存した。 [全176件の判定と原文の位置](evidence/local-government-definition.json) · [審査した原文範囲](research/local-government-definition.json)

平成11年法律第87号は旧第11項の次に4項を追加し、旧第3項と第8項から第10項を削除した。追加した2番目の項は第9項に移り、その第1号が第一号法定受託事務の定義を置く。附則第1条の例外のうち地方自治法に関係する3件は、別の条または別表第一を対象とした。一般施行日は2000年4月1日で、追加された第1号の文言は2017年4月1日のe-Govの4版と一致した。日本法令索引が同じ改正に付記する平成11年法律第122号附則第8条は、地方自治法の別表第一・第二の公職選挙法の行と公職選挙法の改正指示を変更する。2010年当日の地方自治法本文の復元には、さらに後続改正と経過措置の確認を要する。 [定義の追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#CA00014) · [施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06179) · [照合した4版](evidence/local-government-definition.json)

平成11年法律第160号第173条は本則中の「自治大臣」「自治省令」の一括置換を指示した。Leanで当該第1号の原文に両方の語が出現しないことを文字単位で確認した。平成16年法律第63号の地方自治法別表第一への追加指示は公布時の附則第5条にあり、平成19年法律第60号第1条がそれを第6条へ移した。新設の附則第5条は刑事手続の調整を定める。平成11年法律第186号のHTMLでは附則第14条のうち別表第一を改める段落にスタイル指定がない。本文領域にある法令用アンカーで段落を取り込み、8法令で拾った段落の差分を記録した。 [中央省庁等改革関係法施行法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h146160.htm) · [スタイル指定のない改正段落](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h146186.htm#DA00147) · [原文と175件の証明の対応](evidence/local-government-definition-certificates.json)

`make local-government-definition-audit` は公的資料を取得して証拠とLean入力を再生成し、175件の公理依存ゼロの証明を再検査する。テストでは監視対象を含む範囲、誤った項番号、定義に出現する一括置換語、目録にある公布資料の欠落を混入させて拒否を確認する。Leanに渡す改正範囲はパーサーと明示した原文審査に依存する。原文に基づく独立の精度推定と対象照会日の法的適用は未了。 [証明ソース](evidence/cases/LocalGovernmentDefinitionCertificates.lean) · [再検査手順](Makefile)

次は、残る9件について改正先の改正法をたどり、条番号が異なる目録と公布資料を照合する。平成18年法律第8号の衆議院本文には附則第9条に続く第10条にも地方自治法の別表改正が記載されている。日本法令索引の対応記録は第9条を挙げるため、第10条の成立後の版と施行根拠を確認する。1999年7月16日より前の200件についても、後日に効力が生じる条項と経過措置を切り分ける。地方自治法の照会3件は履歴台帳で引き続き未検証。 [対象目録](evidence/local-government-definition.json) · [附則第9条と第10条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060331008.htm#DA00194) · [履歴台帳](evidence/historical-recovery-status.json)

間接改正を追う際は、平成16年法律第165号附則第4条と平成17年法律第87号第242条がともに平成16年法律第88号を参照する経路から着手する。平成17年法律第89号附則第23条と平成18年法律第46号第8条には都市再生機構法の附則第26条を改める指示があるため、同条が保持または参照する地方自治法の版を調べる。平成17年法律第102号第124条が改めるのは平成14年法律第65号であり、同法の本則第1条と附則第14条・第61条の改正経路も合わせて確認する。平成20年法律第9号附則第2条は平成20年法律第23号の改正指示を編集する。平成12年法律第71号は地方分権推進法のほか複数の関連法を改めるため、e-Gov側の収録理由を条項単位で調べる。 [各公布資料のURL、ハッシュ、未解決理由](evidence/local-government-definition.json)

空の保存先へ公的資料982ファイルを取得し、目録と定義の監査を再検査した実行は80.29秒、子プロセスの最大RSSは404,484 KiB。保存済み資料から定義の監査だけを実行した場合は20.64秒、最大RSSは404,420 KiBだった。 [再検査コマンド](Makefile)

## 地方自治法に及ぶ間接改正と施行期日

2010年照会の改正目録176件のうち、前回未解決だった9件を追跡した。7件で改正法を経由する対象条項を原文に固定し、1件で目録に記載されていない公布条項を確認した。合計173件で確認済みの改正指示から第2条第9項第1号の文言を対象外と判定した。定義を追加した法律と、附則の条番号だけを移した法律はそれぞれ1件。平成12年法律第71号は間接改正の効力が未判定で、2010年4月1日時点の引用先本文の復元と個別事案への適用は未検証のまま。 [176件の更新後の判定](evidence/local-government-definition.json)

平成16年法律第165号附則第4条と平成17年法律第87号第242条はいずれも平成16年法律第88号を改める。地方自治法の第238条と第240条を改める親法令の指示は附則第53条にある。前者で取り込まれる郵政公社法関連の新条は附則第134条で、後者では第242条の2,522段落を衆議院の原文アンカーに固定して附則第53条との重なりを検査した。第242条は親法令の施行期日のただし書も改める。改正前後の例外から附則第53条が外れ、一般条項の法定上限日が2009年6月9日であることを検証した。日本法令索引で平成20年政令第350号を確認したが、e-Gov APIで当該政令本文を取得できなかったため、正確な施行日は未確定。 [親法令の附則第53条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040609088.htm#DA02019) · [会社法整備法第242条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA12888) · [例外の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA14072) · [政令の索引記録](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000115414)

平成14年法律第65号第1条は平成13年法律第75号の附則第2条から第28条までを削除する。削除される附則第4条は地方自治法第238条第1項第6号を改める指示だった。後継法自身の附則第14条・第61条の改正指示も別に追跡した。平成17年法律第102号第124条から同法への依存では、附則の条番号を繰り下げる範囲と、地方自治法に関係する本則第1条・附則第14条・第61条を分けて検査した。 [先行改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15120010627075.htm#DA00367) · [削除指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15420020612065.htm#CA00741) · [郵政民営化整備法第124条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16320051021102.htm#CA00958)

平成17年法律第89号と平成18年法律第46号による都市再生機構法附則第26条の変更を再生した。前者は第1項の他法令参照を更新し、後者は第2項の参照を改正前の地方自治法から改正後の地方自治法へ切り替える。どちらの再生でも参照対象は地方自治法別表第一の行にとどまる。平成20年法律第9号は3月31日の公布時点で4月30日公布の平成20年法律第23号を改める指示を置き、附則第1条ただし書は当該指示を後者の公布日から施行すると定める。公布順と施行の起点を分けた上で、改正の範囲が親法令の附則第97条に達しないことを検査した。 [都市再生機構法の経過措置](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15620030620100.htm#CA00357) · [第2項の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060531046.htm#CA00132) · [公布日を参照する例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16920080331009.htm#DA00011)

平成18年法律第8号附則第10条は公布資料に地方自治法別表第一の改正指示があり、日本法令索引の対応する記事は第9条だけを挙げる。証明対象は両資料の座標差と確認した公布時の変更範囲。残る平成12年法律第71号については、2017年4月1日のe-Govの4版がすべて施行期日の第1条の1文だけを抜粋として収録し、その文が衆議院原文と一致した。 [附則第9条と第10条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060331008.htm#DA00194) · [抜粋に対応する施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h147071.htm#DA00006)

`make local-government-definition-audit` は194件の公理依存ゼロのLean証明を再検査する。本則・附則の同じ条番号を区別し、原文で確認した範囲をもとに検査する。親法令の附則第53条を横切る範囲、親法令の公布日と異なる施行日、置換後の経過措置本文への変更を変異テストで拒否した。構文変換の適用範囲は原文に結び付けた審査箇所に限り、全国の参照精度や法的欠陥の精度は算出していない。 [証明の対応表](evidence/local-government-definition-certificates.json) · [試験と変異](tests/test_local_government_definition.py)

1999年7月16日より前の200件では一般施行条項の解析済みが174件、未対応19件、記載不足7件。解析済みのうち定義の施行日である2000年4月1日以降に固定日・法定上限が及ぶ4件は平成10年法律第54号・第100号、平成11年法律第65号・第86号だった。平成10年法律第100号および平成11年法律第65号については、平成11年法律第87号附則第240条・第243条が追加した別表改正指示を確認したため、次に発効順と例外を追う。 [施行日の調査台帳](evidence/local-government-commencement.json) · [第240条による追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06928) · [第243条による追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06939)

平成12年法律第71号の残る経路では、同法附則第4条が中央省庁等改革関係法施行法の第1307条と第1308条を改める。両条で参照する地方自治法の条項に第250条の9と第251条があり、これらの経過措置への変更を、地方自治法本則を改める同施行法第173条の指示と区別して検証する。別件の証券振替の施行日について、金融庁は株券電子化の実施日を2009年1月5日と記載する。親法令の附則第53条の施行日を確定するには、引き続き政令本文の照合を要する。 [平成12年法律第71号附則第4条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h147071.htm#DA00027) · [中央省庁等改革関係法施行法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h146160.htm) · [金融庁の公表資料](https://www.fsa.go.jp/ordinary/kabuken/index.html)

空の保存先に公的資料982ファイルを取得し、地方自治法の目録と194件の証明を含む定義の監査を再検査した実行は92.87秒、子プロセスの最大RSSは404,272 KiBだった。 [再検査コマンド](Makefile)

## 定義の起点をまたぐ地方自治法の改正

平成12年法律第71号の公布資料34段落を照合し、地方分権推進法、内閣府設置法、中央省庁等改革のための国の行政組織関係法律の整備等に関する法律、中央省庁等改革関係法施行法の4法令に及ぶ変更を確認した。内閣府設置法と地方分権推進法の公布資料も日本法令索引からたどって取得した。中央省庁等改革関係法施行法第1307条・第1308条では、地方分権推進法の参照を加えた後も、地方自治法第250条の9と第251条に関する参照の範囲が維持されることを再生した。これで1999年7月16日から2010年4月1日までの目録176件すべてで、確認した公布時の改正指示の範囲を記録した。174件が第2条第9項第1号の文言を変更する範囲から外れ、ほかの2件は定義の追加と附則の条番号移動。定義の監査は200件の公理依存ゼロのLean証明を再検査する。 [公布資料](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h147071.htm) · [改正範囲と根拠](evidence/local-government-definition.json)

定義の追加前に公布された200件について一般施行条項を再計算した。一般条項から算出した上限が2000年4月1日より前となるものが170件、同日以降に及ぶものが4件、記述未対応が19件、一般条項が確認できなかったものが7件。上限が4月1日より前となる170件にも条項固有の例外や経過措置があり得る。本文まで照合したのは、同日以降に及ぶ次の4件。 [出典と先行200件の判定](evidence/local-government-preinaugural.json)

- 平成11年法律第86号は、定義の追加を公布した平成11年法律第87号より3日前に公布された。第23条は地方自治法第2条第9項第1号を引用し、附則第1条第4号により附則第4条とともに、2000年4月1日と前号に定める日のうち遅い日に施行される。前号の政令指定日が未確定でも、引用条項が定義の施行日より早く始まらないことをLeanで証明した。公布法から得た範囲は2000年4月1日から2002年1月13日まで。施行日を指定した政令の本文はe-Gov APIで未取得のため、実際の施行日とその日の引用先本文は未確定。 [第23条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145086.htm#CA00108) · [附則第1条第3号・第4号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145086.htm#DA00118)
- 平成10年法律第100号の新しい附則第11条の2は、平成11年法律第87号附則第240条が加えた。同時に施行日の例外が「第八条から第十二条まで」から「第八条から第十一条まで、第十二条」に改められ、新しい第11条の2は例外の範囲から外れる。指示の対象は地方自治法別表第一の建築基準法の行。 [親法令の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h142100.htm#DA00625) · [施行条項の置換と条の追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06927)
- 平成11年法律第65号に平成11年法律第87号附則第243条が加えた附則第10条と第11条は、地方自治法別表第一の対応行を改める。親法令の施行期日を置換すると、第11条は2002年4月1日の固定日を定める例外に入り、第10条は一般条項の対象になる。両条を追加した第243条にも個別の施行条項があり、実際の発効順は未確定。 [第243条の置換と挿入](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06939) · [第243条の施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145087.htm#DA06185)
- 平成10年法律第54号の一般施行日は定義の施行日と同じ2000年4月1日。第1条で追加される第281条の2が旧第2条の第4項・第6項を引用する。第17条は別の改正法にある廃棄物処理法の経過措置を削る。第2条の定義と確認した改正対象を区別して検証した。同日施行の規定どうしの優先関係は未判定。 [第281条の2の追加](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h142054.htm#CA00010) · [第17条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h142054.htm#CA00134)

`make local-government-preinaugural-audit` は元の各監査に加え、上記4件について公理依存ゼロのLean証明10件を再検査する。引用条項の施行下限を定義より早める変更、第11条の2を例外に戻す変更、遅い施行上限を持つ法令を審査対象から除く変更を、変異テストで拒否した。2010年4月1日時点の引用先本文、別途の経過措置の適用、先行する残り196件の条項固有の施行時期は未検証。 [証明ソース](evidence/cases/PreInauguralHistoryCertificates.lean) · [根拠の対応](evidence/local-government-preinaugural-certificates.json)

空の保存先から公的資料1,014ファイルを取得し、目録、改正範囲、施行日、定義、先行法令の5監査を再検査した実行は103.21秒、子プロセスの最大RSSは406,120 KiBだった。Leanモジュール追加で変わったハッシュを既存の施行監査の証明一覧に反映し、追随を通常のテストで確認するようにした。公式資料を含む結合テスト132件と、追随を確認する追加テストが通過した。 [再検査コマンド](Makefile) · [証明一覧の整合テスト](tests/test_local_government_commencement.py)

次に先行196件の公布本文で、施行例外と改正対象を対応付ける。「施行期日」の見出しと直後の条項・列挙を使った予備抽出では、ただし書のある候補が53件、定義の施行日以降の日付がある候補が別に1件、一般条項の候補だけが78件、見出しが欠けるか候補が複数のものが64件あった。この集計は審査順を決めるための字句照合。平成11年法律第15号は一般施行日が1999年4月1日で、地方自治法を改める附則第16条の施行日は2000年1月1日。2000年4月1日を指定する別の例外もあるため、日付の出現だけで当該改正の発効を判定できない。 [施行期日の例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145015.htm#DA00243) · [附則第16条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145015.htm#DA00334)

## 先行196件の公布時の施行条項

先行200件のうち詳細確認済みの4件を除く196件すべてで、公布時の施行条項を衆議院の資料から特定した。157件では確認した一般条項とすべての例外の施行日または法定上限が2000年4月1日より前だった。91件では日本法令索引が挙げる地方自治法の直接改正条項を原文と照合し、対象条項ごとに日付または施行期間を割り当てた。そのうち62件はすべての日付が固定日。36件で直接改正の本文から改正対象条を抽出し、うち19件には日付・期間の割当もある。一般条項を比較できた170件では衆議院資料とe-Gov版から得た日付の範囲が一致し、残り26件は比較用の範囲を両資料から得られなかった。件数は別々の検査結果で重複がある。 [196件の証拠と集計](evidence/local-government-early-commencement.json)

平成10年法律第114号附則第32条は、旧地方自治法第2条第3項第6号と第6項第2号を改める。施行され得る最終日が2000年10月2日となる例外は、第8章などと附則第34条を対象にする。附則第32条の改正を例外の両項から除外し、一般施行日の1999年4月1日を割り当てた。平成11年法律第15号では、附則第1条第1号の末尾が地方自治法を改める附則第16条を含む。第2号の2000年4月1日の例外と、他の法律の施行日を参照する4件を含めた全7号を確認し、第16条に2000年1月1日を割り当てた。 [平成10年法律第114号の施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h143114.htm#DA00338) · [旧第2条の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h143114.htm#DA00432) · [平成11年法律第15号の例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h145015.htm#DA00244)

昭和31年法律第163号のただし書が参照する「教育委員会の設置関係規定」を、同年第162号附則第1条の定義と照合した。参照先の本文は対象規定を公布日である1956年6月30日から施行すると定める。第163号の一般施行日は1956年10月1日で、元の施行条項の範囲では両方とも定義の施行日より前。第163号第1条の一部分だけに適用される例外のため、第1条全体に単一の日付を割り当てていない。 [昭和31年法律第163号の例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02419560630163.htm#DA00179) · [選択規定を定義する参照先](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02419560630162.htm#DA00243)

`make local-government-early-commencement-audit` で、公理依存ゼロのLean 4証明250件を再検査できる。公表時の施行日付を変えた入力、例外の重複、範囲が未確定の例外を確定扱いにする入力を拒否する。公布時の資料から一般条項と例外の上限を確認できなかった39件では、範囲の特定や関連法令の施行期日が追加の審査対象になる。後日の改正による施行日の変更、遡及適用、経過措置、2010年4月1日時点の引用先本文は引き続き未検証。 [証明ソース](evidence/cases/EarlyCommencementCertificates.lean) · [根拠の対応](evidence/local-government-early-commencement-certificates.json)

空の保存先に公的資料1,019ファイルを取得し、目録から先行施行期日までの6監査を再検査した実行は123.80秒、子プロセスの最大RSSは404,436 KiBだった。 [再検査コマンド](Makefile)

公布時の全施行日を上限で除外できず、改正対象条の抽出も未確認の31件を次の優先対象とする。日本法令索引の注記が示す後日の改正も追跡する。平成6年法律第2号の公布資料では地方自治法改正が附則第9条にあるが、同年第104号は附則第9条から第16条までを繰り下げ、一般施行日の規定も置換する。平成6年法律第4号の公布資料では地方自治法改正が附則第10条にあり、同年法律第12号はその範囲を含む条番号を繰り下げる。改正前後の条番号を対応付けてから、施行日の参照をたどる。 [平成6年法律第104号の施行条項置換と繰り下げ](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13119941125104.htm#CA02033) · [平成6年法律第12号の繰り下げ](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/12919940311012.htm#CA00019)

## 後続法による施行期日と改正条項の変更

優先31件のうち5件に、後続法または別の公的資料を照合した証拠を追加した。平成6年法律第2号は同年第104号第1条によって地方自治法改正条項が附則第9条から第10条へ移り、施行期日が書き換えられた。第104号第1条は1994年11月25日に施行され、同日の一月後を求める既存の暦月計算で第2号の改正条項は1994年12月25日となる。平成6年法律第4号は同年第12号によって附則第10条から第11条へ移る。施行期日の参照から得られる日付は1995年1月1日。両法の一般施行条項はe-Govの2017年4月1日付4版と一致し、公布時の地方自治法改正対象は、第2号で第84・118・128・144条、第4号で第127・143・184条と別表第三だった。 [後続改正と施行項目の証拠](evidence/local-government-amendment-calendar.json) · [平成6年法律第104号附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13119941125104.htm#DA02049)

昭和25年法律第101号は公職選挙法の1950年5月1日施行を参照する。同年第143号の公布本文は附則第8項を4月30日から適用し、法律全体の施行日は5月15日と定める。公布された5月4日より前の適用日を記録し、第8項の指示から第101号第3条の地方自治法第128条・第144条改正の置換・削除を再生した。官報号外第41号の9頁と10頁を目視し、衆議院本文と照合した箇所を画像のハッシュとともに保存した。 [第101号の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/00719500415101.htm#DA00286) · [公職選挙法の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/00719500415100.htm#DA01074) · [官報9頁](https://dl.ndl.go.jp/pid/2963536/1/15) · [官報10頁](https://dl.ndl.go.jp/pid/2963536/1/16)

第143号についてe-Gov抄録のただし書は「附則第六項」を指し、その項の本文は4版とも収録されていない。現存する4項を同文で照合すると、原文の第6・7・9・10項が抄録の第4・5・7・8項に対応する。前後の一致に基づき、原文第8項に対応する抄録上の番号を第6項とした。公布原文と抄録で番号体系が異なるため、参照解決時に両方を明示する。 [e-Govの比較版と元の項番号の対応](evidence/local-government-amendment-calendar.json)

`make local-government-amendment-calendar-audit` で、改正前後の条番号、施行・適用の日付の順序、抄録の項番号、原文2箇所の置換・削除を含む公理依存ゼロのLean 4証明13件を再検査する。証明の前提には、公布原文から確認した例外の対象範囲、月数の暦月計算、官報画像の目視転記が含まれる。残る優先26件を順に調べる。昭和25年の改正法2件の完全な改正対象、後続法令の網羅性、個別事案への経過措置の適用、2010年4月1日時点の引用先全文は未検証。 [Lean証明](evidence/cases/AmendmentCalendarCertificates.lean) · [証明と資料の対応](evidence/local-government-amendment-calendar-certificates.json)

空の保存先から公的資料1,038ファイルを取得し、7監査の保存済み成果物との一致と各証明を確認した。同時に統合テストを実行していた環境で、再取得を含む実行時間は231.82秒、子プロセスの最大RSSは410,744 KiB。 [再検査コマンド](Makefile)

次の26件のうち、別法令を参照する4件の原文と日付の候補を確認した。電波監理委員会設置法附則第8項と日本電信電話公社法施行法第25条はともに旧地方自治法第156条第5項を変更し、参照先の施行日はそれぞれ1950年6月1日と1952年8月1日。災害対策基本法等の一部を改正する法律の施行条項は災害対策基本法を参照し、同法施行令のe-Gov版が1962年7月10日を明記する。都市再開発法は都市計画法を参照し、都市計画法施行法第1条が委任する先の施行期日は、都市計画法施行令のe-Gov版では1969年6月14日と明記される。4件の照合候補は後続の変更、例外の対象、施行期日を定める政令の原文を検査してから監査結果に反映する。 [電波法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/00719500502131.htm#DA00395) · [日本電信電話公社法](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/01319520731250.htm#DA00283) · [災害対策基本法施行令の比較版](https://laws.e-gov.go.jp/api/2/law_data/337CO0000000288_20261102_508CO0000000305?response_format=xml) · [都市計画法施行法第1条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/05819680615101.htm#CA00004) · [都市計画法施行令の比較版](https://laws.e-gov.go.jp/api/2/law_data/344CO0000000158_20261124_508CO0000000355?response_format=xml)

## 別法令を参照する施行期日と旧法適用

優先26件のうち4件で、地方自治法を改める条項の施行日と改正対象を対応付けた。電波監理委員会設置法附則第8項と日本電信電話公社法施行法第25条は、公布本文をたどるとそれぞれ1950年6月1日と1952年8月1日。両条項が変更するのは旧地方自治法第156条第5項で、公社法施行法第1条には公布日施行の例外がある。災害対策基本法等の一部を改正する法律第2条は旧地方自治法第160・204条、都市再開発法附則第6条は旧第281条を改める。両条項の施行日は、参照先の施行令に明記された日により1962年7月10日と1969年6月14日を採用した。 [4件の出典と版・条項の対応](evidence/local-government-linked-commencement.json)

施行日までの範囲で日本法令索引が示す改正関係10組を公布本文と照合した。都市再開発法では、附則第21条だけが公布日の1969年6月3日に都市計画法施行法を改める。地方自治法改正の附則第6条と都市計画法改正の附則第20条には6月14日を割り当てた。都市計画法第76条には1968年6月15日の先行施行があり、都市再開発法の附則第1条が参照する都市計画法の一般施行とは別の指定として扱った。 [都市再開発法附則第1条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/06119690603038.htm#DA00661) · [都市計画法施行法第1条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/05819680615101.htm#CA00004)

都市再開発法附則第22条は、附則第4条第1・2項の条件に該当する既存の市街地改造事業や防災建築街区造成組合などについて、地方自治法を含む9法令に従前の例を適用する。施行日以降も、条件に該当すれば旧法が選ばれ、事実関係を確認できない場合は適用法を未確定とする。災害対策基本法等の一部を改正する法律では、第3条のうち災害救助法第36条を改める部分の施行日と昭和37年度分の国庫負担金への適用条件も原文どおり別々に保存した。 [都市再開発法附則第4条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/06119690603038.htm#DA00669) · [附則第22条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/06119690603038.htm#DA00830) · [災害対策基本法等の改正法附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04019620508109.htm#DA00100)

昭和37年政令第287号と昭和44年政令第157号は、国立公文書館の御署名原本の目録と日本法令索引で同定した。画像の取得はHTTP 403のため未検査。採用した日付の根拠は、e-Gov施行令の原附則に残る明示日と、公布本文が定める委任期間との一致。`make local-government-linked-commencement-audit` が日付の範囲、条項別の例外、経過措置の形式化を含む24件の公理依存ゼロのLean証明を再検査する。施行日検査の優先対象は残り22件。施行後の本文変遷、個別事案への経過措置、2010年4月1日時点の引用先本文は引き続き未検証。 [昭和37年政令第287号の目録](https://www.digital.archives.go.jp/api/iiif/675757/manifest.json) · [昭和44年政令第157号の目録](https://www.digital.archives.go.jp/api/iiif/684026/manifest.json) · [証明と資料の対応](evidence/local-government-linked-commencement-certificates.json)

空の保存先に公的資料1,116ファイルを取得し、関連する8監査を再実行した。保存済みの成果物と一致し、最後の監査で24件のLean証明を再検査した。実行時間は169.89秒、子プロセスの最大RSSは403,428 KiB。 [再検査コマンド](Makefile)

次は、一つの改正段落に異なる施行日の操作を含む例を優先する。昭和38年法律第99号は、旧地方自治法第2条第3項の複数の号と第5項第4号を一段落で改める一方、附則第1条では第3項第8号の交通安全に関する変更を公布日施行として選び出す。施行条項はe-Govの比較4版すべてと同文。個別の置換に施行日を割り当て、1964年1月1日・4月1日の別系統と1964年度予算・決算への適用条件を追う。 [第2条の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00011) · [公布時の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#DA00616)

昭和39年法律第169号は、同法公布時に都が処理していた清掃事務について、別法で日付を定めるまで第281条第2項第15号の改正を留保した。衆参両院の委員会で修正提案者が対象範囲を説明している。昭和49年法律第71号は第281条第2項の全文を置き換え、廃棄物処理法の読み替えを附則第24条で維持した。平成10年法律第54号第17条が同附則第24条を2000年4月1日施行で削除する。1964年の留保条項を施行させた独立の法律があるかは未確認で、1974年と1998年の原文が確立する制度変更を手掛かりに調べる。 [昭和39年法の第15号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04619640711169.htm#CA00023) · [衆議院の修正提案理由](https://kokkai.ndl.go.jp/txt/104604720X04419640514/114) · [昭和49年法附則第24条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/07219740601071.htm#DA00407) · [平成10年法第17条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/h142054.htm#CA00134)

## 昭和38年改正の操作別施行日と法令番号の不一致

昭和38年法律第99号の旧地方自治法第2条に対する公布本文1段落について、5つの置換指示から7つの項・号を抽出した。「同項」「同条」に先行する条項を引き継ぎ、第3項第4号から第6号までを含端で展開した。交通安全を加える第3項第8号は1963年6月8日公布施行。そのほかの6箇所は、施設、収入の徴収、基金の変更を附則第1条の公布施行・予算関係の列挙と照合し、残余の改正規定として1964年4月1日を割り当てた。公布本文の施行条項は、取得したe-Govの4版に収録された同法の附則と一致した。 [改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00011) · [原文、分類根拠、日付](evidence/local-government-phased-amendment.json)

新第209条「会計の区分」は、同じ附則の予算関係の列挙と予算・決算の適用条件の両方に対応する。施行日は1964年1月1日、対象となる予算・決算は1964年度分以降。新第208条による地方公共団体の1964年度は1964年4月1日に始まる。既設特別会計、1963年度までの予算・決算に従前の例を適用する条項を原文付きで記録した。 [第208条・第209条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00091) · [附則第1条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#DA00616) · [政府委員による施行段階の説明](https://kokkai.ndl.go.jp/txt/104314720X01819630509/2)

この期間に公布された地方自治法改正を日本法令索引から調べると1件あり、老人福祉法附則第7条は旧第2条第3項第6号及び第5項第4号の老人福祉施設に関する語句を改める。同法附則の施行期間は1963年7月11日から8月11日までで、同じ項・号に対する昭和38年法律第99号の1964年4月1日施行より前に終わる。当時の条項全文の復元では両方の改正が必要となる。今回再生した文字列は昭和38年法律第99号の公布本文に明記された置換前後の語句。 [老人福祉法附則第1条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630711133.htm#DA00135) · [附則第7条と改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630711133.htm#DA00144)

衆議院の公開本文冒頭は「地方自治法（昭和二十二年法律第七十六号）」と表示する。日本法令索引では地方自治法は第67号、第76号は日本国憲法の施行に伴う刑事訴訟法の応急的措置に関する法律。改正先の同定には、本文の法令名、日本法令索引の第67号への改正関係、e-Govにおける改正法附則の一致を使い、公開本文の番号不一致もソースの所見として保持した。国立公文書館の御署名原本は目録を確認し、画像はHTTP 403で取得できなかった。原本の法令番号の表記は未確認。 [衆議院の公開本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00002) · [第67号の日本法令索引](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000038849) · [第76号の日本法令索引](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000038863) · [御署名原本の目録](https://www.digital.archives.go.jp/api/iiif/683319/manifest.json)

`make local-government-phased-amendment-audit` で、項・号の範囲、施行日、置換前後の語句、会計年度、重なる改正の時間順を扱う29件の公理依存ゼロのLean 4証明を再検査する。22件の優先対象のうち、今回のような施行日照合の証拠を追加していないものは残り21件。昭和38年法の全改正操作、1963年・1964年の第2条全文、個別の予算・決算への適用、2010年4月1日時点の引用先本文は未検証。 [証明ソース](evidence/cases/PhasedAmendmentCertificates.lean) · [証明と根拠の対応](evidence/local-government-phased-amendment-certificates.json)

空の保存先から公的資料1,125ファイルを取得し、関連する9監査の保存済み成果物との一致を確認した。所要175.18秒、子プロセスの最大RSSは408,804 KiB。地方自治法の改正目録475件を追加で読み、衆議院HTMLの正規化後の段落で「地方自治法（法令番号）の一部を次のように改正する。」に一致する箇所を抽出した。342文書・343箇所のうち342箇所が第67号で、第76号の1箇所は昭和38年法律第99号。法令番号を省略する書式や、別の言い回しで改正を指示する書式はこの比較の範囲外。 [475件の目録](evidence/local-government-history.json) · [第76号の箇所](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00002)

旧第2条の全文復元に向け、昭和23年法律第179号が旧第3項第4号から第6号と第8号を新設した本文、昭和31年法律第147号が旧第5項第4号を新設した本文を確認した。老人福祉法の施行期日を定める昭和38年政令第246号を国立公文書館の目録で同定した。同日公布の老人福祉法施行令第247号は自らの施行日を1963年8月1日と明記する。第246号の本文との照合前のため、今回の旧第2条の監査は老人福祉法附則の施行期間を用いている。 [昭和23年法の新設規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/00219480720179.htm#CA00003) · [昭和31年法の新設規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02419560612147.htm#CA00013) · [政令第246号の御署名原本目録](https://www.digital.archives.go.jp/api/iiif/683135/manifest.json) · [施行令第247号の比較版](https://laws.e-gov.go.jp/api/2/law_data/338CO0000000247_20260401_508CO0000000060?response_format=xml)

## 旧第2条の施設事務二号の全文復元

1948年7月20日から1964年4月1日までに公布された地方自治法改正の目録68件を対象に、衆議院の公布資料から73の改正範囲を確認した。同条第3項第6号は昭和23年法律第179号が挿入した全文、第5項第4号は昭和31年法律第147号が挿入した全文を起点とした。法令全体に及ぶ昭和35年法律第113号の大臣名の置換も、二号の再現本文に該当語句があるか照合した。 [第3項第6号の新設本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/00219480720179.htm#CA00010) · [第5項第4号の新設本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02419560612147.htm#CA00013) · [68件の改正範囲と本文](evidence/local-government-facility-text.json)

第3項第6号では、昭和27年法律第306号による施設名の置換と、老人福祉法による「養老施設」の削除・「老人ホーム等の老人福祉施設」の追加を順に適用した。第5項第4号では老人福祉法が「養老施設」を「老人ホーム」に置き換えた。両号で昭和38年法律第99号の「営造物」から「施設」への置換が1964年4月1日に施行される。これらの6操作から1964年3月31日と4月1日の二号の全文を再現した。 [昭和27年の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/01319520815306.htm#CA00011) · [老人福祉法の操作](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630711133.htm#DA00145) · [昭和38年の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04319630608099.htm#CA00011)

昭和31年政令第253号の附則は、昭和31年法律第147号のただし書に係る部分を除いた施行日を1956年9月1日と明記する。第5項第4号の新設日に採用し、期間内に施行期日を指定する政令第252号も国立公文書館の御署名原本の目録で同定した。昭和27年法と老人福祉法の施行日は公布本文の法定期間を用いた。1952年9月1日や1963年8月1日のように採用した期間の内側にある照会では、本文を未確定とした。12日付×2号の24照会のうち16照会を復元した。 [政令第253号を含むe-Gov版](https://laws.e-gov.go.jp/api/2/law_data/322CO0000000016_20261001_508CO0000000274?response_format=xml) · [政令第252号の目録](https://www.digital.archives.go.jp/api/iiif/678904/manifest.json)

`make local-government-facility-text-audit` で、改正目録、施行日根拠、全文の置換、未確定の照会を含む26件の公理依存ゼロのLean 4証明を再検査する。検査対象は公布本文を基に復元した二号の本文。当時の独立した統合版との全文照合、昭和27年法と老人福祉法の期間内の施行日、旧第2条の他の項・号、個別事案への適用、2010年4月1日時点の引用先全文は未検証。 [証明と資料の対応](evidence/local-government-facility-text-certificates.json)

空の保存先から公的資料1,131ファイルを取得し、関連する10監査を再実行した。保存済み成果物と一致し、最後の監査では26件のLean証明を再検査した。実行時間は207.09秒、子プロセスの最大RSSは422,948 KiB。 [再検査コマンド](Makefile)

同時代の統合版との比較候補として、自治省行政局監修『地方自治小六法』昭和40年版（1964年刊）を同定した。目録では地方自治法本文は9頁から収録されている。国立国会図書館のデジタル版は館内限定公開で、図書館・個人送信の対象外と案内されているため、本文は未照合。次の作業では、比較版が採録する時点の確認と、令の参照から日付を特定する作業を進め、1952年の置換と老人福祉法の施行期間を絞り込む。 [国立国会図書館の書誌と目次](https://dl.ndl.go.jp/pid/1336223)

### 昭和27年改正と老人福祉法の施行日

昭和27年法律第306号の一般施行日は1952年9月1日と照合した。名古屋地方裁判所判決の「第五 当裁判所の判断」では、第138条の4の新設規定は8月15日に公布され、9月1日に施行されたと認定している。第306号の公布本文で同じ条の新設と附属機関に関する第3項を確認した。第306号の一般施行条項にはただし書がなく、本文で他の施行日の指定も確認されなかった。同日公布の地方自治法施行令改正政令第345号にも9月1日の施行日があり、第210条の6・第210条の7に対する別の適用条件を保持した。施行期日を定める政令第344号は公布日と御署名原本目録を確認した。 [名古屋地裁判決PDFの11頁](https://www.courts.go.jp/assets/hanrei/hanrei-pdf-16147.pdf#page=11) · [新設規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/01319520815306.htm#CA00093) · [一般施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/01319520815306.htm#DA00870) · [政令第344号の目録](https://www.digital.archives.go.jp/api/iiif/682796/manifest.json)

老人福祉法の一般施行日は1963年8月1日と照合した。厚生事務次官通達（昭和38年7月15日、発社第235号）は、同法の公布日・法令番号、施行期日を定める政令第246号、施行令第247号を挙げ、8月1日から施行されると記す。e-Govの施行令第247号の原附則および厚生省『厚生白書』昭和38年度版の記載も同じ日付を示す。選挙規定の適用日を別に定める原附則の文言と、政令第246号の御署名原本目録を保持した。 [厚生事務次官通達](https://www.mhlw.go.jp/web/t_doc?dataId=00ta4203&dataType=1&pageNo=1#e000000012) · [施行令第247号](https://laws.e-gov.go.jp/api/2/law_data/338CO0000000247_20260401_508CO0000000060?response_format=xml) · [厚生白書のPDF 8頁](https://www.mhlw.go.jp/toukei_hakusho/hakusho/kousei/1963/dl/09.pdf#page=8) · [政令第246号の目録](https://www.digital.archives.go.jp/api/iiif/683135/manifest.json)

日本法令索引の各改正沿革も確認した。昭和27年法律第306号および昭和31年法律第147号には改正の登録がなく、老人福祉法の最初の登録は1966年6月25日。索引に載らない訂正や施行期日政令の本文は、この照合の範囲外。 [昭和27年法の沿革](https://hourei.ndl.go.jp/law/api/v1/detail/history?lawId=0000045158) · [昭和31年法の沿革](https://hourei.ndl.go.jp/law/api/v1/detail/history?lawId=0000048771) · [老人福祉法の沿革](https://hourei.ndl.go.jp/law/api/v1/detail/history?lawId=0000054981)

旧第2条第3項第6号を1952年8月31日と9月1日で照合すると、「託児所、養老院、慈善院、少年教護施設」を含む列挙が「保育所、養護施設、教護院等の児童福祉施設」などに変わる。1963年7月31日と8月1日の照合では第3項第6号・第5項第4号の双方で「養老施設」がなくなり、前者に「老人ホーム等の老人福祉施設」、後者に「老人ホーム」が入る。14日付×2号の28照会のうち22照会を復元した。残り6照会は各号の追跡起点より前。採用した一般施行日4件に未確定の期間は残っていない。 [照会と出典](evidence/local-government-facility-text.json)

`make local-government-facility-text-audit` は、ハッシュを固定した裁判所PDFの11頁をPopplerの `pdftotext` で読み、厚生労働省のHTMLを段落IDで抽出する。e-Govおよび公布本文との照合に加え、32件の公理依存ゼロのLean証明を再検査する。施行の根拠資料同士の異なる日付、公布本文の誤った新設条、判決の別ページ、通達の別段落を変異テストで拒否した。Leanで検査するのは、入力した日付同士の一致、法定期間内に収まること、適用した置換と全文照会。判決が扱った第138条の4と同じ一般施行条項で第2条の置換を日付づける判断は、公布本文に照らした史料上の対応付け。政令第344号と第246号の署名原本本文、同時代の統合版全文、旧第2条の他の条項と個別事案への適用は未照合。 [ソースの検証](jplaw/facility_text.py) · [証明と資料の対応](evidence/local-government-facility-text-certificates.json) · [変異テスト](tests/test_facility_text.py)

空の保存先から関連10監査を再実行し、公的資料1,144ファイルから保存済み成果物と一致する結果を得た。所要198.13秒、子プロセスの最大RSSは427,640 KiB。対象6テストと、公式資料を含む全157テストが通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48184181392)

次の反復に向け、旧e-Govの地方自治法HTMLを保存したウェブアーカイブの4件を取得した。2010年3月4日、2011年5月11日、2015年3月12日、2015年4月2日のUTC取得記録で、全件の本文SHA-1がアーカイブのCDX索引に一致した。旧HTMLの同一アンカーから抽出した第2条第9項第1号は4件とも平成11年法律第87号の導入本文と一致し、2015年の2件はHTML全体も同一だった。ページは「最終改正までの未施行法令」を別に表示するため、取得時刻を条項の施行日や本文の基準日として採用するには追加の検査が必要。2010年1月から2011年5月の当該URLの索引には、2010年4月の取得記録がなかった。全国の旧e-Gov HTMLを一括列挙する試行は35秒で応答が得られなかったため、取得可能な法令数は未測定。次は法令URLごとに取得記録を保存し、2010年・2015年の照会日を挟む改正と照合する。 [2010年3月のHTML](https://web.archive.org/web/20100304141703id_/http://law.e-gov.go.jp:80/htmldata/S22/S22HO067.html) · [2011年5月のHTML](https://web.archive.org/web/20110511233146id_/http://law.e-gov.go.jp/htmldata/S22/S22HO067.html) · [2015年3月のHTML](https://web.archive.org/web/20150312225133id_/http://law.e-gov.go.jp:80/htmldata/S22/S22HO067.html) · [2015年4月のHTML](https://web.archive.org/web/20150402090035id_/http://law.e-gov.go.jp/htmldata/S22/S22HO067.html)

## 旧e-Gov保存版の本文と施行日の照合

旧e-Govの地方自治法HTMLについて7件の取得記録を固定した。CDX索引の元URL・取得時刻・SHA-1と、保存した応答のSHA-256を照合し、7件のHTMLが5種類の本文バイト列に対応することを確認した。取得時刻はUTCで保持し、施行日との順序比較は日本標準時の日付で行う。第2条第9項第1号と第252条の19第1項を、条文と号のアンカー・番号・親子関係で抽出する。旧HTMLの附則には対応する開始タグのない閉じDIVが18～22件あり、位置を記録した。附則の本文は今回のHTML抽出で検証していない。 [取得台帳と抽出結果](evidence/local-government-archived-text.json) · [検証対象の指定](research/local-government-archived-text.json)

**2015年4月2日の保存版には、同年4月1日に施行された第252条の19第1項第8号の2と第9号の2が欠けていた。** ページは両改正法を「未施行」と表示し、同年3月13日（日本標準時）の保存版と全バイトが一致した。日本法令索引の沿革では、両改正法について2015年4月2日までに公布された後続改正の登録はなかった。7月6日の保存版には両号があり、生活困窮者自立支援法附則第4条と平成26年法律第51号附則第10条に記載された文言と一致した。両号を3月の17号に挿入して得た19号と冒頭文は、7月・2016年3月・2016年4月の保存版および2017年4月1日のAPI同日4版と一致した。2015年4月2日の所見は保存版の表示と公布本文が定めた施行日との不一致。実際に表示が更新された日時は未確定。 [4月2日の保存版](https://web.archive.org/web/20150402090035id_/http://law.e-gov.go.jp/htmldata/S22/S22HO067.html) · [7月6日の保存版](https://web.archive.org/web/20150706040720id_/http://law.e-gov.go.jp/htmldata/S22/S22HO067.html) · [第8号の2の公布本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/18520131213105.htm#DA00105) · [第9号の2の公布本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/18620140604051.htm#DA00341) · [生活困窮者自立支援法の沿革](https://hourei.ndl.go.jp/law/api/v1/detail/history?lawId=0000130910) · [平成26年法律第51号の沿革](https://hourei.ndl.go.jp/law/api/v1/detail/history?lawId=0000132799)

2010年と2011年の保存版で第252条の19第1項第11号の2は「精神保健及び精神障害者の福祉に関する事務」。2018年4月1日施行の挿入が同じ号番号に置く「難病の患者に対する医療等に関する事務」と文言が異なる。版を指定せず同じ条・項・号だけで両者を結び付ける判定には、実データ上の反例がある。一方、第2条第9項第1号の定義は7件すべてで平成11年法律第87号が導入した本文と一致した。 [2010年の保存版](https://web.archive.org/web/20100304141703id_/http://law.e-gov.go.jp:80/htmldata/S22/S22HO067.html) · [2018年の挿入規定](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/18620140530050.htm#DA00229) · [原文の対応](evidence/local-government-archived-text-certificates.json)

`make local-government-archived-text-audit` で、取得元、表示上欠けた2号、挿入の順序、版間の全文一致、同じ号番号の異なる文言を再検査する。15件のLean 4証明に公理依存はない。挿入の省略、施行日のずれ、挿入位置の変更、欠落した号が存在するとの入力をLeanが拒否した。独立した字句照合でも、7件とも第252条の19第1項のアンカーと全号の文言が一致した。3件の照会に比較資料を紐付け、法定施行日と個別事案への適用の審査を経ていない時点本文は復元件数に加えていない。次は未施行と表示された法令を改正目録と結び、照会日時点に効力を持ち得る直接・間接改正を条項単位で照合する。 [監査コマンド](Makefile) · [証明と資料の対応](evidence/local-government-archived-text-certificates.json) · [受入台帳](evidence/historical-recovery-status.json)

空の保存先から1,013ファイルを取得し、改正目録、定義、経過措置、旧HTMLの4監査を実行した。保存済み成果物と一致し、最終監査の15証明を再検査した。所要131.51秒、子プロセスの最大RSSは410,292 KiB。最終版でLeanのビルドと3件のLeanテストファイル、公式資料を含む26モジュール全161テストが通過した。3並列の実行で173.07秒、GitHub CIも通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48186596512)

地方自治法以外の未解決照会のうち、旧URLを推定できる法律28照会（24法律）を優先してCDX索引で予備調査した。法令IDの元号と年を旧e-Govの元号フォルダに、法律番号を `HO` に続く3桁に対応させ、照会日の前後366日で当該URLのHTTP 200のHTMLを検索した。28件すべてで1件以上の取得記録があり、20件で照会日より前と照会日以降の両側に取得記録があった。両側のうち5件は最寄りの取得記録同士のCDX本文ダイジェストが同じ。商工組合中央金庫法では最初にHTTP 429を受け、間隔を置いた再試行で両側の取得記録を確認した。前後のダイジェストが一致した5照会は、少なくとも一方のHTMLを取得して法令名と本文ダイジェストを照合した。うち民事執行法はHTMLのタイトルが「索引検索結果画面」だったが、本文冒頭に法令名と法令番号があり、第156条も確認できた。HTMLタイトルだけでは法令本文を識別できない。現時点の集計は取得候補の実測で、照会日への適用と引用先の復元は未検証。 [受入台帳](evidence/historical-recovery-status.json) · [法律URLの検索例](https://web.archive.org/cdx/search/cdx?url=law.e-gov.go.jp%2Fhtmldata%2FM40%2FM40HO045.html&output=json&from=20060901&to=20080902)

## 旧e-Govの28照会と民事保全法第56条の復元

未解決の法律28照会について、旧e-Govの保存記録53件をCDX索引と本文ハッシュで検査した。47種類の本文バイト列から、対象条・項・号を48件で抽出できた。残り5件はHTTP 200で保存されていた「Request Rejected」の応答で、法令見出しがなかった。影響を受けた3照会では別時点の保存版を取得して照合した。再取得時にアーカイブが別日付の保存版を返す例があったため、5件の拒否応答は初回に得た原バイトを審査入力として保持し、再検査でCDXとSHA-256の両方を照合する。法令の識別には本文の法令名・公布日・法令番号を使い、条項は本則アンカー、印刷番号、項・号の親子関係を照合した。この方法で、HTMLタイトルが「索引検索結果画面」の民事執行法も識別した。 [28照会と53件の取得記録](evidence/legacy-citation-comparison.json) · [法令の見出しを欠く保存記録の例](https://web.archive.org/web/20141006115613id_/http://law.e-gov.go.jp/htmldata/S25/S25HO226.html)

照会日の前後で対象条項を確認できた20件のうち、条項の見出しと文言の並びは19件で一致し、民事保全法第56条の1件で異なった。8件は片側の比較にとどまった。20件のLean証明は、保存時刻と照会日の順序および取得した版間の本文の一致・不一致を検査する。保存版の日付から法定施行日や個別事件への適用を推定する段階は未検証のまま保持した。 [版間の比較](evidence/legacy-citation-comparison-certificates.json)

民事保全法第56条は、2008年9月20日の保存版では本店・主たる事務所と支店・従たる事務所の所在地の登記所を掲げ、2009年2月14日の保存版では本店・主たる事務所の所在地を管轄する登記所と、外国法人の各事務所の所在地を掲げる。平成18年法律第50号第236条の文字列置換を適用すると、後の保存版と2013年1月1日のe-Gov XMLの全文に一致した。第236条を施行日の例外から除外し、同法附則が参照する一般社団法人及び一般財団法人に関する法律の施行日を2008年12月1日と照合した。日付の根拠は厚生労働省が掲載する関連省令の明示日とe-Govの施行令の初版。施行期日政令第275号の本文はAPIで取得できなかったため、日本法令索引で法令の同定を行った。 [第236条と置換指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060602050.htm#CA02071) · [施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16420060602050.htm#DA06187) · [厚生労働省掲載の施行日](https://www.mhlw.go.jp/web/t_doc?dataId=74aa2163&dataType=0&pageNo=1#e000000046) · [日本法令索引の政令目録](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000111099)

早い方の保存版で未施行表示のあるもう一件は平成16年法律第88号。附則第105条の指示は民事保全法第4条第1項を改める。平成17年法律第87号第242条がこの指示中の参照条項を「第三百条第一項」から「第二百七十八条第一項」に改めた後も、改正先は第4条第1項である。二つの保存版に挟まれた期間について日本法令索引に新たな公布の登録はなく、以上の原文を根拠に2009年1月5日の引用先である第56条全文を復元した。旧法が特定の事件に適用されるかは未判定。履歴台帳は61照会中26件復元、35件未検証となった。 [平成16年法附則第105条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040609088.htm#DA02229) · [平成17年法の参照番号変更](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA14137) · [復元全文と出典](evidence/historical-civil-preservation-html-replay.json) · [受入台帳](evidence/historical-recovery-status.json)

`make legacy-civil-preservation-audit` で両資料の再取得と、合計24件の公理依存ゼロのLean証明を再検査する。前後で異なる本文を同一とする入力、第56条の改正を照会日より後へ移す入力、並行改正の対象を第56条とする入力を、変異テストで拒否した。次は保存版の両側が一致した19照会から、法令索引の改正目録と保存版の未施行表示を照合し、公布法と比較版から施行日を確かめられるものを優先する。 [監査コマンド](Makefile) · [民事保全法の証明と根拠](evidence/historical-civil-preservation-html-certificates.json)

空の保存先から2監査を再実行し、外部取得80ファイルと索引で照合した保存済み拒否応答5ファイルで、保存済み成果物と同一の結果を再現した。所要195.06秒、子プロセスの最大RSSは651,312 KiB。最終版でLeanビルドと3件のLeanテストファイル、公式資料を含む27モジュールの全168テストが通過した。3並列のテスト実行は202.03秒。GitHub CIも通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48189740858)

次に審査する一致19照会では、旧HTMLの未施行欄に平成26年法律第91号が11照会、第44号が9照会、平成24年法律第86号が8照会に現れた。共通の施行条項を一度照合し、照会先ごとに原文の改正指示と例外を結び付ける。第91号による2015年5月1日のe-Gov版は、担保附社債信託法の監査資料から参照できる。個別例では、国家行政組織法第8条の前後の保存版に表示される平成24年法律第42号の改正指示が、同法第22条を対象としていた。刑法第4条の2は昭和62年法律第52号による新設と、平成15年法律第122号による引用範囲の改正を原文で確認した。新設時の施行日を参照する二条約と、その後の対象条の変遷を引き続き照合する。 [担保附社債信託法の比較版](evidence/historical-secured-bonds-comparison.json) · [平成26年法律第91号の施行条項](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm#DA01523) · [国家行政組織法への改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120627042.htm#DA00225) · [昭和62年の新設](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10819870602052.htm#CA00007) · [平成15年の改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15620030718122.htm#CA00012)

## 共通改正法の条項別施行と国家行政組織法第8条

前後の保存版が一致した19照会から、平成26年法律第91号・第44号と平成24年法律第86号が未施行欄に現れた12照会を抽出した。照会と改正法の28組を日本法令索引の改正沿革に結び、公布本文の38条項を検査した。35条項の改正対象を、照会先の条を含まない範囲に限定できた。3条項は未確定で、商法・保険業法に関係する中間法の改正2件と、保険業法の枝番号の挿入を含む直接改正1件が残る。法律名だけが印刷された列挙は、直前の列挙にある法令番号・号順・条項指定がすべて一致する場合に限って対応付けた。目次の置換、本文への追記、条項内の参照は、公布本文のアンカーと審査範囲のハッシュで参照できる。 [照会・改正法・公布原文](evidence/shared-legacy-commencement.json) · [審査した公布範囲](research/shared-legacy-commencement.json)

平成26年法律第44号では、条項単位の早期施行と、その中で一般日へ戻る除外を記録した。公布本文が定める2014年5月30日から11月30日までの範囲に対し、金融庁が同じ法令番号と法定期限を示して公表した2014年11月29日を照合した。第91号の一般日は会社法改正の施行日である2015年5月1日。附則が参照する「金商法等改正法」は、第31条の定義では平成25年法律第45号で、その附則第1条第3号の施行を2014年12月1日の改正版と照合した。両日のうち遅い日を用いる例外を検査した。平成24年法律第86号については、一般日2014年3月11日と第3号の2015年9月1日を、対応する法律の改正版でそれぞれ照合した。47件の条項別日程のうち、照会日に施行済み25件、施行前22件だった。 [第44号の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140530044.htm#DA00547) · [金融庁の施行日の公表](https://www.fsa.go.jp/news/26/syouken/20141121-2.html) · [第91号の定義](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm#CA00314) · [第86号の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120912086.htm#DA00188)

確認したすべての関連条項が施行済みとなった日以降にも、未施行欄のリンクが残る保存記録が4件あった。内訳は農業協同組合法で2件、中小企業等協同組合法と信用金庫法で各1件。件数は保存記録と改正法の組を単位とする。これは旧サイトの表示と法定施行日程の差であり、本文への反映、経過措置や個別事案への適用、法令の欠陥はいずれも未判定。 [保存版と施行状況](evidence/shared-legacy-commencement.json)

国家行政組織法第8条では、2012年12月7日と2013年1月6日の旧e-Gov保存版が同じバイト列を持ち、対象条の全文は後年のe-Gov XMLを独立Expatパーサーで読んだ結果とも一致した。この期間に日本法令索引が収録する新たな公布はなく、両保存版が未施行として掲げる平成24年法律第42号の附則第20条は第22条を削除する。その条項の施行日は両保存日より後の2013年4月1日で、附則第1条の例外にも入らない。照会日2013年1月1日の第8条全文を、照合した資料に基づく復元として台帳に追加した。二つの保存版に独立性はなく、照会日当日の統合版、未収録の改正、個別事案への適用は未検証。台帳は61照会中27件復元、34件未検証となった。 [施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120627042.htm#DA00142) · [第22条の削除](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120627042.htm#DA00225) · [復元・原文](evidence/historical-administrative-organization-html-stability.json) · [受入台帳](evidence/historical-recovery-status.json)

`make shared-legacy-commencement-audit legacy-stable-article-audit historical-recovery-status` で資料のハッシュ、証拠台帳、追加した39件の公理依存ゼロのLean 4証明を再検査する。証明は日付の順序、例外対象との関係、抽出範囲、本文一致を検査する。公布原文の審査範囲と条項への対応付けは監査入力に残した。変異テストでは公布原文ハッシュ、間接施行日の順序、条項の範囲、保存版の未施行リンク、比較XML本文を個別に変更して拒否を確認した。既存の広域アーカイブ比較成果物を入力とし、新しい2監査用の公的資料は空の保存先から取得できる。 [証明と資料の対応](evidence/shared-legacy-commencement-certificates.json) · [国家行政組織法の証明](evidence/legacy-stable-article-certificates.json)

次は間接改正2件の対象を、その原改正法の適用条項までたどる。平成26年法律第44号の附則第1条第2号について、金融庁の公表日を証拠として採用した。施行期日政令の原文との独立照合は残る。前後一致の照会のうち、共通改正法の監査が及ばず国家行政組織法第8条の個別復元にも含まれない6件と、片側しかない8件の検証は継続する。

### 再取得と次の原文照合

金融庁資料を含む最終版について、既存の広域アーカイブ比較成果物を入力とし、二つの追加監査を空の保存先から実行した。公的資料33ファイルで保存済み成果物と一致した。所要20.49秒、子プロセスの最大RSSは288,828 KiB。金融庁資料の施行日を法定上限の外に移す入力と、公表資料が引用する期限を変える入力は、資料のハッシュを再計算した場合も拒否した。 [監査コマンド](Makefile) · [日付と資料の対応](evidence/shared-legacy-commencement.json)

次の刑法第4条の2の照会では、2007年8月27日と10月1日の保存版は同じ本文を持ち、両方で未施行欄が空だった。昭和62年法律第52号の施行例外が参照する条約は、日本法令索引の昭和62年条約第3号と第4号に対応する。国連条約集第1463巻の寄託通知は両条約について、日本が1987年6月8日に加入書または批准書を寄託し、7月8日に効力が発生したと記す。外交官等保護条約のオンライン詳細表は、日本の加入日と効力発生日の両方を6月8日と表示する。原寄託通知と詳細表の不一致を記録し、後続改正の検査が済むまでは刑法の照会を復元件数に加えない。国立公文書館からは両条約の御署名原本の目録を取得できた。画像の取得はHTTP 403で止まり、国内資料による本文照合は未了。 [改正法の施行例外](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10819870602052.htm#DA00036) · [外交官等保護条約の寄託通知](https://treaties.un.org/doc/Publication/UNTS/Volume%201463/volume-1463-A-15410-English_French.pdf) · [人質条約の寄託通知](https://treaties.un.org/doc/Publication/UNTS/Volume%201463/volume-1463-A-21931-English_French.pdf) · [国連の参加国詳細表](https://treaties.un.org/Pages/showDetails.aspx?objid=0800000280036d1a&clang=_en) · [第3号の御署名原本目録](https://www.digital.archives.go.jp/api/iiif/4189773/manifest.json) · [第4号の御署名原本目録](https://www.digital.archives.go.jp/api/iiif/4189770/manifest.json)

未解決の間接改正は、平成17年法律第87号では特例有限会社・旧商法特例法等の経過措置、平成17年法律第38号では特定保険業者への新保険業法の読替えや移行措置にある原文まで所在を確認した。次は平成26年法律第91号が指示する置換の前状態を照合し、間接改正の結果が対象条の本文と経過措置のどちらに作用するかを審査する。 [平成17年法律第87号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA00070) · [平成17年法律第38号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050502038.htm#DA00537)

最終版でLeanビルド、3件のLeanテストファイル、公式資料を含む28モジュールの全175テストが通過した。3並列のテスト実行は222.29秒。GitHub CIも通過した。 [再検査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48193608642)

## 刑法第4条の2の全文と条約連動の施行日

2007年9月2日の照会を対象に、1987年の新設から2007年10月1日の保存版まで、日本法令索引の改正14件と2016年版e-Gov XMLに収録された同期間の附則14件を突き合わせた。本文に作用するのは1987年7月8日の新設、1995年6月1日の第1編第1章の全面改正、2003年8月7日の「前三条」から「第二条から前条まで」への置換。2007年8月27日と10月1日の旧e-Gov保存版、2016年6月23日版の独立Expat解析結果は、復元した本文と一致した。引用元のXMLも版ID・ハッシュ・文内の範囲で再検査した。履歴台帳は61件中28件復元、33件未検証となった。 [昭和62年の新設](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10819870602052.htm#CA00006) · [平成7年の章の全面改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13219950512091.htm#CA00060) · [平成15年の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15620030718122.htm#CA00012) · [復元と出典](evidence/historical-penal-provision-replay.json)

昭和62年法附則第1項の例外は、国際的に保護される者に対する犯罪の防止及び処罰に関する条約または人質をとる行為に関する国際条約が日本について効力を生ずる日に、新設部分を施行する。国連条約集第1463巻の両寄託通知をハッシュ固定し、英語・仏語の寄託日と効力発生日を照合した。両通知とも寄託日は1987年6月8日、効力発生日は7月8日。オンライン表では外交官等保護条約の効力発生日が6月8日と表示される。原寄託通知の日付を採用し、オンライン表の日付を与えた場合、6月8日現在の条文の存否に差が出る一方、2007年9月2日の復元本文は一致するとLeanで検査した。資料間の不一致の原因は未確定。 [国内法の施行条項](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10819870602052.htm#DA00036) · [第15410号の寄託通知](https://treaties.un.org/doc/Publication/UNTS/Volume%201463/volume-1463-A-15410-English_French.pdf) · [第21931号の寄託通知](https://treaties.un.org/doc/Publication/UNTS/Volume%201463/volume-1463-A-21931-English_French.pdf) · [参加国別オンライン表](https://treaties.un.org/Pages/showDetails.aspx?objid=0800000280036d1a&clang=_en)

新設法の附則第2項は、日本について効力を生ずる時期と国外で行われた場合の処罰を条約が求めるかどうかで適用を限る。1995年に同項の参照表記が改まり、2004年7月8日に4つのジュネーヴ条約が明記された。二つの間接改正を公布原文から再生すると、2016年版e-Gov附則の本文に一致した。刑法第4条の2の本文復元、附則の文言、条約の日付を区別して記録した。各条約の実質的要件と個別事案への適用は未検証。 [平成7年法律第91号附則第3条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13219950512091.htm#DA00861) · [平成16年法律第115号附則第3条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040618115.htm#DA00035)

`make penal-provision-history-audit historical-recovery-status` で資料のハッシュと照会範囲、4件の公理依存ゼロのLean 4証明、台帳を再検査できる。PDFの照合にはPopplerの `pdftotext` を使う。国連オンライン表はHTMLの生成用フィールドが変わるため、原応答を保存したうえで、条約名・列見出し・日本の寄託行と投影ハッシュを再検査する。条約の日付、改正時系列、保存版の文言、改正範囲、附則の置換を変えた入力はいずれもLeanが拒否した。次は2014年12月1日の刑法第2条について、旧HTMLに未施行と表示された平成25年法律第49号を含む4件の後続改正と8号の本文を照合する。 [監査コマンド](Makefile) · [証明と出典の対応](evidence/historical-penal-provision-certificates.json) · [受入台帳](evidence/historical-recovery-status.json)

既存の広域アーカイブ比較成果物を入力とする追加監査を、空の保存先から再実行した。公的資料84ファイルで成果物と4件の証明が一致した。所要40.33秒、子プロセスの最大RSSは349,048 KiB。先行する共通改正法・国家行政組織法の監査と履歴台帳も再検査した。 [監査コマンド](Makefile)

2014年の刑法第2条に向けて、2007年の二つの保存版から第2条を独立に抽出した。本文と8号の文言は、2014年8月・12月の保存版および2016年版のXMLの文言と一致した。日本法令索引で2007年10月以降に公布された4件について、衆議院の該当改正条項まで取得した。平成25年法律第86号には、刑法本則への附則第2条に加えて、平成19年法律第54号の附則に対する第7条の間接改正がある。施行日を定める平成26年政令第165号と平成28年政令第198号は日本法令索引で同定した。e-Gov APIの政令本文は両方ともHTTP 404で、平成25年法律第86号の施行日を2014年5月20日と明記する関連政令および省令のXMLを確認した。刑法第2条の照会は、これらの施行条項と改正範囲を監査に結び付けるまで未検証とする。 [平成25年法律第86号附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18520131127086.htm#DA00028) · [平成26年政令第165号の索引](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000132540) · [平成28年政令第198号の索引](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000139308)

最終版のLeanビルド、3件のLeanテストファイル、公式資料を含む29モジュールの全180テストが通過した。3並列のテスト実行は195.48秒。GitHub CIも通過した。 [再検査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48196364135)

## 刑法第2条の本文と8号の復元

2014年12月1日現在の刑法第2条について、2007年8月27日・10月1日と2014年8月12日・12月8日の旧e-Gov保存版を再取得し、CDX索引と本文ハッシュで照合した。4保存記録は3種類の本文バイト列に対応する。第2条の本則アンカーと各号の親子関係・番号を確認し、本文と第1号から第8号までの9単位がすべて2016年6月23日版e-Gov XMLの独立Expat解析結果と一致した。第1号の「削除」は、番号を持つ表示として保持した。照会元XMLも、版ID、ハッシュ、引用位置を再検査した。受入台帳は61件中29件復元、32件未検証。 [証拠と再生結果](evidence/historical-penal-article-two-stability.json) · [受入台帳](evidence/historical-recovery-status.json)

両年の保存版と比較XMLをつなぐ期間について、日本法令索引とe-Gov附則は同じ5改正を記録する。公布法の本則への直接改正5条項と間接改正1条項を照合した。平成23年法律第74号は第96条の2の後に3条、平成25年法律第49号は第27条の後に6条を加える。章と条の指定および連続する新設条番号を原文で確認した。平成25年法律第86号附則第7条の間接改正は、平成19年法律第54号の附則第5条にある道路交通法の経過措置を対象とする。同指示に印刷された「法律第▼▼▼号」は原文どおり保存し、その由来と適用は未調査。 [平成23年法律第74号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110624074.htm#CA00014) · [平成25年法律第49号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130619049.htm#CA00010) · [平成25年法律第86号附則第7条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18520131127086.htm#DA00052)

照会日には5件中3件の対象条項が施行済みで、2件は施行前。両方の2014年保存版が未施行として掲げる平成25年法律第49号の刑法改正は、関連法の初版が参照する施行日である2016年6月1日に対応する。平成25年法律第86号はe-Govの初版から2014年5月20日、平成28年法律第54号第3条は公布原文の附則第1条第2号と比較版IDから2016年6月23日を確認した。第2条の文言の安定性を検証した。引用される個々の犯罪規定や事件への適用は別途検証を要する。 [関連法の初版](https://laws.e-gov.go.jp/api/2/law_data/425AC0000000050_20160601_000000000000000?response_format=xml) · [平成25年法律第86号の初版](https://laws.e-gov.go.jp/api/2/law_data/425AC0000000086_20140520_000000000000000?response_format=xml) · [平成28年法律第54号附則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160603054.htm#DA00381)

`make penal-article-two-history-audit penal-provision-history-audit historical-recovery-status` で、5改正の照合、改正範囲、号番号・本文の一致および照会日の施行区分を含む4件の公理依存ゼロのLean 4証明を再検査した。公布原文の挿入範囲、改正目録、保存版の投影、日付の根拠、本文・条章範囲の改変を拒否した。空の保存先から公的資料39ファイルで再現し、所要37.07秒、子プロセスの最大RSSは280,060 KiBだった。 [証明と出典の対応](evidence/historical-penal-article-two-certificates.json)

次は2016年12月16日の商標法第29条。照会日と同日に公布された平成28年法律第108号には、商標法第26条第3項第1号に限る早期施行と、条約発効に連動する一般施行日がある。第29条は双方の旧HTMLと2016年12月26日版XMLで一致し、平成28年法律第51号が改める商標法の箇所は第72条第4項だった。平成30年法律第70号が条約名と施行条件を変更した経緯を含め、条項別の版を特定するまで第29条の照会は未検証とする。 [平成28年法律第108号の施行規則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19220161216108.htm#DA00565) · [商標法の比較版](https://laws.e-gov.go.jp/api/2/law_data/334AC0000000127_20161226_428AC0000000108?response_format=xml)

最終版でLeanビルド、3件のLeanテストファイル、公式資料を含む30モジュールの全187テストが通過した。3並列のテスト実行は171.87秒。GitHub CIも通過した。 [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48198295914)

商標法の調査では、2016年12月26日・2017年5月30日・2018年12月30日のe-Gov XMLで第29条が同じ文言であることを追加確認した。平成30年法律第70号の原文とXML附則の比較では、平成28年法律第108号が施行条件として参照する条約名が元のTPP協定からCPTPPに置換された。早期施行期日の平成28年政令第384号と平成28年法律第51号の施行期日政令第18号は日本法令索引で同定した。e-Gov APIの政令本文は両方ともHTTP 404で、条項別の施行条件と版の対応は次の監査対象。CPTPPの発効日2018年12月30日は税関とニュージーランド外務貿易省の資料で確認した。 [平成30年法律第70号の置換](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19620180706070.htm#CA00017) · [税関資料](https://www.customs.go.jp/kyotsu/kokusai/news/TPP_Siryou.pdf) · [ニュージーランド外務貿易省](https://www.mfat.govt.nz/en/trade/free-trade-agreements/free-trade-agreements-in-force/cptpp/cptpp-overview)

## 商標法第29条の復元と条約に連動する段階施行

2016年12月16日の商標法第29条を復元した。12月1日と翌年1月18日の旧e-Gov保存記録は同一の本文バイト列を持つ。CDX索引と本文ハッシュで両記録を確認し、第29条の全文を2016年12月26日、2017年5月30日、2018年12月30日の3版のe-Gov XMLと独立Expat解析で照合した。同日公布の平成28年法律第108号の第3条と、両方の保存版に未施行と表示された平成28年法律第51号の附則第5条が改める条を原文から特定した。両法の改正範囲は第29条を含まない。照会元のXMLと引用範囲も再検査した。台帳は61件中30件復元、31件未検証。 [復元と出典](evidence/historical-trademark-commencement-stability.json) · [受入台帳](evidence/historical-recovery-status.json)

平成28年法律第108号附則第1条第2号は、第3条のうち商標法第26条第3項第1号の改正に早期施行を指定する。公布原文が指示する二つの文言変更を12月1日の旧文言に適用すると、2016年12月26日のe-Gov版に一致した。2017年1月18日の保存版では、施行済みの同号が旧文言で表示されていた。資料は対象条項、原文、施行日とともに記録した。同法のe-Gov附則は抄録のため、商標法に収録されない関税の例外を含め、例外の全体は衆議院の公布本文で確認した。 [早期施行の対象](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19220161216108.htm#DA00567) · [2016年12月26日版](https://laws.e-gov.go.jp/api/2/law_data/334AC0000000127_20161226_428AC0000000108?response_format=xml)

平成30年法律第70号は、一般施行日に使う条約名をCPTPPへ置換した。置換を再生すると、2018年12月30日版の附則と一致する。CPTPPの同日発効は日本の税関資料と寄託国ニュージーランドの公表で照合した。一般施行日に変わる第38条の新第4項・旧第4項から第5項への移動、第50条第1項および第70条第1項について、公布原文を使った再生は2018年版XMLに一致した。別の平成28年法律第51号は2017年5月30日版の第72条第4項で参照先を「第二条第三項」から「第二条第五項」に変更している。早期施行とプライバシー法改正の施行期日政令は日本法令索引で同定し、日付はそれぞれの改正文が反映されたe-Gov版と照合した。政令本文のe-Gov API応答は両方ともHTTP 404。個別事件における権利抵触や損害賠償の判定は未検証。 [第3条の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19220161216108.htm#CA00163) · [CPTPPへの切替え](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19620180706070.htm#CA00017) · [税関資料](https://www.customs.go.jp/kyotsu/kokusai/news/TPP_Siryou.pdf) · [寄託国資料](https://www.mfat.govt.nz/en/trade/free-trade-agreements/free-trade-agreements-in-force/cptpp/cptpp-overview) · [2018年12月30日版](https://laws.e-gov.go.jp/api/2/law_data/334AC0000000127_20181230_428AC0000000108?response_format=xml)

`make trademark-commencement-history-audit historical-recovery-status` で公式資料、各改正の再生、台帳と公理依存ゼロのLean 4証明6件を再検査した。改正範囲、施行日、移動後の項番号、条約への参照、保存版への反映を改変した入力はLeanが拒否する。保存版の目録、原文のハッシュ、政令の同定、協定の発効資料を改変した入力も取得・投影の検査で拒否した。 [監査コマンド](Makefile) · [証明と資料の対応](evidence/historical-trademark-commencement-certificates.json)

空の保存先から公的資料31ファイルを再取得し、報告、Leanソース、証明台帳を29.25秒で再生成した。子プロセスの最大RSSは312,796 KiB。Leanビルド、3件のLeanテストファイル、31モジュールの全193テストが通過した。3並列のテスト実行は188.32秒。GitHub CIも通過した。 [再現手順](README.md) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48200284697)

次は2005年4月1日現在の民事執行法第156条第1項。2005年3月と4月の同一バイト列の保存版は、平成16年法律第152号を含む5件を未施行と表示する。同法第3条が第1項に追加する括弧書きは、後年の比較XMLに存在する。引用元である供託規則の2005年4月1日版の附則は、同法の施行日を明記する。日本法令索引では施行期日政令を平成16年政令第418号と確認した。照会日の復元に先立ち、同時期の他の直接・間接改正の範囲と、平成16年法律第152号附則第3条が定める施行前の事項と既発生の効力について確認する。 [既存の保存版比較](evidence/legacy-citation-comparison.json) · [公布原文の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041203152.htm#CA00239) · [施行期日政令の目録](https://hourei.ndl.go.jp/simple/detail?lawId=0000100002) · [引用元のXML](https://laws.e-gov.go.jp/api/2/law_data/126IO0000000261_20050401_416CO0000000419?response_format=xml)

## 民事執行法第156条第1項の復元と供託手続の経過措置

2005年4月1日の民事執行法第156条第1項を復元した。平成16年法律第152号第3条の改正指示を同年3月1日の旧e-Gov保存版に適用した。第1項の「金銭債権」の後に対象を差押命令によるものに限る括弧書きを加え、第2項の「発せられた差押命令」の後に「、差押処分」を加えた。両項の結果は2005年6月16日の保存版と2016年10月1日版XMLに一致する。2005年4月10日の保存版には、両項の旧文言と同法の未施行表示が残っていた。台帳は61件中31件復元、30件未検証。 [復元と表示差](evidence/historical-civil-execution-deposit-replay.json) · [公布原文の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041203152.htm#CA00239) · [2005年6月16日の保存版](https://web.archive.org/web/20050616012638id_/http://law.e-gov.go.jp:80/htmldata/S54/S54HO004.html)

供託規則の2005年4月1日版に収録された平成16年政令第419号附則が、平成16年法律第152号の施行日を名指しする。引用元の版、引用文字範囲、政令附則のXMLパスを記録した。施行期日政令である平成16年政令第418号は日本法令索引で同定した。e-Gov APIは同政令本文にHTTP 404を返した。平成16年法律第152号附則第1条の例外は附則第28条の一部と附則第37条に限られ、民事執行法を改める本則第3条には及ばない。 [引用元のXML](https://laws.e-gov.go.jp/api/2/law_data/126IO0000000261_20050401_416CO0000000419?response_format=xml) · [施行期日政令の目録](https://hourei.ndl.go.jp/simple/detail?lawId=0000100002) · [施行規則原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041203152.htm#DA00326)

2002年1月1日から2005年6月16日までの日本法令索引の11件を、再取得した目録と公布原文で照合した。平成15年法律第134号の施行期限は2004年8月1日で、3月の保存版より前。平成16年法律第165号が平成16年法律第88号附則に加える第134条とその後の繰下げは、民事執行法を改める同附則第93条に届かない。平成16年法律第152号が挿入する新第167条の2から第167条の16までを番号順に検査した。新第167条の14の準用が第156条を参照する箇所を含め、挿入の範囲と既存の第156条への直接改正を公布原文で確認した。開始時点は保存版の本文を基準とし、より古い既施行改正が反映されているという前提を記録した。 [間接改正の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041210165.htm#DA00052) · [復元と前提](evidence/historical-civil-execution-deposit-replay.json)

平成16年法律第152号附則第3条・第8条・第9条・第10条を、公布原文と独立Expat解析によるe-Gov附則の抽出で逐語照合した。第3条は特別の定めと罰則を除いて新規定を施行前の事項に及ぼし、旧規定により既に生じた効力を維持する。Leanモデルはこの二つが同時に成立し得ることと、特別の定めの有無が不明な場合に一般規則だけで結論を出せないことを検査する。独立した真理値の全補完による81ケースで照合した。個別事件の事実、特別の定めの選択、旧法による効力の成立は未検証。 [経過措置の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16120041203152.htm#DA00332) · [Leanモデル](JPVerify/CivilExecutionTransition.lean)

`make civil-execution-deposit-history-audit historical-recovery-status` で保存版、公布原文、XML、台帳と公理依存ゼロのLean 4証明6件を再検査する。日付、挿入条番号、改正範囲、本文、既発生の効力の保護を改変した入力をLeanが拒否する。公布原文の範囲、目録の欠落、政令の誤同定、XMLハッシュの改変は資料からの再計算で拒否した。空の保存先から公的資料と保存データ68ファイルを取得して証拠を再現するのに49.00秒、子プロセスの最大RSSは291,304 KiBだった。 [監査コマンド](Makefile) · [証明台帳](evidence/historical-civil-execution-deposit-certificates.json)

最終版でLeanビルド、3件のLeanテストファイル、公式資料を使用する統合テストを含む32モジュールの全199テストが通過した。3並列のテスト実行は205.43秒。GitHub CIも通過した。 [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48202440862)

次は2011年6月30日現在の民事執行法第82条。新たに取得した2009年2月19日の保存版と既存の2011年11月27日の保存版で、全4項と第1項の3号の表示を照合した。2016年版XMLにも同文がある。平成16年法律第124号第66条は第2項・第3項の文言を「嘱託書」から「嘱託情報」の提供に変更した。2005年4月10日の保存版に旧文言が残り、同年6月16日の保存版で新文言を確認した。平成23年法律第74号の間接改正と、平成23年法律第53号が参照する非訟事件手続法の施行日を確認してから台帳に反映する。 [2009年の保存版](https://web.archive.org/web/20090218154906id_/http://law.e-gov.go.jp:80/htmldata/S54/S54HO004.html) · [平成16年法律第124号第66条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040618124.htm#CA00506) · [非訟事件手続法の初版](https://laws.e-gov.go.jp/api/2/law_data/423AC0000000051_20130101_000000000000000?response_format=xml)

民事執行法第82条第2項が委ねる申出の方式は、裁判所公表PDFの民事執行規則第58条の2にある。第3項と第4項は「嘱託書」の交付・提出を用いる。e-Gov APIの法令名検索は「民事執行規則」を0件と返したため、日本法令索引の最高裁判所規則の沿革と裁判所公表資料で補う。不動産登記法第16条・第18条は嘱託に準用する手続に書面による情報提供を含める。照会日での規則本文、書面と情報の関係、電子手続での届出の扱い、および委任の範囲を調べる。現段階で衝突判定は未検証。 [規則の公式本文](https://www.courts.go.jp/assets/minjisikkoukisoku.pdf) · [規則の目録と沿革](https://hourei.ndl.go.jp/simple/detail?lawId=0000068304) · [不動産登記法の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040618123.htm#CA00082)

## 民事執行法第82条の復元と登記嘱託の書面手続

2011年6月30日の民事執行法第82条を復元した。2009年2月19日と2011年11月27日の独立した旧e-Gov保存版で本文、全4項、第1項の3号をアンカーと項号順に照合し、2016年版XMLの独立Expat解析とも一致した。引用元の工場抵当法の版、原文ハッシュ、文字範囲を検査した。履歴の受入台帳は61件中32件復元、29件未検証。 [復元結果](evidence/historical-civil-execution-registration-stability.json) · [受入台帳](evidence/historical-recovery-status.json)

両保存版の日本法令索引の範囲にある改正は平成23年法律第53号と第74号の2件。第53号第110条は第22条、第78条、第181条を改め、非訟事件手続法の初版に対応する2013年1月1日に施行された。第74号附則第14条は民事執行法第65条を改める。附則第32条は平成17年法律第87号の本則第144条、第145条と附則第3号を対象とする。同法第242条は附則第1号により公布日に施行され、平成16年法律第88号を介して民事執行法第15条の参照を変更した。第74号の別の施行例外を照合し、附則第14条・第32条の一般施行日を2011年7月14日と確認した。 [平成23年法律第53号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110525053.htm#CA00600) · [平成23年法律第74号](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110624074.htm#DA00376) · [平成17年法律第87号の施行規則](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#DA19686)

平成16年法律第124号第66条の五つの置換を2005年3月の保存版に適用し、第82条第2項・第3項の「嘱託情報」に関する改正を再現した。同法はこの改正を新不動産登記法の施行日に連動させる。不動産登記令に記録された施行日は2005年3月7日。4月10日の保存版では両項に旧文言が残り、6月16日の保存版では再現結果と一致した。 [公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040618124.htm#CA00508) · [不動産登記令のXML](https://laws.e-gov.go.jp/api/2/law_data/416CO0000000379_20260521_508CO0000000038?response_format=xml)

不動産登記法第16条第2項の準用除外に第18条は含まれず、第18条第2号は情報を記載した書面を扱う。裁判所公表の民事執行規則第58条の2では、第3項が嘱託書の交付を受ける際の指定証明書、第4項が提出時の書面による届出を規定する。Leanで、要件を満たす書面が嘱託情報を伝え、指定証明と届出も行う入力では双方の条件が成立することを確認した。両者の用語差だけから法的衝突は確定しない。照会日の規則条文は現行の統合版と改正注記で裏づけた段階で、当時の公布資料による復元、個別事件での電子手続の可否、委任範囲全体の適法性は未検証。 [不動産登記法原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040618123.htm#CA00082) · [規則の公表PDF](https://www.courts.go.jp/assets/minjisikkoukisoku.pdf) · [Leanモデル](JPVerify/RegistrationCommission.lean)

`make civil-execution-registration-history-audit historical-recovery-status` で保存版、公布原文、XML、裁判所PDF、台帳と公理依存ゼロのLean 4証明8件を再検査する。紙・電子の2経路と7つの事実を組み合わせた256ケースを独立した要件集合で照合した。改正範囲、施行日、旧文言、準用除外、裁判所規則の条件を変えた入力はLeanが拒否する。 [監査コマンド](Makefile) · [証明台帳](evidence/historical-civil-execution-registration-certificates.json)

空の保存先から公式資料と保存データ49ファイルを取得し、報告・証明を41.83秒で再現した。子プロセスの最大RSSは334,004 KiBだった。Leanビルド、3件のLeanテストファイル、公式資料を使う統合テストを含む33モジュールの全204テストが通過した。3並列の全テスト実行は320.22秒だった。GitHub CIも通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48204840032)

次は2015年5月1日に集中する未検証の11引用を一括で扱う。既存比較の8件には両側の保存版がある。残る長期信用銀行法、労働金庫法、農林中央金庫法について2013年の保存版を追加取得し、後側と比較したところ前二法の表示は一致し、農林中央金庫法は異なった。後側の保存版と後年XMLの単位順の予備比較では、改行を除いて7件が一致した。残る4件には文言差があり、商工組合中央金庫法では「（２）」と「（2）」の差が一箇所にあった。号の枝番号とイ・ロ等をXMLの出現順と区別し、階層と番号を保持する比較を実装する。平成26年法律第91号と各保存版の未施行表示に基づき、共通する施行条件と法令ごとの改正範囲を照合する。 [既存の保存版比較](evidence/legacy-citation-comparison.json) · [施行日の監査](evidence/shared-legacy-commencement.json) · [平成26年法律第91号](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm)

既存の監査は、平成26年法律第91号が保険業法第165条の3の後に第165条の3の2を挿入する指示で改正範囲を確定できなかった。公布原文にある挿入先と新設条番号を照合し、第97条の復元では同法第54条による間接改正も追跡する。商法第515条では同法第14条が改める平成17年法律第87号の指示と、平成26年法律第42号を追加確認する。 [保険業法の枝条の挿入](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm#CA00672) · [間接改正の公布原文](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm#CA01054)

## 2015年5月1日の履歴引用の一括検証

同日の15引用のうち従前に復元済みの4件を除き、11件を一括検証した。498の本文単位について左右の保存版と後年のe-Gov XMLの法定番号と階層を照合した。XMLのタグ出現順と `Num` 属性を区別し、号の枝番号、イ・ロ等、括弧付きの子細目を保持した。旧HTMLが細目を兄弟要素で表示する場合は、ラベルの階層から直前のイ・ロ等の下に結び付け、XMLの階層と照合した。改行を除く本文を比較し、原文の幅や用字は保持した。 [全11件の出典・差分](evidence/historical-may-2015-cohort.json) · [階層比較](jplaw/numbered_article.py)

目録41件と公布原文55条項を照合した。平成26年法律第91号の共通施行日は2015年5月1日。商法では第14条の間接改正をたどり、平成17年法律第87号の商法本文を改める第64条が対象外であることを確認した。保険業法では差し込まれる枝条を公布原文の新設条番号で特定した。平成26年法律第45号第2条・第3条と第91号第54条の間接改正は、関連する改正法の附則を対象とし、保険業法第97条の本文を改める指示はなかった。附則の具体的な適用は未検証。2015年6月11日の農業協同組合法の保存版は、第91号の施行後にも同法を未施行欄に掲げていた。 [平成26年法律第91号の公布原文](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18620140627091.htm) · [対象条項と日付](evidence/historical-may-2015-cohort.json)

長期信用銀行法第6条第3項第5号の2では、2017年4月1日版との一箇所の差を平成28年法律第62号第6条の指示から再現した。照会日前後の保存版の「第六条の三第二項」は、同法の施行で「第六条の三」に改まる。今回8件を復元し、受入台帳は61件中40件復元、21件未検証。 [長期信用銀行法を改める公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160603062.htm#CA00112) · [受入台帳](evidence/historical-recovery-status.json)

今回の残り3件は、農業協同組合法第10条の後年XMLとの差4箇所、農林中央金庫法第54条の前後の保存版と比較XMLの双方の差、および株式会社商工組合中央金庫法第21条の「（２）」と「（2）」の差1箇所。農林中央金庫法では平成25年法律第45号第19条と第54条の対象の重なりも確認した。これらの差には公布原文との再生または照合が残る。個別事案への適用は全11件で未検証。 [差分と未解決の理由](evidence/historical-may-2015-cohort.json)

`make may-2015-historical-cohort-audit historical-recovery-status` で、保存版、XML、公布原文、台帳と公理依存ゼロのLean 4証明26件を再検査する。改正範囲の重なり、枝番号の改変、後続改正の文言の改変をLeanが拒否する。目録から一件を省いた入力と、原文の範囲ハッシュを改変した入力を資料からの再計算が拒否する。 [監査コマンド](Makefile) · [証明台帳](evidence/historical-may-2015-cohort-certificates.json)

空の保存先から公式資料と保存データ167ファイルを取得し、既存の比較目録を入力に報告と証明を217.69秒で再現した。子プロセスの最大RSSは596,856 KiBだった。Leanビルド、3件のLeanテストファイル、公式資料を使う統合テストを含む34モジュールの全209テストが通過した。3並列の全テスト実行は267.13秒だった。GitHub CIも通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48207596024)

残り3件の追跡では、農業協同組合法の4箇所の差を平成27年法律第63号第1条の置換指示で再現した。農林中央金庫法では、平成25年法律第45号第19条が第54条第4項第10号の2を置き換え、その後の平成28年法律第62号第8条が同項第10号を改める。両改正をそれぞれの保存版と比較XMLに照合できた。次の受入には、農業協同組合法の関連附則を含む後続改正の閉じた目録、農林中央金庫法第54条に適用される施行規則、および商工組合中央金庫法で全角と半角の表記が同じ細目を指すことの検証が残る。 [農業協同組合法の改正指示](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18920150904063.htm#CA00045) · [農林中央金庫法第10号の2の改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130619045.htm#CA01410) · [農林中央金庫法第10号の改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160603062.htm#CA00152)

## 2015年5月1日分の後続改正と表記差の照合

農業協同組合法第10条は、平成27年法律第63号の4つの置換で2015年の保存版から後年の文言を再現した。同法は第10条の次に第10条の2を加え、既存の第10条の番号を維持する。本則第1条の施行日は2016年4月1日。2016年6月13日の保存版の93単位は再現結果と2017年4月1日版XMLに一致した。日本法令索引から後続3法律を再取得し、第63号附則第112条・第113条を介する改正と平成28年法律第62号第2条の範囲を照合した。 [4つの置換指示](https://www.shugiin.go.jp/Internet/itdb_housei.nsf/html/housei/18920150904063.htm#CA00045) · [2016年の保存版](https://web.archive.org/web/20160613114634id_/http://law.e-gov.go.jp:80/htmldata/S22/S22HO132.html)

農林中央金庫法第54条では、平成25年法律第45号第19条の2013年6月19日から2014年6月19日までの一般施行範囲を用いた。附則第1条の例外で第19条から指定されるのは、第58条・第83条に係る箇所で、第54条第4項第10号の2に係る指示はこの範囲で施行済みと判断できる。正確な一般施行日はこの復元の根拠にしていない。2013年の保存版に第10号の2の公布原文を反映すると2015年の保存版の全68単位と一致した。平成28年法律第62号の第10号の置換を別に再生し、2017年4月1日版XMLに一致させた。 [平成25年改正の施行条件](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130619045.htm#DA01499) · [平成28年改正の指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160603062.htm#CA00152)

株式会社商工組合中央金庫法第21条第6項第1号トの細目第3では、保存版の「（２）」とXMLの「（2）」が同じ親の下の細目第2を指すことを確認した。両方の参照表記と参照先見出しを保存し、Leanで括弧付き序数を独立に評価した。同じ細目番号と本文を持つ場合に限り今回の表記差を説明した。 [序数の検査](JPVerify/NumberedReference.lean) · [出典と照合結果](evidence/historical-may-2015-cohort.json)

追加3件を復元し、2015年5月1日分の15引用はすべて条文を復元済みとなった。全体の台帳は61件中43件復元、18件未検証。各改正の個別事件への適用と、商工組合中央金庫法の原本で使われた文字幅の確定は未検証。 [監査コマンド](Makefile) · [復元台帳](evidence/historical-recovery-status.json)

同じ監査コマンドで公理依存ゼロのLean 4証明26件を再検査した。照会日をまたぐ施行上限への変更、参照先を異なる番号に置き換える変更、枝番号や公布原文の改変を拒否した。桁違い、混在した括弧、ゼロ、先頭ゼロの扱いを含む序数の検査も追加した。空の保存先から公式資料と保存データ179ファイルを取得し、既存の比較目録を入力に183.93秒で報告と証明を再現した。子プロセスの最大RSSは687,160 KiBだった。Leanビルド、3件のLeanテストファイル、公式資料を使う統合テストを含む34モジュールの全211テストが通過した。3並列の全テスト実行は313.57秒だった。GitHub CIも通過した。 [証明台帳](evidence/historical-may-2015-cohort-certificates.json) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48210168209)

次の対象は2014年12月1日分の未検証5件。医療法第54条の5、地方税法第1条第1項第14号、投資信託及び投資法人に関する法律第139条の8、保険業法第2条第5項、資産の流動化に関する法律第126条の比較では、両側の保存版と後年のe-Gov XMLで対象文言が一致した。保険業法の左側には新たに2013年5月2日の保存版を取得した。地方税法では2017年4月1日付の同日8版のうち7版が本則を収録せず、本則のある版から第14号を照合した。次の受入には、各法令の直接・間接改正を条・項・号の範囲で明示し、照会日での施行条件を確認することが残る。 [保険業法の2013年保存版](https://web.archive.org/web/20130501230716id_/http://law.e-gov.go.jp/htmldata/H07/H07HO105.html) · [地方税法の本則を含む比較版](https://laws.e-gov.go.jp/api/2/law_data/325AC0000000226_20170401_429AC0000000002?response_format=xml)

医療法第54条の5の社会医療法人債管理者に関する委任では、医療法施行規則の2017年4月1日と4月2日付の各2版に、種類ごとの総額をその種類の最低額で割った数が50未満の場合を示す同じ文言がある。2014年の規則本文の確認と、法律が定める1億円の例外との併用を次の検証に含める。 [医療法施行規則の比較版](https://laws.e-gov.go.jp/api/2/law_data/323M40000100050_20170401_429M60000100014?response_format=xml) · [債券数の境界を扱う既存モデル](JPVerify/BondDelegation.lean)

## 2014年12月1日の履歴引用と社会医療法人債

担保附社債信託法の一つの版にある12の引用箇所を元のXMLの本文と再照合した。復元済みの7件に続き、未検証だった5件を検査し、医療法第54条の5、投資信託及び投資法人に関する法律第139条の8、保険業法第2条第5項、資産の流動化に関する法律第126条の本文を復元した。後年のe-Gov XMLを別の本文証拠として使い、保存版前後の日本語と法定番号を比較した。照会日別で12件中11件、従来の台帳全体で61件中47件となった。 [履歴の照合結果](evidence/historical-december-2014-cohort.json) · [復元台帳](evidence/historical-recovery-status.json)

5件に関する日本法令索引の33件と衆議院の公布原文46条項を照合した。保険業法では平成24年法律第23号第1条による第2条第19項、第21項、第22項の改正から第5項を区別した。第2条に及ぶ平成26年法律第91号第43条の施行日は2015年5月1日。保険業法・医療法の改正法の附則を介する変更は、公布原文上の改正対象を追跡した。地方税法第1条第1項第14号の文言は三つの資料で一致した。残る平成25年法律第3号は索引に「第四五次改正」とあり、平成26年法律第4号附則第23条による後続改正を含む。元の直接指定と後続の改正指示を結び付けるまで、同号の照会日本文は未検証とする。 [保険業法の2012年公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120331023.htm#CA00005) · [地方税法の2013年公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130330003.htm)

医療法施行規則第33条の6は2014年7月21日と2015年2月4日の旧e-Gov保存版および2017年4月1日のXMLで一致した。法律の例外は各債券の金額が1億円以上、省令の例は同一種類の債券の総額をその種類の最低額で割った値が50未満。Leanモデルは一つの発行種類を対象とし、法令版の時点、発行の有無、金額、種類の確定を入力とする。整数の積で割り算の厳密な境界を検証し、有理数による独立評価と264通りの入力で比較した。省令の候補改正は平成26年厚生労働省令第87号第17条と第108号第1条。取得した資料で両方の原改正文を確認できていないため、2014年12月1日の省令の適用は未検証とした。個別事案の法的適用も未検証。 [2014年の保存版](https://web.archive.org/web/20140720225948id_/http://law.e-gov.go.jp/htmldata/S23/S23F03601000050.html) · [2015年の保存版](https://web.archive.org/web/20150203234234id_/http://law.e-gov.go.jp/htmldata/S23/S23F03601000050.html) · [Leanモデル](JPVerify/SocialMedicalBond.lean)

`make december-2014-historical-cohort-audit historical-recovery-status` で保存版、公布原文、法令番号、施行境界、台帳とLean 4の公理依存ゼロの証明8件を再検査する。条・項の適用範囲と省令文言を改変するテストを追加した。証明で使う改正範囲は、原文の取得・照合を行うPython監査と、対応する原文をハッシュで固定した範囲レビューから得る。 [監査コマンド](Makefile) · [証明台帳](evidence/historical-december-2014-cohort-certificates.json)

空の保存先から181ファイル（51,091,082バイト）を取得し、報告と証明を154.10秒で再現した。子プロセスの最大RSSは352,024 KiBだった。取得した別のキャッシュからのオフライン再検査も通過した。追加した5テストは資料のオフライン再生を含めて通過し、GitHub CIの `make check` も通過した。 [テスト](tests/test_december_2014_historical_cohort.py) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48213421795)

地方税法の次の検証では、平成25年法律第3号の本則第1・2条の二段階を「第四五次改正」に対応付ける。本則の改正範囲の予備照合では両条とも地方税法第1条と重ならなかった。附則第23条、第25条が対象とする平成20年法律第21号、平成24年法律第17号の公布原文も取得した。平成26年法律第4号附則第23条は、平成25年改正のうち地方税法第71条の29と附則第41条への指示を変更する。これらの連鎖と、照会日より後の平成27年法律第2号附則第29条を別々に照合した上で受入台帳を更新する。医療法施行規則については、省令2件をe-Gov APIの公布法令IDで検索した際に404、日本法令索引に公布原文リンクなし、厚生労働省の情報詳細検索は公布日と省令番号で0件だった。官報または所管省の公示資料から原改正文を探す。 [平成25年改正の第2条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130330003.htm#CA00138) · [平成26年改正の附則第23条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140331004.htm#DA00423)

## 地方税法第1条第1項第14号の復元

「地方団体の徴収金」の定義を2014年12月1日について復元した。平成25年法律第3号の「第四五次改正」を本則第1条・第2条の二段階に結び付け、附則の改正指示6条も確認した。平成26年法律第4号附則第23条は、平成25年改正の第2条に含まれる地方税法第71条の29と附則第41条への指示を変更する。前者では原文の挿入位置を一意に特定し、後者では置換文の対象を附則第41条に限定した。平成25年改正第2条の公布原文上の三つの施行日は2016年1月1日、2016年10月1日、2017年1月1日で、いずれも引用日より後となる。 [平成25年改正の施行期日](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18320130330003.htm#DA00222) · [平成26年改正の附則第23条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18620140331004.htm#DA00423)

日本法令索引が記載する平成27年法律第2号附則第29条は、公布時の第30条に対応する。公布時の第29条は沖縄の復帰に伴う特別措置に関する法律を改め、第30条は平成25年改正のうち地方税法附則第8条の2への指示を改める。平成28年法律第13号第6条の繰上げは、旧附則第28条から第32条までを一条ずつ移す。索引番号と公布時の番号を両方保持し、対象範囲と番号の対応をLeanで検査した。 [平成27年改正の公布時の第30条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18920150331002.htm#DA00830) · [平成28年改正の繰上げ](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19020160331013.htm#CA01057)

同日分12件すべての本文を復元し、履歴台帳は61件中48件復元、13件未検証となった。一括監査の対象は目録33件と直接の改正条項48件、これに地方税法の附則と介在する改正の検査を加えた。公理依存ゼロの証明は9件。旧第30条を第29条と結び付ける範囲、間接改正の対象番号、およびネストした改正指示を改変するテストを追加した。個別事案での適用と医療の省令2件の効力照合は未検証。 [復元台帳](evidence/historical-recovery-status.json) · [出典と検証結果](evidence/historical-december-2014-cohort.json) · [証明台帳](evidence/historical-december-2014-cohort-certificates.json)

空の保存先から214ファイル（52,930,570バイト）を取得し、報告と証明を203.59秒で再現した。子プロセスの最大RSSは364,792 KiBだった。Leanビルドと3件のLeanテストに加え、実資料を使う統合テストを含む35モジュール217件が通過した。4並列の実行は245.98秒で、GitHub CIも通過した。 [再現コマンド](Makefile) · [テスト](tests/test_december_2014_historical_cohort.py) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48215401021)

次の履歴監査は2012年10月1日の銀行法第2条第14項と郵政民営化法第94条を扱う。銀行法の両側の保存版は、銀行代理業の定義と各号で一致した。郵政民営化法は2009年2月16日（日本時間）の保存版を追加取得し、第94条の文言が後側の2012年11月14日の保存版と一致した。2011年6月30日の民事訴訟法第10条第2項も、2009年3月2日の保存版と後側で一致した。社債等の振替に関する法律の2007年の保存版は、同じ公布番号と旧題名を持つが第278条を収録していない。平成16年法律第88号第1条は改題し、旧第129条を公布時の第300条へ移す。平成17年法律第87号第242条はこの改正指示を書き換え、移動先を第278条とする。他の改正指示と施行日をたどり、引用時点の文言を復元する。 [郵政民営化法の追加保存版](https://web.archive.org/web/20090215183106id_/http://law.e-gov.go.jp:80/htmldata/H17/H17HO097.html) · [振替法の旧題名の保存版](https://web.archive.org/web/20071228041657id_/http://law.e-gov.go.jp:80/htmldata/H13/H13HO075.html) · [旧第129条への改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040609088.htm#CA00256) · [移動先を書き換える指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA13040)

医療法施行規則の照合では、厚生労働省の平成26年9月26日付医政発0926第5号を大阪府公開の写しから取得した。平成26年厚生労働省令第108号第1条と改正後の病床機能報告規定の関係が確認できる。同年8月6日付薬食発0806第3号も、第87号の公布日と関連政令を確認できる。両通知は省令本文全体の代わりにはならないため、この時点の第33条の6の適用は未検証。 [9月26日付通知](https://www.pref.osaka.lg.jp/documents/23033/092605260926.pdf) · [8月6日付通知](https://www.mhlw.go.jp/web/t_doc?dataId=00tc0301&dataType=1&pageNo=1)

下位法令の履歴では、旧e-Govの個別URLを起点に、予算決算及び会計令第114条の2016年4月1日前後の保存版を取得した。対象本文は一致した。船舶安全法施行規則第2条第2項も両側の保存版を取得した。同項の階層にはイ・ロと括弧付きアラビア数字の下に「（一）」から「（四）」があり、既存パーサーが未対応のため保留した。日本銀行の公庫預託金取扱規程第1条の2の旧e-Govは2012年の保存版を取得し、2004年7月1日の前側は未取得。追加の改正原文と施行資料を探す。 [予算決算及び会計令の左側保存版](https://web.archive.org/web/20160311005723id_/http://law.e-gov.go.jp:80/htmldata/S22/S22CO165.html) · [船舶安全法施行規則の左側保存版](https://web.archive.org/web/20160310215517id_/http://law.e-gov.go.jp:80/htmldata/S38/S38F03901000041.html) · [日本銀行の規程の保存版](https://web.archive.org/web/20121105004037id_/http://law.e-gov.go.jp:80/htmldata/S25/S25F03401000031.html)

## 2012年10月1日の銀行法・郵政民営化法の履歴引用

銀行法第2条第14項の定義と3号、郵政民営化法第94条の本文を復元した。両条の旧e-Gov保存版と2017年4月1日版XMLは法定番号と日本語本文で一致し、郵政民営化法第94条は2005年公布原文の第8章とも一致した。同日分の4引用がすべて復元済みとなり、履歴台帳は61件中50件復元、11件未検証となった。今回の監査では7件の法令・改正関係、9条項、5単位を検査した。 [履歴監査](evidence/historical-october-2012-cohort.json) · [復元台帳](evidence/historical-recovery-status.json)

平成24年法律第30号第1条による郵政再編では、第6章と第70条から第78条を削り、第90条の前に枝条5条を加えた。第94条は改正範囲外だった。附則第40条は非訟事件手続法関係整備法第156条の修飾を除き、改める対象は郵政民営化法第45条第5項のままだった。附則第42条は保険業法関係の仮の改正先を差し替え、郵政民営化法第139条に変更した。附則第44条は国有林野関係の改正一覧に郵政民営化法第172条を第4号として追加し、元の第4号を第5号に移した。再編法の一般施行日は、財務省令第56号の附則が明記する2012年10月1日。施行期日政令第201号は日本法令索引で同定し、政令本文はe-Gov APIの指定IDでは取得できなかった。非訟事件手続法関係の施行日は2013年1月1日。 [郵政再編の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120508030.htm#CA00003) · [第40条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120508030.htm#DA00426) · [第44条](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/18020120508030.htm#DA00446)

引用元の「証券ヲ以テスル歳入納付ニ関スル法律施行細則」第3条第3項では、郵便貯金銀行の営業所、要件を満たす郵便局・簡易郵便局に関する除外は、入れ子になった「歳入代理店」の括弧に掛かる。Leanで銀行代理業の定義、郵便貯金銀行の成立条件、営業所の区分、証券による納付を所定の書式付きで受けた場合の領収証書への記載を検査した。独立に列挙した1,161通りと評価が一致した。公的通知書の送付・送信に関する分岐は原文を保持し、モデル化は未検証。個別事案への適用には、所属銀行や営業所の実態、書式の適格性などの確認が残る。 [引用元条文のXML](https://laws.e-gov.go.jp/api/2/law_data/205M10000040032_20121001_424M60000040056?response_format=xml) · [Leanモデル](JPVerify/PostalBankRevenue.lean)

`make october-2012-historical-cohort-audit historical-recovery-status` で出典・台帳と公理依存ゼロの証明10件を再検査する。元の括弧を移動する入力、定義の為替取引を外国為替取引に狭める入力、改正が直接または間接に対象条へ及ぶよう変更した入力、および施行日の改変を検査に含めた。 [証明台帳](evidence/historical-october-2012-cohort-certificates.json) · [監査コマンド](Makefile)

銀行法の2013年1月20日のWayback取得先は、空の保存先からの再実行時に2013年2月8日版へ転送された。取得済みの1月20日版の原バイトを圧縮して保存し、旧e-GovのCDXの日時・URL・ダイジェストとSHA-256の一致を条件に復元する。同じCDX行のダイジェストを変えた入力は拒否する。 [保存した原バイト](evidence/archive/legacy-egov/82f2bbd15d5f8a2932737467d605cfb165bf7293b042e5ffdbe889f5788d9f0e.html.gz) · [復元の検査](tests/test_october_2012_historical_cohort.py)

空の保存先から収集・復元した資料は62ファイル（5,078,296バイト）。固定した保存版を用いて48.52秒で報告と証明を再現し、子プロセスの最大RSSは396,444 KiBだった。 [監査コマンド](Makefile)

次は2011年6月30日の工場抵当法が引用する民事訴訟法第10条第2項を扱う。平成23年法律第36号の原文は第10条の後に第10条の2を加える。平成23年法律第74号附則第31条は平成17年法律第75号の附則を対象とし、附則第32条は平成17年法律第87号の犯罪収益規制関係の指示と経過措置を対象とする。旧保存版で一致した第10条第2項について、これらの間接改正の範囲と施行日を検証する。2009年4月1日の消費税法第47条第2項は、前後の保存版が一致し、索引による改正候補は7件。別表を対象とする指示と、平成21年法律第13号第7条が改める平成20年法律第23号の改正指示を区別して復元する。 [民事訴訟法への枝条挿入](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110502036.htm#CA00011) · [間接改正の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110624074.htm#DA00368)

復元対応後のLeanビルドと3件のLeanテストに加え、公式資料からの再計算を含む36モジュール223テストが通過した。4並列で230.89秒で、GitHub CIも通過した。 [テスト](tests/test_october_2012_historical_cohort.py) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48218447016)

医療法施行規則の改正原文について、平成26年9月25日付官報号外第211号の目次から、省令第108号が22頁に掲載されていることを確認した。目次の保存版は取得できたが、該当頁本文の保存版は確認できなかった。 [国立印刷局の官報目次の保存版](https://web.archive.org/web/20170611205052id_/http://kanpou.npb.go.jp:80/old/20140925/20140925g00211/20140925g002110000f.html)

厚生労働省が公開した平成26年厚生労働省令第87号の条文PDFを取得した（SHA-256 `83c0c0de13b802e6a28cc1efaabb03471aba52496747411ed0de1b5865dc9ba7`）。第17条の指示は、医療法施行規則第9条の7、第14条、第24条第8号、第30条の32の2第1項第13号を対象とする。同省は第87号を改める第128号の条文も同じページに掲載している。第128号の間接改正と経過措置、第108号の本文を確認し、当時の第33条の6に対する検証結果を更新する。 [厚生労働省の公布条文](https://www.mhlw.go.jp/seisakunitsuite/bunya/kenkou_iryou/iyakuhin/dl/140825_3-1.pdf) · [後続の第128号](https://www.mhlw.go.jp/file/06-Seisakujouhou-11120000-Iyakushokuhinkyoku/0000066864.pdf)

## 工場抵当法が準用する民事訴訟法第10条

工場抵当法第45条第2項が2011年6月30日に引用した民事訴訟法第10条第2項を復元した。同条の3項は、平成8年の公布原文、2009年3月2日と2011年8月6日の保存版、2012年10月1日版XMLで一致した。平成23年法律第36号第1条は第10条の後に第10条の2を置く。公布指示と後年XMLで枝条の番号・本文を照合した。第36号の公布原文は公布から1年以内の政令指定を定め、ここでは第10条との番地の区別を復元根拠とした。 [旧第10条の公布原文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/13619960626109.htm#CA00035) · [枝条の挿入](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110502036.htm#CA00011)

平成23年法律第74号の附則第31条と第32条に係る改正は2011年7月14日に施行された。第31条が平成17年法律第75号の附則を変更した後も、民事訴訟法の改正指示を置く附則第12条の対象は第92条。第32条が変えるのは会社法整備法第144条、第145条第2項と附則第3号。平成16年法律第88号を改める会社法整備法第242条の施行指示と範囲は保たれている。後者は民事訴訟法第76条の改正指示中の「第三百条第一項」を「第二百七十八条第一項」に置き換える。公布原文からこの置換を再生し、第10条との非重複をLeanで検査した。 [第74号の間接改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/17720110624074.htm#DA00368) · [第76条を改める指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040609088.htm#DA02256) · [参照先の置換指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA14140)

準用文は第2項と第3項を指定する。第3項の「前二項」は民事訴訟法上の第1項・第2項を指す。工場財団の保全事件で準用の入口となる地理的条件2つ、一般の管轄指定、指定決定に対する不服申立ての範囲を、与えられた事実に対して評価するモデルを実装した。有効な法令版と決定の根拠を入力とし、126通りを独立評価器と照合した。準用に伴う要件の読み替え、実際の共通上級裁判所の特定、個別事案への適用は未検証。 [履歴・準用の根拠](evidence/historical-factory-jurisdiction-stability.json) · [Leanモデル](JPVerify/FactoryJurisdiction.lean)

## 2009年4月1日の消費税法第47条第2項

旧国税犯則取締法施行規則第1条第1項第1号が引用する、賦課課税方式による課税貨物の申告書提出規定を復元した。前後の保存版と後年XMLで第2項の番号・本文が一致した。日本法令索引7件と公布原文9条項のうち6条項は別表のみを対象とし、別表の枝項の置換と表の二列のセルを文書構造で分離した。ほかの直接改正は第2条、第7条または第17条に及ぶ。平成21年法律第13号第7条が改める平成20年法律第23号の指示は附則に限られ、消費税法本文の書換え指示の第6条から区別した。個別の貨物への適用、免除の有無と犯則手続は未検証。 [出典と検証結果](evidence/historical-consumption-customs-stability.json)

二つの復元により、履歴台帳は61件中52件復元、9件未検証となった。`make factory-jurisdiction-history-audit consumption-customs-history-audit historical-recovery-status` で、前者9件、後者2件の公理依存ゼロの証明を再検査する。枝条と項の混同、附則への改正が本文に及ぶ変更、別表のセル欠落、参照先の改変を検査した。 [再現コマンド](Makefile) · [復元台帳](evidence/historical-recovery-status.json)

空の保存先から工場抵当法の監査は36ファイル（7,218,566バイト）を29.13秒、最大RSS 301,416 KiBで処理した。消費税法の監査は44ファイル（3,987,257バイト）を36.93秒、最大RSS 278,564 KiBで処理した。取得済み資料からの再計算を含むPythonテストは38モジュール230件が通過した（4並列、238.96秒）。GitHub CIの `make check` も通過した。 [監査コマンド](Makefile) · [工場抵当法テスト](tests/test_factory_jurisdiction_history.py) · [消費税法テスト](tests/test_consumption_customs_history.py) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48221064183)

## 振替債の供託を定める第278条の復元調査

金融庁の公布後公表は、平成20年11月19日公布の政令第350号が平成16年法律第88号の施行日を2009年1月5日と定めたことを明記する。日本法令索引で一致する政令名、番号、公布日を確認した。金融庁の公布後公表のSHA-256は `f1c7bee3d61037b3cc8f36d7601fa576896727806d94fae8c4640c58472cac23`。政令の官報本文の取得は未了。 [金融庁の公布後公表](https://www.fsa.go.jp/access/20/200811a.html#toku01) · [日本法令索引](https://hourei.ndl.go.jp/law/api/v1/detail/lawDetail?lawId=0000115414)

会社法整備法第235条は現行だった第129条第1項に供託所の定義を加え、準用条文の列挙を「第百二十条から第百二十二条まで」に変更した。同法第242条は後から施行する平成16年法律第88号の改正指示に、同じ範囲を「第百二十条、第百二十一条、第百二十二条」へ展開する指示を加え、第300条への移設先を第278条に変更した。平成18年法律第109号第60条も旧第129条で同じ範囲を展開し、2007年12月28日保存版では展開済みだった。復元では条文と将来の改正指示を別々に追跡し、適用順によって旧文が既に変わっている場合は先行改正の原文と照合した。 [現に効力をもつ本文への指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA12759) · [将来の改正への指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA13040) · [先行した信託法整備改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16520061215109.htm#CA00924)

2009年1月5日の鉄道抵当法第51条第1項にある引用を、振替法第278条第1項の復元本文に結び付けた。日本法令索引の対象期間内・未施行表示に由来する10件、旧文の生成に使った先行改正1件、計21の公布原文区間を検査した。会社法整備法第242条が、本文の改正指示と鉄道抵当法への引用改正指示の双方で移設先を第278条に更新したことを照合した。 [引用元と復元結果](evidence/historical-bond-transfer-replay.json) · [鉄道抵当法を改める原指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/15920040609088.htm#DA01973) · [引用移設先の間接改正](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16220050726087.htm#CA14117)

2009年保存版は「第一号から第十一号まで」、2016年版XMLは「第一号から第十号まで及び第十一号」。平成18年法律第109号第61条の指示がこの差を生成し、附則第3号に対応する施行日は2010年7月1日と振替法施行令の附則に明記されている。両方の版を各時点の本文として再生した。2006年5月27日保存版の本文は2005年11月の旧文と一致し、2006年5月1日施行の改正を再生した文とは異なった。この保存版は未施行表示の出典として使用し、2006年5月時点の本文の根拠から除外した。 [2010年施行分の改正指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/16520061215109.htm#CA01185) · [施行令の附則](https://laws.e-gov.go.jp/law/414CO0000000362) · [旧e-Gov保存版](https://web.archive.org/web/20060527022313id_/http://law.e-gov.go.jp:80/htmldata/H13/H13HO075.html)

日付、条番号、置換箇所数を検査して本文を再生するLean実装を追加した。今回の証明7件は公理依存ゼロで、条番号、後日施行日、置換回数、保存版本文を改変した各証明を拒否した。旧版の適用を維持する経過措置、個々の供託に必要な事実、第350号の官報原文は未検証。履歴台帳は61件中53件復元、8件未検証。 [Leanの再生関数](JPVerify/NumberedTextReplay.lean) · [証明](evidence/cases/BondTransferHistoryCertificates.lean) · [復元台帳](evidence/historical-recovery-status.json)

空の保存先から資料82ファイル（13,237,680バイト）を取得し、98.72秒で報告と7件の証明を再現した。子プロセスの最大RSSは565,676 KiB。取得済み資料で最終版をオフライン再検査した。Leanビルドと3件のLeanテスト、原資料の再計算を含むPythonテスト39モジュール235件、GitHub CIが通過した。 [監査コマンド](Makefile) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48223694656)

## 2016年4月の下位法令保存版の解析

船舶安全法施行規則第2条第2項の旧e-Gov保存版では、見た目上の階層が平坦なDIVまたはHTMLの改行と列挙ラベルで表現される。イロハ、括弧付き算用数字、括弧付き漢数字から法定の親子関係を復元し、親や番号を特定できない構造を拒否する。UTCで2016年3月10日と4月3日の保存版をCDXとハッシュで確認し、双方の27節点が一致した。2017年1月1日版XMLで見つかった差は第7号の追加だけ。予算決算及び会計令第114条の前後保存版は同文で、2017年版XMLとも一致した。4引用は公布原文の改正範囲と施行日の照合が残るため、台帳の未検証に含めた。 [階層の解析](jplaw/numbered_article.py) · [実資料の検査](tests/test_numbered_legacy_subitems.py) · [船舶安全法施行規則の旧e-Gov保存版](https://web.archive.org/web/20160403150903id_/http://law.e-gov.go.jp/htmldata/S38/S38F03901000041.html)

船舶法施行細則の平成28年国土交通省令第24号版と第25号版で引用4箇所を再検査した。第4条第1号は船舶安全法施行規則第2条第2項のうち第5号を除く。第50条の2第2項は国外で測度・改測を受ける場合の手数料に予算決算及び会計令第114条に基づく外国貨幣換算率を引用し、領事館所在国通貨の最低単位に満たない端数の切捨てを定める。数値検証の受入条件は、適用される換算率を入力とし、切捨て後の額が換算額を超えず、最低単位を一つ加えると超えることを証明すること。平成26年政令第316号は官報号外第216号の目次で2頁掲載を確認した。本文PDFは取得できていない。 [引用原文](evidence/historical-ndl-index-gaps.json) · [官報目次](https://web.archive.org/web/20210927001124id_/https://kanpou.npb.go.jp/old/20140930/20140930g00216/20140930g002160000f.html)

階層解析の導入後、Leanビルドと3件のLeanテスト、原資料を再計算する検査を含むPythonテスト40モジュール238件が通過した（4並列、218.02秒）。GitHub CIの `make check` も通過した。 [階層の回帰テスト](tests/test_numbered_legacy_subitems.py) · [GitHub CI](https://github.com/takanotaiga/jp-law-verification-/actions/runs/48224468419)

## 船舶総トン数の測度手数料と外貨の端数処理

船舶法施行細則第50条第2項と第50条の2第2項、別表三・別表三ノ二を、2016年4月1日付のe-Gov XML2版で照合した。表の結合セルを展開して36の総トン数区間と46の金額セルを確認し、各算例から元のセルと条文へ遡れるようにした。財務省告示第80号のHTMLとPDFは、同日から適用する換算率を1ソル当たり39円、100南スーダン・ポンド当たり630円とする点で一致した。 [原文と金額セル](evidence/historical-foreign-measurement-fee.json) · [財務省の告示](https://www.mof.go.jp/about_mof/act/kokuji_tsuutatsu/kokuji/KO-20160311-0080.html)

同日の船舶法第4条第3項は国外での総トン数測度を日本の領事に申請する経路を定め、第9条第2項はこの経路を改測にも準用する。第20条は20総トン未満の船舶と端舟等を第4条から第19条までの適用外とする。細則第50条第1項が船舶法第4条と第9条を明示しているため、両手数料表の最小区分が20トンから始まる根拠を確認できた。20トン未満・ちょうど・超過・不明・分母ゼロと、端舟等への該否3通りを組み合わせた15例を照合した。20トンちょうどや端舟等の除外を変えた証明書はLeanが拒否した。 [船舶法のe-Gov XML](https://laws.e-gov.go.jp/api/2/law_data/132AC0000000046_20160401_426AC0000000069?response_format=xml) · [条文と境界例](evidence/historical-foreign-measurement-fee.json)

Leanは整数商と剰余を照合してから金額を返す。切捨て後の額が換算額以下であり、最低支払単位を一つ加えると換算額を超えることを公理依存ゼロで証明した。総トン数区間ごとの実額と告示の2換算率を、最低支払単位の仮定3通りで組み合わせた432件、および範囲・入力不備34件で独立した有理数計算と一致した。四捨五入を使うと214件、切上げを使うと408件で条文から導いた金額と異なる。いずれも仮定を明示した算定方法の反例である。 [Leanの算定モデル](JPVerify/ForeignMeasurementFee.lean) · [14件の証明と算例の対応](evidence/historical-foreign-measurement-fee-certificates.json)

個別の測度に適用する区分や別表の備考、各国通貨の最低支払単位、告示第80号が置換した2行以外の換算率は未検証。予算決算及び会計令第114条の引用時点の本文と、対象4引用の経過措置は台帳で未検証のままとした。財務省HTMLの受信原本を `.html.raw` に保存する。配信側が末尾に付加する特定のスクリプトを1箇所だけ除去し、残りの全バイトが記録済みSHA-256に一致する場合に限り、照合用HTMLを保存する。 [再現コマンド](Makefile) · [復元台帳](evidence/historical-recovery-status.json)

空の保存先から原資料5件を取得し、照合用HTMLを含む6ファイル計601,427バイトを保存した。原資料照合、生成物のバイト一致、Lean trust 0の14証明再検査に9.03秒を要し、子プロセス最大RSSは312,788 KiBだった。この取得でのHTML受信原本のSHA-256は `f2da95d0ac646f6a6489768898939de1b75468414548018b66be90933bc3c1ea`。 [照合済み資料のハッシュ](evidence/historical-foreign-measurement-fee.json)

2026年12月8日基準の全件索引10,955版から、削除・非表示・改正文中の引用を除いた7,687,721文を走査した。換算率または通貨・貨幣の端数を示す語に一致した25版45文を取得済みXMLと独立照合した。金額の切捨てを求める規定が4文、給与の切捨てを認める規定が2文、特定タンカーの保険金額を換算する際に使う相場平均値を四捨五入する規定が1文あった。残る38文は分類未確定。対象語彙に基づく抽出であり、語彙外の規定や個別事案への適用を試験したものではない。全件再計算・原文再照合を含む3件のテストが32.05秒で通過した。 [原文・修飾先と集計](evidence/currency-rule-census.json) · [回帰テスト](tests/test_currency_rule_scan.py)

## 測度手数料表の選択と着手後の取下げ

2016年4月1日の二つの細則版で、第50条全3項と別表三・別表三ノ二の備考各2文を照合した。国外での紙申請には別表三、電子申請には別表三ノ二を用いる。上甲板下全部、区分甲板下全部または船体主部全部の改測は全部改測として扱う。測度・改測の着手後に申請人の都合で取り下げた場合や測度が不要になった場合に、総トン数を定められなければ、新規測度には計画総トン数、改測には現に登録されている総トン数を使う。船舶法第20条に基づく適用の判断と、別表に当てはめるためのトン数は個別の入力とした。 [二つのXML版、条文、備考と金額セル](evidence/historical-foreign-measurement-tariff.json)

両表各18区分の下限の前後432例、着手と取下げ等の72例、欠落・不正値等の16例が独立した有理数計算と一致した。20総トンちょうどの紙申請で、通常の一部改測は31,500円、全部改測とみなす場合は48,700円。新規測度・全部改測の電子申請は全18区分で紙申請より100円から1,800円安い。一部改測は2区分で同額、残る16区分で100円または200円安い。上下の区分を比べたとき、新規測度・全部改測の手数料は常に増加し、一部改測の手数料は減少しないことも証明した。 [証明書24件と算例の対応](evidence/historical-foreign-measurement-tariff-certificates.json)

`make foreign-measurement-tariff-audit` で元資料と生成物を照合し、Lean trust 0で公理依存ゼロの証明24件を再検査する。空の保存先では公式XML3件（484,782バイト）の取得を含め10.72秒、子プロセス最大RSSは340,692 KiBだった。金額や一部改測の条件を変更すると証明書が失敗し、着手後の文言や備考を変えると原文照合が拒否することを確認した。個別の船舶・手続の事実と、着手後に完了しなかった測度に外貨納付手続も適用されるかは未検証。 [Leanモデル](JPVerify/ForeignMeasurementTariff.lean) · [回帰テスト](tests/test_foreign_measurement_tariff.py)

この改修でLeanビルドとLeanテスト3件、原資料を使うテストを含むPythonテスト43モジュール253件が通過した（4並列、220.80秒）。

## 2016年4月の未解決4引用の保存版照合

`make april-2016-citation-audit historical-recovery-status` は、細則2版の引用4箇所、対象条項の前後の保存版、後年の公式XMLを照合する。予算決算及び会計令第114条は保存版2件・2017年4月1日版で一致した。船舶安全法施行規則第2条第2項は保存版2件で27節点が一致し、2017年1月1日版との違いは第7号の追加のみだった。保存版の表示日時は日本標準時でも記録し、表示された未施行改正と索引の改正イベントを別々に保存した。 [原文と保存版の取得情報](evidence/historical-april-2016-citation-observations.json)

予算決算及び会計令を改正した箇所について、日本法令索引は平成28年政令第43号第4条を示す。同政令のe-Gov XMLは本則第35条から第39条を収録しており、第4条の改正範囲はこの資料から確認できない。船舶安全法施行規則の改正省令も公布原文と条項別の施行日の照合が残る。引用時点の本文復元は61件中53件のまま、未検証8件のうち補助証拠を台帳に登録したものは7件となった。 [復元台帳](evidence/historical-recovery-status.json)

空の保存先に公式XML、保存版HTMLとCDX目録の計10ファイル（4,172,388バイト）を取得し、照合結果のバイト一致を18.91秒、子プロセス最大RSS 56,696 KiBで再現した。補助証拠と台帳の関連テスト12件が通過した（8.80秒）。

## 会計単位、現金と領事館の測度手数料

ペルーの法律第30381号第2条は、100センティモに分割できるヌエボ・ソルの名称をソルに変更した。中央銀行の2011年通達第2号は、同年5月1日から1センティモ硬貨を流通から外し、会計・非現金決済では1センティモを維持すると定める。同通達は硬貨の交換を5センティモの倍数に限り、現金支払いの端数処理では消費者保護法第44条を参照する。5センティモ硬貨を流通から外す2018年通達第33号の適用日は2019年1月1日。現金の比較算例にはこの2通達を根拠とする5センティモ刻みを用いた。 [官報・中央銀行通達の出典と原文](evidence/historical-currency-payment-basis.json)

在ペルー日本大使館の2016年8月のクスコ出張案内は、旅券・証明書の手数料についてソル現金での納付を求めている。南スーダンの中央銀行法第39条で通貨名と通貨記号を確認し、在南スーダン日本大使館の2025年度領事手数料一覧でSSP建ての表示を確認した。これらの資料から2016年4月の船舶測度手数料に適用する最低支払単位は確定できないため、両国とも適用結果を未確定とする。 [対象事務・時期・証拠の対応](evidence/historical-currency-payment-basis.json)

2016年4月の両手数料表から得た72の区分・測度種別の組合せに、財務省告示の1ソル当たり39円を適用した。1センティモ刻みと5センティモ刻みで切り捨てたとき、52例で金額が異なり、最大差は4センティモだった。48,700円の算例はそれぞれ1,248.71ソルと1,248.70ソルになる。整数倍の粗い単位で切り捨てた金額は増えず、追加の差はその粗い単位未満であることをLeanで証明した。測度手数料の判定が会計・現金比較の設定から独立していることを証明し、会計単位を根拠なしに適用する変異を拒否した。 [7件の公理依存ゼロの証明](evidence/historical-currency-payment-basis-certificates.json)

`make currency-payment-basis-audit` で、原資料のハッシュ、算例、証明書を再検査する。画像のみの法令資料は対象頁と目視転記を記録し、Popplerで描画した該当箇所をTesseractで独立確認する。OCRによる検査は指定した語句を対象とする。個別納付の最低単位、ペルーの消費者端数処理規定が領事手続に及ぶか、南スーダンで当時使えた補助単位・支払手段は未検証。 [再現処理](jplaw/currency_payment_basis.py)

空の保存先から、先行する手数料監査の資料を含む計12ファイル（16,362,990バイト）を取得し、生成物のバイト一致と証明7件を20.79秒で再検査した。子プロセス最大RSSは291,444 KiB。原資料の再検査、支払単位の誤適用、日付・硬貨額の変更を含むテスト5件が通過した（3.33秒）。

## 全文長を対象にした引用抽出の確率標本

2026年12月8日基準の施行中・未廃止版から、本則・附則の非引用かつ有効な2,184,745文を対象にした。文長に上限を設けず、条項番号・相対参照・法令種別の語を使う4層から88文を抽出し、81版の原XMLと照合した。抽出器の出力を見る前に136の引用アンカーを注釈してコミットに固定した。今回の標本は旧32文標本と重複していない。 [抽出・注釈の仕様](research/citation-probability-protocol.md) · [凍結した注釈](https://github.com/takanotaiga/jp-law-verification-/commit/66abe05)

文字列の範囲を一対一で照合した標本の内訳は一致113、不一致の検出11、取りこぼし23。各層の母集団規模で重み付けした適合率は90.2%、再現率は85.0%だった。文単位で層別に1万回再標本化した近似95%区間は適合率82.7〜96.3%、再現率75.9〜92.1%。評価後に追加した感度分析で、明記された法令名の直後にある公布番号の検出も認めると、6アンカーが追加で一致し、適合率95.8%、再現率90.3%となった。 [層毎の集計、区間と全照合結果](evidence/citation-probability-evaluation.json)

「前二号」「前二条」「前二項」「前三項」の6例を取りこぼし、様式・別表を指す参照も漏れた。次の受入項目は、複数条項を指す相対参照を構造化して拾い、根拠のある参照先を列挙できる場合と、先行条項の不足・階層の違い・版の不明で解決できない場合とを測定すること。今回の区間は単独の注釈に基づく。参照先の特定、法的妥当性、対象母集団外の文の精度は未評価。 [標本と原文パス](evidence/citation-probability-sample.json) · [再現コマンド](Makefile)

確率標本の全件再抽出・原文照合を含むテスト5件が27.06秒で通過した。保存済み資料に対する標本監査と支払単位監査の連続実行は22.73秒、子プロセス最大RSSは291,960 KiBだった。

## 「前二項」の参照不足と改正による繰上げ

同じ2,184,745文から「前」に数詞と「項」が続く13,481箇所を抽出した。表示項番号から十分な先行項が見込まれる12,793箇所は一次選別を通過し、項番号を単純な整数として扱えない16箇所は保留した。残る672箇所のうち、431箇所は鍵括弧中の読替えなど、239箇所は表等の文脈の確認を要する。通常の同一条内参照として調べた2箇所では、e-Gov一括XMLとAPIの双方が同じ不足を示した。 [全文走査と原文の対応](evidence/counted-reference-witnesses.json)

- **国の補助金等の縮減その他の臨時の特例措置に関する法律第14条第2項**。1986年5月15日版では「前二項」に対して同条の先行項は第1項のみ。1981年制定時の同文は第3項にあり、先行する2項が存在した。昭和60年法律第37号第11条の改め文は、旧第2項を削除し、旧第3項を第2項に繰り上げる。旧第3項の本文は1986年版と全文字が一致する。昭和61年法律第48号の当該改正ブロックは別表第一・第二を改めている。 [1981年制定文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/09519811204093.htm#CA00079) · [1985年改正文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10219850518037.htm#CA00117) · [1986年改正文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/10419860515048.htm#DA00087)
- **特定計量器検定検査規則附則第31条第1項第4号**。2026年3月24日版の「前二項」に対し、同条の第1項に先行する項は存在しない。当該号の公布原文と改正履歴の確認は残っている。 [e-Govの対象版](https://laws.e-gov.go.jp/law/405M50000400070/20260324_508M60000400018) · [XMLの照合結果](evidence/counted-reference-witnesses.json)

`make counted-reference-witness-audit` は、全件の候補抽出、両XMLでの原文照合、衆議院掲載の制定文・改正文の照合、Lean証明3件の再検査を行う。先行項の不足2件と、繰上げの指示・前後の本文一致を公理依存ゼロで証明した。各事案における経過措置と法的効力は未判定。 [証明書と原資料の対応](evidence/counted-reference-witness-certificates.json)

## 数詞付き相対参照の実装と全件再検証

「前二項」「前三条」「次二号」のような参照を標準の引用解析に組み込んだ。引用元と同じ親を持つ同種のXML節点を順に確認し、対象の全件を法令本文順で記録できる場合に参照先一覧を返す。読替え、別版、鍵括弧、階層境界、欠落や非表示を含む場合は理由を付けて保留する。附則の合成本では原改正法の必要な前後の条項が収録されない場合があるため、附則の通常解決も保留した。デジタル庁の法制事務調査でも、相対参照を出力できず改正の波及を目視で確認する課題が指摘されている。 [デジタル庁調査概要9頁](https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/2bffaa69-0ae4-4dc0-8db8-111703402ef6/e94b03b5/20240418_meeting_digital-system-reform-wg-legal-practice_outline_01.pdf#page=10)

固定した全件索引10,955版、7,687,724文で、候補73,000文から77,817件を抽出した。引用範囲は5,467版の原XMLから独立に照合した。48,583件について参照先の並びと位置を原XMLから再構成し、Lean trust 0で507証明を再検査した。残る29,234件には保留理由を付けた。先行する確率標本で検出できなかった数詞付き相対参照6件は、すべての対象節点を確認した。この標本は開発にも使った。 [全件集計と照合例](evidence/counted-reference-index.json) · [証明モジュールのハッシュ](evidence/counted-reference-index-certificates.json)

括弧内の他法参照が後続の数詞付き相対参照にまで及ぶと扱っていたため、補助金特例法第14条第2項の「前二項」が標準の検査で保留されていた。丸括弧と鍵括弧が正しく閉じ、先行する他法引用がすべて「以下この条において同じ。」などで終わる説明の丸括弧内にある場合に限って、括弧の外に続く数詞付き相対参照を再判定した。法令名や条項番号等に直接続く括弧は対象から外した。変更前後の全77,817件を版、パス、引用範囲で照合した結果、34件に参照先が加わり、公布資料で確認済みの補助金特例法の1件が先行項不足になった。旧来の解決結果は全件一致した。別版や読替えに関わる9件は従来どおり保留した。この差分は独立した精度推定に含めていない。 [対象と保留の集計](evidence/counted-reference-index.json)

同一親に必要数の節点がないと出力した4件を個別に確認した。昭和27年法律第120号第3条の「前二条」は、衆議院掲載の制定文では改め文を置く第1条と第2条を指し、e-Govの合成本は第3条から収録している。奄美群島の復帰に伴う自治省関係政令第5条の「前四条」は、合成本の最初が第5条で、御署名原本の本文との照合は保留した。補助金特例法の1件は、制定・改正文とXMLを再読込し、引用範囲と既存の証明書2件の識別子を全件索引の行に結び付けた。 [制定文と合成本の比較](evidence/counted-reference-source-review.json) · [補助金特例法の証明書](evidence/counted-reference-witness-certificates.json)

経済産業省組織規則第314条では、2015年6月の旧e-Gov保存版で第6号にあった「前五号」が、2016年12月の保存版では第5号に残る。旧第3号の訟務に関する事務は、後の保存版では総務課の第307条第15号に同文で現れる。第314条で繰り上がった3号の本文も前後で一致する。2017年4月版と2026年8月版の公式XMLでも先行する号は4つで、2026年版の第307条第15号にも同じ文がある。どの改正省令が変更を指示したかと、個別事案の効力は未確認。 [保存版、公式XMLと検査結果](evidence/counted-reference-source-review.json) · [原文比較の証明書](evidence/counted-reference-source-review-certificates.json)

`make counted-reference-index-audit counted-source-review-audit counted-reference-witness-audit` で全件走査と証明再検査を再現できる。固定した索引を読取専用で使い、全参照行をJSON Lines、生成したLeanソースをモジュール単位で `data/` に保存する。走査と原XML照合は213.85秒、最大RSS646,684 KiB。試行と確定の2回で全参照行のSHA-256が一致した。位置の証明再検査は4並列で92.91秒、子プロセス最大RSS282,388 KiBだった。 [再現コマンド](Makefile)

## 附則の相対参照と公布時の条項

全件検査で保留された附則の数詞付き相対参照11,218件を、978法令・1,800版・5,993附則ブロックの原XMLで再照合した。合成本で必要数の節点が見える参照は9,024件、足りない参照は1,708件、出現形が未対応の参照は486件だった。不足のうち1,707件は抄録フラグが真だった。11,218件のうち、9,571件は抄録フラグが真、3件は偽、1,644件はフラグなし。改正法令番号がある7,652件のうち、固定索引だけで番号を一意に照合できたのは45件。各参照に見えている節点、原XMLのハッシュと公布資料の候補を保存し、法的適用は全件を保留した。 [全件集計](evidence/counted-supplement.json)

衆議院掲載の平成29年法律第36号附則第4条第4項の「前三項」は、公布文の第1項から第3項に対応する。この改正法の同じ箇所を引用する索引内の27版すべてを照合した。住民基本台帳法の19版では第2項、番号利用法の7版では第3項、地方公共団体情報システム機構法の1版では第2項・第3項が抄録から省かれていた。27版すべてで第4項の文言が公布文と一致し、抄録フラグが真だった。経過措置が適用される個別事案と表の内容は未検証。 [衆議院掲載の公布文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19320170524036.htm#DA00091) · [附則XMLの照合結果](evidence/counted-supplement-publication.json)

昭和37年法律第161号附則第9項の「前八項」については、同じ公布条項を収める183法令・384版を全件照合した。382版で参照先の一部がなく、うち367版は第7項だけが省かれていた。残る公職選挙法2版は全8項を含む。両版の第7項に、衆議院掲載文と「薄」「簿」の表記差が2か所ずつある。画像を取得できなかった御署名原本の表記は未確認。版ごとの欠番を原XMLから再現し、欠落の組合せに対応する公理依存ゼロのLean証明5件を再検査した。 [制定本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04119620915161.htm#DA02402) · [384版の照合](evidence/counted-supplement-1962.json)

別の4改正法については、142法令・456版の645件を公布文と照合した。549件で公布文の対象が不足し、81件では必要な数の条が見えていても公布時の対象と異なり、15件では対象の条番号が一致した。例えば令和8年法律第46号附則第5条の「前三条」は公布文では第2・3・4条を指す。抄録52件では第3条がなく、単に直前の3条を取ると第1・2・4条になる。公布文の附則第1条第1号は第5条を公布の日から施行すると定めている。一部の抄録では表示された条にも公布文のただし書が含まれないため、条番号の比較と本文の差分を記録した。経過措置の個別適用は未検証。 [令和8年法律第46号の公布文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/22120260624046.htm#DA00239) · [4改正法の全件比較](evidence/counted-supplement-article-publication.json)

追加取得した公布文を含め、条参照の監査を23改正法・1,179件・607版に拡張した。996件で対象が不足し、114件で表示順から選んだ条が公布文の対象と異なり、69件で条番号が一致した。前回の645件は各行がバイト単位で一致した。平成11年法律第220号附則第4条「前二条」は60件すべてで対象が不足する。平成15年法律第61号の同じ条番号と語形は、54件中50件が不足、3件が異なる対象、1件が一致した。 [条参照の全件比較](evidence/counted-supplement-article-publication.json)

3改正法の項参照83件も別途照合した。昭和39年法律第169号は68件すべてで第5項「前三項」が指す第2〜4項の一部を抄録が欠く。昭和51年法律第54号の10件は、公布文の第4〜6項に対し表示位置から第3〜5項が選ばれる。3法の照合全体では70件で対象が不足し、13件で項数は足りても対象が異なった。 [項参照の全件比較](evidence/counted-supplement-paragraph-publication.json)

平成16年法律第146号附則第2・3項は、平成17年法律第114号第5条の2005年12月1日施行と同法第6条の2006年4月1日施行を区別して改文を再現すると、後続版の原XML計6件と全文一致した。第4項の初回照合では平成17年法律第115号附則第11条と平成24年法律第96号附則第12条を再現し、原XMLとの差を2つの引用番号に絞った。 [施行条項と原XMLの再現](evidence/supplement-salary-amendment-replay.json)

第4項の残差は、平成20年法律第95号附則第6条による第二条の三から第二条の四への改番と第三号から第六号への繰下げ、平成26年法律第107号附則第4条による第六号から第五号への繰上げで解消した。公布文からの改文を旧e-Gov保存版4件、公式APIの2版、一括XMLの1版と照合し、7件すべてで本文が一致した。本文の一致と置換を確認するLean証明7件の公理依存はゼロだった。2009年4月1日の施行日は衆議院議院運営委員会の記録に基づく。施行期日政令原本と経過措置の個別適用は未照合。 [時点別再現](evidence/supplement-salary-renumbering.json) · [証明マニフェスト](evidence/supplement-salary-renumbering-certificates.json) · [衆議院の記録](https://kokkai.ndl.go.jp/txt/117104024X02320090331/14)

改正法令番号の属性がない3,566件はすべて合成本の先頭の附則にあり、2,589件に抄録の明示があった。昭和32年法律第166号の制定附則第7条「前五条」は第2〜6条を指す。該当するe-Govの2版を照合し、第7条の文言が公布文と一致し、第2・4・5条が表示から省略されていることを確認した。原XMLと公布文からの番号の比較をLeanで再検査した。 [原XMLとの照合](evidence/counted-supplement-unnumbered-nuclear.json) · [証明マニフェスト](evidence/counted-supplement-unnumbered-nuclear-certificates.json) · [衆議院掲載の制定本文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/02619570610166.htm#DA00393)

全11,218件のうち1,675件を公布文と照合した。内訳は先行条項を欠く1,477件、条項数が足りても公布時の対象が異なる127件、公布時の条項番号が全て見える71件。残る9,543件のうち、合成本で先行条項が不足する231件を記録した。7改正法の12件を別実装で原XMLと公布HTMLから再計算し、条・項の順序と分類が全件一致した。12件は各表示状態から選んだ照合標本で、母集団の誤り率は推定していない。 [照合済み範囲と保留台帳](evidence/counted-supplement-publication-coverage.json) · [独立照合](evidence/supplement-window-crosscheck.json)

`make counted-supplement-audit` は先行する全件参照行を検証し、附則監査のJSON Linesと公布文との照合を再現する。附則原XMLの走査は並行実行下で390.19秒、最大RSS315,772 KiBだった。既に附則監査のJSON Linesがある場合は `make counted-supplement-publication-audit` で公布文との比較から再実行できる。 [実行コマンド](Makefile)

### 地方税法附則の読替表の引用元

地方税法附則第9条の5と第17条の2にある読替表について、26版の156セルを上欄が指定する本則に結び付けた。104セルは上欄に対象条項が明記され、52セルは罫線の開いた連接から上欄を特定した。指定された延べ364項の全てで、各版の本則に中欄の字句が1箇所見つかった。異なる8種類の原文上の位置を、Leanで公理依存ゼロで再検査した。読替前の字句の所在を示す照合であり、個別事案での読替の適用は未検証。 [原XMLとの対応](evidence/local-tax-substitution-table.json) · [証明書](evidence/local-tax-substitution-table-certificates.json)

この156件を公布文と照合した1,675件とは別に記録した。いずれの照合も未実施の9,387件には、表示上の先行条項が不足する231件と、引用元の条項範囲を特定していない330件が含まれる。 [引用元の照合状況](evidence/counted-supplement-publication-coverage.json)

### 令和8年民法改正に連動する施行日

令和8年法律第46号附則第5条の政令委任は2026年6月24日の公布日に施行される。同条が参照する附則第2〜4条は、令和8年法律第45号の一般施行日に連動する。戸籍法第81条第2項では、遺言書の添付に関する改正は第45号附則第1条第2号の施行日、第1号の改正は一般施行日に連動する。e-Govの8版を照合し、未施行版の日付ラベルに政令指定を示す注記があることを記録した。政令による具体的な指定日は未確認。 [公布文と8版の照合](evidence/adult-guardianship-phased.json)

消費者契約法第8条の3に関し、一般施行日前の締結には経過措置が及び、施行日当日の締結にはこの経過措置が及ばないことを、施行日を入力とするモデルで検査した。`make adult-guardianship-phased-audit` で原文との対応と公理依存ゼロのLean証明8件を再検査できる。個別契約での適用は未検証。 [Lean証明書](evidence/adult-guardianship-phased-certificates.json)

## 経済産業省組織規則の改正省令の範囲

第314条の繰上げを挟む旧e-Gov保存版の日付間に、国立国会図書館の沿革が記録する改正省令は7件。保存された官報第6564号の2頁で、このうち平成27年経済産業省令第52号の改め文と附則を照合した。2015年6月30日公布、同年7月1日施行で、改め文は第16条第2項の追記と、第30条の次への第30条の2の新設を指示する。第307条・第314条との直接の条番号の交差がないことを公理依存ゼロのLean証明で確認した。変更を指示した省令の特定には残る6件の公布本文が必要。 [国立印刷局の官報保存版](https://web.archive.org/web/20150630132627id_/http://kanpou.npb.go.jp/20150630/20150630h06564/pdf/20150630h065640002.pdf) · [公布・沿革の照合](evidence/counted-meti-ordinances.json)

## 水道メーターの経過措置と23版の照合

特定計量器検定検査規則附則第31条第1項第4号の「前二項」について、固定したe-Gov履歴一覧にある2016年8月1日から2026年3月24日までの23版すべてを取得した。同じ文言と原文中の引用位置が23版に共通し、同条第1項の前に項は存在しない。隣接する第2号・第3号には小流検査と大流検査の表がある。旧版の1段見出しと後続版の2段見出しを照合した結果、口径に対応する両表各15行の値は同じだった。第4号の「前項」「前二項」が法的に何を指すかと、1993年の公布本文は未確認。 [全版の原文と表](evidence/water-meter-history.json)

`make water-meter-history-audit` で23版の取得と照合を再現できる。保存済みデータでは3.52秒で公理依存ゼロの証明1件を再検査した。証明の対象は観測した文言と先行項数で、表の見出しの照合には記録した正規化規則を使った。 [固定した履歴一覧](evidence/water-meter-history-api-inventory.json) · [証明書](evidence/water-meter-history-certificates.json)

## 番号付き別表・様式への参照

科学警察研究所の内部組織規則第18条第1項の「別表一の項の第三欄又は第四欄」を2019年と2020年の日付指定XMLで照合した。両版で「一」は見出しを含む物理第2行で、引用する2列の論理位置と物理位置が一致した。2020年6月7日の版で両セルの内容に変更があり、同じ座標でも本文のハッシュが異なった。列結合、見出し交換、「又は」から「及び」への変異を検査した。 [原文と列の照合](evidence/appendix-column-references.json)

「別表一の項」など、表番号として照合できなかった69引用を18の原XML版で再検査した。64件で番号のない別表の行を確認した。うち1件は先頭に無番号の行があるため、表示上の「一」がXMLの物理2行目にある。引用する第3・第4欄の詳細は未検証。さらに5件で結合セルのある表の見出しを確認し、列や下位の試験項目の参照は保留した。実XMLに別の「別表第一」を追加しても結果は変わらず、元の別表を除くか同じ行番号を重複させると保留した。 [69件の原文と分類](evidence/appendix-row-references.json) · [再検査と変異テスト](tests/test_appendix_row_references.py)

保留の5件は特定複合観光施設区域整備法関係手数料規則第4条第1項にある。結合と罫線を再構成し、第1〜5区分の試験番号24・23・20・34・6を費用額の論理第3欄に結び付けた。5セルとも「当該試験に要する時間一時間までごとに一万七千二百円」と一致した。一括XMLと版指定APIの両方で表全体の論理構造を照合し、区分を変える、試験番号を重複させる、結合を切る変異を拒否した。 [費用額と根拠セル](evidence/ir-fee-cell-references.json) · [変異テスト](tests/test_ir_fee_cell_references.py)

固定索引の10,955版・7,687,724文を走査し、98,451文から番号付きの別表・様式の参照候補172,137件を得た。4,282版の原XMLで候補文を照合し、直下の表題7,807件、入れ子の表題91件に構造上の対応を確認した。残る164,239件には保留または対象外の理由を付けた。確定走査は162.30秒、最大RSS461,928 KiB。 [集計と保留理由](evidence/numbered-appendix-references.json)

入管法の「別表第一の五」は別表第一に含まれる「五」、国家公務員等の旅費支給規程の「別表第二の一」は別表第二に含まれる「一　本邦」に対応する。関税定率法の別表には「第二五類」が入れ子の表見出しとしてあり、類番号から個別の別表番号は決められない。水道法施行規則が参照する旅券法施行規則の「別表第一」は、原XMLの `AppdxStyle` に格納されている。法的適用と添付画像の本文は未検証。 [四つの原文と構造照合](evidence/numbered-appendix-source-review.json)

XML型の組に基づく初回走査で表示名を照合できなかった303件を、日本語の表題を使って再判定した。156件で一意の表題を確認し、61件は未対応表題、2件は正規化の衝突、84件は表示名の不在として残った。旧版で一致していた別の3件も、異なるXML型に同番号があったため保留に戻した。全172,137件の出典位置は一致し、構造上の一致は差し引き153件増えた。差分の再現では、コミット `089a983` と現行の `jplaw.numbered_appendix` で同じ索引を走査し、両版の報告書とJSON Linesを `jplaw.numbered_appendix_delta --verify` に渡す。 [全件差分](evidence/numbered-appendix-label-delta.json)

## 沖縄のホテル登録に残る削除済み別表への参照

沖縄の復帰に伴う運輸省令の適用の特別措置等に関する省令第44条第2項は、現在のe-Gov XMLでも国際観光ホテル整備法の「別表第一第七号の二又は別表第三第四号の三」を引用する。関連政令第27条にも別表第一・第三への引用がある。1964年の改正法には前者と同じ参照と増改築までの経過措置がある。1992年公布の改正法には「別表第一から別表第三までを削る。」とあり、施行規則の附則が1993年4月1日の施行を明記する。現行の対象法律XMLにも本則直下の別表節点は存在しない。Lean証明は削除範囲、現行XMLと版の日付順を確認する。旧別表の内容が個別事案で経過措置により適用されるかは未検証。 [1964年の改正文](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/04619640502079.htm) · [1992年の削除指示](https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/houritsu/12319920529064.htm#CA00223) · [現行参照と証明書](evidence/okinawa-hotel-appendix.json)

## 同一条の義務・禁止と数値境界

個人情報保護法第81条の存否を伏せる拒否と、第82条第2項の書面通知を、応答の文面・理由・書式を観測するモデルで照合した。拒否を書面で通知する両立例と、実在時だけ拒否した場合や理由が異なる場合に存否が推測できる反例をLeanで検査した。個人情報保護委員会のガイド、行政手続法第8条、令和3年改正公布文を出典にした。指定の2語形を法令2,184,745文で検索し、同じ条文構造を3法で確認した。証明5件の対象は個人情報保護法のモデル化した応答項目で、個別通知の適法性と応答時間による推測は未検証。 [原文・ガイド・反例](evidence/privacy-existence-notice.json) · [Lean証明](evidence/privacy-existence-notice-certificates.json)

許可と禁止の文末表現を用いた追加診断では、現行法令2,184,745文から8組を確認し、同一法令と定型文の依存を考慮すると代表は6組になった。独立注釈では明示的な優先4件、禁止側の明示例外1件、補助金の使途区分1件を確認し、原XML8版の54範囲を再検査した。事前の最小標本8件に届かなかったため、今回はモデルの評価値を算出していない。 [走査と標本](evidence/permission-prohibition-diagnostic.json) · [独立注釈](research/permission-prohibition-diagnostic-annotations.json)

道路整備特別措置法第29条第2項の供用開始義務は、第1項による通知の受領を条件とする。その通知は同じ工事の第27条第1項の完成検査に合格した後に発せられる。道路管理者と有料道路管理者を兼ねる場合でも、この条件をともに満たす時点で第29条第3項の検査前禁止が並立しないことをLeanで検査した。途中検査や別工事の合格では条件を満たせず、通知の受領だけで義務が生じるとした場合の形式的反例も検査した。成立時の公布文、2004年改正、施行済み18版の関連5条を照合した。「遅滞なく」の具体的な期限、2004年改正の施行期日政令本文、個別工事への適用は未検証。`make toll-road-opening-timing-audit` で原文と公理依存ゼロの6証明を再検査する。 [法令・省令・公布資料](evidence/toll-road-opening-timing.json) · [Lean証明](evidence/cases/TollRoadOpeningTimingCertificates.lean)

民事執行法の配当手続では、第161条第7項から準用する第107条第5項の届出が第109条の即時配当義務の前提となり、第166条第3項が4週間の配当を制限する。扶養等の債権を持つ差押債権者がいない対象事件では、同じ期間は第161条第5項の管理命令も効力を生じない。適法な管理命令に基づく届出という条件のもと、4週間の禁止中に即時配当義務が発生しないことをLeanの公理依存ゼロの5証明で検査した。附則第3条第3・4項は施行日前申立てについて両方に従前の例を残す。対象の3版を原XMLで照合した。施行政令は書誌を確認し、本文未取得のため具体的な施行日はe-Gov版表示で確認した。 [義務の発生条件と待機期間](evidence/civil-distribution-timing.json) · [証明](evidence/civil-distribution-timing-certificates.json)

現行法令2,184,745文のうち、「次項の規定に該当する場合を除き」等の固定語形を含む125箇所を98版の原XMLで照合した。同一条の連番次項に結び付いた110箇所のうち、対象の義務と禁止が並ぶ語形は土地改良法第8条第4・5項の1件だった。次項の対象事業全体を除く読みと、次項が実際に禁止する場合を除く読みを個別に符号化し、いずれでも義務と禁止は同時に適用されなかった。要件に適合した特別事業に決定義務が生じるかは読み方で異なる。Lean証明3件を公理依存ゼロで検査した。 [原XMLと検査範囲](evidence/next-paragraph-exclusion.json) · [証明書](evidence/next-paragraph-exclusion-certificates.json)

現行本則・附則の2,184,745文を走査し、同一条において同じ行為の文字列に「しなければならない」と「してはならない」が続く46組を、30版の原XMLで再照合した。5組に「前項の規定にかかわらず」、1組に「前項の場合以外の場合には」と続く文言があった。走査と照合は26.72秒、最大RSS172,352 KiB。語形の一致は同じ主体・適用範囲を立証しないため、別途検証した2組を除く44組は保留した。 [全候補と根拠箇所](evidence/same-article-opposition.json)

旅客自動車運送事業運輸規則第50条第6・7項の回送板掲出は、掲出を求める場合の補集合を禁止の範囲としている。薬機法第23条の7第1・2項の登録は、申請者に欠格事由があれば第1項の登録義務に優先して禁止する。この二つの条件を公式XMLに結び付け、符号化した範囲で義務と禁止が同時に適用されないこと、優先や例外を外すとその性質が崩れることをLeanで確認した。 [条件と証明書](evidence/same-article-opposition-certificates.json)

別担当が46組から無作為に12組を抽出して原文を再照合した。5組は明示の例外・優先、手続の前後、または行為の対象の違いを確認した。残る7組は登録義務の要件と登録禁止の欠格事由が別々に規定され、当該条に優先を明記する文言がないため、解釈を保留した。この類型の件数の95%区間は46組中15〜37組。区間は語形で抽出した候補群に限り、法的な矛盾の件数や全法令での頻度は未推定。 [独立評価と抽出方法](evidence/opposition-probability-review.json)

独立評価で保留した航空法第132条の70について、登録講習機関に関する省令第3条第2項第6号と国土交通省の取扱要領を照合した。講師の適格性に関する資料と別に、申請法人の役員に欠格事由がないことを示す書類が必要とされている。行政の公表手続を確認できたが、裁判上の解釈と個別申請の結果は未検証。 [国土交通省の取扱要領](https://www.mlit.go.jp/koku/content/001977738.pdf) · [省令・公表資料の照合](evidence/opposition-aviation-procedure.json)

閉鎖型スプリンクラーヘッドの技術上の規格を定める省令第5条の2第1号の試験温度表は、第3号からも参照される。原XMLとAPIの両方から表を再構成し、標示温度が78.5、120.5、162.5、203.5、259.5℃であれば、この表から試験温度を選べないことを確認した。57℃から302℃までの整数246点には、いずれも該当行が一つある。Lean trust 0で公理依存ゼロの6証明を再検査した。型式承認などで小数の標示温度が許されるかは未検証。 [公式XMLと評価入力](evidence/sprinkler-temperature.json) · [数値境界の証明書](evidence/sprinkler-temperature-certificates.json)

第5条の2の試験温度表6行は、2025年4月4日の意見公募資料、7月30日の公布資料、現行e-Gov XMLで一致した。公布資料は標示温度を色に加えて数字等でも表示できる旨を掲げる。消防法施行規則第14条第1項第7号は、設置用の分類に「七十九度未満」など、連続する温度区分を使う。設置分類とワックスコーティング試験の規則には異なる適用条件がある。 [公布資料と施行規則の照合](evidence/sprinkler-publication.json)

全10,955版で「標示温度の区分」など10種類の見出しを検索し、11版・21列を原XMLから再照合した。作用域や結合セル等を検査し、数値判定の対象になった11列・27境界では、境界の欠落5件がすべて第5条の2にあり、重複は0件だった。この集計の対象は指定した見出しと対応した表構造に限る。 [温度表の比較集計](evidence/temperature-schedule-census.json)

## ローカルLLMによる参照候補の予備評価

既存の引用確率標本88文から、固定したハッシュ順で4層各3文、計12文を抽出した。Qwen2.5-1.5B-InstructのQ4_K_M版をCPU上のllama.cpp b6980で実行し、注釈回答を入力に含めず原文の引用候補を生成した。注釈10件のうち、候補が範囲を含んだのは6件、見落とし4件、余分な候補6件だった。境界まで完全に合った候補は0件で、1文は出力上限で打ち切られた。旧解析が見落とした信託法第80条第4項の「前三項」を1件拾ったが、現行の数詞付き相対参照の解析ですでに解決している。小標本の処理時間は201.03秒。法的な参照先や解釈の妥当性は評価していない。 [モデル応答とハッシュ](evidence/local-citation-pilot-attempts.json) · [引用範囲の評価](evidence/local-citation-pilot-evaluation.json)

`make local-citation-pilot-audit` で、保存済みモデル応答を原文と照合して採点し直せる。推論の再実行は、llama.cpp b6980とQwenのGGUFを取得し、保存済み応答の設定欄のSHA-256と照合してから次を使う。モデル応答は候補台帳だけに書き込み、検証済みの参照・意味判断には取り込まない。 [llama.cpp b6980](https://github.com/ggml-org/llama.cpp/releases/tag/b6980) · [Qwenのモデル](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9)

```bash
"$JPLAW_LLAMA_SERVER" --model "$JPLAW_CITATION_MODEL" --alias "$(basename "$JPLAW_CITATION_MODEL")" \
  --host 127.0.0.1 --port 18092 --threads 2 --threads-batch 2 --ctx-size 2048 --parallel 1 --n-gpu-layers 0
```

```bash
python -m jplaw.local_citation_triage --per-stratum 3 \
  --sample evidence/citation-probability-sample.json \
  --annotations evidence/citation-probability-annotations.json \
  --baseline evidence/citation-probability-evaluation.json \
  --model "$JPLAW_CITATION_MODEL" --runner "$JPLAW_LLAMA_SERVER" \
  --cache data/local-citation-pilot-attempts.json --output data/local-citation-pilot-evaluation.json
```

## 出生届と児童手当の期限の照合

戸籍法第43条・第49条は国内出生の届出期間を出生日を含む14日とする。児童手当法第7条・第8条の認定請求と支給開始について、こども家庭庁は月末近くの出生時に翌日から15日以内の請求で請求月分から支給すると案内する。2026年2月26日出生で期限延長がなく、児童手当の受給要件を満たす例では、国内出生届の末日は3月11日。両手続を3月13日に行うと出生届は期間外だが、児童手当の認定請求は3月分からの支給を保持する。3月11日に出生届を出しても認定請求が3月16日なら通常則で4月分からとなる。両方の期日を使う個別事案の事実、例外的延長、公務員の認定手続は未検証。 [公式資料・該当条項・計算例](evidence/newborn-claims-timing.json) · [こども家庭庁の案内](https://www.cfa.go.jp/policies/kokoseido/jidouteate/annai) · [横浜市の出生届案内](https://www.city.yokohama.lg.jp/kurashi/koseki-zei-hoken/todokede/koseki-juminhyo/todokede-touroku/koseki/syuxtusyou.html)

`make newborn-claims-timing-audit` で出生時・最終例示日・基準日の条項と行政資料を照合し、起算日の差と反例を公理依存ゼロのLean証明5件で再検査する。児童手当法第8条第3項が出生時に適用されることは、条文上の明文と区別してこども家庭庁の案内に基づく仮定として記録した。 [証明書と仮定](evidence/newborn-claims-timing-certificates.json) · [変異試験](tests/test_newborn_claims_timing.py)

## ローカルLLMによる同一条の義務・禁止の予備評価

続く盲検では前回と重ならない12件を選び、許可された根拠IDだけを返す文法を使った。独立注釈は保留11件と明示の例外・優先1件。12応答が形式検査に通り、モデルが選んだ根拠IDはすべて原XMLの位置に一致した。分類一致は8件で、根拠付きの正しい確定判断は0件だった。対象が異なるとした3件は、各事例で同じ原文の1文から根拠を選んでいた。固定ルールは12件、全件保留は11件が一致した。モデルは事前の採用基準を満たさず、正解に対象・時点の違いがなかったため、その分類の再現率は推定できない。`make addressed-opposition-pilot-audit` で標本、独立注釈、保存応答の採点を再現する。 [固定した手順と入力](evidence/addressed-opposition-pilot-protocol.json) · [独立注釈](research/opposition-address-heldout-annotations.json) · [比較結果](evidence/addressed-opposition-pilot-evaluation.json)

独立に注釈した同一条の12組について、対象条の原XML全文と候補の行番号を同じローカルモデルに与えた。注釈を入力に含めず、明示の例外・優先、対象や手続時点の違い、保留の3分類を出力させた。原文引用は指定行の4〜40字と一意に一致する場合に採点した。保留は3件、根拠の位置または長さが不適格だったものは4件、指定行に引用がなかったものは3件。原文内の位置を確認できた非保留の仮説は2件で、そのうち独立注釈と分類が一致したのは1件だった。いずれの引用も独立注釈の根拠範囲との重なりはなかった。不適格を不一致として全体では2/12件、全件を保留とする比較基準では7/12件。CPU2スレッドで計371.45秒。引用が法的な関係を立証するかは未評価で、実運用の判断にはこの仮説を使っていない。 [応答とモデル設定](evidence/local-opposition-pilot-attempts.json) · [原文照合と採点](evidence/local-opposition-pilot-evaluation.json)

`make local-opposition-pilot-audit` が保存済み応答を元の条文と照合する。推論を再実行する場合は参照候補の実験と同じモデル・実行ファイルを使い、サーバーのポートを18093、コンテキスト長を4096に設定する。

既存の決定ルールも注釈済みの同じ12組で評価した。前項の明示的な優先・補集合の抽出結果を明示に割り当て、その他を保留にしたとき、明示1件と保留7件の計8/12件が一致した。明示の残り1件と対象・手続時点の違い3件は保留になった。抽出結果のハッシュと引用範囲を固定し、原XMLから再採点できる。 [既存ルール・全件保留・モデルの比較](evidence/local-opposition-pilot-evaluation.json)

```bash
python -m jplaw.local_opposition_triage \
  --model "$JPLAW_CITATION_MODEL" --runner "$JPLAW_LLAMA_SERVER" \
  --cache data/local-opposition-pilot-attempts.json --output data/local-opposition-pilot-evaluation.json
```

### 許可・禁止の両側の根拠候補を指定する事後診断

既存の許可・禁止の独立注釈6件で、根拠IDの順序を許可側・禁止側に限定した場合と順序を制約しない場合を比較した。原文と候補メニューは両条件で同一。モデルは両条件とも6件全てを保留し、根拠を選ばなかった。全候補を総当たりすると、独立注釈の両側の条件と関係の根拠を同時に指せたのは3件だった。工業用水法第5条と道路交通法第8条では許可条件と優先を異なる候補に分割し、公営住宅法施行規則第11条では禁止条件を置く配下の号が候補に入らなかった。過去の同一文内の根拠選択3件は順序検証で棄却できた。採点は `make permission-prohibition-menu-pilot-audit` で再現できる。この6件で文法制約による精度向上は観測できなかった。 [手順・モデル設定・失敗例](research/permission-prohibition-menu-pilot.md) · [保存応答](evidence/permission-prohibition-menu-pilot-attempts.json) · [採点結果](evidence/permission-prohibition-menu-pilot-report.json)

同じ6件で関係の根拠を別枠にすると、注釈に対応する組がある事例は3件から5件に増えた。列挙を明示した本文の直下にある号も対象にすると6件になった。原文のアンカーの半分以上との重なりを要求すると順に1件、2件、3件だった。この追加検査は索引から選べる原文だけを測定した。改良後のモデル推論は未実施。 [原文範囲・除外条件・再現手順](research/permission-prohibition-menu-reach.md)
