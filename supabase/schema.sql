-- DIGITAL STUDIO / Supabase schema
-- Run in Supabase SQL Editor. Never expose service_role keys in browser code.
create extension if not exists pgcrypto;
create table if not exists public.profiles (
 id uuid primary key references auth.users(id) on delete cascade,
 full_name text not null default '', role text not null default 'customer' check (role in ('customer','admin','staff')),
 phone text, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.requests (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references auth.users(id) on delete cascade,
 title text not null check (char_length(title) between 2 and 120), service_type text not null,
 budget text, timeline text, description text not null check (char_length(description) between 5 and 5000),
 status text not null default 'new' check (status in ('new','review','quoted','accepted','in_progress','completed','rejected','cancelled')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.projects (
 id uuid primary key default gen_random_uuid(), client_id uuid not null references auth.users(id) on delete restrict,
 request_id uuid references public.requests(id) on delete set null, name text not null,
 description text not null default '', status text not null default 'planning', progress integer not null default 0 check(progress between 0 and 100),
 start_date date, due_date date, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.tasks (
 id uuid primary key default gen_random_uuid(), project_id uuid not null references public.projects(id) on delete cascade,
 title text not null, description text not null default '', status text not null default 'todo', due_date date,
 assigned_to uuid references public.profiles(id) on delete set null, created_at timestamptz not null default now()
);
create table if not exists public.messages (
 id uuid primary key default gen_random_uuid(), request_id uuid references public.requests(id) on delete cascade,
 project_id uuid references public.projects(id) on delete cascade, sender_id uuid not null references auth.users(id) on delete cascade,
 body text not null check(char_length(body) between 1 and 5000), created_at timestamptz not null default now()
);
create table if not exists public.notifications (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references auth.users(id) on delete cascade,
 title text not null, body text not null default '', is_read boolean not null default false, created_at timestamptz not null default now()
);
create table if not exists public.services (
 id uuid primary key default gen_random_uuid(), title text not null, slug text unique not null,
 description text not null default '', is_active boolean not null default true, sort_order integer not null default 0, created_at timestamptz not null default now()
);
create table if not exists public.packages (
 id uuid primary key default gen_random_uuid(), title text not null, description text not null default '',
 price_label text not null default 'يحدد بعد مراجعة المتطلبات', features jsonb not null default '[]'::jsonb,
 is_active boolean not null default true, sort_order integer not null default 0, created_at timestamptz not null default now()
);
create table if not exists public.portfolio (
 id uuid primary key default gen_random_uuid(), title text not null, category text not null default '',
 description text not null default '', image_path text, is_demo boolean not null default true,
 is_published boolean not null default false, created_at timestamptz not null default now()
);
create table if not exists public.posts (
 id uuid primary key default gen_random_uuid(), author_id uuid references public.profiles(id) on delete set null,
 title text not null, slug text unique not null, excerpt text not null default '', content text not null default '',
 is_published boolean not null default false, published_at timestamptz, created_at timestamptz not null default now()
);
create table if not exists public.audit_logs (
 id uuid primary key default gen_random_uuid(), actor_id uuid references public.profiles(id) on delete set null,
 action text not null, entity_type text not null, entity_id uuid, details jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now()
);
create index if not exists requests_user_created_idx on public.requests(user_id,created_at desc);
create index if not exists projects_client_created_idx on public.projects(client_id,created_at desc);
create index if not exists messages_request_created_idx on public.messages(request_id,created_at);
create index if not exists notifications_user_read_idx on public.notifications(user_id,is_read,created_at desc);

create or replace function public.is_admin()
returns boolean language sql stable security definer set search_path=public
as $$ select exists(select 1 from public.profiles where id=auth.uid() and role in ('admin','staff')) $$;
revoke all on function public.is_admin() from public;
grant execute on function public.is_admin() to anon, authenticated;

create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path=public
as $$ begin insert into public.profiles(id,full_name) values(new.id,coalesce(new.raw_user_meta_data->>'full_name','')); return new; end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute procedure public.handle_new_user();

alter table public.profiles enable row level security;
alter table public.requests enable row level security;
alter table public.projects enable row level security;
alter table public.tasks enable row level security;
alter table public.messages enable row level security;
alter table public.notifications enable row level security;
alter table public.services enable row level security;
alter table public.packages enable row level security;
alter table public.portfolio enable row level security;
alter table public.posts enable row level security;
alter table public.audit_logs enable row level security;

-- Profiles: users may read/update only their own basic profile; role is not client-editable.
drop policy if exists profiles_read_self_or_admin on public.profiles;
create policy profiles_read_self_or_admin on public.profiles for select to authenticated using (id=auth.uid() or public.is_admin());
drop policy if exists profiles_update_self on public.profiles;
create policy profiles_update_self on public.profiles for update to authenticated using(id=auth.uid()) with check(id=auth.uid() and role='customer');
-- Requests: customer sees own; admin/staff sees all. Only authenticated customers create their own.
drop policy if exists requests_select_own_or_admin on public.requests;
create policy requests_select_own_or_admin on public.requests for select to authenticated using(user_id=auth.uid() or public.is_admin());
drop policy if exists requests_insert_own on public.requests;
create policy requests_insert_own on public.requests for insert to authenticated with check(user_id=auth.uid() and status='new');
drop policy if exists requests_update_admin on public.requests;
create policy requests_update_admin on public.requests for update to authenticated using(public.is_admin()) with check(public.is_admin());
-- Projects and tasks.
drop policy if exists projects_select_client_or_admin on public.projects;
create policy projects_select_client_or_admin on public.projects for select to authenticated using(client_id=auth.uid() or public.is_admin());
drop policy if exists projects_admin_all on public.projects;
create policy projects_admin_all on public.projects for all to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists tasks_select_related on public.tasks;
create policy tasks_select_related on public.tasks for select to authenticated using(public.is_admin() or exists(select 1 from public.projects p where p.id=project_id and p.client_id=auth.uid()));
drop policy if exists tasks_admin_all on public.tasks;
create policy tasks_admin_all on public.tasks for all to authenticated using(public.is_admin()) with check(public.is_admin());
-- Messages are visible to participants of the linked request/project and admins.
drop policy if exists messages_select_participant on public.messages;
create policy messages_select_participant on public.messages for select to authenticated using(public.is_admin() or sender_id=auth.uid() or exists(select 1 from public.requests r where r.id=request_id and r.user_id=auth.uid()) or exists(select 1 from public.projects p where p.id=project_id and p.client_id=auth.uid()));
drop policy if exists messages_insert_sender on public.messages;
create policy messages_insert_sender on public.messages for insert to authenticated with check(sender_id=auth.uid() and (public.is_admin() or exists(select 1 from public.requests r where r.id=request_id and r.user_id=auth.uid()) or exists(select 1 from public.projects p where p.id=project_id and p.client_id=auth.uid())));
-- Notifications are private to their recipient; admin can create/manage.
drop policy if exists notifications_select_owner on public.notifications;
create policy notifications_select_owner on public.notifications for select to authenticated using(user_id=auth.uid() or public.is_admin());
drop policy if exists notifications_update_owner on public.notifications;
create policy notifications_update_owner on public.notifications for update to authenticated using(user_id=auth.uid() or public.is_admin()) with check(user_id=auth.uid() or public.is_admin());
drop policy if exists notifications_admin_insert on public.notifications;
create policy notifications_admin_insert on public.notifications for insert to authenticated with check(public.is_admin());
-- Public-readable published content only.
drop policy if exists services_public_read on public.services;
create policy services_public_read on public.services for select to anon,authenticated using(is_active or public.is_admin());
drop policy if exists services_admin_write on public.services;
create policy services_admin_write on public.services for all to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists packages_public_read on public.packages;
create policy packages_public_read on public.packages for select to anon,authenticated using(is_active or public.is_admin());
drop policy if exists packages_admin_write on public.packages;
create policy packages_admin_write on public.packages for all to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists portfolio_public_read on public.portfolio;
create policy portfolio_public_read on public.portfolio for select to anon,authenticated using(is_published or public.is_admin());
drop policy if exists portfolio_admin_write on public.portfolio;
create policy portfolio_admin_write on public.portfolio for all to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists posts_public_read on public.posts;
create policy posts_public_read on public.posts for select to anon,authenticated using(is_published or public.is_admin());
drop policy if exists posts_admin_write on public.posts;
create policy posts_admin_write on public.posts for all to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists audit_admin_only on public.audit_logs;
create policy audit_admin_only on public.audit_logs for all to authenticated using(public.is_admin()) with check(public.is_admin());


-- Private project file bucket. Store objects under a first-level folder equal to the user's UUID.
insert into storage.buckets (id,name,public,file_size_limit) values ('project-files','project-files',false,15728640) on conflict (id) do update set public=false,file_size_limit=15728640;
drop policy if exists project_files_read_owner_or_admin on storage.objects;
create policy project_files_read_owner_or_admin on storage.objects for select to authenticated
using (bucket_id='project-files' and ((storage.foldername(name))[1]=auth.uid()::text or public.is_admin()));
drop policy if exists project_files_insert_owner on storage.objects;
create policy project_files_insert_owner on storage.objects for insert to authenticated
with check (bucket_id='project-files' and ((storage.foldername(name))[1]=auth.uid()::text or public.is_admin()));
drop policy if exists project_files_update_owner_or_admin on storage.objects;
create policy project_files_update_owner_or_admin on storage.objects for update to authenticated
using (bucket_id='project-files' and ((storage.foldername(name))[1]=auth.uid()::text or public.is_admin()))
with check (bucket_id='project-files' and ((storage.foldername(name))[1]=auth.uid()::text or public.is_admin()));
drop policy if exists project_files_delete_owner_or_admin on storage.objects;
create policy project_files_delete_owner_or_admin on storage.objects for delete to authenticated
using (bucket_id='project-files' and ((storage.foldername(name))[1]=auth.uid()::text or public.is_admin()));

-- After creating your account through /auth.html, replace the UUID below with your auth.users id
-- and run this as project owner in SQL Editor to grant administrator access:
-- update public.profiles set role='admin' where id='YOUR_AUTH_USER_UUID';

-- Extended operational modules: inbox, FAQs, reviews, settings and file metadata.
create table if not exists public.contact_messages (
 id uuid primary key default gen_random_uuid(), name text not null check(char_length(name) between 2 and 120),
 email text not null, subject text not null default '', body text not null check(char_length(body) between 5 and 5000),
 status text not null default 'new' check(status in ('new','read','replied','closed')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.reviews (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references auth.users(id) on delete cascade,
 display_name text not null, rating integer not null check(rating between 1 and 5), body text not null check(char_length(body) between 10 and 1200),
 is_published boolean not null default false, created_at timestamptz not null default now()
);
create table if not exists public.faq_items (
 id uuid primary key default gen_random_uuid(), question text not null, answer text not null,
 sort_order integer not null default 0, is_active boolean not null default true, created_at timestamptz not null default now()
);
create table if not exists public.site_settings (
 key text primary key, value jsonb not null default '{}'::jsonb, updated_at timestamptz not null default now(), updated_by uuid references auth.users(id) on delete set null
);
create table if not exists public.project_files (
 id uuid primary key default gen_random_uuid(), project_id uuid not null references public.projects(id) on delete cascade,
 owner_id uuid not null references auth.users(id) on delete cascade, object_path text not null unique,
 file_name text not null, mime_type text, size_bytes bigint, created_at timestamptz not null default now()
);
create index if not exists contact_messages_created_idx on public.contact_messages(created_at desc);
create index if not exists reviews_published_idx on public.reviews(is_published,created_at desc);
create index if not exists project_files_project_idx on public.project_files(project_id,created_at desc);

alter table public.contact_messages enable row level security;
alter table public.reviews enable row level security;
alter table public.faq_items enable row level security;
alter table public.site_settings enable row level security;
alter table public.project_files enable row level security;

-- Allow a client to download files attached to their own projects, including
-- files uploaded by an administrator into the administrator's storage folder.
-- The metadata row is the authorization link between the object and project.
drop policy if exists project_files_read_owner_or_admin on storage.objects;
create policy project_files_read_owner_or_admin on storage.objects for select to authenticated
using (
  bucket_id='project-files' and (
    public.is_admin() or exists (
      select 1
      from public.project_files pf
      join public.projects p on p.id=pf.project_id
      where pf.object_path=name and p.client_id=auth.uid()
    )
  )
);

drop policy if exists contact_public_insert on public.contact_messages;
create policy contact_public_insert on public.contact_messages for insert to anon,authenticated with check(status='new' and char_length(name) between 2 and 120 and char_length(body) between 5 and 5000);
drop policy if exists contact_admin_read on public.contact_messages;
create policy contact_admin_read on public.contact_messages for select to authenticated using(public.is_admin());
drop policy if exists contact_admin_update on public.contact_messages;
create policy contact_admin_update on public.contact_messages for update to authenticated using(public.is_admin()) with check(public.is_admin());
drop policy if exists contact_admin_delete on public.contact_messages;
create policy contact_admin_delete on public.contact_messages for delete to authenticated using(public.is_admin());

drop policy if exists reviews_public_read on public.reviews;
create policy reviews_public_read on public.reviews for select to anon,authenticated using(is_published or user_id=auth.uid() or public.is_admin());
drop policy if exists reviews_customer_insert on public.reviews;
create policy reviews_customer_insert on public.reviews for insert to authenticated with check(user_id=auth.uid() and is_published=false);
drop policy if exists reviews_admin_manage on public.reviews;
create policy reviews_admin_manage on public.reviews for all to authenticated using(public.is_admin()) with check(public.is_admin());

drop policy if exists faq_public_read on public.faq_items;
create policy faq_public_read on public.faq_items for select to anon,authenticated using(is_active or public.is_admin());
drop policy if exists faq_admin_manage on public.faq_items;
create policy faq_admin_manage on public.faq_items for all to authenticated using(public.is_admin()) with check(public.is_admin());

drop policy if exists settings_public_read on public.site_settings;
create policy settings_public_read on public.site_settings for select to anon,authenticated using(key in ('brand_name','brand_tagline','public_email','public_phone','social_links') or public.is_admin());
drop policy if exists settings_admin_manage on public.site_settings;
create policy settings_admin_manage on public.site_settings for all to authenticated using(public.is_admin()) with check(public.is_admin());

drop policy if exists project_files_read_related on public.project_files;
create policy project_files_read_related on public.project_files for select to authenticated using(owner_id=auth.uid() or public.is_admin() or exists(select 1 from public.projects p where p.id=project_id and p.client_id=auth.uid()));
drop policy if exists project_files_insert_related on public.project_files;
create policy project_files_insert_related on public.project_files for insert to authenticated with check(owner_id=auth.uid() and exists(select 1 from public.projects p where p.id=project_id and (p.client_id=auth.uid() or public.is_admin())));
drop policy if exists project_files_admin_delete on public.project_files;
create policy project_files_admin_delete on public.project_files for delete to authenticated using(public.is_admin() or owner_id=auth.uid());

-- Realtime publication is optional; enable these tables when using live updates.
-- alter publication supabase_realtime add table public.messages;
-- alter publication supabase_realtime add table public.notifications;
-- alter publication supabase_realtime add table public.requests;

-- A message must belong to exactly one request or project.
do $$ begin
 if not exists(select 1 from pg_constraint where conname='messages_single_parent_check') then
  alter table public.messages add constraint messages_single_parent_check check ((request_id is not null)::int + (project_id is not null)::int = 1);
 end if;
end $$;


-- Automatic in-app notifications for status/progress changes and new messages.
create or replace function public.notify_request_status_change()
returns trigger language plpgsql security definer set search_path=public
as $$ begin
 if old.status is distinct from new.status then
  insert into public.notifications(user_id,title,body)
  values(new.user_id,'تحديث حالة طلبك','تم تحديث حالة الطلب «'||new.title||'» إلى: '||new.status);
 end if;
 return new;
end $$;
drop trigger if exists request_status_notification on public.requests;
create trigger request_status_notification after update of status on public.requests
for each row execute function public.notify_request_status_change();

create or replace function public.notify_project_change()
returns trigger language plpgsql security definer set search_path=public
as $$ begin
 if old.status is distinct from new.status or old.progress is distinct from new.progress then
  insert into public.notifications(user_id,title,body)
  values(new.client_id,'تحديث مشروعك','تم تحديث «'||new.name||'» — الحالة: '||new.status||'، التقدم: '||new.progress||'%');
 end if;
 return new;
end $$;
drop trigger if exists project_change_notification on public.projects;
create trigger project_change_notification after update of status,progress on public.projects
for each row execute function public.notify_project_change();

create or replace function public.notify_new_message()
returns trigger language plpgsql security definer set search_path=public
as $$ declare recipient uuid; begin
 if new.request_id is not null then
  select user_id into recipient from public.requests where id=new.request_id;
 elsif new.project_id is not null then
  select client_id into recipient from public.projects where id=new.project_id;
 end if;
 if recipient is not null and recipient <> new.sender_id then
  insert into public.notifications(user_id,title,body) values(recipient,'رسالة جديدة','لديك رسالة جديدة بخصوص طلبك أو مشروعك.');
 elsif recipient = new.sender_id then
  insert into public.notifications(user_id,title,body)
  select id,'رسالة جديدة','وصلت رسالة جديدة من أحد العملاء.' from public.profiles where role in ('admin','staff');
 end if;
 return new;
end $$;
drop trigger if exists message_notification on public.messages;
create trigger message_notification after insert on public.messages
for each row execute function public.notify_new_message();

-- Enable row-change streams in Supabase when the standard publication is available.
do $$ begin
 if exists(select 1 from pg_publication where pubname='supabase_realtime') then
  if not exists(select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='messages') then execute 'alter publication supabase_realtime add table public.messages'; end if;
  if not exists(select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='notifications') then execute 'alter publication supabase_realtime add table public.notifications'; end if;
  if not exists(select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='requests') then execute 'alter publication supabase_realtime add table public.requests'; end if;
  if not exists(select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='projects') then execute 'alter publication supabase_realtime add table public.projects'; end if;
 end if;
end $$;
