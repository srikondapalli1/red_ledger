.PHONY: setup contracts test verify-provider-a verify-provider-b verify-provider-c smoke api run-suite heldout-hash

UV ?= uv

setup:
	$(UV) sync --extra mongo

contracts:
	$(UV) run python scripts/contract_check.py

test:
	$(UV) run pytest

verify-provider-a:
	$(UV) run python scripts/verify_provider_a.py

verify-provider-b:
	@if [ -f verifier/verify_provider.py ]; then \
		$(UV) run python -m verifier.verify_provider; \
	else \
		echo "verify-provider-b: verifier not implemented yet"; \
	fi

verify-provider-c:
	@if [ -f web/package.json ]; then \
		npm --prefix web run verify-provider-c; \
	else \
		echo "verify-provider-c: web/ not present yet, skipping"; \
	fi

smoke:
	$(UV) run pytest -k smoke

api:
	$(UV) run uvicorn engine.api:app --host 127.0.0.1 --port 8000

run-suite:
	$(UV) run python -m engine.cli run-suite

heldout-hash:
	$(UV) run python scripts/contract_check.py --heldout-hash

# --- B targets ---
judge-nk:
	$(UV) run python -m sinks.judge_nk $(if $(SCORECARD),--scorecard "$(SCORECARD)",)

audit-run:
	$(UV) run python -m verifier.audit_run $(RUN)

test-b:
	$(UV) run pytest -q verifier enrichment sinks

# --- C targets ---
