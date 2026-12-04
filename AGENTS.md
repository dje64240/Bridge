# AGENTS.md — Guide de reprise pour agent IA et développeur

Ce fichier fournit tout le contexte métier, architectural et technique nécessaire pour reprendre le projet sans historique de conversation.

---

## 1. Objectif du projet

Application Python (**PySide6**) d'organisation et d'optimisation de tournois de bridge.
Elle calcule automatiquement les déplacements de tables, les confrontations entre équipes et la circulation des étuis (paquets de donnes) à partir des contraintes matérielles et temporelles saisies par l'utilisateur.

Langue de l'interface, des docstrings, des commentaires et des messages : **français**.

---

## 2. Règles métier (critiques — ne pas casser)

### Entrées utilisateur (`TournamentConfig`)
1. `num_teams` (`1..100`) : nombre d'équipes (paires de bridge : 2 équipes par table, donc `num_teams // 2` tables actives ; si impair $\ge 3$, 1 équipe en relais/exempt).
2. `num_tournaments` (`1..10`) : nombre de **tournois parallèles simultanés** sur chaque séance.
   - Les équipes sont réparties sur les `K` tournois en privilégiant des effectifs **pairs** afin d'éviter les relais inutiles (`compute_group_sizes`, ex. `64` équipes sur `3` tournois $\rightarrow$ `(22, 22, 20)` = `11, 11, 10` tables).
   - Chaque tournoi parallèle joue avec **une copie identique de la série de donnes** de la séance (avec `K = 3`, il y a `3` séries identiques).
3. `num_sessions` (`1..10`) : **séances** (notion temporelle ; détermine le découpage de la durée).
   - **Renouvellement des cartes** : les `available_boards` paquets sont remélangés/renouvelés à chaque nouvelle séance.
   - **Brassage inter-séances** : entre deux séances, les équipes changent de tournoi parallèle afin de rencontrer un maximum d'équipes différentes sur l'ensemble du champ (`_partition_teams_for_session`).
4. `target_boards_per_team` (`10..120`) : nombre total de donnes visé par équipe sur l'ensemble des séances.
5. `available_boards` (`24..40`) : nombre de paquets de cartes physiques disponibles par série (et par séance).
6. `movement_mode` (`MovementMode`) : `OPTIMAL` (par défaut), `HOWELL_PIVOT`, ou `MITCHELL`.

### Paramètres calculés automatiquement (lecture seule dans l'UI)
L'utilisateur **ne saisit pas** le nombre de donnes par table ni le nombre de tours :
- `boards_per_table` : choisi automatiquement entre **`2` ou `3` strictement** (jamais `1` ni `4+`).
- `tours_per_session` : calculé et harmonisé entre tous les tournois parallèles d'une même séance.
- `active_tables_total` : `num_teams // 2` (`num_teams / 2.0` affiché si impair).

### Objectifs d'optimisation et invariants stricts
1. **Zéro répétition intra-séance** : une équipe ne joue jamais deux fois le même étui au cours d'une même séance (`total_board_repeats_within_session == 0`).
2. **Budget d'étuis respecté** : à tout tour d'un tournoi parallèle, chaque table occupe un étui distinct parmi `1 .. (available_boards // boards_per_table)` ; deux tables d'un même tournoi ne peuvent pas utiliser le même étui simultanément.
3. **Maximisation** :
   - Éviter les relais forcés par manque de paquets simultanés (`T_max * boards_per_table <= available_boards` prioritaire).
   - Maximiser le nombre de donnes jouées par chaque équipe (jusqu'à `target_boards_per_team`).
   - Maximiser le nombre d'adversaires distincts rencontrés sur l'ensemble du champ.
   - Équilibrer les positions **Nord-Sud / Est-Ouest**.

---

## 3. Architecture du dépôt

```text
Bridge/
├── main.py                              # Point d'entrée GUI (PySide6, style Fusion)
├── requirements.txt                     # PySide6>=6.6.0, pytest>=8.0.0
├── README.md                            # Documentation utilisateur
├── AGENTS.md                            # Ce guide de reprise
├── .gitignore
├── bridge_tournament/
│   ├── __init__.py                      # Exports publics du package
│   ├── models.py                        # Dataclasses immuables + TournamentSchedule
│   ├── algorithms.py                    # Moteur combinatoire & optimiseur principal
│   ├── exporters.py                     # build_team_roadmap, exports CSV et HTML imprimable
│   └── ui/
│       ├── __init__.py
│       ├── main_window.py               # BridgeMainWindow, TeamNamesDialog, KpiCard
│       ├── bridge_table_widget.py       # BridgeTableCard (carte visuelle tapis vert)
│       └── table_models.py              # Modèles QAbstractTableModel (performants)
└── tests/
    └── test_algorithms.py               # Suite pytest (invariants, bornes, exports, GUI offscreen)
```

---

## 4. Fonctionnement interne clé (`algorithms.py`)

- `generate_tournament(config)` :
  - Gère le cas limite `num_teams < 2`.
  - Appelle `_simulate_for_boards_per_table(config, b)` pour `b = 2` et `b = 3`, puis choisit le meilleur candidat selon : `(no_extra_relay, min_boards_played, avg_boards_played, avg_distinct_opponents, total_tours_per_team)`.
- `_simulate_for_boards_per_table(config, boards_per_table)` :
  - Répartit les tours cibles sur les `num_sessions` séances (`target_tours_per_sess`).
  - À chaque séance : brasse les équipes entre les `K` groupes (`_partition_teams_for_session` par glouton + 2-opt minimisant `meeting_matrix`), planifie chaque tournoi via `_schedule_section_session`, puis harmonise tous les tournois de la séance à `min_tours_done`.
  - **Attention** : les compteurs globaux (`ns_count`, `ew_count`, `bye_count`, `meeting_matrix`) ne doivent être incrémentés **qu'après** la troncature à `min_tours_done` (sinon les tours tronqués faussent les statistiques — `_schedule_section_session` reçoit donc des copies `list(ns_count)`).
- `_schedule_section_session(...)` :
  - Si `t_full > e_avail` (pas assez de paquets pour toutes les tables d'un tournoi simultanément) : active au plus `e_avail` tables par tour et place le surplus en relais tournant équitable, avec couplage biparti de Kuhn pour les étuis.
  - En mode `MITCHELL` : `_mitchell_section` (Mitchell impair ou Skip-Mitchell pour `T` pair).
  - En modes `OPTIMAL` / `HOWELL_PIVOT` :
    1. Carré de Room cyclique exact (`_find_room_square_adder`) si `n_g >= 8` pair et `e_avail >= n_g - 1` et `target_tours <= n_g - 1`.
    2. Multi-essais sur factorisation de Berger (`_berger_cycle`) sélectionnant les tours à plus faible chevauchement avec `meeting_matrix` + couplage biparti borné à `e_avail` (`_pack_boards_capped`, bitmasks + algorithme de Kuhn avec heuristique MRV).
    3. Repli automatique sur `_mitchell_section` lorsque `e_avail` est trop proche de `t_full` pour un Howell non structuré (ex. `T = 11` tables avec `E = 12` étuis).
- `_orient_and_place_tables(...)` : répartit les matchs sur les tables `1..T` par glouton + 2-opt (évite de rester deux tours de suite à la même table) et équilibre Nord-Sud / Est-Ouest.

---

## 5. Conventions d'interface (`ui/`)

- Tous les tableaux volumineux utilisent `QTableView` + `QAbstractTableModel` ([table_models.py](file:///d:/work/Perso/Bridge/bridge_tournament/ui/table_models.py)) pour rester instantanés jusqu'à `100` équipes / `120` donnes / `10` séances. Ne pas les remplacer par `QTableWidget` avec boucles d'items.
- Dans [main_window.py](file:///d:/work/Perso/Bridge/bridge_tournament/ui/main_window.py), les changements de sliders passent par un `QTimer` anti-rebond (`160 ms`) avant `recompute_tournament()`.
- Lorsque `num_teams * total_tours_per_team > 8000`, le filtre de l'onglet « Mouvement des Équipes » bascule automatiquement sur l'Équipe 1 par défaut pour éviter de charger inutilement des dizaines de milliers de lignes.

---

## 6. Commandes de développement et vérification

Environnement vérifié avec Python 3.14, PySide6 et pytest :

```powershell
# Installer les dépendances
pip install -r requirements.txt

# Lancer l'application
python main.py

# Exécuter toute la suite de tests (incluant le test GUI offscreen)
python -m pytest -v
```

### État actuel vérifié
- `python -m pytest -v` : **39 tests passés** (couvre `compute_group_sizes`, validation des bornes, invariants sans répétition sur les 3 modes et configurations jusqu'à `100` équipes × `10` tournois × `10` séances × `120` donnes × `40` paquets, brassage inter-séances, exports CSV/HTML et test GUI `QT_QPA_PLATFORM=offscreen`).

---

## 7. Pistes d'évolution naturelles

Si le projet est repris pour aller plus loin :
- **Saisie et calcul des scores** : saisie des contrats/scores par table et donne, calcul des points de match (MP / pourcentages) ou IMP avec classement unifié ou par section (les étuis étant identiques d'un tournoi parallèle à l'autre dans une même séance, la comparaison inter-tournois est possible).
- **Sauvegarde / chargement de tournoi** : sérialisation JSON de `TournamentConfig` + noms d'équipes + plan généré.
- **Édition des cartons-guides individuels** : impression PDF directe (via `QPrinter` / `QTextDocument`) en complément de l'export HTML actuel.
- **Contrainte de reproductibilité utilisateur** : exposer la graine aléatoire (actuellement déterministe par configuration) si l'arbitre souhaite générer une variante différente à paramètres identiques.
