# Word-level lyric sync research

Research date: 2026-12-15

## Findings

| Source | Word timings | Access and coverage | Fit for this app |
| --- | --- | --- | --- |
| [LRCLIB API](https://lrclib.net/docs) + [Lyricsfile](https://lrclib.net/lyricsfile) | Yes, for records whose `lyricsfile` contains `lines[].words[]` with `start_ms` and `end_ms`; response includes `hasWordSync`. Legacy plain lyrics and LRC line timings do not imply word sync. | Public API is anonymous and requires no API key. App registration is optional for higher limits. Exact title/artist lookup is required; album and duration are recommended, and duration matching is strict (within about ±2 seconds). Docs make no coverage guarantee, so word-timed availability is per track and should be treated as a bonus. | Best first choice. App already queries LRCLIB, so request duration, inspect `hasWordSync`, parse Lyricsfile YAML when true, and retain current LRC line sync as fallback. |
| [WhisperX](https://github.com/m-bain/whisperX) local forced alignment | Yes, it produces word-level timestamps by aligning a transcript to audio using phoneme models. | No lyrics API or catalog coverage: needs a local recording of the track and a transcript. CPU mode is supported, but alignment models are language-specific. WhisperX is BSD-2-Clause; each downloaded model has its own license and terms. | Possible opt-in fallback after downloading/recording the audio. It is designed for speech, not singing; singing, backing vocals, instrumental breaks, and overlapping voices can make alignment inaccurate. Do not assume it will solve every track. |
| Musixmatch | No supported public word-sync API was verified in the official materials reviewed. | Richsync/karaoke endpoints found in unofficial clients are not a dependable basis for a desktop integration; coverage, authorization, and licensing would need a direct official agreement. | Do not build around unofficial endpoints. |

## LRCLIB integration details

LRCLIB's stable `GET /api/get` response contains `hasWordSync` and a raw `lyricsfile` YAML document. The Lyricsfile format represents words with explicit start and end milliseconds and also supports overlapping lines. Its 1.0 specification is still a draft and may change. The format specification is CC0; that license covers the format and its documentation, not the lyrics themselves. LRCLIB's terms say third-party lyrics may be copyrighted and place responsibility for lawful use on the client/user. See [LRCLIB terms](https://lrclib.net/terms).

The endpoint requires `track_name` and `artist_name`; pass `album_name` and duration when available to improve record matching. Current LRCLIB docs say normal use can be anonymous, require an identifying `User-Agent`, and require clients to honor `Retry-After` on rate-limit responses. Registration is optional and raises rate limits. Its docs describe rate allowances as approximate and changeable, and do not publish a word-sync coverage rate.

## Relevance to the current code

- `app/lyrics.py` currently requests only artist, title, and album; it does not pass the duration already present in `NowPlaying`.
- The LRCLIB response handler requires `syncedLyrics` and parses only LRC line timestamps. It ignores `hasWordSync` and `lyricsfile`.
- The cache stores only `{time_s, text}` per line. Exact word timestamps need to be retained in the lyric model and cache, otherwise a cache hit loses the improved sync.
- The display currently estimates word timing by spreading words evenly across a line. Preserve that behavior as the last fallback, after word-timed Lyricsfile and existing line-timed LRC.

## Suggested priority order

1. Use LRCLIB Lyricsfile timings when `hasWordSync` is true.
2. Otherwise keep LRCLIB LRC line timings and the current within-line estimate.
3. Consider an opt-in local forced-alignment feature for tracks without word timings. It would need reliable track audio and a transcript; validate on singing before presenting it as an accuracy improvement. Allow a per-track timing adjustment for residual offsets.

## Primary references

- [LRCLIB API docs](https://lrclib.net/docs) — response fields, lookup parameters, client identification, limits, and error behavior.
- [Lyricsfile format page](https://lrclib.net/lyricsfile) and [format repository](https://github.com/tranxuanthang/lyricsfile) — word timing fields, overlapping lines, draft status, and CC0 scope.
- [LRCLIB terms](https://lrclib.net/terms) — third-party lyric content and copyright responsibilities.
- [WhisperX repository and README](https://github.com/m-bain/whisperX) — forced alignment, CPU mode, supported alignment models, limitations, and software license.
