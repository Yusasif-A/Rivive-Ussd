"""
Simulated electricity distribution company (DisCo) and bank.

Same rule as the telco simulator: the agent may do things that are reversible
or that the customer has already paid for; anything that moves money back,
changes ownership or cannot be undone is HUMAN_ONLY and raises PermissionDenied.

The data is in-memory and resets on every worker start. In production these
methods are where the real DisCo vending API and the bank's core would be
called.
"""

from __future__ import annotations

import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("rivive.utility_api")

NOW = datetime.now(timezone.utc)


class NotFound(Exception):
    pass


class PermissionDenied(Exception):
    pass


class InsufficientFunds(Exception):
    pass


def _ref(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def _token() -> str:
    digits = "".join(random.choice("0123456789") for _ in range(20))
    return "-".join(digits[i : i + 4] for i in range(0, 20, 4))


# ---------------------------------------------------------------------------
# Electricity
# ---------------------------------------------------------------------------

METERS: dict[str, dict] = {
    # Keyed by the customer's phone number, which is how the DisCo finds them
    # when they call.
    "+2348031234567": {
        "meterNumber": "45071234567",
        "meterType": "PREPAID",
        "customerName": "Yusuf Ogunlesi",
        "address": "14 Adeniran Ogunsanya Street, Surulere, Lagos",
        "band": "A",
        "tariffPerKwh": 209.50,
        "unitsRemainingKwh": 3.2,
        "vends": [
            {
                "reference": "VND-7781",
                "amount": 5000.0,
                "channel": "BANK_APP",
                "timestamp": (NOW - timedelta(minutes=40)).isoformat(),
                # Paid, never delivered: the commonest prepaid-meter complaint.
                "status": "PAID_TOKEN_NOT_DELIVERED",
                "token": None,
                "units": 23.87,
            },
            {
                "reference": "VND-7702",
                "amount": 10000.0,
                "channel": "USSD",
                "timestamp": (NOW - timedelta(days=9)).isoformat(),
                "status": "DELIVERED",
                "token": "4821-0093-1174-5520-8812",
                "units": 47.73,
            },
        ],
    },
}

ELECTRICITY_HUMAN_ONLY = frozenset(
    {"change_band", "refund_vend", "change_meter_owner", "reconnect_supply"}
)


class SimulatedDisco:
    def __init__(self) -> None:
        import copy

        self._meters = copy.deepcopy(METERS)
        self.audit: list[dict] = []

    def _log(self, op: str, detail: dict) -> None:
        self.audit.append(
            {"op": op, "at": datetime.now(timezone.utc).isoformat(), **detail}
        )
        logger.info("DISCO %s %s", op, detail)

    def meter_for(self, msisdn: str) -> dict:
        meter = self._meters.get(msisdn)
        if meter is None:
            raise NotFound("No meter is registered to this phone number.")
        return meter

    def find_meter(self, meter_number: str) -> tuple[str, dict]:
        digits = "".join(c for c in meter_number if c.isdigit())
        for msisdn, meter in self._meters.items():
            if meter["meterNumber"] == digits:
                return msisdn, meter
        raise NotFound(f"No meter with number {meter_number}.")

    def resend_stuck_token(self, msisdn: str) -> dict:
        meter = self.meter_for(msisdn)
        stuck = next(
            (v for v in meter["vends"] if v["status"] == "PAID_TOKEN_NOT_DELIVERED"),
            None,
        )
        if stuck is None:
            raise NotFound("There is no paid-but-undelivered token on this meter.")
        stuck["token"] = _token()
        stuck["status"] = "DELIVERED"
        self._log("resend_stuck_token", {"meter": meter["meterNumber"], "ref": stuck["reference"]})
        return stuck

    def buy_token(self, msisdn: str, amount: float, funding_balance: float) -> dict:
        meter = self.meter_for(msisdn)
        if amount < 1000:
            raise PermissionDenied("The minimum vend is one thousand Naira.")
        if amount > funding_balance:
            raise InsufficientFunds(
                f"The linked account has {funding_balance:,.0f} Naira; "
                f"the purchase is {amount:,.0f} Naira."
            )
        units = round(amount / meter["tariffPerKwh"], 2)
        vend = {
            "reference": _ref("VND"),
            "amount": amount,
            "channel": "RIVIVE_VOICE",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "DELIVERED",
            "token": _token(),
            "units": units,
        }
        meter["vends"].insert(0, vend)
        self._log("buy_token", {"meter": meter["meterNumber"], "amount": amount})
        return vend

    def report_outage(self, msisdn: str, description: str) -> dict:
        meter = self.meter_for(msisdn)
        ticket = {"ticketId": _ref("OUT"), "meter": meter["meterNumber"], "description": description}
        self._log("report_outage", ticket)
        return ticket

    def human_only(self, op: str) -> None:
        if op in ELECTRICITY_HUMAN_ONLY:
            raise PermissionDenied(f"{op} must be done by a person.")


# ---------------------------------------------------------------------------
# Bank
# ---------------------------------------------------------------------------

ACCOUNTS: dict[str, dict] = {
    "+2348031234567": {
        "accountNumber": "0123456789",
        "accountName": "Yusuf Ogunlesi",
        "balance": 152_340.50,
        "cardStatus": "ACTIVE",
        "dailyLimit": 200_000.0,
        "beneficiaries": [
            {"alias": "landlord", "name": "Babatunde Coker", "bank": "Zenith Bank", "accountNumber": "2087654321"},
            {"alias": "mum", "name": "Funke Ogunlesi", "bank": "Access Bank", "accountNumber": "0698765432"},
            {"alias": "brother", "name": "Tunde Ogunlesi", "bank": "UBA", "accountNumber": "2123456789"},
        ],
        "transactions": [
            {"reference": "TRF-1001", "amount": -15000.0, "narration": "Transfer to Funke Ogunlesi", "timestamp": (NOW - timedelta(days=2)).isoformat()},
            {"reference": "POS-2231", "amount": -8200.0, "narration": "POS purchase, Shoprite Surulere", "timestamp": (NOW - timedelta(days=1)).isoformat()},
            {"reference": "SAL-0099", "amount": 180000.0, "narration": "Salary credit", "timestamp": (NOW - timedelta(days=5)).isoformat()},
        ],
    },
}

BANK_HUMAN_ONLY = frozenset(
    {"reverse_transfer", "unfreeze_card", "close_account", "change_phone_number", "raise_limit"}
)

# A voice transfer above this goes to a person, whatever the balance.
VOICE_TRANSFER_CAP = 50_000.0


class SimulatedBank:
    def __init__(self) -> None:
        import copy

        self._accounts = copy.deepcopy(ACCOUNTS)
        self.audit: list[dict] = []

    def _log(self, op: str, detail: dict) -> None:
        self.audit.append({"op": op, "at": datetime.now(timezone.utc).isoformat(), **detail})
        logger.info("BANK %s %s", op, detail)

    def account_for(self, msisdn: str) -> dict:
        acct = self._accounts.get(msisdn)
        if acct is None:
            raise NotFound("No account is registered to this phone number.")
        return acct

    def find_beneficiary(self, msisdn: str, who: str) -> dict:
        acct = self.account_for(msisdn)
        needle = who.lower().strip()
        for b in acct["beneficiaries"]:
            if needle in (b["alias"], b["name"].lower()) or needle in b["name"].lower():
                return b
        raise NotFound(f"No saved beneficiary called {who}.")

    def transfer(self, msisdn: str, beneficiary: dict, amount: float) -> dict:
        acct = self.account_for(msisdn)
        if acct["cardStatus"] == "FROZEN":
            raise PermissionDenied("The account is frozen; transfers are blocked.")
        if amount > VOICE_TRANSFER_CAP:
            raise PermissionDenied(
                f"Voice transfers are capped at {VOICE_TRANSFER_CAP:,.0f} Naira."
            )
        if amount > acct["balance"]:
            raise InsufficientFunds(
                f"Balance is {acct['balance']:,.2f} Naira; transfer is {amount:,.2f} Naira."
            )
        acct["balance"] = round(acct["balance"] - amount, 2)
        ref = _ref("TRF")
        acct["transactions"].insert(
            0,
            {"reference": ref, "amount": -amount, "narration": f"Transfer to {beneficiary['name']}", "timestamp": datetime.now(timezone.utc).isoformat()},
        )
        self._log("transfer", {"to": beneficiary["name"], "amount": amount, "ref": ref})
        return {"reference": ref, "newBalance": acct["balance"]}

    def debit(self, msisdn: str, amount: float, narration: str) -> float:
        """Used when another line (electricity, airtime) is paid from the account."""
        acct = self.account_for(msisdn)
        if amount > acct["balance"]:
            raise InsufficientFunds(f"Balance is {acct['balance']:,.2f} Naira.")
        acct["balance"] = round(acct["balance"] - amount, 2)
        acct["transactions"].insert(
            0,
            {"reference": _ref("DBT"), "amount": -amount, "narration": narration, "timestamp": datetime.now(timezone.utc).isoformat()},
        )
        return acct["balance"]

    def freeze_card(self, msisdn: str, reason: str) -> dict:
        acct = self.account_for(msisdn)
        acct["cardStatus"] = "FROZEN"
        self._log("freeze_card", {"reason": reason})
        return acct

    def human_only(self, op: str) -> None:
        if op in BANK_HUMAN_ONLY:
            raise PermissionDenied(f"{op} must be done by a person.")


disco = SimulatedDisco()
bank = SimulatedBank()
