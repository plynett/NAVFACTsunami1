# NAVFAC Tsunami Static Data Viewer

This folder contains a fully static browser viewer for the OSU Directional Wave Basin NAVFAC tsunami experiments. The page groups trials by raw-data directory in the left sidebar and displays wave gage, pressure sensor, and load-cell time series in the main panel.

The web page does not run server-side processing. All data shown in the browser are prebuilt into JSON files under `web_viewer/data`.

## Run The Viewer

From this folder:

```powershell
python -m http.server 8080
```

Then open:

```text
http://localhost:8080/
```

The Python command is only a static file server.

## Current Trial Inventory

The current build includes:

| Raw directory | Trials |
| --- | ---: |
| `20260428_Preliminary` | 10 |
| `20260429_Solitary` | 16 |
| `20260430` | 18 |
| `20260501` | 20 |
| `20260501_AngledSolitary` | 2 |
| `20260504` | 22 |
| `20260505_ExtraPiles` | 18 |
| `20260506_ExtraPiles` | 22 |

Total: 128 trials.

## Processing Overview

The processing is split into two stages:

1. MATLAB processes load-cell strain-gage channels into physical forces and moments.
2. Python packages wave, pressure, and MATLAB-processed load data into static JSON for the web viewer.

This split is intentional. The load-cell calibration matrices and slope correction stay in MATLAB, while Python performs web-display processing that is common across sensor types: filtering, wg8 wave-time alignment, interpolation, and display-window zeroing.

## Source Data

Raw DAQ files are read from:

```text
data/raw/<day>/<Trial##>/
```

Each trial normally contains:

```text
*_pxi3_analog_leader.txt
*_pxi2_analog_follower.txt
```

Some early preliminary trial folders contain more than one analog leader/follower pair. For consistency with the Python web builder, the MATLAB load export stages only the first sorted leader/follower pair into a scratch raw-data tree before processing.

Instrument layout is read from:

```text
docs/setup/instm_locations/NAVFACTsunami_instm_locations_20260427.xlsx
```

## Stage 1: MATLAB NFT Load Processing

The MATLAB batch exporter is:

```text
analysis/nft_processing_test/export_all_nft_loads.m
```

Run it from the project root:

```powershell
matlab -batch "run('E:\Dropbox\projects\Navy_MarineStructure_Loads\OSU_tests_4_26\analysis\nft_processing_test\export_all_nft_loads.m')"
```

The exporter calls the supplied NFT processing function:

```text
sw/process_raw_nft_trial.m
```

with dependencies from:

```text
sw/toolbox/
```

### MATLAB Load-Cell Processing Details

For each trial, MATLAB:

- Loads the selected raw leader/follower analog files.
- Loads calibration summaries from `data/calibration/summary`.
- Loads instrument locations from `docs/setup/instm_locations`.
- Uses `process_raw_nft_trial.m` to process the trial.
- Applies the custom six-channel load-cell calibration matrices:
  - `FT60347` for `load1`
  - `FT44246` for `load2`
  - `FT59377` for `load3`
- Converts the six raw strain-gage channels for each load cell into `Fx`, `Fy`, `Fz`, `Tx`, `Ty`, and `Tz`.
- Zeroes each calibrated load channel using the processor's still-water `zero_range`.
- Applies a 1:10 x-z slope correction to force channels only.

The slope correction assumes the load cells are mounted on a 1/10 slope with bottom elevation increasing in positive `x`, with no `y`-direction slope. The correction rotates local load-cell force axes into basin axes:

```matlab
theta = atan(1/10);
Fx_global = Fx_local*cos(theta) - Fz_local*sin(theta);
Fz_global = Fx_local*sin(theta) + Fz_local*cos(theta);
Fy_global = Fy_local;
```

Torques are not slope-corrected at this time.

### MATLAB Load Export Outputs

Processed load data are written to:

```text
data/processed/nft/<day>/<Trial##>/loads_processed.csv
data/processed/nft/<day>/<Trial##>/loads_processed_metadata.json
```

The CSV contains:

```text
time,
load1Fx, load1Fy, load1Fz, load1Tx, load1Ty, load1Tz,
load2Fx, load2Fy, load2Fz, load2Tx, load2Ty, load2Tz,
load3Fx, load3Fy, load3Fz, load3Tx, load3Ty, load3Tz
```

Load force units are `N`. Load torque units are `Nm`.

The MATLAB export also writes:

```text
data/processed/nft/manifest.mat
```

Use this to confirm that all trials exported successfully.

## Stage 2: Python Static Web Data Build

The static JSON builder is:

```text
web_viewer/scripts/build_static_data.py
```

Run it from the project root after the MATLAB load export:

```powershell
& 'C:\Users\patri\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' web_viewer\scripts\build_static_data.py
```

The builder writes one JSON file per trial:

```text
web_viewer/data/<day>_<Trial##>.json
```

and the sidebar/layout metadata:

```text
web_viewer/data/metadata.json
```

## Wave-Time Reference

All plotted time series use a common wave-time axis:

```text
t_wave = raw_time - t_wg8_crest
```

The output web time vector is:

```text
-5 s to 55 s, dt = 1/60 s
```

The reference crest is chosen from filtered `wg8` as follows:

1. Detect the first `wmstart` rising edge using a 2 V threshold.
2. Search for the maximum filtered `wg8` crest in the 60 seconds after that first `wmstart` pulse.
3. If `wmstart` is unavailable, fall back to the maximum filtered `wg8` crest before raw time 60 seconds.

This avoids accidentally aligning to late test waves while still handling trials where the real wave arrives after raw time 60 seconds.

## Web Filtering And Interpolation

The Python builder applies a 10 Hz low-pass filter for web display. This corresponds to removing periods shorter than 0.1 seconds.

The implementation uses an FFT brick-wall low-pass:

```text
cutoff period = 0.1 s
cutoff frequency = 10 Hz
```

After filtering, each channel is interpolated to the common `-5` to `55 s` wave-time vector with `dt = 1/60 s`.

## Wave Gage Processing

Wave gages are read directly from the raw DAQ files.

Python processing:

- Converts raw voltage to meters using the hard-coded `WAVE_SLOPES` table in `build_static_data.py`.
- Removes the first 10 seconds mean.
- Applies the 10 Hz FFT low-pass filter.
- Shifts to wg8 wave time.
- Interpolates to `dt = 1/60 s`.

Displayed wave gages:

- `wg8` through `wg18`
- `uswg3` through `uswg8` in the layout
- `uswg1` and `uswg2` are available in data but intentionally excluded from the layout

Wave-gage y-limits are computed per trial using wire wave gages only, not ultrasonic wave gages.

## Pressure Sensor Processing

Pressure sensors are read directly from the raw DAQ files.

Python processing:

- Converts raw voltage to kPa using the hard-coded `PRESSURE_SLOPES_PA` table in `build_static_data.py`.
- Removes the first 10 seconds mean.
- Applies the 10 Hz FFT low-pass filter.
- Shifts to wg8 wave time.
- Interpolates to `dt = 1/60 s`.

The pressure tab plots sensors as pairs:

- `press1` and `press2`
- `press3` and `press4`
- `press5` and `press6`
- `press7` and `press8`
- `press9` and `press10`

## Load Cell Processing In The Web Data

Load cells are not calibrated in Python. Python reads the MATLAB NFT processed CSV files from:

```text
data/processed/nft/<day>/<Trial##>/loads_processed.csv
```

For load channels, Python performs web-display processing only:

- Removes the first 10 seconds raw mean from the MATLAB-processed channel.
- Applies the same 10 Hz FFT low-pass filter used for other sensors.
- Shifts to wg8 wave time.
- Interpolates to `dt = 1/60 s`.
- Removes the mean over the displayed pre-wave window, `-5 s` to `-1 s`, so web load plots are visually zeroed before wave arrival.

Forces shown on the web page are in `N` and include the MATLAB 1:10 slope correction. Torques shown on the web page are in `Nm` and are not slope-corrected.

## Layout Processing

The layout plots are generated dynamically in the browser from `metadata.json`.

The pier rectangle is included in the load-cell and pressure-sensor layout extents. The pier dimensions used in the viewer are:

```text
length in x = 6.2 m
width in y = 1.2 m
```

The wavemaker is shown at:

```text
x = 0
```

Sensor coordinates are in the basin coordinate system from the instrument-location workbook.

## Browser Plot Behavior

The viewer uses vendored Chart.js from:

```text
web_viewer/vendor/
```

Plot behavior:

- Hover over curves to see values.
- Drag across a plot to zoom the x-axis.
- Y-axis limits remain fixed for the currently plotted series.
- Load-cell force y-limits are computed independently from the plotted force series.
- Load-cell torque y-limits are computed independently from the plotted torque series.

## Download Archives

The processed-data download is split into day-level ZIP archives so the static web files stay below GitHub's 100 MB per-file limit. The builder writes these archives to:

```text
web_viewer/data/downloads/
```

and writes the web-page download list to:

```text
web_viewer/data/download_manifest.json
```

Each archive includes:

- `metadata.json`
- `README.md`
- The processed trial JSON files for that day, or for that day-part if a day ever has to be split further.

## Full Rebuild Checklist

When raw data are added or the load-cell processing changes:

1. Add any new raw day directory to `dayIds` in:

```text
analysis/nft_processing_test/export_all_nft_loads.m
```

2. Add the same day to `RAW_DAYS` in:

```text
web_viewer/scripts/build_static_data.py
```

3. Run the MATLAB NFT load export:

```powershell
matlab -batch "run('E:\Dropbox\projects\Navy_MarineStructure_Loads\OSU_tests_4_26\analysis\nft_processing_test\export_all_nft_loads.m')"
```

4. Verify the MATLAB manifest reports zero errors:

```powershell
matlab -batch "load('E:\Dropbox\projects\Navy_MarineStructure_Loads\OSU_tests_4_26\data\processed\nft\manifest.mat','manifest'); fprintf('ok=%d error=%d total=%d\n', sum(strcmp({manifest.status},'ok')), sum(strcmp({manifest.status},'error')), numel(manifest));"
```

5. Rebuild the web JSON and split download archives:

```powershell
& 'C:\Users\patri\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' web_viewer\scripts\build_static_data.py
```

6. Serve the viewer:

```powershell
cd E:\Dropbox\projects\Navy_MarineStructure_Loads\OSU_tests_4_26\web_viewer
python -m http.server 8080
```

7. Open:

```text
http://localhost:8080/
```

## Important Notes

- Do not rewrite the NFT load-cell calibration matrices in Python. The MATLAB scripts are the source of truth for load-cell processing.
- If a MATLAB processed load CSV is missing, the Python web builder should fail clearly instead of silently falling back to raw load voltages.
- The web JSON files are derived artifacts. If raw data, calibration files, location files, or MATLAB load processing changes, rerun both processing stages.
