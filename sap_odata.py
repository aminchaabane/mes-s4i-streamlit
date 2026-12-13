"""Client OData pour un vrai système SAP S/4HANA.

Remplace ``mes_core.SapSimulator`` quand l'application est configurée en mode
« reel ». Il appelle le service ``Z_E1_034_PRODORD_SRV`` décrit dans le rapport
(annexe I) et reprend les conventions des bibliothèques Ignition ``sapSync`` et
``sapConfirm`` :

* entités ``ProductionOrderSet``, ``OperationSet`` et ``ConfirmationSet`` ;
* dates OData V2 au format ``/Date(millisecondes)/`` ;
* numéro d'OF renvoyé sans ses zéros de tête ;
* jeton CSRF obtenu par un GET sur la racine du service, puis POST dans la même
  session HTTP (sinon SAP Gateway répond HTTP 403) ;
* heures d'exécution envoyées en ``AAAAMMJJ`` / ``HHMMSS`` à l'heure du serveur SAP ;
* HTTP 400 = refus métier (non retenté) ; toute autre erreur = à retenter.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import requests

from i18n import _t
from mes_core import SapRefusal, SapUnavailable, now

# Ordre de priorité pour résumer le statut système SAP (Sttxt)
STATUS_PRIORITY = ["TECO", "DLV", "CNF", "PCNF", "REL", "CRTD"]


def short_order(aufnr: str) -> str:
    """'000001000142' -> '1000142'."""
    s = (aufnr or "").strip()
    return s.lstrip("0") if s.isdigit() else s


def odata_date(value: str | None) -> date | None:
    """'/Date(1794355200000)/' -> date (UTC, comme sapSync)."""
    if not value or not value.startswith("/Date("):
        return None
    millis = int(value[6:-2].split("+")[0].split("-")[0])
    return datetime.fromtimestamp(millis / 1000, tz=timezone.utc).date()


def main_status(sttxt: str | None) -> str:
    codes = (sttxt or "").split()
    for code in STATUS_PRIORITY:
        if code in codes:
            return "CNF DLV" if code == "DLV" else code
    return codes[0] if codes else "?"


def qty(value) -> int:
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        return 0


@dataclass
class SapODataClient:
    base_url: str
    user: str
    password: str
    sap_client: str = "110"
    sap_timezone: str = "America/Los_Angeles"
    plant: str | None = None
    verify_tls: bool = True
    timeout: int = 30
    available: bool = True  # interrupteur manuel de l'écran (panne simulée)
    # Attributs lus par l'interface (mêmes noms que le simulateur)
    confirmations: list = field(default_factory=list)
    goods_movements: list = field(default_factory=list)
    orders: dict = field(default_factory=dict)
    mode: str = "reel"
    # Passer à True quand l'entité GoodsMovementSet existe dans le service
    supports_goods_movements: bool = False

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")

    def __getstate__(self) -> dict:
        # Le mot de passe n'est jamais écrit sur disque avec l'état du MES
        state = dict(self.__dict__)
        state["password"] = ""
        return state

    # --- HTTP ---------------------------------------------------------------
    def _session(self) -> requests.Session:
        s = requests.Session()
        s.auth = (self.user, self.password)
        s.verify = self.verify_tls
        s.headers["Accept"] = "application/json"
        return s

    def _params(self, extra: dict | None = None) -> dict:
        p = {"sap-client": self.sap_client, "$format": "json"}
        p.update(extra or {})
        return p

    def _check(self) -> None:
        if not self.available:
            raise SapUnavailable(_t("Connexion à SAP coupée depuis l'écran"))

    def _get(self, entity_set: str, extra: dict | None = None) -> list[dict]:
        self._check()
        try:
            r = self._session().get(f"{self.base_url}/{entity_set}",
                                    params=self._params(extra), timeout=self.timeout)
        except requests.RequestException as exc:
            raise SapUnavailable(_t("SAP injoignable : {0}", (exc.__class__.__name__))) from exc
        if r.status_code != 200:
            raise SapUnavailable(_t("{0} : HTTP {1} {2}", (entity_set), (r.status_code), (_error_text(r))))
        return r.json()["d"]["results"]

    def ping(self) -> str:
        """Vérifie l'accès au service (métadonnées) et les identifiants."""
        try:
            r = self._session().get(f"{self.base_url}/$metadata",
                                    params={"sap-client": self.sap_client},
                                    timeout=self.timeout)
        except requests.RequestException as exc:
            return _t("Échec : {0} ({1})", (exc.__class__.__name__), (exc))
        if r.status_code == 200:
            return _t("Connexion réussie : métadonnées du service lues.")
        if r.status_code == 401:
            return _t("HTTP 401 : identifiants refusés.")
        return _t("HTTP {0} : {1}", (r.status_code), (_error_text(r)))

    # --- lecture (sapSync) ---------------------------------------------------
    def get_orders(self) -> list[dict]:
        rows = []
        for o in self._get("ProductionOrderSet"):
            if self.plant and o.get("Werks") != self.plant:
                continue
            number = short_order(o["Aufnr"])
            row = {
                "order_number": number,
                "type": o.get("Auart"),
                "plant": o.get("Werks"),
                "material": (o.get("Matnr") or "").strip(),
                "qty_planned": qty(o.get("Gamng")),
                "qty_confirmed": qty(o.get("Igmng")),
                "qty_scrap": 0,  # non exposé par le service
                "status": main_status(o.get("Sttxt")),
                "status_text": (o.get("Sttxt") or "").strip(),
                "start_date": odata_date(o.get("Gstrp")),
                "end_date": odata_date(o.get("Gltrp")),
                "changed_at": now(),
            }
            rows.append(row)
        self.orders = {r["order_number"]: r for r in rows}
        return rows

    def get_operations(self) -> list[dict]:
        rows = []
        for o in self._get("OperationSet"):
            number = short_order(o["Aufnr"])
            if self.orders and number not in self.orders:
                continue
            rows.append({
                "order_number": number,
                "operation": o.get("Vornr"),
                "description": o.get("Ltxa1"),
                "poste": o.get("Arbpl"),
                "qty_planned": qty(o.get("Mgvrg")),
                "qty_confirmed": qty(o.get("Lmnga")),
                "qty_scrap": 0,  # non exposé par OperationSet
            })
        return rows

    # --- écriture (sapConfirm) -------------------------------------------------
    def _sap_dt(self, d: datetime | None) -> tuple[str, str]:
        if d is None:
            return "", ""
        local = d.astimezone() if d.tzinfo else d.replace(tzinfo=datetime.now().astimezone().tzinfo)
        sap = local.astimezone(ZoneInfo(self.sap_timezone))
        return sap.strftime("%Y%m%d"), sap.strftime("%H%M%S")

    def post_confirmation(self, key: str, payload: dict) -> str:
        self._check()
        body = {
            "Aufnr": str(payload["order_number"]),
            "Vornr": payload.get("operation") or "",
            "Yield": "%.3f" % float(payload.get("good", 0)),
            "Scrap": "%.3f" % float(payload.get("scrap", 0)),
            "Finconf": "",  # calculée par la méthode ABAP pour une opération
        }
        sd, st = self._sap_dt(payload.get("start"))
        fd, ft = self._sap_dt(payload.get("end"))
        if sd:
            body.update(Startdate=sd, Starttime=st)
        if fd:
            body.update(Findate=fd, Fintime=ft)
        session = self._session()  # même session : cookie + jeton CSRF
        try:
            r = session.get(f"{self.base_url}/", params={"sap-client": self.sap_client},
                            headers={"X-CSRF-Token": "Fetch"}, timeout=self.timeout)
            token = r.headers.get("x-csrf-token")
            if not token:
                raise SapUnavailable(_t("Jeton CSRF non reçu (HTTP {0})", (r.status_code)))
            r = session.post(f"{self.base_url}/ConfirmationSet",
                             params={"sap-client": self.sap_client}, json=body,
                             headers={"X-CSRF-Token": token,
                                      "Content-Type": "application/json"},
                             timeout=self.timeout)
        except requests.RequestException as exc:
            raise SapUnavailable(_t("SAP injoignable : {0}", (exc.__class__.__name__))) from exc
        if r.status_code == 400:
            raise SapRefusal(_error_text(r))
        if r.status_code not in (200, 201):
            raise SapUnavailable(_t("HTTP {0} : {1}", (r.status_code), (_error_text(r))))
        try:
            message = r.json()["d"].get("Message") or "Confirmation enregistrée"
        except ValueError:
            message = "Confirmation enregistrée"
        self.confirmations.append({"confirmation": message, "key": key, **body,
                                   "posted_at": now()})
        return message

    def post_goods_movement(self, key: str, payload: dict) -> str:
        # Le service du rapport n'expose pas encore BAPI_GOODSMVT_CREATE.
        raise SapRefusal(_t("Mouvements de stock non exposés par Z_E1_034_PRODORD_SRV (entité GoodsMovementSet à ajouter dans SEGW)"))

    # --- transactions SAP : à faire dans SAP GUI en mode réel -----------------
    def create_order(self, *args, **kwargs):
        raise NotImplementedError(_t("Créez l'OF dans SAP (CO01)."))

    def release(self, *args, **kwargs):
        raise NotImplementedError(_t("Libérez l'OF dans SAP (CO02)."))

    def teco(self, *args, **kwargs):
        raise NotImplementedError(_t("Faites le TECO dans SAP (CO02)."))


def _error_text(r: requests.Response) -> str:
    try:
        return r.json()["error"]["message"]["value"]
    except (ValueError, KeyError, TypeError):
        return r.text[:300]
