"""Infraestructura de los tests de seguridad que recorren TODAS las rutas de la API.

Cuando un módulo nuevo agrega una ruta con parámetros o con body, estos tests fallan hasta
que se registre acá cómo obtener un ID válido (``PARAM_FACTORIES``) y un body de ejemplo
(``SAMPLE_BODIES``). Así ninguna ruta nueva queda fuera de la verificación.
"""

import re
from base64 import b64encode
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from starlette.routing import BaseRoute

from app.core.db import DbContext, session_scope
from app.core.enums import Role
from app.core.ids import uuid7
from app.core.permissions import ROLE_PERMISSIONS, Permission
from app.main import create_app
from app.modules.auth import create_invitation
from app.modules.auth.dependencies import ACCESS_MARKER
from app.modules.auth.service import ClientInfo, TenantContext
from app.modules.budgets import service as budgets
from app.modules.budgets.models import BudgetVersion
from app.modules.budgets.schemas import BudgetCreate, LineIn
from app.modules.catalog.models import (
    Category,
    Package,
    PackageItem,
    PriceHistory,
    Product,
    Supplier,
    SupplierProduct,
    Unit,
)
from app.modules.chat import ChatMessage
from app.modules.clients import Client
from app.modules.events import EventIn
from app.modules.finance.models import Expense, Payment
from app.modules.pricing.models import MarkupRuleRow, SaleChargeRow
from app.modules.production.models import (
    EventFile,
    EventPiece,
    EventSupplier,
    ExpectedFile,
    PieceProgress,
    ProductionTask,
)
from app.modules.proposals import service as proposals
from app.modules.proposals.schemas import ProposalIn
from app.modules.todos import Todo
from tests.factories import DEFAULT_PASSWORD, Member, add_member, create_org, create_user


@dataclass
class OrgWorld:
    organization_id: UUID
    members: dict[Role, Member]
    target: Member  # un miembro extra sobre el que se actúa (cambiar rol, desactivar)
    invitation_id: UUID
    ids: dict[str, UUID] = field(default_factory=dict)  # entidades de negocio de ejemplo


def build_org(prefix: str) -> OrgWorld:
    org_id = create_org(f"Org {prefix}")
    members = {
        role: add_member(org_id, create_user(email), email, role)
        for role in Role
        for email in [f"{role.value.lower()}@{prefix}.example.com"]
    }
    target_email = f"target@{prefix}.example.com"
    target = add_member(org_id, create_user(target_email), target_email, Role.VIEWER)
    with session_scope(DbContext(organization_id=org_id)) as s:
        invitation, _, _ = create_invitation(
            s, org_id, f"pending@{prefix}.example.com", Role.QUOTER, None
        )
        invitation_id = invitation.id
        ids = _business_entities(s, org_id)
        ids.update(_budget_entities(s, members[Role.OWNER], ids))
    return OrgWorld(org_id, members, target, invitation_id, ids)


def _business_entities(s: Any, org_id: UUID) -> dict[str, UUID]:
    """Una entidad de cada tipo, borrables sin conflictos (la categoría no tiene productos)."""
    unit_id = s.execute(select(Unit.id).where(Unit.code == "u")).scalar_one()
    client = Client(organization_id=org_id, name="Cliente ejemplo")
    category = Category(organization_id=org_id, name="Categoría vacía")
    product_category = Category(organization_id=org_id, name="Categoría con productos")
    supplier = Supplier(organization_id=org_id, name="Proveedor ejemplo")
    other_supplier = Supplier(organization_id=org_id, name="Otro proveedor")
    s.add_all([client, category, product_category, supplier, other_supplier])
    s.flush()
    product = Product(
        organization_id=org_id,
        name="Producto ejemplo",
        category_id=product_category.id,
        unit_id=unit_id,
    )
    s.add(product)
    s.flush()
    offer = SupplierProduct(
        organization_id=org_id, product_id=product.id, supplier_id=supplier.id, is_preferred=True
    )
    s.add(offer)
    s.flush()
    s.add(
        PriceHistory(
            organization_id=org_id,
            supplier_product_id=offer.id,
            amount=Decimal("1000"),
            valid_from=date(2026, 1, 1),
        )
    )
    rule = MarkupRuleRow(
        organization_id=org_id,
        scope="CATEGORY",
        scope_id=product_category.id,
        mode="MARKUP",
        value=Decimal("0.4"),
    )
    charge = SaleChargeRow(organization_id=org_id, name="IIBB", rate=Decimal("0.035"))
    s.add_all([rule, charge])
    s.flush()
    return {
        "rule_id": rule.id,
        "charge_id": charge.id,
        "client_id": client.id,
        "category_id": category.id,
        "unit_id": unit_id,
        "supplier_id": supplier.id,
        "other_supplier_id": other_supplier.id,
        "product_category_id": product_category.id,
        "product_id": product.id,
        "offer_id": offer.id,
    }


def _budget_entities(s: Any, owner: Member, ids: dict[str, UUID]) -> dict[str, UUID]:
    """Un evento con un presupuesto en borrador: una sección y una línea del catálogo."""
    ctx = TenantContext(
        user_id=owner.user_id,
        session_id=uuid7(),
        organization_id=owner.organization_id,
        membership_id=owner.membership_id,
        role=Role.OWNER,
        permissions=ROLE_PERMISSIONS[Role.OWNER],
        client=ClientInfo(ip=None, user_agent=None),
    )
    event = EventIn(client_id=ids["client_id"], name="Evento ejemplo")
    budget = budgets.create_budget(s, ctx, BudgetCreate(event=event))
    section_id = budget.version.sections[0].id
    line = LineIn(section_id=section_id, product_id=ids["product_id"])
    budget = budgets.add_line(s, ctx, budget.id, budget.version.lock_version, line)
    # Otro presupuesto del mismo evento, ya enviado al cliente (para las rutas de propuestas).
    sent = budgets.create_budget(s, ctx, BudgetCreate(event_id=budget.event.id, title="Enviado"))
    sent_line = LineIn(section_id=sent.version.sections[0].id, product_id=ids["product_id"])
    sent = budgets.add_line(s, ctx, sent.id, sent.version.lock_version, sent_line)
    created, _ = proposals.create_proposal(s, ctx, sent.id, sent.version.lock_version, ProposalIn())
    # Producción (filas directas: el evento del harness no está en producción).
    hire = EventSupplier(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        supplier_id=ids["supplier_id"],
        supplier_name="Proveedor ejemplo",
        budgeted_cost=Decimal("1000"),
        items=[],
    )
    task = ProductionTask(
        organization_id=owner.organization_id, event_id=budget.event.id, title="Tarea ejemplo"
    )
    piece = EventPiece(
        organization_id=owner.organization_id, event_id=budget.event.id, name="Pieza ejemplo"
    )
    # Un gasto real (fila directa por lo mismo).
    expense = Expense(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        category_id=ids["category_id"],
        description="Gasto ejemplo",
        amount=Decimal("1000"),
        amount_base=Decimal("1000"),
        expense_date=date(2026, 10, 1),
        created_by=owner.user_id,
    )
    # Un pago a proveedor programado (fila directa: el evento no está aprobado).
    payment = Payment(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        direction="OUT",
        kind="DEPOSIT",
        amount=Decimal("100"),
        amount_base=Decimal("100"),
        due_date=date(2026, 12, 1),
        created_by=owner.user_id,
    )
    package = Package(organization_id=owner.organization_id, name="Paquete ejemplo")
    todo = Todo(
        organization_id=owner.organization_id,
        title="Pendiente ejemplo",
        assignee_user_id=owner.user_id,
        created_by=owner.user_id,
    )
    message = ChatMessage(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        author_user_id=owner.user_id,
        body="Mensaje ejemplo",
    )
    s.add_all([hire, task, piece, expense, payment, package, todo, message])
    s.flush()
    # Un avance de la pieza (solo nota: sin archivo en el storage).
    progress = PieceProgress(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        piece_id=piece.id,
        author_user_id=owner.user_id,
        note="Avance ejemplo",
    )
    s.add(progress)
    # Un link del evento (sin archivo en el storage).
    link = EventFile(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        category="CLIENT",
        title="Manual de marca",
        url="https://drive.google.com/file/d/ejemplo",
        created_by=owner.user_id,
    )
    s.add(link)
    expected = ExpectedFile(
        organization_id=owner.organization_id,
        event_id=budget.event.id,
        title="Planimetría del predio",
        category="CLIENT",
    )
    s.add(expected)
    s.flush()
    s.add(
        PackageItem(
            organization_id=owner.organization_id,
            package_id=package.id,
            product_id=ids["product_id"],
            quantity=Decimal(2),
        )
    )
    s.flush()
    return {
        "package_id": package.id,
        "todo_id": todo.id,
        "message_id": message.id,
        "expense_id": expense.id,
        "payment_id": payment.id,
        "event_supplier_id": hire.id,
        "task_id": task.id,
        "piece_id": piece.id,
        "update_id": progress.id,
        "file_id": link.id,
        "expected_id": expected.id,
        # Sin plano real (necesitaría el archivo en el storage): un ID que no existe da 404.
        "plan_id": uuid7(),
        # Sin orden emitida (el evento del harness no está en producción): un ID que no existe.
        "order_id": uuid7(),
        "proposal_id": created.proposal.id,
        "sent_budget_id": sent.id,
        "event_id": budget.event.id,
        "budget_id": budget.id,
        "section_id": section_id,
        "line_id": budget.version.sections[0].lines[0].id,
    }


def draft_lock(world: OrgWorld) -> str:
    """El lock_version actual del borrador del mundo (para If-Match)."""
    with session_scope(DbContext(organization_id=world.organization_id)) as s:
        lock = s.execute(
            select(BudgetVersion.lock_version).where(
                BudgetVersion.budget_id == world.ids["budget_id"], BudgetVersion.status == "DRAFT"
            )
        ).scalar_one_or_none()
    return str(lock if lock is not None else 0)


PARAM_FACTORIES: dict[str, Callable[[OrgWorld], UUID | int]] = {
    "membership_id": lambda w: w.target.membership_id,
    "invitation_id": lambda w: w.invitation_id,
    "client_id": lambda w: w.ids["client_id"],
    "category_id": lambda w: w.ids["category_id"],
    "supplier_id": lambda w: w.ids["supplier_id"],
    "product_id": lambda w: w.ids["product_id"],
    "offer_id": lambda w: w.ids["offer_id"],
    "rule_id": lambda w: w.ids["rule_id"],
    "charge_id": lambda w: w.ids["charge_id"],
    "event_id": lambda w: w.ids["event_id"],
    "budget_id": lambda w: w.ids["budget_id"],
    "section_id": lambda w: w.ids["section_id"],
    "line_id": lambda w: w.ids["line_id"],
    "version_no": lambda _: 1,
    "proposal_id": lambda w: w.ids["proposal_id"],
    "event_supplier_id": lambda w: w.ids["event_supplier_id"],
    "task_id": lambda w: w.ids["task_id"],
    "piece_id": lambda w: w.ids["piece_id"],
    "update_id": lambda w: w.ids["update_id"],
    "file_id": lambda w: w.ids["file_id"],
    "expected_id": lambda w: w.ids["expected_id"],
    "plan_id": lambda w: w.ids["plan_id"],
    "expense_id": lambda w: w.ids["expense_id"],
    "payment_id": lambda w: w.ids["payment_id"],
    "order_id": lambda w: w.ids["order_id"],
    "package_id": lambda w: w.ids["package_id"],
    "todo_id": lambda w: w.ids["todo_id"],
    "message_id": lambda w: w.ids["message_id"],
}

Body = dict[str, Any] | Callable[[OrgWorld], dict[str, Any]]


def _sample_xlsx() -> str:
    """Una planilla mínima con el formato de presupuesto de la piloto (base64)."""
    workbook = Workbook()
    workbook.active.append([None, "RUBRO", "DETALLE", "Q", "JORNADAS", "PRECIO UNITARIO"])
    workbook.active.append([None, "Ítem", "Detalle", 1, 1, 100, 100])
    out = BytesIO()
    workbook.save(out)
    return b64encode(out.getvalue()).decode()


_XLSX = _sample_xlsx()
_CATALOG_CSV = b64encode(b"Producto;Proveedor;Costo\nItem importado;Otro proveedor;10\n").decode()
_JPEG = {"filename": "ticket.jpg", "file_base64": b64encode(b"\xff\xd8\xff" + bytes(16)).decode()}

SAMPLE_BODIES: dict[tuple[str, str], Body] = {
    ("PATCH", "/api/v1/organization"): {"name": "Nuevo nombre"},
    ("PATCH", "/api/v1/organization/fiscal"): {"legal_name": "Productora SA"},
    ("PUT", "/api/v1/organization/branding"): {"color": "#c2338e", "valid_days": 10},
    ("PATCH", "/api/v1/members/{membership_id}"): {"role": "QUOTER"},
    ("POST", "/api/v1/invitations"): {"email": "nuevo@example.com", "role": "QUOTER"},
    ("POST", "/api/v1/clients"): {"name": "Cliente nuevo"},
    ("PATCH", "/api/v1/clients/{client_id}"): {"notes": "Paga a 30 días"},
    ("POST", "/api/v1/categories"): {"name": "Categoría nueva"},
    ("PATCH", "/api/v1/categories/{category_id}"): {"sort": 5},
    ("POST", "/api/v1/suppliers"): {"name": "Proveedor nuevo"},
    ("PATCH", "/api/v1/suppliers/{supplier_id}"): {"rating": 4},
    ("POST", "/api/v1/products"): lambda w: {
        "name": "Producto nuevo",
        "category_id": str(w.ids["product_category_id"]),
        "unit_id": str(w.ids["unit_id"]),
    },
    ("PATCH", "/api/v1/products/{product_id}"): {"description_client": "Para el cliente"},
    ("POST", "/api/v1/products/{product_id}/offers"): lambda w: {
        "supplier_id": str(w.ids["other_supplier_id"])
    },
    ("PATCH", "/api/v1/offers/{offer_id}"): {"notes": "Pedir con 48 h"},
    ("POST", "/api/v1/offers/{offer_id}/prices"): {"amount": "1500.50"},
    ("PATCH", "/api/v1/pricing/settings"): {"min_margin": "0.15"},
    ("PUT", "/api/v1/pricing/markup-rules"): lambda w: {
        "scope": "PRODUCT",
        "scope_id": str(w.ids["product_id"]),
        "value": "0.5",
    },
    ("POST", "/api/v1/pricing/sale-charges"): {"name": "Imp. débitos y créditos", "rate": "0.012"},
    ("PATCH", "/api/v1/pricing/sale-charges/{charge_id}"): {"rate": "0.03"},
    ("POST", "/api/v1/pricing/fx-rates"): {"rate": "1450.50"},
    ("POST", "/api/v1/events"): {"client_name": "Cliente nuevo", "name": "Lanzamiento"},
    ("PATCH", "/api/v1/events/{event_id}"): {"venue": "Costa Salguero"},
    ("POST", "/api/v1/events/{event_id}/status"): {"to_status": "LOST", "reason": "Otra opción"},
    ("POST", "/api/v1/budgets"): lambda w: {"event_id": str(w.ids["event_id"])},
    ("POST", "/api/v1/budgets/import/preview"): {"file_base64": _XLSX},
    ("POST", "/api/v1/catalog/bulk-increase/preview"): lambda w: {
        "supplier_id": str(w.ids["supplier_id"]),
        "rate": "0.05",
    },
    ("POST", "/api/v1/catalog/bulk-increase"): lambda w: {
        "supplier_id": str(w.ids["supplier_id"]),
        "rate": "0.05",
    },
    ("POST", "/api/v1/documents/receipts"): _JPEG,
    ("POST", "/api/v1/documents/purchase-orders"): _JPEG,
    ("POST", "/api/v1/catalog/import/preview"): {"file_base64": _CATALOG_CSV, "filename": "l.csv"},
    ("POST", "/api/v1/catalog/import"): {"file_base64": _CATALOG_CSV, "filename": "l.csv"},
    ("POST", "/api/v1/budgets/import"): lambda w: {
        "event_id": str(w.ids["event_id"]),
        "file_base64": _XLSX,
    },
    ("POST", "/api/v1/budgets/{budget_id}/versions"): {},
    ("PATCH", "/api/v1/budgets/{budget_id}/draft"): {"global_discount_rate": "0.05"},
    ("POST", "/api/v1/budgets/{budget_id}/draft/freeze"): {"change_note": "v1"},
    ("POST", "/api/v1/budgets/{budget_id}/draft/sections"): {"title_client": "Técnica"},
    ("PATCH", "/api/v1/budgets/{budget_id}/draft/sections/{section_id}"): {
        "title_client": "Escenario"
    },
    ("POST", "/api/v1/budgets/{budget_id}/draft/lines"): lambda w: {
        "section_id": str(w.ids["section_id"]),
        "name": "Flete",
        "unit_cost_amount": "50000",
    },
    ("PATCH", "/api/v1/budgets/{budget_id}/draft/lines/{line_id}"): {"quantity": "2"},
    ("POST", "/api/v1/budgets/{budget_id}/draft/refresh-costs"): {},
    ("POST", "/api/v1/budgets/{budget_id}/draft/reapply-rules"): {},
    ("POST", "/api/v1/budgets/{budget_id}/proposals"): {},
    ("POST", "/api/v1/budgets/{budget_id}/proposals/preview"): {},
    ("POST", "/api/v1/proposals/{proposal_id}/revoke"): {},
    ("POST", "/api/v1/events/{event_id}/start-production"): {},
    ("POST", "/api/v1/events/{event_id}/release-files"): {},
    ("PUT", "/api/v1/events/{event_id}/venue-sheet"): {"load_in": "Carga por calle Sarmiento"},
    ("POST", "/api/v1/event-files/{file_id}/approval"): {},
    ("PATCH", "/api/v1/event-suppliers/{event_supplier_id}"): {"notes": "Llamar el lunes"},
    ("POST", "/api/v1/events/{event_id}/tasks"): {"title": "Pedir planos"},
    ("PATCH", "/api/v1/tasks/{task_id}"): {"status": "DONE"},
    ("POST", "/api/v1/events/{event_id}/pieces"): {"name": "Mostrador", "area": "CARPENTRY"},
    ("PATCH", "/api/v1/pieces/{piece_id}"): {"status": "IN_WORKSHOP"},
    ("PATCH", "/api/v1/my-work/pieces/{piece_id}"): {"status": "IN_WORKSHOP"},
    ("PATCH", "/api/v1/my-work/tasks/{task_id}"): {"status": "DONE"},
    ("POST", "/api/v1/todos"): {"title": "Llamar al catering", "priority": "URGENT"},
    ("PATCH", "/api/v1/todos/{todo_id}"): {"done": True},
    ("POST", "/api/v1/chat/messages"): {"body": "Hola equipo"},
    ("POST", "/api/v1/chat/read"): {},
    ("POST", "/api/v1/pieces/{piece_id}/updates"): {"note": "Letras cortadas"},
    ("POST", "/api/v1/activity/seen"): {},
    ("POST", "/api/v1/events/{event_id}/expected-files"): {"title": "Seguro", "category": "ADMIN"},
    ("POST", "/api/v1/events/{event_id}/expected-files/template"): {"template": "STAND"},
    ("POST", "/api/v1/events/{event_id}/files"): {
        "category": "CLIENT",
        "title": "Brief",
        "url": "https://drive.google.com/file/d/brief",
    },
    ("POST", "/api/v1/pieces/{piece_id}/plans"): {
        "title": "Plano de corte",
        "filename": "plano.pdf",
        "file_base64": b64encode(b"%PDF-1.4 plano").decode(),
    },
    ("POST", "/api/v1/events/{event_id}/expenses"): lambda w: {
        "description": "Flete extra",
        "amount": "15000",
        "category_id": str(w.ids["category_id"]),
    },
    ("PATCH", "/api/v1/expenses/{expense_id}"): {"description": "Flete"},
    ("POST", "/api/v1/events/{event_id}/payments"): {
        "direction": "OUT",
        "kind": "DEPOSIT",
        "amount": "5000",
        "due_date": "2026-12-01",
    },
    ("PATCH", "/api/v1/payments/{payment_id}"): {"description": "Seña"},
    ("POST", "/api/v1/event-suppliers/{event_supplier_id}/purchase-orders"): {"notes": "Entregar"},
    ("POST", "/api/v1/purchase-orders/{order_id}/cancel"): {"reason": "Cambió la cantidad"},
    ("POST", "/api/v1/payments/{payment_id}/void"): {"reason": "Cargado dos veces"},
    ("POST", "/api/v1/packages"): lambda w: {
        "name": "Stand chico",
        "items": [{"product_id": str(w.ids["product_id"])}],
    },
    ("PUT", "/api/v1/packages/{package_id}"): lambda w: {
        "name": "Paquete ejemplo",
        "items": [{"product_id": str(w.ids["product_id"]), "quantity": "3"}],
    },
    ("POST", "/api/v1/budgets/{budget_id}/draft/packages"): lambda w: {
        "package_id": str(w.ids["package_id"]),
    },
    ("POST", "/api/v1/events/{event_id}/complete"): {},
    ("POST", "/api/v1/events/{event_id}/close"): {},
    ("POST", "/api/v1/events/{event_id}/reopen"): {"reason": "Faltaba una factura"},
    ("POST", "/api/v1/proposals/{proposal_id}/approve"): {"po_number": "OC-1"},
    ("POST", "/api/v1/budgets/{budget_id}/duplicate"): lambda w: {
        "event": {"client_id": str(w.ids["client_id"]), "name": "Copia"}
    },
}

# Query params obligatorios (con IDs del mundo que se usa).
SAMPLE_QUERIES: dict[tuple[str, str], Callable[[OrgWorld], dict[str, str]]] = {
    ("GET", "/api/v1/budgets/{budget_id}/compare"): lambda _: {"from": "1", "to": "1"},
    ("GET", "/api/v1/files/search"): lambda _: {"q": "manual"},
    ("GET", "/api/v1/pricing/resolve"): lambda w: {
        "product_id": str(w.ids["product_id"]),
        "client_id": str(w.ids["client_id"]),
    },
}


@dataclass(frozen=True)
class RouteInfo:
    method: str
    path: str
    access: str
    permission: Permission | None
    params: tuple[str, ...] = field(default=())

    @property
    def id(self) -> str:
        return f"{self.method} {self.path}"


def _access_markers(dependant: Dependant) -> Iterator[tuple[str, Permission | None]]:
    call = dependant.call
    if call is not None and hasattr(call, ACCESS_MARKER):
        yield getattr(call, ACCESS_MARKER), getattr(call, "__permission__", None)
    for sub in dependant.dependencies:
        yield from _access_markers(sub)


def _flatten(routes: list[BaseRoute], prefix: str = "") -> Iterator[tuple[str, APIRoute]]:
    """Rutas efectivas. Desde FastAPI 0.142, ``include_router`` anida los routers en vez de
    copiar sus rutas, así que hay que recorrerlos."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        original = getattr(route, "original_router", None)
        if original is not None:
            context = route.include_context  # type: ignore[attr-defined]
            # Dependencias agregadas al incluir el router no se ven en route.dependant: si
            # alguien las usa, este harness tiene que aprender a leerlas.
            assert not context.dependencies, "include_router(dependencies=...) no soportado"
            yield from _flatten(original.routes, prefix + context.prefix)


def api_routes(app: FastAPI | None = None) -> list[RouteInfo]:
    app = app or create_app()
    routes: list[RouteInfo] = []
    for full_path, route in _flatten(app.routes):
        if not full_path.startswith("/api/"):
            continue
        markers = list(_access_markers(route.dependant))
        for method in sorted(route.methods):
            access = ",".join(sorted({m[0] for m in markers})) or "none"
            permission = next((p for _, p in markers if p is not None), None)
            params = tuple(re.findall(r"{(\w+)}", full_path))
            routes.append(RouteInfo(method, full_path, access, permission, params))
    return routes


def permission_routes() -> list[RouteInfo]:
    return [r for r in api_routes() if r.access == "permission"]


def resolve_path(route: RouteInfo, world: OrgWorld) -> str:
    path = route.path
    for param in route.params:
        factory = PARAM_FACTORIES.get(param)
        assert factory, f"Registrá el parámetro '{param}' en PARAM_FACTORIES ({route.id})"
        path = path.replace("{" + param + "}", str(factory(world)))
    return path


def call(client: TestClient, route: RouteInfo, world: OrgWorld) -> Any:
    """Llama la ruta con los IDs y el body de ``world`` (de otra organización, para aislamiento)."""
    path = resolve_path(route, world)
    sample = SAMPLE_BODIES.get((route.method, route.path))
    body = sample(world) if callable(sample) else sample
    if route.method in {"POST", "PUT", "PATCH"}:
        assert body is not None, f"Registrá un body de ejemplo en SAMPLE_BODIES ({route.id})"
    query = SAMPLE_QUERIES.get((route.method, route.path))
    # Las mutaciones del borrador llevan el lock_version (lock optimista).
    headers = {"If-Match": draft_lock(world)} if "/draft" in route.path else None
    return client.request(
        route.method, path, json=body, params=query(world) if query else None, headers=headers
    )


def logged_in(member: Member) -> TestClient:
    client = TestClient(create_app(), headers={"X-Requested-With": "fetch"})
    response = client.post(
        "/api/v1/auth/login", json={"email": member.email, "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return client
