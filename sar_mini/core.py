"""Small, tested building blocks for a first look at a SAR scene.

Pipeline: load -> mask invalid pixels -> Lee speckle filter (linear scale)
-> convert to dB -> Otsu threshold -> water mask.

Limits (also listed in the README): calibration uses ICEYE's factor when present
(no terrain correction), the Lee filter assumes a known number of looks, and a
dark pixel is not always water (radar shadow, smooth surfaces).
"""
from __future__ import annotations

import warnings

import numpy as np
from scipy import ndimage


def load_scene(path, band: int = 1, window=None):
    """Read one band of a GeoTIFF as float64; nodata becomes NaN.

    window: optional (row, col, height, width) to read only part of the image.
    """
    import rasterio
    from rasterio.windows import Window

    with rasterio.open(path) as src:
        win = Window(window[1], window[0], window[3], window[2]) if window else None
        data = src.read(band, window=win).astype("float64")
        nodata = src.nodata
        profile = src.profile
    if nodata is not None:
        data = np.where(data == nodata, np.nan, data)
    return data, profile


def read_calibration_factor(path):
    """Return ICEYE's calibration factor from the file's metadata, or None if absent."""
    import json

    import rasterio

    with rasterio.open(path) as src:
        props = src.tags().get("ICEYE_PROPERTIES")
    if not props:
        return None
    cf = json.loads(props).get("iceye:calibration_factor")
    return float(cf) if cf is not None else None


def estimate_enl(intensity):
    """Equivalent number of looks of a homogeneous intensity patch: mean^2 / variance."""
    v = np.asarray(intensity, dtype="float64")
    v = v[np.isfinite(v)]
    if v.size < 2 or v.var() == 0:
        raise ValueError("need a patch with at least 2 finite, varying values")
    return float(v.mean() ** 2 / v.var())


def to_db(values, kind: str = "intensity"):
    """Convert linear values to decibels. Non-positive or NaN -> NaN.

    kind="intensity": 10*log10(x); kind="amplitude": 20*log10(x).
    Check the product metadata to see which one your scene is.
    """
    if kind not in ("intensity", "amplitude"):
        raise ValueError("kind must be 'intensity' or 'amplitude'")
    v = np.asarray(values, dtype="float64")
    out = np.full(v.shape, np.nan)
    ok = v > 0  # False for NaN as well
    out[ok] = (10.0 if kind == "intensity" else 20.0) * np.log10(v[ok])
    return out


def lee_filter(img, size: int = 5, enl: float = 1.0):
    """Lee speckle filter on linear-scale, NaN-free intensity.

    Textbook form: weight = 1 - Cu^2 / Ci^2, where Cu^2 = 1/ENL is the
    speckle variation coefficient and Ci^2 the local one. ENL (equivalent
    number of looks) defaults to 1; check your product's documentation.
    """
    img = np.asarray(img, dtype="float64")
    mean = ndimage.uniform_filter(img, size)
    sq_mean = ndimage.uniform_filter(img ** 2, size)
    local_var = np.maximum(sq_mean - mean ** 2, 0.0)
    ci2 = local_var / np.maximum(mean ** 2, 1e-12)
    weight = np.clip(1.0 - (1.0 / enl) / np.maximum(ci2, 1e-12), 0.0, 1.0)
    return mean + weight * (img - mean)


def otsu_threshold(values, bins: int = 256) -> float:
    """Threshold that maximises between-class variance (finite values only)."""
    v = np.asarray(values, dtype="float64")
    v = v[np.isfinite(v)]
    if v.size == 0:
        raise ValueError("no finite values")
    hist, edges = np.histogram(v, bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * centers)
    mu0 = m0 / np.maximum(w0, 1)
    mu1 = (m0[-1] - m0) / np.maximum(w1, 1)
    between = w0 * w1 * (mu0 - mu1) ** 2
    return float(centers[np.argmax(between)])


def valley_threshold(values, bins: int = 256, smooth_bins: float = 2.0,
                     min_prominence: float = 0.05):
    """Threshold at the lowest point between the two highest histogram peaks.

    The histogram covers the 0.5-99.5 percentile range, so a long bright tail
    (buildings, ships) cannot pull the threshold away from the two main peaks.
    Returns (threshold, method) where method is "valley", or "otsu" when the
    histogram does not have two peaks (fallback).
    """
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks

    v = np.asarray(values, dtype="float64")
    v = v[np.isfinite(v)]
    if v.size == 0:
        raise ValueError("no finite values")
    lo, hi = np.percentile(v, [0.5, 99.5])
    hist, edges = np.histogram(v, bins=bins, range=(lo, hi))
    centers = (edges[:-1] + edges[1:]) / 2
    h = gaussian_filter1d(hist.astype(float), smooth_bins)
    peaks, _ = find_peaks(h, prominence=min_prominence * h.max())
    if len(peaks) < 2:
        return otsu_threshold(v), "otsu"
    p1, p2 = sorted(peaks[np.argsort(h[peaks])[-2:]])
    valley = p1 + int(np.argmin(h[p1:p2 + 1]))
    return float(centers[valley]), "valley"


def block_mean(img, n: int):
    """Average n x n blocks (NaN-aware); edges that do not fill a block are dropped."""
    img = np.asarray(img, dtype="float64")
    if n <= 1:
        return img
    h, w = (img.shape[0] // n) * n, (img.shape[1] // n) * n
    if h == 0 or w == 0:
        raise ValueError("image smaller than one block")
    blocks = img[:h, :w].reshape(h // n, n, w // n, n)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(blocks, axis=(1, 3))


def patch_fraction(mask, valid, patch, scale: int = 1):
    """Fraction of valid pixels marked dark inside patch = (row, col, height, width).

    Patch coordinates are in full-resolution window pixels; `scale` is the block size
    used for the mask, so the patch is converted to the mask's coarser grid.
    """
    r0, c0, h, w = patch
    rs, cs = slice(r0 // scale, (r0 + h) // scale), slice(c0 // scale, (c0 + w) // scale)
    m, v = np.asarray(mask)[rs, cs], np.asarray(valid)[rs, cs]
    if m.size == 0 or not v.any():
        raise ValueError(f"patch {patch} has no valid pixels inside the analysed area")
    return float(m[v].mean())


def acceptance(sea_fraction, land_fraction, sea_min: float = 0.9, land_max: float = 0.1):
    """R7 verdict: PASS if sea >= sea_min marked dark and land <= land_max."""
    ok = sea_fraction >= sea_min and land_fraction <= land_max
    return "PASS" if ok else "FAIL"


def water_mask(db, threshold: float | None = None):
    """Boolean mask of dark (low-backscatter) pixels; NaN pixels are False.

    Returns (mask, threshold_used). Threshold defaults to Otsu.
    """
    db = np.asarray(db, dtype="float64")
    if threshold is None:
        threshold = otsu_threshold(db)
    with np.errstate(invalid="ignore"):
        mask = db < threshold
    return mask, threshold


def analyse(path, kind: str = "intensity", size: int = 5, window=None, enl: float = 1.0,
            calibrate: bool = True, downsample: int = 1, method: str = "valley",
            threshold: float | None = None):
    """Run the whole pipeline on a GeoTIFF and return the intermediate results.

    Steps: read (optionally a window) -> intensity -> ICEYE calibration if present
    (sigma0 = CF * DN^2 for amplitude) -> Lee filter -> optional n x n block mean
    -> dB -> threshold (manual, "valley" or "otsu") -> mask.
    """
    if method not in ("valley", "otsu"):
        raise ValueError("method must be 'valley' or 'otsu'")
    raw, profile = load_scene(path, window=window)
    if kind == "amplitude":
        raw = raw ** 2  # filter on intensity, then report as intensity dB
    cf = read_calibration_factor(path) if calibrate else None
    if cf is not None:
        raw = raw * cf
    valid_full = np.isfinite(raw) & (raw > 0)
    if not valid_full.any():
        raise ValueError("scene has no valid pixels")
    filled = np.where(valid_full, raw, np.median(raw[valid_full]))
    filtered = np.where(valid_full, lee_filter(filled, size, enl=enl), np.nan)
    coarse = block_mean(filtered, downsample)
    valid = np.isfinite(coarse) & (coarse > 0)
    db_raw = to_db(np.where(valid_full, raw, np.nan))
    db_filt = to_db(coarse)
    if threshold is not None:
        thr, used = float(threshold), "manual"
    elif method == "valley":
        thr, used = valley_threshold(db_filt)
    else:
        thr, used = otsu_threshold(db_filt), "otsu"
    mask, thr = water_mask(db_filt, threshold=thr)
    return {
        "db_raw": db_raw,
        "db_filtered": db_filt,
        "mask": mask,
        "valid": valid,
        "threshold_db": thr,
        "threshold_method": used,
        "downsample": max(int(downsample), 1),
        "water_fraction": float(mask[valid].mean()),
        "valid_fraction": float(valid_full.mean()),
        "profile": profile,
        "calibration_factor": cf,
    }
