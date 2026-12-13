"""Logique métier du prototype MES-S4I (sans dépendance à Streamlit).

Le module simule les deux côtés de l'intégration décrite dans le rapport
« Développement d'une application pour l'intégration de SAP S/4HANA avec
Ignition » :

* ``SapSimulator`` joue le rôle de SAP S/4HANA et de son service OData
  (lecture des OF, confirmations par BAPI, mouvements de stock) ;
* ``Mes`` joue le rôle du niveau 3 (passerelle Ignition + base MES) :
  copie locale des OF, unités sérialisées, étapes, qualité, file d'envoi
  idempotente (« stocker puis transmettre »), généalogie.
"""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pandas as pd

from i18n import _t, tv

# ---------------------------------------------------------------------------
# Données de base (cas Global Bike, division DL00 Dallas)
# ---------------------------------------------------------------------------
PLANT = "DL00"
MATERIALS = {
    "DXTR1034": "Deluxe Touring Bike noir",
    "DXTR3034": "Deluxe Touring Bike rouge",
}

WORK_CENTERS = pd.DataFrame(
    [
        ("ASSY1000", "Assemblage", 1, 6.0),
        ("INSP1000", "Contrôle qualité", 2, 4.0),
        ("PACK1000", "Emballage", 3, 5.0),
    ],
    columns=["code", "nom", "rang", "cycle_ideal_min"],
)
WC_NAME = dict(zip(WORK_CENTERS.code, WORK_CENTERS.nom))

ROUTING = pd.DataFrame(
    [
        ("0010", "Material staging", "ASSY1000", 2),
        ("0020", "Attach seat to frame", "ASSY1000", 3),
        ("0030", "Attach handle bar assembly", "ASSY1000", 3),
        ("0040", "Attach derailleur gear assm. to wheel", "ASSY1000", 4),
        ("0050", "Attach front and rear wheels to chain", "ASSY1000", 4),
        ("0060", "Attach brakes", "ASSY1000", 3),
        ("0070", "Attach pedals", "ASSY1000", 2),
        ("0080", "Test bike", "INSP1000", 4),
        ("0090", "Disassemble", "PACK1000", 2),
        ("0100", "Pack bike", "PACK1000", 3),
        ("0110", "Move to storage", "PACK1000", 1),
    ],
    columns=["operation", "description", "poste", "duree_std_min"],
)
QC_OPERATION = "0080"
STAGING_OPERATION = "0010"
LAST_OPERATION = ROUTING.operation.iloc[-1]

BOM = pd.DataFrame(
    [
        ("TRFR1034", "Cadre Touring noir", 1, "L-FR-2611"),
        ("TRWA1000", "Roue avant", 1, "L-WA-2604"),
        ("TRWB1000", "Roue arrière", 1, "L-WB-2604"),
        ("TRSE1000", "Selle Touring", 1, "L-SE-2588"),
        ("TRHB1000", "Guidon", 1, "L-HB-2590"),
        ("TRDR1000", "Dérailleur", 1, "L-DR-2577"),
        ("TRBR1000", "Freins (paire)", 1, "L-BR-2602"),
        ("TRPD1000", "Pédales (paire)", 1, "L-PD-2599"),
    ],
    columns=["composant", "description", "qte", "lot"],
)

DEFECT_CODES = {
    "D01": "Freinage insuffisant",
    "D02": "Dérailleur mal réglé",
    "D03": "Rayure sur le cadre",
    "D04": "Jeu dans la direction",
    "D05": "Roue voilée",
}

OPERATORS = {
    "1001": ("A. Tremblay", ["ASSY1000"]),
    "1002": ("M. Gagnon", ["ASSY1000", "PACK1000"]),
    "1003": ("S. Roy", ["INSP1000"]),
    "1004": ("K. Benali", ["PACK1000"]),
}

# Limites de contrôle du poste qualité (opération 0080)
QC_SPECS = {
    "couple_Nm": {"label": "Couple de serrage des pédales (N·m)", "lsl": 30.0, "usl": 45.0,
                  "cible": 37.5},
    "freinage_m": {"label": "Distance de freinage à 20 km/h (m)", "lsl": None, "usl": 6.0,
                   "cible": 4.0},
}

WORK_INSTRUCTIONS = {
    "0010": ["Prélever le kit de composants de l'OF", "Scanner le lot du cadre et des roues",
             "Vérifier l'absence de dommage visuel"],
    "0020": ["Insérer la tige de selle (repère minimum)", "Serrer le collier à 6 N·m"],
    "0030": ["Monter le guidon, aligner avec la roue avant", "Serrer la potence à 8 N·m"],
    "0040": ["Monter le dérailleur sur la patte", "Régler les butées haute et basse"],
    "0050": ["Monter les roues avant et arrière", "Installer et tendre la chaîne"],
    "0060": ["Monter les étriers", "Régler la tension des câbles", "Vérifier le jeu des leviers"],
    "0070": ["Visser la pédale droite (filet normal) et gauche (filet inversé)",
             "Couple cible 37,5 N·m"],
    "0080": ["Mesurer le couple des pédales", "Essai de freinage sur banc à 20 km/h",
             "Inspection visuelle du cadre"],
    "0090": ["Démonter pédales et guidon pour l'emballage", "Protéger le cadre"],
    "0100": ["Placer le vélo dans le carton", "Coller l'étiquette avec le numéro de série"],
    "0110": ["Déposer le carton en zone de stockage", "Scanner l'emplacement"],
}
SAFETY_NOTE = "Port des lunettes et des gants obligatoire au poste."

MACHINE_STATES = ["Marche", "Attente", "Réglage", "Arrêt", "Bloqué"]
STATE_COLORS = {"Marche": "#107e3e", "Attente": "#e9730c", "Réglage": "#0a6ed1",
                "Arrêt": "#bb0000", "Bloqué": "#6a6d70"}
PRIORITIES = ["Urgente", "Haute", "Normale", "Basse"]

ANDON_REASONS = ["Manque de composants", "Problème qualité", "Panne équipement",
                 "Besoin d'aide", "Sécurité"]

DOWNTIME_CAUSES = [
    "Manque de composants",
    "Réglage / changement de série",
    "Panne outillage",
    "Attente contrôle qualité",
    "Micro-arrêts",
    "Absence opérateur",
]


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


# ---------------------------------------------------------------------------
# Côté SAP S/4HANA (niveau 4)
# ---------------------------------------------------------------------------
class SapRefusal(Exception):
    """Refus métier : équivalent d'une réponse HTTP 400 du service OData."""


class SapUnavailable(Exception):
    """SAP injoignable : réseau, serveur, délai dépassé."""


@dataclass
class SapSimulator:
    available: bool = True
    orders: dict = field(default_factory=dict)
    op_confirmed: dict = field(default_factory=dict)  # (of, op) -> (good, scrap)
    confirmations: list = field(default_factory=list)
    goods_movements: list = field(default_factory=list)
    received_keys: set = field(default_factory=set)
    next_order: int = 1000147
    changed_at: datetime = field(default_factory=now)

    # --- transactions SAP (CO01, CO02, TECO) ---------------------------------
    def create_order(self, material: str, qty: int, release: bool = True,
                     number: str | None = None, start: datetime | None = None) -> str:
        if number is None:
            number = str(self.next_order)
            self.next_order += 1
        start = start or now()
        self.orders[number] = {
            "order_number": number,
            "type": "PP01",
            "plant": PLANT,
            "material": material,
            "qty_planned": int(qty),
            "qty_confirmed": 0,
            "qty_scrap": 0,
            "status": "REL" if release else "CRTD",
            "start_date": start.date(),
            "end_date": (start + timedelta(days=2)).date(),
            "changed_at": now(),
        }
        for op in ROUTING.operation:
            self.op_confirmed[(number, op)] = (0, 0)
        self.changed_at = now()
        return number

    def release(self, number: str) -> None:
        if self.orders[number]["status"] == "CRTD":
            self.orders[number]["status"] = "REL"
            self.orders[number]["changed_at"] = now()

    def teco(self, number: str) -> None:
        self.orders[number]["status"] = "TECO"
        self.orders[number]["changed_at"] = now()

    # --- service OData Z_E1_034_PRODORD_SRV -------------------------------
    def _check(self) -> None:
        if not self.available:
            raise SapUnavailable(_t("SAP Gateway injoignable (délai dépassé)"))

    def get_orders(self) -> list[dict]:
        self._check()
        return [dict(o) for o in self.orders.values()]

    def get_operations(self) -> list[dict]:
        self._check()
        rows = []
        for (of, op), (good, scrap) in self.op_confirmed.items():
            r = ROUTING.set_index("operation").loc[op]
            rows.append({
                "order_number": of, "operation": op, "description": r.description,
                "poste": r.poste, "qty_planned": self.orders[of]["qty_planned"],
                "qty_confirmed": good, "qty_scrap": scrap,
            })
        return rows

    def post_confirmation(self, key: str, payload: dict) -> str:
        """ConfirmationSet (POST) → BAPI_PRODORDCONF_CREATE_TT."""
        self._check()
        if key in self.received_keys:  # clé d'idempotence : pas de doublon
            return _t("Déjà enregistrée (clé d'idempotence)")
        of, op = payload["order_number"], payload["operation"]
        order = self.orders.get(of)
        if order is None:
            raise SapRefusal(_t("OF {0} inexistant", (of)))
        if order["status"] in ("TECO", "CRTD"):
            raise SapRefusal(_t("OF {0} au statut {1} : confirmation impossible", (of), (order['status'])))
        if not op:  # confirmation d'OF (BAPI_PRODORDCONF_CREATE_HDR, équivalent CO15)
            total = order["qty_confirmed"] + payload["good"]
            if total > order["qty_planned"]:
                raise SapRefusal(_t("Quantité {0} > quantité prévue {1}", (total), (order['qty_planned'])))
            order["qty_confirmed"] = total
            order["status"] = "CNF" if payload.get("final") or total >= order["qty_planned"] else "PCNF"
            order["changed_at"] = now()
            self.received_keys.add(key)
            conf_no = f"{len(self.confirmations) + 1:08d}"
            self.confirmations.append({"confirmation": conf_no, "key": key, **payload,
                                       "posted_at": now()})
            self.changed_at = now()
            return _t("Confirmation d'OF {0} créée", (conf_no))
        good, scrap = self.op_confirmed[(of, op)]
        new_total = good + scrap + payload["good"] + payload["scrap"]
        if new_total > order["qty_planned"]:  # contrôle ajouté dans la méthode ABAP
            raise SapRefusal(
                _t("Quantité {0} > quantité prévue {1} (op. {2})", (new_total), (order['qty_planned']), (op)))
        self.op_confirmed[(of, op)] = (good + payload["good"], scrap + payload["scrap"])
        self.received_keys.add(key)
        conf_no = f"{len(self.confirmations) + 1:08d}"
        self.confirmations.append({"confirmation": conf_no, "key": key, **payload,
                                   "posted_at": now()})
        # Statut de l'OF et quantité confirmée = dernière opération
        last_good, last_scrap = self.op_confirmed[(of, LAST_OPERATION)]
        order["qty_confirmed"] = last_good
        order["qty_scrap"] = last_scrap
        done = last_good + last_scrap >= order["qty_planned"]
        order["status"] = "CNF" if done else "PCNF"
        order["changed_at"] = now()
        self.changed_at = now()
        return _t("Confirmation {0} créée", (conf_no))

    def post_goods_movement(self, key: str, payload: dict) -> str:
        """GoodsMovementSet (POST) → BAPI_GOODSMVT_CREATE (261 / 101)."""
        self._check()
        if key in self.received_keys:
            return _t("Déjà enregistré (clé d'idempotence)")
        self.received_keys.add(key)
        doc = f"49{len(self.goods_movements) + 1:08d}"
        self.goods_movements.append({"document": doc, "key": key, **payload,
                                     "posted_at": now()})
        if payload["mvt"] == "101":
            order = self.orders[payload["order_number"]]
            received = sum(g["qty"] for g in self.goods_movements
                           if g["mvt"] == "101" and g["order_number"] == order["order_number"])
            if order["status"] == "CNF" and received >= order["qty_confirmed"]:
                order["status"] = "CNF DLV"
        return _t("Document article {0} créé", (doc))


# ---------------------------------------------------------------------------
# Côté MES (niveau 3)
# ---------------------------------------------------------------------------
@dataclass
class Mes:
    sap: SapSimulator
    orders: pd.DataFrame = field(default_factory=pd.DataFrame)
    operations: pd.DataFrame = field(default_factory=pd.DataFrame)
    units: list = field(default_factory=list)
    steps: dict = field(default_factory=dict)  # (unit_id, op) -> dict
    outbound: list = field(default_factory=list)
    genealogy: list = field(default_factory=list)
    inspections: list = field(default_factory=list)
    updates_log: list = field(default_factory=list)
    heartbeat: dict = field(default_factory=dict)
    downtimes: list = field(default_factory=list)
    andon_calls: list = field(default_factory=list)
    nonconformities: list = field(default_factory=list)
    machine_events: list = field(default_factory=list)
    priorities: dict = field(default_factory=dict)
    audit: list = field(default_factory=list)
    holds: dict = field(default_factory=dict)  # OF mis en attente dans le MES -> motif
    grace_s: int = 30  # délai d'annulation avant l'envoi à SAP
    _meta: tuple | None = None
    free_inspections: list = field(default_factory=list)

    # --- mise en attente, confirmation globale, inspection libre ---------------------
    def hold(self, order_number: str, reason: str) -> None:
        self.holds[order_number] = reason

    def release_hold(self, order_number: str) -> None:
        self.holds.pop(order_number, None)

    def confirm_order(self, order_number: str, qty: int, final: bool) -> str:
        """Confirmation globale d'un OF non suivi unité par unité (CO15)."""
        if any(u["order_number"] == order_number for u in self.units):
            return (_t("OF suivi unité par unité dans le MES : les confirmations partent déjà opération par opération."))
        self._enqueue("CONF_ORDER", {"order_number": order_number, "operation": "",
                                     "good": int(qty), "scrap": 0, "final": final,
                                     "start": None, "end": now()})
        return self.send_pending()

    def add_inspection(self, order_number: str, characteristic: str, lsl: float | None,
                       usl: float | None, measured: float, defect_qty: int, notes: str,
                       user: str) -> str:
        ok = (lsl is None or measured >= lsl) and (usl is None or measured <= usl)
        result = "Conforme" if ok and defect_qty == 0 else "Non conforme"
        self.free_inspections.append({"horodatage": now(), "OF": order_number,
                                      "caracteristique": characteristic, "min": lsl, "max": usl,
                                      "mesure": measured, "qte_defauts": int(defect_qty),
                                      "resultat": result, "notes": notes, "controleur": user})
        return result

    def machine_events_log(self, limit: int = 50) -> pd.DataFrame:
        rows = []
        for wc in WORK_CENTERS.code:
            ev = sorted([e for e in self.machine_events if e["poste"] == wc],
                        key=lambda e: e["debut"])
            for i, e in enumerate(ev):
                nxt = ev[i + 1]["debut"] if i + 1 < len(ev) else None
                rows.append({"quand": e["debut"], "poste": WC_NAME[wc], "etat": e["etat"],
                             "motif": e["motif"] or "—", "operateur": e["operateur"],
                             "duree": (f"{(nxt - e['debut']).total_seconds() / 60:.0f} min"
                                       if nxt else "en cours")})
        df = pd.DataFrame(rows)
        return df.sort_values("quand", ascending=False).head(limit) if not df.empty else df

    # --- journal d'audit, priorités, état machine ------------------------------------
    def log(self, user: str, action: str) -> None:
        self.audit.append({"horodatage": now(), "utilisateur": user, "action": action})
        del self.audit[:-500]

    def priority(self, order_number: str) -> str:
        return self.priorities.get(order_number, "Normale")

    def set_priority(self, order_number: str, prio: str) -> None:
        self.priorities[order_number] = prio

    def set_machine_state(self, work_center: str, state: str, operator: str,
                          reason: str = "", at: datetime | None = None) -> None:
        self.machine_events.append({"poste": work_center, "etat": state, "debut": at or now(),
                                    "operateur": operator, "motif": reason})

    def machine_state(self, work_center: str) -> dict | None:
        ev = [e for e in self.machine_events if e["poste"] == work_center]
        return ev[-1] if ev else None

    def machine_timeline(self, since: datetime | None = None) -> pd.DataFrame:
        """Intervalles d'état par poste, du premier événement depuis ``since`` jusqu'à maintenant."""
        since = since or now().replace(hour=0, minute=0, second=0)
        rows = []
        for wc in WORK_CENTERS.code:
            ev = sorted([e for e in self.machine_events if e["poste"] == wc],
                        key=lambda e: e["debut"])
            for i, e in enumerate(ev):
                end = ev[i + 1]["debut"] if i + 1 < len(ev) else now()
                start = max(e["debut"], since)
                if end <= since:
                    continue
                rows.append({"poste": wc, "nom": WC_NAME[wc], "etat": e["etat"],
                             "debut": start, "fin": end, "motif": e["motif"],
                             "duree_min": (end - start).total_seconds() / 60})
        return pd.DataFrame(rows)

    def availability_today(self) -> pd.DataFrame:
        tl = self.machine_timeline()
        if tl.empty:
            return pd.DataFrame()
        piv = tl.pivot_table(index="nom", columns="etat", values="duree_min", aggfunc="sum",
                             fill_value=0)
        planned = piv.drop(columns=[c for c in ["Bloqué"] if c in piv]).sum(axis=1)
        run = piv["Marche"] if "Marche" in piv else 0
        piv["Disponibilité"] = run / planned.where(planned > 0)
        return piv.reset_index()

    # --- synchronisation SAP → MES -------------------------------------------
    def sync(self, max_retries: int = 20) -> str:
        """Un passage de la minuterie : reprise des envois puis lecture SAP."""
        started = now()
        retried = self.retry_outbound(max_retries)
        try:
            sap_orders = pd.DataFrame(self.sap.get_orders())
            sap_ops = pd.DataFrame(self.sap.get_operations())
        except SapUnavailable as exc:
            self.heartbeat = {"job": "sapSync", "last_run": started, "result": "ERREUR",
                              "detail": str(exc)}
            return _t("Synchronisation impossible : {0}", (exc))
        changes = 0
        if not self.orders.empty:
            old = self.orders.set_index("order_number")
            for _, row in sap_orders.iterrows():
                n = row.order_number
                if n not in old.index:
                    self.updates_log.append({"horodatage": started, "OF": n,
                                             "changement": "Création détectée"})
                    changes += 1
                else:
                    for col in ("status", "qty_planned", "qty_confirmed"):
                        if old.loc[n, col] != row[col]:
                            self.updates_log.append({
                                "horodatage": started, "OF": n,
                                "changement": f"{col} : {old.loc[n, col]} → {row[col]}"})
                            changes += 1
        self.orders = sap_orders  # écriture idempotente (remplacement par clé)
        self.operations = sap_ops
        self.heartbeat = {"job": "sapSync", "last_run": started, "result": "OK",
                          "detail": f"{len(sap_orders)} OF, {changes} changement(s), "
                                    f"{retried} envoi(s) repris"}
        return self.heartbeat["detail"]

    # --- lancement --------------------------------------------------------------
    def launch(self, order_number: str) -> int:
        order = self.orders.set_index("order_number").loc[order_number]
        existing = [u for u in self.units if u["order_number"] == order_number]
        created = 0
        for i in range(len(existing) + 1, int(order.qty_planned) + 1):
            uid = f"{order_number}-{i:02d}"
            self.units.append({"unit_id": uid, "order_number": order_number,
                               "material": order.material, "rang": i,
                               "etat": "En cours", "lance_le": now()})
            for op in ROUTING.operation:
                self.steps[(uid, op)] = {"unit_id": uid, "operation": op,
                                         "poste": ROUTING.set_index("operation").loc[op, "poste"],
                                         "status": "A faire", "debut": None, "fin": None,
                                         "operateur": None, "source": None,
                                         "defaut": None}
            created += 1
        return created

    # --- postes de travail -------------------------------------------------------
    def queue_for(self, work_center: str) -> pd.DataFrame:
        """Étapes disponibles au poste : toutes les opérations précédentes terminées."""
        rows = []
        ops = list(ROUTING.operation)
        for u in self.units:
            if u["etat"] != "En cours" or u["order_number"] in self.holds:
                continue
            for idx, op in enumerate(ops):
                st = self.steps[(u["unit_id"], op)]
                if st["status"] in ("Termine", "Annule", "Rebut"):
                    continue
                prev_done = all(self.steps[(u["unit_id"], p)]["status"] == "Termine"
                                for p in ops[:idx])
                if prev_done and st["poste"] == work_center:
                    rows.append({**st, "OF": u["order_number"]})
                break  # seule la première étape non terminée compte
        return pd.DataFrame(rows)

    def start_step(self, unit_id: str, op: str, operator: str, source: str = "Écran",
                   at: datetime | None = None) -> None:
        st = self.steps[(unit_id, op)]
        st.update(status="En cours", debut=at or now(), operateur=operator, source=source)

    def finish_step(self, unit_id: str, op: str, conforming: bool = True,
                    defect: str | None = None, measures: dict | None = None,
                    at: datetime | None = None, send: bool = True) -> str:
        st = self.steps[(unit_id, op)]
        unit = next(u for u in self.units if u["unit_id"] == unit_id)
        self._meta = (unit_id, op)
        st["fin"] = at or now()
        if st["debut"] is None:
            st["debut"] = st["fin"]
        good, scrap = (1, 0) if conforming else (0, 1)
        st["status"] = "Termine" if conforming else "Rebut"
        st["defaut"] = defect
        if op == QC_OPERATION:
            self.inspections.append({"unit_id": unit_id, "horodatage": st["fin"],
                                     "operateur": st["operateur"],
                                     "verdict": "Conforme" if conforming else "Non conforme",
                                     "defaut": defect, **(measures or {})})
        if not conforming:
            self.nonconformities.append({
                "nc_id": f"NC-{len(self.nonconformities) + 1:04d}", "unit_id": unit_id,
                "OF": unit["order_number"], "operation": op, "defaut": defect,
                "libelle": DEFECT_CODES.get(defect, ""), "detectee_le": st["fin"],
                "operateur": st["operateur"], "statut": "Ouverte", "decision": None,
                "commentaire": ""})
        # 1) on termine d'abord dans la base MES, 2) on met en file, 3) envoi immédiat
        self._enqueue("CONF_OPERATION", {
            "order_number": unit["order_number"], "operation": op, "good": good,
            "scrap": scrap, "start": st["debut"], "end": st["fin"],
            "operator": st["operateur"], "reason": defect})
        if op == STAGING_OPERATION and conforming:
            for _, c in BOM.iterrows():
                self.genealogy.append({"unit_id": unit_id, "composant": c.composant,
                                       "description": c.description, "lot": c.lot,
                                       "horodatage": st["fin"]})
                self._enqueue("GOODS_MVT", {"mvt": "261", "order_number": unit["order_number"],
                                            "material": c.composant, "qty": int(c.qte),
                                            "batch": c.lot})
        if not conforming:
            unit["etat"] = "Rebuté"
            for (uid, o), s in self.steps.items():
                if uid == unit_id and s["status"] == "A faire":
                    s["status"] = "Annule"
            # les opérations restantes sont confirmées en rebut pour fermer la gamme
            for o in ROUTING.operation:
                if o > op:
                    self._enqueue("CONF_OPERATION", {
                        "order_number": unit["order_number"], "operation": o, "good": 0,
                        "scrap": 1, "start": st["fin"], "end": st["fin"],
                        "operator": st["operateur"], "reason": defect})
        elif op == LAST_OPERATION:
            unit["etat"] = "Terminé"
            self._enqueue("GOODS_MVT", {"mvt": "101", "order_number": unit["order_number"],
                                        "material": unit["material"], "qty": 1,
                                        "batch": unit_id})
        self._meta = None
        if not send:
            return _t("En file d'envoi")
        if self.grace_s:
            return _t("Envoi à SAP dans {0} s (annulable d'ici là).", (self.grace_s))
        return self.send_pending(limit=50)

    # --- file d'envoi « stocker puis transmettre » -----------------------------
    def _enqueue(self, kind: str, payload: dict, meta: tuple | None = None) -> None:
        if kind == "GOODS_MVT" and not getattr(self.sap, "supports_goods_movements", True):
            return  # service SAP sans entité de mouvement de stock : rien à transmettre
        self.outbound.append({"message_id": str(uuid.uuid4()), "type": kind,
                              "payload": payload, "etat": "EN ATTENTE", "tentatives": 0,
                              "reponse": "", "cree_le": now(), "maj_le": now(),
                              "meta": meta or self._meta})

    def _send(self, msg: dict) -> None:
        msg["etat"] = "ENVOI"
        msg["tentatives"] += 1
        try:
            if msg["type"] in ("CONF_OPERATION", "CONF_ORDER"):
                msg["reponse"] = self.sap.post_confirmation(msg["message_id"], msg["payload"])
            else:
                msg["reponse"] = self.sap.post_goods_movement(msg["message_id"], msg["payload"])
            msg["etat"] = "OK"
        except SapRefusal as exc:  # HTTP 400 : ne pas retenter
            msg["etat"], msg["reponse"] = "REFUS", f"HTTP 400 : {exc}"
        except SapUnavailable as exc:  # autre erreur : retenter plus tard
            msg["etat"], msg["reponse"] = "ERREUR", str(exc)
        msg["maj_le"] = now()

    def send_pending(self, limit: int = 20, min_age_s: int = 0) -> str:
        cutoff = now() - timedelta(seconds=min_age_s)
        pending = [m for m in self.outbound
                   if m["etat"] == "EN ATTENTE" and m["cree_le"] <= cutoff][:limit]
        for m in pending:
            self._send(m)
        states = [m["etat"] for m in pending]
        if not states:
            return _t("Aucun envoi")
        if all(s == "OK" for s in states):
            return _t("{0} message(s) transmis à SAP", (len(states)))
        return (_t("{0} transmis, {1} en erreur (seront repris), {2} refusé(s)", (states.count('OK')), (states.count('ERREUR')), (states.count('REFUS'))))

    def retry_outbound(self, limit: int = 20) -> int:
        cutoff = now() - timedelta(seconds=self.grace_s)
        todo = [m for m in self.outbound if m["etat"] == "ERREUR"
                or (m["etat"] == "EN ATTENTE" and m["cree_le"] <= cutoff)][:limit]
        for m in todo:
            self._send(m)
        return len(todo)

    # --- arrêts, andon, non-conformités -------------------------------------------
    def declare_downtime(self, work_center: str, cause: str, minutes: int, operator: str,
                         comment: str = "") -> None:
        self.downtimes.append({"date": now().date(), "horodatage": now(), "equipe": shift_of(now()),
                               "poste": work_center, "cause": cause, "duree_min": int(minutes),
                               "operateur": operator, "commentaire": comment})

    def call_andon(self, work_center: str, reason: str, operator: str) -> None:
        self.andon_calls.append({"id": len(self.andon_calls) + 1, "poste": work_center,
                                 "motif": reason, "operateur": operator, "appel_le": now(),
                                 "statut": "Ouvert", "pris_en_charge_le": None})

    def acknowledge_andon(self, call_id: int) -> None:
        for c in self.andon_calls:
            if c["id"] == call_id:
                c.update(statut="Pris en charge", pris_en_charge_le=now())

    def close_nc(self, nc_id: str, decision: str, comment: str) -> None:
        for nc in self.nonconformities:
            if nc["nc_id"] == nc_id:
                nc.update(statut="Clôturée", decision=decision, commentaire=comment)

    # --- simulation d'un quart de production ---------------------------------------
    def simulate_run(self, order_number: str, nc_rate: float = 0.1, seed: int | None = None,
                     operators: dict | None = None) -> str:
        """Exécute toutes les étapes restantes des unités lancées d'un OF, avec des
        durées tirées autour des durées standard et un taux de non-conformité."""
        rng = random.Random(seed)
        names = operators or {"ASSY1000": "A. Tremblay", "INSP1000": "S. Roy",
                              "PACK1000": "K. Benali"}
        units = [u for u in self.units if u["order_number"] == order_number
                 and u["etat"] == "En cours"]
        if not units:
            return _t("Aucune unité en cours pour cet OF.")
        std = ROUTING.set_index("operation").duree_std_min
        total_min = sum(std) * len(units) * 1.2
        clock = now() - timedelta(minutes=total_min)
        done = scrap = 0
        for u in units:
            for op in ROUTING.operation:
                st = self.steps[(u["unit_id"], op)]
                if st["status"] in ("Termine", "Rebut", "Annule"):
                    continue
                start = clock if st["status"] == "A faire" else (st["debut"] or clock)
                end = start + timedelta(minutes=float(std[op]) * rng.uniform(0.8, 1.35))
                clock = end + timedelta(seconds=rng.randint(10, 90))
                if st["status"] == "A faire":
                    self.start_step(u["unit_id"], op, names[st["poste"]], at=start)
                if op == QC_OPERATION:
                    torque = rng.gauss(37.5, 2.6)
                    brake = rng.gauss(4.2, 0.6)
                    defect = None
                    if rng.random() < nc_rate:
                        defect = rng.choice(list(DEFECT_CODES))
                        if defect == "D01":
                            brake = rng.uniform(6.1, 7.5)
                    ok = defect is None and torque >= 30 and brake <= 6
                    if not ok and defect is None:
                        defect = "D01" if brake > 6 else "D04"
                    self.finish_step(u["unit_id"], op, conforming=ok, defect=defect,
                                     measures={"couple_Nm": round(torque, 1),
                                               "freinage_m": round(brake, 2)},
                                     at=end, send=False)
                    if not ok:
                        scrap += 1
                        break
                else:
                    self.finish_step(u["unit_id"], op, at=end, send=False)
            else:
                done += 1
        sent = self.send_pending(limit=10_000)
        return _t("{0} unité(s) terminée(s), {1} rebutée(s). {2}", (done), (scrap), (sent))

    # --- annulation de la dernière action (pendant le délai de grâce) ----------------
    def undo_start(self, unit_id: str, op: str) -> str:
        st = self.steps[(unit_id, op)]
        if st["status"] != "En cours":
            return _t("Rien à annuler : l'opération n'est pas en cours.")
        st.update(status="A faire", debut=None, operateur=None, source=None)
        return _t("Démarrage de l'opération {0} annulé pour {1}.", (op), (unit_id))

    def undo_finish(self, unit_id: str, op: str) -> str:
        st = self.steps[(unit_id, op)]
        if st["status"] != "Termine" or op == QC_OPERATION:
            return _t("Annulation impossible pour cette opération.")
        msgs = [m for m in self.outbound if m.get("meta") == (unit_id, op)]
        if any(m["etat"] != "EN ATTENTE" for m in msgs):
            return (_t("Déjà transmis à SAP : l'annulation doit se faire dans SAP (annulation de confirmation, CO13)."))
        nxt = ROUTING.operation.tolist()
        idx = nxt.index(op)
        if idx + 1 < len(nxt) and self.steps[(unit_id, nxt[idx + 1])]["status"] != "A faire":
            return _t("L'opération suivante a déjà commencé : annulation impossible.")
        self.outbound = [m for m in self.outbound if m.get("meta") != (unit_id, op)]
        if op == STAGING_OPERATION:
            self.genealogy = [g for g in self.genealogy if g["unit_id"] != unit_id]
        unit = next(u for u in self.units if u["unit_id"] == unit_id)
        if unit["etat"] == "Terminé":
            unit["etat"] = "En cours"
        st.update(status="En cours", fin=None)
        return _t("Fin de l'opération {0} annulée pour {1} : rien n'a été envoyé à SAP.", (op), (unit_id))

    # --- alertes -----------------------------------------------------------------
    def alerts(self) -> list[tuple[str, str]]:
        out = []
        hb = self.heartbeat
        if not hb or hb.get("result") != "OK":
            out.append(("error", _t("Synchronisation SAP en échec : {0}",
                                    hb.get("detail") if hb and hb.get("detail")
                                    else _t("jamais exécutée"))))
        elif (now() - hb["last_run"]).total_seconds() > 300:
            out.append(("warning", _t("Aucune synchronisation SAP depuis plus de 5 minutes.")))
        err = sum(m["etat"] == "ERREUR" for m in self.outbound)
        if err:
            out.append(("warning", _t("{0} message(s) en ERREUR dans la file d'envoi vers SAP.", err)))
        ref = sum(m["etat"] == "REFUS" for m in self.outbound)
        if ref:
            out.append(("warning", _t("{0} message(s) refusé(s) par SAP à analyser.", ref)))
        andon = [c for c in self.andon_calls if c["statut"] == "Ouvert"]
        for c in andon:
            out.append(("error", _t("Andon au poste {0} : {1} ({2}, {3:%H:%M})",
                                    tv(WC_NAME.get(c["poste"], c["poste"])), tv(c["motif"]),
                                    c["operateur"], c["appel_le"])))
        nc = sum(n["statut"] == "Ouverte" for n in self.nonconformities)
        if nc:
            out.append(("info", _t("{0} non-conformité(s) ouverte(s) en attente de décision.", nc)))
        if not self.orders.empty and "status_text" in self.orders:
            mspt = self.orders[self.orders.status_text.str.contains("MSPT", na=False)]
            if not mspt.empty:
                out.append(("info", _t("Composants manquants (MSPT) dans SAP pour l'OF {0}.",
                                       ", ".join(mspt.order_number))))
        return out

    # --- indicateurs --------------------------------------------------------------
    def discrepancy(self) -> pd.DataFrame:
        """Écart atelier/SAP par OF et opération (bonnes + rebut)."""
        if self.operations.empty:
            return pd.DataFrame()
        shop = {}
        for (uid, op), s in self.steps.items():
            of = uid.rsplit("-", 1)[0]
            g, r = shop.get((of, op), (0, 0))
            if s["status"] == "Termine":
                g += 1
            elif s["status"] in ("Rebut", "Annule"):
                r += 1
            shop[(of, op)] = (g, r)
        df = self.operations.copy()
        df["atelier_bonnes"] = [shop.get((o, p), (0, 0))[0] for o, p in zip(df.order_number, df.operation)]
        df["atelier_rebut"] = [shop.get((o, p), (0, 0))[1] for o, p in zip(df.order_number, df.operation)]
        df["ecart"] = (df.atelier_bonnes + df.atelier_rebut) - (df.qty_confirmed + df.qty_scrap)
        return df


# ---------------------------------------------------------------------------
# Historique simulé pour le TRS (7 jours, 2 équipes de 8 h)
# ---------------------------------------------------------------------------
def shift_of(t: datetime) -> str:
    return "Jour" if 6 <= t.hour < 15 else ("Soir" if 15 <= t.hour < 24 else "Nuit")


def simulate_inspections(n: int = 80, seed: int = 7) -> pd.DataFrame:
    """Historique de mesures au poste qualité pour les cartes de contrôle."""
    rng = random.Random(seed)
    start = now() - timedelta(days=14)
    rows = []
    for i in range(n):
        drift = 0.04 * max(0, i - 55)  # dérive progressive en fin de période
        torque = rng.gauss(37.5 + drift * 3, 2.4)
        brake = rng.gauss(4.1 + drift, 0.55)
        defect = None
        if brake > 6:
            defect = "D01"
        elif rng.random() < 0.05:
            defect = rng.choices(list(DEFECT_CODES), weights=[0, 4, 3, 2, 1])[0]
        rows.append({"unit_id": f"HIST-{i + 1:03d}", "horodatage": start + timedelta(hours=4 * i),
                     "operateur": rng.choice(["S. Roy", "L. Martin"]),
                     "verdict": "Non conforme" if defect else "Conforme", "defaut": defect,
                     "couple_Nm": round(torque, 1), "freinage_m": round(brake, 2)})
    return pd.DataFrame(rows)


def control_limits(values: pd.Series) -> dict:
    """Carte des valeurs individuelles (I-MR) : limites à ±2,66 × MR moyen."""
    mean = values.mean()
    mr = values.diff().abs().mean()
    return {"moyenne": mean, "lcs": mean + 2.66 * mr, "lci": mean - 2.66 * mr,
            "sigma": mr / 1.128}


def capability(values: pd.Series, lsl: float | None, usl: float | None) -> float | None:
    sigma = values.std()
    if not sigma:
        return None
    c = []
    if usl is not None:
        c.append((usl - values.mean()) / (3 * sigma))
    if lsl is not None:
        c.append((values.mean() - lsl) / (3 * sigma))
    return min(c) if c else None


def simulate_history(days: int = 14, seed: int = 34) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = random.Random(seed)
    shifts = []
    downtimes = []
    today = now().replace(hour=0, minute=0, second=0)
    for d in range(days, 0, -1):
        day = today - timedelta(days=d)
        if day.weekday() >= 5:
            continue
        for shift in ("Jour", "Soir"):
            for _, wc in WORK_CENTERS.iterrows():
                planned = 450  # 8 h - 30 min de pause
                down = 0
                for _ in range(rng.randint(1, 4)):
                    cause = rng.choices(DOWNTIME_CAUSES, weights=[5, 3, 2, 2, 4, 1])[0]
                    dur = rng.randint(4, 35) if cause != "Micro-arrêts" else rng.randint(2, 9)
                    down += dur
                    downtimes.append({"date": day.date(), "equipe": shift, "poste": wc.code,
                                      "cause": cause, "duree_min": dur})
                run = planned - down
                speed = rng.uniform(0.78, 0.96)
                total = int(run * speed / wc.cycle_ideal_min)
                scrap = sum(1 for _ in range(total) if rng.random() < 0.025)
                shifts.append({"date": day.date(), "equipe": shift, "poste": wc.code,
                               "temps_requis_min": planned, "temps_marche_min": run,
                               "cycle_ideal_min": wc.cycle_ideal_min,
                               "pieces_totales": total, "pieces_bonnes": total - scrap})
    return pd.DataFrame(shifts), pd.DataFrame(downtimes)


def oee(df: pd.DataFrame) -> dict:
    req = df.temps_requis_min.sum()
    run = df.temps_marche_min.sum()
    ideal = (df.pieces_totales * df.cycle_ideal_min).sum()
    total = df.pieces_totales.sum()
    good = df.pieces_bonnes.sum()
    a = run / req if req else 0
    p = ideal / run if run else 0
    q = good / total if total else 0
    return {"Disponibilité": a, "Performance": p, "Qualité": q, "TRS": a * p * q}


# ---------------------------------------------------------------------------
# Jeu de démonstration (OF 1000141 à 1000146 comme dans le rapport)
# ---------------------------------------------------------------------------
def build_demo() -> Mes:
    sap = SapSimulator()
    t0 = now() - timedelta(days=1)
    sap.create_order("DXTR1034", 2, number="1000142", start=t0)
    sap.create_order("DXTR1034", 3, number="1000143", start=t0)
    sap.create_order("DXTR3034", 2, number="1000144", start=t0, release=False)
    sap.create_order("DXTR1034", 3, number="1000146", start=now())
    mes = Mes(sap=sap, grace_s=0)
    mes.sync()
    # OF 1000142 : produit entièrement, un vélo terminé, un vélo en cours d'emballage
    mes.launch("1000142")
    for op in ROUTING.operation:
        mes.start_step("1000142-01", op, "A. Tremblay")
        mes.finish_step("1000142-01", op)
    for op in ROUTING.operation[:9]:
        mes.start_step("1000142-02", op, "M. Gagnon")
        mes.finish_step("1000142-02", op)
    # OF 1000143 : lancé, premier vélo en assemblage
    mes.launch("1000143")
    for op in ROUTING.operation[:3]:
        mes.start_step("1000143-01", op, "A. Tremblay")
        mes.finish_step("1000143-01", op)
    mes.sync()
    mes.updates_log.clear()
    mes.grace_s = 30
    mes.set_priority("1000146", "Haute")
    mes.set_priority("1000144", "Basse")
    seed_machine_events(mes)
    return mes


def seed_machine_events(mes: Mes, seed: int = 11) -> None:
    """Journal d'état machine du jour depuis 6 h (ou les 8 dernières heures)."""
    rng = random.Random(seed)
    start = max(now().replace(hour=6, minute=0, second=0), now() - timedelta(hours=8))
    if start >= now():
        start = now() - timedelta(hours=8)
    for wc in WORK_CENTERS.code:
        t = start
        while t < now() - timedelta(minutes=20):
            state = rng.choices(MACHINE_STATES[:4], weights=[70, 12, 8, 6])[0]
            reason = "" if state == "Marche" else rng.choice(DOWNTIME_CAUSES)
            mes.set_machine_state(wc, state, "Système", reason, at=t)
            t += timedelta(minutes=rng.randint(15, 70) if state == "Marche" else rng.randint(4, 20))
        mes.set_machine_state(wc, "Marche", "Système", at=t)
