.PHONY: help install install-dev run run-prod test lint format check coverage schedule docker-build clean

PYTHON ?= python
PORT ?= 5000

help:
	@echo "Targets:"
	@echo "  install       Install runtime dependencies"
	@echo "  install-dev   Install runtime and development dependencies"
	@echo "  run           Start the development server"
	@echo "  run-prod      Start the production server (gunicorn)"
	@echo "  test          Run the test suite"
	@echo "  coverage      Run tests with a coverage report"
	@echo "  lint          Run flake8 and black --check"
	@echo "  format        Auto-format with black"
	@echo "  check         lint + test (what CI runs)"
	@echo "  schedule      Run the deadline-notification job once"
	@echo "  docker-build  Build the container image"
	@echo "  clean         Remove caches and coverage output"

install:
	$(PYTHON) -m pip install -r requirements.txt

install-dev:
	$(PYTHON) -m pip install -r requirements-dev.txt

run:
	FLASK_DEBUG=1 $(PYTHON) app.py

run-prod:
	gunicorn --bind 0.0.0.0:$(PORT) --workers 1 --threads 4 wsgi:app

test:
	$(PYTHON) -m pytest

coverage:
	$(PYTHON) -m coverage run -m pytest
	$(PYTHON) -m coverage report

lint:
	$(PYTHON) -m flake8 app config.py app.py wsgi.py scripts tests
	$(PYTHON) -m black --check app config.py app.py wsgi.py scripts tests

format:
	$(PYTHON) -m black app config.py app.py wsgi.py scripts tests

check: lint test

schedule:
	$(PYTHON) -m scripts.scheduler

docker-build:
	docker build -t exampro:latest .

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache htmlcov .coverage coverage.xml
