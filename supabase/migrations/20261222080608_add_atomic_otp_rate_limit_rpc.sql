create or replace function public.consume_otp_request_limit(
  p_purpose text, p_email_hash text, p_ip_hash text
) returns boolean
language plpgsql security definer set search_path = public, pg_temp
as $$
declare email_requests integer; ip_requests integer;
begin
  if p_purpose not in ('signup','password_reset')
     or length(coalesce(p_email_hash,'')) <> 64
     or length(coalesce(p_ip_hash,'')) <> 64 then
    raise exception 'Invalid rate limit request';
  end if;
  perform pg_advisory_xact_lock(hashtext(p_purpose || ':' || p_email_hash));
  perform pg_advisory_xact_lock(hashtext(p_purpose || ':ip:' || p_ip_hash));
  select count(*) into email_requests from public.otp_request_limits
    where purpose=p_purpose and email_hash=p_email_hash
      and created_at > now() - interval '15 minutes';
  select count(*) into ip_requests from public.otp_request_limits
    where purpose=p_purpose and ip_hash=p_ip_hash
      and created_at > now() - interval '15 minutes';
  if email_requests >= 3 or ip_requests >= 8 then return false; end if;
  insert into public.otp_request_limits(purpose,email_hash,ip_hash)
    values(p_purpose,p_email_hash,p_ip_hash);
  delete from public.otp_request_limits where created_at < now() - interval '48 hours';
  return true;
end;
$$;
revoke all on function public.consume_otp_request_limit(text,text,text) from public, anon, authenticated;
grant execute on function public.consume_otp_request_limit(text,text,text) to service_role;
