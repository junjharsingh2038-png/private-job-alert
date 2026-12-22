create table if not exists public.otp_request_limits (
  id uuid primary key default gen_random_uuid(),
  purpose text not null check (purpose in ('signup','password_reset')),
  email_hash text not null,
  ip_hash text not null,
  created_at timestamptz not null default now()
);
create index if not exists otp_request_limits_email_window_idx
  on public.otp_request_limits (purpose, email_hash, created_at desc);
create index if not exists otp_request_limits_ip_window_idx
  on public.otp_request_limits (purpose, ip_hash, created_at desc);
alter table public.otp_request_limits enable row level security;
revoke all on table public.otp_request_limits from anon, authenticated;
grant all on table public.otp_request_limits to service_role;
