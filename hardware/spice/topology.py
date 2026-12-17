"""topology.py: the netlists' own self-check of their wiring (2.2.0, the coordinator's ruling 2026-12-15).

An edit once named a new buffer's output "gb", the power pair's B gate, and every full-netlist run drove that gate from the
buffer until a noise figure came out at exactly zero. Every netlist the verification assembles (verify_rindu.build_net,
verify_drive.build_net) is now checked here against its recorded wiring (rindu.topology.json, drive.topology.json): every
element, its type and the nodes it connects. Any difference fails, and a node an added element shares with recorded elements is
named as a collision. A deliberate change of wiring is recorded with

    RINDU_TOPOLOGY_UPDATE=1 python3 hardware/verify/verify_rindu.py --topology     (or verify_drive.py)

and the record's diff is reviewed with the change. Duplicate element names always fail. Element values are not part of the
record (the knobs change them); only the wiring is.
"""
import json, os, re

SP = os.path.dirname(os.path.abspath(__file__))
BOOTSTRAP = ("RGW1", "RGW2", "RBI", "RBF", "CBF", "EBOOT", "RCW1", "RCW2", "ERET")   # (2026-12-16) the strings' bootstrap stage, out at Glass 0 to 3 and at Clip 0


def _numeric(t):
    return re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?[a-zA-Z]*", t) is not None


def wiring(net):
    """{element: [type, nodes...]} for every element line outside .subckt and .control blocks"""
    out, skip = {}, None
    for raw in net.splitlines():
        ln = raw.strip()
        if not ln or ln[0] in "*+;": continue
        low = ln.lower()
        if skip:
            if low.startswith(skip): skip = None
            continue
        if low.startswith(".subckt"): skip = ".ends"; continue
        if low.startswith(".control"): skip = ".endc"; continue
        if ln[0] == ".": continue
        t = ln.split(); name = t[0].upper(); k = name[0]
        if k in "RCLVIDB": nodes = t[1:3]
        elif k in "EG":
            nodes = t[1:5] if len(t) >= 6 and not re.search(r"[={(]", t[3]) and not _numeric(t[3]) and t[3].upper() != "VALUE" else t[1:3]
        elif k in "FH": nodes = t[1:3]
        elif k == "J": nodes = t[1:4]
        elif k == "Q": nodes = t[1:4]
        elif k == "M": nodes = t[1:5]
        elif k == "X":
            j = next((i for i, x in enumerate(t) if "=" in x), len(t)); nodes = t[1:j - 1]
        else: nodes = []   # (A, K: no plain nodes)
        if name in out: raise RuntimeError(f"netlist wiring: element {name} appears twice")
        out[name] = [k] + [n.lower() for n in nodes]
    return out


def check(net, which):
    """raise unless net's wiring is the recorded one for `which` ("rindu" or "drive"); RINDU_TOPOLOGY_UPDATE=1 records it"""
    path = os.path.join(SP, f"{which}.topology.json"); w = wiring(net)
    if os.environ.get("RINDU_TOPOLOGY_UPDATE") == "1":
        json.dump(w, open(path, "w"), indent=0, sort_keys=True); return net
    rec = json.load(open(path))
    if w == rec: return net
    if which == "rindu" and "EBOOT" in rec and "EBOOT" not in w:
        # (2026-12-16) Glass 0 to 3 or Clip 0: the strings' bootstrap is out (a divider at 0, k = 0), so the netlist returns the strings to
        # ground and leaves the stage out (the same circuit: the inverter's output would sit at 0 V); that form, derived from the record
        rec = {e: [n if n != "xr" else "0" for n in v] for e, v in rec.items() if e not in BOOTSTRAP}
        if w == rec: return net
    nodes = {}
    for e, v in rec.items():
        for n in v[1:]: nodes.setdefault(n, set()).add(e)
    msg = []
    for e in sorted(set(w) - set(rec)):
        hit = [f"{n} (already {', '.join(sorted(nodes[n]))})" for n in w[e][1:] if n in nodes]
        msg.append(f"added {e} {' '.join(w[e][1:])}" + (f": collides with recorded node(s) {'; '.join(hit)}" if hit else ""))
    for e in sorted(set(rec) - set(w)): msg.append(f"removed {e} {' '.join(rec[e][1:])}")
    for e in sorted(set(w) & set(rec)):
        if w[e] != rec[e]:
            hit = [f"{n} (already {', '.join(sorted(nodes[n] - {e}))})" for n in w[e][1:] if n not in rec[e][1:] and nodes.get(n, set()) - {e}]
            msg.append(f"rewired {e}: {' '.join(rec[e][1:])} -> {' '.join(w[e][1:])}" + (f": collides with recorded node(s) {'; '.join(hit)}" if hit else ""))
    raise RuntimeError(f"netlist wiring ({which}) differs from {os.path.basename(path)}:\n  " + "\n  ".join(msg)
                       + "\n(a deliberate change: record it with RINDU_TOPOLOGY_UPDATE=1 and review the record's diff)")
