"""Zero-dependency dashboard + agent API (stdlib http.server).

GET  /                 dashboard (invoice list, live tx links)
GET  /api/invoices     JSON list          (for AI agents / x402-style)
POST /api/invoices     create draft invoice JSON
GET  /api/verify/<tx>  Horizon verification of a transaction
Invoices persist to invoices.json next to the working directory.
Signing/funding stays in the CLI so the web layer never holds keys.
"""
import json, os, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from .core import Invoice, OrbitPayClient, make_invoice_id

STORE = os.environ.get("ORBITPAY_STORE", "invoices.json")

def load():
    try:
        with open(STORE) as f: return json.load(f)
    except FileNotFoundError: return []

def save(rows):
    with open(STORE, "w") as f: json.dump(rows, f, indent=2)

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path == "/api/invoices":
            return self._send(200, json.dumps(load()))
        if self.path.startswith("/api/verify/"):
            tx = self.path.rsplit("/", 1)[1]
            try: return self._send(200, json.dumps(OrbitPayClient().verify_tx(tx)))
            except Exception as e: return self._send(404, json.dumps({"error": str(e)}))
        rows = "".join(
            f"<tr><td>{r['invoice_id']}</td><td>{r['title']}</td>"
            f"<td>{r['amount_xlm']} XLM</td><td>{r['status']}</td>"
            f"<td>{('<a href=https://stellar.expert/explorer/testnet/tx/'+r['fund_tx']+'>fund tx</a>') if r.get('fund_tx') else '-'}</td></tr>"
            for r in load()) or "<tr><td colspan=5>No invoices yet</td></tr>"
        html = ("<h1>OrbitPay</h1><p>Milestone escrow invoices on Stellar "
                "(claimable balances, no custodian).</p><table border=1 "
                "cellpadding=6><tr><th>ID</th><th>Title</th><th>Amount</th>"
                f"<th>Status</th><th>Proof</th></tr>{rows}</table>")
        return self._send(200, html, "text/html")
    def do_POST(self):
        if self.path != "/api/invoices": return self._send(404, "{}")
        n = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(n) or b"{}")
        now = int(time.time())
        inv = Invoice(
            invoice_id=make_invoice_id(data["title"], data["payer"],
                                       data["freelancer"], str(now)),
            title=data["title"], amount_xlm=str(data["amount_xlm"]),
            payer=data["payer"], freelancer=data["freelancer"],
            release_at=now + int(data.get("release_in", 3600)),
            refund_at=now + int(data.get("refund_in", 604800)),
            memo=data.get("memo", ""))
        try: inv.validate()
        except Exception as e: return self._send(400, json.dumps({"error": str(e)}))
        rows = load(); rows.append(json.loads(inv.to_json())); save(rows)
        return self._send(201, inv.to_json())
    def log_message(self, *a): pass

def main():
    port = int(os.environ.get("PORT", "8787"))
    print(f"OrbitPay dashboard on http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), H).serve_forever()

if __name__ == "__main__": main()
