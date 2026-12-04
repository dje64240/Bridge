"""Modèles de données pour la planification optimisée des tournois de bridge."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class MovementMode(str, Enum):
    """Algorithmes de mouvement disponibles à l'intérieur d'un tournoi."""

    OPTIMAL = "optimal"
    HOWELL_PIVOT = "howell_pivot"
    MITCHELL = "mitchell"

    @property
    def label(self) -> str:
        labels = {
            MovementMode.OPTIMAL: "Optimisé (Howell / Round-Robin généralisé)",
            MovementMode.HOWELL_PIVOT: "Howell avec paire pivot",
            MovementMode.MITCHELL: "Mitchell (Lignes Nord-Sud / Est-Ouest)",
        }
        return labels[self]


@dataclass(frozen=True)
class TournamentConfig:
    """Paramètres d'entrée fournis par l'utilisateur."""

    num_teams: int                      # 1 à 100
    num_tournaments: int                # 1 à 10 (tournois parallèles par séance)
    num_sessions: int                   # 1 à 10 (séances temporelles)
    target_boards_per_team: int         # 10 à 120 (donnes totales visées par équipe)
    available_boards: int               # 24 à 40 (paquets de cartes disponibles par série)
    movement_mode: MovementMode = MovementMode.OPTIMAL
    team_names: Tuple[str, ...] = ()

    def validate(self) -> None:
        if not (1 <= self.num_teams <= 100):
            raise ValueError("Le nombre d'équipes doit être compris entre 1 et 100.")
        if not (1 <= self.num_tournaments <= 10):
            raise ValueError("Le nombre de tournois doit être compris entre 1 et 10.")
        if not (1 <= self.num_sessions <= 10):
            raise ValueError("Le nombre de séances doit être compris entre 1 et 10.")
        if not (10 <= self.target_boards_per_team <= 120):
            raise ValueError("Le nombre de donnes total par équipe doit être compris entre 10 et 120.")
        if not (24 <= self.available_boards <= 40):
            raise ValueError("Le nombre de donnes disponibles (paquets) doit être compris entre 24 et 40.")

    @property
    def active_tables_total(self) -> int:
        return self.num_teams // 2

    @property
    def exact_tables_total(self) -> float:
        return self.num_teams / 2.0

    @property
    def has_global_bye(self) -> bool:
        return self.num_teams >= 3 and (self.num_teams % 2 == 1)

    def get_team_name(self, team_id: int) -> str:
        if 1 <= team_id <= len(self.team_names) and self.team_names[team_id - 1].strip():
            return self.team_names[team_id - 1].strip()
        return f"Équipe {team_id}"


@dataclass(frozen=True)
class TableAssignment:
    """Affectation d'une table pour un tour d'un tournoi dans une séance."""

    table_number: int
    ns_team: int
    ew_team: int
    board_set_id: int
    board_start: int
    board_end: int

    @property
    def boards_label(self) -> str:
        return f"{self.board_start}–{self.board_end}"


@dataclass(frozen=True)
class SectionTourSchedule:
    """Planification d'un tour donné dans un tournoi parallèle d'une séance."""

    global_index: int        # 1-based global index across all (session, tournament, tour)
    session: int             # 1-based séance (1 .. num_sessions)
    tournament: int          # 1-based tournoi parallèle (1 .. effective_tournaments)
    tour: int                # 1-based tour dans cette séance (1 .. tours_in_session)
    tables: Tuple[TableAssignment, ...]
    bye_teams: Tuple[int, ...] = ()


@dataclass(frozen=True)
class SectionAllocation:
    """Répartition des équipes dans un tournoi parallèle pour une séance."""

    session: int
    tournament: int
    teams: Tuple[int, ...]
    active_tables: int
    num_tours: int
    board_sets_used: int


@dataclass(frozen=True)
class TeamStats:
    """Statistiques individuelles d'une équipe sur l'ensemble des séances."""

    team_id: int
    team_name: str
    matches_played: int
    boards_played: int
    distinct_opponents: int
    ns_count: int
    ew_count: int
    bye_count: int
    board_repeats_within_session: int
    tournaments_visited: Tuple[int, ...]


@dataclass(frozen=True)
class TournamentStats:
    """Indicateurs globaux et valeurs calculées automatiquement."""

    effective_tournaments: int
    group_sizes: Tuple[int, ...]
    boards_per_table: int               # Calculé : 2 ou 3
    tours_per_session: Tuple[int, ...]  # Calculé par séance
    total_tours_per_team: int           # Somme des tours sur les séances
    total_active_tables: int
    available_board_sets_per_series: int
    max_board_sets_used_in_series: int
    min_boards_played: int
    max_boards_played: int
    avg_boards_played: float
    min_distinct_opponents: int
    max_distinct_opponents: int
    avg_distinct_opponents: float
    theoretical_max_opponents: int
    max_pair_meetings: int
    min_pair_meetings: int
    total_board_repeats_within_session: int
    max_ns_ew_imbalance: int
    notes: Tuple[str, ...] = ()


@dataclass
class TournamentSchedule:
    """Résultat complet de l'optimisation et de la planification."""

    config: TournamentConfig
    sections: List[SectionAllocation]
    rotations: List[SectionTourSchedule]
    meeting_matrix: List[List[int]]  # [team_i-1][team_j-1] -> count
    meeting_details: Dict[Tuple[int, int], List[Tuple[int, int, int, int]]]
    # (i, j) -> [(session, tournament, tour, table)]
    team_stats: List[TeamStats]
    stats: TournamentStats
    board_set_usage: Dict[Tuple[int, int], List[Tuple[int, int, int, int, int]]] = field(
        default_factory=dict
    )
    # (session, board_set_id) -> [(tournament, tour, table, ns_team, ew_team)]
