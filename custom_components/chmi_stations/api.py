"""Client for the CHMI open data portal."""

from __future__ import annotations

import asyncio
import calendar
from datetime import date, datetime, timedelta, timezone
import json
import logging
from typing import Any

import aiohttp

from .const import (
    DATA_URL,
    HISTORICAL_MONTH_URL,
    METADATA_URL,
    RECENT_DAY_URL,
    RECENT_MONTH_URL,
)
from .parser import Station, latest_meta_files, parse_latest, parse_stations

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=60)
ARCHIVE_TIMEOUT = aiohttp.ClientTimeout(total=300)


class ChmiError(Exception):
    """Communication with the CHMI portal failed."""


class ChmiApi:
    """Downloads station metadata and the latest 10-minute observations."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        # Per-file cache for conditional requests: url -> (etag, parsed latest values)
        self._cache: dict[str, tuple[str | None, dict[str, tuple[datetime, float]]]] = {}

    async def _get(
        self, url: str, etag: str | None = None, timeout: aiohttp.ClientTimeout = TIMEOUT
    ) -> tuple[int, str | None, Any]:
        headers = {"If-None-Match": etag} if etag else {}
        try:
            async with self._session.get(url, headers=headers, timeout=timeout) as resp:
                if resp.status in (304, 404):
                    return resp.status, etag, None
                resp.raise_for_status()
                text = await resp.text(encoding="utf-8")
                return resp.status, resp.headers.get("ETag"), text
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ChmiError(f"{url}: {err}") from err

    async def async_get_stations(self) -> dict[str, Station]:
        """Return all stations with 10-minute data, keyed by WSI."""
        _, _, index = await self._get(METADATA_URL)
        if not index:
            raise ChmiError("Metadata listing is empty")
        files = latest_meta_files(index)
        if 1 not in files or 2 not in files:
            raise ChmiError("Metadata files meta1/meta2 not found")
        docs = []
        for n in (1, 2):
            _, _, text = await self._get(METADATA_URL + files[n])
            if not text:
                raise ChmiError(f"Metadata file {files[n]} is missing")
            docs.append(json.loads(text))
        return parse_stations(docs[0], docs[1])

    async def _get_doc(self, url: str) -> dict | None:
        """Download and parse one archive file; None when it does not exist."""
        status, _, text = await self._get(url, timeout=ARCHIVE_TIMEOUT)
        if status == 404 or not text:
            return None
        # Monthly files have several megabytes; parse them off the event loop.
        return await asyncio.get_running_loop().run_in_executor(None, json.loads, text)

    async def _get_day_doc(self, wsi: str, day: date) -> dict | None:
        doc = await self._get_doc(RECENT_DAY_URL.format(wsi=wsi, day=day.strftime("%Y%m%d")))
        if doc is None:
            doc = await self._get_doc(DATA_URL.format(wsi=wsi, day=day.strftime("%Y%m%d")))
        return doc

    async def async_get_month_docs(self, wsi: str, year: int, month: int) -> list[dict]:
        """All 10-minute data files covering one month (one monthly file or daily files).

        Past years live in the historical archive, finished months of this year in
        the recent archive, and the current month only as daily files.
        """
        today = datetime.now(timezone.utc).date()
        if (year, month) != (today.year, today.month):
            urls = [RECENT_MONTH_URL, HISTORICAL_MONTH_URL]
            if year < today.year:
                urls.reverse()
            for url in urls:
                doc = await self._get_doc(url.format(wsi=wsi, year=year, month=month))
                if doc is not None:
                    return [doc]
        last_day = today.day if (year, month) == (today.year, today.month) else calendar.monthrange(year, month)[1]
        docs = []
        for day in range(1, last_day + 1):
            doc = await self._get_day_doc(wsi, date(year, month, day))
            if doc is not None:
                docs.append(doc)
        return docs

    async def _latest_for_day(self, wsi: str, day: datetime) -> dict[str, tuple[datetime, float]] | None:
        url = DATA_URL.format(wsi=wsi, day=day.strftime("%Y%m%d"))
        etag, cached = self._cache.get(url, (None, None))
        status, new_etag, text = await self._get(url, etag)
        if status == 404:
            return None
        if status == 304 and cached is not None:
            return cached
        if text is None:
            return cached
        latest = parse_latest(json.loads(text))
        self._cache[url] = (new_etag, latest)
        return latest

    async def async_get_latest(self, wsi: str) -> dict[str, tuple[datetime, float]]:
        """Newest value of every element; yesterday's file fills gaps after midnight UTC."""
        now = datetime.now(timezone.utc)
        today = await self._latest_for_day(wsi, now)
        result: dict[str, tuple[datetime, float]] = {}
        if not today or now.hour < 1:
            yesterday = await self._latest_for_day(wsi, now - timedelta(days=1))
            result.update(yesterday or {})
        for element, item in (today or {}).items():
            if element not in result or item[0] >= result[element][0]:
                result[element] = item
        # Keep the cache small: only files of today and yesterday.
        keep = {DATA_URL.format(wsi=wsi, day=d.strftime("%Y%m%d")) for d in (now, now - timedelta(days=1))}
        for url in [u for u in self._cache if u not in keep]:
            del self._cache[url]
        if not result:
            raise ChmiError(f"No data for station {wsi}")
        return result
