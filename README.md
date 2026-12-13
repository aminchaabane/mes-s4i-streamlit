# MES-S4I · prototype Streamlit

Démonstrateur d'une application MES (Manufacturing Execution System) intégrée à SAP S/4HANA
via Ignition, construit à partir du projet de maîtrise *Développement d'une application pour
l'intégration de SAP S/4HANA avec Ignition dans le contexte de l'industrie 4.0* (ÉTS, 2026).

SAP S/4HANA, la passerelle Ignition et les automates sont **simulés** : l'application tourne
sans aucun système externe.

## Langues
L'application est **bilingue français / anglais**. Le sélecteur FR | EN se trouve sur l'écran
de connexion et en haut de la barre latérale ; le choix est propre à chaque utilisateur et
gardé dans l'adresse (`?lang=en`). Les textes passent par `i18n.py` : `_t()` pour l'interface,
`tv()` pour les valeurs de données (statuts, postes, causes, défauts), qui restent stockées
en français. Pour ajouter un texte, l'écrire en français dans `_t("…")` et ajouter sa
traduction dans le dictionnaire `EN`.

## Écrans
Le menu est groupé en quatre sections, avec une icône par écran. Chaque rôle n'y voit que ses
écrans et arrive sur son écran d'accueil (opérateur → Poste de travail, planificateur → Ordres
de fabrication, superviseur et administrateur → Vue d'ensemble).

| Section | Écran | Contenu |
| --- | --- | --- |
| Pilotage | Vue d'ensemble | Indicateurs de l'usine, OF prioritaires, état des postes et du lien SAP (rafraîchi toutes les 15 s) |
| Pilotage | Ordres de fabrication | Filtres, recherche, tableau cliquable : un clic ouvre le détail de l'OF (priorité, mise en attente, confirmation CO15, lancement, opérations SAP, SFC, confirmations) |
| Pilotage | Lancement | Éclatement d'un OF en unités sérialisées, production simulée |
| Pilotage | Performance TRS | Disponibilité, cartes TRS par poste, journal des événements, Pareto des arrêts |
| Pilotage | Rapports et exports | Production par heure, activité par poste et opérateur, exports CSV (format Excel québécois) |
| Atelier | Poste de travail | Écran opérateur inspiré du POD de SAP Digital Manufacturing (voir plus bas) |
| Atelier | Vue de ligne | Andon : état des postes, appels à prendre en charge, avancement des unités (rafraîchi toutes les 10 s) |
| Qualité | Qualité | Cartes I-MR, Cpk, Pareto, non-conformités cliquables, inspection libre |
| Qualité | Traçabilité | Généalogie unité ↔ composants ↔ lots, recherche aval par lot |
| Système | Intégration SAP | File d'envoi cliquable (détail, renvoi d'un message), rapprochement, envoi immédiat |
| Système | Administration | Comptes, matrice des droits, journal d'audit, réinitialisation |

### Poste de travail (style POD)
- Barre du haut : poste, badge, champ de scan du SFC, heure, **mode kiosque** (gros boutons pour tablette).
- Barre d'actions à gauche : *Démarrer*, *Terminer*, *Démarrage rapide*, *Non-conformité*, *Annuler*.
- Au centre : liste de travail cliquable, activités de l'opération, fiche du SFC avec temps écoulé.
- À droite, onglets : instructions de travail, composants, collecte de données, historique du SFC,
  machine et andon.
- **Annulation pendant 30 s** : une fin d'opération n'est envoyée à SAP qu'après 30 s ; d'ici
  là, *Annuler* la retire sans rien transmettre.
- Au contrôle qualité, *Terminer* ouvre une fenêtre de collecte des mesures.

### Cohérence et retours
- Pastilles d'état colorées, libellés de colonnes en français, dates AAAA-MM-JJ et décimales
  avec virgule, en-tête identique sur chaque écran.
- Notifications (toasts) après chaque action, fenêtres de confirmation pour les actions
  sensibles (mise en attente, confirmation finale, rebut, TECO, réinitialisation), indicateur
  d'attente pendant les appels SAP.
- Barre d'en-tête avec l'environnement (DÉMO ou SAP RÉEL) et un centre d'alertes 🔔.

La barre latérale contient l'état de la synchronisation, la file vers SAP et le simulateur SAP
(CO01, libération, TECO, panne du SAP Gateway).

## Connexion, rôles et données partagées

- **Connexion par rôle** : administrateur, planificateur, superviseur de ligne, opérateur.
  Chaque rôle ne voit que ses écrans ; un opérateur est rattaché à son badge et à ses postes.
  Sans section `[users]` dans les Secrets, des comptes de démonstration sont créés
  (`admin`, `planif`, `superv`, `op1`, `qc`, `emb`, mot de passe = identifiant).
- **État partagé et persistant** : tous les utilisateurs voient les mêmes OF, unités et
  déclarations. L'état est enregistré dans `data/mes_state.pkl` après chaque action
  (`store.py`). Il survit aux rechargements et aux nouvelles sessions, mais pas à un
  redémarrage du serveur Streamlit Cloud. Le mot de passe SAP n'est jamais écrit sur disque.
- **Journal d'état machine** (marche, attente, réglage, arrêt, bloqué) saisi au poste,
  affiché sur la vue de ligne et utilisé pour la disponibilité du jour dans l'écran TRS.
- **Priorités des OF** (urgente, haute, normale, basse), propres au MES : modifiables dans le
  tableau de bord, elles ordonnent la liste de lancement.
- **Administration** : comptes et matrice des droits, journal d'audit, générateur d'empreinte
  de mot de passe, réinitialisation des données.
- Style inspiré de SAP Fiori : bleu SAP, barre latérale marine, cartes blanches.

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
- `auth.py` : comptes, rôles et droits par écran.
- `store.py` : sauvegarde de l'état partagé.
- `app.py` : point d'entrée (état partagé, connexion, navigation, barre latérale).
- `views.py` : écrans de pilotage, qualité et système.
- `pod.py` : poste de travail opérateur (POD).
- `ui.py` : style, pastilles, tableaux, formats et notifications communs.
- `ctx.py` : contexte partagé entre app.py et les écrans.
- `i18n.py` : traductions français / anglais.
