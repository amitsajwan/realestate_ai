from app.modules.seo import questions


def test_mixed_use_bookings_faq_keeps_combined_count_separate_from_homes():
    doc = {"_id": "P1", "units_total": 607, "units_booked": 209,
           "building_totals": {"units_residential": 403, "units_other": 204}}
    answer, source = questions.answer("booked", doc, [], "Ravinanda Towers")
    assert answer == ("MahaRERA reports 209 of 607 units booked. This combined count includes homes and shops or offices; "
                      "MahaRERA does not separate home bookings. Ask the builder which homes are still available.")
    assert source == "MahaRERA"


def test_mixed_use_faq_does_not_mislabel_combined_booking_count_as_homes():
    doc = {"_id": "P1", "units_total": 607, "units_booked": 500,
           "building_totals": {"units_residential": 403, "units_other": 204}}
    answer, source = questions.answer("booked", doc, [], "Ravinanda Towers")
    assert "500 of 607 units booked" in answer
    assert "homes booked" not in answer
    assert source == "MahaRERA"


def test_mixed_use_faq_omits_invalid_combined_booking_count():
    doc = {"_id": "P1", "units_total": 607, "units_booked": 608,
           "building_totals": {"units_residential": 403, "units_other": 204}}
    assert questions.answer("booked", doc, [], "Ravinanda Towers") is None
