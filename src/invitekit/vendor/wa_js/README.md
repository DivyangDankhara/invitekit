# WA-JS (vendored)

`wppconnect-wa.js` is **WA-JS v4.8.6** by the WPPConnect Team, Apache-2.0 (see `LICENSE`; licences of
the code bundled inside it are in `wppconnect-wa.js.LICENSE.txt`).

- Source: npm package `@wppconnect/wa-js@4.8.6`, file `dist/wppconnect-wa.js`
  (npm integrity `sha512-A9DVHdUPBjt+2jdvmeL2Svc4hivZ7pbCtOmWLhINLya+Z4PGipKtcJX3eI9Mja9kq/G7oaYtNRMxvayIGkxz9g==`)
- SHA-256 of `wppconnect-wa.js`: `7083613c1b5da452b13952ab9a3ca2479a737e447f3348d5e801326f890c42db`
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
