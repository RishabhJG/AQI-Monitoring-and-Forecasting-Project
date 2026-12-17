"""Run the whole KHJ230 AQI forecasting pipeline end to end.

    python run_pipeline.py              # everything (download -> forecast)
    python run_pipeline.py --skip-download
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [  # (script, arguments, is_download)
    ("01_data_collection/fetch_air_quality.py", [], True),       # CAMS pollutants (EU Copernicus)
    ("01_data_collection/fetch_weather.py", [], True),           # ERA5 weather (ECMWF)
    ("01_data_collection/fetch_imd_gridded.py", [], True),       # IMD gridded rain/temperature (cross-check)
    ("01_data_collection/fetch_fires_bhuvan.py", [], True),      # ISRO Bhuvan fire alerts
    ("01_data_collection/build_calendar.py", [], True),
    ("01_data_collection/fetch_ground_openaq.py", [], True),     # CPCB Bapunagar history (OpenAQ archive)
    ("01_data_collection/fetch_ground_live_cpcb.py", [], True),  # CPCB real-time feed (data.gov.in)
    ("02_preprocessing/build_daily_dataset.py", [], False),
    ("03_eda/eda.py", [], False),
    ("04_feature_engineering/build_features.py", [], False),
    ("04_feature_engineering/build_timeseries_dataset.py", [], False),
    ("05_modeling/train_evaluate.py", [], False),
    ("05_modeling/realistic_weather_evaluation.py", [], False),
    ("07_ground_truth_validation/validate_ground_truth.py", [], False),
    ("08_calibrated_forecast/train_calibration.py", ["--latency", "4"], False),
    ("08_calibrated_forecast/train_calibration.py", ["--latency", "0"], False),
    ("09_drivers_and_hotspots/hotspot_analysis.py", [], False),
    ("09_drivers_and_hotspots/driver_feature_tests.py", [], False),
    ("10_trend_outlook/build_trend_outlook.py", [], False),       # 2027-28 monthly trend outlook
    ("11_ground_survey/analyse_survey.py", [], False),          # household survey (team data)
    ("06_forecast/forecast_next_15_days.py", [], False),   # last: uses stage-1 + stage-2 models
]
skip_dl = "--skip-download" in sys.argv
for script, args, is_download in STEPS:
    if skip_dl and is_download:
        continue
    print(f"\n===== {script} {' '.join(args)} =====", flush=True)
    subprocess.run([sys.executable, str(ROOT / script), *args], check=True, cwd=ROOT)
