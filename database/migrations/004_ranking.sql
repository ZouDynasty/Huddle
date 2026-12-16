begin;

create table if not exists ranking_runs (
  scoring_version text primary key,
  config          jsonb not null,
  anchors         jsonb not null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create table if not exists player_wikipedia (
  player_id        text primary key references players (player_id),
  wikipedia_title  text,
  wikidata_id      text,
  external_source  text,
  external_id      text,
  status           text not null check (status in ('verified', 'no_article', 'ambiguous', 'fetch_failed')),
  confidence       text not null,
  method           text not null,
  detail           jsonb not null default '{}'::jsonb,
  resolved_at      timestamptz not null default now()
);
create index if not exists player_wikipedia_status_idx on player_wikipedia (status);

create table if not exists wikipedia_pageview_months (
  wikipedia_title text not null,
  month_start     date not null,
  views           integer not null check (views >= 0),
  fetched_at      timestamptz not null default now(),
  primary key (wikipedia_title, month_start)
);

create table if not exists player_popularity (
  player_id              text not null references players (player_id),
  scoring_version        text not null references ranking_runs (scoring_version),
  wikipedia_title        text,
  wikidata_id            text,
  identity_status        text not null,
  identity_method        text not null,
  median_monthly_views   numeric,
  observed_months        integer,
  log_median             numeric,
  popularity_raw         numeric,
  popularity             numeric not null check (popularity >= 0 and popularity <= 1),
  quality                text not null check (quality in (
                           'verified', 'limited_history', 'no_article',
                           'ambiguous', 'fetch_failed', 'not_cached')),
  provisional            boolean not null,
  view_start             date,
  view_end               date,
  anchor_low             numeric,
  anchor_high            numeric,
  anchor_source          text not null,
  updated_at             timestamptz not null default now(),
  primary key (player_id, scoring_version)
);

create table if not exists question_rankings (
  question_id            text not null,
  player_id              text not null,
  scoring_version        text not null references ranking_runs (scoring_version),
  popularity             numeric not null check (popularity >= 0 and popularity <= 1),
  association            numeric not null check (association >= 0 and association <= 1),
  obviousness            numeric not null check (obviousness >= 0 and obviousness <= 1),
  rarity                 numeric not null check (rarity >= 0 and rarity <= 100),
  tier                   text not null check (tier in (
                           'touchdown', 'hail_mary', 'deep_shot', 'slant', 'checkdown')),
  yards                  integer not null check (yards >= 0),
  formula_obviousness    numeric not null check (formula_obviousness >= 0 and formula_obviousness <= 1),
  formula_rarity         numeric not null check (formula_rarity >= 0 and formula_rarity <= 100),
  formula_tier           text not null check (formula_tier in (
                           'hail_mary', 'deep_shot', 'slant', 'checkdown')),
  formula_yards          integer not null check (formula_yards >= 0),
  override_kind          text,
  llm_adjustment         jsonb,
  quality                text not null,
  provisional            boolean not null,
  median_monthly_views   numeric,
  evidence               text not null,
  metadata               jsonb not null default '{}'::jsonb,
  calculated_at          timestamptz not null default now(),
  primary key (question_id, player_id, scoring_version),
  foreign key (question_id, player_id) references question_answers (question_id, player_id)
);
create index if not exists question_rankings_question_idx
  on question_rankings (scoring_version, question_id);

create table if not exists ranking_overrides (
  question_id  text not null,
  player_id    text not null,
  kind         text not null check (kind = 'touchdown'),
  note         text,
  active       boolean not null default true,
  created_at   timestamptz not null default now(),
  primary key (question_id, player_id),
  foreign key (question_id, player_id) references question_answers (question_id, player_id)
);

create table if not exists ranking_adjustments (
  question_id     text not null,
  player_id       text not null,
  scoring_version text not null references ranking_runs (scoring_version),
  source          text not null check (source = 'llm'),
  obviousness     numeric,
  note            text,
  created_at      timestamptz not null default now(),
  primary key (question_id, player_id, scoring_version, source)
);

do $$
declare
  t text;
  r text;
begin
  foreach t in array array[
    'ranking_runs', 'player_wikipedia', 'wikipedia_pageview_months',
    'player_popularity', 'question_rankings', 'ranking_overrides', 'ranking_adjustments'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    foreach r in array array['anon', 'authenticated'] loop
      if exists (select 1 from pg_roles where rolname = r) then
        execute format('revoke all on table public.%I from %I', t, r);
      end if;
    end loop;
  end loop;
end $$;

commit;
