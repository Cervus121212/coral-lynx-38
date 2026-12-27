"""Garuda Forecast Desk — live paper prediction bot for predicted-predictions-week-01.

Favorite-drift strategy tuned for MPPM(gamma=10): buy liquid Polymarket YES
contracts already priced 0.65-0.96 (either side) (high-probability favorites), tight spread,
ending at least 8 days out (no resolution coin-flips inside the window).
1.5% of equity per contract, at most 8 contracts (12% gross, rest cash).
Exit if price falls 0.07 from entry (thesis broken) or reaches 0.985
(drift harvested). Daily profit lock / loss stop flatten the book.
Every race order tagged mf1.<commit8>.<n> with a persisted counter.
Prices: Polymarket gamma + CLOB public APIs. Key from CT_SECRET_FILE.
"""
import hashlib, json, os, re, subprocess, time
from datetime import datetime, timezone

API = "https://api.predicted.gg"
COMMIT8 = os.environ.get("RACE_COMMIT8", "")
STATE_PATH = os.environ.get("BOT_STATE", "bot-state.json")
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc)
PER_NAME, MAX_POS = 0.015, 8
MIN_P, MAX_P, MAX_SPREAD = 0.65, 0.96, 0.03
DROP_EXIT, TOP_EXIT = 0.07, 0.985
DAY_LOCK, DAY_STOP = 200.0, -160.0
POLL = 120

def load_key():
    if os.environ.get("CT_API_KEY"):
        return os.environ["CT_API_KEY"]
    return json.load(open(os.environ["CT_SECRET_FILE"]))["api_key"]

KEY = load_key()

def curl_json(url, method="GET", body=None, auth=False):
    args = ["curl", "-s", "--http1.1", "-m", "25", "-X", method,
            "-H", "User-Agent: garuda-forecast-desk/1.0", "-H", "Accept: application/json"]
    if auth:
        args += ["-H", f"Authorization: Bearer {KEY}"]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    args.append(url)
    out = subprocess.check_output(args).decode()
    return json.loads(out) if out.strip() else {}

def log(m):
    print(f"[{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}] {m}", flush=True)

class State:
    def __init__(self):
        self.counter = 0; self.entry = {}; self.tokens = {}
        self.day_anchor = {}; self.done_days = []
        if os.path.exists(STATE_PATH):
            s = json.load(open(STATE_PATH))
            self.counter = s.get("counter", 0); self.entry = s.get("entry", {})
            self.tokens = s.get("tokens", {}); self.day_anchor = s.get("day_anchor", {})
            self.done_days = s.get("done_days", [])
    def save(self):
        tmp = STATE_PATH + ".tmp"
        json.dump({"counter": self.counter, "entry": self.entry, "tokens": self.tokens,
                   "day_anchor": self.day_anchor, "done_days": self.done_days}, open(tmp, "w"))
        os.replace(tmp, STATE_PATH)
    def tag(self):
        self.counter += 1; self.save()
        return f"mf1.{COMMIT8}.{self.counter}"

def contract_symbol(slug, token, side="YES"):
    suffix = f"_{side}.POLYMARKET"
    name = re.sub(r"[^A-Z0-9]+", "_", slug.upper()).strip("_")
    room = 64 - len(suffix)
    if len(name) > room:
        h = hashlib.sha256(f"{name}:{token}".encode()).hexdigest()[:8].upper()
        name = name[:room - 9].rstrip("_") + "_" + h
    return name + suffix

def listed_symbols():
    out, cursor = [], ""
    while True:
        url = API + "/v1/instruments?asset_class=prediction&resolution_status=open&limit=500"
        if cursor:
            url += f"&cursor={cursor}"
        page = curl_json(url, auth=True)
        for i in page.get("items", []):
            if i.get("tradable") and not i.get("close_only") and i["symbol"].endswith(".POLYMARKET"):
                out.append(i["symbol"])
        if not page.get("has_more"):
            return set(out)
        cursor = page.get("next_cursor", "")

def candidates(st):
    """Liquid favorite YES contracts mapped to predicted.gg symbols."""
    listed = listed_symbols()
    picks = []
    for offset in range(0, 1000, 100):
        markets = curl_json("https://gamma-api.polymarket.com/markets?active=true&closed=false"
                            f"&order=volume24hr&ascending=false&limit=100&offset={offset}")
        for m in markets:
            try:
                prices = json.loads(m.get("outcomePrices") or "[]")
                tokens = json.loads(m.get("clobTokenIds") or "[]")
                end = datetime.fromisoformat(m["endDate"].replace("Z", "+00:00"))
            except Exception:
                continue
            if (end - datetime.now(timezone.utc)).days < 8:
                continue
            for i, side in enumerate(("YES", "NO")):
                try:
                    price = float(prices[i]); token = tokens[i]
                except Exception:
                    continue
                if not (MIN_P <= price <= MAX_P):
                    continue
                sym = contract_symbol(m["slug"], token, side)
                if sym not in listed:
                    continue
                picks.append({"symbol": sym, "token": token, "price": price,
                              "vol": float(m.get("volume24hr") or 0)})
        if len(picks) >= 24:
            break
    picks.sort(key=lambda c: -c["vol"])
    return picks[:16]

def book_mid(token):
    d = curl_json(f"https://clob.polymarket.com/book?token_id={token}")
    bids = [float(b["price"]) for b in d.get("bids", [])]
    asks = [float(a["price"]) for a in d.get("asks", [])]
    if not bids or not asks:
        return None, None
    bid, ask = max(bids), min(asks)
    return (bid + ask) / 2, ask - bid

def positions():
    d = curl_json(API + "/v1/positions", auth=True)
    return {p["symbol"]: p for p in d.get("items", []) if float(p.get("qty", 0)) > 0}

def equity():
    return float(curl_json(API + "/v1/account", auth=True)["equity"])

def place(st, symbol, side, notional=None, qty=None):
    body = {"client_order_id": st.tag(), "symbol": symbol, "asset_class": "prediction",
            "side": side, "type": "market", "time_in_force": "gtc"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = qty
    try:
        r = curl_json(API + "/v1/orders", "POST", body, auth=True)
        log(f"{side} {symbol} {body.get('notional') or qty} -> {(r.get('order') or {}).get('status')}")
        return True
    except Exception as e:
        log(f"order refused {symbol} {side}: {e}")
        return False

def main():
    st = State(); log(f"start commit8={COMMIT8} counter={st.counter}")
    while True:
        try:
            now = datetime.now(timezone.utc)
            pos = positions(); eq = equity()
            day = now.strftime("%Y-%m-%d")
            st.day_anchor.setdefault(day, eq)
            day_pnl = eq - st.day_anchor[day]
            locked = now >= DEADLINE or day in st.done_days or day_pnl >= DAY_LOCK or day_pnl <= DAY_STOP
            # exits first
            for sym, p in list(pos.items()):
                token = st.tokens.get(sym)
                mid = book_mid(token)[0] if token else None
                entry = st.entry.get(sym, {}).get("price")
                why = None
                if locked:
                    why = "lock/deadline"
                elif mid is not None and entry is not None and mid <= entry - DROP_EXIT:
                    why = f"drop {entry:.3f}->{mid:.3f}"
                elif mid is not None and mid >= TOP_EXIT:
                    why = f"top {mid:.3f}"
                if why and place(st, sym, "sell", qty=str(float(p["qty"]))):
                    st.entry.pop(sym, None); pos.pop(sym, None); log(f"closed {sym} ({why})")
            if (day_pnl >= DAY_LOCK or day_pnl <= DAY_STOP) and day not in st.done_days:
                st.done_days.append(day); log(f"day lock pnl={day_pnl:.2f}")
            if now >= DEADLINE:
                st.save(); log("deadline reached, exit"); return
            if not locked and len(pos) < MAX_POS:
                for c in candidates(st):
                    if len(pos) >= MAX_POS:
                        break
                    if c["symbol"] in pos:
                        continue
                    mid, spread = book_mid(c["token"])
                    if mid is None or spread > MAX_SPREAD or not (MIN_P <= mid <= MAX_P):
                        continue
                    if place(st, c["symbol"], "buy", notional=eq * PER_NAME):
                        st.entry[c["symbol"]] = {"price": mid}
                        st.tokens[c["symbol"]] = c["token"]
                        pos[c["symbol"]] = {"qty": "1"}
            st.save()
            log(f"eq={eq:.2f} day_pnl={day_pnl:.2f} pos={len(pos)}")
        except Exception as e:
            log(f"cycle error: {e}")
        time.sleep(POLL)

if __name__ == "__main__":
    main()
