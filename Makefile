.PHONY: setup dev test lint security ingest evals build

setup:
	python tasks.py setup

dev:
	python tasks.py dev

test:
	python tasks.py test

lint:
	python tasks.py lint

security:
	python tasks.py security

ingest:
	python tasks.py ingest

evals:
	python tasks.py evals

build:
	python tasks.py build
