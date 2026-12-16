begin;

create table if not exists question_templates (
  template_id      text primary key,
  question_type    text not null check (question_type in (
                     'season', 'team_season', 'career', 'game', 'recent_game')),
  prompt_template  text not null,
  statistic        text not null,
  threshold        numeric not null,
  position_mode    text not null check (position_mode in (
                     'WR', 'QB', 'RB', 'rusher', 'defender', 'any')),
  expand_teams     boolean not null default false,
  season_type      text not null default 'REG' check (season_type in ('REG', 'POST')),
  recent_limit     integer,
  min_answers      integer not null default 5,
  coverage_note    text,
  enabled          boolean not null default true,
  notes            text,
  created_at       timestamptz not null default now(),
  check (question_type <> 'recent_game' or recent_limit is not null),
  check (recent_limit is null or recent_limit > 0),
  check (min_answers >= 1)
);

create table if not exists questions (
  question_id       text primary key,
  template_id       text not null references question_templates (template_id) on delete cascade,
  question_type     text not null check (question_type in (
                      'season', 'team_season', 'career', 'game', 'recent_game')),
  prompt            text not null,
  statistic         text not null,
  threshold         numeric not null,
  position_mode     text not null,
  team_abbr         text references teams (team_abbr),
  season_type       text not null default 'REG',
  coverage_start    smallint not null,
  coverage_end      smallint not null,
  coverage_label    text not null,
  recent_limit      integer,
  recent_available  integer,
  answer_count      integer not null default 0,
  status            text not null check (status in (
                      'enabled', 'disabled', 'insufficient_answers', 'skipped')),
  params            jsonb not null default '{}'::jsonb,
  generated_at      timestamptz not null default now(),
  check (coverage_start <= coverage_end)
);
create index if not exists questions_type_status_idx on questions (question_type, status);
create index if not exists questions_template_idx on questions (template_id);

create table if not exists question_answers (
  question_id            text not null references questions (question_id) on delete cascade,
  player_id              text not null references players (player_id),
  qualifying_count       integer not null default 1,
  best_value             numeric,
  qualifying_seasons     integer[],
  qualifying_game_ids    text[],
  qualifying_game_dates  date[],
  teams                  text[],
  most_recent_season     smallint,
  most_recent_game_id    text,
  most_recent_game_date  date,
  metadata               jsonb not null default '{}'::jsonb,
  primary key (question_id, player_id)
);
create index if not exists question_answers_player_idx on question_answers (player_id);

do $$
declare
  t text;
  r text;
begin
  foreach t in array array['question_templates', 'questions', 'question_answers'] loop
    execute format('alter table public.%I enable row level security', t);
    foreach r in array array['anon', 'authenticated'] loop
      if exists (select 1 from pg_roles where rolname = r) then
        execute format('revoke all on table public.%I from %I', t, r);
      end if;
    end loop;
  end loop;
end $$;

commit;
