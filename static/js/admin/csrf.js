/* Stage 6: attach the same-origin admin-only synchronizer token to jQuery
 * XHR calls. Never attach it to cross-origin requests or public reset/login.
 * This JS is convenience only: the Flask admin gate is authoritative.
 */
(function () {
  'use strict';
  if (!window.jQuery) return;
  const meta = document.querySelector('meta[name="waterbill-admin-csrf"]');
  const token = meta && meta.getAttribute('content');
  if (!token) return;
  window.jQuery.ajaxPrefilter(function (options, original, xhr) {
    try {
      const url = new URL(options.url || '', window.location.href);
      const method = String(options.type || options.method || 'GET').toUpperCase();
      const adminEndpoint = /^\/(?:users(?:\/|$)|api\/users(?:\/|$)|api\/(?:branches|clusters|company)(?:\/|$)|auth\/(?:register\/(?:user|resend_verification_email)|reset_password|activate_or_deactivate_user)(?:\/|$))/.test(url.pathname);
      if (url.origin === window.location.origin && adminEndpoint &&
          /^(POST|PUT|PATCH|DELETE)$/.test(method)) {
        xhr.setRequestHeader('X-CSRF-Token', token);
      }
    } catch (error) {
      // Malformed URLs are not sent a security credential.
    }
  });
})();
