"""LRC fixture samples for testing.

Used by test_lyrics.py for testing LyricsManager with mocked LRCLIB responses.
No existing fixture files for this module.
"""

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

# LRCLIB API response fixture
LRCLIB_RESPONSE = {
    "id": 12345,
    "trackName": "Test Track",
    "artistName": "Test Artist",
    "albumName": "Test Album",
    "duration": 200.0,
    "instrumental": False,
    "plainLyrics": "First line\nSecond line\nThird line",
    "syncedLyrics": "[00:00.00]First line\n[00:10.00]Second line\n[00:20.00]Third line",
}