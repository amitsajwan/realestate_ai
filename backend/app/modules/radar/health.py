"""The Radar on Studio's Health."""
from app.platform.components import Component

COMPONENTS = (
    Component("radar", "Radar", "content", needs=("ai",), loops=("radar",)),
)
