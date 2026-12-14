"""OrbitPay CLI: demo / invoice / verify."""
import argparse, json, os, sys, time
from stellar_sdk import Keypair
from .core import Invoice, OrbitPayClient, make_invoice_id

def _save_keys(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(data, f)

def cmd_demo(args):
    """Full live testnet cycle: fund -> escrow -> release -> claim."""
    c = OrbitPayClient()
    payer, freelancer = Keypair.random(), Keypair.random()
    print("payer     ", payer.public_key)
    print("freelancer", freelancer.public_key)
    for kp in (payer, freelancer):
        c.fund_testnet_account(kp.public_key)
    print("friendbot funded both accounts")
    now = int(time.time())
    inv = Invoice(
        invoice_id=make_invoice_id("Logo design milestone", payer.public_key,
                                   freelancer.public_key, str(now)),
        title="Logo design milestone", amount_xlm=args.amount,
        payer=payer.public_key, freelancer=freelancer.public_key,
        release_at=now + args.release_in, refund_at=now + 86400,
        memo="OrbitPay demo")
    c.fund_invoice(inv, payer.secret)
    print("escrow funded  tx", inv.fund_tx)
    print("balance_id    ", inv.balance_id)
    print("state         ", c.balance_state(inv.balance_id))
    wait = inv.release_at - int(time.time()) + 6
    if wait > 0:
        print(f"waiting {wait}s for release predicate..."); time.sleep(wait)
    c.claim_invoice(inv, freelancer.secret)
    print("claimed        tx", inv.claim_tx)
    print("freelancer XLM", c.xlm_balance(freelancer.public_key))
    print("verify fund   ", c.verify_tx(inv.fund_tx))
    print("verify claim  ", c.verify_tx(inv.claim_tx))
    out = {"invoice": json.loads(inv.to_json()),
           "payer": payer.public_key, "freelancer": freelancer.public_key}
    with open(args.out, "w") as f: json.dump(out, f, indent=2)
    print("wrote", args.out)
    return 0

def cmd_verify(args):
    print(json.dumps(OrbitPayClient().verify_tx(args.tx), indent=2)); return 0

def main(argv=None):
    p = argparse.ArgumentParser(prog="orbitpay")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo"); d.add_argument("--amount", default="25")
    d.add_argument("--release-in", type=int, default=20)
    d.add_argument("--out", default="demo-result.json"); d.set_defaults(fn=cmd_demo)
    v = sub.add_parser("verify"); v.add_argument("tx"); v.set_defaults(fn=cmd_verify)
    a = p.parse_args(argv); return a.fn(a)

if __name__ == "__main__": sys.exit(main())
