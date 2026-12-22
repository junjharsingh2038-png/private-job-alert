import { createClient } from 'https://esm.sh/@supabase/supabase-js@2';

const C = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'authorization, apikey, content-type',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Content-Type': 'application/json',
};
const U = Deno.env.get('SUPABASE_URL')!;
const K = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!;
const RESEND_API_KEY = Deno.env.get('RESEND_API_KEY');
const FROM = Deno.env.get('OTP_FROM_EMAIL') || 'Private Job Alert <otp@privatejobalert.in>';
const db = createClient(U, K);

async function hash(v: string) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(v));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}
function makeOtp() {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return String(100000 + (a[0] % 900000));
}
function reply(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: C });
}
async function enforceOtpRateLimit(email: string, req: Request) {
  const ip = req.headers.get('cf-connecting-ip') ||
    (req.headers.get('x-forwarded-for') || '').split(',')[0].trim() || 'unknown';
  const emailHash = await hash('pja:signup:email:' + email);
  const ipHash = await hash('pja:signup:ip:' + ip);
  const { data, error } = await db.rpc('consume_otp_request_limit', {
    p_purpose: 'signup', p_email_hash: emailHash, p_ip_hash: ipHash,
  });
  if (error) throw Error('OTP service is temporarily unavailable. Please try again later.');
  if (data !== true) {
    const e = new Error('Too many OTP requests. Please wait 15 minutes before trying again.');
    (e as Error & { status?: number }).status = 429;
    throw e;
  }
}
async function sendEmail(to: string, subject: string, otp: string) {
  if (!RESEND_API_KEY) throw Error('Email service is not configured. Please contact support.');
  const html = '<html><body style="margin:0;padding:24px;background:#f3f6fb;font-family:Arial,sans-serif;color:#172b4d"><table width="100%" style="max-width:560px;margin:auto;background:#fff;border-radius:16px"><tr><td style="background:#082e60;padding:24px;text-align:center"><img src="https://privatejobalert.in/pja-logo.svg" alt="Private Job Alert" width="110"><h2 style="color:#fff">PRIVATE JOB ALERT</h2></td></tr><tr><td style="padding:28px"><h2 style="color:#082e60">HR Account Verification</h2><p>Use this one-time password to complete your HR / Employer registration.</p><div style="background:#f2f6fc;padding:22px;text-align:center;font-size:32px;font-weight:bold;letter-spacing:8px;color:#0c5caf">' + otp + '</div><p>This OTP is valid for 10 minutes. Do not share it with anyone.</p><p>If you did not request this code, ignore this email.</p><p>Regards,<br><b>Private Job Alert Team</b></p></td></tr></table></body></html>';
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + RESEND_API_KEY, 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: FROM, to: [to], subject, html }),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(data.message || data.error || 'Email delivery failed. Please try again later.');
}
async function users() {
  const { data, error } = await db.auth.admin.listUsers({ page: 1, perPage: 1000 });
  if (error) throw Error(error.message);
  return data?.users || [];
}
Deno.serve(async req => {
  if (req.method === 'OPTIONS') return new Response('ok', { headers: C });
  if (req.method !== 'POST') return reply({ ok: false, error: 'Method not allowed' }, 405);
  try {
    const b = await req.json();
    const action = String(b.action || '');
    const email = String(b.email || '').trim().toLowerCase();
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw Error('Enter a valid email address.');

    if (action === 'send') {
      await enforceOtpRateLimit(email, req);
      const hrName = String(b.hr_name || '').trim().slice(0,120);
      const company = String(b.company || '').trim().slice(0,160);
      const password = String(b.password || '');
      if (!hrName || !company) throw Error('HR name and company name are required.');
      if (password.length < 6) throw Error('Password must be at least 6 characters.');
      const all = await users();
      let u = all.find(x => (x.email || '').toLowerCase() === email);
      if (u?.email_confirmed_at) throw Error('An account already exists for this email. Please use Login.');
      if (u) {
        const existingRole = String(u.user_metadata?.role || u.user_metadata?.account_type || '').toLowerCase();
        if (['employee','job_seeker','job-seeker'].includes(existingRole)) {
          throw Error('This email is already registered as an Employee account. Please use another email for HR.');
        }
        const up = await db.auth.admin.updateUserById(u.id, {
          password,
          user_metadata: { ...(u.user_metadata || {}), role:'hr', account_type:'hr', hr_name:hrName, company, company_name:company },
        });
        if (up.error) throw Error(up.error.message);
        u = up.data.user;
      } else {
        const created = await db.auth.admin.createUser({
          email, password, email_confirm:false,
          user_metadata:{ role:'hr', account_type:'hr', hr_name:hrName, company, company_name:company },
        });
        if (created.error) throw Error(created.error.message);
        u = created.data.user;
      }
      const invalidated = await db.from('hr_signup_otps').update({ used_at:new Date().toISOString() }).eq('email',email).is('used_at',null);
      if (invalidated.error) throw Error(invalidated.error.message);
      const otp = makeOtp();
      const inserted = await db.from('hr_signup_otps').insert({
        user_id:u!.id, email, otp_hash:await hash(otp),
        expires_at:new Date(Date.now()+10*60*1000).toISOString(),
      });
      if (inserted.error) throw Error(inserted.error.message);
      await sendEmail(email,'Private Job Alert - HR Registration OTP',otp);
      return reply({ok:true});
    }
    if (action === 'verify') {
      const otp = String(b.otp || '').trim();
      if (!/^[0-9]{6}$/.test(otp)) throw Error('Enter the 6-digit OTP.');
      const {data:rows,error} = await db.from('hr_signup_otps')
        .select('id,user_id,otp_hash,expires_at,attempts').eq('email',email)
        .is('used_at',null).order('created_at',{ascending:false}).limit(1);
      if (error) throw Error(error.message);
      const x = rows?.[0];
      if (!x) throw Error('OTP not found. Request a new OTP.');
      if (new Date(x.expires_at).getTime() < Date.now()) throw Error('OTP expired. Request a new OTP.');
      if (x.attempts >= 5) throw Error('Too many attempts. Request a new OTP.');
      if (await hash(otp) !== x.otp_hash) {
        await db.from('hr_signup_otps').update({attempts:x.attempts+1}).eq('id',x.id);
        throw Error('Incorrect OTP.');
      }
      const updated = await db.auth.admin.updateUserById(x.user_id,{email_confirm:true});
      if (updated.error) throw Error(updated.error.message);
      const meta = updated.data.user.user_metadata || {};
      const profile = await db.from('hr_profiles').upsert({
        id:x.user_id,
        company_name:String(meta.company_name || meta.company || ''),
        hr_full_name:String(meta.hr_name || ''),
        contact_name:String(meta.hr_name || ''),
        email,
      });
      if (profile.error) throw Error(profile.error.message);
      const used = await db.from('hr_signup_otps').update({used_at:new Date().toISOString()}).eq('id',x.id);
      if (used.error) throw Error(used.error.message);
      return reply({ok:true,user_id:x.user_id});
    }
    throw Error('Invalid action.');
  } catch (e) {
    return reply({ok:false,error:e instanceof Error?e.message:String(e)},(e as Error & {status?:number})?.status || 400);
  }
});