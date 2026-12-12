# Détecteur de transactions suspectes

Outil en Python qui analyse un fichier de transactions bancaires, repère les opérations qui ressemblent à de la fraude et calcule un **score de risque par client**. Il produit un rapport HTML lisible par une personne non technique.

![Aperçu du rapport](capture_rapport.png)

## Pourquoi ce projet

Les banques et les cabinets d'audit utilisent des règles de détection pour repérer les opérations à vérifier en priorité. J'ai voulu reproduire cette logique à petite échelle : partir des données brutes, appliquer des règles inspirées de cas réels de fraude, puis présenter les résultats de façon claire pour aider à la décision.

## Les 6 règles de détection

| Règle | Ce qu'elle repère | Exemple de fraude |
|---|---|---|
| Montant anormal | Un achat très au-dessus des habitudes du client (moyenne + 3 écarts-types) | Carte volée utilisée pour un gros achat |
| Rafale | 5 transactions ou plus en 10 minutes | Achats en série de cartes cadeaux |
| Fractionnement | Plusieurs virements juste sous 1 000 € le même jour | Contournement d'un seuil de contrôle |
| Voyage impossible | Deux paiements dans deux pays différents en moins de 2 heures | Carte clonée utilisée à l'étranger |
| Achat de nuit | Un achat entre 0 h et 6 h | Activité inhabituelle pendant que le titulaire dort |
| Nouveau commerçant | Un gros achat chez un commerçant jamais utilisé par le client | Compte piraté |

## Score de risque

Chaque alerte ajoute des points au score du client, selon sa gravité (de 10 à 40 points, plafond 100) :

- **Faible** : 1 à 24
- **Moyen** : 25 à 49
- **Élevé** : 50 et plus

Tous les seuils et les poids sont réunis en haut de `detecteur_fraude.py` pour pouvoir les ajuster facilement. C'est l'arbitrage central de la détection de fraude : un seuil trop bas crée de fausses alertes, un seuil trop haut laisse passer des fraudes.

## Utilisation

Il faut seulement Python 3, sans aucune bibliothèque à installer.

```
python detecteur_fraude.py
```

Le programme affiche le rapport dans le terminal et crée `rapport_fraude.html`, à ouvrir dans un navigateur.

Pour régénérer des données de test :

```
python generer_donnees.py
```

## Fichiers

- `detecteur_fraude.py` : le détecteur (lecture, règles, score, rapports)
- `generer_donnees.py` : crée un jeu de 163 transactions fictives contenant des fraudes cachées
- `transactions.csv` : les données de test
- `rapport_fraude.html` : un exemple de rapport généré

## Résultats sur les données de test

Sur les 163 transactions de test, le détecteur lève 9 alertes et retrouve les 4 types de fraude cachés, pour 7 005 € de transactions signalées. Aucune transaction normale ne déclenche d'alerte, et le client sans fraude obtient un score de 0.

## Ce que ce projet m'a appris

Traduire des schémas de fraude connus en règles vérifiables, choisir des seuils en arbitrant entre fausses alertes et fraudes manquées, structurer un programme Python lisible, et présenter des résultats chiffrés de façon claire pour une personne qui doit décider quels dossiers vérifier en priorité.

## Pistes d'amélioration

- Exporter le rapport en Excel
- Ajouter des tests automatisés
- Comparer les règles à une approche par machine learning

## Auteure

Zoé Paz Henao Hervouet, étudiante en Bachelor Management à Audencia Business School.
[LinkedIn](https://www.linkedin.com/in/zoehervouet)

*Toutes les données sont fictives.*
