-- {dim} is replaced with EMBED_DIM when the migration runs.
create extension if not exists vector;

create table documents (
  id          text primary key,             -- stable ID given by the source
  source      text not null,                -- folder | google_drive | your own
  title       text not null,
  path        text not null,                -- "Handbook / Leave policy.md"
  url         text not null default '',
  mime        text not null default '',
  modified_at timestamptz,
  version     text not null,                -- changes when the content changes: the only reason to load again
  card        text not null default '',     -- one or two sentences: what this document is, when to use it
  groups      text[] not null default '{}', -- who may read it; 'all' = everyone with an account
  rule        text not null default '',     -- which permission row decided that
  chars       integer not null default 0,
  loaded_at   timestamptz not null default now()
);
create index documents_groups on documents using gin (groups);
create index documents_path on documents (path text_pattern_ops);

create table passages (
  id        bigint generated always as identity primary key,
  doc_id    text not null references documents(id) on delete cascade,
  ord       integer not null,               -- passages do not overlap: joined in this order they give the document back
  kind      text not null,                  -- text | sheet | page | slide | talk
  section   text not null default '',       -- heading path, tab name, page, slide or minute
  header    text not null default '',       -- column names of a table, repeated on each of its passages
  body      text not null,
  words     tsvector not null default '',   -- see words.py; empty for the far end of very long tables
  embedding halfvec({dim}),                 -- null for the far end of very long tables: readable, not searchable
  unique (doc_id, ord)
);
create index passages_words on passages using gin (words);
create index passages_embedding on passages using hnsw (embedding halfvec_cosine_ops);

-- How many passages hold each word: rare words weigh more. Rebuilt after each load.
create table terms (term text primary key, docs integer not null);

-- Files that could not be read, so the next pass does not try them forever.
create table skipped (
  id text primary key, path text not null, version text not null, reason text not null,
  tries integer not null default 1, at timestamptz not null default now()
);

create table members (email text not null, grp text not null, primary key (email, grp));

create table tokens (
  hash text primary key,                    -- sha256; the token itself is shown once and never stored
  email text not null, label text not null default '', created_at timestamptz not null default now(), last_used_at timestamptz
);

-- Every question, for finding what to fix. `verdict` comes from the person who asked.
create table questions (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(), email text not null, channel text not null,
  question text not null, answer text not null default '', sources text[] not null default '{}',
  model text not null default '', seconds real not null default 0,
  input_tokens integer not null default 0, output_tokens integer not null default 0,
  unsupported text[] not null default '{}', verdict text not null default '', comment text not null default ''
);

create table state (key text primary key, value jsonb not null, at timestamptz not null default now());
