from notes.formatting import ParsedNote

_MAX_BODY_CHARS = 800


def _truncate(text: str, limit: int = _MAX_BODY_CHARS) -> str:
    stripped = text.strip()
    if len(stripped) <= limit:
        return stripped
    return stripped[:limit].rstrip() + "…"


def render_judgment_prompt(note_a: ParsedNote, note_b: ParsedNote) -> str:
    return (
        "You are comparing two concept notes from a knowledge base to decide how they relate. "
        "Classify their relationship as exactly one of:\n"
        '- "same_entity": the notes make the SAME specific claim about the SAME specific thing — '
        "near-duplicates, reworded versions of each other, or one is essentially a subset of the "
        "other's exact content. Merging them would lose no distinct information.\n"
        '- "related": the notes describe DIFFERENT specific concepts, claims, or sub-topics that '
        "are meaningfully connected — e.g. a broader framework and one of its specific components, "
        "a general definition and a narrower or more specific case of it, two different facts "
        "about the same broader topic, or one applying/interpreting the other in a new context. "
        "Merging these would lose real distinct information, so keep them as separate entities "
        "with a link between them.\n"
        '- "unrelated": no meaningful conceptual connection beyond incidental co-occurrence.\n\n'
        "Different granularity, scope, or specific focus is a strong signal for \"related\", NOT "
        '"same_entity" — reserve "same_entity" only for genuine duplication. If you are unsure '
        'between "same_entity" and "related", choose "related".\n\n'
        f"Note A (id={note_a.concept_id}, tags={note_a.tags}):\n{_truncate(note_a.body)}\n\n"
        f"Note B (id={note_b.concept_id}, tags={note_b.tags}):\n{_truncate(note_b.body)}\n\n"
        "Respond with your classification and a brief one-sentence reason."
    )
