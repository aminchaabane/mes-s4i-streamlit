"""Poste opérateur inspiré du POD (Production Operator Dashboard) de SAP Digital
Manufacturing : barre d'actions à gauche, liste de travail et détail du SFC au centre,
onglets d'aide à l'exécution à droite."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

import mes_core as core
import ui
from ctx import C
from i18n import _t, dialog, tv

UNDO_WINDOW_S = 30


def _operator() -> tuple[str, str, list[str]] | None:
    """(badge, nom, postes habilités) de l'opérateur au poste."""
    if C.ROLE == "operateur" and C.USER.get("badge"):
        badge = C.USER["badge"]
    else:
        badge = st.session_state.get("pod_badge", "1001")
    info = core.OPERATORS.get(badge)
    return (badge, info[0], info[1]) if info else None


def _remember(action: str, unit_id: str, op: str) -> None:
    st.session_state.pod_last = {"action": action, "unit_id": unit_id, "op": op,
                                 "at": datetime.now()}


# ---------------------------------------------------------------------------
# Fenêtres de dialogue
# ---------------------------------------------------------------------------
@dialog("Collecte de données : contrôle qualité", width="large")
def qc_dialog(unit_id: str, op: str) -> None:
    st.markdown(_t("**SFC {0}** · opération {1} · {2}", (unit_id), (op), (core.ROUTING.set_index('operation').loc[op, 'description'])))
    specs = core.QC_SPECS
    c1, c2 = st.columns(2)
    torque = c1.number_input(_t("{0} · 30 à 45", (tv(specs['couple_Nm']['label']))), 20.0, 50.0, 37.5, 0.1)
    brake = c2.number_input(_t("{0} · max 6", (tv(specs['freinage_m']['label']))), 1.0, 10.0, 4.2, 0.1)
    out = torque < 30 or torque > 45 or brake > 6
    if out:
        st.warning(_t("Mesure hors spécification : l'unité sera déclarée non conforme."))
    verdict = st.radio(_t("Inspection visuelle"), ["Conforme", "Non conforme"], horizontal=True,
                       format_func=tv)
    defect = st.selectbox(_t("Code de défaut"), list(core.DEFECT_CODES),
                          format_func=lambda d: f"{d} – {tv(core.DEFECT_CODES[d])}",
                          disabled=verdict == "Conforme" and not out)
    if st.button(_t("Valider le contrôle"), type="primary", width="stretch"):
        ok = verdict == "Conforme" and not out
        if not ok and out and verdict == "Conforme":
            defect = "D01" if brake > 6 else "D04"
        res = C.mes.finish_step(unit_id, op, conforming=ok, defect=None if ok else defect,
                                measures={"couple_Nm": torque, "freinage_m": brake})
        C.mes.log(C.USER["login"], _t("Contrôle {0} : {1}", (unit_id), ('conforme' if ok else 'non conforme')))
        ui.notify((_t("Unité conforme. ") if ok else _t("Unité non conforme : sortie de la ligne. ")) + res,
                  "success" if ok else "warning")
        C.rerun()


@dialog("Signaler une non-conformité")
def nc_dialog(unit_id: str, op: str) -> None:
    st.markdown(_t("**SFC {0}** · opération {1}", (unit_id), (op)))
    st.caption(_t("L'unité sort de la ligne : ses opérations restantes sont annulées et SAP reçoit une quantité rebutée."))
    defect = st.selectbox(_t("Code de défaut"), list(core.DEFECT_CODES),
                          format_func=lambda d: f"{d} – {tv(core.DEFECT_CODES[d])}")
    c1, c2 = st.columns(2)
    if c1.button(_t("Confirmer le rebut"), type="primary", width="stretch"):
        if C.mes.steps[(unit_id, op)]["status"] == "A faire":
            name = _operator()[1] if _operator() else C.USER["name"]
            C.mes.start_step(unit_id, op, name)
        res = C.mes.finish_step(unit_id, op, conforming=False, defect=defect)
        C.mes.log(C.USER["login"], _t("NC {0} sur {1} (op. {2})", (defect), (unit_id), (op)))
        ui.notify(_t("Non-conformité enregistrée pour {0}. {1}", (unit_id), (res)), "warning")
        C.rerun()
    if c2.button(_t("Annuler"), width="stretch"):
        st.rerun()


# ---------------------------------------------------------------------------
# Écran
# ---------------------------------------------------------------------------
def page_pod() -> None:
    mes = C.mes
    kiosk = st.session_state.get("kiosk", False)
    if kiosk:
        ui.inject_css(kiosk=True)

    # --- barre supérieure -----------------------------------------------------
    top = st.columns([2.2, 1.4, 2.6, 1.2, 1.2])
    op_info = _operator()
    allowed = op_info[2] if op_info and C.ROLE == "operateur" else list(core.WORK_CENTERS.code)
    wc = top[0].selectbox(_t("Poste de travail"), allowed, key="pod_wc",
                          format_func=lambda c: f"{tv(core.WC_NAME[c])} ({c})")
    if C.ROLE == "operateur" and C.USER.get("badge"):
        top[1].text_input(_t("Badge"), value=C.USER["badge"], disabled=True)
    else:
        top[1].text_input(_t("Badge opérateur"), key="pod_badge", value="1001",
                          help=_t("Démo : 1001 à 1004"))
    scan = top[2].text_input(_t("Scanner un SFC"), key="pod_scan",
                             placeholder=_t("ex. 1000143-02 puis Entrée"))
    top[3].markdown(_t("<p class='kv'>Heure</p><p class='kv-v'>{0:%H:%M:%S}</p>", (datetime.now())),
                    unsafe_allow_html=True)
    top[4].toggle(_t("Mode kiosque"), key="kiosk",
                  help=_t("Plein écran pour tablette : masque le menu."))

    op_info = _operator()
    if not op_info:
        st.error(_t("Badge inconnu. Utilisez un badge de 1001 à 1004."))
        return
    badge, name, habil = op_info
    if wc not in habil:
        st.error(_t("{0} n'est pas habilité au poste {1}.", (name), (tv(core.WC_NAME[wc]))))
        return

    # --- liste de travail -------------------------------------------------------
    q = mes.queue_for(wc)
    if scan:
        hit = q[q.unit_id == scan.strip()] if not q.empty else q
        if hit.empty:
            st.warning(_t("SFC {0} absent de la liste de travail de ce poste.", (scan)))
        else:
            st.session_state.pod_sel = scan.strip()

    left, mid, right = st.columns([1, 3.6, 3.4], gap="medium")

    with mid:
        with st.container(border=True):
            st.markdown(_t("**Liste de travail ({0})**", (len(q))))
            if q.empty:
                st.info(_t("Aucune unité disponible. Une unité n'apparaît que lorsque toutes ses opérations précédentes sont terminées."))
                sel = None
            else:
                wl = q.assign(qte=1, description=q.operation.map(
                    core.ROUTING.set_index("operation").description).map(tv))
                wl = wl[["unit_id", "operation", "description", "qte", "status"]]
                idx = ui.table(wl, status_cols=["status"], key=f"wl_{wc}", select=True,
                               height=min(38 + 35 * len(wl), 260))
                if idx is not None:
                    st.session_state.pod_sel = wl.iloc[idx].unit_id
                ids = list(wl.unit_id)
                sel = st.session_state.get("pod_sel")
                if sel not in ids:
                    sel = ids[0]
                    st.session_state.pod_sel = sel
        if sel:
            row = q[q.unit_id == sel].iloc[0]
            unit = next(u for u in mes.units if u["unit_id"] == sel)
            with st.container(border=True):
                st.markdown(_t("**Activités de l'opération · {0}**", (sel)))
                acts = [mes.steps[(sel, o)] for o in core.ROUTING.operation
                        if core.ROUTING.set_index("operation").loc[o, "poste"] == wc]
                acts = pd.DataFrame(acts)[["operation", "status", "debut", "fin", "operateur"]]
                acts.insert(1, "description", acts.operation.map(
                    core.ROUTING.set_index("operation").description).map(tv))
                ui.table(acts, status_cols=["status"], key=f"acts_{sel}")
            with st.container(border=True):
                st.markdown(f"### {sel} <span class='sub'>SFC</span>", unsafe_allow_html=True)
                d = st.columns(5)
                ui.kv(d[0], _t("Statut"), ui.chip(ui.STEP_LABELS[row.status]))
                ui.kv(d[1], _t("Poste"), f"{tv(core.WC_NAME[wc])} ({wc})")
                ui.kv(d[2], _t("Opération"), f"{row.operation}")
                ui.kv(d[3], _t("Quantité SFC"), "1")
                ui.kv(d[4], "OF", row.OF)
                e = st.columns([2, 3])
                ui.kv(e[0], _t("Article"), unit["material"])
                ui.kv(e[1], _t("Description"), tv(core.MATERIALS.get(unit["material"], "")))
                if row.status == "En cours" and row.debut is not None:
                    std = float(core.ROUTING.set_index("operation").loc[row.operation, "duree_std_min"])
                    el = (datetime.now() - row.debut).total_seconds() / 60
                    st.progress(min(el / std, 1.0),
                                text=_t("Temps écoulé {0:.1f} / {1:.0f} min standard", el, std)
                                + (_t(" · dépassement") if el > std else ""))
        else:
            row = None

    # --- barre d'actions ----------------------------------------------------------
    with left:
        st.markdown(_t("<div class='pod-actions'>"), unsafe_allow_html=True)
        can_start = row is not None and row.status == "A faire"
        can_end = row is not None and row.status == "En cours"
        if st.button(_t("▶  Démarrer"), width="stretch", type="primary" if can_start else "secondary",
                     disabled=not can_start, key="pod_start"):
            mes.start_step(sel, row.operation, name)
            _remember("start", sel, row.operation)
            ui.notify(_t("{0} · opération {1} démarrée.", (sel), (row.operation)))
            C.rerun()
        if st.button(_t("⚑  Terminer"), width="stretch", type="primary" if can_end else "secondary",
                     disabled=not can_end, key="pod_end"):
            if row.operation == core.QC_OPERATION:
                qc_dialog(sel, row.operation)
            else:
                res = mes.finish_step(sel, row.operation)
                _remember("finish", sel, row.operation)
                ui.notify(_t("{0} · opération {1} terminée. {2}", (sel), (row.operation), (res)))
                C.rerun()
        if st.button(_t("⏩  Démarrage rapide"), width="stretch", disabled=not can_start,
                     key="pod_quick", help=_t("Démarre et termine l'opération en une action.")):
            if row.operation == core.QC_OPERATION:
                mes.start_step(sel, row.operation, name)
                qc_dialog(sel, row.operation)
            else:
                mes.start_step(sel, row.operation, name)
                res = mes.finish_step(sel, row.operation)
                _remember("finish", sel, row.operation)
                ui.notify(_t("{0} · opération {1} faite. {2}", (sel), (row.operation), (res)))
                C.rerun()
        if st.button(_t("⚠  Non-conformité"), width="stretch", disabled=row is None, key="pod_nc"):
            nc_dialog(sel, row.operation)
        last = st.session_state.get("pod_last")
        if last and (datetime.now() - last["at"]).total_seconds() <= UNDO_WINDOW_S:
            left_s = UNDO_WINDOW_S - int((datetime.now() - last["at"]).total_seconds())
            if st.button(_t("↶  Annuler ({0} s)", (left_s)), width="stretch", key="pod_undo"):
                fn = mes.undo_start if last["action"] == "start" else mes.undo_finish
                msg = fn(last["unit_id"], last["op"])
                st.session_state.pod_last = None
                ui.notify(msg, "info")
                C.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        cur = mes.machine_state(wc)
        if cur:
            st.markdown(_t("Machine<br>") + ui.chip(cur["etat"]), unsafe_allow_html=True)

    # --- onglets d'aide à l'exécution ------------------------------------------------
    with right:
        tabs = st.tabs([_t("Instructions"), _t("Composants"), _t("Collecte de données"), _t("Historique SFC"),
                        _t("Machine et andon")])
        with tabs[0]:
            if row is None:
                st.caption(_t("Sélectionnez un SFC."))
            else:
                st.markdown(_t("**Instruction de travail {0}** · {1}", (row.operation), (tv(core.ROUTING.set_index('operation').loc[row.operation, 'description']))))
                st.markdown(bike_svg(row.operation), unsafe_allow_html=True)
                for i, line in enumerate(core.WORK_INSTRUCTIONS.get(row.operation, []), 1):
                    st.markdown(f"{i}. {tv(line)}")
                st.caption("⚠ " + tv(core.SAFETY_NOTE))
        with tabs[1]:
            bom = core.BOM.copy()
            consumed = {g["composant"] for g in mes.genealogy if sel and g["unit_id"] == sel}
            bom["statut"] = bom.composant.map(lambda c: "Consommé" if c in consumed else "À consommer")
            ui.table(bom, key="pod_bom", column_config={})
            st.caption(_t("Les composants sont consommés et leurs lots rattachés au SFC à la fin de l'opération 0010 (Material staging)."))
        with tabs[2]:
            if row is not None and row.operation == core.QC_OPERATION:
                st.markdown(_t("Cette opération exige une collecte : couple de serrage, essai de freinage, inspection visuelle."))
                if st.button(_t("Ouvrir la collecte de données"), type="primary",
                             disabled=row.status != "En cours", key="pod_dc"):
                    qc_dialog(sel, row.operation)
                if row.status != "En cours":
                    st.caption(_t("Démarrez d'abord l'opération."))
            else:
                st.caption(_t("Aucune collecte de données requise pour cette opération."))
        with tabs[3]:
            if sel:
                hist = pd.DataFrame([s for (u, _), s in mes.steps.items() if u == sel])
                hist["poste"] = hist.poste.map(core.WC_NAME)
                ui.table(hist[["operation", "poste", "status", "debut", "fin", "operateur", "source"]],
                         status_cols=["status"], key="pod_hist")
        with tabs[4]:
            m1, m2 = st.columns(2)
            new_state = m1.selectbox(_t("Nouvel état machine"), core.MACHINE_STATES, key=f"ms_{wc}",
                                     format_func=tv)
            reason = m2.text_input(_t("Motif"), key=f"msr_{wc}", placeholder=_t("ex. changement d'outil"))
            if st.button(_t("Enregistrer l'état"), key=f"msb_{wc}", width="stretch"):
                mes.set_machine_state(wc, new_state, name, reason)
                mes.log(C.USER["login"], _t("État {0} : {1}", (tv(core.WC_NAME[wc])), (new_state)))
                ui.notify(_t("État du poste {0} : {1}.", (tv(core.WC_NAME[wc])), (tv(new_state))), "info")
                C.rerun()
            st.divider()
            with st.form(f"down_{wc}"):
                st.markdown(_t("**Déclarer un arrêt**"))
                a1, a2 = st.columns(2)
                cause = a1.selectbox(_t("Cause"), core.DOWNTIME_CAUSES, format_func=tv)
                minutes = a2.number_input(_t("Durée (min)"), 1, 480, 10)
                comment = st.text_input(_t("Commentaire"))
                if st.form_submit_button(_t("Enregistrer l'arrêt")):
                    mes.declare_downtime(wc, cause, minutes, name, comment)
                    ui.notify(_t("Arrêt de {0} min enregistré ({1}).", (minutes), (tv(cause))), "warning")
                    C.rerun()
            st.divider()
            b1, b2 = st.columns([2, 1])
            reason_a = b1.selectbox(_t("Appel andon"), core.ANDON_REASONS, key=f"andon_r_{wc}",
                                   format_func=tv)
            b2.markdown(_t("<div style='height:28px'></div>"), unsafe_allow_html=True)
            if b2.button(_t("🚨 Appeler"), key=f"andon_{wc}", type="primary", width="stretch"):
                mes.call_andon(wc, reason_a, name)
                mes.log(C.USER["login"], _t("Andon {0} : {1}", (tv(core.WC_NAME[wc])), (reason_a)))
                ui.notify(_t("Appel andon envoyé : {0}.", (tv(reason_a))), "error")
                C.rerun()


def bike_svg(op: str) -> str:
    """Schéma simplifié du vélo, la zone de l'opération en surbrillance."""
    zones = {"0020": "seat", "0030": "bar", "0040": "rear", "0050": "wheels", "0060": "brakes",
             "0070": "pedals"}
    z = zones.get(op)
    hi, lo = ui.BLUE, "#8396a8"

    def c(name):
        return hi if z == name or (z == "wheels" and name in ("front", "rear")) else lo

    def w(name):
        return 4 if z == name or (z == "wheels" and name in ("front", "rear")) else 2
    return _t("\n<svg viewBox=\"0 0 320 170\" width=\"100%\" style=\"max-height:170px;background:#f5f6f7;border-radius:8px\">\n <circle cx=\"70\" cy=\"115\" r=\"42\" fill=\"none\" stroke=\"{0}\" stroke-width=\"{1}\"/>\n <circle cx=\"250\" cy=\"115\" r=\"42\" fill=\"none\" stroke=\"{2}\" stroke-width=\"{3}\"/>\n <polyline points=\"70,115 130,115 175,60 110,60 70,115\" fill=\"none\" stroke=\"{4}\" stroke-width=\"3\"/>\n <polyline points=\"130,115 110,60\" fill=\"none\" stroke=\"{5}\" stroke-width=\"3\"/>\n <polyline points=\"175,60 250,115\" fill=\"none\" stroke=\"{6}\" stroke-width=\"3\"/>\n <line x1=\"110\" y1=\"60\" x2=\"104\" y2=\"42\" stroke=\"{7}\" stroke-width=\"{8}\"/>\n <rect x=\"90\" y=\"36\" width=\"28\" height=\"7\" rx=\"3\" fill=\"{9}\"/>\n <line x1=\"175\" y1=\"60\" x2=\"182\" y2=\"38\" stroke=\"{10}\" stroke-width=\"{11}\"/>\n <line x1=\"172\" y1=\"36\" x2=\"196\" y2=\"36\" stroke=\"{12}\" stroke-width=\"{13}\"/>\n <circle cx=\"130\" cy=\"115\" r=\"9\" fill=\"none\" stroke=\"{14}\" stroke-width=\"{15}\"/>\n <line x1=\"122\" y1=\"128\" x2=\"138\" y2=\"102\" stroke=\"{16}\" stroke-width=\"{17}\"/>\n <circle cx=\"192\" cy=\"40\" r=\"5\" fill=\"{18}\"/><circle cx=\"74\" cy=\"78\" r=\"5\" fill=\"{19}\"/>\n <circle cx=\"246\" cy=\"78\" r=\"5\" fill=\"{20}\"/>\n <text x=\"160\" y=\"164\" text-anchor=\"middle\" font-size=\"11\" fill=\"#556b82\">DXTR1034 · {22}</text>\n</svg>", (c('rear')), (w('rear')), (c('front')), (w('front')), (lo), (lo), (lo), (c('seat')), (w('seat')), (c('seat')), (c('bar')), (w('bar')), (c('bar')), (w('bar') + 1), (c('pedals')), (w('pedals')), (c('pedals')), (w('pedals')), (c('brakes')), (c('brakes')), (c('brakes')), (op),
              _t("zone de l'opération {0} en bleu", op))
