import os
import platform

from docling.datamodel import vlm_model_specs
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import VlmPipelineOptions
from docling.datamodel.pipeline_options_vlm_model import ApiVlmOptions, ResponseFormat
from docling.document_converter import (
    DocumentConverter,
    ImageFormatOption,
    PdfFormatOption,
)
from docling.pipeline.vlm_pipeline import VlmPipeline

IMAGES_SCALE = 2.0

OLLAMA_MODEL = os.environ.get("RAG_GENERATION_MODEL", "qwen3.5:9b")


def _ollama_url() -> str:
    configured = os.environ.get("INGEST_OLLAMA_URL")
    if configured:
        return configured
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    return f"{host}/v1/chat/completions"


def _granite_docling_options() -> VlmPipelineOptions:
    return VlmPipelineOptions(
        vlm_options=vlm_model_specs.GRANITEDOCLING_TRANSFORMERS,
        images_scale=IMAGES_SCALE,
        generate_page_images=True,
        generate_picture_images=True,
    )


def _granite_docling_mlx_options() -> VlmPipelineOptions:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError(
            "granite-docling-mlx requires Apple Silicon macOS; use granite-docling "
            "or ollama-qwen on this platform"
        )
    try:
        model_options = vlm_model_specs.GRANITEDOCLING_MLX
    except AttributeError as error:
        raise RuntimeError(
            "the installed Docling version does not expose GRANITEDOCLING_MLX; "
            "install backend/requirements-macos.txt"
        ) from error
    return VlmPipelineOptions(
        vlm_options=model_options,
        images_scale=IMAGES_SCALE,
        generate_page_images=True,
        generate_picture_images=True,
    )


def _ollama_qwen_options() -> VlmPipelineOptions:
    # qwen3.5:9b is a general-purpose VLM, not trained on Docling's DocTags scheme, so
    # (unlike Granite-Docling) it needs a plain-language prompt and a response format it can
    # actually produce. Known weaker/unverified fallback — see claude.md's known-limitations
    # note. enable_remote_services=True is required by Docling to permit this outbound API call.
    return VlmPipelineOptions(
        vlm_options=ApiVlmOptions(
            url=_ollama_url(),
            params={"model": OLLAMA_MODEL},
            prompt=(
                "Transcribe this page fully and accurately as Markdown. Include all text "
                "verbatim, render any tables as Markdown tables, and describe any figures "
                "or diagrams briefly."
            ),
            scale=IMAGES_SCALE,
            response_format=ResponseFormat.MARKDOWN,
            timeout=300.0,
        ),
        images_scale=IMAGES_SCALE,
        generate_page_images=True,
        generate_picture_images=True,
        enable_remote_services=True,
    )


_BACKENDS = {
    "granite-docling": _granite_docling_options,
    "granite-docling-mlx": _granite_docling_mlx_options,
    "ollama-qwen": _ollama_qwen_options,
}


def build_pipeline_options(backend: str) -> VlmPipelineOptions:
    try:
        return _BACKENDS[backend]()
    except KeyError:
        raise ValueError(
            f"unknown VLM backend {backend!r}, expected one of {sorted(_BACKENDS)}"
        )


def default_backend() -> str:
    return os.environ.get("INGEST_VLM_BACKEND", "granite-docling")


def build_converter(backend: str | None = None) -> DocumentConverter:
    pipeline_options = build_pipeline_options(backend or default_backend())
    format_option_kwargs = {
        "pipeline_cls": VlmPipeline,
        "pipeline_options": pipeline_options,
    }
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(**format_option_kwargs),
            InputFormat.IMAGE: ImageFormatOption(**format_option_kwargs),
        }
    )
