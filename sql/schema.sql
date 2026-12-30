CREATE EXTENSION IF NOT EXISTS vector;

-- One row is one version of a document.
CREATE TABLE IF NOT EXISTS documents (
    doc_id         text PRIMARY KEY,
    title          text NOT NULL,
    publisher      text NOT NULL,
    source_url     text NOT NULL,
    sha256         text NOT NULL,
    effective_date date NOT NULL,
    -- Checked at the end of the transaction, so versions can be saved in any order.
    replaced_by    text REFERENCES documents (doc_id) DEFERRABLE INITIALLY DEFERRED
);

-- One row is one passage. A passage never crosses a page, so its citation is exact.
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id    text PRIMARY KEY,
    doc_id      text NOT NULL REFERENCES documents (doc_id) ON DELETE CASCADE,
    page        integer NOT NULL CHECK (page > 0),
    heading     text NOT NULL,
    text        text NOT NULL,
    embedding   vector(384) NOT NULL,
    -- The title, heading and text as word stems, for full-text search.
    search_text tsvector NOT NULL
);

CREATE INDEX IF NOT EXISTS chunks_doc_id ON chunks (doc_id);
CREATE INDEX IF NOT EXISTS chunks_search_text ON chunks USING gin (search_text);
-- There is no vector index on purpose: exact search is fast enough for a few thousand rows.

-- One row is one local request. The question itself is never stored.
CREATE TABLE IF NOT EXISTS question_log (
    request_id     uuid PRIMARY KEY,
    asked_at       timestamptz NOT NULL DEFAULT now(),
    status         text NOT NULL,
    refusal_reason text,
    chunk_ids      text[] NOT NULL,
    model          text,
    input_tokens   integer,
    output_tokens  integer,
    search_ms      integer,
    model_ms       integer
);
