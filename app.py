
from flask import Flask, jsonify, request, render_template
import json
import os
from datetime import datetime, timezone
from statistics import median

app = Flask(__name__)

FICHIER = "crash_history.json"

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


def donnees_vides():
    return {
        plateforme: {jeu: [] for jeu in JEUX}
        for plateforme in PLATEFORMES
    }


def charger_donnees():
    donnees = donnees_vides()

    if not os.path.exists(FICHIER):
        return donnees

    try:
        with open(FICHIER, "r", encoding="utf-8") as fichier:
            anciennes = json.load(fichier)

        if not isinstance(anciennes, dict):
            return donnees

        # Nouveau format : plateforme puis jeu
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
            # Ancien format : les données existantes
            # sont conservées dans 1XBET.
            for jeu in JEUX:
                resultats = anciennes.get(jeu, [])
                if isinstance(resultats, list):
                    donnees["1XBET"][jeu] = resultats

        return donnees

    except (json.JSONDecodeError, OSError):
        return donnees


def sauvegarder_donnees(donnees):
    temporaire = FICHIER + ".tmp"

    with open(temporaire, "w", encoding="utf-8") as fichier:
        json.dump(
            donnees,
            fichier,
            indent=4,
            ensure_ascii=False
        )

    os.replace(temporaire, FICHIER)


def plateforme_valide(plateforme):
    return plateforme in PLATEFORMES


def jeu_valide(jeu):
    return jeu in JEUX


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
    donnees = charger_donnees()
    resultats = donnees[plateforme][jeu]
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
            "source": "Historique enregistré",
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
        "source": "Historique enregistré",
        "collecteur_connecte": False
    }


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/api/status")
def status():
    return jsonify({
        "application": "CRASH PREDICTOR PRO",
        "status": "OK",
        "version": "4.0",
        "plateformes": PLATEFORMES,
        "jeux": JEUX,
        "collecteur_connecte": False,
        "source_donnees": "Saisie des résultats",
        "automatisation": "Non configurée"
    })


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

    donnees = charger_donnees()

    return jsonify(donnees[plateforme][jeu])


@app.route("/api/statistiques/<plateforme>/<jeu>")
def statistiques_plateforme_jeu(plateforme, jeu):
    if not plateforme_valide(plateforme) or not jeu_valide(jeu):
        return jsonify({"erreur": "Plateforme ou jeu inconnu"}), 404

    return jsonify(calculer_statistiques(plateforme, jeu))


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

    donnees = charger_donnees()

    resultat = {
        "multiplicateur": multiplicateur,
        "date": datetime.now(timezone.utc).isoformat(),
        "source": "Saisie manuelle"
    }

    donnees[plateforme][jeu].append(resultat)
    sauvegarder_donnees(donnees)

    return jsonify({
        "message": "Résultat enregistré",
        "plateforme": plateforme,
        "jeu": jeu,
        "resultat": resultat
    })


# Compatibilité avec les anciennes adresses API
@app.route("/api/historique/<jeu>")
def ancien_historique(jeu):
    if not jeu_valide(jeu):
        return jsonify({"erreur": "Jeu inconnu"}), 404

    donnees = charger_donnees()
    return jsonify(donnees["1XBET"][jeu])


@app.route("/api/statistiques/<jeu>")
def anciennes_statistiques(jeu):
    if not jeu_valide(jeu):
        return jsonify({"erreur": "Jeu inconnu"}), 404

    return jsonify(calculer_statistiques("1XBET", jeu))


@app.route("/api/historique")
def historique_general():
    donnees = charger_donnees()
    historique = []

    for plateforme in PLATEFORMES:
        for jeu in JEUX:
            for resultat in donnees[plateforme][jeu]:
                historique.append({
                    "plateforme": plateforme,
                    "jeu": jeu,
                    **resultat
                })

    return jsonify(historique)


@app.route("/api/statistiques")
def statistiques_generales():
    resultat = {}

    for plateforme in PLATEFORMES:
        resultat[plateforme] = {}

        for jeu in JEUX:
            resultat[plateforme][jeu] = calculer_statistiques(
                plateforme,
                jeu
            )

    return jsonify(resultat)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
