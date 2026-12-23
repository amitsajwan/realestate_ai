"""What the replies are grounded on, on Studio's Health."""
from app.platform.components import Component

COMPONENTS = (
    Component("knowledge", "Knowledge search", "buyers", loops=("knowledge_index",)),
    Component("answer_gaps", "Questions we could not answer", "buyers", loops=("answer_gaps",)),
)
