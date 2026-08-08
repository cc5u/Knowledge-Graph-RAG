from __future__ import annotations

import importlib
import sys
from types import SimpleNamespace


def test_generation_clients_read_model_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("RAG_GENERATION_MODEL", "local-qwen:test")
    monkeypatch.setitem(sys.modules, "ollama", SimpleNamespace())

    for module_name in (
        "extractor.client",
        "entity_resolution.client",
        "rag.client",
    ):
        sys.modules.pop(module_name, None)
        module = importlib.import_module(module_name)
        assert module.MODEL == "local-qwen:test"
