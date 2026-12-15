"""Parsing and validation for LRCLIB Lyricsfile word timings."""

from dataclasses import dataclass
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class TimedWord:
    text: str
    start_s: float
    end_s: float


def parse_word_synced_lyricsfile(content: str) -> tuple[list[tuple[float, str]], dict[float, tuple[TimedWord, ...]]]:
    """Return line timestamps and word timestamps from a Lyricsfile document."""
    document: Any = yaml.safe_load(content)
    if not isinstance(document, dict) or not isinstance(document.get("lines"), list):
        raise ValueError("Lyricsfile must contain a lines list")

    parsed_lines: list[tuple[float, str]] = []
    word_timings: dict[float, tuple[TimedWord, ...]] = {}
    for item in document["lines"]:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        try:
            start_s = float(item["start_ms"]) / 1000.0
        except (KeyError, TypeError, ValueError):
            continue
        text = item["text"].strip()
        if not text or start_s < 0:
            continue
        parsed_lines.append((start_s, text))

        raw_words = item.get("words")
        if not isinstance(raw_words, list) or not raw_words:
            continue
        line_end_s = _optional_seconds(item.get("end_ms"))
        words: list[TimedWord] = []
        for index, raw_word in enumerate(raw_words):
            if not isinstance(raw_word, dict) or not isinstance(raw_word.get("text"), str):
                continue
            word_start_s = _optional_seconds(raw_word.get("start_ms"))
            if word_start_s is None or word_start_s < 0:
                continue
            word_end_s = _optional_seconds(raw_word.get("end_ms"))
            if word_end_s is None:
                next_start = next(
                    (
                        seconds
                        for candidate in raw_words[index + 1 :]
                        if isinstance(candidate, dict)
                        and (seconds := _optional_seconds(candidate.get("start_ms"))) is not None
                    ),
                    None,
                )
                word_end_s = next_start or line_end_s or word_start_s
            if word_end_s < word_start_s:
                continue
            words.append(TimedWord(raw_word["text"], word_start_s, word_end_s))
        if words:
            word_timings[start_s] = tuple(words)

    parsed_lines.sort(key=lambda line: line[0])
    if not parsed_lines:
        raise ValueError("Lyricsfile has no timed lines")
    return parsed_lines, word_timings


def _optional_seconds(milliseconds: Any) -> float | None:
    if milliseconds is None:
        return None
    try:
        return float(milliseconds) / 1000.0
    except (TypeError, ValueError):
        return None
