import sys, os, json
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']
for cli in sys.argv[1:]:
    amp = A.Amp(spec, cli)
    for kn in ({"volume": 10, "master": 10, "clip": 10}, {"volume": 10, "master": 10, "clip": 8.5}, {"volume": 10, "master": 10, "clip": 0}, {"volume": 10, "master": 10, "clip": 7.5}):
        soft = max(A.harmonic_shares(amp.render(A.sine(f, 0.03), kn), f)[0] for f in (110, 196))
        print(os.path.basename(os.path.dirname(cli)), kn, f"soft {soft:.2f}")
