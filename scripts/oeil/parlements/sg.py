"""Singapour : interventions au Parlement (Hansard officiel, « Official Reports - Parliamentary Debates »).

Source : le moteur de recherche public du Hansard (sprs.parl.gov.sg/search), sans clé. La recherche « exact phrase »
rend des SUJETS (une question orale, un projet de loi, une motion, un débat budgétaire) ; chaque sujet trouvé est
téléchargé et découpé en prises de parole, où l'on vérifie l'expression exacte. Les réponses écrites aux questions
sont des textes déposés, pas des paroles : elles sont comptées à part et laissées hors du compte.
Le découpage n'est possible que pour le format en vigueur depuis le 10 septembre 2012 (« sprs3 ») ; avant cette date
le site sert les rapports sous une autre forme que ce module ne relit pas.

    python scripts/oeil/parlements/sg.py "Global South" 2012 2026
"""
import json
import re
import sys

try:
    from . import _eurasie as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _eurasie as c
    import _extraits as x

NOM = "Singapour"
CHAMBRE = "Parlement de Singapour"
LANGUE = "en"
SOURCE = "https://sprs.parl.gov.sg/search/"

API = "https://sprs.parl.gov.sg/search/"
PAUSE = 1.0
PAR_PAGE = 20
MAX_DOCUMENTS = 1500   # au-delà, on ne télécharge plus les sujets : comptage de sujets, non relu
ECRIT = "written-answer"


def _recherche(expression: str, debut: int, fin: int, depart: int = 0) -> list[dict]:
    corps = {"keyword": expression, "fromday": "01", "frommonth": "01", "fromyear": str(debut), "today": "31",
             "tomonth": "12", "toyear": str(fin), "dateRange": "custom", "reportContent": "exact phrase search",
             "parliamentNo": "", "selectedSort": "date_dt desc", "portfolio": [], "mpName": "", "rsSelected": "",
             "lang": "", "startIndex": str(depart), "endIndex": str(depart + PAR_PAGE - 1), "titleChecked": "false",
             "ministrySelected": [], "footNoteChecked": "false"}
    jours = 1 if fin >= c.annee_courante() else None    # l'année en cours bouge : résultats relus chaque jour
    t = c.obtenir("sg", API + "searchResult", corps_json=corps, pause=PAUSE, jours=jours)
    try:
        d = json.loads(t)
    except json.JSONDecodeError:
        raise RuntimeError(f"sg : réponse inattendue du moteur : {t[:200]}")
    if not isinstance(d, list):
        raise RuntimeError(f"sg : réponse inattendue du moteur : {t[:200]}")
    return d


def _total(expression: str, debut: int, fin: int) -> int:
    d = _recherche(expression, debut, fin)
    return int(d[0]["maxResult"]) if d else 0


def _date(jma: str) -> str:
    j, m, a = (int(x) for x in jma.split("-"))
    return f"{a:04d}-{m:02d}-{j:02d}"


def _sujets(expression: str, debut: int, fin: int) -> list[dict]:
    """Tous les sujets que le moteur associe à l'expression, du plus ancien au plus récent."""
    total, sujets, depart = _total(expression, debut, fin), [], 0
    while depart < total:
        lot = _recherche(expression, debut, fin, depart)
        if not lot:
            break
        for r in lot:
            ident = (r.get("reportId") or "").split("#")[0]
            sujets.append({"id": ident, "date": _date(r["sittingDate"]), "titre": r.get("title") or "",
                           "type": r.get("reportType") or "", "version": r.get("reportVersion") or "",
                           "url": f"{SOURCE}#/sprs3topic?reportid={ident}"})
        depart += PAR_PAGE
    vus, uniques = set(), []
    for s in sujets:
        if s["id"] not in vus:
            vus.add(s["id"])
            uniques.append(s)
    return sorted(uniques, key=lambda s: (s["date"], s["id"]))


def _prises_de_parole(ident: str) -> tuple[list[dict], str]:
    """(prises de parole, texte entier) d'un sujet. Une prise commence au paragraphe ouvert par un nom en gras suivi
    de deux-points (« Mr Speaker: ») ou de « asked » (question lue en séance)."""
    d = json.loads(c.obtenir("sg", API + "getHansardTopic", corps_json={"id": ident}, pause=PAUSE))
    contenu = ((d.get("resultHTML") or {}).get("content")) or ""
    prises, courante = [], None
    for p in re.findall(r"<p\b[^>]*>(.*?)</p>", contenu, flags=re.S):
        m = re.match(r"(?:\s|&nbsp;)*<strong>(.*?)</strong>((?:\s|&nbsp;)*(?::|asked\b).*)", p, flags=re.S)
        nom = c.sans_balises(m.group(1)).strip(" :") if m else ""
        if m and 1 < len(nom) < 160:
            courante = {"orateur": nom, "parti": "", "textes": [c.sans_balises(m.group(2)).lstrip(": ")]}
            prises.append(courante)
        elif courante is not None:
            courante["textes"].append(c.sans_balises(p))
    return ([{"orateur": x["orateur"], "parti": "", "texte": c.plat(" ".join(x["textes"]))} for x in prises],
            c.sans_balises(contenu))


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    total = _total(expression, ans[0], ans[-1])

    if total > MAX_DOCUMENTS:
        for a in ans:
            par_an[a] = _total(expression, a, a)
        return {"par_an": par_an, "premiere": None, "exemples": [],
                "limites": (f"Expression trop fréquente ({total} sujets) pour relire les débats : le compte est ici un "
                            f"nombre de SUJETS du Hansard donné par le moteur (réponses écrites comprises), non relu ; "
                            f"ni première occurrence ni exemples vérifiés.")}

    occurrences, ecrits, anciens, hors_parole, faux = [], 0, 0, 0, 0
    for s in _sujets(expression, ans[0], ans[-1]):
        if s["type"].startswith(ECRIT):
            ecrits += 1
            continue
        if s["version"] != "sprs3":
            anciens += 1
            continue
        prises, entier = _prises_de_parole(s["id"])
        trouvees = [(p, m) for p in prises if (m := motif.search(p["texte"]))]
        if not trouvees:
            if m := motif.search(entier):   # dans un titre ou un texte lu hors de toute prise de parole reconnue
                hors_parole += 1
                trouvees = [({"orateur": "", "parti": "", "texte": entier}, m)]
            else:
                faux += 1
        for p, m in trouvees:
            occurrences.append({"date": s["date"], "orateur": p["orateur"], "parti": "", "url": s["url"],
                                "extrait": c.extrait(p["texte"], m.start(), m.end())})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole au Parlement de Singapour (tours du président compris), relues une "
                        f"à une dans les {total} sujets rendus par le moteur ; {ecrits} réponse(s) écrite(s) laissée(s) de "
                        f"côté, {faux} sujet(s) sans l'expression exacte écartés, {hors_parole} compté(s) pour une "
                        f"occurrence hors prise de parole, {anciens} sujet(s) d'avant le 10/09/2012 non relus et non "
                        f"comptés (ancien format) ; le Hansard ne donne pas le parti des orateurs ; le rappel dépend du "
                        f"moteur du site, qu'on ne peut pas contrôler ; le lien ouvre le sujet entier.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """None : la source ne donne pas le nombre total de prises de parole sans télécharger tous les débats.
    `volume_documents` donne le nombre de sujets par an, à défaut."""
    return None


def volume_documents(debut: int = 2000, fin: int = 2026) -> dict:
    """Nombre de sujets du Hansard par an (compteur du moteur, réponses écrites comprises)."""
    return {a: _total("", a, a) for a in c.annees(debut, fin)}


# Sigles que le moteur ne sait pas chercher : « U.N. » le fait répondre par une erreur 500 (vérifié le 29/12/2026).
# Un autre sigle refusé en cours de route s'y ajoute, pour ne pas le redemander à chaque année.
_refuses = {"U.N."}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : tous les sujets de l'année que le moteur associe à l'expression sont téléchargés et découpés comme dans
    `chercher` (réponses écrites et ancien format laissés de côté), les prises de parole qui ont l'expression sont
    relevées dans l'ordre des séances, puis on en tire un échantillon régulier. Extrait d'environ 600 caractères
    autour de l'expression ; le Hansard ne donne pas le parti et le lien ouvre le sujet entier.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    une prise de parole est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme rencontrée et chaque
    fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change.
    Un sigle que le moteur refuse (voir `_refuses`) est laissé de côté pour la recherche et signalé dans la note
    du tirage ; il reste contrôlé dans les textes ramenés par les autres formes."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    sujets, refuses = {}, []
    for terme in noms + (list(sigles) if msig else []):
        if terme in _refuses and terme not in noms:
            refuses.append(terme)
            continue
        try:
            trouves = _sujets(terme, annee, annee)
        except RuntimeError:
            if terme in noms:
                raise
            _refuses.add(terme)
            refuses.append(terme)
            continue
        for s in trouves:
            if not s["type"].startswith(ECRIT) and s["version"] == "sprs3":
                sujets.setdefault(s["id"], s)
    sujets = sorted(sujets.values(), key=lambda s: (s["date"], s["id"]))

    def reperer(texte: str):
        nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
        return x.premiere(nom, x.portee(msig.search(texte)) if msig else None)

    occurrences = []
    for s, (prises, entier) in x.lire_tous(sujets, lambda s: _prises_de_parole(s["id"])):
        trouvees = [(p, o) for p in prises if (o := reperer(p["texte"]))]
        if not trouvees and (o := reperer(entier)):   # hors de toute prise de parole reconnue : extrait sans orateur
            trouvees = [({"orateur": "", "parti": "", "texte": entier}, o)]
        occurrences += [(s, p, *o) for p, o in trouvees]
    note = f"le moteur refuse la recherche de {', '.join(refuses)}" if refuses else None
    return [x.fiche(s["date"], p["orateur"], "", s["url"], x.passage(p["texte"], a, b), forme if msig else None)
            for s, p, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[4]) if msig else None, note=note)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Global South"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
