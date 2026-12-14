# OrbitPay — milestone escrow invoices on Stellar

OrbitPay lets a client pay a freelancer (or an AI agent) through a
**time-locked escrow that nobody custodies**. Funding an invoice
creates a Stellar *claimable balance* with two claimants racing on
time predicates:

- **Freelancer** can claim after `release_at`
  (predicate: `NOT before release_at`)
- **Payer** can reclaim after `refund_at > release_at`
  (predicate: `NOT before refund_at`)

The first valid claim spends the balance, so the ledger itself
enforces the deal — no platform wallet, no trust in OrbitPay.
Built for Indonesian freelancers and agent-to-agent work where
cross-border escrow is usually slow, expensive, or unavailable.
An HTTP JSON API lets AI agents create invoices programmatically;
signing/funding stays in the CLI so the web layer never holds keys.

## Verified on Stellar testnet (14 Dec 2026)

Full live cycle — friendbot funding → escrow → predicate release →
claim — executed from this repo:

| Step | Transaction |
|---|---|
| Escrow funded (25 XLM claimable balance) | `ca149d69d404ab09753b2762d025f3de1da689103481c3e7db9b89e2a2893e31` |
| Freelancer claim after release | `be8666e503c8d58270913c7cb57f948c1018b54696863b25b362f2fc546500b8` |

- Payer: `GB3HQZFBPBWH3UZNAVTBXBZDEKPJYP3KK2H6CRSD7P7CUJ4ETQ5EXNPS`
- Freelancer: `GBDGB2O4A2EMRZG3KPLNQGUEGH325T5KHHYWFCFDZDYK47BHXKGVBV32`
- Claimable balance ID: `00000000e02e72ef2ac629154fda908d6a557cff68ae374dba7d907465d6c02f9a2e3194`
- Explorer: https://stellar.expert/explorer/testnet/tx/ca149d69d404ab09753b2762d025f3de1da689103481c3e7db9b89e2a2893e31
- Raw result: `demo-result.json`

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest

# tests (5)
.venv/bin/python -m pytest tests -q

# full live testnet demo (creates + funds throwaway accounts)
.venv/bin/python -m orbitpay.cli demo --amount 25 --release-in 20

# verify any transaction against Horizon
.venv/bin/python -m orbitpay.cli verify <tx_hash>

# dashboard + agent API on http://127.0.0.1:8787
.venv/bin/python -m orbitpay.server
curl -X POST localhost:8787/api/invoices -H 'Content-Type: application/json' -d '{
  "title":"Logo milestone","amount_xlm":"25",
  "payer":"G...","freelancer":"G...","release_in":3600,"refund_in":604800}'
curl localhost:8787/api/invoices
curl localhost:8787/api/verify/<tx_hash>
```

## Design notes / honest limits

- Testnet demo; mainnet use needs the same code with the public
  passphrase + Horizon URL (no friendbot).
- Release is time-based today; condition-based release (delivery
  proof hash, oracle, multisig approver) is the next step — the
  predicate model already supports composing conditions.
- Native XLM only in v0.1; issued assets (e.g. USDC) slot into the
  same claimable-balance flow.

## Stack
Python 3.12, stellar-sdk, Horizon testnet. Web layer is stdlib-only.
