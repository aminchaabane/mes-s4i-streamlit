"""Écrans de MES-S4I (hors poste opérateur, voir pod.py)."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import auth
import mes_core as core
import ui
from ctx import C
from i18n import _t, dialog, tv

PLOT = dict(template="plotly_white", font=dict(family="Inter, Segoe UI, sans-serif"),
            margin=dict(t=48, b=24, l=8, r=8),
            colorway=[ui.BLUE, ui.GREEN, ui.ORANGE, "#5d36ff", ui.RED, ui.GREY])


def _plot(fig, **kw):
    fig.update_layout(**PLOT, **kw)
    st.plotly_chart(fig, width="stretch")


def _can(*roles) -> bool:
    return C.ROLE in roles


# ---------------------------------------------------------------------------
# Dialogues de confirmation
# ---------------------------------------------------------------------------
@dialog("Mettre l'OF en attente")
def hold_dialog(order: str) -> None:
    st.write(_t("Les unités de l'OF **{0}** disparaîtront des postes jusqu'à la reprise.", (order)))
    why = st.text_input(_t("Motif"), placeholder=_t("ex. attente de composants"))
    if st.button(_t("Mettre en attente"), type="primary", disabled=not why):
        C.mes.hold(order, why)
        C.mes.log(C.USER["login"], _t("OF {0} mis en attente : {1}", (order), (why)))
        ui.notify(_t("OF {0} en attente.", (order)), "warning")
        C.rerun()


@dialog("Confirmation globale de l'OF (CO15)")
def confirm_dialog(order: str, open_qty: int) -> None:
    st.write(_t("Confirmation d'en-tête pour l'OF **{0}**, non suivi unité par unité.", (order)))
    qty = st.number_input(_t("Quantité bonne"), 1, max(open_qty, 1), max(open_qty, 1))
    final = st.checkbox(_t("Confirmation finale (l'OF passera au statut CNF)"))
    if final:
        st.warning(_t("Une confirmation finale ne peut être annulée que dans SAP (CO13)."))
    if st.button(_t("Envoyer à SAP"), type="primary"):
        with st.spinner(_t("Appel du service OData…")):
            res = C.mes.confirm_order(order, qty, final)
        C.mes.log(C.USER["login"], _t("Confirmation globale OF {0} : {1}", (order), (qty)))
        ui.notify(res, "info")
        C.rerun()


@dialog("Clôturer la non-conformité")
def nc_close_dialog(nc: dict) -> None:
    st.write(_t("**{0}** · SFC {1} · {2} – {3}", (nc['nc_id']), (nc['unit_id']), (nc['defaut']), (nc['libelle'])))
    dec = st.selectbox(_t("Décision"), ["Rebut", "Retouche", "Dérogation", "Retour fournisseur"],
                       format_func=tv)
    com = st.text_area(_t("Analyse et action corrective"))
    if st.button(_t("Clôturer"), type="primary", disabled=not com):
        C.mes.close_nc(nc["nc_id"], dec, com)
        C.mes.log(C.USER["login"], _t("{0} clôturée : {1}", (nc['nc_id']), (dec)))
        ui.notify(_t("{0} clôturée ({1}).", (nc['nc_id']), (dec)))
        C.rerun()


@dialog("Réinitialiser les données")
def reset_dialog() -> None:
    st.warning(_t("Toutes les données de démonstration (OF lancés, déclarations, file d'envoi, journal) seront remplacées pour tous les utilisateurs."))
    if st.button(_t("Réinitialiser"), type="primary"):
        C.reset()
        C.mes.log(C.USER["login"], _t("Réinitialisation des données"))
        ui.notify(_t("Données réinitialisées."), "info")
        C.rerun()


# ---------------------------------------------------------------------------
# Vue d'ensemble (rafraîchie automatiquement)
# ---------------------------------------------------------------------------
def page_overview() -> None:
    ui.page_header(_t("Vue d'ensemble de l'usine"),
                   _t("État en direct des OF, des postes et de la qualité · mise à jour toutes les 15 s"))
    _overview_body()


@st.fragment(run_every=15)
def _overview_body() -> None:
    mes = C.mes
    o = mes.orders
    units = pd.DataFrame(mes.units)
    launched = set(units.order_number) if not units.empty else set()
    running = set(units[units.etat == "En cours"].order_number) if not units.empty else set()
    released = o[o.status.isin(["REL", "PCNF"]) & ~o.order_number.isin(launched)] if not o.empty else o
    insp, free = pd.DataFrame(mes.inspections), pd.DataFrame(mes.free_inspections)
    n = len(insp) + len(free)
    fail = (int((insp.verdict == "Non conforme").sum()) if not insp.empty else 0) + \
        (int((free.resultat == "Non conforme").sum()) if not free.empty else 0)
    states = {wc: (mes.machine_state(wc) or {}).get("etat", "—") for wc in core.WORK_CENTERS.code}
    c = st.columns(5)
    c[0].metric(_t("OF en cours"), len(running - set(mes.holds)))
    c[1].metric(_t("OF libérés à lancer"), len(released))
    c[2].metric(_t("OF en attente"), len(mes.holds))
    c[3].metric(_t("Taux d'échec qualité"), ui.pct(fail / n) if n else "—")
    c[4].metric(_t("Postes en marche"), f"{sum(v == 'Marche' for v in states.values())}/{len(states)}")

    left, right = st.columns([2, 1])
    with left.container(border=True):
        st.markdown(_t("**OF prioritaires** · triés par priorité puis par date de début"))
        if not o.empty:
            t = o[~o.status.isin(["TECO"])].copy()
            t["priorité"] = t.order_number.map(mes.priority)
            t["_r"] = t["priorité"].map(core.PRIORITIES.index)
            t = t.sort_values(["_r", "start_date"]).head(8)
            t["status"] = [("En attente" if x in mes.holds else s) for x, s in
                           zip(t.order_number, t.status)]
            ui.STATUS_COLORS.setdefault("En attente", ui.ORANGE)
            t["material"] = t.material.map(lambda m: f"{m} – {tv(core.MATERIALS.get(m, ''))}")
            ui.table(t[["order_number", "priorité", "material", "qty_planned", "status",
                        "start_date"]], status_cols=["priorité", "status"], key="ov_of")
    with right.container(border=True):
        st.markdown(_t("**Postes de travail** · état machine"))
        for wc in core.WORK_CENTERS.code:
            ev = mes.machine_state(wc)
            s = ev["etat"] if ev else "—"
            st.markdown(_t("<div style='display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #eaecee'><div><b>{0}</b><br><small>{1}</small></div><div>{2}{3}</div></div>", (tv(core.WC_NAME[wc])), (wc), (ui.chip(s)), ('<br><small>' + ev['motif'] + '</small>' if ev and ev['motif'] else '')), unsafe_allow_html=True)
    with st.container(border=True):
        hb = mes.heartbeat
        a, b, c2, d = st.columns([1, 1.4, 1, 1])
        ui.kv(a, _t("Intégration SAP"), _t("SAP réel") if C.REAL_MODE else _t("Simulation"))
        ui.kv(b, _t("Dernière synchronisation"),
              f"{hb['last_run']:%H:%M:%S} · {ui.chip(hb['result'])}" if hb else "—")
        ui.kv(c2, _t("Envois en attente"),
              sum(m["etat"] in ("EN ATTENTE", "ERREUR") for m in mes.outbound))
        d.markdown(_t("<div style='height:10px'></div>"), unsafe_allow_html=True)
        if d.button(_t("Tester le lien SAP"), width="stretch", key="ov_ping"):
            with st.spinner(_t("Test du service OData…")):
                msg = C.sap.ping() if C.REAL_MODE else (
                    _t("Simulateur SAP disponible.") if C.sap.available else _t("Simulateur SAP coupé."))
            ui.notify(msg, "info")
            C.rerun()


# ---------------------------------------------------------------------------
# Ordres de fabrication : tableau cliquable + panneau de détail
# ---------------------------------------------------------------------------
def page_orders() -> None:
    mes = C.mes
    ui.page_header(_t("Ordres de fabrication"),
                   _t("Copie locale des OF lus dans SAP (service OData Z_E1_034_PRODORD_SRV). Cliquez sur une ligne pour ouvrir le détail."))
    with st.container(border=True):
        f = st.columns([1, 1, 1.2, 1.6, 1.2])
        d_from = f[0].date_input(_t("Début à partir du"), value=None, key="f_from")
        d_to = f[1].date_input(_t("Début jusqu'au"), value=None, key="f_to")
        wc_f = f[2].selectbox(_t("Poste"), ["Tous"] + list(core.WORK_CENTERS.code), key="f_wc",
                              format_func=lambda c: _t("Tous les postes") if c == "Tous"
                              else tv(core.WC_NAME[c]))
        search = f[3].text_input(_t("Rechercher"), key="f_search", placeholder=_t("OF ou article"))
        f[4].markdown(_t("<div style='height:28px'></div>"), unsafe_allow_html=True)
        if f[4].button(_t("⬇ Lire dans SAP"), type="primary", width="stretch", key="pull"):
            with st.spinner(_t("Lecture des OF par OData…")):
                res = mes.sync()
            mes.log(C.USER["login"], _t("Synchronisation manuelle"))
            ui.notify(res, "info")
            C.rerun()
    o = mes.orders.copy()
    if o.empty:
        st.info(_t("Aucun OF synchronisé. Cliquez sur « Lire dans SAP »."))
        return
    if d_from:
        o = o[pd.to_datetime(o.start_date) >= pd.Timestamp(d_from)]
    if d_to:
        o = o[pd.to_datetime(o.start_date) <= pd.Timestamp(d_to)]
    if wc_f != "Tous" and not mes.operations.empty:
        o = o[o.order_number.isin(set(mes.operations[mes.operations.poste == wc_f].order_number))]
    if search:
        s = search.lower()
        o = o[o.order_number.str.contains(s) | o.material.str.lower().str.contains(s)
              | o.material.map(lambda m: tv(core.MATERIALS.get(m, "")).lower()).str.contains(s)]
    units = pd.DataFrame(mes.units)
    disc = mes.discrepancy()
    ecart = disc.groupby("order_number").ecart.apply(lambda x: x.abs().sum()) if not disc.empty else {}
    o["priorité"] = o.order_number.map(mes.priority)
    o["_r"] = o["priorité"].map(core.PRIORITIES.index)
    o = o.sort_values(["_r", "start_date", "order_number"]).drop(columns="_r").reset_index(drop=True)
    o["avancement"] = (o.qty_confirmed + o.qty_scrap) / o.qty_planned
    o["écart"] = [int(ecart.get(n, 0)) for n in o.order_number]
    o["mes"] = ["En attente" if n in mes.holds else ("Lancé" if not units.empty and
                (units.order_number == n).any() else "—") for n in o.order_number]
    ui.STATUS_COLORS.update({"En attente": ui.ORANGE, "Lancé": ui.BLUE})
    st.caption(f"{len(o)} OF")
    cols = ["order_number", "priorité", "material", "status", "mes", "qty_planned",
            "qty_confirmed", "qty_scrap", "avancement", "écart", "start_date", "end_date"]
    idx = ui.table(o[cols], status_cols=["priorité", "status", "mes"], key="of_table",
                   select=True, column_config={
                       "avancement": st.column_config.ProgressColumn(
                           _t("Avancement"), min_value=0, max_value=1, format="percent"),
                       "écart": st.column_config.NumberColumn(
                           _t("Écart atelier/SAP"), help=_t("Doit être 0 après synchronisation")),
                       "mes": "MES"})
    if idx is None:
        st.caption(_t("Sélectionnez un OF pour voir ses opérations, ses unités et les actions."))
    else:
        _order_detail(o.iloc[idx])
    if mes.updates_log:
        with st.expander(_t("Journal des changements détectés dans SAP ({0})", (len(mes.updates_log)))):
            ui.table(pd.DataFrame(mes.updates_log[::-1]), key="upd_log")


def _order_detail(r) -> None:
    mes = C.mes
    n = r.order_number
    with st.container(border=True):
        h = st.columns([3, 1.3, 1.3, 1.3, 1.3])
        h[0].markdown(f"### OF {n} &nbsp;{ui.chip(r.status)}{ui.chip(r['priorité'])}"
                      + (ui.chip(_t("En attente"), ui.ORANGE) if n in mes.holds else ""),
                      unsafe_allow_html=True)
        h[0].caption(_t("{0} – {1} · {2} EA · du {3} au {4}", (r.material), (tv(core.MATERIALS.get(r.material, ''))), (r.qty_planned), (r.start_date), (r.end_date))
                     + (_t(" · en attente : {0}", (mes.holds[n])) if n in mes.holds else ""))
        editable = _can("admin", "planificateur", "superviseur")
        if editable:
            p = h[1].selectbox(_t("Priorité"), core.PRIORITIES,
                               index=core.PRIORITIES.index(mes.priority(n)), key=f"prio_{n}",
                               format_func=tv)
            if p != mes.priority(n):
                mes.set_priority(n, p)
                mes.log(C.USER["login"], _t("Priorité de l'OF {0} : {1}", (n), (p)))
                ui.notify(_t("Priorité de l'OF {0} : {1}.", (n), (p)))
                C.rerun()
            h[2].markdown(_t("<div style='height:28px'></div>"), unsafe_allow_html=True)
            if n in mes.holds:
                if h[2].button(_t("▶ Reprendre"), width="stretch", key=f"unhold_{n}"):
                    mes.release_hold(n)
                    mes.log(C.USER["login"], _t("Reprise de l'OF {0}", (n)))
                    ui.notify(_t("OF {0} repris.", (n)))
                    C.rerun()
            elif h[2].button(_t("⏸ Mettre en attente"), width="stretch", key=f"hold_{n}"):
                hold_dialog(n)
            h[3].markdown(_t("<div style='height:28px'></div>"), unsafe_allow_html=True)
            launched = any(u["order_number"] == n for u in mes.units)
            if h[3].button(_t("⬆ Confirmer (CO15)"), width="stretch", key=f"conf_{n}",
                           disabled=launched or r.status not in ("REL", "PCNF"),
                           help=_t("Pour un OF non suivi unité par unité dans le MES.")):
                confirm_dialog(n, int(r.qty_planned - r.qty_confirmed))
            h[4].markdown(_t("<div style='height:28px'></div>"), unsafe_allow_html=True)
            if h[4].button(_t("🚀 Lancer"), width="stretch", key=f"launch_{n}",
                           disabled=launched or r.status not in ("REL", "PCNF")
                           or not _can("admin", "superviseur")):
                k = mes.launch(n)
                mes.log(C.USER["login"], _t("Lancement de l'OF {0}", (n)))
                ui.notify(_t("OF {0} lancé : {1} unité(s) créée(s).", (n), (k)))
                C.rerun()
        t1, t2, t3 = st.tabs([_t("Opérations SAP"), _t("Unités (SFC)"), _t("Confirmations")])
        with t1:
            ops = mes.operations[mes.operations.order_number == n]
            ui.table(ops.assign(poste=ops.poste.map(lambda c: tv(core.WC_NAME.get(c, c))))
                     .drop(columns=["order_number"]), key=f"ops_{n}")
        with t2:
            us = [u for u in mes.units if u["order_number"] == n]
            if not us:
                st.caption(_t("OF non lancé dans le MES."))
            else:
                rows = []
                for u in us:
                    done = sum(mes.steps[(u["unit_id"], o)]["status"] == "Termine"
                               for o in core.ROUTING.operation)
                    nxt = next((o for o in core.ROUTING.operation
                                if mes.steps[(u["unit_id"], o)]["status"] in ("A faire", "En cours")), "—")
                    rows.append({"unit_id": u["unit_id"], "etat": u["etat"],
                                 "progression": done / len(core.ROUTING),
                                 "operation": nxt, "lance_le": u["lance_le"]})
                ui.STATUS_COLORS.update({"Terminé": ui.GREEN})
                ui.table(pd.DataFrame(rows), status_cols=["etat"], key=f"units_{n}",
                         column_config={"progression": st.column_config.ProgressColumn(
                             _t("Gamme"), min_value=0, max_value=1, format="percent"),
                             "Opération": _t("Prochaine opération")})
        with t3:
            msgs = [m for m in mes.outbound if m["payload"].get("order_number") == n]
            ui.table(_outbound_df(msgs), status_cols=["etat"], key=f"msgs_{n}")


def _outbound_df(msgs: list) -> pd.DataFrame:
    if not msgs:
        return pd.DataFrame()
    rows = []
    for m in msgs:
        p = m["payload"]
        detail = (_t("op. {0} · bonnes {1} · rebut {2}", (p['operation']), (p['good']), (p['scrap']))
                  if m["type"] == "CONF_OPERATION" else
                  _t("OF · bonnes {0}", (p['good'])) + (_t(" · finale") if p.get("final") else "")
                  if m["type"] == "CONF_ORDER" else
                  _t("mvt {0} · {1} × {2} · lot {3}", (p['mvt']), (p['material']), (p['qty']), (p['batch'])))
        rows.append({"cree_le": m["cree_le"], "type": {"CONF_OPERATION": _t("Confirmation op."),
                                                       "CONF_ORDER": _t("Confirmation OF"),
                                                       "GOODS_MVT": _t("Mouvement de stock")}[m["type"]],
                     "OF": p.get("order_number"), "detail": detail, "etat": m["etat"],
                     "tentatives": m["tentatives"], "reponse": m["reponse"],
                     "message_id": m["message_id"]})
    return pd.DataFrame(rows[::-1])


# ---------------------------------------------------------------------------
# Lancement
# ---------------------------------------------------------------------------
def page_launch() -> None:
    mes = C.mes
    ui.page_header(_t("Lancement et séquencement"),
                   _t("Un OF de quantité N devient N unités sérialisées (SFC), lancées dans l'ordre de priorité."))
    o = mes.orders
    if o.empty:
        st.info(_t("Aucun OF synchronisé depuis SAP."))
        return
    launched = {u["order_number"] for u in mes.units}
    todo = o[o.status.isin(["REL", "PCNF"]) & ~o.order_number.isin(launched)].copy()
    todo["_r"] = todo.order_number.map(lambda n: core.PRIORITIES.index(mes.priority(n)))
    todo = todo.sort_values(["_r", "start_date"])
    left, right = st.columns([1.1, 1])
    with left:
        st.markdown(_t("**OF libérés à lancer ({0})**", (len(todo))))
        if todo.empty:
            st.info(_t("Aucun OF libéré en attente. Créez-en un dans le simulateur SAP puis synchronisez."))
        for _, r in todo.iterrows():
            with st.container(border=True):
                a, b = st.columns([3, 1])
                p = mes.priority(r.order_number)
                a.markdown(_t("{0} **OF {1}** · {2} · {3} EA", (ui.chip(p)), (r.order_number), (r.material), (r.qty_planned)), unsafe_allow_html=True)
                a.caption(_t("Début prévu {0} · statut SAP {1}", (r.start_date), (r.status))
                          + (_t(" · en attente MES") if r.order_number in mes.holds else ""))
                if b.button(_t("Lancer"), key=f"launch_{r.order_number}", type="primary",
                            width="stretch", disabled=r.order_number in mes.holds):
                    k = mes.launch(r.order_number)
                    mes.log(C.USER["login"], _t("Lancement de l'OF {0}", (r.order_number)))
                    ui.notify(_t("OF {0} lancé : {1} unité(s) créée(s).", (r.order_number), (k)))
                    C.rerun()
        crtd = o[o.status == "CRTD"]
        if not crtd.empty:
            st.caption(_t("Non libérés dans SAP (CRTD) : ") + ", ".join(crtd.order_number))
    with right:
        with st.container(border=True):
            st.markdown(_t("**Simuler la production**"))
            running = sorted({u["order_number"] for u in mes.units if u["etat"] == "En cours"})
            if C.REAL_MODE:
                st.caption(_t("Désactivé en mode SAP réel : la simulation enverrait des confirmations à SAP."))
            elif running:
                sim = st.selectbox(_t("OF en cours"), running, key="sim_of")
                rate = st.slider(_t("Taux de non-conformité au contrôle"), 0.0, 0.5, 0.1, 0.05)
                if st.button(_t("▶▶ Produire toutes les unités restantes"), type="primary",
                             width="stretch"):
                    with st.spinner(_t("Production simulée et envoi à SAP…")):
                        res = mes.simulate_run(sim, nc_rate=rate)
                    ui.notify(res + _t(" Synchronisez pour voir les quantités SAP."), "info")
                    C.rerun()
            else:
                st.caption(_t("Lancez un OF pour pouvoir simuler sa production."))
        with st.expander(_t("Nomenclature et gamme du DXTR1034")):
            ui.table(core.BOM, key="bom")
            r = core.ROUTING.copy()
            r["poste"] = r.poste.map(lambda c: f"{tv(core.WC_NAME[c])} ({c})")
            ui.table(r, key="routing")


# ---------------------------------------------------------------------------
# Vue de ligne (rafraîchie automatiquement)
# ---------------------------------------------------------------------------
def page_line() -> None:
    ui.page_header(_t("Vue de ligne (andon)"), _t("Écran mural · mise à jour toutes les 10 s"))
    _line_body()


@st.fragment(run_every=10)
def _line_body() -> None:
    mes = C.mes
    cols = st.columns(len(core.WORK_CENTERS))
    h = C.STATE["history"]
    for col, (_, wc) in zip(cols, core.WORK_CENTERS.iterrows()):
        q = mes.queue_for(wc.code)
        busy = q[q.status == "En cours"] if not q.empty else q
        ms = mes.machine_state(wc.code)
        with col.container(border=True):
            st.markdown(f"#### {wc.nom}")
            st.markdown((ui.chip(ms["etat"]) if ms else "") + f" <small>{wc.code}</small>",
                        unsafe_allow_html=True)
            a, b = st.columns(2)
            a.metric(_t("En cours"), len(busy))
            b.metric(_t("En file"), len(q))
            if not busy.empty:
                st.caption(_t("SFC : ") + ", ".join(busy.unit_id))
            last = h[(h.poste == wc.code) & (h.date == h.date.max())]
            st.progress(min(core.oee(last)["TRS"], 1.0),
                        text=_t("TRS dernier jour · {0}", ui.pct(core.oee(last)['TRS'])))
    calls = [c for c in mes.andon_calls if c["statut"] == "Ouvert"]
    if calls:
        st.markdown("#### " + _t("🚨 Appels andon ouverts"))
        for c in calls:
            a, b = st.columns([5, 1])
            waited = int((datetime.now() - c["appel_le"]).total_seconds() // 60)
            a.error(_t("**{0}** · {1} · {2} · depuis {3} min", (tv(core.WC_NAME.get(c['poste'], c['poste']))), (c['motif']), (c['operateur']), (waited)))
            if b.button(_t("Prendre en charge"), key=f"ack_{c['id']}", width="stretch",
                        disabled=C.ROLE == "operateur"):
                mes.acknowledge_andon(c["id"])
                mes.log(C.USER["login"], _t("Andon n° {0} pris en charge", (c['id'])))
                ui.notify(_t("Appel andon pris en charge."))
                C.rerun()
    if mes.units:
        st.markdown("#### " + _t("Avancement des SFC"))
        sym = {"Termine": "✔", "En cours": "●", "A faire": "·", "Rebut": "✖", "Annule": "–"}
        grid = []
        for u in mes.units:
            row = {"SFC": u["unit_id"], "État": u["etat"]}
            for op in core.ROUTING.operation:
                row[op] = sym[mes.steps[(u["unit_id"], op)]["status"]]
            grid.append(row)
        g = pd.DataFrame(grid)

        def color(v):
            return {"✔": f"color:{ui.GREEN};font-weight:700", "●": f"color:{ui.BLUE};font-weight:700",
                    "✖": f"color:{ui.RED};font-weight:700"}.get(v, "color:#a9b4be")
        st.dataframe(g.style.map(color, subset=list(core.ROUTING.operation)),
                     hide_index=True, width="stretch")
        st.caption(_t("✔ terminé · ● en cours · ✖ rebut · – annulé"))


# ---------------------------------------------------------------------------
# Performance TRS
# ---------------------------------------------------------------------------
def page_oee() -> None:
    mes = C.mes
    ui.page_header(_t("Performance : TRS (OEE)"),
                   _t("Disponibilité du jour d'après le journal d'état machine ; historique simulé de 14 jours (2 équipes de 450 min)."))
    tl = mes.machine_timeline()
    cards = st.columns(len(core.WORK_CENTERS))
    for col, wc in zip(cards, core.WORK_CENTERS.code):
        k = core.oee(C.STATE["history"][C.STATE["history"].poste == wc])
        ev = mes.machine_state(wc)
        with col.container(border=True):
            st.markdown(_t("**{0}** · {1} &nbsp;", (tv(core.WC_NAME[wc])), (wc)) + (ui.chip(ev["etat"]) if ev else ""),
                        unsafe_allow_html=True)
            st.metric(_t("TRS (14 jours)"), ui.pct(k["TRS"]))
            for f in ["Disponibilité", "Performance", "Qualité"]:
                st.progress(min(float(k[f]), 1.0), text=f"{tv(f)} · {ui.pct(k[f])}")
    if not tl.empty:
        fig = px.timeline(tl, x_start="debut", x_end="fin", y="nom", color="etat",
                          color_discrete_map=core.STATE_COLORS, hover_data=["motif"])
        _plot(fig, title=_t("États des postes aujourd'hui"), height=240, yaxis_title=None,
              legend_title=None)
    with st.expander(_t("Journal des événements machine (50 derniers)")):
        ui.table(mes.machine_events_log(), status_cols=["etat"], key="mev")

    h, dt = C.STATE["history"], C.STATE["downtimes"]
    if mes.downtimes:
        dt = pd.concat([dt, pd.DataFrame(mes.downtimes)[["date", "equipe", "poste", "cause",
                                                          "duree_min"]]], ignore_index=True)
    st.markdown("#### " + _t("Historique"))
    c1, c2 = st.columns(2)
    wcs = c1.multiselect(_t("Postes"), list(core.WORK_CENTERS.code), default=list(core.WORK_CENTERS.code),
                         format_func=lambda c: tv(core.WC_NAME[c]))
    shifts = c2.multiselect(_t("Équipes"), ["Jour", "Soir"], default=["Jour", "Soir"],
                            format_func=tv)
    hf = h[h.poste.isin(wcs) & h.equipe.isin(shifts)]
    dtf = dt[dt.poste.isin(wcs) & dt.equipe.isin(shifts)]
    if hf.empty:
        st.info(_t("Aucune donnée pour cette sélection."))
        return
    k = core.oee(hf)
    m = st.columns(4)
    for col, name in zip(m, ["TRS", "Disponibilité", "Performance", "Qualité"]):
        col.metric(tv(name), ui.pct(k[name]))
    daily = (hf.groupby(["date", "poste"]).apply(lambda g: core.oee(g)["TRS"], include_groups=False)
             .rename("TRS").reset_index())
    daily["poste"] = daily.poste.map(core.WC_NAME).map(tv)
    fig = px.line(daily, x="date", y="TRS", color="poste", markers=True)
    fig.update_yaxes(tickformat=".0%", range=[0.5, 1], title=None)
    fig.add_hline(y=0.85, line_dash="dot", annotation_text=_t("Cible 85 %"))
    _plot(fig, title=_t("TRS quotidien par poste"), legend_title=None, xaxis_title=None)
    a, b = st.columns(2)
    with a:
        pareto = dtf.groupby("cause").duree_min.sum().sort_values(ascending=False).reset_index()
        pareto["cause"] = pareto.cause.map(tv)
        pareto["cumul"] = pareto.duree_min.cumsum() / pareto.duree_min.sum()
        fig2 = go.Figure()
        fig2.add_bar(x=pareto.cause, y=pareto.duree_min, name=_t("Durée (min)"), marker_color=ui.BLUE)
        fig2.add_scatter(x=pareto.cause, y=pareto.cumul, name=_t("Cumul"), yaxis="y2",
                         mode="lines+markers", marker_color=ui.ORANGE)
        _plot(fig2, title=_t("Pareto des arrêts"), yaxis_title="minutes", legend=dict(orientation="h"),
              yaxis2=dict(overlaying="y", side="right", tickformat=".0%", range=[0, 1.05]))
    with b:
        by = pd.DataFrame([{"poste": tv(core.WC_NAME[w]), **core.oee(hf[hf.poste == w])} for w in wcs])
        long = by.melt(id_vars="poste", value_vars=["Disponibilité", "Performance", "Qualité"])
        long["variable"] = long.variable.map(tv)
        fig3 = px.bar(long, x="poste", y="value", color="variable", barmode="group")
        fig3.update_yaxes(tickformat=".0%", range=[0.5, 1], title=None)
        _plot(fig3, title=_t("Facteurs du TRS par poste"), legend_title=None, xaxis_title=None)
    rows = [{"operation": s["operation"], "poste": tv(core.WC_NAME[s["poste"]]),
             "reel": (s["fin"] - s["debut"]).total_seconds() / 60}
            for s in mes.steps.values() if s["status"] == "Termine" and s["debut"] and s["fin"]]
    if rows:
        st.markdown("#### " + _t("Temps réels et temps standard (SFC produits dans le MES)"))
        real = pd.DataFrame(rows).groupby(["operation", "poste"]).reel.mean().reset_index()
        real = real.merge(core.ROUTING[["operation", "duree_std_min"]], on="operation")
        ui.table(real, key="real", column_config={
            "reel": st.column_config.NumberColumn(_t("Réel moyen (min)"), format="%.2f")})


# ---------------------------------------------------------------------------
# Qualité
# ---------------------------------------------------------------------------
def page_quality() -> None:
    mes = C.mes
    ui.page_header(_t("Qualité"), _t("Cartes de contrôle, défauts, non-conformités et inspections."))
    hist = C.STATE["qc_history"]
    live = pd.DataFrame(mes.inspections)
    data = pd.concat([hist, live], ignore_index=True) if not live.empty else hist
    data = data.dropna(subset=["couple_Nm"]).sort_values("horodatage")
    total, nc = len(data), int((data.verdict == "Non conforme").sum())
    cpk = core.capability(data.couple_Nm, 30, 45)
    c = st.columns(4)
    c[0].metric(_t("SFC contrôlés"), total)
    c[1].metric(_t("Taux de conformité"), ui.pct(1 - nc / total) if total else "—")
    c[2].metric(_t("NC ouvertes"), sum(n["statut"] == "Ouverte" for n in mes.nonconformities))
    c[3].metric(_t("Cpk couple pédales"), f"{cpk:.2f}".replace(".", ",") if cpk else "—",
                help=_t("Cpk ≥ 1,33 : procédé capable"))
    t1, t2, t3, t4 = st.tabs([_t("Cartes de contrôle"), _t("Pareto des défauts"), _t("Non-conformités"),
                              _t("Inspection libre")])
    with t1:
        st.caption(_t("Cartes des valeurs individuelles (I-MR) · historique simulé + contrôles de la session. Rouge : hors limites."))
        for key, spec in core.QC_SPECS.items():
            v = data[key].astype(float).reset_index(drop=True)
            lim = core.control_limits(v)
            out = (v > lim["lcs"]) | (v < lim["lci"])
            if spec["usl"] is not None:
                out |= v > spec["usl"]
            if spec["lsl"] is not None:
                out |= v < spec["lsl"]
            fig = go.Figure()
            fig.add_scatter(x=data.horodatage, y=v, mode="lines+markers", line_color="#8396a8",
                            marker=dict(color=[ui.RED if o else ui.BLUE for o in out], size=7))
            fig.add_hline(y=lim["moyenne"], line_color=ui.GREY, annotation_text="Moyenne")
            for y, t in ((lim["lcs"], "LCS"), (lim["lci"], "LCI")):
                fig.add_hline(y=y, line_dash="dash", line_color=ui.ORANGE, annotation_text=t)
            if spec["usl"] is not None:
                fig.add_hline(y=spec["usl"], line_color=ui.RED, annotation_text="LSS")
            if spec["lsl"] is not None:
                fig.add_hline(y=spec["lsl"], line_color=ui.RED, annotation_text="LIS")
            _plot(fig, title=spec["label"], height=300, showlegend=False)
            last8 = v.tail(8)
            if len(last8) == 8 and ((last8 > lim["moyenne"]).all() or (last8 < lim["moyenne"]).all()):
                st.warning(_t("{0} : 8 points consécutifs du même côté de la moyenne, dérive probable.", (tv(spec['label']))))
    with t2:
        d = data[data.defaut.notna()]
        if d.empty:
            st.info(_t("Aucun défaut enregistré."))
        else:
            p = d.defaut.value_counts().rename_axis("code").reset_index(name="nombre")
            p["défaut"] = p.code.map(lambda x: f"{x} – {tv(core.DEFECT_CODES.get(x, ''))}")
            p["cumul"] = p.nombre.cumsum() / p.nombre.sum()
            fig = go.Figure()
            fig.add_bar(x=p["défaut"], y=p.nombre, name=_t("Nombre"), marker_color=ui.BLUE)
            fig.add_scatter(x=p["défaut"], y=p.cumul, yaxis="y2", name=_t("Cumul"),
                            mode="lines+markers", marker_color=ui.ORANGE)
            _plot(fig, title=_t("Pareto des défauts"), legend=dict(orientation="h"),
                  yaxis2=dict(overlaying="y", side="right", tickformat=".0%", range=[0, 1.05]))
    with t3:
        ncs = pd.DataFrame(mes.nonconformities)
        if ncs.empty:
            st.info(_t("Aucune non-conformité. Signalez-en une depuis le poste de travail."))
        else:
            ncs = ncs.iloc[::-1].reset_index(drop=True)
            idx = ui.table(ncs[["nc_id", "unit_id", "OF", "operation", "defaut", "libelle",
                                "detectee_le", "operateur", "statut", "decision"]],
                           status_cols=["statut"], key="nc_table", select=True)
            if idx is not None:
                nc = ncs.iloc[idx].to_dict()
                if nc["statut"] == "Ouverte":
                    if st.button(_t("Clôturer {0}", (nc['nc_id'])), type="primary",
                                 disabled=C.ROLE == "operateur"):
                        nc_close_dialog(nc)
                else:
                    st.success(_t("{0} clôturée · {1} · {2}", (nc['nc_id']), (nc['decision']), (nc['commentaire'])))
            else:
                st.caption(_t("Sélectionnez une NC pour la clôturer."))
    with t4:
        fi = pd.DataFrame(mes.free_inspections)
        k = st.columns(3)
        k[0].metric(_t("Inspections"), len(fi))
        k[1].metric(_t("Conformes"), int((fi.resultat == "Conforme").sum()) if not fi.empty else 0)
        k[2].metric(_t("Non conformes"), int((fi.resultat == "Non conforme").sum()) if not fi.empty else 0)
        l, r = st.columns([3, 2])
        with r.form("free_insp"):
            st.markdown(_t("**Nouvelle inspection**"))
            f_of = st.selectbox("OF", list(mes.orders.order_number) if not mes.orders.empty else [])
            f_car = st.text_input(_t("Caractéristique"), placeholder=_t("ex. Diamètre du tube (mm)"))
            x1, x2, x3 = st.columns(3)
            f_min = x1.number_input(_t("Min"), value=None, format="%.3f")
            f_max = x2.number_input(_t("Max"), value=None, format="%.3f")
            f_val = x3.number_input(_t("Mesure"), value=0.0, format="%.3f")
            f_def = st.number_input(_t("Quantité défectueuse"), 0, 10_000, 0)
            f_notes = st.text_area(_t("Notes"))
            if st.form_submit_button(_t("Enregistrer l'inspection"), type="primary"):
                if not f_of or not f_car:
                    st.error(_t("Choisissez un OF et une caractéristique."))
                else:
                    res = mes.add_inspection(f_of, f_car, f_min, f_max, f_val, f_def, f_notes,
                                             C.USER["name"])
                    ui.notify(_t("Inspection enregistrée : {0}.", (res)),
                              "success" if res == "Conforme" else "warning")
                    C.rerun()
        with l:
            if fi.empty:
                st.info(_t("Le résultat est calculé à partir des limites min/max et de la quantité défectueuse."))
            else:
                ui.table(fi.iloc[::-1], status_cols=["resultat"], key="fi_table")


# ---------------------------------------------------------------------------
# Traçabilité
# ---------------------------------------------------------------------------
def page_trace() -> None:
    mes = C.mes
    ui.page_header(_t("Traçabilité et généalogie"),
                   _t("Historique complet d'un SFC et recherche aval par lot de composant."))
    if not mes.units:
        st.info(_t("Aucun SFC lancé."))
        return
    t1, t2 = st.tabs([_t("Par SFC"), _t("Par lot de composant")])
    with t1:
        us = pd.DataFrame(mes.units)[["unit_id", "order_number", "material", "etat", "lance_le"]]
        us = us.iloc[::-1].reset_index(drop=True)
        ui.STATUS_COLORS.update({"Terminé": ui.GREEN})
        idx = ui.table(us, status_cols=["etat"], key="tr_units", select=True, height=240)
        if idx is None:
            st.caption(_t("Sélectionnez un SFC."))
        else:
            uid = us.iloc[idx].unit_id
            with st.container(border=True):
                st.markdown(f"### SFC {uid}")
                steps = pd.DataFrame([s for (i, _), s in mes.steps.items() if i == uid])
                steps["poste"] = steps.poste.map(core.WC_NAME)
                done = steps.dropna(subset=["debut", "fin"]).copy()
                if not done.empty:
                    done["fin"] = [f if f > d else d + pd.Timedelta(seconds=5)
                                   for d, f in zip(done.debut, done.fin)]
                    fig = px.timeline(done, x_start="debut", x_end="fin", y="operation",
                                      color="poste")
                    fig.update_yaxes(autorange="reversed")
                    _plot(fig, title=_t("Chronologie des opérations"), height=300, legend_title=None)
                ui.table(steps.drop(columns=["unit_id"]), status_cols=["status"], key="tr_steps")
                g = [x for x in mes.genealogy if x["unit_id"] == uid]
                st.markdown(_t("**Composants et lots consommés**"))
                ui.table(pd.DataFrame(g).drop(columns=["unit_id"]) if g else pd.DataFrame(),
                         key="tr_gen")
                insp = [x for x in mes.inspections if x["unit_id"] == uid]
                if insp:
                    st.markdown(_t("**Contrôle qualité**"))
                    ui.table(pd.DataFrame(insp), status_cols=["verdict"], key="tr_insp")
    with t2:
        lot = st.selectbox(_t("Lot"), sorted(core.BOM.lot))
        g = pd.DataFrame(mes.genealogy)
        hits = g[g.lot == lot] if not g.empty else g
        st.caption(_t("{0} SFC contiennent le lot {1}.", (len(hits)), (lot)))
        ui.table(hits, key="tr_lot")


# ---------------------------------------------------------------------------
# Rapports
# ---------------------------------------------------------------------------
def page_reports() -> None:
    mes = C.mes
    ui.page_header(_t("Rapports et exports"), _t("Production, activité et exports CSV (UTF-8, Excel)."))
    steps = pd.DataFrame(mes.steps.values())
    done = steps[steps.status == "Termine"].dropna(subset=["fin"]) if not steps.empty else steps
    if done.empty:
        st.info(_t("Aucune étape terminée."))
    else:
        last = done[done.operation == core.LAST_OPERATION].copy()
        if not last.empty:
            last["heure"] = pd.to_datetime(last.fin).dt.floor("h")
            per_h = last.groupby("heure").size().rename("SFC").reset_index()
            _plot(px.bar(per_h, x="heure", y="SFC"), title=_t("Sorties de ligne par heure"),
                  xaxis_title=None)
        ops = done.copy()
        ops["poste"] = ops.poste.map(core.WC_NAME)
        ops["duree"] = (pd.to_datetime(ops.fin) - pd.to_datetime(ops.debut)).dt.total_seconds() / 60
        by = ops.groupby(["poste", "operateur"]).agg(etapes=("operation", "count"),
                                                      duree=("duree", "mean")).reset_index()
        st.markdown("#### " + _t("Activité par poste et par opérateur"))
        ui.table(by, key="rep_by", column_config={
            "etapes": _t("Étapes"), "duree": st.column_config.NumberColumn(_t("Durée moyenne (min)"),
                                                                        format="%.2f")})
    st.markdown("#### " + _t("Exports CSV"))
    exports = {
        "ordres_fabrication.csv": mes.orders, "etapes_atelier.csv": steps,
        "sfc.csv": pd.DataFrame(mes.units), "controles_qualite.csv": pd.DataFrame(mes.inspections),
        "non_conformites.csv": pd.DataFrame(mes.nonconformities),
        "arrets_declares.csv": pd.DataFrame(mes.downtimes),
        "genealogie.csv": pd.DataFrame(mes.genealogy),
        "file_envoi_sap.csv": _outbound_df(mes.outbound),
    }
    cols = st.columns(4)
    for i, (fname, df) in enumerate(exports.items()):
        data = ui.prepare(df).to_csv(index=False, sep=";").encode("utf-8-sig") if not df.empty else b""
        cols[i % 4].download_button(f"⬇ {fname} ({len(df)})", data, file_name=fname,
                                    mime="text/csv", disabled=df.empty, width="stretch")


# ---------------------------------------------------------------------------
# Intégration SAP
# ---------------------------------------------------------------------------
def page_integration() -> None:
    mes, sap = C.mes, C.sap
    ui.page_header(_t("Intégration SAP"),
                   _t("« Stocker puis transmettre » : chaque déclaration est terminée dans le MES, envoyée à SAP après {0} s (délai d'annulation), avec une clé d'idempotence. HTTP 400 = REFUS, autre erreur = ERREUR reprise automatiquement.", (mes.grace_s)))
    ob = mes.outbound
    counts = pd.Series([m["etat"] for m in ob]).value_counts() if ob else pd.Series(dtype=int)
    c = st.columns(5)
    for col, s in zip(c, ["OK", "EN ATTENTE", "ENVOI", "ERREUR", "REFUS"]):
        col.metric(s.capitalize(), int(counts.get(s, 0)))
    a, b, _ = st.columns([1, 1, 2])
    if a.button(_t("Reprendre les envois en erreur"), type="primary", width="stretch"):
        with st.spinner(_t("Envoi à SAP…")):
            n = mes.retry_outbound()
        ui.notify(_t("{0} message(s) repris.", (n)), "info")
        C.rerun()
    if b.button(_t("Envoyer maintenant"), width="stretch",
                help=_t("Envoie aussi les messages encore dans le délai d'annulation.")):
        with st.spinner(_t("Envoi à SAP…")):
            res = mes.send_pending(limit=1000)
        ui.notify(res, "info")
        C.rerun()
    states = st.multiselect(_t("États affichés"), ["OK", "EN ATTENTE", "ENVOI", "ERREUR", "REFUS"],
                            default=["EN ATTENTE", "ERREUR", "REFUS"], format_func=tv)
    df = _outbound_df([m for m in ob if m["etat"] in states] if states else ob)
    idx = ui.table(df, status_cols=["etat"], key="ob_table", select=True)
    if idx is not None:
        mid = df.iloc[idx].message_id
        m = next(x for x in ob if x["message_id"] == mid)
        with st.container(border=True):
            st.markdown(_t("**Message {0}** {1}", (mid), (ui.chip(m['etat']))), unsafe_allow_html=True)
            st.json({k: (ui.fmt_dt(v)) for k, v in m["payload"].items()})
            if m["etat"] in ("ERREUR", "REFUS", "EN ATTENTE") and st.button(_t("Renvoyer ce message")):
                with st.spinner(_t("Envoi à SAP…")):
                    mes._send(m)
                ui.notify(_t("Résultat : {0} · {1}", (m['etat']), (m['reponse'])), "info")
                C.rerun()
    st.markdown("#### " + _t("Rapprochement atelier / SAP"))
    d = mes.discrepancy()
    if not d.empty:
        bad = d[d.ecart != 0]
        if bad.empty:
            st.success(_t("Écart nul sur toutes les opérations synchronisées."))
        else:
            st.warning(_t("{0} opération(s) en écart : envois en attente ou synchronisation à faire.", (len(bad))))
            ui.table(bad[["order_number", "operation", "atelier_bonnes", "atelier_rebut",
                          "qty_confirmed", "qty_scrap", "ecart"]], key="disc",
                     column_config={"atelier_bonnes": _t("Atelier bonnes"),
                                    "atelier_rebut": _t("Atelier rebut"), "ecart": _t("Écart")})
    with st.expander(_t("Confirmations reçues par SAP ({0})", (len(sap.confirmations)))):
        if sap.confirmations:
            ui.table(pd.DataFrame(sap.confirmations).drop(columns=["key"]).iloc[::-1], key="sapc")
    with st.expander(_t("Mouvements de stock reçus par SAP ({0})", (len(sap.goods_movements)))):
        if sap.goods_movements:
            ui.table(pd.DataFrame(sap.goods_movements).drop(columns=["key"]).iloc[::-1], key="sapg")


# ---------------------------------------------------------------------------
# Administration et À propos
# ---------------------------------------------------------------------------
def page_admin() -> None:
    mes = C.mes
    ui.page_header(_t("Administration"), _t("Comptes, droits, journal d'audit et données."))
    if C.DEMO_ACCOUNTS:
        st.warning(_t("Comptes de démonstration actifs. Ajoutez une section [users] dans les Secrets pour de vrais comptes (voir README)."))
    t1, t2, t3 = st.tabs([_t("Comptes et droits"), _t("Journal d'audit"), _t("Données")])
    with t1:
        ui.table(pd.DataFrame([{"identifiant": k, "nom": v["name"], "rôle": tv(auth.ROLES[v["role"]]),
                                "badge": v.get("badge")} for k, v in C.USERS.items()]), key="users")
        st.markdown(_t("**Matrice des droits**"))
        acc = pd.DataFrame([{"écran": p, **{tv(auth.ROLES[r]): ("✓" if p in auth.allowed_pages(r, C.pages)
                                                           else "") for r in auth.ROLES}}
                            for p in C.pages])
        st.dataframe(acc, hide_index=True, width="stretch")
        with st.expander(_t("Générer l'empreinte d'un mot de passe")):
            pw = st.text_input(_t("Mot de passe"), type="password", key="hash_pw")
            if pw:
                st.code(_t("password_sha256 = \"{0}\"", (auth.sha256(pw))), language="toml")
    with t2:
        ui.table(pd.DataFrame(mes.audit[::-1]), key="audit")
    with t3:
        p = C.store_path
        st.caption(_t("État partagé : {0} ({1:.0f} Ko). Commun à tous les utilisateurs ; il survit aux rechargements mais pas à un redémarrage du serveur.", (p.name), (p.stat().st_size / 1024)) if p and p.exists() else _t("État non encore enregistré."))
        if st.button(_t("Réinitialiser la démonstration"), type="primary"):
            reset_dialog()


def page_about() -> None:
    ui.page_header(_t("À propos"), _t("MES-S4I · démonstrateur MES intégré SAP S/4HANA – Ignition"))
    st.markdown(_t("\nDémonstrateur de l'application MES proposée à partir du projet de maîtrise *Développement d'une\napplication pour l'intégration de SAP S/4HANA avec Ignition dans le contexte de l'industrie 4.0*\n(ÉTS, 2026).\n\n**Fidèle au rapport** : gamme de 11 opérations du vélo DXTR1034, postes ASSY1000, INSP1000,\nPACK1000, SFC sérialisés, ordre de gamme imposé, rebut au contrôle qualité, séparation état\nmétier / état de transmission, refus HTTP 400 non retentés, service OData Z_E1_034_PRODORD_SRV.\n\n**Ajouts de la proposition MES** : poste opérateur de type POD, clé d'idempotence et délai\nd'annulation, mouvements de stock, généalogie par lot, rôles, journal machine, priorités et\nmise en attente des OF, cartes MSP et Cpk, non-conformités, andon, TRS, alertes, exports.\n\n**Scénarios à essayer**\n1. *Simulateur SAP* (barre latérale) : créer un OF, puis *Ordres de fabrication* → *Lire dans\n   SAP*, sélectionner l'OF et le lancer.\n2. *Poste de travail* : sélectionner un SFC, *Démarrer*, *Terminer*, puis *Annuler* dans les 30 s.\n3. Couper SAP dans la barre latérale, terminer une opération : le message passe en ERREUR, puis\n   repart seul au retour de SAP.\n4. Au poste Contrôle qualité, la fin d'opération ouvre la collecte de données.\n5. *Lancement* → *Produire toutes les unités restantes*, puis *Qualité* et *Rapports*.\n"))
