begin;

alter table question_templates
  add column if not exists definition jsonb not null default '{}'::jsonb;

alter table question_templates
  add column if not exists min_answers_solo integer not null default 1;

alter table questions
  add column if not exists solo_eligible boolean not null default false;

alter table questions
  add column if not exists multiplayer_eligible boolean not null default false;

alter table question_templates drop constraint if exists question_templates_question_type_check;
alter table question_templates add constraint question_templates_question_type_check
  check (question_type in (
    'season', 'team_season', 'career', 'game', 'recent_game',
    'combined_season', 'combined_game',
    'season_rank', 'career_rank',
    'specific_season',
    'repeated', 'consecutive',
    'team_count', 'team_pair',
    'playoff_game', 'playoff_season', 'playoff_career', 'super_bowl'
  ));

alter table questions drop constraint if exists questions_question_type_check;
alter table questions add constraint questions_question_type_check
  check (question_type in (
    'season', 'team_season', 'career', 'game', 'recent_game',
    'combined_season', 'combined_game',
    'season_rank', 'career_rank',
    'specific_season',
    'repeated', 'consecutive',
    'team_count', 'team_pair',
    'playoff_game', 'playoff_season', 'playoff_career', 'super_bowl'
  ));

alter table question_templates drop constraint if exists question_templates_position_mode_check;
alter table question_templates add constraint question_templates_position_mode_check
  check (position_mode in ('WR', 'QB', 'RB', 'rusher', 'defender', 'receiver', 'any'));

alter table question_templates drop constraint if exists question_templates_min_answers_solo_check;
alter table question_templates add constraint question_templates_min_answers_solo_check
  check (min_answers_solo >= 1);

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
