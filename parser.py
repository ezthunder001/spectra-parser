"""Ingest + clean spectra from common FTIR / UV-Vis-NIR export formats into a
tidy long-format DataFrame: columns [sample, x, x_unit, y, y_kind].

Formats handled:
  - JCAMP-DX (.jdx/.dx) — the standard exchange format for IR/UV-Vis spectra
    (NIST WebBook, most spectrometer software can export it). Supports the
    compressed ##XYDATA=(X++(Y..Y)) block used by real instrument exports.
  - Wide-block xlsx — one wavenumber/wavelength column + N sample columns of
    reflectance/transmittance, the shape integrating-sphere FTIR software
    exports (col1 wavenumber, col2 wavelength, then sample blocks).
  - Wide CSV — one wavelength column (nm) + N sample columns, the shape most
    UV-Vis-NIR spectrophotometer software exports.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd


# --------------------------------------------------------------------------
# JCAMP-DX
# --------------------------------------------------------------------------

def parse_jcamp(path: str | Path) -> pd.DataFrame:
    """Parse a JCAMP-DX (.jdx) file's ##XYDATA=(X++(Y..Y)) block.

    Handles the compressed row format instruments actually emit: each data
    row starts with an absolute X value, followed by Y values spaced at
    ##DELTAX intervals (encoded, not literal — squeezed/difference digits
    are NOT decoded here; this targets the common uncompressed-digit case
    NIST WebBook uses). Returns columns: x (native units), y, x_unit, y_unit.
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    meta: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith("##") and "=" in line:
            key, _, val = line[2:].partition("=")
            meta[key.strip().upper()] = val.strip()

    xfactor = float(meta.get("XFACTOR", 1.0))
    yfactor = float(meta.get("YFACTOR", 1.0))
    deltax = float(meta.get("DELTAX", 1.0))
    npoints = int(float(meta.get("NPOINTS", 0)))

    xy_match = re.search(r"##XYDATA=.*?\n(.*?)##END", text, re.S)
    if not xy_match:
        raise ValueError(f"No ##XYDATA block found in {path}")
    block = xy_match.group(1)

    xs, ys = [], []
    for line in block.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        x0 = float(parts[0]) * xfactor
        row_y = [float(v) * yfactor for v in parts[1:]]
        step = deltax if deltax != 0 else 1.0
        for i, y in enumerate(row_y):
            xs.append(x0 + i * step)
            ys.append(y)

    df = pd.DataFrame({"x": xs, "y": ys})
    if npoints and len(df) != npoints:
        # Not fatal — some exports round DELTAX; flag via attrs for QC.
        df.attrs["npoints_mismatch"] = (len(df), npoints)

    df["x_unit"] = meta.get("XUNITS", "unknown")
    df["y_unit"] = meta.get("YUNITS", "unknown")
    df.attrs["title"] = meta.get("TITLE", Path(path).stem)
    df.attrs["source"] = "jcamp"
    return df


# --------------------------------------------------------------------------
# Wide-format tabular exports (xlsx / csv)
# --------------------------------------------------------------------------

def parse_wide_table(
    path: str | Path,
    x_col: int = 0,
    header_row: int = 0,
    sheet_name: str | int = 0,
    exclude_cols: list[int] | None = None,
) -> pd.DataFrame:
    """Reshape a wide instrument export (1 x-column + N sample columns) into
    tidy long format: [sample, x, y].

    Auto-detects xlsx vs csv from the extension. `x_col` is the column index
    to treat as the shared x-axis (wavenumber/wavelength); every other
    numeric column becomes a sample. `exclude_cols` drops additional
    non-sample columns (e.g. a second axis column like wavenumber when
    wavelength is being used as x — the real integrating-sphere FTIR export
    shape carries both).
    """
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        raw = pd.read_excel(path, header=header_row, sheet_name=sheet_name)
    else:
        raw = pd.read_csv(path, header=header_row)

    drop_idx = {x_col, *(exclude_cols or [])}
    x_name = raw.columns[x_col]
    sample_cols = [c for i, c in enumerate(raw.columns) if i not in drop_idx]

    long = raw.melt(id_vars=[x_name], value_vars=sample_cols,
                     var_name="sample", value_name="y")
    long = long.rename(columns={x_name: "x"})
    long["x"] = pd.to_numeric(long["x"], errors="coerce")
    long["y"] = pd.to_numeric(long["y"], errors="coerce")
    long.attrs["source"] = "wide_table"
    return long.dropna(subset=["x"])


# --------------------------------------------------------------------------
# Cleaning + QC
# --------------------------------------------------------------------------

def clean_spectrum(df: pd.DataFrame, smooth_window: int | None = None) -> pd.DataFrame:
    """Sort ascending by x, drop NaN/duplicate x, optional Savitzky-Golay smoothing."""
    out = df.dropna(subset=["x", "y"]).copy()
    out = out.sort_values("x").drop_duplicates(subset="x", keep="first")
    out = out.reset_index(drop=True)

    if smooth_window:
        from scipy.signal import savgol_filter
        if len(out) > smooth_window:
            poly = min(3, smooth_window - 1)
            out["y"] = savgol_filter(out["y"].to_numpy(), smooth_window, poly)

    return out


def qc_flags(df: pd.DataFrame, y_is_percent: bool = False) -> dict:
    """Basic sanity checks. y_is_percent=True treats y as a 0-100 reflectance/
    transmittance and flags saturation/negative values."""
    flags = {}
    y = df["y"].to_numpy()
    x = df["x"].to_numpy()

    flags["n_points"] = len(df)
    flags["x_range"] = (float(x.min()), float(x.max())) if len(x) else None
    flags["has_nan"] = bool(df[["x", "y"]].isna().any().any())
    flags["monotonic_x"] = bool(np.all(np.diff(x) > 0)) if len(x) > 1 else True

    if y_is_percent:
        flags["saturated_high"] = int(np.sum(y > 100.5))
        flags["saturated_low"] = int(np.sum(y < -0.5))
    else:
        flags["negative_y"] = int(np.sum(y < 0))

    return flags
