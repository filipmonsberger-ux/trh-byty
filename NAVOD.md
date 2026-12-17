# Trh bytů – srovnání projektů: návod k nastavení

Aplikace každý den ráno stáhne ceníky z 10 webů (Petruškova, Kořeny Ostravice a 8 konkurenčních projektů),
uloží historii a zobrazí srovnání podle listu „Analýza“ z Excelu. Běží zdarma na GitHubu, počítač nemusí být zapnutý.

## 1. Účet a repozitář (5 minut)
1. Na https://github.com si založ účet (stačí bezplatný).
2. Vpravo nahoře **+ → New repository**.
   - Repository name: `trh-byty`
   - **Public**. Bezplatný GitHub zveřejní aplikaci jen z veřejného repozitáře. Jsou v něm jen veřejné ceníky z webů, historie z Excelu a skripty. Model ceníku (cílové Kč/m²) se ukládá jen v tvém zařízení.
   - Nic dalšího nezaškrtávej a klikni na **Create repository**.

## 2. Nahrání souborů – vyber jednu možnost
- **A) Přes Claude (doporučeno):** v claude.ai otevři Nastavení → Konektory a připoj GitHub. Pak napiš Claudovi „GitHub připojen“. Soubory nahraje, spustí první sběr a případné chyby na webech hned opraví.
- **B) Ručně:**
  1. V novém repozitáři klikni na odkaz **uploading an existing file**, přetáhni do okna složky `docs` a `scraper` a soubor `NAVOD.md` a klikni na **Commit changes**.
  2. Pak **Add file → Create new file**. Jako název napiš `.github/workflows/sber-dat.yml` (lomítka vytvoří složky). Do pole vlož celý obsah souboru `nastaveni-github/sber-dat.yml` (otevři ho v Poznámkovém bloku). Nakonec **Commit changes**.

## 3. Zapnutí aplikace
1. V repozitáři **Settings → Pages**.
2. Source: **Deploy from a branch**, Branch: **main**, složka **/docs**, pak **Save**.
3. Za 1–2 minuty bude aplikace na adrese `https://<tvé-uživatelské-jméno>.github.io/trh-byty/`.

## 4. První sběr dat
1. Záložka **Actions**. Pokud se zobrazí výzva k povolení, potvrď ji.
2. Vlevo vyber **Denní sběr ceníků**, vpravo klikni na **Run workflow** a potvrď.
3. Asi za 2 minuty jsou data v aplikaci. Dál se sběr spouští sám každý den v 6:17.

## 5. Do telefonu
Otevři adresu aplikace v telefonu.
- **iPhone (Safari):** Sdílet → Přidat na plochu.
- **Android (Chrome):** menu ⋮ → Přidat na plochu.

## Co je kde
| Soubor | Účel |
|---|---|
| `scraper/scrape.py` | stahuje ceníky; pro každý web je tam jeden parser |
| `docs/index.html` | aplikace (Přehled, Dispozice, Vývoj, Byty, Změny, Model ceníku, Info) |
| `docs/data/` | data: aktuální jednotky, historie, log změn, výsledek posledního sběru |
| `nastaveni-github/sber-dat.yml` | denní spuštění; na GitHubu patří do `.github/workflows/` |

Když některý web změní strukturu, aplikace u projektu zobrazí štítek „web nenačten“ a použije data z předchozího dne. Oprava parseru se pak týká jen toho jednoho webu.

## Ruční zápis webů, které nejdou načíst automaticky
Nová Výstavní, Rezidence Biskupská a Nová Polom blokují stahování ze serverů GitHubu. Jejich hodnoty se zapisují ručně:
1. Na GitHubu otevři `docs/data/rucne/` a v něm soubor projektu, například `Rezidence Biskupská.csv`.
2. Klikni na ikonu tužky (Edit) a uprav první řádek `datum;RRRR-MM-DD` na datum, ke kterému hodnoty platí.
3. Uprav řádky bytů. Sloupce: `kod;dispozice;plocha_cpp;plocha_web;stav;cena`
   - stav: `volný`, `rezervace` nebo `prodáno`
   - cena s DPH v Kč, bez mezer (u prodaných a rezervovaných nech prázdné)
   - desetinná čárka i tečka jsou v pořádku
4. Klikni na **Commit changes**. Hodnoty se projeví po nejbližším denním sběru, nebo hned po ručním spuštění (Actions → Run workflow).

Soubor jde upravit i v Excelu: stáhni ho (Download), uprav, ulož jako **CSV UTF-8 (oddělený středníkem)** a nahraj zpět přes Add file → Upload files do stejné složky.
Tabulky jsou předvyplněné hodnotami z Excelu „Analýza trhu ver. 3.3“ k 31. 10. 2026. V aplikaci mají projekty štítek „ruční“ s datem.

**Nový projekt:** pošli Claudovi odkaz na ceník a on doplní parser do `scrape.py`.

**MEET Středoškolská a AURA Plaza** nemají veřejný ceník. Jejich data z Excelu jsou ve složce `neverejne` mimo repozitář. Do aplikace se přidají, jen pokud je chceš mít ve veřejném repozitáři.
