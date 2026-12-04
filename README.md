# Bridge Mouvements — Optimiseur de Tournois de Bridge

Application Python avec interface graphique (**PySide6**) permettant d'optimiser automatiquement les tournois de bridge en fonction des contraintes matérielles et temporelles.

## Données d'entrée et paramètres calculés

**Entrées configurables :**
- **Nombre d'équipes** : `1` à `100`
- **Nombre de tournois parallèles** : `1` à `10` (répartition équilibrée des tables sur chaque séance, ex. 64 équipes sur 3 tournois → groupes de 22, 22 et 20 équipes)
- **Nombre de séances** : `1` à `10` (notion temporelle ; les paquets de cartes sont renouvelés à chaque nouvelle séance)
- **Nombre de donnes total par équipe** : `10` à `120`
- **Nombre de donnes disponibles (paquets de cartes par série)** : `24` à `40`

**Éléments calculés automatiquement par le logiciel :**
- **Nombre de tables** (`équipes / 2`, avec relais si effectif impair)
- **Répartition des équipes par tournoi**
- **Nombre de donnes par table** (`2` ou `3`)
- **Nombre de tours par séance**

## Optimisation

Le solveur sélectionne automatiquement `(donnes_par_table ∈ {2, 3}, tours_par_séance)` et brasse les équipes entre les tournois parallèles d'une séance à l'autre afin de :
1. **Maximiser le nombre de donnes jouées par chaque équipe** (jusqu'à l'objectif demandé, dans la limite des paquets disponibles par série sans jamais répéter une donne au cours d'une séance).
2. **Maximiser le nombre d'adversaires distincts rencontrés** (brassage 2-opt inter-séances + mouvement de Howell / Berger / carré de Room ou Mitchell en repli si le nombre d'étuis est très contraint).

## Lancement et tests

```bash
pip install -r requirements.txt
python main.py
pytest -v
```

## Documentation technique (reprise du projet)

Voir [AGENTS.md](AGENTS.md) pour l'architecture détaillée, les règles métier, les invariants algorithmiques et les pistes d'évolution (utile pour un développeur ou un agent IA reprenant le dépôt).
