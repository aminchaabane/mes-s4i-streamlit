"""Contexte de la requête en cours, renseigné par app.py à chaque exécution.

Les écrans (views.py et pod.py) y lisent l'état partagé, l'utilisateur connecté et
les fonctions de sauvegarde, sans dépendre de variables globales de app.py.
"""
from types import SimpleNamespace

C = SimpleNamespace(mes=None, sap=None, STATE=None, USER=None, ROLE=None,
                    REAL_MODE=False, SAP_CFG={}, USERS={}, DEMO_ACCOUNTS=True,
                    save=None, rerun=None, reset=None, store_path=None, pages=[])
