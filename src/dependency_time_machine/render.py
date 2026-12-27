import html, json
def table(r):
    lines=[f"Supply-chain score: {r['score']}/100 ({r['grade']})  packages {r['old_count']} -> {r['new_count']}  +{r['added']} -{r['removed']} changed {r['upgraded']} (major {r['major']})",""]
    if r["findings"]:
        lines.append("FINDINGS")
        for f in r["findings"]: lines.append(f"[{f['severity'].upper()}] {f['code']} {f['package']}: {f['message']} Fix: {f['fix']}")
        lines.append("")
    lines.append("CHANGES (riskiest first)")
    for c in r["changes"][:60]:
        lines.append(f"{c['risk']:3} {c['kind']:10} {c['name']} {c['old']} -> {c['new']} ({', '.join(c['reasons'])})")
    if not r["changes"]: lines.append("No dependency changes.")
    return "\n".join(lines)
def markdown(r):
    out=[f"# Dependency Time Machine\n\n**Score {r['score']}/100 ({r['grade']})** · {r['old_count']} → {r['new_count']} packages · +{r['added']} −{r['removed']} · major {r['major']}\n"]
    if r["findings"]:
        out.append("## Findings\n| Severity | Code | Package | Issue | Fix |\n|---|---|---|---|---|")
        for f in r["findings"]: out.append(f"| {f['severity']} | {f['code']} | {f['package']} | {f['message']} | {f['fix']} |")
    out.append("\n## Changes\n| Risk | Kind | Package | Old | New | Why |\n|---|---|---|---|---|---|")
    for c in r["changes"]: out.append(f"| {c['risk']} | {c['kind']} | {c['name']} | {c['old']} | {c['new']} | {', '.join(c['reasons'])} |")
    return "\n".join(out)
def html_report(r):
    e=html.escape
    finds="".join(f"<tr><td>{e(f['severity'])}</td><td>{e(f['code'])}</td><td>{e(f['package'])}</td><td>{e(f['message'])}</td><td>{e(f['fix'])}</td></tr>" for f in r["findings"]) or "<tr><td colspan=5>No findings</td></tr>"
    rows="".join(f"<tr><td>{c['risk']}</td><td>{e(c['kind'])}</td><td>{e(c['name'])}</td><td>{e(c['old'])}</td><td>{e(c['new'])}</td><td>{e(', '.join(c['reasons']))}</td></tr>" for c in r["changes"])
    color="#16a34a" if r["score"]>=75 else "#d97706" if r["score"]>=50 else "#dc2626"
    return f"""<!doctype html><html><head><meta charset=utf-8><title>Dependency Time Machine</title>
<style>body{{font-family:system-ui;margin:2rem;background:#0f172a;color:#e2e8f0}}table{{border-collapse:collapse;width:100%;margin:1rem 0}}td,th{{border:1px solid #334155;padding:.45rem;text-align:left}}.bar{{height:18px;background:#1e293b;border-radius:9px}}.fill{{height:18px;width:{r['score']}%;background:{color};border-radius:9px}}</style></head>
<body><h1>Dependency Time Machine</h1><h2>Supply-chain score {r['score']}/100 ({r['grade']})</h2><div class=bar><div class=fill></div></div>
<p>{r['old_count']} → {r['new_count']} packages · +{r['added']} −{r['removed']} · changed {r['upgraded']} · major {r['major']}</p>
<h2>Findings</h2><table><tr><th>Severity<th>Code<th>Package<th>Issue<th>Fix</tr>{finds}</table>
<h2>Changes, riskiest first</h2><table><tr><th>Risk<th>Kind<th>Package<th>Old<th>New<th>Why</tr>{rows}</table></body></html>"""
def render(r,fmt):
    return {"table":table,"markdown":markdown,"html":html_report}.get(fmt,lambda x:json.dumps(x,indent=2))(r)
