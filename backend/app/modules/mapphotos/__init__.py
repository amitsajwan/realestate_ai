"""Google Maps photos on project pages: read fresh from Google when a visitor taps for them, never kept (service.py has the
terms and the caps). Owns `map_photo_switches` (the owner's on/off per registration, with the place id) and `map_photo_days`
(photos asked of Google each day); only writer of both."""
from .service import DAYS, SWITCHES, MapPhotoError, MapPhotos

__all__ = ["DAYS", "SWITCHES", "MapPhotoError", "MapPhotos"]
