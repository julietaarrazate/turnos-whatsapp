from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status

from app.core.db import DbSession
from app.core.idempotency import run_idempotent
from app.core.permissions import Permission
from app.modules.auth import TenantContext, require
from app.modules.finance import documents, payments, service
from app.modules.finance.models import PaymentDirection
from app.modules.finance.schemas import (
    DuePaymentsOut,
    EventPaymentsOut,
    ExpenseIn,
    ExpensesOut,
    ExpenseUpdate,
    PaymentIn,
    PaymentUpdate,
    PaymentVoid,
    ProfitabilityOut,
)
from app.modules.printing import pdf_response

router = APIRouter(prefix="/api/v1", tags=["finance"])

# Los gastos son costos: los ve quien ve costos y los carga quien tiene expenses.edit.
CostView = Annotated[TenantContext, Depends(require(Permission.COST_VIEW))]
Edit = Annotated[TenantContext, Depends(require(Permission.EXPENSES_EDIT))]
Margins = Annotated[TenantContext, Depends(require(Permission.MARGIN_VIEW))]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)]


@router.get("/events/{event_id}/expenses")
def list_expenses(event_id: UUID, ctx: CostView, db: DbSession) -> ExpensesOut:
    """Gastos reales del evento y presupuestado vs real (por línea y no presupuestado)."""
    return service.list_expenses(db, ctx, event_id)


@router.post("/events/{event_id}/expenses", status_code=status.HTTP_201_CREATED)
def create_expense(
    event_id: UUID,
    body: ExpenseIn,
    ctx: Edit,
    db: DbSession,
    idempotency_key: IdempotencyKey = None,
) -> ExpensesOut:
    """Cargar un gasto (en campo la señal es mala: con Idempotency-Key no se duplica)."""
    return run_idempotent(
        db,
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        key=idempotency_key,
        scope="expense.create",
        payload={"event_id": str(event_id), **body.model_dump(mode="json")},
        model=ExpensesOut,
        run=lambda: service.create_expense(db, ctx, event_id, body),
    )


@router.patch("/expenses/{expense_id}")
def update_expense(expense_id: UUID, body: ExpenseUpdate, ctx: Edit, db: DbSession) -> ExpensesOut:
    return service.update_expense(db, ctx, expense_id, body)


@router.delete("/expenses/{expense_id}")
def delete_expense(expense_id: UUID, ctx: Edit, db: DbSession) -> ExpensesOut:
    return service.delete_expense(db, ctx, expense_id)


@router.get(
    "/expenses/{expense_id}/receipt",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "application/pdf": {}}}},
)
def get_receipt(expense_id: UUID, ctx: CostView, db: DbSession) -> Response:
    """La foto o el PDF del comprobante (para verlo en el navegador)."""
    return service.receipt_file(db, ctx, expense_id)


@router.get("/events/{event_id}/profitability")
def get_profitability(event_id: UUID, ctx: Margins, db: DbSession) -> ProfitabilityOut:
    """Rentabilidad estimada vs real (ganancia y margen: solo quien ve márgenes)."""
    return service.get_profitability(db, ctx, event_id)


# --- Pagos a proveedores y cobros al cliente --------------------------------------------
# Los pagos los ve quien ve costos; los cobros y la caja, quien además ve márgenes (se filtra
# adentro). Cargar: pagos, quien carga gastos; cobros, quien decide propuestas (se verifica
# adentro según la dirección).


@router.get("/events/{event_id}/payments")
def event_payments(event_id: UUID, ctx: CostView, db: DbSession) -> EventPaymentsOut:
    """Pagos a cada proveedor y cobros del cliente: pagado, programado y la caja del evento."""
    return payments.event_payments(db, ctx, event_id)


@router.post("/events/{event_id}/payments", status_code=status.HTTP_201_CREATED)
def create_payment(
    event_id: UUID,
    body: PaymentIn,
    ctx: Edit,
    db: DbSession,
    idempotency_key: IdempotencyKey = None,
) -> EventPaymentsOut:
    """Programar o registrar un pago (seña, saldo) o un cobro al cliente."""
    return run_idempotent(
        db,
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        key=idempotency_key,
        scope="payment.create",
        payload={"event_id": str(event_id), **body.model_dump(mode="json")},
        model=EventPaymentsOut,
        run=lambda: payments.create(db, ctx, event_id, body),
    )


@router.patch("/payments/{payment_id}")
def update_payment(
    payment_id: UUID, body: PaymentUpdate, ctx: Edit, db: DbSession
) -> EventPaymentsOut:
    """Cambiar uno programado o marcarlo hecho (``paid_on``)."""
    return payments.update(db, ctx, payment_id, body)


@router.delete("/payments/{payment_id}")
def delete_payment(payment_id: UUID, ctx: Edit, db: DbSession) -> EventPaymentsOut:
    """Borrar uno programado (uno hecho se anula)."""
    return payments.delete(db, ctx, payment_id)


@router.post("/payments/{payment_id}/void")
def void_payment(payment_id: UUID, body: PaymentVoid, ctx: Edit, db: DbSession) -> EventPaymentsOut:
    """Anular un pago o cobro hecho por error (queda registrado con el motivo)."""
    return payments.void(db, ctx, payment_id, body)


@router.get("/payments/due")
def due_payments(
    ctx: CostView, db: DbSession, direction: PaymentDirection = PaymentDirection.OUT
) -> DuePaymentsOut:
    """Lo que falta pagar a proveedores (OUT) o cobrar a clientes (IN), por vencimiento."""
    return payments.due(db, ctx, direction)


_PDF: dict[int | str, dict[str, Any]] = {200: {"content": {"application/pdf": {}}}}


@router.get("/payments/{payment_id}/receipt", response_class=Response, responses=_PDF)
def payment_receipt(payment_id: UUID, ctx: Margins, db: DbSession) -> Response:
    """Constancia de un cobro ya hecho, con la plantilla de la productora (no es factura)."""
    pdf, name = documents.receipt_pdf(db, ctx, payment_id)
    return pdf_response(pdf, name)


@router.get("/events/{event_id}/statement", response_class=Response, responses=_PDF)
def client_statement(event_id: UUID, ctx: Margins, db: DbSession) -> Response:
    """Resumen de cuenta del cliente para el evento: cobrado, programado y vencido."""
    pdf, name = documents.statement_pdf(db, ctx, event_id)
    return pdf_response(pdf, name)
