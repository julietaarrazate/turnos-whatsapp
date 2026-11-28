"""PDF de la propuesta (P-03): el mismo snapshot público que el link, impreso con WeasyPrint.

Solo recibe el `PublicSnapshot` validado (lista blanca), así que no puede imprimir nada que el
link no muestre. Como el snapshot es inmutable, el PDF se cachea por `content_hash`.
"""

from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any

from app.modules.printing import (
    Branding,
    format_money,
    format_percent,
    format_quantity,
    html_to_pdf,
    render,
)

__all__ = ["format_money", "format_percent", "format_quantity", "render_html", "render_pdf"]
from app.modules.proposals.public_schemas import PublicSnapshot

_TEMPLATES = Path(__file__).parent / "templates"
_CACHE_SIZE = 32
_cache: OrderedDict[str, bytes] = OrderedDict()
_lock = Lock()


def render_html(snapshot: PublicSnapshot) -> str:
    def money(value: str | None) -> str:
        return format_money(value, snapshot.currency)

    data: dict[str, Any] = snapshot.model_dump(mode="json")
    brand = Branding.model_validate(data.get("branding") or {})
    return render(
        "proposal.html",
        branding=brand,
        organization=data["organization"],
        folder=_TEMPLATES,
        p=data,
        money=money,
    )


def render_pdf(content_hash: str, snapshot: PublicSnapshot) -> bytes:
    with _lock:
        cached = _cache.get(content_hash)
        if cached is not None:
            _cache.move_to_end(content_hash)
            return cached
    pdf = html_to_pdf(render_html(snapshot))
    with _lock:
        _cache[content_hash] = pdf
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return pdf
