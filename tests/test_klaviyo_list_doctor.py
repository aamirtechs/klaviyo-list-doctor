import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import klaviyo_list_doctor as doc

HEADER = ["email", "first_name", "last_name", "phone",
          "can_receive_email", "can_receive_sms", "suppressed",
          "suppression_reason", "created", "last_open",
          "last_click", "last_order", "emails_received",
          "bounce_count", "last_bounce", "source"]
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")
AS_OF = date(2026, 12, 10)


def base_row(**over):
    row = {h: "" for h in HEADER}
    row.update({
        "email": "alice@example.com", "first_name": "Alice",
        "can_receive_email": "true", "suppressed": "false",
        "created": "2026-06-01", "last_click": "2026-12-05",
        "emails_received": "10", "bounce_count": "0",
        "source": "website",
    })
    row.update(over)
    return row


def write_csv(rows, header=HEADER):
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for r in rows:
            if isinstance(r, dict):
                writer.writerow([r.get(h, "") for h in header])
            else:
                writer.writerow(r)
    return path


def audit_rows(rows, header=HEADER, **opts):
    path = write_csv(rows, header)
    try:
        loaded, _, col_for = doc.load_rows(path)
    finally:
        os.unlink(path)
    full = {"as_of": AS_OF}
    for field in doc.FIELD_HEADERS:
        if field not in ("email", "first_name", "last_name"):
            full["has_" + field + "_column"] = field in col_for
    full.update(opts)
    findings = doc.audit(loaded, full)
    return loaded, findings, full


def codes(findings):
    return [f.code for f in findings]


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = doc.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestDomainFiles(unittest.TestCase):
    def test_local_additions_are_per_run(self):
        source = write_csv([base_row(email="a@exampl.test"),
                            base_row(email="b@temporary.test"),
                            base_row(email="c@gmial.com")])
        self.addCleanup(os.unlink, source)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "extra.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# Extra domains\n\ntypo Exampl.test example.test\n"
                        "disposable temporary.test\n")
            code, out, err = run_main([source, "--json", "--domains-file", path])
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report["summary"]["disposable"], 1)
        messages = [f["message"] for f in report["findings"]
                    if f["code"] == "domain_typo"]
        self.assertEqual(len(messages), 2)
        self.assertTrue(any("example.test" in m for m in messages))
        self.assertIn("disposable_domain", [
            f["code"] for f in report["findings"]])
        _, plain, _ = run_main([source, "--json"])
        self.assertEqual(json.loads(plain)["summary"]["disposable"], 0)

    def test_packaged_data_matches_fallback(self):
        self.assertTrue(doc.DOMAINS_FILE.is_file())
        self.assertEqual(doc.load_domains(), (doc.DOMAIN_TYPOS,
                                              doc.DISPOSABLE_DOMAINS))

    def test_missing_package_file_uses_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(doc, "DOMAINS_FILE", Path(directory) / "missing"):
                typos, disposable = doc.load_domains()
        self.assertEqual(typos["gmial.com"], "gmail.com")
        self.assertIn("mailinator.com", disposable)

    def test_malformed_rule_reports_line(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "extra.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# Comment\ntypo missing-target.test\n")
            code, out, err = run_main([os.path.join(SAMPLES, "clean.csv"),
                                       "--domains-file", path])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("extra.txt:2", err)


class TestEmailSyntax(unittest.TestCase):
    def test_valid_plain(self):
        self.assertIsNone(doc.email_problem("alice@example.com"))

    def test_valid_plus_addressing(self):
        self.assertIsNone(
            doc.email_problem("alice+shop@example.com"))

    def test_valid_subdomain_and_hyphen(self):
        self.assertIsNone(
            doc.email_problem("a.b@my-shop.example.co.uk"))

    def test_missing_at(self):
        self.assertIsNotNone(doc.email_problem("not-an-email"))

    def test_two_ats(self):
        self.assertIsNotNone(doc.email_problem("a@b@example.com"))

    def test_space_inside(self):
        self.assertIsNotNone(doc.email_problem("a b@example.com"))

    def test_consecutive_dots(self):
        self.assertIsNotNone(doc.email_problem("a..b@example.com"))

    def test_leading_dot_local(self):
        self.assertIsNotNone(doc.email_problem(".a@example.com"))

    def test_trailing_dot_local(self):
        self.assertIsNotNone(doc.email_problem("a.@example.com"))

    def test_no_tld(self):
        self.assertIsNotNone(doc.email_problem("a@localhost"))

    def test_one_letter_tld(self):
        self.assertIsNotNone(doc.email_problem("a@example.c"))

    def test_numeric_tld(self):
        self.assertIsNotNone(doc.email_problem("a@example.123"))

    def test_blank(self):
        self.assertEqual(doc.email_problem("  "), "blank")

    def test_domain_typo_gmial(self):
        _, f, _ = audit_rows([base_row(email="bob@gmial.com")])
        self.assertIn("domain_typo", codes(f))

    def test_domain_typo_yahooo(self):
        _, f, _ = audit_rows([base_row(email="bob@yahooo.com")])
        self.assertIn("domain_typo", codes(f))

    def test_domain_typo_hotmial(self):
        _, f, _ = audit_rows([base_row(email="bob@hotmial.com")])
        self.assertIn("domain_typo", codes(f))

    def test_real_gmail_not_typo(self):
        _, f, _ = audit_rows([base_row(email="bob@gmail.com")])
        self.assertNotIn("domain_typo", codes(f))

    def test_typo_suggests_correction(self):
        _, f, _ = audit_rows([base_row(email="bob@gmial.com")])
        typo = [x for x in f if x.code == "domain_typo"][0]
        self.assertIn("gmail.com", typo.message)

    def test_invalid_email_is_error(self):
        _, f, _ = audit_rows([base_row(email="nope")])
        bad = [x for x in f if x.code == "invalid_email"]
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].severity, "error")

    def test_missing_email_is_error(self):
        _, f, _ = audit_rows([base_row(email="")])
        self.assertIn("missing_email", codes(f))


class TestDuplicates(unittest.TestCase):
    def test_exact_duplicate(self):
        rows = [base_row(), base_row(first_name="Copy")]
        _, f, _ = audit_rows(rows)
        self.assertIn("duplicate_email", codes(f))

    def test_uppercase_duplicate(self):
        rows = [base_row(email="CAROL@example.com"),
                base_row(email="carol@example.com")]
        _, f, _ = audit_rows(rows)
        self.assertIn("duplicate_email", codes(f))

    def test_duplicate_is_error_on_second_row_only(self):
        rows = [base_row(), base_row(), base_row()]
        _, f, _ = audit_rows(rows)
        dups = [x for x in f if x.code == "duplicate_email"]
        self.assertEqual([d.row for d in dups], [3, 4])

    def test_plus_tag_duplicate_is_warning(self):
        rows = [base_row(email="dave+shop@example.com"),
                base_row(email="dave@example.com")]
        _, f, _ = audit_rows(rows)
        self.assertIn("duplicate_plus_tag", codes(f))
        self.assertNotIn("duplicate_email", codes(f))
        warn = [x for x in f
                if x.code == "duplicate_plus_tag"][0]
        self.assertEqual(warn.severity, "warning")

    def test_two_plus_tags_same_inbox(self):
        rows = [base_row(email="dave+a@example.com"),
                base_row(email="dave+b@example.com")]
        _, f, _ = audit_rows(rows)
        self.assertIn("duplicate_plus_tag", codes(f))

    def test_single_plus_address_clean(self):
        _, f, _ = audit_rows(
            [base_row(email="dave+shop@example.com")])
        self.assertEqual(f, [])

    def test_different_domains_not_duplicates(self):
        rows = [base_row(email="dave@example.com"),
                base_row(email="dave@example.org")]
        _, f, _ = audit_rows(rows)
        self.assertNotIn("duplicate_email", codes(f))
        self.assertNotIn("duplicate_plus_tag", codes(f))

    def test_normalized_strips_plus_and_case(self):
        self.assertEqual(
            doc.normalized_email("Dave+Shop@Example.COM"),
            "dave@example.com")

    def test_normalized_keeps_plus_when_asked(self):
        self.assertEqual(
            doc.normalized_email("Dave+Shop@Example.COM",
                                 strip_plus=False),
            "dave+shop@example.com")


class TestConsentAndSuppression(unittest.TestCase):
    def test_suppressed_in_mailable_is_error(self):
        _, f, _ = audit_rows([base_row(
            suppressed="true", suppression_reason="hard bounce")])
        hit = [x for x in f
               if x.code == "suppressed_in_mailable"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].severity, "error")

    def test_suppressed_correctly_excluded_clean(self):
        _, f, _ = audit_rows([base_row(
            can_receive_email="false", suppressed="true",
            suppression_reason="unsubscribe")])
        self.assertEqual(f, [])

    def test_missing_consent_is_error(self):
        _, f, _ = audit_rows([base_row(can_receive_email="")])
        self.assertIn("missing_consent", codes(f))

    def test_consent_false_not_missing(self):
        _, f, _ = audit_rows([base_row(
            can_receive_email="false")])
        self.assertNotIn("missing_consent", codes(f))

    def test_unknown_consent_value_warns(self):
        _, f, _ = audit_rows([base_row(
            can_receive_email="pending")])
        self.assertIn("unknown_consent_value", codes(f))
        self.assertNotIn("missing_consent", codes(f))

    def test_subscribed_counts_as_consent(self):
        _, f, _ = audit_rows([base_row(
            can_receive_email="subscribed")])
        self.assertEqual(f, [])

    def test_suppressed_without_reason_warns(self):
        _, f, _ = audit_rows([base_row(
            can_receive_email="false", suppressed="true")])
        self.assertIn("suppressed_without_reason", codes(f))

    def test_reason_without_suppression_warns(self):
        _, f, _ = audit_rows([base_row(
            suppression_reason="hard bounce")])
        self.assertIn("reason_without_suppression", codes(f))

    def test_suppressed_word_value_means_suppressed(self):
        rows, f, _ = audit_rows([base_row(
            can_receive_email="false",
            suppressed="hard bounce",
            suppression_reason="hard bounce")])
        self.assertIs(rows[0]["_suppressed"], True)
        self.assertEqual(f, [])

    def test_no_consent_column_no_missing_consent(self):
        header = ["email", "created", "last_click"]
        rows = [{"email": "a@example.com",
                 "created": "2026-06-01",
                 "last_click": "2026-12-05"}]
        _, f, _ = audit_rows(rows, header=header)
        self.assertNotIn("missing_consent", codes(f))


class TestEngagement(unittest.TestCase):
    def never_row(self, **over):
        row = base_row(created="2026-01-15", last_click="",
                       emails_received="12")
        row.update(over)
        return row

    def test_never_engaged_flagged(self):
        _, f, _ = audit_rows([self.never_row()])
        self.assertIn("never_engaged", codes(f))

    def test_never_engaged_exactly_five_received(self):
        _, f, _ = audit_rows(
            [self.never_row(emails_received="5")])
        self.assertIn("never_engaged", codes(f))

    def test_never_engaged_four_received_clean(self):
        _, f, _ = audit_rows(
            [self.never_row(emails_received="4")])
        self.assertNotIn("never_engaged", codes(f))

    def test_never_engaged_min_received_flag(self):
        _, f, _ = audit_rows(
            [self.never_row(emails_received="7")],
            min_received=10)
        self.assertNotIn("never_engaged", codes(f))

    def test_too_new_blank_engagement_not_flagged(self):
        _, f, _ = audit_rows([base_row(
            created="2026-12-01", last_click="",
            emails_received="9")])
        self.assertNotIn("never_engaged", codes(f))
        self.assertNotIn("unengaged", codes(f))

    def test_exactly_ninety_days_old_never_engaged(self):
        # 2026-09-11 to 2026-12-10 is exactly 90 days.
        _, f, _ = audit_rows([base_row(
            created="2026-09-11", last_click="",
            emails_received="5")])
        self.assertIn("never_engaged", codes(f))

    def test_eighty_nine_days_old_not_flagged(self):
        _, f, _ = audit_rows([base_row(
            created="2026-09-12", last_click="",
            emails_received="5")])
        self.assertNotIn("never_engaged", codes(f))

    def test_open_counts_against_never_engaged(self):
        _, f, _ = audit_rows([self.never_row(
            last_open="2026-12-01")])
        self.assertNotIn("never_engaged", codes(f))

    def test_order_counts_against_never_engaged(self):
        _, f, _ = audit_rows([self.never_row(
            last_order="2026-12-01")])
        self.assertNotIn("never_engaged", codes(f))

    def test_unengaged_flagged(self):
        _, f, _ = audit_rows([base_row(
            created="2025-06-01", last_click="2026-08-01",
            emails_received="20")])
        self.assertIn("unengaged", codes(f))

    def test_unengaged_exactly_ninety_days(self):
        _, f, _ = audit_rows([base_row(
            created="2025-06-01", last_click="2026-09-11",
            emails_received="20")])
        self.assertIn("unengaged", codes(f))

    def test_unengaged_eighty_nine_days_clean(self):
        _, f, _ = audit_rows([base_row(
            created="2025-06-01", last_click="2026-09-12",
            emails_received="20")])
        self.assertNotIn("unengaged", codes(f))

    def test_unengaged_window_configurable(self):
        _, f, _ = audit_rows([base_row(
            created="2025-06-01", last_click="2026-10-01",
            emails_received="20")], unengaged_days=30)
        self.assertIn("unengaged", codes(f))

    def test_recent_click_not_unengaged(self):
        _, f, _ = audit_rows([base_row()])
        self.assertEqual(f, [])

    def test_buyer_no_opens_recent_order_clean(self):
        _, f, _ = audit_rows([base_row(
            last_click="", last_order="2026-12-03")])
        self.assertEqual(f, [])

    def test_open_only_engagement_warns(self):
        _, f, _ = audit_rows([base_row(
            created="2026-01-15", last_open="2026-12-09",
            last_click="", emails_received="9")])
        self.assertIn("open_only_engagement", codes(f))

    def test_open_only_message_mentions_apple_mpp(self):
        _, f, _ = audit_rows([base_row(
            created="2026-01-15", last_open="2026-12-09",
            last_click="", emails_received="9")])
        hit = [x for x in f
               if x.code == "open_only_engagement"][0]
        self.assertIn("Apple Mail Privacy Protection", hit.fix)

    def test_click_beats_open_only(self):
        _, f, _ = audit_rows([base_row(
            created="2026-01-15", last_open="2026-12-09",
            last_click="2026-12-01", emails_received="9")])
        self.assertNotIn("open_only_engagement", codes(f))

    def test_suppressed_profile_no_engagement_finding(self):
        _, f, _ = audit_rows([self.never_row(
            can_receive_email="false", suppressed="true",
            suppression_reason="unsubscribe")])
        self.assertNotIn("never_engaged", codes(f))

    def test_unconsented_profile_no_engagement_finding(self):
        _, f, _ = audit_rows([self.never_row(
            can_receive_email="false")])
        self.assertNotIn("never_engaged", codes(f))

    def test_zero_received_not_unengaged(self):
        _, f, _ = audit_rows([base_row(
            created="2025-06-01", last_click="2026-01-01",
            emails_received="0")])
        self.assertNotIn("unengaged", codes(f))


class TestRoleDisposablePhoneBounce(unittest.TestCase):
    def test_role_info(self):
        _, f, _ = audit_rows([base_row(email="info@shop.com")])
        self.assertIn("role_address", codes(f))

    def test_role_sales_and_support(self):
        rows = [base_row(email="sales@shop.com"),
                base_row(email="support@shop.com")]
        _, f, _ = audit_rows(rows)
        self.assertEqual(codes(f).count("role_address"), 2)

    def test_role_with_plus_tag(self):
        _, f, _ = audit_rows(
            [base_row(email="info+orders@shop.com")])
        self.assertIn("role_address", codes(f))

    def test_person_name_not_role(self):
        _, f, _ = audit_rows([base_row(email="alice@shop.com")])
        self.assertNotIn("role_address", codes(f))

    def test_disposable_domain(self):
        _, f, _ = audit_rows(
            [base_row(email="judy@mailinator.com")])
        self.assertIn("disposable_domain", codes(f))

    def test_phone_no_sms_consent(self):
        _, f, _ = audit_rows([base_row(
            phone="+44 20 7946 0958", can_receive_sms="false")])
        self.assertIn("phone_no_sms_consent", codes(f))

    def test_phone_with_sms_consent_clean(self):
        _, f, _ = audit_rows([base_row(
            phone="+44 20 7946 0958", can_receive_sms="true")])
        self.assertEqual(f, [])

    def test_international_phone_formats_clean(self):
        for phone in ("+1 (415) 555-0132", "+61 2 5550 1234",
                      "+92 300 1234567", "0044 20 7946 0958"):
            _, f, _ = audit_rows([base_row(
                phone=phone, can_receive_sms="true")])
            self.assertNotIn("invalid_phone", codes(f), phone)

    def test_short_phone_invalid(self):
        _, f, _ = audit_rows([base_row(
            phone="123", can_receive_sms="true")])
        self.assertIn("invalid_phone", codes(f))

    def test_phone_with_letters_invalid(self):
        _, f, _ = audit_rows([base_row(
            phone="call-me", can_receive_sms="true")])
        self.assertIn("invalid_phone", codes(f))

    def test_no_phone_no_sms_finding(self):
        _, f, _ = audit_rows([base_row(can_receive_sms="false")])
        self.assertNotIn("phone_no_sms_consent", codes(f))

    def test_bounce_limit_is_error(self):
        _, f, _ = audit_rows([base_row(bounce_count="7")])
        hit = [x for x in f
               if x.code == "bounce_limit_mailable"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].severity, "error")

    def test_repeated_bounces_warn(self):
        _, f, _ = audit_rows([base_row(bounce_count="3")])
        self.assertIn("repeated_bounces", codes(f))

    def test_two_bounces_clean(self):
        _, f, _ = audit_rows([base_row(bounce_count="2")])
        self.assertEqual(f, [])

    def test_suppressed_bouncer_not_flagged(self):
        _, f, _ = audit_rows([base_row(
            bounce_count="9", can_receive_email="false",
            suppressed="true",
            suppression_reason="hard bounce")])
        self.assertNotIn("bounce_limit_mailable", codes(f))


class TestDatesAndCounts(unittest.TestCase):
    def test_invalid_created_warns(self):
        _, f, _ = audit_rows([base_row(created="not a date")])
        self.assertIn("invalid_date", codes(f))

    def test_missing_created_warns(self):
        _, f, _ = audit_rows([base_row(created="")])
        self.assertIn("missing_created", codes(f))

    def test_future_click_warns(self):
        _, f, _ = audit_rows([base_row(
            last_click="2027-01-01")])
        self.assertIn("future_date", codes(f))

    def test_engagement_before_created_warns(self):
        _, f, _ = audit_rows([base_row(
            created="2026-06-01", last_click="2026-01-01",
            emails_received="1")])
        self.assertIn("engagement_before_created", codes(f))

    def test_invalid_received_warns(self):
        _, f, _ = audit_rows([base_row(emails_received="many")])
        self.assertIn("invalid_emails_received", codes(f))

    def test_negative_received_warns(self):
        _, f, _ = audit_rows([base_row(emails_received="-3")])
        self.assertIn("invalid_emails_received", codes(f))

    def test_invalid_bounce_count_warns(self):
        _, f, _ = audit_rows([base_row(bounce_count="lots")])
        self.assertIn("invalid_bounce_count", codes(f))

    def test_parse_date_formats(self):
        self.assertEqual(doc.parse_date("2026-12-10"),
                         date(2026, 12, 10))
        self.assertEqual(doc.parse_date("2026-12-10T09:30:00Z"),
                         date(2026, 12, 10))
        self.assertEqual(doc.parse_date("12/10/2026"),
                         date(2026, 12, 10))
        self.assertIsNone(doc.parse_date("yesterday"))
        self.assertIsNone(doc.parse_date(""))

    def test_bad_row_extra_cells(self):
        path = write_csv([["a@example.com", "extra", "cells"]],
                         header=["email"])
        try:
            loaded, _, col_for = doc.load_rows(path)
        finally:
            os.unlink(path)
        f = doc.audit(loaded, {"as_of": AS_OF})
        self.assertIn("bad_row", codes(f))


class TestBulkImport(unittest.TestCase):
    def bulk_rows(self, n, total_extra=0):
        rows = [base_row(email="bulk%d@example.com" % i,
                         created="2026-08-01",
                         source="import-aug")
                for i in range(n)]
        rows += [base_row(email="solo%d@example.com" % i,
                          created="2026-0%d-01" % (i % 9 + 1),
                          source="website")
                 for i in range(total_extra)]
        return rows

    def test_bulk_block_flagged_once(self):
        _, f, _ = audit_rows(self.bulk_rows(10, 10))
        hits = [x for x in f if x.code == "bulk_import_smell"]
        self.assertEqual(len(hits), 1)
        self.assertIn("import-aug", hits[0].message)

    def test_small_block_not_flagged(self):
        _, f, _ = audit_rows(self.bulk_rows(5, 5))
        self.assertNotIn("bulk_import_smell", codes(f))

    def test_block_under_share_not_flagged(self):
        _, f, _ = audit_rows(self.bulk_rows(10, 60))
        self.assertNotIn("bulk_import_smell", codes(f))

    def test_bulk_threshold_flag(self):
        _, f, _ = audit_rows(self.bulk_rows(5, 5),
                             bulk_threshold=5)
        self.assertIn("bulk_import_smell", codes(f))

    def test_same_day_different_sources_not_bulk(self):
        rows = [base_row(email="u%d@example.com" % i,
                         created="2026-08-01",
                         source="source-%d" % i)
                for i in range(12)]
        _, f, _ = audit_rows(rows)
        self.assertNotIn("bulk_import_smell", codes(f))


class TestSuppressOutAndSummary(unittest.TestCase):
    def test_candidate_counted_once_across_sources(self):
        rows = [base_row(email="same@example.com", source="  ",
                         last_click=""),
                base_row(email="SAME@example.com", source="form",
                         last_click="")]
        loaded, findings, opts = audit_rows(rows)
        summary = doc.summarize(loaded, findings, opts)
        groups = summary["engagement_by_source"]
        self.assertEqual(groups["(blank)"]["suppress_candidates"], 1)
        self.assertEqual(groups["form"]["suppress_candidates"], 0)
        for field in ("profiles", "never_engaged", "unengaged",
                      "buyers", "suppress_candidates"):
            self.assertEqual(sum(g[field] for g in groups.values()),
                             summary[field])

    def test_source_alias_with_no_rows(self):
        loaded, findings, opts = audit_rows([], header=["email", "origin"])
        summary = doc.summarize(loaded, findings, opts)
        self.assertEqual(summary["engagement_by_source"], {})

    def test_buyer_never_suppress_candidate(self):
        rows = [base_row(created="2025-05-01", last_click="",
                         last_order="2026-01-20",
                         emails_received="30")]
        loaded, f, _ = audit_rows(rows)
        self.assertIn("unengaged", codes(f))
        self.assertEqual(doc.suppress_candidates(loaded, f), [])

    def test_never_engaged_is_candidate(self):
        rows = [base_row(created="2026-01-15", last_click="",
                         emails_received="12")]
        loaded, f, _ = audit_rows(rows)
        cands = doc.suppress_candidates(loaded, f)
        self.assertEqual(len(cands), 1)
        self.assertIn("never_engaged", cands[0]["codes"])

    def test_invalid_and_typo_are_candidates(self):
        rows = [base_row(email="bad"),
                base_row(email="bob@gmial.com")]
        loaded, f, _ = audit_rows(rows)
        emails = [c["email"] for c in
                  doc.suppress_candidates(loaded, f)]
        self.assertEqual(emails, ["bad", "bob@gmial.com"])

    def test_role_address_not_candidate(self):
        rows = [base_row(email="info@shop.com")]
        loaded, f, _ = audit_rows(rows)
        self.assertEqual(doc.suppress_candidates(loaded, f), [])

    def test_already_suppressed_not_candidate(self):
        rows = [base_row(email="judy@mailinator.com",
                         can_receive_email="false",
                         suppressed="true",
                         suppression_reason="manual")]
        loaded, f, _ = audit_rows(rows)
        self.assertEqual(doc.suppress_candidates(loaded, f), [])

    def test_summary_active_estimate(self):
        rows = [base_row(email="a@example.com"),
                base_row(email="b@example.com",
                         can_receive_email="false",
                         suppressed="true",
                         suppression_reason="unsubscribe"),
                base_row(email="c@example.com",
                         created="2026-01-15", last_click="",
                         emails_received="12")]
        loaded, f, opts = audit_rows(rows)
        s = doc.summarize(loaded, f, opts)
        self.assertEqual(s["active_profiles_now"], 2)
        self.assertEqual(s["suppress_candidates"], 1)
        self.assertEqual(
            s["estimated_active_after_cleaning"], 1)
        self.assertEqual(s["estimated_reduction_percent"],
                         "50.0")

    def test_summary_role_share(self):
        rows = [base_row(email="info@shop.com"),
                base_row(email="alice@example.com")]
        loaded, f, opts = audit_rows(rows)
        s = doc.summarize(loaded, f, opts)
        self.assertEqual(s["role_addresses"], 1)
        self.assertEqual(s["role_share_percent"], "50.0")

    def test_health_score_formula(self):
        rows = [base_row(email="bad")] + [
            base_row(email="u%d@example.com" % i,
                     source="source-%d" % i)
            for i in range(9)]
        loaded, f, opts = audit_rows(rows)
        s = doc.summarize(loaded, f, opts)
        self.assertEqual(s["errors"], 1)
        self.assertEqual(s["health_score"], 90)


class TestCliAndSamples(unittest.TestCase):
    def sample(self, name):
        return os.path.join(SAMPLES, name)

    def test_engagement_by_source(self):
        rows = [
            base_row(email="a@example.com", last_click=""),
            base_row(email="b@example.com", last_click="",
                     last_order="2026-08-01", source=" website "),
            base_row(email="c@example.com", last_click="",
                     can_receive_email="false", suppressed="true",
                     suppression_reason="manual"),
            base_row(email="d@example.com", source="popup",
                     last_click="2026-07-01"),
            base_row(email="e@example.com", last_order="2026-12-01"),
            base_row(email="f@example.com", source="popup",
                     last_click="2026-06-15"),
        ]
        path = write_csv(rows)
        self.addCleanup(os.unlink, path)
        args = [path, "--as-of", AS_OF.isoformat()]
        code, out, _ = run_main(args + ["--json"])
        self.assertEqual(code, 0)
        summary = json.loads(out)["summary"]
        self.assertEqual(summary["sources"], {"website": 4, "popup": 2})
        self.assertEqual(summary["engagement_by_source"], {
            "website": {"profiles": 4, "never_engaged": 1,
                        "unengaged": 1, "buyers": 2,
                        "suppress_candidates": 1},
            "popup": {"profiles": 2, "never_engaged": 0,
                      "unengaged": 2, "buyers": 0,
                      "suppress_candidates": 2},
        })
        code, out, _ = run_main(args)
        self.assertEqual(code, 0)
        table = out.split("Engagement by source:\n")[1]
        self.assertEqual([line.split() for line in table.splitlines()[1:3]],
                         [["website", "4", "1", "1", "2", "1"],
                          ["popup", "2", "0", "2", "0", "2"]])

    def test_no_source_column_keeps_original_breakdown(self):
        header = [h for h in HEADER if h != "source"]
        path = write_csv([base_row()], header)
        self.addCleanup(os.unlink, path)
        code, out, _ = run_main([path, "--json"])
        self.assertEqual(code, 0)
        summary = json.loads(out)["summary"]
        self.assertNotIn("engagement_by_source", summary)
        self.assertEqual(summary["sources"], {"(blank)": 1})
        code, out, _ = run_main([path])
        self.assertEqual(code, 0)
        self.assertNotIn("Engagement by source:", out)
        self.assertIn("By source:\n  (blank): 1\n\nTop domains:", out)

    def test_clean_sample(self):
        code, out, _ = run_main([self.sample("clean.csv")])
        self.assertEqual(code, 0)
        self.assertIn("Profiles: 8", out)
        self.assertIn("Health score: 100/100", out)
        self.assertIn("Errors: 0  Warnings: 0", out)

    def test_warnings_only_sample(self):
        code, out, _ = run_main(
            [self.sample("warnings-only.csv")])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 85/100", out)
        self.assertIn("Errors: 0  Warnings: 6", out)

    def test_warnings_only_strict_fails(self):
        code, _, _ = run_main(
            [self.sample("warnings-only.csv"), "--strict"])
        self.assertEqual(code, 1)

    def test_sample_counts(self):
        code, out, _ = run_main([self.sample("sample.csv")])
        self.assertEqual(code, 1)
        self.assertIn("Profiles: 24", out)
        self.assertIn("Health score: 64/100", out)
        self.assertIn("Errors: 6  Warnings: 14", out)
        self.assertIn("Active profiles now (estimate): 19", out)
        self.assertIn("Suppression candidates: 7", out)
        self.assertIn(
            "Estimated active after cleaning: 12", out)

    def test_sample_fail_on_never(self):
        code, _, _ = run_main(
            [self.sample("sample.csv"), "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_sample_fail_on_warning(self):
        code, _, _ = run_main(
            [self.sample("warnings-only.csv"),
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_check_flag(self):
        code, _, _ = run_main(
            [self.sample("sample.csv"), "--check"])
        self.assertEqual(code, 1)
        code, _, _ = run_main(
            [self.sample("warnings-only.csv"), "--check"])
        self.assertEqual(code, 0)

    def test_json_output(self):
        code, out, _ = run_main(
            [self.sample("sample.csv"), "--json"])
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["tool"], "klaviyo-list-doctor")
        self.assertEqual(data["summary"]["profiles"], 24)
        self.assertEqual(data["summary"]["health_score"], 64)
        self.assertEqual(len(data["findings"]), 20)
        self.assertEqual(
            set(data["findings"][0]),
            {"severity", "code", "row", "profile", "message",
             "fix"})

    def test_csv_format(self):
        code, out, _ = run_main(
            [self.sample("sample.csv"), "--format", "csv"])
        self.assertEqual(code, 1)
        lines = out.strip().splitlines()
        self.assertEqual(
            lines[0], "severity,code,row,profile,message,fix")
        self.assertEqual(len(lines), 21)

    def test_suppress_out_file(self):
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            code, _, _ = run_main(
                [self.sample("sample.csv"),
                 "--suppress-out", path])
            self.assertEqual(code, 1)
            with open(path, encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        finally:
            os.unlink(path)
        self.assertEqual(len(rows), 7)
        emails = [r["email"] for r in rows]
        self.assertNotIn("olga@example.com", emails)
        self.assertIn("heidi@example.com", emails)

    def test_as_of_flag_changes_judgment(self):
        # As of March, Heidi is too new to call never engaged.
        code, out, _ = run_main(
            [self.sample("sample.csv"),
             "--as-of", "2026-03-01"])
        self.assertIn("As of: 2026-03-01 (--as-of flag)", out)
        self.assertIn("Never engaged: 0", out)

    def test_unengaged_days_flag(self):
        code, out, _ = run_main(
            [self.sample("warnings-only.csv"),
             "--unengaged-days", "200"])
        self.assertIn("Unengaged: 0", out)

    def test_missing_file_exit_2(self):
        code, _, err = run_main(["/nonexistent/nope.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_missing_email_column_exit_2(self):
        path = write_csv([{"name": "Alice"}], header=["name"])
        try:
            code, _, err = run_main([path])
        finally:
            os.unlink(path)
        self.assertEqual(code, 2)
        self.assertIn("email", err)

    def test_dashboard_headers_accepted(self):
        header = ["Email Address", "First Name",
                  "Can Receive Email Marketing", "Suppressed",
                  "Created", "Last Click Date",
                  "Emails Received", "Source"]
        rows = [{"Email Address": "a@example.com",
                 "First Name": "A",
                 "Can Receive Email Marketing": "true",
                 "Suppressed": "false",
                 "Created": "2026-06-01",
                 "Last Click Date": "2026-12-05",
                 "Emails Received": "10",
                 "Source": "website"}]
        _, f, _ = audit_rows(rows, header=header)
        self.assertEqual(f, [])

    def test_out_file(self):
        fd, path = tempfile.mkstemp(suffix=".txt")
        os.close(fd)
        try:
            code, out, _ = run_main(
                [self.sample("clean.csv"), "--out", path])
            with open(path, encoding="utf-8") as fh:
                written = fh.read()
        finally:
            os.unlink(path)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("Health score: 100/100", written)

    def test_verbose_shows_all(self):
        code, out, _ = run_main(
            [self.sample("sample.csv"), "--verbose"])
        self.assertNotIn("and %d more" % 0, out)
        self.assertIn("bulk_import_smell", out)


if __name__ == "__main__":
    unittest.main()
