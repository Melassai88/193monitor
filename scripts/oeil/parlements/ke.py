"""Kenya : prises de parole en séance plénière de l'Assemblée nationale (The Hansard).

Source : les Hansards publiés en PDF par le Parlement du Kenya (parliament.go.ke, page « Hansard » de la National
Assembly), sans clé. Le site n'a pas de recherche plein texte : on télécharge une fois le PDF de chaque séance listée
(11e, 12e et 13e législatures, 2013 à aujourd'hui), on en extrait le texte, on le découpe en prises de parole d'après
les en-têtes d'orateur (« Hon. George Murugara (Tharaka, UDA): », « Hon. Speaker: ») et on cherche l'expression exacte
dans ce corpus local (`input/parlements/ke/seances/`). Le premier appel est très long (environ 1 500 PDF), les
suivants sont immédiats.

    python scripts/oeil/parlements/ke.py "Global South" 2012 2026
"""
import gzip
import hashlib
import html
import json
import re
import sys
import time

try:
    from . import _sud as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _sud as c
    import _extraits as x

NOM = "Kenya"
CHAMBRE = "National Assembly"
LANGUE = "en"
SOURCE = "https://www.parliament.go.ke/the-national-assembly/house-business/hansard"

PAUSE = 1.5
# Valeurs du filtre « Parliament » de la page, de la plus récente à la plus ancienne ; la première est en cours.
LEGISLATURES = ["2022", "2021", "2020", "2019", "2018", "2017", "2013"]
FRAICHEUR = 12 * 3600

_MOIS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"])}
_DATE_JM = re.compile(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})[\s,]+(\d{4})")
_DATE_MJ = re.compile(r"([A-Za-z]{3,9})\s+(\d{1,2})\s*(?:st|nd|rd|th)?[\s,]+(\d{4})")
# Le tableau des Hansards se reconnaît à la classe UPPERCASE de ses cellules (les autres tableaux de la page listent
# l'ordre du jour et un rappel des trois derniers Hansards).
_LIGNE = re.compile(r'(?s)<td class="UPPERCASE [^"]*views-field-field-pdf">.*?<a href="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.I)
_TITRES = r"(?:Hon|Mr|Ms|Mrs|Dr|Prof|Eng|Sen|Capt|Maj|Col|Gen|Rev|Amb|CPA|Arch|Bishop|Pastor|Sheikh)"
_ORATEUR = re.compile(
    r"^[ \t]*("
    r"Hon\. [^:\n]{1,110}?"                                             # Hon. George Murugara (Tharaka, UDA)
    r"|An Hon(?:ourable|\.) Member|(?:Several )?Hon(?:ourable|\.) Members"
    r"|The [A-Z][^:\n]{1,150}?(?:\n[^:\n]{1,80}?)?\(" + _TITRES + r"\.?[^:\n)]{1,80}\)"   # The Temporary Speaker (Hon. X)
    r"|(?:The )?(?:Temporary |Deputy )?(?:Speaker|Chairman|Chairlady|Chairperson)"
    r"):[ \t]*", re.M)
_ENTETE_PAGE = re.compile(r"(?im)^[^\n]{0,40}\d{4}[ \t]+NATIONAL ASSEMBLY DEBATES[ \t]+\d+[ \t]*$")
_AVIS = re.compile(r"(?is)Disclaimer:\s+The electronic version of the Official Hansard Report is for information\s+"
                   r"purposes\s+only\.\s+A\s+certified\s+(?:version|copy)\s+of\s+this\s+Report\s+can\s+be\s+obtained\s+"
                   r"from\s+the\s+Hansard\s+Editor\.")
_PAGE = re.compile(r"⟦(\d+)⟧")


def _date(texte: str) -> str | None:
    """Première date lisible (« 10th November 2026 », « November 10, 2026 ») → AAAA-MM-JJ."""
    trouvees = []
    for m in _DATE_JM.finditer(texte):
        trouvees.append((m.start(), m.group(1), m.group(2), m.group(3)))
    for m in _DATE_MJ.finditer(texte):
        trouvees.append((m.start(), m.group(2), m.group(1), m.group(3)))
    for _, j, mois, an in sorted(trouvees):
        k = next((v for nom, v in _MOIS.items() if nom.startswith(mois.lower()[:3]) and mois.lower() in (nom, nom[:3], nom[:4])), None)
        if k and 1 <= int(j) <= 31 and 1990 <= int(an) <= 2100:
            return f"{int(an):04d}-{k:02d}-{int(j):02d}"
    return None


def _catalogue(index: dict, journal: bool) -> None:
    """Complète index["documents"] {url: titre} en parcourant les pages de la liste, législature par législature."""
    for valeur in LEGISLATURES:
        en_cours = valeur == LEGISLATURES[0]
        if valeur in index["listes_completes"] or (en_cours and time.time() - index["vu_le"] < FRAICHEUR):
            continue
        page = 0
        while True:
            t = c.obtenir("ke", SOURCE, {"title": " ", "field_parliament_value": valeur, "page": page}, pause=PAUSE,
                          cache=not en_cours, valide=lambda x: "field_parliament_value" in x)
            lignes = [(html.unescape(u), c.plat(html.unescape(re.sub(r"<[^>]+>", " ", ti)))) for u, ti in _LIGNE.findall(t)]
            neufs = [u for u, _ in lignes if u not in index["documents"]]
            for u, ti in lignes:
                index["documents"].setdefault(u, ti)
            if journal:
                print(f"liste {valeur} page {page} : {len(lignes)} lignes, {len(neufs)} nouvelles", file=sys.stderr, flush=True)
            # dernière page, ou (législature en cours déjà parcourue une fois) page sans nouveauté : on s'arrête
            if not lignes or f"page={page + 1}" not in t or (en_cours and not neufs and valeur in index["deja_parcourues"]):
                break
            page += 1
        if en_cours:
            index["vu_le"] = time.time()
            if valeur not in index["deja_parcourues"]:
                index["deja_parcourues"].append(valeur)
        else:
            index["listes_completes"].append(valeur)
        c.ecrire_json("ke", "index.json", index)


def _est_orateur(nom: str) -> bool:
    hors = re.sub(r"\([^)]*\)", "", nom)
    return "," not in hors and ";" not in hors and len(hors.split()) <= 14 and not re.search(r"[.?!] [a-z]", hors)


def _decouper(pages: list[str]) -> list[list]:
    """Pages d'un Hansard → [[orateur, parti, page, texte], ...]."""
    morceaux = []
    for k, p in enumerate(pages, 1):
        p = _ENTETE_PAGE.sub("", _AVIS.sub("", c.nfc(p)))
        morceaux.append(f" ⟦{k}⟧ " + p)
    corps = "\n".join(morceaux)
    bornes = [(m.start(), m.end(), c.plat(m.group(1))) for m in _ORATEUR.finditer(corps) if _est_orateur(m.group(1))]
    prises = []
    for k, (a, b, orateur) in enumerate(bornes):
        fin = bornes[k + 1][0] if k + 1 < len(bornes) else len(corps)
        vues = _PAGE.findall(corps[:a])
        texte = c.plat(_PAGE.sub(" ", corps[b:fin]))
        parti = ""
        if (g := re.findall(r"\(([^()]*)\)", orateur)) and "," in g[-1]:   # (Tharaka, UDA) : circonscription, parti
            parti = g[-1].rsplit(",", 1)[1].strip()
        if texte:
            prises.append([orateur, parti, int(vues[-1]) if vues else 1, texte])
    return prises


def _fichier(url: str):
    return c.dossier("ke", "seances") / (hashlib.sha256(url.encode("utf-8")).hexdigest()[:24] + ".json.gz")


def _synchroniser(journal: bool = False) -> dict:
    """Met à jour le corpus local et rend l'index : documents listés, séances extraites {url: {date, n, pages}}, échecs."""
    index = c.lire_json("ke", "index.json") or {"documents": {}, "seances": {}, "echecs": {}, "listes_completes": [],
                                                 "deja_parcourues": [], "vu_le": 0}
    _catalogue(index, journal)
    a_faire = [u for u in index["documents"] if u not in index["seances"] and u not in index["echecs"]]
    for k, url in enumerate(a_faire, 1):
        try:
            pages = c.pages_pdf("ke", url, pause=PAUSE, garder_pdf=False)
        except c.SourceIndisponible as e:
            index["echecs"][url] = str(e)[:300]
            continue
        entier = "\n".join(pages)
        if len(entier.strip()) < 500:
            index["echecs"][url] = "PDF sans couche texte (numérisé) ou vide"
            continue
        date = _date("\n".join(pages[:2])[:3000]) or _date(index["documents"][url]) or _date(url.replace("%20", " ").replace("_", " "))
        prises = _decouper(pages)
        with gzip.open(_fichier(url), "wt", encoding="utf-8") as f:
            json.dump({"url": url, "date": date, "prises": prises}, f, ensure_ascii=False)
        index["seances"][url] = {"date": date, "n": len(prises), "pages": len(pages)}
        if journal:
            print(f"{k}/{len(a_faire)} {date} {len(prises)} prises, {len(pages)} p. {url[-60:]}", file=sys.stderr, flush=True)
        if k % 20 == 0:
            c.ecrire_json("ke", "index.json", index)
    c.ecrire_json("ke", "index.json", index)
    return index


def _seances_par_an(index: dict) -> dict:
    n = {}
    for v in index["seances"].values():
        if v["date"] and v["n"]:   # un document sans aucune prise de parole (ordre du jour...) n'est pas une séance
            n[int(v["date"][:4])] = n.get(int(v["date"][:4]), 0) + 1
    return n


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière de l'Assemblée nationale qui contiennent l'expression exacte, par année."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    index = _synchroniser()
    occurrences = []
    seances = sorted((v["date"], u) for u, v in index["seances"].items() if v["date"] and ans[0] <= int(v["date"][:4]) <= ans[-1])
    for date, url in seances:
        with gzip.open(_fichier(url), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, parti, page, texte in seance["prises"]:
            if m := motif.search(texte):
                occurrences.append({"date": date, "orateur": orateur, "parti": parti, "url": f"{url}#page={page}",
                                    "extrait": c.extrait(texte, m)})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    nb = _seances_par_an(index)
    sans_date = sum(1 for v in index["seances"].values() if not v["date"])
    detail = ", ".join(f"{a} : {nb.get(a, 0)}" for a in ans)
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière de la National Assembly du Kenya, découpées "
                        f"automatiquement d'après les en-têtes d'orateur dans le texte extrait des PDF du Hansard et relues "
                        f"une à une ; le corpus local ne contient que les séances que le site du Parlement liste, soit par "
                        f"an ({detail}) : une année pauvre en séances est une année mal couverte par le site, pas une année "
                        f"calme ; {len(index['echecs'])} PDF illisible(s), numérisé(s) ou introuvable(s) et {sans_date} "
                        f"séance(s) sans date lisible ne sont pas compté(s) ; le Sénat et les commissions ne sont pas "
                        f"couverts ; le parti est celui écrit au Hansard après la circonscription (absent pour la "
                        f"présidence et les ministres) ; une partie des débats est en kiswahili ; attention aux homonymes kényans "
                        f"(« Security Council » compte aussi le « National Security Council » du pays, environ la moitié des "
                        f"cas) ; le lien ouvre le PDF de la "
                        f"séance à la page de la prise de parole.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an dans le corpus local (même découpage que `chercher`)."""
    index = _synchroniser()
    total = {a: 0 for a in c.annees(debut, fin)}
    for v in index["seances"].values():
        if v["date"] and int(v["date"][:4]) in total:
            total[int(v["date"][:4])] += v["n"]
    return total


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles du corpus local (mis à jour comme dans `chercher`) sont relevées dans l'ordre des séances,
    puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ; le lien ouvre
    le PDF de la séance à la page de la prise de parole.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    motifs, msig = [c.motif(n) for n in x.noms(expression)], x.motif_sigles(sigles)
    try:
        index = _synchroniser()
    except c.SourceIndisponible as e:   # site fermé ou en panne : on lit le corpus déjà sur le disque, sans mise à jour
        index = c.lire_json("ke", "index.json")
        if not index or not index.get("seances"):
            raise
        print(f"ke {annee} : mise à jour du corpus impossible ({str(e)[:120]}), lecture du corpus local tel quel",
              file=sys.stderr, flush=True)
    seances = sorted((v["date"], u) for u, v in index["seances"].items() if v["date"] and int(v["date"][:4]) == annee)
    occurrences = []
    for date, url in seances:
        with gzip.open(_fichier(url), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, parti, page, texte in seance["prises"]:
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
            if r := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
                occurrences.append((date, orateur, parti, f"{url}#page={page}", texte, *r))
    return [x.fiche(date, orateur, parti, lien, x.passage(texte, a, b), forme if msig else None)
            for date, orateur, parti, lien, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[7]) if msig else None)]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--synchroniser":
        i = _synchroniser(journal=True)
        print(len(i["seances"]), "séances dans le corpus,", len(i["echecs"]), "échecs")
        sys.exit(0)
    expr = sys.argv[1] if len(sys.argv) > 1 else "Global South"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
