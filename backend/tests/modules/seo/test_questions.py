from app.modules.seo import questions


def test_mixed_use_bookings_faq_uses_residential_count():
    doc = {"_id": "P1", "units_total": 607, "units_booked": 209,
           "building_totals": {"units_residential": 403, "units_other": 204}}
    answer, source = questions.answer("booked", doc, [], "Ravinanda Towers")
    assert answer == "MahaRERA shows 209 of 403 homes booked. Ask the builder which homes are still available."
    assert source == "MahaRERA"


def test_bookings_above_the_residential_count_are_not_called_homes():
    doc = {"_id": "P1", "units_total": 607, "units_booked": 500,
           "building_totals": {"units_residential": 403, "units_other": 204}}
    assert questions.answer("booked", doc, [], "Ravinanda Towers") is None
