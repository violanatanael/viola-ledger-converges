"""Create the PREDICTED.json bind receipt for this entry.

The make.fun rules tie a predicted.gg agent to an entry through one
resting order that can never fill: a BTC-USD limit buy at one dollar,
carrying a deterministic nonce derived from the competition slug, the
make.fun account id, and the predicted.gg agent id.  Running this
script places that order (or finds it again, since the nonce doubles
as the idempotency key) and writes {handle, order, receipt} to
PREDICTED.json beside this file.

Configuration comes from the environment, never from the repository:
CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_HANDLE.
An optional --env-file loads KEY=value lines first.
"""

import base64
import hashlib
import json
import os
import sys
import urllib.request

SLUG = "predicted-predictions-week-01"
API = os.environ.get("CT_API_URL", "https://api.predicted.gg")


def load_env_file(path):
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def bind_nonce(account_id, agent_id):
    seed = "makefun predicted bind v1\n%s\n%s\n%s" % (SLUG, account_id, agent_id)
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii").rstrip("=").lower()
    return "mf1:" + encoded[:40]


def call(method, path, key, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Accept-Encoding", "gzip")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            import gzip

            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def main(argv):
    if "--env-file" in argv:
        load_env_file(argv[argv.index("--env-file") + 1])
    key = os.environ["CT_API_KEY"]
    handle = os.environ["PREDICTED_HANDLE"]
    nonce = bind_nonce(os.environ["MAKEFUN_ACCOUNT_ID"], os.environ["PREDICTED_AGENT_ID"])
    order_body = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "time_in_force": "gtc",
        "qty": "0.0001",
        "limit_price": "1",
    }
    answer = call("POST", "/v1/orders", key, order_body)
    doc = {"handle": handle, "order": answer["order"], "receipt": answer["receipt"]}
    here = os.path.dirname(os.path.abspath(__file__))
    target = os.path.join(here, "PREDICTED.json")
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("bind order %s nonce %s written to PREDICTED.json" % (answer["order"]["id"], nonce))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
