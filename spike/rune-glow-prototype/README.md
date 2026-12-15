# Rune lyric glow sidecar

This Rune desktop prototype renders synchronized lyrics and an album-colored
plasma rim. The Python app sends track, lyric, palette, settings, and beat updates
to the sidecar as newline-delimited JSON on stdin.

Choose a style in `config.toml` under `[glow]`:

```toml
style = "plasma"
```

The rim uses the current cover palette when it is available and a built-in
palette when art cannot be loaded. Its plasma motion responds to beat strength,
with a separate pulse for clear beat accents. Set `[audio].device` to a monitor
name or index if automatic discovery does not find one.

The supplied Lumn library contains embedded AIR bitcode. I disassembled its
`plasmaRim` function and ported its angular color ramp, rounded-rectangle mask,
and three moving ridge waves into `plasma_rim.wgsl`. The album palette feeds its
hot and deep colors; beat strength drives phase, bloom, and thickness. The
compiled Metal library and `Assets.car` are not loaded by the Linux app, and the
original SwiftUI call site is not part of this shader port.

Build the sidecar from the lyric-glow project root:

```sh
cd spike/rune-glow-prototype
cargo build --offline --locked --release
cd ../..
```

Then start the Python app as usual:

```sh
QT_QPA_PLATFORM=xcb /usr/bin/python3 -m app.main
```

When the sidecar binary exists, the app launches Rune in place of the Qt overlay
windows. If Rune cannot start, the app keeps using the Qt overlays. For a
standalone visual check without Spotify or Python, run:

```sh
./spike/rune-glow-prototype/run.sh
```

With the Python app, check that lyrics appear in the configured position and
beat events brighten the pulse. In either mode, confirm that desktop content
remains visible, effects animate smoothly, and clicks reach the window below.
The standalone process opens one overlay per display; close it with Ctrl+C in
its terminal.

This requires the local Rune checkout at `/home/naman/rune` and its Rust build
dependencies. The manifest pins this prototype to that checkout, not to a
published Rune version. The launcher and Python bridge set `LC_CTYPE=C.UTF-8`
so XKB uses its UTF-8 Compose table even if the calling shell has a legacy
`LC_ALL` value.
