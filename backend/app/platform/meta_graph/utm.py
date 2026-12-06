"""UTM tags on our own links in a Facebook or Instagram post, added at the moment of posting (spec, 6 Dec 2026: visits from our posts
showed in Google Analytics as "Unassigned", because their links carried only our own ?src= tag, which GA4 does not read).

Only links to our site (`site_host`, e.g. avasetu.in) are tagged, and a link that already has utm_source is left as it is. The
campaign is the link's own src= tag when it has one (fb_price, reel_A1_fb), else "post". Tracking's own src= reading is unchanged.
"""
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

URL = re.compile(r"https?://[^\s<>\"')\]]+")
SOURCE = {"facebook_page": "facebook", "instagram": "instagram"}


def tag_url(url: str, channel: str, site_host: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    host = (parts.hostname or "").lower()
    if not site_host or not (host == site_host or host.endswith("." + site_host)):
        return url
    query = parse_qsl(parts.query, keep_blank_values=True)
    keys = {k for k, _ in query}
    if "utm_source" in keys:
        return url
    src = next((v for k, v in query if k == "src" and v), None)
    query += [("utm_source", SOURCE.get(channel, channel)), ("utm_medium", "social"), ("utm_campaign", (src or "post")[:60])]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def tag_text(text: str, channel: str, site_host: str) -> str:
    """Every link to our site in a caption, tagged; a trailing full stop or comma stays outside the link."""
    def one(m: "re.Match[str]") -> str:
        url = m.group(0)
        tail = ""
        while url and url[-1] in ".,;:!?":
            url, tail = url[:-1], url[-1] + tail
        return tag_url(url, channel, site_host) + tail
    return URL.sub(one, text or "")
