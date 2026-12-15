# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a second-file diff mode

Title: Add a diff mode comparing two list exports

Description: Add a `--diff OLD.csv` flag that compares two
exports by normalised email and reports profiles added,
profiles removed, and profiles whose consent, suppression
or engagement changed since the old export. A quarterly
list clean then answers "what changed since last quarter"
without a spreadsheet VLOOKUP session. The normal audit of
the new file still runs.

Difficulty: Medium

Acceptance criteria: diffing the sample against the clean
file lists the added and removed emails; a consent change
on a shared email is reported with old and new values;
JSON gains a `diff` block; running without `--diff` is
byte-identical to today; tests cover added, removed,
changed and unchanged.

## 2. Extend the typo and disposable lists from a data file

Title: Load domain typo and disposable lists from a data file

Description: The typo and disposable domain lists are small
and built in on purpose, but contributors keep finding new
obvious cases. Move both lists into a plain text data file
shipped with the package, keep the built-in defaults when
the file is absent, and add a `--domains-file` flag so a
store can supply its own additions without editing code.
No network fetching: the file is local, like everything
else in this tool.

Difficulty: Easy

Acceptance criteria: a fixture with a custom typo domain
in the data file warns with the mapped correction; a
missing data file falls back to the built-in lists; the
clean, warnings-only and sample files report exactly as
before; README and CHANGELOG note the flag; tests cover
the custom file, the fallback and a malformed line.

## 3. Report engagement by signup source

Title: Break never-engaged and unengaged counts down by source

Description: The summary counts profiles by source and
counts never-engaged profiles overall, but not together,
so a bad popup or partner source hides inside the total.
When a `source` column exists, report per source: profiles,
never engaged, unengaged, buyers and suppression
candidates, in the text and JSON reports. That is the
table that decides which signup source to fix or kill.

Difficulty: Easy

Acceptance criteria: a fixture with two sources reports
the exact per-source counts; files without the column
report exactly as before; JSON gains an
`engagement_by_source` block only when the column exists;
tests cover the two-source fixture and the absent column.

## 4. Warn on stale suppression reasons

Title: Flag suppressed profiles with no recent activity check

Description: Suppressed profiles are correctly excluded
from engagement findings, but a profile suppressed years
ago for a soft bounce reason may be a real customer who
later bought in store. Add an opt-in
`--review-suppressed-days` flag (default off, suggested
value 365 when set) that warns on profiles suppressed
with a bounce-style reason whose created date is older
than the threshold before the as-of date, so a human can
review them. Unsubscribe and spam complaint reasons are
never flagged: those suppressions are permanent.

Difficulty: Easy

Acceptance criteria: a fixture with an old bounce
suppression warns only when the flag is set; an old
unsubscribe never warns; recent suppressions never warn;
README documents the flag and the code; tests cover the
flag on, flag off and exact threshold age.
