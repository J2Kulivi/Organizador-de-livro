from pathlib import Path
import fitz  # PyMuPDF
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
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
        self.setWindowTitle("BOOKLET PLANNER — Imposição Gráfica")
        self.resize(1240, 860)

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

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(22, 18, 22, 18)
        main.setSpacing(12)

        # Cabeçalho + ações principais
        header = QHBoxLayout()
        titlebox = QVBoxLayout()
        title = QLabel("BOOKLET PLANNER")
        title.setObjectName("Title")
        subtitle = QLabel("Imposição inteligente para revistas grampeadas e coladas (lombada quadrada)")
        subtitle.setObjectName("Muted")
        titlebox.addWidget(title)
        titlebox.addWidget(subtitle)
        header.addLayout(titlebox)
        header.addStretch()

        self.load_pdf_btn = QPushButton("Carregar PDF")
        self.load_pdf_btn.setObjectName("Secondary")
        self.load_pdf_btn.clicked.connect(self.load_pdf)
        header.addWidget(self.load_pdf_btn)

        self.export_btn = QPushButton("Exportar relatório PDF")
        self.export_btn.setObjectName("Secondary")
        self.export_btn.clicked.connect(self.export_report_pdf)
        self.export_btn.setEnabled(False)
        header.addWidget(self.export_btn)

        self.generate_imposed_btn = QPushButton("Gerar PDF Imposto")
        self.generate_imposed_btn.clicked.connect(self.generate_imposed_pdf)
        self.generate_imposed_btn.setEnabled(False)
        header.addWidget(self.generate_imposed_btn)
        main.addLayout(header)

        # Painel de controlos
        controls = QFrame()
        controls.setObjectName("Panel")
        grid = QGridLayout(controls)
        grid.setContentsMargins(16, 14, 16, 14)

        grid.addWidget(QLabel("PDF carregado"), 0, 0)
        self.pdf_label = QLabel("Nenhum PDF selecionado (modo contagem)")
        self.pdf_label.setObjectName("Muted")
        grid.addWidget(self.pdf_label, 1, 0)

        grid.addWidget(QLabel("Número de páginas"), 0, 1)
        self.pages_input = QSpinBox()
        self.pages_input.setRange(1, 10000)
        self.pages_input.setValue(22)
        self.pages_input.valueChanged.connect(lambda _v: self._debounce.start())
        grid.addWidget(self.pages_input, 1, 1)

        grid.addWidget(QLabel("Tipo de encadernação"), 0, 2)
        self.binding_combo = QComboBox()
        self.binding_combo.addItems(["Grampo ao meio", "Lombada quadrada (colada)"])
        self.binding_combo.currentIndexChanged.connect(self._on_binding_changed)
        grid.addWidget(self.binding_combo, 1, 2)

        sig_box = QHBoxLayout()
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

        sig_box.addWidget(self.sig_combo)
        sig_box.addWidget(self.spine_input)
        grid.addWidget(QLabel("Caderno / Lombada"), 0, 3)
        grid.addLayout(sig_box, 1, 3)

        grid.addWidget(QLabel("Formato de papel (saída)"), 2, 0)
        self.output_paper_combo = QComboBox()
        self.output_paper_combo.addItems(list(PAPER_SIZES_MM.keys()) + ["Personalizado"])
        self.output_paper_combo.setCurrentText("A3")
        self.output_paper_combo.currentIndexChanged.connect(self._on_paper_changed)
        grid.addWidget(self.output_paper_combo, 3, 0)

        dim_box = QHBoxLayout()
        self.custom_w_input = QDoubleSpinBox()
        self.custom_w_input.setRange(50.0, 2000.0)
        self.custom_w_input.setSuffix(" mm")
        self.custom_w_input.setPrefix("L: ")
        self.custom_w_input.setValue(420.0)
        self.custom_w_input.valueChanged.connect(lambda _v: self._debounce.start())

        self.custom_h_input = QDoubleSpinBox()
        self.custom_h_input.setRange(50.0, 2000.0)
        self.custom_h_input.setSuffix(" mm")
        self.custom_h_input.setPrefix("A: ")
        self.custom_h_input.setValue(297.0)
        self.custom_h_input.valueChanged.connect(lambda _v: self._debounce.start())

        dim_box.addWidget(self.custom_w_input)
        dim_box.addWidget(self.custom_h_input)
        grid.addWidget(QLabel("Dimensões personalizadas"), 2, 1)
        grid.addLayout(dim_box, 3, 1)

        marks_box = QHBoxLayout()
        self.crop_marks_check = QCheckBox("Marcas de corte")
        self.crop_marks_check.setChecked(True)
        self.rotate_back_check = QCheckBox("Girar verso 180°")
        self.rotate_back_check.stateChanged.connect(
            lambda _s: self.preview.set_rotate_back_180(self.rotate_back_check.isChecked())
        )
        marks_box.addWidget(self.crop_marks_check)
        marks_box.addWidget(self.rotate_back_check)
        grid.addWidget(QLabel("Acabamento"), 2, 2)
        grid.addLayout(marks_box, 3, 2)

        self.calculate_btn = QPushButton("Calcular imposição")
        self.calculate_btn.clicked.connect(self.calculate)
        grid.addWidget(self.calculate_btn, 3, 3)

        cover_opts = QHBoxLayout()
        self.cover_lock_check = QCheckBox("Capa bloqueada (1.ª e última juntas)")
        self.cover_lock_check.setChecked(True)
        self.cover_lock_check.stateChanged.connect(lambda _s: self._debounce.start())

        self.separate_cover_check = QCheckBox("Separar capa do miolo")
        self.separate_cover_check.stateChanged.connect(self._on_separate_cover_changed)

        self.blank_inside_front_check = QCheckBox("Verso capa em branco (pág. 2)")
        self.blank_inside_front_check.stateChanged.connect(lambda _s: self._debounce.start())

        self.blank_inside_back_check = QCheckBox("Verso contracapa em branco")
        self.blank_inside_back_check.stateChanged.connect(lambda _s: self._debounce.start())

        cover_opts.addWidget(self.cover_lock_check)
        cover_opts.addWidget(self.separate_cover_check)
        cover_opts.addWidget(self.blank_inside_front_check)
        cover_opts.addWidget(self.blank_inside_back_check)
        grid.addLayout(cover_opts, 4, 0, 1, 3)

        scope_box = QHBoxLayout()
        self.scope_group = QButtonGroup(self)
        self.scope_group.setExclusive(True)

        self.scope_all_btn = QPushButton("Tudo")
        self.scope_body_btn = QPushButton("Só miolo")
        self.scope_cover_btn = QPushButton("Só capa")

        for idx, btn in enumerate((self.scope_all_btn, self.scope_body_btn, self.scope_cover_btn)):
            btn.setCheckable(True)
            btn.setObjectName("Secondary")
            self.scope_group.addButton(btn, idx)
            scope_box.addWidget(btn)

        self.scope_all_btn.setChecked(True)
        self.scope_group.idClicked.connect(self._on_scope_clicked)
        grid.addLayout(scope_box, 4, 3)

        grid.addWidget(QLabel("Brancas manuais (opcional):"), 5, 0)
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("Ex.: 5,12 — deixar vazio para ajuste automático")
        self.manual_input.textChanged.connect(lambda _t: self._debounce.start())
        grid.addWidget(self.manual_input, 5, 1, 1, 2)

        self.clear_btn = QPushButton("Limpar brancas manuais")
        self.clear_btn.setObjectName("Secondary")
        self.clear_btn.clicked.connect(self._clear_manual_blanks)
        grid.addWidget(self.clear_btn, 5, 3)

        main.addWidget(controls)

        self.summary = QLabel("Carregue um PDF ou introduza o número de páginas e clique em Calcular.")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("background:#e8f1fb; padding:12px; border-radius:8px; color:#173b61;")
        main.addWidget(self.summary)

        body = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("MAPA DE IMPOSIÇÃO"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Folha", "Cad.", "Frente (E | D)", "Verso (E | D)", "Creep"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.cellClicked.connect(self._on_row_selected)
        self.table.setMinimumWidth(540)
        left.addWidget(self.table)
        body.addLayout(left, 5)

        right = QVBoxLayout()
        right.addWidget(QLabel("PRÉ-VISUALIZAÇÃO"))
        self.preview = ImpositionPreview()
        right.addWidget(self.preview, 1)

        nav = QHBoxLayout()
        self.prev_btn = QPushButton("← Anterior")
        self.prev_btn.setObjectName("Secondary")
        self.prev_btn.clicked.connect(lambda: self.change_sheet(-1))
        self.sheet_label = QLabel("Folha — / —")
        self.sheet_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_btn = QPushButton("Seguinte →")
        self.next_btn.setObjectName("Secondary")
        self.next_btn.clicked.connect(lambda: self.change_sheet(1))

        self.front_btn = QPushButton("Frente")
        self.front_btn.setObjectName("Secondary")
        self.front_btn.clicked.connect(lambda: self.preview.set_side("front"))

        self.back_btn = QPushButton("Verso")
        self.back_btn.setObjectName("Secondary")
        self.back_btn.clicked.connect(lambda: self.preview.set_side("back"))

        nav.addWidget(self.prev_btn)
        nav.addWidget(self.sheet_label, 1)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.front_btn)
        nav.addWidget(self.back_btn)
        right.addLayout(nav)
        body.addLayout(right, 6)
        main.addLayout(body, 1)

        footer = QLabel("BOOKLET PLANNER • Imposição gráfica • Faça sempre uma prova física antes da produção.")
        footer.setObjectName("Muted")
        main.addWidget(footer)

        self._update_custom_paper_ui()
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
        self._debounce.start()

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

        paper_desc = self._paper_display_label()
        cover_info = self.data.get("cover")
        cover_txt = (
            f"Capa separada ({page_label(cover_info['back_cover'])} | {page_label(cover_info['front_cover'])}, "
            f"lombada {cover_info['spine_mm']:.1f} mm)"
            if cover_info
            else ("Capa bloqueada na Folha 1" if self.cover_lock_check.isChecked() else "Capa integrada")
        )

        mismatch_warn = ""
        if self.pdf_path and self.pdf_page_count is not None and self.page_count != self.pdf_page_count:
            mismatch_warn = (
                f"<br><span style='color:#b45309;'>Aviso: o PDF carregado tem {self.pdf_page_count} páginas "
                f"(diferente das {self.page_count} páginas configuradas). Ajuste a contagem ou carregue outro PDF para gerar o PDF imposto.</span>"
            )

        self.summary.setText(
            f"<b>{self.page_count}</b> páginas originais • <b>{self.data['total_pages']}</b> páginas totais "
            f"• <b>{len(self.data['sheets'])}</b> folhas de miolo • <b>{self.data['blank_count']}</b> branca(s). "
            f"Modo: <b>{self.binding_combo.currentText()}</b> • {cover_txt} • Saída: <b>{paper_desc}</b>."
            f"{mismatch_warn}"
        )

        self._refresh_scope_view()
        self.export_btn.setEnabled(True)
        self.generate_imposed_btn.setEnabled(self._can_export_imposed_pdf())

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
        self.generate_imposed_btn.setEnabled(not busy and self._can_export_imposed_pdf())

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
