# Handbook assistant

A permission-aware question-answering assistant over [GitLab's public handbook](https://handbook.gitlab.com/). Every answer cites its sources. Each user only gets answers built from documents their role is allowed to see.

> **The access tiers are simulated.** The GitLab handbook is fully public. This project assigns departments to access levels (People, Finance and Legal are restricted) to demonstrate access control in a RAG system.

## Run it

```bash
cp .env.example .env            # add your OpenAI key and pick an LLM model
docker compose up -d            # Postgres 18 + pgvector
uv sync
uv run db-migrate               # create the schema
./scripts/fetch_handbook.sh     # sparse clone of the week 9 corpus, pinned to one commit
```

### Database commands

| Command | What it does |
| --- | --- |
| `uv run db-generate "add x"` | Autogenerate a migration from model changes in `src/clearance/db.py` |
| `uv run db-migrate` | Apply all pending migrations |
| `uv run db-rollback` | Undo the last migration |
| `uv run db-status` | Show the current revision |
| `uv run db-check` | Fail if the models and the database have drifted |

Read every generated migration before running it. Autogenerate misses some things, like extensions.

## Status

Week 9 baseline in progress. See [PLAN.md](PLAN.md).

## Results

| Strategy | hit@5 (20 questions) |
| --- | --- |
| `fixed` (512 tokens, 64 overlap) | TBD |
| `heading` (heading-aware with breadcrumb prefix) | TBD |
