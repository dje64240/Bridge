"""Exportateurs CSV et HTML imprimable pour les tournois de bridge."""

from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import List, Tuple

from .models import TournamentSchedule


def build_team_roadmap(
    schedule: TournamentSchedule, team_id: int
) -> List[Tuple[int, int, int, int, str, str, str, str]]:
    """Retourne les lignes de feuille de route pour une équipe donnée.

    Chaque tuple contient :
    (session, tournament, tour, table_or_0, position, opponent_name, board_set_label, boards_label).
    """
    cfg = schedule.config
    rows: List[Tuple[int, int, int, int, str, str, str, str]] = []
    for rot in schedule.rotations:
        if team_id in rot.bye_teams:
            rows.append((rot.session, rot.tournament, rot.tour, 0, "Relais (Exempt)", "—", "—", "—"))
            continue
        for tbl in rot.tables:
            if tbl.ns_team == team_id:
                rows.append(
                    (
                        rot.session,
                        rot.tournament,
                        rot.tour,
                        tbl.table_number,
                        "Nord-Sud",
                        cfg.get_team_name(tbl.ew_team),
                        f"Étui {tbl.board_set_id}",
                        tbl.boards_label,
                    )
                )
                break
            if tbl.ew_team == team_id:
                rows.append(
                    (
                        rot.session,
                        rot.tournament,
                        rot.tour,
                        tbl.table_number,
                        "Est-Ouest",
                        cfg.get_team_name(tbl.ns_team),
                        f"Étui {tbl.board_set_id}",
                        tbl.boards_label,
                    )
                )
                break
    return rows


def export_schedule_csv(schedule: TournamentSchedule, path: str | Path) -> None:
    """Exporte le calendrier complet au format CSV (UTF-8 avec BOM pour Excel)."""
    cfg = schedule.config
    out_path = Path(path)
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(
            [
                "Index",
                "Séance",
                "Tournoi",
                "Tour",
                "Table",
                "Nord-Sud",
                "Est-Ouest",
                "Étui",
                "Donnes",
                "Équipes en Relais",
            ]
        )
        for rot in schedule.rotations:
            bye_label = ", ".join(cfg.get_team_name(tid) for tid in rot.bye_teams)
            for tbl in rot.tables:
                writer.writerow(
                    [
                        rot.global_index,
                        rot.session,
                        rot.tournament,
                        rot.tour,
                        tbl.table_number,
                        cfg.get_team_name(tbl.ns_team),
                        cfg.get_team_name(tbl.ew_team),
                        tbl.board_set_id,
                        tbl.boards_label,
                        bye_label,
                    ]
                )


def export_matrix_csv(schedule: TournamentSchedule, path: str | Path) -> None:
    """Exporte la matrice des rencontres entre équipes au format CSV."""
    cfg = schedule.config
    n = cfg.num_teams
    out_path = Path(path)
    names = [cfg.get_team_name(i) for i in range(1, n + 1)]
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Équipe"] + names)
        for i in range(n):
            row = [names[i]] + [
                "—" if i == j else str(schedule.meeting_matrix[i][j])
                for j in range(n)
            ]
            writer.writerow(row)


def export_html_report(schedule: TournamentSchedule, path: str | Path) -> None:
    """Génère un document HTML imprimable (répartition, tables et feuilles de route)."""
    cfg = schedule.config
    st = schedule.stats
    out_path = Path(path)

    parts: List[str] = [
        "<!DOCTYPE html>",
        "<html lang='fr'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<title>Plan de Mouvement - Tournoi de Bridge</title>",
        "<style>",
        "body { font-family: 'Segoe UI', Arial, sans-serif; color: #1f2937; margin: 24px; }",
        "h1, h2, h3 { color: #0f5132; }",
        ".meta { background: #f3f7f5; border-left: 4px solid #0f5132; padding: 12px 16px; margin-bottom: 20px; }",
        "table { border-collapse: collapse; width: 100%; margin-bottom: 18px; font-size: 13px; }",
        "th, td { border: 1px solid #d1d5db; padding: 6px 10px; text-align: left; }",
        "th { background: #0f5132; color: #fff; }",
        "tr:nth-child(even) td { background: #f9fafb; }",
        ".grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }",
        ".card { border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; page-break-inside: avoid; }",
        "@media print { .page-break { page-break-before: always; } }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>Plan Optimisé — Tournoi de Bridge</h1>",
        "<div class='meta'>",
        f"<strong>Entrées :</strong> {cfg.num_teams} équipes ({st.total_active_tables} tables actives) | "
        f"{st.effective_tournaments} tournoi(s) parallèle(s) {st.group_sizes} | "
        f"{cfg.num_sessions} séance(s) | Objectif : {cfg.target_boards_per_team} donnes/équipe | "
        f"Paquets disponibles : {cfg.available_boards} donnes/série<br>",
        f"<strong>Valeurs calculées :</strong> {st.boards_per_table} donnes/table | "
        f"Tours par séance : {st.tours_per_session} (total {st.total_tours_per_team} tours)<br>",
        f"<strong>Résultat :</strong> {st.min_boards_played}–{st.max_boards_played} donnes/équipe | "
        f"{st.min_distinct_opponents}–{st.max_distinct_opponents} adversaires distincts (moy. {st.avg_distinct_opponents:.1f}) | "
        f"Répétitions intra-séance : {st.total_board_repeats_within_session}",
        "</div>",
        "<h2>1. Répartition des équipes par Séance et Tournoi</h2>",
        "<table><tr><th>Séance</th><th>Tournoi</th><th>Tables</th><th>Tours</th><th>Étuis utilisés</th><th>Équipes</th></tr>",
    ]

    for sec in schedule.sections:
        t_names = ", ".join(cfg.get_team_name(tid) for tid in sec.teams)
        parts.append(
            f"<tr><td>Séance {sec.session}</td><td>Tournoi {sec.tournament}</td>"
            f"<td>{sec.active_tables}</td><td>{sec.num_tours}</td>"
            f"<td>{sec.board_sets_used}</td><td>{html.escape(t_names)}</td></tr>"
        )
    parts.append("</table>")

    parts.append("<h2>2. Plan détaillé des Tables</h2>")
    for rot in schedule.rotations:
        bye_txt = (
            " — Relais : " + ", ".join(html.escape(cfg.get_team_name(tid)) for tid in rot.bye_teams)
            if rot.bye_teams
            else ""
        )
        parts.append(
            f"<h3>Séance {rot.session} — Tournoi {rot.tournament} — Tour {rot.tour}{bye_txt}</h3>"
        )
        parts.append("<table><tr><th>Table</th><th>Nord-Sud</th><th>Est-Ouest</th><th>Étui</th><th>Donnes</th></tr>")
        for tbl in rot.tables:
            parts.append(
                f"<tr><td>Table {tbl.table_number}</td>"
                f"<td>{html.escape(cfg.get_team_name(tbl.ns_team))}</td>"
                f"<td>{html.escape(cfg.get_team_name(tbl.ew_team))}</td>"
                f"<td>Étui {tbl.board_set_id}</td>"
                f"<td>{tbl.boards_label}</td></tr>"
            )
        parts.append("</table>")

    parts.append("<div class='page-break'></div>")
    parts.append("<h2>3. Feuilles de Route par Équipe</h2>")
    parts.append("<div class='grid'>")
    for ts in schedule.team_stats:
        parts.append("<div class='card'>")
        parts.append(
            f"<h3>{html.escape(ts.team_name)}</h3>"
            f"<p><small>{ts.distinct_opponents} adversaires distincts · {ts.boards_played} donnes · "
            f"NS: {ts.ns_count} / EO: {ts.ew_count}"
            + (f" / Relais: {ts.bye_count}" if ts.bye_count else "")
            + "</small></p>"
        )
        parts.append("<table><tr><th>S.Tni.T</th><th>Table</th><th>Pos.</th><th>Adversaire</th><th>Donnes</th></tr>")
        for sess, tourn, tour, table_no, pos, opp, bset, blabel in build_team_roadmap(schedule, ts.team_id):
            t_lbl = f"T{table_no}" if table_no else "Relais"
            parts.append(
                f"<tr><td>{sess}.{tourn}.{tour}</td><td>{t_lbl}</td><td>{html.escape(pos)}</td>"
                f"<td>{html.escape(opp)}</td><td>{html.escape(blabel)}</td></tr>"
            )
        parts.append("</table></div>")
    parts.append("</div></body></html>")

    out_path.write_text("\n".join(parts), encoding="utf-8")
