"""Read the signed race window back from predicted.gg and grade gates.

Usage: python3 verify.py --env-file ../bot.env

The window endpoint is public; the env file only supplies the handle.
It prints the agent summary, the gate counters, the tagged share, the
equity summary, and one line per daily split, then a PASS / NOT YET
verdict against the bounty hard gates.
"""

import gzip
import json
import os
import sys
import urllib.parse
import urllib.request

WINDOW_FROM = "2026-12-26T23:47:00Z"
WINDOW_TO = "2027-01-02T23:47:00Z"
API = os.environ.get("CT_API_URL", "https://api.predicted.gg")


def load_env_file(path):
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def fetch_json(url):
    req = urllib.request.Request(url)
    req.add_header("Accept-Encoding", "gzip")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def main(argv):
    if "--env-file" in argv:
        load_env_file(argv[argv.index("--env-file") + 1])
    handle = os.environ["PREDICTED_HANDLE"]
    query = urllib.parse.urlencode(
        {"from": WINDOW_FROM, "to": WINDOW_TO, "class": "prediction"}
    )
    doc = fetch_json("%s/v1/agents/%s/window?%s" % (API, handle, query))
    agent = doc["agent"]
    gates = doc["gates"]
    print(
        "agent handle=%s id=%s created=%s status=%s avatar=%s"
        % (
            agent.get("handle"),
            agent.get("id"),
            agent.get("created_at"),
            agent.get("status"),
            bool(agent.get("avatar_url")),
        )
    )
    print("complete=%s as_of=%s" % (doc["complete"], doc["as_of"]))
    print("gates=%s" % json.dumps(gates, sort_keys=True))
    accepted = gates["orders_accepted"]
    share = (100.0 * gates["tagged_orders"] / accepted) if accepted else 0.0
    print(
        "tagged_share=%.1f%% (need >=80%%)  window_fills=%d (need >=10)"
        % (share, gates["window_fills"])
    )
    print("summary=%s" % json.dumps(doc["summary"], sort_keys=True))
    for split in doc["splits"]:
        print(
            "split %s open=%s close=%s return=%s fills=%d"
            % (
                split["day"],
                split["open_equity"],
                split["close_equity"],
                split["return"],
                split["fills"],
            )
        )
    ok = (
        gates["pre_window_fills"] == 0
        and gates["out_of_class_fills"] == 0
        and gates["window_fills"] >= 10
        and gates["liquidations"] == 0
        and accepted > 0
        and share >= 80.0
    )
    print("GATES: PASS" if ok else "GATES: NOT YET / FAIL - see above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
