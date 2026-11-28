"""Base común de los documentos: Jinja con filtros es-AR y WeasyPrint para el PDF.

Cada módulo pasa su carpeta de plantillas; todas extienden ``base.html`` (logo y datos de la
productora arriba, color de la productora, pie con "Hecho con Handie").
"""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import Response
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, select_autoescape

from app.modules.printing.branding import Branding

TEMPLATES = Path(__file__).parent / "templates"
AR = ZoneInfo("America/Argentina/Buenos_Aires")


def format_money(value: str | Decimal | None, currency: str = "ARS") -> str:
    """'1337050.00' → '$ 1.337.050,00' (igual que el frontend, es-AR)."""
    if value is None or value == "":
        return ""
    amount = Decimal(value).quantize(Decimal("0.01"))
    symbol = {"ARS": "$", "USD": "US$"}.get(currency, currency)
    integer, _, cents = f"{abs(amount):.2f}".partition(".")
    grouped = f"{int(integer):,}".replace(",", ".")
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol} {grouped},{cents}"


def format_day(value: str | date | datetime | None) -> str:
    """Fecha 'YYYY-MM-DD' o fecha y hora (se muestra el día en Argentina)."""
    if not value:
        return ""
    if isinstance(value, str):
        value = datetime.fromisoformat(value) if "T" in value else date.fromisoformat(value)
    if isinstance(value, datetime):
        value = value.astimezone(AR).date()
    return value.strftime("%d/%m/%Y")


def format_quantity(value: str | Decimal) -> str:
    """'2.5000' → '2,5'; '3.0000' → '3'."""
    text = f"{Decimal(value).normalize():f}"
    return text.replace(".", ",")


def format_percent(value: str | None) -> str:
    """'0.05' → '5 %'; '0.125' → '12,5 %'."""
    if value is None:
        return ""
    text = f"{(Decimal(value) * 100).normalize():f}"
    return f"{text.replace('.', ',')} %"


def _env(folder: Path | None) -> Environment:
    loaders = [FileSystemLoader(folder)] if folder else []
    env = Environment(
        loader=ChoiceLoader([*loaders, FileSystemLoader(TEMPLATES)]),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["day"] = format_day
    env.filters["qty"] = format_quantity
    env.filters["pct"] = format_percent
    return env


def render(
    template: str,
    *,
    branding: Branding,
    organization: dict[str, str | None],
    folder: Path | None = None,
    **context: Any,
) -> str:
    """HTML del documento. ``organization``: name, legal_name y tax_id."""
    return (
        _env(folder)
        .get_template(template)
        .render(brand=branding.model_dump(), org=organization, **context)
    )


def html_to_pdf(html: str) -> bytes:
    # Import diferido: WeasyPrint necesita Pango (está en la imagen Docker); el resto de la
    # app, el export del OpenAPI y los tests que no generan PDF no lo cargan.
    from weasyprint import HTML  # noqa: PLC0415

    pdf = HTML(string=html, base_url=str(TEMPLATES)).write_pdf()
    if not isinstance(pdf, bytes):  # sin `target`, write_pdf siempre devuelve los bytes
        raise TypeError("WeasyPrint no devolvió el PDF")
    return pdf


def pdf_response(pdf: bytes, filename: str) -> Response:
    """El PDF para ver o descargar (nombre con acentos bien puesto, sin cache)."""
    ascii_name = filename.encode("ascii", "ignore").decode() or "documento.pdf"
    disposition = f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def document(
    template: str,
    *,
    branding: Branding,
    organization: dict[str, str | None],
    folder: Path | None = None,
    **context: Any,
) -> bytes:
    """Atajo: arma el HTML con la base común y lo pasa a PDF."""
    return html_to_pdf(
        render(template, branding=branding, organization=organization, folder=folder, **context)
    )


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def docx_response(data: bytes, filename: str) -> Response:
    """El Word para descargar y editar."""
    ascii_name = filename.encode("ascii", "ignore").decode() or "documento.docx"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=data,
        media_type=DOCX,
        headers={
            "Content-Disposition": disposition,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
