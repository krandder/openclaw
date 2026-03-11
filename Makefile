.PHONY: help install lint test test-all test-model-health-tracker clean

help:
	@echo "Available targets:"
	@echo "  make install            - Install dependencies"
	@echo "  make lint              - Run linting"
	@echo "  make test              - Run all tests"
	@echo "  make test-model-health-tracker - Run model_health_tracker.py integration tests"
	@echo "  make test-all          - Run all tests with coverage"
	@echo "  make clean             - Clean generated files"

install:
	pip3 install --user -q pytest pytest-cov 2>/dev/null || true

lint:
	python3 -m py_compile scripts/*.py scripts/tests/*.py
	@echo "Lint passed"

test:
	python3 -m pytest scripts/tests/ -v

test-model-health-tracker:
	python3 -m pytest scripts/tests/test_model_health_tracker.py -v

test-all:
	python3 -m pytest scripts/tests/ -v --cov=scripts --cov-report=term-missing

clean:
	find . -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name '.pytest_cache' -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name 'htmlcov' -exec rm -rf {} + 2>/dev/null || true
	find . -name '.coverage' -delete 2>/dev/null || true
