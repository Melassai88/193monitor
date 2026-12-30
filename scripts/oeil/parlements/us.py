"""États-Unis : Congressional Record (édition quotidienne), par le moteur public de GovInfo.

Sans clé. api.govinfo.gov et api.congress.gov exigent une clé (DEMO_KEY marche mais est
plafonnée à 10 requêtes par heure) ; on passe donc par le service que la page de recherche
de www.govinfo.gov interroge elle-même : POST /wssearch/search. Il donne le total exact
par requête, le tri par date et le filtre par section du Record. Ce service n'est pas
documenté : s'il change, le client lève SourceIndisponible au lieu d'inventer un chiffre.

Attention à l'unité : un résultat est un « granule », c'est-à-dire une rubrique du Record
(un discours isolé, ou tout un débat à plusieurs orateurs), pas une prise de parole.
"""
from __future__ import annotations

import json
import re

try:
    from . import _anglo as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _anglo as c
    import _extraits as x

NOM = "États-Unis"
CHAMBRE = "Chambre des représentants et Sénat"
LANGUE = "en"
SOURCE = "https://www.govinfo.gov/app/collection/crec"

_CODE = "us"
_RECHERCHE = "https://www.govinfo.gov/wssearch/search"
_MODS = "https://www.govinfo.gov/metadata/granule/{paquet}/{granule}/mods.xml"
_MODS_NUMERO = "https://www.govinfo.gov/metadata/pkg/{paquet}/mods.xml"
_SEANCE = {"sectionhiernav": ["SenateChamber", "HouseChamber"]}  # sans Daily Digest ni Extensions of Remarks
_PREMIERE_ANNEE = 1994
_PAGE = 25
_MAX_PAGES = 3  # garde-fou quand on cherche une occurrence vérifiée
_TRI_ANCIEN, _TRI_RECENT = "1", "2"
_PARTIS = {"D": "Democrat", "R": "Republican", "I": "Independent"}

LIMITES = (
    "Compte des rubriques du Congressional Record (un discours ou un débat entier, donc moins que le nombre de "
    "prises de parole) publiées en séance à la Chambre et au Sénat depuis 1994, textes insérés compris (projets "
    "de loi, lettres, articles), sans les Extensions of Remarks, le Daily Digest ni les auditions de commission ; "
    "le chiffre par an est le compteur du moteur de GovInfo (non relu texte par texte)."
)

_ORATEUR = re.compile(
    r"^  ((?:Mr|Ms|Mrs|Miss|Dr)\. [A-Z][A-Za-z'\-]*[A-Z]+(?: [A-Z][A-Z'\-]+)*(?: of [A-Z][A-Za-z ]+?)?"
    r"|The [A-Z][A-Z ]+[A-Z](?: pro tempore)?)\. ", re.M)


def _attente(texte: str) -> bool:
    return "Retry later" in texte[:600]


def _requete(expression: str | None, debut: str, fin: str, tri: str = _TRI_RECENT,
             taille: int = 1, decalage: int = 0) -> dict:
    q = f"collection:(CREC) AND publishdate:range({debut},{fin})"
    if expression is not None:
        q += ' AND "' + expression.replace('"', " ").strip() + '"'
    corps = {"query": q, "offset": decalage, "pageSize": taille, "sortBy": tri, "historical": True,
             "facets": _SEANCE, "facetToExpand": "non_existent_facet", "browseByDate": False}
    d = json.loads(c.appeler(_CODE, _RECHERCHE, corps=corps, refus=_attente))
    if "iTotalCount" not in d:
        raise c.SourceIndisponible("us : réponse de GovInfo sans compteur iTotalCount")
    return d


def _membres(paquet: str, granule: str) -> list[tuple[str, str, str]]:
    """Orateurs de la rubrique d'après les métadonnées : (nom tel qu'imprimé, nom complet, parti)."""
    try:
        mods = c.appeler(_CODE, _MODS.format(paquet=paquet, granule=granule), refus=_attente, essais=2)
    except c.SourceIndisponible:
        # Certaines fiches de rubrique répondent 503 sans fin : on lit alors la fiche du numéro
        # entier (plusieurs Mo) et on n'en garde que le bloc de la rubrique.
        def bloc(texte: str) -> str:
            a = texte.find(f'ID="id-{granule}"')
            if a < 0:
                return ""
            b = texte.find('<relatedItem type="constituent"', a + 10)
            return texte[a:b if b > 0 else len(texte)]
        try:
            mods = c.appeler(_CODE, _MODS_NUMERO.format(paquet=paquet), refus=_attente, essais=3,
                             garder=bloc, variante="#" + granule)
        except c.SourceIndisponible:
            return []
    membres = []
    for attributs, noms in re.findall(r"<congMember([^>]*)>(.*?)</congMember>", mods, flags=re.S):
        if 'role="SPEAKING"' not in attributs:
            continue
        imprime = re.search(r'type="parsed">\s*([^<]+?)\s*<', noms)
        complet = re.search(r'type="authority-fnf">\s*([^<]+?)\s*<', noms)
        code = (re.search(r'party="([^"]*)"', attributs) or [None, ""])[1]
        etat = (re.search(r'state="([^"]*)"', attributs) or [None, ""])[1]
        parti = _PARTIS.get(code, code) + (f" ({etat})" if etat else "")
        if imprime:
            membres.append((imprime.group(1), complet.group(1) if complet else imprime.group(1), parti))
    return membres


def _fiche(resultat: dict, expression: str) -> dict | None:
    champs = resultat["fieldMap"]
    brut = c.appeler(_CODE, champs["url"], refus=_attente)
    corps = re.sub(r"<[^>]+>", "", brut)
    m = c.motif(expression).search(corps)
    if not m:
        return None
    tours = [t.group(1) for t in _ORATEUR.finditer(corps, 0, m.start())]
    orateur, parti = (tours[-1] if tours else ""), ""
    if not orateur.startswith("The "):
        membres = _membres(champs["packageid"], champs["granuleid"])
        if orateur:
            for imprime, complet, p in membres:
                if imprime == orateur:
                    orateur, parti = complet, p
                    break
        elif len(membres) == 1:  # rubrique sans tour de parole imprimé et un seul orateur déclaré
            orateur, parti = membres[0][1], membres[0][2]
    if not orateur:
        orateur = f"non attribué (rubrique « {champs.get('title', '').strip()} »)"
    return {"date": champs["packageid"][5:15], "orateur": orateur, "parti": parti,
            "url": champs["url"], "extrait": c.extrait(c.texte_brut(corps), expression)}


def _verifiees(expression: str, debut: int, fin: int, tri: str, combien: int) -> list[dict]:
    trouvees, vus = [], set()
    for page in range(_MAX_PAGES):
        d = _requete(expression, f"{debut}-01-01", f"{fin}-12-31", tri, _PAGE, page)
        resultats = d.get("resultSet") or []
        for r in resultats:
            ident = r["fieldMap"]["granuleid"]
            if ident in vus:
                continue
            vus.add(ident)
            f = _fiche(r, expression)
            if f:
                trouvees.append(f)
                if len(trouvees) >= combien:
                    return trouvees
        if len(resultats) < _PAGE:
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
        if an >= _PREMIERE_ANNEE:
            par_an[an] = int(_requete(expression, f"{an}-01-01", f"{an}-12-31")["iTotalCount"])
    premiere, exemples = None, []
    if any(par_an.values()):
        a, b = min(par_an), max(par_an)
        anciennes = _verifiees(expression, a, b, _TRI_ANCIEN, 1)
        premiere = anciennes[0] if anciennes else None
        exemples = _verifiees(expression, a, b, _TRI_RECENT, 5)
    return {"par_an": par_an, "premiere": premiere, "exemples": exemples, "limites": LIMITES}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total d'interventions par an si la source le donne à peu de frais, sinon None."""
    return {an: int(_requete(None, f"{an}-01-01", f"{an}-12-31")["iTotalCount"])
            for an in c.annees(debut, fin) if an >= _PREMIERE_ANNEE}


_PAGE_EXTRAITS = 100   # taille de page acceptée par le moteur de GovInfo (vérifié le 29/12/2026)
_FOLIO = re.compile(r"\n*\[\[Page [A-Z]?\d+\]\]\n*")   # repère de page du Record, glissé au milieu des phrases
# En-tête de chaque rubrique : « [Congressional Record Volume 167, ...] [Senate] [Page S6636] From the Congressional
# Record Online through the Government Publishing Office [www.gpo.gov] ».
_ENTETE = re.compile(r"\A.{0,600}?From the Congressional Record Online[^\n]*\n", re.S)
_connus: dict[tuple[str, str, str], tuple[str, str]] = {}   # (chambre, année, nom imprimé) -> (nom complet, parti)


def _dite(corps: str, position: int) -> bool:
    """Vrai si l'occurrence est dans une parole prononcée. Dans le texte du Record, une parole commence par deux
    espaces et se poursuit à la marge ; les textes insérés (projets de loi, amendements, lettres, articles) sont en
    retrait de cinq espaces et les titres sont centrés."""
    debut = corps.rfind("\n", 0, position) + 1
    fin = corps.find("\n", debut)
    ligne = corps[debut:fin if fin >= 0 else len(corps)]
    return len(ligne) - len(ligne.lstrip(" ")) <= 2


def _parole(resultat: dict, motifs: list[re.Pattern], msig: re.Pattern | None = None) -> tuple | None:
    """Ce qui est prononcé dans une rubrique : (texte, début, fin, nom imprimé de l'orateur, forme) pour la première
    occurrence dite par un membre (à défaut, par la présidence), parmi les formes du nom et, si `msig`, les sigles.
    « forme » dit ce que la rubrique fait entendre : « nom », « sigle » ou « les deux ». None si aucune forme n'est
    prononcée : elle manque, ou ne figure que dans un texte inséré ou une rubrique sans orateur (projet de loi,
    amendement, lettre, liste de nominations, communications). Une seule requête, sans fiche de membre."""
    import html
    brut = c.appeler(_CODE, resultat["fieldMap"]["url"], refus=_attente)
    corps = _ENTETE.sub("\n", html.unescape(re.sub(r"<[^>]+>", "", brut)))
    corps = _FOLIO.sub("\n", corps)   # un saut de ligne : les retraits restent lisibles
    corps = re.sub(r"(?<=\w)-\n(?=\w)", "-", corps)   # mot composé coupé en fin de ligne (« German-\noccupied »)
    tours = [(t.start(), t.group(1)) for t in _ORATEUR.finditer(corps)]

    def tour(m: re.Match) -> str:
        avant = [nom for debut, nom in tours if debut < m.start()]
        return avant[-1] if avant else ""

    def dites(motif: re.Pattern) -> list[re.Match]:
        return [m for m in motif.finditer(corps) if _dite(corps, m.start()) and tour(m)]

    en_nom = [m for motif in motifs for m in dites(motif)]
    en_sigle = dites(msig) if msig else []
    toutes = sorted(en_nom + en_sigle, key=lambda m: m.start())
    if not toutes:
        return None
    choisie = next((m for m in toutes if not tour(m).startswith("The ")), toutes[0])
    forme = "les deux" if en_nom and en_sigle else "nom" if en_nom else "sigle"
    return corps, choisie.start(), choisie.end(), tour(choisie), forme


def _signer(resultat: dict, orateur: str) -> tuple[str, str]:
    """(nom complet, parti) de l'orateur imprimé d'une rubrique. Le nom complet et le parti viennent de la fiche de
    la rubrique, lente à obtenir : un nom imprimé déjà résolu dans la même chambre et la même année n'est pas
    redemandé. La présidence (« The PRESIDING OFFICER ») reste telle quelle."""
    if orateur.startswith("The "):
        return orateur, ""
    champs = resultat["fieldMap"]
    chambre = "S" if "-PgS" in champs["granuleid"] else "H"
    cle = (chambre, champs["packageid"][5:9], orateur)
    if cle not in _connus:
        for imprime, complet, p in _membres(champs["packageid"], champs["granuleid"]):
            _connus.setdefault((chambre, champs["packageid"][5:9], imprime), (complet, p))
    return _connus.get(cle, (orateur, ""))


def _fiche_large(resultat: dict, motif: re.Pattern) -> dict | None:
    """Fiche d'une rubrique pour `extraits` : l'occurrence retenue est la première qui est prononcée par un membre
    (à défaut, par la présidence). None si l'expression n'est pas dans le texte, ou seulement dans un texte inséré
    ou une rubrique sans orateur (projet de loi, amendement, lettre, liste de nominations, communications)."""
    parole = _parole(resultat, [motif])
    if parole is None:
        return None
    corps, a, b, orateur, _ = parole
    orateur, parti = _signer(resultat, orateur)
    champs = resultat["fieldMap"]
    return x.fiche(champs["packageid"][5:15], orateur, parti, champs["url"], x.passage(corps, a, b))


def _rubriques(requete, annee: int) -> list[dict]:
    """Toutes les rubriques d'une année pour une recherche : `requete(debut, fin, tri, taille, page)` rend une page."""
    debut, fin = f"{annee}-01-01", f"{annee}-12-31"
    rubriques, vus, page = [], set(), 0
    while True:
        d = requete(debut, fin, _TRI_ANCIEN, _PAGE_EXTRAITS, page)
        lot = d.get("resultSet") or []
        for r in lot:
            if r["fieldMap"]["granuleid"] not in vus:
                vus.add(r["fieldMap"]["granuleid"])
                rubriques.append(r)
        page += 1
        if len(lot) < _PAGE_EXTRAITS or page * _PAGE_EXTRAITS >= int(d["iTotalCount"]):
            break
    return rubriques


def _requete_formes(formes: list[str], debut: str, fin: str, tri: str, taille: int, page: int) -> dict:
    """Comme `_requete`, pour plusieurs formes à la fois : les rubriques qui en ont au moins une."""
    ou = " OR ".join('"' + f.replace('"', " ").strip() + '"' for f in formes)
    corps = {"query": f"collection:(CREC) AND publishdate:range({debut},{fin}) AND ({ou})", "offset": page,
             "pageSize": taille, "sortBy": tri, "historical": True, "facets": _SEANCE,
             "facetToExpand": "non_existent_facet", "browseByDate": False}
    d = json.loads(c.appeler(_CODE, _RECHERCHE, corps=corps, refus=_attente))
    if "iTotalCount" not in d:
        raise c.SourceIndisponible("us : réponse de GovInfo sans compteur iTotalCount")
    return d


def _amorcer(rubriques: list[dict]) -> None:
    """Remplit `_connus` avec les fiches de rubrique déjà rangées dans le cache, sans aucune requête : les orateurs
    résolus lors d'un passage précédent n'ont pas à être redemandés."""
    for r in rubriques:
        champs = r["fieldMap"]
        url = _MODS.format(paquet=champs["packageid"], granule=champs["granuleid"])
        if (c.CACHE / _CODE / f"{c._cle('GET', url, None)}.json").exists():   # la clé que forme `c.appeler`
            chambre = "S" if "-PgS" in champs["granuleid"] else "H"
            for imprime, complet, p in _membres(champs["packageid"], champs["granuleid"]):
                _connus.setdefault((chambre, champs["packageid"][5:9], imprime), (complet, p))


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` rubriques de l'année civile où un orateur prononce l'expression exacte, réparties sur toute
    l'année : la liste complète des rubriques de l'année est lue (tri par date), puis on tire un échantillon régulier
    dans cette liste ; chaque rubrique tirée est ouverte et relue, et remplacée par une autre si l'expression n'y est
    pas prononcée (elle ne figure que dans un texte inséré, projet de loi, amendement, lettre, ou dans une rubrique
    sans orateur : cas écartés ici, alors que `chercher` les compte). Une rubrique donne un seul extrait, d'environ
    600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`). Le moteur est alors interrogé aussi sur les
    sigles, les listes sont réunies sans doublon, et TOUTES les rubriques sont relues (sans fiche de membre) : on
    connaît donc le nombre de rubriques où le nom, un sigle ou les deux sont prononcés, et l'échantillon régulier est
    tiré dans cette liste. Le nom complet et le parti ne sont demandés que pour les rubriques tirées. L'extrait est
    centré sur la première forme prononcée et chaque fiche porte « forme ». `x.dernier["candidats"]` donne le nombre
    de rubriques rendues par le moteur, `x.dernier["moteur"]` leur partage. Sans `sigles`, rien ne change."""
    if annee < _PREMIERE_ANNEE:
        return []
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    if msig is None and len(noms) == 1:
        rubriques = _rubriques(lambda *a: _requete(noms[0], *a), annee)
        rubriques.sort(key=lambda r: r["fieldMap"]["packageid"][5:15])   # tri stable par date de séance
        motif = c.motif(noms[0])
        return x.tirer(rubriques, combien, lambda r: _fiche_large(r, motif))

    par_nom = {r["fieldMap"]["granuleid"]: r for n in noms for r in _rubriques(lambda *a, n=n: _requete(n, *a), annee)}
    par_sigle = {r["fieldMap"]["granuleid"]: r for r in _rubriques(lambda *a: _requete_formes(list(sigles), *a), annee)} if msig else {}
    rubriques = sorted({**par_sigle, **par_nom}.values(), key=lambda r: (r["fieldMap"]["packageid"][5:15], r["fieldMap"]["granuleid"]))
    motifs = [c.motif(n) for n in noms]
    lues = [(r, parole) for r, parole in x.lire_tous(rubriques, lambda r: _parole(r, motifs, msig)) if parole]
    tirees = x.repartir(lues, combien, forme=(lambda t: t[1][4]) if msig else None)
    x.dernier["candidats"] = len(rubriques)
    if msig:
        x.dernier["moteur"] = {"nom": len(par_nom.keys() - par_sigle.keys()), "sigle": len(par_sigle.keys() - par_nom.keys()),
                               "les deux": len(par_nom.keys() & par_sigle.keys())}
    _amorcer(rubriques)
    sortie = []
    for r, (corps, a, b, orateur, forme) in tirees:
        orateur, parti = _signer(r, orateur)
        champs = r["fieldMap"]
        sortie.append(x.fiche(champs["packageid"][5:15], orateur, parti, champs["url"], x.passage(corps, a, b),
                              forme if msig else None))
    return sortie
