"""Pure parsing helpers for CHMI open data (no Home Assistant imports, easy to test)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import math
import re

META_FILE_RE = re.compile(r'href="(meta(\d)-(\d{8})\.json)"')


@dataclass
class Station:
    """A CHMI station that publishes 10-minute data."""

    wsi: str
    gh_id: str
    name: str
    latitude: float
    longitude: float
    elevation: float | None
    elements: dict[str, dict[str, str]] = field(default_factory=dict)

    def distance_km(self, lat: float, lon: float) -> float:
        """Approximate distance (equirectangular, good enough for sorting)."""
        x = (self.longitude - lon) * math.cos(math.radians((self.latitude + lat) / 2))
        y = self.latitude - lat
        return math.hypot(x, y) * 111.2


def latest_meta_files(index_html: str) -> dict[int, str]:
    """Return {meta number: newest file name} from the metadata directory listing."""
    newest: dict[int, tuple[str, str]] = {}
    for fname, num, day in META_FILE_RE.findall(index_html):
        n = int(num)
        if n not in newest or day > newest[n][1]:
            newest[n] = (fname, day)
    return {n: f for n, (f, _) in newest.items()}


def _values(doc: dict) -> tuple[list[str], list[list]]:
    data = doc["data"]["data"]
    return data["header"].split(","), data["values"]


def parse_stations(meta1: dict, meta2: dict) -> dict[str, Station]:
    """Combine station list (meta1) with element list (meta2); keep stations with 10M data."""
    header1, rows1 = _values(meta1)
    i = {k: header1.index(k) for k in ("WSI", "GH_ID", "FULL_NAME", "GEOGR1", "GEOGR2", "ELEVATION")}
    header2, rows2 = _values(meta2)
    j = {k: header2.index(k) for k in ("OBS_TYPE", "WSI", "EG_EL_ABBREVIATION", "NAME", "UN_DESCRIPTION")}

    elements: dict[str, dict[str, dict[str, str]]] = {}
    for row in rows2:
        if row[j["OBS_TYPE"]] != "10M":
            continue
        elements.setdefault(row[j["WSI"]], {})[row[j["EG_EL_ABBREVIATION"]]] = {
            "name": str(row[j["NAME"]] or "").strip(),
            "unit": str(row[j["UN_DESCRIPTION"]] or "").strip(),
        }

    stations: dict[str, Station] = {}
    for row in rows1:
        wsi = row[i["WSI"]]
        if wsi not in elements:
            continue
        try:
            lon = float(row[i["GEOGR1"]])
            lat = float(row[i["GEOGR2"]])
        except (TypeError, ValueError):
            continue
        try:
            elev = float(row[i["ELEVATION"]])
        except (TypeError, ValueError):
            elev = None
        stations[wsi] = Station(
            wsi=wsi,
            gh_id=str(row[i["GH_ID"]]),
            name=str(row[i["FULL_NAME"]]).strip(),
            latitude=lat,
            longitude=lon,
            elevation=elev,
            elements=elements[wsi],
        )
    return stations


def iter_rows(doc: dict):
    """Yield (element, time UTC, value) for every valid row of a data file."""
    header, rows = _values(doc)
    k = {n: header.index(n) for n in ("ELEMENT", "DT", "VAL")}
    for row in rows:
        val = row[k["VAL"]]
        if val is None or val == "":
            continue
        try:
            value = float(val)
            when = datetime.fromisoformat(str(row[k["DT"]]).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        yield row[k["ELEMENT"]], when, value


def aggregate_hourly(
    rows,
    elements: set[str],
    circular: set[str],
    before: datetime,
) -> dict[str, list[dict]]:
    """Group 10-minute values into hourly statistics.

    Linear elements get mean/min/max; circular ones (wind direction) get the
    circular mean and its weight, computed the same way as Home Assistant does.
    Only hours starting before `before` are returned (the current hour is left
    to the recorder).
    """
    buckets: dict[str, dict[datetime, list[float]]] = {}
    for element, when, value in rows:
        if element not in elements:
            continue
        hour = when.replace(minute=0, second=0, microsecond=0)
        if hour >= before:
            continue
        buckets.setdefault(element, {}).setdefault(hour, []).append(value)

    result: dict[str, list[dict]] = {}
    for element, hours in buckets.items():
        stats = []
        for hour in sorted(hours):
            values = hours[hour]
            if element in circular:
                sin_sum = sum(math.sin(math.radians(v)) * 600 for v in values)
                cos_sum = sum(math.cos(math.radians(v)) * 600 for v in values)
                stats.append(
                    {
                        "start": hour,
                        "mean": math.degrees(math.atan2(sin_sum, cos_sum)) % 360,
                        "mean_weight": math.hypot(sin_sum, cos_sum),
                    }
                )
            else:
                stats.append(
                    {
                        "start": hour,
                        "mean": sum(values) / len(values),
                        "min": min(values),
                        "max": max(values),
                    }
                )
        result[element] = stats
    return result


def parse_latest(doc: dict) -> dict[str, tuple[datetime, float]]:
    """Return the newest valid value of every element: {element: (time UTC, value)}."""
    header, rows = _values(doc)
    k = {n: header.index(n) for n in ("ELEMENT", "DT", "VAL")}
    latest: dict[str, tuple[datetime, float]] = {}
    for row in rows:
        val = row[k["VAL"]]
        if val is None or val == "":
            continue
        try:
            value = float(val)
            when = datetime.fromisoformat(str(row[k["DT"]]).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        el = row[k["ELEMENT"]]
        if el not in latest or when >= latest[el][0]:
            latest[el] = (when, value)
    return latest
