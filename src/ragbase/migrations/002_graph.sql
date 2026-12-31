-- Graph RAG, filled only with GRAPH=on. Every row belongs to a document, so a reader sees only what comes from documents
-- they may read, and a deleted document takes its knowledge along.
alter table documents add column graphed boolean not null default false;

create table entities (
  doc_id text not null references documents(id) on delete cascade,
  key    text not null,                     -- the name without accents and case: how the same thing in two documents meets
  name   text not null,
  kind   text not null default '',
  primary key (doc_id, key)
);
create index entities_key on entities (key);

create table relations (
  doc_id text not null references documents(id) on delete cascade,
  a      text not null,                     -- keys of entities
  b      text not null,
  fact   text not null                      -- one sentence naming both
);
create index relations_a on relations (a);
create index relations_b on relations (b);
create index relations_doc on relations (doc_id);
