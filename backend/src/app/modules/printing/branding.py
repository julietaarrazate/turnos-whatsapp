"""La plantilla de documentos de la productora. Vive en ``organizations.settings`` (JSONB): no
hace falta storage para el logo (es chico y se guarda como data URI)."""

import base64
import binascii
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.db import AppSession
from app.core.errors import ensure
from app.modules.auth import TenantContext
from app.modules.identity import Organization

KEY = "documents"
MAX_LOGO_BYTES = 200 * 1024
DEFAULT_COLOR = "#2b2fa8"  # el azul de Handie
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_LOGO = re.compile(r"^data:(image/png|image/jpeg);base64,([A-Za-z0-9+/=]+)$")


class Branding(BaseModel):
    """Lo que la productora pone en sus documentos. Todo opcional: sin nada, salen con el nombre
    de la productora y el azul de Handie."""

    logo: str | None = None  # data:image/png;base64,... (PNG o JPG, hasta 200 KB)
    color: str = DEFAULT_COLOR
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=60)
    website: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    terms: str | None = Field(default=None, max_length=5000)  # condiciones por defecto
    payment_terms: str | None = Field(default=None, max_length=2000)  # forma de pago por defecto
    valid_days: int = Field(default=7, ge=1, le=120)  # validez de las propuestas
    footer: str | None = Field(default=None, max_length=300)  # texto al pie de cada documento

    @field_validator("color")
    @classmethod
    def _color(cls, value: str) -> str:
        if not _COLOR.match(value):
            raise ValueError("Color inválido (usá #RRGGBB)")
        return value.lower()

    @field_validator("logo")
    @classmethod
    def _logo(cls, value: str | None) -> str | None:
        if not value:
            return None
        match = _LOGO.match(value)
        if not match:
            raise ValueError("El logo tiene que ser una imagen PNG o JPG")
        try:
            data = base64.b64decode(match.group(2), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("El logo no se pudo leer") from exc
        if len(data) > MAX_LOGO_BYTES:
            raise ValueError("El logo pesa más de 200 KB")
        signature = b"\x89PNG\r\n\x1a\n" if match.group(1) == "image/png" else b"\xff\xd8\xff"
        if not data.startswith(signature):
            raise ValueError("El logo no es una imagen PNG o JPG válida")
        return value

    @field_validator("email", "phone", "website", "address", "terms", "payment_terms", "footer")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


def _from_settings(settings: dict[str, Any]) -> Branding:
    raw = settings.get(KEY)
    if not isinstance(raw, dict):
        return Branding()
    try:
        return Branding.model_validate(raw)
    except ValueError:
        return Branding()  # algo viejo o roto: los valores por defecto, nunca un error al imprimir


def branding_for(db: AppSession, organization_id: UUID) -> Branding:
    """Requiere contexto de la organización."""
    org = db.get(Organization, organization_id)
    return _from_settings(org.settings) if org else Branding()


def get(db: AppSession, ctx: TenantContext) -> Branding:
    return branding_for(db, ctx.organization_id)


def save(db: AppSession, ctx: TenantContext, body: Branding) -> Branding:
    org = ensure(db.get(Organization, ctx.organization_id), "organización")
    org.settings = {**org.settings, KEY: body.model_dump(mode="json")}
    db.flush()
    return body


def organization_header(db: AppSession, organization_id: UUID) -> dict[str, str | None]:
    """Nombre, razón social y CUIT para el encabezado de los documentos."""
    org = db.get(Organization, organization_id)
    if org is None:
        return {"name": "", "legal_name": None, "tax_id": None}
    return {"name": org.name, "legal_name": org.legal_name, "tax_id": org.tax_id}
