"""Outils des clients du Sud (Chili, Espagne, Kenya, Nigeria, Mexique, Argentine) : requêtes HTTP mises en cache,
débit poli, téléchargement de PDF et extraction de leur texte, phrase exacte.

Fichier volontairement autonome : il ne dépend ni de `_commun.py`, ni de `_anglo.py`, ni de `_nljpza.py`.
Tout est rangé sous `input/parlements/<code>/` :
  - `cache/<sha256 de l'URL complète>.json` : réponses texte (seules les réponses 200 y entrent) ;
  - `pdf/<sha256 de l'URL>.pdf` et `.json` à côté : le PDF d'une séance et son texte page par page.
Pour rafraîchir une source (l'année en cours bouge), supprimer son dossier ou poser OEIL_PARLEMENTS_FRAIS=1.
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


class SourceIndisponible(RuntimeError):
    """La source n'a pas répondu correctement malgré les reprises (le message porte l'erreur exacte)."""


def dossier(code: str, *sous: str) -> Path:
    d = DONNEES.joinpath(code, *sous)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _frais() -> bool:
    return bool(os.environ.get("OEIL_PARLEMENTS_FRAIS"))


def _requete(code: str, url: str, pause: float, delai: int, essais: int) -> requests.Response:
    """GET poli : `pause` secondes au moins entre deux requêtes réelles vers la source, reprise sur 429 et 5xx."""
    erreur = ""
    for essai in range(essais):
        reste = pause - (time.monotonic() - _dernier.get(code, 0.0))
        if reste > 0:
            time.sleep(reste)
        try:
            r = _session.get(url, timeout=delai)
        except requests.RequestException as e:
            _dernier[code] = time.monotonic()
            erreur = f"{type(e).__name__}: {str(e)[:200]}"
            if essai + 1 < essais:
                time.sleep(min(60, 4 * 2 ** essai))
            continue
        _dernier[code] = time.monotonic()
        if r.status_code == 200:
            return r
        erreur = f"HTTP {r.status_code}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break   # 403, 404... : inutile d'insister (et on ne contourne pas un anti-robot)
        if essai + 1 < essais:
            ra = r.headers.get("Retry-After", "")
            time.sleep(min(120, max(float(ra) if ra.isdigit() else 4 * 2 ** essai, pause)))
    raise SourceIndisponible(f"{code} : {erreur} sur {url}")


def obtenir(code: str, url: str, params: dict | None = None, pause: float = 1.0, delai: int = 120,
            essais: int = ESSAIS, encodage: str | None = None, valide=None, cache: bool = True) -> str:
    """Texte de la réponse à un GET, avec cache disque. `valide(texte)` : si fourni et faux, la réponse n'est pas
    rangée et l'appel échoue (page d'erreur servie en 200). `cache=False` : rien n'est lu ni écrit sur le disque
    (pour les grosses pages dont l'appelant ne garde que la partie utile)."""
    complet = requests.Request("GET", url, params=params).prepare().url
    fichier = dossier(code, "cache") / (hashlib.sha256(complet.encode("utf-8")).hexdigest() + ".json")
    perime = params is not None and fichier.exists() and time.time() - fichier.stat().st_mtime > 20 * 3600   # une recherche est refaite chaque jour, un texte jamais
    if cache and fichier.exists() and not perime and not _frais():
        return json.loads(fichier.read_text(encoding="utf-8"))["texte"]
    r = _requete(code, complet, pause, delai, essais)
    texte = r.content.decode(encodage or "utf-8-sig", errors="replace")
    if valide is not None and not valide(texte):
        raise SourceIndisponible(f"{code} : réponse inattendue sur {complet} : {texte[:200]!r}")
    if not cache:
        return texte
    fichier.write_text(json.dumps({"url": complet, "recu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   "texte": texte}, ensure_ascii=False), encoding="utf-8")
    return texte


def pages_pdf(code: str, url: str, pause: float = 1.5, delai: int = 180, essais: int = 3,
              garder_pdf: bool = True) -> list[str]:
    """Texte d'un PDF en ligne, page par page (PyMuPDF). Le PDF et son texte sont gardés sous `<code>/pdf/`
    (`garder_pdf=False` : seul le texte reste, le PDF est effacé après extraction pour ménager le disque).
    Une liste de pages vides signale un PDF image (numérisé, sans couche texte) : on ne fait pas d'OCR."""
    cle = hashlib.sha256(url.encode("utf-8")).hexdigest()
    d = dossier(code, "pdf")
    extrait_, brut = d / f"{cle}.json", d / f"{cle}.pdf"
    if extrait_.exists() and not _frais():
        return json.loads(extrait_.read_text(encoding="utf-8"))["pages"]
    if not brut.exists() or _frais():
        r = _requete(code, url, pause, delai, essais)
        if not r.content.startswith(b"%PDF"):
            raise SourceIndisponible(f"{code} : pas un PDF sur {url} ({r.headers.get('Content-Type', '')})")
        brut.write_bytes(r.content)
    import pymupdf  # importé ici pour que les clients sans PDF n'en dépendent pas
    try:
        with pymupdf.open(brut) as doc:
            pages = [p.get_text("text") for p in doc]
    except Exception as e:  # PDF abîmé
        raise SourceIndisponible(f"{code} : PDF illisible sur {url} ({type(e).__name__}: {e})")
    extrait_.write_text(json.dumps({"url": url, "pages": pages}, ensure_ascii=False), encoding="utf-8")
    if not garder_pdf:
        brut.unlink(missing_ok=True)
    return pages


def lire_json(code: str, nom: str):
    f = dossier(code) / nom
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def ecrire_json(code: str, nom: str, objet) -> None:
    (dossier(code) / nom).write_text(json.dumps(objet, ensure_ascii=False), encoding="utf-8")


# --- texte -----------------------------------------------------------------

_TIRETS = "‐‑‒–—―\\-"


def nfc(texte: str) -> str:
    return unicodedata.normalize("NFC", texte or "")


def motif(expression: str) -> re.Pattern:
    """Phrase exacte, insensible à la casse, mots entiers, accents respectés. Entre deux mots : des blancs ou un
    trait d'union (y compris une coupure en fin de ligne dans un PDF)."""
    mots = [m for m in re.split(rf"[\s{_TIRETS}]+", nfc(expression).strip()) if m]
    if not mots:
        raise ValueError("expression vide")
    return re.compile(r"(?<!\w)" + rf"[\s{_TIRETS}]+".join(re.escape(m) for m in mots) + r"(?!\w)", re.IGNORECASE)


def plat(texte: str) -> str:
    return re.sub(r"\s+", " ", nfc(texte)).strip()


def extrait(texte_plat: str, m: re.Match, largeur: int = 300) -> str:
    """Environ `largeur` caractères centrés sur l'occurrence `m` trouvée dans `texte_plat`."""
    marge = max(0, (largeur - (m.end() - m.start())) // 2)
    a, b = max(0, m.start() - marge), min(len(texte_plat), m.end() + marge)
    return ("... " if a > 0 else "") + texte_plat[a:b].strip() + (" ..." if b < len(texte_plat) else "")


def annees(debut: int, fin: int) -> list[int]:
    """Années civiles demandées, sans dépasser l'année en cours."""
    return list(range(int(debut), min(int(fin), datetime.now().year) + 1))
