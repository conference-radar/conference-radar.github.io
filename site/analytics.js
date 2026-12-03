// Visitor analytics with Microsoft Clarity, plus a cookie consent banner for visitors in Europe.
//
// Runs only on the live site, so local builds (`build.py --serve`) and previews are not counted.
// Clarity's own cookie setting is on (the default). Clarity itself sets no cookies and collects nothing
// for visits from the EEA, the UK and Switzerland until it receives a consent signal, so the banner is
// shown automatically only to visitors who appear to be in Europe (judged from the browser's time zone,
// which needs no lookup of the visitor's IP; an unknown or UTC time zone also gets the banner).
// The choice is kept for 180 days and sent with Clarity's Consent API v2 on every page load; ad storage
// is always denied. "Cookie settings" in the footer lets any visitor open the banner and opt in or out.
(function () {
  'use strict';

  var HOST = 'conference-radar.github.io';
  var CLARITY_ID = 'zn2zvs3252';
  var KEY = 'cr-consent';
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

  function signal(choice) {
    window.clarity('consentv2', { ad_Storage: 'denied', analytics_Storage: choice });
  }

  function stored() {
    try {
      var s = JSON.parse(localStorage.getItem(KEY) || 'null');
      if (s && (s.v === 'granted' || s.v === 'denied') && Date.now() - s.t < MAX_AGE) return s.v;
    } catch (e) {}
    return null;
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
      '<p>Conference Radar uses <strong>Microsoft Clarity</strong> to see how many people visit and how ' +
      'the site is used (page views, clicks, scrolling and session replays). Clarity uses cookies for ' +
      'this. Accept to allow them or Decline to turn them off. ' +
      '<a href="https://privacy.microsoft.com/privacystatement" rel="noopener" target="_blank">' +
      'Microsoft Privacy Statement</a></p>' +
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

  var settings = document.getElementById('cookie-settings');
  if (settings) {
    settings.hidden = false;
    settings.addEventListener('click', function () {
      show();
      banner.querySelector('button').focus();
    });
  }
})();
