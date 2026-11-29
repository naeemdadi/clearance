# Handbook assistant

A permission-aware question-answering assistant over [GitLab's public handbook](https://handbook.gitlab.com/). Every answer cites its sources. Each user only gets answers built from documents their role is allowed to see.

> **The access tiers are simulated.** The GitLab handbook is fully public. This project assigns departments to access levels (People, Finance and Legal are restricted) to demonstrate access control in a RAG system.

## Run it

```bash
cp .env.example .env            # add your OpenAI key and pick an LLM model
docker compose up -d            # Postgres 18 + pgvector, schema applied on first start
./scripts/fetch_handbook.sh     # sparse clone of the week 9 corpus, pinned to one commit
uv sync
```

## Status

Week 9 baseline in progress. See [PLAN.md](PLAN.md).

## Results

| Strategy | hit@5 (20 questions) |
| --- | --- |
| `fixed` (512 tokens, 64 overlap) | TBD |
| `heading` (heading-aware with breadcrumb prefix) | TBD |
