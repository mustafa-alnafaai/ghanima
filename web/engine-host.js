/* Keeps the bundled claim engine configured while only the hidden host window is open. */
(function () {
  "use strict";
  const meta = function (name) {
    const node = document.querySelector('meta[name="' + name + '"]');
    return node ? node.content : "";
  };
  const extensionId = meta("gh-extension-id");
  const bridgeToken = meta("gh-bridge-token");
  const runtime = window.chrome && window.chrome.runtime ? window.chrome.runtime : null;
  let timer = null;
  let configured = false;

  function schedule() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(configure, configured ? 300000 : 5000);
  }

  function configure() {
    if (!runtime || typeof runtime.sendMessage !== "function" || !extensionId || !bridgeToken) {
      configured = false;
      schedule();
      return;
    }
    let settled = false;
    const finish = function (reply) {
      if (settled) return;
      settled = true;
      const error = runtime.lastError ? runtime.lastError.message : null;
      configured = !error && !!(reply && reply.ok);
      schedule();
    };
    try {
      runtime.sendMessage(
        extensionId,
        { action: "configure", token: bridgeToken },
        finish
      );
    } catch (err) {
      configured = false;
      schedule();
    }
  }

  configure();
})();
