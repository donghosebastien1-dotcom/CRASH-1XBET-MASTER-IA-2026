from flask import Flask, jsonify, request, render_template
import json
import os
from datetime import datetime

app = Flask(__name__)

FICHIER = "crash_history.json"

JEUX = [
    "JetX",
    "Spaceman",
    "Lucky Jet",
    "Aviatrix",
    "Tropicana",
    "Astronaut"
]


def charger_donnees():
    if not os.path.exists(FICHIER):
        return {}

    try:
        with open(FICHIER, "r", encoding="utf-8") as fichier:
            donnees = json.load(fichier)
            return donnees if isinstance(donnees, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def sauvegarder_donnees(donnees):
    with open(FICHIER, "w", encoding="utf-8") as fichier:
        json.dump(donnees, fichier, indent=4, ensure_ascii=False)


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/api/status")
def status():
    return jsonify({
        "application": "CRASH 1XBET MASTER IA 2026",
        "status": "OK",
        "version": "3.0",
        "collecteur_connecte": False,
        "source_donnees": "Non configurée",
        "jeux": JEUX
    })


@app.route("/api/jeux")
def liste_jeux():
    return jsonify({
        "jeux": JEUX
    })


@app.route("/api/historique")
def historique_general():
    donnees = charger_donnees()
    historique = []

    for jeu, resultats in donnees.items():
        if isinstance(resultats, list):
            for resultat in resultats:
                if isinstance(resultat, dict):
                    historique.append({
                        "jeu": jeu,
                        **resultat
                    })

    return jsonify(historique)


@app.route("/api/historique/<jeu>")
def historique_jeu(jeu):
    donnees = charger_donnees()

    if jeu not in JEUX:
        return jsonify({
            "erreur": "Jeu inconnu",
            "jeux_disponibles": JEUX
        }), 404

    return jsonify(donnees.get(jeu, []))


@app.route("/api/ajouter", methods=["POST"])
def ajouter_resultat():
    donnees_requete = request.get_json(silent=True) or {}

    jeu = donnees_requete.get("jeu")
    multiplicateur = donnees_requete.get("multiplicateur")

    if jeu not in JEUX:
        return jsonify({"erreur": "Jeu inconnu"}), 400

    try:
        multiplicateur = float(multiplicateur)
    except (TypeError, ValueError):
        return jsonify({"erreur": "Multiplicateur invalide"}), 400

    if not 1 <= multiplicateur <= 1000000:
        return jsonify({"erreur": "Multiplicateur hors limites"}), 400

    donnees = charger_donnees()

    if jeu not in donnees or not isinstance(donnees[jeu], list):
        donnees[jeu] = []

    resultat = {
        "multiplicateur": multiplicateur,
        "date": datetime.utcnow().isoformat() + "Z"
    }

    donnees[jeu].append(resultat)
    sauvegarder_donnees(donnees)

    return jsonify({
        "message": "Résultat enregistré",
        "jeu": jeu,
        "resultat": resultat
    })


@app.route("/api/statistiques/<jeu>")
def statistiques_jeu(jeu):
    if jeu not in JEUX:
        return jsonify({"erreur": "Jeu inconnu"}), 404

    donnees = charger_donnees()
    resultats = donnees.get(jeu, [])

    valeurs = []

    for resultat in resultats:
        try:
            valeur = float(resultat["multiplicateur"])
            if valeur >= 1:
                valeurs.append(valeur)
        except (TypeError, ValueError, KeyError):
            continue

    if not valeurs:
        return jsonify({
            "jeu": jeu,
            "total": 0,
            "moyenne": None,
            "minimum": None,
            "maximum": None,
            "message": "Aucun résultat enregistré"
        })

    return jsonify({
        "jeu": jeu,
        "total": len(valeurs),
        "moyenne": round(sum(valeurs) / len(valeurs), 2),
        "minimum": round(min(valeurs), 2),
        "maximum": round(max(valeurs), 2),
        "message": "Statistiques descriptives uniquement"
    })


@app.route("/api/statistiques")
def statistiques_generales():
    donnees = charger_donnees()
    statistiques = {}

    for jeu in JEUX:
        resultats = donnees.get(jeu, [])
        valeurs = []

        for resultat in resultats:
            try:
                valeur = float(resultat["multiplicateur"])
                if valeur >= 1:
                    valeurs.append(valeur)
            except (TypeError, ValueError, KeyError):
                continue

        statistiques[jeu] = {
            "total": len(valeurs),
            "moyenne": round(sum(valeurs) / len(valeurs), 2)
            if valeurs else None
        }

    return jsonify(statistiques)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
    
