"""Who counts as a buyer abroad for the tag and the NRI tab (tracking.abroad)."""
from app.modules.tracking import abroad


def chat(*messages):
    return [{"channel": "whatsapp", "doc": {"messages": [{"role": r, "text": t} for r, t in messages]}}]


def test_a_number_from_outside_india_counts_also_when_it_is_their_second_one():
    assert abroad.told({"phone": "+971501234567"})["country"] == "UAE"
    assert abroad.told({"phone": "+919800000001", "other_phones": ["+6591234567"]})["country"] == "Singapore"
    assert abroad.told({"phone": "+919800000001"}) is None


def test_the_buyers_own_words_count():
    lead = {"phone": "+919800000001"}
    for text, country in [("I am an NRI, looking for 2 BHK", "Abroad"), ("We are currently in Dubai", "UAE"),
                          ("Living in the US, will visit in March", "USA"), ("I'm abroad right now", "Abroad"),
                          ("we stay outside India", "Abroad")]:
        tag = abroad.told(lead, chat(("user", text)))
        assert tag and tag["country"] == country and tag["sure"], text
    assert abroad.told({**lead, "message": "Settled in London, send prices"})["country"] == "UK"


def test_other_words_do_not():
    lead = {"phone": "+919800000001"}
    for text in ["2 BHK in Baner please", "I am interested in us visiting", "I am not an NRI", "I live in Pune",
                 "Is it near Dubai Nagar?"]:
        assert abroad.told(lead, chat(("user", text))) is None, text
    # what we or the bot wrote is not the buyer saying it
    assert abroad.told(lead, chat(("bot", "Are you an NRI?"), ("agent", "We are working in Dubai too"))) is None


def test_a_persons_note_counts_and_the_systems_does_not():
    said = {"phone": "+919800000001", "notes": [{"text": "Lives in Canada, call after 7 pm", "by": "u1"}]}
    assert abroad.told(said)["country"] == "Canada"
    assert abroad.told({"notes": [{"text": "NRI", "by": "whatsapp_bot"}]}) is None
