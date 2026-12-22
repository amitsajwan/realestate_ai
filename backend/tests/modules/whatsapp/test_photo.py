"""A photo a buyer sends: its id is kept with the message, and it is read from Meta only."""
import httpx
import pytest

from app.modules.whatsapp.config import WhatsAppConfig
from app.modules.whatsapp.graph import WhatsAppGraph, WhatsAppGraphError
from app.modules.whatsapp.service import WhatsAppService


def graph(address, kind="image/jpeg", seen=None):
    def answer(req):
        if seen is not None:
            seen.append(req.url.host)
        if req.url.host == "graph.facebook.com":
            return httpx.Response(200, json={"url": address})
        return httpx.Response(200, content=b"photo", headers={"content-type": kind})
    return WhatsAppGraph(WhatsAppConfig(access_token="tok"), transport=httpx.MockTransport(answer))


async def test_a_photo_is_read_from_metas_own_address():
    assert await graph("https://lookaside.fbsbx.com/x?mid=1").photo("77") == (b"photo", "image/jpeg")


@pytest.mark.parametrize("address", ["https://evil.example/x", "http://lookaside.fbsbx.com/x", "https://evilfbsbx.com/x", ""])
async def test_our_token_never_goes_to_another_address(address):
    seen = []
    with pytest.raises(WhatsAppGraphError):
        await graph(address, seen=seen).photo("77")
    assert seen == ["graph.facebook.com"]


async def test_a_file_that_is_not_a_photo_is_refused():
    with pytest.raises(WhatsAppGraphError):
        await graph("https://lookaside.fbsbx.com/x", kind="text/html").photo("77")
    with pytest.raises(WhatsAppGraphError):
        await graph("https://lookaside.fbsbx.com/x").photo("../me")


def test_a_photo_keeps_its_id_and_the_words_under_it():
    assert WhatsAppService._file_of({"type": "image", "image": {"id": "77", "caption": " This one? "}}) == {"media_id": "77", "caption": "This one?"}
    assert WhatsAppService._file_of({"type": "text", "text": {"body": "Hi"}}) == {}
