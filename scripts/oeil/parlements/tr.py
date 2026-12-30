"""Turquie : interventions en séance plénière de la Grande Assemblée nationale (TBMM, Genel Kurul tutanakları).

Source : les procès-verbaux intégraux (« tam tutanak ») publiés par le TBMM, sans clé. Le formulaire officiel
« Tutanak Sorgu » coupe la connexion aux requêtes automatiques (testé le 16/11/2026) : il n'est pas utilisé.
On passe par les listes de séances par législature (Tutanak Metinleri) ; chaque tutanak est téléchargé une fois en
HTML, découpé en prises de parole et rangé dans `input/parlements/tr/seances/` ; la recherche est ensuite locale.

Le turc colle ses terminaisons au mot : « Küresel Güney » trouve aussi « Küresel Güney'in », « Küresel Güneyin »,
« Birleşmiş Milletlere »... (le dernier mot peut porter un suffixe). Majuscules turques gérées (İ/i, I/ı).

    python scripts/oeil/parlements/tr.py "Küresel Güney" 2015 2026

Premier passage : une centaine de séances par an, deux requêtes par séance, une par seconde ; puis tout est local.
"""
import html as _html
import json
import re
import sys

try:
    from . import _eurasie as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _eurasie as c
    import _extraits as x

NOM = "Turquie"
CHAMBRE = "Grande Assemblée nationale de Turquie (TBMM), séance plénière"
LANGUE = "tr"
SOURCE = "https://tbmm.gov.tr/Tutanaklar/TutanakMetinleri"

SITE = "https://tbmm.gov.tr"   # sans « www » : l'adresse avec « www » fait deux redirections à chaque requête
PAUSE = 1.0
PREMIERE_LEGISLATURE = 20   # la liste officielle commence à la 20e législature (1996)
MOIS = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7, "ağustos": 8,
        "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
MAJ = "A-ZÇĞİÖŞÜÂÎÛ"
# Début d'une prise de parole : « BAŞKAN – », « MURAT EMİR (Ankara) – », « CHP GRUBU ADINA ... (Devamla) – ».
ORATEUR = re.compile(rf"^([{MAJ}][{MAJ}0-9 .,’'\-]{{1,110}}?)((?:\s*\([^)]{{1,70}}\))*)\s*[–—-]\s+(.*)$", re.S)


# Titres de l'ordre du jour intercalés dans le débat (« 53.- Karabük Milletvekili ...’ın ... açıklaması », « VII.- ... »,
# « A) Çeşitli İşler ») : ce ne sont pas des paroles prononcées.
TITRE = re.compile(r"^(?:\d+\s*\.\s*-|[IVXLC]+\s*\.\s*-|[A-ZÇĞİÖŞÜ]\)\s)")


def _plie(texte: str) -> str:
    """Minuscules à la turque (İ -> i, I -> ı), sans changer la longueur du texte."""
    p = texte.replace("İ", "i").replace("I", "ı").lower()
    return p if len(p) == len(texte) else "".join((ch.lower() if len(ch.lower()) == 1 else ch) for ch in texte.replace("İ", "i").replace("I", "ı"))


def _periodes() -> list[tuple[int, int]]:
    h = c.obtenir("tr", SOURCE, pause=PAUSE, delai=45, fermer=True, jours=1)
    p = {(int(a), int(b)) for a, b in re.findall(r"DoneminTutanakMetinleri\?Donem=(\d+)&(?:amp;)?YasamaYili=(\d+)", h)}
    if not p:
        raise RuntimeError("tr : liste des législatures introuvable sur " + SOURCE)
    return sorted(x for x in p if x[0] >= PREMIERE_LEGISLATURE)


def _seances_periode(donem: int, yil: int, courante: bool) -> list[dict]:
    h = c.obtenir("tr", SITE + "/Tutanaklar/DoneminTutanakMetinleri", {"Donem": donem, "YasamaYili": yil},
                  pause=PAUSE, delai=45, fermer=True, jours=1 if courante else None)
    seances = []
    for ligne in re.findall(r"<tr>(.*?)</tr>", h, flags=re.S):
        lien = re.search(r'href="/Tutanaklar/Tutanak\?Id=([0-9a-f-]{36})"[^>]*>\s*(\d+)\s*\.\s*Birleşim', ligne)
        date = re.search(r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(\d{4})", c.sans_balises(ligne.split("</a>", 1)[-1]))
        if not lien or not date or _plie(date.group(2)) not in MOIS:
            continue
        seances.append({"id": lien.group(1), "donem": donem, "yil": yil, "birlesim": int(lien.group(2)),
                        "date": f"{date.group(3)}-{MOIS[_plie(date.group(2))]:02d}-{int(date.group(1)):02d}",
                        "page": f"{SITE}/Tutanaklar/Tutanak?Id={lien.group(1)}"})
    return seances


def _liste(debut: int, fin: int) -> list[dict]:
    """Toutes les séances plénières dont la date tombe entre `debut` et `fin`, de la plus ancienne à la plus récente."""
    periodes = _periodes()
    derniere = periodes[-1]
    fichier = c.dossier("tr") / "calendrier.json.gz"
    connu = c.lire(fichier) if c.frais(fichier, None) else {}
    seances = []
    for donem, yil in periodes:
        cle = f"{donem}-{yil}"
        # Une année législative close ne bouge plus : sa plage de dates est gardée pour ne relire que les listes utiles.
        if cle in connu and (donem, yil) < derniere and (connu[cle][1] < debut or connu[cle][0] > fin):
            continue
        lot = _seances_periode(donem, yil, (donem, yil) >= periodes[-2] if len(periodes) > 1 else True)
        if lot and (donem, yil) < derniere:
            connu[cle] = [min(int(s["date"][:4]) for s in lot), max(int(s["date"][:4]) for s in lot)]
        seances += [s for s in lot if debut <= int(s["date"][:4]) <= fin]
    c.ecrire(fichier, connu)
    return sorted(seances, key=lambda s: (s["date"], s["donem"], s["yil"], s["birlesim"]))


def _decouper(html: str) -> list[dict]:
    """Prises de parole d'un tutanak. Le sommaire et le résumé de la séance précédente, placés avant la première
    prise de parole, ne sont pas gardés."""
    prises, courante = [], None
    for p in re.findall(r"<p\b[^>]*>(.*?)</p>", html, flags=re.S):
        t = c.plat(_html.unescape(re.sub(r"<[^>]+>", "", p)).replace("\xa0", " "))
        if not t or TITRE.match(t):
            continue
        m = ORATEUR.match(t)
        if m and not m.group(1).rstrip().endswith((".", ",")):   # « VII.- BAŞLIK » est un titre, pas un orateur
            nom = c.plat(m.group(1)).strip(" ,")
            g = re.match(rf"^(.+?) GRUBU ADINA (.+)$", nom)
            parti, nom = (g.group(1), g.group(2)) if g else ("", nom)
            lieu = [x for x in re.findall(r"\(([^)]+)\)", m.group(2)) if _plie(x) not in ("devamla", "devamla)")]
            courante = {"orateur": nom + (f" ({lieu[0]})" if lieu else ""), "parti": parti, "textes": [m.group(3)]}
            prises.append(courante)
        elif courante is not None:
            courante["textes"].append(t)
    return [{"orateur": x["orateur"], "parti": x["parti"], "texte": c.plat(" ".join(x["textes"]))} for x in prises]


def _seance(s: dict) -> dict:
    """{url, prises} d'une séance ; `prises` est vide et `url` vaut la page de la séance si le TBMM ne publie pas de HTML."""
    fichier = c.dossier("tr") / "seances" / f"{s['id']}.json.gz"
    if c.frais(fichier, None):
        return c.lire(fichier)
    page = c.obtenir("tr", s["page"], pause=PAUSE, delai=45, fermer=True, cache=False)
    liens = re.findall(r'href="(https://cdn\.tbmm\.gov\.tr/[^"]+?\.html?)"', page)
    if not liens:
        if "tutanak-detay" not in page:
            raise RuntimeError(f"tr : page de séance inattendue {s['page']}")
        fiche = {**s, "url": s["page"], "prises": [], "sans_html": True}
    else:
        prises = _decouper(c.obtenir("tr", _html.unescape(liens[0]), pause=PAUSE, delai=45, fermer=True, cache=False, encodage="auto"))
        fiche = {**s, "url": _html.unescape(liens[0]), "prises": prises, "sans_html": False}
    c.ecrire(fichier, fiche)
    return fiche


def _completer(prises: list[dict]) -> list[dict]:
    """La circonscription et le groupe ne sont imprimés qu'à certaines prises de parole d'un orateur dans la séance :
    on les reporte sur ses autres prises (« MURAT EMİR (Devamla) » = « MURAT EMİR (Ankara) »)."""
    lieux, partis = {}, {}
    for p in prises:
        nom = p["orateur"].split(" (")[0]
        if " (" in p["orateur"]:
            lieux.setdefault(nom, p["orateur"])
        if p["parti"]:
            partis.setdefault(nom, p["parti"])
    return [{**p, "orateur": lieux.get(p["orateur"].split(" (")[0], p["orateur"]),
             "parti": p["parti"] or partis.get(p["orateur"].split(" (")[0], "")} for p in prises]


def _corpus(debut: int, fin: int):
    seances = _liste(debut, fin)
    manquantes = sum(1 for s in seances if not (c.dossier("tr") / "seances" / f"{s['id']}.json.gz").exists())
    if manquantes:
        c.suivi(f"tr : {manquantes} tutanak à télécharger sur {len(seances)}")
    for s in seances:
        fiche = _seance(s)
        yield s, {**fiche, "prises": _completer(fiche["prises"])}


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière qui contiennent l'expression (suffixes du dernier mot admis), par année."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    sigle = c.mots(expression)[-1].isupper() and len(c.mots(expression)[-1]) <= 5
    motif = c.motif(_plie(expression), suffixes="apostrophe" if sigle else True)
    occurrences, seances, sans_html, vides, vues = [], 0, 0, 0, {}
    for s, fiche in _corpus(ans[0], ans[-1]):
        seances += 1
        sans_html += 1 if fiche.get("sans_html") else 0
        vides += 1 if not fiche["prises"] and not fiche.get("sans_html") else 0
        for p in fiche["prises"]:
            m = motif.search(_plie(p["texte"]))
            if m:
                forme = _plie(c.plat(p["texte"][m.start():m.end()]))
                vues[forme] = vues.get(forme, 0) + 1
                occurrences.append({"date": s["date"], "orateur": p["orateur"], "parti": p["parti"], "url": fiche["url"],
                                    "extrait": c.extrait(p["texte"], m.start(), m.end())})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    principales = ", ".join(f"« {f} » {n}" for f, n in sorted(vues.items(), key=lambda x: -x[1])[:6])
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière du TBMM (tours du président et interruptions "
                        f"compris) dans {seances} tutanak relus en entier ; le dernier mot peut porter un suffixe turc, "
                        f"ce qui peut aussi attraper un mot plus long qui commence pareil"
                        + (f" (premières formes trouvées : {principales})" if principales else "") +
                        f" ; {sans_html} séance(s) sans texte HTML publié et {vides} "
                        f"séance(s) au découpage vide ne sont pas comptées ; le sommaire et les titres de l'ordre du jour sont exclus ; le parti "
                        f"n'est connu que pour les orateurs de groupe ; le lien mène au tutanak de la séance entière ; "
                        f"les commissions ne sont pas couvertes ; une formule écrite en chiffres (« 5'ten ») et la même en lettres "
                        f"(« beşten ») se cherchent séparément.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an, compté sur les tutanak locaux (les télécharge s'ils manquent)."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if ans:
        for s, fiche in _corpus(ans[0], ans[-1]):
            par_an[int(s["date"][:4])] += len(fiche["prises"])
    return par_an


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression (suffixes du dernier mot
    admis, comme dans `chercher`), réparties sur toute l'année : toutes celles des tutanak de l'année sont relevées
    dans l'ordre des séances, puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de
    l'expression ; le lien mène au tutanak de la séance entière.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    if annee not in c.annees(annee, annee):
        return []
    motifs = []
    for n in x.noms(expression):
        sigle = c.mots(n)[-1].isupper() and len(c.mots(n)[-1]) <= 5
        motifs.append(c.motif(_plie(n), suffixes="apostrophe" if sigle else True))
    msig = x.motif_sigles(sigles)
    occurrences = []
    for s, fiche in _corpus(annee, annee):
        for p in fiche["prises"]:
            plie = _plie(p["texte"])   # même longueur que le texte : les positions valent pour les deux
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(plie))), default=None)
            if r := x.premiere(nom, x.portee(msig.search(p["texte"])) if msig else None):
                occurrences.append((s["date"], p, fiche["url"], *r))
    return [x.fiche(date, p["orateur"], p["parti"], lien, x.passage(p["texte"], a, b), forme if msig else None)
            for date, p, lien, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[5]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Küresel Güney"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2015, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
