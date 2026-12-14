"""Paramètres communs du projet SmartGrid Analytics.

Toutes les valeurs peuvent être surchargées par des variables d'environnement,
ce qui permet d'utiliser le même code dans Google Colab, avec Docker Compose
ou sur un poste local.
"""
import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent

# --- Simulation -------------------------------------------------------------
NB_COMPTEURS = int(os.getenv("SG_NB_COMPTEURS", "500"))
DATE_DEBUT = os.getenv("SG_DATE_DEBUT", "2024-01-01")
DATE_FIN = os.getenv("SG_DATE_FIN", "2025-12-31")
GRAINE = int(os.getenv("SG_GRAINE", "2026"))

DOSSIER_DONNEES = Path(os.getenv("SG_DONNEES", RACINE / "data"))
DOSSIER_BRUT = DOSSIER_DONNEES / "brut"            # fichiers produits par la simulation
DOSSIER_MESURES = DOSSIER_BRUT / "mesures"         # un fichier CSV compressé par mois
DOSSIER_SORTIES = Path(os.getenv("SG_SORTIES", RACINE / "sorties"))

# --- Cassandra ----------------------------------------------------------------
CASSANDRA_HOTES = os.getenv("SG_CASSANDRA_HOTES", "127.0.0.1").split(",")
CASSANDRA_PORT = int(os.getenv("SG_CASSANDRA_PORT", "9042"))
CASSANDRA_KEYSPACE = os.getenv("SG_CASSANDRA_KEYSPACE", "smartgrid")
CASSANDRA_CONCURRENCE = int(os.getenv("SG_CASSANDRA_CONCURRENCE", "64"))

# --- Redis --------------------------------------------------------------------
REDIS_HOTE = os.getenv("SG_REDIS_HOTE", "127.0.0.1")
REDIS_PORT = int(os.getenv("SG_REDIS_PORT", "6379"))

# --- PostgreSQL ---------------------------------------------------------------
PG = {
    "host": os.getenv("SG_PG_HOTE", "127.0.0.1"),
    "port": int(os.getenv("SG_PG_PORT", "5432")),
    "dbname": os.getenv("SG_PG_BASE", "smartgrid"),
    "user": os.getenv("SG_PG_UTILISATEUR", "postgres"),
    "password": os.getenv("SG_PG_MDP", "postgres"),
}

# Source des mesures pour l'ETL : "cassandra" (normal) ou "fichiers"
# (mode de secours qui lit directement les CSV de la simulation).
SOURCE_MESURES = os.getenv("SG_SOURCE_MESURES", "cassandra")
