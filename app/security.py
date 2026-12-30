"""The shared schema has no work-factor column. Agree on parameters before merging."""

import hashlib
import hmac
import re
import secrets

ITERATIONS = 220_000
STAFF = ("Receptionist", "Veterinarian", "Boarding Staff")
STATES = ("Active", "Locked", "Disabled")


def derive(password, hex_salt):
    return hashlib.pbkdf2_hmac(
        "sha512",
        password.encode("utf-8"),
        bytes.fromhex(hex_salt),
        ITERATIONS,
        dklen=64,
    )


def credentials(username, password):
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,50}", username):
        raise ValueError(
            "Use 3–50 letters, digits, dots, hyphens or underscores for the username."
        )
    if not 15 <= len(password) <= 128 or not password.strip():
        raise ValueError("Choose a Password of 15–128 characters.")
    salt = secrets.token_hex(16)
    return derive(password, salt), salt


def matches(password, row):
    # Do comparable work even for a missing username.
    if not row:
        derive(password, "00" * 16)
        return False
    try:
        return hmac.compare_digest(derive(password, row[2]), bytes(row[1]))
    except (TypeError, ValueError):
        return False
