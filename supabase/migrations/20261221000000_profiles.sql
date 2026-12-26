create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    role text not null check (role in ('recruiter', 'candidate')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;
grant select on public.profiles to authenticated;
revoke all on public.profiles from anon;

create policy "Users can read their own profile"
    on public.profiles
    for select
    to authenticated
    using ((select auth.uid()) = id);

create or replace function public.create_profile_for_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    if new.raw_user_meta_data ->> 'role' not in ('recruiter', 'candidate') then
        raise exception 'A valid role is required when creating an account';
    end if;

    insert into public.profiles (id, role)
    values (new.id, new.raw_user_meta_data ->> 'role')
    on conflict (id) do nothing;

    return new;
end;
$$;

drop trigger if exists create_profile_after_auth_user_insert on auth.users;
create trigger create_profile_after_auth_user_insert
    after insert on auth.users
    for each row execute procedure public.create_profile_for_new_user();
