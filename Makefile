PYTHON ?= python3
ASOF ?= 2026-12-08

.PHONY: check acquire index analyze proof audit history-candidate-audit history-unqualified-item-audit history-gap-audit archival-citation-audit postal-enactment-audit dated-enactment-audit historical-body-audit real-property-audit civil-rehabilitation-audit house-legacy-audit secured-bonds-inventory secured-bonds-audit company-act-audit bond-administration-audit bond-delegation-audit report run
.PHONY: digital-procedures-audit electronic-filing-fee-audit historical-recovery-status
.PHONY: railway-history-audit railway-permission-audit
.PHONY: civil-modernization-audit civil-mortgage-priority-audit
.PHONY: local-government-history-audit municipal-designation-audit local-government-transition-audit local-government-commencement-audit local-government-definition-audit
.PHONY: local-government-preinaugural-audit local-government-early-commencement-audit
.PHONY: local-government-amendment-calendar-audit
.PHONY: local-government-linked-commencement-audit
.PHONY: local-government-phased-amendment-audit
.PHONY: local-government-facility-text-audit
.PHONY: local-government-archived-text-audit
.PHONY: legacy-citation-comparison-audit legacy-civil-preservation-audit
.PHONY: shared-legacy-commencement-audit legacy-stable-article-audit penal-provision-history-audit penal-article-two-history-audit trademark-commencement-history-audit
.PHONY: civil-execution-deposit-history-audit civil-execution-registration-history-audit
.PHONY: may-2015-historical-cohort-audit
.PHONY: december-2014-historical-cohort-audit
.PHONY: october-2012-historical-cohort-audit
.PHONY: factory-jurisdiction-history-audit
.PHONY: consumption-customs-history-audit
.PHONY: bond-transfer-history-audit
.PHONY: foreign-measurement-fee-audit foreign-measurement-tariff-audit april-2016-citation-audit currency-payment-basis-audit
.PHONY: currency-rule-census citation-probability-audit counted-reference-witness-audit counted-reference-index-audit counted-source-review-audit
.PHONY: counted-supplement-audit counted-supplement-publication-audit counted-meti-ordinances-audit numbered-appendix-audit okinawa-hotel-appendix-audit semantic-relation-audit local-citation-pilot-audit water-meter-history-audit
.PHONY: adult-guardianship-phased-audit
.PHONY: history-backlog-audit history-backlog-source-scan history-cessation-audit local-opposition-pilot-audit
.PHONY: history-backlog-source-audit history-pre-repeal-audit alias-exception-audit next-paragraph-exclusion-audit reconstruction-tax-substitution-audit
.PHONY: history-source-priority-audit history-pre-repeal-coverage-audit history-retained-proof-check
.PHONY: history-edition-corrections-audit history-source-third-priority-audit
.PHONY: history-source-fourth-priority-audit quantum-item-range-audit civil-distribution-timing-audit
.PHONY: history-source-exact-tail-audit history-company-electronic-notice-audit history-company-notice-delegation-audit history-company-public-company-audit
.PHONY: retained-case-proof-check toll-road-opening-timing-audit civil-jurisdiction-table-audit appendix-row-audit ir-fee-cell-audit
.PHONY: history-source-new-revisions-audit history-source-new-nonpresent-audit history-source-new-revisions-priority-audit addressed-opposition-pilot-audit
.PHONY: history-source-new-revisions-second-priority-audit
.PHONY: history-source-new-revisions-third-priority-audit history-ship-citation-year-audit
.PHONY: history-source-new-revisions-fourth-priority-audit history-supplement-alternatives-audit
.PHONY: history-source-new-revisions-fifth-priority-audit lottery-finance-supplement-audit history-ship-gazette-scope-audit
.PHONY: history-expanded-nonpresent-review-audit
.PHONY: history-source-new-revisions-final-priority-audit history-expanded-final-review-audit
.PHONY: history-source-new-unqualified-scan history-source-new-unqualified-audit civil-jurisdiction-table-expansion-audit
.PHONY: history-source-expanded-ndl-context-audit history-jfc-trust-method-audit privacy-existence-notice-audit
.PHONY: appendix-column-audit permission-prohibition-diagnostic-audit
.PHONY: asof-archive-audit history-national-first-xml-audit
.PHONY: history-national-first-crossref-audit history-national-first-proof-audit history-national-spread-audit history-national-empty-main-audit
.PHONY: history-national-spread-absence-audit history-national-first-scope-audit history-insurance-collateral-rollout-audit
.PHONY: history-national-second-spread-crossref-audit history-national-first-tax-empty-main-audit
.PHONY: history-title-number-audit history-sailor-insurance-citation-audit history-national-second-spread-empty-main-audit
.PHONY: history-national-first-target-priority-audit
.PHONY: history-architect-grammar-audit history-national-second-spread-scope-audit
.PHONY: history-national-first-target-nonpresent-audit history-public-work-guarantee-number-audit
.PHONY: history-resident-register-same-day-audit
.PHONY: history-okinawa-freight-reference-audit history-national-first-target-second-priority-audit
.PHONY: history-national-first-retained-target-audit history-national-first-exact-tail-audit
.PHONY: history-national-third-spread-xml-audit
.PHONY: history-national-third-spread-crossref-audit citation-lexical-neighbor-audit
.PHONY: history-membership-definition-audit newborn-claims-timing-audit permission-prohibition-menu-pilot-audit
.PHONY: permission-prohibition-menu-reach-audit
HISTORY_NATIONAL_FIRST := --manifest evidence/history-national-first-unprioritized-batch.json \
	--manifest evidence/history-national-first-unprioritized-retry.json
HISTORY_NATIONAL_SPREAD := --manifest evidence/history-national-first-spread-batch.json \
	--manifest evidence/history-national-first-spread-retry.json
HISTORY_NATIONAL_SECOND_SPREAD := --manifest evidence/history-national-second-spread-batch.json \
	--manifest evidence/history-national-second-spread-retry.json \
	--manifest evidence/history-national-second-spread-final-retry.json
HISTORY_NATIONAL_FIRST_PRIORITY := --manifest evidence/history-national-first-target-priority-batch.json \
	--manifest evidence/history-national-first-target-priority-retry.json
HISTORY_NATIONAL_FIRST_SECOND_PRIORITY := --manifest evidence/history-national-first-target-second-priority-batch.json \
	--manifest evidence/history-national-first-target-second-priority-retry.json
HISTORY_NATIONAL_THIRD_SPREAD := --manifest evidence/history-national-third-spread-batch.json \
	--manifest evidence/history-national-third-spread-retry.json

check:
	lake build
	lake env lean -t 0 tests/Model.lean
	lake env lean -t 0 tests/CivilTransition.lean
	lake env lean -t 0 tests/CivilEstateRole.lean
	$(MAKE) history-retained-proof-check
	$(MAKE) retained-case-proof-check
	$(PYTHON) -m unittest discover -s tests -v

retained-case-proof-check:
	$(PYTHON) -m jplaw.history_sailor_insurance_proof --verify
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-architect-grade-grammar-replay-certificates.json \
		evidence/history-architect-grade-grammar-replay.json evidence/cases/ArchitectGradeCitationCertificate.lean \
		JPVerify.ArchitectGradeCandidate
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-public-work-guarantee-number-certificates.json \
		evidence/history-public-work-guarantee-number.json evidence/cases/PublicWorkGuaranteeNumberCertificates.lean \
		JPVerify.PublicWorkGuaranteeNumber
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-resident-register-same-day-certificates.json \
		evidence/history-resident-register-same-day.json evidence/cases/ResidentRegisterSameDayCertificates.lean \
		JPVerify.ResidentRegisterSameDay
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-ship-citation-year-certificates.json \
		evidence/history-ship-citation-year.json evidence/cases/ShipCitationYearCertificates.lean JPVerify.ShipCitationYear
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-jfc-trust-method-certificates.json \
		evidence/history-jfc-trust-method.json evidence/cases/JFCTrustMethodHistoryCertificates.lean JPVerify.JFCTrustMethodHistory
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-membership-definition-certificates.json \
		evidence/history-membership-definition.json evidence/cases/HistoricalMembershipDefinitionCertificates.lean \
		JPVerify.HistoricalMembershipDefinition
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-national-first-spread-empty-main-certificates.json \
		evidence/history-national-first-spread-empty-main.json evidence/cases/NationalEmptyMainCertificates.lean \
		JPVerify.NationalEmptyMain
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-insurance-collateral-rollout-certificates.json \
		evidence/history-insurance-collateral-rollout.json evidence/cases/InsuranceCollateralRolloutCertificates.lean \
		JPVerify.InsuranceCollateralRollout
	$(PYTHON) -m jplaw.retained_case_proof evidence/newborn-claims-timing-certificates.json \
		evidence/newborn-claims-timing.json evidence/cases/NewbornClaimsTimingCertificates.lean \
		JPVerify.NewbornClaimsTimingCertificates
	$(PYTHON) -m jplaw.retained_case_proof evidence/privacy-existence-notice-certificates.json \
		evidence/privacy-existence-notice.json evidence/cases/PrivacyExistenceNoticeCertificates.lean JPVerify.PrivacyExistenceNoticeCertificates
	$(PYTHON) -m jplaw.retained_case_proof evidence/quantum-item-range-certificates.json evidence/quantum-item-range.json \
		evidence/cases/QuantumItemRanges.lean JPVerify.QuantumItemRanges
	$(PYTHON) -m jplaw.retained_case_proof evidence/civil-distribution-timing-certificates.json evidence/civil-distribution-timing.json \
		evidence/cases/CivilDistributionTimingCertificates.lean JPVerify.CivilDistributionTimingCertificates
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-company-electronic-notice-certificates.json \
		evidence/history-company-electronic-notice.json evidence/cases/CompanyElectronicNoticeHistoryCertificates.lean \
		JPVerify.CompanyElectronicNoticeHistory
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-company-notice-delegation-certificates.json \
		evidence/history-company-notice-delegation.json evidence/cases/CompanyElectronicNoticeDelegationCertificates.lean \
		JPVerify.CompanyElectronicNoticeDelegation
	$(PYTHON) -m jplaw.retained_case_proof evidence/history-company-public-company-certificates.json \
		evidence/history-company-public-company.json evidence/cases/CompanyPublicCompanyHistoryCertificates.lean \
		JPVerify.CompanyPublicCompanyHistory
	$(PYTHON) -m jplaw.retained_case_proof evidence/toll-road-opening-timing.manifest.json \
		evidence/toll-road-opening-timing.json evidence/cases/TollRoadOpeningTimingCertificates.lean \
		JPVerify.TollRoadOpeningTimingCertificates
	$(PYTHON) -m jplaw.retained_case_proof evidence/civil-jurisdiction-table-publication-certificates.json \
		evidence/civil-jurisdiction-table-publication.json evidence/cases/CivilJurisdictionTableCertificates.lean \
		JPVerify.CivilJurisdictionTable

acquire:
	$(PYTHON) -m jplaw.source --asof $(ASOF)

asof-archive-audit:
	$(PYTHON) -m jplaw.asof_compaction --verify --output evidence/asof-archive-compaction.json

history-national-first-xml-audit:
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-unprioritized-batch.json \
		--output evidence/history-national-first-unprioritized-xml-audit.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-unprioritized-retry.json \
		--output evidence/history-national-first-unprioritized-retry-xml-audit.json

history-national-first-crossref-audit:
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_NATIONAL_FIRST) --source-workers 3 \
		--source-cache data/history-crossref-source-cache --target-cache data/history-crossref-target-cache/national-first \
		--target-manifest evidence/history-national-first-crossref-target-bodies.json --output data/history-national-first-crossrefs.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_NATIONAL_FIRST) --report data/history-national-first-crossrefs.json \
		--target-manifest evidence/history-national-first-crossref-target-bodies.json --output evidence/history-national-first-crossref-audit.json

history-national-first-proof-audit: history-national-first-crossref-audit
	lake build
	$(PYTHON) -m jplaw.history_scan_proof --verify $(HISTORY_NATIONAL_FIRST) --report data/history-national-first-crossrefs.json \
		--source-audit evidence/history-national-first-crossref-audit.json --target-manifest evidence/history-national-first-crossref-target-bodies.json \
		--shard-dir evidence/cases/HistoricalNationalFirstTargets --output evidence/history-national-first-target-certificates.json

history-national-first-target-priority-audit: history-national-first-crossref-audit
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-target-priority-batch.json \
		--output evidence/history-national-first-target-priority-xml-audit.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-target-priority-retry.json \
		--output evidence/history-national-first-target-priority-retry-xml-audit.json
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-national-first-crossrefs.json \
		$(HISTORY_NATIONAL_FIRST_PRIORITY) --bundle --verify-source-spans --output data/history-national-first-target-priority-review
	cmp data/history-national-first-target-priority-review/summary.json evidence/history-national-first-target-priority-summary.json
	lake build
	$(PYTHON) -m jplaw.history_candidate_proof --verify $(HISTORY_NATIONAL_FIRST_PRIORITY) \
		--report data/history-national-first-target-priority-review/changes.json --baseline data/history-national-first-crossrefs.json \
		--shard-dir evidence/cases/HistoricalNationalFirstPriorityTargets \
		--output evidence/history-national-first-target-priority-certificates.json

history-national-first-target-nonpresent-audit:
	$(PYTHON) -m jplaw.history_first_target_nonpresent --fetch --verify

history-national-first-target-second-priority-audit: history-national-first-target-priority-audit
	$(PYTHON) -m jplaw.history_audit --verify --workers 3 --manifest evidence/history-national-first-target-second-priority-batch.json \
		--output evidence/history-national-first-target-second-priority-xml-audit.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-target-second-priority-retry.json \
		--output evidence/history-national-first-target-second-priority-retry-xml-audit.json
	$(PYTHON) -m jplaw.history_target_refresh --target-workers 3 --report data/history-national-first-target-priority-review/scan.json \
		$(HISTORY_NATIONAL_FIRST_SECOND_PRIORITY) --bundle --verify-source-spans \
		--output data/history-national-first-target-second-priority-review
	cmp data/history-national-first-target-second-priority-review/summary.json evidence/history-national-first-target-second-priority-summary.json
	lake build
	$(PYTHON) -m jplaw.history_candidate_proof --verify --target-workers 3 $(HISTORY_NATIONAL_FIRST_SECOND_PRIORITY) \
		--report data/history-national-first-target-second-priority-review/changes.json \
		--baseline data/history-national-first-target-priority-review/scan.json \
		--shard-dir evidence/cases/HistoricalNationalSecondPriorityTargets \
		--output evidence/history-national-first-target-second-priority-certificates.json

history-national-first-retained-target-audit: history-national-first-target-second-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --target-workers 3 --report data/history-national-first-target-second-priority-review/scan.json \
		--manifest evidence/history-national-first-other-archived-target-bodies.json --bundle --verify-source-spans \
		--output data/history-national-first-retained-target-review
	cmp data/history-national-first-retained-target-review/summary.json evidence/history-national-first-retained-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --target-workers 3 --manifest evidence/history-national-first-other-archived-target-bodies.json \
		--report data/history-national-first-retained-target-review/changes.json \
		--baseline data/history-national-first-target-second-priority-review/scan.json \
		--shard-dir evidence/cases/HistoricalNationalRetainedTargets --output evidence/history-national-first-retained-target-certificates.json

history-national-first-exact-tail-audit: history-national-first-retained-target-audit
	$(PYTHON) -m jplaw.history_missing_targets --verify --restore-asof --report data/history-national-first-retained-target-review/scan.json \
		$(HISTORY_EXPANDED_TAIL_FAILURES) --failure-manifest evidence/history-national-first-unprioritized-retry.json \
		--failure-manifest evidence/history-national-first-target-priority-retry.json \
		--output evidence/history-national-first-exact-tail-audit.json
	$(PYTHON) -m jplaw.history_national_exception_index --verify --scan data/history-national-first-retained-target-review/scan.json

history-national-third-spread-xml-audit:
	$(PYTHON) -m jplaw.history_audit --verify --workers 3 --manifest evidence/history-national-third-spread-batch.json \
		--output evidence/history-national-third-spread-xml-audit.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-third-spread-retry.json \
		--output evidence/history-national-third-spread-retry-xml-audit.json

history-national-third-spread-crossref-audit:
	$(PYTHON) -m jplaw.history_crossrefs --grammar architect-grade-boundary $(HISTORY_NATIONAL_THIRD_SPREAD) --source-workers 3 \
		--source-cache data/history-crossref-source-cache-current --target-cache data/history-crossref-target-cache/national-third-spread \
		--target-manifest evidence/history-national-third-spread-crossref-target-bodies.json \
		--output data/history-national-third-spread-crossrefs.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_NATIONAL_THIRD_SPREAD) \
		--report data/history-national-third-spread-crossrefs.json \
		--target-manifest evidence/history-national-third-spread-crossref-target-bodies.json \
		--output evidence/history-national-third-spread-crossref-audit.json
	lake build
	$(PYTHON) -m jplaw.history_scan_proof --verify $(HISTORY_NATIONAL_THIRD_SPREAD) \
		--report data/history-national-third-spread-crossrefs.json \
		--source-audit evidence/history-national-third-spread-crossref-audit.json \
		--target-manifest evidence/history-national-third-spread-crossref-target-bodies.json \
		--shard-dir evidence/cases/HistoricalNationalThirdSpreadTargets \
		--output evidence/history-national-third-spread-target-certificates.json

history-national-spread-audit:
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-spread-batch.json \
		--output evidence/history-national-first-spread-xml-audit.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-national-first-spread-retry.json \
		--output evidence/history-national-first-spread-retry-xml-audit.json
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_NATIONAL_SPREAD) --source-workers 3 \
		--source-cache data/history-crossref-source-cache --target-cache data/history-crossref-target-cache/national-spread \
		--target-manifest evidence/history-national-first-spread-crossref-target-bodies.json --output data/history-national-first-spread-crossrefs.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_NATIONAL_SPREAD) --report data/history-national-first-spread-crossrefs.json \
		--target-manifest evidence/history-national-first-spread-crossref-target-bodies.json --output evidence/history-national-first-spread-crossref-audit.json
	lake build
	$(PYTHON) -m jplaw.history_scan_proof --verify $(HISTORY_NATIONAL_SPREAD) --report data/history-national-first-spread-crossrefs.json \
		--source-audit evidence/history-national-first-spread-crossref-audit.json --target-manifest evidence/history-national-first-spread-crossref-target-bodies.json \
		--shard-dir evidence/cases/HistoricalNationalSpreadTargets --output evidence/history-national-first-spread-target-certificates.json

history-national-empty-main-audit:
	$(PYTHON) -m jplaw.history_national_empty_main --verify

history-national-spread-absence-audit:
	$(PYTHON) -m jplaw.history_national_absence_adjudication --verify

history-national-first-scope-audit:
	$(PYTHON) -m jplaw.history_national_first_scope_adjudications --verify \
		--report evidence/history-national-first-scope-adjudications.json

history-national-first-tax-empty-main-audit:
	$(PYTHON) -m jplaw.history_national_tax_empty_main --verify

history-insurance-collateral-rollout-audit:
	$(PYTHON) -m jplaw.history_insurance_collateral_rollout --verify

history-title-number-audit:
	$(PYTHON) -m jplaw.history_title_number_screen --verify
	$(PYTHON) -m jplaw.history_title_number_review --verify

history-public-work-guarantee-number-audit:
	$(PYTHON) -m jplaw.history_public_work_guarantee_number --verify

history-resident-register-same-day-audit:
	$(PYTHON) -m jplaw.history_resident_register_same_day --verify

history-sailor-insurance-citation-audit:
	$(PYTHON) -m jplaw.history_sailor_insurance_citation --verify
	$(PYTHON) -m jplaw.history_sailor_insurance_proof --verify

history-national-second-spread-empty-main-audit:
	$(PYTHON) -m jplaw.history_second_spread_empty_main --fetch --verify

history-national-second-spread-scope-audit:
	$(PYTHON) -m jplaw.history_national_second_spread_inventory --verify \
		--report evidence/history-national-second-spread-scope-inventory.json

history-okinawa-freight-reference-audit:
	$(PYTHON) -m jplaw.history_okinawa_freight_reference --verify --report evidence/history-okinawa-freight-reference.json

history-national-second-spread-crossref-audit:
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_NATIONAL_SECOND_SPREAD) --source-workers 3 \
		--source-cache data/history-crossref-source-cache --target-cache data/history-crossref-target-cache/national-second-spread \
		--target-manifest evidence/history-national-second-spread-crossref-target-bodies.json \
		--output data/history-national-second-spread-crossrefs.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_NATIONAL_SECOND_SPREAD) \
		--report data/history-national-second-spread-crossrefs.json \
		--target-manifest evidence/history-national-second-spread-crossref-target-bodies.json \
		--output evidence/history-national-second-spread-crossref-audit.json
	lake build
	$(PYTHON) -m jplaw.history_scan_proof --verify $(HISTORY_NATIONAL_SECOND_SPREAD) \
		--report data/history-national-second-spread-crossrefs.json \
		--source-audit evidence/history-national-second-spread-crossref-audit.json \
		--target-manifest evidence/history-national-second-spread-crossref-target-bodies.json \
		--shard-dir evidence/cases/HistoricalNationalSecondSpreadTargets \
		--output evidence/history-national-second-spread-target-certificates.json

history-architect-grammar-audit: history-national-second-spread-crossref-audit
	$(PYTHON) -m jplaw.architect_grade_citation_boundary --verify --report evidence/architect-grade-citation-boundary.json
	$(PYTHON) -m jplaw.history_crossrefs $(HISTORY_NATIONAL_SECOND_SPREAD) --source-workers 3 \
		--source-cache data/history-crossref-source-cache-current --target-cache data/history-crossref-target-cache/national-second-spread \
		--target-manifest evidence/history-national-second-spread-crossref-target-bodies.json \
		--output data/history-architect-grade-grammar-current.json
	$(PYTHON) -m jplaw.history_architect_grammar_replay --verify --legacy data/history-national-second-spread-crossrefs.json \
		--current data/history-architect-grade-grammar-current.json

citation-lexical-neighbor-audit:
	$(PYTHON) -m jplaw.citation_lexical_neighbor_review --verify

index:
	$(PYTHON) -m jplaw.index --asof $(ASOF)

analyze:
	$(PYTHON) -m jplaw.analyze

proof:
	lake build
	$(PYTHON) -m jplaw.prove

audit:
	$(PYTHON) -m jplaw.audit
	$(PYTHON) -m jplaw.cert_audit
	$(PYTHON) -m jplaw.model_binding evidence/civil-transition-model-binding.json
	$(PYTHON) -m jplaw.model_binding evidence/civil-disposition-model-binding.json
	$(PYTHON) -m jplaw.basis_binding evidence/civil-former-basis-binding.json
	$(PYTHON) -m jplaw.basis_binding evidence/civil-estate-role-editions.json
	$(PYTHON) -m jplaw.basis_binding evidence/civil-estate-former-treatment.json
	$(PYTHON) -m jplaw.model_binding evidence/civil-estate-role-supplement.json
	$(PYTHON) -m jplaw.model_binding evidence/civil-estate-role-limited-supplement.json
	for clause in 3 4 5; do $(PYTHON) -m jplaw.model_binding evidence/civil-estate-role-paragraph-$$clause.json || exit; done

history-candidate-audit:
	lake build
	$(PYTHON) -m jplaw.history_candidate_proof --verify \
		--report evidence/history-128-target-changes.json \
		--baseline evidence/historical-cross-references.json \
		--manifest evidence/history-128-next-batch.json \
		--lean-output evidence/cases/HistoricalCandidateTargets.lean \
		--output evidence/history-128-candidate-certificates.json

HISTORY_BACKLOG_MANIFESTS = --manifest evidence/history-192-priority-batch.json \
	--manifest evidence/history-resumed-batch.json \
	--manifest evidence/history-remaining-priority-batch.json \
	--manifest evidence/history-priority-retry.json

history-backlog-audit:
	lake build
	$(PYTHON) -m jplaw.history_audit --verify $(HISTORY_BACKLOG_MANIFESTS) \
		--output evidence/history-backlog-batch-audit.json
	$(PYTHON) -m jplaw.history_target_refresh --verify --summary-only \
		--report evidence/historical-cross-references.json $(HISTORY_BACKLOG_MANIFESTS) \
		--manifest evidence/history-backlog-prior-bodies.json --output evidence/history-backlog-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify $(HISTORY_BACKLOG_MANIFESTS) \
		--baseline evidence/historical-cross-references.json --report evidence/history-backlog-target-changes.json \
		--lean-output evidence/cases/HistoricalBacklogTargets.lean --output evidence/history-backlog-certificates.json

history-backlog-source-scan:
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_BACKLOG_MANIFESTS) \
		--source-cache data/history-crossref-source-cache \
		--output data/history-backlog-source-crossrefs.json

history-backlog-source-audit:
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_BACKLOG_MANIFESTS) \
		--target-manifest evidence/history-backlog-source-target-bodies.json \
		--source-cache data/history-crossref-source-cache \
		--output data/history-backlog-source-frozen.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_BACKLOG_MANIFESTS) \
		--report data/history-backlog-source-frozen.json --output evidence/history-backlog-source-audit.json \
		--target-manifest evidence/history-backlog-source-target-bodies.json
	$(PYTHON) -m jplaw.history_source_absence_audit --verify --crossrefs data/history-backlog-source-frozen.json

HISTORY_SOURCE_SECOND_MANIFESTS = --manifest evidence/history-source-512-priority-batch.json \
	--manifest evidence/history-source-512-retry.json --manifest evidence/resident-register-date-selected-body.json
HISTORY_SOURCE_THIRD_MANIFESTS = --manifest evidence/history-source-third-priority-batch.json \
	--manifest evidence/history-source-third-priority-retry.json
HISTORY_SOURCE_THIRD_DATE_MANIFESTS = --manifest evidence/history-source-third-priority-date-selected-body.json \
	--manifest evidence/individual-number-date-selected-body.json
HISTORY_SOURCE_FOURTH_MANIFESTS = --manifest evidence/history-source-fourth-priority-batch.json \
	--manifest evidence/history-source-fourth-priority-retry.json
HISTORY_SOURCE_FIFTH_MANIFESTS = --manifest evidence/history-source-fifth-priority-batch.json \
	--manifest evidence/history-source-fifth-priority-retry.json
HISTORY_NEW_SOURCE_MANIFESTS = $(HISTORY_SOURCE_FOURTH_MANIFESTS) $(HISTORY_SOURCE_FIFTH_MANIFESTS)
HISTORY_NEW_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-priority-batch.json \
	--manifest evidence/history-source-new-revisions-priority-retry.json
HISTORY_NEW_SECOND_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-second-priority-batch.json \
	--manifest evidence/history-source-new-revisions-second-priority-retry.json
HISTORY_NEW_THIRD_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-third-priority-batch.json \
	--manifest evidence/history-source-new-revisions-third-priority-retry.json
HISTORY_NEW_FOURTH_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-fourth-priority-batch.json \
	--manifest evidence/history-source-new-revisions-fourth-priority-retry.json
HISTORY_NEW_FIFTH_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-fifth-priority-batch.json \
	--manifest evidence/history-source-new-revisions-fifth-priority-retry.json
HISTORY_NEW_FINAL_PRIORITY_MANIFESTS = --manifest evidence/history-source-new-revisions-final-priority-batch.json \
	--manifest evidence/history-source-new-revisions-reused-target-bodies.json
HISTORY_NEW_ITEM_MANIFESTS = --pre-api-manifest evidence/history-backlog-source-target-bodies.json \
	--pre-api-manifest evidence/history-source-new-revisions-target-bodies.json \
	--pre-api-manifest evidence/history-source-new-revisions-priority-batch.json \
	--pre-api-manifest evidence/history-source-new-revisions-priority-retry.json \
	--pre-api-manifest evidence/history-source-fourth-priority-batch.json \
	--pre-api-manifest evidence/history-source-fifth-priority-batch.json \
	--pre-api-manifest evidence/history-source-new-unqualified-pre-api-bodies.json
HISTORY_TAIL_FAILURES = --failure-manifest evidence/history-priority-retry.json \
	--failure-manifest evidence/history-source-512-retry.json \
	--failure-manifest evidence/history-source-third-priority-retry.json \
	--failure-manifest evidence/history-source-fifth-priority-retry.json
HISTORY_EXPANDED_TAIL_FAILURES = $(HISTORY_TAIL_FAILURES) \
	--failure-manifest evidence/history-source-new-revisions-priority-retry.json \
	--failure-manifest evidence/history-source-new-revisions-second-priority-retry.json \
	--failure-manifest evidence/history-source-new-revisions-third-priority-retry.json \
	--failure-manifest evidence/history-source-new-revisions-fourth-priority-retry.json \
	--failure-manifest evidence/history-source-new-revisions-fifth-priority-retry.json

history-retained-proof-check:
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-third-spread-target-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalThirdSpreadTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-first-target-second-priority-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalSecondPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-first-retained-target-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalRetainedTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-first-target-priority-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalFirstPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-first-target-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalFirstTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-first-spread-target-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalSpreadTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-national-second-spread-target-certificates.json \
		--shard-dir evidence/cases/HistoricalNationalSecondSpreadTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-256-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourcePriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-512-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceSecondPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-third-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceThirdPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-fourth-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceFourthPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-fifth-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceFifthPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-exact-tail-target-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceExactTailTargets
	$(PYTHON) -m jplaw.history_retained_proof --items --manifest evidence/history-source-unqualified-certificates.json \
		--shard-dir evidence/cases/HistoricalSourceUnqualifiedItems
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --items --manifest evidence/history-source-new-unqualified-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedUnqualifiedItems
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-second-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedSecondPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-third-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedThirdPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-fourth-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedFourthPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-fifth-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedFifthPriorityTargets
	$(PYTHON) -m jplaw.history_retained_proof --manifest evidence/history-source-new-revisions-final-priority-target-certificates.json \
		--shard-dir evidence/cases/HistoricalExpandedFinalPriorityTargets

history-source-priority-audit: history-backlog-source-audit
	lake build
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-backlog-source-frozen.json \
		--manifest evidence/history-source-256-priority-batch.json --changes-only --verify-source-spans \
		--output data/history-source-256-target-changes.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-backlog-source-frozen.json \
		--report data/history-source-256-target-changes.json --manifest evidence/history-source-256-priority-batch.json \
		--shard-dir evidence/cases/HistoricalSourcePriorityTargets --output evidence/history-source-256-target-certificates.json
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-backlog-source-frozen.json \
		$(HISTORY_SOURCE_SECOND_MANIFESTS) --changes-only --verify-source-spans \
		--output data/history-source-512-target-changes.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-backlog-source-frozen.json \
		--report data/history-source-512-target-changes.json $(HISTORY_SOURCE_SECOND_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalSourceSecondPriorityTargets --output evidence/history-source-512-target-certificates.json
	$(PYTHON) -m jplaw.history_target_refresh --verify --report data/history-backlog-source-frozen.json \
		--manifest evidence/history-source-256-priority-batch.json $(HISTORY_SOURCE_SECOND_MANIFESTS) \
		--counts-only --verify-source-spans --output evidence/history-source-priority-target-summary.json

history-source-third-priority-audit: history-backlog-source-audit
	$(PYTHON) -m jplaw.history_target_refresh --updated-scan --report data/history-backlog-source-frozen.json \
		--manifest evidence/history-source-256-priority-batch.json $(HISTORY_SOURCE_SECOND_MANIFESTS) \
		--output data/history-backlog-source-after-priority.json
	$(PYTHON) -m jplaw.history_target_refresh --verify --report data/history-backlog-source-after-priority.json \
		$(HISTORY_SOURCE_THIRD_MANIFESTS) \
		--counts-only --verify-source-spans --output evidence/history-source-third-priority-target-summary.json
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-backlog-source-after-priority.json \
		$(HISTORY_SOURCE_THIRD_MANIFESTS) --changes-only --verify-source-spans \
		--output data/history-source-third-priority-target-changes.json
	lake build
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-backlog-source-after-priority.json \
		--report data/history-source-third-priority-target-changes.json $(HISTORY_SOURCE_THIRD_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalSourceThirdPriorityTargets --output evidence/history-source-third-priority-target-certificates.json

history-source-fourth-priority-audit: history-source-third-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --updated-scan --report data/history-backlog-source-after-priority.json \
		$(HISTORY_SOURCE_THIRD_MANIFESTS) $(HISTORY_SOURCE_THIRD_DATE_MANIFESTS) \
		--output data/history-backlog-source-after-third-priority.json
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-backlog-source-after-third-priority.json \
		$(HISTORY_SOURCE_FOURTH_MANIFESTS) --bundle --verify-source-spans --output data/history-source-fourth-priority-review
	cmp data/history-source-fourth-priority-review/summary.json evidence/history-source-fourth-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-backlog-source-after-third-priority.json \
		--report data/history-source-fourth-priority-review/changes.json $(HISTORY_SOURCE_FOURTH_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalSourceFourthPriorityTargets --output evidence/history-source-fourth-priority-target-certificates.json

history-source-exact-tail-audit: history-source-fourth-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-fourth-priority-review/scan.json \
		$(HISTORY_SOURCE_FIFTH_MANIFESTS) --bundle --verify-source-spans --output data/history-source-fifth-priority-review
	cmp data/history-source-fifth-priority-review/summary.json evidence/history-source-fifth-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-fourth-priority-review/scan.json \
		--report data/history-source-fifth-priority-review/changes.json $(HISTORY_SOURCE_FIFTH_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalSourceFifthPriorityTargets --output evidence/history-source-fifth-priority-target-certificates.json
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-fifth-priority-review/scan.json \
		--manifest evidence/history-source-cessation-bodies.json --bundle --verify-source-spans --output data/history-source-exact-tail-review
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-fifth-priority-review/scan.json \
		--report data/history-source-exact-tail-review/changes.json --manifest evidence/history-source-cessation-bodies.json \
		--shard-dir evidence/cases/HistoricalSourceExactTailTargets --output evidence/history-source-exact-tail-target-certificates.json
	$(PYTHON) -m jplaw.history_missing_targets --verify --offline --restore-asof $(HISTORY_TAIL_FAILURES) \
		--report data/history-source-exact-tail-review/scan.json --output evidence/history-source-exact-tail-audit.json
	$(PYTHON) -m jplaw.history_nonpresent_coverage --verify

history-source-new-revisions-audit:
	$(PYTHON) -m jplaw.history_crossrefs --grammar legacy $(HISTORY_NEW_SOURCE_MANIFESTS) --source-workers 3 \
		--source-cache data/history-crossref-source-cache --target-cache data/history-crossref-target-cache/expanded \
		--target-manifest evidence/history-source-new-revisions-target-bodies.json --output data/history-source-new-revisions-crossrefs.json
	$(PYTHON) -m jplaw.history_source_audit --verify $(HISTORY_NEW_SOURCE_MANIFESTS) \
		--report data/history-source-new-revisions-crossrefs.json --output evidence/history-source-new-revisions-audit.json \
		--target-manifest evidence/history-source-new-revisions-target-bodies.json

history-source-new-nonpresent-audit: history-source-new-revisions-audit
	$(PYTHON) -m jplaw.history_source_new_address_audit --verify --report evidence/history-source-new-address-adjudication.json
	$(PYTHON) -m jplaw.history_source_empty_main --verify --output evidence/history-source-empty-main-audit.json

history-source-new-revisions-priority-audit: history-source-new-revisions-audit
	lake build
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-crossrefs.json \
		$(HISTORY_NEW_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-priority-review
	cmp data/history-source-new-revisions-priority-review/summary.json evidence/history-source-new-revisions-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-crossrefs.json \
		--report data/history-source-new-revisions-priority-review/changes.json $(HISTORY_NEW_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedPriorityTargets --output evidence/history-source-new-revisions-priority-target-certificates.json
	$(PYTHON) -m jplaw.history_source_priority_exceptions --verify --report evidence/history-source-priority-exceptions.json

history-source-new-revisions-second-priority-audit: history-source-new-revisions-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-priority-review/scan.json \
		$(HISTORY_NEW_SECOND_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-second-priority-review
	cmp data/history-source-new-revisions-second-priority-review/summary.json evidence/history-source-new-revisions-second-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-priority-review/scan.json \
		--report data/history-source-new-revisions-second-priority-review/changes.json $(HISTORY_NEW_SECOND_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedSecondPriorityTargets --output evidence/history-source-new-revisions-second-priority-target-certificates.json

history-source-new-revisions-third-priority-audit: history-source-new-revisions-second-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-second-priority-review/scan.json \
		$(HISTORY_NEW_THIRD_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-third-priority-review
	cmp data/history-source-new-revisions-third-priority-review/summary.json evidence/history-source-new-revisions-third-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-second-priority-review/scan.json \
		--report data/history-source-new-revisions-third-priority-review/changes.json $(HISTORY_NEW_THIRD_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedThirdPriorityTargets --output evidence/history-source-new-revisions-third-priority-target-certificates.json

history-source-new-revisions-fourth-priority-audit: history-source-new-revisions-third-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-third-priority-review/scan.json \
		$(HISTORY_NEW_FOURTH_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-fourth-priority-review
	cmp data/history-source-new-revisions-fourth-priority-review/summary.json evidence/history-source-new-revisions-fourth-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-third-priority-review/scan.json \
		--report data/history-source-new-revisions-fourth-priority-review/changes.json $(HISTORY_NEW_FOURTH_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedFourthPriorityTargets --output evidence/history-source-new-revisions-fourth-priority-target-certificates.json

history-source-new-revisions-fifth-priority-audit: history-source-new-revisions-fourth-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-fourth-priority-review/scan.json \
		$(HISTORY_NEW_FIFTH_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-fifth-priority-review
	cmp data/history-source-new-revisions-fifth-priority-review/summary.json evidence/history-source-new-revisions-fifth-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-fourth-priority-review/scan.json \
		--report data/history-source-new-revisions-fifth-priority-review/changes.json $(HISTORY_NEW_FIFTH_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedFifthPriorityTargets --output evidence/history-source-new-revisions-fifth-priority-target-certificates.json

history-source-new-revisions-final-priority-audit: history-source-new-revisions-fifth-priority-audit
	$(PYTHON) -m jplaw.history_target_refresh --report data/history-source-new-revisions-fifth-priority-review/scan.json \
		$(HISTORY_NEW_FINAL_PRIORITY_MANIFESTS) --bundle --verify-source-spans --output data/history-source-new-revisions-final-priority-review
	cmp data/history-source-new-revisions-final-priority-review/summary.json evidence/history-source-new-revisions-final-priority-target-summary.json
	$(PYTHON) -m jplaw.history_candidate_proof --verify --baseline data/history-source-new-revisions-fifth-priority-review/scan.json \
		--report data/history-source-new-revisions-final-priority-review/changes.json $(HISTORY_NEW_FINAL_PRIORITY_MANIFESTS) \
		--shard-dir evidence/cases/HistoricalExpandedFinalPriorityTargets --output evidence/history-source-new-revisions-final-priority-target-certificates.json
	$(PYTHON) -m jplaw.history_missing_targets --verify --restore-asof $(HISTORY_EXPANDED_TAIL_FAILURES) \
		--report data/history-source-new-revisions-final-priority-review/scan.json --output evidence/history-source-expanded-exact-tail-audit.json

history-supplement-alternatives-audit: history-source-new-revisions-fourth-priority-audit
	$(PYTHON) -m jplaw.history_supplement_alternatives --verify --scan data/history-source-new-revisions-fourth-priority-review/scan.json \
		--output evidence/history-source-expanded-supplement-alternatives.json

lottery-finance-supplement-audit: history-source-new-revisions-fourth-priority-audit
	$(PYTHON) -m jplaw.lottery_finance_supplement_reference --verify --report evidence/lottery-finance-supplement-reference.json

history-expanded-nonpresent-review-audit: history-source-new-revisions-fifth-priority-audit
	$(PYTHON) -m jplaw.lottery_finance_supplement_reference --verify --report evidence/lottery-finance-supplement-reference.json
	$(PYTHON) -m jplaw.medical_reorg_tax_temporal_addresses --verify --report evidence/medical-reorg-tax-temporal-addresses.json
	$(PYTHON) -m jplaw.history_expanded_nonpresent_review --verify --scan data/history-source-new-revisions-fifth-priority-review/scan.json \
		--temporal-review evidence/medical-reorg-tax-temporal-addresses.json --output evidence/history-source-expanded-nonpresent-review.json

history-expanded-final-review-audit: history-source-new-revisions-final-priority-audit history-expanded-nonpresent-review-audit
	$(PYTHON) -m jplaw.copyright_broadcast_area_renumbering --verify --report evidence/copyright-broadcast-area-renumbering.json
	$(PYTHON) -m jplaw.history_expanded_nonpresent_review --verify --scan data/history-source-new-revisions-final-priority-review/scan.json \
		--address-review evidence/medical-reorg-tax-temporal-addresses.json --address-review evidence/copyright-broadcast-area-renumbering.json \
		--output evidence/history-source-expanded-final-nonpresent-review.json

history-source-expanded-ndl-context-audit: history-source-new-revisions-second-priority-audit
	$(PYTHON) -m jplaw.ndl_history --baseline data/history-source-new-revisions-second-priority-review/scan.json \
		--output data/history-source-expanded-ndl-gap-audit.json
	$(PYTHON) -m jplaw.history_unavailable_context --verify --baseline data/history-source-new-revisions-second-priority-review/scan.json \
		--ndl-report data/history-source-expanded-ndl-gap-audit.json --output evidence/history-source-expanded-unavailable-context.json

history-jfc-trust-method-audit:
	$(PYTHON) -m jplaw.history_jfc_trust_method --verify

history-membership-definition-audit:
	$(PYTHON) -m jplaw.history_membership_definition --verify

newborn-claims-timing-audit:
	$(PYTHON) -m jplaw.newborn_claims_timing --verify --report evidence/newborn-claims-timing.json \
		--lean-output evidence/cases/NewbornClaimsTimingCertificates.lean --manifest evidence/newborn-claims-timing-certificates.json

history-ship-citation-year-audit:
	$(PYTHON) -m jplaw.history_ship_citation_year --verify

history-ship-gazette-scope-audit:
	$(PYTHON) -m jplaw.history_ship_gazette_scope --verify

privacy-existence-notice-audit:
	$(PYTHON) -m jplaw.privacy_existence_notice --verify --report evidence/privacy-existence-notice.json \
		--lean-output evidence/cases/PrivacyExistenceNoticeCertificates.lean --manifest evidence/privacy-existence-notice-certificates.json

history-source-new-unqualified-scan:
	$(PYTHON) -m jplaw.history_unqualified_items --baseline data/history-source-new-revisions-crossrefs.json --workers 3 \
		$(HISTORY_NEW_ITEM_MANIFESTS) \
		--output data/history-source-new-unqualified-census.json --summary data/history-source-new-unqualified-census-summary.json

history-source-new-unqualified-audit: history-source-new-unqualified-scan
	cmp data/history-source-new-unqualified-census-summary.json evidence/history-source-new-unqualified-census-summary.json
	lake build
	$(PYTHON) -m jplaw.history_unqualified_proof --verify --baseline data/history-source-new-revisions-crossrefs.json \
		$(HISTORY_NEW_ITEM_MANIFESTS) --report data/history-source-new-unqualified-census.json \
		--shard-dir evidence/cases/HistoricalExpandedUnqualifiedItems --output evidence/history-source-new-unqualified-certificates.json

history-cessation-audit:
	$(PYTHON) -m jplaw.history_cessation --verify --output evidence/history-cessation-boundaries.json
	$(PYTHON) -m jplaw.history_audit --verify --manifest evidence/history-cessation-predecessors.json \
		--output evidence/history-cessation-predecessors-audit.json

history-pre-repeal-audit:
	$(PYTHON) -m jplaw.agricultural_mechanization_repeal --verify
	$(PYTHON) -m jplaw.postal_life_insurance_repeal --verify \
		--output evidence/postal-life-insurance-repeal.json \
		--lean-output evidence/cases/PostalLifeInsuranceRepeal.lean \
		--proof-manifest evidence/postal-life-insurance-repeal-certificates.json

history-pre-repeal-coverage-audit: history-backlog-source-audit history-pre-repeal-audit
	$(PYTHON) -m jplaw.history_pre_repeal_coverage --verify

history-edition-corrections-audit:
	$(PYTHON) -m jplaw.employment_mediation_history --verify
	$(PYTHON) -m jplaw.employment_mediation_proof --verify
	$(PYTHON) -m jplaw.agricultural_land_consolidation --verify

alias-exception-audit:
	$(PYTHON) -m jplaw.alias_exception_items --verify --report evidence/alias-exception-items.json \
		--rows data/alias-exception-items.jsonl

reconstruction-tax-substitution-audit:
	$(PYTHON) -m jplaw.reconstruction_tax_substitution_table --verify \
		--report evidence/reconstruction-tax-substitution-table.json \
		--lean-output evidence/cases/ReconstructionTaxSubstitutionCertificates.lean \
		--manifest evidence/reconstruction-tax-substitution-table-certificates.json

next-paragraph-exclusion-audit:
	$(PYTHON) -m jplaw.next_paragraph_exclusion --verify --report evidence/next-paragraph-exclusion.json \
		--lean-output evidence/cases/NextParagraphExclusionCertificates.lean \
		--manifest evidence/next-paragraph-exclusion-certificates.json

quantum-item-range-audit:
	$(PYTHON) -m jplaw.quantum_item_range --verify
	$(PYTHON) -m jplaw.quantum_item_range_proof --verify

civil-distribution-timing-audit:
	$(PYTHON) -m jplaw.civil_distribution_timing --verify --report evidence/civil-distribution-timing.json \
		--lean-output evidence/cases/CivilDistributionTimingCertificates.lean \
		--manifest evidence/civil-distribution-timing-certificates.json

toll-road-opening-timing-audit:
	$(PYTHON) -m jplaw.toll_road_opening_timing --verify --report evidence/toll-road-opening-timing.json \
		--lean-output evidence/cases/TollRoadOpeningTimingCertificates.lean \
		--manifest evidence/toll-road-opening-timing.manifest.json

history-unqualified-item-audit:
	lake build
	$(PYTHON) -m jplaw.history_unqualified_proof --verify \
		--baseline evidence/historical-cross-references.json \
		--pre-api-manifest evidence/historical-unqualified-items-pre-api-manifest.json \
		--report evidence/historical-unqualified-items.json \
		--lean-output evidence/cases/HistoricalUnqualifiedItems.lean \
		--output evidence/historical-unqualified-items-certificates.json

.PHONY: history-source-unqualified-census-audit
history-source-unqualified-census-audit: history-backlog-source-audit
	lake build
	$(PYTHON) -m jplaw.history_unqualified_items --baseline data/history-backlog-source-frozen.json \
		--pre-api-manifest evidence/history-source-fifth-priority-batch.json --workers 3 \
		--output data/history-source-unqualified-census-final.json --summary data/history-source-unqualified-census-summary.json
	cmp data/history-source-unqualified-census-summary.json evidence/history-source-unqualified-census-summary.json
	$(PYTHON) -m jplaw.history_unqualified_proof --verify --baseline data/history-backlog-source-frozen.json \
		--pre-api-manifest evidence/history-source-fifth-priority-batch.json --report data/history-source-unqualified-census-final.json \
		--shard-dir evidence/cases/HistoricalSourceUnqualifiedItems --output evidence/history-source-unqualified-certificates.json

history-company-electronic-notice-audit:
	$(PYTHON) -m jplaw.history_company_electronic_notice --verify

history-company-notice-delegation-audit: history-company-electronic-notice-audit
	$(PYTHON) -m jplaw.history_company_notice_delegation --verify

history-company-public-company-audit:
	$(PYTHON) -m jplaw.history_company_public_company --verify

civil-jurisdiction-table-audit: history-source-unqualified-census-audit
	$(PYTHON) -m jplaw.civil_jurisdiction_table_publication --verify --output evidence/civil-jurisdiction-table-publication.json \
		--lean-output evidence/cases/CivilJurisdictionTableCertificates.lean \
		--proof-manifest evidence/civil-jurisdiction-table-publication-certificates.json

civil-jurisdiction-table-expansion-audit: history-source-new-unqualified-scan
	$(PYTHON) -m jplaw.civil_jurisdiction_table_expansion --verify

history-gap-audit:
	lake build
	$(PYTHON) -m jplaw.history_gap_audit --verify \
		--baseline evidence/historical-cross-references.json \
		--output evidence/historical-egov-edition-gaps.json \
		--lean-output evidence/cases/HistoricalEditionGaps.lean \
		--proof-manifest evidence/historical-egov-edition-gaps-certificates.json

archival-citation-audit:
	lake build
	$(PYTHON) -m jplaw.archival_citation --verify \
		--ledger research/official-gazette-cited-provisions.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--prior evidence/historical-repeal-reference-candidates.json \
		--repeals research/official-gazette-1922-repeals.json \
		--output evidence/historical-gazette-citations.json \
		--lean-output evidence/cases/ArchivalCitationCertificates.lean \
		--proof-manifest evidence/historical-gazette-certificates.json

postal-enactment-audit:
	lake build
	$(PYTHON) -m jplaw.enactment_replay --verify \
		--review research/postal-enactment-replay.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-postal-replay.json \
		--lean-output evidence/cases/EnactmentReplayCertificates.lean \
		--proof-manifest evidence/historical-postal-certificates.json

dated-enactment-audit:
	lake build
	$(PYTHON) -m jplaw.dated_enactment --verify \
		--review research/trust-and-corporations-replay.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-trust-and-corporations-replay.json \
		--lean-output evidence/cases/DatedAmendmentCertificates.lean \
		--proof-manifest evidence/historical-trust-and-corporations-certificates.json

historical-body-audit:
	lake build
	$(PYTHON) -m jplaw.edition_bridges --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--gap-report evidence/historical-egov-edition-gaps.json \
		--output evidence/historical-earliest-edition-bridges.json
	$(PYTHON) -m jplaw.historical_body --verify \
		--bridge evidence/historical-earliest-edition-bridges.json \
		--output evidence/historical-body-availability.json \
		--lean-output evidence/cases/HistoricalBodyCertificates.lean \
		--proof-manifest evidence/historical-body-certificates.json

foreign-measurement-fee-audit:
	lake build
	$(PYTHON) -m jplaw.foreign_measurement_fee --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-foreign-measurement-fee.json \
		--lean-output evidence/cases/ForeignMeasurementFeeCertificates.lean \
		--proof-manifest evidence/historical-foreign-measurement-fee-certificates.json

foreign-measurement-tariff-audit:
	lake build
	$(PYTHON) -m jplaw.foreign_measurement_tariff --verify \
		--fee-report evidence/historical-foreign-measurement-fee.json \
		--output evidence/historical-foreign-measurement-tariff.json \
		--lean-output evidence/cases/ForeignMeasurementTariffCertificates.lean \
		--proof-manifest evidence/historical-foreign-measurement-tariff-certificates.json

april-2016-citation-audit:
	$(PYTHON) -m jplaw.april_2016_citation_observations --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-april-2016-citation-observations.json

currency-rule-census:
	$(PYTHON) -m jplaw.currency_rule_scan --verify --output evidence/currency-rule-census.json

currency-payment-basis-audit:
	lake build
	$(PYTHON) -m jplaw.currency_payment_basis --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--fee-report evidence/historical-foreign-measurement-fee.json \
		--output evidence/historical-currency-payment-basis.json \
		--lean-output evidence/cases/CurrencyPaymentBasisCertificates.lean \
		--proof-manifest evidence/historical-currency-payment-basis-certificates.json

citation-probability-audit:
	$(PYTHON) -m jplaw.citation_probability --verify --sample evidence/citation-probability-sample.json
	$(PYTHON) -m jplaw.citation_probability --verify \
		--sample evidence/citation-probability-sample.json \
		--annotations evidence/citation-probability-annotations.json \
		--output evidence/citation-probability-evaluation.json

counted-reference-witness-audit:
	$(PYTHON) -m jplaw.counted_reference_witness --verify \
		--baseline-metrics evidence/metrics.json \
		--output evidence/counted-reference-witnesses.json \
		--lean-output evidence/cases/CountedReferenceWitnessCertificates.lean \
		--proof-manifest evidence/counted-reference-witness-certificates.json

counted-reference-index-audit:
	lake build
	$(PYTHON) -m jplaw.counted_reference_index --verify \
		--output evidence/counted-reference-index.json \
		--rows data/counted-reference-index.jsonl
	$(PYTHON) -m jplaw.counted_reference_proof --verify \
		--report evidence/counted-reference-index.json \
		--rows data/counted-reference-index.jsonl \
		--modules data/counted-reference-proofs \
		--output evidence/counted-reference-index-certificates.json

counted-source-review-audit:
	$(PYTHON) -m jplaw.counted_source_review --verify \
		--index-report evidence/counted-reference-index.json \
		--output evidence/counted-reference-source-review.json \
		--lean-output evidence/cases/CountedSourceReviewCertificates.lean \
		--proof-manifest evidence/counted-reference-source-review-certificates.json

counted-supplement-audit:
	$(PYTHON) -m jplaw.counted_supplement --verify \
		--output evidence/counted-supplement.json --rows data/counted-supplement.jsonl
	$(MAKE) counted-supplement-publication-audit

counted-supplement-publication-audit:
	$(PYTHON) -m jplaw.counted_supplement_publication --verify \
		--output evidence/counted-supplement-publication.json
	$(PYTHON) -m jplaw.counted_supplement_1962 --verify \
		--output evidence/counted-supplement-1962.json \
		--lean-output evidence/cases/CountedSupplement1962Certificates.lean \
		--proof-manifest evidence/counted-supplement-1962-certificates.json
	$(PYTHON) -m jplaw.counted_supplement_article_publication --verify \
		--output evidence/counted-supplement-article-publication.json \
		--rows data/counted-supplement-article-publication.jsonl \
		--lean-output evidence/cases/CountedSupplementArticlePublications.lean \
		--proof-manifest evidence/counted-supplement-article-publication-certificates.json
	$(PYTHON) -m jplaw.counted_supplement_paragraph_publication --verify \
		--output evidence/counted-supplement-paragraph-publication.json \
		--rows data/counted-supplement-paragraph-publication.jsonl \
		--lean-output evidence/cases/CountedSupplementParagraphPublications.lean \
		--proof-manifest evidence/counted-supplement-paragraph-publication-certificates.json
	$(PYTHON) -m jplaw.local_tax_substitution_table --verify \
		--output evidence/local-tax-substitution-table.json \
		--rows data/local-tax-substitution-table.jsonl \
		--lean-output evidence/cases/LocalTaxSubstitutionTableCertificates.lean \
		--proof-manifest evidence/local-tax-substitution-table-certificates.json
	$(PYTHON) -m jplaw.counted_supplement_unnumbered_nuclear --verify \
		--output evidence/counted-supplement-unnumbered-nuclear.json \
		--lean-output evidence/cases/CountedSupplementUnnumberedNuclear.lean \
		--proof-manifest evidence/counted-supplement-unnumbered-nuclear-certificates.json
	$(PYTHON) -m jplaw.counted_supplement_coverage --verify \
		--publication evidence/counted-supplement-publication.json \
		--publication evidence/counted-supplement-1962.json \
		--publication evidence/counted-supplement-article-publication.json \
		--publication evidence/counted-supplement-paragraph-publication.json \
		--publication evidence/counted-supplement-unnumbered-nuclear.json \
		--context-review evidence/local-tax-substitution-table.json \
		--publication-rows data/counted-supplement-article-publication.jsonl \
		--publication-rows data/counted-supplement-paragraph-publication.jsonl \
		--publication-rows data/local-tax-substitution-table.jsonl \
		--output evidence/counted-supplement-publication-coverage.json
	$(PYTHON) -m jplaw.supplement_window_crosscheck --verify --compare
	$(PYTHON) -m jplaw.supplement_salary_amendment_replay --verify \
		--output evidence/supplement-salary-amendment-replay.json
	$(PYTHON) -m jplaw.supplement_salary_renumbering --verify

adult-guardianship-phased-audit:
	$(PYTHON) -m jplaw.adult_guardianship_phased --verify \
		--report evidence/adult-guardianship-phased.json \
		--lean-output evidence/cases/AdultGuardianshipPhasedCertificates.lean \
		--manifest evidence/adult-guardianship-phased-certificates.json

counted-meti-ordinances-audit:
	$(PYTHON) -m jplaw.counted_meti_ordinances --verify

water-meter-history-audit:
	$(PYTHON) -m jplaw.water_meter_history --verify

numbered-appendix-audit:
	$(PYTHON) -m jplaw.numbered_appendix --verify \
		--report evidence/numbered-appendix-references.json --rows data/numbered-appendix-references.jsonl
	$(PYTHON) -m jplaw.numbered_appendix_review --verify \
		--report evidence/numbered-appendix-references.json --rows data/numbered-appendix-references.jsonl \
		--output evidence/numbered-appendix-source-review.json

appendix-row-audit: numbered-appendix-audit
	$(PYTHON) -m jplaw.appendix_row_references --verify

appendix-column-audit:
	$(PYTHON) -m jplaw.appendix_column_references --verify

permission-prohibition-diagnostic-audit:
	$(PYTHON) -m jplaw.permission_prohibition_diagnostic --verify
	$(PYTHON) -m jplaw.permission_prohibition_annotations

permission-prohibition-menu-pilot-audit:
	$(PYTHON) -m jplaw.permission_prohibition_menu_pilot score --verify \
		--annotations research/permission-prohibition-diagnostic-annotations.json

permission-prohibition-menu-reach-audit:
	$(PYTHON) -m jplaw.permission_prohibition_menu_reach score --verify \
		--annotations research/permission-prohibition-diagnostic-annotations.json

ir-fee-cell-audit:
	$(PYTHON) -m jplaw.ir_fee_cell_references --verify

okinawa-hotel-appendix-audit:
	$(PYTHON) -m jplaw.okinawa_hotel_appendix --verify \
		--index-report evidence/numbered-appendix-references.json \
		--output evidence/okinawa-hotel-appendix.json \
		--lean-output evidence/cases/OkinawaHotelAppendixCertificates.lean \
		--proof-manifest evidence/okinawa-hotel-appendix-certificates.json

semantic-relation-audit:
	lake build
	$(PYTHON) -m jplaw.same_article_opposition --verify \
		--report evidence/same-article-opposition.json \
		--lean-output evidence/cases/SameArticleOppositionCertificates.lean \
		--manifest evidence/same-article-opposition-certificates.json
	$(PYTHON) -m jplaw.opposition_sample --verify
	$(PYTHON) -m jplaw.opposition_aviation_procedure --verify
	$(PYTHON) -m jplaw.sprinkler_temperature --verify \
		--report evidence/sprinkler-temperature.json \
		--lean-output evidence/cases/SprinklerTemperatureCertificates.lean \
		--manifest evidence/sprinkler-temperature-certificates.json
	$(PYTHON) -m jplaw.sprinkler_publication --verify --report evidence/sprinkler-publication.json
	$(PYTHON) -m jplaw.temperature_schedule_census --verify --report evidence/temperature-schedule-census.json

local-citation-pilot-audit:
	$(PYTHON) -m jplaw.local_citation_triage --verify --per-stratum 3 \
		--sample evidence/citation-probability-sample.json \
		--annotations evidence/citation-probability-annotations.json \
		--baseline evidence/citation-probability-evaluation.json \
		--cache evidence/local-citation-pilot-attempts.json \
		--output evidence/local-citation-pilot-evaluation.json

local-opposition-pilot-audit:
	$(PYTHON) -m jplaw.local_opposition_triage --verify \
		--cache evidence/local-opposition-pilot-attempts.json \
		--output evidence/local-opposition-pilot-evaluation.json

addressed-opposition-pilot-audit:
	$(PYTHON) -m jplaw.addressed_opposition_sample --verify
	$(PYTHON) -m jplaw.opposition_address_annotations
	$(PYTHON) -m jplaw.addressed_opposition score --verify --labels research/opposition-address-heldout-annotations.json

real-property-audit:
	lake build
	$(PYTHON) -m jplaw.dated_enactment --verify \
		--review research/real-property-enactment-replay.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-real-property-replay.json \
		--lean-output evidence/cases/RealPropertyAmendmentCertificates.lean \
		--proof-manifest evidence/historical-real-property-certificates.json

civil-rehabilitation-audit:
	lake build
	$(PYTHON) -m jplaw.replacement_baseline --verify \
		--review research/civil-rehabilitation-insertion.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-civil-rehabilitation-replay.json \
		--lean-output evidence/cases/CivilRehabilitationCertificates.lean \
		--proof-manifest evidence/historical-civil-rehabilitation-certificates.json

house-legacy-audit:
	$(PYTHON) -m jplaw.house_legacy_audit --verify \
		--inventory evidence/historical-enactment-inventory.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--law 138AC0000000052 --before 2006-12-15 --title-pattern '[担擔]保[付附]社債信託法' \
		--output evidence/historical-house-legacy-audit.json

secured-bonds-inventory:
	$(PYTHON) -m jplaw.amendment_inventory --verify \
		--review research/secured-bonds-replacement.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-secured-bonds-inventory.json

secured-bonds-audit: secured-bonds-inventory
	lake build
	$(PYTHON) -m jplaw.article_replacement --verify \
		--review research/secured-bonds-replacement.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--legacy-report evidence/historical-house-legacy-audit.json \
		--predecessor-review research/secured-bonds-predecessors.json \
		--output evidence/historical-secured-bonds-comparison.json \
		--lean-output evidence/cases/SecuredBondsReplacementCertificates.lean \
		--proof-manifest evidence/historical-secured-bonds-certificates.json

company-act-audit:
	lake build
	$(PYTHON) -m jplaw.historical_stability --verify \
		--review research/company-act-stability.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-company-act-replay.json \
		--lean-output evidence/cases/CompanyActHistoricalCertificates.lean \
		--proof-manifest evidence/historical-company-act-certificates.json

bond-administration-audit: company-act-audit secured-bonds-audit
	$(PYTHON) -m jplaw.bond_administration --verify \
		--company evidence/historical-company-act-replay.json \
		--secured evidence/historical-secured-bonds-comparison.json \
		--output evidence/bond-administration-applicability.json \
		--lean-output evidence/cases/BondAdministrationCertificates.lean \
		--proof-manifest evidence/bond-administration-certificates.json

bond-delegation-audit:
	lake build
	$(PYTHON) -m jplaw.delegated_bond_exception --verify \
		--review research/bond-delegation.json \
		--output evidence/bond-delegation-applicability.json \
		--lean-output evidence/cases/BondDelegationCertificates.lean \
		--proof-manifest evidence/bond-delegation-certificates.json

digital-procedures-audit:
	lake build
	$(PYTHON) -m jplaw.historical_stability --verify \
		--review research/digital-procedures-stability.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-digital-procedures-replay.json \
		--lean-output evidence/cases/DigitalProceduresHistoricalCertificates.lean \
		--proof-manifest evidence/historical-digital-procedures-certificates.json

electronic-filing-fee-audit: digital-procedures-audit
	$(PYTHON) -m jplaw.electronic_filing_fees --verify \
		--historical evidence/historical-digital-procedures-replay.json \
		--output evidence/electronic-filing-fees.json \
		--lean-output evidence/cases/ElectronicFilingFeeCertificates.lean \
		--proof-manifest evidence/electronic-filing-fee-certificates.json

historical-recovery-status:
	$(PYTHON) -m jplaw.historical_recovery_status --verify --output evidence/historical-recovery-status.json

railway-history-audit:
	lake build
	$(PYTHON) -m jplaw.article_text_history --verify \
		--review research/railway-history.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-railway-replay.json \
		--lean-output evidence/cases/RailwayHistoricalCertificates.lean \
		--proof-manifest evidence/historical-railway-certificates.json

railway-permission-audit: railway-history-audit
	$(PYTHON) -m jplaw.railway_permission_transition --verify \
		--historical evidence/historical-railway-replay.json \
		--output evidence/railway-permission-transition.json \
		--lean-output evidence/cases/RailwayPermissionTransitionCertificates.lean \
		--proof-manifest evidence/railway-permission-transition-certificates.json

civil-modernization-audit:
	lake build
	$(PYTHON) -m jplaw.whole_article_replacement --verify \
		--review research/civil-modernization-history.json \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--output evidence/historical-civil-modernization-replay.json \
		--lean-output evidence/cases/CivilModernizationHistoricalCertificates.lean \
		--proof-manifest evidence/historical-civil-modernization-certificates.json

civil-mortgage-priority-audit: civil-modernization-audit
	$(PYTHON) -m jplaw.civil_mortgage_priority --verify \
		--historical evidence/historical-civil-modernization-replay.json \
		--output evidence/civil-mortgage-priority.json \
		--lean-output evidence/cases/CivilMortgagePriorityCertificates.lean \
		--proof-manifest evidence/civil-mortgage-priority-certificates.json

local-government-history-audit:
	$(PYTHON) -m jplaw.local_government_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--bridges evidence/historical-earliest-edition-bridges.json \
		--output evidence/local-government-history.json

municipal-designation-audit: local-government-history-audit
	lake build
	$(PYTHON) -m jplaw.municipal_designation --verify \
		--historical evidence/local-government-history.json \
		--output evidence/municipal-designation.json \
		--lean-output evidence/cases/MunicipalDesignationCertificates.lean \
		--proof-manifest evidence/municipal-designation-certificates.json

local-government-transition-audit: local-government-history-audit
	lake build
	$(PYTHON) -m jplaw.local_government_transition --verify \
		--historical evidence/local-government-history.json \
		--review research/local-government-transition.json \
		--output evidence/local-government-transition.json \
		--lean-output evidence/cases/LocalGovernmentTransitionCertificates.lean \
		--proof-manifest evidence/local-government-transition-certificates.json

local-government-commencement-audit: local-government-transition-audit
	$(PYTHON) -m jplaw.local_government_commencement --verify \
		--historical evidence/local-government-history.json \
		--transitions evidence/local-government-transition.json \
		--review research/local-government-commencement.json \
		--output evidence/local-government-commencement.json \
		--lean-output evidence/cases/LocalGovernmentCommencementCertificates.lean \
		--proof-manifest evidence/local-government-commencement-certificates.json

local-government-definition-audit: local-government-history-audit
	lake build
	$(PYTHON) -m jplaw.local_government_definition --verify \
		--historical evidence/local-government-history.json \
		--review research/local-government-definition.json \
		--output evidence/local-government-definition.json \
		--lean-output evidence/cases/LocalGovernmentDefinitionCertificates.lean \
		--proof-manifest evidence/local-government-definition-certificates.json

local-government-preinaugural-audit: local-government-commencement-audit local-government-definition-audit
	$(PYTHON) -m jplaw.pre_inaugural_history --verify \
		--historical evidence/local-government-history.json \
		--commencement evidence/local-government-commencement.json \
		--definition evidence/local-government-definition.json \
		--review research/local-government-preinaugural.json \
		--output evidence/local-government-preinaugural.json \
		--lean-output evidence/cases/PreInauguralHistoryCertificates.lean \
		--proof-manifest evidence/local-government-preinaugural-certificates.json

local-government-early-commencement-audit: local-government-preinaugural-audit
	$(PYTHON) -m jplaw.early_commencement --verify \
		--historical evidence/local-government-history.json \
		--earlier evidence/local-government-preinaugural.json \
		--review research/local-government-early-commencement.json \
		--output evidence/local-government-early-commencement.json \
		--lean-output evidence/cases/EarlyCommencementCertificates.lean \
		--proof-manifest evidence/local-government-early-commencement-certificates.json

local-government-amendment-calendar-audit: local-government-early-commencement-audit
	$(PYTHON) -m jplaw.amendment_calendar --verify \
		--historical evidence/local-government-history.json \
		--earlier evidence/local-government-early-commencement.json \
		--review research/local-government-amendment-calendar.json \
		--output evidence/local-government-amendment-calendar.json \
		--lean-output evidence/cases/AmendmentCalendarCertificates.lean \
		--proof-manifest evidence/local-government-amendment-calendar-certificates.json

local-government-linked-commencement-audit: local-government-amendment-calendar-audit
	$(PYTHON) -m jplaw.linked_commencement --verify \
		--historical evidence/local-government-history.json \
		--earlier evidence/local-government-early-commencement.json \
		--previous evidence/local-government-amendment-calendar.json \
		--review research/local-government-linked-commencement.json \
		--output evidence/local-government-linked-commencement.json \
		--lean-output evidence/cases/LinkedCommencementCertificates.lean \
		--proof-manifest evidence/local-government-linked-commencement-certificates.json

local-government-phased-amendment-audit: local-government-linked-commencement-audit
	$(PYTHON) -m jplaw.phased_amendment --verify \
		--historical evidence/local-government-history.json \
		--previous evidence/local-government-linked-commencement.json \
		--review research/local-government-phased-amendment.json \
		--output evidence/local-government-phased-amendment.json \
		--lean-output evidence/cases/PhasedAmendmentCertificates.lean \
		--proof-manifest evidence/local-government-phased-amendment-certificates.json

local-government-facility-text-audit: local-government-phased-amendment-audit
	$(PYTHON) -m jplaw.facility_text --verify \
		--historical evidence/local-government-history.json \
		--phases evidence/local-government-phased-amendment.json \
		--review research/local-government-facility-text.json \
		--output evidence/local-government-facility-text.json \
		--lean-output evidence/cases/FacilityTextCertificates.lean \
		--proof-manifest evidence/local-government-facility-text-certificates.json

local-government-archived-text-audit: local-government-definition-audit local-government-transition-audit
	$(PYTHON) -m jplaw.local_government_archived_text --verify \
		--history evidence/local-government-history.json \
		--definition evidence/local-government-definition.json \
		--transitions evidence/local-government-transition.json \
		--review research/local-government-archived-text.json \
		--output evidence/local-government-archived-text.json \
		--lean-output evidence/cases/LocalGovernmentArchivedTextCertificates.lean \
		--proof-manifest evidence/local-government-archived-text-certificates.json

legacy-citation-comparison-audit:
	$(PYTHON) -m jplaw.legacy_citation_comparison --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--review research/legacy-citation-comparison.json \
		--output evidence/legacy-citation-comparison.json \
		--lean-output evidence/cases/LegacyCitationComparisonCertificates.lean \
		--proof-manifest evidence/legacy-citation-comparison-certificates.json

legacy-civil-preservation-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.legacy_civil_preservation --verify \
		--captures evidence/legacy-citation-comparison.json \
		--review research/legacy-civil-preservation.json \
		--output evidence/historical-civil-preservation-html-replay.json \
		--lean-output evidence/cases/CivilPreservationLegacyCertificates.lean \
		--proof-manifest evidence/historical-civil-preservation-html-certificates.json

shared-legacy-commencement-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.shared_legacy_commencement --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/shared-legacy-commencement.json \
		--output evidence/shared-legacy-commencement.json \
		--lean-output evidence/cases/SharedLegacyCommencementCertificates.lean \
		--proof-manifest evidence/shared-legacy-commencement-certificates.json

legacy-stable-article-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.legacy_stable_article --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/legacy-stable-article.json \
		--output evidence/historical-administrative-organization-html-stability.json \
		--lean-output evidence/cases/LegacyStableArticleCertificates.lean \
		--proof-manifest evidence/legacy-stable-article-certificates.json

penal-provision-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.penal_provision_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/penal-provision-history.json \
		--output evidence/historical-penal-provision-replay.json \
		--lean-output evidence/cases/PenalProvisionHistoryCertificates.lean \
		--proof-manifest evidence/historical-penal-provision-certificates.json

penal-article-two-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.penal_article_two_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/penal-article-two-history.json \
		--output evidence/historical-penal-article-two-stability.json \
		--lean-output evidence/cases/PenalArticleTwoHistoryCertificates.lean \
		--proof-manifest evidence/historical-penal-article-two-certificates.json

trademark-commencement-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.trademark_commencement_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/trademark-commencement-history.json \
		--output evidence/historical-trademark-commencement-stability.json \
		--lean-output evidence/cases/TrademarkCommencementHistoryCertificates.lean \
		--proof-manifest evidence/historical-trademark-commencement-certificates.json

civil-execution-deposit-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.civil_execution_deposit_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/civil-execution-deposit-history.json \
		--output evidence/historical-civil-execution-deposit-replay.json \
		--lean-output evidence/cases/CivilExecutionDepositHistoryCertificates.lean \
		--proof-manifest evidence/historical-civil-execution-deposit-certificates.json

civil-execution-registration-history-audit: civil-execution-deposit-history-audit
	$(PYTHON) -m jplaw.civil_execution_registration_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--deposit-replay evidence/historical-civil-execution-deposit-replay.json \
		--review research/civil-execution-registration-history.json \
		--output evidence/historical-civil-execution-registration-stability.json \
		--lean-output evidence/cases/CivilExecutionRegistrationHistoryCertificates.lean \
		--proof-manifest evidence/historical-civil-execution-registration-certificates.json

may-2015-historical-cohort-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.may_2015_historical_cohort --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--shared-review research/shared-legacy-commencement.json \
		--review research/may-2015-historical-cohort.json \
		--output evidence/historical-may-2015-cohort.json \
		--lean-output evidence/cases/May2015HistoricalCohortCertificates.lean \
		--proof-manifest evidence/historical-may-2015-cohort-certificates.json

december-2014-historical-cohort-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.december_2014_historical_cohort --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--shared-review research/shared-legacy-commencement.json \
		--review research/december-2014-historical-cohort.json \
		--output evidence/historical-december-2014-cohort.json \
		--lean-output evidence/cases/December2014HistoricalCohortCertificates.lean \
		--proof-manifest evidence/historical-december-2014-cohort-certificates.json

october-2012-historical-cohort-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.october_2012_historical_cohort --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--shared-review research/shared-legacy-commencement.json \
		--review research/october-2012-historical-cohort.json \
		--output evidence/historical-october-2012-cohort.json \
		--lean-output evidence/cases/October2012HistoricalCohortCertificates.lean \
		--proof-manifest evidence/historical-october-2012-cohort-certificates.json

factory-jurisdiction-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.factory_jurisdiction_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--earlier-review research/civil-execution-registration-history.json \
		--review research/factory-jurisdiction-history.json \
		--output evidence/historical-factory-jurisdiction-stability.json \
		--lean-output evidence/cases/FactoryJurisdictionHistoryCertificates.lean \
		--proof-manifest evidence/historical-factory-jurisdiction-certificates.json

consumption-customs-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.consumption_customs_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/consumption-customs-history.json \
		--output evidence/historical-consumption-customs-stability.json \
		--lean-output evidence/cases/ConsumptionCustomsHistoryCertificates.lean \
		--proof-manifest evidence/historical-consumption-customs-certificates.json

bond-transfer-history-audit: legacy-citation-comparison-audit
	lake build
	$(PYTHON) -m jplaw.bond_transfer_history --verify \
		--ndl-report evidence/historical-ndl-index-gaps.json \
		--captures evidence/legacy-citation-comparison.json \
		--review research/bond-transfer-history.json \
		--output evidence/historical-bond-transfer-replay.json \
		--lean-output evidence/cases/BondTransferHistoryCertificates.lean \
		--proof-manifest evidence/historical-bond-transfer-certificates.json

report:
	$(PYTHON) -m jplaw.changes
	$(PYTHON) -m jplaw.report

run:
	$(MAKE) acquire index analyze proof audit report
