#!/usr/bin/env python3
# AMAN TEMP MAIL API  -  by AMANKARANYTFF   (mail.tm ke upar bana)
#   /api?name=test&count=1&key=KEY    -> naye temp emails (email + password)
#   /inbox?mail=EMAIL&pass=PASS&key=KEY -> inbox + OTP/code apne aap nikal kar
#   /read?mail=..&pass=..&id=MSGID&key=KEY -> poora message
import os, re, time, random, string
from collections import Counter
import requests
from flask import Flask, jsonify, request, Response

API_KEYS = set(os.environ.get("API_KEY", "aman643400").split(","))
ADMIN_KEY = os.environ.get("ADMIN_KEY", "AMAN-ADMIN")
usage = Counter()
hits = {}
RATE = 40  # ek IP se 1 minute mein max requests
MAX_COUNT = 5
BASE = "https://api.mail.tm"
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
    code = getattr(e, "code", 500)
    return jsonify(success=False, error=str(getattr(e, "description", e))), (code if isinstance(code, int) else 500)


@app.after_request
def _c(r):
    r.headers["Access-Control-Allow-Origin"] = "*"
    r.headers["Access-Control-Allow-Headers"] = "X-API-Key, Content-Type"
    return r


def auth():
    k = request.args.get("key") or request.headers.get("X-API-Key")
    if k not in API_KEYS and k != ADMIN_KEY:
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
    """OTP dhundho: pehle 6 digit, phir 4-8 digit (saal jaise 2026 ko chhod kar)."""
    nums = re.findall(r"(?<!\d)\d{4,8}(?!\d)", text or "")
    for n in nums:
        if len(n) == 6:
            return n
    for n in nums:
        if not (len(n) == 4 and n[:2] in ("19", "20")):
            return n
    return None


def call(method, path, **kw):
    try:
        r = requests.request(method, BASE + path, timeout=15, **kw)
    except requests.RequestException as e:
        raise Err(f"Mail service se connect nahi hua: {e}", 502)
    if r.status_code == 429:
        raise Err("Mail service rate limit - thodi der baad try karo", 429)
    return r


def token_for(mail, pw):
    if not mail or not pw:
        raise Err("mail aur pass dono do", 400)
    r = call("POST", "/token", json={"address": mail, "password": pw})
    if r.status_code in (400, 401, 404, 422):
        raise Err("Mail ya password galat hai", 401)
    if r.status_code != 200:
        raise Err("Mail service abhi dikkat mein hai, baad mein try karo", 502)
    return jd(r)["token"]


def rnd(n):
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


@app.route("/api")
def make():
    auth()
    name = re.sub(r"[^a-z0-9]", "", request.args.get("name", "user").lower())[:12] or "user"
    try:
        count = max(1, min(int(request.args.get("count", 1)), MAX_COUNT))
    except ValueError:
        raise Err("count number hona chahiye", 400)
    d = call("GET", "/domains")
    doms = (jd(d).get("hydra:member") or []) if d.status_code == 200 else []
    if not doms:
        raise Err("Mail domain nahi mila, baad mein try karo", 502)
    want = request.args.get("domain", "").lower()
    if want:
        doms = [x for x in doms if x["domain"] == want]
        if not doms:
            raise Err("Ye domain available nahi hai. /domains dekho", 400)
    out = []
    for _ in range(count):
        for _try in range(3):
            addr = f"{name}{rnd(5)}@{random.choice(doms)['domain']}"
            pw = rnd(12)
            r = call("POST", "/accounts", json={"address": addr, "password": pw})
            if r.status_code == 201:
                out.append({"mail": addr, "pass": pw})
                break
        else:
            raise Err("Email nahi ban paya, dobara try karo", 502)
    return jsonify(success=True, name=name, count=len(out), accounts=out)


@app.route("/inbox")
def inbox():
    auth()
    tok = token_for(request.args.get("mail"), request.args.get("pass"))
    r = call("GET", "/messages", headers={"Authorization": f"Bearer {tok}"})
    if r.status_code != 200:
        raise Err("Inbox nahi khula", 502)
    msgs = []
    for m in jd(r).get("hydra:member", []):
        text = f"{m.get('subject','')} {m.get('intro','')}"
        code = find_code(text)
        msgs.append({"id": m["id"], "from": (m.get("from") or {}).get("address"),
                     "subject": m.get("subject"), "preview": m.get("intro"),
                     "time": m.get("createdAt"), "code": code})
    return jsonify(success=True, count=len(msgs), messages=msgs)


@app.route("/read")
def read():
    auth()
    tok = token_for(request.args.get("mail"), request.args.get("pass"))
    mid = re.sub(r"[^A-Za-z0-9]", "", request.args.get("id", ""))
    if not mid:
        raise Err("id do", 400)
    r = call("GET", f"/messages/{mid}", headers={"Authorization": f"Bearer {tok}"})
    if r.status_code != 200:
        raise Err("Message nahi mila", 404)
    m = jd(r)
    return jsonify(success=True, from_=(m.get("from") or {}).get("address"),
                   subject=m.get("subject"), text=m.get("text"), time=m.get("createdAt"))



def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def links_of(*parts):
    txt = " ".join(" ".join(p) if isinstance(p, list) else (p or "") for p in parts)
    seen = []
    for u in re.findall(r"https?://[^\s\"'<>)\]]+", txt):
        if u not in seen:
            seen.append(u)
    return seen[:5]


@app.route("/domains")
def domains():
    auth()
    d = call("GET", "/domains")
    return jsonify(success=True, domains=[x["domain"] for x in (jd(d).get("hydra:member") or [])])


@app.route("/wait")
def wait():
    """Naya mail aane tak intezaar, phir code + links de deta hai."""
    auth()
    tok = token_for(request.args.get("mail"), request.args.get("pass"))
    try:
        secs = max(1, min(int(request.args.get("seconds", 25)), 55))
    except ValueError:
        raise Err("seconds number hona chahiye", 400)
    end = time.time() + secs
    while True:
        r = call("GET", "/messages", headers=bearer(tok))
        mem = jd(r).get("hydra:member", []) if r.status_code == 200 else []
        if mem:
            m = mem[0]
            dr = call("GET", f"/messages/{m['id']}", headers=bearer(tok))
            d = jd(dr) if dr.status_code == 200 else {}
            body = f"{d.get('subject','')} {d.get('text','')}"
            code = find_code(body)
            return jsonify(success=True, found=True, id=m["id"],
                           from_=(m.get("from") or {}).get("address"),
                           subject=d.get("subject"), code=code,
                           links=links_of(d.get("text"), d.get("html")))
        if time.time() + 3 > end:
            return jsonify(success=True, found=False, waited=secs)
        time.sleep(3)


@app.route("/delete")
def delete():
    auth()
    tok = token_for(request.args.get("mail"), request.args.get("pass"))
    me = call("GET", "/me", headers=bearer(tok))
    if me.status_code != 200:
        raise Err("Account nahi mila", 404)
    r = call("DELETE", f"/accounts/{jd(me)['id']}", headers=bearer(tok))
    if r.status_code not in (200, 204):
        raise Err("Delete nahi hua", 502)
    return jsonify(success=True, deleted=request.args.get("mail"))


@app.route("/stats")
def stats():
    if (request.args.get("key") or request.headers.get("X-API-Key")) != ADMIN_KEY:
        raise Err("Admin key chahiye", 401)
    return jsonify(success=True, requests_per_key=dict(usage))

@app.route("/")
def home():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), encoding="utf-8") as f:
            return Response(f.read(), mimetype="text/html")
    except OSError:
        pass
    return jsonify(name="AMAN TEMP MAIL API", by="AMANKARANYTFF",
                   endpoints=["/api?name=&count=", "/inbox?mail=&pass=", "/read", "/wait", "/delete", "/domains", "/stats"],
                   auth="?key=")


if __name__ == "__main__":
    if "aman643400" in API_KEYS or ADMIN_KEY == "AMAN-ADMIN":
        print("[!] Default key chal rahi hai - public deploy se pehle API_KEY / ADMIN_KEY env badlo")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8081)))
