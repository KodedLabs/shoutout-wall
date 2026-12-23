import pytest

from app.text import clean, is_blank


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  hello \n\t  world ", "hello world"),
        ("a\x00b\x07c", "abc"),
        ("a\ud800b", "ab"),
        ("\u202eevil", "evil"),
        ("👩‍👩‍👧 ok", "👩‍👩‍👧 ok"),
        ("Adé\u0323o\u0323\u0301lá", "Adẹ\u0301ọ\u0301lá"),
        ("z" + "\u0301" * 50, "ź" + "\u0301" * 4),
    ],
)
def test_clean(raw, expected):
    assert clean(raw) == expected


def test_is_blank():
    assert is_blank("")
    assert is_blank("\u200b\u200d")
    assert not is_blank("👋")
    # An emoji newer than Python's Unicode tables must survive.
    assert not is_blank(clean("\U0001fae9"))
