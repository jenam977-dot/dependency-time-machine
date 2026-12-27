from __future__ import annotations
import json, re
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path

POPULAR = """react react-dom lodash express axios requests django flask numpy pandas pytest typescript webpack vite eslint prettier chalk debug commander moment underscore jquery vue angular svelte next nuxt fastapi sqlalchemy pydantic celery redis boto3 pillow cryptography urllib3 setuptools wheel pip serde tokio clap anyhow rails rake devise laravel symfony phpunit guzzle monolog""".split()
REGISTRY = ("registry.npmjs.org","registry.yarnpkg.com","pypi.org","files.pythonhosted.org","crates.io","static.crates.io","proxy.golang.org","sum.golang.org","packagist.org","rubygems.org","repo.maven.apache.org","registry.npmmirror.com")

def norm(name): return re.sub(r"[-_.]+","-",name.strip().lower())
@dataclass
class Package:
    name:str; version:str; source:str=""; integrity:str=""; direct:bool=False; depth:int=1
    install_script:bool=False; dev:bool=False; ecosystem:str="unknown"
    @property
    def key(self): return norm(self.name)
@dataclass
class Finding:
    code:str; severity:str; package:str; message:str; fix:str; risk:int
@dataclass
class Change:
    name:str; kind:str; old:str=""; new:str=""; bump:str=""; risk:int=0; reasons:list=field(default_factory=list)

def classify_source(s):
    if not s: return "unknown"
    low=s.lower()
    if any(d in low for d in REGISTRY): return "registry"
    if low.startswith(("git+","git://","github:","gitlab:","bitbucket:")) or ".git" in low: return "git"
    if low.startswith(("file:","link:","portal:","workspace:")): return "local"
    if low.startswith(("http://","https://")): return "url"
    if "registry" in low: return "registry"
    return "other"

def _json_packages(data, fname):
    out=[]
    if "packages" in data and isinstance(data["packages"],dict): # npm v2/3
        for path,e in data["packages"].items():
            if not path or not isinstance(e,dict) or not e.get("version"): continue
            name=e.get("name") or path.rsplit("node_modules/",1)[-1]
            depth=path.count("node_modules/")
            out.append(Package(name,str(e["version"]),e.get("resolved",""),e.get("integrity",""),depth==1,depth,bool(e.get("hasInstallScript")),bool(e.get("dev")),"npm"))
        if out: return out
    if "dependencies" in data and isinstance(data["dependencies"],dict):
        # Pipfile.lock
        if any(k in data for k in ("default","develop")) or fname=="pipfile.lock":
            pass
        def walk(deps,depth):
            for name,e in deps.items():
                if not isinstance(e,dict): continue
                v=str(e.get("version","")).lstrip("=")
                if v: out.append(Package(name,v,e.get("resolved",""),e.get("integrity",""),depth==1,depth,bool(e.get("hasInstallScript")),bool(e.get("dev")),"npm"))
                if isinstance(e.get("dependencies"),dict): walk(e["dependencies"],depth+1)
        walk(data["dependencies"],1)
        if out: return out
    for section,dev in (("default",False),("develop",True)): # Pipfile
        sec=data.get(section)
        if isinstance(sec,dict):
            for name,e in sec.items():
                if isinstance(e,dict):
                    hashes=e.get("hashes") or []
                    out.append(Package(name,str(e.get("version","")).lstrip("="),e.get("index","pypi.org"),hashes[0] if hashes else "",True,1,False,dev,"pypi"))
    if out: return out
    for section,dev in (("packages",False),("packages-dev",True)): # composer
        sec=data.get(section)
        if isinstance(sec,list):
            for e in sec:
                if isinstance(e,dict) and e.get("name"):
                    src=(e.get("dist") or {}).get("url") or (e.get("source") or {}).get("url","")
                    out.append(Package(e["name"],str(e.get("version","")).lstrip("v"),src,(e.get("dist") or {}).get("shasum",""),False,1,False,dev,"composer"))
    return out

def _toml_packages(text,fname):
    out=[]; eco="cargo" if fname=="cargo.lock" else "pypi"
    for block in re.split(r"\[\[package\]\]",text)[1:]:
        def get(k):
            m=re.search(rf'^{k}\s*=\s*"([^"]*)"',block,re.M); return m.group(1) if m else ""
        name,ver=get("name"),get("version")
        if name and ver:
            src=get("source") or ("crates.io" if eco=="cargo" else "pypi.org")
            out.append(Package(name,ver,src,get("checksum"),False,1,False,False,eco))
    return out

def _yarn(text):
    out=[]; cur=None
    for line in text.splitlines():
        if line and not line[0].isspace() and line.rstrip().endswith(":") and "@" in line:
            head=line.strip().strip(":").split(",")[0].strip().strip('"')
            # name@range, scoped @scope/name@range
            idx=head.rfind("@"); cur=head[:idx] if idx>0 else head
        elif cur:
            m=re.match(r'\s+version:?\s+"?([^"\s]+)"?',line)
            if m: out.append(Package(cur,m.group(1),"registry.yarnpkg.com","",False,1,False,False,"npm")); cur_pkg=out[-1]; cur=None; _yarn.last=cur_pkg; continue
            # fields after version handled below via last
        m=re.match(r'\s+(resolved|integrity):?\s+"?([^"\s]+)"?',line)
        if m and getattr(_yarn,"last",None):
            if m.group(1)=="resolved": _yarn.last.source=m.group(2)
            else: _yarn.last.integrity=m.group(2)
    return out

def _pnpm(text):
    out=[]; seen=set()
    for line in text.splitlines():
        m=re.match(r"\s{2}/?((?:@[^/]+/)?[^@\s/]+)@([^:\s(]+)(?:\([^)]*\))?:\s*$",line)
        if m and (m.group(1),m.group(2)) not in seen:
            seen.add((m.group(1),m.group(2)))
            out.append(Package(m.group(1),m.group(2),"registry.npmjs.org","",False,1,False,False,"npm"))
    # integrity lines attach to most recent
    idx=-1
    for line in text.splitlines():
        if re.match(r"\s{2}/?((?:@[^/]+/)?[^@\s/]+)@([^:\s(]+)(?:\([^)]*\))?:\s*$",line): idx+=1
        m=re.search(r"integrity:\s*([A-Za-z0-9+/=:_-]+)",line)
        if m and 0<=idx<len(out) and not out[idx].integrity: out[idx].integrity=m.group(1)
    return out

def _go(text):
    by={}
    for line in text.splitlines():
        p=line.split()
        if len(p)>=3:
            name,ver,h=p[0],p[1],p[2]
            is_mod=ver.endswith("/go.mod")
            ver=ver.replace("/go.mod","")
            if name not in by or not is_mod: by[name]=Package(name,ver,"proxy.golang.org",h,False,1,False,False,"go")
    return list(by.values())

def _gem(text):
    out=[]; in_specs=False
    for line in text.splitlines():
        if line.strip()=="specs:": in_specs=True; continue
        if in_specs:
            m=re.match(r"^    ([A-Za-z0-9_.-]+) \(([^)]+)\)",line)
            if m: out.append(Package(m.group(1),m.group(2),"rubygems.org","",False,1,False,False,"rubygems"))
            elif line and not line[0].isspace(): in_specs=False
    return out

def _requirements(text):
    out=[]
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith(("#","-")): continue
        m=re.match(r"([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*==\s*([^;\s\\]+)",line)
        if m:
            h=re.search(r"--hash=([^\s\\]+)",line)
            out.append(Package(m.group(1),m.group(2),"pypi.org",h.group(1) if h else "",True,1,False,False,"pypi"))
    return out

def parse_lock(path):
    p=Path(path); text=p.read_text(errors="replace"); fname=p.name.lower()
    pkgs=[]
    if fname.endswith(".json") or text.lstrip().startswith("{"):
        try: pkgs=_json_packages(json.loads(text),fname)
        except Exception: pkgs=[]
    if not pkgs and fname in ("poetry.lock","uv.lock","cargo.lock"): pkgs=_toml_packages(text,fname)
    if not pkgs and fname=="yarn.lock": pkgs=_yarn(text)
    if not pkgs and fname.startswith("pnpm-lock"): pkgs=_pnpm(text)
    if not pkgs and fname=="go.sum": pkgs=_go(text)
    if not pkgs and fname=="gemfile.lock": pkgs=_gem(text)
    if not pkgs: pkgs=_requirements(text) or _toml_packages(text,fname) or _yarn(text)
    if not pkgs: raise ValueError(f"No packages parsed from {path} (supported: package-lock, yarn, pnpm, Pipfile, poetry, uv, Cargo, go.sum, Gemfile, composer, requirements)")
    # dedupe exact
    seen=set(); uniq=[]
    for x in pkgs:
        k=(x.key,x.version,x.source,x.integrity)
        if k not in seen: seen.add(k); uniq.append(x)
    return uniq

def vparts(v):
    v=v.strip().lstrip("v="); pre=""
    if "-" in v: v,pre=v.split("-",1)
    if "+" in v: v=v.split("+",1)[0]
    nums=[]
    for part in v.split("."):
        m=re.match(r"(\d+)",part); nums.append(int(m.group(1)) if m else 0)
    while len(nums)<3: nums.append(0)
    return tuple(nums[:3]),pre

def bump(old,new):
    (a,ap),(b,bp)=vparts(old),vparts(new)
    if a==b: return "prerelease" if ap!=bp else "same"
    if b<a: return "downgrade"
    if a[0]!=b[0]: return "major"
    if a[0]==0 and a[1]!=b[1]: return "major"  # 0.x minor is breaking per semver
    if a[1]!=b[1]: return "minor"
    return "patch"

def levenshtein(a,b):
    if abs(len(a)-len(b))>2: return 99
    prev=list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        cur=[i]
        for j,cb in enumerate(b,1): cur.append(min(prev[j]+1,cur[j-1]+1,prev[j-1]+(ca!=cb)))
        prev=cur
    return prev[-1]

SEV_RANK={"info":0,"low":1,"medium":2,"high":3,"critical":4}

def analyze(old_pkgs,new_pkgs):
    old=defaultdict(list); new=defaultdict(list)
    for p in old_pkgs: old[p.key].append(p)
    for p in new_pkgs: new[p.key].append(p)
    changes=[]; findings=[]
    def add(code,sev,pkg,msg,fix,risk):
        findings.append(Finding(code,sev,pkg,msg,fix,risk))
    for key in sorted(set(old)|set(new)):
        olds,news=old.get(key,[]),new.get(key,[])
        name=(news or olds)[0].name
        # integrity tamper: same version, different hash
        for o in olds:
            for n in news:
                if o.version==n.version and o.integrity and n.integrity and o.integrity!=n.integrity:
                    add("DT001","critical",name,f"Integrity hash changed for same version {o.version} — possible tampering or registry re-publish.","Verify against registry provenance; do not merge until explained.",100)
                    changes.append(Change(name,"tampered",o.version,n.version,"same",100,["integrity changed"]))
                if o.version==n.version and classify_source(o.source)=="registry" and classify_source(n.source) in ("git","url","local"):
                    add("DT002","critical",name,f"Source moved registry → {classify_source(n.source)} at same version.","Pin to registry release or review the new source commit.",90)
        if not olds:
            for n in news:
                c=Change(name,"added","",n.version,"",10,["new dependency"])
                if n.install_script: c.risk+=45; c.reasons.append("install script"); add("DT003","high",name,"New package runs an install script.","Review script; consider ignore-scripts.",70)
                src=classify_source(n.source)
                if src in ("git","url","local"): c.risk+=40; c.reasons.append(f"{src} source"); add("DT004","high",name,f"New package from {src} source, not registry.","Use registry release with integrity hash.",65)
                if not n.integrity and n.ecosystem in ("npm","pypi"): c.risk+=15; c.reasons.append("no integrity"); add("DT005","medium",name,"New package has no integrity hash in lockfile.","Regenerate lockfile with integrity hashes.",35)
                if vparts(n.version)[1]: c.risk+=15; c.reasons.append("prerelease"); add("DT006","medium",name,f"New prerelease version {n.version}.","Prefer stable release in production.",30)
                # typosquat
                base=norm(name.split("/")[-1])
                for pop in POPULAR:
                    dist=levenshtein(base,pop)
                    if base!=pop and (dist==1 or (dist==2 and len(base)>=7)):
                        c.risk+=50; c.reasons.append(f"looks like {pop}"); add("DT007","critical",name,f"Name is {dist} edit(s) from popular '{pop}' — possible typosquat.","Confirm exact intended package name.",95); break
                c.risk=min(100,c.risk); changes.append(c)
        elif not news:
            for o in olds: changes.append(Change(name,"removed",o.version,"","",2,["removed"]))
        else:
            # pair sorted by version
            o_sorted=sorted(olds,key=lambda x:vparts(x.version)[0]); n_sorted=sorted(news,key=lambda x:vparts(x.version)[0])
            for o,n in zip(o_sorted,n_sorted):
                if o.version==n.version: continue
                b=bump(o.version,n.version)
                risk={"patch":5,"minor":15,"major":45,"downgrade":40,"prerelease":25,"same":10}.get(b,10)
                reasons=[b+" bump"]
                if b=="major": add("DT008","high",name,f"Major upgrade {o.version} → {n.version}.","Read changelog; run full test suite.",60)
                if b=="downgrade": add("DT009","high",name,f"Downgrade {o.version} → {n.version}.","Confirm intentional; check for known CVEs in older version.",55)
                # huge jump
                if vparts(n.version)[0][0]-vparts(o.version)[0][0]>=3: risk+=20; reasons.append("multi-major jump"); add("DT010","high",name,"Jumped 3+ major versions at once.","Upgrade stepwise with tests between majors.",60)
                if n.install_script and not o.install_script: risk+=45; reasons.append("new install script"); add("DT003","high",name,"Upgrade adds an install script.","Review script before merging.",70)
                so,sn=classify_source(o.source),classify_source(n.source)
                if so=="registry" and sn in ("git","url","local"): risk+=45; reasons.append("source left registry"); add("DT004","high",name,f"Source changed registry → {sn}.","Use registry release or pin reviewed commit.",70)
                if o.integrity and not n.integrity: risk+=20; reasons.append("integrity lost"); add("DT005","medium",name,"Integrity hash disappeared in new lockfile.","Regenerate lockfile; investigate tooling change.",40)
                if vparts(n.version)[1] and not vparts(o.version)[1]: risk+=15; reasons.append("to prerelease"); add("DT006","medium",name,f"Moved to prerelease {n.version}.","Prefer stable release.",30)
                if o.dev and not n.dev: risk+=10; reasons.append("dev→prod")
                if n.depth<o.depth: reasons.append("became more direct")
                changes.append(Change(name,"upgraded" if b!="downgrade" else "downgraded",o.version,n.version,b,min(100,risk),reasons))
            for o in o_sorted[len(n_sorted):]: changes.append(Change(name,"removed",o.version,"","",2,["duplicate version removed"]))
            for n in n_sorted[len(o_sorted):]: changes.append(Change(name,"added","",n.version,"",12,["extra version added"]))
    added=sum(1 for c in changes if c.kind=="added"); removed=sum(1 for c in changes if c.kind=="removed")
    if added>=20: add("DT011","high","(tree)",f"{added} new packages entered the tree.","Review transitive explosion; check for dependency bloat / supply-chain surface.",60)
    elif added>=8: add("DT011","medium","(tree)",f"{added} new packages entered the tree.","Skim new transitive packages.",35)
    # score: diminishing penalty
    penalty=0.0
    for i,f in enumerate(sorted(findings,key=lambda x:-x.risk)):
        penalty+=f.risk*0.45*(0.82**i)
    score=max(0,round(100-penalty))
    grade="A" if score>=90 else "B" if score>=75 else "C" if score>=60 else "D" if score>=40 else "F"
    changes.sort(key=lambda c:-c.risk)
    findings.sort(key=lambda f:(-SEV_RANK[f.severity],-f.risk))
    return {"score":score,"grade":grade,"old_count":len(old_pkgs),"new_count":len(new_pkgs),
            "added":added,"removed":removed,
            "upgraded":sum(1 for c in changes if c.kind in ("upgraded","downgraded")),
            "major":sum(1 for c in changes if c.bump=="major"),
            "changes":[asdict(c) for c in changes],"findings":[asdict(f) for f in findings]}
