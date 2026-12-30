"""Outils communs aux clients de parlements : cache HTTP sur disque, débit poli,
pliage du texte (casse, accents, apostrophes, espaces) et extrait autour d'une expression.

Rien ici n'appelle de service payant ni n'envoie de donnée personnelle.
"""
from __future__ import annotations

import gzip
import hashlib
import re
import time
import unicodedata
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[3]
DONNEES = RACINE / "input" / "parlements"
CACHE = DONNEES / "cache"
AGENT = "research-client"

_session: requests.Session | None = None
_dernier_appel: dict[str, float] = {}


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = AGENT
    return _session


def chemin_cache(code: str, cle: str, suffixe: str = "") -> Path:
    """Fichier de cache pour une clé (url + paramètres), rangé par parlement."""
    empreinte = hashlib.sha1(cle.encode("utf-8")).hexdigest()
    dossier = CACHE / code / empreinte[:2]
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier / f"{empreinte}{suffixe}.gz"


def recuperer(
    url: str,
    code: str,
    params: dict | None = None,
    entetes: dict | None = None,
    delai: float = 0.5,
    essais: int = 6,
    vide_si: tuple[int, ...] = (204, 404),
    frais: bool = False,
    age_max: float | None = None,
) -> bytes | None:
    """GET avec cache disque (gzip), débit poli par hôte, reprise sur 429 et 5xx.

    Renvoie le corps, ou None si le serveur répond par un des statuts de `vide_si`
    (réponse vide mise en cache elle aussi). `frais=True` ignore le cache ;
    `age_max` (en secondes) le périme, pour les réponses qui changent avec le temps.
    """
    cle = url + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    fichier = chemin_cache(code, cle)
    perime = age_max is not None and fichier.exists() and time.time() - fichier.stat().st_mtime > age_max
    if fichier.exists() and not frais and not perime:
        corps = gzip.decompress(fichier.read_bytes())
        return corps or None

    hote = url.split("/")[2]
    attente = delai
    for essai in range(essais):
        ecoule = time.monotonic() - _dernier_appel.get(hote, 0.0)
        if ecoule < delai:
            time.sleep(delai - ecoule)
        try:
            rep = session().get(url, params=params, headers=entetes, timeout=120)
        except requests.RequestException:
            _dernier_appel[hote] = time.monotonic()
            time.sleep(attente)
            attente = min(attente * 2, 60)
            continue
        _dernier_appel[hote] = time.monotonic()
        if rep.status_code == 200:
            fichier.write_bytes(gzip.compress(rep.content, 6))
            return rep.content
        if rep.status_code in vide_si:
            fichier.write_bytes(gzip.compress(b""))
            return None
        if rep.status_code == 429 or rep.status_code >= 500:
            pause = rep.headers.get("Retry-After")
            time.sleep(float(pause) if pause and pause.isdigit() else attente)
            attente = min(attente * 2, 60)
            continue
        rep.raise_for_status()
    raise RuntimeError(f"Pas de réponse exploitable après {essais} essais : {url}")


# --- Pliage du texte ---------------------------------------------------------

_REMPLACEMENTS = {
    "œ": "oe", "Œ": "oe", "æ": "ae", "Æ": "ae", "ß": "ss",
    "’": "'", "‘": "'", "ʼ": "'", "`": "'", "´": "'",
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "«": '"', "»": '"', "“": '"', "”": '"', "„": '"',
}


def _plier_caractere(c: str) -> str:
    if c in _REMPLACEMENTS:
        return _REMPLACEMENTS[c]
    if c.isspace() or c in "   ​":
        return " "
    if ord(c) < 128:
        return c.lower()
    base = "".join(x for x in unicodedata.normalize("NFD", c) if not unicodedata.combining(x))
    return base.lower()


def plier_avec_carte(texte: str) -> tuple[str, list[int]]:
    """Texte plié (minuscules, sans accents, apostrophes et tirets unifiés, espaces
    réduits à un seul) et, pour chaque caractère plié, sa position dans l'original."""
    sortie: list[str] = []
    carte: list[int] = []
    espace = True  # avale les espaces de tête
    for i, c in enumerate(texte):
        for p in _plier_caractere(c):
            if p == " ":
                if espace:
                    continue
                espace = True
            else:
                espace = False
            sortie.append(p)
            carte.append(i)
    while sortie and sortie[-1] == " ":
        sortie.pop()
        carte.pop()
    return "".join(sortie), carte


def plier(texte: str) -> str:
    return plier_avec_carte(texte)[0]


def motif(expression: str) -> str:
    """Expression régulière (sur texte plié) de l'expression exacte, bornée par
    des caractères qui ne sont ni lettre ni chiffre : « Sud global » ne prend pas
    « Sud globale » ni « Sud globalisé ». Sans assertions, pour le moteur de polars."""
    return r"(?:^|[^\p{L}\p{N}])" + re.escape(plier(expression)) + r"(?:$|[^\p{L}\p{N}])"


def _motif_python(expression: str) -> re.Pattern:
    return re.compile(r"(?<![^\W_])" + re.escape(plier(expression)) + r"(?![^\W_])")


def position(texte: str, expression: str) -> tuple[int, int] | None:
    """Début et fin de la première occurrence exacte dans le texte d'origine."""
    plie, carte = plier_avec_carte(texte)
    m = _motif_python(expression).search(plie)
    if not m:
        return None
    return carte[m.start()], carte[m.end() - 1] + 1


def contient(texte: str, expression: str) -> bool:
    return bool(_motif_python(expression).search(plier(texte)))


def extrait(texte: str, expression: str, largeur: int = 300) -> str | None:
    """Environ `largeur` caractères autour de la première occurrence, coupés aux
    mots. None si l'expression exacte n'est pas dans le texte."""
    pos = position(texte, expression)
    if pos is None:
        return None
    debut, fin = pos
    marge = max((largeur - (fin - debut)) // 2, 20)
    a, b = max(debut - marge, 0), min(fin + marge, len(texte))
    if a > 0:
        coupe = texte.find(" ", a, debut)
        a = coupe + 1 if coupe != -1 else a
    if b < len(texte):
        coupe = texte.rfind(" ", fin, b)
        b = coupe if coupe != -1 else b
    morceau = re.sub(r"\s+", " ", texte[a:b]).strip()
    return ("… " if a > 0 else "") + morceau + (" …" if b < len(texte) else "")
