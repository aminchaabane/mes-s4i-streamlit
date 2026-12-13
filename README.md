# MES-S4I · prototype Streamlit

Démonstrateur d'une application MES (Manufacturing Execution System) intégrée à SAP S/4HANA
via Ignition, construit à partir du projet de maîtrise *Développement d'une application pour
l'intégration de SAP S/4HANA avec Ignition dans le contexte de l'industrie 4.0* (ÉTS, 2026).

SAP S/4HANA, la passerelle Ignition et les automates sont **simulés** : l'application tourne
sans aucun système externe.

## Écrans
| Écran | Rôle |
| --- | --- |
| Tableau de bord des OF | Planificateur : OF lus dans SAP, statut, avancement, écart atelier/SAP |
| Lancement des OF | Superviseur : éclatement d'un OF en unités sérialisées |
| Poste de travail | Opérateur (badge) : démarrer/terminer, contrôle qualité avec mesures et codes de défaut |
| Vue de ligne | Andon : état des postes, avancement de chaque unité |
| Performance TRS | TRS/OEE, Pareto des arrêts, temps réels vs gamme |
| Traçabilité | Généalogie unité ↔ composants ↔ lots, recherche aval par lot |
| Supervision de l'intégration | File d'envoi idempotente (OK/ERREUR/REFUS), rapprochement, confirmations et mouvements SAP |

La barre latérale contient un simulateur SAP (CO01, libération, TECO, panne du SAP Gateway).

## Lancer en local
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publier sur Streamlit Community Cloud
1. Se connecter sur https://share.streamlit.io avec son compte GitHub.
2. *Create app* → *Deploy a public app from GitHub* → choisir ce dépôt, branche `main`,
   fichier `app.py`.
3. *Deploy*.

## Structure
- `mes_core.py` : logique métier (simulateur SAP, MES, file d'envoi, TRS), sans Streamlit.
- `app.py` : interface Streamlit.
