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

import mes_core as core
from sap_odata import SapODataClient

st.set_page_config(page_title="MES-S4I · prototype", page_icon="🏭", layout="wide")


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


def init_state(reset: bool = False) -> None:
    if reset or "mes" not in st.session_state:
        st.session_state.mes = build_real() if REAL_MODE else core.build_demo()
        st.session_state.history, st.session_state.downtimes = core.simulate_history()
        st.session_state.flash = None


init_state()
mes: core.Mes = st.session_state.mes
sap: core.SapSimulator = mes.sap


def flash(msg: str, kind: str = "success") -> None:
    st.session_state.flash = (kind, msg)


def fmt_pct(x: float) -> str:
    return f"{x * 100:.1f} %"


# ---------------------------------------------------------------------------
# Barre latérale : navigation et simulateur SAP
# ---------------------------------------------------------------------------
PAGES = [
    "Tableau de bord des OF",
    "Lancement des OF",
    "Poste de travail",
    "Vue de ligne",
    "Performance TRS",
    "Traçabilité",
    "Supervision de l'intégration",
    "À propos",
]

with st.sidebar:
    st.title("🏭 MES-S4I")
    st.caption("Prototype MES intégré SAP S/4HANA – Ignition · cas Global Bike, division DL00")
    page = st.radio("Écran", PAGES, label_visibility="collapsed")

    st.divider()
    if REAL_MODE:
        st.subheader("SAP S/4HANA réel")
        st.caption(f"Service : {SAP_CFG['base_url']} · mandant {SAP_CFG.get('client', '110')}")
        sap.available = st.toggle("Connexion SAP active", value=sap.available,
                                  help="Désactivez pour tester la reprise : les déclarations "
                                       "restent dans la file d'envoi.")
        if st.button("Tester la connexion", width="stretch"):
            flash(sap.ping(), "info")
            st.rerun()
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
        st.rerun()

    if not REAL_MODE:
        with st.expander("CO01 : créer un OF dans SAP"):
            mat = st.selectbox("Article", list(core.MATERIALS),
                               format_func=lambda m: f"{m} – {core.MATERIALS[m]}")
            qty = st.number_input("Quantité (EA)", 1, 10, 3)
            rel = st.checkbox("Libérer immédiatement (REL)", value=True)
            if st.button("Créer l'OF", width="stretch"):
                n = sap.create_order(mat, qty, release=rel)
                flash(f"OF {n} créé dans SAP. Il apparaîtra dans le MES à la prochaine "
                      "synchronisation.", "info")
                st.rerun()
        with st.expander("CO02 : libérer / clôturer (TECO)"):
            nums = list(sap.orders)
            sel = st.selectbox("OF", nums, key="sap_of")
            c1, c2 = st.columns(2)
            if c1.button("Libérer", width="stretch"):
                sap.release(sel)
                flash(f"OF {sel} libéré dans SAP.", "info")
                st.rerun()
            if c2.button("TECO", width="stretch"):
                sap.teco(sel)
                flash(f"OF {sel} clôturé techniquement dans SAP.", "info")
                st.rerun()
    st.divider()
    if st.button("Réinitialiser la démonstration", width="stretch"):
        init_state(reset=True)
        st.rerun()

if st.session_state.flash:
    kind, msg = st.session_state.flash
    getattr(st, kind)(msg)
    st.session_state.flash = None


# ---------------------------------------------------------------------------
# Écrans
# ---------------------------------------------------------------------------
def page_dashboard() -> None:
    st.header("Tableau de bord des ordres de fabrication")
    st.caption("Copie locale des OF lus dans SAP (service OData Z_E1_034_PRODORD_SRV). "
               "Les écrans lisent uniquement la base MES, jamais SAP.")
    o = mes.orders.copy()
    if o.empty:
        st.info("Aucun OF synchronisé.")
        return
    units = pd.DataFrame(mes.units)
    disc = mes.discrepancy()
    ecart = disc.groupby("order_number").ecart.apply(lambda s: s.abs().sum()) if not disc.empty else {}
    o["unités lancées"] = [int((units.order_number == n).sum()) if not units.empty else 0
                           for n in o.order_number]
    o["avancement"] = (o.qty_confirmed + o.qty_scrap) / o.qty_planned
    o["écart atelier/SAP"] = [int(ecart.get(n, 0)) for n in o.order_number]
    o["article"] = o.material.map(lambda m: f"{m} – {core.MATERIALS.get(m, '')}")

    c = st.columns(4)
    c[0].metric("OF dans le MES", len(o))
    c[1].metric("OF libérés (REL/PCNF)", int(o.status.isin(["REL", "PCNF"]).sum()))
    c[2].metric("Unités en cours", int((units.etat == "En cours").sum()) if not units.empty else 0)
    pending = sum(m["etat"] in ("EN ATTENTE", "ERREUR") for m in mes.outbound)
    c[3].metric("Envois en attente vers SAP", pending)

    st.dataframe(
        o[["order_number", "article", "status"] + (["status_text"] if "status_text" in o else []) + [ "qty_planned", "qty_confirmed", "qty_scrap",
           "unités lancées", "avancement", "écart atelier/SAP", "start_date", "end_date"]],
        hide_index=True, width="stretch",
        column_config={
            "order_number": "OF", "status": "Statut SAP", "status_text": "Statuts système", "qty_planned": "Prévu",
            "qty_confirmed": "Confirmé", "qty_scrap": "Rebut",
            "avancement": st.column_config.ProgressColumn("Avancement", min_value=0,
                                                          max_value=1, format="percent"),
            "start_date": "Début prévu", "end_date": "Fin prévue",
        })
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
    to_launch = launchable[~launchable.order_number.isin(launched)]
    left, right = st.columns([1, 2])
    with left:
        st.subheader("OF libérés à lancer")
        if to_launch.empty:
            st.info("Aucun OF libéré en attente de lancement. Créez-en un dans le "
                    "simulateur SAP puis synchronisez.")
        for _, r in to_launch.iterrows():
            with st.container(border=True):
                st.markdown(f"**OF {r.order_number}** · {r.material} · {r.qty_planned} EA")
                if st.button("Lancer sur la ligne", key=f"launch_{r.order_number}"):
                    n = mes.launch(r.order_number)
                    flash(f"OF {r.order_number} lancé : {n} unité(s) créée(s).")
                    st.rerun()
        not_rel = o[o.status == "CRTD"]
        if not not_rel.empty:
            st.caption("Non libérés dans SAP (CRTD) : " + ", ".join(not_rel.order_number))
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
    wc = c1.selectbox("Poste", core.WORK_CENTERS.code,
                      format_func=lambda c: f"{core.WC_NAME[c]} ({c})")
    badge = c2.text_input("Badge opérateur (démo : 1001 à 1004)", value="1001" if wc == "ASSY1000"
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
            key = f"{s.unit_id}_{s.operation}"
            if s.status == "A faire":
                if b.button("▶ Démarrer", key=f"start_{key}", width="stretch",
                            type="primary"):
                    mes.start_step(s.unit_id, s.operation, name)
                    st.rerun()
                if b.button("⚡ Simuler un signal automate (début)", key=f"plc_{key}",
                            width="stretch"):
                    mes.start_step(s.unit_id, s.operation, name, source="Automate (OPC UA)")
                    st.rerun()
            elif s.operation == core.QC_OPERATION:
                with b.form(f"qc_{key}"):
                    torque = st.number_input("Couple de serrage pédales (N·m)", 20.0, 50.0, 35.0)
                    brake = st.number_input("Distance de freinage à 20 km/h (m)", 1.0, 10.0, 4.2)
                    verdict = st.radio("Verdict", ["Conforme", "Non conforme"], horizontal=True)
                    defect = st.selectbox("Code de défaut (si non conforme)",
                                          list(core.DEFECT_CODES),
                                          format_func=lambda d: f"{d} – {core.DEFECT_CODES[d]}")
                    if st.form_submit_button("Valider le contrôle", type="primary"):
                        auto_nc = torque < 30 or brake > 6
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
                        st.rerun()
            else:
                b.caption(f"Démarré à {s.debut:%H:%M:%S} · source : {s.source}")
                if b.button("■ Terminer", key=f"end_{key}", width="stretch",
                            type="primary"):
                    res = mes.finish_step(s.unit_id, s.operation)
                    flash(f"Opération {s.operation} terminée pour {s.unit_id}. {res}")
                    st.rerun()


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
    h = st.session_state.history
    for col, (wc, state, busy, q) in zip(cols, rows):
        with col.container(border=True):
            st.markdown(f"### {colors[state]} {wc.nom}")
            st.caption(wc.code)
            st.markdown(f"**{state}**")
            if not busy.empty:
                st.write("Unité : " + ", ".join(busy.unit_id))
            st.write(f"File : {len(q)} unité(s)")
            last = h[(h.poste == wc.code) & (h.date == h.date.max())]
            st.metric("TRS dernier jour", fmt_pct(core.oee(last)["TRS"]))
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
    h, dt = st.session_state.history, st.session_state.downtimes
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
        st.rerun()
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
  généalogie par lot, connexion par badge, plans de contrôle, TRS, vue andon, rapprochement.

**Scénarios à essayer**
1. Créer un OF dans le simulateur SAP, synchroniser, puis le lancer.
2. Au poste Assemblage, démarrer puis terminer des opérations.
3. Couper « SAP Gateway disponible », terminer une opération : elle reste en ERREUR dans la
   file. Réactiver SAP puis synchroniser : elle est transmise une seule fois.
4. Au poste Contrôle qualité, déclarer une unité non conforme : elle sort de la ligne et SAP
   reçoit le rebut.
5. Faire un TECO dans SAP puis terminer une opération : SAP refuse (HTTP 400, REFUS).
""")


{
    "Tableau de bord des OF": page_dashboard,
    "Lancement des OF": page_launch,
    "Poste de travail": page_workstation,
    "Vue de ligne": page_line,
    "Performance TRS": page_oee,
    "Traçabilité": page_trace,
    "Supervision de l'intégration": page_integration,
    "À propos": page_about,
}[page]()
