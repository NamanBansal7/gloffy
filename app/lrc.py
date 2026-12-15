"""
LRC lyric format parser.
Handles standard LRC format with multiple timestamps per line, [offset] tag, etc.
"""

import re
from dataclasses import dataclass
from typing import Optional

from app.contracts import LyricLine, Lyrics


# LRC format regex patterns
TIMESTAMP_PATTERN = re.compile(r'\[(\d+):(\d+(?:\.\d+)?)\]')
OFFSET_PATTERN = re.compile(r'\[offset:(-?\d+)\]')
METADATA_PATTERN = re.compile(r'\[(ti|ar|al|by|offset):([^\]]*)\]')


@dataclass
class ParsedLRC:
    """Intermediate parsed LRC data before conversion to Lyrics."""
    lines: list[LyricLine]
    offset_ms: int = 0
    metadata: dict[str, str] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


def parse_lrc(content: str, track_key: str = "unknown", source: str = "lrclib") -> Lyrics:
    """
    Parse LRC content into Lyrics dataclass.

    Handles:
    - Multiple timestamps per line: [00:10.00][00:15.00]Line text
    - Millisecond precision: [00:10.50]
    - [offset:1000] tag (milliseconds)
    - Metadata tags: [ti:Title], [ar:Artist], [al:Album], [by:Editor]
    - Blank lines and malformed lines (skipped)
    """
    parsed = _parse_lrc_raw(content)
    return _convert_to_lyrics(parsed, track_key, source)


def _parse_lrc_raw(content: str) -> ParsedLRC:
    """Parse raw LRC content into intermediate structure."""
    lines = []
    offset_ms = 0
    metadata = {}

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Check for metadata tags
        meta_match = METADATA_PATTERN.match(line)
        if meta_match:
            key, value = meta_match.groups()
            metadata[key] = value.strip()
            if key == "offset":
                try:
                    offset_ms = int(value.strip())
                except ValueError:
                    pass
            continue

        # Extract all timestamps from the line
        timestamps = TIMESTAMP_PATTERN.findall(line)
        if not timestamps:
            # No timestamp - skip or treat as metadata
            continue

        # Get text after last timestamp
        last_ts_end = line.rfind(']')
        if last_ts_end == -1:
            continue
        text = line[last_ts_end + 1:].strip()
        if not text:
            continue

        # Create LyricLine for each timestamp
        for minutes_str, seconds_str in timestamps:
            try:
                minutes = int(minutes_str)
                seconds = float(seconds_str)
                time_s = minutes * 60 + seconds
                lines.append(LyricLine(time_s=time_s, text=text))
            except ValueError:
                continue

    # Apply offset (convert ms to seconds)
    if offset_ms != 0:
        offset_s = offset_ms / 1000.0
        lines = [LyricLine(time_s=line.time_s + offset_s, text=line.text) for line in lines]

    # Sort by time
    lines.sort(key=lambda l: l.time_s)

    return ParsedLRC(lines=lines, offset_ms=offset_ms, metadata=metadata)


def _convert_to_lyrics(parsed: ParsedLRC, track_key: str, source: str) -> Lyrics:
    """Convert parsed LRC to frozen Lyrics dataclass."""
    if not parsed.lines:
        # Return empty lyrics with a placeholder line
        placeholder = LyricLine(time_s=0.0, text="(no lyrics found)")
        return Lyrics(track_key=track_key, lines=(placeholder,), source=source)

    return Lyrics(
        track_key=track_key,
        lines=tuple(parsed.lines),
        source=source
    )


def get_current_line(lyrics: Lyrics, position_s: float) -> Optional[LyricLine]:
    """
    Get the lyric line that should be displayed at the given position.

    Returns None if before first line or after last line.
    """
    if not lyrics.lines:
        return None

    # Find the last line with time_s <= position_s
    current = None
    for line in lyrics.lines:
        if line.time_s <= position_s:
            current = line
        else:
            break

    return current


def get_next_line(lyrics: Lyrics, position_s: float) -> Optional[LyricLine]:
    """Get the next upcoming lyric line after the given position."""
    if not lyrics.lines:
        return None

    for line in lyrics.lines:
        if line.time_s > position_s:
            return line

    return None


def get_active_word_index(
    text: str,
    position_s: float,
    line_start_s: float,
    line_end_s: float,
    word_timings=(),
) -> int:
    """Use exact word timestamps when available, otherwise estimate within the line."""
    word_count = len(text.split())
    if word_count <= 1:
        return 0

    if len(word_timings) == word_count:
        for index, word in enumerate(word_timings):
            if word.start_s <= position_s < word.end_s:
                return index
        if position_s >= word_timings[-1].end_s:
            return word_count - 1
        before = [i for i, word in enumerate(word_timings) if word.start_s <= position_s]
        return before[-1] if before else 0

    duration_s = max(line_end_s - line_start_s, 0.1)
    progress = min(max((position_s - line_start_s) / duration_s, 0.0), 1.0)
    return min(int(progress * word_count), word_count - 1)
