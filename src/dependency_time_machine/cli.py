import argparse, sys
from pathlib import Path
from .core import parse_lock, analyze, SEV_RANK
from .render import render
__version__="0.1.0"
def main(argv=None):
    ap=argparse.ArgumentParser(prog="dependency-time-machine",description="Diff two lockfiles and score supply-chain risk before you merge.")
    ap.add_argument("lockfiles",nargs="+",help="old lockfile new lockfile [more snapshots...]")
    ap.add_argument("--format",choices=["table","json","markdown","html"],default="table")
    ap.add_argument("--output","-o")
    ap.add_argument("--fail-on",choices=["low","medium","high","critical"])
    ap.add_argument("--min-score",type=int)
    ap.add_argument("--version",action="version",version=__version__)
    a=ap.parse_args(argv)
    if len(a.lockfiles)<2:
        print("error: give at least two lockfiles (old new)",file=sys.stderr); return 2
    try:
        snaps=[parse_lock(p) for p in a.lockfiles]
    except Exception as ex:
        print(f"error: {ex}",file=sys.stderr); return 2
    # timeline: first -> last is headline; pairs included in json
    report=analyze(snaps[0],snaps[-1])
    if len(snaps)>2:
        report["timeline"]=[{"from":a.lockfiles[i],"to":a.lockfiles[i+1],"score":analyze(snaps[i],snaps[i+1])["score"]} for i in range(len(snaps)-1)]
    out=render(report,a.format)
    if a.output: Path(a.output).write_text(out)
    else: print(out)
    if a.min_score is not None and report["score"]<a.min_score: return 1
    if a.fail_on and any(SEV_RANK[f["severity"]]>=SEV_RANK[a.fail_on] for f in report["findings"]): return 1
    return 0
if __name__=="__main__": raise SystemExit(main())
