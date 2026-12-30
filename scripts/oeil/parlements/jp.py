"""Japon : interventions à la Diète (les deux chambres, séances plénières et commissions).

Source : API de recherche des comptes rendus de la Diète (Bibliothèque nationale de la Diète), sans clé.
Une « intervention » est une prise de parole (un enregistrement `speechRecord`).

    python scripts/oeil/parlements/jp.py グローバルサウス 2012 2026
"""
import json
import re
import sys

try:
    from . import _nljpza as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _nljpza as c
    import _extraits as x

NOM = "Japon"
CHAMBRE = "Diète (Chambre des représentants et Chambre des conseillers)"
LANGUE = "ja"
SOURCE = "https://kokkai.ndl.go.jp/"

API = "https://kokkai.ndl.go.jp/api/speech"
PAUSE = 3.0           # la Diète demande quelques secondes entre deux requêtes
MAX_VERIFIE = 3000    # au-delà, on s'en tient aux compteurs de l'API (30 requêtes de 100 suffisent en dessous)
ENTETE = "会議録情報"  # faux orateur : l'en-tête de séance (ordre du jour, présents), pas une prise de parole


def plat(texte: str) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def _motif(expression: str) -> re.Pattern:
    """Expression exacte, sans tenir compte de la casse. Pas de frontière de mot : le japonais s'écrit sans espaces
    (le motif commun des autres parlements ne convient pas ici). Le point médian et les blancs sont facultatifs entre
    deux caractères, comme dans l'API : « グローバルサウス » et « グローバル・サウス » sont la même formule."""
    signes = [ch for ch in expression if ch not in "・･" and not ch.isspace()]
    if not signes:
        raise ValueError("expression vide")
    return re.compile(r"[・･\s]*".join(re.escape(ch) for ch in signes), re.IGNORECASE)


def position(texte_plat: str, expression: str) -> int:
    m = _motif(expression).search(texte_plat)
    return m.start() if m else -1


def extrait(texte_plat: str, expression: str, largeur: int = 300) -> str:
    m = _motif(expression).search(texte_plat)
    if not m:
        return ""
    marge = max(0, (largeur - (m.end() - m.start())) // 2)
    a, b = max(0, m.start() - marge), min(len(texte_plat), m.end() + marge)
    return ("... " if a > 0 else "") + texte_plat[a:b].strip() + (" ..." if b < len(texte_plat) else "")


def _appel(expression: str | None, du: str, au: str, n: int = 1, depart: int = 1) -> dict:
    p = {"from": du, "until": au, "maximumRecords": n, "startRecord": depart, "recordPacking": "json"}
    if expression:
        p = {"any": expression, **p}
    d = json.loads(c.obtenir("jp", API, p, pause=PAUSE))
    if "numberOfRecords" not in d:
        raise RuntimeError(f"réponse inattendue de l'API de la Diète : {str(d)[:300]}")
    return d


def _fiche(r: dict, expression: str) -> dict:
    texte = plat(r.get("speech") or "")
    orateur = r.get("speaker") or ""
    if r.get("speakerPosition"):
        orateur += f" ({r['speakerPosition']})"
    return {"date": r["date"], "orateur": orateur, "parti": r.get("speakerGroup") or "",
            "url": r.get("speechURL") or r.get("meetingURL") or "", "extrait": extrait(texte, expression),
            "_ordre": (r["date"], r.get("issueID") or "", r.get("speechOrder") or 0)}


def _propre(f: dict) -> dict:
    return {k: v for k, v in f.items() if not k.startswith("_")}


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions qui contiennent l'expression exacte, par année civile. Même forme de retour que les autres parlements."""
    du, au = f"{debut}-01-01", f"{fin}-12-31"
    total = _appel(expression, du, au)["numberOfRecords"]
    ans = c.annees(debut, fin)
    vide = {"par_an": {a: 0 for a in ans}, "premiere": None, "exemples": []}
    if total == 0:
        return {**vide, "limites": "Aucune prise de parole trouvée ; une autre graphie de la formule (kanji, traduction, "
                                   "alphabet latin) doit être cherchée à part."}

    if total <= MAX_VERIFIE:
        # On rapatrie tout et on vérifie chaque texte : le compte ne dépend plus de la façon dont l'API découpe les mots.
        fiches, entetes, ecartes = [], 0, 0
        for depart in range(1, total + 1, 100):
            for r in _appel(expression, du, au, 100, depart).get("speechRecord", []):
                if position(plat(r.get("speech") or ""), expression) < 0:
                    ecartes += 1
                elif r.get("speaker") == ENTETE or r.get("speechOrder") == 0:
                    entetes += 1
                else:
                    fiches.append(_fiche(r, expression))
        fiches.sort(key=lambda f: f["_ordre"])
        par_an = dict(vide["par_an"])
        for f in fiches:
            par_an[int(f["date"][:4])] += 1
        return {"par_an": par_an,
                "premiere": _propre(fiches[0]) if fiches else None,
                "exemples": [_propre(f) for f in fiches[::-1][:5]],
                "limites": (f"Compte des prises de parole (séances plénières et commissions des deux chambres), chacune "
                            f"relue pour vérifier l'expression exacte ; {entetes} en-tête(s) de séance et {ecartes} "
                            f"résultat(s) sans l'expression exacte écartés ; la graphie avec point médian est comptée, "
                            f"les autres graphies (traduction, alphabet latin) et les toutes dernières séances pas encore "
                            f"mises en ligne ne le sont pas.")}

    # Expression trop fréquente pour tout relire : un compteur de l'API par année, puis vérification sur échantillon.
    par_an = {a: _appel(expression, f"{a}-01-01", f"{a}-12-31")["numberOfRecords"] for a in ans}
    premiere, exemples = None, []
    for a in ans:
        if par_an[a] and premiere is None:
            n = par_an[a]
            lot = _appel(expression, f"{a}-01-01", f"{a}-12-31", 100, max(1, n - 99)).get("speechRecord", [])
            ok = sorted((_fiche(r, expression) for r in lot if r.get("speaker") != ENTETE
                         and position(plat(r.get("speech") or ""), expression) >= 0), key=lambda f: f["_ordre"])
            premiere = _propre(ok[0]) if ok else None
    lot = _appel(expression, du, au, 100, 1).get("speechRecord", [])
    ok = sorted((_fiche(r, expression) for r in lot if r.get("speaker") != ENTETE
                 and position(plat(r.get("speech") or ""), expression) >= 0), key=lambda f: f["_ordre"], reverse=True)
    exemples = [_propre(f) for f in ok[:5]]
    return {"par_an": par_an, "premiere": premiere, "exemples": exemples,
            "limites": (f"Compte des prises de parole d'après le compteur de l'API ({total} au total, trop pour tout relire) : "
                        f"il inclut les en-têtes de séance qui citent l'expression et n'est vérifié que sur la première "
                        f"occurrence et les exemples ; une expression avec espace y est cherchée mot par mot, pas en phrase.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an (en-têtes de séance compris, un par séance) : un compteur par année."""
    return {a: _appel(None, f"{a}-01-01", f"{a}-12-31")["numberOfRecords"] for a in c.annees(debut, fin)}


# « 国連 » se lit aussi à cheval sur deux mots : 米国連邦 (États-Unis + fédéral), 全国連合会 (fédération nationale),
# 各国連携 (coopération entre pays)... Ce n'est pas l'ONU ; 国連合同... (programme commun de l'ONU) l'est.
_FAUX_AMIS = re.compile(r"国連(?:邦|合(?!同)|携|絡|盟)")


def extraits(expression: str, annee: int, combien: int = 120) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes les réponses de l'API pour l'année sont rapatriées (100 par requête) et relues, en-têtes de
    séance écartés, puis triées par date et ordre de séance, et on en tire un échantillon régulier. Les occurrences à
    cheval sur deux mots (voir `_FAUX_AMIS`) ne comptent pas. Extrait d'environ 600 caractères autour de l'expression."""
    du, au = f"{annee}-01-01", f"{annee}-12-31"
    motif, retenus, depart = _motif(expression), [], 1
    while depart:
        d = _appel(expression, du, au, 100, depart)
        for r in d.get("speechRecord", []):
            if r.get("speaker") == ENTETE or r.get("speechOrder") == 0:
                continue
            texte = plat(r.get("speech") or "")
            m = next((m for m in motif.finditer(texte) if not _FAUX_AMIS.match(texte, m.start())), None)
            if m:
                retenus.append((r, texte, m.start(), m.end()))
        depart = d.get("nextRecordPosition")   # absent à la dernière page
    retenus.sort(key=lambda t: (t[0]["date"], t[0].get("issueID") or "", t[0].get("speechOrder") or 0))
    sortie = []
    for r, texte, a, b in x.repartir(retenus, combien):
        f = _fiche(r, expression)
        sortie.append(x.fiche(f["date"], f["orateur"], f["parti"], f["url"], x.passage(texte, a, b)))
    return sortie


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "グローバルサウス"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
