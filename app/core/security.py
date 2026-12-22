"""
Password hashing with Argon2.

Hashing is one-way: a stored hash cannot be turned back into the
password, only checked against a candidate.
"""

from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()

# Verified against when a login names an unknown email, so the
# response takes as long as for a wrong password and does not
# reveal which emails have accounts.
_DUMMY_HASH = password_hash.hash("evalforge-timing-equaliser")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(
    password: str,
    hashed_password: str,
) -> bool:
    return password_hash.verify(
        password,
        hashed_password,
    )


def verify_password_against_dummy(password: str) -> None:
    password_hash.verify(password, _DUMMY_HASH)
