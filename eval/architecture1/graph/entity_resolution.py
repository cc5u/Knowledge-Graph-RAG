from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .naming import entity_id, normalize_entity_name


STOP_WORDS = {"a", "an", "and", "for", "of", "or", "the", "to"}
COMPOUND_INITIALS = {
    "ae": "ae",
    "aes": "ae",
    "autoencoder": "ae",
    "autoencoders": "ae",
}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSONL at {path}:{line_number}") from exc
    return records


def load_alias_config(path: Path | None) -> list[dict[str, Any]]:
    if path is None:
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    aliases = payload.get("aliases")
    if not isinstance(aliases, list):
        raise ValueError("Alias config must contain an 'aliases' list")
    return aliases


def _acronym(name: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", name)
    initials = []
    for part in parts:
        normalized = part.casefold()
        if normalized in STOP_WORDS:
            continue
        initials.append(COMPOUND_INITIALS.get(normalized, normalized[:1]))
    return "".join(initials)


def _looks_like_acronym(name: str) -> bool:
    compact = re.sub(r"[^A-Za-z0-9]", "", name)
    return 2 <= len(compact) <= 10 and compact.upper() == compact


def build_alias_map(
    records: list[dict[str, Any]],
    alias_config: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, str]], dict[str, Any]]:
    """Resolve only explicit aliases or unambiguous acronym matches."""

    entities: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        for entity in record.get("entities", []):
            entities[entity["name"]].append(entity)

    mapping: dict[str, dict[str, str]] = {}
    explicit_aliases = 0
    for group in alias_config:
        canonical = group["canonical"].strip()
        entity_type = group.get("type", "CONCEPT").strip()
        names = {canonical, *group.get("aliases", [])}
        for name in names:
            mapping[normalize_entity_name(name)] = {
                "canonical": canonical,
                "type": entity_type,
                "method": "explicit",
            }
        explicit_aliases += len(names) - 1

    long_names_by_acronym: dict[str, set[str]] = defaultdict(set)
    for name in entities:
        if not _looks_like_acronym(name):
            acronym = _acronym(name)
            if len(acronym) >= 2:
                long_names_by_acronym[acronym].add(name)

    automatic_aliases = 0
    ambiguous_acronyms: dict[str, list[str]] = {}
    for name, occurrences in entities.items():
        normalized = normalize_entity_name(name)
        if normalized in mapping or not _looks_like_acronym(name):
            continue
        compact = re.sub(r"[^A-Za-z0-9]", "", name).casefold().rstrip("s")
        candidates = sorted(long_names_by_acronym.get(compact, set()))
        compatible = [
            candidate
            for candidate in candidates
            if any(
                entity.get("type") == occurrences[0].get("type")
                for entity in entities[candidate]
            )
        ]
        if len(compatible) == 1:
            canonical = compatible[0]
            mapping[normalized] = {
                "canonical": canonical,
                "type": occurrences[0].get("type", "CONCEPT"),
                "method": "unique_acronym",
            }
            automatic_aliases += 1
        elif len(compatible) > 1:
            ambiguous_acronyms[name] = compatible

    return mapping, {
        "explicit_aliases_configured": explicit_aliases,
        "automatic_aliases_found": automatic_aliases,
        "ambiguous_acronyms": ambiguous_acronyms,
    }


def resolve_records(
    records: list[dict[str, Any]],
    alias_config: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    alias_map, diagnostics = build_alias_map(records, alias_config)
    resolved_records = []
    replacements = Counter()

    for record in records:
        canonical_entities: dict[str, dict[str, Any]] = {}
        name_mapping: dict[str, dict[str, str]] = {}

        for original in record.get("entities", []):
            resolution = alias_map.get(normalize_entity_name(original["name"]))
            canonical_name = resolution["canonical"] if resolution else original["name"]
            canonical_type = resolution["type"] if resolution else original["type"]
            canonical_id = entity_id(canonical_name)
            name_mapping[original["name"]] = {
                "name": canonical_name,
                "id": canonical_id,
            }
            if canonical_name != original["name"]:
                replacements[f"{original['name']} -> {canonical_name}"] += 1

            existing = canonical_entities.get(canonical_id)
            aliases = {original["name"]}
            if existing:
                aliases.update(existing.get("aliases", []))
                description = max(
                    (existing.get("description", ""), original.get("description", "")),
                    key=len,
                )
            else:
                description = original.get("description", "")
            canonical_entities[canonical_id] = {
                "id": canonical_id,
                "normalized_name": normalize_entity_name(canonical_name),
                "name": canonical_name,
                "type": canonical_type,
                "description": description,
                "aliases": sorted(alias for alias in aliases if alias != canonical_name),
            }

        relationships = []
        seen_relationships = set()
        for relationship in record.get("relationships", []):
            source = name_mapping.get(relationship["source"])
            target = name_mapping.get(relationship["target"])
            if source is None or target is None:
                continue
            key = (
                source["id"],
                relationship["relation"],
                target["id"],
                relationship["evidence"],
            )
            if key in seen_relationships:
                continue
            seen_relationships.add(key)
            relationships.append(
                {
                    **relationship,
                    "source": source["name"],
                    "source_id": source["id"],
                    "target": target["name"],
                    "target_id": target["id"],
                }
            )

        resolved_records.append(
            {
                **record,
                "entities": list(canonical_entities.values()),
                "relationships": relationships,
                "entity_resolution_version": 1,
            }
        )

    diagnostics["replacements"] = dict(replacements)
    diagnostics["records"] = len(resolved_records)
    return resolved_records, diagnostics


def resolve_jsonl(
    input_path: Path,
    output_path: Path,
    alias_config_path: Path | None = None,
) -> dict[str, Any]:
    records = _read_jsonl(input_path)
    alias_config = load_alias_config(alias_config_path)
    resolved, diagnostics = resolve_records(records, alias_config)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in resolved),
        encoding="utf-8",
    )
    return {"output": str(output_path), **diagnostics}
