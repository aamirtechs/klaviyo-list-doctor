# klaviyo-list-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/klaviyo-list-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/klaviyo-list-doctor/issues)

A zero-dependency Python CLI that audits a Klaviyo list,
segment or profile CSV export offline. Klaviyo has no
pre-send validation: it suppresses a profile only after a
hard bounce or 7 consecutive soft bounces, so a bad address
is discovered by mailing it, while Gmail and Yahoo cap spam
complaints at 0.3 percent. Paid verification services check
mailboxes online. This tool does the offline half they skip:
consent, engagement, duplicates, suppression leakage and
the active profile bill, before the next send.

It runs on your own machine, in CI, or inside an agency
script, with no account, no API key and no network.
No email address leaves the machine, which matters when the
file is your whole customer list.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install klaviyo-list-doctor
```

Or run it straight from the source checkout:

```bash
python3 klaviyo_list_doctor.py samples/sample.csv
```

## Input

One profile per row. The only required column is `email`.
Optional columns the checks use when present: `first_name`,
`last_name`, `phone`, `consent` or `can_receive_email`,
`sms_consent` or `can_receive_sms`, `suppressed`,
`suppression_reason`, `created`, `last_open`, `last_click`,
`last_order`, `emails_received`, `bounce_count`,
`last_bounce`, `source`.

Header matching is case-insensitive and accepts the
dashboard export labels too, for example `Email Address`,
`Can Receive Email Marketing`, `Can Receive SMS Marketing`,
`Phone Number`, `Last Click Date` and `Signup Source`.
An optional column that is absent entirely switches its
checks off instead of flagging every row.

Engagement is judged as of the newest date in the file by
default, so the same export always audits the same way.
`--as-of YYYY-MM-DD` overrides it, and the report always
prints which date and source it used.

## Usage

```bash
# Audit a list export (exit 1 if any error is found)
python3 klaviyo_list_doctor.py list-export.csv

# CI gate: fail on warnings too
python3 klaviyo_list_doctor.py export.csv --strict

# A 120 day sunset window, stricter never-engaged minimum
python3 klaviyo_list_doctor.py export.csv --unengaged-days 120 --min-received 8

# Write suppression candidates for human review (sends nothing)
python3 klaviyo_list_doctor.py export.csv --suppress-out suppress.csv

# Machine-readable findings for a fixing spreadsheet
python3 klaviyo_list_doctor.py export.csv --format csv --out findings.csv
python3 klaviyo_list_doctor.py export.csv --json
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Klaviyo profile CSV path |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--unengaged-days DAYS` | `90` | Days with no engagement before a profile is unengaged; exactly this many counts |
| `--min-received N` | `5` | Emails received with no engagement before a profile is never engaged, Klaviyo's own Never Engaged minimum; exactly this many counts |
| `--bulk-threshold N` | `10` | Same-day same-source profiles needed to flag a bulk import smell, when they are also at least 20 percent of the export |
| `--as-of YYYY-MM-DD` | newest date in file | Judge engagement as of this date |
| `--domains-file FILE` | none | Add local typo corrections and disposable domains |
| `--suppress-out FILE` | none | Write suppression candidates (email, row, reasons) to this CSV; nothing is sent anywhere and buyers are never included |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `3` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing file,
or no email column, so the file is not a Klaviyo profile
export).

## Local domain rules

Run `python3 klaviyo_list_doctor.py export.csv --domains-file extra.txt`
to extend the [offline rules](klaviyo_list_doctor_data/domains.txt) for
one audit. Use one rule per line in a UTF-8 text file:

```text
# Misspelled domain followed by the suggested correction
typo exampl.test example.test
disposable temporary.test
```

Names are case insensitive. Blank lines and comments starting with
`#` are ignored. A local correction takes precedence for the same
misspelling. If you copy only the Python script, it falls back to
the built-in lists. A missing or malformed file explicitly passed to
`--domains-file` is an error (exit 2).

## Example

Real output from the bundled messy sample
(`samples/sample.csv`, 24 profiles):

```text
klaviyo-list-doctor 1.0.0
Profiles: 24
Health score: 64/100
Errors: 6  Warnings: 14
As of: 2026-12-10 (newest date in file)  Unengaged window: 90 days  Never-engaged minimum received: 5

Mailable: 21  Suppressed: 3  Consented: 20  Buyers: 2
Never engaged: 1  Unengaged: 2  Open-only: 1
Role addresses: 1 (4.2 percent)  Disposable domains: 1
With phone: 3  SMS consented: 2

Active profiles now (estimate): 19
Suppression candidates: 7
Estimated active after cleaning: 12 (36.8 percent lower)
Klaviyo bills on active profiles; suppressed profiles do not count.

Engagement by source:
  Source               Profiles Never engaged Unengaged Buyers Suppression candidates
  website                    11             1         2      2                      3
  import-aug                 10             0         0      0                      4
  checkout                    2             0         0      0                      0
  popup                       1             0         0      0                      0

Top domains:
  example.com: 19
  (none): 2
  gmial.com: 1
  partner-shop.example.com: 1
  mailinator.com: 1

Top fixes:
  unengaged x2
  invalid_email x1
  domain_typo x1
  duplicate_email x1
  duplicate_plus_tag x1
```

Every finding then prints with its row, the profile, what
is wrong, and a fix hint. The sample exits 1. Its 7
suppression candidates are the invalid address, the
gmial.com typo, the missing consent, the never-engaged and
unengaged profiles, the disposable domain and the profile
at the bounce limit. The buyer whose last order was in
January is flagged unengaged but is never put on the
suppression list.

The other bundled samples:

* `samples/clean.csv`: 8 profiles, 0 errors, 0 warnings,
  health 100/100, exit 0. It includes a suppressed profile
  correctly excluded, a buyer with an order and no opens,
  a plus-addressed profile, international phone numbers
  with SMS consent, and a one-day-old signup with no
  engagement yet, which is too new to judge and not
  flagged.
* `samples/warnings-only.csv`: 8 profiles, 0 errors,
  6 warnings (a role address, a disposable domain, an
  unengaged profile, an open-only profile, a phone with no
  SMS consent, and a plus-tag duplicate), health 85/100,
  exit 0 by default and exit 1 with `--strict`.

## What it checks

Errors:

* `missing_email`: a profile with no address, which cannot
  be mailed but can still count as an active profile.
* `invalid_email`: address syntax that cannot be a real
  mailbox (missing or doubled @, spaces, consecutive dots,
  implausible top level domain). Syntax only; this tool
  never claims a mailbox exists.
* `duplicate_email`: the same address again after case
  folding, so `CAROL@example.com` and `carol@example.com`
  are one person counted twice.
* `suppressed_in_mailable`: suppressed but still marked as
  able to receive email marketing, the suppression leakage
  a segment trusting the consent flag will mail again.
* `missing_consent`: a mailable profile with no consent
  flag recorded, so there is no consent proof to mail on.
* `bounce_limit_mailable`: 7 or more bounces and still
  mailable, at the point Klaviyo itself would suppress.
* `bad_row`: more cells than the header, the sign of an
  unquoted comma shifting the columns.

Warnings:

* `domain_typo`: an obvious typo of a common domain from
  a small built-in list, for example gmial.com, yahooo.com
  and hotmial.com, with the likely correction named.
* `duplicate_plus_tag`: the same inbox once the plus tag
  is removed (`dave+shop@` and `dave@`). Reported as a
  warning, not an error, because plus addressing can be
  deliberate.
* `never_engaged`: received at least `--min-received`
  emails (default 5) with no open, click or order ever,
  matching Klaviyo's own Never Engaged definition. A
  profile created inside the unengaged window is too new
  to judge and is never flagged.
* `unengaged`: last open, click or order at least
  `--unengaged-days` ago (default 90, exactly 90 counts).
* `open_only_engagement`: opens but no click or order
  ever after `--min-received` emails. Since Apple Mail
  Privacy Protection pre-fetches mail, an open can be a
  machine, not a person, so clicks and orders are weighted
  higher than opens throughout this tool.
* `role_address`: info, sales, support and similar local
  parts, with their share of the list in the summary.
  Shared inboxes rarely click and complain more.
* `disposable_domain`: a well known throwaway mailbox
  service from a small built-in list.
* `phone_no_sms_consent`: a phone number is present but
  SMS consent is not recorded as given, where the SMS
  consent column exists. A number collected for orders is
  not SMS marketing consent.
* `invalid_phone`: letters, fewer than 7 digits, or more
  than the 15 digit E.164 limit. International formats
  with a leading +, spaces, dashes and brackets pass.
* `repeated_bounces`: 3 to 6 bounces, on the way to the
  limit and to the bounce rate mailbox providers act on.
* `bulk_import_smell`: at least `--bulk-threshold`
  profiles (default 10) created on one day from one source
  and at least 20 percent of the export, the shape of a
  purchased or migrated list. One finding per block.
* `suppressed_without_reason`,
  `reason_without_suppression`: the suppression fields
  disagree with each other.
* `unknown_consent_value`: a consent value that is not a
  plain true or false or subscribed or unsubscribed.
* `missing_created`, `invalid_date`, `future_date`,
  `engagement_before_created`: dates that stop engagement
  being judged, or that hide an unengaged profile.
* `invalid_emails_received`, `invalid_bounce_count`:
  counts that are not whole numbers.

The summary also prints mailable, suppressed, consented
and buyer counts, never-engaged, unengaged and open-only
counts, role share, disposable count, phone and SMS
consent coverage, a by-source and top-domains breakdown,
and the billing estimate: active profiles now, suppression
candidates, and estimated active profiles after cleaning.
Klaviyo bills on active profiles and suppressed profiles
do not count, so the estimate is what the bill could fall
to after suppressing the candidates and merging exact
duplicates. It is an estimate from the export, not a
Klaviyo invoice.

## Engagement by source

When the export has a `source` column, the text table and
JSON `summary.engagement_by_source` show profiles, never
engaged, unengaged, buyers and suppression candidates for
each source. Blank values appear under `(blank)`. Without
the column, reports keep the original source counts only.

The table uses the same findings as the overall counts.
An inactive buyer can count as unengaged but is never a
suppression candidate. If the same address qualifies in
multiple sources, only the source of the row selected for
`--suppress-out` gets the candidate.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // profiles)
```

One error per profile scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* Opens are weak evidence. Apple Mail Privacy Protection
  records machine opens, so a profile with opens but no
  click or order ever is flagged `open_only_engagement`
  rather than counted as engaged and healthy. Clicks and
  orders carry the engagement judgment.
* A buyer is never a suppression candidate. Any profile
  with an order on record is excluded from
  `--suppress-out`, however old the order, because
  suppressing a customer to save a profile fee is how
  revenue gets lost. The profile can still be flagged
  unengaged for a sunset decision by a human.
* Duplicates are reported both ways. Exact after case
  folding is an error. The same inbox after plus-tag
  stripping is a warning, because plus addressing is
  legitimate for some people and the merge decision is
  theirs.
* Thresholds are inclusive: exactly 5 received with no
  engagement is never engaged, and exactly 90 days since
  the last engagement is unengaged. Both are configurable.
* Too new to judge: a profile created inside the
  unengaged window with a blank last open is not flagged,
  however many emails it has already received. New
  signups get the full window to engage.
* A suppressed profile correctly excluded (consent flag
  false) is clean and silent. Suppression leakage is only
  an error when the profile is still marked mailable.
  Engagement findings likewise skip suppressed and
  non-consented profiles, which are already out of the
  pool.
* The typo and disposable lists are small and local,
  on purpose. They catch the obvious cases offline with
  no network and no blocklist feed to go stale. They do
  not replace mailbox verification for the rest.
* `--suppress-out` writes a review file and sends
  nothing. Role addresses and plus-tag duplicates are not
  candidates, because both can be legitimate. Invalid,
  mistyped, disposable, missing-consent, bounce-limit,
  never-engaged and unengaged non-buyers are.
* The as-of date defaults to the newest date in the file
  rather than today, so re-running last month's export
  next month gives the same answer. The report prints
  the date and where it came from, and `--as-of`
  overrides.
* Optional columns that are absent entirely switch their
  checks off: no SMS consent column means no
  phone-without-consent findings, and likewise for
  consent, suppression, dates, counts, phone and source.

## Development

```bash
python3 -m unittest discover -s tests
```

118 tests, zero dependencies. Samples live in `samples/`
and are covered by the test suite, so the numbers in this
README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
