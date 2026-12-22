"""Onboarding: OTP login and one-step agent website creation."""
import asyncio
import logging
import secrets
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Protocol

from . import branding as bd
from . import roles
from . import seats
from . import verification
from .otp import OTPError, OTPService
from .schemas import SiteCreate
from .slug import unique_slug

logger = logging.getLogger(__name__)

SWITCHED_OFF = "This Studio account is switched off. Ask the owner to switch it on in Studio > Team."

# Legacy User.email is mandatory and validated (reserved TLDs like .local/.invalid are rejected).
# Never used for delivery: phone is the real identity.
PLACEHOLDER_EMAIL_DOMAIN = "phone-login.propertyai.app"

DEFAULT_COLORS = {"primary": "#2563eb", "secondary": "#64748b", "accent": "#059669"}


class UserStore(Protocol):
    async def get_by_phone(self, phone: str): ...
    async def create(self, phone: str): ...
    async def mark_onboarded(self, user, name: str) -> None: ...


def placeholder_email(phone: str) -> str:
    return f"{phone.lstrip('+')}@{PLACEHOLDER_EMAIL_DOMAIN}"


def default_branding(name: str, city: str) -> dict:
    return {
        "tagline": f"Your trusted property partner in {city}",
        "about": (f"{name} helps families and investors buy, sell and rent property in {city}. "
                  "Honest advice, verified listings and quick responses on WhatsApp."),
        "colors": dict(DEFAULT_COLORS),
    }


async def ai_branding(name: str, city: str) -> dict:
    """AI branding suggestion with a deterministic fallback so onboarding never blocks on the LLM."""
    fallback = default_branding(name, city)
    try:
        from app.utils.ai import generate_branding
        result = await asyncio.wait_for(generate_branding(name), timeout=8)
        if isinstance(result, dict) and result.get("tagline") and result.get("about"):
            colors = result.get("colors") if isinstance(result.get("colors"), dict) else DEFAULT_COLORS
            return {"tagline": result["tagline"], "about": result["about"], "colors": colors}
    except Exception as exc:  # any LLM/network failure falls back
        logger.info("AI branding unavailable, using default: %s", exc)
    return fallback


class OnboardingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


# Every agent must give his MahaRERA agent number within RERA_GRACE of making his site, or his account may be paused (owner, 2026-10-17)
RERA_GRACE = timedelta(days=7)


def rera_due_at(profile: dict):
    """When the agent's MahaRERA number is due (ISO, UTC), or None once he has given it."""
    if (profile.get("branding_data") or {}).get("rera_agent_no"):
        return None
    made = profile.get("created_at")
    return (made + RERA_GRACE).isoformat() + "Z" if isinstance(made, datetime) else None


class OnboardingService:
    def __init__(self, db, otp: OTPService, users: UserStore,
                 write_token: Callable[[object], Awaitable[str]], site_base_url: str,
                 branding: Callable[[str, str], Awaitable[dict]] = ai_branding):
        self.db = db
        self.profiles = db.get_collection("agent_public_profiles")
        self.otp = otp
        self.users = users
        self.write_token = write_token
        self.site_base_url = site_base_url.rstrip("/")
        self.branding = branding

    def site_url(self, slug: str) -> str:
        return f"{self.site_base_url}/agent/{slug}"

    async def _refuse_switched_off(self, phone: str) -> None:
        """A team member the owner switched off (Studio > Team) gets told so, not sent a code they could not use."""
        user = await self.users.get_by_phone(phone)
        if user is not None and getattr(user, "is_active", True) is False:
            raise OTPError(SWITCHED_OFF, 403)

    async def request_code(self, phone: str) -> str:
        await self._refuse_switched_off(phone)
        return await self.otp.request(phone)

    async def verify_and_login(self, phone: str, code: str) -> dict:
        await self._refuse_switched_off(phone)
        await self.otp.verify(phone, code)
        user = await self.users.get_by_phone(phone)
        is_new = user is None
        if is_new:
            user = await self.users.create(phone)
        profile = await self.profiles.find_one({"user_id": str(user.id)})
        return {
            "access_token": await self.write_token(user),
            "is_new_user": is_new,
            "has_site": profile is not None,
            "site_url": self.site_url(profile["slug"]) if profile else None,
            # admin, presales and sales go straight into Studio, and so does an agent's sales person: they have no website to make
            "staff": roles.role_of(user) != roles.AGENT or (profile is None and bool(await seats.memberships(self.db, str(user.id)))),
        }

    async def create_site(self, user, data: SiteCreate) -> dict:
        user_id = str(user.id)
        existing = await self.profiles.find_one({"user_id": user_id})
        if existing:  # idempotent: one site per agent
            return self._result(existing, created=False)

        slug = await unique_slug(self.profiles, data.preferred_slug or "", data.name, f"{data.name}-{data.city}")
        brand = await self.branding(data.name, data.city)
        if data.tagline:
            brand = {**brand, "tagline": data.tagline}
        if data.about:
            brand = {**brand, "about": data.about}
        if data.preset or data.custom_primary:
            brand = {**brand, "colors": bd.theme_for(data.preset, data.custom_primary)}
        phone = data.whatsapp or getattr(user, "phone", "") or ""
        now = datetime.utcnow()
        doc = {
            "_id": user_id, "id": user_id, "user_id": user_id, "agent_id": user_id,
            "agent_name": data.name, "slug": slug, "bio": brand["about"],
            "photo": data.photo or "", "phone": phone, "email": "",
            "office_address": data.city, "specialties": data.specialties,
            "experience": "", "languages": data.languages,
            "is_active": True, "is_public": True, "view_count": 0, "contact_count": 0,
            "branding_data": {"tagline": brand["tagline"], "colors": brand["colors"], **self._social(data), **self._brand(data)},
            "site_config": {
                "theme": brand["colors"],
                "hero": {"headline": data.name, "subheadline": brand["tagline"]},
                "sections": ["about", "listings", "contact"],
                "languages": data.languages,
                "city": data.city,
            },
            "created_at": now, "updated_at": now,
        }
        await self.profiles.insert_one(doc)
        await self.users.mark_onboarded(user, data.name)
        return self._result(doc, created=True)

    @staticmethod
    def _brand(data) -> dict:
        """Brand fields given at creation (business name, preset, ...). Only what the agent actually set is stored."""
        out = {}
        for key in ("business_name", "preset", "custom_primary", "rera_agent_no", "years_experience"):
            if getattr(data, key, None) not in (None, ""):
                out[key] = getattr(data, key)
        if getattr(data, "areas", None):
            out["areas"] = list(data.areas)
        if getattr(data, "languages", None):
            out["languages"] = list(data.languages)
        return out

    @staticmethod
    def _social(data) -> dict:
        """Optional logo + social links kept in branding_data (which the public profile already passes through)."""
        out = {}
        if getattr(data, "logo", None):
            out["logo"] = data.logo
        social = {k: v for k, v in (("instagram", getattr(data, "instagram", None)), ("facebook", getattr(data, "facebook_url", None))) if v}
        if social:
            out["social"] = social
        return out

    async def update_site(self, user, data) -> dict:
        """Change photo / logo / Instagram / Facebook on the agent's own site. Empty string clears a value; omitted fields stay."""
        user_id = str(user.id)
        doc = await self.profiles.find_one({"user_id": user_id})
        if not doc:
            raise OnboardingError("Create your site first", 404)
        given = data.model_fields_set
        branding = dict(doc.get("branding_data") or {})
        social = dict(branding.get("social") or {})
        sets: dict = {}
        if "photo" in given:
            sets["photo"] = data.photo or ""
        if "logo" in given:
            if data.logo:
                branding["logo"] = data.logo
            else:
                branding.pop("logo", None)
        for field, key in (("instagram", "instagram"), ("facebook_url", "facebook")):
            if field in given:
                if getattr(data, field):
                    social[key] = getattr(data, field)
                else:
                    social.pop(key, None)
        if social:
            branding["social"] = social
        else:
            branding.pop("social", None)
        if "banner" in given:
            if data.banner:
                branding["banner"] = data.banner
            else:
                branding.pop("banner", None)
        for key in ("business_name", "tagline", "about", "preset", "custom_primary", "rera_agent_no", "years_experience", "areas", "languages"):
            if key in given:
                val = getattr(data, key)
                if val in (None, "", []):
                    branding.pop(key, None)
                else:
                    branding[key] = val
        if "preset" in given or "custom_primary" in given:
            branding["colors"] = bd.theme_for(branding.get("preset"), branding.get("custom_primary"))
            sets["site_config.theme"] = branding["colors"]
        if branding.get("tagline") and "tagline" in given:
            sets["site_config.hero.subheadline"] = branding["tagline"]
        if branding.get("about") and "about" in given:
            sets["bio"] = branding["about"]
        if "business_name" in given:
            sets["site_config.hero.headline"] = branding.get("business_name") or doc.get("agent_name", "")
        sets["branding_data"] = branding
        sets["updated_at"] = datetime.utcnow()
        await self.profiles.update_one({"user_id": user_id}, {"$set": sets})
        return self._site_view({**doc, "photo": sets.get("photo", doc.get("photo", "")), "branding_data": branding})

    async def get_site(self, user) -> dict:
        doc = await self.profiles.find_one({"user_id": str(user.id)})
        if not doc:
            raise OnboardingError("Create your site first", 404)
        return self._site_view(doc)

    @staticmethod
    def _site_view(doc: dict) -> dict:
        branding = doc.get("branding_data") or {}
        return {"slug": doc["slug"], "agent_name": doc.get("agent_name", ""), "photo": doc.get("photo", ""),
                "logo": branding.get("logo"), "social": branding.get("social") or {}, "branding_data": branding,
                "rera_due_at": rera_due_at(doc), "rera_status": verification.status_of(doc)}

    def _result(self, doc: dict, created: bool) -> dict:
        return {
            "slug": doc["slug"], "site_url": self.site_url(doc["slug"]),
            "agent_name": doc["agent_name"],
            "tagline": (doc.get("branding_data") or {}).get("tagline", ""),
            "created": created,
        }


class BeanieUserStore:
    """UserStore over the existing fastapi-users Beanie User document."""

    async def get_by_phone(self, phone: str):
        from app.models.user import User
        return await User.find_one(User.phone == phone)

    async def create(self, phone: str):
        from app.core.auth_backend import password_helper
        from app.models.user import User
        # email is still mandatory on the legacy User model; phone is the real identity.
        user = User(
            email=placeholder_email(phone),
            hashed_password=password_helper.hash(secrets.token_urlsafe(32)),
            phone=phone, is_verified=True,
        )
        await user.insert()
        return user

    async def mark_onboarded(self, user, name: str) -> None:
        parts = name.split(" ", 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else None
        user.onboarding_completed = True
        user.updated_at = datetime.utcnow()
        await user.save()
