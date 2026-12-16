from collections import OrderedDict
import fitz  # PyMuPDF
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from core.imposition import page_label


class ImpositionPreview(QWidget):
    """Pré-visualização 2-up em tempo real com proporção real do papel, marcas e cache LRU."""

    def __init__(self, parent=None, cache_size: int = 48):
        super().__init__(parent)
        self.setMinimumHeight(290)
        self.setToolTip("Use a roda do rato para zoom e duplo clique para repor (100%).")
        self.data: dict | None = None
        self.sheet_index: int = 0
        self.side: str = "front"  # "front" ou "back"
        self.view_scope: str = "all"  # "all" | "body_only" | "cover_only"
        self.rotate_back_180: bool = False
        self.show_crop_marks: bool = True
        self.paper_size_mm: tuple[float, float] = (420.0, 297.0)
        self.zoom_factor: float = 1.0
        self.pdf_path: str | None = None
        self._doc: fitz.Document | None = None
        self._cache: OrderedDict[tuple[str, int, int, int], QPixmap] = OrderedDict()
        self._cache_size = cache_size

    def set_pdf_source(self, pdf_path: str | None, force: bool = False):
        if not force and self.pdf_path == pdf_path:
            return
        self._close_doc()
        self.pdf_path = pdf_path
        self._cache.clear()
        if pdf_path:
            try:
                self._doc = fitz.open(pdf_path)
            except Exception:
                self._doc = None
        self.update()

    def set_data(self, data: dict | None, sheet_index: int = 0, side: str | None = None):
        self.data = data
        self.sheet_index = max(0, sheet_index)
        if side in ("front", "back"):
            self.side = side
        self.update()

    def set_side(self, side: str):
        if side in ("front", "back") and self.side != side:
            self.side = side
            self.update()

    def set_view_scope(self, scope: str):
        if scope in ("all", "body_only", "cover_only") and self.view_scope != scope:
            self.view_scope = scope
            self.update()

    def set_rotate_back_180(self, enabled: bool):
        if self.rotate_back_180 != enabled:
            self.rotate_back_180 = enabled
            self.update()

    def set_show_crop_marks(self, enabled: bool):
        if self.show_crop_marks != enabled:
            self.show_crop_marks = enabled
            self.update()

    def set_paper_size_mm(self, width_mm: float, height_mm: float):
        if width_mm > 0 and height_mm > 0:
            new_size = (float(width_mm), float(height_mm))
            if self.paper_size_mm != new_size:
                self.paper_size_mm = new_size
                self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_factor = min(2.2, round(self.zoom_factor + 0.1, 2))
            self.update()
        elif delta < 0:
            self.zoom_factor = max(0.75, round(self.zoom_factor - 0.1, 2))
            self.update()

    def mouseDoubleClickEvent(self, event):
        if self.zoom_factor != 1.0:
            self.zoom_factor = 1.0
            self.update()
        super().mouseDoubleClickEvent(event)

    def _close_doc(self):
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
            self._doc = None

    def closeEvent(self, event):
        self._close_doc()
        super().closeEvent(event)

    def _render_pdf_page(self, page_num: int, target_w: int, target_h: int) -> QPixmap | None:
        if self._doc is None or not self.pdf_path:
            return None
        idx = page_num - 1
        if idx < 0 or idx >= len(self._doc):
            return None

        bucket = (max(80, (target_w // 40) * 40), max(80, (target_h // 40) * 40))
        key = (self.pdf_path, idx, bucket[0], bucket[1])
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached

        page = self._doc[idx]
        rect = page.rect
        zoom = min(bucket[0] / max(rect.width, 1.0), bucket[1] / max(rect.height, 1.0))
        zoom = max(0.15, min(zoom, 2.5))
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)

        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(img.copy())

        self._cache[key] = pixmap
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return pixmap

    def _draw_preview_marks(
        self,
        painter: QPainter,
        x0: int,
        y0: int,
        sheet_w: int,
        sheet_h: int,
        spine_w: int = 0,
    ):
        mark_len = 6
        offset = 3

        if self.show_crop_marks:
            painter.setPen(QPen(QColor("#94a3b8"), 1.0))
            corners = [
                (x0, y0, -1, -1),
                (x0 + sheet_w, y0, 1, -1),
                (x0, y0 + sheet_h, -1, 1),
                (x0 + sheet_w, y0 + sheet_h, 1, 1),
            ]
            for cx, cy, dx, dy in corners:
                painter.drawLine(cx + dx * offset, cy, cx + dx * (offset + mark_len), cy)
                painter.drawLine(cx, cy + dy * offset, cx, cy + dy * (offset + mark_len))

        if spine_w > 0:
            mid_x = x0 + sheet_w // 2
            x_left = mid_x - spine_w // 2
            x_right = x_left + spine_w
            painter.setPen(QPen(QColor("#94a3b8"), 1.0))
            for fx in (x_left, x_right):
                painter.drawLine(fx, y0 - offset - mark_len, fx, y0 - offset)
                painter.drawLine(fx, y0 + sheet_h + offset, fx, y0 + sheet_h + offset + mark_len)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Estágio suave arredondado
        painter.setPen(QPen(QColor("#e2e8f0"), 1))
        painter.setBrush(QColor("#eef2f8"))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)

        if not self.data:
            painter.setPen(QColor("#64748b"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sem dados para pré-visualizar")
            return

        cover = self.data.get("cover")
        sheets = self.data.get("sheets") or []
        spine_mm = float((cover or {}).get("spine_mm", self.data.get("spine_thickness_mm", 0.0)))

        if self.view_scope == "cover_only" and cover:
            if self.side == "front":
                left_tok, right_tok = cover["back_cover"], cover["front_cover"]
                side_txt = "Capa (Exterior)"
            else:
                left_tok = cover.get("inside_front") or "SEM IMPRESSÃO"
                right_tok = cover.get("inside_back") or "SEM IMPRESSÃO"
                side_txt = "Capa (Verso 180°)" if self.rotate_back_180 else "Capa (Verso)"
            caption = (
                f"{side_txt} · {page_label(left_tok)} | "
                f"Lombada {spine_mm:.1f} mm | {page_label(right_tok)}"
            )
        else:
            if not sheets:
                painter.setPen(QColor("#64748b"))
                painter.drawText(
                    self.rect(), Qt.AlignmentFlag.AlignCenter, "Sem folhas de miolo para pré-visualizar"
                )
                return
            sh = sheets[min(self.sheet_index, len(sheets) - 1)]
            left_tok, right_tok = sh[self.side]
            if self.side == "back" and self.rotate_back_180:
                left_tok, right_tok = right_tok, left_tok
                side_txt = "Verso (180°)"
            else:
                side_txt = "Frente" if self.side == "front" else "Verso"
            caption = (
                f"Folha {sh['sheet']} · {side_txt} · "
                f"{page_label(left_tok)} | {page_label(right_tok)}"
            )

        if self.zoom_factor != 1.0:
            caption = f"{caption} · {int(self.zoom_factor * 100)}%"

        pad = 20
        avail_w = max(140, self.width() - pad * 2)
        avail_h = max(120, self.height() - pad * 2 - 24)

        paper_w, paper_h = self.paper_size_mm
        aspect = paper_h / max(paper_w, 1.0)
        base_w = avail_w
        base_h = int(base_w * aspect)
        if base_h > avail_h:
            base_h = avail_h
            base_w = int(base_h / max(aspect, 0.1))

        sheet_w = max(90, min(avail_w, int(base_w * self.zoom_factor)))
        sheet_h = max(70, min(avail_h, int(base_h * self.zoom_factor)))
        x0 = (self.width() - sheet_w) // 2
        y0 = pad - 4 + (avail_h - sheet_h) // 2

        # Sombra suave multi-camada estilo cartão
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 23, 42, 14))
        painter.drawRoundedRect(x0 + 2, y0 + 5, sheet_w, sheet_h, 4, 4)
        painter.setBrush(QColor(15, 23, 42, 22))
        painter.drawRoundedRect(x0 + 1, y0 + 2, sheet_w, sheet_h, 4, 4)

        # Folha branca limpa
        painter.setPen(QPen(QColor("#cbd5e1"), 1.0))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(x0, y0, sheet_w, sheet_h, 4, 4)

        mid_x = x0 + sheet_w // 2
        spine_w = 0
        if self.view_scope == "cover_only" and cover and spine_mm > 0:
            spine_w = max(8, min(sheet_w // 6, int(sheet_w * (spine_mm / max(paper_w, 1.0)))))
            sx_spine = mid_x - spine_w // 2
            painter.setPen(QPen(QColor("#cbd5e1"), 1, Qt.PenStyle.DashLine))
            painter.setBrush(QColor("#f1f5f9"))
            painter.drawRect(sx_spine, y0 + 2, spine_w, sheet_h - 4)
            left_rect = (x0 + 6, y0 + 6, max(10, sx_spine - x0 - 10), sheet_h - 12, left_tok)
            right_rect = (
                sx_spine + spine_w + 4,
                y0 + 6,
                max(10, (x0 + sheet_w) - (sx_spine + spine_w) - 10),
                sheet_h - 12,
                right_tok,
            )
            slots = [left_rect, right_rect]
        else:
            painter.setPen(QPen(QColor("#cbd5e1"), 1.2, Qt.PenStyle.DashLine))
            painter.drawLine(mid_x, y0 + 4, mid_x, y0 + sheet_h - 4)
            slot_w = (sheet_w - 20) // 2
            slots = [
                (x0 + 6, y0 + 6, slot_w, sheet_h - 12, left_tok),
                (mid_x + 4, y0 + 6, slot_w, sheet_h - 12, right_tok),
            ]

        self._draw_preview_marks(painter, x0, y0, sheet_w, sheet_h, spine_w=spine_w)

        should_rotate = self.side == "back" and self.rotate_back_180
        has_pdf = self._doc is not None

        for sx, sy, sw, sh_px, token in slots:
            is_numbered_page = isinstance(token, int)
            label = page_label(token)

            if is_numbered_page and has_pdf:
                painter.setPen(QPen(QColor("#e2e8f0"), 1))
                painter.setBrush(QColor("#f8fafc"))
                painter.drawRoundedRect(sx, sy, sw, sh_px, 2, 2)

                pm = self._render_pdf_page(token, sw - 12, sh_px - 28)
                if pm and not pm.isNull():
                    if should_rotate:
                        pm = pm.transformed(QTransform().rotate(180))
                    scaled = pm.scaled(
                        sw - 12,
                        sh_px - 28,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    px = sx + (sw - scaled.width()) // 2
                    py = sy + 6 + (sh_px - 28 - scaled.height()) // 2
                    painter.drawPixmap(px, py, scaled)

                painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
                painter.setPen(QColor("#0f172a"))
                painter.drawText(sx, sy + sh_px - 22, sw, 20, Qt.AlignmentFlag.AlignCenter, label)

                if should_rotate and sw >= 60:
                    painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
                    painter.setPen(QColor("#1d4ed8"))
                    painter.drawText(sx + 6, sy + 4, sw - 12, 14, Qt.AlignmentFlag.AlignRight, "180°")
            elif is_numbered_page:
                # Modo contagem sem PDF: número grande limpo na base da página como no mockup
                painter.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
                painter.setPen(QColor("#0f172a"))
                painter.drawText(sx, sy + sh_px - 34, sw, 28, Qt.AlignmentFlag.AlignCenter, label)
                if should_rotate and sw >= 60:
                    painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
                    painter.setPen(QColor("#1d4ed8"))
                    painter.drawText(sx + 6, sy + 4, sw - 12, 14, Qt.AlignmentFlag.AlignRight, "180°")
            else:
                painter.setPen(QPen(QColor("#e2e8f0"), 1, Qt.PenStyle.DashLine))
                painter.setBrush(QColor("#f8fafc"))
                painter.drawRoundedRect(sx, sy, sw, sh_px, 2, 2)
                painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
                painter.setPen(QColor("#94a3b8"))
                painter.drawText(sx, sy, sw, sh_px, Qt.AlignmentFlag.AlignCenter, label)

        painter.setPen(QColor("#475569"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Weight.Medium))
        painter.drawText(
            12,
            y0 + sheet_h + 10,
            self.width() - 24,
            18,
            Qt.AlignmentFlag.AlignCenter,
            caption,
        )
