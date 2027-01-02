"""Shared fixtures: a facts table built by the real dbt project, for the ask tests."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from ai.canada_style.build import PROJECT_DIR, Paths, start_run, transform
from ai.canada_style.export_visuals import BLOCK_SHAPES_NAME
from ai.canada_style.fetch import TABLES

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def facts(tmp_path_factory) -> Paths:
    """Canada's five men's matches, all of Paris 2024 and the eight goals."""
    folder = tmp_path_factory.mktemp("facts")
    paths = replace(
        Paths(),
        raw_dir=folder / "raw",
        database=folder / "canada.duckdb",
        target_dir=folder / "target",
        logs_dir=folder / "logs",
        output_dir=folder / "output",
    )
    paths.raw_dir.mkdir()
    paths.output_dir.mkdir()
    for table in TABLES:
        shutil.copy(FIXTURES / f"{table}.csv", paths.raw_dir)
    transform(paths, start_run(paths), ("tag:release", "tag:full_data"))
    shutil.copy(PROJECT_DIR / "output" / BLOCK_SHAPES_NAME, paths.output_dir)
    return paths
