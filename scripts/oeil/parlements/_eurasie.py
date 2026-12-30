"""Outils des clients Russie, Turquie, Singapour et Australie : requêtes HTTP mises en cache, débit poli, phrase exacte.

Fichier volontairement autonome (il ne dépend ni de `_commun.py` ni de `_nljpza.py`, partagés par d'autres clients).
Tout ce qui est écrit sur le disque va dans `input/parlements/<code>/` :
- `cache/<sha256 de la requête>.json.gz` pour les réponses HTTP (seules les réponses 200 y entrent) ;
- des fichiers `.json.gz` rangés par les modules eux-mêmes (séances découpées en prises de parole).
Pour rafraîchir une source, supprimer son dossier ou poser OEIL_PARLEMENTS_FRAIS=1.
"""
import gzip
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[3]
DONNEES = RACINE / "input" / "parlements"
AGENT = "Mozilla/5.0 (research client)"
ESSAIS = 5

_session = requests.Session()
_session.headers.update({"User-Agent": AGENT})
_dernier: dict[str, float] = {}


def dossier(code: str) -> Path:
    d = DONNEES / code
    d.mkdir(parents=True, exist_ok=True)
    return d


def lire(fichier: Path):
    with gzip.open(fichier, "rt", encoding="utf-8") as f:
        return json.load(f)


def ecrire(fichier: Path, objet) -> None:
    """Écriture atomique (fichier temporaire puis renommage) : une interruption ne laisse pas de fichier tronqué."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_name(fichier.name + f".{os.getpid()}.tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(objet, f, ensure_ascii=False)
    tmp.replace(fichier)


def frais(fichier: Path, jours: float | None) -> bool:
    """Vrai si le fichier existe et n'a pas dépassé `jours` (None = sans limite d'âge)."""
    if not fichier.exists() or os.environ.get("OEIL_PARLEMENTS_FRAIS"):
        return False
    return jours is None or (time.time() - fichier.stat().st_mtime) < jours * 86400


def _decoder(r: requests.Response, encodage: str | None) -> str:
    if encodage == "auto":   # jeu de caractères annoncé dans la page (les tutanak turcs sont en windows-1254)
        m = re.search(rb"charset=[\"']?([\w-]+)", r.content[:2000])
        encodage = m.group(1).decode("ascii") if m else None
    try:
        return r.content.decode(encodage or "utf-8-sig", errors="replace")
    except LookupError:
        return r.content.decode("utf-8", errors="replace")


def obtenir(code: str, url: str, params: dict | None = None, pause: float = 1.0, corps_json: dict | None = None,
            encodage: str | None = None, cache: bool = True, jours: float | None = None, delai: int = 120,
            fermer: bool = False) -> str:
    """Texte de la réponse à un GET (ou à un POST JSON si `corps_json`). `pause` = secondes minimales entre deux
    requêtes réelles vers cette source. `cache=False` pour les grosses pages que le module range lui-même après
    découpage ; `jours` = âge maximal d'une réponse en cache (listes de l'année en cours).
    `fermer=True` ouvre une connexion neuve à chaque requête (le TBMM laisse mourir les connexions gardées ouvertes).
    Reprise sur 429, 5xx et coupures réseau (Retry-After respecté, sinon attente doublée à chaque essai)."""
    complet = requests.Request("GET", url, params=params).prepare().url
    cle = complet + ("\n" + json.dumps(corps_json, sort_keys=True, ensure_ascii=False) if corps_json is not None else "")
    fichier = dossier(code) / "cache" / (hashlib.sha256(cle.encode("utf-8")).hexdigest() + ".json.gz")
    if cache and frais(fichier, jours):
        return lire(fichier)["texte"]
    erreur, entetes = "", ({"Connection": "close"} if fermer else None)
    for essai in range(ESSAIS):
        reste = pause - (time.monotonic() - _dernier.get(code, 0.0))
        if reste > 0:
            time.sleep(reste)
        try:
            if corps_json is not None:
                r = _session.post(complet, json=corps_json, timeout=delai, headers=entetes)
            else:
                r = _session.get(complet, timeout=delai, headers=entetes)
        except requests.RequestException as e:
            _dernier[code] = time.monotonic()
            erreur = repr(e)
            time.sleep(min(120, 5 * 2 ** essai))
            continue
        _dernier[code] = time.monotonic()
        if r.status_code == 200:
            texte = _decoder(r, encodage)
            if cache:
                ecrire(fichier, {"url": complet, "corps": corps_json, "texte": texte,
                                 "recu_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            return texte
        erreur = f"HTTP {r.status_code}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        ra = r.headers.get("Retry-After", "")
        time.sleep(min(300, max(float(ra) if ra.isdigit() else 5 * 2 ** essai, pause)))
    raise RuntimeError(f"{code} : {erreur} sur {complet}")


def suivi(message: str) -> None:
    """Avancement sur la sortie d'erreur (la sortie standard reste du JSON pur)."""
    print(message, file=sys.stderr, flush=True)


_TIRETS = "‐‑‒–—―\\-"
_SEP = rf"[\s{_TIRETS}]+"


def mots(expression: str) -> list[str]:
    m = [x for x in re.split(_SEP, expression.strip()) if x]
    if not m:
        raise ValueError("expression vide")
    return m


def motif(expression: str, suffixes: bool | str = False) -> re.Pattern:
    """Phrase exacte, insensible à la casse, mots entiers. Entre deux mots : des blancs ou un trait d'union.
    `suffixes=True` : le dernier mot peut porter une terminaison collée ou après apostrophe (langues agglutinantes) ;
    `suffixes="apostrophe"` : seulement après apostrophe (sigles : « BM'nin » oui, « BMW » non)."""
    fin = {True: r"(?:['’ʼ]?\w+)?(?!\w)", "apostrophe": r"(?:['’ʼ]\w+)?(?!\w)"}.get(suffixes, r"(?!\w)")
    # Une apostrophe de l'expression vaut toutes les apostrophes typographiques du texte (« 5'ten » = « 5’ten »).
    corps = _SEP.join(re.sub(r"['’ʼ‘]", "['’ʼ‘]", re.escape(m)) for m in mots(expression))
    return re.compile(r"(?<!\w)" + corps + fin, re.IGNORECASE)


def plat(texte: str) -> str:
    return re.sub(r"\s+", " ", (texte or "").replace("\xad", "")).strip()


def sans_balises(html: str) -> str:
    import html as _h
    return plat(_h.unescape(re.sub(r"<[^>]+>", " ", html or "")))


def extrait(texte_plat: str, debut: int, fin: int, largeur: int = 300) -> str:
    """Environ `largeur` caractères centrés sur l'occurrence [debut, fin[ trouvée dans `texte_plat`."""
    marge = max(0, (largeur - (fin - debut)) // 2)
    a, b = max(0, debut - marge), min(len(texte_plat), fin + marge)
    return ("... " if a > 0 else "") + texte_plat[a:b].strip() + (" ..." if b < len(texte_plat) else "")


def annee_courante() -> int:
    return datetime.now().year


def annees(debut: int, fin: int) -> list[int]:
    """Années civiles demandées, sans dépasser l'année en cours."""
    return list(range(int(debut), min(int(fin), datetime.now().year) + 1))
