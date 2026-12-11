-- Digitizing Studio online: where the team list, the jobs and their files live in Supabase.
-- Run once in a new Supabase project (SQL editor, or as a migration). It can be run again without harm.
--
-- The app holds no secret key. It talks to Supabase as the signed-in person, and the rules below let only
-- people on the team list read or write anything: a stranger with the project's address and public key gets nothing.

create schema if not exists private;

-- The team list. Only people whose email is here get in. Emails in lower case.
--   insert into public.team_members (email) values ('name@example.com');
create table if not exists public.team_members (
  email text primary key check (email = lower(email)),
  added_at timestamptz not null default now()
);
alter table public.team_members enable row level security;

-- One row per job: what job.json, order.json and result.json hold in a job folder on the studio Mac.
-- run_state: queued (waiting for its run), running, done. run_ts: when that last changed (seconds since 1970).
create table if not exists public.jobs (
  id text primary key check (id ~ '^[a-z0-9]{6,32}$'),
  job jsonb not null,
  order_details jsonb not null,
  result jsonb,
  run_state text not null default 'queued' check (run_state in ('queued', 'running', 'done')),
  run_ts double precision not null default extract(epoch from now()),
  created_ts double precision not null default extract(epoch from now())
);
alter table public.jobs enable row level security;
create index if not exists jobs_created_ts on public.jobs (created_ts desc);

-- Is the signed-in person on the team list, with a confirmed email? Read from the accounts table itself,
-- not from anything the person can edit.
create or replace function private.is_team_member() returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1
    from auth.users u
    join public.team_members t on t.email = lower(u.email)
    where u.id = (select auth.uid()) and u.email_confirmed_at is not null
  );
$$;
revoke all on function private.is_team_member() from public;
grant usage on schema private to authenticated;
grant execute on function private.is_team_member() to authenticated;

-- A new project gives signed-in people every right on a new table: keep only what the app uses.
revoke all on public.team_members, public.jobs from anon, authenticated;
grant select on public.team_members to authenticated;
grant select, insert, update, delete on public.jobs to authenticated;

drop policy if exists "a team member sees their own entry" on public.team_members;
create policy "a team member sees their own entry" on public.team_members for select to authenticated
  using (email = lower((select auth.jwt()) ->> 'email') and (select private.is_team_member()));

drop policy if exists "team reads jobs" on public.jobs;
create policy "team reads jobs" on public.jobs for select to authenticated
  using ((select private.is_team_member()));
drop policy if exists "team adds jobs" on public.jobs;
create policy "team adds jobs" on public.jobs for insert to authenticated
  with check ((select private.is_team_member()));
drop policy if exists "team changes jobs" on public.jobs;
create policy "team changes jobs" on public.jobs for update to authenticated
  using ((select private.is_team_member())) with check ((select private.is_team_member()));
drop policy if exists "team removes jobs" on public.jobs;
create policy "team removes jobs" on public.jobs for delete to authenticated
  using ((select private.is_team_member()));

-- The files of every job (artwork, stitch plan, previews) in one private bucket: jobs/<job id>/<file name>.
insert into storage.buckets (id, name, public, file_size_limit)
values ('jobs', 'jobs', false, 52428800)
on conflict (id) do nothing;

drop policy if exists "team reads job files" on storage.objects;
create policy "team reads job files" on storage.objects for select to authenticated
  using (bucket_id = 'jobs' and (select private.is_team_member()));
drop policy if exists "team adds job files" on storage.objects;
create policy "team adds job files" on storage.objects for insert to authenticated
  with check (bucket_id = 'jobs' and (select private.is_team_member()));
drop policy if exists "team changes job files" on storage.objects;
create policy "team changes job files" on storage.objects for update to authenticated
  using (bucket_id = 'jobs' and (select private.is_team_member()))
  with check (bucket_id = 'jobs' and (select private.is_team_member()));
drop policy if exists "team removes job files" on storage.objects;
create policy "team removes job files" on storage.objects for delete to authenticated
  using (bucket_id = 'jobs' and (select private.is_team_member()));
