"""Sweep every JSON write endpoint (POST/PUT/PATCH) with malformed bodies.

Local stack only. Each case is shaped so a correctly typed endpoint rejects it
at validation (422/400/404) before touching the database: wrong top-level
types, nulls, nested objects where scalars belong, and broken JSON. Path ids are
always ones that don't exist. AI generation is skipped (it costs money).
Reports any 500 or connection failure.
"""
import json, urllib.request, sys

B = "http://localhost:8000"

def tok(u, m):
    r = urllib.request.Request(B + "/api/auth/login",
        data=json.dumps({"username": u, "mpin": m, "school_id": 944}).encode(),
        headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(r))["access_token"]

toks = {"admin": tok("sunrise_admin", "582914"), "teacher": tok("iyer_maths", "246813"),
        "student": tok("bulk8_32", "135792"), "parent": tok("aarav8_parent", "135792")}
spec = json.load(urllib.request.urlopen(B + "/openapi.json"))
SKIP = ("generate", "/ws", "/auth/logout")

def schema_of(op):
    s = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
    if not s: return {}
    if "$ref" in s:
        name = s["$ref"].split("/")[-1]
        return spec["components"]["schemas"].get(name, {})
    return s

def cases(schema):
    props = list(schema.get("properties", {}).keys())
    out = [b"{}", b"[]", b'"x"', b"null", b"{{{", b'{"a":' + b"[" * 5000 + b"]" * 5000 + b"}"]
    if props:
        out.append(json.dumps({p: None for p in props}).encode())
        out.append(json.dumps({p: {"a": 1} for p in props}).encode())
        out.append(json.dumps({p: [] for p in props}).encode())
        out.append(json.dumps({p: "x" * 5000 for p in props}).encode())
        out.append(json.dumps({p: -1 for p in props}).encode())
        out.append(json.dumps({p: 10**20 for p in props}).encode())
    return out

found = []; n = 0
for path, ops in spec["paths"].items():
    if any(k in path for k in SKIP): continue
    for m in ("post", "put", "patch"):
        if m not in ops: continue
        op = ops[m]
        ctype = list(op.get("requestBody", {}).get("content", {}).keys())
        if ctype and ctype[0] != "application/json": continue
        pathp = [p for p in op.get("parameters", []) if p["in"] == "path"]
        bodies = cases(schema_of(op)) if ctype else [b""]
        for role, t in toks.items():
            for pv in (["999999", "-5", "abc"] if pathp else [None]):
                url = path
                for p in pathp: url = url.replace("{" + p["name"] + "}", pv)
                for body in bodies:
                    req = urllib.request.Request(B + url, data=body, method=m.upper(),
                        headers={"Authorization": "Bearer " + t, "content-type": "application/json"})
                    n += 1
                    try: code = urllib.request.urlopen(req, timeout=30).status
                    except urllib.error.HTTPError as e: code = e.code
                    except Exception as e: code = str(e)[:40]
                    if code == 500 or isinstance(code, str) or (200 <= code < 300):
                        found.append((role, m.upper(), url, body[:80], code))
print("requests:", n)
for f in found[:60]: print(f)
