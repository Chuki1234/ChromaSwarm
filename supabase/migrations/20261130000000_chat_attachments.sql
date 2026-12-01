-- Shared Creative / Clone messages and attachments. Backend service-role only.
create table public.chat_submissions (
  session_id text not null check (session_id ~ '^[A-Za-z0-9_-]{1,80}$'),
  id text not null check (id ~ '^[a-f0-9]{32}$'),
  payload jsonb not null,
  expected_ids jsonb not null,
  status text not null default 'uploading' check (status in ('uploading','queued','processing','done','error')),
  error text,
  created_at timestamptz not null default now(),
  primary key (session_id, id)
);
create table public.chat_attachments (
  session_id text not null,
  submission_id text not null,
  id text not null check (id ~ '^[a-f0-9]{32}$'),
  metadata jsonb not null,
  object_path text not null unique,
  primary key (session_id, id),
  foreign key (session_id, submission_id) references public.chat_submissions(session_id,id) on delete cascade
);
create index chat_attachments_submission_idx on public.chat_attachments(session_id,submission_id);
alter table public.chat_submissions enable row level security;
alter table public.chat_attachments enable row level security;
revoke all on public.chat_submissions, public.chat_attachments from anon, authenticated;

-- A retry uses the same id and immutable payload, even if the first HTTP response was lost.
create function public.begin_chat_submission(sid text, mid text, body jsonb, ids jsonb)
returns jsonb language plpgsql security invoker set search_path = public as $$
declare existing chat_submissions;
begin
  if jsonb_array_length(ids) > 24 then raise exception 'Mỗi lần gửi tối đa 24 file'; end if;
  insert into chat_submissions(session_id,id,payload,expected_ids) values(sid,mid,body,ids)
    on conflict do nothing;
  select * into existing from chat_submissions where session_id=sid and id=mid for update;
  if existing.payload <> body or existing.expected_ids <> ids then raise exception 'Mã lần gửi đã dùng cho nội dung khác'; end if;
  return to_jsonb(existing);
end $$;

-- Lock the whole session for the quota check: concurrent tabs cannot exceed the session quota.
create function public.commit_chat_submission(sid text, mid text)
returns jsonb language plpgsql security invoker set search_path = public as $$
declare submission chat_submissions; count_files integer; total_bytes bigint;
begin
  perform pg_advisory_xact_lock(hashtextextended(sid,0));
  select * into submission from chat_submissions where session_id=sid and id=mid for update;
  if not found then raise exception 'Không có lần gửi này'; end if;
  if submission.status <> 'uploading' then return to_jsonb(submission); end if;
  if exists(select 1 from jsonb_array_elements_text(submission.expected_ids) e(id)
    where not exists(select 1 from chat_attachments a where a.session_id=sid and a.submission_id=mid and a.id=e.id)) then
    raise exception 'Chưa tải lên đủ file, hãy gửi lại';
  end if;
  select count(*),coalesce(sum((a.metadata->>'size')::bigint),0) into count_files,total_bytes
    from chat_attachments a join chat_submissions s on s.session_id=a.session_id and s.id=a.submission_id
    where a.session_id=sid and (s.status <> 'uploading' or s.id=mid);
  if count_files > 24 or total_bytes > 104857600 then raise exception 'Mỗi phiên tối đa 24 file và tổng dung lượng 100 MB'; end if;
  update chat_submissions set status='queued' where session_id=sid and id=mid returning * into submission;
  return to_jsonb(submission);
end $$;
revoke all on function public.begin_chat_submission(text,text,jsonb,jsonb) from public, anon, authenticated;
revoke all on function public.commit_chat_submission(text,text) from public, anon, authenticated;
grant execute on function public.begin_chat_submission(text,text,jsonb,jsonb) to service_role;
grant execute on function public.commit_chat_submission(text,text) to service_role;

-- Private bucket. Only the backend retrieves bytes; the browser receives no service key.
insert into storage.buckets(id,name,public,file_size_limit)
values ('chat-attachments','chat-attachments',false,26214400)
on conflict(id) do nothing;
