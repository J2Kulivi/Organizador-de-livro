from pathlib import Path
import fitz  # PyMuPDF
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.imposition import BindingMode, impose_booklet, page_label
from core.page_manager import parse_blank_positions
from exports.pdf_exporter import export_imposition_pdf
from exports.sheet_renderer import (
    ImposedPdfOptions,
    PAPER_SIZES_MM,
    build_imposed_pdf,
)
from interface.preview import ImpositionPreview
from interface.styles import APP_STYLE


class _WorkerSignals(QObject):
    finished = Signal(str)
    failed = Signal(str)


class _ReportExportTask(QRunnable):
    def __init__(self, path, data, page_count, stock_name, finished_size, binding_label):
        super().__init__()
        self.path = path
        self.data = data
        self.page_count = page_count
        self.stock_name = stock_name
        self.finished_size = finished_size
        self.binding_label = binding_label
        self.signals = _WorkerSignals()

    def run(self):
        try:
            export_imposition_pdf(
                self.path,
                self.data,
                self.page_count,
                self.stock_name,
                self.finished_size,
                binding=self.binding_label,
            )
            self.signals.finished.emit(self.path)
        except Exception as exc:
            self.signals.failed.emit(str(exc))


class _ImposedPdfTask(QRunnable):
    def __init__(self, input_path, output_path, data, options: ImposedPdfOptions):
        super().__init__()
        self.input_path = input_path
        self.output_path = output_path
        self.data = data
        self.options = options
        self.signals = _WorkerSignals()

    def run(self):
        try:
            out = build_imposed_pdf(
                self.input_path,
                self.output_path,
                self.data,
                self.options,
            )
            self.signals.finished.emit(str(out))
        except Exception as exc:
            self.signals.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Booklet Planner — Imposição Gráfica")
        self.resize(1300, 900)

        self.data = None
        self.page_count = 0
        self.current_sheet = 0
        self.pdf_path: str | None = None
        self.pdf_page_count: int | None = None
        self.thread_pool = QThreadPool.globalInstance()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(180)
        self._debounce.timeout.connect(self.calculate)

        self._build_ui()
        self.setStyleSheet(APP_STYLE)
        self.calculate()

    @staticmethod
    def _apply_card_shadow(widget: QWidget):
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(15, 23, 42, 18))
        widget.setGraphicsEffect(shadow)

    @staticmethod
    def _create_brand_pixmap() -> QPixmap:
        pm = QPixmap(40, 40)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#1d4ed8"))
        painter.drawRoundedRect(0, 0, 40, 40, 10, 10)

        # Ícone vetorial de livro/caderno aberto
        painter.setPen(QPen(QColor("#ffffff"), 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(9, 11, 11, 18, 2, 2)
        painter.drawRoundedRect(20, 11, 11, 18, 2, 2)
        painter.drawLine(12, 16, 17, 16)
        painter.drawLine(12, 20, 17, 20)
        painter.drawLine(23, 16, 28, 16)
        painter.drawLine(23, 20, 28, 20)
        painter.end()
        return pm

    @staticmethod
    def _make_summary_divider() -> QFrame:
        line = QFrame()
        line.setObjectName("SummaryDivider")
        line.setFrameShape(QFrame.Shape.VLine)
        return line

    @staticmethod
    def _make_dark_metric(sub_text: str) -> tuple[QVBoxLayout, QLabel]:
        box = QVBoxLayout()
        box.setContentsMargins(4, 2, 4, 2)
        box.setSpacing(1)
        val = QLabel("—")
        val.setObjectName("MetricValueDark")
        sub = QLabel(sub_text)
        sub.setObjectName("MetricSubDark")
        box.addWidget(val)
        box.addWidget(sub)
        return box, val

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # TopBar branca de largura total
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(24, 12, 24, 12)
        top_layout.setSpacing(14)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(self._create_brand_pixmap())
        icon_lbl.setFixedSize(40, 40)
        icon_lbl.setStyleSheet("background: transparent;")
        top_layout.addWidget(icon_lbl)

        titlebox = QVBoxLayout()
        titlebox.setSpacing(1)
        title = QLabel("Booklet Planner")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Imposição inteligente para revistas grampeadas e coladas (lombada quadrada)")
        subtitle.setObjectName("Muted")
        titlebox.addWidget(title)
        titlebox.addWidget(subtitle)
        top_layout.addLayout(titlebox)
        top_layout.addStretch()

        self.export_btn = QPushButton("Exportar relatório PDF")
        self.export_btn.setObjectName("Outline")
        self.export_btn.clicked.connect(self.export_report_pdf)
        self.export_btn.setEnabled(False)
        top_layout.addWidget(self.export_btn)

        self.generate_imposed_btn = QPushButton("Gerar PDF imposto")
        self.generate_imposed_btn.setObjectName("DarkPrimary")
        self.generate_imposed_btn.clicked.connect(self.generate_imposed_pdf)
        self.generate_imposed_btn.setEnabled(False)
        top_layout.addWidget(self.generate_imposed_btn)

        outer.addWidget(top_bar)

        # Conteúdo principal
        content = QWidget()
        main = QVBoxLayout(content)
        main.setContentsMargins(24, 16, 24, 12)
        main.setSpacing(12)
        outer.addWidget(content, 1)

        # Cartão 01: Configuração da imposição
        controls = QFrame()
        controls.setObjectName("Card")
        self._apply_card_shadow(controls)
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(18, 14, 18, 14)
        controls_layout.setSpacing(12)

        # Cabeçalho do Cartão 01
        c1_head = QHBoxLayout()
        c1_head.setSpacing(10)
        badge1 = QLabel("01")
        badge1.setObjectName("StepBadge")
        title1 = QLabel("Configuração da imposição")
        title1.setObjectName("CardTitle")
        hint1 = QLabel("Arquivo, papel e acabamento")
        hint1.setObjectName("Muted")
        c1_head.addWidget(badge1)
        c1_head.addWidget(title1)
        c1_head.addStretch()
        c1_head.addWidget(hint1)
        controls_layout.addLayout(c1_head)

        # Grade de campos (2 linhas × 4 colunas)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)

        lbl_pdf = QLabel("PDF carregado")
        lbl_pdf.setObjectName("FieldLabel")
        lbl_pages = QLabel("Número de páginas")
        lbl_pages.setObjectName("FieldLabel")
        lbl_bind = QLabel("Tipo de encadernação")
        lbl_bind.setObjectName("FieldLabel")
        lbl_sig = QLabel("Caderno / Lombada")
        lbl_sig.setObjectName("FieldLabel")

        grid.addWidget(lbl_pdf, 0, 0)
        grid.addWidget(lbl_pages, 0, 1)
        grid.addWidget(lbl_bind, 0, 2)
        grid.addWidget(lbl_sig, 0, 3)

        pdf_row = QHBoxLayout()
        pdf_row.setSpacing(8)
        self.pdf_label = QLabel("Modo contagem · Sem PDF")
        self.pdf_label.setObjectName("StatusBox")
        self.pdf_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.load_pdf_btn = QPushButton("Carregar PDF")
        self.load_pdf_btn.setObjectName("Outline")
        self.load_pdf_btn.clicked.connect(self.load_pdf)
        pdf_row.addWidget(self.pdf_label, 1)
        pdf_row.addWidget(self.load_pdf_btn)
        grid.addLayout(pdf_row, 1, 0)

        self.pages_input = QSpinBox()
        self.pages_input.setRange(1, 10000)
        self.pages_input.setValue(22)
        self.pages_input.valueChanged.connect(lambda _v: self._debounce.start())
        grid.addWidget(self.pages_input, 1, 1)

        self.binding_combo = QComboBox()
        self.binding_combo.addItems(["Grampo ao meio", "Lombada quadrada (colada)"])
        self.binding_combo.currentIndexChanged.connect(self._on_binding_changed)
        grid.addWidget(self.binding_combo, 1, 2)

        sig_box = QHBoxLayout()
        sig_box.setSpacing(8)
        self.sig_combo = QComboBox()
        self.sig_combo.addItems(["4 págs.", "8 págs.", "16 págs.", "32 págs."])
        self.sig_combo.setCurrentText("16 págs.")
        self.sig_combo.currentIndexChanged.connect(lambda _i: self._debounce.start())

        self.spine_input = QDoubleSpinBox()
        self.spine_input.setRange(0.0, 60.0)
        self.spine_input.setSingleStep(0.5)
        self.spine_input.setPrefix("Lombada: ")
        self.spine_input.setSuffix(" mm")
        self.spine_input.setValue(3.0)
        self.spine_input.valueChanged.connect(lambda _v: self._debounce.start())

        sig_box.addWidget(self.sig_combo, 1)
        sig_box.addWidget(self.spine_input, 1)
        grid.addLayout(sig_box, 1, 3)

        lbl_paper = QLabel("Formato de papel (saída)")
        lbl_paper.setObjectName("FieldLabel")
        lbl_dims = QLabel("Dimensões personalizadas")
        lbl_dims.setObjectName("FieldLabel")
        lbl_finish = QLabel("Acabamento")
        lbl_finish.setObjectName("FieldLabel")
        lbl_manual = QLabel("Brancas manuais (opcional)")
        lbl_manual.setObjectName("FieldLabel")

        grid.addWidget(lbl_paper, 2, 0)
        grid.addWidget(lbl_dims, 2, 1)
        grid.addWidget(lbl_finish, 2, 2)
        grid.addWidget(lbl_manual, 2, 3)

        self.output_paper_combo = QComboBox()
        self.output_paper_combo.addItems(list(PAPER_SIZES_MM.keys()) + ["Personalizado"])
        self.output_paper_combo.setCurrentText("A3")
        self.output_paper_combo.currentIndexChanged.connect(self._on_paper_changed)
        grid.addWidget(self.output_paper_combo, 3, 0)

        dim_box = QHBoxLayout()
        dim_box.setSpacing(8)
        self.custom_w_input = QDoubleSpinBox()
        self.custom_w_input.setRange(50.0, 2000.0)
        self.custom_w_input.setSuffix(" mm")
        self.custom_w_input.setPrefix("L: ")
        self.custom_w_input.setValue(420.0)
        self.custom_w_input.valueChanged.connect(lambda _v: self._on_paper_dimensions_changed())

        self.custom_h_input = QDoubleSpinBox()
        self.custom_h_input.setRange(50.0, 2000.0)
        self.custom_h_input.setSuffix(" mm")
        self.custom_h_input.setPrefix("A: ")
        self.custom_h_input.setValue(297.0)
        self.custom_h_input.valueChanged.connect(lambda _v: self._on_paper_dimensions_changed())

        dim_box.addWidget(self.custom_w_input, 1)
        dim_box.addWidget(self.custom_h_input, 1)
        grid.addLayout(dim_box, 3, 1)

        marks_box = QHBoxLayout()
        marks_box.setSpacing(14)
        self.crop_marks_check = QCheckBox("Marcas de corte")
        self.crop_marks_check.setChecked(True)
        self.crop_marks_check.stateChanged.connect(
            lambda _s: self.preview.set_show_crop_marks(self.crop_marks_check.isChecked())
        )
        self.rotate_back_check = QCheckBox("Girar verso 180°")
        self.rotate_back_check.stateChanged.connect(
            lambda _s: self.preview.set_rotate_back_180(self.rotate_back_check.isChecked())
        )
        marks_box.addWidget(self.crop_marks_check)
        marks_box.addWidget(self.rotate_back_check)
        marks_box.addStretch()
        grid.addLayout(marks_box, 3, 2)

        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("Ex.: 5,12 · vazio = ajuste automático")
        self.manual_input.textChanged.connect(lambda _t: self._debounce.start())
        grid.addWidget(self.manual_input, 3, 3)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        grid.setColumnStretch(3, 2)
        controls_layout.addLayout(grid)

        # Faixa suave para opções de capa e verso em branco
        cover_strip = QFrame()
        cover_strip.setObjectName("SubPanel")
        cover_row = QHBoxLayout(cover_strip)
        cover_row.setContentsMargins(12, 8, 12, 8)
        cover_row.setSpacing(18)

        self.cover_lock_check = QCheckBox("Capa bloqueada (1.ª e última juntas)")
        self.cover_lock_check.setChecked(True)
        self.cover_lock_check.stateChanged.connect(lambda _s: self._debounce.start())

        self.separate_cover_check = QCheckBox("Separar capa do miolo")
        self.separate_cover_check.stateChanged.connect(self._on_separate_cover_changed)

        self.blank_inside_front_check = QCheckBox("Verso da capa em branco (pág. 2)")
        self.blank_inside_front_check.stateChanged.connect(lambda _s: self._debounce.start())

        self.blank_inside_back_check = QCheckBox("Verso da contracapa em branco")
        self.blank_inside_back_check.stateChanged.connect(lambda _s: self._debounce.start())

        cover_row.addWidget(self.cover_lock_check)
        cover_row.addWidget(self.separate_cover_check)
        cover_row.addWidget(self.blank_inside_front_check)
        cover_row.addWidget(self.blank_inside_back_check)
        cover_row.addStretch()
        controls_layout.addWidget(cover_strip)

        # Linha inferior do Cartão 01: Escopo + ações
        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        scope_lbl = QLabel("Escopo")
        scope_lbl.setObjectName("Muted")
        action_row.addWidget(scope_lbl)

        scope_track = QFrame()
        scope_track.setObjectName("SegmentedTrack")
        scope_box = QHBoxLayout(scope_track)
        scope_box.setContentsMargins(3, 3, 3, 3)
        scope_box.setSpacing(2)

        self.scope_group = QButtonGroup(self)
        self.scope_group.setExclusive(True)

        self.scope_all_btn = QPushButton("Tudo")
        self.scope_body_btn = QPushButton("Só miolo")
        self.scope_cover_btn = QPushButton("Só capa")

        for idx, btn in enumerate((self.scope_all_btn, self.scope_body_btn, self.scope_cover_btn)):
            btn.setCheckable(True)
            btn.setObjectName("Segment")
            self.scope_group.addButton(btn, idx)
            scope_box.addWidget(btn)

        self.scope_all_btn.setChecked(True)
        self.scope_group.idClicked.connect(self._on_scope_clicked)
        action_row.addWidget(scope_track)
        action_row.addStretch()

        self.clear_btn = QPushButton("Limpar brancas manuais")
        self.clear_btn.setObjectName("Outline")
        self.clear_btn.clicked.connect(self._clear_manual_blanks)
        action_row.addWidget(self.clear_btn)

        self.calculate_btn = QPushButton("Calcular imposição")
        self.calculate_btn.clicked.connect(self.calculate)
        action_row.addWidget(self.calculate_btn)
        controls_layout.addLayout(action_row)

        main.addWidget(controls)

        # Faixa escura de métricas (SummaryBar)
        summary_bar = QFrame()
        summary_bar.setObjectName("SummaryBar")
        summary_layout = QHBoxLayout(summary_bar)
        summary_layout.setContentsMargins(20, 11, 20, 11)
        summary_layout.setSpacing(16)

        m1_box, self.metric_orig_val = self._make_dark_metric("páginas originais")
        m2_box, self.metric_total_val = self._make_dark_metric("páginas totais")
        m3_box, self.metric_sheets_val = self._make_dark_metric("folhas de miolo")
        m4_box, self.metric_blanks_val = self._make_dark_metric("brancas")

        summary_right = QVBoxLayout()
        summary_right.setContentsMargins(4, 2, 4, 2)
        summary_right.setSpacing(2)
        self.summary_mode_lbl = QLabel("Grampo ao meio · Saída A3")
        self.summary_mode_lbl.setObjectName("SummaryRightTitle")
        self.summary_cover_lbl = QLabel("Capa bloqueada na folha 1")
        self.summary_cover_lbl.setObjectName("SummaryRightSub")
        summary_right.addWidget(self.summary_mode_lbl)
        summary_right.addWidget(self.summary_cover_lbl)

        summary_layout.addLayout(m1_box, 1)
        summary_layout.addWidget(self._make_summary_divider())
        summary_layout.addLayout(m2_box, 1)
        summary_layout.addWidget(self._make_summary_divider())
        summary_layout.addLayout(m3_box, 1)
        summary_layout.addWidget(self._make_summary_divider())
        summary_layout.addLayout(m4_box, 1)
        summary_layout.addWidget(self._make_summary_divider())
        summary_layout.addLayout(summary_right, 1)

        main.addWidget(summary_bar)

        self.warning_banner = QLabel()
        self.warning_banner.setObjectName("WarningBanner")
        self.warning_banner.setWordWrap(True)
        self.warning_banner.setVisible(False)
        main.addWidget(self.warning_banner)

        # Área inferior em 2 cartões redimensionáveis (02 Mapa | 03 Pré-visualização)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Cartão 02: Mapa de imposição
        left_card = QFrame()
        left_card.setObjectName("Card")
        self._apply_card_shadow(left_card)
        left = QVBoxLayout(left_card)
        left.setContentsMargins(18, 14, 18, 14)
        left.setSpacing(8)

        c2_head = QHBoxLayout()
        c2_head.setSpacing(10)
        badge2 = QLabel("02")
        badge2.setObjectName("StepBadge")
        title2 = QLabel("Mapa de imposição")
        title2.setObjectName("CardTitle")
        self.sheets_pill = QLabel("6 folhas")
        self.sheets_pill.setObjectName("TagPill")
        c2_head.addWidget(badge2)
        c2_head.addWidget(title2)
        c2_head.addStretch()
        c2_head.addWidget(self.sheets_pill)
        left.addLayout(c2_head)

        map_sub = QLabel("Frente e verso por folha, na ordem de impressão.")
        map_sub.setObjectName("Muted")
        left.addWidget(map_sub)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Folha", "Cad.", "Frente (E | D)", "Verso (E | D)", "Creep"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.cellClicked.connect(self._on_row_selected)
        self.table.setMinimumWidth(420)

        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        left.addWidget(self.table, 1)

        legend = QLabel("E = esquerda  ·  D = direita")
        legend.setObjectName("Muted")
        left.addWidget(legend)

        # Cartão 03: Pré-visualização
        right_card = QFrame()
        right_card.setObjectName("Card")
        self._apply_card_shadow(right_card)
        right = QVBoxLayout(right_card)
        right.setContentsMargins(18, 14, 18, 14)
        right.setSpacing(10)

        c3_head = QHBoxLayout()
        c3_head.setSpacing(10)
        badge3 = QLabel("03")
        badge3.setObjectName("StepBadge")
        title3 = QLabel("Pré-visualização")
        title3.setObjectName("CardTitle")
        self.paper_pill = QLabel("A3 · 420 × 297 mm")
        self.paper_pill.setObjectName("TagPill")
        c3_head.addWidget(badge3)
        c3_head.addWidget(title3)
        c3_head.addStretch()
        c3_head.addWidget(self.paper_pill)
        right.addLayout(c3_head)

        self.preview = ImpositionPreview()
        right.addWidget(self.preview, 1)

        nav = QHBoxLayout()
        nav.setSpacing(10)
        self.prev_btn = QPushButton("← Anterior")
        self.prev_btn.setObjectName("Outline")
        self.prev_btn.clicked.connect(lambda: self.change_sheet(-1))

        self.sheet_label = QLabel("Folha — / —")
        self.sheet_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sheet_label.setObjectName("Muted")

        self.next_btn = QPushButton("Seguinte →")
        self.next_btn.setObjectName("Outline")
        self.next_btn.clicked.connect(lambda: self.change_sheet(1))

        side_track = QFrame()
        side_track.setObjectName("SegmentedTrack")
        side_box = QHBoxLayout(side_track)
        side_box.setContentsMargins(3, 3, 3, 3)
        side_box.setSpacing(2)

        self.side_group = QButtonGroup(self)
        self.side_group.setExclusive(True)
        self.front_btn = QPushButton("Frente")
        self.front_btn.setObjectName("Segment")
        self.front_btn.setCheckable(True)
        self.front_btn.setChecked(True)
        self.front_btn.clicked.connect(lambda: self.preview.set_side("front"))

        self.back_btn = QPushButton("Verso")
        self.back_btn.setObjectName("Segment")
        self.back_btn.setCheckable(True)
        self.back_btn.clicked.connect(lambda: self.preview.set_side("back"))

        self.side_group.addButton(self.front_btn)
        self.side_group.addButton(self.back_btn)
        side_box.addWidget(self.front_btn)
        side_box.addWidget(self.back_btn)

        nav.addWidget(self.prev_btn)
        nav.addStretch()
        nav.addWidget(self.sheet_label)
        nav.addStretch()
        nav.addWidget(self.next_btn)
        nav.addWidget(side_track)
        right.addLayout(nav)

        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setSizes([470, 760])
        main.addWidget(splitter, 1)

        # Rodapé
        footer_row = QHBoxLayout()
        footer_left = QLabel("BOOKLET PLANNER / IMPOSIÇÃO GRÁFICA")
        footer_left.setObjectName("FooterTag")
        footer_right = QLabel("Faça sempre uma prova física antes da produção.")
        footer_right.setObjectName("Muted")
        footer_row.addWidget(footer_left)
        footer_row.addStretch()
        footer_row.addWidget(footer_right)
        main.addLayout(footer_row)

        self._update_custom_paper_ui()
        self._sync_preview_paper_size()
        self._on_binding_changed()

    def _clear_manual_blanks(self):
        self._debounce.stop()
        self.manual_input.blockSignals(True)
        self.manual_input.clear()
        self.manual_input.blockSignals(False)
        self.calculate()

    def _on_binding_changed(self):
        is_perfect = self.binding_combo.currentIndex() == 1
        self.sig_combo.setEnabled(is_perfect)
        self.spine_input.setEnabled(is_perfect or self.separate_cover_check.isChecked())
        if is_perfect and not self.separate_cover_check.isChecked():
            self.separate_cover_check.blockSignals(True)
            self.separate_cover_check.setChecked(True)
            self.separate_cover_check.blockSignals(False)
        self.cover_lock_check.setEnabled(not is_perfect and not self.separate_cover_check.isChecked())
        self._debounce.start()

    def _on_separate_cover_changed(self):
        sep = self.separate_cover_check.isChecked()
        is_perfect = self.binding_combo.currentIndex() == 1
        self.spine_input.setEnabled(is_perfect or sep)
        self.cover_lock_check.setEnabled(not is_perfect and not sep)
        if not sep and self.scope_group.checkedId() in (1, 2):
            self.scope_all_btn.blockSignals(True)
            self.scope_all_btn.setChecked(True)
            self.scope_all_btn.blockSignals(False)
        self._debounce.start()

    def _on_paper_changed(self):
        self._update_custom_paper_ui()
        self._sync_preview_paper_size()
        self._debounce.start()

    def _on_paper_dimensions_changed(self):
        self._sync_preview_paper_size()
        self._debounce.start()

    def _sync_preview_paper_size(self):
        paper = self.output_paper_combo.currentText()
        if paper == "Personalizado":
            w_mm, h_mm = self.custom_w_input.value(), self.custom_h_input.value()
        else:
            w_mm, h_mm = PAPER_SIZES_MM[paper]
        self.preview.set_paper_size_mm(w_mm, h_mm)
        self.paper_pill.setText(f"{paper} · {w_mm:.0f} × {h_mm:.0f} mm")

    def _on_scope_clicked(self, btn_id: int):
        if btn_id in (1, 2) and not self.separate_cover_check.isChecked():
            self.separate_cover_check.blockSignals(True)
            self.separate_cover_check.setChecked(True)
            self.separate_cover_check.blockSignals(False)
            self.spine_input.setEnabled(True)
            self.cover_lock_check.setEnabled(False)
            self.calculate()
            return
        self._refresh_scope_view()

    def _current_scope(self) -> str:
        cid = self.scope_group.checkedId()
        if cid == 1:
            return "body_only"
        if cid == 2:
            return "cover_only"
        return "all"

    def _update_custom_paper_ui(self):
        is_custom = self.output_paper_combo.currentText() == "Personalizado"
        self.custom_w_input.setEnabled(is_custom)
        self.custom_h_input.setEnabled(is_custom)

    def _paper_display_label(self) -> str:
        paper = self.output_paper_combo.currentText()
        if paper == "Personalizado":
            return f"Personalizado ({self.custom_w_input.value():.0f}×{self.custom_h_input.value():.0f} mm)"
        w_mm, h_mm = PAPER_SIZES_MM[paper]
        return f"{paper} ({w_mm:.0f}×{h_mm:.0f} mm)"

    def _can_export_imposed_pdf(self) -> bool:
        return bool(
            self.pdf_path
            and self.pdf_page_count is not None
            and self.page_count == self.pdf_page_count
        )

    def _update_export_button_state(self, busy: bool = False):
        can_export = not busy and self._can_export_imposed_pdf()
        self.generate_imposed_btn.setEnabled(can_export)
        if not self.pdf_path:
            self.generate_imposed_btn.setToolTip("Carregue um PDF original para habilitar a exportação imposta.")
        elif self.pdf_page_count != self.page_count:
            self.generate_imposed_btn.setToolTip(
                f"O PDF carregado tem {self.pdf_page_count} págs., mas o cálculo está para {self.page_count} págs."
            )
        else:
            self.generate_imposed_btn.setToolTip("Exportar o PDF imposto pronto para impressão.")

    def load_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar PDF original", "", "PDF (*.pdf)"
        )
        if not path:
            return
        try:
            with fitz.open(path) as doc:
                count = len(doc)
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao abrir PDF", str(exc))
            return

        if count < 1:
            QMessageBox.warning(self, "PDF vazio", "O ficheiro PDF não contém páginas.")
            return

        self.pdf_path = path
        self.pdf_page_count = count
        self.pdf_label.setText(f"{Path(path).name} ({count} págs.)")
        self.preview.set_pdf_source(path, force=True)

        self.pages_input.blockSignals(True)
        self.pages_input.setValue(count)
        self.pages_input.blockSignals(False)
        self.calculate()

    def calculate(self):
        self.page_count = self.pages_input.value()
        is_perfect = self.binding_combo.currentIndex() == 1
        mode = BindingMode.PERFECT_BOUND if is_perfect else BindingMode.SADDLE_STITCH
        sig_size = int(self.sig_combo.currentText().split()[0])

        try:
            manual = parse_blank_positions(self.manual_input.text())
            self.data = impose_booklet(
                page_count=self.page_count,
                binding_mode=mode,
                signature_size=sig_size,
                blank_positions=manual or None,
                blank_inside_front_cover=self.blank_inside_front_check.isChecked(),
                blank_inside_back_cover=self.blank_inside_back_check.isChecked(),
                separate_cover=self.separate_cover_check.isChecked(),
                spine_thickness_mm=self.spine_input.value(),
                cover_lock=self.cover_lock_check.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Dados inválidos", str(exc))
            return

        paper_name = self.output_paper_combo.currentText()
        cover_info = self.data.get("cover")
        cover_short = (
            f"Capa separada · lombada {cover_info['spine_mm']:.1f} mm"
            if cover_info
            else ("Capa bloqueada na folha 1" if self.cover_lock_check.isChecked() else "Capa integrada ao miolo")
        )

        self.metric_orig_val.setText(str(self.page_count))
        self.metric_total_val.setText(str(self.data["total_pages"]))
        sheet_total = len(self.data["sheets"])
        self.metric_sheets_val.setText(str(sheet_total))
        self.metric_blanks_val.setText(str(self.data["blank_count"]))

        binding_short = "Grampo ao meio" if not is_perfect else "Lombada quadrada"
        self.summary_mode_lbl.setText(f"{binding_short} · Saída {paper_name}")
        self.summary_cover_lbl.setText(cover_short)

        self.sheets_pill.setText(f"{sheet_total} {'folha' if sheet_total == 1 else 'folhas'}")
        self._sync_preview_paper_size()

        if self.pdf_path and self.pdf_page_count is not None and self.page_count != self.pdf_page_count:
            self.warning_banner.setText(
                f"Aviso: o PDF carregado tem {self.pdf_page_count} páginas, mas a contagem configurada é "
                f"{self.page_count}. Ajuste o número de páginas ou carregue outro PDF para exportar."
            )
            self.warning_banner.setVisible(True)
        else:
            self.warning_banner.setVisible(False)

        self._refresh_scope_view()
        self.export_btn.setEnabled(True)
        self._update_export_button_state()

    def _refresh_scope_view(self):
        if not self.data:
            return
        scope = self._current_scope()
        cover = self.data.get("cover")
        sheets = self.data.get("sheets") or []

        effective_scope = "cover_only" if (scope == "cover_only" and cover) else scope
        self.preview.set_view_scope(effective_scope)

        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        try:
            if effective_scope == "cover_only" and cover:
                if cover.get("inside_front") or cover.get("inside_back"):
                    in_l = page_label(cover.get("inside_front") or "—")
                    in_r = page_label(cover.get("inside_back") or "—")
                    back_col = f"{in_l} | {in_r}"
                else:
                    back_col = "—"
                rows = [
                    (
                        "Capa",
                        "Capa",
                        f"{page_label(cover['back_cover'])} | {page_label(cover['front_cover'])}",
                        back_col,
                        f"{cover.get('spine_mm', 0.0):.2f} mm",
                    )
                ]
            else:
                rows = [
                    (
                        str(sh["sheet"]),
                        f"C{sh.get('signature', 1)}",
                        " | ".join(page_label(x) for x in sh["front"]),
                        " | ".join(page_label(x) for x in sh["back"]),
                        f"{sh.get('creep_mm', 0.0):.2f} mm",
                    )
                    for sh in sheets
                ]

            self.table.setRowCount(len(rows))
            for row, values in enumerate(rows):
                for col, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row, col, item)
            if rows:
                self.table.selectRow(0)
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)

        self.current_sheet = 0
        self.preview.set_data(self.data, 0)
        self._update_nav()

    def _on_row_selected(self, row, _col):
        if not self.data or self._current_scope() == "cover_only":
            return
        sheets = self.data.get("sheets") or []
        if row < 0 or row >= len(sheets):
            return
        self.current_sheet = row
        self.preview.set_data(self.data, self.current_sheet)
        self._update_nav()

    def change_sheet(self, delta):
        if not self.data or self._current_scope() == "cover_only":
            return
        sheets = self.data.get("sheets") or []
        count = len(sheets)
        if count == 0:
            return
        self.current_sheet = max(0, min(count - 1, self.current_sheet + delta))
        self.table.selectRow(self.current_sheet)
        self.preview.set_data(self.data, self.current_sheet)
        self._update_nav()

    def _update_nav(self):
        if not self.data:
            self.sheet_label.setText("Folha — / —")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            return
        if self._current_scope() == "cover_only" and self.data.get("cover"):
            self.sheet_label.setText("Capa")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            return
        count = len(self.data.get("sheets") or [])
        if count == 0:
            self.sheet_label.setText("Folha — / —")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            return
        self.sheet_label.setText(f"Folha {self.current_sheet + 1} / {count}")
        self.prev_btn.setEnabled(self.current_sheet > 0)
        self.next_btn.setEnabled(self.current_sheet < count - 1)

    def _set_busy(self, busy: bool):
        self.load_pdf_btn.setEnabled(not busy)
        self.calculate_btn.setEnabled(not busy)
        self.export_btn.setEnabled(not busy and bool(self.data))
        self._update_export_button_state(busy=busy)

    def export_report_pdf(self):
        if not self.data:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar relatório", "booklet_relatorio.pdf", "PDF (*.pdf)"
        )
        if not path:
            return
        self._set_busy(True)
        paper_name = self.output_paper_combo.currentText()
        paper_desc = self._paper_display_label()
        binding_label = self.binding_combo.currentText()
        task = _ReportExportTask(path, self.data, self.page_count, paper_name, paper_desc, binding_label)
        task.signals.finished.connect(self._on_task_done)
        task.signals.failed.connect(self._on_task_error)
        self.thread_pool.start(task)

    def generate_imposed_pdf(self):
        if not self._can_export_imposed_pdf():
            QMessageBox.information(
                self,
                "PDF incompatível ou em falta",
                "Carregue um PDF original com a mesma contagem de páginas configurada.",
            )
            return

        scope = self._current_scope()
        suffix = {"all": "_imposto", "body_only": "_miolo", "cover_only": "_capa"}[scope]
        default_name = f"{Path(self.pdf_path).stem}{suffix}.pdf"

        out_path, _ = QFileDialog.getSaveFileName(
            self, "Guardar PDF imposto", default_name, "PDF (*.pdf)"
        )
        if not out_path:
            return

        paper_name = self.output_paper_combo.currentText()
        is_perfect = self.binding_combo.currentIndex() == 1
        options = ImposedPdfOptions(
            paper_name=paper_name,
            custom_width_mm=self.custom_w_input.value() if paper_name == "Personalizado" else None,
            custom_height_mm=self.custom_h_input.value() if paper_name == "Personalizado" else None,
            crop_marks=self.crop_marks_check.isChecked(),
            fold_mark=self.crop_marks_check.isChecked(),
            rotate_back_180=self.rotate_back_check.isChecked(),
            apply_creep=not is_perfect,
            export_scope=scope,
        )

        self._set_busy(True)
        task = _ImposedPdfTask(self.pdf_path, out_path, self.data, options)
        task.signals.finished.connect(self._on_task_done)
        task.signals.failed.connect(self._on_task_error)
        self.thread_pool.start(task)

    def _on_task_done(self, path: str):
        self._set_busy(False)
        QMessageBox.information(self, "Concluído", f"Ficheiro guardado em:\n{path}")

    def _on_task_error(self, msg: str):
        self._set_busy(False)
        QMessageBox.critical(self, "Erro", msg)
