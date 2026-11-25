# WA-JS (vendored)

`wppconnect-wa.js` is **WA-JS v4.8.2** by the WPPConnect Team, Apache-2.0 (see `LICENSE`; licences of
the code bundled inside it are in `wppconnect-wa.js.LICENSE.txt`).

- Source: npm package `@wppconnect/wa-js@4.8.2`, file `dist/wppconnect-wa.js`
  (npm integrity `sha512-3xMNZt/rCrJKZBmfD428LsaGakYGvq4vNmH+AzKM2uf7x3/XL4tpyqKO/MtB7NFQmh8UlL957tGOu3i5iMOQqw==`)
- SHA-256 of `wppconnect-wa.js`: `b1a9c3c42357ad2a9fb7504f460c909dcf0e2b1ad8129abdb485f151164a4b10`
  (InviteKit checks this before loading the file into WhatsApp Web, and refuses a changed file)

InviteKit loads it into the WhatsApp Web window it opens, to check numbers and send each guest their
PDF through WhatsApp Web's own functions. Before loading, InviteKit sets `window.WPPConfig` so that:

| Setting | Value | Why |
|---|---|---|
| `disableGoogleAnalytics` | `true` | WA-JS otherwise reports usage to Google Analytics |
| `linkPreviewApiServers` | `[]` | otherwise link previews are fetched from third-party servers |
| `deviceName` | `false` | keep WhatsApp's own name for the linked device |
| `poweredBy` | `null` | no "powered by" label |
| `syncAllStatus` | `false` | do not sync everyone's status updates |

## Updating

When WhatsApp Web changes and sending stops working, a newer WA-JS usually fixes it:

1. `npm pack @wppconnect/wa-js@<version>` and unpack it
2. copy `dist/wppconnect-wa.js` and `dist/wppconnect-wa.js.LICENSE.txt` here
3. review it (at least: the web addresses it contains, and that the settings above still exist)
4. update the version and SHA-256 above and `WA_JS_SHA256` in `src/invitekit/whatsapp.py`
