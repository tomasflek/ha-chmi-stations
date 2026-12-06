"""Constants for the CHMI stations integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "chmi_stations"

BASE_URL = "https://opendata.chmi.cz/meteorology/climate/now"
METADATA_URL = f"{BASE_URL}/metadata/"
DATA_URL = BASE_URL + "/data/10m-{wsi}-{day}.json"

# Archives used by the history import.
CLIMATE_URL = "https://opendata.chmi.cz/meteorology/climate"
RECENT_MONTH_URL = CLIMATE_URL + "/recent/data/10min/{month:02d}/10m-{wsi}-{year}{month:02d}.json"
RECENT_DAY_URL = CLIMATE_URL + "/recent/data/10min/10m-{wsi}-{day}.json"
HISTORICAL_MONTH_URL = CLIMATE_URL + "/historical/data/10min/{year}/10m-{wsi}-{year}{month:02d}.json"
HISTORY_FIRST_YEAR = 2018

SERVICE_IMPORT_HISTORY = "import_history"
ATTR_CONFIG_ENTRY = "config_entry_id"
ATTR_START = "start"
ATTR_END = "end"

ATTRIBUTION = "Data: Czech Hydrometeorological Institute (opendata.chmi.cz)"

CONF_STATION = "station"
CONF_WSI = "wsi"
CONF_NAME = "name"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_ELEVATION = "elevation"
CONF_ELEMENTS = "elements"

# Data are published about 10-15 minutes after each 10-minute slot; conditional
# requests (ETag) make frequent polling cheap.
UPDATE_INTERVAL = timedelta(minutes=5)

# A value older than this is reported as unavailable (station outage).
MAX_AGE = timedelta(hours=3)

# Elements that are not measurements (codes, timestamps) and get no sensor.
IGNORED_ELEMENTS = {"Casmax"}

# Short labels used in the station picker to show what a station measures.
PICKER_LABELS = {
    "cs": {
        "P": "tlak",
        "F": "vítr",
        "T": "teplota",
        "H": "vlhkost",
        "SRA10M": "srážky",
        "SSV10M": "svit",
        "SCEa": "sníh",
        "RGLB10": "záření",
    },
    "en": {
        "P": "pressure",
        "F": "wind",
        "T": "temperature",
        "H": "humidity",
        "SRA10M": "precipitation",
        "SSV10M": "sunshine",
        "SCEa": "snow",
        "RGLB10": "radiation",
    },
}
