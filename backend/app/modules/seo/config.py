"""Settings of the seo steps that have their own, read at call time."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    review_on: bool   # the daily page check (review.py): SEO_PAGE_REVIEW=off stops it
    market_names_on: bool   # names and places read from the pages printing a project's number (marketname.py): SEO_MARKET_NAMES=off
    site: str         # the live site; empty outside a deployment, where there is no page to read
    rebuild_on: bool  # the page_rebuild loop (rebuild.py): PAGE_REBUILD=off stops it; off outside a deployment
    frontend_host: str   # the site's docker service; every container of it is asked (FRONTEND_INTERNAL_HOST)
    frontend_port: int
    internal_token: str  # SITE_INTERNAL_TOKEN, when set (frontend lib/site/internalGate.ts)


def load() -> Config:
    site = (os.environ.get("PUBLIC_SITE_URL") or "").strip().rstrip("/")
    return Config(review_on=(os.environ.get("SEO_PAGE_REVIEW") or "on").strip().lower() != "off" and site.startswith("https://"),
                  market_names_on=(os.environ.get("SEO_MARKET_NAMES") or "on").strip().lower() != "off", site=site,
                  rebuild_on=(os.environ.get("PAGE_REBUILD") or "on").strip().lower() != "off" and site.startswith("https://"),
                  frontend_host=(os.environ.get("FRONTEND_INTERNAL_HOST") or "frontend").strip(),
                  frontend_port=int(os.environ.get("FRONTEND_INTERNAL_PORT") or 3000),
                  internal_token=(os.environ.get("SITE_INTERNAL_TOKEN") or "").strip())
