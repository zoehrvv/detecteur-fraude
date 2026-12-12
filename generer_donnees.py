"""
Génère un fichier de transactions fictives (transactions.csv) pour tester le détecteur.
Quelques fraudes sont cachées volontairement dans les données :
montant anormal, rafale, fractionnement et voyage impossible.
"""
import csv, random
from datetime import datetime, timedelta
random.seed(42)
clients = {"C001":("Alice Martin","FR",60),"C002":("Karim Benali","FR",45),"C003":("Sophie Leroy","FR",80),
           "C004":("Lucas Moreau","FR",35),"C005":("Emma Petit","FR",120)}
commercants = ["Carrefour","SNCF","Amazon","Fnac","Boulangerie Paul","Uber","Leclerc","Decathlon","Spotify","Pharmacie"]
rows=[]; t0=datetime(2026,11,1,8,0); tid=1
def add(c,dt,m,com,pays):
    global tid
    rows.append([f"T{tid:04d}",dt.strftime("%Y-%m-%d %H:%M"),c,clients[c][0],f"{m:.2f}",com,pays]); tid+=1
for c,(n,p,moy) in clients.items():
    for i in range(30):
        dt=t0+timedelta(days=random.randint(0,29),hours=random.randint(0,12),minutes=random.randint(0,59))
        add(c,dt,max(3,random.gauss(moy,moy*0.3)),random.choice(commercants),"FR")
# anomalies plantées
add("C002",datetime(2026,11,14,3,12),2450.00,"Boutique Luxe en ligne","FR")          # montant anormal
for k in range(6):                                                                    # rafale
    add("C004",datetime(2026,11,20,22,0)+timedelta(minutes=k),49.99,"Cartes cadeaux Express","FR")
for k in range(4):                                                                    # fractionnement
    add("C005",datetime(2026,11,25,10,0)+timedelta(hours=k*2),random.choice([980.00,995.00,990.00,985.00]),"Virement externe","FR")
add("C001",datetime(2026,11,9,14,5),65.00,"Carrefour","FR")                           # pays impossible
add("C001",datetime(2026,11,9,14,40),320.00,"Electronics Store","BR")
rows.sort(key=lambda r:r[1])
with open("transactions.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f); w.writerow(["id","date","client_id","client_nom","montant","commercant","pays"]); w.writerows(rows)
print(len(rows),"transactions")
