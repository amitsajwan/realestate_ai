"""The agent's note on the project page (listings/pagenote.py): their own words, sentence by sentence, less what our pages never
print from an outside hand; the agent is told each sentence left out and why."""
import pytest
from pydantic import ValidationError

from app.modules.listings.pagenote import SHOWN_MAX_SENTENCES, check
from app.modules.listings.schemas import ListingUpdate


def whys(text):
    return [d["why"].split(":")[0] for d in check(text)["dropped"]]


def test_plain_sentences_about_the_project_show_as_the_agent_wrote_them_with_their_paragraphs():
    text = "Tower B faces the hills.  It is nearly sold.\n\nThe clubhouse opened in October."
    assert check(text) == {"shown": "Tower B faces the hills. It is nearly sold.\n\nThe clubhouse opened in October.", "dropped": []}


@pytest.mark.parametrize("sentence, why", [
    ("Call 9834256406 today.", "a phone number or email"),
    ("WhatsApp 98 34 25 64 06 for the brochure.", "a phone number or email"),
    ("Mail sales@house-deal.com for plans.", "a phone number or email"),
    ("See house-deal.com for more.", "a link"),
    ("2 BHK from 85 lakh all inclusive.", "a price"),
    ("The best project in Kharadi.", "a word like best, lowest or dream"),
    ("Prices will rise after the metro.", "an investment or price-rise claim"),
    ("A great investment for NRIs.", "an investment or price-rise claim"),
    ("Very affordable for the area.", "a value claim (affordable, good deal)"),
    ("Your dream home awaits.", "a word like best, lowest or dream"),
    ("Your new home is ready.", "a promise to the buyer"),
    ("Meet Mr Sharma at the site.", "a person's name"),
])
def test_a_sentence_our_pages_never_print_is_left_out_and_the_agent_is_told_why(sentence, why):
    out = check(f"Tower B faces the hills. {sentence}")
    assert out["shown"] == "Tower B faces the hills."
    assert out["dropped"] == [{"text": sentence, "why": out["dropped"][0]["why"]}] and out["dropped"][0]["why"].startswith(why)


def test_a_long_note_shows_its_first_sentences_only():
    text = " ".join(f"Point {i} about the towers." for i in range(SHOWN_MAX_SENTENCES + 2))
    out = check(text)
    assert out["shown"].count("Point") == SHOWN_MAX_SENTENCES
    assert whys(text) == ["past the first 8 sentences", "past the first 8 sentences"]


def test_a_note_left_with_nothing_shows_nothing():
    assert check("Call 9834256406.")["shown"] is None and check("")["shown"] is None


def test_the_note_is_capped_and_a_blank_one_is_no_note():
    assert ListingUpdate(page_note="   ").page_note is None
    with pytest.raises(ValidationError):
        ListingUpdate(page_note="x" * 1201)


def test_the_agent_reads_back_what_the_page_shows_of_their_note_and_cannot_set_it():
    from datetime import datetime
    from app.modules.listings.schemas import Listing
    at = datetime(2026, 12, 21)
    got = Listing.model_validate({"id": "L1", "agent_id": "a1", "created_at": at, "updated_at": at,
                                  "page_note": "Tower B faces the hills. Call 9834256406."})
    assert got.page_note_check["shown"] == "Tower B faces the hills."
    assert [d["text"] for d in got.page_note_check["dropped"]] == ["Call 9834256406."]
    with pytest.raises(ValidationError):
        ListingUpdate(page_note_check={"shown": "anything"})
