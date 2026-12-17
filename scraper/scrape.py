"""Denní sběr ceníků developerských projektů.

Výstupy (složka docs/data, kterou čte aplikace):
  units.json          aktuální stav všech jednotek
  history.json        souhrny po projektech a dispozicích pro každý den sběru
  changes.csv         změny stavu a ceny jednotek (den, projekt, byt, co se změnilo)
  last_run.json       výsledek posledního běhu (kolik jednotek se načetlo z každého webu)
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time

import requests
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
UA = {"User-Agent": "Mozilla/5.0 (compatible; trh-byty/1.0; denni srovnani ceniku)"}
DISPOZICE = ["1+kk", "1,5+kk", "2+kk", "3+kk", "4+kk", "5+kk", "Ostatní"]


# ---------------------------------------------------------------- pomocné funkce
def get(url):
    for pokus in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=(15, 40))
            r.raise_for_status()
            r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
            return r.text
        except Exception:
            if pokus == 2:
                raise
            time.sleep(5)


def soup(url):
    return BeautifulSoup(get(url), "html.parser")


def txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def num(s):
    """'55,3 m²' -> 55.3 ; '5 545 000 Kč' -> 5545000 ; '---' -> None"""
    if s is None:
        return None
    s = str(s).replace("\xa0", " ")
    m = re.search(r"\d[\d ]*(?:[.,]\d+)?", s)
    if not m:
        return None
    v = m.group(0).replace(" ", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def price(s):
    v = num(s)
    return v if v and v > 10000 else None  # "Na dotaz", "-", "1.00" -> None


def dispozice(s):
    s = (s or "").lower().replace(" ", "")
    m = re.search(r"(\d)(?:[.,](5))?\+(kk|1)", s)
    if not m:
        return (None if not re.search(r"[a-z0-9]", s) else "Ostatní"), s
    if m.group(3) == "1":
        return "Ostatní", m.group(0)          # 2+1 apod. – v Excelu vedeno jako Ostatní
    if m.group(2):
        return "1,5+kk", m.group(0)
    return f"{m.group(1)}+kk", m.group(0)


def stav(s):
    s = (s or "").lower()
    if any(k in s for k in ("prodan", "prodán", "obsazen")):
        return "prodáno"
    if any(k in s for k in ("rezerv", "jednání", "jednani", "předrez", "predrez")):
        return "rezervace"
    if any(k in s for k in ("voln", "dostup", "aktiv", "příprav", "priprav")):
        return "volný"
    return "neznámý"


def floor(s):
    v = num(s)
    return int(v) if v is not None else None


def norm_kod(k):
    k = str(k or "").upper().replace("BYT", "")
    return re.sub(r"[^0-9A-Z/.]", "", k)


def unit(projekt, kod, disp_raw, plocha, venku=None, patro=None, budova=None, stav_raw="", cena=None):
    d, d_raw = dispozice(disp_raw)
    return {
        "projekt": projekt,
        "kod": str(kod).strip(),
        "budova": budova,
        "patro": patro,
        "dispozice": d,
        "dispozice_web": (disp_raw or "").strip(),
        "plocha": plocha,
        "venkovni": venku,
        "stav": stav(stav_raw),
        "cena": cena,
    }


# ---------------------------------------------------------------- parsery
def parse_radek(projekt, url):
    """Šablona webů Ridera (Petruškova, Kořeny Ostravice): řádky div.radek1."""
    s = soup(url)
    out = []
    for r in s.select(".radek1"):
        c = {}
        for ch in r.find_all("div", recursive=False):
            cls = ch.get("class", [])
            if "sloup6" in cls:
                if any(k.startswith("r") and k != "sloup6" for k in cls):
                    c["stav"] = txt(ch)
                else:
                    c["cena"] = txt(ch)
            elif cls:
                c[cls[0]] = ch
        kod = txt(c.get("sloup1")).replace("BYT", "").strip()
        if not kod or "Kód" in kod:
            continue
        venku = None
        if c.get("sloupBalkon"):
            venku = ", ".join(txt(b) for b in c["sloupBalkon"].select(".vbTip-bublina")) or None
        out.append(unit(projekt, kod, txt(c.get("sloup5")).split("Nábytkově")[0], num(txt(c.get("sloup4"))),
                        venku, floor(txt(c.get("sloup3"))), txt(c.get("sloup2")), c.get("stav", ""),
                        price(c.get("cena"))))
    return out


def parse_tabulka(projekt, urls, mapa):
    """Obecná HTML tabulka – sloupce se hledají podle textu záhlaví."""
    out = []
    for url in urls if isinstance(urls, list) else [urls]:
        s = soup(url)
        for t in s.find_all("table"):
            hl = [txt(th).lower() for th in t.find_all("th")]
            if not hl:
                continue
            idx = {}
            for klic, vzory in mapa.items():
                for i, h in enumerate(hl):
                    if any(v in h for v in vzory):
                        idx[klic] = i
                        break
            if "kod" not in idx:
                continue
            budova = None
            prev = t.find_previous(["h2", "h3", "h4", "strong"])
            if prev and len(txt(prev)) <= 12:
                budova = txt(prev)
            for tr in t.find_all("tr"):
                td = tr.find_all("td")
                if len(td) < len(idx):
                    continue
                g = lambda k: txt(td[idx[k]]) if k in idx and idx[k] < len(td) else ""
                kod = g("kod")
                if not kod:
                    continue
                venku_casti = []
                for k in ("balkon", "terasa", "lodzie", "zahrada", "venku"):
                    v = g(k)
                    if k == "venku" and v:
                        venku_casti.append("lodžie/terasa/zahrada: " + v)
                    elif v and num(v) not in (None, 0.0):
                        venku_casti.append(f"{k} {v}")
                    elif v and v.upper().startswith("ANO"):
                        venku_casti.append(v)
                out.append(unit(projekt, kod, g("dispozice"), num(g("plocha")), "; ".join(venku_casti) or None,
                                floor(g("patro")) if "patro" in idx else floor(kod.split(".")[0] if "." in kod else None),
                                g("budova") or budova, g("stav"), price(g("cena"))))
    return out


def parse_biskupska(projekt, url):
    s = soup(url)
    out = []
    for t in s.find_all("table"):
        for tr in t.find_all("tr"):
            td = tr.find_all("td")
            if len(td) < 5:
                continue
            kod = txt(td[0])
            if not kod.lower().startswith("byt"):
                continue  # komerční prostory, parkování
            m2 = txt(td[1])
            plocha = num(m2.split("+")[0])
            venku = m2.split("+", 1)[1].strip() if "+" in m2 else None
            st = td[4]
            out.append(unit(projekt, kod.replace("Byt", "").strip(), txt(td[2]), plocha, venku,
                            floor(kod.split()[-1].split(".")[0]) if " " in kod else None, kod.split()[1] if len(kod.split()) > 2 else None,
                            txt(st), price(txt(td[3]))))
    return out


def parse_offerrow(projekt, url, strankovani=False):
    """Šablona OfferRow (Nová Výstavní, Wilczek). Sloupce se poznávají podle obsahu."""
    out, videne = [], set()
    for strana in range(1, 30):
        u = f"{url}?strana={strana}" if strankovani else url
        s = soup(u)
        rows = s.select(".OfferRow")
        nove = 0
        for r in rows:
            cls = " ".join(r.get("class", []))
            cols = r.find_all("div", recursive=False)
            texty = [txt(c) for c in cols]
            kod = budova = disp = plocha = patro = None
            for c, tx in zip(cols, texty):
                cc = " ".join(c.get("class", []))
                if "price" in cc or "button" in cc or "Check" in cc:
                    continue
                if re.search(r"\d\+(kk|1)", tx.lower()) and disp is None:
                    disp = tx
                elif re.search(r"m2|m²", tx) and plocha is None:
                    plocha = num(tx)
                elif "podlaží" in tx.lower() or "np" in tx.lower():
                    patro = floor(tx)
                elif re.match(r"^[A-Z]\d?[.\-]\d", tx) and kod is None:
                    kod = tx
                elif re.match(r"^[A-Z]\d?(-.+)?$", tx) and budova is None:
                    budova = tx
            if not kod or kod in videne:
                continue
            videne.add(kod)
            nove += 1
            st = "prodano" if "prodany" in cls else "rezervace" if ("rezerv" in cls or "predrez" in cls) else "volny" if "volny" in cls else " ".join(texty)
            equip = r.select_one(".OfferRow-colEquip")
            cena_el = r.select_one(".OfferRow-col--price")
            out.append(unit(projekt, kod, disp, plocha, txt(equip) or None, patro, budova, st, price(txt(cena_el))))
        if not strankovani or nove == 0:
            break
        time.sleep(1)
    return out


def parse_mrakodrap(projekt, url):
    out, videne = [], set()
    for strana in range(1, 30):
        s = soup(f"{url}?83411f2e_page={strana}")
        rows = s.select(".apartments_list-row")
        nove = 0
        for r in rows:
            cells = [c for c in r.find_all(recursive=False) if "apartments_list-row-item" in " ".join(c.get("class", []))]
            if len(cells) < 7:
                continue
            def vis_num(c):
                for e in c.select(".format-number"):
                    if e.find_parent(class_="w-condition-invisible") or "w-condition-invisible" in e.get("class", []):
                        continue
                    return num(txt(e))
                return None
            kod = txt(cells[0])
            if not kod or kod in videne:
                continue
            videne.add(kod)
            nove += 1
            cena_cell = cells[6]
            cena = vis_num(cena_cell)
            # text stavu „Volný“ je u volných bytů skrytý, rozhoduje tedy viditelná cena
            raw = "volný" if cena and cena > 10000 else txt(cena_cell)
            venku = vis_num(cells[4])
            out.append(unit(projekt, kod, txt(cells[2]), vis_num(cells[3]),
                            f"terasa/balkon {venku} m²" if venku else None, floor(txt(cells[1])), None,
                            raw, cena if cena and cena > 10000 else None))
        if nove == 0:
            break
        time.sleep(1)
    return out


def parse_stodolni(projekt, url):
    d = json.loads(get(url))["result"]["serverData"]
    kody = {0: "volný", 1: "rezervace", 2: "rezervace", 3: "prodáno"}  # 0/2/3 ověřeno podle počtů na webu
    out = []
    for u in d:
        venku = [f"{k} {u[f]}" for k, f in (("terasa", "areaTerrace"), ("zahrada", "areaGarden"),
                                               ("lodžie", "areaLoggia"), ("balkon", "areaBalcony")) if u.get(f)]
        st = kody.get(u.get("status"), "neznámý")
        x = unit(projekt, u.get("internalId"), u.get("disposition"), num(u.get("area")), "; ".join(venku) or None,
                 u.get("floor"), u.get("building"), st, price(u.get("price")) if st == "volný" else None)
        out.append(x)
    return out


# ---------------------------------------------------------------- konfigurace projektů
TAB_STD = {
    "kod": ["kód", "číslo", "cislo", "jednotk"],
    "patro": ["podlaží", "patro"],
    "budova": ["budova", "vchod"],
    "dispozice": ["dispozice"],
    "plocha": ["velikost", "výměra", "plocha"],
    "balkon": ["balkon"],
    "lodzie": ["lodžie"],
    "zahrada": ["zahrada"],
    "stav": ["dostupnost", "stav"],
    "cena": ["cena"],
}

PROJEKTY = [
    # nazev, vlastní projekt, typ plochy (podle listu „Sledované projekty“), funkce
    ("Petruškova", True, "?", lambda p: parse_radek(p, "https://rezidence-petruskova.cz/vyber-bytu/")),
    ("Kořeny Ostravice", True, "?", lambda p: parse_radek(p, "https://www.korenyostravice.cz/vyber-bytu/")),
    ("Nová Karolina 2 – etapa C", False, "ČPP", lambda p: parse_tabulka(
        p, "https://www.rezidence-novakarolina2.cz/etapa-c/byty?floor=0&disposition=0&size=0&price=0&state=0",
        {**TAB_STD, "venku": ["lodžie/terasa"], "lodzie": ["__x"], "zahrada": ["__x"]})),
    ("Nová Výstavní", False, "HPP", lambda p: parse_offerrow(p, "https://www.novavystavni.cz/nabidka/")),
    ("Rezidence Stodolní", False, "HPP", lambda p: parse_stodolni(p, "https://rezidencestodolni.cz/page-data/nabidka-bytu/page-data.json")),
    ("MEET Středoškolská", False, "ČPP", lambda p: parse_stodolni(p, "https://meet-stredoskolska.cz/page-data/nabidka-bytu/page-data.json")),  # stejná šablona jako Stodolní
    ("Rezidence Biskupská", False, "ČPP", lambda p: parse_biskupska(p, "https://biskupska.cz/vybrat-byt/")),
    ("Nová Polom", False, "HPP", lambda p: parse_tabulka(p, "https://www.novapolom.cz/prehled-vsech-bytu/", TAB_STD)),
    ("Rezidence Foerstrova", False, "HPP", lambda p: parse_tabulka(
        p, "https://www.rezidencefoerstrova.cz/vyber-bytu/", {**TAB_STD, "balkon": ["balkon"]})),
    ("Rezidence Wilczek", False, "ČPP", lambda p: parse_offerrow(p, "https://rezidencewilczek.cz/nabidka/", strankovani=True)),
    ("Mrakodrap Ostrava", False, "HPP", lambda p: parse_mrakodrap(p, "https://www.mrakodrapostrava.cz/navigator")),
]


# ---------------------------------------------------------------- ruční zadání
def nacti_rucni_csv(projekt):
    """docs/data/rucne/<projekt>.csv – první řádek: datum;RRRR-MM-DD, pak záhlaví a jeden řádek na byt.
    Oddělovač středník, desetinná čárka i tečka (jde uložit z Excelu jako CSV)."""
    path = os.path.join(DATA, "rucne", projekt + ".csv")
    if not os.path.exists(path):
        return None, []
    with open(path, encoding="utf-8-sig") as f:
        radky = [r for r in csv.reader(f, delimiter=";") if any(x.strip() for x in r)]
    datum = radky[0][1].strip() if radky and radky[0][0].strip().lower() == "datum" else None
    hl = [h.strip().lower() for h in radky[1]] if datum else [h.strip().lower() for h in radky[0]]
    out = []
    for r in radky[2 if datum else 1:]:
        g = dict(zip(hl, [x.strip() for x in r]))
        if not g.get("kod"):
            continue
        u = unit(projekt, g["kod"], g.get("dispozice"), num(g.get("plocha_web") or g.get("plocha_cpp")),
                 g.get("venkovni") or None, None, None, g.get("stav", ""), price(g.get("cena")))
        u["plocha_cpp"] = num(g.get("plocha_cpp"))
        u["zdroj"] = "ručně"
        out.append(u)
    return datum, out


# ---------------------------------------------------------------- souhrny a historie
def souhrn(units):
    """Ukazatele z listu Analýza, po projektech a dispozicích."""
    res = {}
    for u in units:
        u = dict(u, plocha=u.get("plocha_cpp") or u.get("plocha"))
        p = res.setdefault(u["projekt"], {d: {"pocet": 0, "prodano": 0, "volne": 0, "plocha_vse": 0.0, "n_plocha_vse": 0,
                                               "plocha_volne": 0.0, "n_plocha_volne": 0, "cena_volne": 0.0,
                                               "plocha_volne_s_cenou": 0.0, "volne_s_cenou": 0} for d in DISPOZICE})
        d = p[u["dispozice"]]
        d["pocet"] += 1
        if u.get("plocha"):
            d["plocha_vse"] += u["plocha"]
            d["n_plocha_vse"] += 1
        if u["stav"] == "volný":
            d["volne"] += 1
            if u.get("plocha"):
                d["plocha_volne"] += u["plocha"]
                d["n_plocha_volne"] += 1
            if u.get("cena") and u.get("plocha"):
                d["cena_volne"] += u["cena"]
                d["plocha_volne_s_cenou"] += u["plocha"]
                d["volne_s_cenou"] += 1
        else:
            d["prodano"] += 1  # jako v Excelu: prodáno = vše, co není volné (vč. rezervací)
    for p in res.values():
        for d in p.values():
            for k in list(d):
                if isinstance(d[k], float):
                    d[k] = round(d[k], 2)
    return res


def main():
    os.makedirs(DATA, exist_ok=True)
    dnes = dt.date.today().isoformat()
    path_units = os.path.join(DATA, "units.json")
    stare = {}
    if os.path.exists(path_units):
        with open(path_units, encoding="utf-8") as f:
            for u in json.load(f)["units"]:
                stare[(u["projekt"], u["kod"])] = u

    units, beh, projekty_meta = [], {}, []
    excel_units = {}
    ex_path = os.path.join(DATA, "excel_units.json")
    if os.path.exists(ex_path):
        with open(ex_path, encoding="utf-8") as f:
            excel_units = json.load(f)
    for nazev, vlastni, typ_plochy, fn in PROJEKTY:
        projekty_meta.append({"nazev": nazev, "vlastni": vlastni, "typ_plochy": typ_plochy})
        try:
            r = fn(nazev)
            if not r:
                raise RuntimeError("web nevrátil žádné jednotky – nejspíš se změnila struktura stránky")
            beh[nazev] = {"ok": True, "jednotek": len(r), "volnych": sum(1 for u in r if u["stav"] == "volný")}
        except Exception as e:  # jeden rozbitý web nesmí shodit ostatní
            r = [u for (p, _), u in stare.items() if p == nazev and u.get("zdroj") not in ("excel", "ručně")]  # ponech včerejší data
            beh[nazev] = {"ok": False, "chyba": str(e)[:300], "pouzita_stara_data": len(r)}
            rucne_datum, rucne = nacti_rucni_csv(nazev)
            if rucne:  # ručně zapsané hodnoty (docs/data/rucne/<projekt>.csv)
                r = rucne
                beh[nazev]["rucni_data_k"] = rucne_datum
                projekty_meta[-1]["rucni"] = rucne_datum
            elif not r:  # web ještě nikdy nevyšel -> náhradní data z Excelu
                r = [dict(u) for u in excel_units.get("units", []) if u["projekt"] == nazev]
                if r:
                    beh[nazev]["nahradni_data_excel_k"] = excel_units.get("datum")
                    projekty_meta[-1]["rucni"] = excel_units.get("datum")
        for u in r:
            o = stare.get((nazev, u["kod"]))
            u["prvni_vyskyt"] = o.get("prvni_vyskyt", dnes) if o else dnes
            # plocha se u prodaných/rezervovaných bytů na webu často skrývá -> drž poslední známou
            if not u.get("plocha") and o and o.get("plocha"):
                u["plocha"] = o["plocha"]
            if not u.get("dispozice") and o and o.get("dispozice") != "Ostatní":
                u["dispozice"] = o.get("dispozice")
            if not u.get("cena") and o and o.get("posledni_cena"):
                u["posledni_cena"] = o["posledni_cena"]
            if u.get("cena"):
                u["posledni_cena"] = u["cena"]
        units.extend(r)
        time.sleep(2)

    # doplnění ploch z počátečních dat z Excelu (seed_units.json)
    seed_path = os.path.join(DATA, "seed_units.json")
    if os.path.exists(seed_path):
        with open(seed_path, encoding="utf-8") as f:
            seed = json.load(f)
        for u in units:
            v = seed.get(u["projekt"], {}).get(norm_kod(u["kod"]))
            if v:
                u["plocha_cpp"] = v.get("plocha_cpp")
                if not u.get("plocha") and v.get("plocha"):
                    u["plocha"] = v["plocha"]
                if not u.get("dispozice") and v.get("dispozice"):
                    u["dispozice"] = v["dispozice"]
    typ = {n: t for n, _, t, _ in PROJEKTY}
    for u in units:
        if not u.get("dispozice"):
            u["dispozice"] = "Ostatní"
        # vlastní projekty a weby, které uvádějí ČPP: plocha z webu = ČPP
        if not u.get("plocha_cpp") and typ.get(u["projekt"]) in ("ČPP", "?"):
            u["plocha_cpp"] = u.get("plocha")

    # projekty bez veřejného ceníku (ruční data z Excelu, aktualizují se nahráním nového manual_units.json)
    man_path = os.path.join(DATA, "manual_units.json")
    if os.path.exists(man_path):
        with open(man_path, encoding="utf-8") as f:
            man = json.load(f)
        for u in man["units"]:
            u["prvni_vyskyt"] = man.get("datum")
        units.extend(man["units"])
        for n in sorted({u["projekt"] for u in man["units"]}):
            projekty_meta.append({"nazev": n, "vlastni": False, "typ_plochy": "ČPP", "rucni": man.get("datum")})
            beh[n] = {"ok": True, "rucni_data_k": man.get("datum"), "jednotek": sum(1 for u in man["units"] if u["projekt"] == n)}

    # log změn
    zmeny_path = os.path.join(DATA, "changes.csv")
    nova = not os.path.exists(zmeny_path)
    with open(zmeny_path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if nova:
            w.writerow(["datum", "projekt", "kod", "dispozice", "zmena", "puvodne", "nove"])
        if stare:
            for u in units:
                o = stare.get((u["projekt"], u["kod"]))
                if not o:
                    w.writerow([dnes, u["projekt"], u["kod"], u["dispozice"], "nová jednotka", "", u["stav"]])
                    continue
                if o["stav"] != u["stav"]:
                    w.writerow([dnes, u["projekt"], u["kod"], u["dispozice"], "stav", o["stav"], u["stav"]])
                if o.get("cena") and u.get("cena") and o["cena"] != u["cena"]:
                    w.writerow([dnes, u["projekt"], u["kod"], u["dispozice"], "cena", int(o["cena"]), int(u["cena"])])

    with open(path_units, "w", encoding="utf-8") as f:
        json.dump({"datum": dnes, "projekty": projekty_meta, "units": units}, f, ensure_ascii=False, indent=0)

    hist_path = os.path.join(DATA, "history.json")
    hist = {"snapshots": []}
    if os.path.exists(hist_path):
        with open(hist_path, encoding="utf-8") as f:
            hist = json.load(f)
    hist["snapshots"] = [s for s in hist["snapshots"] if s["datum"] != dnes]
    hist["snapshots"].append({"datum": dnes, "zdroj": "web", "projekty": souhrn(units)})
    hist["snapshots"].sort(key=lambda s: s["datum"])
    with open(hist_path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False)

    with open(os.path.join(DATA, "last_run.json"), "w", encoding="utf-8") as f:
        json.dump({"cas": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "projekty": beh}, f,
                  ensure_ascii=False, indent=1)

    for k, v in beh.items():
        print(f"{'OK ' if v['ok'] else 'CHYBA'} {k}: {v}")
    if not any(v["ok"] for v in beh.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
