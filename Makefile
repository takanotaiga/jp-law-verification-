PYTHON ?= python3
ASOF ?= 2026-12-08

.PHONY: check acquire index analyze proof audit report run
check:
	lake build
	lake env lean -t 0 tests/Model.lean
	lake env lean -t 0 tests/CivilTransition.lean
	lake env lean -t 0 tests/CivilEstateRole.lean
	$(PYTHON) -m unittest discover -s tests -v

acquire:
	$(PYTHON) -m jplaw.source --asof $(ASOF)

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

report:
	$(PYTHON) -m jplaw.changes
	$(PYTHON) -m jplaw.report

run:
	$(MAKE) acquire index analyze proof audit report
