"""Tests for parsing LRCLIB's Lyricsfile word timestamps."""

from app.word_sync import parse_word_synced_lyricsfile


def test_parse_word_synced_lyricsfile_preserves_word_intervals():
    content = """
lines:
  - start_ms: 1200
    end_ms: 2400
    text: "hello world"
    words:
      - text: "hello"
        start_ms: 1200
        end_ms: 1700
      - text: "world"
        start_ms: 1800
        end_ms: 2300
"""

    lines, words_by_line = parse_word_synced_lyricsfile(content)

    assert lines == [(1.2, "hello world")]
    assert [(word.text, word.start_s, word.end_s) for word in words_by_line[1.2]] == [
        ("hello", 1.2, 1.7),
        ("world", 1.8, 2.3),
    ]


def test_parse_word_synced_lyricsfile_infers_missing_word_end():
    content = """
lines:
  - start_ms: 0
    end_ms: 1000
    text: "hello world"
    words:
      - text: "hello"
        start_ms: 0
      - text: "world"
        start_ms: 500
"""

    _, words_by_line = parse_word_synced_lyricsfile(content)

    assert words_by_line[0.0][0].end_s == 0.5
    assert words_by_line[0.0][1].end_s == 1.0
