"""Inde : débats de la Lok Sabha (chambre basse), hors questions-réponses.

Le fichier s'appelle `in_.py` parce que `in` est un mot réservé de Python : `from scripts.oeil.parlements import in_`.

Source : la bibliothèque numérique officielle du Parlement indien, elibrary.sansad.in (DSpace, API ouverte sans clé
ni compte), collection « Part 2 (Other than Questions And Answers) » des débats de la Lok Sabha. Son moteur cherche
dans le texte intégral. Chaque résultat est un POINT DE DÉBAT (une discussion, une déclaration de ministre, une
question soulevée par un député), pas une prise de parole : c'est l'unité comptée ici. Le texte de chaque point
trouvé est téléchargé et relu pour vérifier l'expression exacte et repérer l'orateur.

Voies écartées le 16/11/2026 : eparlib.nic.in ne se résout plus (DNS), eparlib.sansad.in ne répond pas (délai
dépassé), et la recherche de sansad.in (api_ls/debate/debate-search) ne cherche que dans les TITRES des débats.

    python scripts/oeil/parlements/in_.py "Global South" 2012 2026
"""
import json
import re
import sys

try:
    from . import _debrin as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _debrin as c
    import _extraits as x

NOM = "Inde"
CHAMBRE = "Lok Sabha"
LANGUE = "en"
SOURCE = "https://elibrary.sansad.in/"

API = "https://elibrary.sansad.in/server/api"
COLLECTION = "03c67f26-e547-4c6f-914d-e4b443281a8c"   # Lok Sabha Debates, Part 2 (Other than Questions And Answers)
PAUSE = 1.0
MAX_POINTS = 300   # au-delà, on ne télécharge plus les textes : compteur du moteur, non relu

# Ligne d'orateur des comptes rendus en anglais : « SHRI SHASHI THAROOR (THIRUVANANTHAPURAM): », « HON. SPEAKER: »
_ORATEUR = re.compile(
    r"((?:SHRI|SHRIMATI|SMT\.?|DR\.?|PROF\.?|KUMARI|KUNWAR|ADV\.?|SUSHRI|SARDAR|COL\.?|CAPT\.?|MS\.?|"
    r"THE (?:PRIME )?MINISTER|THE [A-Z ]{0,40}MINISTER|HON\. (?:SPEAKER|CHAIRPERSON|DEPUTY SPEAKER)|"
    r"MR\. (?:SPEAKER|CHAIRMAN|DEPUTY SPEAKER)|MADAM (?:SPEAKER|CHAIRPERSON|CHAIRMAN))"
    r"[A-Z0-9 .,'’()&\-]{0,160}?)\s*:")


def _recherche(expression: str | None, annee: int, page: int = 0, taille: int = 100) -> tuple[int, list[dict]]:
    """(nombre total du moteur, points de débat de la page) pour une année civile, du plus ancien au plus récent."""
    p = {"scope": COLLECTION, "dsoType": "ITEM", "query": '"' + c.plat(expression.replace('"', " ")) + '"' if expression else "",
         "f.dateIssued": f"[{annee} TO {annee}],equals", "sort": "dc.date.issued,ASC", "page": page, "size": taille}
    d = json.loads(c.obtenir("in", f"{API}/discover/search/objects", p, pause=PAUSE,
                             age_max=24 if annee >= c.annee_en_cours() else None))
    try:
        sr = d["_embedded"]["searchResult"]
        total = sr["page"]["totalElements"]
    except (KeyError, TypeError):
        raise RuntimeError(f"réponse inattendue de elibrary.sansad.in : {str(d)[:300]}")
    points = []
    for o in sr.get("_embedded", {}).get("objects", []):
        io = o["_embedded"]["indexableObject"]
        md = io.get("metadata", {})
        g = lambda k: (md.get(k) or [{}])[0].get("value", "")
        points.append({"id": io["id"], "date": g("dc.date.issued")[:10], "titre": c.plat(g("dc.title")),
                       "type": g("dc.type.debate"), "membres": [x["value"] for x in md.get("dc.contributor.members", [])],
                       "url": g("dc.identifier.uri") or f"https://elibrary.sansad.in/handle/{io.get('handle', '')}"})
    return total, points


def _tous(expression: str, annee: int) -> list[dict]:
    total, points = _recherche(expression, annee)
    page = 0
    while len(points) < total and page < 50:
        page += 1
        lot = _recherche(expression, annee, page)[1]
        if not lot:
            break
        points += lot
    # Le filtre d'année du moteur laisse passer quelques points datés d'une autre année : la date de la fiche fait foi.
    return sorted((p for p in points if p["date"][:4] == str(annee)), key=lambda p: (p["date"], p["id"]))


def _texte(point: dict) -> str | None:
    """Texte intégral du point de débat (fichier « TEXT » extrait du PDF par la bibliothèque), ou None s'il n'existe pas."""
    d = json.loads(c.obtenir("in", f"{API}/core/items/{point['id']}", {"embed": "bundles/bitstreams"}, pause=PAUSE))
    for b in d.get("_embedded", {}).get("bundles", {}).get("_embedded", {}).get("bundles", []):
        if b.get("name") == "TEXT":
            for f in b.get("_embedded", {}).get("bitstreams", {}).get("_embedded", {}).get("bitstreams", []):
                return c.plat(c.obtenir("in", f["_links"]["content"]["href"], pause=PAUSE, delai=180))
    return None


def _fiche(point: dict, texte: str, m: re.Match) -> dict:
    avant = list(_ORATEUR.finditer(texte, 0, m.start()))
    if avant:
        orateur = c.plat(avant[-1].group(1))
    else:   # pas de ligne d'orateur en anglais avant l'occurrence : le député unique du point, sinon inconnu
        orateur = point["membres"][0] if len(point["membres"]) == 1 else ""
    return {"date": point["date"], "orateur": orateur, "parti": "", "url": point["url"],
            "extrait": c.extrait(texte, m)}


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Points de débat de la Lok Sabha dont le texte contient l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    annonce = {a: _recherche(expression, a, 0, 1)[0] for a in ans}
    total = sum(annonce.values())
    perimetre = ("débats de la Lok Sabha hors questions-réponses (collection « Part 2 » d'elibrary.sansad.in) ; les prises de "
                 "parole en hindi ou dans une autre langue indienne restent dans leur langue et échappent à une formule "
                 "anglaise ; questions orales et écrites, commissions et Rajya Sabha non couverts ; le parti de l'orateur "
                 "n'est pas donné par la source et l'orateur est déduit de la dernière ligne d'orateur avant l'occurrence")

    if total > MAX_POINTS:
        premiere, exemples = None, []
        for a in ans:
            if annonce[a] and premiere is None:
                for p in _tous(expression, a)[:15]:
                    t = _texte(p)
                    if t and (m := motif.search(t)):
                        premiere = _fiche(p, t, m)
                        break
        for a in reversed(ans):
            if annonce[a] and not exemples:
                for p in _tous(expression, a)[::-1][:8]:
                    t = _texte(p)
                    if t and (m := motif.search(t)):
                        exemples.append(_fiche(p, t, m))
                exemples = exemples[:5]
        return {"par_an": annonce, "premiere": premiere, "exemples": exemples,
                "limites": (f"Expression trop fréquente ({total} points de débat) pour tout relire : le compte est le compteur "
                            f"du moteur officiel, non relu ; seuls la première occurrence et les exemples sont vérifiés dans "
                            f"le texte. Unité : le POINT DE DÉBAT (une discussion entière compte pour un), pas la prise de "
                            f"parole. Périmètre : {perimetre}.")}

    occurrences, faux, sans_texte = [], 0, 0
    for a in ans:
        if not annonce[a]:
            continue
        for p in _tous(expression, a):
            t = _texte(p)
            if t is None:
                sans_texte += 1
                continue
            m = motif.search(t)
            if not m:
                faux += 1
                continue
            occurrences.append(_fiche(p, t, m))
            par_an[a] += 1
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Unité : le POINT DE DÉBAT (une discussion entière compte pour un, quel que soit le nombre d'orateurs "
                        f"qui emploient la formule), pas la prise de parole. {total} point(s) rendus par le moteur officiel, "
                        f"chacun relu : {faux} écarté(s) faute de l'expression exacte, {sans_texte} sans texte téléchargeable "
                        f"(non comptés). Le texte vient d'une extraction automatique des PDF : une formule coupée ou mal "
                        f"reconnue n'est pas trouvée. Périmètre : {perimetre}.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de points de débat par an dans la collection (même unité que `chercher`, compteur du moteur)."""
    return {a: _recherche(None, a, 0, 1)[0] for a in c.annees(debut, fin)}


# Restes d'impression laissés dans le texte extrait des PDF : « 09/07/2022, 14:11 about:blank 78/295 », « 7/9/22, 2:03 PM ».
_DEBRIS = re.compile(r"(?:\d{1,2}/\d{1,2}/\d{2,4},\s+\d{1,2}:\d{2}(?:\s+[AP]M)?\s+)?about:blank(?:\s+\d+/\d+)?"
                     r"|\d{1,2}/\d{1,2}/\d{2,4},\s+\d{1,2}:\d{2}\s+[AP]M")


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année. Ici l'unité n'est plus le point de débat de `chercher` mais la prise de parole : le texte de chaque point
    de l'année rendu par le moteur est téléchargé, découpé sur les lignes d'orateur, et chaque orateur qui emploie
    l'expression donne un extrait (sa première occurrence). Le tout est relevé dans l'ordre des séances, puis on en
    tire un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ; le parti n'est pas donné
    par la source et le lien ouvre le point de débat entier.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    une prise de parole est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme
    rencontrée et chaque fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    points = {}
    for terme in noms + (list(sigles) if msig else []):
        for p in _tous(terme, annee):
            points.setdefault(p["id"], p)
    points = sorted(points.values(), key=lambda p: (p["date"], p["id"]))
    occurrences = []
    for point, texte in x.lire_tous(points, _texte):
        if texte is None:
            continue
        texte = _DEBRIS.sub(" ", texte.replace("\ufffd", " "))   # « \ufffd » : caractère illisible, souvent une espace
        tours = [(t.start(), c.plat(t.group(1))) for t in _ORATEUR.finditer(texte)]
        # Une prise de parole va d'une ligne d'orateur à la suivante ; avant la première, le député unique du point.
        bornes = [0] + [debut for debut, _ in tours] + [len(texte)]
        orateurs = [point["membres"][0] if len(point["membres"]) == 1 else ""] + [nom for _, nom in tours]
        for k, orateur in enumerate(orateurs):
            a, b = bornes[k], bornes[k + 1]
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte, a, b))), default=None)
            if o := x.premiere(nom, x.portee(msig.search(texte, a, b)) if msig else None):
                occurrences.append((point, orateur, texte, *o))   # une prise de parole compte une fois
    return [x.fiche(point["date"], orateur, "", point["url"], x.passage(texte, a, b), forme if msig else None)
            for point, orateur, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[5]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Global South"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
