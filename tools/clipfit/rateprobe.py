import sys, os, json
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from concurrent.futures import ThreadPoolExecutor
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json')))
kn = json.loads(sys.argv[2]); A.random_settings = lambda amp, n, seed=0: [kn]; A.hot_corners = lambda amp: []
amp = A.Amp(spec, sys.argv[1]); R = A.Report(); di = A.guitar_di()
spec["fx_knobs"] = []   # (no "effects 5" row)
with ThreadPoolExecutor(4) as pool: A.t_rates_all(amp, R, pool, False, di)
