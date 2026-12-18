.PHONY: test test-golden run-ask

test:
	python3 -m pytest tests/ -v

test-golden:
	python3 -m pytest tests/test_golden_set.py -v

run-ask:
	./run.sh ask "стоит ли нанимать второго механика, если загрузка цеха 70 процентов"

audit:
	python3 audit_rules.py
	python3 -m pytest tests/ -q
