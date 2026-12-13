"""MES-S4I : prototype d'application MES intégrée SAP S/4HANA – Ignition.

Démonstrateur Streamlit. SAP S/4HANA et la passerelle Ignition sont simulés
dans mes_core.py ; les écrans reproduisent ceux proposés pour Ignition
Perspective.
"""
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import auth
import mes_core as core
from sap_odata import SapODataClient
from store import Store

st.set_page_config(page_title="MES-S4I", page_icon="🏭", layout="wide")

# Style inspiré de SAP Fiori (Horizon) : bleu SAP, barre latérale marine, cartes blanches
st.markdown("""
<style>
html, body, [class*="css"] { font-family: "72", "Inter", "Segoe UI", Helvetica, Arial, sans-serif; }
[data-testid="stAppViewContainer"] { background: #f5f6f7; }
[data-testid="stHeader"] { background: #f5f6f7; }
[data-testid="stSidebar"] { background: #1d2d3e; }
[data-testid="stSidebar"] * { color: #eaecee !important; }
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] input { color: #1d2d3e !important; }
[data-testid="stSidebar"] .stButton button { background: #2c4157; border: 1px solid #47617a; }
[data-testid="stSidebar"] .stButton button:hover { background: #0a6ed1; border-color: #0a6ed1; }
h1, h2, h3 { color: #1d2d3e; font-weight: 600; }
[data-testid="stMetric"] { background: #fff; border-radius: 12px; padding: 12px 16px;
  box-shadow: 0 0 2px rgba(34,53,72,.2), 0 2px 4px rgba(34,53,72,.15); }
[data-testid="stMetricValue"] { color: #0a6ed1; }
[data-testid="stVerticalBlockBorderWrapper"] { background: #fff; border-radius: 12px; }
.chip { display:inline-block; padding:2px 10px; border-radius:12px; font-size:0.8rem;
  font-weight:600; color:#fff; margin-right:4px; }
.shellbar { background:#fff; border-radius:12px; padding:10px 16px; margin-bottom:12px;
  box-shadow: 0 0 2px rgba(34,53,72,.2), 0 2px 4px rgba(34,53,72,.15);
  display:flex; justify-content:space-between; align-items:center; }
.shellbar b { color:#0a6ed1; font-size:1.1rem; }
</style>
""", unsafe_allow_html=True)

PRIO_COLORS = {"Urgente": "#bb0000", "Haute": "#e9730c", "Normale": "#0a6ed1",
               "Basse": "#6a6d70"}


def chip(text: str, color: str) -> str:
    return f"<span class='chip' style='background:{color}'>{text}</span>"


# ---------------------------------------------------------------------------
# État de session
# ---------------------------------------------------------------------------
def sap_config() -> dict:
    """Section [sap] des Secrets Streamlit (.streamlit/secrets.toml ou Streamlit Cloud)."""
    try:
        return dict(st.secrets.get("sap", {}))
    except Exception:  # aucun fichier de secrets
        return {}


SAP_CFG = sap_config()
REAL_MODE = SAP_CFG.get("mode", "simulation").lower() in ("reel", "réel", "real")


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


MODE = "reel" if REAL_MODE else "simulation"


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
    import hashlib
    from pathlib import Path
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
        state = fresh_state()
        state["code"] = version
        store.save(state)
    return {"store": store, "state": state}


SHARED = shared(code_version())
STATE = SHARED["state"]


def reset_state() -> None:
    code = STATE.get("code")
    STATE.clear()
    STATE.update(fresh_state())
    STATE["code"] = code
    save_state()


def save_state() -> None:
    SHARED["store"].save(STATE)


def rerun() -> None:
    """Sauvegarde l'état partagé puis relance le script."""
    save_state()
    st.rerun()


mes: core.Mes = STATE["mes"]
sap: core.SapSimulator = mes.sap
if REAL_MODE:
    sap.password = SAP_CFG["password"]  # jamais stocké sur disque
st.session_state.setdefault("flash", None)


def flash(msg: str, kind: str = "success") -> None:
    st.session_state.flash = (kind, msg)


def fmt_pct(x: float) -> str:
    return f"{x * 100:.1f} %"


# ---------------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------------
try:
    _secret_users = {k: dict(v) for k, v in st.secrets.get("users", {}).items()}
except Exception:
    _secret_users = {}
USERS, DEMO_ACCOUNTS = auth.load_users(_secret_users)


def login_screen() -> None:
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("<div class='shellbar'><b>MES-S4I</b><span>SAP S/4HANA · Ignition</span></div>",
                    unsafe_allow_html=True)
        with st.form("login"):
            st.subheader("Connexion")
            login = st.text_input("Identifiant")
            pwd = st.text_input("Mot de passe", type="password")
            if st.form_submit_button("Se connecter", type="primary", width="stretch"):
                user = auth.check(USERS, login, pwd)
                if user:
                    st.session_state.user = user
                    mes.log(user["login"], "Connexion")
                    save_state()
                    rerun()
                st.error("Identifiant ou mot de passe incorrect.")
        if DEMO_ACCOUNTS:
            st.caption("Comptes de démonstration : le mot de passe est le même mot que "
                       "l'identifiant (ex. planif / planif).")
            st.dataframe(pd.DataFrame([{"identifiant": k, "mot de passe": k,
                                        "rôle": auth.ROLES[v["role"]],
                                        "nom": v["name"]} for k, v in USERS.items()]),
                         hide_index=True, width="stretch")


if "user" not in st.session_state:
    login_screen()
    st.stop()
USER = st.session_state.user
ROLE = USER["role"]


# ---------------------------------------------------------------------------
# Barre latérale : navigation et simulateur SAP
# ---------------------------------------------------------------------------
PAGES = [
    "Vue d'ensemble",
    "Tableau de bord des OF",
    "Lancement des OF",
    "Poste de travail",
    "Vue de ligne",
    "Performance TRS",
    "Qualité",
    "Traçabilité",
    "Rapports et exports",
    "Supervision de l'intégration",
    "À propos",
    "Administration",
]

with st.sidebar:
    st.title("🏭 MES-S4I")
    st.caption(f"👤 {USER['name']} · {auth.ROLES[ROLE]}")
    if st.button("Se déconnecter", width="stretch"):
        mes.log(USER["login"], "Déconnexion")
        del st.session_state["user"]
        rerun()
    page = st.radio("Écran", auth.allowed_pages(ROLE, PAGES), label_visibility="collapsed")

    st.divider()
    if REAL_MODE:
        st.subheader("SAP S/4HANA réel")
        st.caption(f"Service : {SAP_CFG['base_url']} · mandant {SAP_CFG.get('client', '110')}")
        sap.available = st.toggle("Connexion SAP active", value=sap.available,
                                  help="Désactivez pour tester la reprise : les déclarations "
                                       "restent dans la file d'envoi.")
        if st.button("Tester la connexion", width="stretch"):
            flash(sap.ping(), "info")
            rerun()
    else:
        st.subheader("Simulateur SAP S/4HANA")
        sap.available = st.toggle("SAP Gateway disponible", value=sap.available,
                                  help="Désactivez pour simuler une panne : les déclarations "
                                       "restent dans la file d'envoi et sont reprises plus tard.")

    @st.fragment(run_every=30)
    def sync_status() -> None:
        """Minuterie de synchronisation (120 s) tant que la page est ouverte."""
        hb = mes.heartbeat
        if REAL_MODE and (not hb or (datetime.now() - hb["last_run"]).total_seconds() >= 120):
            before = len(mes.updates_log)
            mes.sync()
            hb = mes.heartbeat
            if len(mes.updates_log) != before:
                save_state()
                st.rerun(scope="app")
        if hb:
            age = (datetime.now() - hb["last_run"]).total_seconds()
            icon = "🟢" if hb["result"] == "OK" and age < 240 else "🔴"
            st.caption(f"{icon} Dernière synchronisation : {hb['last_run']:%H:%M:%S} "
                       f"({hb['result']}) — {hb['detail']}")

    sync_status()
    if st.button("🔄 Synchroniser maintenant", width="stretch",
                 help="Équivaut à un passage de la minuterie de la passerelle (120 s) : "
                      "reprise des envois en erreur, puis lecture des OF par OData."):
        flash(mes.sync(), "info")
        rerun()

    if not REAL_MODE and ROLE in ("admin", "planificateur"):
        with st.expander("CO01 : créer un OF dans SAP"):
            mat = st.selectbox("Article", list(core.MATERIALS),
                               format_func=lambda m: f"{m} – {core.MATERIALS[m]}")
            qty = st.number_input("Quantité (EA)", 1, 10, 3)
            rel = st.checkbox("Libérer immédiatement (REL)", value=True)
            if st.button("Créer l'OF", width="stretch"):
                n = sap.create_order(mat, qty, release=rel)
                flash(f"OF {n} créé dans SAP. Il apparaîtra dans le MES à la prochaine "
                      "synchronisation.", "info")
                rerun()
        with st.expander("CO02 : libérer / clôturer (TECO)"):
            nums = list(sap.orders)
            sel = st.selectbox("OF", nums, key="sap_of")
            c1, c2 = st.columns(2)
            if c1.button("Libérer", width="stretch"):
                sap.release(sel)
                flash(f"OF {sel} libéré dans SAP.", "info")
                rerun()
            if c2.button("TECO", width="stretch"):
                sap.teco(sel)
                flash(f"OF {sel} clôturé techniquement dans SAP.", "info")
                rerun()

if st.session_state.flash:
    kind, msg = st.session_state.flash
    getattr(st, kind)(msg)
    st.session_state.flash = None

st.markdown(f"<div class='shellbar'><b>MES-S4I</b><span>{USER['name']} · {'SAP réel · ' + SAP_CFG.get('client', '') if REAL_MODE else 'Mode simulation'} · {datetime.now():%Y-%m-%d %H:%M}</span></div>",
            unsafe_allow_html=True)
ALERTS = mes.alerts()
if ALERTS:
    with st.expander(f"🔔 {len(ALERTS)} alerte(s)", expanded=any(k == "error" for k, _ in ALERTS)):
        for kind, msg in ALERTS:
            getattr(st, kind)(msg)


# ---------------------------------------------------------------------------
# Écrans
# ---------------------------------------------------------------------------
def page_overview() -> None:
    st.header("Vue d'ensemble de l'usine")
    st.caption("État en direct des OF, des postes et de la qualité.")
    o = mes.orders
    units = pd.DataFrame(mes.units)
    running_of = set(units[units.etat == "En cours"].order_number) if not units.empty else set()
    launched = set(units.order_number) if not units.empty else set()
    released = (o[o.status.isin(["REL", "PCNF"]) & ~o.order_number.isin(launched)]
                if not o.empty else o)
    insp = pd.DataFrame(mes.inspections)
    free = pd.DataFrame(mes.free_inspections)
    n_insp = len(insp) + len(free)
    n_fail = (int((insp.verdict == "Non conforme").sum()) if not insp.empty else 0) + \
             (int((free.resultat == "Non conforme").sum()) if not free.empty else 0)
    states = {wc: (mes.machine_state(wc) or {}).get("etat", "—") for wc in core.WORK_CENTERS.code}
    c = st.columns(5)
    c[0].metric("OF en cours", len(running_of - set(mes.holds)))
    c[1].metric("OF libérés à lancer", len(released))
    c[2].metric("OF en attente", len(mes.holds))
    c[3].metric("Taux d'échec qualité", fmt_pct(n_fail / n_insp) if n_insp else "—",
                help="Contrôles au poste qualité et inspections libres de la session.")
    c[4].metric("Postes en marche",
                f"{sum(v == 'Marche' for v in states.values())}/{len(states)}")

    left, right = st.columns([2, 1])
    with left.container(border=True):
        st.subheader("OF prioritaires")
        st.caption("Triés par priorité, puis par date de début")
        if o.empty:
            st.info("Aucun OF synchronisé.")
        else:
            t = o.copy()
            t["priorité"] = t.order_number.map(mes.priority)
            t["_r"] = t["priorité"].map(core.PRIORITIES.index)
            t = t[~t.status.isin(["TECO"])].sort_values(["_r", "start_date"]).head(8)
            dot = {"REL": "🔵", "PCNF": "🟢", "CNF": "⚫", "CNF DLV": "⚫", "CRTD": "⚪",
                   "TECO": "⚫"}
            t["statut"] = [("🟠 En attente (MES)" if n in mes.holds else
                            f"{dot.get(st_, '⚪')} {st_}") for n, st_ in zip(t.order_number, t.status)]
            t["article"] = t.material.map(lambda m: f"{m} – {core.MATERIALS.get(m, '')}")
            st.dataframe(t[["order_number", "priorité", "article", "qty_planned", "statut",
                            "start_date"]], hide_index=True, width="stretch",
                         column_config={"order_number": "OF", "qty_planned": "Qté",
                                        "start_date": "Début"})
    with right.container(border=True):
        st.subheader("Postes de travail")
        st.caption("État machine en direct")
        for wc in core.WORK_CENTERS.code:
            ev = mes.machine_state(wc)
            stt = ev["etat"] if ev else "—"
            st.markdown(f"**{core.WC_NAME[wc]}** · {wc}  \n"
                        + chip(stt, core.STATE_COLORS.get(stt, "#6a6d70"))
                        + (f" <small>{ev['motif']}</small>" if ev and ev["motif"] else ""),
                        unsafe_allow_html=True)
    with st.container(border=True):
        st.subheader("Intégration SAP S/4HANA")
        hb = mes.heartbeat
        a, b, c2, d = st.columns(4)
        a.markdown("**Mode** : " + ("SAP réel" if REAL_MODE else "simulation"))
        b.markdown("**Dernière synchro** : " + (f"{hb['last_run']:%H:%M:%S} ({hb['result']})"
                                                 if hb else "—"))
        c2.markdown("**Envois en attente** : "
                    + str(sum(m["etat"] in ("EN ATTENTE", "ERREUR") for m in mes.outbound)))
        if d.button("Tester le lien SAP", width="stretch"):
            flash(sap.ping() if REAL_MODE else
                  ("Simulateur SAP disponible." if sap.available else "Simulateur SAP coupé."),
                  "info")
            rerun()


def page_dashboard() -> None:
    st.header("Tableau de bord des ordres de fabrication")
    st.caption("Copie locale des OF lus dans SAP (service OData Z_E1_034_PRODORD_SRV). "
               "Les écrans lisent uniquement la base MES, jamais SAP.")
    with st.container(border=True):
        st.markdown("**Synchroniser depuis SAP**")
        f1, f2, f3, f4 = st.columns([1, 1, 1, 1])
        d_from = f1.date_input("Début à partir du", value=None, key="f_from")
        d_to = f2.date_input("Début jusqu'au", value=None, key="f_to")
        wc_f = f3.selectbox("Poste", ["Tous"] + list(core.WORK_CENTERS.code), key="f_wc",
                            format_func=lambda c: "Tous les postes" if c == "Tous"
                            else core.WC_NAME[c])
        f4.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if f4.button("⬇ Lire les OF dans SAP", type="primary", width="stretch"):
            flash(mes.sync(), "info")
            mes.log(USER["login"], "Synchronisation manuelle")
            rerun()
    o = mes.orders.copy()
    if o.empty:
        st.info("Aucun OF synchronisé.")
        return
    search = st.text_input("🔍 Rechercher un OF ou un article", key="f_search")
    if d_from:
        o = o[pd.to_datetime(o.start_date) >= pd.Timestamp(d_from)]
    if d_to:
        o = o[pd.to_datetime(o.start_date) <= pd.Timestamp(d_to)]
    if wc_f != "Tous" and not mes.operations.empty:
        ofs = set(mes.operations[mes.operations.poste == wc_f].order_number)
        o = o[o.order_number.isin(ofs)]
    if search:
        mask = o.order_number.str.contains(search, case=False) | \
            o.material.str.contains(search, case=False) | \
            o.material.map(lambda m: core.MATERIALS.get(m, "")).str.contains(search, case=False)
        o = o[mask]
    st.caption(f"{len(o)} OF affiché(s). Les filtres s'appliquent à la copie locale "
               "des OF lus dans SAP.")
    if o.empty:
        return
    o["status"] = [f"{s_} · en attente MES" if n in mes.holds else s_
                   for n, s_ in zip(o.order_number, o.status)]
    units = pd.DataFrame(mes.units)
    disc = mes.discrepancy()
    ecart = disc.groupby("order_number").ecart.apply(lambda s: s.abs().sum()) if not disc.empty else {}
    o["unités lancées"] = [int((units.order_number == n).sum()) if not units.empty else 0
                           for n in o.order_number]
    o["avancement"] = (o.qty_confirmed + o.qty_scrap) / o.qty_planned
    o["écart atelier/SAP"] = [int(ecart.get(n, 0)) for n in o.order_number]
    o["article"] = o.material.map(lambda m: f"{m} – {core.MATERIALS.get(m, '')}")
    o["priorité"] = o.order_number.map(mes.priority)
    o["_rang"] = o["priorité"].map(core.PRIORITIES.index)
    o = o.sort_values(["_rang", "start_date", "order_number"]).drop(columns="_rang")

    c = st.columns(4)
    c[0].metric("OF dans le MES", len(o))
    c[1].metric("OF libérés (REL/PCNF)", int(o.status.isin(["REL", "PCNF"]).sum()))
    c[2].metric("Unités en cours", int((units.etat == "En cours").sum()) if not units.empty else 0)
    pending = sum(m["etat"] in ("EN ATTENTE", "ERREUR") for m in mes.outbound)
    c[3].metric("Envois en attente vers SAP", pending)

    cols = (["order_number", "priorité", "article", "status"]
            + (["status_text"] if "status_text" in o else [])
            + ["qty_planned", "qty_confirmed", "qty_scrap", "unités lancées", "avancement",
               "écart atelier/SAP", "start_date", "end_date"])
    can_edit = ROLE in ("admin", "planificateur", "superviseur")
    if can_edit:
        st.caption("La priorité appartient au MES (elle n'est pas renvoyée à SAP) : "
                   "modifiez-la directement dans le tableau.")
    edited = st.data_editor(
        o[cols], hide_index=True, width="stretch", key="of_editor",
        disabled=[c for c in cols if c != "priorité"] if can_edit else True,
        column_config={
            "priorité": st.column_config.SelectboxColumn("Priorité", options=core.PRIORITIES,
                                                         required=True),
            "order_number": "OF", "status": "Statut SAP", "status_text": "Statuts système", "qty_planned": "Prévu",
            "qty_confirmed": "Confirmé", "qty_scrap": "Rebut",
            "avancement": st.column_config.ProgressColumn("Avancement", min_value=0,
                                                          max_value=1, format="percent"),
            "start_date": "Début prévu", "end_date": "Fin prévue",
        })
    if can_edit:
        h1, h2 = st.columns(2)
        with h1.expander("⏸ Mettre en attente / reprendre un OF"):
            hof = st.selectbox("OF", list(o.order_number), key="hold_of")
            if hof in mes.holds:
                st.caption(f"En attente : {mes.holds[hof]}")
                if st.button("Reprendre l'OF", key="unhold"):
                    mes.release_hold(hof)
                    mes.log(USER["login"], f"Reprise de l'OF {hof}")
                    rerun()
            else:
                why = st.text_input("Motif", key="hold_reason",
                                    placeholder="ex. attente de composants")
                if st.button("Mettre en attente", key="hold"):
                    mes.hold(hof, why or "Sans motif")
                    mes.log(USER["login"], f"OF {hof} mis en attente : {why}")
                    flash(f"OF {hof} en attente : ses unités n'apparaissent plus aux postes.",
                          "warning")
                    rerun()
        with h2.expander("⬆ Confirmation globale d'un OF (CO15)"):
            st.caption("Pour un OF non suivi unité par unité dans le MES.")
            cof = st.selectbox("OF", list(o.order_number), key="conf_of")
            cq = st.number_input("Quantité bonne", 1, 10_000, 1, key="conf_qty")
            cf = st.checkbox("Confirmation finale", key="conf_final")
            if st.button("Confirmer dans SAP", key="conf_btn"):
                res = mes.confirm_order(cof, cq, cf)
                mes.log(USER["login"], f"Confirmation globale OF {cof} : {cq}")
                flash(res, "info")
                rerun()
        changed = [(n, p) for n, p in zip(edited.order_number, edited["priorité"])
                   if p != mes.priority(n)]
        for n, p in changed:
            mes.set_priority(n, p)
            mes.log(USER["login"], f"Priorité de l'OF {n} : {p}")
        if changed:
            rerun()
    if mes.updates_log:
        with st.expander(f"Journal des changements détectés ({len(mes.updates_log)})"):
            st.dataframe(pd.DataFrame(mes.updates_log[::-1]), hide_index=True,
                         width="stretch")


def page_launch() -> None:
    st.header("Lancement et séquencement")
    st.caption("Un OF de quantité N devient N unités sérialisées (ex. 1000142-01). "
               "Les composants manquants seraient signalés ici (statut MSPT).")
    o = mes.orders
    if o.empty:
        st.info("Aucun OF synchronisé depuis SAP.")
        return
    launchable = o[o.status.isin(["REL", "PCNF"])]
    launched = {u["order_number"] for u in mes.units}
    to_launch = launchable[~launchable.order_number.isin(launched)].copy()
    to_launch["_rang"] = to_launch.order_number.map(lambda n: core.PRIORITIES.index(mes.priority(n)))
    to_launch = to_launch.sort_values(["_rang", "start_date"])
    left, right = st.columns([1, 2])
    with left:
        st.subheader("OF libérés à lancer")
        if to_launch.empty:
            st.info("Aucun OF libéré en attente de lancement. Créez-en un dans le "
                    "simulateur SAP puis synchronisez.")
        for _, r in to_launch.iterrows():
            with st.container(border=True):
                p = mes.priority(r.order_number)
                st.markdown(f"{chip(p, PRIO_COLORS[p])} **OF {r.order_number}** · {r.material} "
                            f"· {r.qty_planned} EA · début {r.start_date}", unsafe_allow_html=True)
                if st.button("Lancer sur la ligne", key=f"launch_{r.order_number}"):
                    n = mes.launch(r.order_number)
                    mes.log(USER["login"], f"Lancement de l'OF {r.order_number}")
                    flash(f"OF {r.order_number} lancé : {n} unité(s) créée(s).")
                    rerun()
        not_rel = o[o.status == "CRTD"]
        if not not_rel.empty:
            st.caption("Non libérés dans SAP (CRTD) : " + ", ".join(not_rel.order_number))
        running = sorted({u["order_number"] for u in mes.units if u["etat"] == "En cours"})
        st.subheader("Simuler la production")
        if REAL_MODE:
            st.caption("Désactivé en mode SAP réel : la simulation enverrait des "
                       "confirmations à SAP.")
        elif running:
            sim_of = st.selectbox("OF en cours", running, key="sim_of")
            nc_rate = st.slider("Taux de non-conformité au contrôle", 0.0, 0.5, 0.1, 0.05)
            if st.button("▶▶ Produire toutes les unités restantes", type="primary"):
                flash(mes.simulate_run(sim_of, nc_rate=nc_rate) + " Synchronisez pour "
                      "voir les quantités SAP à jour.", "info")
                rerun()
        else:
            st.caption("Lancez un OF pour pouvoir simuler sa production.")
    with right:
        st.subheader("Composants de la nomenclature (par unité)")
        st.dataframe(core.BOM, hide_index=True, width="stretch")
        st.subheader("Gamme")
        r = core.ROUTING.copy()
        r["poste"] = r.poste.map(lambda c: f"{c} – {core.WC_NAME[c]}")
        st.dataframe(r, hide_index=True, width="stretch")


def page_workstation() -> None:
    st.header("Poste de travail")
    c1, c2 = st.columns(2)
    if ROLE == "operateur" and USER.get("badge"):
        badge = USER["badge"]
        mine = core.OPERATORS.get(badge, ("", []))[1] or list(core.WORK_CENTERS.code)
        wc = c1.selectbox("Poste", mine, format_func=lambda c: f"{core.WC_NAME[c]} ({c})")
        c2.text_input("Badge", value=badge, disabled=True)
    else:
        wc = c1.selectbox("Poste", core.WORK_CENTERS.code,
                          format_func=lambda c: f"{core.WC_NAME[c]} ({c})")
        badge = c2.text_input("Badge opérateur (démo : 1001 à 1004)",
                              value="1001" if wc == "ASSY1000"
                              else ("1003" if wc == "INSP1000" else "1004"))
    op_info = core.OPERATORS.get(badge)
    if not op_info:
        st.warning("Badge inconnu.")
        return
    name, allowed = op_info
    if wc not in allowed:
        st.error(f"{name} n'est pas habilité au poste {core.WC_NAME[wc]}.")
        return
    st.success(f"Connecté : {name} · poste {core.WC_NAME[wc]}")

    cur = mes.machine_state(wc)
    m1, m2, m3 = st.columns([2, 2, 1])
    if cur:
        m1.markdown(f"État machine : {chip(cur['etat'], core.STATE_COLORS[cur['etat']])} "
                    f"depuis {cur['debut']:%H:%M}" + (f" · {cur['motif']}" if cur["motif"] else ""),
                    unsafe_allow_html=True)
    new_state = m2.selectbox("Nouvel état", core.MACHINE_STATES, key=f"ms_{wc}",
                             label_visibility="collapsed")
    ms_reason = m2.text_input("Motif (facultatif)", key=f"msr_{wc}",
                              placeholder="ex. changement d'outil", label_visibility="collapsed")
    if m3.button("Changer l'état", key=f"msb_{wc}", width="stretch"):
        mes.set_machine_state(wc, new_state, name, ms_reason)
        mes.log(USER["login"], f"État {core.WC_NAME[wc]} : {new_state}")
        flash(f"État du poste {core.WC_NAME[wc]} : {new_state}.", "info")
        rerun()

    t1, t2 = st.columns(2)
    with t1.popover("🛑 Déclarer un arrêt", width="stretch"):
        with st.form(f"down_{wc}"):
            cause = st.selectbox("Cause", core.DOWNTIME_CAUSES)
            minutes = st.number_input("Durée (min)", 1, 480, 10)
            comment = st.text_input("Commentaire")
            if st.form_submit_button("Enregistrer l'arrêt", type="primary"):
                mes.declare_downtime(wc, cause, minutes, name, comment)
                flash(f"Arrêt de {minutes} min enregistré ({cause}). Il compte dans le TRS.",
                      "warning")
                rerun()
    with t2.popover("🚨 Appel andon", width="stretch"):
        reason = st.selectbox("Motif", core.ANDON_REASONS, key=f"andon_r_{wc}")
        if st.button("Envoyer l'appel", key=f"andon_{wc}", type="primary"):
            mes.call_andon(wc, reason, name)
            mes.log(USER["login"], f"Andon {core.WC_NAME[wc]} : {reason}")
            flash(f"Appel andon envoyé : {reason}. Le superviseur est alerté.", "error")
            rerun()

    q = mes.queue_for(wc)
    if q.empty:
        st.info("Aucune unité disponible à ce poste. Une unité n'apparaît que lorsque "
                "toutes ses opérations précédentes sont terminées.")
        return
    routing = core.ROUTING.set_index("operation")
    for _, s in q.iterrows():
        with st.container(border=True):
            a, b = st.columns([3, 2])
            a.markdown(f"### {s.unit_id}  ·  op. {s.operation}")
            a.markdown(f"**{routing.loc[s.operation, 'description']}** — durée standard "
                       f"{routing.loc[s.operation, 'duree_std_min']} min")
            a.caption(f"OF {s.OF} · état : {s.status}")
            with a.expander("📋 Instructions de travail"):
                for i, line in enumerate(core.WORK_INSTRUCTIONS.get(s.operation, []), 1):
                    st.markdown(f"{i}. {line}")
                st.caption("⚠️ " + core.SAFETY_NOTE)
            key = f"{s.unit_id}_{s.operation}"
            if s.status == "A faire":
                if b.button("▶ Démarrer", key=f"start_{key}", width="stretch",
                            type="primary"):
                    mes.start_step(s.unit_id, s.operation, name)
                    rerun()
                if b.button("⚡ Simuler un signal automate (début)", key=f"plc_{key}",
                            width="stretch"):
                    mes.start_step(s.unit_id, s.operation, name, source="Automate (OPC UA)")
                    rerun()
            elif s.operation == core.QC_OPERATION:
                with b.form(f"qc_{key}"):
                    torque = st.number_input("Couple de serrage pédales (N·m) · 30 à 45",
                                             20.0, 50.0, 37.5)
                    brake = st.number_input("Distance de freinage à 20 km/h (m) · max 6",
                                            1.0, 10.0, 4.2)
                    verdict = st.radio("Verdict", ["Conforme", "Non conforme"], horizontal=True)
                    defect = st.selectbox("Code de défaut (si non conforme)",
                                          list(core.DEFECT_CODES),
                                          format_func=lambda d: f"{d} – {core.DEFECT_CODES[d]}")
                    if st.form_submit_button("Valider le contrôle", type="primary"):
                        auto_nc = torque < 30 or torque > 45 or brake > 6
                        ok = verdict == "Conforme" and not auto_nc
                        res = mes.finish_step(s.unit_id, s.operation, conforming=ok,
                                              defect=None if ok else defect,
                                              measures={"couple_Nm": torque,
                                                        "freinage_m": brake})
                        msg = "Unité conforme." if ok else (
                            "Unité non conforme : sortie de la ligne, rebut confirmé dans SAP."
                            + (" (hors limites de mesure)" if auto_nc and verdict == "Conforme"
                               else ""))
                        flash(f"{msg} {res}", "success" if ok else "warning")
                        rerun()
            else:
                b.caption(f"Démarré à {s.debut:%H:%M:%S} · source : {s.source}")
                std = float(routing.loc[s.operation, "duree_std_min"])
                el = (datetime.now() - s.debut).total_seconds() / 60
                a.progress(min(el / std, 1.0),
                           text=f"Temps : {el:.1f} / {std:.0f} min"
                           + (" · dépassement" if el > std else ""))
                if b.button("■ Terminer", key=f"end_{key}", width="stretch",
                            type="primary"):
                    res = mes.finish_step(s.unit_id, s.operation)
                    flash(f"Opération {s.operation} terminée pour {s.unit_id}. {res}")
                    rerun()


def page_line() -> None:
    st.header("Vue de ligne (andon)")
    rows = []
    for _, wc in core.WORK_CENTERS.iterrows():
        q = mes.queue_for(wc.code)
        busy = q[q.status == "En cours"] if not q.empty else q
        state = "En production" if not busy.empty else ("En attente" if not q.empty else "Libre")
        rows.append((wc, state, busy, q))
    cols = st.columns(len(rows))
    colors = {"En production": "🟢", "En attente": "🟡", "Libre": "⚪"}
    h = STATE['history']
    for col, (wc, state, busy, q) in zip(cols, rows):
        with col.container(border=True):
            st.markdown(f"### {colors[state]} {wc.nom}")
            st.caption(wc.code)
            st.markdown(f"**{state}**")
            ms = mes.machine_state(wc.code)
            if ms:
                st.markdown("Machine : " + chip(ms["etat"], core.STATE_COLORS[ms["etat"]])
                            + f" depuis {ms['debut']:%H:%M}", unsafe_allow_html=True)
            if not busy.empty:
                st.write("Unité : " + ", ".join(busy.unit_id))
            st.write(f"File : {len(q)} unité(s)")
            last = h[(h.poste == wc.code) & (h.date == h.date.max())]
            st.metric("TRS dernier jour", fmt_pct(core.oee(last)["TRS"]))
    open_calls = [c for c in mes.andon_calls if c["statut"] == "Ouvert"]
    if open_calls:
        st.subheader("🚨 Appels andon ouverts")
        for c in open_calls:
            a, b = st.columns([4, 1])
            waited = int((datetime.now() - c["appel_le"]).total_seconds() // 60)
            a.error(f"{core.WC_NAME.get(c['poste'], c['poste'])} · {c['motif']} · "
                    f"{c['operateur']} · depuis {waited} min")
            if b.button("Prendre en charge", key=f"ack_{c['id']}"):
                mes.acknowledge_andon(c["id"])
                mes.log(USER["login"], f"Andon n° {c['id']} pris en charge")
                rerun()
    units = pd.DataFrame(mes.units)
    if units.empty:
        return
    st.subheader("Avancement des unités")
    grid = []
    for u in mes.units:
        row = {"unité": u["unit_id"], "état": u["etat"]}
        for op in core.ROUTING.operation:
            s = mes.steps[(u["unit_id"], op)]["status"]
            row[op] = {"Termine": "✅", "En cours": "🔵", "A faire": "·", "Rebut": "❌",
                       "Annule": "—"}[s]
        grid.append(row)
    st.dataframe(pd.DataFrame(grid), hide_index=True, width="stretch")
    st.caption("✅ terminé · 🔵 en cours · ❌ rebut · — annulé")


def page_oee() -> None:
    st.header("Performance : TRS (OEE)")
    st.caption("Historique simulé de 14 jours (2 équipes de 450 min). En production, ces "
               "données viendraient des états machine (OPC UA / MQTT) et des étapes du MES.")
    h, dt = STATE['history'], STATE['downtimes']
    if mes.downtimes:
        live = pd.DataFrame(mes.downtimes)[["date", "equipe", "poste", "cause", "duree_min"]]
        dt = pd.concat([dt, live], ignore_index=True)
        st.caption(f"Inclut {len(live)} arrêt(s) déclaré(s) aux postes pendant cette session "
                   "(Pareto).")
    c1, c2 = st.columns(2)
    wcs = c1.multiselect("Postes", list(core.WORK_CENTERS.code), default=list(core.WORK_CENTERS.code),
                         format_func=lambda c: core.WC_NAME[c])
    shifts = c2.multiselect("Équipes", ["Jour", "Soir"], default=["Jour", "Soir"])
    hf = h[h.poste.isin(wcs) & h.equipe.isin(shifts)]
    dtf = dt[dt.poste.isin(wcs) & dt.equipe.isin(shifts)]
    if hf.empty:
        st.info("Aucune donnée pour cette sélection.")
        return
    k = core.oee(hf)
    m = st.columns(4)
    for col, name in zip(m, ["TRS", "Disponibilité", "Performance", "Qualité"]):
        col.metric(name, fmt_pct(k[name]))
    st.subheader("Aujourd'hui : journal d'état machine")
    tl = mes.machine_timeline()
    if tl.empty:
        st.info("Aucun événement machine aujourd'hui.")
    else:
        av = mes.availability_today()
        cols = st.columns(len(av))
        for col, (_, r) in zip(cols, av.iterrows()):
            col.metric(f"Disponibilité {r['nom']}", fmt_pct(r["Disponibilité"])
                       if pd.notna(r["Disponibilité"]) else "—")
        fig = px.timeline(tl, x_start="debut", x_end="fin", y="nom", color="etat",
                          color_discrete_map=core.STATE_COLORS, hover_data=["motif"],
                          title="États des postes depuis minuit")
        fig.update_layout(height=260, margin=dict(t=40, b=10), yaxis_title=None,
                          legend_title=None)
        st.plotly_chart(fig, width="stretch")
    st.subheader("TRS par poste (14 jours)")
    hc = st.columns(len(core.WORK_CENTERS))
    for col, wc in zip(hc, core.WORK_CENTERS.code):
        k = core.oee(STATE['history'][STATE['history'].poste == wc])
        ev = mes.machine_state(wc)
        with col.container(border=True):
            st.markdown(f"**{core.WC_NAME[wc]}** · {wc}  " + (chip(ev["etat"], core.STATE_COLORS[ev["etat"]]) if ev else ""),
                        unsafe_allow_html=True)
            st.metric("TRS", fmt_pct(k["TRS"]))
            for f in ["Disponibilité", "Performance", "Qualité"]:
                st.progress(min(float(k[f]), 1.0), text=f"{f} · {fmt_pct(k[f])}")
    with st.expander("Journal des événements machine (50 derniers)"):
        st.dataframe(mes.machine_events_log(), hide_index=True, width="stretch")
    st.subheader("Historique : 14 jours")
    st.latex(r"TRS = \frac{t_{marche}}{t_{requis}} \times "
             r"\frac{N_{total} \times t_{cycle}}{t_{marche}} \times \frac{N_{bonnes}}{N_{total}}")

    daily = (hf.groupby(["date", "poste"]).apply(lambda g: core.oee(g)["TRS"], include_groups=False)
             .rename("TRS").reset_index())
    daily["poste"] = daily.poste.map(core.WC_NAME)
    fig = px.line(daily, x="date", y="TRS", color="poste", markers=True,
                  title="TRS quotidien par poste")
    fig.update_yaxes(tickformat=".0%", range=[0.5, 1])
    fig.add_hline(y=0.85, line_dash="dot", annotation_text="Référence classe mondiale 85 %")
    st.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    pareto = dtf.groupby("cause").duree_min.sum().sort_values(ascending=False).reset_index()
    pareto["cumul"] = pareto.duree_min.cumsum() / pareto.duree_min.sum()
    fig2 = go.Figure()
    fig2.add_bar(x=pareto.cause, y=pareto.duree_min, name="Durée (min)")
    fig2.add_scatter(x=pareto.cause, y=pareto.cumul, name="Cumul", yaxis="y2", mode="lines+markers")
    fig2.update_layout(title="Pareto des arrêts", yaxis_title="minutes",
                       yaxis2=dict(overlaying="y", side="right", tickformat=".0%", range=[0, 1.05]),
                       legend=dict(orientation="h"))
    a.plotly_chart(fig2, width="stretch")
    by_wc = pd.DataFrame([{"poste": core.WC_NAME[w], **core.oee(hf[hf.poste == w])} for w in wcs])
    long = by_wc.melt(id_vars="poste", value_vars=["Disponibilité", "Performance", "Qualité"])
    fig3 = px.bar(long, x="poste", y="value", color="variable", barmode="group",
                  title="Facteurs du TRS par poste")
    fig3.update_yaxes(tickformat=".0%", range=[0.5, 1], title=None)
    b.plotly_chart(fig3, width="stretch")

    st.subheader("Temps réels vs gamme (unités produites dans le MES)")
    rows = []
    for s in mes.steps.values():
        if s["status"] == "Termine" and s["debut"] and s["fin"]:
            rows.append({"operation": s["operation"], "poste": core.WC_NAME[s["poste"]],
                         "reel_min": (s["fin"] - s["debut"]).total_seconds() / 60})
    if rows:
        real = pd.DataFrame(rows).groupby(["operation", "poste"]).reel_min.mean().reset_index()
        real = real.merge(core.ROUTING[["operation", "duree_std_min"]], on="operation")
        st.dataframe(real, hide_index=True, width="stretch",
                     column_config={"reel_min": st.column_config.NumberColumn("Réel moyen (min)", format="%.2f"),
                                    "duree_std_min": "Standard gamme (min)"})


def page_trace() -> None:
    st.header("Traçabilité et généalogie")
    ids = [u["unit_id"] for u in mes.units]
    c1, c2 = st.columns(2)
    uid = c1.selectbox("Numéro de série de l'unité", ids) if ids else None
    lot = c2.selectbox("Recherche aval par lot de composant", ["—"] + sorted(core.BOM.lot))
    if lot != "—":
        g = pd.DataFrame(mes.genealogy)
        hits = g[g.lot == lot] if not g.empty else g
        st.subheader(f"Unités contenant le lot {lot}")
        if hits.empty:
            st.info("Aucune unité n'a encore consommé ce lot.")
        else:
            st.dataframe(hits, hide_index=True, width="stretch")
    if not uid:
        return
    u = next(x for x in mes.units if x["unit_id"] == uid)
    st.subheader(f"Unité {uid}")
    st.write(f"OF {u['order_number']} · {u['material']} · état : **{u['etat']}** · "
             f"lancée le {u['lance_le']:%Y-%m-%d %H:%M}")
    steps = pd.DataFrame([s for (i, _), s in mes.steps.items() if i == uid])
    steps["poste"] = steps.poste.map(core.WC_NAME)
    st.dataframe(steps.drop(columns=["unit_id"]), hide_index=True, width="stretch")
    done = steps.dropna(subset=["debut", "fin"])
    if not done.empty:
        done = done.copy()
        done["fin"] = done.apply(lambda r: r.fin if r.fin > r.debut else
                                 r.debut + pd.Timedelta(seconds=5), axis=1)
        fig = px.timeline(done, x_start="debut", x_end="fin", y="operation", color="poste",
                          title="Chronologie des opérations")
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(fig, width="stretch")
    g = pd.DataFrame([x for x in mes.genealogy if x["unit_id"] == uid])
    st.subheader("Composants et lots consommés")
    if g.empty:
        st.info("Composants consommés à la fin de l'opération 0010 (Material staging).")
    else:
        st.dataframe(g.drop(columns=["unit_id"]), hide_index=True, width="stretch")
    insp = [x for x in mes.inspections if x["unit_id"] == uid]
    if insp:
        st.subheader("Résultats de contrôle qualité")
        st.dataframe(pd.DataFrame(insp), hide_index=True, width="stretch")


def page_quality() -> None:
    st.header("Qualité")
    hist = STATE['qc_history']
    live = pd.DataFrame(mes.inspections)
    data = pd.concat([hist, live], ignore_index=True) if not live.empty else hist
    data = data.dropna(subset=["couple_Nm"]).sort_values("horodatage")
    total = len(data)
    nc = int((data.verdict == "Non conforme").sum())
    c = st.columns(4)
    c[0].metric("Unités contrôlées", total)
    c[1].metric("Taux de conformité", fmt_pct(1 - nc / total) if total else "—")
    c[2].metric("Non-conformités ouvertes",
                sum(n["statut"] == "Ouverte" for n in mes.nonconformities))
    cpk = core.capability(data.couple_Nm, 30, 45)
    c[3].metric("Cpk couple pédales", f"{cpk:.2f}" if cpk else "—",
                help="Cpk ≥ 1,33 : procédé capable.")

    tab1, tab2, tab3, tab4 = st.tabs(["Cartes de contrôle", "Pareto des défauts",
                                      "Non-conformités", "Inspection libre"])
    with tab4:
        fi = pd.DataFrame(mes.free_inspections)
        k = st.columns(3)
        k[0].metric("Inspections", len(fi))
        k[1].metric("Conformes", int((fi.resultat == "Conforme").sum()) if not fi.empty else 0)
        k[2].metric("Non conformes", int((fi.resultat == "Non conforme").sum()) if not fi.empty else 0)
        l, r = st.columns([3, 2])
        with r.form("free_insp"):
            st.markdown("**Nouvelle inspection**")
            of_list = list(mes.orders.order_number) if not mes.orders.empty else []
            f_of = st.selectbox("OF", of_list)
            f_car = st.text_input("Caractéristique", placeholder="ex. Diamètre du tube (mm)")
            x1, x2, x3 = st.columns(3)
            f_min = x1.number_input("Min", value=None, format="%.3f")
            f_max = x2.number_input("Max", value=None, format="%.3f")
            f_val = x3.number_input("Mesure", value=0.0, format="%.3f")
            f_def = st.number_input("Quantité défectueuse", 0, 10_000, 0)
            f_notes = st.text_area("Notes")
            if st.form_submit_button("Enregistrer l'inspection", type="primary"):
                if not f_of or not f_car:
                    st.error("Choisissez un OF et une caractéristique.")
                else:
                    res = mes.add_inspection(f_of, f_car, f_min, f_max, f_val, f_def,
                                             f_notes, USER["name"])
                    flash(f"Inspection enregistrée : {res}.",
                          "success" if res == "Conforme" else "warning")
                    rerun()
        if fi.empty:
            l.info("Aucune inspection libre. Le résultat est calculé à partir des limites "
                   "min/max et de la quantité défectueuse.")
        else:
            fi = fi.iloc[::-1].copy()
            fi["resultat"] = fi.resultat.map(lambda r: ("🟢 " if r == "Conforme" else "🔴 ") + r)
            l.dataframe(fi, hide_index=True, width="stretch")
    with tab1:
        st.caption("Carte des valeurs individuelles (I-MR). Historique simulé de 14 jours + "
                   "contrôles saisis pendant la session. Points rouges : hors limites de "
                   "contrôle ou de spécification.")
        for key, spec in core.QC_SPECS.items():
            v = data[key].astype(float).reset_index(drop=True)
            lim = core.control_limits(v)
            out = (v > lim["lcs"]) | (v < lim["lci"])
            if spec["usl"] is not None:
                out |= v > spec["usl"]
            if spec["lsl"] is not None:
                out |= v < spec["lsl"]
            fig = go.Figure()
            fig.add_scatter(x=data.horodatage, y=v, mode="lines+markers", name="Mesure",
                            marker=dict(color=["#d62728" if o else "#1f6feb" for o in out]))
            fig.add_hline(y=lim["moyenne"], line_color="gray", annotation_text="Moyenne")
            fig.add_hline(y=lim["lcs"], line_dash="dash", line_color="orange",
                          annotation_text="LCS")
            fig.add_hline(y=lim["lci"], line_dash="dash", line_color="orange",
                          annotation_text="LCI")
            if spec["usl"] is not None:
                fig.add_hline(y=spec["usl"], line_color="#d62728", annotation_text="LSS")
            if spec["lsl"] is not None:
                fig.add_hline(y=spec["lsl"], line_color="#d62728", annotation_text="LIS")
            fig.update_layout(title=spec["label"], height=320, showlegend=False,
                              margin=dict(t=40, b=20))
            st.plotly_chart(fig, width="stretch")
            last8 = v.tail(8)
            if len(last8) == 8 and ((last8 > lim["moyenne"]).all() or (last8 < lim["moyenne"]).all()):
                st.warning(f"{spec['label']} : 8 points consécutifs du même côté de la "
                           "moyenne, dérive probable du procédé.")
    with tab2:
        d = data[data.defaut.notna()]
        if d.empty:
            st.info("Aucun défaut enregistré.")
        else:
            p = d.defaut.value_counts().rename_axis("code").reset_index(name="nombre")
            p["défaut"] = p.code.map(lambda x: f"{x} – {core.DEFECT_CODES.get(x, '')}")
            p["cumul"] = p.nombre.cumsum() / p.nombre.sum()
            fig = go.Figure()
            fig.add_bar(x=p["défaut"], y=p.nombre, name="Nombre")
            fig.add_scatter(x=p["défaut"], y=p.cumul, yaxis="y2", name="Cumul",
                            mode="lines+markers")
            fig.update_layout(title="Pareto des défauts", yaxis2=dict(
                overlaying="y", side="right", tickformat=".0%", range=[0, 1.05]),
                legend=dict(orientation="h"))
            st.plotly_chart(fig, width="stretch")
    with tab3:
        if not mes.nonconformities:
            st.info("Aucune non-conformité dans cette session. Déclarez une unité non "
                    "conforme au poste Contrôle qualité.")
        for n in mes.nonconformities[::-1]:
            with st.container(border=True):
                a, b = st.columns([3, 2])
                a.markdown(f"**{n['nc_id']}** · unité {n['unit_id']} · OF {n['OF']}")
                a.write(f"{n['defaut']} – {n['libelle']} · détectée le "
                        f"{n['detectee_le']:%Y-%m-%d %H:%M} par {n['operateur']}")
                if n["statut"] == "Ouverte":
                    with b.form(f"nc_{n['nc_id']}"):
                        dec = st.selectbox("Décision", ["Rebut", "Retouche",
                                                        "Dérogation", "Retour fournisseur"])
                        com = st.text_input("Analyse / action corrective")
                        if st.form_submit_button("Clôturer"):
                            mes.close_nc(n["nc_id"], dec, com)
                            rerun()
                else:
                    b.success(f"Clôturée · {n['decision']}")
                    if n["commentaire"]:
                        b.caption(n["commentaire"])


def page_reports() -> None:
    st.header("Rapports et exports")
    steps = pd.DataFrame(mes.steps.values())
    done = steps[steps.status == "Termine"].dropna(subset=["fin"]) if not steps.empty else steps
    st.subheader("Production par heure (unités terminées à la dernière opération)")
    if done.empty:
        st.info("Aucune étape terminée.")
    else:
        last = done[done.operation == core.LAST_OPERATION].copy()
        if last.empty:
            st.caption("Aucune unité n'a encore atteint l'opération finale.")
        else:
            last["heure"] = pd.to_datetime(last.fin).dt.floor("h")
            per_h = last.groupby("heure").size().rename("unités").reset_index()
            fig = px.bar(per_h, x="heure", y="unités", title="Sorties de ligne par heure")
            st.plotly_chart(fig, width="stretch")
        ops = done.copy()
        ops["poste"] = ops.poste.map(core.WC_NAME)
        ops["duree_min"] = (pd.to_datetime(ops.fin) - pd.to_datetime(ops.debut)).dt.total_seconds() / 60
        by_op = ops.groupby(["poste", "operateur"]).agg(
            etapes=("operation", "count"), duree_moy_min=("duree_min", "mean")).reset_index()
        st.subheader("Activité par poste et par opérateur")
        st.dataframe(by_op, hide_index=True, width="stretch",
                     column_config={"duree_moy_min": st.column_config.NumberColumn(
                         "Durée moyenne (min)", format="%.2f")})

    st.subheader("Exports CSV")
    def csv(df: pd.DataFrame) -> bytes:
        return df.to_csv(index=False).encode("utf-8-sig")
    exports = {
        "ordres_fabrication.csv": mes.orders,
        "etapes_atelier.csv": steps,
        "unites.csv": pd.DataFrame(mes.units),
        "controles_qualite.csv": pd.DataFrame(mes.inspections),
        "non_conformites.csv": pd.DataFrame(mes.nonconformities),
        "arrets_declares.csv": pd.DataFrame(mes.downtimes),
        "genealogie.csv": pd.DataFrame(mes.genealogy),
        "file_envoi_sap.csv": pd.DataFrame(
            [{**{k: v for k, v in m.items() if k != "payload"}, **m["payload"]}
             for m in mes.outbound]),
    }
    cols = st.columns(4)
    for i, (fname, df) in enumerate(exports.items()):
        cols[i % 4].download_button(f"⬇ {fname} ({len(df)})", csv(df), file_name=fname,
                                    mime="text/csv", disabled=df.empty, width="stretch")


def page_integration() -> None:
    st.header("Supervision de l'intégration SAP")
    st.caption("Principe « stocker puis transmettre » : l'étape est terminée dans le MES avant "
               "l'appel à SAP. Chaque message porte une clé d'idempotence (GUID) : un renvoi "
               "ne crée jamais de doublon. HTTP 400 = REFUS (non retenté) ; autre erreur = "
               "ERREUR (reprise automatique, 20 messages par passage).")
    ob = pd.DataFrame(mes.outbound)
    if ob.empty:
        st.info("File vide.")
        return
    counts = ob.etat.value_counts()
    c = st.columns(5)
    for col, s in zip(c, ["OK", "EN ATTENTE", "ENVOI", "ERREUR", "REFUS"]):
        col.metric(s, int(counts.get(s, 0)))
    a, b = st.columns(2)
    if a.button("Reprendre les envois en erreur", type="primary"):
        n = mes.retry_outbound()
        flash(f"{n} message(s) repris.", "info")
        rerun()
    states = b.multiselect("Filtrer par état", ["OK", "EN ATTENTE", "ENVOI", "ERREUR", "REFUS"],
                           default=["EN ATTENTE", "ERREUR", "REFUS"])
    view = ob[ob.etat.isin(states)] if states else ob
    view = view.assign(
        OF=view.payload.map(lambda p: p.get("order_number")),
        detail=view.payload.map(lambda p: (f"op. {p['operation']} · bonnes {p['good']} · rebut "
                                           f"{p['scrap']}" if "operation" in p else
                                           f"mvt {p['mvt']} · {p['material']} × {p['qty']} · "
                                           f"lot {p['batch']}")))
    st.dataframe(view[["cree_le", "type", "OF", "detail", "etat", "tentatives", "reponse",
                       "message_id"]].iloc[::-1], hide_index=True, width="stretch")

    st.subheader("Rapprochement atelier / SAP")
    d = mes.discrepancy()
    if not d.empty:
        bad = d[d.ecart != 0]
        if bad.empty:
            st.success("Écart nul sur toutes les opérations synchronisées.")
        else:
            st.warning(f"{len(bad)} opération(s) en écart (envois en attente ou synchronisation "
                       "à faire).")
            st.dataframe(bad[["order_number", "operation", "atelier_bonnes", "atelier_rebut",
                              "qty_confirmed", "qty_scrap", "ecart"]],
                         hide_index=True, width="stretch")
    with st.expander(f"Confirmations reçues par SAP ({len(sap.confirmations)}) — "
                     "BAPI_PRODORDCONF_CREATE_TT"):
        if sap.confirmations:
            st.dataframe(pd.DataFrame(sap.confirmations).drop(columns=["key"]).iloc[::-1],
                         hide_index=True, width="stretch")
    with st.expander(f"Mouvements de stock reçus par SAP ({len(sap.goods_movements)}) — "
                     "BAPI_GOODSMVT_CREATE"):
        if sap.goods_movements:
            st.dataframe(pd.DataFrame(sap.goods_movements).drop(columns=["key"]).iloc[::-1],
                         hide_index=True, width="stretch")


def page_admin() -> None:
    st.header("Administration")
    st.subheader("Comptes et rôles")
    if DEMO_ACCOUNTS:
        st.warning("Comptes de démonstration actifs. Pour de vrais comptes, ajoutez une "
                   "section [users] dans les Secrets (voir README).")
    st.dataframe(pd.DataFrame([{"identifiant": k, "nom": v["name"],
                                "rôle": auth.ROLES[v["role"]], "badge": v.get("badge")}
                               for k, v in USERS.items()]), hide_index=True, width="stretch")
    acc = pd.DataFrame([{"écran": p, **{auth.ROLES[r]: ("✓" if p in auth.allowed_pages(r, PAGES)
                                                       else "") for r in auth.ROLES}}
                        for p in PAGES])
    with st.expander("Matrice des droits par écran"):
        st.dataframe(acc, hide_index=True, width="stretch")
    with st.expander("Générer l'empreinte d'un mot de passe (pour les Secrets)"):
        pw = st.text_input("Mot de passe", type="password", key="hash_pw")
        if pw:
            st.code(f'password_sha256 = "{auth.sha256(pw)}"', language="toml")
    st.subheader("Journal d'audit")
    if mes.audit:
        st.dataframe(pd.DataFrame(mes.audit[::-1]), hide_index=True, width="stretch")
    st.subheader("Données")
    path = SHARED["store"].path
    st.caption(f"État partagé enregistré dans {path.name} "
               f"({path.stat().st_size / 1024:.0f} Ko). Il est commun à tous les utilisateurs "
               "et survit aux rechargements, mais pas à un redémarrage du serveur Streamlit."
               if path.exists() else "État non encore enregistré.")
    if st.button("Réinitialiser la démonstration", type="primary"):
        reset_state()
        STATE["mes"].log(USER["login"], "Réinitialisation des données")
        flash("Données réinitialisées.", "info")
        rerun()


def page_about() -> None:
    st.header("À propos du prototype")
    st.markdown("""
**MES-S4I** est un démonstrateur de l'application MES proposée à partir du projet de maîtrise
*Développement d'une application pour l'intégration de SAP S/4HANA avec Ignition dans le
contexte de l'industrie 4.0* (ÉTS, 2026).

- **Simulé** : SAP S/4HANA (OF, service OData, BAPI de confirmation et de mouvement de stock),
  la passerelle Ignition (minuterie de synchronisation, file d'envoi), les automates.
- **Fidèle au rapport** : gamme de 11 opérations du vélo DXTR1034, postes ASSY1000, INSP1000,
  PACK1000, unités sérialisées, ordre de gamme imposé, rebut au contrôle qualité, séparation
  état métier / état de transmission, refus HTTP 400 non retentés.
- **Ajouts de la proposition MES** : clé d'idempotence, mouvements de stock 261/101,
  généalogie par lot, connexion par badge, instructions de travail, plans de contrôle avec
  cartes MSP et Cpk, gestion des non-conformités, déclaration d'arrêts, appels andon, TRS,
  alertes, rapports et exports CSV, simulateur de production.

**Scénarios à essayer**
1. Créer un OF dans le simulateur SAP, synchroniser, puis le lancer.
2. Au poste Assemblage, démarrer puis terminer des opérations.
3. Couper « SAP Gateway disponible », terminer une opération : elle reste en ERREUR dans la
   file. Réactiver SAP puis synchroniser : elle est transmise une seule fois.
4. Au poste Contrôle qualité, déclarer une unité non conforme : elle sort de la ligne et SAP
   reçoit le rebut.
5. Faire un TECO dans SAP puis terminer une opération : SAP refuse (HTTP 400, REFUS).
6. Dans *Lancement des OF*, produire d'un clic toutes les unités d'un OF, puis consulter
   *Qualité* (cartes de contrôle, Pareto, non-conformités) et *Rapports et exports*.
7. Au poste, déclarer un arrêt (il entre dans le Pareto du TRS) ou lancer un appel andon
   (alerte en haut de page et sur la *Vue de ligne*).
""")


{
    "Vue d'ensemble": page_overview,
    "Tableau de bord des OF": page_dashboard,
    "Lancement des OF": page_launch,
    "Poste de travail": page_workstation,
    "Vue de ligne": page_line,
    "Performance TRS": page_oee,
    "Qualité": page_quality,
    "Traçabilité": page_trace,
    "Rapports et exports": page_reports,
    "Supervision de l'intégration": page_integration,
    "À propos": page_about,
    "Administration": page_admin,
}[page]()
save_state()
