PYTHON ?= .venv/bin/python

.PHONY: install test run docker-up docker-down docker-logs evaluate

install:
	python3.12 -m venv .venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r agrofrugal/requirements.txt

test:
	$(PYTHON) -m pytest -q

run:
	DEMO_MODE=true FAQ_PATH=agrofrugal/data/faq_demo.json $(PYTHON) -m uvicorn agrofrugal.app:app --reload

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f agrofrugal redis prometheus

evaluate:
	$(PYTHON) agrofrugal/evaluate.py
