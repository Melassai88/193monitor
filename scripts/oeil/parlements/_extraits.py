"""Outils de la fonction `extraits` des clients de parlements : passage large autour d'une occurrence, coupé
proprement, échantillon régulier dans une liste triée par date (toute l'année, au prorata de l'activité), et
repérage des sigles (en capitales, isolés) à côté du nom complet.

Fichier autonome et sans réseau : il ne dépend d'aucun autre module du dossier.
"""
import re

MARGE = 300    # caractères gardés avant et après l'expression
_JEU = 40      # distance maximale parcourue pour tomber sur une coupure propre
_SIGNES = "。、，．！？」』）"   # le japonais s'écrit sans espaces : on y coupe après un signe de ponctuation
_ERREURS_DE_SUITE = 5   # au-delà, la source est considérée comme tombée : on arrête au lieu d'insister


def passage(texte: str, debut: int, fin: int, marge: int = MARGE) -> str:
    """Passage autour de l'occurrence [debut, fin[ de `texte` : `marge` caractères avant, `marge` après, sans mot
    coupé (début ramené au mot suivant, fin au mot précédent), blancs aplatis, « … » là où le texte continue."""
    a, b = max(0, debut - marge), min(len(texte), fin + marge)
    if a > 0:
        for i in range(a, min(a + _JEU, debut)):
            if texte[i - 1].isspace() or texte[i - 1] in _SIGNES:
                a = i
                break
    if b < len(texte):
        for i in range(b, max(b - _JEU, fin), -1):
            if texte[i].isspace() or texte[i - 1] in _SIGNES:
                b = i
                break
    morceau = re.sub(r"\s+", " ", texte[a:b]).strip()
    return ("… " if a > 0 else "") + morceau + (" …" if b < len(texte) else "")


# --- Sigles ------------------------------------------------------------------

_BORD_AVANT, _BORD_APRES = r"(?<![^\W_])", r"(?![^\W_])"   # ni lettre ni chiffre collé


def motif_sigles(sigles) -> re.Pattern | None:
    """Les sigles tels qu'on les écrit : en capitales (la casse compte) et isolés, sans lettre ni chiffre collé.
    « UN » passe, pas « un », « Un », « UNO » ni « UNESCO » ; « l'ONU », « UN-Sicherheitsrat », « BM'nin » et
    « (VN) » passent ; « U.N. » garde ses points. None s'il n'y a pas de sigle à chercher."""
    if not sigles:
        return None
    return re.compile(_BORD_AVANT + "(?:" + "|".join(re.escape(s) for s in sorted(sigles, key=len, reverse=True))
                      + ")" + _BORD_APRES)


def motif_sigles_polars(sigles) -> str:
    """Le même motif pour le moteur d'expressions de polars (sans regard en arrière) : sert de premier tri, le
    contrôle exact se fait ensuite avec `motif_sigles`."""
    return (r"(?:^|[^\p{L}\p{N}])(?:" + "|".join(re.escape(s) for s in sorted(sigles, key=len, reverse=True))
            + r")(?:$|[^\p{L}\p{N}])")


def premiere(nom: tuple[int, int] | None, sigle: tuple[int, int] | None) -> tuple[int, int, str] | None:
    """À partir de l'occurrence du nom et de celle du sigle dans un texte (début, fin, ou None) : la première des
    deux, et ce que le texte contient (« nom », « sigle » ou « les deux »). None si le texte n'a ni l'un ni l'autre."""
    if nom is None and sigle is None:
        return None
    debut, fin = min(o for o in (nom, sigle) if o is not None)
    return debut, fin, "les deux" if nom and sigle else "nom" if nom else "sigle"


def portee(m: re.Match | None) -> tuple[int, int] | None:
    return (m.start(), m.end()) if m else None


def noms(expression) -> list[str]:
    """Le nom cherché peut être donné seul ou en liste de formes."""
    return [expression] if isinstance(expression, str) else list(expression)


# --- Tirage ------------------------------------------------------------------

# Ce que le dernier tirage avait devant lui, pour savoir de combien d'interventions l'échantillon est tiré :
# {"trouvees": n} après `repartir` ; {"candidats": n, "relus": n, "gardes": n} après `tirer`. Quand les éléments
# portent une forme (« nom », « sigle », « les deux »), le compte par forme s'y ajoute ; « note » dit ce que la
# source n'a pas permis (sigle impossible à chercher, par exemple) : elle est passée à `repartir` ou à `tirer`.
dernier: dict = {}


def _par_forme(formes) -> dict:
    compte = {"nom": 0, "sigle": 0, "les deux": 0}
    for f in formes:
        compte[f] += 1
    return compte


def _regulier(elements: list, combien: int) -> list:
    n = len(elements)
    if combien <= 0:
        return []
    if n <= combien:
        return list(elements)
    return [elements[int((k + 0.5) * n / combien)] for k in range(combien)]


def repartir(elements: list, combien: int, forme=None, note: str | None = None) -> list:
    """Échantillon régulier : `combien` éléments pris à intervalles égaux (au milieu de chaque tranche) dans une
    liste déjà triée par date. Toute l'année est couverte, chaque période pesant selon son nombre d'interventions.
    Le nombre d'éléments dont on disposait est gardé dans `dernier` ; si `forme(élément)` est donnée, le compte
    par forme aussi, et `note` telle quelle."""
    dernier.clear()
    dernier["trouvees"] = len(elements)
    if forme is not None:
        dernier.update(_par_forme(forme(e) for e in elements))
    if note:
        dernier["note"] = note
    return _regulier(elements, combien)


def tirer(candidats: list, combien: int, verifier, note: str | None = None) -> list:
    """Échantillon régulier quand la vérification coûte une requête par candidat : `verifier(candidat)` rend une
    fiche, ou None si l'expression exacte n'est pas dans le texte. On tire `combien` candidats répartis sur la liste
    (triée par date), puis on complète par de nouveaux tirages répartis parmi les candidats restants tant qu'il en
    manque. Un candidat dont la lecture échoue est sauté ; après plusieurs échecs de suite, l'erreur remonte.
    Les fiches sont rendues dans l'ordre de la liste. Le nombre de candidats, de candidats relus et de fiches gardées
    est noté dans `dernier` (candidats × gardes / relus estime le nombre d'interventions valables de la liste)."""
    restants = list(range(len(candidats)))
    gardees: dict[int, dict] = {}
    de_suite = relus = 0
    while restants and len(gardees) < combien:
        choisis = _regulier(restants, combien - len(gardees))
        for i in choisis:
            relus += 1
            try:
                fiche = verifier(candidats[i])
            except (RuntimeError, OSError, ValueError, KeyError):
                de_suite += 1
                if de_suite >= _ERREURS_DE_SUITE:
                    raise
                continue
            de_suite = 0
            if fiche is not None:
                gardees[i] = fiche
        pris = set(choisis)
        restants = [i for i in restants if i not in pris]
    dernier.clear()
    dernier.update(candidats=len(candidats), relus=relus, gardes=len(gardees))
    if any("forme" in f for f in gardees.values()):
        dernier.update(_par_forme(f["forme"] for f in gardees.values()))
    if note:
        dernier["note"] = note
    return [gardees[i] for i in sorted(gardees)]


def lire_tous(elements: list, lire):
    """Applique `lire` à chaque élément (un document à télécharger, en général) et rend les couples (élément,
    résultat) dans l'ordre. Un élément dont la lecture échoue est sauté ; après plusieurs échecs de suite, la source
    est considérée comme tombée et l'erreur remonte."""
    de_suite = 0
    for element in elements:
        try:
            resultat = lire(element)
        except (RuntimeError, OSError, ValueError, KeyError):
            de_suite += 1
            if de_suite >= _ERREURS_DE_SUITE:
                raise
            continue
        de_suite = 0
        yield element, resultat


def fiche(date: str, orateur: str | None, parti: str | None, url: str | None, extrait: str,
          forme: str | None = None) -> dict:
    """La forme commune d'un extrait, toutes valeurs en chaînes (jamais None). La clé « forme » (« nom »,
    « sigle », « les deux ») n'est posée que si on la donne, c'est-à-dire quand des sigles sont cherchés."""
    f = {"date": str(date or "")[:10], "orateur": orateur or "", "parti": parti or "", "url": url or "",
         "extrait": extrait}
    if forme is not None:
        f["forme"] = forme
    return f
