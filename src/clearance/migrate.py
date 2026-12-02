"""Drizzle-style shortcuts over the Alembic CLI, exposed as `uv run db-*` scripts."""

import sys

from alembic.config import main as alembic


def generate() -> None:
    if len(sys.argv) != 2:
        sys.exit('usage: uv run db-generate "describe the change"')
    alembic(["revision", "--autogenerate", "-m", sys.argv[1]])


def migrate() -> None:
    alembic(["upgrade", "head"])


def rollback() -> None:
    alembic(["downgrade", "-1"])


def status() -> None:
    alembic(["current", "--verbose"])


def check() -> None:
    alembic(["check"])
