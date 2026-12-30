"""Integration tests use their own database, so they never touch ingested documents."""

import os
from collections.abc import Iterator

import psycopg
import pytest

from policy_assistant import store
from policy_assistant.settings import Settings

TEST_DATABASE = "policy_test"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = Settings().database_url
    try:
        admin = psycopg.connect(url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        if os.getenv("CI"):
            raise  # In CI a missing database is a failure, never a skip.
        pytest.skip("No database. Start it with: make db")
    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DATABASE}")
    return psycopg.conninfo.make_conninfo(url, dbname=TEST_DATABASE)


@pytest.fixture
def connection(test_database_url: str) -> Iterator[psycopg.Connection]:
    """Everything a test writes is undone afterwards."""
    with store.connect(test_database_url) as opened:
        yield opened
        opened.rollback()
