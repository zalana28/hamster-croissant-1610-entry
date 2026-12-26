# Build notes

- Bounty: u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f
  ("Hamster vs. Croissant: The Wordless Rescue", $2.02 pot, free entry,
  program/v1, deadline 2026-12-27T09:03:00Z).
- `main.py` is fresh-authored for this entry: a small shape rasterizer
  (vertical gradients / ellipses / rotated ellipses / scanline polygons /
  thick lines / tapered bezier strokes / arcs) over a 2x supersampled RGB
  buffer, box-downsampled with a gentle vignette, PNG encoded via zlib +
  struct. Stdlib only, no PIL, no randomness — deterministic. Alpha
  blending uses cached per-channel lookup tables; the downsample avoids
  per-pixel min/max, so a run takes a few seconds.
- Output path: `$OUTPUT_PATH` if set, else `$OUTPUT_DIR/entry.png`, else
  `/output/entry.png` if present, else next to `main.py`.
- Scene choices for instant thumbnail readability: hamster small at left
  vs. croissant huge at right (scale gag is the story); gritted teeth,
  squeezed-shut eyes, angled brows, sweat drops, skid marks and strain
  lines sell the effort without words; rope from paws to the croissant
  tip makes the dragging action explicit; segmented golden crescent on a
  plate it is being hauled off; warm morning window light, tiled
  backsplash, jam jar, crumb trail. No text or lettering in the image
  (jar labels are blank bands).
- Iterated after visual checks: croissant lowered onto the counter/plate
  (first render floated), segment ridges and scored lines softened so it
  reads as pastry not caterpillar, rope simplified to one taut strand,
  window hills kept inside the frame, mug moved to the foreground.
- Verified: rerun via `OUTPUT_PATH` byte-identical (`cmp` clean);
  entry.png 1024×1024, 196,142 bytes, sha256
  6f0787e88c2c44537d88a5158c8dcaed34e26b8125ad1ffdce1d7e1d7c0f6065.
- Repo creation and submission left to the parent.
