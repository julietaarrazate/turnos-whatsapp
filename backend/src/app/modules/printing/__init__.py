"""Documentos para mandar (PDF): la plantilla de cada productora (logo, color, contacto y textos
por defecto) y la base común con la identidad de Handie que usan todos los documentos."""

from typing import TYPE_CHECKING, Any

from app.modules.printing.branding import Branding, branding_for, organization_header
from app.modules.printing.render import (
    DOCX,
    document,
    docx_response,
    format_day,
    format_money,
    format_percent,
    format_quantity,
    html_to_pdf,
    pdf_response,
    render,
)
from app.modules.printing.router import router

if TYPE_CHECKING:
    from app.modules.printing.word import WordDocument


def __getattr__(name: str) -> Any:
    # python-docx se carga recién al bajar el primer Word: no frena cada arranque del servidor.
    if name == "WordDocument":
        from app.modules.printing.word import WordDocument  # noqa: PLC0415

        return WordDocument
    raise AttributeError(name)


__all__ = [
    "DOCX",
    "Branding",
    "WordDocument",
    "branding_for",
    "document",
    "docx_response",
    "format_day",
    "format_money",
    "format_percent",
    "format_quantity",
    "html_to_pdf",
    "organization_header",
    "pdf_response",
    "render",
    "router",
]
