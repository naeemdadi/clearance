CREATE EXTENSION IF NOT EXISTS vector;

-- Access lives on the document, not on each chunk. Changing a page's
-- access is one UPDATE here, with no re-embedding.
CREATE TABLE documents (
    id            bigserial PRIMARY KEY,
    source_type   text NOT NULL CHECK (source_type IN ('handbook', 'pdf')),
    department    text NOT NULL,
    access_level  text NOT NULL CHECK (access_level IN ('all', 'people', 'finance', 'legal')),
    title         text NOT NULL,
    source_url    text NOT NULL UNIQUE,
    repo_path     text NOT NULL,
    content_hash  text NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now()
);

-- Both chunking strategies live side by side so they can be compared
-- on the same questions without re-ingesting.
CREATE TABLE chunks (
    id            bigserial PRIMARY KEY,
    document_id   bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    strategy      text NOT NULL,
    chunk_index   int NOT NULL,
    heading_path  text,
    page          int,
    content       text NOT NULL,
    token_count   int NOT NULL,
    embedding     vector(1536) NOT NULL,
    UNIQUE (document_id, strategy, chunk_index)
);

CREATE INDEX chunks_document_id_idx ON chunks (document_id);
CREATE INDEX documents_access_level_idx ON documents (access_level);

-- One partial HNSW index per strategy so a query for one strategy never
-- scans the other's vectors.
CREATE INDEX chunks_fixed_embedding_idx ON chunks
    USING hnsw (embedding vector_cosine_ops) WHERE strategy = 'fixed';
CREATE INDEX chunks_heading_embedding_idx ON chunks
    USING hnsw (embedding vector_cosine_ops) WHERE strategy = 'heading';
