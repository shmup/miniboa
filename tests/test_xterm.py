"""Tests for xterm colorization and text formatting."""
from __future__ import annotations

from miniboa.xterm import colorize, strip_caret_codes, word_wrap


class TestStripCaretCodes:
    """Tests for strip_caret_codes function."""

    def test_strips_color_codes(self):
        assert strip_caret_codes("^rRed^d text") == "Red text"

    def test_strips_multiple_codes(self):
        assert strip_caret_codes("^r^!Bold red^.^d") == "Bold red"

    def test_preserves_escaped_caret(self):
        assert strip_caret_codes("2^^3 = 8") == "2^3 = 8"

    def test_empty_string(self):
        assert strip_caret_codes("") == ""

    def test_no_codes(self):
        assert strip_caret_codes("plain text") == "plain text"

    def test_strips_all_color_types(self):
        # foreground, background, formatting
        text = "^kblack^0bg^!bold^~reset"
        assert strip_caret_codes(text) == "blackbgboldreset"


class TestColorize:
    """Tests for colorize function."""

    def test_converts_color_to_ansi(self):
        result = colorize("^rRed")
        assert result == "\x1b[22;31mRed"

    def test_converts_bright_color(self):
        result = colorize("^RBright red")
        assert result == "\x1b[1;31mBright red"

    def test_converts_background(self):
        result = colorize("^1Red background")
        assert result == "\x1b[41mRed background"

    def test_converts_formatting(self):
        result = colorize("^!Bold^. ^UUnderline^u")
        assert result == "\x1b[1mBold\x1b[22m \x1b[4mUnderline\x1b[24m"

    def test_preserves_escaped_caret(self):
        result = colorize("2^^3 = 8")
        assert result == "2^3 = 8"

    def test_ansi_false_strips_codes(self):
        result = colorize("^rRed^d text", ansi=False)
        assert result == "Red text"

    def test_reset_code(self):
        result = colorize("^~")
        assert result == "\x1b[0m"

    def test_default_color(self):
        result = colorize("^d")
        assert result == "\x1b[39;49m"


class TestWordWrap:
    """Tests for word_wrap function."""

    def test_wraps_long_line(self):
        text = "word " * 20  # 100 chars
        lines = word_wrap(text, columns=40)
        for line in lines:
            assert len(line) <= 40

    def test_respects_indent(self):
        text = "Hello world"
        lines = word_wrap(text, columns=80, indent=4)
        assert lines[0].startswith("    ")

    def test_respects_padding_on_continuation(self):
        text = "word " * 30
        lines = word_wrap(text, columns=40, indent=4, padding=2)
        assert lines[0].startswith("    ")  # indent
        if len(lines) > 1:
            assert lines[1].startswith("  ")  # padding

    def test_empty_string(self):
        assert word_wrap("") == []

    def test_preserves_paragraph_breaks(self):
        text = "First paragraph.\n\nSecond paragraph."
        lines = word_wrap(text, columns=80)
        # Should have content from both paragraphs
        all_text = " ".join(lines)
        assert "First" in all_text
        assert "Second" in all_text

    def test_single_word_longer_than_columns(self):
        # Edge case: word longer than available width
        text = "supercalifragilisticexpialidocious"
        lines = word_wrap(text, columns=20)
        # Should still produce output (word may exceed column width)
        assert len(lines) >= 1
