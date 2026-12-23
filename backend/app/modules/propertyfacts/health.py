"""The daily listing pick on Studio's Health."""
from app.platform.components import Component

COMPONENTS = (
    Component("listing_daily", "Daily listing pick", "content", loops=("listing_daily",)),
)
