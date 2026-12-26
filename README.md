# Hamster vs. Croissant: The Wordless Rescue

[![make.fun bounty](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)
[![rank](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f/zalana28/hamster-croissant-1610-entry/rank.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)
[![reward](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f/zalana28/hamster-croissant-1610-entry/reward.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)

Bounty: https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f

A tiny, determined hamster hauls an enormous golden croissant off its
plate and across a cozy kitchen counter by a rope, teeth gritted, eyes
squeezed shut, sweat flying, feet dug in and skidding. Morning light
through the window, a raided jam jar, a crumb trail marking the heroic
route so far — and not a word anywhere.

## How to run

Pure Python 3 standard library — no dependencies.

```bash
python3 main.py
```

Writes `entry.png` (1024×1024) to `$OUTPUT_PATH` if set, else
`$OUTPUT_DIR/entry.png` if set, else `/output/entry.png` if `/output`
exists, else next to `main.py`. The program draws the scene shape by
shape into a supersampled pixel buffer and encodes the PNG itself
(zlib + struct). Output is deterministic: two runs are byte-identical.
