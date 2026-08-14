"""Grounded study-note generation from parent source units."""

from .generation import generate_notes, render_generated_notes
from .schema import GeneratedNoteContent, GeneratedNoteRecord

__all__ = [
    "GeneratedNoteContent",
    "GeneratedNoteRecord",
    "generate_notes",
    "render_generated_notes",
]
