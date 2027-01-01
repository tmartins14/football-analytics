# Commands for the Canada project. Details: ai/canada_style/README.md
.PHONY: canada canada-paris canada-moments canada-answers canada-test canada-verify canada-docs

canada: ## Fetch the CSVs, build and test the facts table, write the manifest
	uv run python -m ai.canada_style.build

canada-paris: ## Fetch and read FIFA's Paris 2024 reports, rebuild, print Canada's ranks
	uv run python -m ai.canada_style.fetch_paris

canada-moments: ## Find the key moment before each Canada goal, rebuild, write moments.json
	uv run python -m ai.canada_style.moments.key_moment

canada-answers: ## Answer the questions with Claude, under the daily cap. DRY_RUN=1 only prints the estimate
	uv run python -m ai.canada_style.ask.evaluate $(if $(filter-out 0,$(DRY_RUN)),--dry-run)

canada-test: ## Run the project's unit tests on the fixtures (no network)
	uv run pytest -q -m "not integration" tests/canada_style

canada-verify: ## Compare the facts table with FIFA's PDFs (run `make canada` first)
	uv run python -m ai.canada_style.verify_fifa

canada-docs: ## Build the dbt docs site, including the lineage graph
	uv run python -m ai.canada_style.build --docs
