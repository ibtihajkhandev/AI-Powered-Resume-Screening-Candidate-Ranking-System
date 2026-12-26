-- Apply this in the Supabase SQL Editor for an existing interview practice table.
alter table public.interview_sessions
    alter column job_id drop not null;

alter table public.interview_sessions
    add column if not exists job_title text,
    add column if not exists manual_job jsonb,
    add column if not exists questions jsonb not null default '[]'::jsonb,
    add column if not exists answers jsonb,
    add column if not exists feedback jsonb;

update public.interview_sessions as session
set job_title = coalesce(
    nullif(btrim(session.job_title), ''),
    (select job.title from public.jobs as job where job.id = session.job_id),
    'Interview practice'
)
where session.job_title is null or btrim(session.job_title) = '';

update public.interview_sessions
set questions = '[]'::jsonb
where questions is null;

alter table public.interview_sessions
    alter column job_title set not null,
    alter column questions set default '[]'::jsonb,
    alter column questions set not null,
    enable row level security;

revoke all on public.interview_sessions from anon;
grant select, insert, update on public.interview_sessions to authenticated;

do $$
declare
    existing_policy record;
begin
    for existing_policy in
        select policyname
        from pg_policies
        where schemaname = 'public'
          and tablename = 'interview_sessions'
    loop
        execute format(
            'drop policy %I on public.interview_sessions',
            existing_policy.policyname
        );
    end loop;
end;
$$;

create policy "Candidates read own interview sessions"
    on public.interview_sessions
    for select to authenticated
    using (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    );

create policy "Candidates create own interview sessions"
    on public.interview_sessions
    for insert to authenticated
    with check (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    );

create policy "Candidates update own interview sessions"
    on public.interview_sessions
    for update to authenticated
    using (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    )
    with check (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    );

alter table public.jobs enable row level security;
grant select on public.jobs to authenticated;

drop policy if exists "Candidates read open jobs" on public.jobs;
drop policy if exists "Candidates read all jobs" on public.jobs;
create policy "Candidates read all jobs"
    on public.jobs
    for select to authenticated
    using (
        exists (
            select 1 from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    );

notify pgrst, 'reload schema';
