// Visitor analytics with Microsoft Clarity and Google Analytics 4, plus a cookie consent banner for
// visitors in Europe.
//
// Runs only on the live site, so local builds (`build.py --serve`) and previews are not counted.
// Clarity's own cookie setting is on (the default). Clarity itself sets no cookies and collects nothing
// for visits from the EEA, the UK and Switzerland until it receives a consent signal, so the banner is
// shown automatically only to visitors who appear to be in Europe (judged from the browser's time zone,
// which needs no lookup of the visitor's IP; an unknown or UTC time zone also gets the banner).
// The choice is kept for 180 days and sent with Clarity's Consent API v2 on every page load; ad storage
// is always denied. "Cookie settings" in the footer lets any visitor open the banner and opt in or out.
//
// Google's tag is not loaded at all until it is allowed (Google calls this basic consent mode): right away
// outside Europe, only after Accept in Europe, and never after Decline. Ad consent types stay denied.
// In the GA4 stream, "page changes based on browser history events" is switched off, because app.js
// rewrites the URL on every filter change and each rewrite would count as a page view.
(function () {
  'use strict';

  var HOST = 'conference-radar.github.io';
  var CLARITY_ID = 'zn2zvs3252';
  var GA_ID = 'G-HQLPWDV5R1';
  var KEY = 'cr-consent-2';
  // Choices made before Google Analytics was added. An old Decline still holds; an old Accept covered
  // Clarity only, so those visitors are asked again.
  var OLD_KEY = 'cr-consent';
  var MAX_AGE = 180 * 24 * 60 * 60 * 1000;
  // EEA territories whose time zones are not under Europe/.
  var EUROPE_EXTRA = [
    'Atlantic/Reykjavik', 'Atlantic/Canary', 'Atlantic/Madeira', 'Atlantic/Azores', 'Atlantic/Faroe',
    'Arctic/Longyearbyen', 'Africa/Ceuta', 'Asia/Nicosia', 'Asia/Famagusta', 'America/Cayenne',
    'America/Guadeloupe', 'America/Martinique', 'America/Marigot', 'America/St_Barthelemy',
    'Indian/Reunion', 'Indian/Mayotte'
  ];

  if (location.hostname !== HOST) return;

  // Standard Clarity tag. Calls made before the tag loads are queued.
  (function (c, l, a, r, i, t, y) {
    c[a] = c[a] || function () { (c[a].q = c[a].q || []).push(arguments); };
    t = l.createElement(r); t.async = 1; t.src = 'https://www.clarity.ms/tag/' + i;
    y = l.getElementsByTagName(r)[0]; y.parentNode.insertBefore(t, y);
  })(window, document, 'clarity', 'script', CLARITY_ID);

  // Standard Google tag, loaded on first use.
  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  var gaLoaded = false;

  function loadGa() {
    window['ga-disable-' + GA_ID] = false;
    if (gaLoaded) return;
    gaLoaded = true;
    gtag('consent', 'default', {
      ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied', analytics_storage: 'granted'
    });
    gtag('js', new Date());
    gtag('config', GA_ID);
    var t = document.createElement('script');
    t.async = true;
    t.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA_ID;
    document.head.appendChild(t);
  }

  function stopGa() {
    window['ga-disable-' + GA_ID] = true;
    document.cookie.split(';').forEach(function (c) {
      var name = c.split('=')[0].trim();
      if (name !== '_ga' && name.indexOf('_ga_') !== 0) return;
      document.cookie = name + '=; path=/; max-age=0';
      document.cookie = name + '=; path=/; max-age=0; domain=' + HOST;
    });
  }

  function signal(choice) {
    window.clarity('consentv2', { ad_Storage: 'denied', analytics_Storage: choice });
    if (choice === 'granted') loadGa(); else stopGa();
  }

  function read(key) {
    try {
      var s = JSON.parse(localStorage.getItem(key) || 'null');
      if (s && (s.v === 'granted' || s.v === 'denied') && Date.now() - s.t < MAX_AGE) return s.v;
    } catch (e) {}
    return null;
  }

  function stored() {
    return read(KEY) || (read(OLD_KEY) === 'denied' ? 'denied' : null);
  }

  function remember(choice) {
    try { localStorage.setItem(KEY, JSON.stringify({ v: choice, t: Date.now() })); } catch (e) {}
  }

  function inEurope() {
    var tz = '';
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) {}
    if (!tz || tz === 'UTC' || tz.indexOf('Etc/') === 0) return true;
    return tz.indexOf('Europe/') === 0 || EUROPE_EXTRA.indexOf(tz) !== -1;
  }

  var banner = null;

  function build() {
    banner = document.createElement('section');
    banner.className = 'consent';
    banner.setAttribute('aria-label', 'Cookie consent');
    banner.innerHTML =
      '<p>Conference Radar uses <strong>Microsoft Clarity</strong> and <strong>Google Analytics</strong> ' +
      'to see how many people visit, where they come from and how the site is used (page views, clicks, ' +
      'scrolling and session replays). Both use cookies for this. Accept to allow them or Decline to turn ' +
      'them off. <a href="https://privacy.microsoft.com/privacystatement" rel="noopener" target="_blank">' +
      'Microsoft Privacy Statement</a>, ' +
      '<a href="https://policies.google.com/technologies/partner-sites" rel="noopener" target="_blank">' +
      'how Google uses this data</a></p>' +
      '<div class="consent-actions">' +
      '<button type="button" class="btn small" data-choice="denied">Decline</button>' +
      '<button type="button" class="btn small primary" data-choice="granted">Accept</button>' +
      '</div>';
    banner.addEventListener('click', function (ev) {
      var b = ev.target.closest('button[data-choice]');
      if (!b) return;
      var choice = b.getAttribute('data-choice');
      remember(choice);
      signal(choice);
      banner.hidden = true;
    });
    document.body.appendChild(banner);
  }

  function show() {
    if (!banner) build();
    banner.hidden = false;
  }

  var choice = stored();
  if (choice) signal(choice);
  else if (inEurope()) show();
  else loadGa();

  var settings = document.getElementById('cookie-settings');
  if (settings) {
    settings.hidden = false;
    settings.addEventListener('click', function () {
      show();
      banner.querySelector('button').focus();
    });
  }
})();
