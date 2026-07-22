import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from parser import parse_jcamp, parse_wide_table, clean_spectrum, qc_flags
from metrics import (
    emissivity_from_reflectance, planck_weighted_band, band_weighted_average,
    load_astm_g173, solar_weighted_band,
)

ROOT = Path(__file__).parent.parent
DATA = ROOT / "sample_data"


def test_jcamp_parses_real_nist_file():
    df = parse_jcamp(DATA / "ftir" / "benzene.jdx")
    assert len(df) > 100
    assert df["x"].min() > 0
    assert df.attrs["title"] == "Benzene"


def test_clean_spectrum_sorts_and_dedupes():
    df = pd.DataFrame({"x": [3, 1, 2, 1], "y": [30, 10, 20, 99]})
    out = clean_spectrum(df)
    assert list(out["x"]) == [1, 2, 3]
    assert len(out) == 3  # duplicate x=1 collapsed to first occurrence


def test_qc_flags_detects_saturation():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [50, 105, -2]})
    flags = qc_flags(df, y_is_percent=True)
    assert flags["saturated_high"] == 1
    assert flags["saturated_low"] == 1


def test_flat_reflectance_gives_analytic_emissivity():
    # A perfectly flat R=50% reflector -> epsilon = 0.5 everywhere, so any
    # Planck-weighted band must also equal exactly 0.5.
    wl = np.linspace(5, 20, 200)
    eps = emissivity_from_reflectance(np.full_like(wl, 50.0))
    result = planck_weighted_band(wl, eps, lo_um=8, hi_um=13, T_K=300.0)
    assert abs(result - 0.5) < 1e-9


def test_flat_reflectance_gives_exact_solar_weighted_value():
    astm = load_astm_g173(DATA / "uvvis" / "astm_g173_am1.5.csv")
    wl = np.linspace(280, 2500, 500)
    r = np.full_like(wl, 100.0)
    result = solar_weighted_band(wl, r, lo_nm=280, hi_nm=2500, astm_ref=astm)
    assert abs(result - 100.0) < 0.01


def test_band_weighted_average_matches_manual_case():
    x = np.array([0, 1, 2, 3])
    y = np.array([10.0, 20.0, 30.0, 40.0])
    w = np.array([1.0, 1.0, 1.0, 1.0])
    result = band_weighted_average(x, y, w, 0, 3)
    assert abs(result - 25.0) < 1e-9  # uniform weight -> simple mean of a linear ramp


def test_wide_table_reshapes_to_long():
    long = parse_wide_table(DATA / "ftir" / "synthetic_ftir_export.xlsx", x_col=1, exclude_cols=[0])
    assert set(long.columns) >= {"sample", "x", "y"}
    assert long["sample"].nunique() == 3  # Sample_A, Sample_B, Sample_C
