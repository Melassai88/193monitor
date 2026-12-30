"""Parlement européen - interventions en séance plénière.

Source : l'API open data du Parlement (data.europarl.europa.eu/api/v2/speeches),
sans clé. Elle porte le texte des interventions (`include-output=xml_fragment`)
et une recherche plein texte (`text` + `search-language`), mais seulement pour
les 9e et 10e législatures, et dans les faits à partir du 5 juillet 2021.

Piège de la source : chaque intervention y figure dans sa langue d'origine ET
dans 23 traductions automatiques. Une recherche en anglais ramène donc surtout
des discours prononcés dans une autre langue. Ici on ne compte que les
interventions dont le texte D'ORIGINE contient l'expression exacte : on interroge
le moteur langue par langue, on ne garde que la langue de l'orateur, et on relit
le texte pour vérifier la phrase.

Le compte rendu in extenso sur www.europarl.europa.eu (seule voie pour l'avant
2021) est derrière une protection contre les robots : il n'est pas lu par ce client.

    python scripts/oeil/parlements/eu.py "Global South"
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _commun as c  # noqa: E402
import _extraits as x  # noqa: E402

NOM = "Union européenne"
CHAMBRE = "Parlement européen"
LANGUE = "mul"  # chaque orateur parle sa langue : passer l'expression dans chaque langue utile
SOURCE = "https://data.europarl.europa.eu/fr/developer-corner/opendata-api"

API = "https://data.europarl.europa.eu/api/v2/speeches"
PREMIER_JOUR = dt.date(2021, 7, 5)  # première séance dont l'API porte les interventions (vérifié)
LANGUES = {
    "bg": "BUL", "cs": "CES", "da": "DAN", "de": "DEU", "el": "ELL", "en": "ENG",
    "es": "SPA", "et": "EST", "fi": "FIN", "fr": "FRA", "ga": "GLE", "hr": "HRV",
    "hu": "HUN", "it": "ITA", "lt": "LIT", "lv": "LAV", "mt": "MLT", "nl": "NLD",
    "pl": "POL", "pt": "POR", "ro": "RON", "sk": "SLK", "sl": "SLV", "sv": "SWE",
}
# ce qu'on appelle « intervention » : ce qui est dit dans l'hémicycle (discours en
# débat, explications de vote orales). Les déclarations écrites et les annonces de
# procédure sont écartées ; le compteur de l'API échoue d'ailleurs sur certaines
# déclarations écrites (erreur 500 en mai 2026, vérifié le 16/11/2026).
TYPES = ("PLENARY_DEBATE_SPEECH", "VOTE_EXPLANATION_ORAL")
PAGE = 1000
JOUR = 86400


def _appel(params: dict, age_max: float | None, essais: int = 6) -> dict | None:
    corps = c.recuperer(API, "eu", params={"format": "application/ld+json", **params},
                        delai=0.6, age_max=age_max, vide_si=(204, 404), essais=essais)
    return json.loads(corps) if corps else None


def _age(fin: dt.date) -> float | None:
    """Une période close ne change plus ; une période en cours est relue chaque jour."""
    return None if fin < dt.date.today() - dt.timedelta(days=45) else JOUR


def _bornes(debut: int, fin: int) -> tuple[dt.date, dt.date] | None:
    a = max(dt.date(debut, 1, 1), PREMIER_JOUR)
    b = min(dt.date(fin, 12, 31), dt.date.today())
    return (a, b) if a <= b else None


def _lire(fragment: str) -> tuple[str, str | None, str]:
    """(orateur, groupe, texte) à partir du fragment XML d'une intervention."""
    from lxml import etree

    racine = etree.fromstring(fragment.encode("utf-8"), etree.XMLParser(recover=True))
    orateur, groupe = "", None
    entete = racine.find(".//from")
    if entete is not None:
        personne, organisation = entete.find(".//person"), entete.find(".//organization")
        orateur = re.sub(r"\s+", " ", "".join(personne.itertext())).strip() if personne is not None else ""
        groupe = "".join(organisation.itertext()).strip() if organisation is not None else None
        if not orateur:
            orateur = re.sub(r"\s+", " ", "".join(entete.itertext())).strip(" .–-")
        entete.getparent().remove(entete)
    for p in racine.iter("p"):  # les paragraphes se suivent sans espace dans la source
        p.tail = " " + (p.tail or "")
    texte = re.sub(r"\s+", " ", "".join(racine.itertext())).strip()
    return orateur, groupe, texte


def _lien(legislature: str, jour: str, doc: dict) -> str:
    """Compte rendu in extenso du jour sur le site du Parlement, ancré sur
    l'intervention. L'ancre est le numéro d'ordre sous la 9e législature
    (« 2-013-0000 ») et l'identifiant de l'intervention sous la 10e (vérifié)."""
    numero = doc.get("number") or ""
    ancre = numero if re.fullmatch(r"\d-\d{3}-\d{4}", numero) else (doc.get("notation_speechId") or numero)
    return f"https://www.europarl.europa.eu/doceo/document/CRE-{legislature}-{jour}_FR.html#{ancre}"


def _recherche(expression: str, langue: str, a: dt.date, b: dt.date, decalage: int) -> dict:
    """Paramètres d'une page de recherche plein texte dans une langue."""
    return {
        "text": f'"{expression}"', "search-language": langue, "language": langue,
        "include-output": "xml_fragment", "sitting-date": a.isoformat(),
        "sitting-date-end": b.isoformat(), "sort-by": "sitting-date:asc",
        "limit": PAGE, "offset": decalage,
    }


def _trouver(expression: str, langue: str, a: dt.date, b: dt.date,
             age: float | None | str = "auto") -> tuple[list[dict], int]:
    """Interventions prononcées dans `langue` dont le texte d'origine contient
    l'expression exacte. Renvoie aussi le nombre de résultats du moteur écartés.
    `age` : âge maximal du cache en secondes (par défaut celui de `_age`, None = sans limite)."""
    gardees, ecartees, decalage = [], 0, 0
    while True:
        rep = _appel(_recherche(expression, langue, a, b, decalage), _age(b) if age == "auto" else age)
        if not rep or not rep.get("data"):
            break
        for item in rep["data"]:
            if item.get("had_activity_type", "").split("/")[-1] not in TYPES:
                ecartees += 1
                continue
            for doc in item.get("recorded_in_a_realization_of") or []:
                origine = {x.split("/")[-1] for x in doc.get("originalLanguage") or []}
                fragment = (doc.get("api:xmlFragment") or {}).get(langue)
                if LANGUES[langue] not in origine or not fragment:
                    ecartees += 1  # traduction automatique d'un discours tenu dans une autre langue
                    continue
                orateur, groupe, texte = _lire(fragment)
                if not c.contient(texte, expression):
                    ecartees += 1  # le moteur a rapproché des mots, la phrase exacte n'y est pas
                    continue
                m = re.match(r"CRE-(\d+)-(\d{4}-\d{2}-\d{2})", doc.get("identifier", ""))
                legislature = m.group(1) if m else ("10" if item["activity_date"] >= "2024-07-16" else "9")
                gardees.append({
                    "date": item["activity_date"],
                    "ordre": doc.get("numbering") or 0,
                    "id": item["activity_id"],
                    "orateur": orateur,
                    "parti": groupe,
                    "langue": langue,
                    "url": _lien(legislature, item["activity_date"], doc),
                    "extrait": c.extrait(texte, expression),
                    "texte": texte,  # pour `extraits` ; `chercher` ne le rend pas
                })
        decalage += PAGE
        if decalage >= (rep.get("meta") or {}).get("total", 0):
            break
    return gardees, ecartees


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions en plénière dont le texte d'origine contient l'expression
    exacte, toutes langues d'orateur confondues (l'expression est cherchée telle
    quelle : passer une variante par langue)."""
    bornes = _bornes(debut, fin)
    trouvees: dict[str, dict] = {}
    ecartees = 0
    if bornes:
        for langue in LANGUES:
            gardees, n = _trouver(expression, langue, *bornes)
            ecartees += n
            for g in gardees:
                trouvees.setdefault(g["id"], g)
    lignes = sorted(trouvees.values(), key=lambda g: (g["date"], g["ordre"]))
    par_an: dict[int, int] = {}
    if bornes:
        par_an = {an: 0 for an in range(bornes[0].year, bornes[1].year + 1)}
    for g in lignes:
        par_an[int(g["date"][:4])] += 1

    def fiche(g: dict) -> dict:
        return {k: g[k] for k in ("date", "orateur", "parti", "url", "extrait", "langue")}

    return {
        "par_an": par_an,
        "premiere": fiche(lignes[0]) if lignes else None,
        "exemples": [fiche(g) for g in lignes[::-1][:5]],
        "limites": (
            f"Plénière du Parlement européen depuis le {PREMIER_JOUR.isoformat()} seulement (l'API ne porte "
            "pas le texte des séances antérieures : 2021 est une demi-année et la « première » n'est que la "
            "première de cette période) ; seules comptent les "
            "interventions où l'orateur a lui-même prononcé l'expression dans sa langue, les traductions "
            f"automatiques sont écartées ({ecartees} résultats du moteur écartés ici) ; le rappel dépend du "
            "moteur de recherche du Parlement ; ni les déclarations écrites, ni les commissions, ni les questions."
        ),
    }


def _compter(premier: dt.date, dernier: dt.date) -> int:
    """Compteur de l'API sur une période ; en cas d'erreur du serveur, jour par jour."""
    params = {"activity-type": ",".join(TYPES), "limit": 1}
    try:
        rep = _appel({**params, "sitting-date": premier.isoformat(),
                      "sitting-date-end": dernier.isoformat()}, _age(dernier), essais=3)
        n = (rep.get("meta") or {}).get("total", 0) if rep else 0
        if n < 10000:
            return n
    except RuntimeError:
        pass
    if premier == dernier:
        raise RuntimeError(f"Compteur indisponible pour le {premier}")
    return sum(_compter(premier + dt.timedelta(days=i), premier + dt.timedelta(days=i))
               for i in range((dernier - premier).days + 1))


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre d'interventions par an (mêmes types que `chercher`, toutes langues
    d'orateur), lu dans le compteur de l'API mois par mois (il plafonne à 10 000).
    None si la période demandée est hors couverture ou si le compteur fait défaut."""
    bornes = _bornes(debut, fin)
    if not bornes:
        return None
    a, b = bornes
    total: dict[int, int] = {}
    an, mois = a.year, a.month
    try:
        while (an, mois) <= (b.year, b.month):
            premier = max(dt.date(an, mois, 1), a)
            dernier = min(dt.date(an, mois, calendar.monthrange(an, mois)[1]), b)
            total[an] = total.get(an, 0) + _compter(premier, dernier)
            an, mois = (an, mois + 1) if mois < 12 else (an + 1, 1)
    except RuntimeError:
        return None
    return total


_api_fermee = False   # mis à vrai quand l'API ne répond plus : les appels suivants relisent le cache sans insister


def _derniere_recherche(expression: str, langue: str) -> dt.date | None:
    """Jour de la dernière recherche complète de `chercher` (depuis PREMIER_JOUR) encore rangée dans le cache pour
    cette langue, ou None. Sert quand l'API est fermée (elle l'est pendant les fêtes de fin d'année)."""
    for recul in range(366):
        jour = dt.date.today() - dt.timedelta(days=recul)
        params = {"format": "application/ld+json", **_recherche(expression, langue, PREMIER_JOUR, jour, 0)}
        cle = API + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))   # la clé que forme `c.recuperer`
        if c.chemin_cache("eu", cle).exists():
            return jour
    return None


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` interventions en plénière de l'année civile dont le texte d'origine contient l'expression
    exacte, réparties sur toute l'année : mêmes recherches que `chercher` (langue par langue, traductions automatiques
    écartées), bornées à l'année, puis tri par date et ordre de séance et échantillon régulier. L'expression est
    cherchée telle quelle : « United Nations » ne ramène que les orateurs qui l'ont dit en anglais (passer le nom dans
    une autre langue pour les autres). Même forme que les exemples de `chercher` (la clé « langue » dit la langue de
    l'orateur), avec un extrait d'environ 600 caractères autour de l'expression.
    Si l'API ne répond pas, on relit la dernière recherche complète de `chercher` gardée sur le disque : l'année en
    cours s'arrête alors au jour de cette recherche (un avis est écrit sur la sortie d'erreur).
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles,
    en capitales et isolés (voir `x.motif_sigles`). Ici le sigle n'est PAS cherché dans le moteur (l'API était fermée
    quand cette option a été écrite : rien n'a pu être essayé) : la liste reste celle du nom complet, chaque fiche
    porte « forme » (« nom » ou « les deux », selon que le texte a aussi un sigle), et la note du tirage le dit.
    Sans `sigles`, rien ne change."""
    global _api_fermee
    a = max(dt.date(annee, 1, 1), PREMIER_JOUR)
    b = min(dt.date(annee, 12, 31), dt.date.today())
    if a > b:
        return []
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    trouvees: dict[str, dict] = {}
    if not _api_fermee:
        try:
            for nom in noms:
                for langue in LANGUES:
                    for g in _trouver(nom, langue, a, b)[0]:
                        trouvees.setdefault(g["id"], g)
        except RuntimeError:
            _api_fermee, trouvees = True, {}
    if _api_fermee:
        raise RuntimeError("l'API du Parlement européen ne répond pas")          # ici on ne montre que ce qui est relevé en direct
        for nom in noms:
            jours = {langue: _derniere_recherche(nom, langue) for langue in LANGUES}
            if None in jours.values():
                raise RuntimeError(f"eu : l'API ne répond pas et le cache n'a pas de recherche complète de {nom!r}")
            for langue, jour in jours.items():
                for g in _trouver(nom, langue, PREMIER_JOUR, jour, age=None)[0]:
                    if a.isoformat() <= g["date"] <= b.isoformat():
                        trouvees.setdefault(g["id"], g)
            print(f"eu {annee} : API fermée, extraits tirés du cache (recherche du {min(jours.values())}, rien après)",
                  file=sys.stderr, flush=True)
    lignes = []
    for g in sorted(trouvees.values(), key=lambda g: (g["date"], g["ordre"])):
        nom = min((p for n in noms if (p := c.position(g["texte"], n))), default=None)
        if o := x.premiere(nom, x.portee(msig.search(g["texte"])) if msig else None):
            lignes.append((g, *o))
    note = "sigle seul non cherché : seule la liste du nom complet est disponible (API fermée, cache)" if msig else None
    tirees = x.repartir(lignes, combien, forme=(lambda t: t[3]) if msig else None, note=note)
    if msig:
        x.dernier["sigle"] = None   # inconnu, et non zéro : les interventions qui n'ont que le sigle n'ont pas été cherchées
    return [{**x.fiche(g["date"], g["orateur"], g["parti"], g["url"], x.passage(g["texte"], debut, fin), forme if msig else None),
             "langue": g["langue"]}
            for g, debut, fin, forme in tirees]


if __name__ == "__main__":
    print(json.dumps(chercher(sys.argv[1] if sys.argv[1:] else "Global South", 2012, 2026), ensure_ascii=False, indent=1))
    print(volume(2012, 2026))
