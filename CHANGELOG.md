# Changelog

## Unreleased

* Ship typo corrections and disposable domains as local text rules.
  Add `--domains-file FILE` for per-run additions and retain the
  built-in defaults when running the script without the data file.

## 1.0.0 - 2026-12-15

Initial release.

* Offline audit of one Klaviyo list, segment or profile CSV
  export, one profile per row. Only the email column is
  required; header matching is case-insensitive and accepts
  dashboard labels such as Email Address, Can Receive Email
  Marketing, Can Receive SMS Marketing, Phone Number and
  Last Click Date. A file with no email column is rejected
  with exit 2. Absent optional columns switch their checks
  off.
* Engagement is judged as of the newest date in the file by
  default, printed in every report, with `--as-of` to
  override, so the same export always audits the same way.
* Errors: missing email, invalid email syntax, duplicate
  email after case folding, suppressed profile still marked
  mailable, mailable profile with no consent flag, 7 or
  more bounces and still mailable, rows with more cells
  than the header.
* Warnings: obvious domain typos from a small built-in list
  (gmial.com, yahooo.com, hotmial.com and similar, with the
  likely correction), same inbox after plus-tag stripping,
  never-engaged profiles (at least `--min-received`
  received, default 5, no open, click or order ever,
  matching Klaviyo's Never Engaged definition), unengaged
  profiles (no engagement for at least `--unengaged-days`,
  default 90), open-only engagement (opens are weak
  evidence since Apple Mail Privacy Protection, clicks and
  orders are weighted higher), role addresses with their
  share of the list, disposable domains from a small
  built-in list, phone present with no SMS consent,
  invalid phone shape with international formats accepted,
  repeated bounces, bulk import smell (same-day same-source
  block), suppression fields that disagree, unknown consent
  values, missing, invalid, future or out-of-order dates,
  invalid received and bounce counts.
* Thresholds are inclusive: exactly 5 received and exactly
  90 days both count. A profile created inside the
  unengaged window is too new to judge and is never flagged
  for silence. A suppressed profile correctly excluded is
  clean. A buyer with any order on record is never a
  suppression candidate.
* Report: profiles, health score (100 minus (100 times
  errors plus 20 times warnings) divided by profiles,
  floored at 0), as-of date and source, mailable,
  suppressed, consented and buyer counts, never-engaged,
  unengaged and open-only counts, role share, disposable
  count, phone and SMS consent coverage, estimated active
  profiles now, suppression candidates and estimated active
  after cleaning (Klaviyo bills on active profiles and
  suppressed profiles do not count), by-source and
  top-domains breakdowns, top five fix codes, findings
  grouped by code with row, profile, message and fix hint.
* Flags: `--format text|json|csv`, `--json`, `--check`,
  `--strict`, `--fail-on error|warning|never`,
  `--unengaged-days`, `--min-received`, `--bulk-threshold`,
  `--as-of`, `--suppress-out` (writes suppression
  candidates for human review, sends nothing, buyers never
  included), `--verbose`, `--max-examples`, `--out`. Exit
  codes 0 clean at the fail level, 1 findings at or above
  it, 2 file or usage error.
* Samples: `samples/clean.csv` (8 profiles, health 100,
  exit 0), `samples/warnings-only.csv` (8 profiles,
  0 errors, 6 warnings, health 85, exit 0 by default and 1
  with `--strict`), `samples/sample.csv` (24 profiles,
  6 errors, 14 warnings, health 64, exit 1, 7 suppression
  candidates, estimated active profiles 19 falling to 12
  after cleaning).
* Judgment calls: opens are weak evidence and clicks and
  orders carry the engagement judgment; buyers are never
  suppression candidates; duplicates are reported both ways
  (exact is an error, plus-tag is a warning because plus
  addressing can be deliberate); typo and disposable lists
  are small and built in so nothing leaves the machine.
* Zero dependencies, Python 3.9 or newer. 114 tests.
