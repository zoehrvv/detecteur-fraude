"""
Détecteur de transactions suspectes - version 2
Auteure : Zoé Paz Henao Hervouet

Ce programme lit un fichier de transactions bancaires (transactions.csv),
signale celles qui ressemblent à de la fraude grâce à 6 règles,
calcule un score de risque par client et produit un rapport HTML.
"""

import csv
import html
from datetime import datetime
from statistics import mean, stdev

# ---------------------------------------------------------------
# 1. RÉGLAGES : les seuils de chaque règle (tu peux les modifier)
# ---------------------------------------------------------------
FICHIER_ENTREE = "transactions.csv"
FICHIER_RAPPORT = "rapport_fraude.html"

FACTEUR_MONTANT = 3        # Règle 1 : alerte si montant > moyenne + 3 écarts-types du client
RAFALE_NB = 5              # Règle 2 : alerte si 5 transactions ou plus...
RAFALE_MINUTES = 10        # ...en 10 minutes
SEUIL_DECLARATION = 1000   # Règle 3 : seuil sous lequel un fraudeur "découpe" ses virements
FRACTION_MARGE = 50        # Montants entre 950 et 999,99 € = juste sous le seuil
FRACTION_NB = 3            # Alerte si 3 virements ou plus juste sous le seuil le même jour
VOYAGE_MINUTES = 120       # Règle 4 : deux pays différents en moins de 2 heures = impossible
NUIT_DEBUT, NUIT_FIN = 0, 5   # Règle 5 : achats entre 0h et 5h59
NOUVEAU_FACTEUR = 2        # Règle 6 : nouveau commerçant ET montant > 2 x la moyenne du client

# Points de risque ajoutés au score du client pour chaque type d'alerte
POIDS = {
    "Montant anormal": 30,
    "Rafale": 35,
    "Fractionnement": 40,
    "Voyage impossible": 40,
    "Achat de nuit": 10,
    "Nouveau commerçant": 15,
}


def euro(montant, decimales=2):
    """Formate un montant à la française : 1 234,56 €"""
    texte = f"{montant:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return f"{texte} €"


# ---------------------------------------------------------------
# 2. LECTURE DU FICHIER
# ---------------------------------------------------------------
def lire_transactions(chemin):
    """Lit le fichier CSV et renvoie une liste de transactions (des dictionnaires)."""
    transactions = []
    with open(chemin, encoding="utf-8") as fichier:
        for ligne in csv.DictReader(fichier):
            ligne["montant"] = float(ligne["montant"])
            ligne["date"] = datetime.strptime(ligne["date"], "%Y-%m-%d %H:%M")
            transactions.append(ligne)
    return transactions


def regrouper_par_client(transactions):
    """Range les transactions par client, dans l'ordre chronologique."""
    clients = {}
    for t in transactions:
        clients.setdefault(t["client_id"], []).append(t)
    for liste in clients.values():
        liste.sort(key=lambda t: t["date"])
    return clients


# ---------------------------------------------------------------
# 3. LES RÈGLES DE DÉTECTION
#    Chaque règle renvoie une liste d'alertes : (transaction, type, explication)
# ---------------------------------------------------------------
def regle_montant_anormal(liste):
    """Règle 1 : un montant très au-dessus des habitudes du client."""
    alertes = []
    montants = [t["montant"] for t in liste]
    moyenne, ecart = mean(montants), stdev(montants)
    for t in liste:
        if t["montant"] > moyenne + FACTEUR_MONTANT * ecart:
            alertes.append((t, "Montant anormal",
                            f"{euro(t['montant'])} alors que la moyenne du client est de {euro(moyenne)}"))
    return alertes


def regle_rafale(liste):
    """Règle 2 : beaucoup de transactions en très peu de temps."""
    for i in range(len(liste) - RAFALE_NB + 1):
        debut, fin = liste[i], liste[i + RAFALE_NB - 1]
        minutes = (fin["date"] - debut["date"]).total_seconds() / 60
        if minutes <= RAFALE_MINUTES:
            return [(debut, "Rafale",
                     f"{RAFALE_NB} transactions en {minutes:.0f} minutes chez {debut['commercant']}")]
    return []


def regle_fractionnement(liste):
    """Règle 3 : plusieurs virements juste sous un seuil, le même jour."""
    alertes = []
    par_jour = {}
    for t in liste:
        if SEUIL_DECLARATION - FRACTION_MARGE <= t["montant"] < SEUIL_DECLARATION:
            par_jour.setdefault(t["date"].date(), []).append(t)
    for jour, ts in par_jour.items():
        if len(ts) >= FRACTION_NB:
            total = sum(t["montant"] for t in ts)
            alertes.append((ts[0], "Fractionnement",
                            f"{len(ts)} opérations juste sous {SEUIL_DECLARATION} € "
                            f"le {jour:%d/%m/%Y} (total {euro(total)})"))
    return alertes


def regle_voyage_impossible(liste):
    """Règle 4 : deux paiements dans deux pays différents, trop rapprochés."""
    alertes = []
    for avant, apres in zip(liste, liste[1:]):
        minutes = (apres["date"] - avant["date"]).total_seconds() / 60
        if avant["pays"] != apres["pays"] and minutes < VOYAGE_MINUTES:
            alertes.append((apres, "Voyage impossible",
                            f"{avant['pays']} puis {apres['pays']} en {minutes:.0f} minutes"))
    return alertes


def regle_achat_nuit(liste):
    """Règle 5 : un achat en pleine nuit."""
    return [(t, "Achat de nuit", f"achat de {euro(t['montant'])} à {t['date']:%H:%M}")
            for t in liste if NUIT_DEBUT <= t["date"].hour <= NUIT_FIN]


def regle_nouveau_commercant(liste):
    """Règle 6 : un gros achat chez un commerçant que le client n'a jamais utilisé."""
    alertes = []
    moyenne = mean(t["montant"] for t in liste)
    deja_vus = set()
    for t in liste:
        if t["commercant"] not in deja_vus and t["montant"] > NOUVEAU_FACTEUR * moyenne:
            alertes.append((t, "Nouveau commerçant",
                            f"première transaction chez {t['commercant']}, "
                            f"pour {euro(t['montant'])}"))
        deja_vus.add(t["commercant"])
    return alertes


REGLES = [regle_montant_anormal, regle_rafale, regle_fractionnement,
          regle_voyage_impossible, regle_achat_nuit, regle_nouveau_commercant]


# ---------------------------------------------------------------
# 4. SCORE DE RISQUE
# ---------------------------------------------------------------
def niveau(score):
    """Traduit un score (0 à 100) en niveau de risque."""
    if score >= 50:
        return "Élevé"
    if score >= 25:
        return "Moyen"
    if score > 0:
        return "Faible"
    return "Aucun"


def analyser(transactions):
    """Applique toutes les règles et calcule le score de chaque client."""
    clients = regrouper_par_client(transactions)
    resultats = []
    for client_id, liste in clients.items():
        alertes = []
        for regle in REGLES:
            alertes.extend(regle(liste))
        score = min(100, sum(POIDS[type_] for _, type_, _ in alertes))
        resultats.append({
            "id": client_id,
            "nom": liste[0]["client_nom"],
            "nb_transactions": len(liste),
            "total": sum(t["montant"] for t in liste),
            "alertes": sorted(alertes, key=lambda a: a[0]["date"]),
            "score": score,
            "niveau": niveau(score),
        })
    resultats.sort(key=lambda r: r["score"], reverse=True)
    return resultats


# ---------------------------------------------------------------
# 5. RAPPORT DANS LE TERMINAL
# ---------------------------------------------------------------
def afficher_rapport(transactions, resultats):
    nb_alertes = sum(len(r["alertes"]) for r in resultats)
    print("=" * 60)
    print("   RAPPORT DE DÉTECTION DE FRAUDE")
    print("=" * 60)
    print(f"Transactions analysées : {len(transactions)}")
    print(f"Clients analysés       : {len(resultats)}")
    print(f"Alertes                : {nb_alertes}\n")
    print("SCORE DE RISQUE PAR CLIENT")
    for r in resultats:
        print(f"  {r['nom']:<15} {r['score']:>3}/100  {r['niveau']}")
    print()
    for r in resultats:
        for t, type_, explication in r["alertes"]:
            print(f"[ALERTE] {t['date']:%d/%m/%Y %H:%M} | {r['nom']} ({r['id']})")
            print(f"         {type_} : {explication}\n")


# ---------------------------------------------------------------
# 6. RAPPORT HTML
# ---------------------------------------------------------------
COULEURS = {"Élevé": "#c0392b", "Moyen": "#e67e22", "Faible": "#f1c40f", "Aucun": "#27ae60"}


def generer_html(transactions, resultats, chemin):
    e = html.escape
    nb_alertes = sum(len(r["alertes"]) for r in resultats)
    nb_eleve = sum(1 for r in resultats if r["niveau"] == "Élevé")
    suspectes = {t["id"]: t["montant"] for r in resultats for t, _, _ in r["alertes"]}
    montant_suspect = sum(suspectes.values())  # chaque transaction comptée une seule fois
    debut = min(t["date"] for t in transactions)
    fin = max(t["date"] for t in transactions)

    lignes_clients = ""
    for r in resultats:
        c = COULEURS[r["niveau"]]
        lignes_clients += f"""
        <tr>
          <td><strong>{e(r['nom'])}</strong><br><span class="muted">{e(r['id'])}</span></td>
          <td>{r['nb_transactions']}</td>
          <td>{euro(r['total'])}</td>
          <td>{len(r['alertes'])}</td>
          <td><div class="barre"><div style="width:{r['score']}%;background:{c}"></div></div>{r['score']}/100</td>
          <td><span class="badge" style="background:{c}">{r['niveau']}</span></td>
        </tr>"""

    lignes_alertes = ""
    toutes = sorted(((t, ty, ex, r) for r in resultats for t, ty, ex in r["alertes"]),
                    key=lambda a: a[0]["date"])
    for t, type_, explication, r in toutes:
        lignes_alertes += f"""
        <tr>
          <td>{t['date']:%d/%m/%Y %H:%M}</td>
          <td>{e(r['nom'])}</td>
          <td><span class="type">{e(type_)}</span></td>
          <td>{e(explication)}</td>
          <td>{euro(t['montant'])}</td>
        </tr>"""

    page = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Rapport de détection de fraude</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; background:#f4f6fa; color:#1f2937; margin:0; padding:32px; }}
  .page {{ max-width:1050px; margin:auto; }}
  h1 {{ margin:0; color:#1e3a8a; }}
  h2 {{ color:#1e3a8a; margin-top:36px; }}
  .muted {{ color:#6b7280; font-size:13px; }}
  .cartes {{ display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-top:24px; }}
  .carte {{ background:white; border-radius:10px; padding:18px; box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .carte .val {{ font-size:28px; font-weight:700; color:#1e3a8a; }}
  table {{ width:100%; border-collapse:collapse; background:white; border-radius:10px; overflow:hidden;
           box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  th {{ background:#1e3a8a; color:white; text-align:left; padding:10px 12px; font-size:13px; }}
  td {{ padding:10px 12px; border-bottom:1px solid #eef0f4; font-size:14px; vertical-align:middle; }}
  .badge {{ color:white; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; }}
  .type {{ background:#eef2ff; color:#1e3a8a; padding:3px 8px; border-radius:6px; font-size:12px; font-weight:600; }}
  .barre {{ display:inline-block; width:90px; height:8px; background:#eef0f4; border-radius:4px;
            margin-right:8px; vertical-align:middle; overflow:hidden; }}
  .barre div {{ height:100%; }}
  footer {{ margin-top:32px; }}
</style>
</head>
<body>
<div class="page">
  <h1>Rapport de détection de fraude</h1>
  <div class="muted">Période analysée : du {debut:%d/%m/%Y} au {fin:%d/%m/%Y} · Généré le {datetime.now():%d/%m/%Y à %H:%M}</div>

  <div class="cartes">
    <div class="carte"><div class="muted">Transactions analysées</div><div class="val">{len(transactions)}</div></div>
    <div class="carte"><div class="muted">Alertes</div><div class="val">{nb_alertes}</div></div>
    <div class="carte"><div class="muted">Clients à risque élevé</div><div class="val">{nb_eleve}</div></div>
    <div class="carte"><div class="muted">Montant des transactions signalées</div><div class="val">{euro(montant_suspect, 0)}</div></div>
  </div>

  <h2>Score de risque par client</h2>
  <table>
    <tr><th>Client</th><th>Transactions</th><th>Total dépensé</th><th>Alertes</th><th>Score</th><th>Niveau</th></tr>
    {lignes_clients}
  </table>

  <h2>Détail des alertes</h2>
  <table>
    <tr><th>Date</th><th>Client</th><th>Règle</th><th>Explication</th><th>Montant</th></tr>
    {lignes_alertes}
  </table>

  <footer class="muted">
    Score : chaque alerte ajoute des points selon sa gravité (plafond 100).
    Faible : 1 à 24 · Moyen : 25 à 49 · Élevé : 50 et plus.<br>
    Données fictives, générées pour la démonstration.
  </footer>
</div>
</body>
</html>"""
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(page)


# ---------------------------------------------------------------
# 7. PROGRAMME PRINCIPAL
# ---------------------------------------------------------------
def main():
    transactions = lire_transactions(FICHIER_ENTREE)
    resultats = analyser(transactions)
    afficher_rapport(transactions, resultats)
    generer_html(transactions, resultats, FICHIER_RAPPORT)
    print(f"Rapport HTML enregistré : {FICHIER_RAPPORT} (double-clique dessus pour l'ouvrir)")


if __name__ == "__main__":
    main()
