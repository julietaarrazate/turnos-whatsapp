"""La propuesta en Word (.docx): el mismo snapshot que el PDF, para cambiar lo que haga falta."""

from app.modules.printing import Branding, format_day, format_money, format_quantity
from app.modules.proposals.public_schemas import PublicSnapshot

_LABELS = {"BONIFICADO": "Bonificado", "A_DEFINIR": "A definir"}


def proposal_docx(snapshot: PublicSnapshot) -> bytes:
    def money(value: str | None) -> str:
        return format_money(value, snapshot.currency)

    from app.modules.printing import WordDocument  # noqa: PLC0415 (python-docx, al usarse)

    data = snapshot.model_dump(mode="json")
    word = WordDocument(Branding.model_validate(data.get("branding") or {}), data["organization"])
    word.title(
        f"Propuesta Nº {snapshot.proposal_number}",
        snapshot.title,
        f"Para {snapshot.client.name}" if snapshot.client.name else None,
    )
    if snapshot.intro:
        word.text(None, snapshot.intro)
    event = snapshot.event
    word.meta(
        [
            ("Evento", event.name or ""),
            ("Fecha", format_day(event.start_date)),
            ("Lugar", ", ".join(x for x in (event.venue, event.city) if x)),
            ("Válida hasta", format_day(snapshot.valid_until)),
        ]
    )
    detailed = snapshot.display_mode == "DETAILED"
    for section in snapshot.sections:
        word.heading(f"{section.title}" + (f" · {money(section.total)}" if section.total else ""))
        rows = []
        for item in section.items:
            detail = f"{format_quantity(item.quantity)} {item.unit}"
            if item.days:
                detail += f" × {item.days} {'día' if item.days == 1 else 'días'}"
            label = _LABELS.get(item.price_label or "")
            amount = label or (money(item.amount) if detailed and item.amount else "")
            rows.append([item.description, detail, amount])
        word.table(["Detalle", "Cantidad", "Importe" if detailed else ""], rows, numeric={2})
    t = snapshot.totals
    lines: list[tuple[str, str]] = []
    if snapshot.iva_display != "IVA_INCLUDED":
        if t.global_discount:
            lines.append(("Descuento", f"−{money(t.global_discount)}"))
        if t.management_fee:
            lines.append(("Fee de gestión", money(t.management_fee)))
        if t.net:
            lines.append(("Neto", money(t.net)))
        if t.iva:
            lines.append(("IVA", money(t.iva)))
    total_label = "Total (IVA incluido)" if snapshot.iva_display == "IVA_INCLUDED" else "Total"
    word.totals(lines, (total_label, money(t.total)))
    word.text("Forma de pago", snapshot.payment_terms)
    word.text("Condiciones", snapshot.terms)
    return word.save()
