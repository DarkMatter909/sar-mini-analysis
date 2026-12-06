# AI log

Format: what the assistant did -> what was wrong -> how it was checked -> outcome.

## CV editing (context, not this repo)
- Assistant rewrote a CV bullet to say 89.8% was measured on a separate test set, repeating my recollection, without checking my project report first.
- Wrong: the report says 89.8% is cross-validation accuracy; the held-out score was a different combined metric.
- Checked by: I asked whether the project reports had been read before the edit; they had not. Reading the report's results tables then showed the error.
- Outcome: bullet changed back to "cross-validation accuracy" and a 49.8% dummy baseline added from the same report.

## Building sar_mini
1. Assistant's first Lee filter used one global noise variance for the whole image.
   - Wrong/weak: the land/water contrast inflates that variance, so smoothing was too weak. The assistant's own test (std below 60% of raw) failed with a ratio of about 0.63.
   - Checked by: the failing test, then reading the numbers.
   - Outcome: replaced with the textbook local Lee filter (weight = 1 - Cu^2/Ci^2, ENL = 1). The test threshold was not loosened. Worst ratio over 20 random seeds: 0.30.
2. Assistant wrote the code and tests first and the requirements afterwards, which is the wrong order for a delivery-style project.
   - Fix: wrote REQUIREMENTS.md (R1-R9), renamed tests to test_R<n>_..., added verify.py to trace tests to requirements.
   - Checked by: the generated report shows every requirement with its evidence.
3. Checked that the report can actually catch a gap: temporarily renamed the R5 test so it no longer matched; the report showed R5 as UNVERIFIED and verify.py exited with code 1. Restored it afterwards.
4. Assistant's code was first tested only on synthetic data (no ICEYE download was possible from its environment).
   - Closed by: running on a real ICEYE scene (entries 5-6, requirement R7).
5. Running on a real scene, the metadata showed three things the assistant's tool did not handle:
   a 10000 x 10000 image (about 12 GB in memory with the tool's arrays), 17 azimuth looks while the
   filter assumed 1, and an ICEYE calibration factor the tool ignored.
   - Fix: added `--window`, a memory guard, `--enl` with an ENL estimator, and calibration to sigma0
     using the formula on ICEYE's documentation page (sigma0 = CF * DN^2 for amplitude GRD).
   - Checked by: new tests for each; removing the calibration step makes the calibration test fail;
     ENL estimator recovers 16.9 on synthetic 17-look data; a 2000 x 2000 window peaked at ~0.5 GB.
   - Amplitude vs intensity was not stated in the file; decided from ICEYE's formula, which squares the GRD values.
6. First real-scene run (R7): the mask marked 81% of the window as dark, including most of the land.
   - Found by: measuring sea and land patches (medians -6.7 and -4.6 dB) and plotting the histogram.
     Otsu put the threshold at 0.5 dB, splitting bright buildings from everything else instead of
     sea from land.
   - Also found: R7's criterion ("visibly follows water") was too vague to judge. Rewritten as a
     measurable patch check (sea >= 90% dark, land <= 10%).
   - Fix: valley threshold, N x N block averaging, manual threshold option, patch check, brighter
     figure with histogram. A synthetic harbour-like scene reproduces the failure with Otsu and
     passes with valley + 4x4 blocks.
   - Assistant's first synthetic test was unrealistic: its bright tail started abruptly at 0 dB and
     created a false third peak; corrected to a tail that fades smoothly, matching the real histogram.
   - Checked by: three injected bugs (valley at a peak, block mean not NaN-aware, acceptance ignoring
     land) were each caught by the tests.

## My entries
1. Downloaded a real ICEYE open-data scene: ICEYE-X55 spotlight GRD, 9 Nov 2025, Faroe Islands
   (ICEYE_GG561C_20251109T000609Z_6974071_X55_SLED_GRD).
   - Opening the .tif in a text editor showed no "amplitude" or "intensity" label. Read the metadata
     properly with rasterio: one uint16 band, 10000 x 10000, product type GRD-COG, 1 x 17 looks,
     calibration factor present, no map coordinates.
   - These findings led to the window, ENL and calibration changes in entry 5.
2. Caught that the README's run commands did not work on my Mac:
   - `python` does not exist there; the command is `python3`.
   - `python3 -m sar-mini-analysis/sar_mini` fails: -m needs a module name and must be run from
     inside the repo folder. The README did not say this.
   - Fixed the README commands (python3, run from inside the repo).
3. First real run looked wrong: most of the land was marked as water. Verified it with numbers
   instead of by eye: measured a sea patch and a land patch (medians -6.7 and -4.6 dB) and plotted
   the histogram, which showed Otsu's threshold (0.5 dB) cutting the bright-building tail instead of
   splitting sea from land. Recorded R7 as FAIL at that point.
4. Open question I noted: a calm-sea level of about -6.7 dB looked high. Either the harbour was rough
   or the calibrated level is offset; not resolved, listed in the README limits.
5. Chose the sea and land patches before the threshold method was changed, so the method was not
   tuned to pass them. Their placement is drawn on the result figure (docs/result.png).
6. Reran with the valley threshold and 8x8 blocks: threshold -5.8 dB, sea patch 93.4% dark, land
   patch 7.4% dark -> R7 PASS.
   - Margins are small (3.4 and 2.6 points).
   - Outside the patches, the mask also marks a shadowed hillside and building shadows as dark;
     recorded in the README.
7. Read the README Limits section and signed off on R8 in manual_checks.json.
