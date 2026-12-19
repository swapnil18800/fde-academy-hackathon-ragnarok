-- Ingestion's tables in Supabase: `documents` and `chunks`, as docs/PLAN.md section 3.2 and the chunk contract (3.1) define them.
-- Run once in the Supabase SQL Editor. Safe to re-run. Review with INFRA-1 (app/store/schema.sql) before running.
--
-- It replaces the first draft of `chunks` (1536-dim vectors, `id`, `access`) and drops the nine claims tables:
-- PLAN rule 5 says the claims database is never copied to Supabase.

drop function if exists match_chunks(vector, text, int, text[], boolean);
drop table if exists structured_docs, ingest_meta;
drop table if exists customers, policies, garages, staff, claims, claim_items, surveys, payments, grievances;
drop table if exists chunks;

create extension if not exists vector;

create table if not exists documents (
  sha256 text primary key,
  file text not null,
  path text not null,
  doc_type text, status text, read_status text, method text,
  chunks int, notes jsonb default '[]'
);

create table chunks (
  chunk_id text primary key,
  sha256 text not null,
  file text not null,
  path text,
  locator text not null,
  text text not null,
  modality text, doc_type text, doc_subtype text,
  version text, doc_number text, issued_on date,
  effective_from date, effective_to date,
  status text not null,
  authority int,
  region text[] default '{}',
  cause text[] default '{}',
  insurer text,
  min_role text not null,
  claim_no text,
  refs text[] default '{}',
  supersedes text[] default '{}',
  ocr_confidence real,
  reader text, cite text, section text,
  flags text[] default '{}',
  retrievable boolean default true,
  embedding halfvec(384),
  fts tsvector generated always as (to_tsvector('english', coalesce(locator, '') || ' ' || text)) stored
);
create index if not exists chunks_fts on chunks using gin (fts);
create index if not exists chunks_sha on chunks (sha256);
create index if not exists chunks_claim on chunks (claim_no);
create index if not exists chunks_docnum on chunks (doc_number);

-- Row level security on, no policies: the publishable key reads nothing. SIU text lives here.
alter table documents enable row level security;
alter table chunks enable row level security;

grant usage on schema public to service_role;
grant all on documents, chunks to service_role;
