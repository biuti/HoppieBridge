import pytest

from PI_HoppieBridge.scripts import widget


def lines(text, width):
    return widget.wrap_lines(text, width, measure=len)        # 1 pixel per character


@pytest.mark.parametrize("text, width, expected", [
    ("aa bb cc", 6, ["aa bb", "cc"]),
    ("aa bb cc", 100, ["aa bb cc"]),
    ("aa bb cc", 3, ["aa", "bb", "cc"]),
    ("", 10, []),
    ("single", 10, ["single"]),
])
def test_wrap_lines(text, width, expected):
    assert lines(text, width) == expected


def test_wrap_lines_a_word_wider_than_the_line_gets_a_line_of_its_own():
    assert lines("abcdefghij", 5) == ["abcdefghij"]                      # no empty line before it
    assert lines("ab abcdefghij cd", 5) == ["ab", "abcdefghij", "cd"]


def test_wrap_lines_keeps_paragraphs():
    assert lines("one two\nthree", 100) == ["one two", "three"]
    assert lines("a\n\nb", 100) == ["a", "", "b"]


def test_wrap_lines_every_line_fits_and_no_word_is_lost():
    text = "PAU INFORMATION GOLF RECORDED AT 1408Z LFBP 011400Z AUTO VRB01KT CAVOK 13/06 Q1025"
    wrapped = lines(text, 25)
    assert all(len(line) < 25 for line in wrapped)
    assert " ".join(wrapped) == text


def test_layout_constants_follow_the_font():
    assert widget.FloatingWidget.LINE == widget.FONT_HEIGHT + 4
    assert widget.FloatingWidget.cr() == widget.FloatingWidget.LINE + widget.FloatingWidget.MARGIN
