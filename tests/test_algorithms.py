"""Tests unitaires pour le nouvel optimiseur, les exports et l'interface."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bridge_tournament import (
    MovementMode,
    TournamentConfig,
    compute_group_sizes,
    generate_tournament,
)
from bridge_tournament.exporters import (
    build_team_roadmap,
    export_html_report,
    export_matrix_csv,
    export_schedule_csv,
)


def _assert_schedule_invariants(schedule) -> None:
    cfg = schedule.config
    st = schedule.stats
    n = cfg.num_teams

    assert st.boards_per_table in (2, 3)
    assert st.total_board_repeats_within_session == 0
    assert len(st.tours_per_session) == cfg.num_sessions

    e_avail = cfg.available_boards // st.boards_per_table
    assert st.max_board_sets_used_in_series <= e_avail

    # Vérification par séance / tournoi / tour : aucune équipe en double, aucune donne rejouée dans la séance
    played_in_session = {s: {tid: set() for tid in range(1, n + 1)} for s in range(1, cfg.num_sessions + 1)}
    rot_by_s_t = {}
    for rot in schedule.rotations:
        rot_by_s_t.setdefault((rot.session, rot.tournament, rot.tour), []).append(rot)

        boards_in_rot = []
        teams_in_rot = list(rot.bye_teams)
        for tbl in rot.tables:
            assert tbl.ns_team != tbl.ew_team
            assert 1 <= tbl.board_set_id <= e_avail
            assert tbl.board_end - tbl.board_start + 1 == st.boards_per_table
            assert tbl.board_set_id not in played_in_session[rot.session][tbl.ns_team]
            assert tbl.board_set_id not in played_in_session[rot.session][tbl.ew_team]
            played_in_session[rot.session][tbl.ns_team].add(tbl.board_set_id)
            played_in_session[rot.session][tbl.ew_team].add(tbl.board_set_id)
            boards_in_rot.append(tbl.board_set_id)
            teams_in_rot.extend([tbl.ns_team, tbl.ew_team])

        # Pas d'étui en double dans le même (séance, tournoi, tour)
        assert len(boards_in_rot) == len(set(boards_in_rot))
        # Pas d'équipe en double dans ce tournoi
        assert len(teams_in_rot) == len(set(teams_in_rot))

    # Vérifier que toutes les équipes sont présentes dans chaque séance exactement 1 fois à chaque tour
    for s in range(1, cfg.num_sessions + 1):
        r_cnt = st.tours_per_session[s - 1]
        for tour in range(1, r_cnt + 1):
            all_teams_this_tour = []
            for tourn in range(1, st.effective_tournaments + 1):
                rots = rot_by_s_t.get((s, tourn, tour), [])
                assert len(rots) == 1
                rot = rots[0]
                all_teams_this_tour.extend(rot.bye_teams)
                for tbl in rot.tables:
                    all_teams_this_tour.extend([tbl.ns_team, tbl.ew_team])
            assert sorted(all_teams_this_tour) == list(range(1, n + 1))


def test_group_sizes_user_example():
    assert compute_group_sizes(64, 3) == (22, 22, 20)
    assert compute_group_sizes(64, 2) == (32, 32)
    assert compute_group_sizes(11, 2) == (6, 5)
    assert compute_group_sizes(4, 5) == (2, 2)


def test_single_team_edge_case():
    sched = generate_tournament(TournamentConfig(1, 3, 2, 24, 24))
    assert sched.stats.total_active_tables == 0
    assert sched.rotations == []


def test_validation_bounds():
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(0, 1, 1, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(101, 1, 1, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 0, 1, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 11, 1, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 0, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 11, 20, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 1, 9, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 1, 121, 24))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 1, 20, 23))
    with pytest.raises(ValueError):
        generate_tournament(TournamentConfig(12, 1, 1, 20, 41))


@pytest.mark.parametrize(
    "num_teams,num_tournaments,num_sessions,target,avail",
    [
        (64, 3, 3, 60, 24),
        (64, 3, 3, 60, 36),
        (64, 3, 3, 90, 36),
        (64, 1, 3, 60, 30),  # cas dégradé (1 seul tournoi avec 32 tables > 15 étuis)
        (12, 1, 1, 20, 24),
        (12, 1, 2, 30, 24),
        (11, 2, 2, 24, 28),
        (22, 1, 1, 22, 24),
        (30, 2, 3, 50, 30),
        (100, 5, 4, 80, 30),
        (100, 10, 10, 120, 40),
    ],
)
@pytest.mark.parametrize("mode", list(MovementMode))
def test_optimizer_invariants(num_teams, num_tournaments, num_sessions, target, avail, mode):
    cfg = TournamentConfig(
        num_teams=num_teams,
        num_tournaments=num_tournaments,
        num_sessions=num_sessions,
        target_boards_per_team=target,
        available_boards=avail,
        movement_mode=mode,
    )
    sched = generate_tournament(cfg)
    _assert_schedule_invariants(sched)


def test_inter_session_mixing_increases_distinct_opponents():
    # Avec 64 équipes réparties en 3 tournois (22, 22, 20) sur 3 séances (10 tours/séance),
    # chaque équipe peut rencontrer jusqu'à ~29-30 adversaires distincts (> 21 max d'un seul groupe!).
    sched = generate_tournament(TournamentConfig(64, 3, 3, 60, 36, MovementMode.OPTIMAL))
    _assert_schedule_invariants(sched)
    assert sched.stats.group_sizes == (22, 22, 20)
    assert sched.stats.min_boards_played == 60
    assert sched.stats.max_boards_played == 60
    assert sched.stats.min_distinct_opponents >= 25
    assert sched.stats.avg_distinct_opponents >= 28.0


def test_exporters(tmp_path: Path):
    sched = generate_tournament(
        TournamentConfig(
            14, 2, 2, 24, 24, MovementMode.OPTIMAL, team_names=("Alpha", "Beta")
        )
    )
    roadmap = build_team_roadmap(sched, 1)
    assert len(roadmap) == sched.stats.total_tours_per_team

    csv_sched = tmp_path / "sched.csv"
    csv_mat = tmp_path / "matrix.csv"
    html_rep = tmp_path / "report.html"

    export_schedule_csv(sched, csv_sched)
    export_matrix_csv(sched, csv_mat)
    export_html_report(sched, html_rep)

    assert csv_sched.exists() and "Alpha" in csv_sched.read_text(encoding="utf-8-sig")
    assert csv_mat.exists() and "Alpha" in csv_mat.read_text(encoding="utf-8-sig")
    assert html_rep.exists() and "Feuilles de Route" in html_rep.read_text(encoding="utf-8")


def test_gui_offscreen_smoke():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from bridge_tournament.ui import BridgeMainWindow

    app = QApplication.instance() or QApplication([])
    win = BridgeMainWindow()
    win.spn_teams.setValue(64)
    win.spn_tournaments.setValue(3)
    win.spn_sessions.setValue(3)
    win.spn_target_boards.setValue(60)
    win.spn_avail_boards.setValue(36)
    win.recompute_tournament()

    assert win._schedule is not None
    assert "32" in win.lbl_calc_tables.text()
    assert "2 donnes" in win.lbl_calc_boards_per_table.text()
    assert "10 tours" in win.lbl_calc_tours.text()
    for t_idx in range(win.tabs.count()):
        win.tabs.setCurrentIndex(t_idx)
        app.processEvents()
    win.close()
    app.processEvents()
