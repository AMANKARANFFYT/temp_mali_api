#!/usr/bin/env python3
# AMAN TEMP MAIL API - Advanced  |  by AMANKARANYTFF
# Do providers (mail.tm + mail.gw): ek rate-limit de to doosra apne aap use hota hai.
#  /api?name=&count=&provider=&domain=   naye emails (+token)
#  /inbox  /read?id=  /wait?seconds=  /delete   (token= ya mail=&pass=, aur provider=)
#  /domains  /stats  /health      auth: ?key= ya header X-API-Key
import os, re, time, random, string
from collections import Counter
import requests
from flask import Flask, jsonify, request, Response
from werkzeug.exceptions import HTTPException

BASE = os.path.dirname(os.path.abspath(__file__))


DEFAULT_KEY = "aman643400"      # Vercel mein API_KEY env set karoge to wo isse upar rahegi


def load_keys():
    """Pehle env API_KEY (comma se kai keys), warna DEFAULT_KEY."""
    env = os.environ.get("API_KEY", "").strip()
    if env:
        return {k.strip() for k in env.split(",") if k.strip()}, "env"
    return {DEFAULT_KEY}, "default"


API_KEYS, KEY_SRC = load_keys()
ADMIN_KEY = os.environ.get("ADMIN_KEY", "").strip() or None   # set nahi to admin band
MAX_COUNT, RATE = 5, 40
PROV = {"mail.tm": "https://api.mail.tm", "mail.gw": "https://api.mail.gw"}
usage, hits, _tok = Counter(), {}, {}
app = Flask(__name__)
app.json.sort_keys = False


class Err(Exception):
    def __init__(self, msg, code=400):
        self.msg, self.code = msg, code


@app.errorhandler(Err)
def _e(e):
    return jsonify(success=False, error=e.msg), e.code


@app.errorhandler(Exception)
def _x(e):
    if isinstance(e, HTTPException):
        return jsonify(success=False, error=e.description), e.code
    return jsonify(success=False, error=f"Server error: {e}"), 500


@app.after_request
def _c(r):
    r.headers["Access-Control-Allow-Origin"] = "*"
    r.headers["Access-Control-Allow-Headers"] = "X-API-Key, Content-Type"
    return r


def auth():
    k = request.args.get("key") or request.headers.get("X-API-Key")
    if k not in API_KEYS and not (ADMIN_KEY and k == ADMIN_KEY):
        raise Err("Invalid ya missing key", 401)
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "?").split(",")[0].strip()
    now = time.time()
    h = [t for t in hits.get(ip, []) if now - t < 60]
    if len(h) >= RATE:
        raise Err("Bahut zyada requests, 1 minute ruko", 429)
    h.append(now)
    hits[ip] = h
    if len(hits) > 2000:
        for x in [x for x, v in hits.items() if not v or now - v[-1] > 60]:
            hits.pop(x, None)
    usage[k] += 1


def jd(r):
    try:
        return r.json()
    except ValueError:
        raise Err("Mail service ka jawab samajh nahi aaya, baad mein try karo", 502)


def find_code(text):
    nums = re.findall(r"(?<!\d)\d{4,8}(?!\d)", text or "")
    for n in nums:
        if len(n) == 6:
            return n
    for n in nums:
        if not (len(n) == 4 and n[:2] in ("19", "20")):
            return n
    return None


def links_of(*parts):
    txt = " ".join(" ".join(p) if isinstance(p, list) else (p or "") for p in parts)
    out = []
    for u in re.findall(r"https?://[^\s\"'<>)\]]+", txt):
        if u not in out:
            out.append(u)
    return out[:5]


def rnd(n):
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def call(method, path, prov="mail.tm", **kw):
    for attempt in range(3):
        try:
            r = requests.request(method, PROV[prov] + path, timeout=15, **kw)
        except requests.RequestException as e:
            raise Err(f"{prov} se connect nahi hua: {e}", 502)
        if r.status_code != 429 or attempt == 2:
            break
        time.sleep(1.2 * (attempt + 1))
    if r.status_code == 429:
        raise Err(f"{prov} rate limit (shared IP). 1-2 min ruko ya Termux par chalao", 429)
    return r


def prov_arg():
    p = request.args.get("provider", "mail.tm")
    if p not in PROV:
        raise Err("provider: mail.tm ya mail.gw", 400)
    return p


def token_for(mail, pw, prov):
    if not mail or not pw:
        raise Err("mail aur pass dono do", 400)
    ck = f"{prov}\n{mail}\n{pw}"            # password cache key mein, warna galat pass chal jata
    c = _tok.get(ck)
    if c and time.time() - c[1] < 3000:
        return c[0]
    r = call("POST", "/token", prov, json={"address": mail, "password": pw})
    if r.status_code in (400, 401, 404, 422):
        raise Err("Mail ya password galat hai", 401)
    if r.status_code != 200:
        raise Err(f"{prov} abhi dikkat mein hai, baad mein try karo", 502)
    t = jd(r)["token"]
    if len(_tok) > 500:
        _tok.clear()
    _tok[ck] = (t, time.time())
    return t


def need_creds():
    if not request.args.get("token") and not (request.args.get("mail") and request.args.get("pass")):
        raise Err("token ya (mail aur pass) do", 400)


def mcall(method, path):
    prov, t = prov_arg(), request.args.get("token")
    if t:
        r = call(method, path, prov, headers={"Authorization": f"Bearer {t}"})
        if r.status_code != 401:
            return r
        if not (request.args.get("mail") and request.args.get("pass")):
            raise Err("Token expire/galat hai, mail aur pass bhi bhejo", 401)
    tok = token_for(request.args.get("mail"), request.args.get("pass"), prov)
    return call(method, path, prov, headers={"Authorization": f"Bearer {tok}"})


def domains_of(p):
    r = call("GET", "/domains", p)
    return [x["domain"] for x in (jd(r).get("hydra:member") or [])] if r.status_code == 200 else []


def drop_old():
    """Optional: old_token ya old_mail+old_pass (+old_provider) wala purana email delete karo."""
    p, t = request.args.get("old_provider", "mail.tm"), request.args.get("old_token")
    om, op = request.args.get("old_mail"), request.args.get("old_pass")
    if p not in PROV:
        return False
    hdr = lambda tok: {"Authorization": f"Bearer {tok}"}
    try:
        me = call("GET", "/me", p, headers=hdr(t)) if t else None
        if (me is None or me.status_code == 401) and om and op:
            t = token_for(om, op, p)
            me = call("GET", "/me", p, headers=hdr(t))
        if me is None or me.status_code != 200:
            return False
        return call("DELETE", f"/accounts/{jd(me)['id']}", p, headers=hdr(t)).status_code in (200, 204)
    except Err:
        return False


@app.route("/api")
def make():
    auth()
    name = re.sub(r"[^a-z0-9]", "", request.args.get("name", "user").lower())[:12] or "user"
    try:
        count = max(1, min(int(request.args.get("count", 1)), MAX_COUNT))
    except ValueError:
        raise Err("count number hona chahiye", 400)
    want_p, want_d = request.args.get("provider"), request.args.get("domain", "").lower()
    if want_p and want_p not in PROV:
        raise Err("provider: mail.tm ya mail.gw", 400)
    order, dc, out = ([want_p] if want_p else list(PROV)), {}, []
    for _ in range(count):
        last = None
        for p in order:
            try:
                if p not in dc:
                    dc[p] = domains_of(p)
                doms = [d for d in dc[p] if not want_d or d == want_d]
                if not doms:
                    continue
                for _try in range(3):
                    addr, pw = f"{name}{rnd(5)}@{random.choice(doms)}", rnd(12)
                    if call("POST", "/accounts", p, json={"address": addr, "password": pw}).status_code == 201:
                        break
                else:
                    continue
                acc = {"mail": addr, "pass": pw, "provider": p}
                tr = call("POST", "/token", p, json={"address": addr, "password": pw})
                if tr.status_code == 200:
                    acc["token"] = jd(tr).get("token")
                out.append(acc)
                break
            except Err as e:
                last = e
            except (KeyError, TypeError, ValueError, AttributeError):
                last = Err(f"{p} ka jawab alag format mein aaya", 502)
        else:
            raise last or Err("Email nahi ban paya (domain/provider check karo)", 502)
    res = dict(success=True, name=name, count=len(out), accounts=out)
    if request.args.get("old_token") or request.args.get("old_mail"):
        res["replaced"] = drop_old()      # naya ban gaya tabhi purana delete hota hai
    return jsonify(res)


@app.route("/domains")
def domains():
    auth()
    res = {}
    for p in PROV:
        try:
            res[p] = domains_of(p)
        except Err as e:
            res[p] = {"error": e.msg}
    return jsonify(success=True, domains=res)


@app.route("/inbox")
def inbox():
    auth()
    need_creds()
    r = mcall("GET", "/messages")
    if r.status_code != 200:
        raise Err("Inbox nahi khula", 502)
    msgs = []
    for m in jd(r).get("hydra:member", []):
        msgs.append({"id": m["id"], "from": (m.get("from") or {}).get("address"),
                     "subject": m.get("subject"), "preview": m.get("intro"), "time": m.get("createdAt"),
                     "code": find_code(f"{m.get('subject','')} {m.get('intro','')}")})
    return jsonify(success=True, count=len(msgs), messages=msgs)


@app.route("/read")
def read():
    auth()
    need_creds()
    mid = re.sub(r"[^A-Za-z0-9]", "", request.args.get("id", ""))
    if not mid:
        raise Err("id do", 400)
    r = mcall("GET", f"/messages/{mid}")
    if r.status_code != 200:
        raise Err("Message nahi mila", 404)
    m = jd(r)
    return jsonify(success=True, from_=(m.get("from") or {}).get("address"), subject=m.get("subject"),
                   text=m.get("text"), code=find_code(f"{m.get('subject','')} {m.get('text','')}"),
                   links=links_of(m.get("text"), m.get("html")), time=m.get("createdAt"))


@app.route("/wait")
def wait():
    auth()
    need_creds()
    try:
        secs = max(1, min(int(request.args.get("seconds", 25)), 55))
    except ValueError:
        raise Err("seconds number hona chahiye", 400)
    end = time.time() + secs
    while True:
        r = mcall("GET", "/messages")
        mem = jd(r).get("hydra:member", []) if r.status_code == 200 else []
        if mem:
            m = mem[0]
            dr = mcall("GET", f"/messages/{m['id']}")
            d = jd(dr) if dr.status_code == 200 else {}
            return jsonify(success=True, found=True, id=m["id"], from_=(m.get("from") or {}).get("address"),
                           subject=d.get("subject"), code=find_code(f"{d.get('subject','')} {d.get('text','')}"),
                           links=links_of(d.get("text"), d.get("html")))
        if time.time() + 3 > end:
            return jsonify(success=True, found=False, waited=secs)
        time.sleep(3)


@app.route("/delete")
def delete():
    auth()
    need_creds()
    me = mcall("GET", "/me")
    if me.status_code != 200:
        raise Err("Account nahi mila", 404)
    r = mcall("DELETE", f"/accounts/{jd(me)['id']}")
    if r.status_code not in (200, 204):
        raise Err("Delete nahi hua", 502)
    return jsonify(success=True, deleted=jd(me).get("address"))


@app.route("/stats")
def stats():
    if not ADMIN_KEY or (request.args.get("key") or request.headers.get("X-API-Key")) != ADMIN_KEY:
        raise Err("Admin key chahiye", 401)
    return jsonify(success=True, requests_per_key=dict(usage))


@app.route("/health")
def health():
    return jsonify(success=True, providers=list(PROV), key_source=KEY_SRC)


@app.route("/multi")
def multi():
    try:
        with open(os.path.join(BASE, "multi.html"), encoding="utf-8") as f:
            return Response(f.read(), mimetype="text/html")
    except OSError:
        raise Err("multi.html nahi mila", 404)


@app.route("/")
def home():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), encoding="utf-8") as f:
            return Response(f.read(), mimetype="text/html")
    except OSError:
        return jsonify(name="AMAN TEMP MAIL API", by="AMANKARANYTFF")


if __name__ == "__main__":
    print("=" * 44, "\n  AMAN TEMP MAIL API\n", "=" * 44)
    print("  API KEY:", ", ".join(API_KEYS), f"  ({KEY_SRC})")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8081)))
