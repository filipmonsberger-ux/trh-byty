"""Jednorázový převod Excelu „Analýza trhu ver. 3.3“ na počáteční data aplikace.
Jména zákazníků ani interní poznámky se nepřebírají."""
import json, os, sys, datetime as dt
import openpyxl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrape import norm_kod, dispozice, stav, souhrn, DATA

MAPA = {"Petruškova": "Petruškova", "Rezidence Nová Karolina Etapa C": "Nová Karolina 2 – etapa C",
        "Rezidence Nová Karolina E": "Nová Karolina 2 – etapa C", "Nova Výstavní": "Nová Výstavní",
        "Rezidence Stodolní": "Rezidence Stodolní", "Rezidence Biskupská": "Rezidence Biskupská",
        "Nova Polom": "Nová Polom", "Rezidence Foerstrova": "Rezidence Foerstrova",
        "Rezidence Wilczek": "Rezidence Wilczek", "Mrakodrap Ostrava": "Mrakodrap Ostrava",
        "MEET Středoškolská": "MEET Středoškolská", "AURA Plaza": "AURA Plaza"}
RUCNI = {"MEET Středoškolská", "AURA Plaza"}  # nemají veřejný ceník


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


wb = openpyxl.load_workbook(sys.argv[1], data_only=True)
DATUM_EXCEL = sys.argv[2] if len(sys.argv) > 2 else "2026-10-31"

# 1) jednotky: ČPP, plocha, dispozice
seed, rucni = {}, []
ws = wb["Všechny projekty"]
for r in ws.iter_rows(min_row=2, values_only=True):
    if not r[0] or r[0] not in MAPA:
        continue
    p = MAPA[r[0]]
    d, _ = dispozice(r[5])
    u = {"plocha_cpp": f(r[6]), "plocha": f(r[7]) or f(r[6]), "dispozice": d}
    seed.setdefault(p, {})[norm_kod(r[1])] = u
    if p in RUCNI or True:
        cena = f(r[15])
        rucni.append({"projekt": p, "kod": str(r[1]), "budova": r[2] or r[3], "patro": None,
                      "dispozice": d or "Ostatní", "dispozice_web": str(r[5] or ""), "plocha": u["plocha"],
                      "plocha_cpp": u["plocha_cpp"], "venkovni": None, "stav": stav(r[14]),
                      "cena": cena if cena and cena > 10000 else None, "zdroj": "excel"})
with open(os.path.join(DATA, "seed_units.json"), "w", encoding="utf-8") as fh:
    json.dump(seed, fh, ensure_ascii=False)
with open(os.path.join(DATA, "manual_units.json"), "w", encoding="utf-8") as fh:
    json.dump({"datum": DATUM_EXCEL, "units": [u for u in rucni if u["projekt"] in RUCNI]}, fh, ensure_ascii=False, indent=0)

# 2) historie: 4 termíny z listu Analýza (celkové hodnoty za projekt)
ws = wb["Analýza"]
data_cols = {"M": "Y", "N": "Z", "P": "AB", "R": "AD"}  # prodáno -> CZK/m²
snaps = {}
for row in range(6, 40):
    name = ws[f"B{row}"].value
    if name is None or "m2" in str(name).lower() or "celkem" in str(name).lower():
        break  # konec prvního bloku (pod ním jsou tabulky podle dispozic se stejnými názvy)
    if name not in MAPA:
        continue
    p = MAPA[name]
    pocet = ws[f"C{row}"].value
    for cs, cc in data_cols.items():
        d = ws[f"{cs}5"].value
        if not isinstance(d, dt.datetime):
            continue
        sold = ws[f"{cs}{row}"].value
        czk = ws[f"{cc}{row}"].value
        snaps.setdefault(d.date().isoformat(), {})[p] = {
            "celkem": {"pocet": pocet, "prodano": abs(sold) if isinstance(sold, (int, float)) and sold else None,
                       "czk_m2": round(czk) if isinstance(czk, (int, float)) and czk else None}}

# 3) detailní snímek k datu verze Excelu podle dispozic (bez Petruškovy – ta je v Excelu zvlášť)
sn = souhrn(rucni)
snapshots = [{"datum": k, "zdroj": "excel", "projekty": v} for k, v in sorted(snaps.items())]
snapshots.append({"datum": DATUM_EXCEL, "zdroj": "excel", "projekty": sn})
with open(os.path.join(DATA, "history.json"), "w", encoding="utf-8") as fh:
    json.dump({"snapshots": snapshots}, fh, ensure_ascii=False)
print({k: len(v) for k, v in seed.items()}, "ručních:", sum(1 for u in rucni if u["projekt"] in RUCNI),
      "termíny:", [s["datum"] for s in snapshots])
