"""The month's median picture from Sentinel-2 on AWS open data (Element 84's Earth Search), with no account and no quota: the
same answer as `fromabove.Copernicus.month` (owner 2026-12-11: "AWS move ... go for it"; docs/plan/satellite-view.md, "From
AWS open data"). Copernicus works the median out on its own servers from MONTH_EVALSCRIPT; here we read the bands
ourselves and work it out with numpy, the same way: cloud, cloud shadow, cirrus (SCL 0, 1, 3, 8, 9, 10) and haze over AOT
0.4 left out per pixel, then the median of what is left.

Which collection: from 2022, `sentinel-2-l2a`, complete over Pune (the reprocessed `sentinel-2-c1-l2a` has one pass of
January to November 2022). Before 2022 (the areas reach back to 2019), `c1` first and `sentinel-2-l2a` where it has none
(c1 misses whole months, February 2019 among them).

The reflectance offset is worked out, not read: `raster:bands` says -0.1 on every recent item of both collections, and
`earthsearch:boa_offset_applied` is false on items whose values have no offset in them. Measured 2026-12-11 on the same
Kharadi passes in both collections, 2022 to 2026: `c1` keeps ESA's +1000 (baseline 04.00, from late January 2022, and the
whole reprocessed archive), so -0.1; `sentinel-2-l2a` reads 1000 lower on every pass compared, whatever the flag says, and
its January 2022 passes are on baseline 03.01, which never had it, so 0. Read as written, 2025 came out a third as bright.

What a month costs: a STAC search, then for each pass the cloud and haze bands (small, 20 m), and the four colour bands
only for a pass that leaves some of the frame clear. The files are cut in 1024-pixel blocks, so about 13 MB a clear pass
whatever the frame (2026-12-11, Kharadi, five clear passes: about 64 MB and 6 seconds a month, 2019, 2022 and 2025 alike).
Free to read; we count months, not bytes, against the day (`left`, `used`), as the Copernicus pass counts requests.
"""
import logging
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import httpx
import numpy as np

log = logging.getLogger(__name__)

STAC_SEARCH = "https://earth-search.aws.element84.com/v1/search"
RECENT = "sentinel-2-l2a"            # complete from 2017; the only one with 2022
REPROCESSED = "sentinel-2-c1-l2a"    # one baseline for every year, but with holes (most of 2022, February 2019)
ONE_BASELINE_FROM = "2022-01-01"
COLOUR = ("blue", "green", "red", "nir")   # B02, B03, B04, B08
BAD_SCL = (0, 1, 3, 8, 9, 10)        # no data, saturated, cloud shadow, cloud (medium, high), cirrus: MONTH_EVALSCRIPT's
MAX_AOT = 0.4                        # haze reads as grey roofs (sitepics.MAX_HAZE)
MAX_TILE_CLOUD = 60                  # the Copernicus request's maxCloudCoverage
READS_AT_ONCE = 6                    # bands read side by side: each read waits on a round trip to Oregon
TRIES = 3
TIMEOUT = 60

Box = Tuple[float, float, float, float]   # south, west, north, east
# read(href, box, px, how) -> the band's stored values over the box, px square, 0 where there is no data; how is "cubic"
# for the bands measured and "nearest" for the scene classes. Tests pass their own.
Reader = Callable[[str, Box, int, str], np.ndarray]


class Budget(Exception):
    """The day's satellite budget is spent, or the source could not be reached: stop until tomorrow, so a month that
    could not be read is not kept as a cloudy one."""


def collections_for(start: str) -> List[str]:
    return [RECENT] if start >= ONE_BASELINE_FROM else [REPROCESSED, RECENT]


def search_body(collection: str, box: Box, start: str, end: str) -> dict:
    s, w, n, e = box
    return {"collections": [collection], "bbox": [w, s, e, n], "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
            "limit": 100, "query": {"eo:cloud_cover": {"lt": MAX_TILE_CLOUD}}}


def _sequence(item: dict) -> int:
    """Which processing of a pass: `sentinel-2-l2a` lists some passes twice (…_0_L2A, …_1_L2A); the later one stands."""
    p = item.get("properties") or {}
    if isinstance(p.get("s2:sequence"), (int, str)) and str(p["s2:sequence"]).isdigit():
        return int(p["s2:sequence"])
    parts = str(item.get("id") or "").split("_")
    return int(parts[-2]) if len(parts) > 2 and parts[-2].isdigit() else 0


def passes(features: Sequence[dict]) -> List[List[dict]]:
    """The month's passes, oldest first: one list a day, one item a tile (a frame on a tile edge needs both), the latest
    processing of each."""
    best: Dict[Tuple[str, str], dict] = {}
    for f in features:
        p = f.get("properties") or {}
        day = str(p.get("datetime") or "")[:10]
        tile = str(p.get("grid:code") or p.get("s2:mgrs_tile") or f.get("id"))
        if len(day) != 10 or not f.get("assets"):
            continue
        if (day, tile) not in best or _sequence(f) > _sequence(best[(day, tile)]):
            best[(day, tile)] = f
    days: Dict[str, List[dict]] = {}
    for (day, _), f in sorted(best.items()):
        days.setdefault(day, []).append(f)
    return [days[d] for d in sorted(days)]


def scale_of(item: dict, key: str) -> Tuple[float, float]:
    """(scale, offset) turning a band's stored values into reflectance (the colour bands) or optical thickness (AOT)."""
    rb = (item["assets"][key].get("raster:bands") or [{}])[0]
    if key not in COLOUR:
        return float(rb.get("scale") or 1), 0.0
    baseline = str((item.get("properties") or {}).get("s2:processing_baseline") or "00.00")
    offset = -0.1 if item.get("collection") == REPROCESSED and baseline >= "04.00" else 0.0
    return float(rb.get("scale") or 0.0001), offset


def mosaic(layers: Sequence[np.ndarray]) -> np.ndarray:
    """One day's tiles as one picture: each pixel from the first tile that has it (0 is no data)."""
    out = layers[0].copy()
    for a in layers[1:]:
        out = np.where(out == 0, a, out)
    return out


def _c(v: np.ndarray, gain: float) -> np.ndarray:
    return np.clip(np.round(v * gain * 255), 0, 255).astype(np.uint8)


def median_month(samples: Sequence[Dict[str, np.ndarray]], px: int) -> Dict[str, np.ndarray]:
    """MONTH_EVALSCRIPT's answer from the clear passes: each sample is {band: reflectance, nan where not clear}. True colour
    at gain 2.5, infrared (near-infrared, red, green) at gain 2, and the clear passes per pixel."""
    if not samples:
        z = np.zeros((px, px), np.uint8)
        return {"rgb": np.dstack([z, z, z]), "ir": np.dstack([z, z, z]), "n": z}
    stack = {b: np.stack([s[b] for s in samples]) for b in COLOUR}
    n = np.sum(~np.isnan(stack["red"]), axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # an all-cloud pixel: its median is nan, then 0 as in the script
        med = {b: np.nan_to_num(np.nanmedian(stack[b], axis=0), nan=0.0) for b in COLOUR}
    return {"rgb": np.dstack([_c(med["red"], 2.5), _c(med["green"], 2.5), _c(med["blue"], 2.5)]),
            "ir": np.dstack([_c(med["nir"], 2), _c(med["red"], 2), _c(med["green"], 2)]),
            "n": np.minimum(255, n).astype(np.uint8)}


def rasterio_read(href: str, box: Box, px: int, how: str) -> np.ndarray:
    """One band over the box, warped to a px-square latitude-longitude grid (Copernicus's CRS84 output), reading only the
    file's blocks that the box touches."""
    import rasterio   # a heavy optional library (GDAL): only the satellite passes need it
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.warp import reproject

    s, w, n, e = box
    out = np.zeros((px, px), dtype=np.uint16)
    env = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
           "AWS_NO_SIGN_REQUEST": "YES", "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2",
           "GDAL_HTTP_MULTIRANGE": "YES", "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES"}
    with rasterio.Env(**env), rasterio.open(href) as src:
        reproject(source=rasterio.band(src, 1), destination=out, src_nodata=0, dst_nodata=0,
                  dst_transform=from_bounds(w, s, e, n, px, px), dst_crs="EPSG:4326",
                  resampling=Resampling.cubic if how == "cubic" else Resampling.nearest)
    return out


@dataclass
class EarthSearch:
    """The month picture from AWS, counted against the day's months (`left`). Copernicus's stand-in: the passes call
    `month` and read `used`, `switched` and `client` the same way."""
    client: httpx.Client
    left: int
    read: Reader = rasterio_read
    used: int = 0
    switched: List[str] = field(default_factory=list)   # no accounts to switch; kept for the pass's summary

    def _search(self, box: Box, start: str, end: str) -> List[List[dict]]:
        for collection in collections_for(start):
            body = search_body(collection, box, start, end)
            r: Optional[httpx.Response] = None
            for attempt in range(TRIES):
                try:
                    r = self.client.post(STAC_SEARCH, json=body, timeout=TIMEOUT)
                    if r.status_code < 500 and r.status_code != 429:
                        break
                except httpx.HTTPError as e:
                    r = None
                    log.info("earth search: %s (try %s)", type(e).__name__, attempt + 1)
                time.sleep(2 * (attempt + 1))
            if r is None or r.status_code >= 400:
                raise Budget(f"Earth Search did not answer ({'no reply' if r is None else f'HTTP {r.status_code}'})")
            found = passes(r.json().get("features") or [])
            if found:
                return found
        return []

    def _bands(self, pool: ThreadPoolExecutor, day: List[dict], keys: Sequence[str], box: Box, px: int
               ) -> Dict[str, np.ndarray]:
        """Each band of one day, its tiles mosaicked, as reflectance (nan where there is no data)."""
        jobs = {(k, i): pool.submit(self.read, item["assets"][k]["href"], box, px, "nearest" if k == "scl" else "cubic")
                for k in keys for i, item in enumerate(day)}
        out = {}
        for k in keys:
            try:
                tiles = [jobs[(k, i)].result() for i in range(len(day))]
            except Exception as e:
                raise Budget(f"Earth Search: a {k} band of {str(day[0].get('id'))[:40]} could not be read ({type(e).__name__})")
            if k == "scl":
                out[k] = mosaic(tiles)
                continue
            v = np.full(tiles[0].shape, np.nan)
            for item, own in zip(day, tiles):   # each tile scaled by its own item, then the first one that has the pixel
                scale, offset = scale_of(item, k)
                take = (own != 0) & np.isnan(v)
                v[take] = own[take] * scale + offset
            out[k] = v
        return out

    def month(self, box: Box, start: str, end: str, px: int = 300) -> Optional[Dict[str, np.ndarray]]:
        """One month's median picture of `box`, px square (default fromabove.PX: a project's 600 m at 2 m a pixel); None when
        the month has no pass under the tile cloud limit."""
        if self.left <= 0:
            raise Budget("the day's satellite months are spent")
        self.left -= 1
        self.used += 1
        days = self._search(box, start, end)
        if not days:
            return None
        samples: List[Dict[str, np.ndarray]] = []
        with ThreadPoolExecutor(READS_AT_ONCE) as pool:
            for day in days:
                if not all(k in item.get("assets", {}) for item in day for k in (*COLOUR, "scl", "aot")):
                    continue
                mask = self._bands(pool, day, ("scl", "aot"), box, px)
                aot = np.nan_to_num(mask["aot"], nan=0.0)
                clear = (mask["scl"] != 0) & ~np.isin(mask["scl"], BAD_SCL) & (aot <= MAX_AOT)
                if not clear.any():
                    continue   # nothing of the frame seen: its colour bands are not worth the download
                colour = self._bands(pool, day, COLOUR, box, px)
                for b in COLOUR:
                    colour[b][~clear] = np.nan
                samples.append(colour)
        return median_month(samples, px)

