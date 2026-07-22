"""Derived spectroscopic metrics: Planck-weighted band integration (FTIR/
emissivity use case) and ASTM G173 AM1.5 solar-weighted band integration
(UV-Vis/solar-reflectance use case).

Both are the same underlying operation — integrate a spectrum against a
reference weighting function over a band — implemented once and reused.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

H = 6.62607015e-34   # Planck constant, J*s
C = 2.99792458e8     # speed of light, m/s
KB = 1.380649e-23    # Boltzmann constant, J/K


def planck_spectral_radiance(wavelength_um: np.ndarray, T_K: float) -> np.ndarray:
    """Blackbody spectral radiance (W/m^2/sr/m) at wavelength(s) in µm."""
    lam = np.asarray(wavelength_um, dtype=float) * 1e-6
    return (2 * H * C**2 / lam**5) / np.expm1(H * C / (lam * KB * T_K))


def band_weighted_average(
    x: np.ndarray, y: np.ndarray, weight: np.ndarray, lo: float, hi: float,
) -> float:
    """Generic weighted-average of y over [lo, hi] on axis x, weighted by
    `weight` (same length as x). Used for both Planck- and ASTM-weighting."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    weight = np.asarray(weight, dtype=float)
    mask = (x >= lo) & (x <= hi) & np.isfinite(y) & np.isfinite(weight)
    if mask.sum() < 2:
        raise ValueError(f"Band [{lo}, {hi}] has <2 usable points — cannot integrate")
    num = np.trapezoid(y[mask] * weight[mask], x[mask])
    den = np.trapezoid(weight[mask], x[mask])
    return float(num / den)


# --------------------------------------------------------------------------
# FTIR: Kirchhoff emissivity + Planck-band weighting
# --------------------------------------------------------------------------

def emissivity_from_reflectance(reflectance_pct: np.ndarray) -> np.ndarray:
    """Kirchhoff's law for an opaque solid: epsilon = 1 - R (no transmission).
    Input is reflectance in percent (0-100)."""
    return 1.0 - np.asarray(reflectance_pct, dtype=float) / 100.0


def planck_weighted_band(
    wavelength_um: np.ndarray, value: np.ndarray, lo_um: float, hi_um: float,
    T_K: float = 300.0,
) -> float:
    """Planck-weighted average of `value` (e.g. emissivity) over a wavelength
    band — the standard way to collapse a spectrum into a single
    temperature-relevant number (e.g. atmospheric-window emissivity)."""
    weight = planck_spectral_radiance(wavelength_um, T_K)
    return band_weighted_average(wavelength_um, value, weight, lo_um, hi_um)


# --------------------------------------------------------------------------
# UV-Vis: ASTM G173 AM1.5 solar-weighted band integration
# --------------------------------------------------------------------------

def load_astm_g173(path: str | Path) -> pd.DataFrame:
    """Load the public ASTM G173-03 reference solar spectrum
    (NREL, Global Tilt AM1.5). Columns: Wvlgth nm, Global tilt W*m-2*nm-1."""
    df = pd.read_csv(path)
    df.columns = ["wavelength_nm", "irradiance"]
    return df.sort_values("wavelength_nm").reset_index(drop=True)


def solar_weighted_band(
    wavelength_nm: np.ndarray, value_pct: np.ndarray, lo_nm: float, hi_nm: float,
    astm_ref: pd.DataFrame,
) -> float:
    """AM1.5-weighted average of a reflectance/transmittance spectrum
    (percent, 0-100) over [lo_nm, hi_nm], e.g. R_solar over the full solar
    band (280-2500 nm) or R_vis over (400-780 nm)."""
    irr_interp = np.interp(
        wavelength_nm, astm_ref["wavelength_nm"], astm_ref["irradiance"]
    )
    return band_weighted_average(wavelength_nm, value_pct, irr_interp, lo_nm, hi_nm)
