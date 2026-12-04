"""Widget visuel représentant une table de bridge (Nord-Sud vs Est-Ouest et étui)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget


class BridgeTableCard(QFrame):
    """Carte graphique représentant une table de bridge avec tapis vert feutre."""

    def __init__(
        self,
        table_number: int,
        ns_name: str,
        ew_name: str,
        board_set_id: int,
        boards_label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("bridgeTableCard")
        self.setMinimumSize(235, 165)
        self.setMaximumWidth(290)
        self.setStyleSheet(
            """
            QFrame#bridgeTableCard {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 10px;
            }
            QFrame#feltSquare {
                background-color: #14532d;
                border: 2px solid #052e16;
                border-radius: 8px;
            }
            QLabel#tableBadge {
                background-color: #ecfdf5;
                color: #065f46;
                border: 1px solid #a7f3d0;
                border-radius: 6px;
                padding: 2px 8px;
                font-weight: 700;
                font-size: 12px;
            }
            QLabel#boardBadge {
                background-color: #fef3c7;
                color: #92400e;
                border: 1px solid #fde68a;
                border-radius: 6px;
                padding: 2px 8px;
                font-weight: 600;
                font-size: 11px;
            }
            QLabel#nsLabel {
                color: #065f46;
                font-weight: 700;
                font-size: 12px;
            }
            QLabel#ewLabel {
                color: #1d4ed8;
                font-weight: 700;
                font-size: 12px;
            }
            QLabel#compassLabel {
                color: #dcfce7;
                font-weight: 700;
                font-size: 11px;
            }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # En-tête : numéro de table + étui
        header = QGridLayout()
        lbl_table = QLabel(f"Table {table_number}")
        lbl_table.setObjectName("tableBadge")
        lbl_board = QLabel(f"Étui {board_set_id} ({boards_label})")
        lbl_board.setObjectName("boardBadge")
        lbl_board.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(lbl_table, 0, 0, Qt.AlignLeft)
        header.addWidget(lbl_board, 0, 1, Qt.AlignRight)
        root.addLayout(header)

        # Nord
        lbl_n = QLabel(f"N : {ns_name}")
        lbl_n.setObjectName("nsLabel")
        lbl_n.setAlignment(Qt.AlignCenter)
        lbl_n.setWordWrap(True)
        root.addWidget(lbl_n)

        # Rangée centrale : Ouest | Tapis Vert | Est
        mid = QGridLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(6)

        lbl_w = QLabel(f"O\n{ew_name}")
        lbl_w.setObjectName("ewLabel")
        lbl_w.setAlignment(Qt.AlignCenter)
        lbl_w.setWordWrap(True)
        lbl_w.setMinimumWidth(56)

        felt = QFrame()
        felt.setObjectName("feltSquare")
        felt.setMinimumSize(78, 56)
        felt_layout = QGridLayout(felt)
        felt_layout.setContentsMargins(4, 2, 4, 2)
        for text, r, c in [("N", 0, 1), ("O", 1, 0), ("♠ ♥ ♦ ♣", 1, 1), ("E", 1, 2), ("S", 2, 1)]:
            lbl = QLabel(text)
            lbl.setObjectName("compassLabel")
            lbl.setAlignment(Qt.AlignCenter)
            felt_layout.addWidget(lbl, r, c)

        lbl_e = QLabel(f"E\n{ew_name}")
        lbl_e.setObjectName("ewLabel")
        lbl_e.setAlignment(Qt.AlignCenter)
        lbl_e.setWordWrap(True)
        lbl_e.setMinimumWidth(56)

        mid.addWidget(lbl_w, 0, 0)
        mid.addWidget(felt, 0, 1)
        mid.addWidget(lbl_e, 0, 2)
        mid.setColumnStretch(0, 1)
        mid.setColumnStretch(1, 0)
        mid.setColumnStretch(2, 1)
        root.addLayout(mid)

        # Sud
        lbl_s = QLabel(f"S : {ns_name}")
        lbl_s.setObjectName("nsLabel")
        lbl_s.setAlignment(Qt.AlignCenter)
        lbl_s.setWordWrap(True)
        root.addWidget(lbl_s)
