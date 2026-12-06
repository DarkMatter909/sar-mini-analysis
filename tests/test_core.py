"""Tests are named test_R<n>_... so verify.py can trace each one to REQUIREMENTS.md."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

import json

from sar_mini import (acceptance, analyse, block_mean, estimate_enl, lee_filter, load_scene,
                      otsu_threshold, patch_fraction, read_calibration_factor, to_db,
                      valley_threshold, water_mask)
from sar_mini.__main__ import main

RNG = np.random.default_rng(0)


def speckled_scene(h=120, w=120, water_mean=0.02, land_mean=0.5):
    """Left half 'water' (dark), right half 'land'; 1-look speckle (exponential)."""
    truth = np.zeros((h, w), bool)
    truth[:, : w // 2] = True
    mean = np.where(truth, water_mean, land_mean)
    return RNG.exponential(mean), truth


def write_tif(path, data, nodata=None, tags=None):
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1],
                       count=1, dtype="float32", transform=from_origin(0, 0, 1, 1),
                       nodata=nodata) as dst:
        dst.write(data.astype("float32"), 1)
        if tags:
            dst.update_tags(**tags)


def test_R1_db_known_values():
    assert to_db([1, 10, 100]).tolist() == pytest.approx([0, 10, 20])
    assert to_db([10], kind="amplitude")[0] == pytest.approx(20)


def test_R2_db_invalid_inputs_become_nan():
    out = to_db([0.0, -1.0, np.nan])
    assert np.isnan(out).all()


def test_R1_db_rejects_unknown_kind():
    with pytest.raises(ValueError):
        to_db([1.0], kind="power")


def test_R3_lee_reduces_speckle_keeps_contrast():
    img, truth = speckled_scene()
    out = lee_filter(img, size=5)
    interior = np.zeros_like(truth)
    interior[10:-10, 10:-10] = True
    interior &= ~(np.abs(np.arange(img.shape[1]) - img.shape[1] // 2) < 6)[None, :]
    for region in (truth & interior, ~truth & interior):
        assert out[region].std() < 0.6 * img[region].std()
        assert out[region].mean() == pytest.approx(img[region].mean(), rel=0.15)
    contrast_in = img[~truth].mean() / img[truth].mean()
    contrast_out = out[~truth].mean() / out[truth].mean()
    assert contrast_out == pytest.approx(contrast_in, rel=0.2)


def test_R4_otsu_separates_two_modes():
    v = np.concatenate([RNG.normal(-20, 2, 5000), RNG.normal(-8, 2, 5000)])
    assert -17 < otsu_threshold(v) < -11


def test_R2_otsu_rejects_all_invalid():
    with pytest.raises(ValueError):
        otsu_threshold([np.nan, np.nan])


def test_R2_water_mask_ignores_nan():
    db = np.array([[-25.0, -5.0], [np.nan, -22.0]])
    mask, thr = water_mask(db, threshold=-15.0)
    assert mask.tolist() == [[True, False], [False, True]]
    assert thr == -15.0


def test_R5_load_scene_turns_nodata_into_nan(tmp_path):
    data = np.array([[1.0, 2.0], [0.0, 4.0]])
    p = tmp_path / "s.tif"
    write_tif(p, data, nodata=0.0)
    out, _ = load_scene(p)
    assert np.isnan(out[1, 0]) and out[0, 0] == 1.0


def test_R6_end_to_end_recovers_water_fraction(tmp_path):
    img, truth = speckled_scene()
    img[:5, :] = 0.0  # invalid border
    p = tmp_path / "scene.tif"
    write_tif(p, img)
    r = analyse(p)
    assert r["valid_fraction"] == pytest.approx(1 - 5 / img.shape[0], abs=0.01)
    assert r["water_fraction"] == pytest.approx(0.5, abs=0.05)
    agree = (r["mask"] == truth)[10:-10, 10:-10].mean()
    assert agree > 0.9


def test_R7_cli_writes_figure_on_synthetic_scene(tmp_path):
    img, _ = speckled_scene(60, 60)
    p, out = tmp_path / "s.tif", tmp_path / "o.png"
    write_tif(p, img)
    main([str(p), "--out", str(out)])
    assert out.stat().st_size > 0


def test_R2_analyse_rejects_scene_with_no_valid_pixels(tmp_path):
    p = tmp_path / "empty.tif"
    write_tif(p, np.zeros((10, 10)))
    with pytest.raises(ValueError):
        analyse(p)


def test_R4_default_threshold_is_otsu():
    db = np.concatenate([RNG.normal(-20, 2, 2000), RNG.normal(-8, 2, 2000)]).reshape(40, 100)
    mask, thr = water_mask(db)
    assert thr == otsu_threshold(db)
    assert mask.mean() == pytest.approx(0.5, abs=0.05)


def test_R1_iceye_calibration_gives_sigma0_db(tmp_path):
    cf = 1.2629e-5
    p = tmp_path / "cal.tif"
    write_tif(p, np.full((20, 20), 100.0),
              tags={"ICEYE_PROPERTIES": json.dumps({"iceye:calibration_factor": cf})})
    assert read_calibration_factor(p) == pytest.approx(cf)
    r = analyse(p, kind="amplitude")
    expected = 10 * np.log10(cf * 100.0 ** 2)
    assert np.nanmax(np.abs(r["db_raw"] - expected)) < 1e-4
    assert analyse(p, kind="amplitude", calibrate=False)["calibration_factor"] is None


def test_R1_no_calibration_factor_means_uncalibrated(tmp_path):
    p = tmp_path / "plain.tif"
    write_tif(p, np.full((10, 10), 10.0))
    assert read_calibration_factor(p) is None


@pytest.mark.parametrize("looks", [1, 4, 17])
def test_R3_enl_estimate_recovers_number_of_looks(looks):
    intensity = RNG.gamma(shape=looks, scale=1.0 / looks, size=200_000)
    assert estimate_enl(intensity) == pytest.approx(looks, rel=0.1)


def test_R3_filter_uses_enl_setting():
    img, truth = speckled_scene()
    a = lee_filter(img, 5, enl=1.0)
    b = lee_filter(img, 5, enl=17.0)
    assert not np.allclose(a, b)


def test_R5_window_reads_the_requested_part(tmp_path):
    data = np.arange(1, 101, dtype=float).reshape(10, 10)
    p = tmp_path / "w.tif"
    write_tif(p, data)
    out, _ = load_scene(p, window=(2, 3, 4, 5))
    assert np.array_equal(out, data[2:6, 3:8])


def test_R5_cli_refuses_oversized_read_without_window(tmp_path, capsys):
    img, _ = speckled_scene(60, 60)
    p, out = tmp_path / "s.tif", tmp_path / "o.png"
    write_tif(p, img)
    assert main([str(p), "--out", str(out), "--max-pixels", "100"]) == 2
    assert "--window" in capsys.readouterr().out
    assert not out.exists()
    assert main([str(p), "--out", str(out), "--max-pixels", "100", "--window", "0", "0", "10", "10"]) == 0
    assert out.exists()



def close_peaks_values(seed=0):
    """Histogram shaped like the first real scene: sea peak -6.9 dB, land -4.5 dB, bright tail."""
    rng = np.random.default_rng(seed)
    return np.concatenate([rng.normal(-6.9, 0.5, 40000), rng.normal(-4.5, 1.0, 45000),
                           rng.normal(-4.5, 1.0, 15000) + rng.exponential(7, 15000)])


def harbour_scene(size=400, looks=4, seed=5):
    """Image like the real scene: sea left (-6.7 dB), land right (-4.6 dB), 3% bright points on land."""
    rng = np.random.default_rng(seed)
    sea = np.zeros((size, size), bool)
    sea[:, : size // 2] = True
    mean = 10 ** (np.where(sea, -6.7, -4.6) / 10)
    mean[(~sea) & (rng.random((size, size)) < 0.03)] *= 10 ** 1.5
    return rng.gamma(looks, mean / looks)


def test_R3_block_mean_preserves_block_means_and_ignores_nan():
    img = np.arange(16, dtype=float).reshape(4, 4)
    assert block_mean(img, 2).tolist() == [[2.5, 4.5], [10.5, 12.5]]
    img[0, 0] = np.nan
    assert block_mean(img, 2)[0, 0] == pytest.approx((1 + 4 + 5) / 3)
    assert block_mean(np.full((5, 5), 1.0), 2).shape == (2, 2)
    with pytest.raises(ValueError):
        block_mean(np.ones((3, 3)), 4)


def test_R4_valley_lands_between_close_peaks_despite_bright_tail():
    v = close_peaks_values()
    t, method = valley_threshold(v)
    assert method == "valley" and -6.2 < t < -5.2
    assert otsu_threshold(v) > 0  # documents the first real-scene failure: Otsu follows the bright tail


def test_R4_valley_falls_back_to_otsu_with_one_peak():
    v = np.random.default_rng(1).normal(-5, 1, 50000)
    t, method = valley_threshold(v)
    assert method == "otsu" and t == pytest.approx(otsu_threshold(v))


def test_R4_manual_threshold_used_as_given_and_bad_method_rejected(tmp_path):
    p = tmp_path / "s.tif"
    write_tif(p, speckled_scene(60, 60)[0])
    r = analyse(p, threshold=-3.0)
    assert r["threshold_db"] == -3.0 and r["threshold_method"] == "manual"
    with pytest.raises(ValueError):
        analyse(p, method="mean")


def test_R7_patch_fraction_uses_valid_pixels_and_scale():
    mask = np.zeros((10, 10), bool)
    mask[:, :5] = True
    valid = np.ones_like(mask)
    valid[0, 0] = False
    assert patch_fraction(mask, valid, (0, 0, 10, 5)) == 1.0
    assert patch_fraction(mask, valid, (0, 0, 10, 10)) == pytest.approx(49 / 99)
    assert patch_fraction(mask, valid, (0, 0, 40, 20), scale=4) == 1.0  # 40x20 full-res -> 10x5 coarse
    with pytest.raises(ValueError):
        patch_fraction(mask, valid, (100, 100, 5, 5))


def test_R7_acceptance_boundaries():
    assert acceptance(0.90, 0.10) == "PASS"
    assert acceptance(0.89, 0.05) == "FAIL"
    assert acceptance(0.95, 0.11) == "FAIL"


def test_R7_harbour_like_scene_fails_with_otsu_and_passes_with_valley_and_blocks(tmp_path):
    p = tmp_path / "harbour.tif"
    write_tif(p, harbour_scene())
    sea, land = (20, 20, 360, 150), (20, 230, 360, 150)

    def fractions(**kw):
        r = analyse(p, enl=4, **kw)
        ds = r["downsample"]
        return (patch_fraction(r["mask"], r["valid"], sea, ds),
                patch_fraction(r["mask"], r["valid"], land, ds))

    assert acceptance(*fractions(method="otsu")) == "FAIL"
    assert acceptance(*fractions(method="valley", downsample=4)) == "PASS"


def test_R7_cli_prints_patch_check(tmp_path, capsys):
    p, out = tmp_path / "harbour.tif", tmp_path / "o.png"
    write_tif(p, harbour_scene())
    main([str(p), "--enl", "4", "--downsample", "4", "--out", str(out),
          "--sea-patch", "20", "20", "360", "150", "--land-patch", "20", "230", "360", "150"])
    text = capsys.readouterr().out
    assert "R7 check:" in text and text.strip().endswith("-> PASS")
    assert out.exists()
