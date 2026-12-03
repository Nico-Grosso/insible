# Variables locales (non versionnées) : copier .env.example en .env si besoin
-include .env
export

PYTHON ?= python3

.PHONY: help doctor test-api env

help:
	@echo "make doctor    vérifie que le serveur Incus est joignable"
	@echo "make test-api  liste les instances via l'API REST"
	@echo "make env       crée .env à partir de .env.example"

doctor:
	@$(PYTHON) utils.py

test-api: doctor
	@$(PYTHON) test_api.py

env:
	@test -f .env && echo ".env existe déjà" || (cp .env.example .env && echo ".env créé, à adapter")
