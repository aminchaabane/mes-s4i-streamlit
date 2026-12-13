"""Traduction français / anglais.

Le code est écrit en français : chaque texte affiché passe par ``_t("texte {0}", valeur)``,
qui renvoie la version anglaise (dictionnaire ``EN``) quand l'utilisateur a choisi
l'anglais. Les valeurs de données (statuts, postes, causes, défauts…) restent en français
dans l'état partagé et sont traduites à l'affichage par ``tv()`` (dictionnaire
``VALUES_EN``). La langue est propre à chaque session (paramètre d'URL ``?lang=en``).
"""
from __future__ import annotations

import functools

LANGS = {"fr": "Français", "en": "English"}


_last = ["fr"]


def lang() -> str:
    """Langue de la session en cours ; hors exécution de script (tests), la dernière vue."""
    try:
        import streamlit as st
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        if get_script_run_ctx() is None:
            return _last[0]
        _last[0] = st.session_state.get("lang", "fr")
        return _last[0]
    except Exception:
        return _last[0]


def _t(text: str, *args) -> str:
    """Texte traduit puis formaté ({0}, {1:%H:%M}…)."""
    if lang() == "en":
        text = EN.get(text, text)
    return text.format(*args) if args else text


def tv(value):
    """Valeur de donnée traduite pour l'affichage (inchangée si inconnue)."""
    if lang() == "en" and isinstance(value, str):
        return VALUES_EN.get(value, value)
    return value


def init_lang() -> None:
    import streamlit as st
    if "lang" not in st.session_state:
        q = st.query_params.get("lang", "fr")
        st.session_state.lang = q if q in LANGS else "fr"


def language_picker(key: str) -> None:
    """Sélecteur FR | EN ; le choix est gardé dans l'URL."""
    import streamlit as st

    def _set():
        st.session_state.lang = st.session_state[key] or st.session_state.lang
        st.query_params["lang"] = st.session_state.lang

    st.session_state[key] = st.session_state.get("lang", "fr")
    st.segmented_control("Langue / Language", list(LANGS), key=key, on_change=_set,
                         format_func=lambda c: c.upper(), label_visibility="collapsed")


def dialog(title: str, **kw):
    """Comme st.dialog, mais le titre est traduit à l'ouverture."""
    def deco(fn):
        @functools.wraps(fn)
        def call(*a, **k):
            import streamlit as st
            return st.dialog(_t(title), **kw)(fn)(*a, **k)
        return call
    return deco


# ---------------------------------------------------------------------------
# Valeurs de données (affichage)
# ---------------------------------------------------------------------------
VALUES_EN = {
    # écrans et sections
    "Pilotage": "Planning", "Atelier": "Shop floor", "Qualité": "Quality", "Système": "System",
    "Vue d'ensemble": "Overview", "Ordres de fabrication": "Production orders",
    "Lancement": "Release to floor", "Performance TRS": "OEE performance",
    "Rapports et exports": "Reports and exports", "Poste de travail": "Workstation",
    "Vue de ligne": "Line view", "Traçabilité": "Traceability",
    "Intégration SAP": "SAP integration", "Administration": "Administration",
    "À propos": "About",
    # rôles
    "Administrateur": "Administrator", "Planificateur": "Planner",
    "Superviseur de ligne": "Line supervisor", "Opérateur": "Operator",
    # états des étapes et unités
    "A faire": "To do", "À faire": "To do", "En cours": "In progress", "Termine": "Done",
    "Terminé": "Done", "Rebut": "Scrap", "Annule": "Cancelled", "Annulé": "Cancelled",
    "Rebuté": "Scrapped", "En file": "Queued", "En attente": "On hold",
    # file d'envoi
    "EN ATTENTE": "PENDING", "ENVOI": "SENDING", "ERREUR": "ERROR", "REFUS": "REJECTED",
    "CONF_OPERATION": "Operation confirmation", "CONF_ORDER": "Order confirmation",
    "GOODS_MVT": "Goods movement",
    # machine
    "Marche": "Running", "Attente": "Idle", "Réglage": "Setup", "Arrêt": "Down",
    "Bloqué": "Blocked",
    # qualité
    "Conforme": "Pass", "Non conforme": "Fail", "Ouverte": "Open", "Clôturée": "Closed",
    "Retouche": "Rework", "Dérogation": "Use as is", "Retour fournisseur": "Return to vendor",
    "Freinage insuffisant": "Insufficient braking", "Dérailleur mal réglé": "Derailleur misadjusted",
    "Rayure sur le cadre": "Scratch on frame", "Jeu dans la direction": "Play in headset",
    "Roue voilée": "Buckled wheel",
    "Couple de serrage des pédales (N·m)": "Pedal tightening torque (N·m)",
    "Distance de freinage à 20 km/h (m)": "Braking distance at 20 km/h (m)",
    # priorités
    "Urgente": "Urgent", "Haute": "High", "Normale": "Normal", "Basse": "Low",
    # andon et arrêts
    "Ouvert": "Open", "Pris en charge": "Acknowledged",
    "Manque de composants": "Missing components", "Problème qualité": "Quality issue",
    "Panne équipement": "Equipment failure", "Besoin d'aide": "Need help", "Sécurité": "Safety",
    "Réglage / changement de série": "Setup / changeover", "Panne outillage": "Tooling failure",
    "Attente contrôle qualité": "Waiting for QC", "Micro-arrêts": "Minor stops",
    "Absence opérateur": "Operator absent",
    # équipes
    "Jour": "Day", "Soir": "Evening", "Nuit": "Night",
    # postes et articles
    "Assemblage": "Assembly", "Contrôle qualité": "Quality inspection", "Emballage": "Packing",
    "Deluxe Touring Bike noir": "Deluxe Touring Bike black",
    "Deluxe Touring Bike rouge": "Deluxe Touring Bike red",
    "Cadre Touring noir": "Touring frame black", "Cadre Touring rouge": "Touring frame red",
    "Roue avant": "Front wheel", "Roue arrière": "Rear wheel", "Selle Touring": "Touring seat",
    "Guidon": "Handlebar", "Dérailleur": "Derailleur", "Freins (paire)": "Brakes (pair)",
    "Pédales (paire)": "Pedals (pair)",
    # divers
    "Tous": "All", "Oui": "Yes", "Non": "No", "Simulation": "Simulation", "MES": "MES",
    "Port des lunettes et des gants obligatoire au poste.":
        "Safety glasses and gloves are mandatory at this station.",
    # instructions de travail
    "Prélever le kit de composants de l'OF": "Pick the order's component kit",
    "Scanner le lot du cadre et des roues": "Scan the frame and wheel batches",
    "Vérifier l'absence de dommage visuel": "Check for visible damage",
    "Insérer la tige de selle (repère minimum)": "Insert the seat post (minimum mark)",
    "Serrer le collier à 6 N·m": "Tighten the clamp to 6 N·m",
    "Monter le guidon, aligner avec la roue avant": "Fit the handlebar, align with the front wheel",
    "Serrer la potence à 8 N·m": "Tighten the stem to 8 N·m",
    "Monter le dérailleur sur la patte": "Mount the derailleur on the hanger",
    "Régler les butées haute et basse": "Set the high and low limit screws",
    "Monter les roues avant et arrière": "Fit the front and rear wheels",
    "Installer et tendre la chaîne": "Install and tension the chain",
    "Monter les étriers": "Mount the calipers",
    "Régler la tension des câbles": "Adjust the cable tension",
    "Vérifier le jeu des leviers": "Check lever travel",
    "Visser la pédale droite (filet normal) et gauche (filet inversé)":
        "Screw in the right pedal (normal thread) and left pedal (reverse thread)",
    "Couple cible 37,5 N·m": "Target torque 37.5 N·m",
    "Mesurer le couple des pédales": "Measure pedal torque",
    "Essai de freinage sur banc à 20 km/h": "Bench braking test at 20 km/h",
    "Inspection visuelle du cadre": "Visual inspection of the frame",
    "Démonter pédales et guidon pour l'emballage": "Remove pedals and handlebar for packing",
    "Protéger le cadre": "Protect the frame",
    "Placer le vélo dans le carton": "Put the bike in the box",
    "Coller l'étiquette avec le numéro de série": "Apply the serial number label",
    "Déposer le carton en zone de stockage": "Drop the box in the storage area",
    "Scanner l'emplacement": "Scan the bin location",
}

# Libellés de colonnes (après renommage par ui.LABELS)
VALUES_EN.update({
    "Action": "Action", "Appel": "Called", "Article": "Material", "Bonnes": "Yield",
    "Caractéristique": "Characteristic", "Cause": "Cause", "Changement": "Change",
    "Clé d'idempotence": "Idempotency key", "Commentaire": "Comment", "Composant": "Component",
    "Confirmé": "Confirmed", "Contrôleur": "Inspector", "Couple (N·m)": "Torque (N·m)",
    "Créé le": "Created", "Durée": "Duration", "Durée (min)": "Duration (min)",
    "Durée std (min)": "Std time (min)", "Début": "Start", "Début prévu": "Planned start",
    "Décision": "Decision", "Défaut": "Defect", "Détail": "Detail", "Détectée le": "Detected",
    "Division": "Plant", "Fin": "End", "Fin prévue": "Planned end", "Finale": "Final",
    "Freinage (m)": "Braking (m)", "Horodatage": "Timestamp", "Lancé le": "Released",
    "Libellé": "Text", "Lot": "Batch", "Lot / série": "Batch / serial", "Mesure": "Value",
    "Mis à jour": "Updated", "Modifié le": "Changed", "Motif": "Reason",
    "Mouvement": "Movement", "Nom": "Name", "N° NC": "NC no.", "OF": "Order",
    "Opération": "Operation", "Poste": "Work center", "Prévu": "Planned", "Qté": "Qty",
    "Qté défauts": "Defect qty", "Quand": "When", "Rang": "Rank", "Reçu le": "Received",
    "Réponse SAP": "SAP response", "Résultat": "Result", "Source": "Source",
    "Statut": "Status", "Statuts système": "System statuses", "Tentatives": "Attempts",
    "Type": "Type", "Utilisateur": "User", "Verdict": "Verdict", "Équipe": "Shift",
    "État": "State", "Date": "Date", "Description": "Description", "Notes": "Notes",
    "Min": "Min", "Max": "Max", "Code": "Code", "Document": "Document",
    "Confirmation": "Confirmation",
    # colonnes construites dans les écrans
    "priorité": "Priority", "écart": "Gap", "avancement": "Progress", "mes": "MES",
    "identifiant": "Login", "mot de passe": "Password", "rôle": "Role", "nom": "Name",
    "écran": "Screen", "Avancement": "Progress", "Écart atelier/SAP": "Shop floor/SAP gap",
    "Écart": "Gap", "Atelier bonnes": "Floor yield", "Atelier rebut": "Floor scrap",
    "SAP bonnes": "SAP yield", "SAP rebut": "SAP scrap", "Étapes": "Steps",
    "Prochaine opération": "Next operation", "Réel moyen (min)": "Actual avg (min)",
    "Durée moyenne (min)": "Avg duration (min)", "Nombre": "Count", "Cumul": "Cumulative",
    "Disponibilité": "Availability", "Performance": "Performance", "TRS": "OEE",
    "unités": "units", "bonnes": "yield", "rebut": "scrap", "heure": "hour",
    "progression": "Progress", "reel": "Actual", "etapes": "Steps", "duree": "Duration",
    "Gamme": "Routing", "SFC": "SFC", "défaut": "Defect", "Lancé": "Released",
    "Consommé": "Consumed", "À consommer": "To consume", "cumul": "Cumulative",
    "nombre": "Count", "variable": "Factor", "value": "Value", "poste": "Work center",
})

# Gamme du DXTR1034 (descriptions SAP déjà en anglais)
for _op in ("Material staging", "Attach seat to frame", "Attach handle bar assembly",
            "Attach derailleur gear assm. to wheel", "Attach front and rear wheels to chain",
            "Attach brakes", "Attach pedals", "Test bike", "Disassemble", "Pack bike",
            "Move to storage"):
    VALUES_EN.setdefault(_op, _op)


# ---------------------------------------------------------------------------
# Textes de l'interface
# ---------------------------------------------------------------------------
EN = dict(VALUES_EN)
EN.update({
    # app.py : connexion, barre latérale, en-tête
    "Clôture technique (TECO)": "Technical completion (TECO)",
    "Clôturer techniquement l'OF **{0}** dans SAP ? Plus aucune déclaration ne sera acceptée.":
        "Technically complete order **{0}** in SAP? No further confirmations will be accepted.",
    "Confirmer": "Confirm", "Annuler": "Cancel",
    "📤 {0} message(s) en file vers SAP": "📤 {0} message(s) queued for SAP",
    "Se déconnecter": "Sign out", "Synchroniser maintenant": "Sync now",
    "SAP RÉEL · {0}": "LIVE SAP · {0}", "DÉMO · SAP simulé": "DEMO · simulated SAP",
    "OF {0} clôturé techniquement dans SAP.": "Order {0} technically completed in SAP.",
    "{0} Synchro {1:%H:%M:%S} ({2})": "{0} Sync {1:%H:%M:%S} ({2})",
    "Déconnexion": "Sign-out", "Mandant {0} · {1}": "Client {0} · {1}",
    "Connexion SAP active": "SAP connection on", "Tester la connexion": "Test connection",
    "**Simulateur SAP S/4HANA**": "**SAP S/4HANA simulator**",
    "SAP Gateway disponible": "SAP Gateway available",
    "Équivaut à un passage de la minuterie de la passerelle (120 s) : reprise des envois, puis lecture des OF par OData.":
        "Same as one tick of the gateway timer (120 s): resend pending messages, then read orders over OData.",
    "Aucune alerte.": "No alerts.", "Initialisation du MES…": "Starting the MES…",
    "Connexion": "Sign in", "Identifiant": "Login", "Mot de passe": "Password",
    "Se connecter": "Sign in",
    "Comptes de démonstration : le mot de passe est le même mot que l'identifiant (ex. planif / planif).":
        "Demo accounts: the password is the same as the login (e.g. planif / planif).",
    " · badge {0}": " · badge {0}",
    "Désactivez pour tester la reprise : les déclarations restent dans la file d'envoi.":
        "Turn off to test recovery: confirmations stay in the outbound queue.",
    "Désactivez pour simuler une panne : les déclarations restent dans la file d'envoi et sont reprises plus tard.":
        "Turn off to simulate an outage: confirmations stay in the outbound queue and are resent later.",
    "Synchronisation avec SAP…": "Syncing with SAP…",
    "CO01 : créer un OF dans SAP": "CO01: create an order in SAP",
    "Quantité (EA)": "Quantity (EA)", "Libérer immédiatement (REL)": "Release immediately (REL)",
    "Créer l'OF": "Create order", "CO02 : libérer / clôturer (TECO)": "CO02: release / complete (TECO)",
    "Libérer": "Release", "Identifiant ou mot de passe incorrect.": "Wrong login or password.",
    "Appel du service OData…": "Calling the OData service…",
    "OF {0} créé dans SAP. Il apparaîtra dans le MES à la prochaine synchronisation.":
        "Order {0} created in SAP. It will appear in the MES at the next sync.",
    "OF {0} libéré dans SAP.": "Order {0} released in SAP.",
    "Bienvenue, {0}.": "Welcome, {0}.",
    # dialogues (views.py)
    "Mettre l'OF en attente": "Put the order on hold",
    "Les unités de l'OF **{0}** disparaîtront des postes jusqu'à la reprise.":
        "Units of order **{0}** will be hidden from workstations until it is resumed.",
    "Mettre en attente": "Put on hold",
    "Confirmation globale de l'OF (CO15)": "Order-level confirmation (CO15)",
    "Confirmation d'en-tête pour l'OF **{0}**, non suivi unité par unité.":
        "Header confirmation for order **{0}**, which is not tracked unit by unit.",
    "Quantité bonne": "Yield quantity",
    "Confirmation finale (l'OF passera au statut CNF)": "Final confirmation (order goes to CNF)",
    "Envoyer à SAP": "Send to SAP",
    "Clôturer la non-conformité": "Close the nonconformance",
    "**{0}** · SFC {1} · {2} – {3}": "**{0}** · SFC {1} · {2} – {3}",
    "Analyse et action corrective": "Analysis and corrective action", "Clôturer": "Close",
    "Réinitialiser les données": "Reset data",
    "Toutes les données de démonstration (OF lancés, déclarations, file d'envoi, journal) seront remplacées pour tous les utilisateurs.":
        "All demo data (released orders, confirmations, outbound queue, log) will be replaced for every user.",
    "Réinitialiser": "Reset",
    "ex. attente de composants": "e.g. waiting for components",
    "OF {0} mis en attente : {1}": "Order {0} put on hold: {1}",
    "OF {0} en attente.": "Order {0} on hold.",
    "Une confirmation finale ne peut être annulée que dans SAP (CO13).":
        "A final confirmation can only be reversed in SAP (CO13).",
    "Confirmation globale OF {0} : {1}": "Order-level confirmation {0}: {1}",
    "{0} clôturée : {1}": "{0} closed: {1}", "{0} clôturée ({1}).": "{0} closed ({1}).",
    "Réinitialisation des données": "Data reset", "Données réinitialisées.": "Data reset.",
    # vue d'ensemble
    "Vue d'ensemble de l'usine": "Plant overview",
    "État en direct des OF, des postes et de la qualité · mise à jour toutes les 15 s":
        "Live status of orders, workstations and quality · refreshed every 15 s",
    "OF en cours": "Orders in progress", "OF libérés à lancer": "Released orders to start",
    "OF en attente": "Orders on hold", "Taux d'échec qualité": "Quality failure rate",
    "Postes en marche": "Workstations running",
    "**OF prioritaires** · triés par priorité puis par date de début":
        "**Priority orders** · sorted by priority, then start date",
    "**Postes de travail** · état machine": "**Workstations** · machine state",
    "Dernière synchronisation": "Last sync", "Envois en attente": "Pending messages",
    "Tester le lien SAP": "Test SAP link", "Test du service OData…": "Testing the OData service…",
    "SAP réel": "Live SAP",
    # ordres de fabrication
    "Copie locale des OF lus dans SAP (service OData Z_E1_034_PRODORD_SRV). Cliquez sur une ligne pour ouvrir le détail.":
        "Local copy of the orders read from SAP (OData service Z_E1_034_PRODORD_SRV). Click a row to open its details.",
    "Début à partir du": "Start from", "Début jusqu'au": "Start until",
    "Rechercher": "Search", "OF ou article": "Order or material",
    "Tous les postes": "All work centers",
    "⬇ Lire dans SAP": "⬇ Read from SAP", "Lecture des OF par OData…": "Reading orders over OData…",
    "Aucun OF synchronisé. Cliquez sur « Lire dans SAP ».":
        "No orders synced yet. Click “Read from SAP”.",
    "Sélectionnez un OF pour voir ses opérations, ses unités et les actions.":
        "Select an order to see its operations, units and actions.",
    "op. {0} · bonnes {1} · rebut {2}": "op. {0} · yield {1} · scrap {2}",
    "Aucun OF synchronisé depuis SAP.": "No orders synced from SAP.",
    " · en attente : {0}": " · on hold: {0}",
    "Priorité de l'OF {0} : {1}": "Order {0} priority: {1}",
    "Priorité de l'OF {0} : {1}.": "Order {0} priority: {1}.",
    "▶ Reprendre": "▶ Resume", "⏸ Mettre en attente": "⏸ Put on hold",
    "Pour un OF non suivi unité par unité dans le MES.":
        "For an order that is not tracked unit by unit in the MES.",
    "{0} – {1} · {2} EA · du {3} au {4}": "{0} – {1} · {2} EA · from {3} to {4}",
    "Priorité": "Priority", "⬆ Confirmer (CO15)": "⬆ Confirm (CO15)", "🚀 Lancer": "🚀 Release",
    "Opérations SAP": "SAP operations", "Unités (SFC)": "Units (SFC)",
    "Confirmations": "Confirmations",
    "mvt {0} · {1} × {2} · lot {3}": "mvt {0} · {1} × {2} · batch {3}",
    "Lancement de l'OF {0}": "Order {0} released to floor",
    "OF {0} lancé : {1} unité(s) créée(s).": "Order {0} released: {1} unit(s) created.",
    "OF non lancé dans le MES.": "Order not released in the MES.",
    "OF · bonnes {0}": "Order · yield {0}",
    "Reprise de l'OF {0}": "Order {0} resumed", "OF {0} repris.": "Order {0} resumed.",
    "Confirmation op.": "Operation conf.", "Confirmation OF": "Order conf.",
    "Mouvement de stock": "Goods movement", " · finale": " · final",
    "Début prévu {0} · statut SAP {1}": "Planned start {0} · SAP status {1}",
    " Synchronisez pour voir les quantités SAP.": " Sync to see SAP quantities.",
    # lancement
    "Lancement et séquencement": "Release and sequencing",
    "Un OF de quantité N devient N unités sérialisées (SFC), lancées dans l'ordre de priorité.":
        "An order of quantity N becomes N serialized units (SFC), released in priority order.",
    "**OF libérés à lancer ({0})**": "**Released orders to start ({0})**",
    "Aucun OF libéré en attente. Créez-en un dans le simulateur SAP puis synchronisez.":
        "No released orders waiting. Create one in the SAP simulator, then sync.",
    "{0} **OF {1}** · {2} · {3} EA": "{0} **Order {1}** · {2} · {3} EA",
    "Lancer": "Release", "Non libérés dans SAP (CRTD) : ": "Not released in SAP (CRTD): ",
    "**Simuler la production**": "**Simulate production**",
    "Désactivé en mode SAP réel : la simulation enverrait des confirmations à SAP.":
        "Disabled with live SAP: the simulation would post confirmations to SAP.",
    "▶▶ Produire toutes les unités restantes": "▶▶ Produce all remaining units",
    "Lancez un OF pour pouvoir simuler sa production.": "Release an order to simulate its production.",
    "Production simulée et envoi à SAP…": "Simulating production and posting to SAP…",
    "Nomenclature et gamme du DXTR1034": "DXTR1034 bill of materials and routing",
    # vue de ligne
    "Vue de ligne (andon)": "Line view (andon)",
    "Écran mural · mise à jour toutes les 10 s": "Wall display · refreshed every 10 s",
    "**{0}** · {1} · {2} · depuis {3} min": "**{0}** · {1} · {2} · for {3} min",
    "Prendre en charge": "Acknowledge",
    "Andon n° {0} pris en charge": "Andon no. {0} acknowledged",
    "Appel andon pris en charge.": "Andon call acknowledged.",
    "**{0}** · {1} &nbsp;": "**{0}** · {1} &nbsp;",
    "✔ terminé · ● en cours · ✖ rebut · – annulé": "✔ done · ● in progress · ✖ scrap · – cancelled",
    # TRS
    "Performance : TRS (OEE)": "Performance: OEE",
    "Disponibilité du jour d'après le journal d'état machine ; historique simulé de 14 jours (2 équipes de 450 min).":
        "Today's availability from the machine state log; 14-day simulated history (2 shifts of 450 min).",
    "Postes": "Work centers", "Équipes": "Shifts",
    "Journal des événements machine (50 derniers)": "Machine event log (last 50)",
    "Aucune donnée pour cette sélection.": "No data for this selection.",
    "TRS quotidien par poste": "Daily OEE by work center", "TRS (14 jours)": "OEE (14 days)",
    "États des postes aujourd'hui": "Work center states today",
    "Pareto des arrêts": "Downtime Pareto", "Facteurs du TRS par poste": "OEE factors by work center",
    "Chronologie des opérations": "Operation timeline",
    # qualité
    "Cartes de contrôle, défauts, non-conformités et inspections.":
        "Control charts, defects, nonconformances and inspections.",
    "SFC contrôlés": "SFCs inspected", "Taux de conformité": "Pass rate",
    "NC ouvertes": "Open NCs", "Cpk couple pédales": "Pedal torque Cpk",
    "Cpk ≥ 1,33 : procédé capable": "Cpk ≥ 1.33: capable process",
    "Cartes de contrôle": "Control charts", "Pareto des défauts": "Defect Pareto",
    "Non-conformités": "Nonconformances", "Inspection libre": "Ad hoc inspection",
    "Cartes des valeurs individuelles (I-MR) · historique simulé + contrôles de la session. Rouge : hors limites.":
        "Individuals charts (I-MR) · simulated history + this session's inspections. Red: out of limits.",
    "Inspections": "Inspections", "Conformes": "Passed", "Non conformes": "Failed",
    "{0} : 8 points consécutifs du même côté de la moyenne, dérive probable.":
        "{0}: 8 consecutive points on the same side of the mean, likely drift.",
    "Aucun défaut enregistré.": "No defects recorded.",
    "Aucune non-conformité. Signalez-en une depuis le poste de travail.":
        "No nonconformances. Report one from the workstation.",
    "Sélectionnez une NC pour la clôturer.": "Select an NC to close it.",
    "Clôturer {0}": "Close {0}", "{0} clôturée · {1} · {2}": "{0} closed · {1} · {2}",
    "**Nouvelle inspection**": "**New inspection**", "Quantité défectueuse": "Defective quantity",
    "ex. Diamètre du tube (mm)": "e.g. Tube diameter (mm)",
    "Le résultat est calculé à partir des limites min/max et de la quantité défectueuse.":
        "The result is computed from the min/max limits and the defective quantity.",
    "Enregistrer l'inspection": "Save inspection",
    "Choisissez un OF et une caractéristique.": "Choose an order and a characteristic.",
    "Inspection enregistrée : {0}.": "Inspection saved: {0}.",
    "Taux de non-conformité au contrôle": "Inspection failure rate",
    # traçabilité
    "Traçabilité et généalogie": "Traceability and genealogy",
    "Historique complet d'un SFC et recherche aval par lot de composant.":
        "Full history of an SFC and where-used search by component batch.",
    "Aucun SFC lancé.": "No SFCs released.", "Par SFC": "By SFC",
    "Par lot de composant": "By component batch",
    "{0} SFC contiennent le lot {1}.": "{0} SFC(s) contain batch {1}.",
    "Sélectionnez un SFC.": "Select an SFC.", "SFC : ": "SFC: ",
    "**Composants et lots consommés**": "**Consumed components and batches**",
    "**Contrôle qualité**": "**Quality inspection**", " · en attente MES": " · pending in MES",
    "Aucune étape terminée.": "No completed steps.",
    # rapports
    "Production, activité et exports CSV (UTF-8, Excel).":
        "Production, activity and CSV exports (UTF-8, Excel).",
    "Sorties de ligne par heure": "Line output per hour",
    # intégration
    "« Stocker puis transmettre » : chaque déclaration est terminée dans le MES, envoyée à SAP après {0} s (délai d'annulation), avec une clé d'idempotence. HTTP 400 = REFUS, autre erreur = ERREUR reprise automatiquement.":
        "“Store and forward”: each confirmation is completed in the MES, sent to SAP after {0} s (undo window) with an idempotency key. HTTP 400 = REJECTED, any other error = ERROR, retried automatically.",
    "Reprendre les envois en erreur": "Retry failed messages", "Envoyer maintenant": "Send now",
    "Envoie aussi les messages encore dans le délai d'annulation.":
        "Also sends messages still inside the undo window.",
    "États affichés": "States shown", "{0} message(s) repris.": "{0} message(s) retried.",
    "Confirmations reçues par SAP ({0})": "Confirmations received by SAP ({0})",
    "Mouvements de stock reçus par SAP ({0})": "Goods movements received by SAP ({0})",
    "Envoi à SAP…": "Sending to SAP…", "**Message {0}** {1}": "**Message {0}** {1}",
    "Renvoyer ce message": "Resend this message", "Résultat : {0} · {1}": "Result: {0} · {1}",
    "Écart nul sur toutes les opérations synchronisées.": "No gap on any synced operation.",
    "{0} opération(s) en écart : envois en attente ou synchronisation à faire.":
        "{0} operation(s) with a gap: messages pending or sync needed.",
    "Doit être 0 après synchronisation": "Should be 0 after sync",
    "Synchronisation manuelle": "Manual sync",
    "Journal des changements détectés dans SAP ({0})": "Changes detected in SAP ({0})",
    "Simulateur SAP disponible.": "SAP simulator available.",
    "Simulateur SAP coupé.": "SAP simulator off.",
    # administration
    "Comptes, droits, journal d'audit et données.": "Accounts, permissions, audit log and data.",
    "Comptes de démonstration actifs. Ajoutez une section [users] dans les Secrets pour de vrais comptes (voir README).":
        "Demo accounts in use. Add a [users] section to the Secrets for real accounts (see README).",
    "Comptes et droits": "Accounts and permissions", "Journal d'audit": "Audit log",
    "Données": "Data", "**Matrice des droits**": "**Permission matrix**",
    "Réinitialiser la démonstration": "Reset the demo",
    "Générer l'empreinte d'un mot de passe": "Generate a password hash",
    "État partagé : {0} ({1:.0f} Ko). Commun à tous les utilisateurs ; il survit aux rechargements mais pas à un redémarrage du serveur.":
        "Shared state: {0} ({1:.0f} KB). Common to all users; it survives reloads but not a server restart.",
    "État non encore enregistré.": "State not saved yet.",
    # à propos
    "MES-S4I · démonstrateur MES intégré SAP S/4HANA – Ignition":
        "MES-S4I · MES demonstrator integrated with SAP S/4HANA – Ignition",
    # poste de travail (pod.py)
    "Collecte de données : contrôle qualité": "Data collection: quality inspection",
    "Signaler une non-conformité": "Report a nonconformance",
    "**SFC {0}** · opération {1} · {2}": "**SFC {0}** · operation {1} · {2}",
    "{0} · 30 à 45": "{0} · 30 to 45", "{0} · max 6": "{0} · max 6",
    "Inspection visuelle": "Visual inspection", "Code de défaut": "Defect code",
    "Valider le contrôle": "Submit inspection", "**SFC {0}** · opération {1}": "**SFC {0}** · operation {1}",
    "L'unité sort de la ligne : ses opérations restantes sont annulées et SAP reçoit une quantité rebutée.":
        "The unit leaves the line: its remaining operations are cancelled and SAP receives a scrap quantity.",
    "Confirmer le rebut": "Confirm scrap", "Scanner un SFC": "Scan an SFC",
    "<p class='kv'>Heure</p><p class='kv-v'>{0:%H:%M:%S}</p>": "<p class='kv'>Time</p><p class='kv-v'>{0:%H:%M:%S}</p>",
    "Mode kiosque": "Kiosk mode",
    "Mesure hors spécification : l'unité sera déclarée non conforme.":
        "Measurement out of spec: the unit will be failed.",
    "Contrôle {0} : {1}": "Inspection {0}: {1}", "NC {0} sur {1} (op. {2})": "NC {0} on {1} (op. {2})",
    "Non-conformité enregistrée pour {0}. {1}": "Nonconformance recorded for {0}. {1}",
    "Badge": "Badge", "Badge opérateur": "Operator badge",
    "ex. 1000143-02 puis Entrée": "e.g. 1000143-02 then Enter",
    "Plein écran pour tablette : masque le menu.": "Full screen for tablets: hides the menu.",
    "Badge inconnu. Utilisez un badge de 1001 à 1004.": "Unknown badge. Use a badge from 1001 to 1004.",
    "{0} n'est pas habilité au poste {1}.": "{0} is not qualified for work center {1}.",
    "▶  Démarrer": "▶  Start", "⚑  Terminer": "⚑  Complete", "⏩  Démarrage rapide": "⏩  Quick complete",
    "⚠  Non-conformité": "⚠  Nonconformance", "Démo : 1001 à 1004": "Demo: 1001 to 1004",
    "SFC {0} absent de la liste de travail de ce poste.": "SFC {0} is not in this work center's work list.",
    "**Liste de travail ({0})**": "**Work list ({0})**",
    "{0} · opération {1} démarrée.": "{0} · operation {1} started.",
    "Démarre et termine l'opération en une action.": "Starts and completes the operation in one step.",
    "↶  Annuler ({0} s)": "↶  Undo ({0} s)",
    "Instructions": "Instructions", "Composants": "Components", "Collecte de données": "Data collection",
    "Historique SFC": "SFC history", "Machine et andon": "Machine and andon",
    "Les composants sont consommés et leurs lots rattachés au SFC à la fin de l'opération 0010 (Material staging).":
        "Components are consumed and their batches linked to the SFC when operation 0010 (Material staging) completes.",
    "Nouvel état machine": "New machine state", "Enregistrer l'état": "Save state",
    "Appel andon": "Andon call", "🚨 Appeler": "🚨 Call",
    "Unité conforme. ": "Unit passed. ", "Unité non conforme : sortie de la ligne. ": "Unit failed: removed from the line. ",
    "Aucune unité disponible. Une unité n'apparaît que lorsque toutes ses opérations précédentes sont terminées.":
        "No units available. A unit only appears once all its previous operations are done.",
    "**Activités de l'opération · {0}**": "**Operation activities · {0}**",
    "Quantité SFC": "SFC quantity",
    "{0} · opération {1} terminée. {2}": "{0} · operation {1} completed. {2}",
    "{0} · opération {1} faite. {2}": "{0} · operation {1} done. {2}",
    "Machine<br>": "Machine<br>",
    "**Instruction de travail {0}** · {1}": "**Work instruction {0}** · {1}",
    "Cette opération exige une collecte : couple de serrage, essai de freinage, inspection visuelle.":
        "This operation requires data collection: tightening torque, braking test, visual inspection.",
    "Ouvrir la collecte de données": "Open data collection",
    "Aucune collecte de données requise pour cette opération.": "No data collection required for this operation.",
    "ex. changement d'outil": "e.g. tool change",
    "État {0} : {1}": "State {0}: {1}", "État du poste {0} : {1}.": "Work center {0} state: {1}.",
    "**Déclarer un arrêt**": "**Report downtime**", "Commentaire": "Comment",
    "Enregistrer l'arrêt": "Save downtime", "Andon {0} : {1}": "Andon {0}: {1}",
    "Appel andon envoyé : {0}.": "Andon call sent: {0}.",
    "Démarrez d'abord l'opération.": "Start the operation first.",
    "Arrêt de {0} min enregistré ({1}).": "{0} min of downtime recorded ({1}).",
    "Aucune donnée.": "No data.",
    "TRS dernier jour · {0}": "OEE last day · {0}",
    "Temps écoulé {0:.1f} / {1:.0f} min standard": "Elapsed {0:.1f} / {1:.0f} min standard",
    " · dépassement": " · overrun", "Cible 85 %": "Target 85%",
    "🚨 Appels andon ouverts": "🚨 Open andon calls", "Avancement des SFC": "SFC progress",
    "Historique": "History",
    "Temps réels et temps standard (SFC produits dans le MES)":
        "Actual vs standard times (SFCs produced in the MES)",
    "Activité par poste et par opérateur": "Activity by work center and operator",
    "Exports CSV": "CSV exports", "Rapprochement atelier / SAP": "Shop floor / SAP reconciliation",
    "zone de l'opération {0} en bleu": "operation {0} area in blue",
    "**SAP S/4HANA**": "**SAP S/4HANA**",
    # messages métier (mes_core.py, sap_odata.py)
    "Confirmation {0} créée": "Confirmation {0} created",
    "Document article {0} créé": "Material document {0} created",
    "{0} transmis, {1} en erreur (seront repris), {2} refusé(s)":
        "{0} sent, {1} failed (will be retried), {2} rejected",
    "{0} unité(s) terminée(s), {1} rebutée(s). {2}": "{0} unit(s) completed, {1} scrapped. {2}",
    "Démarrage de l'opération {0} annulé pour {1}.": "Start of operation {0} undone for {1}.",
    "Fin de l'opération {0} annulée pour {1} : rien n'a été envoyé à SAP.":
        "Completion of operation {0} undone for {1}: nothing was sent to SAP.",
    "Déjà enregistrée (clé d'idempotence)": "Already recorded (idempotency key)",
    "Confirmation d'OF {0} créée": "Order confirmation {0} created",
    "Déjà enregistré (clé d'idempotence)": "Already recorded (idempotency key)",
    "OF suivi unité par unité dans le MES : les confirmations partent déjà opération par opération.":
        "This order is tracked unit by unit in the MES: confirmations are already sent per operation.",
    "En file d'envoi": "Queued for sending",
    "Envoi à SAP dans {0} s (annulable d'ici là).": "Sending to SAP in {0} s (can be undone until then).",
    "Aucun envoi": "Nothing to send", "{0} message(s) transmis à SAP": "{0} message(s) sent to SAP",
    "Aucune unité en cours pour cet OF.": "No units in progress for this order.",
    "Rien à annuler : l'opération n'est pas en cours.": "Nothing to undo: the operation is not in progress.",
    "Annulation impossible pour cette opération.": "This operation cannot be undone.",
    "Déjà transmis à SAP : l'annulation doit se faire dans SAP (annulation de confirmation, CO13).":
        "Already sent to SAP: reverse it in SAP (confirmation cancellation, CO13).",
    "L'opération suivante a déjà commencé : annulation impossible.":
        "The next operation has already started: cannot undo.",
    "SAP Gateway injoignable (délai dépassé)": "SAP Gateway unreachable (timeout)",
    "OF {0} inexistant": "Order {0} does not exist",
    "OF {0} au statut {1} : confirmation impossible": "Order {0} has status {1}: cannot confirm",
    "Quantité {0} > quantité prévue {1} (op. {2})": "Quantity {0} > planned quantity {1} (op. {2})",
    "Quantité {0} > quantité prévue {1}": "Quantity {0} > planned quantity {1}",
    "Synchronisation impossible : {0}": "Sync failed: {0}",
    "Connexion réussie : métadonnées du service lues.": "Connected: service metadata read.",
    "HTTP 401 : identifiants refusés.": "HTTP 401: credentials rejected.",
    "Mouvements de stock non exposés par Z_E1_034_PRODORD_SRV (entité GoodsMovementSet à ajouter dans SEGW)":
        "Goods movements are not exposed by Z_E1_034_PRODORD_SRV (add a GoodsMovementSet entity in SEGW)",
    "Créez l'OF dans SAP (CO01).": "Create the order in SAP (CO01).",
    "Libérez l'OF dans SAP (CO02).": "Release the order in SAP (CO02).",
    "Faites le TECO dans SAP (CO02).": "Do the TECO in SAP (CO02).",
    "Connexion à SAP coupée depuis l'écran": "SAP connection turned off from the screen",
    "Échec : {0} ({1})": "Failed: {0} ({1})", "SAP injoignable : {0}": "SAP unreachable: {0}",
    "Jeton CSRF non reçu (HTTP {0})": "No CSRF token received (HTTP {0})",
    # alertes
    "Synchronisation SAP en échec : {0}": "SAP sync failed: {0}",
    "jamais exécutée": "never run",
    "Aucune synchronisation SAP depuis plus de 5 minutes.": "No SAP sync for more than 5 minutes.",
    "{0} message(s) en ERREUR dans la file d'envoi vers SAP.": "{0} message(s) in ERROR in the SAP outbound queue.",
    "{0} message(s) refusé(s) par SAP à analyser.": "{0} message(s) rejected by SAP need review.",
    "Andon au poste {0} : {1} ({2}, {3:%H:%M})": "Andon at {0}: {1} ({2}, {3:%H:%M})",
    "{0} non-conformité(s) ouverte(s) en attente de décision.": "{0} open nonconformance(s) awaiting a decision.",
    "Composants manquants (MSPT) dans SAP pour l'OF {0}.": "Missing components (MSPT) in SAP for order {0}.",
})

EN["\nDémonstrateur de l'application MES proposée à partir du projet de maîtrise *Développement d'une\napplication pour l'intégration de SAP S/4HANA avec Ignition dans le contexte de l'industrie 4.0*\n(ÉTS, 2026).\n\n**Fidèle au rapport** : gamme de 11 opérations du vélo DXTR1034, postes ASSY1000, INSP1000,\nPACK1000, SFC sérialisés, ordre de gamme imposé, rebut au contrôle qualité, séparation état\nmétier / état de transmission, refus HTTP 400 non retentés, service OData Z_E1_034_PRODORD_SRV.\n\n**Ajouts de la proposition MES** : poste opérateur de type POD, clé d'idempotence et délai\nd'annulation, mouvements de stock, généalogie par lot, rôles, journal machine, priorités et\nmise en attente des OF, cartes MSP et Cpk, non-conformités, andon, TRS, alertes, exports.\n\n**Scénarios à essayer**\n1. *Simulateur SAP* (barre latérale) : créer un OF, puis *Ordres de fabrication* → *Lire dans\n   SAP*, sélectionner l'OF et le lancer.\n2. *Poste de travail* : sélectionner un SFC, *Démarrer*, *Terminer*, puis *Annuler* dans les 30 s.\n3. Couper SAP dans la barre latérale, terminer une opération : le message passe en ERREUR, puis\n   repart seul au retour de SAP.\n4. Au poste Contrôle qualité, la fin d'opération ouvre la collecte de données.\n5. *Lancement* → *Produire toutes les unités restantes*, puis *Qualité* et *Rapports*.\n"] = """
Demonstrator of the MES application proposed from the master's project *Développement d'une
application pour l'intégration de SAP S/4HANA avec Ignition dans le contexte de l'industrie 4.0*
(ÉTS, 2026).

**True to the report**: 11-operation routing of the DXTR1034 bike, work centers ASSY1000,
INSP1000, PACK1000, serialized SFCs, enforced routing sequence, scrap at quality inspection,
business state kept apart from transmission state, HTTP 400 rejections not retried, OData
service Z_E1_034_PRODORD_SRV.

**Added by the MES proposal**: POD-style operator station, idempotency key and undo window,
goods movements, batch genealogy, roles, machine log, order priorities and holds, SPC charts and
Cpk, nonconformances, andon, OEE, alerts, exports.

**Scenarios to try**
1. *SAP simulator* (sidebar): create an order, then *Production orders* → *Read from SAP*,
   select the order and release it.
2. *Workstation*: select an SFC, *Start*, *Complete*, then *Undo* within 30 s.
3. Turn SAP off in the sidebar and complete an operation: the message goes to ERROR, then
   is resent automatically when SAP is back.
4. At the Quality inspection work center, completing the operation opens data collection.
5. *Release to floor* → *Produce all remaining units*, then *Quality* and *Reports*.
"""
