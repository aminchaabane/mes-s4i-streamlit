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
| Poste de travail | Opérateur (badge) : instructions de travail, démarrer/terminer, contrôle qualité avec mesures et codes de défaut, déclaration d'arrêt, appel andon |
| Vue de ligne | Andon : état des postes, appels andon à prendre en charge, avancement de chaque unité |
| Performance TRS | TRS/OEE, Pareto des arrêts (historique + arrêts déclarés), temps réels vs gamme |
| Qualité | Cartes de contrôle I-MR, Cpk, Pareto des défauts, traitement des non-conformités |
| Rapports et exports | Production par heure, activité par poste et opérateur, 8 exports CSV |
| Traçabilité | Généalogie unité ↔ composants ↔ lots, recherche aval par lot |
| Supervision de l'intégration | File d'envoi idempotente (OK/ERREUR/REFUS), rapprochement, confirmations et mouvements SAP |

Un bandeau d'alertes signale les problèmes (synchronisation SAP, envois en erreur, andon,
non-conformités ouvertes, composants manquants). L'écran *Lancement des OF* peut produire d'un
clic toutes les unités d'un OF (mode simulation seulement).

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

## Connexion à un vrai SAP S/4HANA

Par défaut, l'application tourne en mode **simulation**. Pour lire les OF et envoyer les
confirmations à un vrai système, elle utilise le client `sap_odata.py`, qui appelle le service
OData `Z_E1_034_PRODORD_SRV` du rapport (`ProductionOrderSet`, `OperationSet`, `ConfirmationSet`).

1. Copier `.streamlit/secrets.toml.example` et remplir la section `[sap]` :
   - en local : dans `.streamlit/secrets.toml` (ignoré par Git) ;
   - sur Streamlit Community Cloud : *Settings → Secrets* de l'application.
2. Mettre `mode = "reel"`, puis redémarrer l'application.
3. Dans la barre latérale, cliquer sur *Tester la connexion*.

Ce que fait le mode réel :
- lecture des OF et des opérations toutes les 120 s tant que la page est ouverte, et sur le bouton
  *Synchroniser maintenant* ;
- envoi de chaque opération terminée vers `ConfirmationSet` (jeton CSRF et même session HTTP),
  avec les heures réelles converties au fuseau du serveur SAP ;
- HTTP 400 → REFUS (non retenté), toute autre erreur → ERREUR (reprise automatique).

Limites actuelles :
- le service ne propose pas encore les mouvements de stock (`BAPI_GOODSMVT_CREATE`) ; ils ne
  sont pas envoyés ;
- la quantité rebutée n'est pas relue depuis SAP (`OperationSet` n'expose que `Lmnga`) ;
- la gamme utilisée à l'atelier est celle du vélo DXTR1034 (11 opérations) ;
- l'état du MES est gardé en mémoire de session : il repart de zéro à chaque nouvelle session.
  Pour un usage réel, il faudrait une base persistante.
- les OF se créent, se libèrent et se clôturent dans SAP GUI (CO01, CO02).

## Structure
- `mes_core.py` : logique métier (simulateur SAP, MES, file d'envoi, TRS), sans Streamlit.
- `sap_odata.py` : client OData pour un vrai SAP (mode « reel »).
- `app.py` : interface Streamlit.
