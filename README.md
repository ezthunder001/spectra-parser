# Spectra Parser

FTIR / UV-Vis-NIR instrument-export cleanup pipeline: messy wide-format
xlsx/csv/JCAMP-DX spectra → tidy long-format data + QC flags + physically
meaningful derived metrics (Kirchhoff emissivity, ASTM G173 solar-weighted
reflectance).

## Why this exists

Spectrometer software exports spectra in whatever shape is convenient for the
instrument, not for analysis: wide tables with 1-2 axis columns and N sample
columns, mixed units (wavenumber cm⁻¹ vs wavelength µm vs nm), or the
JCAMP-DX exchange format with several different data-compression schemes.
Every downstream calculation (emissivity, solar reflectance, band ratios)
first needs the same tidy long-format table. This tool does that step once,
generically, instead of once per experiment script.

## What it does

1. **Ingest** — `parse_jcamp()` for JCAMP-DX (.jdx), `parse_wide_table()` for
   wide xlsx/csv exports (auto-detects the format from the extension).
2. **Clean** — `clean_spectrum()`: sort ascending, drop NaN/duplicate x,
   optional Savitzky-Golay smoothing.
3. **QC** — `qc_flags()`: point count, x-range, monotonicity, saturation
   (R>100%/negative) checks.
4. **Derive**
   - FTIR: `emissivity_from_reflectance()` (Kirchhoff, ε=1-R for an opaque
     solid) + `planck_weighted_band()` (Planck-weighted average over a
     wavelength band at a given temperature — e.g. the 8-13 µm atmospheric
     window at 300 K, the standard radiative-cooling metric).
   - UV-Vis: `solar_weighted_band()` (ASTM G173 AM1.5 irradiance-weighted
     average reflectance/transmittance over a wavelength band — e.g.
     R_solar over 280-2500 nm).

Both derived metrics reduce to the same operation
(`metrics.band_weighted_average`) — a spectrum weighted by a reference
function and integrated over a band — implemented once and reused.

## Data

**Real:**
- `sample_data/ftir/*.jdx` — public IR spectra (benzene, toluene, acetone)
  from [NIST WebBook](https://webbook.nist.gov/chemistry/) (NIST Standard
  Reference Data Program). Used here for parsing/QC demonstration; cite NIST
  WebBook for any other use.
- `sample_data/uvvis/astm_g173_am1.5.csv` — public ASTM G173-03 reference
  solar spectrum (NREL, Global Tilt AM1.5).

**Synthetic** (`generate_synthetic_data.py`, clearly labeled, not real
measurements): a wide-block FTIR reflectance export and a wide UV-Vis
reflectance export, generic sample names (`Sample_A/B/C`,
`flat_white_100`/`broadband_white`/`dark_absorber`/`selective_mirror`) —
used to exercise the wide-table parser and the emissivity/solar-reflectance
metrics end-to-end, since no material-family-identifying data is used here.

## Honesty check baked into the demo

`flat_white_100` is a perfectly flat R=100% synthetic reflector. Any
correctly-implemented solar-weighted integral of a flat spectrum must return
exactly 100%, regardless of the reference weighting curve — this is an
analytic identity, not a fitted result. `run_demo.py` asserts it and prints
pass/fail, the same "compare against a known baseline before trusting the
number" discipline as the [bangkok-weather-aqi](https://github.com/ezthunder001/bangkok-weather-aqi)
ML forecaster.

## Known limitation

JCAMP-DX supports several compressed Y-value encodings (PAC, SQZ, DIF, DUP).
This parser handles the plain space-delimited digit layout (what NIST
WebBook's default gas-phase IR spectra use). A PAC-encoded file
(`polystyrene.jdx`, tested during development) fails to parse and was
dropped from the sample set rather than silently mis-parsed — full
JCAMP compression support is a reasonable v2 extension, not pretended here.

## Run it

```bash
pip install -r requirements.txt
python generate_synthetic_data.py   # writes sample_data/*/synthetic_*
python run_demo.py                  # parses everything, writes output/
pytest tests/
```

`run_demo.py` writes tidy per-sample CSVs, three summary CSVs, and a
3-panel spectra overview plot to `output/`.

## Project structure

```
spectra_parser/
├── parser.py                    # ingest (JCAMP-DX, wide xlsx/csv) + clean + QC
├── metrics.py                   # Planck-weighted + ASTM-weighted band integration
├── generate_synthetic_data.py   # builds the synthetic demo files
├── run_demo.py                  # end-to-end demo over sample_data/
├── tests/test_parser.py         # analytic sanity checks + real-file parsing
└── sample_data/
    ├── ftir/*.jdx                       # real NIST WebBook spectra
    └── uvvis/astm_g173_am1.5.csv        # real ASTM G173 reference
```
