from __future__ import annotations

import json
import math
import re
import csv
import zipfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OUT_ROOT = ROOT / "web_viewer" / "data"
DOWNLOAD_DIR = OUT_ROOT / "downloads"
DOWNLOAD_MANIFEST = OUT_ROOT / "download_manifest.json"
DOWNLOAD_ARCHIVE_PREFIX = "navfac_tsunami_processed_web_data"
DOWNLOAD_ARCHIVE_MAX_BYTES = 95 * 1024 * 1024
LEGACY_DOWNLOAD_ZIP = OUT_ROOT / f"{DOWNLOAD_ARCHIVE_PREFIX}.zip"
WEB_README = ROOT / "web_viewer" / "README.md"
PROCESSED_NFT_ROOT = ROOT / "data" / "processed" / "nft"
INSTRUMENT_LOCATIONS_XLSX = ROOT / "docs" / "setup" / "instm_locations" / "NAVFACTsunami_instm_locations_20260427.xlsx"

RAW_DAYS = [
    {
        "id": "20260428_Preliminary",
        "label": "2026-04-28 Preliminary",
        "path": ROOT / "data" / "raw" / "20260428_Preliminary",
    },
    {
        "id": "20260429_Solitary",
        "label": "2026-04-29 Solitary",
        "path": ROOT / "data" / "raw" / "20260429_Solitary",
    },
    {
        "id": "20260430",
        "label": "2026-04-30",
        "path": ROOT / "data" / "raw" / "20260430",
    },
    {
        "id": "20260501",
        "label": "2026-05-01",
        "path": ROOT / "data" / "raw" / "20260501",
    },
    {
        "id": "20260501_AngledSolitary",
        "label": "2026-05-01 Angled Solitary",
        "path": ROOT / "data" / "raw" / "20260501_AngledSolitary",
    },
    {
        "id": "20260504",
        "label": "2026-05-04",
        "path": ROOT / "data" / "raw" / "20260504",
    },
    {
        "id": "20260505_ExtraPiles",
        "label": "2026-05-05 Extra Piles",
        "path": ROOT / "data" / "raw" / "20260505_ExtraPiles",
    },
    {
        "id": "20260506_ExtraPiles",
        "label": "2026-05-06 Extra Piles",
        "path": ROOT / "data" / "raw" / "20260506_ExtraPiles",
    },
]

WINDOW = (-5.0, 55.0)
INTERP_DT = 1.0 / 60.0
BASELINE_SECONDS = 10.0
LOWPASS_CUTOFF_PERIOD_SECONDS = 0.1
LOWPASS_CUTOFF_HZ = 1.0 / LOWPASS_CUTOFF_PERIOD_SECONDS
WMSTART_THRESHOLD_VOLTS = 2.0
WAVE_REFERENCE_SEARCH_AFTER_WMSTART_SECONDS = 60.0
WAVE_REFERENCE_FALLBACK_MAX_RAW_TIME_SECONDS = 60.0


WAVE_SLOPES = {
    "wg1": 0.21005014839822278,
    "wg2": 0.20501492896713805,
    "wg3": 0.20038216279604978,
    "wg4": 0.2039842653871553,
    "wg5": 0.1497091542254628,
    "wg6": 0.12094395450169497,
    "wg7": 0.11936728556495571,
    "wg8": 0.11698649166086662,
    "wg9": 0.12427551322255499,
    "wg10": 0.12488678008955566,
    "wg11": 0.12351570548135887,
    "wg12": 0.12495171930574152,
    "wg13": 0.1293259429177678,
    "wg14": 0.1202581961512843,
    "wg15": 0.12506361119697118,
    "wg16": 0.12405604558448965,
    "wg17": 0.1258552660621266,
    "wg18": 0.12505036004927542,
    "uswg1": -0.1636319906479304,
    "uswg2": -0.168282205540681,
    "uswg3": -0.1581101397902465,
    "uswg4": -0.1667212138859489,
    "uswg5": -0.1642806872278206,
    "uswg6": -0.17353810173940903,
    "uswg7": -0.1633,
    "uswg8": -0.1650,
}

PRESSURE_SLOPES_PA = {
    "press1": 20790.22399117105,
    "press2": 20717.8460246952,
    "press3": 21092.957115026635,
    "press4": 21097.997203862687,
    "press5": 20999.559444897044,
    "press6": 21041.768009510415,
    "press7": 21059.338753856122,
    "press8": 21006.843726979085,
    "press9": 21155.959658072647,
    "press10": 21251.4281683381,
}


LAYOUT_SENSORS = []


# The 2026-05-04 instrument workbook revision leaves load-cell and pressure
# X/Y cells blank. Keep the last verified basin coordinates for layout only.
INSTRUMENT_LOCATION_FALLBACKS = {
    "load1fx": {"x": 25.2568, "y": 0.4064, "z": 0.4027},
    "load2fx": {"x": 25.2568, "y": 0.0, "z": 0.4027},
    "load3fx": {"x": 28.8128, "y": 0.0, "z": 0.7494},
    "press1": {"x": 25.2568, "y": 0.3314, "z": None},
    "press2": {"x": 25.2568, "y": 0.4814, "z": None},
    "press3": {"x": 27.5428, "y": -0.075, "z": None},
    "press4": {"x": 27.5428, "y": 0.075, "z": None},
    "press5": {"x": 27.5428, "y": 0.3314, "z": None},
    "press6": {"x": 27.5428, "y": 0.4814, "z": None},
    "press7": {"x": 29.1168, "y": -0.075, "z": None},
    "press8": {"x": 29.1168, "y": 0.075, "z": None},
    "press9": {"x": 29.1168, "y": 0.3314, "z": None},
    "press10": {"x": 29.1168, "y": 0.4814, "z": None},
}


def add_sensor(name: str, kind: str, x: float, y: float, note: str = ""):
    LAYOUT_SENSORS.append({"name": name, "kind": kind, "x": x, "y": y, "note": note})


def read_instrument_locations():
    import openpyxl

    wb = openpyxl.load_workbook(INSTRUMENT_LOCATIONS_XLSX, data_only=True, read_only=True)
    ws = wb.active
    locations = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        data_col = row[0]
        x = row[3]
        y = row[4]
        z = row[5]
        if not data_col or x is None or y is None:
            continue
        locations[str(data_col).strip().lower()] = {
            "x": float(x),
            "y": float(y),
            "z": None if z is None else float(z),
            "source": "instrument-location workbook",
        }
    wb.close()
    for key, loc in INSTRUMENT_LOCATION_FALLBACKS.items():
        if key not in locations:
            locations[key] = {**loc, "source": "fallback from last verified instrument layout"}
    return locations


INSTRUMENT_LOCATIONS = read_instrument_locations()


for i, (x, y) in enumerate(
    [
        (7.093, -1.185),
        (7.101, 1.172),
        (8.168, -0.456),
        (8.173, 0.434),
        (8.697, -0.008),
        (8.974, -0.726),
        (8.967, 0.719),
        (9.926, -0.005),
        (15.012, -0.008),
        (19.020, -0.013),
        (22.052, 0.021),
        (23.623, -0.014),
        (25.258, -2.990),
        (25.241, -0.707),
        (27.042, -2.990),
        (27.044, -0.713),
        (28.812, -2.985),
        (28.814, -0.713),
    ],
    start=1,
):
    add_sensor(f"wg{i}", "wave", x, y, "surveyed X/Y")

for i, (x, y) in enumerate(
    [
        (9.398, -1.879),
        (9.351, 1.888),
        (25.250, -0.412),
        (25.252, 0.000),
        (27.051, -0.391),
        (27.048, 0.013),
        (28.823, -0.411),
        (28.813, -0.037),
    ],
    start=1,
):
    add_sensor(f"uswg{i}", "wave", x, y, "surveyed X/Y/Z")

def instrument_location(data_column: str):
    return INSTRUMENT_LOCATIONS[data_column.lower()]


for i in range(1, 4):
    loc = instrument_location(f"load{i}Fx")
    add_sensor(f"load{i}", "load", loc["x"], loc["y"], loc["source"])

pier_start_x = (sum([25.252, 27.048, 28.813]) / 3) - 4.00 / 2
pier = {
    "centerX": pier_start_x + 6.20 / 2,
    "centerY": 0.0,
    "lengthX": 6.20,
    "widthY": 1.20,
}
pier["xMin"] = pier["centerX"] - pier["lengthX"] / 2
pier["xMax"] = pier["centerX"] + pier["lengthX"] / 2
pier["yMin"] = pier["centerY"] - pier["widthY"] / 2
pier["yMax"] = pier["centerY"] + pier["widthY"] / 2

for i in range(1, 11):
    loc = INSTRUMENT_LOCATIONS[f"press{i}"]
    add_sensor(f"press{i}", "pressure", loc["x"], loc["y"], loc["source"])


def parse_metadata(path: Path):
    meta: dict[str, str | float | list[str]] = {}
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("%"):
                break
            text = line[1:].strip()
            if text.startswith("SampleRate:"):
                meta["sampleRateHz"] = float(re.search(r"[-+]?\d+(?:\.\d+)?", text).group(0))
            elif text.startswith("ChannelNames:"):
                meta["channels"] = [part.strip() for part in text.split(":", 1)[1].split(",")]
            elif text.startswith("TrialDescription:"):
                meta["description"] = text.split(":", 1)[1].strip()
            elif text.startswith("TrialConditions:"):
                meta["conditions"] = text.split(":", 1)[1].strip()
            elif text.startswith("StartDateTimeUTC:"):
                meta["startUtc"] = text.split(":", 1)[1].strip()
    if "sampleRateHz" not in meta or "channels" not in meta:
        raise ValueError(f"Missing metadata in {path}")
    return meta


def read_matrix(path: Path, ncols: int):
    rows = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        in_data = False
        for line in f:
            if not in_data:
                if line.startswith("% [Data]"):
                    in_data = True
                continue
            line = line.strip()
            if not line:
                continue
            vals = [float(v) for v in line.split()]
            if len(vals) == ncols:
                rows.append(vals)
    return rows


def choose_files(trial_dir: Path):
    leaders = sorted(trial_dir.glob("*_pxi3_analog_leader.txt"))
    followers = sorted(trial_dir.glob("*_pxi2_analog_follower.txt"))
    if not leaders or not followers:
        raise FileNotFoundError(f"Expected leader/follower pair in {trial_dir}")
    return leaders[0], followers[0], leaders, followers


def mean(vals):
    vals = list(vals)
    return sum(vals) / len(vals) if vals else 0.0


def convert_series(raw, slope=1.0, offset=0.0):
    return [v * slope + offset for v in raw]


def t_interp_vector():
    return np.round(np.arange(WINDOW[0], WINDOW[1] + INTERP_DT / 2.0, INTERP_DT), 4)


T_INTERP = t_interp_vector()


def fft_lowpass(values, fs, cutoff_hz):
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return arr
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / fs)
    spectrum = np.fft.rfft(arr)
    spectrum[freqs > cutoff_hz] = 0.0
    return np.fft.irfft(spectrum, n=arr.size)


def zero_filter_and_interpolate(values, fs, wave_time_zero):
    baseline_n = min(len(values), max(1, int(BASELINE_SECONDS * fs)))
    arr = np.asarray(values, dtype=float)
    zeroed = arr - float(np.nanmean(arr[:baseline_n]))
    filtered = fft_lowpass(zeroed, fs, LOWPASS_CUTOFF_HZ)
    t_wave = np.arange(filtered.size, dtype=float) / fs - wave_time_zero
    y_interp = np.interp(T_INTERP, t_wave, filtered, left=np.nan, right=np.nan)
    t = [round(float(v), 4) for v in T_INTERP]
    y = [None if np.isnan(v) else round(float(v), 8) for v in y_interp]
    return t, y


def filter_and_interpolate_processed(values, time_values, wave_time_zero):
    arr = np.asarray(values, dtype=float)
    raw_time = np.asarray(time_values, dtype=float)
    if arr.size != raw_time.size:
        raise ValueError("Processed load time/value arrays have different lengths")
    if arr.size < 2:
        raise ValueError("Processed load array is too short to filter")
    fs = 1.0 / float(np.nanmedian(np.diff(raw_time)))
    baseline_n = min(arr.size, max(1, int(BASELINE_SECONDS * fs)))
    zeroed = arr - float(np.nanmean(arr[:baseline_n]))
    filtered = fft_lowpass(zeroed, fs, LOWPASS_CUTOFF_HZ)
    t_wave = raw_time - wave_time_zero
    y_interp = np.interp(T_INTERP, t_wave, filtered, left=np.nan, right=np.nan)
    pre_wave_mask = (T_INTERP >= WINDOW[0]) & (T_INTERP <= -1.0) & np.isfinite(y_interp)
    if np.any(pre_wave_mask):
        y_interp = y_interp - float(np.nanmean(y_interp[pre_wave_mask]))
    t = [round(float(v), 4) for v in T_INTERP]
    y = [None if np.isnan(v) else round(float(v), 8) for v in y_interp]
    return t, y


def zero_and_filter(values, fs):
    baseline_n = min(len(values), max(1, int(BASELINE_SECONDS * fs)))
    arr = np.asarray(values, dtype=float)
    zeroed = arr - float(np.nanmean(arr[:baseline_n]))
    return fft_lowpass(zeroed, fs, LOWPASS_CUTOFF_HZ)


def read_processed_nft_loads(day_id: str, trial_name: str):
    trial_root = PROCESSED_NFT_ROOT / day_id / trial_name
    csv_path = trial_root / "loads_processed.csv"
    metadata_path = trial_root / "loads_processed_metadata.json"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing MATLAB NFT load export: {csv_path}")

    columns = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "time" not in reader.fieldnames:
            raise ValueError(f"Processed load export is missing a time column: {csv_path}")
        for field in reader.fieldnames:
            columns[field] = []
        for row in reader:
            for field in reader.fieldnames:
                columns[field].append(float(row[field]))

    metadata = {}
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    return columns, metadata


def safe_archive_id(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")


def archive_href(path):
    return path.relative_to(ROOT / "web_viewer").as_posix()


def write_download_zip(zip_path, metadata_path, trial_paths):
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(metadata_path, "metadata.json")
        if WEB_README.exists():
            zf.write(WEB_README, "README.md")
        for path in trial_paths:
            zf.write(path, path.name)


def archive_entry(zip_path, label, trial_paths):
    return {
        "label": label,
        "file": archive_href(zip_path),
        "sizeBytes": zip_path.stat().st_size,
        "trialCount": len(trial_paths),
    }


def write_day_download_archives(day_group, metadata_path):
    day_id = safe_archive_id(day_group["id"])
    trial_paths = day_group["files"]
    if not trial_paths:
        return []

    zip_path = DOWNLOAD_DIR / f"{DOWNLOAD_ARCHIVE_PREFIX}_{day_id}.zip"
    write_download_zip(zip_path, metadata_path, trial_paths)
    initial_size = zip_path.stat().st_size
    if initial_size <= DOWNLOAD_ARCHIVE_MAX_BYTES:
        return [archive_entry(zip_path, day_group["label"], trial_paths)]

    zip_path.unlink()
    part_count = max(2, math.ceil(initial_size / DOWNLOAD_ARCHIVE_MAX_BYTES))
    while part_count <= len(trial_paths):
        part_paths = []
        entries = []
        files_per_part = math.ceil(len(trial_paths) / part_count)
        has_oversized_part = False
        for part_index in range(part_count):
            part_trial_paths = trial_paths[part_index * files_per_part : (part_index + 1) * files_per_part]
            if not part_trial_paths:
                continue
            part_zip_path = DOWNLOAD_DIR / f"{DOWNLOAD_ARCHIVE_PREFIX}_{day_id}_part{part_index + 1:02d}.zip"
            write_download_zip(part_zip_path, metadata_path, part_trial_paths)
            part_paths.append(part_zip_path)
            if part_zip_path.stat().st_size > DOWNLOAD_ARCHIVE_MAX_BYTES and len(part_trial_paths) > 1:
                has_oversized_part = True
            entries.append(
                archive_entry(
                    part_zip_path,
                    f"{day_group['label']} part {part_index + 1}",
                    part_trial_paths,
                )
            )
        if not has_oversized_part:
            return entries
        for part_path in part_paths:
            part_path.unlink(missing_ok=True)
        part_count += 1

    raise RuntimeError(f"Could not split {day_group['label']} into GitHub-safe download archives")


def write_download_archives(metadata_path, day_file_groups):
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for old_zip in DOWNLOAD_DIR.glob(f"{DOWNLOAD_ARCHIVE_PREFIX}*.zip"):
        old_zip.unlink()
    LEGACY_DOWNLOAD_ZIP.unlink(missing_ok=True)

    archives = []
    for day_group in day_file_groups:
        archives.extend(write_day_download_archives(day_group, metadata_path))

    manifest = {
        "description": "Processed web-viewer data split into GitHub-safe ZIP archives.",
        "maxArchiveBytes": DOWNLOAD_ARCHIVE_MAX_BYTES,
        "archives": archives,
    }
    DOWNLOAD_MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def first_threshold_rising_edge(values, threshold):
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return None
    above = arr > threshold
    rising = np.flatnonzero(above & np.r_[True, ~above[:-1]])
    if rising.size == 0:
        return None
    return int(rising[0])


def find_wg8_reference_index(wg8_filtered, wg8_fs, channel_map, trial_dir):
    if "wmstart" in channel_map:
        idx, rows, fs = channel_map["wmstart"]
        wmstart = np.asarray([row[idx] for row in rows], dtype=float)
        wmstart_idx = first_threshold_rising_edge(wmstart, WMSTART_THRESHOLD_VOLTS)
        if wmstart_idx is not None:
            wmstart_time = wmstart_idx / fs
            search_start_idx = max(0, int(math.floor(wmstart_time * wg8_fs)))
            search_stop_idx = min(
                wg8_filtered.size,
                int(math.ceil((wmstart_time + WAVE_REFERENCE_SEARCH_AFTER_WMSTART_SECONDS) * wg8_fs)) + 1,
            )
            if search_start_idx < search_stop_idx:
                search_values = np.full(wg8_filtered.size, -np.inf)
                search_values[search_start_idx:search_stop_idx] = wg8_filtered[search_start_idx:search_stop_idx]
                return int(np.nanargmax(search_values)), {
                    "method": "max wg8 crest after first wmstart pulse",
                    "wmstartTimeSeconds": round(float(wmstart_time), 6),
                    "wmstartThresholdVolts": WMSTART_THRESHOLD_VOLTS,
                    "searchStartSeconds": round(search_start_idx / wg8_fs, 6),
                    "searchStopSeconds": round((search_stop_idx - 1) / wg8_fs, 6),
                    "searchDurationAfterWmstartSeconds": WAVE_REFERENCE_SEARCH_AFTER_WMSTART_SECONDS,
                }

    wg8_reference_times = np.arange(wg8_filtered.size, dtype=float) / wg8_fs
    wg8_reference_mask = wg8_reference_times < WAVE_REFERENCE_FALLBACK_MAX_RAW_TIME_SECONDS
    if not np.any(wg8_reference_mask):
        raise ValueError(f"No wg8 samples before {WAVE_REFERENCE_FALLBACK_MAX_RAW_TIME_SECONDS} s in {trial_dir}")
    wg8_reference_values = np.where(wg8_reference_mask, wg8_filtered, -np.inf)
    return int(np.nanargmax(wg8_reference_values)), {
        "method": "fallback max wg8 crest before fixed raw time",
        "fallbackMaxRawReferenceTimeSeconds": WAVE_REFERENCE_FALLBACK_MAX_RAW_TIME_SECONDS,
    }


def pad_limits(vmin, vmax):
    if not math.isfinite(vmin) or not math.isfinite(vmax):
        return [-1, 1]
    if vmin == vmax:
        pad = abs(vmin) * 0.1 or 1.0
    else:
        pad = (vmax - vmin) * 0.07
    return [vmin - pad, vmax + pad]


def update_limits(lim, values):
    clean_values = [v for v in values if v is not None and math.isfinite(v)]
    if not clean_values:
        return lim
    vmin = min(clean_values)
    vmax = max(clean_values)
    if lim is None:
        return [vmin, vmax]
    return [min(lim[0], vmin), max(lim[1], vmax)]


def build_trial(trial_dir: Path, day_id: str):
    leader_file, follower_file, leaders, followers = choose_files(trial_dir)
    leader_meta = parse_metadata(leader_file)
    follower_meta = parse_metadata(follower_file)
    leader_rows = read_matrix(leader_file, len(leader_meta["channels"]))
    follower_rows = read_matrix(follower_file, len(follower_meta["channels"]))

    data = {
        "trial": trial_dir.name,
        "day": day_id,
        "description": leader_meta.get("description", ""),
        "conditions": leader_meta.get("conditions", ""),
        "selectedFiles": {
            "leader": leader_file.name,
            "follower": follower_file.name,
        },
        "availableFiles": {
            "leader": [p.name for p in leaders],
            "follower": [p.name for p in followers],
        },
        "sampleInfo": {
            "leaderRows": len(leader_rows),
            "followerRows": len(follower_rows),
            "leaderSampleRateHz": leader_meta["sampleRateHz"],
            "followerSampleRateHz": follower_meta["sampleRateHz"],
        },
        "wave": {},
        "pressure": {},
        "load": {},
        "ylims": {},
    }

    channel_sources = [
        (leader_meta, leader_rows, float(leader_meta["sampleRateHz"])),
        (follower_meta, follower_rows, float(follower_meta["sampleRateHz"])),
    ]
    channel_map = {}
    for meta, rows, fs in channel_sources:
        for idx, ch in enumerate(meta["channels"]):
            channel_map[ch] = (idx, rows, fs)

    if "wg8" not in channel_map:
        raise KeyError(f"wg8 is required for wave-time alignment in {trial_dir}")
    wg8_idx, wg8_rows, wg8_fs = channel_map["wg8"]
    wg8_raw = np.asarray([row[wg8_idx] for row in wg8_rows], dtype=float)
    wg8_calibrated = wg8_raw * WAVE_SLOPES["wg8"]
    wg8_filtered = zero_and_filter(wg8_calibrated, wg8_fs)
    wg8_crest_idx, reference_search = find_wg8_reference_index(wg8_filtered, wg8_fs, channel_map, trial_dir)
    wave_time_zero = wg8_crest_idx / wg8_fs
    wg8_crest_elevation = float(wg8_filtered[wg8_crest_idx])
    data["waveTimeReference"] = {
        "channel": "wg8",
        "crestTimeSeconds": round(wave_time_zero, 6),
        "crestElevationMeters": round(wg8_crest_elevation, 8),
        "lowpassCutoffHz": LOWPASS_CUTOFF_HZ,
        "lowpassCutoffPeriodSeconds": LOWPASS_CUTOFF_PERIOD_SECONDS,
        "referenceSearch": reference_search,
        "filter": "zero-phase FFT brick-wall low-pass before alignment/interpolation",
    }

    wave_lim = None
    # The wave-gage tab shows wg8+ and USWGs, but its shared y-limits should
    # come from the wire wave gages only so the ultrasonic channels do not
    # stretch the visual scale.
    for ch in [f"wg{i}" for i in range(8, 19)] + [f"uswg{i}" for i in range(1, 9)]:
        if ch not in channel_map:
            continue
        idx, rows, fs = channel_map[ch]
        raw = [row[idx] for row in rows]
        calibrated = convert_series(raw, WAVE_SLOPES.get(ch, 1.0), 0.0)
        t, y = zero_filter_and_interpolate(calibrated, fs, wave_time_zero)
        data["wave"][ch] = {"t": t, "y": y, "units": "m", "sensor": ch}
        if ch.startswith("wg"):
            wave_lim = update_limits(wave_lim, y)

    pressure_lim = None
    for ch in [f"press{i}" for i in range(1, 11)]:
        if ch not in channel_map:
            continue
        idx, rows, fs = channel_map[ch]
        raw = [row[idx] for row in rows]
        calibrated_kpa = [v * PRESSURE_SLOPES_PA[ch] / 1000.0 for v in raw]
        t, y = zero_filter_and_interpolate(calibrated_kpa, fs, wave_time_zero)
        data["pressure"][ch] = {"t": t, "y": y, "units": "kPa", "sensor": ch}
        pressure_lim = update_limits(pressure_lim, y)

    force_lim = None
    torque_lim = None
    processed_loads, processed_load_metadata = read_processed_nft_loads(day_id, trial_dir.name)
    processed_load_time = processed_loads["time"]
    data["loadProcessing"] = {
        "source": "MATLAB NFT processed load export",
        "path": str((PROCESSED_NFT_ROOT / day_id / trial_dir.name / "loads_processed.csv").relative_to(ROOT)),
        "matlabSource": processed_load_metadata.get("source", "sw/process_raw_nft_trial.m"),
        "forceUnits": processed_load_metadata.get("forceUnits", "N"),
        "torqueUnits": processed_load_metadata.get("torqueUnits", "Nm"),
        "slopeCorrection": processed_load_metadata.get(
            "slopeCorrection",
            "1:10 x-z force rotation applied in MATLAB; torques not corrected",
        ),
        "webFilter": "Python web builder removes first-10-s raw mean, applies 10 Hz FFT low-pass filter, interpolates to wg8 wave time, then removes -5 to -1 s pre-wave mean",
    }
    for n in range(1, 4):
        load_key = f"load{n}"
        data["load"][load_key] = {
            "forces": {},
            "torques": {},
            "units": {
                "forces": processed_load_metadata.get("forceUnits", "N"),
                "torques": processed_load_metadata.get("torqueUnits", "Nm"),
            },
        }
        for comp in ["Fx", "Fy", "Fz"]:
            ch = f"{load_key}{comp}"
            if ch not in processed_loads:
                raise KeyError(f"Missing {ch} in MATLAB NFT load export for {day_id}/{trial_dir.name}")
            t, y = filter_and_interpolate_processed(processed_loads[ch], processed_load_time, wave_time_zero)
            data["load"][load_key]["forces"][comp] = {"t": t, "y": y}
            force_lim = update_limits(force_lim, y)
        for comp in ["Tx", "Ty", "Tz"]:
            ch = f"{load_key}{comp}"
            if ch not in processed_loads:
                raise KeyError(f"Missing {ch} in MATLAB NFT load export for {day_id}/{trial_dir.name}")
            t, y = filter_and_interpolate_processed(processed_loads[ch], processed_load_time, wave_time_zero)
            data["load"][load_key]["torques"][comp] = {"t": t, "y": y}
            torque_lim = update_limits(torque_lim, y)

    data["ylims"] = {
        "wave": pad_limits(*(wave_lim or [-1, 1])),
        "pressure": pad_limits(*(pressure_lim or [-1, 1])),
        "loadForce": pad_limits(*(force_lim or [-1, 1])),
        "loadTorque": pad_limits(*(torque_lim or [-1, 1])),
    }
    return data


def main():
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    days = []
    day_file_groups = []
    written_count = 0
    for day in RAW_DAYS:
        trials = []
        day_json_files = []
        raw_root = day["path"]
        for trial_dir in sorted(raw_root.glob("Trial*")):
            if not trial_dir.is_dir():
                continue
            trial_data = build_trial(trial_dir, day["id"])
            out_name = f"{day['id']}_{trial_dir.name}.json"
            out_path = OUT_ROOT / out_name
            out_path.write_text(json.dumps(trial_data, separators=(",", ":")), encoding="utf-8")
            day_json_files.append(out_path)
            trials.append(
                {
                    "id": f"{day['id']}::{trial_dir.name}",
                    "label": trial_dir.name,
                    "day": day["id"],
                    "file": f"data/{out_name}",
                    "description": trial_data["description"],
                    "conditions": trial_data["conditions"],
                    "selectedFiles": trial_data["selectedFiles"],
                    "sampleInfo": trial_data["sampleInfo"],
                    "waveTimeReference": trial_data["waveTimeReference"],
                }
            )
            written_count += 1
        days.append({"id": day["id"], "label": day["label"], "trials": trials})
        day_file_groups.append({"id": day["id"], "label": day["label"], "files": day_json_files})

    metadata = {
        "generatedFrom": [str(day["path"].relative_to(ROOT)) for day in RAW_DAYS],
        "windowSeconds": list(WINDOW),
        "interpolationDtSeconds": INTERP_DT,
        "baselineSeconds": BASELINE_SECONDS,
        "waveTimeReference": {
            "channel": "wg8",
            "lowpassCutoffHz": LOWPASS_CUTOFF_HZ,
            "lowpassCutoffPeriodSeconds": LOWPASS_CUTOFF_PERIOD_SECONDS,
            "method": "max wg8 crest after first wmstart pulse; fixed-time fallback only if wmstart is unavailable",
            "wmstartThresholdVolts": WMSTART_THRESHOLD_VOLTS,
            "searchDurationAfterWmstartSeconds": WAVE_REFERENCE_SEARCH_AFTER_WMSTART_SECONDS,
            "fallbackMaxRawReferenceTimeSeconds": WAVE_REFERENCE_FALLBACK_MAX_RAW_TIME_SECONDS,
            "filter": "zero-phase FFT brick-wall low-pass before alignment/interpolation",
        },
        "days": days,
        "layout": {
            "basin": {"lengthM": 48.8, "yMin": -26.5 / 2, "yMax": 26.5 / 2, "waveMakerX": 0},
            "pier": pier,
            "sensors": LAYOUT_SENSORS,
        },
    }
    metadata_path = OUT_ROOT / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    download_manifest = write_download_archives(metadata_path, day_file_groups)

    print(f"Wrote {written_count} trial JSON files to {OUT_ROOT}")
    print(f"Wrote {len(download_manifest['archives'])} processed-data ZIP files to {DOWNLOAD_DIR}")
    print(f"Wrote download manifest to {DOWNLOAD_MANIFEST}")


if __name__ == "__main__":
    main()
