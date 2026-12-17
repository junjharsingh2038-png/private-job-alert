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


  function ensureMobileHeaderStyles() {
    if (document.getElementById('pja-mobile-header-runtime-fix')) return;
    const style = document.createElement('style');
    style.id = 'pja-mobile-header-runtime-fix';
    style.textContent = `
      @media (max-width: 760px) {
        html, body { width:100% !important; max-width:100% !important; overflow-x:hidden !important; }
        header.site-header {
          display:flex !important; flex-direction:column !important; align-items:stretch !important;
          width:100% !important; max-width:100% !important; min-width:0 !important;
          height:auto !important; min-height:0 !important; box-sizing:border-box !important;
          padding:10px 14px !important; gap:8px !important; overflow:visible !important;
        }
        header.site-header .brand { display:flex !important; width:100% !important; max-width:100% !important; min-width:0 !important; flex:0 0 auto !important; }
        header.site-header .brand-mark { width:54px !important; height:54px !important; flex:0 0 54px !important; }
        header.site-header .brand-copy { min-width:0 !important; flex:1 1 auto !important; }
        header.site-header .brand-copy strong { font-size:clamp(19px,5vw,25px) !important; white-space:nowrap !important; }
        header.site-header .brand-copy small { font-size:clamp(6px,1.7vw,8px) !important; white-space:normal !important; }
        header.site-header .main-nav { display:none !important; }
        header.site-header .header-actions {
          display:flex !important; position:static !important; inset:auto !important; transform:none !important;
          width:100% !important; max-width:100% !important; min-width:0 !important; height:auto !important;
          flex:0 0 auto !important; flex-direction:row !important; flex-wrap:wrap !important;
          justify-content:flex-start !important; align-items:center !important; gap:8px !important;
          margin:0 !important; padding:0 !important; box-sizing:border-box !important;
        }
        header.site-header .header-actions #pjaHomeAccount {
          display:flex !important; position:static !important; flex:1 1 100% !important;
          width:100% !important; max-width:100% !important; min-width:0 !important;
          flex-wrap:wrap !important; gap:8px !important; margin:0 !important;
        }
        header.site-header .header-actions #pjaHomeAccount a,
        header.site-header .header-actions > a,
        header.site-header .header-actions > button {
          display:inline-flex !important; position:static !important; float:none !important;
          flex:0 1 auto !important; width:auto !important; min-width:0 !important;
          max-width:100% !important; min-height:42px !important; margin:0 !important;
          padding:9px 13px !important; white-space:nowrap !important;
          box-sizing:border-box !important; font-size:13px !important;
        }
        header.site-header .header-actions #pjaHomeAccount a { flex:0 1 auto !important; }
        #jobsList .nk-job-card .nk-description {
          display:-webkit-box !important; -webkit-box-orient:vertical !important;
          -webkit-line-clamp:5 !important; overflow:hidden !important; max-height:9em !important;
          text-overflow:ellipsis !important; overflow-wrap:anywhere !important;
        }
      }
    `;
    document.head.appendChild(style);
  }
  function applyHeaderState() {
    ensureMobileHeaderStyles();
    ensureBackNavigation();
    document.body.classList.toggle('pja-user-signed-in', signedIn);
    const headers = document.querySelectorAll('header, .site-header, #pjaHomeAccount');
    headers.forEach(header => {
      header.querySelectorAll('a.login-link, a.register-link').forEach(link => {
        const label = (link.textContent || '').trim().toLowerCase();
        const isAuthLink = link.classList.contains('login-link') ||
          link.classList.contains('register-link') ||
          /^(login|log in|register|sign up|signup)\b/.test(label);
        if (isAuthLink && link.id !== 'pjaHomeCreatePost') {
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

  function ensureBackNavigation() {
    if (!document.getElementById('pjaUniversalBack') && !['/','/index.html'].includes(location.pathname.replace(/\\/+$/,'') || '/')) {
      const header = document.querySelector('header.site-header, header');
      const wrap = document.createElement('div');
      wrap.id = 'pjaUniversalBack';
      wrap.innerHTML = '<button type="button" aria-label="Go back">← Back</button>';
      wrap.style.cssText = 'max-width:1440px;margin:8px auto;padding:0 18px;position:relative;z-index:5';
      const button = wrap.querySelector('button');
      button.style.cssText = 'border:1px solid #d7e1ed;background:#fff;color:#173a62;border-radius:9px;padding:9px 15px;font-weight:700;cursor:pointer;box-shadow:0 2px 8px #10264a10';
      button.addEventListener('click', () => {
        const sameSiteReferrer = document.referrer && (() => { try { return new URL(document.referrer).origin === location.origin; } catch (_) { return false; } })();
        if (sameSiteReferrer && history.length > 1) history.back();
        else location.href = '/';
      });
      if (header?.parentNode) header.insertAdjacentElement('afterend', wrap);
      else document.body.prepend(wrap);
    }
    document.querySelectorAll('a[target="_blank"][href]').forEach(link => {
      try {
        if (new URL(link.href, location.href).origin === location.origin) {
          link.target = '_self';
          link.removeAttribute('rel');
        }
      } catch (_) {}
    });
  }
  document.addEventListener('click', event => {
    const link = event.target?.closest?.('a[target="_blank"][href]');
    if (!link) return;
    try {
      if (new URL(link.href, location.href).origin === location.origin) link.target = '_self';
    } catch (_) {}
  }, true);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', loadSupabaseAndStart, { once: true });
  } else loadSupabaseAndStart();
})();