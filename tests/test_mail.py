import unittest

from cyber_ranger.mcp.mail.client import (
    RESEND_ONBOARDING_FROM,
    normalize_email,
    normalize_recipients,
    resolve_sender,
    resolve_to,
)
from cyber_ranger.mcp.mail.errors import ResendError
from cyber_ranger.mcp.mail.formatting import send_email_result


class NormalizeTests(unittest.TestCase):
    def test_normalize_email(self) -> None:
        self.assertEqual(normalize_email("user@example.com", field="to"), "user@example.com")
        self.assertEqual(
            normalize_email("Acme <noreply@example.com>", field="from_address"),
            "Acme <noreply@example.com>",
        )
        with self.assertRaises(ResendError):
            normalize_email("not-an-email", field="to")
        with self.assertRaises(ResendError):
            normalize_email("  ", field="to")

    def test_normalize_recipients_dedupes(self) -> None:
        self.assertEqual(
            normalize_recipients(
                ["User@Example.com", "user@example.com", "other@example.com"],
                field="to",
            ),
            ["User@Example.com", "other@example.com"],
        )
        self.assertEqual(
            normalize_recipients("solo@example.com", field="to"),
            ["solo@example.com"],
        )
        with self.assertRaises(ResendError):
            normalize_recipients([], field="to")


class DefaultAddressTests(unittest.TestCase):
    def test_sender_uses_resend_default_when_omitted(self) -> None:
        self.assertEqual(resolve_sender(None), RESEND_ONBOARDING_FROM)
        self.assertEqual(resolve_sender("  "), RESEND_ONBOARDING_FROM)
        self.assertEqual(
            resolve_sender(None, default_from="ops@example.com"),
            "ops@example.com",
        )

    def test_explicit_sender_wins(self) -> None:
        self.assertEqual(
            resolve_sender("user@example.com", default_from="ops@example.com"),
            "user@example.com",
        )

    def test_recipient_uses_env_default_when_omitted(self) -> None:
        self.assertEqual(
            resolve_to(None, default_to="default@example.com"),
            ["default@example.com"],
        )
        self.assertEqual(
            resolve_to([], default_to="default@example.com"),
            ["default@example.com"],
        )
        self.assertEqual(
            resolve_to(None, default_to="a@example.com, b@example.com"),
            ["a@example.com", "b@example.com"],
        )

    def test_explicit_recipient_wins(self) -> None:
        self.assertEqual(
            resolve_to(["user@example.com"], default_to="default@example.com"),
            ["user@example.com"],
        )

    def test_missing_default_recipient(self) -> None:
        with self.assertRaises(ResendError):
            resolve_to(None, default_to="")


class FormattingTests(unittest.TestCase):
    def test_send_email_result(self) -> None:
        result = send_email_result(
            {"id": "re_abc123"},
            from_address="Acme <noreply@example.com>",
            to=["user@example.com"],
            subject="你好",
        )
        self.assertEqual(result.id, "re_abc123")
        self.assertIn("re_abc123", result.summary)
        self.assertIn("你好", result.summary)
        self.assertIn("user@example.com", result.summary)

    def test_missing_id(self) -> None:
        with self.assertRaises(ResendError):
            send_email_result(
                {},
                from_address="a@b.com",
                to=["c@d.com"],
                subject="x",
            )


if __name__ == "__main__":
    unittest.main()
