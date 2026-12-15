/* Global Private Job Alert auth-aware header. Keeps Login/Register visible only while signed out. */
(function () {
  'use strict';
  if (window.__PJA_SITE_AUTH_HEADER__) return;
  window.__PJA_SITE_AUTH_HEADER__ = true;

  const SUPABASE_URL = 'https://rlidcatrwonemshwzafp.supabase.co';
  const SUPABASE_KEY = 'sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE';
  let client = null;
  let signedIn = false;
  let observer = null;

  function getClient() {
    if (client) return client;
    if (window.sb && window.sb.auth) client = window.sb;
    else if (window.supabase && window.supabase.createClient) {
      client = window.supabase.createClient(SUPABASE_URL, SUPABASE_KEY);
    }
    return client;
  }

  function applyHeaderState() {
    document.body.classList.toggle('pja-user-signed-in', signedIn);
    const headers = document.querySelectorAll('header, .site-header, .header-actions, #pjaHomeAccount');
    headers.forEach(header => {
      if (header.matches('.header-actions')) {
        header.style.setProperty('display', signedIn ? 'none' : '', 'important');
        header.setAttribute('aria-hidden', signedIn ? 'true' : 'false');
        return;
      }
      header.querySelectorAll('a.login-link, a.register-link, a[href*="login"], a[href*="register"]').forEach(link => {
        const label = (link.textContent || '').trim().toLowerCase();
        const isAuthLink = link.classList.contains('login-link') ||
          link.classList.contains('register-link') ||
          /^(login|log in|register|sign up|signup)\b/.test(label);
        if (isAuthLink) {
          link.style.setProperty('display', signedIn ? 'none' : '', 'important');
          link.setAttribute('aria-hidden', signedIn ? 'true' : 'false');
        }
      });
      if (header.id === 'pjaHomeAccount') {
        header.querySelectorAll('a.login-link, a.register-link').forEach(link => {
          link.style.setProperty('display', signedIn ? 'none' : '', 'important');
        });
      }
    });
  }

  function onSession(session) {
    signedIn = !!session?.user;
    applyHeaderState();
  }

  function start() {
    const sb = getClient();
    if (!sb?.auth) return false;
    sb.auth.getSession().then(({ data, error }) => {
      if (!error) onSession(data.session);
    }).catch(() => {});
    sb.auth.onAuthStateChange((_event, session) => {
      onSession(session);
    });
    observer = new MutationObserver(() => applyHeaderState());
    observer.observe(document.documentElement, { childList: true, subtree: true });
    return true;
  }

  function loadSupabaseAndStart() {
    if (start()) return;
    if (window.__PJA_SUPABASE_LOADING__) {
      const wait = setInterval(() => {
        if (start()) clearInterval(wait);
      }, 100);
      setTimeout(() => clearInterval(wait), 10000);
      return;
    }
    window.__PJA_SUPABASE_LOADING__ = true;
    const script = document.createElement('script');
    script.src = 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2';
    script.onload = () => { window.__PJA_SUPABASE_LOADING__ = false; start(); };
    script.onerror = () => { window.__PJA_SUPABASE_LOADING__ = false; };
    document.head.appendChild(script);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', loadSupabaseAndStart, { once: true });
  } else loadSupabaseAndStart();
})();