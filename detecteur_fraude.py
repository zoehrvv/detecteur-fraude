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
from itertools import groupby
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
#    Chaque règle renvoie une liste d'alertes :
#    (première transaction, type, explication, toutes les transactions concernées)
# ---------------------------------------------------------------
def regle_montant_anormal(liste):
    """Règle 1 : un montant très au-dessus des habitudes du client."""
    alertes = []
    montants = [t["montant"] for t in liste]
    moyenne, ecart = mean(montants), stdev(montants)
    for t in liste:
        if t["montant"] > moyenne + FACTEUR_MONTANT * ecart:
            alertes.append((t, "Montant anormal",
                            f"{euro(t['montant'])} alors que la moyenne du client est de {euro(moyenne)}", [t]))
    return alertes


def regle_rafale(liste):
    """Règle 2 : beaucoup de transactions en très peu de temps."""
    alertes = []
    i = 0
    while i < len(liste):
        debut = liste[i]
        # Toutes les transactions des 10 minutes qui suivent (la liste est triée par date)
        rafale = [t for t in liste[i:]
                  if (t["date"] - debut["date"]).total_seconds() / 60 <= RAFALE_MINUTES]
        if len(rafale) >= RAFALE_NB:
            duree = (rafale[-1]["date"] - debut["date"]).total_seconds() / 60
            total = sum(t["montant"] for t in rafale)
            alertes.append((debut, "Rafale",
                            f"{len(rafale)} transactions en {duree:.0f} minutes chez {debut['commercant']} "
                            f"(total {euro(total)})", rafale))
            i += len(rafale)  # on reprend après la rafale, pour ne pas la signaler deux fois
        else:
            i += 1
    return alertes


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
                            f"le {jour:%d/%m/%Y} (total {euro(total)})", ts))
    return alertes


def regle_voyage_impossible(liste):
    """Règle 4 : deux paiements dans deux pays différents, trop rapprochés."""
    alertes = []
    for avant, apres in zip(liste, liste[1:]):
        minutes = (apres["date"] - avant["date"]).total_seconds() / 60
        if avant["pays"] != apres["pays"] and minutes < VOYAGE_MINUTES:
            alertes.append((apres, "Voyage impossible",
                            f"{avant['pays']} puis {apres['pays']} en {minutes:.0f} minutes", [apres]))
    return alertes


def regle_achat_nuit(liste):
    """Règle 5 : un achat en pleine nuit."""
    return [(t, "Achat de nuit", f"achat de {euro(t['montant'])} à {t['date']:%H:%M}", [t])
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
                            f"pour {euro(t['montant'])}", [t]))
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
        score = min(100, sum(POIDS[type_] for _, type_, _, _ in alertes))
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
        for t, type_, explication, _ in r["alertes"]:
            print(f"[ALERTE] {t['date']:%d/%m/%Y %H:%M} | {r['nom']} ({r['id']})")
            print(f"         {type_} : {explication}\n")


# ---------------------------------------------------------------
# 6. RAPPORT HTML
# ---------------------------------------------------------------
def pluriel(n, singulier, forme_pluriel):
    """Accorde un mot avec un nombre : 1 alerte, 9 alertes"""
    return f"{n} {singulier if n < 2 else forme_pluriel}"


STYLE = """
  :root { --encre:#1a1a1a; --gris:#5c5c5c; --filet:#d4d4d4; --alerte:#8f1d1d; }
  * { box-sizing:border-box; }
  body { margin:0; padding:64px 32px; background:#fff; color:var(--encre);
         font:16px/1.5 Charter, "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif;
         font-variant-numeric:lining-nums tabular-nums; }
  .page { max-width:960px; margin:auto; }
  h1 { margin:0; font-size:36px; line-height:1.15; font-weight:400; letter-spacing:-.01em; text-wrap:balance; }
  h2 { margin:56px 0 12px; font-size:21px; line-height:1.3; font-weight:400; }
  .periode { margin:8px 0 0; color:var(--gris); }
  .synthese { margin:32px 0 0; padding-top:24px; border-top:2px solid var(--encre);
              font-size:20px; line-height:1.55; }

  .tableau { overflow-x:auto; }
  table { width:100%; border-collapse:collapse; font-size:15px; }
  th, td { padding:9px 20px 9px 0; text-align:left; vertical-align:baseline; }
  .fin { padding-right:0; }
  thead th { border-top:1px solid var(--encre); border-bottom:1px solid var(--encre);
             font-size:14px; font-weight:400; color:var(--gris); white-space:nowrap; }
  tbody th { font-weight:400; white-space:nowrap; }
  .nombre { text-align:right; white-space:nowrap; }
  .date, .regle { white-space:nowrap; }
  .discret { color:var(--gris); }
  .eleve { color:var(--alerte); font-weight:700; }

  .clients tbody tr { border-bottom:1px solid var(--filet); }
  .clients tbody tr:last-child { border-bottom-color:var(--encre); }

  /* Échelle de 0 à 100 : les deux repères marquent les seuils Moyen (25) et Élevé (50) */
  .echelle { position:relative; display:block; width:160px; height:9px; border-bottom:1px solid #a3a3a3; }
  .echelle::before, .echelle::after { content:""; position:absolute; bottom:0; width:1px; height:9px; background:#a3a3a3; }
  .echelle::before { left:25%; }
  .echelle::after { left:50%; }
  .echelle span { position:absolute; left:0; bottom:-2px; height:3px; background:var(--encre); }

  .alertes tbody { border-bottom:1px solid var(--filet); }
  .alertes tbody:last-child { border-bottom-color:var(--encre); }
  .alertes tbody td { padding-top:3px; padding-bottom:3px; }
  .alertes tbody tr:last-child td, .alertes tbody td[rowspan] { padding-bottom:16px; }
  .alertes .client th { padding-top:16px; padding-bottom:4px; font-weight:700; }

  footer { margin-top:32px; max-width:46em; font-size:14px; color:var(--gris); }
  footer p { margin:0 0 4px; }

  @media (max-width:720px) {
    body { padding:32px 20px; }
    h1 { font-size:29px; }
    .synthese { font-size:18px; }
    .clients table { min-width:720px; }
    .alertes table { min-width:760px; }
  }
  @media print {
    @page { margin:18mm 16mm; }
    body { padding:0; font-size:10.5pt; }
    table { font-size:9.5pt; }
    .synthese { font-size:13pt; }
    .tableau { overflow:visible; }
    .clients table, .alertes table { min-width:0; }
    .echelle { width:110px; }
    .echelle span, .echelle::before, .echelle::after { print-color-adjust:exact; -webkit-print-color-adjust:exact; }
    h2 { break-after:avoid; }
    tr, .alertes tbody { break-inside:avoid; }
  }
"""


def montant_concerne(alertes):
    """Total des transactions concernées par des alertes, chacune comptée une seule fois."""
    uniques = {t["id"]: t["montant"] for *_, concernees in alertes for t in concernees}
    return sum(uniques.values())


def generer_html(transactions, resultats, chemin):
    e = html.escape
    nb_alertes = sum(len(r["alertes"]) for r in resultats)
    nb_eleve = sum(1 for r in resultats if r["niveau"] == "Élevé")
    montant_suspect = montant_concerne([a for r in resultats for a in r["alertes"]])
    debut = min(t["date"] for t in transactions)
    fin = max(t["date"] for t in transactions)

    # Tableau 1 : une ligne par client, du plus risqué au moins risqué
    lignes_clients = ""
    for r in resultats:
        classe = ' class="eleve"' if r["niveau"] == "Élevé" else ""
        lignes_clients += f"""
        <tr>
          <th scope="row">{e(r['nom'])} <span class="discret">{e(r['id'])}</span></th>
          <td class="nombre">{r['nb_transactions']}</td>
          <td class="nombre">{euro(r['total'])}</td>
          <td class="nombre">{len(r['alertes'])}</td>
          <td class="nombre">{r['score']}</td>
          <td><span class="echelle" aria-hidden="true"><span style="width:{r['score']}%"></span></span></td>
          <td{classe}>{r['niveau']}</td>
        </tr>"""

    # Tableau 2 : les alertes regroupées par client. Quand une transaction déclenche
    # plusieurs règles, sa date et son montant ne sont écrits qu'une fois (rowspan).
    groupes_alertes = ""
    for r in resultats:
        if not r["alertes"]:
            continue
        groupes_alertes += f"""
      <tbody>
        <tr class="client"><th colspan="5" scope="rowgroup">{e(r['nom'])}</th></tr>"""
        for _, groupe in groupby(r["alertes"], key=lambda a: a[0]["id"]):
            groupe = list(groupe)
            for i, (t, type_, explication, _) in enumerate(groupe):
                date = montant = ""
                if i == 0:
                    hauteur = f' rowspan="{len(groupe)}"'
                    date = f'<td class="date"{hauteur}>{t["date"]:%d/%m/%Y %H:%M}</td>'
                    montant = f'<td class="nombre fin"{hauteur}>{euro(montant_concerne(groupe))}</td>'
                groupes_alertes += f"""
        <tr>
          {date}
          <td class="regle">{e(type_)}</td>
          <td>{e(explication[0].upper() + explication[1:])}</td>
          <td class="nombre">+{POIDS[type_]}</td>
          {montant}
        </tr>"""
        groupes_alertes += """
      </tbody>"""

    page = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rapport de détection de fraude</title>
<style>{STYLE}</style>
</head>
<body>
<main class="page">
  <h1>Rapport de détection de fraude</h1>
  <p class="periode">Période analysée : du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}. Généré le {datetime.now():%d/%m/%Y à %H:%M}.</p>

  <p class="synthese">
    {pluriel(len(transactions), "transaction analysée", "transactions analysées")},
    {pluriel(nb_alertes, "alerte", "alertes")}.
    {pluriel(nb_eleve, "client", "clients")} sur {len(resultats)}
    {"présente" if nb_eleve < 2 else "présentent"} un risque élevé.<br>
    Montant des transactions signalées : {euro(montant_suspect, 0).replace(" ", "&nbsp;")}.
  </p>

  <h2>Score de risque par client</h2>
  <div class="tableau clients" tabindex="0" role="region" aria-label="Score de risque par client">
    <table>
      <thead>
        <tr><th scope="col">Client</th><th scope="col" class="nombre">Transactions</th>
            <th scope="col" class="nombre">Total dépensé</th><th scope="col" class="nombre">Alertes</th>
            <th scope="col" class="nombre">Score</th><th scope="col">Sur 100</th><th scope="col">Niveau</th></tr>
      </thead>
      <tbody>{lignes_clients}
      </tbody>
    </table>
  </div>

  <h2>Détail des alertes</h2>
  <div class="tableau alertes" tabindex="0" role="region" aria-label="Détail des alertes">
    <table>
      <thead>
        <tr><th scope="col">Date</th><th scope="col">Règle</th><th scope="col">Explication</th>
            <th scope="col" class="nombre">Points</th><th scope="col" class="nombre fin">Montant</th></tr>
      </thead>{groupes_alertes}
    </table>
  </div>

  <footer>
    <p>Le score d'un client est la somme des points de ses alertes, plafonnée à 100.
    Faible : 1 à 24. Moyen : 25 à 49. Élevé : 50 et plus.</p>
    <p>Données fictives, générées pour la démonstration.</p>
  </footer>
</main>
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
