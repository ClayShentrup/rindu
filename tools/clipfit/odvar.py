"""(builder 11, ruling 5) onset_duck at variants of all gain 10 (the suite's own measure, its grid emptied, hot corners replaced)"""
import sys, os, json, ast
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from concurrent.futures import ThreadPoolExecutor
def main():
    cli = sys.argv[1]; var = ast.literal_eval(sys.argv[2])
    A.TIER["name"] = "full"; spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json')))
    spec["onset_duck"] = dict(spec.get("onset_duck", {}), grid={}); amp = A.Amp(spec, cli)
    A.hot_corners = lambda amp_: list(var.items())
    R = A.Report()
    with ThreadPoolExecutor(4) as pool: A.t_onset_duck(amp, R, pool, False)
    for r in R.rows: print(r["status"], r["case"], r["detail"][:900], flush=True)
if __name__ == "__main__": main()
