"""Fenêtre principale de l'application de gestion de tournois de bridge."""

from __future__ import annotations

import webbrowser
from typing import Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..algorithms import compute_group_sizes, generate_tournament
from ..exporters import export_html_report, export_matrix_csv, export_schedule_csv
from ..models import MovementMode, TournamentConfig, TournamentSchedule
from .bridge_table_widget import BridgeTableCard
from .table_models import (
    BoardUsageTableModel,
    FullScheduleTableModel,
    MeetingMatrixModel,
    RotationTableModel,
    SectionAllocationTableModel,
    TeamRoadmapModel,
    TeamStatsTableModel,
)


class TeamNamesDialog(QDialog):
    """Dialogue permettant de personnaliser les noms des équipes."""

    def __init__(
        self, num_teams: int, current_names: Dict[int, str], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Noms des équipes")
        self.resize(420, 520)
        self._edits: Dict[int, QLineEdit] = {}

        layout = QVBoxLayout(self)
        info = QLabel("Laissez vide pour conserver le nom par défaut (« Équipe N »).")
        info.setStyleSheet("color: #475569;")
        layout.addWidget(info)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        form = QFormLayout(container)
        for tid in range(1, num_teams + 1):
            edit = QLineEdit(current_names.get(tid, ""))
            edit.setPlaceholderText(f"Équipe {tid}")
            self._edits[tid] = edit
            form.addRow(f"Équipe {tid} :", edit)
        scroll.setWidget(container)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        reset_btn = buttons.button(QDialogButtonBox.Reset)
        if reset_btn is not None:
            reset_btn.setText("Réinitialiser")
            reset_btn.clicked.connect(self._reset_all)
        layout.addWidget(buttons)

    def _reset_all(self) -> None:
        for edit in self._edits.values():
            edit.clear()

    def get_names(self) -> Dict[int, str]:
        return {
            tid: edit.text().strip()
            for tid, edit in self._edits.items()
            if edit.text().strip()
        }


class KpiCard(QFrame):
    """Carte d'indicateur clé (KPI)."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("kpiCard")
        self.setStyleSheet(
            """
            QFrame#kpiCard {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
            }
            """
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)

        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("color: #64748b; font-size: 11px; font-weight: 600;")
        self.lbl_value = QLabel("—")
        self.lbl_value.setStyleSheet("color: #0f172a; font-size: 15px; font-weight: 700;")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setStyleSheet("color: #475569; font-size: 11px;")

        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_value)
        lay.addWidget(self.lbl_sub)

    def set_data(self, value: str, subtitle: str = "", accent: str = "#0f172a") -> None:
        self.lbl_value.setText(value)
        self.lbl_value.setStyleSheet(f"color: {accent}; font-size: 15px; font-weight: 700;")
        self.lbl_sub.setText(subtitle)


class BridgeMainWindow(QMainWindow):
    """Interface principale pour la gestion optimisée des tournois de bridge."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Bridge Mouvements — Optimiseur de Tournois")
        self.resize(1420, 880)

        self._schedule: Optional[TournamentSchedule] = None
        self._custom_names: Dict[int, str] = {}
        self._syncing_nav = False

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(160)
        self._debounce_timer.timeout.connect(self.recompute_tournament)

        self._build_styles()
        self._build_ui()
        self._update_preview_labels()
        self.recompute_tournament()

    def _build_styles(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: #f1f5f9;
            }
            QGroupBox {
                font-weight: 700;
                color: #0f5132;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 12px;
                background-color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 6px;
            }
            QPushButton#primaryBtn {
                background-color: #0f5132;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 9px 14px;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton#primaryBtn:hover {
                background-color: #146c43;
            }
            QPushButton#secondaryBtn {
                background-color: #ffffff;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 7px 12px;
                font-weight: 600;
            }
            QPushButton#secondaryBtn:hover {
                background-color: #f8fafc;
                border-color: #94a3b8;
            }
            QTableView {
                background-color: #ffffff;
                alternate-background-color: #f8fafc;
                gridline-color: #e2e8f0;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                selection-background-color: #d1fae5;
                selection-color: #064e3b;
            }
            QHeaderView::section {
                background-color: #0f5132;
                color: #ffffff;
                font-weight: 600;
                padding: 6px;
                border: none;
                border-right: 1px solid #146c43;
            }
            QTabWidget::pane {
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                background-color: #ffffff;
            }
            QTabBar::tab {
                background-color: #e2e8f0;
                color: #334155;
                padding: 8px 14px;
                margin-right: 4px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #0f5132;
                border: 1px solid #cbd5e1;
                border-bottom: none;
            }
            """
        )

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # Panneau gauche : entrées + éléments calculés
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFixedWidth(365)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_panel = QWidget()
        left_lay = QVBoxLayout(left_panel)
        left_lay.setContentsMargins(0, 0, 6, 0)
        left_lay.setSpacing(10)

        title_lbl = QLabel("♠ ♥ Optimiseur de Bridge ♦ ♣")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_lbl.setFont(title_font)
        title_lbl.setStyleSheet("color: #0f5132;")
        subtitle_lbl = QLabel("Rencontres, tournois parallèles et circulation d'étuis")
        subtitle_lbl.setStyleSheet("color: #475569; font-size: 12px;")
        left_lay.addWidget(title_lbl)
        left_lay.addWidget(subtitle_lbl)

        # Groupe 1 : Paramètres en entrée
        grp_inputs = QGroupBox("Données d'entrée")
        in_lay = QVBoxLayout(grp_inputs)
        in_lay.setSpacing(9)

        self.sld_teams, self.spn_teams = self._create_slider_spin(
            in_lay, "Nombre d'équipes (1 à 100)", 1, 100, 64
        )
        self.sld_tournaments, self.spn_tournaments = self._create_slider_spin(
            in_lay, "Nombre de tournois parallèles (1 à 10)", 1, 10, 3
        )
        self.sld_sessions, self.spn_sessions = self._create_slider_spin(
            in_lay, "Nombre de séances (1 à 10)", 1, 10, 3
        )
        self.sld_target_boards, self.spn_target_boards = self._create_slider_spin(
            in_lay, "Donnes totales par équipe (10 à 120)", 10, 120, 60
        )
        self.sld_avail_boards, self.spn_avail_boards = self._create_slider_spin(
            in_lay, "Donnes disponibles / paquets (24 à 40)", 24, 40, 36
        )

        lbl_mov = QLabel("Mouvement interne par tournoi")
        lbl_mov.setStyleSheet("font-weight: 600; color: #1e293b;")
        self.cmb_movement = QComboBox()
        for mode in MovementMode:
            self.cmb_movement.addItem(mode.label, mode)
        in_lay.addWidget(lbl_mov)
        in_lay.addWidget(self.cmb_movement)

        left_lay.addWidget(grp_inputs)

        # Groupe 2 : Paramètres calculés par le logiciel (lecture seule)
        grp_calc = QGroupBox("Paramètres calculés (automatique)")
        calc_lay = QVBoxLayout(grp_calc)
        calc_lay.setSpacing(6)

        self.calc_box = QFrame()
        self.calc_box.setStyleSheet(
            "background-color: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 6px;"
        )
        cbox_lay = QFormLayout(self.calc_box)
        cbox_lay.setContentsMargins(10, 8, 10, 8)
        cbox_lay.setSpacing(6)

        self.lbl_calc_tables = QLabel("—")
        self.lbl_calc_tables.setStyleSheet("color: #065f46; font-weight: 700;")
        self.lbl_calc_groups = QLabel("—")
        self.lbl_calc_groups.setStyleSheet("color: #065f46; font-weight: 700;")
        self.lbl_calc_groups.setWordWrap(True)
        self.lbl_calc_boards_per_table = QLabel("—")
        self.lbl_calc_boards_per_table.setStyleSheet("color: #065f46; font-weight: 700;")
        self.lbl_calc_tours = QLabel("—")
        self.lbl_calc_tours.setStyleSheet("color: #065f46; font-weight: 700;")
        self.lbl_calc_tours.setWordWrap(True)

        cbox_lay.addRow("Nombre de tables :", self.lbl_calc_tables)
        cbox_lay.addRow("Répartition / tournoi :", self.lbl_calc_groups)
        cbox_lay.addRow("Donnes / table :", self.lbl_calc_boards_per_table)
        cbox_lay.addRow("Nombre de tours :", self.lbl_calc_tours)

        calc_lay.addWidget(self.calc_box)
        left_lay.addWidget(grp_calc)

        # Groupe 3 : Actions & Exports
        grp_actions = QGroupBox("Actions & Exports")
        act_lay = QVBoxLayout(grp_actions)
        act_lay.setSpacing(8)

        self.btn_generate = QPushButton("Optimiser / Recalculer")
        self.btn_generate.setObjectName("primaryBtn")
        self.btn_generate.clicked.connect(self.recompute_tournament)
        act_lay.addWidget(self.btn_generate)

        self.btn_rename = QPushButton("Personnaliser les noms d'équipes…")
        self.btn_rename.setObjectName("secondaryBtn")
        self.btn_rename.clicked.connect(self._open_rename_dialog)
        act_lay.addWidget(self.btn_rename)

        self.btn_export_csv = QPushButton("Exporter calendrier (CSV)…")
        self.btn_export_csv.setObjectName("secondaryBtn")
        self.btn_export_csv.clicked.connect(self._export_schedule_csv)
        act_lay.addWidget(self.btn_export_csv)

        self.btn_export_matrix = QPushButton("Exporter matrice des rencontres (CSV)…")
        self.btn_export_matrix.setObjectName("secondaryBtn")
        self.btn_export_matrix.clicked.connect(self._export_matrix_csv)
        act_lay.addWidget(self.btn_export_matrix)

        self.btn_export_html = QPushButton("Feuilles de route imprimables (HTML)…")
        self.btn_export_html.setObjectName("secondaryBtn")
        self.btn_export_html.clicked.connect(self._export_html)
        act_lay.addWidget(self.btn_export_html)

        left_lay.addWidget(grp_actions)
        left_lay.addStretch(1)

        left_scroll.setWidget(left_panel)
        main_layout.addWidget(left_scroll)

        # Panneau droit : KPI + alertes + onglets
        right_panel = QWidget()
        right_lay = QVBoxLayout(right_panel)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(10)

        kpi_lay = QHBoxLayout()
        kpi_lay.setSpacing(8)
        self.kpi_tables = KpiCard("Tables & Tournois")
        self.kpi_computed = KpiCard("Calculé : Donnes/table & Tours")
        self.kpi_opponents = KpiCard("Adversaires distincts / équipe")
        self.kpi_boards = KpiCard("Donnes jouées / équipe")
        self.kpi_etuis = KpiCard("Étuis / série & Répétitions")
        for kpi in (
            self.kpi_tables,
            self.kpi_computed,
            self.kpi_opponents,
            self.kpi_boards,
            self.kpi_etuis,
        ):
            kpi_lay.addWidget(kpi)
        right_lay.addLayout(kpi_lay)

        self.lbl_notes = QLabel("")
        self.lbl_notes.setWordWrap(True)
        self.lbl_notes.setStyleSheet(
            "background-color: #fffbeb; color: #92400e; border: 1px solid #fde68a; "
            "border-radius: 6px; padding: 6px 10px; font-size: 12px;"
        )
        self.lbl_notes.hide()
        right_lay.addWidget(self.lbl_notes)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tables_tab(), "1. Plan des Tables")
        self.tabs.addTab(self._build_team_roadmap_tab(), "2. Mouvement des Équipes")
        self.tabs.addTab(self._build_matrix_tab(), "3. Matrice des Rencontres")
        self.tabs.addTab(self._build_full_tab(), "4. Calendrier, Répartition & Bilan")
        right_lay.addWidget(self.tabs, 1)

        main_layout.addWidget(right_panel, 1)

        for sld in (
            self.sld_teams,
            self.sld_tournaments,
            self.sld_sessions,
            self.sld_target_boards,
            self.sld_avail_boards,
        ):
            sld.valueChanged.connect(self._on_param_changed)
        self.cmb_movement.currentIndexChanged.connect(self._on_param_changed)

    def _create_slider_spin(
        self, parent_layout: QVBoxLayout, label: str, minimum: int, maximum: int, default: int
    ) -> tuple[QSlider, QSpinBox]:
        row_top = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setStyleSheet("font-weight: 600; color: #1e293b;")
        spn = QSpinBox()
        spn.setRange(minimum, maximum)
        spn.setValue(default)
        spn.setMinimumWidth(68)
        row_top.addWidget(lbl, 1)
        row_top.addWidget(spn)

        sld = QSlider(Qt.Horizontal)
        sld.setRange(minimum, maximum)
        sld.setValue(default)

        sld.valueChanged.connect(spn.setValue)
        spn.valueChanged.connect(sld.setValue)

        parent_layout.addLayout(row_top)
        parent_layout.addWidget(sld)
        return sld, spn

    def _build_tables_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(6)

        self.btn_prev_rot = QPushButton("◀ Préc.")
        self.btn_prev_rot.setObjectName("secondaryBtn")
        self.btn_prev_rot.clicked.connect(self._prev_rotation)

        self.cmb_session_nav = QComboBox()
        self.cmb_session_nav.currentIndexChanged.connect(self._on_nav_combo)

        self.cmb_tournament_nav = QComboBox()
        self.cmb_tournament_nav.currentIndexChanged.connect(self._on_nav_combo)

        self.cmb_tour_nav = QComboBox()
        self.cmb_tour_nav.currentIndexChanged.connect(self._on_nav_combo)

        self.sld_rot_nav = QSlider(Qt.Horizontal)
        self.sld_rot_nav.setMinimum(0)
        self.sld_rot_nav.valueChanged.connect(self._on_rot_slider)

        self.lbl_rot_indicator = QLabel("—")
        self.lbl_rot_indicator.setStyleSheet("font-weight: 700; color: #0f5132;")

        self.btn_next_rot = QPushButton("Suiv. ▶")
        self.btn_next_rot.setObjectName("secondaryBtn")
        self.btn_next_rot.clicked.connect(self._next_rotation)

        nav.addWidget(self.btn_prev_rot)
        nav.addWidget(QLabel("Séance :"))
        nav.addWidget(self.cmb_session_nav)
        nav.addWidget(QLabel("Tournoi :"))
        nav.addWidget(self.cmb_tournament_nav)
        nav.addWidget(QLabel("Tour :"))
        nav.addWidget(self.cmb_tour_nav)
        nav.addWidget(self.sld_rot_nav, 1)
        nav.addWidget(self.lbl_rot_indicator)
        nav.addWidget(self.btn_next_rot)
        lay.addLayout(nav)

        self.lbl_section_teams = QLabel("")
        self.lbl_section_teams.setWordWrap(True)
        self.lbl_section_teams.setStyleSheet(
            "background-color: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; "
            "border-radius: 6px; padding: 5px 10px; font-size: 12px;"
        )
        lay.addWidget(self.lbl_section_teams)

        self.lbl_bye_banner = QLabel("")
        self.lbl_bye_banner.setWordWrap(True)
        self.lbl_bye_banner.setStyleSheet(
            "background-color: #fef3c7; color: #92400e; border: 1px solid #fde68a; "
            "border-radius: 6px; padding: 6px 10px; font-weight: 600;"
        )
        self.lbl_bye_banner.hide()
        lay.addWidget(self.lbl_bye_banner)

        splitter = QSplitter(Qt.Vertical)

        self.cards_scroll = QScrollArea()
        self.cards_scroll.setWidgetResizable(True)
        self.cards_scroll.setStyleSheet(
            "QScrollArea { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; }"
        )
        self.cards_container = QWidget()
        self.cards_grid = QGridLayout(self.cards_container)
        self.cards_grid.setContentsMargins(10, 10, 10, 10)
        self.cards_grid.setSpacing(10)
        self.cards_scroll.setWidget(self.cards_container)
        splitter.addWidget(self.cards_scroll)

        self.rotation_model = RotationTableModel(self)
        self.tbl_rotation = QTableView()
        self.tbl_rotation.setModel(self.rotation_model)
        self.tbl_rotation.setAlternatingRowColors(True)
        self.tbl_rotation.verticalHeader().setVisible(False)
        self.tbl_rotation.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        splitter.addWidget(self.tbl_rotation)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        lay.addWidget(splitter, 1)
        return tab

    def _build_team_roadmap_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.addWidget(QLabel("Afficher le mouvement de :"))
        self.cmb_team_filter = QComboBox()
        self.cmb_team_filter.setMinimumWidth(220)
        self.cmb_team_filter.currentIndexChanged.connect(self._refresh_team_roadmap)
        top.addWidget(self.cmb_team_filter)

        self.lbl_team_summary = QLabel("")
        self.lbl_team_summary.setStyleSheet("color: #0f5132; font-weight: 600;")
        top.addWidget(self.lbl_team_summary, 1)
        lay.addLayout(top)

        self.roadmap_model = TeamRoadmapModel(self)
        self.tbl_roadmap = QTableView()
        self.tbl_roadmap.setModel(self.roadmap_model)
        self.tbl_roadmap.setAlternatingRowColors(True)
        self.tbl_roadmap.verticalHeader().setVisible(False)
        self.tbl_roadmap.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.tbl_roadmap, 1)
        return tab

    def _build_matrix_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        legend = QLabel(
            "Chaque cellule (ligne, colonne) indique le nombre de rencontres entre deux équipes sur l'ensemble des séances. "
            "Vert = 1 rencontre · Bleu = plusieurs rencontres · Gris = aucune rencontre. "
            "Survolez une cellule pour voir la séance, le tournoi, le tour et la table."
        )
        legend.setWordWrap(True)
        legend.setStyleSheet("color: #475569; font-size: 12px;")
        lay.addWidget(legend)

        self.matrix_model = MeetingMatrixModel(self)
        self.tbl_matrix = QTableView()
        self.tbl_matrix.setModel(self.matrix_model)
        self.tbl_matrix.horizontalHeader().setDefaultSectionSize(44)
        self.tbl_matrix.verticalHeader().setDefaultSectionSize(28)
        lay.addWidget(self.tbl_matrix, 1)
        return tab

    def _build_full_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        sub_tabs = QTabWidget()

        # Sous-onglet 1 : Calendrier complet
        w_cal = QWidget()
        cal_lay = QVBoxLayout(w_cal)
        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("Filtrer :"))
        self.txt_filter = QLineEdit()
        self.txt_filter.setPlaceholderText("Rechercher une équipe, une table, un étui, une séance…")
        self.txt_filter.textChanged.connect(self._on_filter_changed)
        search_row.addWidget(self.txt_filter, 1)
        cal_lay.addLayout(search_row)

        self.full_model = FullScheduleTableModel(self)
        self.tbl_full = QTableView()
        self.tbl_full.setModel(self.full_model)
        self.tbl_full.setAlternatingRowColors(True)
        self.tbl_full.verticalHeader().setVisible(False)
        self.tbl_full.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        cal_lay.addWidget(self.tbl_full, 1)
        sub_tabs.addTab(w_cal, "Calendrier complet")

        # Sous-onglet 2 : Répartition par séance & tournoi
        w_sec = QWidget()
        sec_lay = QVBoxLayout(w_sec)
        self.section_model = SectionAllocationTableModel(self)
        self.tbl_sections = QTableView()
        self.tbl_sections.setModel(self.section_model)
        self.tbl_sections.setAlternatingRowColors(True)
        self.tbl_sections.verticalHeader().setVisible(False)
        self.tbl_sections.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl_sections.horizontalHeader().setStretchLastSection(True)
        sec_lay.addWidget(self.tbl_sections, 1)
        sub_tabs.addTab(w_sec, "Répartition par séance & tournoi")

        # Sous-onglet 3 : Bilan par équipe
        w_stats = QWidget()
        st_lay = QVBoxLayout(w_stats)
        self.team_stats_model = TeamStatsTableModel(self)
        self.tbl_team_stats = QTableView()
        self.tbl_team_stats.setModel(self.team_stats_model)
        self.tbl_team_stats.setAlternatingRowColors(True)
        self.tbl_team_stats.verticalHeader().setVisible(False)
        self.tbl_team_stats.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        st_lay.addWidget(self.tbl_team_stats, 1)
        sub_tabs.addTab(w_stats, "Bilan par équipe")

        # Sous-onglet 4 : Utilisation des étuis
        w_boards = QWidget()
        bd_lay = QVBoxLayout(w_boards)
        self.board_usage_model = BoardUsageTableModel(self)
        self.tbl_board_usage = QTableView()
        self.tbl_board_usage.setModel(self.board_usage_model)
        self.tbl_board_usage.setAlternatingRowColors(True)
        self.tbl_board_usage.verticalHeader().setVisible(False)
        self.tbl_board_usage.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl_board_usage.horizontalHeader().setStretchLastSection(True)
        bd_lay.addWidget(self.tbl_board_usage, 1)
        sub_tabs.addTab(w_boards, "Circulation des étuis")

        lay.addWidget(sub_tabs, 1)
        return tab

    def _current_config(self) -> TournamentConfig:
        n = self.spn_teams.value()
        names = tuple(self._custom_names.get(i, "") for i in range(1, n + 1))
        return TournamentConfig(
            num_teams=n,
            num_tournaments=self.spn_tournaments.value(),
            num_sessions=self.spn_sessions.value(),
            target_boards_per_team=self.spn_target_boards.value(),
            available_boards=self.spn_avail_boards.value(),
            movement_mode=self.cmb_movement.currentData(),
            team_names=names,
        )

    def _update_preview_labels(self) -> None:
        n = self.spn_teams.value()
        k = self.spn_tournaments.value()
        active = n // 2
        exact = n / 2.0
        if n < 2:
            self.lbl_calc_tables.setText("0 (min. 2 équipes)")
            self.lbl_calc_groups.setText("—")
        else:
            if n % 2 == 0:
                self.lbl_calc_tables.setText(f"{active} ({n} / 2)")
            else:
                self.lbl_calc_tables.setText(f"{exact:.1f} ({active} actives + 1 relais)")
            gs = compute_group_sizes(n, k)
            self.lbl_calc_groups.setText(
                f"{len(gs)} tournoi(s) : " + " / ".join(f"{sz} éq." for sz in gs)
            )

    def _on_param_changed(self) -> None:
        self._update_preview_labels()
        self._debounce_timer.start()

    def recompute_tournament(self) -> None:
        self._debounce_timer.stop()
        cfg = self._current_config()
        is_heavy = (cfg.num_teams * cfg.num_sessions) >= 400
        if is_heavy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            schedule = generate_tournament(cfg)
            self._schedule = schedule
            st = schedule.stats

            # Mise à jour des champs calculés (lecture seule)
            if cfg.num_teams < 2:
                self.lbl_calc_tables.setText("0 (min. 2 équipes)")
                self.lbl_calc_groups.setText("—")
                self.lbl_calc_boards_per_table.setText("—")
                self.lbl_calc_tours.setText("0 tour")
            else:
                if cfg.has_global_bye:
                    self.lbl_calc_tables.setText(
                        f"{cfg.exact_tables_total:.1f} ({st.total_active_tables} actives + relais)"
                    )
                else:
                    self.lbl_calc_tables.setText(f"{st.total_active_tables} ({cfg.num_teams} / 2)")
                self.lbl_calc_groups.setText(
                    f"{st.effective_tournaments} : "
                    + " / ".join(f"{sz} éq. ({sz // 2} tbl)" for sz in st.group_sizes)
                )
                self.lbl_calc_boards_per_table.setText(f"{st.boards_per_table} donnes / table")
                tours_unique = set(st.tours_per_session)
                if len(tours_unique) == 1:
                    self.lbl_calc_tours.setText(
                        f"{st.tours_per_session[0]} tours / séance (total {st.total_tours_per_team})"
                    )
                else:
                    detail = " + ".join(str(x) for x in st.tours_per_session)
                    self.lbl_calc_tours.setText(
                        f"{detail} = {st.total_tours_per_team} tours"
                    )

            # KPI
            if cfg.num_teams < 2:
                self.kpi_tables.set_data("0", "Min. 2 équipes", "#b45309")
            else:
                self.kpi_tables.set_data(
                    f"{st.total_active_tables} tables · {st.effective_tournaments} tni",
                    "Équipes/tni : " + ", ".join(str(sz) for sz in st.group_sizes),
                    "#0f5132",
                )

            self.kpi_computed.set_data(
                f"{st.boards_per_table} donnes/tbl · {st.total_tours_per_team} tours",
                "Par séance : " + ", ".join(str(x) for x in st.tours_per_session),
                "#0f5132",
            )

            if st.min_distinct_opponents == st.max_distinct_opponents:
                opp_str = f"{st.min_distinct_opponents} / {cfg.num_teams - 1}"
            else:
                opp_str = f"{st.min_distinct_opponents}–{st.max_distinct_opponents} / {max(0, cfg.num_teams - 1)}"
            self.kpi_opponents.set_data(
                opp_str,
                f"Moy. {st.avg_distinct_opponents:.1f} · Rencontres {st.min_pair_meetings}–{st.max_pair_meetings}",
                "#0f5132" if st.min_distinct_opponents >= st.theoretical_max_opponents else "#1d4ed8",
            )

            if st.min_boards_played == st.max_boards_played:
                brd_str = f"{st.min_boards_played} / {cfg.target_boards_per_team}"
            else:
                brd_str = f"{st.min_boards_played}–{st.max_boards_played} / {cfg.target_boards_per_team}"
            self.kpi_boards.set_data(
                brd_str,
                f"Moyenne : {st.avg_boards_played:.1f} donnes",
                "#0f5132" if st.min_boards_played >= cfg.target_boards_per_team else "#1d4ed8",
            )

            rep_color = "#0f5132" if st.total_board_repeats_within_session == 0 else "#b91c1c"
            self.kpi_etuis.set_data(
                f"{st.max_board_sets_used_in_series} / {st.available_board_sets_per_series} étuis",
                f"{cfg.available_boards} paquets/série · Répétitions : {st.total_board_repeats_within_session}",
                rep_color,
            )

            if st.notes:
                self.lbl_notes.setText("ℹ " + "  |  ".join(st.notes))
                self.lbl_notes.show()
            else:
                self.lbl_notes.hide()

            # Navigation combos
            self._syncing_nav = True
            self.cmb_session_nav.clear()
            for s in range(1, cfg.num_sessions + 1):
                self.cmb_session_nav.addItem(f"Séance {s}", s)
            self.cmb_tournament_nav.clear()
            for tn in range(1, max(1, st.effective_tournaments) + 1):
                self.cmb_tournament_nav.addItem(f"Tournoi {tn}", tn)
            self._populate_tour_combo_for(1)

            max_rot = max(0, len(schedule.rotations) - 1)
            self.sld_rot_nav.setRange(0, max_rot)
            self.sld_rot_nav.setValue(0)
            self._syncing_nav = False

            # Filtre équipe
            prev_team = self.cmb_team_filter.currentData()
            self.cmb_team_filter.blockSignals(True)
            self.cmb_team_filter.clear()
            self.cmb_team_filter.addItem("Toutes les équipes", 0)
            for tid in range(1, cfg.num_teams + 1):
                self.cmb_team_filter.addItem(cfg.get_team_name(tid), tid)
            if prev_team is not None and 0 <= prev_team <= cfg.num_teams:
                if prev_team == 0 and (cfg.num_teams * st.total_tours_per_team) > 8000 and cfg.num_teams >= 1:
                    self.cmb_team_filter.setCurrentIndex(1)
                else:
                    idx = self.cmb_team_filter.findData(prev_team)
                    if idx >= 0:
                        self.cmb_team_filter.setCurrentIndex(idx)
            elif (cfg.num_teams * st.total_tours_per_team) > 8000 and cfg.num_teams >= 1:
                self.cmb_team_filter.setCurrentIndex(1)
            self.cmb_team_filter.blockSignals(False)

            self.matrix_model.set_schedule(schedule)
            self.full_model.set_schedule(schedule)
            self.full_model.apply_filter(self.txt_filter.text())
            self.section_model.set_schedule(schedule)
            self.team_stats_model.set_schedule(schedule)
            self.board_usage_model.set_schedule(schedule)

            self._display_rotation(0)
            self._refresh_team_roadmap()
        finally:
            if is_heavy:
                QApplication.restoreOverrideCursor()

    def _populate_tour_combo_for(self, session: int) -> None:
        self.cmb_tour_nav.clear()
        if self._schedule is None:
            return
        tours_cnt = 0
        if 1 <= session <= len(self._schedule.stats.tours_per_session):
            tours_cnt = self._schedule.stats.tours_per_session[session - 1]
        for t in range(1, max(1, tours_cnt) + 1):
            self.cmb_tour_nav.addItem(f"Tour {t}", t)

    def _display_rotation(self, rot_idx: int) -> None:
        if self._schedule is None or not self._schedule.rotations:
            self.rotation_model.set_rotation(None, 0)
            self._clear_cards()
            self.lbl_section_teams.setText("Aucune table active.")
            self.lbl_bye_banner.hide()
            self.lbl_rot_indicator.setText("—")
            self.btn_prev_rot.setEnabled(False)
            self.btn_next_rot.setEnabled(False)
            return

        total = len(self._schedule.rotations)
        rot_idx = max(0, min(rot_idx, total - 1))
        rot = self._schedule.rotations[rot_idx]
        cfg = self._schedule.config

        self._syncing_nav = True
        self.sld_rot_nav.setValue(rot_idx)
        self.cmb_session_nav.setCurrentIndex(rot.session - 1)
        self._populate_tour_combo_for(rot.session)
        self.cmb_tournament_nav.setCurrentIndex(rot.tournament - 1)
        self.cmb_tour_nav.setCurrentIndex(rot.tour - 1)
        self._syncing_nav = False

        self.lbl_rot_indicator.setText(
            f"S{rot.session} · Tni {rot.tournament} · T{rot.tour} ({rot.global_index}/{total})"
        )
        self.btn_prev_rot.setEnabled(rot_idx > 0)
        self.btn_next_rot.setEnabled(rot_idx < total - 1)

        sec = next(
            (s for s in self._schedule.sections if s.session == rot.session and s.tournament == rot.tournament),
            None,
        )
        if sec is not None:
            names = ", ".join(cfg.get_team_name(tid) for tid in sec.teams)
            self.lbl_section_teams.setText(
                f"Séance {rot.session} — Tournoi {rot.tournament} ({len(sec.teams)} équipes, {sec.active_tables} tables) : {names}"
            )

        if rot.bye_teams:
            bye_names = ", ".join(cfg.get_team_name(tid) for tid in rot.bye_teams)
            self.lbl_bye_banner.setText(f"⏸ Équipe(s) en Relais pour ce tour : {bye_names}")
            self.lbl_bye_banner.show()
        else:
            self.lbl_bye_banner.hide()

        self.rotation_model.set_rotation(self._schedule, rot_idx)
        self._rebuild_cards(rot_idx)

    def _clear_cards(self) -> None:
        while self.cards_grid.count():
            item = self.cards_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _rebuild_cards(self, rot_idx: int) -> None:
        self._clear_cards()
        if self._schedule is None:
            return
        cfg = self._schedule.config
        rot = self._schedule.rotations[rot_idx]

        cols = 3 if len(rot.tables) <= 12 else 4
        for idx, tbl in enumerate(rot.tables):
            card = BridgeTableCard(
                table_number=tbl.table_number,
                ns_name=cfg.get_team_name(tbl.ns_team),
                ew_name=cfg.get_team_name(tbl.ew_team),
                board_set_id=tbl.board_set_id,
                boards_label=tbl.boards_label,
                parent=self.cards_container,
            )
            self.cards_grid.addWidget(card, idx // cols, idx % cols)

    def _on_nav_combo(self) -> None:
        if self._syncing_nav or self._schedule is None or not self._schedule.rotations:
            return
        sess = self.cmb_session_nav.currentData() or 1
        tourn = self.cmb_tournament_nav.currentData() or 1
        tour = self.cmb_tour_nav.currentData() or 1
        # Si on change de séance et que le tour dépasse le max de cette séance, ramener au dernier tour valide
        max_t = self._schedule.stats.tours_per_session[sess - 1]
        if tour > max_t:
            tour = max(1, max_t)
        target_idx = next(
            (
                i
                for i, r in enumerate(self._schedule.rotations)
                if r.session == sess and r.tournament == tourn and r.tour == tour
            ),
            0,
        )
        self._display_rotation(target_idx)

    def _on_rot_slider(self, value: int) -> None:
        if self._syncing_nav:
            return
        self._display_rotation(value)

    def _prev_rotation(self) -> None:
        self._display_rotation(self.sld_rot_nav.value() - 1)

    def _next_rotation(self) -> None:
        self._display_rotation(self.sld_rot_nav.value() + 1)

    def _refresh_team_roadmap(self) -> None:
        if self._schedule is None:
            return
        team_id = self.cmb_team_filter.currentData()
        if team_id is None:
            team_id = 0
        self.roadmap_model.set_data(self._schedule, team_id)

        if team_id == 0:
            st = self._schedule.stats
            self.lbl_team_summary.setText(
                f"Vue globale — {self._schedule.config.num_teams} équipes · "
                f"{st.min_distinct_opponents}–{st.max_distinct_opponents} adversaires distincts"
            )
        else:
            ts = self._schedule.team_stats[team_id - 1]
            max_opp = max(0, self._schedule.config.num_teams - 1)
            self.lbl_team_summary.setText(
                f"{ts.team_name} : {ts.distinct_opponents}/{max_opp} adversaires distincts · "
                f"{ts.boards_played} donnes · NS {ts.ns_count} / EO {ts.ew_count}"
                + (f" / Relais {ts.bye_count}" if ts.bye_count else "")
            )

    def _on_filter_changed(self, text: str) -> None:
        self.full_model.apply_filter(text)

    def _open_rename_dialog(self) -> None:
        dlg = TeamNamesDialog(self.spn_teams.value(), self._custom_names, self)
        if dlg.exec() == QDialog.Accepted:
            new_names = dlg.get_names()
            self._custom_names.update(new_names)
            for tid in range(1, self.spn_teams.value() + 1):
                if tid not in new_names:
                    self._custom_names.pop(tid, None)
            self.recompute_tournament()

    def _export_schedule_csv(self) -> None:
        if self._schedule is None or not self._schedule.rotations:
            QMessageBox.information(self, "Export", "Aucune rencontre à exporter.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter le calendrier en CSV", "calendrier_bridge.csv", "Fichiers CSV (*.csv)"
        )
        if path:
            export_schedule_csv(self._schedule, path)
            QMessageBox.information(self, "Export réussi", f"Calendrier enregistré dans :\n{path}")

    def _export_matrix_csv(self) -> None:
        if self._schedule is None or not self._schedule.rotations:
            QMessageBox.information(self, "Export", "Aucune matrice à exporter.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter la matrice en CSV", "matrice_rencontres.csv", "Fichiers CSV (*.csv)"
        )
        if path:
            export_matrix_csv(self._schedule, path)
            QMessageBox.information(self, "Export réussi", f"Matrice enregistrée dans :\n{path}")

    def _export_html(self) -> None:
        if self._schedule is None or not self._schedule.rotations:
            QMessageBox.information(self, "Export", "Aucun tournoi à exporter.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exporter les feuilles de route imprimables",
            "feuilles_de_route_bridge.html",
            "Pages HTML (*.html)",
        )
        if path:
            export_html_report(self._schedule, path)
            res = QMessageBox.question(
                self,
                "Export HTML réussi",
                f"Rapport enregistré dans :\n{path}\n\nVoulez-vous l'ouvrir dans le navigateur ?",
            )
            if res == QMessageBox.Yes:
                webbrowser.open(f"file:///{path}")
