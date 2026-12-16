from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _build_sheet_diagram(sheet_data: dict, width_mm: float = 170.0) -> Drawing:
    """Desenho vetorial simples de frente/verso para conferência de imposição."""
    height_mm = 30.0
    d = Drawing(width_mm * mm, height_mm * mm)
    half_w = (width_mm - 8) / 2.0

    for idx, side in enumerate(("front", "back")):
        x0 = (idx * (half_w + 8)) * mm
        y0 = 4 * mm
        w = half_w * mm
        h = 20 * mm

        d.add(Rect(x0, y0, w, h, strokeColor=colors.HexColor("#334155"), fillColor=colors.white, strokeWidth=0.8))

        is_cover = bool(sheet_data.get("is_cover"))
        spine_mm = float(sheet_data.get("spine_mm", 0.0))
        if is_cover and spine_mm > 0:
            spine_draw_w = min(w * 0.16, max(2.5 * mm, (spine_mm / 30.0) * (w * 0.16)))
            sx = x0 + (w - spine_draw_w) / 2.0
            d.add(
                Rect(
                    sx,
                    y0,
                    spine_draw_w,
                    h,
                    strokeColor=colors.HexColor("#64748b"),
                    fillColor=colors.HexColor("#e2e8f0"),
                    strokeDashArray=[2, 2],
                    strokeWidth=0.5,
                )
            )
            left_center_x = x0 + (sx - x0) / 2.0
            right_center_x = sx + spine_draw_w + ((x0 + w) - (sx + spine_draw_w)) / 2.0
        else:
            d.add(Line(x0 + w / 2, y0, x0 + w / 2, y0 + h, strokeColor=colors.HexColor("#94a3b8"), strokeDashArray=[3, 2]))
            left_center_x = x0 + w * 0.25
            right_center_x = x0 + w * 0.75

        left_p, right_p = sheet_data[side]
        if is_cover:
            label_side = "CAPA (EXTERIOR)" if side == "front" else "CAPA (VERSO)"
            title_txt = label_side
        else:
            label_side = "FRENTE" if side == "front" else "VERSO"
            title_txt = f"Folha {sheet_data['sheet']} — {label_side}"

        d.add(String(x0, y0 + h + 2 * mm, title_txt, fontSize=7, fillColor=colors.HexColor("#173b61")))
        d.add(
            String(
                left_center_x,
                y0 + h * 0.43,
                str(left_p),
                fontSize=8,
                textAnchor="middle",
                fillColor=colors.HexColor("#0f172a"),
            )
        )
        d.add(
            String(
                right_center_x,
                y0 + h * 0.43,
                str(right_p),
                fontSize=8,
                textAnchor="middle",
                fillColor=colors.HexColor("#0f172a"),
            )
        )

    return d


def export_imposition_pdf(
    path,
    data,
    page_count,
    stock_name,
    finished_size,
    binding="Grampo ao meio",
    include_diagrams=True,
):
    """Generate a technical A4 imposition summary report PDF with sheet diagrams."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    base_styles = getSampleStyleSheet()
    small_grey = ParagraphStyle(
        name="BookletSmallGrey",
        parent=base_styles["Normal"],
        textColor=colors.HexColor("#64748b"),
        fontSize=8,
    )

    flip_label = "Borda longa (padrão)" if data.get("flip_mode") != "short_edge" else "Borda curta"
    creep_mm = data.get("paper_thickness_mm", 0.0)
    cover_info = data.get("cover")

    safe_binding = escape(str(binding))
    safe_stock = escape(str(stock_name))
    safe_size = escape(str(finished_size))

    story = [
        Paragraph("BOOKLET PLANNER", base_styles["Title"]),
        Paragraph("Relatório técnico de imposição gráfica", base_styles["Heading2"]),
        Spacer(1, 4 * mm),
        Paragraph(
            f"<b>Páginas originais:</b> {page_count} &nbsp;&nbsp; "
            f"<b>Total imposto:</b> {data['total_pages']} &nbsp;&nbsp; "
            f"<b>Folhas de miolo:</b> {len(data['sheets'])} &nbsp;&nbsp; "
            f"<b>Brancas:</b> {data['blank_count']}",
            base_styles["Normal"],
        ),
        Paragraph(
            f"<b>Encadernação:</b> {safe_binding} &nbsp;&nbsp; "
            f"<b>Papel:</b> {safe_stock} &nbsp;&nbsp; "
            f"<b>Formato final:</b> {safe_size} &nbsp;&nbsp; "
            f"<b>Viragem:</b> {flip_label}",
            base_styles["Normal"],
        ),
        Spacer(1, 5 * mm),
    ]

    rows = [["Folha", "Frente (E | D)", "Verso (E | D)", "Creep / Lombada"]]
    diagram_entries = []

    if cover_info:
        c_front = f"{cover_info['back_cover']} | {cover_info['front_cover']}"
        if cover_info.get("inside_front") or cover_info.get("inside_back"):
            in_left = cover_info.get("inside_front") or "—"
            in_right = cover_info.get("inside_back") or "—"
            c_back = f"{in_left} | {in_right}"
        else:
            c_back = "—"
        spine_val = float(cover_info.get("spine_mm", 0.0))
        rows.append(["Capa", c_front, c_back, f"{spine_val:.2f} mm"])
        diagram_entries.append({
            "sheet": "Capa",
            "is_cover": True,
            "spine_mm": spine_val,
            "front": [cover_info["back_cover"], cover_info["front_cover"]],
            "back": [cover_info.get("inside_front") or "—", cover_info.get("inside_back") or "—"],
        })

    for sh in data["sheets"]:
        front = " | ".join(str(x) for x in sh["front"])
        back = " | ".join(str(x) for x in sh["back"])
        creep = f"{sh.get('creep_mm', 0.0):.2f} mm"
        rows.append([str(sh["sheet"]), front, back, creep])
        diagram_entries.append(sh)

    table = Table(rows, colWidths=[18 * mm, 55 * mm, 55 * mm, 32 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173b61")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
    ]))
    story.append(table)

    if include_diagrams and len(diagram_entries) <= 40:
        story.append(Spacer(1, 6 * mm))
        for entry in diagram_entries:
            story.append(_build_sheet_diagram(entry))
            story.append(Spacer(1, 2 * mm))

    story.extend([
        Spacer(1, 6 * mm),
        Paragraph(
            f"Nota: espessura de referência {creep_mm:.2f} mm/folha. Confirme sangria (bleed), "
            "marcas de corte, pinça da máquina e viragem frente/verso numa prova física antes da tiragem.",
            small_grey,
        ),
    ])
    doc.build(story)