# SAR scene analysis: requirements to verification

Speckle-filter a SAR scene (ICEYE Open Data), convert to dB and map dark, water-like pixels.
Built the way a small mission deliverable is built: requirements first, each one verified,
a generated report, and a final acceptance check on a real scene.

## How the repo fits together

| Step | File | What it is |
|---|---|---|
| 1. Requirements | `REQUIREMENTS.md` | 9 numbered requirements, each with a verification method and acceptance criterion |
| 2. Implementation | `sar_mini/` | load, Lee speckle filter, dB, Otsu threshold, water mask, CLI |
| 3. Verification | `tests/` | tests named `test_R<n>_...` so each traces to a requirement |
| 4. Report | `verify.py` -> `VERIFICATION_REPORT.md` | runs the tests, flags any requirement with no passing evidence |
| 5. Acceptance | `manual_checks.json` | owner signs off R7 (real scene) and R8 (limits documented) |

## Run it

Run these from inside the `sar-mini-analysis` folder (on macOS the command is `python3`).

```bash
python3 -m pip install -r requirements.txt
python3 verify.py                                   # tests + verification report
python3 -m sar_mini SCENE.tif --kind amplitude --enl 17 --window 4000 4000 2000 2000 \
    --downsample 8 --sea-patch 1200 200 200 400 --land-patch 50 1000 200 400
```

Download a GRD scene (GeoTIFF/COG) from the ICEYE Open Data page. ICEYE GRD pixel values are
amplitude: ICEYE's documentation computes sigma0 as calibration_factor * DN^2.

- `--window ROW COL HEIGHT WIDTH` reads only part of the image. A 2000 x 2000 window used about
  0.5 GB of memory in testing; a full 10000 x 10000 scene would need roughly 12 GB, so the tool
  refuses reads above 16 million pixels unless a window is given.
- `--enl` sets the number of looks for the filter. Estimate it from a calm, uniform patch of sea:
  `estimate_enl(amplitude_patch**2)` (mean^2 / variance of intensity). The metadata's nominal
  looks (e.g. 1 x 17) are an upper bound; correlated pixels lower the effective value.
- If the file holds `iceye:calibration_factor`, values are converted to sigma0 dB automatically
  (`--no-calibration` turns this off).
- `--downsample N` averages N x N blocks after filtering. At 0.5 m pixels, ground texture makes
  land and sea overlap; averaging narrows both histogram peaks.
- `--method valley` (default) puts the threshold at the dip between the two main histogram peaks;
  `--method otsu` is the classic method; `--threshold` sets it by hand.
- `--sea-patch` / `--land-patch` (ROW COL HEIGHT WIDTH inside the window) run the R7 check and
  are drawn on the figure. The figure also shows the histogram with the threshold.

## Method

1. Read one band (or a window); nodata, zeros and NaN are invalid.
2. Square amplitude to intensity; apply ICEYE's calibration factor if present (sigma0).
3. Lee speckle filter on linear intensity (window 5, ENL from `--enl`).
4. Optional N x N block averaging.
5. Convert to dB.
6. Threshold (valley by default); pixels below it are "dark".

## Limits

- Calibration follows ICEYE's sigma0 formula only; there is **no terrain correction**, so slopes
  facing towards or away from the radar are brighter or darker than flat ground.
- The filter is only as good as the ENL you give it.
- Files without map coordinates (CRS) are analysed in image pixels; the figure has no map grid.
- Brightness alone cannot always separate water from land: in the first real scene (a harbour),
  sea and land medians were only about 2 dB apart. The valley method needs two visible peaks and
  falls back to Otsu, with a warning, when they merge.
- In the first real scene the calibrated sea level (about -6.7 dB) looked high for calm water;
  whether the harbour was rough or the level is offset is an open question.
- Dark does not always mean water: radar shadow and very smooth surfaces are also dark.
- Tests use synthetic data: they show the code meets its requirements, not that it is accurate on every real scene.

## Real-scene result (R7)

![Result](docs/result.png)

Scene: ICEYE-X55 spotlight GRD, 9 Nov 2025, a harbour in the Faroe Islands
(ICEYE_GG561C_20251109T000609Z_6974071_X55_SLED_GRD), 2000 x 2000 window at 0.5 m pixels.

```bash
python3 -m sar_mini ../ICEYE_data1.tif --kind amplitude --enl 17 --window 4000 4000 2000 2000 \
    --downsample 8 --sea-patch 1200 200 200 400 --land-patch 50 1000 200 400 --out result.png
```

- **First run (Otsu) failed:** the threshold (0.5 dB) split bright buildings from everything else
  and marked 81% of the window as water. Sea and land medians were only ~2 dB apart (-6.7 and -4.6 dB).
- **After the fix** (valley threshold, 8x8 block averaging): threshold -5.8 dB, sea patch 93.4% dark,
  land patch 7.4% dark -> **R7 PASS**, with small margins. The patches were chosen before the method changed.
- **Outside the patches:** radar shadow on the hillside (top right) and between buildings is also
  marked dark, consistent with the "dark is not always water" limit.

## AI-assisted development

Written with an AI assistant (Claude) in a chat. `AI_LOG.md` records what it got wrong and how each point was checked.
