import sys
from PySide6.QtWidgets import QApplication
from interface.main_window import MainWindow

def main():
    """Initialize the Qt application and display the main booklet planner window."""
    app = QApplication(sys.argv)
    app.setApplicationName("BOOKLET PLANNER")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
