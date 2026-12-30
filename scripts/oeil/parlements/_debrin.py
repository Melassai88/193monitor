"""Outils des clients Allemagne, Brésil et Inde : requêtes HTTP polies, cache disque, phrase exacte.

Fichier volontairement autonome (il ne dépend ni de `_commun.py` ni de `_nljpza.py`, utilisés par d'autres clients).
Cache : `input/parlements/<code>/cache/<sha256 de l'URL complète>.json`, seules les réponses 200 y entrent.
Pour rafraîchir une source, supprimer son dossier ou poser OEIL_PARLEMENTS_FRAIS=1. `age_max` (en heures) permet
de redemander seul ce qui bouge (l'année en cours).
"""
import hashlib
import json
import os
import re
import time
import unicodedata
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


def dossier(code: str, *sous: str) -> Path:
    d = DONNEES.joinpath(code, *sous)
    d.mkdir(parents=True, exist_ok=True)
    return d


def obtenir(code: str, url: str, params: dict | None = None, pause: float = 1.0, cache: bool = True,
            age_max: float | None = None, entetes: dict | None = None, delai: int = 120,
            encodage: str = "utf-8-sig") -> str:
    """Texte de la réponse à un GET. `pause` = secondes minimales entre deux requêtes réelles vers cette source.
    Reprise sur 429, erreurs 5xx et coupures réseau (Retry-After respecté, sinon attente doublée à chaque essai).
    Les en-têtes (clé d'API publique comprise) ne sont jamais écrits dans le cache."""
    complet = requests.Request("GET", url, params=params).prepare().url
    fichier = dossier(code, "cache") / (hashlib.sha256(complet.encode("utf-8")).hexdigest() + ".json")
    if cache and fichier.exists() and not os.environ.get("OEIL_PARLEMENTS_FRAIS"):
        if age_max is None or (time.time() - fichier.stat().st_mtime) < age_max * 3600:
            return json.loads(fichier.read_text(encoding="utf-8"))["texte"]
    erreur = ""
    for essai in range(ESSAIS):
        reste = pause - (time.monotonic() - _dernier.get(code, 0.0))
        if reste > 0:
            time.sleep(reste)
        try:
            r = _session.get(complet, timeout=delai, headers=entetes)
        except requests.RequestException as e:
            _dernier[code] = time.monotonic()
            erreur = repr(e)[:300]
            time.sleep(min(60, 4 * 2 ** essai))
            continue
        _dernier[code] = time.monotonic()
        if r.status_code == 200:
            texte = r.content.decode(encodage, errors="replace")
            if cache:
                fichier.write_text(json.dumps({"url": complet, "recu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                               "texte": texte}, ensure_ascii=False), encoding="utf-8")
            return texte
        erreur = f"HTTP {r.status_code}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        ra = r.headers.get("Retry-After", "")
        time.sleep(min(120, max(float(ra) if ra.isdigit() else 4 * 2 ** essai, pause)))
    raise RuntimeError(f"{code} : {erreur} sur {complet}")


_TIRETS = "‐‑‒–—―\\-"


def motif(expression: str) -> re.Pattern:
    """Phrase exacte, insensible à la casse, mots entiers. Entre deux mots : des blancs ou un trait d'union
    (« rules-based » = « rules based », y compris coupé par un retour à la ligne).
    Une étoile en fin de mot ouvre les désinences : « Global* Süden* » couvre « Globalen Südens » (allemand décliné)."""
    mots = [m for m in re.split(rf"[\s{_TIRETS}]+", expression.strip()) if m]
    if not mots:
        raise ValueError("expression vide")
    return re.compile(r"(?<!\w)" + rf"[\s{_TIRETS}]+".join(re.escape(m).replace(r"\*", r"\w*") for m in mots) + r"(?!\w)",
                      re.IGNORECASE)


def sans_accents(texte: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", texte) if unicodedata.category(ch) != "Mn")


def plat(texte: str) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def extrait(texte_plat: str, m: re.Match, largeur: int = 300) -> str:
    """Environ `largeur` caractères centrés sur l'occurrence `m` trouvée dans `texte_plat`."""
    marge = max(0, (largeur - (m.end() - m.start())) // 2)
    a, b = max(0, m.start() - marge), min(len(texte_plat), m.end() + marge)
    return ("... " if a > 0 else "") + texte_plat[a:b].strip() + (" ..." if b < len(texte_plat) else "")


def annees(debut: int, fin: int) -> list[int]:
    """Années civiles demandées, sans dépasser l'année en cours."""
    return list(range(int(debut), min(int(fin), datetime.now().year) + 1))


def annee_en_cours() -> int:
    return datetime.now().year
