# SmartGrid Analytics
[Ouvrir le notebook dans Google Colab](https://colab.research.google.com/github/Houndjoisaacetonam/smartgrid-analytics/blob/main/notebooks/SmartGrid_Analytics_Colab.ipynb)

Projet de Master 2 Data Science (IMSP, 2025-2026), cours « Systèmes informatiques et Big Data
Analytics » de Dr Elvire HOUSSOU. Réalisé par **ATIN Caleb** et **HOUNDJO Isaac**.

Chaîne décisionnelle complète pour un distributeur d'électricité équipé de compteurs
intelligents : du stockage NoSQL des mesures (Cassandra, Redis) à l'entrepôt de données
PostgreSQL en flocon, puis aux tableaux de bord Power BI.

```
Compteurs (simulation) ──► Cassandra (mesures) ──┐
                     └──► Redis (temps réel)     │
CSV clients / tarifs / météo ────────────────────┼──► ETL Python ──► staging ──► dw (flocon)
                                                 │                               │
                                                 │                     dm (vues matérialisées)
                                                 │                               │
                                                 └──────────────► Power BI ◄─────┘
```

## Contenu du dépôt

| Dossier / fichier | Rôle |
|---|---|
| `notebooks/SmartGrid_Analytics_Colab.ipynb` | Exécution complète dans Google Colab (installation comprise) |
| `config.py` | Paramètres (volumes, dates, connexions), surchargeables par variables d'environnement |
| `simulation/generer_donnees.py` | Génération des données (option B : 500 compteurs, 2 ans, anomalies injectées) |
| `referentiels/jours_feries_benin.csv` | Jours fériés 2024-2026 |
| `nosql_cassandra/` | Schéma CQL (une table par requête), insertions d'exemple, requêtes Q1-Q4, chargeur Python |
| `nosql_redis/` | Script de commandes Redis et rejeu temps réel d'une journée |
| `sql/01_staging.sql` | Zone de préparation (tables UNLOGGED) |
| `sql/02_dw_ddl.sql` | Entrepôt en flocon, Fait_Consommation partitionnée par mois, SCD 2, etl_log |
| `sql/03_dim_date_temps.sql` | Génération de Dim_Date et Dim_Temps |
| `sql/04_procedures_chargement.sql` | Fonctions de chargement : dimensions, SCD 2, faits |
| `sql/05_datamarts.sql` | Magasins de données (vues matérialisées par domaine) |
| `sql/06_requetes_olap.sql` | Requêtes OLAP R1 à R5 (ROLLUP, CUBE, CORR, RANK, fenêtre glissante) |
| `sql/07_performance.sql` | R6 : EXPLAIN ANALYZE avec et sans vue matérialisée, élagage de partitions |
| `etl/` | ETL incrémental : extraction, transformation, chargement, contrôle qualité |
| `analyses/` | Exécution des requêtes depuis Python, export Parquet pour Power BI |
| `powerbi/` | Mesures DAX, guide de construction, `SmartGrid.pbix`, export PDF des 3 pages (`SmartGrid_tableau_de_bord.pdf`) et captures |
| `docs/` | Fiches KPI, dictionnaire de données, modèle dbdiagram.io |
| `docker-compose.yml` | Environnement local équivalent (Cassandra, Redis, PostgreSQL, Metabase) |
| `livrables/` | Rapport (Word) et note de synthèse d'une page |

## Consulter les résultats sans rien exécuter

- Rapport et note de synthèse : `livrables/` (Word et PDF).
- Tableau de bord : `powerbi/SmartGrid.pbix` (Power BI Desktop) ou son export `powerbi/SmartGrid_tableau_de_bord.pdf`.
- Rapports de contrôle qualité de l'ETL et chiffres clés : `sorties/`.

Les données simulées (`data/`) et les exports Parquet ne sont pas versionnés : ils sont
régénérés à l'identique (graine fixe) par le notebook.

## Exécution dans Google Colab (méthode utilisée)

1. Ouvrir `notebooks/SmartGrid_Analytics_Colab.ipynb` dans Colab (Fichier > Importer un notebook).
2. Dans la cellule 3, renseigner l'adresse du dépôt GitHub (`DEPOT_GIT`) ou laisser vide pour
   téléverser l'archive du projet.
3. Exécution > Tout exécuter. La première cellule installe Java 11, Cassandra 4.1, Redis et
   PostgreSQL 16 ; aucune installation n'est nécessaire sur le poste.
4. La dernière cellule télécharge `powerbi_smartgrid.zip` (fichiers Parquet) à ouvrir dans
   Power BI Desktop (voir `powerbi/guide_powerbi.md`).

## Exécution locale avec Docker

```bash
docker compose up -d                       # Cassandra met 1 à 2 minutes à démarrer
pip install -r requirements.txt
python simulation/generer_donnees.py       # données dans data/brut
python nosql_cassandra/charger_cassandra.py
grep -v "^#" nosql_redis/commandes_redis.txt | docker exec -i sg-redis redis-cli
python nosql_redis/temps_reel.py
python etl/run_etl.py --init --jusqua 2025-06-30   # 1re exécution
python etl/run_etl.py                              # exécution incrémentale suivante
psql -h 127.0.0.1 -U postgres -d smartgrid -f sql/05_datamarts.sql
psql -h 127.0.0.1 -U postgres -d smartgrid -f sql/06_requetes_olap.sql
python analyses/export_powerbi.py
```

Sans Cassandra, l'ETL peut lire directement les fichiers de la simulation :
`SG_SOURCE_MESURES=fichiers python etl/run_etl.py`.

## Points clés

- **Cassandra** : tables conçues à partir des requêtes ; partition (compteur, jour) de 48 lignes
  au plus pour la courbe de charge ; lots UNLOGGED limités à une partition.
- **Redis** : Hash (dernière mesure), clés avec TTL de 24 h (alertes), Sorted Set (classement),
  INCR / DECR (coupures en cours).
- **Entrepôt** : flocon (client -> type, zone -> région), Fait_Consommation en snapshot
  périodique partitionnée par mois, Fait_Incidents transactionnelle, SCD 2 sur le statut du
  compteur et sur le tarif.
- **ETL** : incrémental grâce au filigrane de `dw.etl_log`, rejouable (suppression puis
  rechargement de la période), interpolation des trous courts, imputation des trous longs,
  correction des valeurs aberrantes, rapport qualité automatique (`sorties/`).
- **Décisionnel** : 9 KPI documentés, 5 requêtes OLAP, mesure de performance, mesures DAX,
  3 tableaux de bord (stratégique, tactique, opérationnel), note de synthèse.
