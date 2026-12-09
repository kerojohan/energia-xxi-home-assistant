# Security and privacy review: `energia_xxi`

Scope: everything under `custom_components/energia_xxi/`, `tests/`, and
`.github/workflows/validate.yml` as of commit `f83e455`. Line numbers refer to
that commit.

Method: I read all of the code. I checked HA framework behavior against the
installed Home Assistant 2026.10.4 and the 2026.12.1 wheel, and the frontend
behavior against `home-assistant/frontend` (`ha-form-string.ts`). Timings come
from a local reproduction. Nothing was run against the real portal, and no
real credentials were used.

Severity scale:

- **High**: the integration breaks, or data is exposed without user action.
- **Medium**: exposure of personal data, loss of availability, or corruption
  of stored data, given a realistic trigger.
- **Low**: defense in depth, or a trigger that needs a compromised or
  misbehaving portal.
- **Info**: documented, not changed.

## Summary

| # | Finding | Severity | Status |
|---|---------|----------|--------|
| 1 | Credential fields use plain `str`, with no selector or autocomplete hints | Low | Fixed |
| 2 | Street address used as entry title, device name, statistic name, and in log lines | Medium | Fixed for new entries |
| 3 | No diagnostics redaction; aiohttp exception text (final URLs) chained into tracebacks | Low | Fixed |
| 4 | `rememberMe: "si"` requests a persistent portal session | Low | Reverted, accepted |
| 5 | Network errors and 5xx responses on the login POST become auth failures and start reauth | Medium | Fixed |
| 6 | Refresh button forces a full re-login on every press, with no cooldown | Medium | Fixed |
| 7 | Portal numbers (`nan`, `inf`, negative, huge) go straight into the cumulative sum | Medium | Fixed |
| 8 | Cumulative sum restarts at the portal's first row, so a sliding window corrupts the energy sum | Medium | Fixed |
| 9 | Reauth accepts credentials for a different account | Low | Fixed |
| 10 | Quadratic login-form regex on the event loop; no response-size cap; no explicit timeout | Medium | Fixed |
| 11 | CI uses mutable action refs (`@main`, `@master`) and unpinned `pip install` | Medium | Fixed |
| N1 | Statistics metadata lacks `mean_type` / `unit_class`; HA ≥ 2026.11 rejects it | **High** | Fixed |
| N2 | Number of period requests per update is set by the portal and unbounded | Low | Fixed |
| N3 | `actions/checkout` keeps the job token in `.git/config` | Low | Fixed |
| N4 | Platforms are forwarded before the first refresh | Low | Fixed |
| N5 | A 307/308 redirect on the login POST would re-send credentials | Low | Not fixed (documented) |
| N6 | Credentials are stored in plain text in `.storage/core.config_entries` | Info | Documented |
| N7 | Entity IDs of existing entries contain the address; `statistics_id` attribute contains the contract number | Info | Documented |
| N8 | Config-flow validation sessions stay open until HA stops | Info | Not fixed |
| N9 | Rows dated in the future are not rejected | Low | Not fixed |

## Verification

- 66 tests run against Home Assistant 2026.10.4, using
  `pytest-homeassistant-custom-component` with the in-memory recorder.
- Every fix has a test that failed before the fix and passes after it.
- The config flow form is also checked through HA's HTTP flow API, i.e. what
  the frontend receives.
- The response-size cap is checked against a real aiohttp server on
  localhost.
- No test harness for HA 2026.11 or 2026.12 is published yet (the newest,
  0.13.375, pins 2026.10.4). N1 was therefore also checked on HA 2026.12.1
  directly. Each tree's statistics import ran against HA's real
  `async_add_external_statistics`, with only the recorder queue mocked. The
  original code is rejected ("Statistics metadata must specify mean_type");
  the fixed code queues both statistics.
- hassfest ran locally from Home Assistant core sources at 2026.10.4 and
  2026.12.1. The 2026.12.1 run is what the CI container runs today. Both
  report 0 invalid integrations. A copy with an invalid manifest fails, so the
  run does check. 2026.12.1 adds three warnings about the brand images, which
  this work didn't touch: `dark_icon.png` is identical to `icon.png`, and the
  logos are 77 px tall, under the 128 px minimum.
- HACS validation was not run. It checks the GitHub repository itself
  (description, topics, releases), not just the files, and needs the GitHub
  API and the Docker image. The Docker daemon isn't available here.

## Findings

### 1. Credential fields use plain `str` (Low)

- `config_flow.py:40-41` (user step), `config_flow.py:85-86` (reauth step).
- **I disagree with part of this item.** The official frontend does not show
  this password unmasked. `ha-form-string.ts` masks any string field whose
  name contains `password`, `secret` or `token` (`MASKED_FIELDS`). The real
  gaps are smaller:
  - Masking depends on a name heuristic in one frontend.
  - There are no `autocomplete` hints, so password managers can't fill the
    fields reliably and browsers may offer to store the value as generic
    text.
- **Fix:**
  - Use `TextSelector(type=PASSWORD, autocomplete="current-password")` for
    the password.
  - Use `TextSelector(type=TEXT, autocomplete="username")` for the username.
    I chose `TEXT` over `EMAIL` on purpose: the portal field is `alias`,
    which isn't always an email address, and `EMAIL` would make the browser
    reject valid aliases.

### 2. Personal data in entry title, device and statistic names (Medium)

- `api.py:75-80`: `Contract.label` is `data-address`.
- That label then appears in:
  - the entry title (`config_flow.py:53`);
  - the device name (`sensor.py:40`, `button.py:34`);
  - statistic metadata names (`coordinator.py:58,81`);
  - entity IDs generated from the device name.
- HA also logs the title at INFO/WARNING level on setup retry and auth
  failure (`Config entry '<title>' for energia_xxi integration not ready
  yet`). So the street address reaches ordinary logs, screenshots and bug
  reports.
- **Fix:**
  - New entries get the title `Contrato ••••1234` (last four digits).
  - The contract picker still shows the address next to the masked number,
    because users with several supplies need it to choose. That form is
    transient and shown only to the logged-in account holder.
  - Existing titles, device names, entity IDs, unique IDs and statistic IDs
    are left alone.
  - Renaming an existing entry in the UI updates the device name and the
    statistic name on the next reload.

### 3. No diagnostics redaction; tracebacks may carry URLs (Low)

- There is no `diagnostics.py`, so nothing leaks through diagnostics today.
  But users have no safe alternative to pasting raw debug logs.
- Logging audit. The only log calls in the integration are:
  - `api.py:162` (`debug`): method, path without the query string, and the
    exception type. This is safe.
  - `coordinator.py:48` (`debug`, `exc_info=err`): logs the whole exception
    chain.
  - `config_flow.py:107` (`exception`): unexpected errors only.
- No code path logs HTML, cookies, form payloads or credentials.
- The gap is chaining. `api.py:169-170` raise `... from err`. aiohttp's
  `ClientResponseError` string includes the **final** URL after redirects.
  After an SSO redirect that URL can carry a one-time `ticket=` query
  parameter. Both `coordinator.py:48` and HA's own `"Full exception"` debug
  log at setup would print it.
- **Fix:**
  - Add `diagnostics.py`. It runs `async_redact_data` over the entry dict.
    The redacted keys include username, password, contract, unique ID, title,
    CUPS, address, holder, cookies and tokens.
  - Coordinator data is reduced to counts and date ranges. Daily kWh values
    are omitted because they reveal occupancy patterns.
  - Transport errors are re-raised `from None`, with only the exception type
    and HTTP status in the message.
  - `exc_info` is dropped from the coordinator's debug log.
  - `_LOGGER.exception` in the config flow is kept for genuinely unexpected
    errors; this is the HA convention. None of our exception messages embed
    response data.

### 4. `rememberMe: "si"` at login (Low)

- `api.py:208`.
- It asks the SSO for a long-lived session. The cookie jar is in memory, so
  nothing reaches disk. But a longer server-side session lifetime widens the
  window if a cookie or ticket ever leaks, and it registers a "remembered"
  login on the account.
- **Fix:** remove it.
- **Not verified against the live portal** (ground rules). My reasoning: it
  is a checkbox on the login form. Browsers omit unchecked checkboxes from
  the submission, so the server must already accept logins without it. If the
  portal turns out to require it, the symptom is an immediate `invalid_auth`
  at setup, which is easy to spot.
- **Reverted** at the owner's request: the login sends `rememberMe` again,
  as it did originally. The removal was never verified against the live
  portal, and the risk is accepted as Low. Cookies still live only in memory.

### 5. Transient errors reported as auth failures (Medium)

- `api.py:168-169`. Any `ClientError` or `TimeoutError` on the login POST
  raises `EnergiaXXIAuthError`. That includes the `ClientResponseError` from
  `raise_for_status()` on a 5xx.
- The coordinator then raises `ConfigEntryAuthFailed`. Polling stops and the
  user is asked to re-enter a correct password during a portal outage.
- **Fix:**
  - 401/403, or a re-served login form → `EnergiaXXIAuthError`.
  - 5xx, other HTTP errors, timeouts and connection errors →
    `EnergiaXXIError` (`UpdateFailed`, or `cannot_connect` in the flow).
- **One deliberate exception:** `TooManyRedirects` on the login POST stays an
  auth error. The original author added
  `test_login_redirect_loop_raises_auth_error` in `f83e455`, which suggests
  the portal really answers bad credentials with a redirect loop. That test
  now raises `TooManyRedirects` instead of a generic `ClientError`, to keep
  its intent without the over-broad behavior. If you know redirect loops also
  happen during outages, drop this exception.

### 6. Refresh button can hammer the login (Medium)

- `button.py:41-42` → `coordinator.py:38-40`. Every press calls
  `reset_authentication()`, so the next fetch does a full login: GET login
  page, then POST credentials.
- The coordinator's debouncer only merges presses within 10 s. A dashboard
  tap habit or an automation calling `button.press` can drive repeated logins
  and risk a CAPTCHA or account lockout.
- **Fix:**
  - Add a 5-minute cooldown per entry. A press during the cooldown raises a
    translated `HomeAssistantError` saying how long to wait.
  - Reuse the session. The client already re-authenticates by itself when
    the portal reports an expired session.
  - Force a fresh login only if the previous update failed.

### 7. Unvalidated numbers (Medium)

- `api.py:350,373,134`. `float()` accepts `nan`, `inf`, `1e308` and negative
  values. One `nan` in the cumulative sum (`coordinator.py:66-73`) poisons
  every later sum in the long-term statistics.
- **Fix:** validate in the parsers. A row is skipped (and logged at debug
  level with its date only) when any component fails these rules:
  - **Energy:** each component must be finite and ≥ 0, and the daily total
    must be ≤ 5,000 kWh. That is about 208 kW running continuously, far
    above any supply Energía XXI serves, yet far below garbage values.
    Negative energy is rejected because a retailer's daily consumption can't
    be negative.
  - **Bills:** must be finite with |amount| ≤ 100,000 EUR. **Negative bills
    are accepted**, because credit notes (abonos) are legitimate, and bills
    are stored as a mean, not summed.
- The coordinator applies the same energy check again before summing, so a
  future parser bug can't poison the running total.

### 8. Statistics sum is not anchored (Medium)

- `coordinator.py:64-75`. The sum restarts at 0 from the first row the portal
  returns.
- When the portal's history window slides forward by *k* days:
  - rows from day *k* onwards are re-imported with smaller sums;
  - the rows that dropped out of the window keep their old, larger sums.
- The stored sum then decreases at the boundary, and the Energy dashboard
  shows a large negative day.
- **Fix:** before importing, read the stored sum of the last row strictly
  before the batch's first day, and continue from there. A fresh install, or
  a batch that starts at or before the oldest stored row, starts from 0.
  - Fast path: `get_last_statistics`, for a pure append or a gap.
  - Otherwise: `statistics_during_period` over the two years before the
    first imported day.
- Re-importing the same window is idempotent. Tests cover a fresh import, an
  identical re-import, a forward slide and a gap.

### 9. Reauth doesn't verify the account (Low)

- `config_flow.py:73`. The returned contracts are discarded, so credentials
  for another account are saved. The entry then fails forever with "The
  configured contract was not found".
- **Fix:** reauth checks that `entry.data["contract"]` is among the new
  account's contracts and shows a `wrong_account` error if it isn't.

### 10. Parsing hardening (Medium)

- `api.py:196-200`. The login-form regex is quadratic in the number of
  `name=` attributes inside one unterminated tag. Measured: 70 KiB takes
  1.2 s and 140 KiB takes 4.7 s. Extrapolated: about 4 minutes at 1 MiB.
- It runs synchronously on HA's event loop, so a single malformed or
  malicious login page freezes all of Home Assistant.
- The regex also needs `name` before `value` and doesn't unescape entities.
- `api.py:158` reads the whole body with no size limit. There is no explicit
  timeout either; aiohttp's default is 300 s total.
- **Fix:**
  - Replace the regex with an `HTMLParser` subclass, keeping the allowlist
    (`location`, `loginurl`, `service`).
  - Stream bodies with a 5 MiB cap, checking `Content-Length` first.
  - Decode with `errors="replace"`.
  - Pass `ClientTimeout(total=60, connect=20)` on every request.
  - A size cap alone would **not** fix the regex: 5 MiB would still take
    more than an hour.

### 11. CI supply chain (Medium)

- `validate.yml`. `hacs/action@main` and `home-assistant/actions/hassfest@master`
  are mutable refs to third-party code. `actions/checkout@v4` and
  `actions/setup-python@v5` are mutable tags. `pip install aiohttp pytest ruff`
  is unpinned.
- `permissions: contents: read` limits the blast radius, but a compromised
  ref still runs arbitrary code in CI.
- **Fix:**
  - Pin all four actions to full commit SHAs, with the version in a comment.
  - Keep `permissions: contents: read`.
  - Add Dependabot for `github-actions`.
  - Install test tooling from a pinned `requirements_test.txt`.
- Pins chosen:
  - `checkout` v4.4.0 and `setup-python` v5.6.0: the latest releases in the
    majors already in use.
  - `hassfest` tag 2026.11.0: its `hassfest/` directory is identical to
    `master`.
  - `hacs/action` at a `main` commit: its newest tag is 22.5.0 (2022), so
    Dependabot can't track it and it needs manual bumps.
- **Residual risk:** both validators run container images by mutable tag
  (`ghcr.io/hacs/action:main`, and `ghcr.io/home-assistant/hassfest` with no
  tag). Pinning the action SHA doesn't pin those images. Pinning them would
  mean replacing the actions with `docker run image@sha256:…` steps, which I
  couldn't test from here.
- A test (`tests/test_repository.py`) fails if a workflow uses an unpinned
  action, a token that isn't read-only, or a checkout that keeps the token.

### N1. Statistics metadata rejected by HA ≥ 2026.11 (High, availability)

- `coordinator.py:55-63,78-85` pass the deprecated `has_mean` and no
  `mean_type`. The bill statistic also has no `unit_class`.
- HA 2026.10 logs a deprecation ("breaks in 2026.11"). HA 2026.12.1, the
  current release, raises `HomeAssistantError("Statistics metadata must
  specify mean_type")` from `async_add_external_statistics`.
- That raise happens inside `_async_update_data`, so every update fails. On
  current HA the integration never leaves setup retry. `hacs.json` allows
  these versions.
- **Fix:** pass `mean_type` (`NONE` for energy, `ARITHMETIC` for bills) and
  `unit_class` (`energy`, or `None` for EUR). The stored metadata is
  identical to what HA derived before.

### N2. Unbounded period fan-out (Low)

- `api.py:281-304` issues one POST per `<option>` in the period selector. A
  broken or malicious page could trigger thousands of requests per update.
- **Fix:** cap at 36 historical periods per update, which is far more than
  the portal shows. Extra periods are skipped and a debug message is logged.
- Unverified assumption: when the cap applies, the first 36 options in portal
  order are kept. That assumes the portal lists periods newest first.

### N3. Checkout keeps the job token (Low)

- By default, `actions/checkout` writes `GITHUB_TOKEN` into `.git/config`,
  where every later step (pip packages, third-party actions) can read it.
- **Fix:** `persist-credentials: false`.

### N4. Setup order (Low)

- `__init__.py:22-23` forwards platforms before
  `async_config_entry_first_refresh()`. On a first-refresh failure, HA moves
  to setup retry with platforms already set up.
- **Fix:** refresh first, so failure cleanly raises `ConfigEntryNotReady`
  (or starts reauth). Also pass `config_entry=` to the coordinator
  explicitly.

### N5. Credential re-send on a 307/308 redirect (Low, not fixed)

- aiohttp re-sends the request body on 307/308, even across origins
  (`aiohttp/client.py`, "For 307/308, always preserve the request body").
- If the portal itself answered the login POST with a 307 to another host,
  the credentials would follow. TLS rules out a network attacker, so this
  needs a compromised or misconfigured portal.
- Fixing it means following login redirects by hand
  (`allow_redirects=False`) with a host allowlist. That changes the login
  flow in ways I can't verify without the live portal, so it is left
  documented. It's a good candidate once someone can test against the real
  site.

### N6. Credentials at rest (Info)

- Username and password live in plain text in
  `.storage/core.config_entries`, like most HA cloud integrations; the portal
  offers no token-based API.
- Documented in `SECURITY.md` and the README, with advice to keep backups
  private.

### N7. Identifiers that stay (Info)

- Entity IDs of **existing** entries were generated from the address-based
  device name. Changing them would break automations, so they're left alone,
  and the README explains how to rename.
- The sensors' `statistics_id` attribute contains the contract number. The
  statistic IDs must not change, and the README relies on that attribute to
  help users find them. Kept.

### N8. Config-flow sessions (Info, not fixed)

- Each credential check in the config flow creates a `ClientSession` that HA
  closes only at shutdown, keeping that portal session's cookies in memory
  until then.
- Low impact, and fixing it isn't needed for any item above.

### N9. Future-dated rows (Low, not fixed)

- A row dated in the future would be imported as is.
- The anchoring in #8 copes with it, and the per-day bound in #7 limits its
  size. Rejecting it needs a "today" reference in the parser, which I didn't
  want to add without a real portal sample to check the date shift against.
