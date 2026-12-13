"""Connexion et rôles.

Les comptes viennent de la section ``[users]`` des Secrets Streamlit ::

    [users.amin]
    name = "Amin Chaabane"
    role = "admin"                 # admin | planificateur | superviseur | operateur
    password_sha256 = "<sha256 du mot de passe>"
    badge = "1001"                 # facultatif : badge opérateur

Sans section ``[users]``, des comptes de démonstration sont créés (mot de passe
identique à l'identifiant), comme le mode « mock » de NovaMES.
"""
from __future__ import annotations

import hashlib
import hmac

ROLES = {
    "admin": "Administrateur",
    "planificateur": "Planificateur",
    "superviseur": "Superviseur de ligne",
    "operateur": "Opérateur",
}

# Écrans accessibles par rôle
ACCESS = {
    "admin": "*",
    "planificateur": ["Vue d'ensemble", "Ordres de fabrication", "Lancement", "Performance TRS",
                      "Rapports et exports", "Qualité", "Traçabilité", "Intégration SAP",
                      "À propos"],
    "superviseur": ["Vue d'ensemble", "Ordres de fabrication", "Lancement", "Performance TRS",
                    "Rapports et exports", "Poste de travail", "Vue de ligne", "Qualité",
                    "Traçabilité", "Intégration SAP", "À propos"],
    "operateur": ["Poste de travail", "Vue de ligne", "Vue d'ensemble", "Traçabilité",
                  "À propos"],
}

# Écran d'accueil par rôle
HOME = {
    "admin": "Vue d'ensemble",
    "planificateur": "Ordres de fabrication",
    "superviseur": "Vue d'ensemble",
    "operateur": "Poste de travail",
}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


DEMO_USERS = {
    "admin": {"name": "Administrateur MES", "role": "admin", "badge": None},
    "planif": {"name": "P. Lavoie (planification)", "role": "planificateur", "badge": None},
    "superv": {"name": "J. Côté (supervision)", "role": "superviseur", "badge": None},
    "op1": {"name": "A. Tremblay", "role": "operateur", "badge": "1001"},
    "qc": {"name": "S. Roy", "role": "operateur", "badge": "1003"},
    "emb": {"name": "K. Benali", "role": "operateur", "badge": "1004"},
}
for _u, _d in DEMO_USERS.items():
    _d["password_sha256"] = sha256(_u)


def load_users(secrets_users: dict | None) -> tuple[dict, bool]:
    """Retourne (comptes, mode_demo)."""
    if secrets_users:
        users = {}
        for login, d in secrets_users.items():
            d = dict(d)
            if d.get("role") not in ROLES or not d.get("password_sha256"):
                continue
            users[login.lower()] = {"name": d.get("name", login), "role": d["role"],
                                    "badge": d.get("badge"),
                                    "password_sha256": d["password_sha256"].lower()}
        if users:
            return users, False
    return DEMO_USERS, True


def check(users: dict, login: str, password: str) -> dict | None:
    u = users.get((login or "").strip().lower())
    if u and hmac.compare_digest(u["password_sha256"], sha256(password or "")):
        return {"login": login.strip().lower(), **{k: v for k, v in u.items()
                                                    if k != "password_sha256"}}
    return None


def allowed_pages(role: str, pages: list[str]) -> list[str]:
    acc = ACCESS.get(role, [])
    return list(pages) if acc == "*" else [p for p in pages if p in acc]
