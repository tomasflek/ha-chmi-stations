# CHMI weather stations for Home Assistant

Custom [Home Assistant](https://www.home-assistant.io/) integration that reads the **latest
10-minute observations from weather stations of the Czech Hydrometeorological Institute
(ČHMÚ / CHMI)** from its open data portal
[opendata.chmi.cz](https://opendata.chmi.cz/meteorology/climate/now/). These are real measured
values, not a model forecast.

## Features

- During setup you pick a station from a list **sorted by distance from your home**. Each entry
  shows what the station measures (pressure, wind, temperature, humidity, precipitation, …).
  You can add several stations, each as its own entry.
- One sensor is created for every quantity the station measures. CHMI updates the files once
  an hour (at about minute 2, UTC) with the 10-minute values of the previous hour, so the
  newest value is 10–70 minutes old. The integration checks every 5 minutes and downloads a
  file only when it changed (ETag), so the portal is not loaded needlessly.
- A value older than 3 hours is reported as unavailable (station outage).
- Every sensor has a `measured_at` attribute with the time of the observation (UTC).
- No account or API key needed.
- UI translations: English, Czech.

### Sensors

Enabled by default: temperature, humidity, pressure, wind speed, wind gust, wind direction,
precipitation (10 min).

Created but disabled (enable them in the entity settings): maximum / minimum / ground (5 cm)
temperature, soil temperature at 5–100 cm, average wind speed and direction, gust direction,
sunshine duration (10 min), global / diffuse / erythemal UV radiation, snow depth and snow water
equivalent. Each station measures only a subset; precipitation stations, for example, report
precipitation only.

Plus a diagnostic **Last measurement** sensor (time of the newest value).

**Pressure** is station-level pressure (not reduced to sea level). That does not matter for
tracking pressure changes.

## Importing history

CHMI keeps archived 10-minute observations back to **2018**. The action
**`chmi_stations.import_history`** downloads them and imports hourly long-term statistics
(mean / min / max, circular mean for wind direction) for the enabled sensors of a station, so
history and statistics graphs show the past as well.

```yaml
action: chmi_stations.import_history
data:
  config_entry_id: <station entry>   # pick it in the UI
  start: "2026-01-01"
  end: "2026-11-30"                   # optional, defaults to today
```

- Values are converted to the unit the sensor currently shows (e.g. wind speed in km/h).
- Hours that already exist in Home Assistant are overwritten with the archived values; the
  current hour is left to the recorder.
- One month is a single file of a few megabytes, so importing a whole year takes a minute or two.
- The action returns a summary (imported hours per entity, months without data).

## Installation

### Marketplace / HACS

1. Marketplace (or HACS) → ⋮ → **Custom repositories**.
2. Repository: `https://github.com/tomasflek/ha-chmi-stations`, type: **Integration**.
3. Find **CHMI Weather Stations** → **Download**, then restart Home Assistant.

### Manual

Copy the `custom_components/chmi_stations` folder to `config/custom_components/` and restart
Home Assistant.

### Adding a station

**Settings → Devices & services → Add integration → CHMI Weather Stations**, then pick a station.

## Data source

Data are provided by the Czech Hydrometeorological Institute on its open data portal
[opendata.chmi.cz](https://opendata.chmi.cz/). This integration is not an official CHMI product.
Observations are published hourly, each file holding the 10-minute values of the previous hour.

## License

MIT
