# Security policy

## Reporting a vulnerability

Please report vulnerabilities **privately** through GitHub's private
vulnerability reporting: open the repository's **Security** tab and choose
**Report a vulnerability**. Don't open a public issue for security problems.

Please include:

- what an attacker could do, and what they need first (for example, a
  compromised portal page or access to the Home Assistant host);
- steps to reproduce, using made-up data;
- the integration version and the Home Assistant version.

**Never include real credentials, CUPS, contract numbers, addresses, bills,
cookies or unredacted logs.** If a log is needed, use the integration's
diagnostics download (personal data is redacted) and check it before
attaching it.

Only the latest release is supported with fixes.

## How the integration handles your data

- **Credentials.** Your Energía XXI username and password are stored in
  Home Assistant's config entry storage (`.storage/core.config_entries`),
  in plain text, like most cloud integrations. The portal has no token-based
  API. Anyone with access to your Home Assistant configuration directory or
  its backups can read them, so keep backups private.
- **Unofficial endpoints.** There is no public Energía XXI API. The
  integration logs in to the customer portal at `https://www.energiaxxi.com`
  and reads private pages and endpoints, which can change without notice. It
  talks to no other host and sends no telemetry.
- **Session.** The login ticks the portal's "remember me" option, as a
  browser login would, so the portal may keep the session alive longer.
  Session cookies live only in memory and are never written to disk. The integration logs in
  again only when the portal reports that the session expired, or after a
  failed update, and the refresh button is limited to one press every
  5 minutes.
- **What is stored in Home Assistant.**
  - The contract number: it is the entry's unique ID and part of the
    statistic IDs.
  - Daily consumption and bill amounts, as long-term statistics.
  - New entries are named `Contrato ••••1234` instead of the supply address.
- **Logs.** The integration never logs credentials, cookies, form payloads
  or page contents. Errors carry only the exception type and HTTP status.
- **Diagnostics.** The diagnostics download redacts the following, and
  includes only counts and date ranges of the imported data:
  - username and password;
  - contract number and entry title;
  - CUPS, address and holder;
  - cookies and tokens.

The latest security review is in [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).
