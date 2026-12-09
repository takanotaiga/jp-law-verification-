# Full-corpus run on the 2026-12-08 e-Gov snapshot

The archive/API structural pipeline completed for the acquired snapshot. The production-grade legal verification mission remains incomplete. In particular, this run did not validate interpretations of all normative provisions or resolve conflicts between legal instruments.

The expanded historical study checked 37,513 candidate pairs. A displayed main-provision address is present in 37,379. The other available bodies supplied 90 main-provision observations linked to separate source reviews. Twelve exact edition requests returned HTTP 404 for 44 pairs. Each of the 24 affected citations has a structural match in the official date-selected alternative. At that checkpoint, the retained history certificates covered 29,077 statements in 65 modules and the corpus ledger listed 36,655 revisions without saved text. [Expanded results](history-source-new-revisions-final-priority-target-summary.json) · [Source review index](history-source-expanded-final-nonpresent-review.json) · [Exact-edition failures](history-source-expanded-exact-tail-audit.json) · [Corpus ledger](history-coverage-after-final-expanded-priority.json)

The next national batch added 1,022 of 1,024 requested editions from 124 laws. Two exact requests still returned HTTP 404 after retry. Independent XML inspection of the saved responses compared 1,868,582 structural nodes and 2,320,172 sentences with zero mismatches. The national ledger now records 18,796 editions with saved text out of 54,429. Separately, 4,152 archived date responses were compacted from 3,010,881,314 to 300,568,989 bytes. A second scan reproduced the source bytes and provenance, including seven alternate retrieval URLs. [First acquisition](history-national-first-unprioritized-batch.json) · [Retry](history-national-first-unprioritized-retry.json) · [XML audit](history-national-first-unprioritized-xml-audit.json) · [Retry XML audit](history-national-first-unprioritized-retry-xml-audit.json) · [National ledger](history-coverage-after-national-first.json) · [Date-response inventory](asof-archive-compaction.json)

The breadth-first acquisition added 1,024 editions from 1,024 further laws. The ledger reached 19,820 of 54,429 editions with saved text after retry and independent XML audit. Across both national batches, 36,099 citation source spans matched the XML. The spread batch also checked 2,448 target pairs directly from their original XML, including 2,402 displayed addresses with axiom-free Lean certificates. [Breadth acquisition and retry](history-national-first-spread-batch.json) · [Updated national ledger](history-coverage-after-national-spread.json) · [Chronological scan](history-national-first-crossref-audit.json) · [Spread scan](history-national-first-spread-crossref-audit.json) · [Target certificates](history-national-first-spread-target-certificates.json)

## Follow-up audits on the same snapshot

| Audit | Observed result | Evidence |
| --- | --- | --- |
| Numbered relative references | 77,817 extracted, 48,583 structural resolutions and 507 axiom-free positional certificates. | [Source and status counts](counted-reference-index.json) · [Proof manifest](counted-reference-index-certificates.json) |
| Supplementary provisions | 11,218 withheld references checked in source XML. Published texts were compared for 1,675 occurrences, including 1,477 with omitted targets and 127 where an apparent complete sibling group differs from the original. | [Supplement census](counted-supplement.json) · [Publication coverage](counted-supplement-publication-coverage.json) · [Independent cross-check](supplement-window-crosscheck.json) |
| Substitution-table context | 156 expressions in Local Tax Act tables were traced to the quoted wording in 364 designated main-text paragraphs across 26 editions. | [Context audit](local-tax-substitution-table.json) · [Certificate manifest](local-tax-substitution-table-certificates.json) |
| Supplementary amendment replay | Explicit amendments explain both remaining citation-number differences in the salary provision. The replay agreed with seven official text observations, including four archived e-Gov displays. Individual transitional applicability remains unverified. | [Replay and effective-date sources](supplement-salary-renumbering.json) · [Certificate manifest](supplement-salary-renumbering-certificates.json) |
| Historical candidate bodies | 809 newly archived revisions passed the independent XML audit. In the fixed historical citation study, 2,811 of 2,814 citation and edition pairs have the referenced address and three candidate bodies are still missing. | [Acquisition audit](history-backlog-batch-audit.json) · [Candidate summary](history-backlog-summary.json) · [Missing-revision ledger checksum](history-coverage-after-backlog.json) |
| Added historical revisions as sources | All 25,336 citation spans from 809 source editions were independently checked. Grouping lookups by target edition took 249.42 seconds in the recorded run. An additional 767 prioritized candidate bodies passed independent XML inspection. | [Full source scan](history-backlog-source-audit.json) · [Performance and resume](history-backlog-source-performance.json) · [Updated corpus coverage](history-coverage-after-source-priority.json) |
| Priority target follow-up | Rechecked bodies supplied an active address in 9,234 additional citation and edition pairs. Eight newly checked pairs had no address. The 9,234 positive pairs passed 19 independently checkable axiom-free Lean modules. | [Recheck counts](history-source-priority-target-summary.json) · [First certificate manifest](history-source-256-target-certificates.json) · [Second certificate manifest](history-source-512-target-certificates.json) |
| Same-day edition differences | The four absent target candidates share one citation. Its renumbering and corresponding amendment are in the published law. The 35 Local Tax Act pairs with no usable main provision came from seven empty projections. The date-selected editions contained the checked targets. | [Primary sources and exact paths](history-source-absences.json) |
| Follow-up study of eight absent pairs | Five historical mediation references point to an article present in other same-day bodies, with both amendments set to the same date in the publication. Three other references are explained by concurrent deleting and consequential amendments, with a distinct tax saving for specified transfers. | [Employment mediation](employment-mediation-history.json) · [Agricultural land consolidation](agricultural-land-consolidation.json) |
| Further acquisition batch | A further 511 bodies passed independent XML inspection. The updated scan found 1,631 additional address-present pairs, all checked in four axiom-free Lean modules, and two pairs with no usable main provision. | [Target comparison](history-source-third-priority-target-summary.json) · [Certificate manifest](history-source-third-priority-target-certificates.json) · [Updated coverage](history-coverage-after-third-source-priority.json) |
| Remaining exact historical targets | The two additional batches archived 1,238 bodies. The fixed set of 26,238 pairs now has 26,148 active addresses, 12 absent addresses, 37 unavailable main provisions and 41 pairs without an exact body. All 17 affected citation locations have an address in the official date-selected alternative. Across this fixed study 13,469 checked address-presence certificates are published in 30 Lean files. | [Fourth refresh](history-source-fourth-priority-target-summary.json) · [Fifth refresh](history-source-fifth-priority-target-summary.json) · [Missing exact editions and date alternatives](history-source-exact-tail-audit.json) |
| References that omit the paragraph number | All 2,097 source spans checked across 589 revisions. The generic audit found 2,079 XML items and 15 numbered table rows and generated 2,094 axiom-free Lean certificates. One of the three withheld references is separately resolved by checking the entire item range. Two predate the e-Gov historical catalogue. | [Counts and unresolved cases](history-source-unqualified-census-summary.json) · [Certificate manifest](history-source-unqualified-certificates.json) · [Item-range audit](quantum-item-range.json) |
| Pre-2017 electronic notice | Two references to Company Act Article 2, item 34 predate the date API. Four archived e-Gov displays bracket the two dates. The item text agrees with the original publication and the earliest indexed API edition. | [Archived text and publication](history-company-electronic-notice.json) · [Certificate manifest](history-company-electronic-notice-certificates.json) |
| Civil jurisdiction table | All 15 quoted parent-row references continue to subitem ハ. The original amendment added that citation alongside the target table. Its 26 logical cells matched the API charts in eight target editions. | [Citation suffixes and promulgation](civil-jurisdiction-table-publication.json) · [Certificate manifest](civil-jurisdiction-table-publication-certificates.json) |
| Remaining historical nonpresent pairs | All 90 pairs linked to their exact review observations. Among these, 83 have a positive official date-selected target, three have a date-selected citation source with the consequential amendment, and four require same-day edition and enactment evidence because the date API stops at 2017. | [Coverage and evidentiary limits](history-source-nonpresent-coverage.json) |
| Expanded source review | The further 1,238 revisions yielded 35,895 independently checked citation spans and 37,513 candidate pairs. Reviewed all 18 absent addresses and all 57 pairs with empty XML main provisions in this initial scan. The next priority capture archived 511 further bodies after 512 attempts. It supplied 5,374 additional address-presence proofs, with 5,757 exact candidate pairs still missing a body. | [Scan and source audit](history-source-new-revisions-audit.json) · [Absent addresses](history-source-new-address-adjudication.json) · [Empty XML](history-source-empty-main-audit.json) · [Follow-up certificate manifest](history-source-new-revisions-priority-target-certificates.json) |
| Repeal and expiration boundaries | In four histories with a retained current label, the date-specific endpoint selected the cessation revision on the reported boundary and at the snapshot date. The response XML still contained ordinary article paths in all eight observations. | [Boundary comparison](history-cessation-boundaries.json) · [Seven predecessor body audits](history-cessation-predecessors-audit.json) · [Updated corpus coverage](history-coverage-after-cessation.json) |
| Explicit pre-repeal citations | The eight-edition analysis identified two Local Tax Act references explicitly directed to pre-repeal legislation. Their source spans were independently bound to the XML, and 402 other results agreed before and after the classification change. | [Source sentences and historical-context status](history-source-context-audit.json) |
| Former provisions and their savings | Published amendments reconstruct the four former agricultural-mechanization items and the former postal-life-insurance government guarantee. The scoped checks bind delegated property exclusions and the explicit exclusion of former Article 3 from the old-contract savings. | [Agricultural mechanization](agricultural-mechanization-repeal.json) · [Postal life insurance](postal-life-insurance-repeal.json) |
| Repeated pre-repeal citations | All 106 explicit qualifiers in the historical scan belong to 54 revisions that reproduce one of the two checked source sentences verbatim. | [Original source spans and coverage](history-pre-repeal-coverage.json) |
| Numbered tables and forms | 172,137 candidates, 7,898 displayed structural matches. Recognizing titles stored under other XML types adds 153 matches after newly ambiguous cases are withheld. | [Appendix audit](numbered-appendix-references.json) · [Full-scan comparison](numbered-appendix-label-delta.json) |
| Row numbers in unnumbered tables | Checked 69 candidates across 18 source and target revisions. Found 64 numbered rows, one with named columns still unverified, and five merged headings whose nested cells remain unresolved. | [XML paths and scopes](appendix-row-references.json) |
| Citations retained after an amendment | The Okinawa hotel-registration rule still names two schedules deleted by the 1992 amendment. The covered legacy cases require separate applicability review. | [Promulgation, current XML and proof](okinawa-hotel-appendix.json) |
| Same-article obligation and prohibition | 46 lexical pairs in 2,184,745 current sentences. Two source-linked cases replay in Lean and a separate reader reviewed a random sample of 12. | [Corpus screening](same-article-opposition.json) · [Independent sample](opposition-probability-review.json) |
| Explicit numbered-item exception | The bounded alias and parenthetical pattern matched 48 occurrences. Original XML confirmed 14, including 8 missed by the previous detector and 6 attributed to other items. | [Alias and address audit](alias-exception-items.json) |
| Four-column reconstruction tax table | All 526 body rows across three source editions have a first-column law scope. The reviewed explicit item list and later `各号` wording select the same addresses across 12 indexed target editions. | [Table structure and source selection](reconstruction-tax-substitution-table.json) · [Certificates](reconstruction-tax-substitution-table-certificates.json) |
| Next-paragraph exception | A scan of 2,184,745 current sentences found 125 occurrences of the selected phrases. Two source-bound models for the Land Improvement Act agree on the absence of simultaneous duty and prohibition and differ on an affirmative duty for a conforming project. | [Source and model scope](next-paragraph-exclusion.json) · [Certificates](next-paragraph-exclusion-certificates.json) |
| Civil execution distribution timing | Published amendments and three official XML editions link the four-week rule to effectiveness of the management order. Five Lean certificates check the preconditions for immediate distribution and the application-date transitional split. | [Official wording and premises](civil-distribution-timing.json) · [Certificates](civil-distribution-timing-certificates.json) |
| Unqualified item range | Across 13 dates and four editions, 39 Local Tax Act citations to the quantum research agency statute select items 2 through 7 in paragraph 1. A separate actual two-paragraph range stays ambiguous. | [Text and rows](quantum-item-range.json) · [Certificates](quantum-item-range-certificates.json) |
| Numerical boundaries | Five half-degree values have no assignment in the sprinkler aging-test schedule. The authority to declare fractional marked temperatures remains unverified. | [Table and certificates](sprinkler-temperature.json) · [Promulgation comparison](sprinkler-publication.json) |
| Local model citation pilot | 12 sentences yielded six containment matches, six extra candidates, and four missed annotations. The current rule-based resolver already handles the one citation found by the model and missed by the older baseline. | [Raw responses](local-citation-pilot-attempts.json) · [Score and source spans](local-citation-pilot-evaluation.json) |
| Local model semantic triage | After quotation validation, the model agreed with the independent review on 2 of 12 pairs. The existing rules agreed on 8 of 12 and an all-abstain baseline on 7 of 12. The two text-anchored non-abstentions included one class agreement. | [Raw responses](local-opposition-pilot-attempts.json) · [Score and source spans](local-opposition-pilot-evaluation.json) |

The tables below record the original structural and reference run. Success in these follow-up audits establishes the stated source or model property. Corpus-wide interpretation, historical acquisition and independent legal defect rates remain open. [Acceptance criteria and reproduction](../GOALS.md)

## Scope and input evidence

The bulk package contained 10,327 XML revisions across 8,999 laws, including future revisions. The API listed 9,585 laws and selected 628 revisions absent from the package. All 628 responses were retrieved and indexed. The combined corpus contains 10,955 revisions for 9,585 laws. The 586 additional law IDs include instruments absent from the bulk inventory. A successful retry resolved initial response validation failures.

History metadata was retrieved for all 9,585 API law IDs. The API supplied 54,429 revision records. This run acquired XML for every bulk and as-of API revision. Historical revision bodies outside those inventories were not acquired. The report lists the unindexed revision IDs, including revisions for which the metadata alone cannot establish text availability. [Source hashes](source-manifest.json) · [Machine-readable metrics](metrics.json)

The entire XML projection was audited with a separate Expat implementation.

| Independent verification | Count |
| --- | ---: |
| Revisions checked | 10,955 |
| XML elements counted | 27,915,036 |
| Provision and container nodes reconciled | 5,216,214 |
| Sentence paths and exact projected texts reconciled | 7,687,724 |
| Revisions with any discrepancy | 0 |

## Observed numbering ambiguity

Article 24 of the Radio Equipment Regulations (無線設備規則), revision `325M50080000018_20261102_508M60000008126`, has two paragraphs with `Num="36"` and the displayed label 「３６」. One begins 「八〇〇ＭＨｚ帯広帯域小電力無線システムの無線局の受信装置については」. The other begins 「第五十四条の三第五項に規定する地球局の受信装置については」. Their separate XML paths and different texts establish a duplicate address in the e-Gov edition. The equipment scopes differ, and the certificate establishes no contradiction between the rules. [Original revision](https://laws.e-gov.go.jp/law/325M50080000018/20261102_508M60000008126) · [Source binding](cases/RadioNumbering.json) · [Lean certificate](cases/RadioNumbering.lean)

The Ministry of the Environment Organization Order (環境省組織令), Article 44, contains an item printed 「七」 with XML `Num="8"`. Another ministerial ordinance governing pension-law transition measures starts with XML article `Num="1"` printed 「第二条」. These are disagreements between the XML address and the display label. [Environment order revision](https://laws.e-gov.go.jp/law/412CO0000000256/20260801_508CO0000000235) · [Pension transition order revision](https://laws.e-gov.go.jp/law/429M60000040002/20170801_429M60000040052)

## Results and evaluation

| Measurement | Result |
| --- | ---: |
| Revisions analyzed | 10,955 / 10,955 |
| Extracted citation tokens | 9,549,006 |
| Address resolved or law identified | 1,499,569 (15.7% of extracted tokens) |
| Invalid offsets or mismatched citation quotes | 0 |
| Sentences carrying one or more lexical semantic signals | 2,078,025 |
| Independently reviewed semantic interpretations | 0 |
| XML structure observations | 8 |
| Citation review candidates | 15,553 |
| Definition review candidates | 458 |
| Effective opposition, unreachable rules, redundancy or invalid delegation established in law | 0 |
| Lean proof replay | 125 / 125, with 8 structural observations and 117 conditional citation-index claims |
| Independently audited certificate bindings | 125 / 125 |
| Title-only absence claims deferred from Lean replay | 3,607 |
| Available edition deltas | 2,136 |
| Unchanged-reference regression leads between editions | 36 |
| Lexical authority leads | 28,360 |
| Historical revision IDs without indexed text | 43,480 |

The token denominator counts extracted spans by revision, including repeated text across revisions. It cannot establish the proportion of all legal references found. The largest unresolved groups were historical or substitution context (4,230,568), antecedents or ranges (2,086,941), and supplementary scope (1,040,479). An index absence can come from a wrong target or historical edition. Only qualified absences were exported as review candidates. The complete reference table retains the other outcomes.

The 32-sentence extraction sample produced 42 matches, no extra tokens and one missed named act. Pooled precision and recall in the sample were 100% and 97.7%. The restricted sentence lengths, strata and single reader preclude population-wide estimates. A second ten-candidate review found no case that could be confirmed as a legal defect from the supplied contexts. Several candidates refer to former statutes, transitional clauses or provisions incorporated under prior editions. Both reviews are available for adjudication. [Extraction sample and scores](citation-evaluation.json) · [Citation candidate review](citation-candidate-review.json)

### Performance and reproducibility

| Stage | Observed wall time |
| --- | ---: |
| Initial bulk and partial API projection | 4 min |
| Adding the remaining 481 API editions | 4.2 s |
| Full reference and structural scan using three workers | 10 min 39 s |
| Independent source audit | 3 min 36 s |
| Lean replay using two workers | 8.9 s |
| Independent certificate binding audit | 35.2 s |
| Revision, authority and citation regression derivation | 52.3 s |
| Metrics, span checks and findings export | 1 min 41 s |
| Warm index run | 3.2 s with zero revisions reparsed |

The analysis consumed 23 min 20 s user CPU time and 1 min 57 s system CPU time across workers. Environment limits were four CPU equivalents and 16 GiB memory. Sampled analysis workers reached about 400 MiB RSS each. No isolated pipeline peak-RSS measurement was collected. The final SQLite file occupies 13,356,249,088 bytes, including source projections, all reference outcomes and evidence. The source bundle contains 10,225 exact source files. [Source audit](source-audit.json) · [Certificate audit](certificate-audit.json) · [Local integration tests](tests.log)

## Open verification obligations

| Requested capability | Evidence achieved and remaining work |
| --- | --- |
| Legislative corpus | Complete for the specified bulk and as-of API inventories. Historical text outside those inventories, attachments, the Gazette, treaties or notices outside e-Gov, local instruments, and court holdings were not integrated. The final inventory gives every unindexed historical revision known to this run. |
| Numbering and structural XML | Main and supplementary address checks cover duplicate addresses, displayed-number disagreement and descending sibling numbers. Table-local numbering is kept in its own XML namespace. Gap semantics and intended reuse or amendment numbering require interpretation. |
| Cross-reference interpretation | Exact tokens and coarse edition-index checks are available at corpus scale. Complex title and local aliases, relatives crossing containers, chained ranges, continuations, subitem/appendix references, incorporation and amendment quotations still require better interpretation. State counts and raw source paths identify tracked unresolved results. |
| Effective dates, amendments and repeal | API edition metadata, structural deltas and unchanged-reference regressions are indexed. A revision-label date is weaker than case-specific applicability. Provision-specific commencement, savings, exceptions and transitional conditions remain unverified. |
| Hierarchy and delegated authority | Text and potential enabling edges are retained. Constitutional limits, scope of delegated power, judicial construction and conflicting instruments require reviewed legal premises. |
| Definitions and numerical or temporal constraints | Lexical definition edges and scope leads are checked. Integer interval recognition is limited to narrowly expressed count units. General arithmetic, age and time computation, formulas embedded in attachments, and jurisdiction-specific boundary conventions remain open. |
| Obligations, permissions, rights, powers and logical defects | Lean models checked finite scenarios with time, scope, exceptions and explicit precedence. A proved theorem connects effective opposing obligations to impossibility of joint compliance. The full corpus has zero independently reviewed norm models. No legally established contradiction, unreachable rule, redundancy or invalid delegation is claimed. |
| Independent accuracy | The XML audit is independently implemented. The held-out citation sample is annotated from the text before inspecting its per-row predictions. It has a single reader and a restricted, stratified population. No independent Japanese legal review dataset was available to measure legal defect false-positive or false-negative rates. |
| Operations | Pinned tools, exact source manifest, transaction-level checkpoints, CI configuration, bounded workers and replayable proofs are in place. CI is locally exercised. A separate hosted CI run, fault-injection under concurrent writers, per-edge invalidation and operational service-level targets have no measured validation here. |

The corpus cannot establish the legal meaning of its own text. An authoritative edition supplies wording and structure, while applicable interpretations can depend on facts, cases, commencement instruments and conventions outside the edition. The Lean guarantees are bounded by the source-to-model evidence and the adequacy of a reviewed finite domain.
