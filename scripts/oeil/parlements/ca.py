"""Canada : débats de la Chambre des communes, par openparliament.ca (version anglaise).

Sans clé. L'API JSON /speeches/ ne sait pas chercher dans le texte (le paramètre q y est
ignoré). La recherche plein texte est la page /search/ du même site, servie aussi sur
api.openparliament.ca : elle donne le total, l'histogramme par année (attributs
data-years / data-values) et les résultats triés par date. Le filtre `Type: "debate"`
écarte les commissions. Chaque intervention citée est ensuite relue dans l'API JSON.
"""
from __future__ import annotations

import html
import json
import re

try:
    from . import _anglo as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _anglo as c
    import _extraits as x

NOM = "Canada"
CHAMBRE = "Chambre des communes"
LANGUE = "en"
SOURCE = "https://openparliament.ca/debates/"

_CODE = "ca"
_BASE = "https://api.openparliament.ca"
_PAR_PAGE = 15
_MAX_PAGES = 4  # garde-fou quand on cherche une occurrence vérifiée
_PREMIERE_ANNEE = 1994

LIMITES = (
    "Compte les interventions du hansard de la Chambre des communes depuis 1994, dans leur version anglaise "
    "(traduction officielle comprise quand l'orateur parlait français), sans le Sénat ni les commissions ; "
    "le chiffre par an est l'histogramme du moteur d'openparliament.ca (non relu texte par texte), et avant "
    "2006 environ le lien officiel ouvre la séance entière, pas l'intervention."
)

_MOIS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September",
     "October", "November", "December"], start=1)}


def _q(expression: str, debut: int | None = None, fin: int | None = None) -> str:
    q = '"' + expression.replace('"', " ").strip() + '" Type: "debate"'
    if debut is not None and fin is not None:
        q += f' Date: "{debut}-01 to {fin}-12"'
    return q


def _page(q: str, tri: str | None = None, page: int = 1) -> str:
    params = {"q": q}
    if tri:
        params["sort"] = tri
    if page > 1:
        params["page"] = page
    return c.appeler(_CODE, f"{_BASE}/search/", params=params,
                     refus=lambda t: "search_content" not in t)


def _histogramme(page_html: str) -> dict[int, int]:
    m = re.search(r'data-years="([^"]*)"\s+data-values="([^"]*)"', page_html)
    if not m or not m.group(1):
        return {}
    return dict(zip(map(int, m.group(1).split(",")), map(int, m.group(2).split(","))))


def _resultats(page_html: str) -> list[str]:
    return [html.unescape(u) for u in re.findall(r'<div class="row result" data-url="([^"]+)"', page_html)
            if u.startswith("/debates/")]


def _fiche(chemin: str, expression: str) -> dict | None:
    d = json.loads(c.appeler(_CODE, _BASE + chemin, params={"format": "json"}))
    passage = c.extrait(c.texte_brut((d.get("content") or {}).get("en") or ""), expression)
    if passage is None:
        return None
    attribution = (d.get("attribution") or {}).get("en") or ""
    orateur = re.sub(r"\s*\(.*$", "", attribution).strip()
    parti = ""
    m = re.search(r"\(([^()]*)\)\s*$", attribution)
    if m:
        parti = m.group(1).split(",")[-1].strip()
    if not parti and d.get("politician_membership_url"):
        # Mention sans parenthèse : on lit le mandat rattaché à l'intervention.
        try:
            mandat = json.loads(c.appeler(_CODE, _BASE + d["politician_membership_url"], params={"format": "json"}))
            parti = (((mandat.get("party") or {}).get("short_name") or {}).get("en")) or ""
        except (c.SourceIndisponible, ValueError):
            pass
    lien = "https://openparliament.ca" + chemin
    try:
        doc = json.loads(c.appeler(_CODE, _BASE + d["document_url"], params={"format": "json"}))
        if doc.get("source_url"):
            lien = doc["source_url"] + (f"#Int-{d['source_id']}" if d.get("source_id") else "")
    except (c.SourceIndisponible, KeyError, ValueError):
        pass
    return {"date": (d.get("time") or "")[:10], "orateur": orateur, "parti": parti,
            "url": lien, "extrait": passage}


def _verifiees(expression: str, debut: int, fin: int, tri: str, combien: int) -> list[dict]:
    trouvees, vus = [], set()
    for page in range(1, _MAX_PAGES + 1):
        chemins = _resultats(_page(_q(expression, debut, fin), tri, page))
        for chemin in chemins:
            if chemin in vus:
                continue
            vus.add(chemin)
            f = _fiche(chemin, expression)
            if f:
                trouvees.append(f)
                if len(trouvees) >= combien:
                    return trouvees
        if len(chemins) < _PAR_PAGE:
            break
    return trouvees


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions en séance qui contiennent l'expression EXACTE (insensible à la casse).
    Renvoie {"par_an": {2015: 12, ...},            # nombre d'interventions par année civile (0 compris quand on le sait)
             "premiere": {"date": "AAAA-MM-JJ", "orateur": "...", "parti": "...", "url": "...", "extrait": "... 300 caractères autour de l'expression"} ou None,
             "exemples": [ jusqu'à 5 interventions récentes, même forme que premiere ],
             "limites": "ce que le comptage ne couvre pas, en une phrase"}"""
    histo = _histogramme(_page(_q(expression)))
    voulues = [a for a in c.annees(debut, fin) if a >= _PREMIERE_ANNEE]
    # Sans aucun résultat la page n'a pas d'histogramme : c'est alors zéro partout.
    par_an = {a: histo.get(a, 0) for a in voulues} if histo else {a: 0 for a in voulues}
    premiere, exemples = None, []
    if any(par_an.values()):
        a, b = min(par_an), max(par_an)
        anciennes = _verifiees(expression, a, b, "date asc", 1)
        premiere = anciennes[0] if anciennes else None
        exemples = _verifiees(expression, a, b, "date desc", 5)
    return {"par_an": par_an, "premiere": premiere, "exemples": exemples, "limites": LIMITES}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total d'interventions par an si la source le donne à peu de frais, sinon None."""
    histo = _histogramme(_page('Type: "debate"'))
    if not histo:
        return None
    return {a: histo[a] for a in c.annees(debut, fin) if a in histo}


_MAX_PAGES_EXTRAITS = 80   # garde-fou : 1 200 résultats pour une année, bien au-delà de ce que rend le moteur


def _fiche_large(chemin: str, noms: list[str], msig: re.Pattern | None = None) -> dict | None:
    """La fiche de `_fiche` (orateur, parti, lien officiel), avec un passage d'environ 600 caractères autour de la
    première forme rencontrée (nom, ou sigle si `msig`). None si le texte n'a aucune des formes, et aussi pour une
    ligne de procédure sans orateur (« The House proceeded to the consideration of Bill C-15... »)."""
    d = json.loads(c.appeler(_CODE, _BASE + chemin, params={"format": "json"}))
    texte = c.texte_brut((d.get("content") or {}).get("en") or "")
    nom = min((x.portee(m) for n in noms if (m := c.motif(n).search(texte))), default=None)
    o = x.premiere(nom, x.portee(msig.search(texte)) if msig else None)
    if o is None:
        return None
    f = _fiche(chemin, texte[o[0]:o[1]])   # orateur, parti, lien : la forme trouvée est dans le texte, `_fiche` la retrouve
    if f is None or not f["orateur"]:
        return None
    return x.fiche(f["date"], f["orateur"], f["parti"], f["url"], x.passage(texte, o[0], o[1]), o[2] if msig else None)


def _chemins(expression: str, annee: int) -> list[str]:
    """Toutes les interventions de l'année que le moteur rend pour une expression, dans l'ordre des dates."""
    chemins, vus = [], set()
    for page in range(1, _MAX_PAGES_EXTRAITS + 1):
        lot = _resultats(_page(_q(expression, annee, annee), "date asc", page))
        for chemin in lot:
            if chemin not in vus:
                vus.add(chemin)
                chemins.append(chemin)
        if len(lot) < _PAR_PAGE:
            break
    return chemins


def _jour(chemin: str) -> tuple:
    """(année, mois, jour) lus dans l'adresse d'une intervention : /debates/2023/1/30/nom-1/."""
    return tuple(int(n) for n in chemin.split("/")[2:5])


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` interventions de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : on lit toutes les pages de résultats de l'année (tri par date, 15 par page), puis on tire un échantillon
    régulier dans cette liste ; chaque intervention tirée est relue dans l'API JSON, et remplacée par une autre si
    l'expression exacte n'y est pas. Extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    les listes sont réunies sans doublon et triées par jour, une intervention est gardée si elle a le nom ou un sigle,
    l'extrait est centré sur la première forme rencontrée et chaque fiche porte « forme » (« nom », « sigle » ou
    « les deux »). Seules les interventions tirées sont relues : `x.dernier["moteur"]` donne le partage de toute la
    liste d'après le moteur. Sans `sigles`, rien ne change. Version anglaise du hansard seulement."""
    if annee < _PREMIERE_ANNEE:
        return []
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    listes = {terme: _chemins(terme, annee) for terme in noms + (list(sigles) if msig else [])}
    chemins = list(dict.fromkeys(ch for liste in listes.values() for ch in liste))
    if len(listes) > 1:
        chemins.sort(key=_jour)   # tri stable : dans un même jour, l'ordre des listes est gardé
    sortie = x.tirer(chemins, combien, lambda chemin: _fiche_large(chemin, noms, msig))
    if msig:
        par_nom = {ch for n in noms for ch in listes[n]}
        par_sigle = {ch for g in sigles for ch in listes[g]}
        x.dernier["moteur"] = {"nom": len(par_nom - par_sigle), "sigle": len(par_sigle - par_nom), "les deux": len(par_nom & par_sigle)}
    return sortie
