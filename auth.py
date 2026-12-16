import hmac


def password_matches(candidate: str, configured_password: str | None) -> bool:
    """Compare a submitted password without revealing it or timing its value."""
    if not candidate or not configured_password:
        return False
    return hmac.compare_digest(
        candidate.encode("utf-8"),
        configured_password.encode("utf-8"),
    )
