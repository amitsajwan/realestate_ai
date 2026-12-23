"""Post results on Studio's Health."""
from app.platform.components import Component

COMPONENTS = (
    Component("insights", "Post results", "content", needs=("facebook",), loops=("insights",)),
)
