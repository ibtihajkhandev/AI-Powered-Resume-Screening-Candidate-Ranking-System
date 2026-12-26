create table if not exists public.resumes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    file_path text not null unique,
    extracted_text text,
    candidate_name text,
    email text,
    phone text,
    skills text[],
    experience text,
    education text[],
    created_at timestamptz not null default now()
);

create index if not exists resumes_user_created_at_idx
    on public.resumes (user_id, created_at desc);

alter table public.resumes enable row level security;
grant select on public.resumes to authenticated;
revoke all on public.resumes from anon;

create policy "Users can read their own resumes"
    on public.resumes
    for select
    to authenticated
    using ((select auth.uid()) = user_id);

insert into storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
values (
    'resumes',
    'resumes',
    false,
    10485760,
    array['application/pdf']
)
on conflict (id) do update
set public = false,
    file_size_limit = 10485760,
    allowed_mime_types = array['application/pdf'];
