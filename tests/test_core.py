import json, sys
sys.path.insert(0,"src")
from dependency_time_machine.core import Package, analyze, bump, parse_lock
from dependency_time_machine.render import html_report
from dependency_time_machine.cli import main

def P(n,v,**kw): return Package(n,v,kw.pop("source","https://registry.npmjs.org/x.tgz"),kw.pop("integrity","sha512-a"),**kw)

def test_tamper_critical():
    r=analyze([P("lodash","4.17.20")],[P("lodash","4.17.20",integrity="sha512-EVIL")])
    assert any(f["code"]=="DT001" and f["severity"]=="critical" for f in r["findings"])
    assert r["score"]<70

def test_major_and_install_script():
    r=analyze([P("react","17.0.2")],[P("react","19.0.0",install_script=True)])
    codes={f["code"] for f in r["findings"]}
    assert "DT003" in codes and r["major"]==1

def test_typosquat_and_source():
    r=analyze([P("react","18.0.0")],[P("react","18.0.0"),P("reqeusts","1.0.0",source="https://evil.example/x.tgz",integrity="")])
    assert any(f["code"]=="DT007" for f in r["findings"])

def test_bump_rules():
    assert bump("1.2.3","2.0.0")=="major"
    assert bump("0.2.0","0.3.0")=="major"
    assert bump("1.2.3","1.2.2")=="downgrade"
    assert bump("1.2.3","1.3.0")=="minor"

def test_parsers(tmp_path):
    (tmp_path/"yarn.lock").write_text('react@^18.0.0:\n  version "18.2.0"\n  resolved "https://registry.yarnpkg.com/react.tgz"\n  integrity sha512-x\n')
    assert parse_lock(tmp_path/"yarn.lock")[0].version=="18.2.0"
    (tmp_path/"poetry.lock").write_text('[[package]]\nname = "requests"\nversion = "2.32.0"\n')
    assert parse_lock(tmp_path/"poetry.lock")[0].name=="requests"
    (tmp_path/"go.sum").write_text("github.com/pkg/errors v0.9.1 h1:abc=\ngithub.com/pkg/errors v0.9.1/go.mod h1:def=\n")
    g=parse_lock(tmp_path/"go.sum"); assert len(g)==1 and g[0].integrity=="h1:abc="
    (tmp_path/"requirements.txt").write_text("flask==3.0.0\n# comment\nrequests==2.32.0; python_version>'3.8'\n")
    assert len(parse_lock(tmp_path/"requirements.txt"))==2
    (tmp_path/"Cargo.lock").write_text('[[package]]\nname="serde"\nversion="1.0.200"\nsource="registry+https://github.com/rust-lang/crates.io-index"\nchecksum="abc"\n')
    assert parse_lock(tmp_path/"Cargo.lock")[0].ecosystem=="cargo"

def test_html_escapes():
    r=analyze([P("<script>","1.0.0")],[P("<script>","2.0.0")])
    h=html_report(r); assert "<script>" not in h and "&lt;script&gt;" in h

def test_cli_gate(tmp_path,capsys):
    old={"packages":{"node_modules/a":{"version":"1.0.0","resolved":"https://registry.npmjs.org/a.tgz","integrity":"sha512-a"}}}
    new={"packages":{"node_modules/a":{"version":"2.0.0","resolved":"https://registry.npmjs.org/a.tgz","integrity":"sha512-b"}}}
    (tmp_path/"old.json").write_text(json.dumps(old)); (tmp_path/"new.json").write_text(json.dumps(new))
    assert main([str(tmp_path/"old.json"),str(tmp_path/"new.json"),"--fail-on","high"])==1
    assert main([str(tmp_path/"old.json")])==2
    assert main([str(tmp_path/"old.json"),str(tmp_path/"old.json")])==0
