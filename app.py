
from flask import Flask, render_template, jsonify
from datetime import datetime
from threading import Lock
import os
import json

app = Flask(__name__)

# CONFIGURATION
APP_NAME = "CRASH 1XBET MASTER IA 2026"
VERSION = "2.0"
DATA_FILE = "crash_history.json"

historique = []
verrou = Lock()


# CHARGEMENT DE L'HISTORIQUE
def charger_historique():
    global historique

    if not os.path.exists(DATA_FILE):
        historique = []
        return

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as fichier:
            donnees = json.load(fichier)

        if isinstance(donnees, list):
            historique = [
                item for item in donnees
                if isinstance(item, dict)
                and isinstance(item.get("multiplicateur"), (int, float))
                and item["multiplicateur"] >= 1
            ][-1000:]
        else:
            historique = []

    except (OSError, ValueError):
        historique = []


# SAUVEGARDE DE L'HISTORIQUE
def sauvegarder_historique():
    with open(DATA_FILE, "w", encoding="utf-8") as fichier:
        json.dump(historique, fichier, ensure_ascii=False, indent=2)


# CALCUL DES STATISTIQUES
def analyser_historique():
    valeurs = [
        float(item["multiplicateur"])
        for item in historique
    ]

    if not valeurs:
        return {
            "total": 0,
            "moyenne": None,
            "minimum": None,
            "maximum": None,
            "estimation": None,
            "confiance": "Données insuffisantes"
        }

    moyenne = sum(valeurs) / len(valeurs)

    estimation = None
    confiance = "Données insuffisantes"

    if len(valeurs) >= 30:
        recentes = valeurs[-100:]
        estimation = round(
            sum(recentes) / len(recentes), 2
        )
        confiance = "Indicateur descriptif, non prédictif"

    return {
        "total": len(valeurs),
        "moyenne": round(moyenne, 2),
        "minimum": round(min(valeurs), 2),
        "maximum": round(max(valeurs), 2),
        "estimation": estimation,
        "confiance": confiance
    }


# PAGE PRINCIPALE
@app.route("/")
def accueil():
    return render_template("index.html")


# ETAT DU SERVEUR
@app.route("/api/status")
def status():
    return jsonify({
        "application": APP_NAME,
        "status": "OK",
        "version": VERSION,
        "collecteur_connecte": False,
        "source_donnees": "Non configurée"
    })


# HISTORIQUE
@app.route("/api/historique")
def get_historique():
    with verrou:
        return jsonify(historique[-100:])


# STATISTIQUES
@app.route("/api/statistiques")
def statistiques():
    with verrou:
        resultat = analyser_historique()

    return jsonify(resultat)


# ANALYSE DE LA PROCHAINE MANCHE
@app.route("/api/analyse")
def analyse():
    with verrou:
        resultat = analyser_historique()

    return jsonify({
        "estimation": resultat["estimation"],
        "confiance": resultat["confiance"],
        "total": resultat["total"],
        "message": (
            "Estimation statistique descriptive uniquement. "
            "Le prochain multiplicateur reste inconnu."
        )
    })


# AJOUT INTERNE D'UN RESULTAT
# A connecter ultérieurement à une source de données autorisée.
def ajouter_resultat(multiplicateur):

    valeur = float(multiplicateur)

    if not 1 <= valeur <= 100000:
        raise ValueError("Multiplicateur invalide")

    with verrou:

        historique.append({
            "multiplicateur": round(valeur, 2),
            "date": datetime.utcnow().isoformat() + "Z"
        })

        del historique[:-1000]

        sauvegarder_historique()


# INITIALISATION
charger_historique()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
    
