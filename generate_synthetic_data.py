"""Generate synthetic demo files that mimic real instrument export SHAPES
(wide-block FTIR xlsx, wide UV-Vis csv) without using any real lab data.

Sample names are generic (Sample_A/B/C...) — no tie to any real formulation.
Reflectance curves are simple Gaussian-peak constructions, clearly synthetic,
used only to exercise the parser end-to-end and to sanity-check the metrics
(e.g. a perfectly flat R=100% reference must integrate to exactly 100%).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT_DIR = Path(__file__).parent / "sample_data"


def _gaussian_bump(x, center, width, height):
    return height * np.exp(-0.5 * ((x - center) / width) ** 2)


def make_synthetic_ftir_xlsx(path: Path) -> None:
    """Wide-block export: col1 wavenumber (cm-1), col2 wavelength (µm),
    then N sample reflectance columns (%) — the shape integrating-sphere
    FTIR software exports."""
    wavenumber = np.linspace(400, 4000, 300)
    wavelength_um = 10000.0 / wavenumber

    rng = np.random.default_rng(42)
    samples = {}
    # Sample_A: broadband high reflector (flat ~95%, tiny noise)
    samples["Sample_A"] = np.clip(95 + rng.normal(0, 0.5, wavenumber.size), 0, 100)
    # Sample_B: selective — reflective outside 8-13um window, absorbing inside
    base = 92 + rng.normal(0, 0.5, wavenumber.size)
    window_mask = (wavelength_um >= 8) & (wavelength_um <= 13)
    base[window_mask] -= 60
    samples["Sample_B"] = np.clip(base, 0, 100)
    # Sample_C: broadband absorber (flat ~15%)
    samples["Sample_C"] = np.clip(15 + rng.normal(0, 0.5, wavenumber.size), 0, 100)

    df = pd.DataFrame({"Wavenumber_cm-1": wavenumber, "Wavelength_um": wavelength_um})
    for name, vals in samples.items():
        df[name] = vals

    df.to_excel(path, index=False)


def make_synthetic_uvvis_csv(path: Path) -> None:
    """Wide export: col1 wavelength (nm) + N sample reflectance columns (%)."""
    wl = np.linspace(280, 2500, 400)
    rng = np.random.default_rng(7)

    samples = {}
    # flat_white_100: analytic sanity check — perfectly flat R=100%
    samples["flat_white_100"] = np.full_like(wl, 100.0)
    # broadband_white: realistic high-reflector with small structure
    samples["broadband_white"] = np.clip(
        88 + _gaussian_bump(wl, 500, 200, 6) + rng.normal(0, 1, wl.size), 0, 100
    )
    # dark_absorber: low reflectance across solar band
    samples["dark_absorber"] = np.clip(8 + rng.normal(0, 1, wl.size), 0, 100)
    # selective_mirror: high in VIS, drops in NIR (poor solar performance despite looking bright)
    vis_mask = (wl >= 400) & (wl <= 780)
    sel = np.full_like(wl, 25.0)
    sel[vis_mask] = 90.0
    samples["selective_mirror"] = np.clip(sel + rng.normal(0, 1, wl.size), 0, 100)

    df = pd.DataFrame({"Wavelength_nm": wl})
    for name, vals in samples.items():
        df[name] = vals

    df.to_csv(path, index=False)


def main() -> None:
    ftir_dir = OUT_DIR / "ftir"
    uvvis_dir = OUT_DIR / "uvvis"
    ftir_dir.mkdir(parents=True, exist_ok=True)
    uvvis_dir.mkdir(parents=True, exist_ok=True)

    make_synthetic_ftir_xlsx(ftir_dir / "synthetic_ftir_export.xlsx")
    make_synthetic_uvvis_csv(uvvis_dir / "synthetic_uvvis_export.csv")
    print("Wrote synthetic_ftir_export.xlsx and synthetic_uvvis_export.csv")


if __name__ == "__main__":
    main()
