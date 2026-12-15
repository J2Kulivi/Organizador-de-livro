from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF

MM_TO_PT = 72.0 / 25.4

PAPER_SIZES_MM: Dict[str, Tuple[float, float]] = {
    "A4": (297.0, 210.0),
    "A3": (420.0, 297.0),
    "SRA3": (450.0, 320.0),
    "Carta (Letter)": (279.4, 215.9),
    "Ofício / Legal": (355.6, 215.9),
}


@dataclass(frozen=True)
class ImposedPdfOptions:
    paper_name: str = "A3"
    custom_width_mm: Optional[float] = None
    custom_height_mm: Optional[float] = None
    margin_mm: float = 8.0
    gutter_mm: float = 0.0
    crop_marks: bool = True
    fold_mark: bool = True
    rotate_back_180: bool = False
    apply_creep: bool = True
    export_scope: str = "all"  # "all" | "body_only" | "cover_only"

    def sheet_size_pt(self) -> Tuple[float, float]:
        if self.paper_name == "Personalizado":
            if not self.custom_width_mm or not self.custom_height_mm:
                raise ValueError("Informe largura e altura em mm para o papel personalizado.")
            w_mm, h_mm = float(self.custom_width_mm), float(self.custom_height_mm)
        else:
            if self.paper_name not in PAPER_SIZES_MM:
                raise ValueError(f"Formato de papel não suportado: {self.paper_name}")
            w_mm, h_mm = PAPER_SIZES_MM[self.paper_name]

        if w_mm <= 0 or h_mm <= 0:
            raise ValueError("As dimensões do papel devem ser maiores que zero.")
        return (w_mm * MM_TO_PT, h_mm * MM_TO_PT)


def _draw_marks(
    page: fitz.Page,
    rect: fitz.Rect,
    crop_marks: bool,
    fold_mark: bool,
    spine_pt: float = 0.0,
) -> None:
    mark_len = 5.0 * MM_TO_PT
    offset = 1.5 * MM_TO_PT

    if crop_marks:
        corners = [
            (rect.x0, rect.y0),
            (rect.x1, rect.y0),
            (rect.x0, rect.y1),
            (rect.x1, rect.y1),
        ]
        for x, y in corners:
            dx = -1 if x == rect.x0 else 1
            dy = -1 if y == rect.y0 else 1
            page.draw_line(
                fitz.Point(x + dx * offset, y),
                fitz.Point(x + dx * (offset + mark_len), y),
                color=(0, 0, 0),
                width=0.5,
            )
            page.draw_line(
                fitz.Point(x, y + dy * offset),
                fitz.Point(x, y + dy * (offset + mark_len)),
                color=(0, 0, 0),
                width=0.5,
            )

    if fold_mark:
        mid_x = (rect.x0 + rect.x1) / 2.0
        fold_x_positions = (
            [mid_x - spine_pt / 2.0, mid_x + spine_pt / 2.0]
            if spine_pt > 0.0
            else [mid_x]
        )
        for fx in fold_x_positions:
            page.draw_line(
                fitz.Point(fx, rect.y0 - offset - mark_len),
                fitz.Point(fx, rect.y0 - offset),
                color=(0.35, 0.35, 0.35),
                width=0.4,
            )
            page.draw_line(
                fitz.Point(fx, rect.y1 + offset),
                fitz.Point(fx, rect.y1 + offset + mark_len),
                color=(0.35, 0.35, 0.35),
                width=0.4,
            )


def _place_slot(
    target_page: fitz.Page,
    src_doc: fitz.Document,
    token,
    slot_rect: fitz.Rect,
    shift_x_pt: float = 0.0,
) -> None:
    if not isinstance(token, int):
        return
    src_index = token - 1
    if src_index < 0 or src_index >= len(src_doc):
        raise ValueError(f"Página {token} inexistente no PDF carregado (total: {len(src_doc)}).")

    src_page = src_doc[src_index]
    src_rect = src_page.rect

    scale = min(slot_rect.width / src_rect.width, slot_rect.height / src_rect.height)
    draw_w = src_rect.width * scale
    draw_h = src_rect.height * scale

    x0 = slot_rect.x0 + (slot_rect.width - draw_w) / 2.0 + shift_x_pt
    y0 = slot_rect.y0 + (slot_rect.height - draw_h) / 2.0
    dest = fitz.Rect(x0, y0, x0 + draw_w, y0 + draw_h)

    target_page.show_pdf_page(dest, src_doc, src_index, keep_proportion=True)


def build_imposed_pdf(
    input_pdf_path: str | Path,
    output_pdf_path: str | Path,
    imposition_data: dict,
    options: ImposedPdfOptions,
) -> Path:
    """Render an imposed 2-up PDF from an input PDF using calculated sheet layouts."""
    src_path = Path(input_pdf_path)
    out_path = Path(output_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    sheet_w, sheet_h = options.sheet_size_pt()
    margin = options.margin_mm * MM_TO_PT
    gutter = options.gutter_mm * MM_TO_PT

    usable_w = sheet_w - 2 * margin
    usable_h = sheet_h - 2 * margin
    if usable_w <= gutter or usable_h <= 0:
        raise ValueError("Margens ou calha excessivas para o tamanho de papel escolhido.")

    slot_w = (usable_w - gutter) / 2.0
    left_slot = fitz.Rect(margin, margin, margin + slot_w, margin + usable_h)
    right_slot = fitz.Rect(margin + slot_w + gutter, margin, margin + usable_w, margin + usable_h)
    full_area = fitz.Rect(margin, margin, margin + usable_w, margin + usable_h)

    sheets: List[dict] = imposition_data.get("sheets", [])
    cover_info = imposition_data.get("cover")
    scope = options.export_scope  # "all" | "body_only" | "cover_only"

    if scope == "cover_only" and not cover_info:
        raise ValueError("Ative 'Separar capa do miolo' antes de exportar apenas a capa.")
    if scope == "body_only" and not sheets:
        raise ValueError("Nenhuma folha de miolo encontrada na imposição.")
    if scope == "all" and not sheets and not cover_info:
        raise ValueError("Nenhuma folha encontrada na imposição.")

    src_doc = fitz.open(str(src_path))
    out_doc = fitz.open()

    try:
        if len(src_doc) != imposition_data.get("original_pages"):
            raise ValueError(
                f"O PDF tem {len(src_doc)} páginas, mas a imposição foi calculada para "
                f"{imposition_data.get('original_pages')} páginas."
            )

        # 1. Capa separada (contracapa à esquerda | capa da frente à direita + lombada)
        if scope in ("all", "cover_only") and cover_info:
            spine_pt = float(cover_info.get("spine_mm", 0.0)) * MM_TO_PT
            effective_gutter = max(gutter, spine_pt)
            if usable_w <= effective_gutter:
                raise ValueError("A lombada excede a área útil da folha selecionada.")

            c_slot_w = (usable_w - effective_gutter) / 2.0
            c_left = fitz.Rect(margin, margin, margin + c_slot_w, margin + usable_h)
            c_right = fitz.Rect(
                margin + c_slot_w + effective_gutter,
                margin,
                margin + usable_w,
                margin + usable_h,
            )

            cover_page = out_doc.new_page(width=sheet_w, height=sheet_h)
            _place_slot(cover_page, src_doc, cover_info["back_cover"], c_left)
            _place_slot(cover_page, src_doc, cover_info["front_cover"], c_right)
            _draw_marks(
                cover_page,
                full_area,
                options.crop_marks,
                options.fold_mark,
                spine_pt=effective_gutter if spine_pt > 0 else 0.0,
            )

            # Verso da capa em branco (frente/verso duplex da folha da capa)
            if cover_info.get("inside_front") is not None or cover_info.get("inside_back") is not None:
                cover_back_page = out_doc.new_page(width=sheet_w, height=sheet_h)
                _draw_marks(
                    cover_back_page,
                    full_area,
                    options.crop_marks,
                    options.fold_mark,
                    spine_pt=effective_gutter if spine_pt > 0 else 0.0,
                )
                if options.rotate_back_180:
                    cover_back_page.set_rotation(180)

        # 2. Folhas do miolo (frente e verso)
        if scope != "cover_only":
            for sh in sheets:
                creep_pt = (sh.get("creep_mm", 0.0) * MM_TO_PT) if options.apply_creep else 0.0

                front_page = out_doc.new_page(width=sheet_w, height=sheet_h)
                left_tok, right_tok = sh["front"]
                _place_slot(front_page, src_doc, left_tok, left_slot, shift_x_pt=-creep_pt)
                _place_slot(front_page, src_doc, right_tok, right_slot, shift_x_pt=creep_pt)
                _draw_marks(front_page, full_area, options.crop_marks, options.fold_mark)

                back_page = out_doc.new_page(width=sheet_w, height=sheet_h)
                b_left, b_right = sh["back"]
                _place_slot(back_page, src_doc, b_left, left_slot, shift_x_pt=-creep_pt)
                _place_slot(back_page, src_doc, b_right, right_slot, shift_x_pt=creep_pt)
                _draw_marks(back_page, full_area, options.crop_marks, options.fold_mark)

                if options.rotate_back_180:
                    back_page.set_rotation(180)

        out_doc.save(str(out_path), garbage=4, deflate=True)
    finally:
        out_doc.close()
        src_doc.close()

    return out_path