"""Outils des clients uk.py, ca.py et us.py : cache disque, débit poli, extraits.

Module séparé de _commun.py (écrit en parallèle pour d'autres parlements) pour que
les deux ne se marchent pas dessus.

Chaque réponse HTTP est rangée dans input/parlements/cache/<code>/<sha256 de l'URL>.json.
Un second appel identique ne refait donc aucune requête. Pour rafraîchir (l'année en
cours bouge), supprimer le dossier du pays ou passer OEIL_PARLEMENTS_FRAIS=1.
"""
from __future__ import annotations

import hashlib
import html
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
PAUSE = 1.0  # secondes entre deux requêtes réseau
ESSAIS = 6

_session = requests.Session()
_session.headers.update({"User-Agent": AGENT})
_dernier = 0.0


class SourceIndisponible(RuntimeError):
    """La source n'a pas répondu correctement malgré les reprises."""


def _cle(methode: str, url: str, corps: str | None) -> str:
    base = url if methode == "GET" else f"{methode} {url}\n{corps or ''}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def appeler(code: str, url: str, params: dict | None = None, corps: dict | None = None,
            entetes: dict | None = None, refus=None, pause: float = PAUSE,
            essais: int = ESSAIS, garder=None, variante: str = "") -> str:
    """GET (ou POST JSON si `corps`) avec cache disque. Renvoie le texte de la réponse.

    `refus(texte)` permet de reconnaître une page d'attente servie en 200 : elle est
    traitée comme un 429 (pause puis reprise) et n'est jamais mise en cache.
    `garder(texte)` réduit une grosse réponse à la partie utile avant de la ranger ;
    `variante` distingue alors dans le cache deux réductions de la même URL.
    """
    global _dernier
    methode = "POST" if corps is not None else "GET"
    url_complete = _session.prepare_request(requests.Request(methode, url, params=params)).url
    corps_txt = json.dumps(corps, sort_keys=True, ensure_ascii=False) if corps is not None else None
    fichier = CACHE / code / f"{_cle(methode, url_complete + variante, corps_txt)}.json"
    perime = (params is not None or corps is not None) and fichier.exists() and time.time() - fichier.stat().st_mtime > 20 * 3600   # une recherche est refaite chaque jour, un texte jamais
    if fichier.exists() and not perime and not os.environ.get("OEIL_PARLEMENTS_FRAIS"):
        return json.loads(fichier.read_text(encoding="utf-8"))["texte"]

    derniere_erreur = ""
    for essai in range(essais):
        attente = pause - (time.monotonic() - _dernier)
        if attente > 0:
            time.sleep(attente)
        try:
            if corps is not None:
                r = _session.post(url_complete, data=corps_txt.encode("utf-8"), timeout=60,
                                  headers={"Content-Type": "application/json", **(entetes or {})})
            else:
                r = _session.get(url_complete, timeout=60, headers=entetes or {})
        except requests.RequestException as e:
            _dernier = time.monotonic()
            derniere_erreur = repr(e)
            time.sleep(min(60, 3 * 2 ** essai))
            continue
        _dernier = time.monotonic()
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = "utf-8"
        texte = r.text
        refuse = r.status_code == 200 and refus is not None and refus(texte)
        if r.status_code == 200 and not refuse:
            if garder is not None:
                texte = garder(texte)
            fichier.parent.mkdir(parents=True, exist_ok=True)
            fichier.write_text(json.dumps({
                "url": url_complete, "methode": methode, "corps": corps, "variante": variante,
                "recu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "texte": texte}, ensure_ascii=False), encoding="utf-8")
            return texte
        derniere_erreur = "page d'attente" if refuse else f"HTTP {r.status_code}"
        if refuse or r.status_code in (429, 500, 502, 503, 504):
            try:
                dodo = float(r.headers.get("Retry-After", ""))
            except ValueError:
                dodo = 5 * 2 ** essai
            time.sleep(min(90, max(dodo, 5)))
            continue
        break
    raise SourceIndisponible(f"{code} : {derniere_erreur} sur {url_complete}")


# --- texte -----------------------------------------------------------------

_TIRETS = r"‐‑‒–—―\-"  # traits d'union et tirets, pour une classe de regex


def motif(expression: str) -> re.Pattern:
    """Expression exacte, insensible à la casse. Entre deux mots on accepte des blancs
    ou un trait d'union (« rules-based » = « rules based », y compris coupé en fin de ligne)."""
    mots = [m for m in re.split(rf"[\s{_TIRETS}]+", expression.strip()) if m]
    if not mots:
        raise ValueError("expression vide")
    corps = rf"[\s{_TIRETS}]+".join(re.escape(m) for m in mots)
    return re.compile(rf"(?<!\w){corps}(?!\w)", re.IGNORECASE)


def texte_brut(source: str) -> str:
    """Retire les balises HTML et aplatit les blancs."""
    sans = re.sub(r"<[^>]+>", " ", source or "")
    return re.sub(r"\s+", " ", html.unescape(sans)).strip()


def extrait(texte: str, expression: str, largeur: int = 300) -> str | None:
    """Environ `largeur` caractères autour de la première occurrence, ou None si absente."""
    plat = re.sub(r"\s+", " ", texte or "").strip()
    m = motif(expression).search(plat)
    if not m:
        return None
    marge = max(0, (largeur - (m.end() - m.start())) // 2)
    a, b = max(0, m.start() - marge), min(len(plat), m.end() + marge)
    return ("... " if a > 0 else "") + plat[a:b].strip() + (" ..." if b < len(plat) else "")


def annees(debut: int, fin: int) -> list[int]:
    """Années civiles demandées, sans dépasser l'année en cours."""
    return list(range(int(debut), min(int(fin), datetime.now().year) + 1))
