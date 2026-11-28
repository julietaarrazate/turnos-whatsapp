"""Documentos para mandar (PDF): la plantilla de cada productora (logo, color, contacto y textos
por defecto) y la base común con la identidad de Handie que usan todos los documentos."""

from app.modules.printing.branding import Branding, branding_for, organization_header
from app.modules.printing.render import (
    document,
    format_day,
    format_money,
    format_percent,
    format_quantity,
    html_to_pdf,
    pdf_response,
    render,
)
from app.modules.printing.router import router

__all__ = [
    "Branding",
    "branding_for",
    "document",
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
