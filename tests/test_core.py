import time, pytest
from stellar_sdk import Keypair
from orbitpay.core import Invoice, escrow_claimants, make_invoice_id

def inv(**kw):
    now = int(time.time())
    base = dict(invoice_id="inv_x", title="t", amount_xlm="10",
                payer=Keypair.random().public_key,
                freelancer=Keypair.random().public_key,
                release_at=now + 60, refund_at=now + 3600)
    base.update(kw); return Invoice(**base)

def test_valid_invoice():
    inv().validate()

def test_refund_must_follow_release():
    now = int(time.time())
    with pytest.raises(ValueError):
        inv(release_at=now + 3600, refund_at=now + 60).validate()

def test_same_party_rejected():
    k = Keypair.random().public_key
    with pytest.raises(ValueError): inv(payer=k, freelancer=k).validate()

def test_claimants_are_time_predicates():
    i = inv(); cs = escrow_claimants(i)
    assert [c.destination for c in cs] == [i.freelancer, i.payer]
    for c in cs: assert c.predicate is not None

def test_invoice_id_stable_and_scoped():
    a = make_invoice_id("t", "G1", "G2", "n"); b = make_invoice_id("t", "G1", "G2", "n")
    assert a == b and a.startswith("inv_") and len(a) == 20
