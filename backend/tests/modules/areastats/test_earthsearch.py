"""areastats.earthsearch: the month's median picture from Sentinel-2 on AWS, the same answer the Copernicus request gives:
cloud, shadow, cirrus and haze left out per pixel, the median of what is left, each item's reflectance offset worked out
(not read from its metadata), and a stop rather than a cloudy month when AWS does not answer."""
import json

import httpx
import numpy as np
import pytest

from app.modules.areastats import earthsearch as es

BOX = (18.548, 73.941, 18.554, 73.947)
PX = 4


def item(day: str, tile: str = "MGRS-43QCA", collection: str = es.RECENT, baseline: str = "05.11", seq: int = 0,
         applied=None) -> dict:
    props = {"datetime": f"{day}T05:40:00Z", "grid:code": tile, "s2:processing_baseline": baseline}
    if applied is not None:
        props["earthsearch:boa_offset_applied"] = applied
    assets = {k: {"href": f"{collection}/{day}/{tile}/{seq}/{k}.tif",
                  "raster:bands": [{"scale": 0.001 if k == "aot" else 0.0001, "offset": 0 if k == "aot" else -0.1}]}
              for k in (*es.COLOUR, "scl", "aot")}
    return {"id": f"S2B_{tile[-5:]}_{day.replace('-', '')}_{seq}_L2A", "collection": collection, "properties": props,
            "assets": assets}


def stac(answers: dict):
    """A STAC search answering by collection; records what was asked."""
    asked = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        asked.append(body)
        return httpx.Response(200, json={"features": answers.get(body["collections"][0], [])})
    return httpx.Client(transport=httpx.MockTransport(handle)), asked


def reader(values: dict):
    """Band values by (day, band): a number for the whole frame or a PX x PX array; also records the bands read."""
    read = []

    def read_band(href: str, box, px, how):
        _, day, _, _, name = href.split("/")
        band = name[:-4]
        read.append((day, band, how))
        v = values.get((day, band), values.get(band, 0))
        return np.full((px, px), v, dtype=np.uint16) if np.isscalar(v) else np.asarray(v, dtype=np.uint16)
    return read_band, read


def test_a_month_is_the_median_of_its_clear_passes_and_cloud_is_left_out_per_pixel():
    days = ["2025-02-02", "2025-02-07", "2025-02-12"]
    client, _ = stac({es.RECENT: [item(d) for d in days]})
    cloud_left_half = np.full((PX, PX), 4)
    cloud_left_half[:, :2] = 9
    read, _ = reader({"scl": 4, "aot": 100, "blue": 1000, "green": 1000, "nir": 3000,
                      ("2025-02-02", "red"): 1000, ("2025-02-07", "red"): 2000, ("2025-02-12", "red"): 3000,
                      ("2025-02-12", "scl"): cloud_left_half})
    got = es.EarthSearch(client, 5, read=read).month(BOX, "2025-02-01", "2025-02-28", px=PX)
    assert got["rgb"].shape == (PX, PX, 3) and got["ir"].shape == (PX, PX, 3) and got["n"].shape == (PX, PX)
    assert got["n"][0, 0] == 2 and got["n"][0, 3] == 3              # the third pass counted only where it was clear
    assert got["rgb"][0, 0, 0] == round(0.15 * 2.5 * 255)           # median of 0.1 and 0.2 where the third was cloud
    assert got["rgb"][0, 3, 0] == round(0.2 * 2.5 * 255)            # median of 0.1, 0.2, 0.3
    assert got["ir"][0, 3, 0] == 153                                # near-infrared 0.3 at gain 2


def test_a_hazy_pass_is_left_out_and_its_colour_bands_are_never_downloaded():
    client, _ = stac({es.RECENT: [item("2025-01-03"), item("2025-01-08")]})
    read, log = reader({"scl": 4, "aot": 100, ("2025-01-08", "aot"): 600, "red": 1000, "green": 1000, "blue": 1000,
                        "nir": 1000})
    got = es.EarthSearch(client, 5, read=read).month(BOX, "2025-01-01", "2025-01-31", px=PX)
    assert int(got["n"].max()) == 1
    assert not [r for r in log if r[0] == "2025-01-08" and r[1] in es.COLOUR]
    assert ("2025-01-03", "scl", "nearest") in log and ("2025-01-03", "red", "cubic") in log


def test_the_reflectance_offset_is_worked_out_from_the_collection_not_read_from_the_item():
    """Measured 2026-12-11: c1 keeps ESA's +1000 from baseline 04.00; sentinel-2-l2a reads 1000 lower whatever its
    raster:bands and boa_offset_applied say."""
    c1 = item("2024-02-03", collection=es.REPROCESSED, baseline="05.10")
    l2a_unflagged = item("2025-02-27", baseline="05.11", applied=False)
    l2a_flagged = item("2024-02-03", baseline="05.10", applied=True)
    l2a_before_04 = item("2022-01-09", baseline="03.01", applied=False)
    c1_2019 = item("2019-11-02", collection=es.REPROCESSED, baseline="05.00")
    assert es.scale_of(c1, "red") == (0.0001, -0.1) and es.scale_of(c1_2019, "nir") == (0.0001, -0.1)
    assert es.scale_of(l2a_unflagged, "red") == (0.0001, 0.0)
    assert es.scale_of(l2a_flagged, "blue") == (0.0001, 0.0)
    assert es.scale_of(l2a_before_04, "green") == (0.0001, 0.0)
    assert es.scale_of(c1, "aot") == (0.001, 0.0)


def test_the_same_ground_reads_the_same_from_either_collection():
    """c1's 2144 and sentinel-2-l2a's 1144 for the same pass (Kharadi, 2024-02-03) are one reflectance, one picture."""
    pictures = []
    for collection, red in ((es.REPROCESSED, 2144), (es.RECENT, 1144)):
        client, _ = stac({collection: [item("2021-02-03", collection=collection, baseline="05.10")]})
        read, _ = reader({"scl": 4, "aot": 100, "red": red, "green": red, "blue": red, "nir": red})
        pictures.append(es.EarthSearch(client, 5, read=read).month(BOX, "2021-02-01", "2021-02-28", px=PX)["rgb"])
    assert np.array_equal(*pictures)


def test_2022_on_comes_from_the_complete_collection_and_earlier_from_c1_with_the_other_behind_it():
    assert es.collections_for("2022-01-01") == [es.RECENT] and es.collections_for("2025-02-01") == [es.RECENT]
    assert es.collections_for("2021-12-01") == [es.REPROCESSED, es.RECENT]
    client, asked = stac({es.RECENT: [item("2019-02-05", baseline="02.11")]})      # c1 has no February 2019
    read, _ = reader({"scl": 4, "aot": 100, "red": 1000, "green": 1000, "blue": 1000, "nir": 1000})
    got = es.EarthSearch(client, 5, read=read).month(BOX, "2019-02-01", "2019-02-28", px=PX)
    assert [a["collections"][0] for a in asked] == [es.REPROCESSED, es.RECENT]
    assert int(got["n"].min()) == 1 and asked[0]["query"] == {"eo:cloud_cover": {"lt": 60}}
    assert asked[0]["bbox"] == [73.941, 18.548, 73.947, 18.554]   # west, south, east, north


def test_a_pass_listed_twice_counts_once_and_a_frame_on_a_tile_edge_is_pieced_from_both_tiles():
    twice = [item("2023-02-03", seq=0), item("2023-02-03", seq=1)]
    edge = [item("2023-02-08", tile="MGRS-43QCA"), item("2023-02-08", tile="MGRS-43QDA")]
    days = es.passes(twice + edge)
    assert [len(d) for d in days] == [1, 2] and days[0][0]["id"].endswith("_1_L2A")
    left_only = np.zeros((PX, PX))
    left_only[:, :2] = 1000
    right_only = np.zeros((PX, PX))
    right_only[:, 2:] = 1000
    assert es.mosaic([left_only, right_only]).min() == 1000


def test_an_unclouded_frame_of_nothing_is_an_empty_month_not_a_stop():
    client, _ = stac({})
    assert es.EarthSearch(client, 5, read=reader({})[0]).month(BOX, "2025-07-01", "2025-07-31", px=PX) is None


def test_when_aws_does_not_answer_the_day_stops_instead_of_keeping_a_cloudy_month(monkeypatch):
    monkeypatch.setattr(es.time, "sleep", lambda s: None)
    down = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(es.Budget):
        es.EarthSearch(down, 5, read=reader({})[0]).month(BOX, "2025-02-01", "2025-02-28", px=PX)

    def broken(href, box, px, how):
        raise OSError("connection reset")
    client, _ = stac({es.RECENT: [item("2025-02-02")]})
    with pytest.raises(es.Budget):
        es.EarthSearch(client, 5, read=broken).month(BOX, "2025-02-01", "2025-02-28", px=PX)


def test_the_days_months_are_counted_and_a_spent_day_stops():
    client, _ = stac({})
    sat = es.EarthSearch(client, 2, read=reader({})[0])
    sat.month(BOX, "2025-01-01", "2025-01-31", px=PX)
    sat.month(BOX, "2025-02-01", "2025-02-28", px=PX)
    assert sat.used == 2
    with pytest.raises(es.Budget):
        sat.month(BOX, "2025-03-01", "2025-03-31", px=PX)
