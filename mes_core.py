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
            raise SapUnavailable("SAP Gateway injoignable (délai dépassé)")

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
            return "Déjà enregistrée (clé d'idempotence)"
        of, op = payload["order_number"], payload["operation"]
        order = self.orders.get(of)
        if order is None:
            raise SapRefusal(f"OF {of} inexistant")
        if order["status"] in ("TECO", "CRTD"):
            raise SapRefusal(f"OF {of} au statut {order['status']} : confirmation impossible")
        good, scrap = self.op_confirmed[(of, op)]
        new_total = good + scrap + payload["good"] + payload["scrap"]
        if new_total > order["qty_planned"]:  # contrôle ajouté dans la méthode ABAP
            raise SapRefusal(
                f"Quantité {new_total} > quantité prévue {order['qty_planned']} (op. {op})")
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
        return f"Confirmation {conf_no} créée"

    def post_goods_movement(self, key: str, payload: dict) -> str:
        """GoodsMovementSet (POST) → BAPI_GOODSMVT_CREATE (261 / 101)."""
        self._check()
        if key in self.received_keys:
            return "Déjà enregistré (clé d'idempotence)"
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
        return f"Document article {doc} créé"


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
            return f"Synchronisation impossible : {exc}"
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
            if u["etat"] != "En cours":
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

    def start_step(self, unit_id: str, op: str, operator: str, source: str = "Écran") -> None:
        st = self.steps[(unit_id, op)]
        st.update(status="En cours", debut=now(), operateur=operator, source=source)

    def finish_step(self, unit_id: str, op: str, conforming: bool = True,
                    defect: str | None = None, measures: dict | None = None) -> str:
        st = self.steps[(unit_id, op)]
        unit = next(u for u in self.units if u["unit_id"] == unit_id)
        st["fin"] = now()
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
        return self.send_pending(limit=50)

    # --- file d'envoi « stocker puis transmettre » -----------------------------
    def _enqueue(self, kind: str, payload: dict) -> None:
        if kind == "GOODS_MVT" and not getattr(self.sap, "supports_goods_movements", True):
            return  # service SAP sans entité de mouvement de stock : rien à transmettre
        self.outbound.append({"message_id": str(uuid.uuid4()), "type": kind,
                              "payload": payload, "etat": "EN ATTENTE", "tentatives": 0,
                              "reponse": "", "cree_le": now(), "maj_le": now()})

    def _send(self, msg: dict) -> None:
        msg["etat"] = "ENVOI"
        msg["tentatives"] += 1
        try:
            if msg["type"] == "CONF_OPERATION":
                msg["reponse"] = self.sap.post_confirmation(msg["message_id"], msg["payload"])
            else:
                msg["reponse"] = self.sap.post_goods_movement(msg["message_id"], msg["payload"])
            msg["etat"] = "OK"
        except SapRefusal as exc:  # HTTP 400 : ne pas retenter
            msg["etat"], msg["reponse"] = "REFUS", f"HTTP 400 : {exc}"
        except SapUnavailable as exc:  # autre erreur : retenter plus tard
            msg["etat"], msg["reponse"] = "ERREUR", str(exc)
        msg["maj_le"] = now()

    def send_pending(self, limit: int = 20) -> str:
        pending = [m for m in self.outbound if m["etat"] == "EN ATTENTE"][:limit]
        for m in pending:
            self._send(m)
        states = [m["etat"] for m in pending]
        if not states:
            return "Aucun envoi"
        if all(s == "OK" for s in states):
            return f"{len(states)} message(s) transmis à SAP"
        return (f"{states.count('OK')} transmis, {states.count('ERREUR')} en erreur "
                f"(seront repris), {states.count('REFUS')} refusé(s)")

    def retry_outbound(self, limit: int = 20) -> int:
        todo = [m for m in self.outbound if m["etat"] in ("ERREUR", "EN ATTENTE")][:limit]
        for m in todo:
            self._send(m)
        return len(todo)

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
    mes = Mes(sap=sap)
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
    return mes
