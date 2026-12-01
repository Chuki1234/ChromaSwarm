-- Preserve the user's upload order when the draft becomes a committed asset list.
alter table public.chat_attachments add column created_at timestamptz not null default now();
create index chat_attachments_created_idx on public.chat_attachments(session_id,created_at,id);
