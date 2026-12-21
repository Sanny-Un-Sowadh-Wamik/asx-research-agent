.PHONY: setup fetch eval figures readme lint typecheck test check demo serve
PY=uv run python

setup:
	uv sync

fetch:  ## cache the Endeavour IR PDFs (polite, robots-checked); never touches asx.com.au
	$(PY) scripts/fetch_docs.py

eval:  ## needs the cached PDFs; rewrites results/eval.json
	PYTHONPATH=src $(PY) eval/make_tasks.py && PYTHONPATH=src $(PY) eval/run_eval.py && PYTHONPATH=src $(PY) scripts/make_figures.py && $(PY) scripts/render_readme.py

readme:
	$(PY) scripts/render_readme.py

lint:
	uv run ruff format --check . && uv run ruff check .

typecheck:
	PYTHONPATH=src uv run mypy src

test:
	uv run pytest -q

check: lint typecheck test

demo:
	PYTHONPATH=src $(PY) -m asxagent.cli "How did Endeavour Group's Hotels business perform in F26?" --trace data/traces/demo.jsonl

serve:
	PYTHONPATH=src uv run uvicorn asxagent.server:app --port 8005
