from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.permissions import Permission
from app.modules.audit import record
from app.modules.auth import TenantContext, require
from app.modules.printing import branding
from app.modules.printing.branding import Branding

router = APIRouter(prefix="/api/v1", tags=["documents"])

View = Annotated[TenantContext, Depends(require(Permission.ORG_VIEW))]
Manage = Annotated[TenantContext, Depends(require(Permission.ORG_SETTINGS_MANAGE))]


@router.get("/organization/branding")
def get_branding(ctx: View, db: DbSession) -> Branding:
    """La plantilla de documentos: logo, color, contacto y textos por defecto."""
    return branding.get(db, ctx)


@router.put("/organization/branding")
def save_branding(body: Branding, ctx: Manage, db: DbSession) -> Branding:
    saved = branding.save(db, ctx, body)
    record(
        db,
        organization_id=ctx.organization_id,
        action="org.documents_changed",
        entity_type="organization",
        entity_id=ctx.organization_id,
        actor_user_id=ctx.user_id,
        # El logo no va a la auditoría (pesa): solo si hay o no.
        after={**body.model_dump(exclude={"logo"}), "logo": bool(body.logo)},
        ip=ctx.client.ip,
        user_agent=ctx.client.user_agent,
    )
    return saved
