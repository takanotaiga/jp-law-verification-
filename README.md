# Japanese law verification in Lean 4

This repository indexes the e-Gov bulk XML archive and supplements it with the e-Gov API v2 inventory for a specified date. It runs structural and citation analysis across every acquired revision, preserves provenance, exports review candidates, and generates replayable Lean 4 certificates for specified encoded claims. See [acceptance criteria](GOALS.md), [research sources](research/SOURCES.md), and the [run report](evidence/RUN.md) for the measured scope and open gates.

## Reproduce the run

Use Python 3.12, SQLite from the Python standard library, and elan. The Lean toolchain is pinned in [lean-toolchain](lean-toolchain). Run from the repository root. The observed SQLite projection needs several gigabytes. Allow at least 15 GB free for this date and additional room when acquiring further historical material.

```sh
make check
make run ASOF=2026-12-08
JPLAW_INTEGRATION=1 make check
python -m jplaw.source --asof 2026-12-08 --history
python -m jplaw.snapshot --asof 2026-12-08 --verify
python -m jplaw.cert_audit
python -m jplaw.sample --labels evidence/citation-labels.json
```

The archive and API are mutable upstream. For exact reproduction use the original files under `data/` and verify their SHA-256 hashes against [the source manifest](evidence/source-manifest.json). The preserved source bundle extracts directly into `data/` with `tar --zstd -xf <bundle> -C data`. A fresh download may yield a different catalog or edition with the same calendar date. Run acquisition against a fresh data directory to observe changes, then choose that directory with `--data` on acquisition, index, audit, snapshot and reporting commands. Persistent API files allow the synchronizer to resume. A different archive fingerprint invalidates archived projection rows. Unchanged API response hashes and an unchanged archive avoid reparsing. Revision projections and analyses publish in SQLite transactions. Run one writer for each database and data directory at a time.

`make proof` builds Lean and checks the modules. Use `python -m jplaw.prove --replay` for clean trust-zero replay even when a local success log already exists. `python -m jplaw.changes` derives structural diffs and delegation leads in `data/derived/`. Read findings in [the standalone explorer (up to 200 per class)](evidence/findings.html), [JSONL](evidence/findings.jsonl) or by SQL. For the complete index, query with `python -m jplaw.query --text 無線設備 --proved` or SQL. No service is required.

```sql
SELECT f.class, f.grade, f.revision, f.path, f.certificate, f.evidence
FROM finding AS f
JOIN revision AS r ON r.id = f.revision
WHERE r.law = '129AC0000000089'
ORDER BY f.grade, f.class, f.path;
```

## Source to evidence

1. **Acquisition.** The bulk ZIP manifest and XML names must be bijective. API offset pages are retained and validated. Exact API revision XML is acquired for IDs absent from the bulk archive. Raw source bytes, SHA-256, archive member or API URL, and XML paths identify every evidence item. The history sync stores revision metadata separately. The Gazette, attachments, historical bodies outside the acquired inventories, and court judgments require separate acquisition.
2. **Projection.** The index stores every sentence and addressable XML element with scope, nesting, numbering, edition identifier, quoted-amendment context and inherited Delete/Hide. XML files remain byte-exact. Sentence text omits ruby pronunciation and uses the base wording in document order. Offsets are Unicode code-point offsets into that projection. Table rows, amendments and supplementary blocks retain their paths. Historical and current identities are separate. An Expat audit independently verifies the source hashes, XML paths, text and flags.
3. **Analysis.** Indexed SQLite joins and per-worker edition caches support lookup at scale. The grammar recognizes explicit Japanese ordinals, qualified law numbers or known titles, and a subset of relatives. Direct paragraph/item lookup excludes table-local numbering namespaces. Ambiguous antecedents, extension ranges, generic delegated-law references, quotation, title ambiguity, supplementary scopes, and historical substitution contexts get explicit unresolved states. The API inventory supplies a coarse as-of context. The resolver cannot decide provision-by-provision transition rules.
4. **Evidence.** The grades are `xml-structure`, `citation-review` and `semantic-review`. A distinct certificate field shows whether Lean proved an encoded proposition. Results can repeat across revisions of the same instrument. An ordinal missing in a selected index is a candidate citation defect because the real antecedent, supplementary scope, historical edition, or an amendment under discussion may differ from the extraction. `signal` records lexical leads with source spans. `reference` retains every result, including outcomes omitted from the findings table.
5. **Formal semantics.** [The Lean model](JPVerify/Core.lean) gives separately typed duties, prohibitions, permissions, rights and powers. Each rule has an actor, action, half-open validity window, Boolean scope, exception conditions, and explicit precedence edges. Rules apply in a specified higher-first order and defeated rules cannot override others. Contradiction is opposition between effective duties with the same actor and action at a common supplied world. Unreachability and redundancy range over the supplied finite worlds. The [review importer](jplaw/review.py) validates cited text spans and source hashes. It requires reviewer, assumptions, finite-domain description, interpretation rationale and explicit precedence rationale. A finite list of worlds can witness a conflict, while universal legal conclusions require a separate argument that the domain is adequate.

## Proof boundary

Certificates use Lean's kernel at trust level zero. They use explicit proof terms or `decide`, and each theorem is inspected with `#print axioms`. Existing decision-based certificates may depend on Lean's standard propositional extensionality. The [historical candidate certificates](evidence/cases/HistoricalCandidateTargets.lean) require zero axiom dependencies. Default absence certification requires an explicit law number or explicit same-law phrase. Title-only candidates remain review items. An optional replay can certify their conditional index claims with `--all-citation-claims`. Independent parsing in `jplaw.cert_audit` checks raw citation spans, full encoded absence indexes and XML structural premises. The archived manifest identifies each proof by content hash and finding ID. The upstream XML edition, the compiler's source interpretation and the completeness of a reviewed model are evidence and assumptions outside the Lean kernel.

`make history-candidate-audit` reconstructs the historical candidate certificates from archived e-Gov XML, compares the Lean source and provenance manifest byte for byte, and replays every theorem. Restore the required XML from the recorded acquisitions in [the historical replay instructions](GOALS.md#履歴128版の追加取得と参照照合の再現). These certificates establish the recorded candidate membership and address of an XML provision. The legally applicable edition and transitional rules require separate evidence.

For interrupted `history_text --all` runs, repeat the command with the same `--output`. The acquisition plan is persisted before downloading, so a resumed batch reports the same revision IDs and includes bodies saved before interruption. [Interruption and replay evidence](GOALS.md#取得処理の中断と再開)

`make history-backlog-audit` replays 809 independently checked acquisitions and the historical candidate analysis. The audit identifies the three candidate bodies still missing from the fixed set of 2,814 citation and edition pairs. `history_coverage --missing-revisions` can export a revision-by-revision JSONL ledger from the current cache. [Evidence and reproduction](GOALS.md#履歴参照の候補版を全件照合)

`make history-cessation-audit` compares e-Gov history labels with the date-specific responses around four repeal and expiration boundaries. Historical references that meet a reported cessation boundary retain their structural candidates and are flagged for temporal review. [Evidence and reproduction](GOALS.md#廃止失効の境界と履歴一覧の施行ラベル)

`make history-backlog-source-audit` replays the 809 additional bodies as citation sources, uses a pinned manifest for archived target editions, and checks all 25,336 citation spans with an independent XML parser. `make history-pre-repeal-audit` traces two explicit references to repealed laws through their printed amendments and savings. [Source scan and replay](GOALS.md#履歴参照の候補版を全件照合) · [Repeal-boundary evidence](GOALS.md#廃止失効の境界と履歴一覧の施行ラベル)

`make history-source-priority-audit` rechecks the follow-up acquisitions against the frozen historical scan and replays independent Lean modules for the certified target addresses. `make history-pre-repeal-coverage-audit` compares every explicitly pre-repeal citation in that scan with the two covered source sentences. [Candidate recheck](evidence/history-source-priority-target-summary.json) · [Repeated citation evidence](evidence/history-pre-repeal-coverage.json)

`make history-retained-proof-check` checks the published Lean modules after `lake build` without the raw XML cache. The default CI check runs it automatically. `make history-source-third-priority-audit` regenerates the updated scan and rechecks the next acquisition batch. [Third batch results](evidence/history-source-third-priority-target-summary.json)

`make archival-citation-audit` restores missing Gazette images and e-Gov XML from official endpoints, validates their hashes, and replays seven certificates for terminology shared by the current citations and the transcribed provisions. It also checks three Gazette transition sentences against the archived e-Gov XML. The scan-to-text step depends on manual transcription. Each excerpt includes image coordinates for review. [Audit report](evidence/historical-gazette-citations.json) · [Reproduction and limitations](GOALS.md#現行省令から参照される明治期3省令の官報本文)

`make postal-enactment-audit` replays scoped substitutions in Article 2 of the Postal Correspondence Act from the House enactment texts. It compares each reconstructed unit with a later archived e-Gov edition and checks the Lean certificates for four older citations and three changed units. The [enactment inventory](evidence/historical-enactment-inventory.json) records publication acquisition separately from reconstruction coverage. [Reproduction and limitations](GOALS.md#制定法律の所在調査と信書便法第2条の復元)

`make dated-enactment-audit` checks historical citations to the Trust Act and General Incorporated Associations and General Incorporated Foundations Act. It replays dated insertions and substitutions, compares 41 text units with e-Gov, and checks the Trust Act supplementary text against the approved parliamentary amendment. The audit uses Poppler's `pdftotext` for the amendment PDF. [Evidence and reproduction](GOALS.md#信託法と一般法人法の履歴復元)

`make historical-body-audit` compares the earliest later e-Gov editions for the 61 historical citation gaps. It checks a same-day Local Tax Act case in exact XML, exact JSON, and date-specific XML. An edition without consolidated main provisions receives a separate availability status and cannot support an absence certificate. [Evidence and reproduction](GOALS.md#最古の比較版と地方税法の本文取得差)

`make real-property-audit` checks Articles 59 and 83 of the Real Property Registration Act. It binds amendment clauses to House publications and traces later amendments to their immediate target instrument before comparing the recovered text with e-Gov. The scope audit checks explicitly numbered articles and ranges under the recorded review assumptions. [Evidence and reproduction](GOALS.md#不動産登記法の改正附則をたどる履歴復元)

`make civil-rehabilitation-audit` checks the text of Civil Rehabilitation Act Article 239(1) cited on 2014-12-01. It starts from the enactment that inserted the paragraph, checks subsequent direct and indirect amendment scopes, and uses a substantive change in Article 239(5)(ii) as a control. [Evidence and reproduction](GOALS.md#民事再生法第239条第1項の新設時本文からの復元)

`make house-legacy-audit` inventories legacy House HTML layouts and collects House text and Gazette image locators for amendments published before the 2006 replacement of Secured Bonds Trust Act Article 2. It records source hashes, the original title spelling, and paragraph locations for subsequent amendment review. [Evidence and reproduction](GOALS.md#衆議院の旧書式と担保付社債信託法の先行改正資料)

`make secured-bonds-audit` reconciles the NDL catalogue and e-Gov supplementary provisions, checks the earlier and later amendment scopes around the replacement of Secured Bonds Trust Act Article 2, and replays the Lean certificate for the historical text. The report retains the transitional provisions and their case-specific applicability status. [Evidence and reproduction](GOALS.md#担保付社債信託法第2条の先行改正を含む復元)

`make company-act-audit` compares the first enactment with e-Gov and replays certificates for four Company Act citations. It checks numbered articles, ranges and full division paths across all 18 amendments present in the reconciled inventory. [Evidence and reproduction](GOALS.md#会社法4引用の履歴復元)

`make bond-administration-audit` reconstructs the required historical text and checks the express non-application of Company Act Article 702 under Secured Bonds Trust Act Article 2(3). The source-bound model distinguishes the issuer duty, trust-company duty, exemptions and unresolved case facts. An independent enumerator supplies the expected verdicts for Lean replay. [Evidence and reproduction](GOALS.md#会社法第702条の適用除外の形式検証)

`make bond-delegation-audit` compares the Japanese text of Enforcement Regulation Article 169 in the Ministry of Justice publication and e-Gov. It checks the exact ratio boundary for an identified kind of bond while preserving unresolved edition applicability. [Evidence and reproduction](GOALS.md#会社法施行規則第169条の数値条件)

`make digital-procedures-audit` reconstructs three citations to former Article 3(1) of the Act on the Use of Information and Communications Technology in Administrative Procedures. It verifies the title change, commencement evidence, and whether the 37 reconciled amendment records reach Article 3. Annex operations retain physical table-cell coordinates. [Evidence and reproduction](GOALS.md#旧行政手続オンライン化法第3条の履歴復元)

`make electronic-filing-fee-audit` checks the selected vessel-registration and hydrology fees for the three exact citing revisions. Lean replays the ordinary and electronic fees, the daily-flow-chart reduction, and outcomes when applicability evidence is missing. The fee model requires case-level evidence of the legal prerequisites for the electronic channel. [Evidence and reproduction](GOALS.md#電子申請手数料の数値条件)

`make railway-history-audit` checks three Railway Business Act citations through two same-day e-Gov comparators and 24 amendment records. It replays text substitutions, the insertion of a numbered suffix article, and a related-law commencement witness. [Evidence and reproduction](GOALS.md#鉄道事業法3引用の履歴復元)

`make railway-permission-audit` checks the 1999 transitional rules for held railway-business licenses and pending license applications. It binds both paragraphs to three authoritative editions and tests the two distinct deeming effects in Lean. [Evidence and reproduction](GOALS.md#鉄道事業の免許から許可への経過措置)

`make civil-modernization-audit` reconstructs complete Civil Code Articles 348, 374 and 423 from the 2004 replacement. It checks the 57-record amendment inventory, dated and archival sources, and the later e-Gov comparison. [Evidence and reproduction](GOALS.md#民法3引用の履歴復元)

`make civil-mortgage-priority-audit` verifies the conditions for a mortgage-priority change under Civil Code Article 374. It checks all 243 combinations of reviewed, negative and unresolved input facts against an independent complete-assignment oracle. Actual case applicability remains a required input. [Evidence and reproduction](GOALS.md#民法第374条の抵当権順位変更)

`make local-government-history-audit` reconciles four same-date e-Gov editions with the NDL index and archives the House enactments for all 475 inventory records. It checks selected amendment instructions and distinguishes the general commencement date from dates applicable to individual amendments. The three citation-date texts and unresolved amendment scopes remain open. [Archive and reviewed instructions](evidence/local-government-history.json)

After `python -m pip install --require-hashes -r requirements-census.txt`, `make municipal-designation-audit` also retrieves and verifies the official 2010 and 2015 census tables, checks the conditions for designated cities encoded from the statute, and replays the Lean certificates. The census rows use municipality codes. Application to a specific function and selection of the legally applicable census still require source evidence. [Reproduction and limits](GOALS.md#地方自治法の改正文と指定都市の形式検証)

`make local-government-transition-audit` replays the source review of all 22 Local Autonomy Act amendment records promulgated between April 2015 and April 2017. It also verifies the 2018 commencement of the designated-city task for intractable diseases, amendments to earlier amending laws, and selected changes in the 2014 reform. [Reproduction and limits](GOALS.md#地方自治法の施行日の例外と間接改正)

`make local-government-commencement-audit` compares supplementary commencement wording across all 475 archived Local Autonomy Act amendment records and certifies dates for 12 reviewed amendment clauses. Cabinet orders and ministry regulations corroborate named dates. The isolated Annex I replay checks the two 2012 immigration amendments against all four 2017 comparator editions. [Evidence and reproduction](GOALS.md#地方自治法の施行日を条項ごとに照合)

`make local-government-definition-audit` checks the source history of Local Autonomy Act Article 2(9)(1). It records a reviewed scope for all 176 catalogued amendments promulgated from 1999-07-16 to 2010-04-01 and replays 200 Lean certificates. The complete text as of the citation date remains unresolved. [Evidence and reproduction](GOALS.md#定義の起点をまたぐ地方自治法の改正)

`make local-government-preinaugural-audit` screens 200 earlier promulgations under their general commencement wording and checks the four whose general windows extend into the definition's effective period. Ten Lean certificates cover a later-of commencement rule, two changes to earlier commencement exceptions, and a same-date amendment's separate projected scope. [Evidence and reproduction](GOALS.md#定義の起点をまたぐ地方自治法の改正)

`make local-government-early-commencement-audit` reads the original promulgation schedules for the remaining 196 laws and replays 250 Lean certificates for enacted date bounds and numbered amendment-article schedules. It checks named commencement cross-references and separates deferred or retrospective applicability from original commencement. Historical text recovery still requires checking later schedule changes and transitional rules. [Evidence and reproduction](GOALS.md#先行196件の公布時の施行条項)

`make local-government-amendment-calendar-audit` follows amendments to amending Acts. It replays two supplementary article renumberings, a commencement window inherited from another Act, and a retrospective change to two enacted articles. The audit aligns an e-Gov abridgment with original House and official gazette sources and checks 13 axiom-free Lean certificates. [Evidence and reproduction](GOALS.md#後続法による施行期日と改正条項の変更)

`make local-government-linked-commencement-audit` follows general commencement references through statutes and implementation decrees, then selects the calendar for each affected Local Autonomy Act amendment. It records earlier exceptions and a prior-law savings clause for existing urban redevelopment projects, with 24 axiom-free Lean certificates. [Evidence and reproduction](GOALS.md#別法令を参照する施行期日と旧法適用)

`make local-government-phased-amendment-audit` dates individual substitutions inside one 1963 amending paragraph and checks budget-year applicability separately. The audit traces a mismatched law number to two catalogue records and reports an intervening amendment at two of the same coordinates. [Evidence and reproduction](GOALS.md#昭和38年改正の操作別施行日と法令番号の不一致)

`make local-government-facility-text-audit` reconstructs two historical facility provisions from their original insertions and six dated edits. It verifies the text on both sides of the 1952 and 1963 changes using corroborating commencement evidence. Install Poppler's `pdftotext` (the `poppler-utils` package on Debian and Ubuntu) for this audit. [Evidence and reproduction](GOALS.md#旧第2条の施設事務二号の全文復元)

`make local-government-archived-text-audit` verifies retired e-Gov HTML captures of the Local Autonomy Act against the archival CDX index. It reproduces two omissions in a 2015 capture after the enacted commencement dates, replays both insertions, and compares the complete paragraph with later legacy HTML and current API XML. [Evidence and reproduction](GOALS.md#旧e-gov保存版の本文と施行日の照合)

`make legacy-civil-preservation-audit` checks legacy e-Gov displays for 28 dated citations. It reconstructs Civil Preservation Act Article 56 at its 2009 citation date from the enacted amendment, corroborated commencement evidence and two original HTML captures. [Evidence and reproduction](GOALS.md#旧e-govの28照会と民事保全法第56条の復元)

`make shared-legacy-commencement-audit` checks 28 citation–amendment pairs against enacted clauses and corroborating e-Gov revisions. `make legacy-stable-article-audit` verifies the evidence for National Government Organization Act Article 8 at the 2013-01-01 citation date. [Scope, evidence and reproduction](GOALS.md#共通改正法の条項別施行と国家行政組織法第8条)

`make penal-provision-history-audit` reproduces the Penal Code Article 4-2 citation text on 2007-09-02 from 14 enactments, archived e-Gov displays, a later XML edition and UN deposit notices. It checks the separately amended applicability clause and retains a contradictory date from the UN online table as a separate proof input. This audit uses Poppler's `pdftotext`. [Evidence and reproduction](GOALS.md#刑法第4条の2の全文と条約連動の施行日)

`make penal-article-two-history-audit` verifies the paragraph and eight numbered items of Penal Code Article 2 on 2014-12-01. It checks five enacted amendments, the source of the deferred 2016 commencement and four archived displays against the independently parsed comparator XML. [Evidence and reproduction](GOALS.md#刑法第2条の本文と8号の復元)

`make trademark-commencement-history-audit` verifies Trademark Act Article 29 on 2016-12-16, replays the early and general commencement phases in nearby trademark provisions, and records the post-commencement archive display discrepancy. This audit uses Poppler's `pdftotext`. [Evidence and reproduction](GOALS.md#商標法第29条の復元と条約に連動する段階施行)

`make civil-execution-deposit-history-audit historical-recovery-status` reconstructs Article 156(1) of the Civil Execution Act on 2005-04-01. It also replays the Article 156(2) amendment, compares the two changed paragraphs with contemporaneous and later displays, and checks the conditional treatment of earlier matters under the supplementary provisions. [Evidence and reproduction](GOALS.md#民事執行法第156条第1項の復元と供託手続の経過措置)

`make civil-execution-registration-history-audit historical-recovery-status` verifies the full text of Article 82 on 2011-06-30 and checks a conditional paper-filing witness using the registration statute and the published Supreme Court rules. Poppler's `pdftotext` extracts the court source. [Evidence and reproduction](GOALS.md#民事執行法第82条の復元と登記嘱託の書面手続)

`make may-2015-historical-cohort-audit historical-recovery-status` audits eleven citations dated 2015-05-01. It compares legal addresses and Japanese wording across archival captures and independent XML, replays enacted substitutions, and checks a decimal-width variant against the numbered provision it cites. [Evidence and reproduction](GOALS.md#2015年5月1日の履歴引用の一括検証)

`make december-2014-historical-cohort-audit historical-recovery-status` rechecks the five remaining citations dated 2014-12-01 and the observed numerical exception for social medical corporation bonds. [Evidence and reproduction](GOALS.md#2014年12月1日の履歴引用と社会医療法人債)

`make october-2012-historical-cohort-audit historical-recovery-status` rechecks the Banking Act and Postal Privatization Act citations dated 2012-10-01 and the reviewed receipt-marking rule. [Evidence and reproduction](GOALS.md#2012年10月1日の銀行法郵政民営化法の履歴引用)

`make factory-jurisdiction-history-audit consumption-customs-history-audit historical-recovery-status` rechecks the 2011 Factory Mortgage Act's incorporation of Civil Procedure Article 10, and the cited 2009 import declaration. [Evidence and reproduction](GOALS.md#工場抵当法が準用する民事訴訟法第10条)

`make bond-transfer-history-audit historical-recovery-status` replays the book-entry bond deposit provision cited by the Railway Mortgage Act on January 5, 2009, including its renumbering and the subsequent amendment that accounts for the wording in later XML. [Evidence and reproduction](GOALS.md#振替債の供託を定める第278条の復元調査)

`make foreign-measurement-fee-audit` verifies the statutory gross tonnage and boat exclusions, foreign ship measurement fee tables, and currency truncation using official XML editions and the Ministry of Finance's published rate amendment. The smallest payable currency unit is an input. The audit uses Poppler's `pdftotext`. [Evidence and reproduction](GOALS.md#船舶総トン数の測度手数料と外貨の端数処理)

`make foreign-measurement-tariff-audit` verifies the schedule selected for the application method and measurement, the deemed full remeasurement rule, and tariff selection for cases that end after work begins. [Evidence and reproduction](GOALS.md#測度手数料表の選択と着手後の取下げ)

`make april-2016-citation-audit historical-recovery-status` replays the source spans and archived display comparisons for four unresolved ship regulation citations and records the missing amending text. [Display observations](evidence/historical-april-2016-citation-observations.json)

`make currency-rule-census` rechecks the corpus-wide lexical screening of currency conversion and fractions. It preserves nearby sentences and independently verifies each result against the indexed source XML. [Census results](evidence/currency-rule-census.json)

`make currency-payment-basis-audit` replays dated Peruvian currency and cash sources, compares the resulting calculation scenarios using official ship fee amounts, and checks that consular measurement instructions require their own evidence. The audit uses Poppler and Tesseract for scans of two legislative sources. [Evidence and reproduction](GOALS.md#会計単位現金と領事館の測度手数料)

`make citation-probability-audit` regenerates the full-length citation sample from the pinned corpus, checks the selected sentences against the raw XML, and scores the frozen annotations against the stored extraction run. [Protocol](research/citation-probability-protocol.md) · [Results](evidence/citation-probability-evaluation.json)

`make counted-reference-witness-audit` screens compound references to preceding paragraphs across the in-force main and supplementary provisions. It replays two local predecessor shortages from the official XML and compares one against the original House enactment and amendments. [Evidence and reproduction](GOALS.md#前二項の参照不足と改正による繰上げ)

`make counted-reference-index-audit counted-source-review-audit` replays the resolver for numbered relative ranges on the complete pinned index, including references that follow closed explanatory parentheses. It checks results against raw XML, verifies Lean certificates for same-parent positions, and reviews the shortage queue against promulgated or archived text. The command writes the full reference rows and generated proof modules under `data/`. [Results and reproduction](GOALS.md#数詞付き相対参照の実装と全件再検証)

`make counted-supplement-audit` classifies every withheld numbered relative reference in supplementary provisions. Run the counted-reference index audit first to build its input receipt. The publication replays compare 1,675 occurrences with the original text, including 127 cases with enough visible siblings whose numbering differs from the original targets. With a saved supplement receipt, `make counted-supplement-publication-audit` starts from the source comparison. [Supplement evidence](GOALS.md#附則の相対参照と公布時の条項)

`make adult-guardianship-phased-audit` replays the publication-day delegation, linked commencement branches, and consumer-contract transition in the 2026 Civil Code package. The proofs use a designated general commencement day as an input. [Evidence and reproduction](GOALS.md#令和8年民法改正に連動する施行日)

`make counted-meti-ordinances-audit` retrieves the archived official Gazette page and checks the printed scope and commencement of the reviewed METI amendment using Poppler. [Promulgation evidence](GOALS.md#経済産業省組織規則の改正省令の範囲)

`make water-meter-history-audit` rechecks the relative citation in the water-meter transitional provision in all 23 revisions listed in the pinned e-Gov history. It compares the flow tables across the two printed header layouts and checks the predecessor-shortage certificate. [Revision evidence](GOALS.md#水道メーターの経過措置と23版の照合)

`make numbered-appendix-audit` screens the pinned corpus for numbered table and form citations. It checks original headings, including identifiable nested tables, and records cases that require edition, scope or title review. [Appendix results](GOALS.md#番号付き別表様式への参照)

`make okinawa-hotel-appendix-audit` compares a surviving Okinawa hotel reference with the published amendments that added and later removed the cited schedules. It checks the current XML absence and preserves the historical transition clauses for review. [Okinawa source and proof](GOALS.md#沖縄のホテル登録に残る削除済み別表への参照)

`make semantic-relation-audit` screens in-force provisions for same-article wording that suggests an obligation and a prohibition of the same act. It replays two source-bound scope decisions and checks fractional input gaps in the sprinkler testing schedule against the published amendment documents. Poppler extracts the aviation and fire-prevention publications. [Scope and numerical checks](GOALS.md#同一条の義務禁止と数値境界)

`make alias-exception-audit` checks the explicit `法` alias in a narrow parenthetical item-exception pattern. `make next-paragraph-exclusion-audit` finds fixed formulations of a next-paragraph exception and checks two scoped models for a source-linked Land Improvement Act provision. [Reference context](GOALS.md#参照解決で残る再現可能な文脈の問題) · [Exceptions and obligations](GOALS.md#同一条の義務禁止と数値境界)

`make reconstruction-tax-substitution-audit` reconstructs the four-column scope and compares the explicit and later collective references in the reconstruction tax table. [Table and edition audit](evidence/reconstruction-tax-substitution-table.json)

`make local-citation-pilot-audit` scores the recorded local model responses against the prior annotated citation sample. The offline replay checks each suggested span against its source sentence. [Pilot and local inference setup](GOALS.md#ローカルllmによる参照候補の予備評価)

`make local-opposition-pilot-audit` scores the local model against a separately annotated sample of 12 obligation and prohibition pairs. It checks quoted source spans and compares the results with the existing rules and an all-abstain baseline. [Results and inference setup](GOALS.md#ローカルllmによる同一条の義務禁止の予備評価)

`make historical-recovery-status` reconciles the recovery reports against the pinned cohort using revision IDs, XML paths and citation spans. It identifies 53 reconstructed and 8 unresolved citations and preserves the unresolved status of case-level applicability. [Recovery ledger](evidence/historical-recovery-status.json)

The adversarial suite tests injection of duplicate or missing addresses, reversed ordering, decimal suffix false positives, DTD rejection, unresolved Japanese antecedents, date boundaries, differing actors, exceptions and priority. The finite model and its tests establish executable behavior on the supplied domain. The corpus run has no independently reviewed semantic interpretations, so it reports no legally established conflicts, unreachable provisions or precedence violations.

## Data operations and coverage limits

- The schema stores searchable text and metadata with revision transactions. Parsing and analysis use bounded parallel workers. Lean module shards can be replayed independently. The database and generated logs can be removed and reconstructed from a preserved source manifest.
- A long identical rerun reuses revision-level commits. Changes to citation grammar or available editions invalidate prior analyses because title lookup and cross-law conclusions can change globally. Per-edge invalidation and incremental proof dependency tracking have not been benchmarked.
- Unsupported legal interpretation includes generic or nested aliases, complex ranges and enumerations, appendix references, amendment formula substitution, temporal savings, enacted but not published text, court construction, implied repeal, delegated discretion, competing canons and unbounded predicates. The pipeline exposes relevant lexical cues and conservative unresolved outcomes. It does not exhaustively enumerate the unparsed expressions in those classes.
- Revision XML includes dated and scheduled versions, and metadata distinguishes repeal and continued effect. Static structure, revision metadata and token-level temporal review cover separate questions. Actual transition rules by case are outside the automatic checker.
- Human oracles for defect precision and recall, normative scope, and statutory priority require reviewers with legal expertise and independent adjudication. The included held-out citation sample measures extraction only within its sampled strata.
