"""Offline hand-off for the Viola Ledger Converges entry.

The trading loop itself runs on the entrant's machine, around the clock,
against the live predicted.gg paper venue.  This small program is the
only piece the make.fun sandbox executes, and its whole job is to pass
the signed bind receipt through untouched: read PREDICTED.json from the
bot directory, sanity-check its shape, and write the same document to
the output directory.  A malformed receipt should fail here, loudly,
instead of surfacing as a mystery invalid at the deadline reading.
"""

import json
import os
import sys


def receipt_problems(doc):
    """Return a list of shape problems with a bind document."""
    problems = []
    if not isinstance(doc, dict):
        return ["top level is not a JSON object"]
    handle = doc.get("handle")
    if not isinstance(handle, str) or not handle.strip():
        problems.append("handle is missing")
    order = doc.get("order")
    if not isinstance(order, dict):
        problems.append("order block is missing")
        order = {}
    nonce = order.get("client_order_id", "")
    if not (isinstance(nonce, str) and nonce.startswith("mf1:") and len(nonce) == 44):
        problems.append("bind nonce is not mf1: plus forty characters")
    if order.get("symbol") != "BTC-USD":
        problems.append("bind order is not the resting BTC-USD order")
    receipt = doc.get("receipt")
    if not isinstance(receipt, dict) or not receipt.get("signature"):
        problems.append("signed receipt is missing")
    return problems


def main():
    bot_dir = os.environ.get("MAKEFUN_BOT_DIR", "/bot")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    source = os.path.join(bot_dir, "PREDICTED.json")
    try:
        with open(source, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        print("ledger-converges: cannot read bind file: %s" % exc, file=sys.stderr)
        return 1
    problems = receipt_problems(doc)
    if problems:
        for problem in problems:
            print("ledger-converges: bad bind receipt: %s" % problem, file=sys.stderr)
        return 1
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "PREDICTED.json")
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("ledger-converges: bind receipt for %s handed over" % doc["handle"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
