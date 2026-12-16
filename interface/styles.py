APP_STYLE = """
QWidget {
    background: #f4f7fb;
    color: #0f172a;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.5pt;
}
QMainWindow {
    background: #f4f7fb;
}
QFrame#TopBar {
    background: #ffffff;
    border-bottom: 1px solid #e2e8f0;
}
QFrame#Card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
}
QFrame#SubPanel {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 9px;
}
QFrame#SegmentedTrack {
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    border-radius: 9px;
}
QFrame#SummaryBar {
    background: #0f1f3d;
    border: 1px solid #0f1f3d;
    border-radius: 12px;
}
QFrame#SummaryDivider {
    background: #24385c;
    max-width: 1px;
    min-width: 1px;
    border: 0;
}
QLabel#AppTitle {
    font-size: 16pt;
    font-weight: 700;
    color: #0f172a;
    background: transparent;
}
QLabel#CardTitle {
    font-size: 11.5pt;
    font-weight: 700;
    color: #0f172a;
    background: transparent;
}
QLabel#StepBadge {
    background: #e8f0fe;
    color: #1d4ed8;
    border-radius: 7px;
    font-size: 8.5pt;
    font-weight: 700;
    padding: 3px 7px;
}
QLabel#TagPill {
    background: #f1f5f9;
    color: #475569;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
    font-size: 8.5pt;
    font-weight: 600;
    padding: 3px 9px;
}
QLabel#FieldLabel {
    font-size: 8.5pt;
    font-weight: 600;
    color: #334155;
    background: transparent;
}
QLabel#Muted {
    color: #64748b;
    background: transparent;
}
QLabel#StatusBox {
    background: #f8fafc;
    color: #64748b;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 6px 10px;
}
QLabel#MetricValueDark {
    font-size: 15pt;
    font-weight: 700;
    color: #ffffff;
    background: transparent;
}
QLabel#MetricSubDark {
    font-size: 8.5pt;
    color: #94a3b8;
    background: transparent;
}
QLabel#SummaryRightTitle {
    font-size: 9.5pt;
    font-weight: 700;
    color: #ffffff;
    background: transparent;
}
QLabel#SummaryRightSub {
    font-size: 8.5pt;
    color: #94a3b8;
    background: transparent;
}
QLabel#FooterTag {
    font-size: 8pt;
    font-weight: 600;
    letter-spacing: 0.6px;
    color: #64748b;
    background: transparent;
}
QLabel#WarningBanner {
    background: #fef3c7;
    color: #92400e;
    border: 1px solid #fcd34d;
    border-radius: 9px;
    padding: 8px 12px;
    font-size: 9pt;
}
QPushButton {
    background: #1d4ed8;
    color: #ffffff;
    border: 1px solid #1d4ed8;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background: #1e40af;
    border-color: #1e40af;
}
QPushButton:pressed {
    background: #1e3a8a;
}
QPushButton:disabled {
    background: #cbd5e1;
    border-color: #cbd5e1;
    color: #64748b;
}
QPushButton#DarkPrimary {
    background: #0f1f3d;
    color: #ffffff;
    border: 1px solid #0f1f3d;
    border-radius: 8px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#DarkPrimary:hover {
    background: #1a2f56;
    border-color: #1a2f56;
}
QPushButton#DarkPrimary:disabled {
    background: #cbd5e1;
    border-color: #cbd5e1;
    color: #64748b;
}
QPushButton#Outline {
    background: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 7px 13px;
    font-weight: 600;
}
QPushButton#Outline:hover {
    background: #f8fafc;
    border-color: #94a3b8;
}
QPushButton#Outline:disabled {
    background: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}
QPushButton#Segment {
    background: transparent;
    color: #475569;
    border: 0;
    border-radius: 6px;
    padding: 5px 12px;
    font-weight: 600;
}
QPushButton#Segment:hover {
    color: #0f172a;
}
QPushButton#Segment:checked {
    background: #e0ebff;
    color: #1d4ed8;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    color: #0f172a;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #1d4ed8;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}
QComboBox::drop-down {
    border: 0;
    width: 24px;
}
QCheckBox {
    spacing: 7px;
    color: #1e293b;
    background: transparent;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    background: #1d4ed8;
    border-color: #1d4ed8;
}
QCheckBox:disabled {
    color: #94a3b8;
}
QTableWidget {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    gridline-color: #f1f5f9;
    selection-background-color: #e8f0fe;
    selection-color: #1d4ed8;
    outline: none;
}
QTableWidget::item {
    padding: 6px 4px;
    border-bottom: 1px solid #f1f5f9;
}
QTableWidget::item:selected {
    background: #e8f0fe;
    color: #1d4ed8;
    font-weight: 700;
}
QHeaderView::section {
    background: #f8fafc;
    color: #64748b;
    padding: 8px 6px;
    border: 0;
    border-bottom: 1px solid #e2e8f0;
    font-size: 8.5pt;
    font-weight: 600;
}
QSplitter::handle {
    background: transparent;
    width: 10px;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
