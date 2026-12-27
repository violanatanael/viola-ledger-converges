"""Viola Ledger Converges: a near-certain prediction-market ledger.

Idea, stated plainly: the liquid binary contracts that resolve inside
this race window are mostly absurd-event markets pinned near 0.99
(Jesus returning, leaders falling, invasions that will not happen in
four days) plus a mid band around 0.91-0.98 (Bitcoin thresholds, a
ceasefire holding, Cuba headlines).  Buying the near-certain side of
many of them, sized small, turns the week into a slow convergence
toward 1.00 instead of one binary coin flip.  That shape suits the
MPPM gamma=10 scoring, which punishes variance hard: steady small
positive days beat a lottery ticket.

Risk, also plainly: there is no free lunch.  The shelf yields a few
tenths of a percent if everything resolves as priced, the mid band a
few percent, and a single mid-band flip costs its capped weight and
probably the paid places.  Caps per contract and per correlated
cluster are the only real defence, so they are enforced in code.

Mechanics:
- Prices come from Polymarket's public gamma API (predicted.gg sends
  no quotes); each contract below carries its gamma slug.
- Limit buys only, priced at the gamma ask for our side (one tick
  through it on fine-grained books), never above a per-contract cap,
  rounded to the instrument's price increment.
- Top-ups every five minutes until Dec 30 12:00 UTC toward a 95%
  deployed target; partial fills from the venue volume cap are
  normal and the resting remainder counts toward the target.
- A held contract whose bid collapses to 0.88 or below is sold out
  and never re-entered.
- From Jan 2 12:00 UTC, leftovers with a bid of 0.985 or better are
  harvested before the deadline reading.
- Every order is tagged mf1.<commit8>.<n>; the counter is persisted
  before each send and pending orders are reconciled by
  client_order_id after a restart, so a crash cannot double-buy.
"""

import gzip
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("CT_API_URL", "https://api.predicted.gg")
GAMMA = "https://gamma-api.polymarket.com"
RACE_END = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc)
ENTRY_CUTOFF = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
HARVEST_FROM = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
DEPLOY_TARGET = 0.95
STOP_BID = 0.88
HARVEST_BID = 0.985

# symbol, gamma slug, side we hold, target weight %, max buy price, cluster
CONTRACTS = [
    ("WILL_JESUS_CHRIST_RETURN_BEFORE_2027_NO.POLYMARKET", "will-jesus-christ-return-before-2027", "NO", 6.0, 0.999, "shelf"),
    ("XI_JINPING_OUT_BEFORE_2027_NO.POLYMARKET", "xi-jinping-out-before-2027", "NO", 6.0, 0.999, "shelf"),
    ("TRUMP_OUT_AS_PRESIDENT_BEFORE_2027_NO.POLYMARKET", "trump-out-as-president-before-2027", "NO", 6.0, 0.999, "shelf"),
    ("PUTIN_OUT_BEFORE_2027_346_NO.POLYMARKET", "putin-out-before-2027-346", "NO", 5.0, 0.999, "shelf"),
    ("STRAIT_OF_HORMUZ_TRAFFIC_RETURNS_TO_NORMA_73F2E66E_NO.POLYMARKET", "strait-of-hormuz-traffic-returns-to-normal-by-december-31", "NO", 5.0, 0.999, "iran"),
    ("WILL_THE_IRANIAN_REGIME_FALL_BY_THE_END_OF_2026_NO.POLYMARKET", "will-the-iranian-regime-fall-by-the-end-of-2026", "NO", 5.0, 0.999, "iran"),
    ("CLARITY_ACT_SIGNED_INTO_LAW_IN_2026_NO.POLYMARKET", "clarity-act-signed-into-law-in-2026", "NO", 5.0, 0.998, "shelf"),
    ("WILL_THE_US_INVADE_IRAN_BEFORE_2027_NO.POLYMARKET", "will-the-us-invade-iran-before-2027", "NO", 5.0, 0.998, "iran"),
    ("JENSEN_HUANG_ANNOUNCED_RESIGNATION_OR_REM_0557755C_NO.POLYMARKET", "jensen-huang-announced-resignation-or-removal-again-by-december-31-2026", "NO", 4.0, 0.998, "shelf"),
    ("WILL_NICOLS_MADURO_BE_THE_LEADER_OF_VENE_B71919E5_YES.POLYMARKET", "will-nicols-maduro-be-the-leader-of-venezuela-end-of-2026", "YES", 4.0, 0.997, "shelf"),
    ("WILL_BITCOIN_DIP_TO_35000_BY_DECEMBER_31_E4B4F639_NO.POLYMARKET", "will-bitcoin-dip-to-35000-by-december-31-2026-744-877-748-219-467-465-646-211-122-947-537-552-555-361-972-954-635-887-657-996-643", "NO", 4.0, 0.996, "btc"),
    ("RUSSIA_X_UKRAINE_CEASEFIRE_BY_DECEMBER_31_2026_NO.POLYMARKET", "russia-x-ukraine-ceasefire-by-december-31-2026", "NO", 4.0, 0.995, "shelf"),
    ("PETE_HEGSETH_OUT_AS_SECRETARY_OF_DEFENSE_F7178D64_NO.POLYMARKET", "pete-hegseth-out-as-secretary-of-defense-by-december-31", "NO", 4.0, 0.995, "shelf"),
    ("WILL_VARIATIONAL_LAUNCH_A_TOKEN_BY_DECEMB_9D1915F1_NO.POLYMARKET", "will-variational-launch-a-token-by-december-31-2026-577-621", "NO", 4.0, 0.999, "shelf"),
    ("WILL_BITCOIN_REACH_60K_IN_DECEMBER_2026_NO.POLYMARKET", "will-bitcoin-reach-60k-in-december-2026", "NO", 4.0, 0.99, "btc"),
    ("ISRAEL_X_IRAN_CEASEFIRE_CONTINUES_THROUG_839407D2_YES.POLYMARKET", "israel-x-iran-ceasefire-continues-through-december-28", "YES", 4.0, 0.982, "iran"),
    ("CUBAN_REGIME_FALLS_IN_2026_NO.POLYMARKET", "cuban-regime-falls-in-2026", "NO", 3.0, 0.982, "cuba"),
    ("WILL_BITCOIN_DIP_TO_40000_BY_DECEMBER_31_5AFB6E1A_NO.POLYMARKET", "will-bitcoin-dip-to-40000-by-december-31-2026-593-522-842-874-931-776-991-167-531-959", "NO", 3.0, 0.978, "btc"),
    ("WILL_BITCOIN_DIP_TO_46K_DECEMBER_21_27_2026_NO.POLYMARKET", "will-bitcoin-dip-to-46k-december-21-27-2026", "NO", 3.0, 0.968, "btc"),
    ("CUBA_LEADER_MIGUEL_DIAZ_CANEL_IN_US_CUSTO_C97F6E2D_NO.POLYMARKET", "cuba-leader-miguel-diaz-canel-in-us-custody-by-december-31", "NO", 2.5, 0.965, "cuba"),
    ("WILL_THE_US_INVADE_CUBA_IN_2026_NO.POLYMARKET", "will-the-us-invade-cuba-in-2026", "NO", 2.5, 0.955, "cuba"),
    ("WILL_GOOGLE_HAVE_THE_BEST_AI_MODEL_AT_THE_16E6F9F5_NO.POLYMARKET", "will-google-have-the-best-ai-model-at-the-end-of-december-2026", "NO", 3.0, 0.955, "ai"),
    ("ISRAEL_X_IRAN_CEASEFIRE_CONTINUES_THROUG_4D0D0E11_YES.POLYMARKET", "israel-x-iran-ceasefire-continues-through-december-31-415", "YES", 3.0, 0.94, "iran"),
    ("MIGUEL_DAZ_CANEL_OUT_AS_LEADER_OF_CUBA_BY_ACF2C3B8_NO.POLYMARKET", "miguel-daz-canel-out-as-leader-of-cuba-by-december-31-113-682", "NO", 2.0, 0.93, "cuba"),
]
CLUSTER_CAPS = {"cuba": 10.0, "btc": 15.0, "iran": 22.0, "ai": 4.0}


def load_env_file(path):
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def stamp():
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.key = os.environ["CT_API_KEY"]
        self.commit8 = os.environ["RACE_COMMIT8"]
        self.state_path = os.environ.get("BOT_STATE", "bot-state.json")
        self.log_path = os.environ.get("BOT_LOG", "bot.log")
        self.state = {"counter": 0, "pending": {}, "stopped": [], "harvested": []}
        if os.path.exists(self.state_path):
            with open(self.state_path, "r", encoding="utf-8") as fh:
                self.state.update(json.load(fh))
        self.increments = {}

    def log(self, message):
        line = "[%s] %s" % (stamp(), message)
        print(line, flush=True)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, indent=2)
        os.replace(tmp, self.state_path)

    def request(self, method, url, payload=None, auth=False):
        last_error = None
        for attempt in range(4):
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("Accept-Encoding", "gzip")
            req.add_header("User-Agent", "viola-ledger-converges/1.0")
            if auth:
                req.add_header("Authorization", "Bearer " + self.key)
            if data is not None:
                req.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                    return json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")
                if exc.code in (429, 503) and attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise RuntimeError("HTTP %d %s %s" % (exc.code, url, body[:300]))
            except Exception as exc:  # incomplete reads happen on this venue
                last_error = exc
                time.sleep(1 + attempt)
        raise RuntimeError("request failed %s: %s" % (url, last_error))

    def venue(self, method, path, payload=None):
        return self.request(method, API + path, payload, auth=True)

    def gamma_quote(self, slug, side):
        rows = self.request("GET", GAMMA + "/markets?" + urllib.parse.urlencode({"slug": slug}))
        if not rows:
            return None
        market = rows[0]
        yes_bid = market.get("bestBid")
        yes_ask = market.get("bestAsk")
        if yes_bid is None or yes_ask is None:
            prices = json.loads(market.get("outcomePrices") or "[0.5, 0.5]")
            mid = float(prices[0] if side == "YES" else prices[1])
            return mid - 0.002, mid + 0.002
        if side == "YES":
            return float(yes_bid), float(yes_ask)
        return 1.0 - float(yes_ask), 1.0 - float(yes_bid)

    def load_increments(self):
        page = self.venue(
            "GET", "/v1/instruments?asset_class=prediction&resolution_status=open&limit=500"
        )
        for item in page.get("items", []):
            self.increments[item["symbol"]] = (
                float(item["price_increment"]),
                float(item["min_qty"]),
            )

    def reconcile_pending(self):
        for client_id, symbol in list(self.state["pending"].items()):
            query = urllib.parse.urlencode({"client_order_id": client_id})
            page = self.venue("GET", "/v1/orders?" + query)
            found = page.get("items", [])
            if found:
                order = found[0]
                self.log(
                    "reconciled %s %s status=%s filled=%s"
                    % (client_id, symbol, order["status"], order["filled_qty"])
                )
            else:
                self.log("pending %s %s never landed; counter stays consumed" % (client_id, symbol))
            del self.state["pending"][client_id]
        self.save_state()

    def send_order(self, symbol, side, qty, limit_price):
        self.state["counter"] += 1
        client_id = "mf1.%s.%d" % (self.commit8, self.state["counter"])
        if self.dry_run:
            self.log(
                "DRY %s %s %s qty=%.2f limit=%.3f"
                % (client_id, side, symbol, qty, limit_price)
            )
            return None
        self.state["pending"][client_id] = symbol
        self.save_state()
        body = {
            "client_order_id": client_id,
            "symbol": symbol,
            "asset_class": "prediction",
            "side": side,
            "type": "limit",
            "time_in_force": "gtc",
            "qty": "%.2f" % qty,
            "limit_price": ("%.3f" % limit_price).rstrip("0").rstrip("."),
        }
        try:
            answer = self.venue("POST", "/v1/orders", body)
        except RuntimeError as exc:
            self.log("order %s refused: %s" % (client_id, exc))
            self.state["pending"].pop(client_id, None)
            self.save_state()
            return None
        order = answer["order"]
        self.log(
            "order %s %s %s qty=%.2f limit=%.3f id=%s status=%s"
            % (client_id, side, symbol, qty, limit_price, order["id"], order["status"])
        )
        fills = self.venue("GET", "/v1/fills?" + urllib.parse.urlencode({"order_id": order["id"]}))
        for fill in fills.get("items", []):
            self.log(
                "FILL CONFIRMED %s: %s %s %s @ %s"
                % (client_id, fill["side"], fill["qty"], symbol, fill["price"])
            )
        self.state["pending"].pop(client_id, None)
        self.save_state()
        return order

    def scaled_weights(self):
        weights = {}
        cluster_totals = {}
        for symbol, _slug, _side, weight, _cap, cluster in CONTRACTS:
            weights[symbol] = weight
            cluster_totals[cluster] = cluster_totals.get(cluster, 0.0) + weight
        for cluster, cap in CLUSTER_CAPS.items():
            total = cluster_totals.get(cluster, 0.0)
            if total > cap:
                for symbol, _slug, _side, _w, _cap, name in CONTRACTS:
                    if name == cluster:
                        weights[symbol] *= cap / total
        return weights

    def tick(self):
        now = datetime.now(timezone.utc)
        account = self.venue("GET", "/v1/account")
        equity = float(account["equity"])
        cash = float(account["cash"])
        positions = {}
        for pos in self.venue("GET", "/v1/positions").get("items", []):
            if float(pos["qty"]) > 0:
                positions[pos["symbol"]] = pos
        resting = {}
        for order in self.venue("GET", "/v1/orders?status=open&limit=500").get("items", []):
            if order["side"] == "buy" and order["asset_class"] == "prediction":
                left = float(order["qty"]) - float(order["filled_qty"])
                resting[order["symbol"]] = resting.get(order["symbol"], 0.0) + left * float(
                    order["limit_price"]
                )
        weights = self.scaled_weights()
        total_weight = sum(weights.values())
        held_value = sum(
            float(p.get("market_value") or p.get("cost_basis") or 0) for p in positions.values()
        )
        self.log(
            "tick equity=%.2f cash=%.2f held=%.2f positions=%d"
            % (equity, cash, held_value, len(positions))
        )
        for symbol, slug, side, _weight, cap, _cluster in CONTRACTS:
            try:
                quote = self.gamma_quote(slug, side)
            except Exception as exc:
                self.log("gamma failed %s: %s" % (symbol, exc))
                continue
            if quote is None:
                continue
            bid, ask = quote
            increment, min_qty = self.increments.get(symbol, (0.001, 5.0))
            held = positions.get(symbol)
            held_qty = float(held["qty"]) if held else 0.0
            if held_qty > 0 and bid <= STOP_BID and symbol not in self.state["stopped"]:
                limit = max(increment, math.floor((bid - 0.01) / increment) * increment)
                self.log("STOP %s bid=%.3f selling %.2f" % (symbol, bid, held_qty))
                if self.send_order(symbol, "sell", held_qty, limit):
                    self.state["stopped"].append(symbol)
                    self.save_state()
                continue
            if now >= HARVEST_FROM and held_qty > 0 and bid >= HARVEST_BID:
                if symbol in self.state["harvested"]:
                    continue
                limit = math.floor(bid / increment) * increment
                self.log("HARVEST %s bid=%.3f selling %.2f" % (symbol, bid, held_qty))
                if self.send_order(symbol, "sell", held_qty, limit):
                    self.state["harvested"].append(symbol)
                    self.save_state()
                continue
            if now >= ENTRY_CUTOFF or symbol in self.state["stopped"]:
                continue
            if ask > cap or ask >= 0.9995:
                continue
            target = equity * DEPLOY_TARGET * weights[symbol] / total_weight
            held_usd = held_qty * ask
            deficit = target - held_usd - resting.get(symbol, 0.0)
            if deficit < max(150.0, equity * 0.0015):
                continue
            spend = min(deficit, cash * 0.98, equity * 0.06)
            if spend < 50:
                continue
            qty = math.floor((spend / ask) * 100) / 100
            if qty < min_qty:
                continue
            cross = ask + (increment if increment <= 0.001 else 0.0)
            limit = math.ceil(cross / increment - 1e-9) * increment
            if limit >= 1.0:
                # Shelf contracts quoted 0.999 cannot be crossed; joining
                # the queue at 0.999 still fills as the book churns.
                limit = 1.0 - increment
            if limit > cap or limit < ask - increment:
                continue
            self.log(
                "enter %s bid=%.3f ask=%.3f limit=%.3f qty=%.2f (~$%.0f, target %.1f%% equity)"
                % (symbol, bid, ask, limit, qty, qty * limit, 100 * target / equity)
            )
            if self.send_order(symbol, "buy", qty, limit):
                cash -= qty * limit

    def run(self):
        self.load_increments()
        self.reconcile_pending()
        tick_seconds = int(os.environ.get("TICK_SECONDS", "300"))
        while True:
            if datetime.now(timezone.utc) >= RACE_END:
                self.log("race over; exiting")
                return 0
            try:
                self.tick()
            except Exception as exc:
                self.log("WARNING tick failed: %s" % exc)
            if self.dry_run:
                return 0
            time.sleep(tick_seconds)


def main(argv):
    if "--env-file" in argv:
        load_env_file(argv[argv.index("--env-file") + 1])
    return Ledger(dry_run="--dry-run" in argv).run()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
