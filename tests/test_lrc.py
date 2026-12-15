"""Tests for LRC parser (app/lrc.py)

Tests cover:
- Multiple timestamps per line
- [offset] tag
- Blank lines
- Malformed lines
- Millisecond precision
- Metadata tags
"""

import pytest
from app.lrc import (
    get_active_word_index,
    get_current_line,
    get_next_line,
    parse_lrc,
)
from app.contracts import Lyrics, LyricLine
from app.word_sync import TimedWord


# Fixture LRC content for testing
SIMPLE_LRC = """[00:00.00]First line
[00:10.00]Second line
[00:20.00]Third line
"""

MULTI_TIMESTAMP_LRC = """[00:00.00][00:05.00]Repeated line
[00:10.00]Single timestamp
[00:15.00][00:20.00][00:25.00]Three timestamps
"""

OFFSET_LRC = """[offset:1000]
[00:00.00]Line at 1s (after offset)
[00:10.00]Line at 11s
"""

METADATA_LRC = """[ti:Test Title]
[ar:Test Artist]
[al:Test Album]
[by:Test Editor]
[offset:500]
[00:00.00]First line
[00:10.00]Second line
"""

MILLIS_LRC = """[00:00.50]Half second
[00:01.25]One and quarter
[00:02.75]Two and three quarters
"""

BLANK_AND_MALFORMED_LRC = """[00:00.00]Valid line

[00:10.00]Another valid line
This line has no timestamp
[00:20.00]Third valid line
[invalid timestamp]Also invalid
[00:30.00]Fourth valid line
"""

NO_TIMESTAMPS_LRC = """Just some text
No timestamps here
[ti:Title only]
"""


class TestParseLRC:
    def test_simple_lrc(self):
        lyrics = parse_lrc(SIMPLE_LRC, "artist - track")
        assert len(lyrics.lines) == 3
        assert lyrics.lines[0].time_s == 0.0
        assert lyrics.lines[0].text == "First line"
        assert lyrics.lines[1].time_s == 10.0
        assert lyrics.lines[2].time_s == 20.0

    def test_multi_timestamp_per_line(self):
        lyrics = parse_lrc(MULTI_TIMESTAMP_LRC, "artist - track")
        # Should create 5 lines total (2 + 1 + 3)
        assert len(lyrics.lines) == 6
        # Check all timestamps produced lines with same text
        texts = [line.text for line in lyrics.lines]
        assert texts.count("Repeated line") == 2
        assert texts.count("Single timestamp") == 1
        assert texts.count("Three timestamps") == 3

    def test_offset_tag(self):
        lyrics = parse_lrc(OFFSET_LRC, "artist - track")
        assert len(lyrics.lines) == 2
        # Offset of 1000ms = 1s added to each timestamp
        assert lyrics.lines[0].time_s == 1.0  # 0.0 + 1.0
        assert lyrics.lines[1].time_s == 11.0  # 10.0 + 1.0

    def test_metadata_tags_parsed(self):
        lyrics = parse_lrc(METADATA_LRC, "artist - track")
        assert len(lyrics.lines) == 2
        # Offset of 500ms = 0.5s
        assert lyrics.lines[0].time_s == 0.5
        assert lyrics.lines[1].time_s == 10.5

    def test_millisecond_precision(self):
        lyrics = parse_lrc(MILLIS_LRC, "artist - track")
        assert len(lyrics.lines) == 3
        assert lyrics.lines[0].time_s == 0.5
        assert lyrics.lines[1].time_s == 1.25
        assert lyrics.lines[2].time_s == 2.75

    def test_blank_and_malformed_lines_skipped(self):
        lyrics = parse_lrc(BLANK_AND_MALFORMED_LRC, "artist - track")
        # Should have 4 valid lines (skipping blank, no-timestamp, and invalid)
        assert len(lyrics.lines) == 4
        assert lyrics.lines[0].text == "Valid line"
        assert lyrics.lines[1].text == "Another valid line"
        assert lyrics.lines[2].text == "Third valid line"
        assert lyrics.lines[3].text == "Fourth valid line"

    def test_no_timestamps_returns_placeholder(self):
        lyrics = parse_lrc(NO_TIMESTAMPS_LRC, "artist - track")
        assert len(lyrics.lines) == 1
        assert lyrics.lines[0].text == "(no lyrics found)"
        assert lyrics.lines[0].time_s == 0.0

    def test_sorted_output(self):
        # Input with unsorted timestamps
        unsorted = """[00:20.00]Third
[00:00.00]First
[00:10.00]Second
"""
        lyrics = parse_lrc(unsorted, "artist - track")
        times = [line.time_s for line in lyrics.lines]
        assert times == sorted(times)
        assert lyrics.lines[0].text == "First"
        assert lyrics.lines[1].text == "Second"
        assert lyrics.lines[2].text == "Third"


class TestGetCurrentLine:
    def test_before_first_line(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        assert get_current_line(lyrics, -1.0) is None
        assert get_current_line(lyrics, 0.0) is not None  # At first line

    def test_at_exact_timestamp(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_current_line(lyrics, 10.0)
        assert line is not None
        assert line.text == "Second line"

    def test_between_timestamps(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_current_line(lyrics, 15.0)
        assert line is not None
        assert line.text == "Second line"  # Still second line until 20.0

    def test_after_last_line(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_current_line(lyrics, 30.0)
        assert line is not None
        assert line.text == "Third line"

    def test_placeholder_lyrics(self):
        lyrics = parse_lrc(NO_TIMESTAMPS_LRC, "a - t")
        line = get_current_line(lyrics, 100.0)
        assert line is not None
        assert line.text == "(no lyrics found)"


class TestGetNextLine:
    def test_before_first(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_next_line(lyrics, -1.0)
        assert line is not None
        assert line.text == "First line"

    def test_at_timestamp(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_next_line(lyrics, 0.0)
        assert line is not None
        assert line.text == "Second line"

    def test_between(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_next_line(lyrics, 5.0)
        assert line is not None
        assert line.text == "Second line"

    def test_after_last(self):
        lyrics = parse_lrc(SIMPLE_LRC, "a - t")
        line = get_next_line(lyrics, 30.0)
        assert line is None  # No next line after last

    def test_placeholder_lyrics(self):
        lyrics = parse_lrc(NO_TIMESTAMPS_LRC, "a - t")
        line = get_next_line(lyrics, 0.0)
        assert line is None  # Only placeholder line, no next


class TestActiveWordIndex:
    def test_advances_words_across_line_timing(self):
        assert get_active_word_index("one two three four", 0.0, 0.0, 4.0) == 0
        assert get_active_word_index("one two three four", 1.2, 0.0, 4.0) == 1
        assert get_active_word_index("one two three four", 2.0, 0.0, 4.0) == 2

    def test_clamps_before_and_after_the_line(self):
        assert get_active_word_index("one two", -2.0, 0.0, 4.0) == 0
        assert get_active_word_index("one two", 8.0, 0.0, 4.0) == 1

    def test_single_word_line_stays_on_its_only_word(self):
        assert get_active_word_index("Hold", 1.0, 0.0, 4.0) == 0

    def test_prefers_exact_word_timestamps_when_available(self):
        words = (
            TimedWord("one", 1.0, 1.2),
            TimedWord("two", 1.2, 2.0),
            TimedWord("three", 2.4, 3.0),
        )
        assert get_active_word_index("one two three", 1.15, 0.0, 4.0, words) == 0
        assert get_active_word_index("one two three", 1.8, 0.0, 4.0, words) == 1
        assert get_active_word_index("one two three", 2.6, 0.0, 4.0, words) == 2
