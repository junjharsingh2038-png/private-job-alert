/* Private Job Alert - Google Analytics 4 */
(function () {
  "use strict";
  var measurementId = "G-XSDWS6SS0P";
  if (window.__PJA_GA4_INITIALIZED) return;
  window.__PJA_GA4_INITIALIZED = true;

  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
  window.gtag("js", new Date());

  // Use one canonical page path so /index.html and / are not split in GA4.
  var pageUrl = new URL(window.location.href);
  if (pageUrl.pathname === "/index.html") pageUrl.pathname = "/";
  window.gtag("config", measurementId, { send_page_view: false });
  window.gtag("event", "page_view", {
    page_location: pageUrl.href,
    page_path: pageUrl.pathname + pageUrl.search,
    page_title: document.title,
    page_referrer: document.referrer || ""
  });

  var tag = document.createElement("script");
  tag.async = true;
  tag.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(measurementId);
  document.head.appendChild(tag);

  // Never send candidate names, phone numbers, email addresses or resume data.
  window.pjaTrackEvent = function (eventName, parameters) {
    if (typeof window.gtag === "function") window.gtag("event", eventName, parameters || {});
  };

  // Track useful navigation and conversion intent without collecting form values.
  document.addEventListener("click", function (event) {
    var el = event.target && event.target.closest ? event.target.closest("a,button,[role='button']") : null;
    if (!el || typeof window.gtag !== "function") return;
    var label = (el.innerText || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 80);
    var href = el.getAttribute("href") || "";

    if (/apply\s*now|apply\s*for\s*(this\s*)?job/i.test(label) || /apply\.html/i.test(href)) {
      window.gtag("event", "apply_now_click", {
        page_location: window.location.href,
        button_text: label || "Apply Now"
      });
    } else if (/register|create account|sign up/i.test(label) || /mode=register/i.test(href)) {
      window.gtag("event", "registration_start", { page_location: window.location.href });
    } else if (/login|sign in/i.test(label)) {
      window.gtag("event", "login_click", { page_location: window.location.href });
    }
  }, true);

  // Track successful job detail loads, not merely visits to an empty wrapper.
  if (/^\/jobs\/view\.html$/.test(window.location.pathname) || /^\/jobs\/[^/]+\/$/.test(window.location.pathname)) {
    var jobViewSent = false;
    window.pjaTrackJobView = function (job) {
      if (jobViewSent || !job) return;
      jobViewSent = true;
      window.pjaTrackEvent("job_detail_view", {
        job_id: String(job.id || "").slice(0, 80),
        job_title: String(job.title || "Job Vacancy").slice(0, 100),
        company: String(job.company || job.company_name || "Employer").slice(0, 100)
      });
    };
    // Generated static job pages already contain their title in the HTML.
    if (/^\/jobs\/[^/]+\/$/.test(window.location.pathname)) {
      var trackStaticJob = function () {
        var heading = document.querySelector("main h1, article h1, h1");
        if (heading && heading.textContent.trim()) {
          window.pjaTrackJobView({
            id: window.location.pathname.split("/").filter(Boolean).pop(),
            title: heading.textContent.trim()
          });
        }
      };
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", trackStaticJob, { once: true });
      else trackStaticJob();
    }
  }
})();