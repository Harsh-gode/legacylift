.PHONY: install migrate serve dashboard mcp test lint cross-check docker clean

install:
	pip install -r requirements-dev.txt
	cd dashboard && npm install

# run the multi-agent migration for every COBOL program in samples/
migrate:
	python -m legacylift migrate --all

serve:
	uvicorn legacylift.api:app --port 8100

dashboard:
	cd dashboard && npm run dev

mcp:
	python -m legacylift.mcp_server

test:
	pytest -q

lint:
	ruff check .
	cd dashboard && npm run lint

# needs GnuCOBOL: brew install gnucobol  /  sudo apt-get install gnucobol
cross-check:
	python scripts/cross_check_gnucobol.py

docker:
	docker compose up --build

clean:
	rm -f legacylift.db
