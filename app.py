"""MES-S4I : prototype d'application MES intégrée SAP S/4HANA – Ignition.

Point d'entrée Streamlit : état partagé, connexion, navigation groupée par rôle,
barre latérale (SAP, synchronisation) et barre d'en-tête. Les écrans sont dans
views.py (pilotage, qualité, système) et pod.py (poste opérateur de type POD).
"""
import hashlib
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import auth
import mes_core as core
import pod
import ui
import views
import i18n
from ctx import C
from i18n import _t, dialog, tv
from sap_odata import SapODataClient
from store import Store

st.set_page_config(page_title="MES-S4I", page_icon="🏭", layout="wide")
ui.inject_css()
i18n.init_lang()


# ---------------------------------------------------------------------------
# État partagé
# ---------------------------------------------------------------------------
def sap_config() -> dict:
    """Section [sap] des Secrets Streamlit (.streamlit/secrets.toml ou Streamlit Cloud)."""
    try:
        return dict(st.secrets.get("sap", {}))
    except Exception:  # aucun fichier de secrets
        return {}


SAP_CFG = sap_config()
REAL_MODE = SAP_CFG.get("mode", "simulation").lower() in ("reel", "réel", "real")
MODE = "reel" if REAL_MODE else "simulation"


def build_real() -> core.Mes:
    client = SapODataClient(
        base_url=SAP_CFG["base_url"], user=SAP_CFG["user"], password=SAP_CFG["password"],
        sap_client=str(SAP_CFG.get("client", "110")),
        sap_timezone=SAP_CFG.get("timezone", "America/Los_Angeles"),
        plant=SAP_CFG.get("plant") or None,
        verify_tls=bool(SAP_CFG.get("verify_tls", True)),
        timeout=int(SAP_CFG.get("timeout", 30)),
    )
    mes = core.Mes(sap=client)
    mes.sync()
    return mes


def fresh_state() -> dict:
    history, downtimes = core.simulate_history()
    mes = build_real() if REAL_MODE else core.build_demo()
    if REAL_MODE:
        core.seed_machine_events(mes)
    return {"mode": MODE, "mes": mes, "history": history, "downtimes": downtimes,
            "qc_history": core.simulate_inspections()}


def code_version() -> str:
    """Empreinte du code métier : un nouveau déploiement crée un nouvel état partagé.

    Streamlit recharge les modules modifiés sans vider st.cache_resource ; l'ancien état
    contiendrait alors des objets de classes périmées, impossibles à sérialiser."""
    h = hashlib.sha256()
    for name in ("mes_core.py", "sap_odata.py", "store.py"):
        h.update((Path(__file__).parent / name).read_bytes())
    return h.hexdigest()[:12]


@st.cache_resource
def shared(version: str) -> dict:
    """État unique partagé par toutes les sessions, rechargé depuis le disque."""
    store = Store()
    state = store.load()
    if not state or state.get("mode") != MODE or state.get("code") != version:
        with st.spinner(_t("Initialisation du MES…")):
            state = fresh_state()
        state["code"] = version
        store.save(state)
    return {"store": store, "state": state}


SHARED = shared(code_version())
STATE = SHARED["state"]


def save_state() -> None:
    SHARED["store"].save(STATE)


def reset_state() -> None:
    code = STATE.get("code")
    STATE.clear()
    STATE.update(fresh_state())
    STATE["code"] = code
    save_state()


def rerun() -> None:
    """Sauvegarde l'état partagé puis relance le script."""
    save_state()
    st.rerun()


mes: core.Mes = STATE["mes"]
sap = mes.sap
if REAL_MODE:
    sap.password = SAP_CFG["password"]  # jamais stocké sur disque

try:
    _secret_users = {k: dict(v) for k, v in st.secrets.get("users", {}).items()}
except Exception:
    _secret_users = {}
USERS, DEMO_ACCOUNTS = auth.load_users(_secret_users)

C.mes, C.sap, C.STATE = mes, sap, STATE
C.REAL_MODE, C.SAP_CFG, C.USERS, C.DEMO_ACCOUNTS = REAL_MODE, SAP_CFG, USERS, DEMO_ACCOUNTS
C.save, C.rerun, C.reset = save_state, rerun, reset_state
C.store_path = SHARED["store"].path


# ---------------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------------
def login_screen() -> None:
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        i18n.language_picker("lang_login")
        st.markdown(_t("<div class='shellbar'><b>MES-S4I</b><span>SAP S/4HANA · Ignition</span></div>"), unsafe_allow_html=True)
        with st.form("login"):
            st.subheader(_t("Connexion"))
            login = st.text_input(_t("Identifiant"))
            pwd = st.text_input(_t("Mot de passe"), type="password")
            if st.form_submit_button(_t("Se connecter"), type="primary", width="stretch"):
                user = auth.check(USERS, login, pwd)
                if user:
                    st.session_state.user = user
                    mes.log(user["login"], _t("Connexion"))
                    ui.notify(_t("Bienvenue, {0}.", (user['name'])))
                    rerun()
                st.error(_t("Identifiant ou mot de passe incorrect."))
        if DEMO_ACCOUNTS:
            st.caption(_t("Comptes de démonstration : le mot de passe est le même mot que l'identifiant (ex. planif / planif)."))
            st.dataframe(pd.DataFrame([{"identifiant": k, "mot de passe": k,
                                        "rôle": tv(auth.ROLES[v["role"]]),
                                        "nom": v["name"]} for k, v in USERS.items()]),
                         hide_index=True, width="stretch")


if "user" not in st.session_state:
    login_screen()
    st.stop()

USER = st.session_state.user
ROLE = USER["role"]
C.USER, C.ROLE = USER, ROLE


# ---------------------------------------------------------------------------
# Navigation groupée (point 1)
# ---------------------------------------------------------------------------
SECTIONS = {
    "Pilotage": [
        (views.page_overview, "Vue d'ensemble", ":material/dashboard:", "vue-ensemble"),
        (views.page_orders, "Ordres de fabrication", ":material/assignment:", "ordres"),
        (views.page_launch, "Lancement", ":material/rocket_launch:", "lancement"),
        (views.page_oee, "Performance TRS", ":material/speed:", "trs"),
        (views.page_reports, "Rapports et exports", ":material/summarize:", "rapports"),
    ],
    "Atelier": [
        (pod.page_pod, "Poste de travail", ":material/precision_manufacturing:", "poste"),
        (views.page_line, "Vue de ligne", ":material/conveyor_belt:", "ligne"),
    ],
    "Qualité": [
        (views.page_quality, "Qualité", ":material/verified:", "qualite"),
        (views.page_trace, "Traçabilité", ":material/account_tree:", "tracabilite"),
    ],
    "Système": [
        (views.page_integration, "Intégration SAP", ":material/sync_alt:", "integration"),
        (views.page_admin, "Administration", ":material/admin_panel_settings:", "admin"),
        (views.page_about, "À propos", ":material/info:", "a-propos"),
    ],
}
ALL_TITLES = [t for items in SECTIONS.values() for _, t, _, _ in items]
C.pages = ALL_TITLES
ALLOWED = set(auth.allowed_pages(ROLE, ALL_TITLES))
HOME = auth.HOME.get(ROLE, "Vue d'ensemble")
if HOME not in ALLOWED:
    HOME = next(t for t in ALL_TITLES if t in ALLOWED)

nav = {}
for section, items in SECTIONS.items():
    pages = [st.Page(fn, title=_t(t), icon=icon, url_path=url, default=(t == HOME))
             for fn, t, icon, url in items if t in ALLOWED]
    if pages:
        nav[_t(section)] = pages
pg = st.navigation(nav)


# ---------------------------------------------------------------------------
# Barre latérale : utilisateur, SAP, synchronisation
# ---------------------------------------------------------------------------
@dialog("Clôture technique (TECO)")
def teco_dialog(order: str) -> None:
    st.write(_t("Clôturer techniquement l'OF **{0}** dans SAP ? Plus aucune déclaration ne sera acceptée.", (order)))
    c1, c2 = st.columns(2)
    if c1.button(_t("Confirmer"), type="primary", width="stretch"):
        sap.teco(order)
        ui.notify(_t("OF {0} clôturé techniquement dans SAP.", (order)), "info")
        rerun()
    if c2.button(_t("Annuler"), width="stretch"):
        st.rerun()


@st.fragment(run_every=10)
def sync_status() -> None:
    """Envoi différé (délai d'annulation) et minuterie de synchronisation (120 s)."""
    changed = False
    before_ok = sum(m["etat"] != "EN ATTENTE" for m in mes.outbound)
    mes.send_pending(limit=200, min_age_s=mes.grace_s)
    if sum(m["etat"] != "EN ATTENTE" for m in mes.outbound) != before_ok:
        changed = True
    hb = mes.heartbeat
    if REAL_MODE and (not hb or (datetime.now() - hb["last_run"]).total_seconds() >= 120):
        before = len(mes.updates_log)
        mes.sync()
        hb = mes.heartbeat
        changed = changed or len(mes.updates_log) != before
    if changed:
        save_state()
    pending = sum(1 for m in mes.outbound if m["etat"] in ("EN ATTENTE", "ERREUR"))
    if hb:
        age = (datetime.now() - hb["last_run"]).total_seconds()
        icon = "🟢" if hb["result"] == "OK" and age < 240 else "🔴"
        st.caption(_t("{0} Synchro {1:%H:%M:%S} ({2})", (icon), (hb['last_run']), (hb['result'])))
    st.caption(_t("📤 {0} message(s) en file vers SAP", (pending)))


with st.sidebar:
    i18n.language_picker("lang_side")
    st.markdown(f"**👤 {USER['name']}**  \n{tv(auth.ROLES[ROLE])}"
                + (_t(" · badge {0}", (USER['badge'])) if USER.get("badge") else ""))
    if st.button(_t("Se déconnecter"), icon=":material/logout:", width="stretch"):
        mes.log(USER["login"], _t("Déconnexion"))
        del st.session_state["user"]
        rerun()

    st.divider()
    if REAL_MODE:
        st.markdown(_t("**SAP S/4HANA**"))
        st.caption(_t("Mandant {0} · {1}", (SAP_CFG.get('client', '110')), (SAP_CFG.get('plant', ''))))
        sap.available = st.toggle(_t("Connexion SAP active"), value=sap.available,
                                  help=_t("Désactivez pour tester la reprise : les déclarations restent dans la file d'envoi."))
        if st.button(_t("Tester la connexion"), icon=":material/lan:", width="stretch"):
            with st.spinner(_t("Appel du service OData…")):
                ui.notify(sap.ping(), "info")
            rerun()
    else:
        st.markdown(_t("**Simulateur SAP S/4HANA**"))
        sap.available = st.toggle(_t("SAP Gateway disponible"), value=sap.available,
                                  help=_t("Désactivez pour simuler une panne : les déclarations restent dans la file d'envoi et sont reprises plus tard."))
    sync_status()
    if st.button(_t("Synchroniser maintenant"), icon=":material/sync:", width="stretch",
                 help=_t("Équivaut à un passage de la minuterie de la passerelle (120 s) : reprise des envois, puis lecture des OF par OData.")):
        with st.spinner(_t("Synchronisation avec SAP…")):
            ui.notify(mes.sync(), "info")
        rerun()

    if not REAL_MODE and ROLE in ("admin", "planificateur"):
        with st.expander(_t("CO01 : créer un OF dans SAP")):
            mat = st.selectbox(_t("Article"), list(core.MATERIALS),
                               format_func=lambda m: f"{m} – {tv(core.MATERIALS[m])}")
            qty = st.number_input(_t("Quantité (EA)"), 1, 10, 3)
            rel = st.checkbox(_t("Libérer immédiatement (REL)"), value=True)
            if st.button(_t("Créer l'OF"), width="stretch"):
                n = sap.create_order(mat, qty, release=rel)
                ui.notify(_t("OF {0} créé dans SAP. Il apparaîtra dans le MES à la prochaine synchronisation.", (n)), "info")
                rerun()
        with st.expander(_t("CO02 : libérer / clôturer (TECO)")):
            sel = st.selectbox("OF", list(sap.orders), key="sap_of")
            c1, c2 = st.columns(2)
            if c1.button(_t("Libérer"), width="stretch"):
                sap.release(sel)
                ui.notify(_t("OF {0} libéré dans SAP.", (sel)), "info")
                rerun()
            if c2.button("TECO", width="stretch"):
                teco_dialog(sel)


# ---------------------------------------------------------------------------
# Barre d'en-tête : environnement et centre d'alertes
# ---------------------------------------------------------------------------
env = (ui.chip(_t("SAP RÉEL · {0}", (SAP_CFG.get('client', ''))), "#107e3e") if REAL_MODE
       else ui.chip(_t("DÉMO · SAP simulé"), "#6a6d70"))
bar_l, bar_r = st.columns([5, 1], vertical_alignment="center")
bar_l.markdown(_t("<div class='shellbar'><b>MES-S4I</b><span>{0} {1} · {2:%Y-%m-%d %H:%M}</span></div>", (env), (pg.title), (datetime.now())), unsafe_allow_html=True)
ALERTS = mes.alerts()
with bar_r.popover(f"🔔 {len(ALERTS)}", width="stretch"):
    if not ALERTS:
        st.caption(_t("Aucune alerte."))
    for kind, msg in ALERTS:
        getattr(st, kind)(msg)

ui.show_toasts()
pg.run()
save_state()
