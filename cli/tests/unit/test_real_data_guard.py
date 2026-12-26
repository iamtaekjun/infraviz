"""tools/check_no_real_data.py: catches account IDs, ignores digits inside hashes.

Fake values are assembled at runtime so this file does not trip the guard itself.
"""

from __future__ import annotations

from check_no_real_data import ACCESS_KEY_RE, ACCOUNT_RE

FAKE_ACCOUNT = "987654" + "321098"
FAKE_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def test_account_ids_are_caught() -> None:
    for text in (
        f'"account_id": "{FAKE_ACCOUNT}"',
        f"arn:aws:iam::{FAKE_ACCOUNT}:role/x",
        f"owner {FAKE_ACCOUNT} in a sentence",
    ):
        assert ACCOUNT_RE.search(text), text


def test_hash_digits_are_not_accounts() -> None:
    for text in (
        f"change:f03d{FAKE_ACCOUNT}",
        f"path:internet_inbound:a{FAKE_ACCOUNT}b",
        f"{FAKE_ACCOUNT}3",
    ):
        assert not ACCOUNT_RE.search(text), text


def test_access_keys_are_caught() -> None:
    assert ACCESS_KEY_RE.search(FAKE_KEY)
