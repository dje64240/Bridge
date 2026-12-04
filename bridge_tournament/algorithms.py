"""Algorithmes d'optimisation et de génération de mouvements pour tournois de bridge."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from .models import (
    MovementMode,
    SectionAllocation,
    SectionTourSchedule,
    TableAssignment,
    TeamStats,
    TournamentConfig,
    TournamentSchedule,
    TournamentStats,
)


def compute_group_sizes(num_teams: int, num_tournaments: int) -> Tuple[int, ...]:
    """Répartit N équipes en K tournois parallèles en privilégiant des effectifs pairs."""
    if num_teams < 2:
        return (num_teams,)
    total_tables = num_teams // 2
    k_eff = max(1, min(num_tournaments, total_tables))
    base_t, rem_t = divmod(total_tables, k_eff)
    table_counts = [base_t + (1 if i < rem_t else 0) for i in range(k_eff)]
    sizes = [2 * t for t in table_counts]
    if num_teams % 2 == 1:
        sizes[-1] += 1
    return tuple(sizes)


def _berger_cycle(
    n_g: int, fix_idx: Optional[int] = None
) -> List[Tuple[List[Tuple[int, int]], Optional[int]]]:
    """Génère un cycle de 1-factorisation sur les indices locaux 0..n_g-1."""
    if n_g < 2:
        return []
    is_odd = (n_g % 2 == 1)
    n_even = n_g + 1 if is_odd else n_g
    dummy = n_g if is_odd else None

    if fix_idx is not None and 0 <= fix_idx < n_g and not is_odd:
        fixed = fix_idx
        ring = [i for i in range(n_g) if i != fixed]
    else:
        fixed = n_even - 1
        ring = list(range(n_even - 1))

    half = n_even // 2
    cycle: List[Tuple[List[Tuple[int, int]], Optional[int]]] = []
    for _ in range(n_even - 1):
        matches: List[Tuple[int, int]] = []
        bye_idx: Optional[int] = None

        a0, b0 = ring[0], fixed
        if dummy is not None and (a0 == dummy or b0 == dummy):
            bye_idx = a0 if b0 == dummy else b0
        else:
            matches.append((a0, b0))

        for i in range(1, half):
            matches.append((ring[i], ring[n_even - 1 - i]))

        cycle.append((matches, bye_idx))
        ring = [ring[-1]] + ring[:-1]
    return cycle


def _find_room_square_adder(k: int) -> Optional[List[int]]:
    """Cherche un starter-adder cyclique sur Z_k (k impair >= 7) produisant un carré de Room exact."""
    if k < 7 or k % 2 == 0:
        return None
    t = (k + 1) // 2
    used_b = [False] * k
    used_res = [False] * k
    b = [0] * t
    used_b[0] = True
    used_res[0] = True
    steps = 0

    def dfs(i: int) -> bool:
        nonlocal steps
        steps += 1
        if steps > 15000:
            return False
        if i == t:
            return True
        for val in range(1, k):
            if used_b[val]:
                continue
            r1 = (val - i) % k
            r2 = (val + i) % k
            if r1 != r2 and not used_res[r1] and not used_res[r2]:
                used_b[val] = True
                used_res[r1] = True
                used_res[r2] = True
                b[i] = val
                if dfs(i + 1):
                    return True
                used_b[val] = False
                used_res[r1] = False
                used_res[r2] = False
        return False

    return b if dfs(1) else None


def _pack_boards_capped(
    rounds_matches: List[List[Tuple[int, int]]],
    n_g: int,
    e_avail: int,
    rng: random.Random,
    tries: int = 36,
) -> Optional[List[List[int]]]:
    """Tente d'assigner des étuis (1..e_avail) aux matchs sans aucune répétition ni collision."""
    if not rounds_matches:
        return []
    t_active = len(rounds_matches[0])
    if t_active == 0:
        return [[] for _ in rounds_matches]
    if t_active > e_avail:
        return None

    for attempt in range(tries):
        played = [0] * n_g
        b_plays = [0] * e_avail
        active_b = list(range(e_avail))
        boards_out: List[List[int]] = []
        ok = True

        for matches in rounds_matches:
            active_b = [b for b in active_b if b_plays[b] < t_active]
            if len(active_b) < t_active:
                ok = False
                break
            if attempt == 0:
                active_b.sort(key=lambda b: (-b_plays[b], b))
            elif attempt == 1:
                active_b.sort(key=lambda b: (b_plays[b], b))
            else:
                rng.shuffle(active_b)
                active_b.sort(key=lambda b: -b_plays[b] if attempt % 2 == 0 else b_plays[b])

            adj: List[List[int]] = []
            for a, b_tm in matches:
                forb = played[a] | played[b_tm]
                adj.append([eb for eb in active_b if not ((forb >> eb) & 1)])

            t_order = sorted(range(t_active), key=lambda t: len(adj[t]))
            t_to_b = [-1] * t_active
            b_to_t: Dict[int, int] = {}

            def kuhn(t: int, vis: set[int]) -> bool:
                for eb in adj[t]:
                    if eb in vis:
                        continue
                    vis.add(eb)
                    pt = b_to_t.get(eb, -1)
                    if pt == -1 or kuhn(pt, vis):
                        t_to_b[t] = eb
                        b_to_t[eb] = t
                        return True
                return False

            for t in t_order:
                if not kuhn(t, set()):
                    ok = False
                    break
            if not ok:
                break

            row_b: List[int] = []
            for t, eb in enumerate(t_to_b):
                a, b_tm = matches[t]
                bit = 1 << eb
                played[a] |= bit
                played[b_tm] |= bit
                b_plays[eb] += 1
                row_b.append(eb + 1)
            boards_out.append(row_b)

        if ok:
            return boards_out
    return None


def _mitchell_section(
    teams: List[int],
    target_tours: int,
    e_avail: int,
) -> Tuple[List[Tuple[List[Tuple[int, int]], Tuple[int, ...]]], List[List[int]]]:
    """Génère un mouvement Mitchell (avec saut si T pair) dans la limite des e_avail étuis."""
    n_g = len(teams)
    t_active = n_g // 2
    is_odd = (n_g % 2 == 1)

    if t_active == 0 or e_avail < (t_active + (1 if is_odd else 0)):
        return [], []

    if not is_odd:
        # N_g = 2 * T
        if t_active % 2 == 1:
            # T impair : un cycle complet de T tours consomme T étuis
            cycle_tours = t_active
            max_cycles = e_avail // t_active
            max_tours = min(target_tours, max_cycles * cycle_tours)
            rounds_out = []
            boards_out = []
            for m in range(max_tours):
                c = m // cycle_tours
                r = m % cycle_tours
                ms = []
                bs = []
                for t in range(t_active):
                    ns = teams[t]
                    ew = teams[t_active + ((t - r) % t_active)]
                    ms.append((ns, ew))
                    bs.append(c * t_active + ((t + r) % t_active) + 1)
                rounds_out.append((ms, ()))
                boards_out.append(bs)
            return rounds_out, boards_out
        else:
            # T pair : Skip Mitchell fait T-1 tours avec T étuis (saut à T//2)
            cycle_tours = max(1, t_active - 1)
            max_cycles = e_avail // t_active
            max_tours = min(target_tours, max_cycles * cycle_tours)
            rounds_out = []
            boards_out = []
            for m in range(max_tours):
                c = m // cycle_tours
                r = m % cycle_tours
                s_r = r if r < (t_active // 2) else (r + 1)
                ms = []
                bs = []
                for t in range(t_active):
                    ns = teams[t]
                    ew = teams[t_active + ((t - r) % t_active)]
                    ms.append((ns, ew))
                    bs.append(c * t_active + ((t + s_r) % t_active) + 1)
                rounds_out.append((ms, ()))
                boards_out.append(bs)
            return rounds_out, boards_out
    else:
        # N_g = 2T + 1 : T NS fixes, T+1 EW tournent avec 1 relais
        pool = t_active + 1
        cycle_tours = pool if (pool % 2 == 1) else (pool - 1)
        max_cycles = e_avail // pool
        max_tours = min(target_tours, max_cycles * cycle_tours)
        rounds_out = []
        boards_out = []
        for m in range(max_tours):
            c = m // cycle_tours
            r = m % cycle_tours
            s_r = r if (pool % 2 == 1 or r < (pool // 2)) else (r + 1)
            ms = []
            bs = []
            for t in range(t_active):
                ns = teams[t]
                ew = teams[t_active + ((t - r) % pool)]
                ms.append((ns, ew))
                bs.append(c * pool + ((t + s_r) % pool) + 1)
            bye_team = teams[t_active + ((t_active - r) % pool)]
            rounds_out.append((ms, (bye_team,)))
            boards_out.append(bs)
        return rounds_out, boards_out


def _orient_and_place_tables(
    raw_rounds: List[Tuple[List[Tuple[int, int]], Tuple[int, ...]]],
    boards_per_round: List[List[int]],
    ns_count: List[int],
    ew_count: List[int],
    pivot_team: Optional[int],
    rng: random.Random,
) -> Tuple[List[List[Tuple[int, int]]], List[Tuple[int, ...]], List[List[int]]]:
    """Place les matchs sur les tables 1..T et équilibre les orientations Nord-Sud / Est-Ouest."""
    if not raw_rounds:
        return [], [], []
    t_active = len(raw_rounds[0][0])
    last_table: Dict[int, int] = {}
    table_visits: Dict[int, List[int]] = defaultdict(lambda: [0] * t_active)

    oriented_rounds: List[List[Tuple[int, int]]] = []
    byes_out: List[Tuple[int, ...]] = []
    boards_out: List[List[int]] = []

    for r_idx, ((matches, byes), b_row) in enumerate(zip(raw_rounds, boards_per_round)):
        # Ordre des matchs sur les tables
        indices = list(range(len(matches)))
        lock_t1 = False
        if pivot_team is not None:
            p_idx = next((idx for idx, pair in enumerate(matches) if pivot_team in pair), None)
            if p_idx is not None:
                indices[0], indices[p_idx] = indices[p_idx], indices[0]
                lock_t1 = True

        start_pos = 1 if lock_t1 else 0
        assigned_table = [-1] * len(matches)
        used_t = [False] * t_active
        if lock_t1:
            assigned_table[indices[0]] = 0
            used_t[0] = True

        def cost(m_i: int, t_i: int) -> int:
            a, b = matches[m_i]
            c = table_visits[a][t_i] + table_visits[b][t_i]
            if last_table.get(a) == t_i:
                c += 10
            if last_table.get(b) == t_i:
                c += 10
            return c

        for m_i in indices[start_pos:]:
            best_t = -1
            best_c = 10**9
            for t_i in range(t_active):
                if used_t[t_i]:
                    continue
                c = cost(m_i, t_i)
                if c < best_c:
                    best_c = c
                    best_t = t_i
            assigned_table[m_i] = best_t
            used_t[best_t] = True

        # Passe 2-opt rapide
        movable = indices[start_pos:]
        for idx_i in range(len(movable)):
            for idx_j in range(idx_i + 1, len(movable)):
                mi, mj = movable[idx_i], movable[idx_j]
                ti, tj = assigned_table[mi], assigned_table[mj]
                if cost(mi, tj) + cost(mj, ti) < cost(mi, ti) + cost(mj, tj):
                    assigned_table[mi], assigned_table[mj] = tj, ti

        row_pairs: List[Tuple[int, int]] = [(0, 0)] * t_active
        row_boards: List[int] = [0] * t_active
        for m_i, t_i in enumerate(assigned_table):
            a, b = matches[m_i]
            if lock_t1 and t_i == 0 and pivot_team in (a, b):
                pivot_ns = (r_idx % 2 == 0)
                if a == pivot_team:
                    ns, ew = (a, b) if pivot_ns else (b, a)
                else:
                    ns, ew = (b, a) if pivot_ns else (a, b)
            else:
                bal_a = ns_count[a] - ew_count[a]
                bal_b = ns_count[b] - ew_count[b]
                if bal_a < bal_b:
                    ns, ew = a, b
                elif bal_b < bal_a:
                    ns, ew = b, a
                elif (a + b + r_idx + rng.randint(0, 1)) % 2 == 0:
                    ns, ew = a, b
                else:
                    ns, ew = b, a

            ns_count[ns] += 1
            ew_count[ew] += 1
            table_visits[ns][t_i] += 1
            table_visits[ew][t_i] += 1
            last_table[ns] = t_i
            last_table[ew] = t_i
            row_pairs[t_i] = (ns, ew)
            row_boards[t_i] = b_row[m_i]

        oriented_rounds.append(row_pairs)
        byes_out.append(byes)
        boards_out.append(row_boards)

    return oriented_rounds, byes_out, boards_out


def _schedule_section_session(
    teams: List[int],
    target_tours: int,
    e_avail: int,
    meeting_matrix: List[List[int]],
    ns_count: List[int],
    ew_count: List[int],
    movement_mode: MovementMode,
    rng: random.Random,
) -> Tuple[List[List[Tuple[int, int]]], List[Tuple[int, ...]], List[List[int]]]:
    """Planifie un tournoi parallèle pour une séance dans la limite de e_avail étuis."""
    n_g = len(teams)
    if n_g < 2 or target_tours <= 0 or e_avail <= 0:
        return [], [], []

    t_full = n_g // 2

    # Cas dégradé : trop peu de paquets disponibles pour faire jouer toutes les tables du tournoi en même temps
    if t_full > e_avail:
        t_cap = e_avail
        tours_doable = min(target_tours, e_avail)
        bye_local = [0] * n_g
        rounds_raw: List[Tuple[List[Tuple[int, int]], Tuple[int, ...]]] = []
        boards_raw: List[List[int]] = []
        played_mask = [0] * n_g

        for r in range(tours_doable):
            # Sélectionner les 2*t_cap équipes ayant le moins de relais? Non: le plus de relais (priorité à jouer!)
            order = sorted(range(n_g), key=lambda i: (-bye_local[i], rng.random()))
            active_idx = order[: 2 * t_cap]
            bye_idx = order[2 * t_cap :]
            for bi in bye_idx:
                bye_local[bi] += 1

            # Apparier active_idx en minimisant les rencontres déjà jouées
            remaining = list(active_idx)
            ms: List[Tuple[int, int]] = []
            while remaining:
                a = remaining.pop(0)
                best_j = 0
                best_score = 10**9
                for j_pos, cand in enumerate(remaining):
                    sc = meeting_matrix[teams[a] - 1][teams[cand] - 1]
                    if sc < best_score:
                        best_score = sc
                        best_j = j_pos
                b = remaining.pop(best_j)
                ms.append((a, b))

            # Assignation étuis <= e_avail via couplage biparti (Kuhn)
            adj_deg: List[List[int]] = []
            for a, b in ms:
                forb = played_mask[a] | played_mask[b]
                adj_deg.append([eb for eb in range(e_avail) if not ((forb >> eb) & 1)])

            t_to_b_deg = [-1] * len(ms)
            b_to_t_deg: Dict[int, int] = {}

            def kuhn_deg(t_i: int, vis: set[int]) -> bool:
                for eb in adj_deg[t_i]:
                    if eb in vis:
                        continue
                    vis.add(eb)
                    pt = b_to_t_deg.get(eb, -1)
                    if pt == -1 or kuhn_deg(pt, vis):
                        t_to_b_deg[t_i] = eb
                        b_to_t_deg[eb] = t_i
                        return True
                return False

            ok_deg = True
            for t_i in sorted(range(len(ms)), key=lambda i: len(adj_deg[i])):
                if not kuhn_deg(t_i, set()):
                    ok_deg = False
                    break

            if not ok_deg:
                break

            bs: List[int] = []
            for idx_m, (a, b) in enumerate(ms):
                chosen = t_to_b_deg[idx_m]
                played_mask[a] |= (1 << chosen)
                played_mask[b] |= (1 << chosen)
                bs.append(chosen + 1)

            rounds_raw.append(
                ([(teams[a], teams[b]) for a, b in ms], tuple(teams[bi] for bi in bye_idx))
            )
            boards_raw.append(bs)

        return _orient_and_place_tables(rounds_raw, boards_raw, ns_count, ew_count, None, rng)

    # Mode Mitchell strict
    if movement_mode == MovementMode.MITCHELL:
        rounds_raw, boards_raw = _mitchell_section(teams, target_tours, e_avail)
        # Mitchell impose déjà NS/EO et tables
        oriented = [ms for ms, _ in rounds_raw]
        byes = [b for _, b in rounds_raw]
        for ms in oriented:
            for ns, ew in ms:
                ns_count[ns] += 1
                ew_count[ew] += 1
        return oriented, byes, boards_raw

    # Modes OPTIMAL et HOWELL_PIVOT : maximiser les rencontres nouvelles dans la limite <= e_avail étuis
    pivot_team = teams[0] if movement_mode == MovementMode.HOWELL_PIVOT else None

    # 1) Si Room Square exact disponible et suffisant pour target_tours <= n_g - 1
    if n_g % 2 == 0 and n_g >= 8 and target_tours <= n_g - 1 and e_avail >= n_g - 1:
        adder = _find_room_square_adder(n_g - 1)
        if adder is not None:
            # Cherche une permutation des équipes minimisant les rencontres déjà jouées sur les target_tours premiers tours
            best_perm = list(teams)
            if target_tours < n_g - 1:
                best_overlap = 10**9
                base_cycle = _berger_cycle(n_g)
                for _ in range(12):
                    cand = list(teams)
                    if pivot_team is not None:
                        rest = cand[1:]
                        rng.shuffle(rest)
                        cand = [cand[0]] + rest
                    else:
                        rng.shuffle(cand)
                    ov = 0
                    for r in range(target_tours):
                        for a, b in base_cycle[r][0]:
                            ov += meeting_matrix[cand[a] - 1][cand[b] - 1]
                    if ov < best_overlap:
                        best_overlap = ov
                        best_perm = cand
                        if ov == 0:
                            break
            fix_local = 0 if (pivot_team is not None) else None
            cycle = _berger_cycle(n_g, fix_idx=fix_local)
            cycle_len = n_g - 1
            raw_rounds: List[Tuple[List[Tuple[int, int]], Tuple[int, ...]]] = []
            boards_raw_rs: List[List[int]] = []
            for r in range(target_tours):
                ms_local, _ = cycle[r]
                raw_rounds.append(([(best_perm[a], best_perm[b]) for a, b in ms_local], ()))
                boards_raw_rs.append(
                    [((adder[m_i] - r) % cycle_len) + 1 for m_i in range(len(ms_local))]
                )
            return _orient_and_place_tables(raw_rounds, boards_raw_rs, ns_count, ew_count, pivot_team, rng)

    # 2) Recherche multi-essais Berger + couplage biparti borné à e_avail
    # On réduit progressivement r_try depuis min(target_tours, e_avail) si le budget d'étuis est trop serré
    max_r_try = min(target_tours, e_avail)
    for r_try in range(max_r_try, 0, -1):
        # Construire plusieurs candidats de cycles de taille r_try et sélectionner celui qui se packe avec le moins d'overlap
        best_pack: Optional[Tuple[int, List[int], List[Tuple[List[Tuple[int, int]], Optional[int]]], List[List[int]]]] = None

        perm_trials = 16
        for p_try in range(perm_trials):
            perm = list(teams)
            if pivot_team is not None and n_g % 2 == 0:
                rest = perm[1:]
                if p_try > 0:
                    rng.shuffle(rest)
                perm = [perm[0]] + rest
            elif p_try > 0:
                rng.shuffle(perm)

            fix_local = 0 if (pivot_team is not None and n_g % 2 == 0) else None
            base_cycle = _berger_cycle(n_g, fix_idx=fix_local)
            cycle_len = len(base_cycle)

            # Choisir les r_try tours du cycle avec le moins de rencontres déjà jouées
            if r_try <= cycle_len:
                scored_r = []
                for r in range(cycle_len):
                    ms_l, bye_l = base_cycle[r]
                    ov = sum(meeting_matrix[perm[a] - 1][perm[b] - 1] for a, b in ms_l)
                    scored_r.append((ov, r))
                scored_r.sort()
                chosen_rounds = [base_cycle[r] for _, r in scored_r[:r_try]]
            else:
                # Plus de tours que la taille du cycle : enchaîner des cycles
                chosen_rounds = []
                while len(chosen_rounds) < r_try:
                    c2 = _berger_cycle(n_g, fix_idx=fix_local)
                    for item in c2:
                        chosen_rounds.append(item)
                        if len(chosen_rounds) == r_try:
                            break

            matches_only = [ms for ms, _ in chosen_rounds]
            packed = _pack_boards_capped(matches_only, n_g, e_avail, rng, tries=24)
            if packed is not None:
                overlap = sum(
                    meeting_matrix[perm[a] - 1][perm[b] - 1]
                    for ms in matches_only
                    for a, b in ms
                )
                if best_pack is None or overlap < best_pack[0]:
                    best_pack = (overlap, perm, chosen_rounds, packed)
                    if overlap == 0:
                        break

        if best_pack is not None:
            _, perm, chosen_rounds, packed = best_pack
            raw_rounds_opt: List[Tuple[List[Tuple[int, int]], Tuple[int, ...]]] = []
            for ms, bye_l in chosen_rounds:
                raw_rounds_opt.append(
                    ([(perm[a], perm[b]) for a, b in ms], (perm[bye_l],) if bye_l is not None else ())
                )
            return _orient_and_place_tables(raw_rounds_opt, packed, ns_count, ew_count, pivot_team, rng)

        # 3) Repli sur Mitchell (si e_avail très proche de T_g, ex. T_g=11, E=12, R=11)
        m_rounds, m_boards = _mitchell_section(teams, r_try, e_avail)
        if len(m_rounds) == r_try:
            oriented = [ms for ms, _ in m_rounds]
            byes = [b for _, b in m_rounds]
            for ms in oriented:
                for ns, ew in ms:
                    ns_count[ns] += 1
                    ew_count[ew] += 1
            return oriented, byes, m_boards

    return [], [], []


def _partition_teams_for_session(
    num_teams: int,
    group_sizes: Tuple[int, ...],
    meeting_matrix: List[List[int]],
    bye_counts: List[int],
    session_idx: int,
    rng: random.Random,
) -> List[List[int]]:
    """Répartit les N équipes dans les K tournois parallèles en minimisant les retrouvailles."""
    k_eff = len(group_sizes)
    if k_eff == 1:
        return [list(range(1, num_teams + 1))]

    if session_idx == 0:
        groups: List[List[int]] = []
        cursor = 1
        for sz in group_sizes:
            groups.append(list(range(cursor, cursor + sz)))
            cursor += sz
        return groups

    # Séances suivantes : affectation gloutonne + 2-opt inter-groupes
    order = list(range(1, num_teams + 1))
    rng.shuffle(order)
    # Placer d'abord les équipes ayant le plus de rencontres déjà effectuées
    order.sort(key=lambda tid: -sum(meeting_matrix[tid - 1]))

    groups = [[] for _ in range(k_eff)]
    for tid in order:
        best_g = -1
        best_cost = 10**9
        for g in range(k_eff):
            if len(groups[g]) >= group_sizes[g]:
                continue
            ov = sum(meeting_matrix[tid - 1][other - 1] for other in groups[g])
            odd_pen = 5 if (group_sizes[g] % 2 == 1 and bye_counts[tid] > 0) else 0
            cost = ov * 100 + odd_pen + len(groups[g])
            if cost < best_cost:
                best_cost = cost
                best_g = g
        groups[best_g].append(tid)

    # Optimisation locale par échanges 2-opt entre paires de groupes
    def pair_group_cost(tid: int, g_idx: int, ignore: int = -1) -> int:
        c = 0
        for other in groups[g_idx]:
            if other != ignore:
                c += meeting_matrix[tid - 1][other - 1]
        return c

    for _ in range(3):
        improved = False
        for g1 in range(k_eff):
            for g2 in range(g1 + 1, k_eff):
                for i1 in range(len(groups[g1])):
                    for i2 in range(len(groups[g2])):
                        u = groups[g1][i1]
                        v = groups[g2][i2]
                        cur = pair_group_cost(u, g1, u) + pair_group_cost(v, g2, v)
                        swp = pair_group_cost(v, g1, u) + pair_group_cost(u, g2, v)
                        # Bonus si un groupe est impair et équilibre les relais
                        if (group_sizes[g1] % 2) != (group_sizes[g2] % 2):
                            cur_odd = bye_counts[u] if (group_sizes[g1] % 2 == 1) else bye_counts[v]
                            swp_odd = bye_counts[v] if (group_sizes[g1] % 2 == 1) else bye_counts[u]
                            if swp < cur or (swp == cur and swp_odd < cur_odd):
                                groups[g1][i1], groups[g2][i2] = v, u
                                improved = True
                        elif swp < cur:
                            groups[g1][i1], groups[g2][i2] = v, u
                            improved = True
        if not improved:
            break

    for g in range(k_eff):
        groups[g].sort()
    return groups


def _simulate_for_boards_per_table(
    config: TournamentConfig, boards_per_table: int
) -> TournamentSchedule:
    """Exécute la planification complète pour un nombre de donnes/table donné (2 ou 3)."""
    n = config.num_teams
    s_count = config.num_sessions
    d_avail = config.available_boards
    e_avail = d_avail // boards_per_table

    group_sizes = compute_group_sizes(n, config.num_tournaments)
    k_eff = len(group_sizes)
    t_max = max(sz // 2 for sz in group_sizes)

    notes: List[str] = []
    if config.num_tournaments > k_eff:
        notes.append(
            f"Avec {n} équipes ({n // 2} tables), au plus {k_eff} tournoi(s) parallèle(s) "
            f"peuvent être formés (1 table minimum par tournoi)."
        )

    if t_max * 2 > d_avail:
        min_k_needed = math.ceil((n // 2) / max(1, d_avail // 2))
        notes.append(
            f"Un tournoi compte {t_max} tables ({t_max * 2} donnes simultanées), ce qui dépasse les "
            f"{d_avail} paquets disponibles. Des équipes passent en relais tournant. "
            f"Pour éviter ces relais, choisissez au moins {min_k_needed} tournois."
        )

    # Calcul cible de tours par séance
    max_tours_per_sess = e_avail
    max_total_tours = s_count * max_tours_per_sess
    desired_tours = config.target_boards_per_team // boards_per_table
    total_tours_target = min(max_total_tours, desired_tours)

    if total_tours_target < desired_tours:
        notes.append(
            f"Objectif de {config.target_boards_per_team} donnes plafonné à {max_total_tours * boards_per_table} "
            f"donnes maximum ({s_count} séance(s) × {d_avail} donnes disponibles)."
        )

    base_r, rem_r = divmod(total_tours_target, s_count)
    target_tours_per_sess = [base_r + (1 if s < rem_r else 0) for s in range(s_count)]

    rng = random.Random(20261204 + n * 31 + k_eff * 7 + boards_per_table)

    meeting_matrix = [[0] * n for _ in range(n)]
    meeting_details: Dict[Tuple[int, int], List[Tuple[int, int, int, int]]] = defaultdict(list)
    board_set_usage: Dict[Tuple[int, int], List[Tuple[int, int, int, int, int]]] = defaultdict(list)

    ns_count = [0] * (n + 1)
    ew_count = [0] * (n + 1)
    bye_count = [0] * (n + 1)
    teams_tournaments: List[set[int]] = [set() for _ in range(n + 1)]
    played_within_session: List[List[int]] = [[] for _ in range(n + 1)]
    total_repeats_within_session = 0
    opponents_seen: List[set[int]] = [set() for _ in range(n + 1)]

    sections: List[SectionAllocation] = []
    rotations: List[SectionTourSchedule] = []
    actual_tours_per_sess: List[int] = []
    global_idx = 0

    for s_idx in range(s_count):
        sess_num = s_idx + 1
        played_within_session = [[] for _ in range(n + 1)]
        groups = _partition_teams_for_session(
            n, group_sizes, meeting_matrix, bye_count, s_idx, rng
        )

        # Planifie chaque tournoi parallèle de cette séance
        sec_results: List[
            Tuple[List[int], List[List[Tuple[int, int]]], List[Tuple[int, ...]], List[List[int]]]
        ] = []
        r_target = target_tours_per_sess[s_idx]

        for g_idx, g_teams in enumerate(groups):
            tourn_num = g_idx + 1
            for tid in g_teams:
                teams_tournaments[tid].add(tourn_num)
            oriented, byes, b_grid = _schedule_section_session(
                teams=g_teams,
                target_tours=r_target,
                e_avail=e_avail,
                meeting_matrix=meeting_matrix,
                ns_count=list(ns_count),
                ew_count=list(ew_count),
                movement_mode=config.movement_mode,
                rng=rng,
            )
            sec_results.append((g_teams, oriented, byes, b_grid))

        # Harmoniser le nombre de tours entre les tournois parallèles d'une même séance
        min_tours_done = min((len(res[1]) for res in sec_results), default=0)
        actual_tours_per_sess.append(min_tours_done)

        for g_idx, (g_teams, oriented, byes, b_grid) in enumerate(sec_results):
            tourn_num = g_idx + 1
            oriented = oriented[:min_tours_done]
            byes = byes[:min_tours_done]
            b_grid = b_grid[:min_tours_done]

            used_b_sets = {b for row in b_grid for b in row}
            active_tbls = len(oriented[0]) if oriented else 0
            sections.append(
                SectionAllocation(
                    session=sess_num,
                    tournament=tourn_num,
                    teams=tuple(g_teams),
                    active_tables=active_tbls,
                    num_tours=min_tours_done,
                    board_sets_used=len(used_b_sets),
                )
            )

            for r_i in range(min_tours_done):
                global_idx += 1
                tour_num = r_i + 1
                pairs = oriented[r_i]
                b_row = b_grid[r_i]
                bye_tuple = byes[r_i]
                for b_tid in bye_tuple:
                    bye_count[b_tid] += 1

                table_assignments: List[TableAssignment] = []
                for t_i, (ns, ew) in enumerate(pairs):
                    b_set = b_row[t_i]
                    b_start = (b_set - 1) * boards_per_table + 1
                    b_end = b_set * boards_per_table
                    table_assignments.append(
                        TableAssignment(
                            table_number=t_i + 1,
                            ns_team=ns,
                            ew_team=ew,
                            board_set_id=b_set,
                            board_start=b_start,
                            board_end=b_end,
                        )
                    )

                    meeting_matrix[ns - 1][ew - 1] += 1
                    meeting_matrix[ew - 1][ns - 1] += 1
                    ns_count[ns] += 1
                    ew_count[ew] += 1
                    meeting_details[(ns, ew)].append((sess_num, tourn_num, tour_num, t_i + 1))
                    meeting_details[(ew, ns)].append((sess_num, tourn_num, tour_num, t_i + 1))
                    opponents_seen[ns].add(ew)
                    opponents_seen[ew].add(ns)

                    played_within_session[ns].append(b_set)
                    played_within_session[ew].append(b_set)
                    board_set_usage[(sess_num, b_set)].append(
                        (tourn_num, tour_num, t_i + 1, ns, ew)
                    )

                rotations.append(
                    SectionTourSchedule(
                        global_index=global_idx,
                        session=sess_num,
                        tournament=tourn_num,
                        tour=tour_num,
                        tables=tuple(table_assignments),
                        bye_teams=bye_tuple,
                    )
                )

        # Comptabiliser d'éventuelles répétitions intra-séance (doit toujours être 0)
        for tid in range(1, n + 1):
            lst = played_within_session[tid]
            total_repeats_within_session += len(lst) - len(set(lst))

    team_stats: List[TeamStats] = []
    max_imbalance = 0
    for tid in range(1, n + 1):
        matches_cnt = ns_count[tid] + ew_count[tid]
        imbal = abs(ns_count[tid] - ew_count[tid])
        if imbal > max_imbalance:
            max_imbalance = imbal
        team_stats.append(
            TeamStats(
                team_id=tid,
                team_name=config.get_team_name(tid),
                matches_played=matches_cnt,
                boards_played=matches_cnt * boards_per_table,
                distinct_opponents=len(opponents_seen[tid]),
                ns_count=ns_count[tid],
                ew_count=ew_count[tid],
                bye_count=bye_count[tid],
                board_repeats_within_session=0,
                tournaments_visited=tuple(sorted(teams_tournaments[tid])),
            )
        )

    all_boards = [ts.boards_played for ts in team_stats]
    all_opp = [ts.distinct_opponents for ts in team_stats]
    off_diag = [meeting_matrix[i][j] for i in range(n) for j in range(i + 1, n)]
    max_b_used = max((sec.board_sets_used for sec in sections), default=0)
    total_tours_sum = sum(actual_tours_per_sess)

    if config.movement_mode == MovementMode.MITCHELL and k_eff == 1 and total_tours_sum > (n // 2):
        notes.append(
            "En mouvement Mitchell strict à 1 seul tournoi, les lignes NS et EO sont fixes. "
            "Le mode « Optimisé » permet de rencontrer davantage d'adversaires."
        )

    stats = TournamentStats(
        effective_tournaments=k_eff,
        group_sizes=group_sizes,
        boards_per_table=boards_per_table,
        tours_per_session=tuple(actual_tours_per_sess),
        total_tours_per_team=total_tours_sum,
        total_active_tables=n // 2,
        available_board_sets_per_series=e_avail,
        max_board_sets_used_in_series=max_b_used,
        min_boards_played=min(all_boards),
        max_boards_played=max(all_boards),
        avg_boards_played=sum(all_boards) / len(all_boards),
        min_distinct_opponents=min(all_opp),
        max_distinct_opponents=max(all_opp),
        avg_distinct_opponents=sum(all_opp) / len(all_opp),
        theoretical_max_opponents=min(n - 1, total_tours_sum),
        max_pair_meetings=max(off_diag) if off_diag else 0,
        min_pair_meetings=min(off_diag) if off_diag else 0,
        total_board_repeats_within_session=total_repeats_within_session,
        max_ns_ew_imbalance=max_imbalance,
        notes=tuple(notes),
    )

    return TournamentSchedule(
        config=config,
        sections=sections,
        rotations=rotations,
        meeting_matrix=meeting_matrix,
        meeting_details=dict(meeting_details),
        team_stats=team_stats,
        stats=stats,
        board_set_usage=dict(sorted(board_set_usage.items())),
    )


def generate_tournament(config: TournamentConfig) -> TournamentSchedule:
    """Optimise le nombre de donnes/table (2 ou 3) et de tours par séance, puis planifie tout le tournoi."""
    config.validate()
    n = config.num_teams

    if n < 2:
        stats = TournamentStats(
            effective_tournaments=0,
            group_sizes=(1,),
            boards_per_table=2,
            tours_per_session=tuple(0 for _ in range(config.num_sessions)),
            total_tours_per_team=0,
            total_active_tables=0,
            available_board_sets_per_series=config.available_boards // 2,
            max_board_sets_used_in_series=0,
            min_boards_played=0,
            max_boards_played=0,
            avg_boards_played=0.0,
            min_distinct_opponents=0,
            max_distinct_opponents=0,
            avg_distinct_opponents=0.0,
            theoretical_max_opponents=0,
            max_pair_meetings=0,
            min_pair_meetings=0,
            total_board_repeats_within_session=0,
            max_ns_ew_imbalance=0,
            notes=("Il faut au minimum 2 équipes pour constituer 1 table de jeu.",),
        )
        ts = TeamStats(
            team_id=1,
            team_name=config.get_team_name(1),
            matches_played=0,
            boards_played=0,
            distinct_opponents=0,
            ns_count=0,
            ew_count=0,
            bye_count=0,
            board_repeats_within_session=0,
            tournaments_visited=(),
        )
        return TournamentSchedule(
            config=config,
            sections=[],
            rotations=[],
            meeting_matrix=[[0]],
            meeting_details={},
            team_stats=[ts],
            stats=stats,
            board_set_usage={},
        )

    group_sizes = compute_group_sizes(n, config.num_tournaments)
    t_max = max(sz // 2 for sz in group_sizes)

    candidates: List[Tuple[Tuple[int, int, float, int, int], TournamentSchedule]] = []
    for b_per_table in (2, 3):
        sched = _simulate_for_boards_per_table(config, b_per_table)
        st = sched.stats
        no_extra_relay = 1 if (t_max * b_per_table <= config.available_boards) else 0
        # Priorité :
        # 1) Pas de relais forcé par manque de paquets
        # 2) Maximiser les donnes jouées par chaque équipe (sans dépasser target)
        # 3) Maximiser la moyenne d'adversaires distincts rencontrés
        # 4) Plus grand nombre de tours
        score = (
            no_extra_relay,
            st.min_boards_played,
            round(st.avg_boards_played, 4),
            round(st.avg_distinct_opponents, 4),
            st.total_tours_per_team,
        )
        candidates.append((score, sched))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]
