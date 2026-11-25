# Security

InviteKit holds people's names and phone numbers, so a security problem in it matters even though
it runs only on your own computer. Thank you for reporting one.

## How to report

Please report it **privately**: on this repository's **Security** tab, choose **Report a
vulnerability**. Do not open a public issue, and do not include real guest lists or phone numbers;
made-up ones show the problem just as well.

Say what someone could do, and how (the steps, or a small project folder that shows it). You will
get an answer within a week, and we will agree on when the problem is made public, after a fix is
out.

## Which versions

Fixes go into the latest release. The editor's home page says when a newer version is out.

## What InviteKit promises

These are the things worth reporting when they do not hold:

- **The editor answers only on this computer.** It listens on `127.0.0.1`, refuses requests for any
  other host name, and every request to its API needs the secret token of that session, so other
  web pages you have open cannot use it.
- **It stays in its folder.** It opens only the invitations inside the folder it was started in (for
  the Windows app, `Documents\InviteKit`), and writes only there and in the folders you choose for
  the cards. (The folder chooser shows folder names anywhere, so that you can pick one.)
- **Nothing is uploaded.** Guest lists, phone numbers and cards leave the computer only as the
  WhatsApp messages you send yourself. The only other request is the check for a newer version,
  which sends nothing about you or your invitations.
- **The WhatsApp helper cannot be swapped.** The bundled WA-JS file is checked against its known
  SHA-256 checksum before it is loaded into WhatsApp Web, and a changed file is refused.
- **A shared `.invitekit` design is only a design.** Opening one cannot run code or write outside
  the new invitation's folder.

## Not covered here

- WhatsApp restricting an account that sends many messages: see [How the sending
  works](docs/GUIDE.md#how-the-sending-works).
- Problems in PyMuPDF, Playwright or WA-JS themselves: please report them to those projects too.
