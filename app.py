
from flask import Flask, jsonify, request, render_template
import json
import os
import threading
from datetime import datetime, timezone
from statistics import median

import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL")

PLATEFORMES = ["1WIN", "1XBET"]

JEUX = [
    "Aviator",
    "JetX",
    "Spaceman",
    "Lucky Jet",
    "Aviatrix",
    "Tropicana",
    "Astronaut"
]

FICHIER = "crash_history.json"

_db_initialisee = False
_db_lock = threading.Lock()


def connexion():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL n'est pas configurée sur Render.")

    return psycopg2.connect(
        DATABASE_URL,
        sslmode="require",
        connect_timeout=15
    )


def donnees_vides():
    return {
        plateforme: {jeu: [] for jeu in JEUX}
        for plateforme in PLATEFORMES
    }


def charger_ancien_json():
    donnees = donnees_vides()

    if not os.path.exists(FICHIER):
        return donnees

    try:
        with open(FICHIER, "r", encoding="utf-8") as fichier:
            anciennes = json.load(fichier)

        if not isinstance(anciennes, dict):
            return donnees

        if "1WIN" in anciennes or "1XBET" in anciennes:
            for plateforme in PLATEFORMES:
                contenu = anciennes.get(plateforme, {})

                if not isinstance(contenu, dict):
                    continue

                for jeu in JEUX:
                    resultats = contenu.get(jeu, [])

                    if isinstance(resultats, list):
                        donnees[plateforme][jeu] = resultats
        else:
            for jeu in JEUX:
                resultats = anciennes.get(jeu, [])

                if isinstance(resultats, list):
                    donnees["1XBET"][jeu] = resultats

        return donnees

    except (json.JSONDecodeError, OSError):
        return donnees


def initialiser_base():
    global _db_initialisee

    if _db_initialisee:
        return

    with _db_lock:
        if _db_initialisee:
            return

        with connexion() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crash_results (
                        id BIGSERIAL PRIMARY KEY,
                        plateforme VARCHAR(20) NOT NULL,
                        jeu VARCHAR(50) NOT NULL,
                        multiplicateur DOUBLE PRECISION NOT NULL,
                        date_resultat TIMESTAMPTZ NOT NULL,
                        source VARCHAR(100) NOT NULL DEFAULT 'Saisie manuelle'
                    )
                """)

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crash_migrations (
                        nom VARCHAR(100) PRIMARY KEY,
                        date_migration TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                """)

                cur.execute("""
                    CREATE INDEX IF NOT EXISTS
                    idx_crash_results_plateforme_jeu
                    ON crash_results (plateforme, jeu, id)
                """)

                # Importer l'ancien JSON une seule fois s'il existe.
                cur.execute("""
                    SELECT nom
                    FROM crash_migrations
                    WHERE nom = %s
                """, ("ancien_json_importe",))

                migration_deja_faite = cur.fetchone() is not None

                if not migration_deja_faite and os.path.exists(FICHIER):
                    anciennes = charger_ancien_json()

                    for plateforme in PLATEFORMES:
                        for jeu in JEUX:
                            for resultat in anciennes[plateforme][jeu]:
                                try:
                                    multiplicateur = float(
                                        resultat["multiplicateur"]
                                    )

                                    if not 1 <= multiplicateur <= 1000000:
                                        continue

                                    date_texte = resultat.get("date")

                                    try:
                                        date_resultat = datetime.fromisoformat(
                                            date_texte.replace("Z", "+00:00")
                                        ) if date_texte else datetime.now(timezone.utc)

                                        if date_resultat.tzinfo is None:
                                            date_resultat = date_resultat.replace(
                                                tzinfo=timezone.utc
                                            )
                                    except (ValueError, TypeError, AttributeError):
                                        date_resultat = datetime.now(timezone.utc)

                                    source = resultat.get(
                                        "source",
                                        "Import ancien historique"
                                    )

                                    cur.execute("""
                                        INSERT INTO crash_results
                                        (plateforme, jeu, multiplicateur,
                                         date_resultat, source)
                                        VALUES (%s, %s, %s, %s, %s)
                                    """, (
                                        plateforme,
                                        jeu,
                                        multiplicateur,
                                        date_resultat,
                                        source
                                    ))

                                except (TypeError, ValueError, KeyError):
                                    continue

                    cur.execute("""
                        INSERT INTO crash_migrations (nom)
                        VALUES (%s)
                        ON CONFLICT (nom) DO NOTHING
                    """, ("ancien_json_importe",))

        _db_initialisee = True


def plateforme_valide(plateforme):
    return plateforme in PLATEFORMES


def jeu_valide(jeu):
    return jeu in JEUX


def charger_resultats(plateforme, jeu):
    initialiser_base()

    with connexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT multiplicateur, date_resultat, source
                FROM crash_results
                WHERE plateforme = %s AND jeu = %s
                ORDER BY id ASC
            """, (plateforme, jeu))

            lignes = cur.fetchall()

    resultats = []

    for ligne in lignes:
        resultats.append({
            "multiplicateur": float(ligne["multiplicateur"]),
            "date": ligne["date_resultat"].isoformat(),
            "source": ligne["source"]
        })

    return resultats


def extraire_valeurs(resultats):
    valeurs = []

    for resultat in resultats:
        try:
            valeur = float(resultat["multiplicateur"])

            if 1 <= valeur <= 1000000:
                valeurs.append(valeur)

        except (TypeError, ValueError, KeyError):
            continue

    return valeurs


def calculer_statistiques(plateforme, jeu):
    resultats = charger_resultats(plateforme, jeu)
    valeurs = extraire_valeurs(resultats)

    total = len(valeurs)

    if total == 0:
        return {
            "plateforme": plateforme,
            "jeu": jeu,
            "total": 0,
            "moyenne": None,
            "minimum": None,
            "maximum": None,
            "dernier": None,
            "estimation": None,
            "pourcentage_2x": None,
            "confiance_donnees": "Insuffisante",
            "source": "Historique enregistré dans PostgreSQL",
            "collecteur_connecte": False
        }

    recentes = valeurs[-100:]
    estimation = round(median(recentes), 2)

    nombre_superieur_2x = sum(
        1 for valeur in valeurs if valeur >= 2
    )

    pourcentage = round(
        (nombre_superieur_2x / total) * 100,
        1
    )

    if total < 30:
        confiance = "Faible"
    elif total < 100:
        confiance = "Moyenne"
    else:
        confiance = "Échantillon important"

    return {
        "plateforme": plateforme,
        "jeu": jeu,
        "total": total,
        "moyenne": round(sum(valeurs) / total, 2),
        "minimum": round(min(valeurs), 2),
        "maximum": round(max(valeurs), 2),
        "dernier": round(valeurs[-1], 2),
        "estimation": estimation,
        "pourcentage_2x": pourcentage,
        "confiance_donnees": confiance,
        "source": "Historique enregistré dans PostgreSQL",
        "collecteur_connecte": False
    }


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/api/status")
def status():
    try:
        initialiser_base()

        return jsonify({
            "application": "CRASH PREDICTOR PRO",
            "status": "OK",
            "version": "5.0",
            "base_de_donnees": "PostgreSQL Neon",
            "plateformes": PLATEFORMES,
            "jeux": JEUX,
            "collecteur_connecte": False,
            "source_donnees": "Saisie des résultats",
            "automatisation": "Non configurée"
        })

    except Exception as erreur:
        return jsonify({
            "application": "CRASH PREDICTOR PRO",
            "status": "ERREUR",
            "erreur": str(erreur)
        }), 503


@app.route("/api/jeux")
def liste_jeux():
    return jsonify({"jeux": JEUX})


@app.route("/api/plateformes")
def liste_plateformes():
    return jsonify({"plateformes": PLATEFORMES})


@app.route("/api/historique/<plateforme>/<jeu>")
def historique_plateforme_jeu(plateforme, jeu):
    if not plateforme_valide(plateforme) or not jeu_valide(jeu):
        return jsonify({"erreur": "Plateforme ou jeu inconnu"}), 404

    try:
        return jsonify(charger_resultats(plateforme, jeu))
    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


@app.route("/api/statistiques/<plateforme>/<jeu>")
def statistiques_plateforme_jeu(plateforme, jeu):
    if not plateforme_valide(plateforme) or not jeu_valide(jeu):
        return jsonify({"erreur": "Plateforme ou jeu inconnu"}), 404

    try:
        return jsonify(calculer_statistiques(plateforme, jeu))
    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


@app.route("/api/ajouter", methods=["POST"])
def ajouter_resultat():
    contenu = request.get_json(silent=True) or {}

    plateforme = contenu.get("plateforme", "1XBET")
    jeu = contenu.get("jeu")
    multiplicateur = contenu.get("multiplicateur")

    if not plateforme_valide(plateforme):
        return jsonify({"erreur": "Plateforme inconnue"}), 400

    if not jeu_valide(jeu):
        return jsonify({"erreur": "Jeu inconnu"}), 400

    try:
        multiplicateur = float(multiplicateur)
    except (TypeError, ValueError):
        return jsonify({"erreur": "Multiplicateur invalide"}), 400

    if not 1 <= multiplicateur <= 1000000:
        return jsonify({"erreur": "Multiplicateur hors limites"}), 400

    date_resultat = datetime.now(timezone.utc)

    try:
        initialiser_base()

        with connexion() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO crash_results
                    (plateforme, jeu, multiplicateur, date_resultat, source)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                """, (
                    plateforme,
                    jeu,
                    multiplicateur,
                    date_resultat,
                    "Saisie manuelle"
                ))

                nouvel_id = cur.fetchone()[0]

        resultat = {
            "id": nouvel_id,
            "multiplicateur": multiplicateur,
            "date": date_resultat.isoformat(),
            "source": "Saisie manuelle"
        }

        return jsonify({
            "message": "Résultat enregistré dans PostgreSQL",
            "plateforme": plateforme,
            "jeu": jeu,
            "resultat": resultat
        })

    except Exception as erreur:
        return jsonify({
            "erreur": "Impossible d'enregistrer le résultat dans PostgreSQL.",
            "details": str(erreur)
        }), 503


# Compatibilité avec les anciennes adresses API
@app.route("/api/historique/<jeu>")
def ancien_historique(jeu):
    if not jeu_valide(jeu):
        return jsonify({"erreur": "Jeu inconnu"}), 404

    try:
        return jsonify(charger_resultats("1XBET", jeu))
    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


@app.route("/api/statistiques/<jeu>")
def anciennes_statistiques(jeu):
    if not jeu_valide(jeu):
        return jsonify({"erreur": "Jeu inconnu"}), 404

    try:
        return jsonify(calculer_statistiques("1XBET", jeu))
    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


@app.route("/api/historique")
def historique_general():
    try:
        historique = []

        for plateforme in PLATEFORMES:
            for jeu in JEUX:
                resultats = charger_resultats(plateforme, jeu)

                for resultat in resultats:
                    historique.append({
                        "plateforme": plateforme,
                        "jeu": jeu,
                        **resultat
                    })

        return jsonify(historique)

    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


@app.route("/api/statistiques")
def statistiques_generales():
    try:
        resultat = {}

        for plateforme in PLATEFORMES:
            resultat[plateforme] = {}

            for jeu in JEUX:
                resultat[plateforme][jeu] = calculer_statistiques(
                    plateforme,
                    jeu
                )

        return jsonify(resultat)

    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 503


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
