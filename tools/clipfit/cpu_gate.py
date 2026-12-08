"""Keep Rindu's concurrent render / ngspice processes at the lead's budget (4): every few seconds, count my jobs' running renderers
(rindu_cli, ngspice, not stopped) and, under the budget, SIGCONT the next SIGSTOPped worker tree (in the order given). New renderers a
resumed worker or a running pool starts beyond the budget are SIGSTOPped with their worker. Exits when no job main is left.
  cpu_gate.py BUDGET MAINS_FILE   (mains in priority order; runs until killed)"""
import os, sys, time, subprocess, signal
def kill(p, sig):
    try: os.kill(p, sig)
    except (ProcessLookupError, PermissionError): pass
B = int(sys.argv[1]); MF = sys.argv[2]   # a file of main pids, one per line, in priority order (re-read every pass: append to queue a job)
def ps():
    out = subprocess.run(["ps", "-Ao", "pid=,ppid=,stat=,comm="], capture_output=True, text=True).stdout.split("\n"); t = {}
    for l in out:
        f = l.split(None, 3)
        if len(f) == 4: t[int(f[0])] = (int(f[1]), f[2], f[3])
    return t
def kids(t, p): return [c for c, v in t.items() if v[0] == p]
def tree(t, p):
    out = [p]
    for c in kids(t, p): out += tree(t, c)
    return out
def alive(t, p): return p in t
while True:
    t = ps(); MAINS = [int(l) for l in open(MF).read().split()]; mains = [m for m in MAINS if alive(t, m)]
    if not mains: time.sleep(10); continue
    workers = [w for m in mains for w in kids(t, m)]
    def rend(w): return [p for p in tree(t, w) if ("rindu_cli" in t[p][2] or "ngspice" in t[p][2])]
    running = [w for w in workers if any("T" not in t[p][1] for p in rend(w)) and "T" not in t[w][1]]
    # (builder 11, 2026-12-07) stopped: the worker itself, OR any renderer in its tree (a worker whose children alone were paused,
    # e.g. ngspice under a running Python, was never resumed and stalled its job)
    stopped = [w for w in workers if "T" in t[w][1] or any("T" in t[p][1] for p in rend(w))]
    n = sum(len([p for p in rend(w) if "T" not in t[p][1]]) for w in workers if "T" not in t[w][1])
    if n > B:   # over: stop the last running workers' trees
        for w in reversed(running):
            if n <= B: break
            k = len([p for p in rend(w) if "T" not in t[p][1]])
            for p in tree(t, w): kill(p, signal.SIGSTOP)
            n -= k
    elif n < B and stopped:
        w = stopped[0]
        for p in tree(t, w): kill(p, signal.SIGCONT)
    time.sleep(3)
