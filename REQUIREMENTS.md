# Requirements

**Need:** a quick, documented and tested way to turn a SAR scene (ICEYE Open Data) into an
approximate map of dark, water-like areas.
**Owner / accepter:** Rahul Khoob Chandani.

Verification methods: **Test** = automated test on synthetic data; **Inspection** = a person
reads an artefact and signs off; **Demonstration** = a person runs the tool on real data and
checks the result.

| ID | Requirement | Method | Acceptance criterion |
|---|---|---|---|
| R1 | Linear values shall be converted to dB as 10*log10 (intensity) or 20*log10 (amplitude), and any other kind rejected; when the file holds an ICEYE calibration factor (CF), amplitude values shall be converted to sigma0 = CF * DN^2 before dB, as in ICEYE's documentation. | Test | 1, 10, 100 give 0, 10, 20 dB; amplitude 10 gives 20 dB; unknown kind raises ValueError; constant DN 100 with CF 1.2629e-5 gives 10*log10(CF*100^2) within 1e-4 dB; no CF means uncalibrated. |
| R2 | Invalid pixels (zero, negative, NaN, nodata) shall never become numeric output or be flagged as dark; a scene with no valid pixels shall raise an error. | Test | Invalid inputs give NaN; NaN is never in the mask; all-invalid input raises ValueError. |
| R3 | The speckle filter shall reduce within-region variability while keeping region means and the land/water contrast, and shall take the number of looks (ENL) as a setting; a helper shall estimate ENL from a homogeneous patch; optional N x N block averaging shall preserve block means and ignore invalid pixels. | Test | On a seeded synthetic 1-look scene: region std below 60% of raw, means within 15%, contrast within 20%; ENL estimate within 10% for synthetic 1-, 4- and 17-look speckle; changing ENL changes the output; block means match hand calculation, with NaN ignored. |
| R4 | The threshold shall separate the two main backscatter populations: Otsu for well-separated populations; the valley method (pipeline default) shall place it at the lowest point between the two main histogram peaks even with a long bright tail, and fall back to Otsu, with a warning, when there are not two peaks; a manual threshold shall be used as given. | Test | Two Gaussians at -20 and -8 dB: Otsu between -17 and -11 dB. Peaks at -6.9 and -4.5 dB plus a bright tail (shape of the first real scene): valley between -6.2 and -5.2 dB while Otsu is above 0 dB. One peak: falls back to Otsu. Manual -3 dB is used as -3 dB; an unknown method is rejected. |
| R5 | The loader shall read a GeoTIFF band, or a requested rectangular window of it, as floating point and convert nodata to NaN; the CLI shall refuse reads above a pixel limit unless a window is given. | Test | Nodata reads back as NaN; a window returns exactly that slice; a 60x60 image with a 100-pixel limit is refused with a hint about --window, and accepted with a 10x10 window. |
| R6 | On a synthetic scene with a known 50% water fraction and an invalid border, the pipeline shall recover the water fraction. | Test | Fraction within 5 points of truth; at least 90% pixel agreement in the interior. |
| R7 | On a real ICEYE open-data scene, the tool shall produce a figure and summary, and the dark mask shall separate water from land in owner-chosen patches. | Demonstration | Owner runs the CLI with --sea-patch and --land-patch and records the printed check: at least 90% of valid sea-patch pixels marked dark and at most 10% of land-patch pixels. (Supporting tests: patch fractions and verdict computed correctly; a synthetic harbour-like scene fails with Otsu and passes with the valley method and 4x4 blocks; the CLI prints the check and writes the figure.) |
| R8 | The README shall state the tool's limits: no radiometric calibration, assumed number of looks, dark is not always water, tests are synthetic. | Inspection | Owner reads the README "Limits" section and signs off in manual_checks.json. |
| R9 | The verification report shall flag any requirement that has no passing evidence. | Test | A Test requirement with no tests shows UNVERIFIED; a failing test shows FAIL. |

**Acceptance:** the tool is accepted when every Test requirement passes and R7 and R8 are signed off.
