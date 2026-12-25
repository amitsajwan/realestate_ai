"""Area figures keep to the carpet column (Kharadi brochure trial, 2026-12-25). Godrej's unit plans print "AREA AS PER RERA
[SQ. MT.]", "EXCLUSIVE AREA [SQ. MT.]", "TOTAL AREA [SQ. MT.]" and "TOTAL AREA [SQ. FT.]": the only sq m and sq ft that agree
are the total, carpet plus the exclusive balcony, which is not a carpet area."""
from app.modules.propertyfacts import brochure_once as once
from app.modules.propertyfacts import brochure_parse as bp


def test_a_total_area_pair_that_agrees_is_not_taken_as_carpet():
    rows = once.checked_rows({"rows": [{"type": "2 BHK", "label": "TOTAL AREA [SQ. FT.]", "sqm": 59.55, "sqft": 641}]})
    assert rows == []


def test_a_rera_carpet_column_in_sq_m_only_is_kept_with_its_sq_ft_worked_out():
    rows = once.checked_rows({"rows": [{"type": "2 BHK", "label": "AREA AS PER RERA [SQ. MT.]", "sqm": 55.01, "sqft": None}]})
    assert rows == [{"units": "", "type": "2 BHK", "sqm": 55.01, "sqft": 592.1, "label": "AREA AS PER RERA [SQ. MT.]"}]
    facts = once.carpet_facts(rows, [], {"2 BHK": 18})
    assert [(f.value, f.config, f.page, f.quote) for f in facts] == [
        ("592 sq ft", "2 BHK", 18, "AREA AS PER RERA [SQ. MT.]: 592 sq ft")]


def test_a_row_without_a_label_or_without_its_sq_ft_unchecked_is_judged_as_before():
    assert once.checked_rows({"rows": [{"type": "3 BHK", "sqm": 102.0, "sqft": 1098}]})[0]["sqft"] == 1098
    assert once.checked_rows({"rows": [{"type": "3 BHK", "sqm": 102.0, "sqft": None}]}) == []
    assert once.checked_rows({"rows": [{"type": "3 BHK", "label": "Carpet", "sqm": 102.0, "sqft": 1200}]}) == []


def test_a_brochure_line_with_a_total_or_balcony_area_is_not_a_carpet_area():
    for line in ("2 BHK Total area 641 sq. ft.", "2 BHK Balcony 60 sq ft", "3 BHK Exclusive area 120 sq ft"):
        assert [c for c in bp.extract([(1, line)]) if c.key == "carpet_area"] == [], line
    kept = [c.value for c in bp.extract([(1, "2 BHK | Carpet 650 sq ft | Balcony 60 sq ft")]) if c.key == "carpet_area"]
    assert kept == ["650 sq ft"]


def test_every_number_a_brochure_prints_reaches_the_check_not_only_the_first():
    pages = [(40, "PUNE PROJECTS AT A GLANCE\nGodrej Prana - MahaRERA Registration No. P52100001372, Godrej Greens - MahaRERA "
                  "Registration No. P52100000985\nGodrej Infinity - MahaRERA Registration No. P52100003129"),
             (54, "SITE ADDRESS Godrej 24, Hinjewadi, Phase 1, Pune 411057\nMahaRERA Registration No. P52100001005")]
    assert once.numbers_of(bp.extract(pages)) == ["P52100001372", "P52100000985", "P52100003129", "P52100001005"]
