"""Los mismos documentos en Word (.docx), para cambiar cualquier cosa a mano. Mismo orden y
colores que el PDF: logo y datos arriba, título, datos clave, tabla, totales y textos."""

import base64
import io
from collections.abc import Sequence

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

from app.modules.printing.branding import Branding

GREY = RGBColor(0x5B, 0x5F, 0x76)


def _rgb(hex_color: str) -> RGBColor:
    value = hex_color.lstrip("#")
    return RGBColor(int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


class WordDocument:
    def __init__(self, branding: Branding, organization: dict[str, str | None]) -> None:
        self.doc = docx.Document()
        self.color = _rgb(branding.color)
        section = self.doc.sections[0]
        section.left_margin = section.right_margin = Cm(1.8)
        section.top_margin = Cm(1.6)
        style = self.doc.styles["Normal"]
        style.font.name = "Arial"
        style.font.size = Pt(10)
        self._header(branding, organization)
        footer = section.footer.paragraphs[0]
        left = branding.footer or organization.get("legal_name") or organization.get("name") or ""
        footer.text = f"{left}  ·  Hecho con Handie"
        footer.runs[0].font.size = Pt(8)
        footer.runs[0].font.color.rgb = GREY

    def _header(self, branding: Branding, organization: dict[str, str | None]) -> None:
        table = self.doc.add_table(rows=1, cols=2)
        left, right = table.rows[0].cells
        if branding.logo:
            data = base64.b64decode(branding.logo.split(",", 1)[1])
            left.paragraphs[0].add_run().add_picture(io.BytesIO(data), height=Cm(1.6))
        else:
            run = left.paragraphs[0].add_run(organization.get("name") or "")
            run.bold = True
            run.font.size = Pt(15)
            run.font.color.rgb = self.color
        lines = [
            organization.get("legal_name") or organization.get("name") or "",
            f"CUIT {organization['tax_id']}" if organization.get("tax_id") else "",
            branding.address or "",
            " · ".join(x for x in (branding.phone, branding.email) if x),
            branding.website or "",
        ]
        paragraph = right.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for i, line in enumerate(x for x in lines if x):
            run = paragraph.add_run(("\n" if i else "") + line)
            run.font.size = Pt(8)
            run.font.color.rgb = GREY
            run.bold = i == 0
        self.doc.add_paragraph()

    def title(self, kind: str, title: str, subtitle: str | None = None) -> None:
        p = self.doc.add_paragraph()
        run = p.add_run(kind.upper())
        run.bold = True
        run.font.size = Pt(8)
        run.font.color.rgb = self.color
        heading = self.doc.add_paragraph()
        run = heading.add_run(title)
        run.bold = True
        run.font.size = Pt(17)
        if subtitle:
            sub = self.doc.add_paragraph(subtitle)
            sub.runs[0].font.color.rgb = GREY

    def meta(self, pairs: Sequence[tuple[str, str]]) -> None:
        pairs = [(k, v) for k, v in pairs if v]
        if not pairs:
            return
        table = self.doc.add_table(rows=2, cols=len(pairs))
        for i, (label, value) in enumerate(pairs):
            top = table.rows[0].cells[i].paragraphs[0].add_run(label.upper())
            top.font.size = Pt(7)
            top.font.color.rgb = GREY
            bottom = table.rows[1].cells[i].paragraphs[0].add_run(value)
            bottom.bold = True
        self.doc.add_paragraph()

    def heading(self, text: str) -> None:
        run = self.doc.add_paragraph().add_run(text)
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = self.color

    def table(
        self, headers: Sequence[str], rows: Sequence[Sequence[str]], numeric: set[int]
    ) -> None:
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Light List"
        for i, text in enumerate(headers):
            cell = table.rows[0].cells[i].paragraphs[0]
            run = cell.add_run(text)
            run.bold = True
            if i in numeric:
                cell.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for row in rows:
            cells = table.add_row().cells
            for i, text in enumerate(row):
                cells[i].text = text
                if i in numeric:
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

    def totals(self, rows: Sequence[tuple[str, str]], grand: tuple[str, str]) -> None:
        self.doc.add_paragraph()
        table = self.doc.add_table(rows=0, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.RIGHT
        for label, value in [*rows, grand]:
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = value
            cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for cell in table.rows[-1].cells:
            for run in cell.paragraphs[0].runs:
                run.bold = True
                run.font.size = Pt(12)
                run.font.color.rgb = self.color

    def text(self, title: str | None, body: str | None) -> None:
        if not body:
            return
        if title:
            self.heading(title)
        self.doc.add_paragraph(body)

    def save(self) -> bytes:
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()
