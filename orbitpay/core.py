"""Core escrow logic for OrbitPay.

An invoice is funded as a Stellar *claimable balance* with two
claimants racing on time predicates:

* the freelancer may claim once ``release_at`` has passed
  (predicate: NOT before release_at), and
* the payer may reclaim once ``refund_at`` has passed
  (predicate: NOT before refund_at, refund_at > release_at).

Whichever valid claim lands first spends the balance, so funds are
never custodied by OrbitPay itself — the ledger enforces the deal.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field

from stellar_sdk import (
    Asset,
    Claimant,
    ClaimPredicate,
    Keypair,
    Network,
    Server,
    TransactionBuilder,
)

TESTNET_HORIZON = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"


@dataclass
class Invoice:
    invoice_id: str
    title: str
    amount_xlm: str
    payer: str
    freelancer: str
    release_at: int          # unix seconds; freelancer claimable after
    refund_at: int           # unix seconds; payer reclaimable after
    memo: str = ""
    status: str = "draft"    # draft -> funded -> claimed | refunded
    balance_id: str | None = None
    fund_tx: str | None = None
    claim_tx: str | None = None
    created_at: int = field(default_factory=lambda: int(time.time()))

    def validate(self) -> None:
        if float(self.amount_xlm) <= 0:
            raise ValueError("amount must be positive")
        if self.refund_at <= self.release_at:
            raise ValueError("refund_at must be after release_at")
        Keypair.from_public_key(self.payer)
        Keypair.from_public_key(self.freelancer)
        if self.payer == self.freelancer:
            raise ValueError("payer and freelancer must differ")

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)


def make_invoice_id(title: str, payer: str, freelancer: str, nonce: str) -> str:
    raw = f"{title}|{payer}|{freelancer}|{nonce}".encode()
    return "inv_" + hashlib.sha256(raw).hexdigest()[:16]


def escrow_claimants(inv: Invoice) -> list[Claimant]:
    """Time-predicate claimants: freelancer first, payer refund second."""
    freelancer_pred = ClaimPredicate.predicate_not(
        ClaimPredicate.predicate_before_absolute_time(inv.release_at)
    )
    payer_pred = ClaimPredicate.predicate_not(
        ClaimPredicate.predicate_before_absolute_time(inv.refund_at)
    )
    return [
        Claimant(destination=inv.freelancer, predicate=freelancer_pred),
        Claimant(destination=inv.payer, predicate=payer_pred),
    ]


class OrbitPayClient:
    """Thin Horizon client; testnet by default, no custody of keys
    beyond the signer handed in for a single transaction."""

    def __init__(self, horizon_url: str = TESTNET_HORIZON):
        self.server = Server(horizon_url)
        self.passphrase = Network.TESTNET_NETWORK_PASSPHRASE

    # -- accounts -----------------------------------------------------
    def fund_testnet_account(self, public_key: str) -> dict:
        import urllib.request
        url = f"{FRIENDBOT}/?addr={public_key}"
        req = urllib.request.Request(url, headers={"User-Agent": "orbitpay/0.1"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def xlm_balance(self, public_key: str) -> str:
        acct = self.server.accounts().account_id(public_key).call()
        for b in acct["balances"]:
            if b["asset_type"] == "native":
                return b["balance"]
        return "0"

    # -- escrow -------------------------------------------------------
    def fund_invoice(self, inv: Invoice, payer_secret: str) -> Invoice:
        inv.validate()
        payer_kp = Keypair.from_secret(payer_secret)
        if payer_kp.public_key != inv.payer:
            raise ValueError("signer is not the invoice payer")
        source = self.server.load_account(inv.payer)
        tx = (
            TransactionBuilder(source, self.passphrase, base_fee=1000)
            .append_create_claimable_balance_op(
                asset=Asset.native(),
                amount=inv.amount_xlm,
                claimants=escrow_claimants(inv),
            )
            .add_text_memo(inv.invoice_id[:28])
            .set_timeout(120)
            .build()
        )
        tx.sign(payer_kp)
        resp = self.server.submit_transaction(tx)
        inv.fund_tx = resp["hash"]
        inv.balance_id = self._balance_id_from_tx(resp["hash"])
        inv.status = "funded"
        return inv

    def _balance_id_from_tx(self, tx_hash: str) -> str | None:
        effects = self.server.effects().for_transaction(tx_hash).call()
        for e in effects["_embedded"]["records"]:
            if e["type"] == "claimable_balance_created":
                return e["balance_id"]
        return None

    def claim_invoice(self, inv: Invoice, claimant_secret: str) -> Invoice:
        if not inv.balance_id:
            raise ValueError("invoice has no claimable balance id")
        kp = Keypair.from_secret(claimant_secret)
        if kp.public_key not in (inv.payer, inv.freelancer):
            raise ValueError("signer is not a claimant")
        source = self.server.load_account(kp.public_key)
        tx = (
            TransactionBuilder(source, self.passphrase, base_fee=1000)
            .append_claim_claimable_balance_op(balance_id=inv.balance_id)
            .add_text_memo(inv.invoice_id[:28])
            .set_timeout(120)
            .build()
        )
        tx.sign(kp)
        resp = self.server.submit_transaction(tx)
        inv.claim_tx = resp["hash"]
        inv.status = "claimed" if kp.public_key == inv.freelancer else "refunded"
        return inv

    # -- verification -------------------------------------------------
    def verify_tx(self, tx_hash: str) -> dict:
        tx = self.server.transactions().transaction(tx_hash).call()
        return {
            "hash": tx["hash"],
            "successful": tx["successful"],
            "ledger": tx["ledger"],
            "created_at": tx["created_at"],
            "memo": tx.get("memo"),
            "source_account": tx["source_account"],
        }

    def balance_state(self, balance_id: str) -> dict | None:
        try:
            cb = self.server.claimable_balances().claimable_balance(balance_id).call()
        except Exception:
            return None  # spent / not found
        return {"amount": cb["amount"], "asset": cb["asset"],
                "claimants": [c["destination"] for c in cb["claimants"]]}
