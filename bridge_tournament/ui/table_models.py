"""Modèles Qt (QAbstractTableModel) performants pour l'affichage des tableaux du tournoi."""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QBrush, QColor, QFont

from ..exporters import build_team_roadmap
from ..models import SectionTourSchedule, TournamentSchedule


class RotationTableModel(QAbstractTableModel):
    """Tableau des tables pour un (Séance, Tournoi, Tour) avec indication du mouvement suivant."""

    HEADERS = [
        "Table",
        "Nord-Sud (NS)",
        "Est-Ouest (EO)",
        "Étui",
        "Donnes",
        "Mouvement suivant NS",
        "Mouvement suivant EO",
    ]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, ...]] = []

    def set_rotation(
        self,
        schedule: Optional[TournamentSchedule],
        rot_idx: int,
    ) -> None:
        self.beginResetModel()
        self._rows = []
        if schedule is not None and 0 <= rot_idx < len(schedule.rotations):
            cfg = schedule.config
            rot = schedule.rotations[rot_idx]

            # Trouver la prochaine étape chronologique (même séance tour+1, sinon séance+1 tour 1)
            next_candidates: List[SectionTourSchedule] = []
            if rot.tour < next(
                (s.num_tours for s in schedule.sections if s.session == rot.session and s.tournament == rot.tournament),
                rot.tour,
            ):
                next_candidates = [
                    r
                    for r in schedule.rotations
                    if r.session == rot.session and r.tournament == rot.tournament and r.tour == rot.tour + 1
                ]
            elif rot.session < cfg.num_sessions:
                next_candidates = [
                    r for r in schedule.rotations if r.session == rot.session + 1 and r.tour == 1
                ]

            def next_pos_label(team_id: int) -> str:
                if not next_candidates:
                    if rot.session == cfg.num_sessions:
                        return "Fin du programme"
                    return "—"
                for nr in next_candidates:
                    if team_id in nr.bye_teams:
                        prefix = f"S{nr.session} Tni {nr.tournament} · " if nr.session != rot.session else ""
                        return f"{prefix}Relais"
                    for nt in nr.tables:
                        if nt.ns_team == team_id:
                            prefix = f"S{nr.session} Tni {nr.tournament} · " if nr.tournament != rot.tournament or nr.session != rot.session else ""
                            return f"{prefix}Table {nt.table_number} (NS)"
                        if nt.ew_team == team_id:
                            prefix = f"S{nr.session} Tni {nr.tournament} · " if nr.tournament != rot.tournament or nr.session != rot.session else ""
                            return f"{prefix}Table {nt.table_number} (EO)"
                return "Fin du programme"

            for tbl in rot.tables:
                self._rows.append(
                    (
                        f"Table {tbl.table_number}",
                        cfg.get_team_name(tbl.ns_team),
                        cfg.get_team_name(tbl.ew_team),
                        f"Étui {tbl.board_set_id}",
                        f"Donnes {tbl.boards_label}",
                        next_pos_label(tbl.ns_team),
                        next_pos_label(tbl.ew_team),
                    )
                )
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.DisplayRole:
            return self._rows[r][c]
        if role == Qt.TextAlignmentRole:
            if c in (0, 3, 4):
                return int(Qt.AlignCenter)
            return int(Qt.AlignVCenter | Qt.AlignLeft)
        if role == Qt.FontRole and c == 0:
            font = QFont()
            font.setBold(True)
            return font
        return None


class TeamRoadmapModel(QAbstractTableModel):
    """Feuille de route détaillée d'une équipe (ou de toutes les équipes)."""

    HEADERS_SINGLE = ["Séance", "Tournoi", "Tour", "Table", "Position", "Adversaire", "Étui", "Donnes"]
    HEADERS_ALL = ["Équipe", "Séance", "Tournoi", "Tour", "Table", "Position", "Adversaire", "Étui", "Donnes"]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, ...]] = []
        self._show_all = False

    def set_data(self, schedule: Optional[TournamentSchedule], team_id: int) -> None:
        self.beginResetModel()
        self._rows = []
        self._show_all = (team_id == 0)
        if schedule is not None and schedule.rotations:
            cfg = schedule.config
            team_ids = range(1, cfg.num_teams + 1) if self._show_all else [team_id]
            for tid in team_ids:
                tname = cfg.get_team_name(tid)
                for sess, tourn, tour, table_no, pos, opp, bset, blabel in build_team_roadmap(schedule, tid):
                    tbl_str = f"Table {table_no}" if table_no else "Relais"
                    if self._show_all:
                        self._rows.append(
                            (tname, str(sess), f"Tournoi {tourn}", str(tour), tbl_str, pos, opp, bset, blabel)
                        )
                    else:
                        self._rows.append(
                            (str(sess), f"Tournoi {tourn}", str(tour), tbl_str, pos, opp, bset, blabel)
                        )
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS_ALL if self._show_all else self.HEADERS_SINGLE)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            headers = self.HEADERS_ALL if self._show_all else self.HEADERS_SINGLE
            return headers[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        row = self._rows[r]
        pos_col = 5 if self._show_all else 4
        if role == Qt.DisplayRole:
            return row[c]
        if role == Qt.TextAlignmentRole:
            if (self._show_all and c in (1, 2, 3, 4, 7, 8)) or (not self._show_all and c in (0, 1, 2, 3, 6, 7)):
                return int(Qt.AlignCenter)
            return int(Qt.AlignVCenter | Qt.AlignLeft)
        if role == Qt.ForegroundRole and c == pos_col:
            val = row[c]
            if val == "Nord-Sud":
                return QBrush(QColor("#0f5132"))
            if val == "Est-Ouest":
                return QBrush(QColor("#1d4ed8"))
            return QBrush(QColor("#b45309"))
        if role == Qt.BackgroundRole and row[pos_col].startswith("Relais"):
            return QBrush(QColor("#fef3c7"))
        return None


class MeetingMatrixModel(QAbstractTableModel):
    """Matrice N x N indiquant combien de fois chaque équipe rencontre chaque adversaire."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._schedule: Optional[TournamentSchedule] = None
        self._names: List[str] = []

    def set_schedule(self, schedule: Optional[TournamentSchedule]) -> None:
        self.beginResetModel()
        self._schedule = schedule
        if schedule is not None:
            cfg = schedule.config
            self._names = [cfg.get_team_name(i) for i in range(1, cfg.num_teams + 1)]
        else:
            self._names = []
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._names)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._names)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and 0 <= section < len(self._names):
            return self._names[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid() or self._schedule is None:
            return None
        r, c = index.row(), index.column()
        if r == c:
            if role == Qt.DisplayRole:
                return "—"
            if role == Qt.BackgroundRole:
                return QBrush(QColor("#e5e7eb"))
            if role == Qt.ForegroundRole:
                return QBrush(QColor("#6b7280"))
            if role == Qt.TextAlignmentRole:
                return int(Qt.AlignCenter)
            return None

        count = self._schedule.meeting_matrix[r][c]
        if role == Qt.DisplayRole:
            return str(count)
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignCenter)
        if role == Qt.BackgroundRole:
            if count == 0:
                return QBrush(QColor("#f9fafb"))
            if count == 1:
                return QBrush(QColor("#dcfce7"))
            return QBrush(QColor("#dbeafe"))
        if role == Qt.ForegroundRole:
            if count == 0:
                return QBrush(QColor("#9ca3af"))
            if count == 1:
                return QBrush(QColor("#166534"))
            return QBrush(QColor("#1e40af"))
        if role == Qt.ToolTipRole:
            t1, t2 = self._names[r], self._names[c]
            if count == 0:
                return f"{t1} et {t2} ne se rencontrent pas."
            details = self._schedule.meeting_details.get((r + 1, c + 1), [])
            lines = [f"{t1} vs {t2} ({count} rencontre(s)) :"]
            for sess, tourn, tour, tbl in details[:12]:
                lines.append(f"  • Séance {sess}, Tournoi {tourn}, Tour {tour} (Table {tbl})")
            if len(details) > 12:
                lines.append(f"  … et {len(details) - 12} autre(s)")
            return "\n".join(lines)
        return None


class FullScheduleTableModel(QAbstractTableModel):
    """Tableau complet filtrable de toutes les rencontres."""

    HEADERS = [
        "#",
        "Séance",
        "Tournoi",
        "Tour",
        "Table",
        "Nord-Sud (NS)",
        "Est-Ouest (EO)",
        "Étui",
        "Donnes",
        "Relais",
    ]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._all_rows: List[Tuple[str, ...]] = []
        self._filtered_rows: List[Tuple[str, ...]] = []

    def set_schedule(self, schedule: Optional[TournamentSchedule]) -> None:
        self.beginResetModel()
        self._all_rows = []
        if schedule is not None:
            cfg = schedule.config
            for rot in schedule.rotations:
                bye_lbl = (
                    ", ".join(cfg.get_team_name(tid) for tid in rot.bye_teams)
                    if rot.bye_teams
                    else "—"
                )
                for tbl in rot.tables:
                    self._all_rows.append(
                        (
                            str(rot.global_index),
                            f"Séance {rot.session}",
                            f"Tournoi {rot.tournament}",
                            f"Tour {rot.tour}",
                            f"Table {tbl.table_number}",
                            cfg.get_team_name(tbl.ns_team),
                            cfg.get_team_name(tbl.ew_team),
                            f"Étui {tbl.board_set_id}",
                            tbl.boards_label,
                            bye_lbl,
                        )
                    )
        self._filtered_rows = list(self._all_rows)
        self.endResetModel()

    def apply_filter(self, text: str) -> None:
        self.beginResetModel()
        q = text.strip().lower()
        if not q:
            self._filtered_rows = list(self._all_rows)
        else:
            self._filtered_rows = [
                row for row in self._all_rows if any(q in cell.lower() for cell in row)
            ]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._filtered_rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.DisplayRole:
            return self._filtered_rows[r][c]
        if role == Qt.TextAlignmentRole:
            if c in (0, 1, 2, 3, 4, 7, 8):
                return int(Qt.AlignCenter)
            return int(Qt.AlignVCenter | Qt.AlignLeft)
        return None


class SectionAllocationTableModel(QAbstractTableModel):
    """Tableau de répartition des équipes par séance et tournoi parallèle."""

    HEADERS = ["Séance", "Tournoi", "Nb équipes", "Tables actives", "Tours", "Étuis utilisés", "Équipes affectées"]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, ...]] = []

    def set_schedule(self, schedule: Optional[TournamentSchedule]) -> None:
        self.beginResetModel()
        self._rows = []
        if schedule is not None:
            cfg = schedule.config
            for sec in schedule.sections:
                t_names = ", ".join(cfg.get_team_name(tid) for tid in sec.teams)
                self._rows.append(
                    (
                        f"Séance {sec.session}",
                        f"Tournoi {sec.tournament}",
                        str(len(sec.teams)),
                        str(sec.active_tables),
                        str(sec.num_tours),
                        str(sec.board_sets_used),
                        t_names,
                    )
                )
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.DisplayRole:
            return self._rows[r][c]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | Qt.AlignLeft) if c == 6 else int(Qt.AlignCenter)
        return None


class TeamStatsTableModel(QAbstractTableModel):
    """Tableau récapitulatif des statistiques par équipe."""

    HEADERS = [
        "Équipe",
        "Matchs",
        "Donnes jouées",
        "Adversaires distincts",
        "Nord-Sud",
        "Est-Ouest",
        "Relais",
        "Tournois visités",
        "Répétitions intra-séance",
    ]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, ...]] = []

    def set_schedule(self, schedule: Optional[TournamentSchedule]) -> None:
        self.beginResetModel()
        self._rows = []
        if schedule is not None:
            max_opp = max(0, schedule.config.num_teams - 1)
            for ts in schedule.team_stats:
                opp_lbl = f"{ts.distinct_opponents} / {max_opp}" if max_opp > 0 else "0"
                tournois_lbl = ", ".join(f"T{t}" for t in ts.tournaments_visited) or "—"
                self._rows.append(
                    (
                        ts.team_name,
                        str(ts.matches_played),
                        str(ts.boards_played),
                        opp_lbl,
                        str(ts.ns_count),
                        str(ts.ew_count),
                        str(ts.bye_count),
                        tournois_lbl,
                        str(ts.board_repeats_within_session),
                    )
                )
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.DisplayRole:
            return self._rows[r][c]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | Qt.AlignLeft) if c == 0 else int(Qt.AlignCenter)
        if role == Qt.ForegroundRole and c == 8:
            val = int(self._rows[r][c])
            return QBrush(QColor("#166534") if val == 0 else QColor("#b91c1c"))
        return None


class BoardUsageTableModel(QAbstractTableModel):
    """Tableau d'utilisation des étuis par séance."""

    HEADERS = ["Séance", "Étui", "Donnes", "Passages (Tournoi.Tour @ Table)"]

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: List[Tuple[str, ...]] = []

    def set_schedule(self, schedule: Optional[TournamentSchedule]) -> None:
        self.beginResetModel()
        self._rows = []
        if schedule is not None:
            b_per = schedule.stats.boards_per_table
            for (sess, b_id), entries in schedule.board_set_usage.items():
                b_start = (b_id - 1) * b_per + 1
                b_end = b_id * b_per
                preview = [
                    f"Tni{tourn}.T{tour}@Tbl{tbl}"
                    for tourn, tour, tbl, _, _ in entries[:12]
                ]
                if len(entries) > 12:
                    preview.append(f"… (+{len(entries) - 12})")
                self._rows.append(
                    (
                        f"Séance {sess}",
                        f"Étui {b_id}",
                        f"{b_start}–{b_end}",
                        ", ".join(preview),
                    )
                )
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.DisplayRole:
            return self._rows[r][c]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignCenter) if c in (0, 1, 2) else int(Qt.AlignVCenter | Qt.AlignLeft)
        return None
