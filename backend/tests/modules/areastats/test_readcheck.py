"""areastats.readcheck: stored words that no longer agree with the page round them are not shown."""
from app.modules.areastats import readcheck

RIVERDALE = "Sales are moving slower than nearby projects, with 331 of 615 homes booked, or 54%, compared to about 87% across 8 similar Kharadi projects."


def pace(better, same, peers=34, stars=3):
    return {"key": "selling_pace", "stars": stars, "better_than": better, "same_as": same, "peers": peers}


def agrees(text, counts=((331, 615),), places=("Kharadi",), row=None):
    return readcheck.agrees(text, counts=counts, places=places, pace=row)


def test_slower_goes_when_the_page_itself_puts_the_project_level_with_the_middle():
    assert not agrees(RIVERDALE, row=pace(16, 1))
    assert agrees(RIVERDALE, row=pace(5, 1))
    assert agrees(RIVERDALE) and agrees(RIVERDALE, row=pace(16, 1, stars=None))   # nothing on the page to contradict


def test_quick_goes_when_most_projects_sell_faster():
    assert not agrees("Homes are going quickly here.", row=pace(5, 0))
    assert agrees("Homes are going quickly here.", row=pace(30, 0))


def test_counts_must_be_the_pages():
    assert not agrees(RIVERDALE, counts=((340, 615),))
    assert not agrees("Half the project is sold: 54% booked.", counts=((None, 615),))
    assert agrees("Half the project is sold: 54% booked.")
    assert agrees("It has 163 of 285 units booked.", counts=((None, 160), (163, 285)))


def test_a_neighbouring_name_is_the_same_place_and_another_area_is_not():
    assert not agrees("Ahead of 23 similar Wagholi projects at about 60%.")
    assert agrees("Ahead of 23 similar Kharadi projects at about 60%.", places=("Upper Kharadi",))


def test_a_home_count_must_be_one_of_the_pages_registrations():
    assert readcheck.another_home_count("The registration includes 200 homes across 2 buildings.", [106])
    assert not readcheck.another_home_count("The registration includes 106 homes across 2 buildings.", [106])
    assert not readcheck.another_home_count("MahaRERA shows 38 of 106 homes booked.", [106])
    assert not readcheck.another_home_count("It includes 200 homes.", [None])
