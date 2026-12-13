"""Composants d'interface communs : style Fiori, pastilles de statut, tableaux,
en-têtes de page et notifications."""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import streamlit as st

from i18n import _t, lang, tv

# ---------------------------------------------------------------------------
# Palette (SAP Fiori Horizon)
# ---------------------------------------------------------------------------
BLUE, GREEN, ORANGE, RED, GREY, DARK = "#0a6ed1", "#107e3e", "#e9730c", "#bb0000", "#6a6d70", "#1d2d3e"

STATUS_COLORS = {
    # étapes et unités
    "À faire": GREY, "En cours": BLUE, "Terminé": GREEN, "Rebut": RED, "Annulé": GREY,
    "Rebuté": RED,
    # statuts SAP
    "CRTD": GREY, "REL": BLUE, "PCNF": GREEN, "CNF": DARK, "CNF DLV": DARK, "TECO": DARK,
    # file d'envoi
    "OK": GREEN, "EN ATTENTE": GREY, "ENVOI": BLUE, "ERREUR": ORANGE, "REFUS": RED,
    # machine
    "Marche": GREEN, "Attente": ORANGE, "Réglage": BLUE, "Arrêt": RED, "Bloqué": GREY,
    # qualité
    "Conforme": GREEN, "Non conforme": RED, "Ouverte": ORANGE, "Clôturée": GREEN,
    # priorités
    "Urgente": RED, "Haute": ORANGE, "Normale": BLUE, "Basse": GREY,
    # andon
    "Ouvert": RED, "Pris en charge": ORANGE,
}

# Les pastilles gardent leur couleur une fois traduites
from i18n import VALUES_EN as _V  # noqa: E402
STATUS_COLORS.update({_V[k]: v for k, v in list(STATUS_COLORS.items()) if k in _V})

# Libellés des états stockés sans accent dans la base (comme dans le rapport)
STEP_LABELS = {"A faire": "À faire", "En cours": "En cours", "Termine": "Terminé",
               "Rebut": "Rebut", "Annule": "Annulé"}

# Noms de colonnes affichés
LABELS = {
    "order_number": "OF", "OF": "OF", "unit_id": "SFC", "operation": "Opération",
    "description": "Description", "poste": "Poste", "material": "Article", "type": "Type",
    "plant": "Division", "qty_planned": "Prévu", "qty_confirmed": "Confirmé",
    "qty_scrap": "Rebut", "status": "Statut", "status_text": "Statuts système",
    "start_date": "Début prévu", "end_date": "Fin prévue", "changed_at": "Modifié le",
    "debut": "Début", "fin": "Fin", "operateur": "Opérateur", "source": "Source",
    "defaut": "Défaut", "etat": "État", "rang": "Rang", "lance_le": "Lancé le",
    "horodatage": "Horodatage", "changement": "Changement", "composant": "Composant",
    "lot": "Lot", "qte": "Qté", "duree_std_min": "Durée std (min)", "verdict": "Verdict",
    "couple_Nm": "Couple (N·m)", "freinage_m": "Freinage (m)", "nc_id": "N° NC",
    "libelle": "Libellé", "detectee_le": "Détectée le", "statut": "Statut",
    "decision": "Décision", "commentaire": "Commentaire", "cree_le": "Créé le",
    "maj_le": "Mis à jour", "tentatives": "Tentatives", "reponse": "Réponse SAP",
    "message_id": "Clé d'idempotence", "detail": "Détail", "confirmation": "Confirmation",
    "posted_at": "Reçu le", "good": "Bonnes", "scrap": "Rebut", "start": "Début",
    "end": "Fin", "operator": "Opérateur", "reason": "Motif", "document": "Document",
    "mvt": "Mouvement", "batch": "Lot / série", "date": "Date", "equipe": "Équipe",
    "cause": "Cause", "duree_min": "Durée (min)", "quand": "Quand", "motif": "Motif",
    "duree": "Durée", "caracteristique": "Caractéristique", "min": "Min", "max": "Max",
    "mesure": "Mesure", "qte_defauts": "Qté défauts", "resultat": "Résultat",
    "notes": "Notes", "controleur": "Contrôleur", "utilisateur": "Utilisateur",
    "action": "Action", "nom": "Nom", "code": "Code", "appel_le": "Appel",
    "pris_en_charge_le": "Pris en charge", "final": "Finale",
}


# ---------------------------------------------------------------------------
# Style global
# ---------------------------------------------------------------------------
CSS = f"""
<style>
html, body, [class*="css"] {{ font-family: "72", "Inter", "Segoe UI", Helvetica, Arial, sans-serif; }}
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {{ background: #f5f6f7; }}
[data-testid="stSidebar"] {{ background: {DARK}; }}
[data-testid="stSidebar"] * {{ color: #eaecee !important; }}
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] input {{ color: {DARK} !important; }}
[data-testid="stSidebar"] .stButton button {{ background: #2c4157; border: 1px solid #47617a; }}
[data-testid="stSidebar"] .stButton button:hover {{ background: {BLUE}; border-color: {BLUE}; }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: #2c4157; border-left: 3px solid {BLUE}; }}
[data-testid="stSidebarNavSeparator"] {{ border-color: #47617a; }}
h1, h2, h3 {{ color: {DARK}; font-weight: 600; letter-spacing: -0.01em; }}
[data-testid="stMetric"] {{ background: #fff; border-radius: 12px; padding: 12px 16px;
  box-shadow: 0 0 2px rgba(34,53,72,.2), 0 2px 4px rgba(34,53,72,.12); }}
[data-testid="stMetricValue"] {{ color: {BLUE}; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: #fff; border-radius: 12px; }}
.chip {{ display:inline-block; padding:2px 10px; border-radius:12px; font-size:0.78rem;
  font-weight:600; color:#fff; margin-right:4px; white-space:nowrap; }}
.shell {{ display:flex; align-items:center; gap:12px; }}
.shell .brand {{ font-weight:700; color:{BLUE}; font-size:1.15rem; }}
.shell .sub {{ color:#556b82; font-size:0.85rem; }}
.page-sub {{ color:#556b82; margin-top:-0.6rem; margin-bottom:0.8rem; }}
.kv {{ font-size:0.75rem; color:#556b82; margin-bottom:0; }}
.kv-v {{ font-size:0.95rem; color:{DARK}; font-weight:600; margin-top:0; }}
.pod-actions .stButton button {{ height:64px; font-size:1rem; font-weight:600; }}
</style>
"""

KIOSK_CSS = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], header { display:none !important; }
.block-container { padding-top: 1rem; max-width: 100%; }
.stButton button { min-height: 56px; font-size: 1.05rem; }
</style>
"""


def inject_css(kiosk: bool = False) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if kiosk:
        st.markdown(KIOSK_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Éléments
# ---------------------------------------------------------------------------
def chip(text: str, color: str | None = None) -> str:
    color = color or STATUS_COLORS.get(text, GREY)
    return f"<span class='chip' style='background:{color}'>{tv(text)}</span>"


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"## {title}")
    if subtitle:
        st.markdown(f"<div class='page-sub'>{subtitle}</div>", unsafe_allow_html=True)


def kv(col, label: str, value) -> None:
    col.markdown(f"<p class='kv'>{label}</p><p class='kv-v'>{value}</p>",
                 unsafe_allow_html=True)


def pct(x: float) -> str:
    txt = f"{x * 100:.1f} %"
    return txt.replace(".", ",") if lang() == "fr" else txt.replace(" %", "%")


def fmt_dt(v):
    if v is None or v is pd.NaT or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, (datetime, pd.Timestamp)):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    return v


def _status_style(v):
    c = STATUS_COLORS.get(str(v).replace("● ", ""))
    return f"color: {c}; font-weight: 600" if c else ""


def prepare(df: pd.DataFrame, status_cols=(), drop=()) -> pd.DataFrame:
    """Copie prête à afficher : états traduits, dates formatées, colonnes renommées."""
    d = df.drop(columns=[c for c in drop if c in df.columns]).copy()
    for c in d.columns:
        if c in ("status", "etat", "statut") and d[c].isin(STEP_LABELS.keys()).any():
            d[c] = d[c].map(lambda x: STEP_LABELS.get(x, x))
        if d[c].dtype == object or "datetime" in str(d[c].dtype):
            d[c] = d[c].map(fmt_dt)
    english = lang() == "en"
    for c in d.columns:
        if english and d[c].dtype == object:
            d[c] = d[c].map(tv)
    for c in status_cols:
        if c in d.columns:
            d[c] = d[c].map(lambda x: f"● {x}" if pd.notna(x) and x != "" else x)
    return d.rename(columns=lambda c: tv(LABELS.get(c, c)))


def table(df: pd.DataFrame, status_cols=(), drop=(), key: str | None = None,
          select: bool = False, height: int | str = "auto", column_config=None):
    """Tableau homogène. Avec select=True, renvoie l'index de la ligne choisie (ou None)."""
    if df is None or df.empty:
        st.caption(_t("Aucune donnée."))
        return None
    d = prepare(df, status_cols, drop)
    shown = [tv(LABELS.get(c, c)) for c in status_cols]
    styler = d.style.map(_status_style, subset=[c for c in shown if c in d.columns]) \
        if shown else d
    kw = dict(hide_index=True, width="stretch", height=height,
              column_config={tv(k): v for k, v in (column_config or {}).items()})
    if select:
        ev = st.dataframe(styler, key=key, on_select="rerun", selection_mode="single-row", **kw)
        rows = ev.selection.rows if ev and ev.selection else []
        return rows[0] if rows else None
    st.dataframe(styler, key=key, **kw)
    return None


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
ICONS = {"success": "✅", "info": "ℹ️", "warning": "⚠️", "error": "⛔"}


def notify(msg: str, kind: str = "success") -> None:
    """Notification affichée après le prochain rechargement (st.toast)."""
    st.session_state.setdefault("toasts", []).append((kind, msg))


def show_toasts() -> None:
    for kind, msg in st.session_state.pop("toasts", []):
        st.toast(msg, icon=ICONS.get(kind, "ℹ️"))
