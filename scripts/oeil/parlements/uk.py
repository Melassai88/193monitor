"""Royaume-Uni : Hansard (Communes et Lords) par l'API publique hansard-api.parliament.uk.

Sans clé. Le compteur fiable est `TotalResultCount` de /search/contributions/Spoken.json
(le champ `SpokenResultCount` de la même réponse vaut toujours 0, ne pas s'en servir).
"""
from __future__ import annotations

import calendar
import json
import re
from datetime import date, timedelta

try:
    from . import _anglo as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _anglo as c
    import _extraits as x

NOM = "Royaume-Uni"
CHAMBRE = "Chambre des communes et Chambre des lords"
LANGUE = "en"
SOURCE = "https://hansard.parliament.uk/"

_CODE = "uk"
_API = "https://hansard-api.parliament.uk/search/contributions/Spoken.json"
_MEMBRES = "https://members-api.parliament.uk/api/Members/{id}"
_PAGE = 100  # au-delà, l'API répond 500
_MAX_PAGES = 5  # garde-fou quand on cherche une occurrence vérifiée
_TAILLES_COMPTE = (1, 0, 5, 20)  # tailles de page essayées tour à tour pour lire le compteur
_TAILLES_PAGE = (100, 50, 20, 7)  # idem pour lire des résultats

LIMITES = (
    "Compte les prises de parole indexées par Hansard, hémicycles, Westminster Hall "
    "et commissions législatives (Public Bill et General Committees) confondus, sans les questions et "
    "déclarations écrites ; le chiffre par an est le compteur de l'API (non relu texte par texte) et le "
    "parti est celui de la mention Hansard, à défaut le dernier parti connu du membre."
)


def _requete(expression: str | None, debut: str, fin: str, prendre: int, sauter: int = 0,
             ordre: str = "SittingDateDesc", essais: int = c.ESSAIS) -> dict:
    params = {
        "queryParameters.startDate": debut,
        "queryParameters.endDate": fin,
        "queryParameters.take": prendre,
        "queryParameters.skip": sauter,
        "queryParameters.orderBy": ordre,
    }
    if expression is not None:
        params["queryParameters.searchTerm"] = '"' + expression.replace('"', " ").strip() + '"'
    # L'API rend parfois {"Message": "An error has occurred."}, en 500 ou même en 200 : `refus` empêche de ranger
    # cette réponse dans le cache (celles qui y sont déjà sont reconnues par l'appelant, faute de TotalResultCount).
    return json.loads(c.appeler(_CODE, _API, params=params, essais=essais,
                                refus=lambda t: '"TotalResultCount"' not in t))


def _mois(debut: str, fin: str) -> list[tuple[str, str]]:
    """Découpe [debut, fin] (dates ISO) en tranches d'un mois civil."""
    a, b = date.fromisoformat(debut), date.fromisoformat(fin)
    tranches = []
    while a <= b:
        dernier = date(a.year, a.month, calendar.monthrange(a.year, a.month)[1])
        tranches.append((a.isoformat(), min(dernier, b).isoformat()))
        a = dernier + timedelta(days=1)
    return tranches


def _essayer(expression: str | None, debut: str, fin: str, prendre: int, sauter: int = 0,
             ordre: str = "SittingDateDesc") -> dict | None:
    """La réponse si elle porte bien un compteur, sinon None (erreur de l'API sur cette combinaison précise)."""
    try:
        d = _requete(expression, debut, fin, prendre, sauter, ordre, essais=2)
    except c.SourceIndisponible:
        return None
    return d if "TotalResultCount" in d else None


def _compte(expression: str | None, debut: str, fin: str) -> int:
    """Compteur de l'API sur une période. Certaines combinaisons (expression, période, taille de page) font
    répondre l'API « An error has occurred » de façon stable, alors que la même recherche passe avec une autre
    taille de page (constaté le 16/11/2026 : « human security » sur 2020 et « United Nations » sur 2026 échouent
    avec take=1 et passent avec take=0 ou 5). On essaie donc d'autres tailles, puis on additionne mois par mois."""
    for prendre in _TAILLES_COMPTE:
        d = _essayer(expression, debut, fin, prendre)
        if d is not None:
            return int(d["TotalResultCount"])
    total = 0
    for a, b in _mois(debut, fin):
        for prendre in _TAILLES_COMPTE:
            d = _essayer(expression, a, b, prendre)
            if d is not None:
                total += int(d["TotalResultCount"])
                break
        else:
            raise c.SourceIndisponible(f"uk : l'API Hansard refuse {expression!r} du {a} au {b}, quelle que soit la taille de page")
    return total


def _lien(r: dict) -> str:
    titre = re.sub(r"[^A-Za-z0-9]+", " ", r.get("DebateSection") or "debate").title().replace(" ", "")
    return (f"https://hansard.parliament.uk/{r['House']}/{r['SittingDate'][:10]}/debates/"
            f"{r['DebateSectionExtId']}/{titre or 'Debate'}#contribution-{r['ContributionExtId']}")


def _parti(r: dict) -> str:
    attribue = r.get("AttributedTo") or ""
    groupes = re.findall(r"\(([^()]+)\)", attribue)
    if groupes and (len(groupes) >= 2 or r.get("House") == "Lords") and len(groupes[-1]) <= 20:
        return groupes[-1]
    if r.get("MemberId"):
        try:
            fiche = json.loads(c.appeler(_CODE, _MEMBRES.format(id=r["MemberId"])))
            nom = ((fiche.get("value") or {}).get("latestParty") or {}).get("name")
            if nom:
                return f"{nom} (dernier parti connu)"
        except (c.SourceIndisponible, ValueError):
            pass
    return ""


def _fiche(r: dict, expression: str) -> dict | None:
    passage = c.extrait(c.texte_brut(r.get("ContributionTextFull") or ""), expression)
    if passage is None:
        return None
    return {
        "date": r["SittingDate"][:10],
        "orateur": r.get("MemberName") or r.get("AttributedTo") or "",
        "parti": _parti(r),
        "url": _lien(r),
        "extrait": passage,
    }


def _verifiees(expression: str, debut: int, fin: int, ordre: str, combien: int) -> list[dict]:
    trouvees, vus = [], set()
    for page in range(_MAX_PAGES):
        for taille in _TAILLES_PAGE:   # même parade que _compte : une autre taille de page passe là où l'API échoue
            d = _essayer(expression, f"{debut}-01-01", f"{fin}-12-31", taille, page * _PAGE, ordre)
            if d is not None:
                break
        else:
            raise c.SourceIndisponible(f"uk : l'API Hansard refuse la liste des résultats de {expression!r}")
        resultats = d.get("Results") or []
        for r in resultats:
            if r["ContributionExtId"] in vus:
                continue
            vus.add(r["ContributionExtId"])
            f = _fiche(r, expression)
            if f:
                trouvees.append(f)
                if len(trouvees) >= combien:
                    return trouvees
        if len(resultats) < taille:
            break
    return trouvees


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions en séance qui contiennent l'expression EXACTE (insensible à la casse).
    Renvoie {"par_an": {2015: 12, ...},            # nombre d'interventions par année civile (0 compris quand on le sait)
             "premiere": {"date": "AAAA-MM-JJ", "orateur": "...", "parti": "...", "url": "...", "extrait": "... 300 caractères autour de l'expression"} ou None,
             "exemples": [ jusqu'à 5 interventions récentes, même forme que premiere ],
             "limites": "ce que le comptage ne couvre pas, en une phrase"}"""
    par_an = {}
    for an in c.annees(debut, fin):
        par_an[an] = _compte(expression, f"{an}-01-01", f"{an}-12-31")
    premiere, exemples = None, []
    if any(par_an.values()):
        a, b = min(par_an), max(par_an)
        anciennes = _verifiees(expression, a, b, "SittingDateAsc", 1)
        premiere = anciennes[0] if anciennes else None
        exemples = _verifiees(expression, a, b, "SittingDateDesc", 5)
    return {"par_an": par_an, "premiere": premiere, "exemples": exemples, "limites": LIMITES}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total d'interventions par an si la source le donne à peu de frais, sinon None."""
    return {an: _compte(None, f"{an}-01-01", f"{an}-12-31") for an in c.annees(debut, fin)}


def _liste(expression: str, annee: int) -> list[dict]:
    """Tous les résultats de l'API pour une expression et une année civile, du plus ancien au plus récent."""
    debut, fin = f"{annee}-01-01", f"{annee}-12-31"
    resultats, vus, sauter = [], set(), 0
    while True:
        for taille in _TAILLES_PAGE:   # même parade que _compte : une autre taille de page passe là où l'API échoue
            d = _essayer(expression, debut, fin, taille, sauter, "SittingDateAsc")
            if d is not None:
                break
        else:
            raise c.SourceIndisponible(f"uk : l'API Hansard refuse la liste des résultats de {expression!r} en {annee}")
        lot = d.get("Results") or []
        for r in lot:
            if r["ContributionExtId"] not in vus:
                vus.add(r["ContributionExtId"])
                resultats.append(r)
        sauter += len(lot)   # on avance du nombre de résultats reçus : la taille de page peut changer en route
        if not lot or sauter >= int(d["TotalResultCount"]):
            break
    return resultats


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : on lit la liste complète des résultats de l'année (du plus ancien au plus récent), on vérifie que le
    texte de chacun a bien l'expression, puis on tire un échantillon régulier dans cette liste datée.
    Même forme que les exemples de `chercher`, avec un extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle
    (il ignore la casse et les points : « un-British » sort avec « UN », le contrôle se fait sur le texte), une prise
    de parole est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme rencontrée et
    chaque fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    termes = noms + (list(dict.fromkeys(re.sub(r"\W", "", s) for s in sigles)) if msig else [])
    retenus, vus = [], set()
    for terme in termes:
        for r in _liste(terme, annee):
            if r["ContributionExtId"] in vus:
                continue
            vus.add(r["ContributionExtId"])
            texte = c.texte_brut(r.get("ContributionTextFull") or "")
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
            if o := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
                retenus.append((r, texte, *o))
    retenus.sort(key=lambda t: t[0]["SittingDate"])   # tri stable : l'ordre de la séance est gardé
    return [x.fiche(r["SittingDate"], r.get("MemberName") or r.get("AttributedTo"), _parti(r), _lien(r),
                    x.passage(texte, a, b), forme if msig else None)
            for r, texte, a, b, forme in x.repartir(retenus, combien, forme=(lambda t: t[4]) if msig else None)]
