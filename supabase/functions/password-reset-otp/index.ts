import { createClient } from 'https://esm.sh/@supabase/supabase-js@2';

const C = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'authorization, apikey, content-type',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Content-Type': 'application/json',
};
const db = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!);
const RESEND_API_KEY = Deno.env.get('RESEND_API_KEY');
const FROM = Deno.env.get('OTP_FROM_EMAIL') || 'Private Job Alert <otp@privatejobalert.in>';

async function hash(v: string) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(v));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}

async function enforceOtpRateLimit(purpose: string, email: string, req: Request) {
  const ip = req.headers.get('cf-connecting-ip') ||
    (req.headers.get('x-forwarded-for') || '').split(',')[0].trim() || 'unknown';
  const emailHash = await hash('pja:' + purpose + ':email:' + email);
  const ipHash = await hash('pja:' + purpose + ':ip:' + ip);
  const { data, error } = await db.rpc('consume_otp_request_limit', {
    p_purpose: purpose, p_email_hash: emailHash, p_ip_hash: ipHash,
  });
  if (error) throw Error('OTP service is temporarily unavailable. Please try again later.');
  if (data !== true) {
    const e = new Error('Too many OTP requests. Please wait 15 minutes before trying again.');
    (e as Error & { status?: number }).status = 429;
    throw e;
  }
}

function makeOtp() {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return String(100000 + (a[0] % 900000));
}
function reply(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: C });
}
async function sendEmail(to: string, subject: string, html: string) {
  if (!RESEND_API_KEY) throw Error('Resend API key is not configured in Supabase.');
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + RESEND_API_KEY, 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: FROM, to: [to], subject, html }),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(data.message || data.error || 'Email delivery service failed.');
}
Deno.serve(async req => {
  if (req.method === 'OPTIONS') return new Response('ok', { headers: C });
  if (req.method !== 'POST') return reply({ ok: false, error: 'Method not allowed' }, 405);
  try {
    const body = await req.json();
    const action = String(body.action || '');
    const email = String(body.email || '').trim().toLowerCase();
    if (!email) throw Error('Email is required');
    if (action === 'send') {
      await enforceOtpRateLimit('password_reset', email, req);
      const { data: listed, error: listError } = await db.auth.admin.listUsers({ page: 1, perPage: 1000 });
      if (listError) throw Error(listError.message);
      const user = (listed?.users || []).find(x => (x.email || '').toLowerCase() === email);
      if (!user) throw Error('No account found for this email.');
      const invalidated = await db.from('password_reset_otps').update({ used_at: new Date().toISOString() }).eq('email', email).is('used_at', null);
      if (invalidated.error) throw Error(invalidated.error.message);
      const otp = makeOtp();
      const inserted = await db.from('password_reset_otps').insert({
        email, otp_hash: await hash(otp), expires_at: new Date(Date.now() + 10 * 60 * 1000).toISOString(),
      });
      if (inserted.error) throw Error(inserted.error.message);
      await sendEmail(email, 'Private Job Alert - Password Reset OTP',
        `<div style="font-family:Arial,sans-serif"><h2>Password Reset OTP</h2><p>Your 6-digit OTP is:</p><div style="font-size:30px;font-weight:800;letter-spacing:6px">${otp}</div><p>This OTP is valid for 10 minutes.</p><p>If you did not request this, ignore this email.</p></div>`);
      return reply({ ok: true });
    }
    if (action === 'verify') {
      const otp = String(body.otp || '').trim();
      const password = String(body.password || '');
      if (!/^[0-9]{6}$/.test(otp) || password.length < 6) throw Error('Invalid OTP or password');
      const { data: rows, error } = await db.from('password_reset_otps')
        .select('id,otp_hash,expires_at,attempts').eq('email', email)
        .is('used_at', null).order('created_at', { ascending: false }).limit(1);
      if (error) throw Error(error.message);
      const x = rows?.[0];
      if (!x) throw Error('OTP not found. Request a new OTP.');
      if (new Date(x.expires_at).getTime() < Date.now()) throw Error('OTP expired. Request a new OTP.');
      if (x.attempts >= 5) throw Error('Too many attempts. Request a new OTP.');
      if (await hash(otp) !== x.otp_hash) {
        await db.from('password_reset_otps').update({ attempts: x.attempts + 1 }).eq('id', x.id);
        throw Error('Incorrect OTP.');
      }
      const { data: listed, error: listError } = await db.auth.admin.listUsers({ page: 1, perPage: 1000 });
      if (listError) throw Error(listError.message);
      const user = (listed?.users || []).find(z => (z.email || '').toLowerCase() === email);
      if (!user) throw Error('Account not found.');
      const updated = await db.auth.admin.updateUserById(user.id, { password });
      if (updated.error) throw Error(updated.error.message);
      const used = await db.from('password_reset_otps').update({ used_at: new Date().toISOString() }).eq('id', x.id);
      if (used.error) throw Error(used.error.message);
      return reply({ ok: true });
    }
    throw Error('Invalid action');
  } catch (e) {
    return reply({ ok: false, error: e instanceof Error ? e.message : String(e) }, (e as Error & { status?: number })?.status || 400);
  }
});