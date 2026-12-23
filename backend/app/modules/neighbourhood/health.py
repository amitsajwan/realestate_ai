"""The neighbourhood research on Studio's Health."""
from app.platform.components import Component

COMPONENTS = (
    Component("neighbourhood", "Neighbourhood research", "facts", loops=("neighbourhood",)),
)
