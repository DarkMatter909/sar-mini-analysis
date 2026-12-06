"""Usage example:
python3 -m sar_mini SCENE.tif --kind amplitude --enl 17 --window 4000 4000 2000 2000 \
    --downsample 8 --sea-patch 1200 200 200 400 --land-patch 50 1000 200 400
"""
import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

from .core import acceptance, analyse, patch_fraction

PATCH_HELP = "ROW COL HEIGHT WIDTH inside the window, in full-resolution pixels"


def stretch(img):
    """Grey-scale limits that ignore the darkest and brightest 2% of pixels."""
    finite = img[np.isfinite(img)]
    return np.percentile(finite, [2, 98]) if finite.size else (0, 1)


def main(argv=None):
    p = argparse.ArgumentParser(description="Speckle-filter a SAR scene and map dark (water-like) pixels.")
    p.add_argument("scene")
    p.add_argument("--kind", choices=["intensity", "amplitude"], default="intensity")
    p.add_argument("--size", type=int, default=5, help="Lee filter window")
    p.add_argument("--out", default="sar_result.png")
    p.add_argument("--window", type=int, nargs=4, metavar=("ROW", "COL", "HEIGHT", "WIDTH"),
                   help="analyse only this part of the image")
    p.add_argument("--enl", type=float, default=1.0, help="equivalent number of looks for the filter")
    p.add_argument("--no-calibration", action="store_true", help="ignore the file's calibration factor")
    p.add_argument("--max-pixels", type=int, default=16_000_000,
                   help="refuse larger reads without --window (memory guard)")
    p.add_argument("--downsample", type=int, default=1, help="average N x N blocks before thresholding")
    p.add_argument("--method", choices=["valley", "otsu"], default="valley", help="automatic threshold method")
    p.add_argument("--threshold", type=float, help="manual threshold in dB (overrides --method)")
    p.add_argument("--sea-patch", type=int, nargs=4, metavar=("ROW", "COL", "HEIGHT", "WIDTH"), help=PATCH_HELP)
    p.add_argument("--land-patch", type=int, nargs=4, metavar=("ROW", "COL", "HEIGHT", "WIDTH"), help=PATCH_HELP)
    a = p.parse_args(argv)

    import rasterio
    with rasterio.open(a.scene) as src:
        h, w = src.height, src.width
    n = a.window[2] * a.window[3] if a.window else h * w
    if n > a.max_pixels:
        print(f"Image is {h} x {w} = {h * w:,} pixels, more than --max-pixels {a.max_pixels:,}. "
              f"Use --window ROW COL HEIGHT WIDTH, e.g. --window 0 0 2000 2000.")
        return 2

    r = analyse(a.scene, kind=a.kind, size=a.size, window=a.window, enl=a.enl,
                calibrate=not a.no_calibration, downsample=a.downsample,
                method=a.method, threshold=a.threshold)

    if a.threshold is None and a.method == "valley" and r["threshold_method"] == "otsu":
        print("WARNING: histogram has no two clear peaks; fell back to Otsu. "
              "Try --downsample, or set --threshold from measured sea and land values.")

    full_h, full_w = r["db_raw"].shape
    ds = r["downsample"]
    coarse_extent = (0, r["mask"].shape[1] * ds, r["mask"].shape[0] * ds, 0)
    patches = {"sea": (a.sea_patch, "red"), "land": (a.land_patch, "yellow")}

    fig, ax = plt.subplots(1, 4, figsize=(22, 5.5))
    unit = "sigma0 dB" if r["calibration_factor"] else "dB, uncalibrated"
    lo, hi = stretch(r["db_raw"])
    ax[0].imshow(r["db_raw"], cmap="gray", vmin=lo, vmax=hi, extent=(0, full_w, full_h, 0))
    ax[0].set_title(f"Raw ({unit})")
    lo, hi = stretch(r["db_filtered"])
    ax[1].imshow(r["db_filtered"], cmap="gray", vmin=lo, vmax=hi, extent=coarse_extent)
    ax[1].set_title(f"Filtered, {ds}x{ds} blocks" if ds > 1 else "Lee-filtered")
    ax[2].imshow(r["mask"], cmap="gray", extent=coarse_extent)
    ax[2].set_title(f"Dark mask (white < {r['threshold_db']:.1f} dB)")
    for axis in ax[:3]:
        axis.set_xlabel("column")
        for name, (patch, colour) in patches.items():
            if patch:
                r0, c0, ph, pw = patch
                axis.add_patch(Rectangle((c0, r0), pw, ph, fill=False, edgecolor=colour, linewidth=2))
                axis.text(c0, r0 - 20, name, color=colour, fontsize=11)
    ax[0].set_ylabel("row")
    vals = r["db_filtered"][np.isfinite(r["db_filtered"])]
    ax[3].hist(vals, bins=200, range=tuple(np.percentile(vals, [0.5, 99.5])))
    ax[3].axvline(r["threshold_db"], color="r", label=f"threshold ({r['threshold_method']})")
    ax[3].set_xlabel(f"filtered value ({unit})")
    ax[3].set_ylabel("pixels")
    ax[3].legend()
    fig.tight_layout()
    fig.savefig(a.out, dpi=110)

    cal = f"calibrated with CF {r['calibration_factor']:.3e}" if r["calibration_factor"] else "uncalibrated"
    print(f"{cal}; ENL {a.enl}; downsample {ds}; threshold {r['threshold_db']:.2f} dB "
          f"({r['threshold_method']}); dark fraction {r['water_fraction']:.1%}; saved {a.out}")

    if a.sea_patch and a.land_patch:
        sea = patch_fraction(r["mask"], r["valid"], a.sea_patch, ds)
        land = patch_fraction(r["mask"], r["valid"], a.land_patch, ds)
        verdict = acceptance(sea, land)
        print(f"R7 check: sea patch {sea:.1%} marked dark (need >= 90%), "
              f"land patch {land:.1%} marked dark (need <= 10%) -> {verdict}")
    elif a.sea_patch or a.land_patch:
        print("R7 check needs both --sea-patch and --land-patch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
