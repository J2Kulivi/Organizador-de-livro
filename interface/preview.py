from collections import OrderedDict
import fitz  # PyMuPDF
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from core.imposition import page_label


class ImpositionPreview(QWidget):
    """Pré-visualização 2-up em tempo real com miniaturas reais do PDF e cache."""

    def __init__(self, parent=None, cache_size: int = 48):
        super().__init__(parent)
        self.setMinimumHeight(280)
        self.data: dict | None = None
        self.sheet_index: int = 0
        self.side: str = "front"  # "front" ou "back"
        self.view_scope: str = "all"  # "all" | "body_only" | "cover_only"
        self.rotate_back_180: bool = False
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
        zoom = max(0.15, min(zoom, 2.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)

        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(img.copy())

        self._cache[key] = pixmap
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return pixmap

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        painter.fillRect(self.rect(), QColor("#f8fafc"))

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
                side_txt = "CAPA (EXTERIOR)"
            else:
                left_tok = cover.get("inside_front") or "SEM IMPRESSÃO"
                right_tok = cover.get("inside_back") or "SEM IMPRESSÃO"
                side_txt = "CAPA (VERSO 180°)" if self.rotate_back_180 else "CAPA (VERSO)"
            caption = (
                f"{side_txt} • {page_label(left_tok)} | "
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
                side_txt = "VERSO (180°)"
            else:
                side_txt = "FRENTE" if self.side == "front" else "VERSO"
            caption = (
                f"Folha {sh['sheet']} • {side_txt} • "
                f"{page_label(left_tok)} | {page_label(right_tok)}"
            )

        pad = 16
        gap = 8
        avail_w = max(120, self.width() - pad * 2)
        avail_h = max(120, self.height() - pad * 2 - 24)

        sheet_w = avail_w
        sheet_h = min(avail_h, int(sheet_w * 0.68))
        x0 = (self.width() - sheet_w) // 2
        y0 = pad + (avail_h - sheet_h) // 2

        painter.setPen(QPen(QColor("#334155"), 1.2))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(x0, y0, sheet_w, sheet_h, 4, 4)

        mid_x = x0 + sheet_w // 2
        if self.view_scope == "cover_only" and cover and spine_mm > 0:
            spine_w = max(8, min(sheet_w // 6, int(sheet_w * (spine_mm / 120.0))))
            sx_spine = mid_x - spine_w // 2
            painter.setPen(QPen(QColor("#64748b"), 1, Qt.PenStyle.DashLine))
            painter.setBrush(QColor("#e2e8f0"))
            painter.drawRect(sx_spine, y0, spine_w, sheet_h)
            left_rect = (x0 + 2, y0 + 2, max(10, sx_spine - x0 - 4), sheet_h - 4, left_tok)
            right_rect = (
                sx_spine + spine_w + 2,
                y0 + 2,
                max(10, (x0 + sheet_w) - (sx_spine + spine_w) - 4),
                sheet_h - 4,
                right_tok,
            )
            slots = [left_rect, right_rect]
        else:
            painter.setPen(QPen(QColor("#94a3b8"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(mid_x, y0, mid_x, y0 + sheet_h)
            slot_w = (sheet_w - gap) // 2
            slots = [
                (x0 + 2, y0 + 2, slot_w - 2, sheet_h - 4, left_tok),
                (mid_x + gap // 2, y0 + 2, slot_w - 2, sheet_h - 4, right_tok),
            ]

        font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        painter.setFont(font)

        should_rotate = self.side == "back" and self.rotate_back_180

        for sx, sy, sw, sh_px, token in slots:
            painter.setPen(QPen(QColor("#cbd5e1"), 1))
            painter.setBrush(QColor("#f1f5f9"))
            painter.drawRect(sx, sy, sw, sh_px)

            label = page_label(token)
            if isinstance(token, int):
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
                painter.setPen(QColor("#0f172a"))
                painter.drawText(sx, sy + sh_px - 22, sw, 20, Qt.AlignmentFlag.AlignCenter, label)
            else:
                painter.setPen(QColor("#64748b"))
                painter.drawText(sx, sy, sw, sh_px, Qt.AlignmentFlag.AlignCenter, label)

        painter.setPen(QColor("#173b61"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        painter.drawText(x0, y0 + sheet_h + 6, sheet_w, 18, Qt.AlignmentFlag.AlignCenter, caption)
