#!/usr/bin/env python3
"""check_knob_numbers: every stored Volume, Drive, Bass, Body and Sag number against 2.2's knob tapers (Rindu.h kVolKnob,
kDriveKnob, kBassKnob, kBodyKnob, kSagKnob). The tapers renumbered the knobs; the named sounds keep their circuit settings, so
each number must be its pre-taper circuit position read back through the taper (old knob = old law position -> new knob).

Structured (zero tolerance beyond the number's own rounding):
  presets      source/Presets.h, the web player's docs/play/amp.js, the reference set's presets (tests/reference/reference.json
               "settings": "preset ..."; they were reference_check.py's preset() calls until the suite's re-vendoring replaced
               that file)
  samples      docs/samples/permutations.txt (settings and names) and the README / Pages tables (labels and links)
  spec         tests/sanity/rindu.json: every named setting (context, point, preset, floor key, onset grid and points, cap fades),
               values and names
Prose (README.md, docs/index.html, hardware/README.md, the plug-in's tooltips, the web player's text, the release notes if
given): each mention "<Knob> <number>" is aligned with the pre-taper text (--base, a git ref); a mention that kept its number
must be one the taper leaves alone (0, 10, or a point it maps to itself), a changed one must be the old one read through the
taper, and a new one must be listed in tools/knob_numbers_allow.json with its circuit position (or a reason it is not a knob
setting: a law position, history, a coverage point).

The baseline of the structured sources is tools/knob_numbers_baseline.json (the pre-taper values, written once by --write-baseline
from the pre-taper ref). Exit status: the number of mismatches. SPDX-License-Identifier: AGPL-3.0-or-later"""
import argparse, difflib, json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hardware", "verify"))
import verify_rindu as V   # Rindu.h's tapers (KNOBMAP, knob_map, knob_inv), read live
K = ("volume", "drive", "bass", "body", "sag")
BASELINE = os.path.join(ROOT, "tools", "knob_numbers_baseline.json")
ALLOW = os.path.join(ROOT, "tools", "knob_numbers_allow.json")

def expect(k, law, digits):
    """the knob a pre-taper number (its law position) is on the taper, rounded as the number is written"""
    if law in (0, 10): return float(law)
    return round(V.knob_inv(k, law), digits)

def digits_of(s): return len(s.split(".")[1]) if "." in s else 0

def matches(k, law, new_s):
    """new_s (as written) is law read through the taper, at new_s's precision (half a unit of its last digit)"""
    if law in (0, 10): return float(new_s) == float(law)
    d = digits_of(new_s); x = V.knob_inv(k, law); return abs(float(new_s) - x) <= 0.5 * 10 ** -d + 1e-9

# ---------- structured sources
def presets_h(text):
    out = {}
    for m in re.finditer(r'RND_PRESET\("([^"]+)",\s*([^)]*)\)', text):
        v = [x.strip() for x in m.group(2).split(",")]; out[m.group(1)] = dict(volume=v[0], bass=v[2], body=v[3], sag=v[8], drive=v[9])
    return out
def amp_js(text):
    out = {}
    for m in re.finditer(r'\{ name: "([^"]+)", values: \{([^}]*)\}', text):
        kv = dict(re.findall(r"(\w+): ([-0-9.]+)", m.group(2))); out[m.group(1)] = {k: kv[k] for k in K if k in kv}
    return out
def refjson(text):
    """the reference set's presets (tests/reference/reference.json "settings"), each knob as written (json numbers: 3, 3.9)"""
    return {n: {k: repr(v) for k, v in kv.items() if k in K} for n, kv in json.loads(text)["settings"].items() if n.startswith("preset ")}
def perms(text):
    out = {}
    for ln in text.split("\n"):
        if not ln.strip() or ln.startswith("#"): continue
        f = ln.split("|"); num = f[0].split(" ")[0]; kv = dict(a.split("=") for a in f[1].split())
        out[num] = {"settings": {k: kv[k] for k in K if k in kv}, "name": f[0],
                    "named": {k: v for k, v in re.findall(r"\b(volume|drive|bass|body|sag) ([0-9]+(?:\.[0-9]+)?)\b", f[0].split(" - ", 1)[1] if " - " in f[0] else "")}}
    return out
def spec_named(s):
    """[(path, knob, value as written)] for every named setting's knob value in the spec, and [(path, name)] for names; dict keys
    carrying knob numbers are replaced by their position (renamed keys stay paired)"""
    vals, names = [], []
    def walk(o, p):
        if isinstance(o, dict):
            for i, (k, v) in enumerate(o.items()):
                kk = f"#{i}" if re.search(r"\b(volume|drive|bass|body|sag) \d", k) or re.fullmatch(r"[0-9.]+,[0-9.]+,[0-9.]+", k) else k
                if p.split("/")[1:2] in (["mute_knobs"], ["fixed"]): continue
                if k in K and isinstance(v, (int, float)) and not isinstance(v, bool): vals.append((p + "/" + kk, k, repr(v)))
                elif k in ("name", "of") and isinstance(v, str): names.append((p + "/" + kk, v))
                elif k.startswith("_") or k in ("reference", "source", "_note"): continue
                else: walk(v, p + "/" + kk)
        elif isinstance(o, list):
            for i, v in enumerate(o): walk(v, f"{p}[{i}]")
    walk(s, ""); return vals, names
def spec_extra(s):
    """the onset grid's Drive and Sag lists, its points' keys, the cap fades' ends, the floor keys and the keyed names"""
    od = s.get("onset_duck", {}); g = od.get("grid", {}); out = []
    for k in ("drive", "sag"):
        for i, v in enumerate(g.get(k, [])): out.append((f"onset grid {k}[{i}]", k, repr(v)))
    for i, key in enumerate(od.get("reference", {}).get("spice", {}).get("grid", {}).get("points", {})):
        fz, dr, sg = key.split(","); out += [(f"onset point #{i} drive", "drive", dr), (f"onset point #{i} sag", "sag", sg)]
    for i, c in enumerate(od.get("reference", {}).get("cap", [])):
        f = c.get("fade") or {}
        if f.get("knob") in K: out.append((f"cap fade #{i}", f["knob"], repr(f["to"])))
    return out
def spec_keys(s):
    return [k for k in list(s.get("dynamics_min", {})) + list(s.get("quarter_floors", {}).get("drive", {})) + list(s.get("dynamics_exempt", []))]

def baseline_from(ref):
    show = lambda p: subprocess.run(["git", "-C", ROOT, "show", f"{ref}:{p}"], capture_output=True, text=True, check=True).stdout
    sp = json.loads(show("tests/sanity/rindu.json")) if not os.environ.get("KNOB_BASE_SPEC") else json.load(open(os.environ["KNOB_BASE_SPEC"]))
    vals, _ = spec_named(sp)
    return {"ref": ref, "about": "the pre-taper knob numbers (each one its circuit position on 2.2's laws), the baseline of tools/check_knob_numbers.py",
            "presets_h": presets_h(show("source/Presets.h")), "amp_js": amp_js(show("docs/play/amp.js")),
            "reference_json": refjson(show("tests/reference/reference.json")), "samples": perms(show("docs/samples/permutations.txt")),
            "spec": [list(v) for v in vals], "spec_extra": [list(v) for v in spec_extra(sp)]}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", default=None, help="the pre-taper git ref for the prose (default: the baseline's)")
    ap.add_argument("--write-baseline", metavar="REF"); ap.add_argument("--notes", help="the release notes (markdown) to check too")
    ap.add_argument("--no-prose", action="store_true", help="the structured sources only (CI without history)")
    a = ap.parse_args()
    if a.write_baseline: json.dump(baseline_from(a.write_baseline), open(BASELINE, "w"), indent=1); print(f"wrote {BASELINE}"); return 0
    B = json.load(open(BASELINE)); bad = []; ok = 0
    rd = lambda p: open(os.path.join(ROOT, p)).read()
    def cmp(where, k, old, new):
        nonlocal ok
        if new is None: bad.append(f"{where}: {k} missing (was {old})"); return
        if matches(k, float(old), new): ok += 1
        else: bad.append(f"{where}: {k} {new}, expected {expect(k, float(old), digits_of(new))} (was {old}: {'unchanged' if new == old else 'changed wrongly'})")
    allow = json.load(open(ALLOW)) if os.path.exists(ALLOW) else {"samples": {}, "prose": []}
    for src, fn, parse in (("presets_h", "source/Presets.h", presets_h), ("amp_js", "docs/play/amp.js", amp_js), ("reference_json", "tests/reference/reference.json", refjson)):
        cur = parse(rd(fn))
        for name, kv in B[src].items():
            for k, old in kv.items():
                nv = cur.get(name, {}).get(k)
                # (2026-12-16) a preset re-voiced on purpose: its number listed in the allow file's "presets" with a dated ruling
                ex = next((x for x in allow.get("presets", []) if x["preset"] in name and x["knob"] == k), None)
                if ex is not None and nv is not None and re.search(r"ruling \d{4}-\d{2}-\d{2}", ex["reason"]):
                    if float(nv) == float(ex["value"]): ok += 1
                    else: bad.append(f"{fn} {name}: {k} {nv}, re-voiced to {ex['value']} ({ex['reason'][:60]}...)")
                    continue
                cmp(f"{fn} {name}", k, old, nv)
    cur = perms(rd("docs/samples/permutations.txt")); readme, index = rd("README.md"), rd("docs/index.html")
    for num, e in B["samples"].items():
        c = cur.get(num)
        if not c: bad.append(f"sample {num} missing"); continue
        for k, old in e["settings"].items():
            exc = allow["samples"].get(f"{num} {k}")
            if exc and c["settings"].get(k) == exc["value"]: ok += 1; continue
            cmp(f"sample {num} settings", k, old, c["settings"].get(k))
        for k, v in c["named"].items():
            if c["settings"].get(k) != v: bad.append(f"sample {num}: its name says {k} {v}, its settings {c['settings'].get(k)}")
        from urllib.parse import quote
        if quote(c["name"], safe="") + ".opus" not in readme or quote(c["name"], safe="") + ".opus" not in index: bad.append(f"sample {num}: README / Pages do not link {c['name']}.opus")
        if not os.path.exists(os.path.join(ROOT, "docs", "samples", c["name"] + ".opus")): bad.append(f"sample {num}: no file {c['name']}.opus")
    spec = json.loads(rd("tests/sanity/rindu.json")); vals, names = spec_named(spec); cv = {p: (k, v) for p, k, v in vals}
    for p, k, old in B["spec"]:
        if p not in cv: bad.append(f"spec {p}: {k} gone (was {old})"); continue
        cmp(f"spec {p}", k, old, cv[p][1])
    ce = {p: v for p, k, v in spec_extra(spec)}
    def spec_allowed(p, k, v): return any(p.startswith(x["path_prefix"]) and x["knob"] == k and x["value"] == v for x in allow.get("spec", []))
    for p, k, old in B["spec_extra"]:
        if spec_allowed(p, k, ce.get(p)): ok += 1; continue
        cmp(f"spec {p}", k, old, ce.get(p))
    # names and keyed names: every "<knob> <n>" in a setting's name equals its own knobs' value (spec), or names a context whose value it is
    obj = {}
    def collect(o, p):
        if isinstance(o, dict):
            if isinstance(o.get("name"), str): obj[p] = o
            for k, v in o.items(): collect(v, p + "/" + k)
        elif isinstance(o, list):
            for i, v in enumerate(o): collect(v, f"{p}[{i}]")
    collect(spec, "")
    for p, o in obj.items():
        kn = o.get("knobs", o)
        for k, v in re.findall(r"\b(volume|drive|bass|body|sag) ([0-9]+(?:\.[0-9]+)?)\b", o["name"]):
            if k in kn and isinstance(kn[k], (int, float)) and float(v) != float(kn[k]): bad.append(f"spec {p}: name '{o['name']}' says {k} {v}, its knobs {kn[k]}")
    # (2026-12-03) a reference's match must be some named setting's knobs exactly: the onset reference for "Sag 10, pushed" matched
    # Volume 5.76 after the refit put the context at 5.77, so the suite never applied it (the 2 dB fallback judged that point)
    settings = [o.get("knobs", {}) for o in obj.values() if isinstance(o.get("knobs"), dict)]
    def refmatches(o, p):
        if isinstance(o, dict):
            if isinstance(o.get("match"), dict):
                for tag, m in o["match"].items():
                    if isinstance(m, dict) and m and not any(all(kn.get(k) == v for k, v in m.items()) for kn in settings):
                        bad.append(f"spec {p}/match/{tag}: {m} is no named setting's knobs (a reference the suite never applies)")
            for k, v in o.items(): refmatches(v, p + "/" + k)
        elif isinstance(o, list):
            for i, v in enumerate(o): refmatches(v, f"{p}[{i}]")
    refmatches(spec, "")
    allnames = {o["name"] for o in obj.values()}
    for p, o in obj.items():
        if "of" in o and o["of"] not in allnames: bad.append(f"spec {p}: 'of' names '{o['of']}', which is no setting")
    pairs = set()
    def kvs(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in K and isinstance(v, (int, float)) and not isinstance(v, bool): pairs.add((k, float(v)))
                kvs(v)
        elif isinstance(o, list):
            for v in o: kvs(v)
    kvs(spec)
    for key in spec_keys(spec):
        for k, v in re.findall(r"\b(volume|drive|bass|body|sag) ([0-9]+(?:\.[0-9]+)?)\b", key):
            if (k, float(v)) not in pairs: bad.append(f"spec key '{key}': {k} {v} is no setting's")
    # ---------- prose
    if not a.no_prose:
        base = a.base or B["ref"]; files = ["README.md", "docs/index.html", "hardware/README.md", "source/PluginEditor.cpp", "docs/play/amp.js"]
        mention = re.compile(r"\b(Volume|Drive|Bass|Body|Sag)( |=)([0-9]+(?:\.[0-9]+)?)\b", re.I)
        allowed = allow.get("prose", [])
        def is_allowed(fn, ctx, k, n):   # listed: a mention not a knob setting (a reason), or one whose stated circuit position (law) it must be
            return any(x["file"] == fn and x["snippet"] in ctx and ("law" not in x or (x.get("knob", k) == k and matches(k, float(x["law"]), n))) for x in allowed)
        texts = [(fn, subprocess.run(["git", "-C", ROOT, "show", f"{base}:{fn}"], capture_output=True, text=True).stdout, rd(fn)) for fn in files]
        if a.notes: texts.append(("release notes", "", open(a.notes).read()))
        for fn, old, new in texts:
            tok = lambda t: re.findall(r"\S+", t); ot, nt = tok(old), tok(new)
            sm = difflib.SequenceMatcher(None, ot, nt, autojunk=False)
            full = " ".join(nt); at = [0]   # each token's offset in the new text, so a mention's context is its own text around it
            for w in nt[:-1]: at.append(at[-1] + len(w) + 1)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                # the token before the block is read with it, so a number changed on its own (the knob's name kept, "7," ->
                # "6.41,") is still a mention; one wholly inside that token belongs to the block before
                pre = nt[j1 - 1] + " " if j1 else ""; seg = pre + " ".join(nt[j1:j2]); o0 = at[j1 - 1] if j1 else 0
                opre = ot[i1 - 1] + " " if i1 else ""; oseg = opre + " ".join(ot[i1:i2])
                for m in mention.finditer(seg):
                    if m.end() <= len(pre): continue
                    k, n = m.group(1).lower(), m.group(3); ctx = full[max(0, o0 + m.start() - 80):o0 + m.end() + 40]
                    if is_allowed(fn, ctx, k, n): ok += 1; continue
                    law = V.knob_map(k, float(n))
                    if op == "equal":
                        if float(n) in (0, 10) or abs(law - float(n)) < 0.5 * 10 ** -digits_of(n) + 1e-9: ok += 1
                        else: bad.append(f"{fn}: '{m.group(0)}' kept its pre-taper number; on the taper it is the circuit's {law:.2f} (…{ctx}…)")
                    else:
                        om = [x for x in mention.finditer(oseg) if x.group(1).lower() == k]
                        if op == "replace" and om:
                            if any(matches(k, float(x.group(3)), n) for x in om): ok += 1
                            else: bad.append(f"{fn}: '{m.group(0)}' replaced {', '.join(x.group(0) for x in om)}: expected {', '.join(str(expect(k, float(x.group(3)), digits_of(n))) for x in om)} (…{ctx}…)")
                        else: bad.append(f"{fn}: new mention '{m.group(0)}' (circuit {law:.2f}): not in tools/knob_numbers_allow.json (…{ctx}…)")
    print(f"knob numbers: {ok} as the tapers put them, {len(bad)} mismatches")
    for b in bad: print("  " + b)
    return len(bad)

if __name__ == "__main__":
    sys.exit(main())
