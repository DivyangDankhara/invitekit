// A stand-in for WA-JS (window.WPP), with only the functions InviteKit uses. Loaded by tests in place
// of the real bundle; it reports the settings InviteKit gave it and every "sent" document.
(() => {
  const report = (path, body) => fetch(path, { method: "POST", body: JSON.stringify(body) });
  report("/config", window.WPPConfig || null);
  window.WPP = {
    isReady: true,
    contact: {
      // numbers ending in ten zeros "do not use WhatsApp", like the stand-in page
      queryWidExists: async (id) => (id.startsWith("1") && id.endsWith("0000000000@c.us") ? null : { wid: { _serialized: id } }),
    },
    chat: {
      openChatBottom: async (wid) => { window.OPENED_CHAT = wid; return true; },
      sendFileMessage: async (wid, dataUrl, options) => {
        const bytes = atob(dataUrl.split(",")[1]).length;
        await report("/record", {
          phone: wid.split("@")[0], file: options.filename, caption: options.caption || "", size: bytes,
          type: options.type, mimetype: options.mimetype, opened: window.OPENED_CHAT === wid,
        });
        return { id: `true_${wid}_1`, ack: 1 };
      },
    },
  };
})();
