"""Outils des clients Pays-Bas, Japon et Afrique du Sud : requêtes HTTP mises en cache, débit poli, phrase exacte.

Fichier volontairement autonome (il ne dépend pas de `_commun.py`, partagé par d'autres clients).
Cache : `input/parlements/cache/<code>/<sha256 de l'URL complète>.json`, seules les réponses 200 y entrent.
Pour rafraîchir une source (l'année en cours bouge), supprimer son dossier ou poser OEIL_PARLEMENTS_FRAIS=1.
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[3]
CACHE = RACINE / "input" / "parlements" / "cache"
AGENT = "research-client"
ESSAIS = 6

_session = requests.Session()
_session.headers.update({"User-Agent": AGENT})
_dernier: dict[str, float] = {}


def obtenir(code: str, url: str, params: dict | None = None, pause: float = 1.0) -> str:
    """Texte de la réponse à un GET. `pause` = secondes minimales entre deux requêtes réelles vers cette source.
    Reprise sur 429 et erreurs 5xx (en-tête Retry-After respecté, sinon attente doublée à chaque essai)."""
    complet = requests.Request("GET", url, params=params).prepare().url
    fichier = CACHE / code / (hashlib.sha256(complet.encode("utf-8")).hexdigest() + ".json")
    perime = params is not None and fichier.exists() and time.time() - fichier.stat().st_mtime > 20 * 3600   # une recherche est refaite chaque jour, un texte jamais
    if fichier.exists() and not perime and not os.environ.get("OEIL_PARLEMENTS_FRAIS"):
        return json.loads(fichier.read_text(encoding="utf-8"))["texte"]
    erreur = ""
    for essai in range(ESSAIS):
        reste = pause - (time.monotonic() - _dernier.get(code, 0.0))
        if reste > 0:
            time.sleep(reste)
        try:
            r = _session.get(complet, timeout=120)
        except requests.RequestException as e:
            _dernier[code] = time.monotonic()
            erreur = repr(e)
            time.sleep(min(120, 5 * 2 ** essai))
            continue
        _dernier[code] = time.monotonic()
        if r.status_code == 200:
            texte = r.content.decode("utf-8-sig", errors="replace")
            fichier.parent.mkdir(parents=True, exist_ok=True)
            fichier.write_text(json.dumps({"url": complet, "recu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                           "texte": texte}, ensure_ascii=False), encoding="utf-8")
            return texte
        erreur = f"HTTP {r.status_code}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        ra = r.headers.get("Retry-After", "")
        time.sleep(min(300, max(float(ra) if ra.isdigit() else 5 * 2 ** essai, pause)))
    raise RuntimeError(f"{code} : {erreur} sur {complet}")


_TIRETS = "‐‑‒–—―\\-"


def motif(expression: str) -> re.Pattern:
    """Phrase exacte, insensible à la casse, mots entiers. Entre deux mots : des blancs ou un trait d'union
    (« rules-based » = « rules based », y compris coupé par un retour à la ligne). Pour les langues à espaces."""
    mots = [m for m in re.split(rf"[\s{_TIRETS}]+", expression.strip()) if m]
    if not mots:
        raise ValueError("expression vide")
    return re.compile(r"(?<!\w)" + rf"[\s{_TIRETS}]+".join(re.escape(m) for m in mots) + r"(?!\w)", re.IGNORECASE)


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
