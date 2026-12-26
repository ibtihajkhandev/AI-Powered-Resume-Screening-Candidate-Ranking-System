-- Run this script in Supabase SQL Editor after profiles and resumes exist.
-- It creates only the four additional application tables; it does not alter
-- profiles, resumes, the resumes bucket, or the vector extension.

create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    recruiter_id uuid not null references public.profiles (id) on delete cascade,
    title text not null check (char_length(btrim(title)) between 1 and 200),
    company_name text,
    location text,
    employment_type text,
    description text not null,
    required_skills text[] not null default '{}',
    status text not null default 'draft'
        check (status in ('draft', 'open', 'paused', 'closed')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.analyses (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.jobs (id) on delete cascade,
    resume_id uuid not null references public.resumes (id) on delete cascade,
    semantic_score double precision not null,
    skill_score double precision not null,
    final_score double precision not null,
    strengths text[] not null default '{}',
    skill_gaps text[] not null default '{}',
    extra_skills text[] not null default '{}',
    summary text,
    suggestions jsonb,
    created_at timestamptz not null default now(),
    unique (job_id, resume_id)
);

alter table public.analyses
    add column if not exists suggestions jsonb;

do $$
declare
    uses_percentage_scores boolean := false;
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'analyses'
          and column_name = 'skill_match_score'
    ) and not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'analyses'
          and column_name = 'skill_score'
    ) then
        alter table public.analyses
            rename column skill_match_score to skill_score;
        uses_percentage_scores := true;
    end if;

    alter table public.analyses
        alter column semantic_score type double precision
            using semantic_score::double precision,
        alter column skill_score type double precision
            using skill_score::double precision,
        alter column final_score type double precision
            using final_score::double precision;

    if uses_percentage_scores then
        update public.analyses
        set semantic_score = semantic_score / 100.0,
            skill_score = skill_score / 100.0,
            final_score = final_score / 100.0;
    end if;
end;
$$;

alter table public.analyses
    drop constraint if exists analyses_semantic_score_check,
    drop constraint if exists analyses_skill_match_score_check,
    drop constraint if exists analyses_skill_score_check,
    drop constraint if exists analyses_final_score_check,
    drop constraint if exists analyses_semantic_score_range_check,
    drop constraint if exists analyses_skill_score_range_check,
    drop constraint if exists analyses_final_score_range_check;

alter table public.analyses
    add constraint analyses_semantic_score_range_check
        check (semantic_score between 0 and 1),
    add constraint analyses_skill_score_range_check
        check (skill_score between 0 and 1),
    add constraint analyses_final_score_range_check
        check (final_score between 0 and 1);

create table if not exists public.chat_messages (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.jobs (id) on delete cascade,
    resume_id uuid not null references public.resumes (id) on delete cascade,
    sender_id uuid not null references public.profiles (id) on delete cascade,
    content text not null
        check (char_length(btrim(content)) between 1 and 10000),
    created_at timestamptz not null default now()
);

create table if not exists public.interview_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    job_id uuid references public.jobs (id) on delete set null,
    job_title text not null,
    manual_job jsonb,
    questions jsonb not null default '[]'::jsonb,
    answers jsonb,
    feedback jsonb,
    created_at timestamptz not null default now()
);

alter table public.interview_sessions
    add column if not exists user_id uuid
        references public.profiles (id) on delete cascade,
    add column if not exists job_title text,
    add column if not exists manual_job jsonb,
    add column if not exists questions jsonb not null default '[]'::jsonb,
    add column if not exists answers jsonb,
    add column if not exists feedback jsonb;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'interview_sessions'
          and column_name = 'candidate_id'
    ) then
        execute
            'update public.interview_sessions
             set user_id = candidate_id
             where user_id is null';
    end if;
end;
$$;

update public.interview_sessions AS session
set job_title = coalesce(
    nullif(btrim(session.job_title), ''),
    (select job.title from public.jobs AS job where job.id = session.job_id),
    'Interview practice'
)
where session.job_title is null or btrim(session.job_title) = '';

alter table public.interview_sessions
    alter column user_id set not null,
    alter column job_id drop not null,
    alter column job_title set not null;

do $$
begin
    if exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'interview_sessions'
          and column_name = 'resume_id'
    ) then
        alter table public.interview_sessions alter column resume_id drop not null;
    end if;
    if exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'interview_sessions'
          and column_name = 'recruiter_id'
    ) then
        alter table public.interview_sessions alter column recruiter_id drop not null;
    end if;
    if exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'interview_sessions'
          and column_name = 'candidate_id'
    ) then
        alter table public.interview_sessions alter column candidate_id drop not null;
    end if;
    if exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'interview_sessions'
          and column_name = 'scheduled_at'
    ) then
        alter table public.interview_sessions alter column scheduled_at drop not null;
    end if;
end;
$$;

create index if not exists jobs_recruiter_created_idx
    on public.jobs (recruiter_id, created_at desc);
create index if not exists jobs_open_created_idx
    on public.jobs (created_at desc)
    where status = 'open';

create index if not exists analyses_resume_idx
    on public.analyses (resume_id);

create index if not exists chat_messages_thread_created_idx
    on public.chat_messages (job_id, resume_id, created_at);
create index if not exists chat_messages_resume_idx
    on public.chat_messages (resume_id);

create index if not exists interview_sessions_user_created_idx
    on public.interview_sessions (user_id, created_at desc);

alter table public.jobs enable row level security;
alter table public.analyses enable row level security;
alter table public.chat_messages enable row level security;
alter table public.interview_sessions enable row level security;

grant select, insert, update, delete on public.jobs to authenticated;
grant select, insert, update, delete on public.analyses to authenticated;
grant select, insert on public.chat_messages to authenticated;
grant select, insert, update on public.interview_sessions to authenticated;

revoke all on public.jobs from anon;
revoke all on public.analyses from anon;
revoke all on public.chat_messages from anon;
revoke all on public.interview_sessions from anon;

drop policy if exists "Recruiters manage their jobs"
    on public.jobs;
drop policy if exists "Candidates read open jobs"
    on public.jobs;
drop policy if exists "Candidates read all jobs"
    on public.jobs;

create policy "Recruiters manage their jobs"
    on public.jobs
    for all
    to authenticated
    using (
        recruiter_id = (select auth.uid())
        and exists (
            select 1
            from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'recruiter'
        )
    )
    with check (
        recruiter_id = (select auth.uid())
        and exists (
            select 1
            from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'recruiter'
        )
    );

create policy "Candidates read all jobs"
    on public.jobs
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.profiles p
            where p.id = (select auth.uid())
              and p.role = 'candidate'
        )
    );

drop policy if exists "Participants read analyses"
    on public.analyses;
drop policy if exists "Recruiters manage analyses"
    on public.analyses;

create policy "Participants read analyses"
    on public.analyses
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.jobs j
            where j.id = analyses.job_id
              and j.recruiter_id = (select auth.uid())
        )
        or exists (
            select 1
            from public.resumes r
            where r.id = analyses.resume_id
              and r.user_id = (select auth.uid())
        )
    );

create policy "Recruiters manage analyses"
    on public.analyses
    for all
    to authenticated
    using (
        exists (
            select 1
            from public.jobs j
            join public.profiles p on p.id = j.recruiter_id
            where j.id = analyses.job_id
              and j.recruiter_id = (select auth.uid())
              and p.role = 'recruiter'
        )
    )
    with check (
        exists (
            select 1
            from public.jobs j
            join public.profiles p on p.id = j.recruiter_id
            where j.id = analyses.job_id
              and j.recruiter_id = (select auth.uid())
              and p.role = 'recruiter'
        )
    );

drop policy if exists "Participants read chat messages"
    on public.chat_messages;
drop policy if exists "Participants send chat messages"
    on public.chat_messages;

create policy "Participants read chat messages"
    on public.chat_messages
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.analyses a
            where a.job_id = chat_messages.job_id
              and a.resume_id = chat_messages.resume_id
        )
        and (
            exists (
                select 1
                from public.jobs j
                where j.id = chat_messages.job_id
                  and j.recruiter_id = (select auth.uid())
            )
            or exists (
                select 1
                from public.resumes r
                where r.id = chat_messages.resume_id
                  and r.user_id = (select auth.uid())
            )
        )
    );

create policy "Participants send chat messages"
    on public.chat_messages
    for insert
    to authenticated
    with check (
        sender_id = (select auth.uid())
        and exists (
            select 1
            from public.analyses a
            where a.job_id = chat_messages.job_id
              and a.resume_id = chat_messages.resume_id
        )
        and (
            exists (
                select 1
                from public.jobs j
                join public.profiles p on p.id = sender_id
                where j.id = chat_messages.job_id
                  and j.recruiter_id = sender_id
                  and p.role = 'recruiter'
            )
            or exists (
                select 1
                from public.resumes r
                join public.profiles p on p.id = sender_id
                where r.id = chat_messages.resume_id
                  and r.user_id = sender_id
                  and p.role = 'candidate'
            )
        )
    );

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
    for select
    to authenticated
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
    for insert
    to authenticated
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
    for update
    to authenticated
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

notify pgrst, 'reload schema';
