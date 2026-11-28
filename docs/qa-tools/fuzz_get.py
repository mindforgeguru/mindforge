import json, urllib.request, urllib.parse, itertools, sys
B="http://localhost:8000"
def tok(u,m):
    r=urllib.request.Request(B+"/api/auth/login",data=json.dumps({"username":u,"mpin":m,"school_id":944}).encode(),headers={"content-type":"application/json"})
    return json.load(urllib.request.urlopen(r))["access_token"]
toks={"admin":tok("sunrise_admin","582914"),"teacher":tok("iyer_maths","246813"),"student":tok("bulk8_32","135792"),"parent":tok("aarav8_parent","135792")}
spec=json.load(urllib.request.urlopen(B+"/openapi.json"))
weird={"integer":["0","-1","999999999"],"string":["","%00","2026-02-30","x"*300],"boolean":["maybe"]}
found=[]
n=0
for path,ops in spec["paths"].items():
    if "get" not in ops: continue
    if "/ws" in path or "export" in path: continue
    op=ops["get"]; params=op.get("parameters",[])
    pathp=[p for p in params if p["in"]=="path"]; qp=[p for p in params if p["in"]=="query"]
    def fill(p,v): return v
    cases=[{}]
    for p in qp:
        t=p.get("schema",{}).get("type") or (p.get("schema",{}).get("anyOf",[{}])[0].get("type"))
        for v in weird.get(t,["x"]): cases.append({p["name"]:v})
    pvals=["1","999999","-5","abc"]
    for role,t in toks.items():
        for pv in (pvals if pathp else [None]):
            url=path
            for p in pathp: url=url.replace("{"+p["name"]+"}",pv)
            for c in cases:
                q=urllib.parse.urlencode(c)
                full=B+url+("?"+q if q else "")
                req=urllib.request.Request(full,headers={"Authorization":"Bearer "+t})
                n+=1
                try:
                    code=urllib.request.urlopen(req,timeout=30).status
                except urllib.error.HTTPError as e: code=e.code
                except Exception as e: code=str(e)[:40]
                if code==500 or isinstance(code,str): found.append((role,full.replace(B,""),code))
print("requests:",n)
for f in found[:40]: print(f)
