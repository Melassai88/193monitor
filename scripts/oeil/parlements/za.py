"""Afrique du Sud : séances plénières du Parlement (Assemblée nationale, Conseil national des provinces, séances communes).

Source : les Hansards republiés par le Parliamentary Monitoring Group (PMG), association indépendante qui met en
ligne les comptes rendus du Parlement ; API ouverte, sans clé. La recherche plein texte rend des documents (une
séance entière). Chaque séance trouvée est téléchargée, découpée en prises de parole d'après les en-têtes d'orateur
du Hansard (« Mr J S MALEMA: », « The MINISTER OF FINANCE: »), et l'expression exacte y est vérifiée.

    python scripts/oeil/parlements/za.py "Global South" 2012 2026
"""
import html
import json
import re
import sys

try:
    from . import _nljpza as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _nljpza as c
    import _extraits as x

NOM = "Afrique du Sud"
CHAMBRE = "Parlement (National Assembly et National Council of Provinces)"
LANGUE = "en"
SOURCE = "https://pmg.org.za/hansards/"

API = "https://api.pmg.org.za"
PAUSE = 1.0
PAR_PAGE = 50
MAX_DOCUMENTS = 600   # au-delà, on ne télécharge plus les séances : comptage de documents, non relu

# En-tête d'orateur : civilité ou « The », puis un nom ou une fonction en capitales, puis « : ». Il ouvre un paragraphe
# (marqué ¶) ou suit une fin de phrase, et peut être coupé par un saut de paragraphe (« THE DEPUTY MINISTER ... ¶ (Mr A Botes): »).
_ORATEUR = re.compile(
    r"(?:^|(?<=¶ )|(?<=[.!?:\]”\"…] ))"
    r"(?=(((?:The|THE|An|AN|Mr|Mrs|Ms|Miss|Dr|Prof|Adv|Rev|Hon|Chief|Prince|Princess|Inkosi|Nkosi|Kgosi|Hosi|Gen|Bishop|Pastor|"
    r"Sheikh|Mnr|Mev|Me|Mnu|Nksz|Nkosz|Nkskz|Nksk|Moh|Mof|Mong|Mme|Vho|Muf|Man|Njing|Umntwana|Ambassador|Judge|Cllr|Cde|"
    r"Comrade|Rre)\.? (?:[^:()¶?!]|¶(?<=- ¶)){2,90}?)\s*(?:¶\s*)?(\([^()]{1,90}\))?\s*:\s))")
_PETITS = {"of", "and", "in", "the", "for", "to", "on", "de", "du", "van", "der", "den", "le", "la", "ka", "wa", "ya"}
_PARTI = re.compile(r"^[A-Z][A-Za-z+\-]{1,9}( [A-Z][A-Za-z+\-]{1,9})?$")
_CIVILITE = re.compile(r"(Mr|Ms|Mrs|Miss|Dr|Prof|Adv|Rev|Cllr|Mnr|Mev|Mnu)\b")


def _entete(m: re.Match):
    """(orateur, parti) si la capture est bien un en-tête d'orateur, sinon None. Tout ce qui suit la civilité doit
    être en capitales (« Mr J S MALEMA », « The MINISTER OF FINANCE ») : une phrase ordinaire qui se termine par
    deux-points n'est pas un orateur."""
    orateur = re.sub(r"(?<=[A-Z])- (?=[A-Z])", "-", c.plat(m.group(2).replace("¶", " ")))
    if " " not in orateur:
        return None
    mots = re.findall(r"[^\W\d_]+", orateur.split(" ", 1)[1])
    if not any(len(w) >= 3 and w.isupper() for w in mots) or any(not w.isupper() and w.lower() not in _PETITS for w in mots):
        return None
    entre = c.plat((m.group(3) or "").replace("¶", " ").strip("() "))
    if entre and _PARTI.match(entre) and not _CIVILITE.match(entre) and sum(ch.isupper() for ch in entre) >= 2:
        return orateur, entre                # « Mr X (ANC): » : rare, mais le parti est alors écrit
    return (f"{orateur} ({entre})" if entre else orateur), ""   # « The HOUSE CHAIRPERSON (Ms Z Majozi): »


def _recherche(expression: str, debut: int, fin: int, page: int = 0, n: int = PAR_PAGE) -> dict:
    p = {"q": '"' + expression.replace('"', " ").strip() + '"', "type": "hansard",
         "start_date": f"{debut}-01-01", "end_date": f"{fin}-12-31", "per_page": n, "page": page}
    d = json.loads(c.obtenir("za", f"{API}/search/", p, pause=PAUSE))
    if "hits" not in d:
        raise RuntimeError(f"réponse inattendue de la recherche PMG : {str(d)[:300]}")
    return d


def _documents(expression: str, debut: int, fin: int) -> list[dict]:
    docs, page = {}, 0
    while True:
        d = _recherche(expression, debut, fin, page)
        for r in d["results"]:
            s = r["_source"]
            if r["_id"].startswith("hansard_") and debut <= int(s["date"][:4]) <= fin:
                docs[s["model_id"]] = {"id": s["model_id"], "date": s["date"][:10], "titre": s.get("title") or "",
                                       "url": f"https://pmg.org.za/hansard/{s['model_id']}/"}
        page += 1
        if not d["results"] or page * PAR_PAGE >= d["hits"]:
            break
    return sorted(docs.values(), key=lambda x: (x["date"], x["id"]))


def _paragraphes(corps: str) -> list[str]:
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", corps or "")
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</li>|</tr>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\r", "\n")
    return [p for p in (c.plat(x) for x in t.split("\n")) if p]


def _prises_de_parole(corps: str) -> tuple[list[dict], str]:
    """(prises de parole, texte entier). Une prise de parole court d'un en-tête d'orateur au suivant."""
    paras = _paragraphes(corps)
    texte = " ¶ ".join(p.replace("¶", " ") for p in paras)
    bornes = []   # (début de l'en-tête, début du propos, orateur, parti) ; la recherche admet les candidats imbriqués
    for m in _ORATEUR.finditer(texte):
        if (e := _entete(m)) and (not bornes or m.start() >= bornes[-1][1]):
            bornes.append((m.start(), m.start() + len(m.group(1)), *e))
    prises = []
    for k, (_, depuis, orateur, parti) in enumerate(bornes):
        fin = bornes[k + 1][0] if k + 1 < len(bornes) else len(texte)
        prises.append({"orateur": orateur, "parti": parti, "texte": c.plat(texte[depuis:fin].replace("¶", " "))})
    return prises, " ".join(paras)


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    if expression.strip().lower().endswith("south"):
        # « the global South African community » contient la suite de mots mais pas la formule : on l'écarte.
        motif = re.compile(motif.pattern + r"(?![\s\-]+Africa)", re.IGNORECASE)
    premier = _recherche(expression, ans[0], ans[-1])
    couverture = ("la collection PMG est mince avant 2009 (rien en 2001 et de 2003 à 2005) et les séances récentes "
                  "publiées seulement en vidéo n'ont pas de texte")

    if premier["hits"] > MAX_DOCUMENTS:
        for b in premier["bincount"]["years"]:
            a = int(b["key_as_string"][:4])
            if a in par_an:
                par_an[a] = b["doc_count"]
        return {"par_an": par_an, "premiere": None, "exemples": [],
                "limites": (f"Expression trop fréquente ({premier['hits']} séances) pour relire les textes : le compte est "
                            f"ici un nombre de SÉANCES (documents) donné par le moteur, non vérifié ; {couverture}.")}

    occurrences, faux, sans_orateur = [], 0, 0
    for d in _documents(expression, ans[0], ans[-1]):
        fiche = json.loads(c.obtenir("za", f"{API}/hansard/{d['id']}/", pause=PAUSE))
        prises, entier = _prises_de_parole(fiche.get("body") or "")
        trouvees = [(p, m) for p in prises if (m := motif.search(p["texte"]))]
        if not trouvees:
            if m := motif.search(entier):   # avant tout en-tête d'orateur, ou séance au format non découpable
                sans_orateur += 1
                trouvees = [({"orateur": "", "parti": "", "texte": entier}, m)]
            else:
                faux += 1
        for p, m in trouvees:
            occurrences.append({"date": d["date"], "orateur": p["orateur"], "parti": p["parti"], "url": d["url"],
                                "extrait": c.extrait(p["texte"], m)})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière (NA, NCOP, séances communes), découpées d'après les "
                        f"en-têtes d'orateur du Hansard et relues une à une ; {faux} séance(s) rendue(s) par le moteur sans "
                        f"l'expression exacte écartée(s), {sans_orateur} comptée(s) pour une occurrence faute d'orateur "
                        f"repérable ; l'orateur vient d'un découpage automatique (à relire quand c'est un président de séance), le "
                        f"parti n'est presque jamais écrit au Hansard, « ... South Africa(n) » n'est pas compté, les liens ouvrent "
                        f"la séance entière sur le site du PMG (pas celui du Parlement), les commissions ne sont pas comptées, et "
                        f"{couverture}.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """None : la source ne donne pas le nombre total de prises de parole sans télécharger toutes les séances.
    `volume_documents` donne un nombre de séances avec texte par an, à défaut."""
    return None


def volume_documents(debut: int = 2000, fin: int = 2026) -> dict:
    """Nombre de séances (Hansards) par an dont le texte contient le mot « hon », présent dans à peu près toute séance
    transcrite : une approximation du nombre de séances disposant d'un texte, pas un décompte officiel."""
    ans = c.annees(debut, fin)
    d = json.loads(c.obtenir("za", f"{API}/search/", {"q": "hon", "type": "hansard", "per_page": 1}, pause=PAUSE))
    lus = {int(b["key_as_string"][:4]): b["doc_count"] for b in d["bincount"]["years"]}
    return {a: lus.get(a, 0) for a in ans}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes les séances de l'année que le moteur associe à l'expression sont téléchargées et découpées comme
    dans `chercher`, les prises de parole qui ont l'expression sont relevées dans l'ordre des séances, puis on en tire
    un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ; le lien ouvre la séance entière.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    une prise de parole est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme rencontrée et chaque
    fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = []
    for n in noms:
        motif = c.motif(n)
        if n.strip().lower().endswith("south"):
            motif = re.compile(motif.pattern + r"(?![\s\-]+Africa)", re.IGNORECASE)   # comme dans `chercher`
        motifs.append(motif)
    seances = {}
    for terme in noms + (list(sigles) if msig else []):
        for d in _documents(terme, annee, annee):
            seances.setdefault(d["id"], d)
    seances = sorted(seances.values(), key=lambda d: (d["date"], d["id"]))

    def reperer(texte: str):
        nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
        return x.premiere(nom, x.portee(msig.search(texte)) if msig else None)

    occurrences = []
    for d, fiche in x.lire_tous(seances, lambda d: json.loads(c.obtenir("za", f"{API}/hansard/{d['id']}/", pause=PAUSE))):
        prises, entier = _prises_de_parole(fiche.get("body") or "")
        trouvees = [(p, o) for p in prises if (o := reperer(p["texte"]))]
        if not trouvees and (o := reperer(entier)):   # séance au format non découpable : un extrait sans orateur
            trouvees = [({"orateur": "", "parti": "", "texte": entier}, o)]
        occurrences += [(d, p, *o) for p, o in trouvees]
    return [x.fiche(d["date"], p["orateur"], p["parti"], d["url"], x.passage(p["texte"], a, b), forme if msig else None)
            for d, p, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[4]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Global South"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
