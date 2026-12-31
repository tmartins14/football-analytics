# Commands for the Canada project. Details: ai/canada_style/README.md
.PHONY: canada canada-test canada-verify canada-docs

canada: ## Fetch the CSVs, build and test the facts table, write the manifest
	uv run python -m ai.canada_style.build

canada-test: ## Run the project's unit tests on the fixtures (no network)
	uv run pytest -q tests/canada_style

canada-verify: ## Compare the facts table with FIFA's PDFs (run `make canada` first)
	uv run python -m ai.canada_style.verify_fifa

canada-docs: ## Build the dbt docs site, including the lineage graph
	uv run python -m ai.canada_style.build --docs
