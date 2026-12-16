import pytest

from auth import password_matches


@pytest.mark.parametrize(
    ("candidate", "configured", "expected"),
    [
        ("correct horse", "correct horse", True),
        ("wrong horse", "correct horse", False),
        ("", "correct horse", False),
        ("correct horse", "", False),
        ("sëcret", "sëcret", True),
    ],
)
def test_password_matches(candidate, configured, expected):
    assert password_matches(candidate, configured) is expected
