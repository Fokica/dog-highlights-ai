create extension if not exists pgcrypto;

create table if not exists public.analyses (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  filename text not null,
  prompt text,
  duration_seconds numeric,
  segments jsonb not null default '[]'::jsonb,
  captions jsonb not null default '[]'::jsonb,
  story text,
  insights jsonb not null default '{}'::jsonb,
  mode text not null default 'mock_llm'
);

alter table public.analyses enable row level security;

-- MVP policy: allow inserts from the backend service role and public read for quick testing.
-- Tighten this later with auth.uid()-based ownership.
create policy if not exists "public read analyses"
on public.analyses
for select
using (true);

create policy if not exists "public insert analyses"
on public.analyses
for insert
with check (true);
