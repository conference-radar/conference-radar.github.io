// Visitor analytics with Microsoft Clarity, behind a cookie consent banner.
//
// Runs only on the live site, so local builds (`build.py --serve`) and previews are not counted.
// The Clarity project has cookies turned off by default (Clarity settings -> Setup -> Cookies: off), so
// nothing is stored on a visitor's device until they press Accept. The choice is kept for 180 days and
// sent to Clarity with its Consent API v2 on every page load. Ad storage is always denied.
// "Cookie settings" in the footer opens the banner again so a visitor can change their mind.
(function () {
  'use strict';

  var HOST = 'conference-radar.github.io';
  var CLARITY_ID = 'zn2zvs3252';
  var KEY = 'cr-consent';
  var MAX_AGE = 180 * 24 * 60 * 60 * 1000;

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

  var banner = null;

  function build() {
    banner = document.createElement('section');
    banner.className = 'consent';
    banner.setAttribute('aria-label', 'Cookie consent');
    banner.innerHTML =
      '<p>Conference Radar uses <strong>Microsoft Clarity</strong> to see how many people visit and how ' +
      'the site is used (page views, clicks, scrolling and session replays). Clarity sets ' +
      'cookies only if you accept. <a href="https://privacy.microsoft.com/privacystatement" ' +
      'rel="noopener" target="_blank">Microsoft Privacy Statement</a></p>' +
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
  if (choice) signal(choice); else show();

  var settings = document.getElementById('cookie-settings');
  if (settings) {
    settings.hidden = false;
    settings.addEventListener('click', function () {
      show();
      banner.querySelector('button').focus();
    });
  }
})();
