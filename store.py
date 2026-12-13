"""Persistance de l'état du MES : un seul état partagé par toutes les sessions,
sauvegardé sur disque après chaque interaction.

Le prototype sérialise l'objet ``Mes`` (pickle) dans ``data/mes_state.pkl``.
Sur Streamlit Community Cloud, ce fichier survit aux sessions et aux
rechargements de page, mais pas à un redémarrage du conteneur ; une base
PostgreSQL ou SQL Server prendrait le relais en production.
"""
from __future__ import annotations

import os
import pickle
import tempfile
import threading
from pathlib import Path

DEFAULT_PATH = Path(os.environ.get("MES_STATE_PATH", Path(__file__).parent / "data" / "mes_state.pkl"))
VERSION = 5  # à incrémenter quand la structure de l'état change


class Store:
    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = Path(path)
        self.lock = threading.RLock()

    def load(self) -> dict | None:
        try:
            with self.lock, open(self.path, "rb") as f:
                state = pickle.load(f)
            return state if state.get("version") == VERSION else None
        except (FileNotFoundError, EOFError, pickle.UnpicklingError, AttributeError,
                ModuleNotFoundError, TypeError):
            return None

    def save(self, state: dict) -> None:
        state["version"] = VERSION
        try:
            data = pickle.dumps(state)
        except (pickle.PicklingError, TypeError, AttributeError) as exc:
            # Ne jamais bloquer l'application : l'état reste en mémoire
            print(f"[store] sauvegarde ignorée : {exc}")
            return
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, self.path)  # écriture atomique
