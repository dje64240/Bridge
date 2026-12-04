"""Point d'entrée de l'application Bridge Mouvements."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from bridge_tournament.ui import BridgeMainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Bridge Mouvements")
    app.setStyle("Fusion")

    window = BridgeMainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
