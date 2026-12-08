"""Check a reel.json against format version 1 (docs/reel.schema.json) before anything is rendered.

Usage:
  reelsmith check <reel-dir | reel.json>... [--no-files]
  --no-files  skip the "does this clip / voice / board file exist" check (for examples without footage)

Exit code 1 when any file has errors. Unknown keys are warnings (they are ignored by the build), with a
"did you mean" hint for typos. Standard library only, so it runs without `reelsmith setup`.
Format reference: docs/reel-json.md"""
import difflib, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "docs" / "reel.schema.json"
VERSION = 1
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is(v, t):
    if t == "number": return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "integer": return isinstance(v, int) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


class Checker:
    def __init__(self, schema):
        self.schema, self.errors, self.warnings = schema, [], []

    def ref(self, s):
        while "$ref" in s:
            node = self.schema
            for part in s["$ref"].lstrip("#/").split("/"): node = node[part]
            s = node
        return s

    def ok(self, v, s):
        """True when v matches s, without recording anything (for oneOf)."""
        sub = Checker(self.schema); sub.walk(v, s, ""); return not sub.errors

    def walk(self, v, s, path):
        s = self.ref(s); err = lambda m: self.errors.append(f"{path or 'reel.json'}: {m}")
        if "oneOf" in s:
            opts = [self.ref(o) for o in s["oneOf"]]
            if len([o for o in opts if self.ok(v, o)]) != 1:
                if all(set(o) == {"required"} for o in opts):
                    keys = [o["required"][0] for o in opts]
                    err(f"needs exactly one of {', '.join(keys)} (has {', '.join(k for k in keys if k in v) or 'none'})")
                elif s is self.ref({"$ref": "#/$defs/time"}):
                    err(f"must be seconds or \"@word\", got {json.dumps(v, ensure_ascii=False)}")
                else:                                  # report inside the one form of the same JSON type, if any
                    same = [o for o in opts if any(_is(v, t) for t in (o["type"] if isinstance(o.get("type"), list) else [o.get("type", "null")]))]
                    self.walk(v, same[0], path) if len(same) == 1 else err(f"does not match any allowed form: {json.dumps(v, ensure_ascii=False)[:60]}")
            s = {k: x for k, x in s.items() if k != "oneOf"}
            if not s: return
        if "const" in s and v != s["const"]: return err(f"must be {json.dumps(s['const'])}, got {json.dumps(v, ensure_ascii=False)}")
        if "enum" in s and v not in s["enum"]:
            return err(f"must be one of {', '.join(json.dumps(x) for x in s['enum'])}, got {json.dumps(v, ensure_ascii=False)}")
        if "type" in s:
            ts = s["type"] if isinstance(s["type"], list) else [s["type"]]
            if not any(_is(v, t) for t in ts): return err(f"must be {' or '.join(ts)}, got {json.dumps(v, ensure_ascii=False)[:60]}")
        if _is(v, "number"):
            if "minimum" in s and v < s["minimum"]: err(f"must be ≥ {s['minimum']}, got {v}")
            if "maximum" in s and v > s["maximum"]: err(f"must be ≤ {s['maximum']}, got {v}")
            if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]: err(f"must be > {s['exclusiveMinimum']}, got {v}")
        if isinstance(v, str):
            if len(v) < s.get("minLength", 0): err("must not be empty")
            if "pattern" in s and not re.search(s["pattern"], v): err(f"must match {s['pattern']}")
        if isinstance(v, list):
            if len(v) < s.get("minItems", 0): err(f"needs at least {s['minItems']} item(s)")
            if len(v) > s.get("maxItems", 1 << 30): err(f"takes at most {s['maxItems']} item(s)")
            if "items" in s:
                for i, x in enumerate(v): self.walk(x, s["items"], f"{path}[{i}]{_label(x)}")
        if isinstance(v, dict):
            for k in s.get("required", []):
                if k not in v: err(f"missing \"{k}\"")
            props = s.get("properties", {})
            for k, x in v.items():
                p = f"{path}.{k}" if path else k
                if k in props: self.walk(x, props[k], p)
                elif s.get("additionalProperties") is False:
                    near = difflib.get_close_matches(k, props, n=1, cutoff=0.6)
                    self.warnings.append(f"{p}: unknown key, ignored" + (f" (did you mean \"{near[0]}\"?)" if near else ""))


def _label(x):
    return f" (id \"{x['id']}\")" if isinstance(x, dict) and isinstance(x.get("id"), str) else ""


TIME_KEYS = {"at", "to", "from", "out", "lines_at", "sub_at", "handle_at", "until", "reply_at", "count_at", "span",
             "punch", "subs_skip", "subs_from", "subs_until"}   # the keys build.py resolves "@word" in


def _anchors(o, found, key=None):
    if isinstance(o, dict):
        for k, x in o.items(): _anchors(x, found, k)
    elif isinstance(o, list):
        for x in o: _anchors(x, found, key)
    elif key in TIME_KEYS and isinstance(o, str) and o.startswith("@"):
        found.append(o)
    return found


def resolve(job, p):
    """Same lookup order as the build: the reel folder, the current directory, the repo."""
    p = os.path.expanduser(str(p))
    cands = [Path(p)] if os.path.isabs(p) else [job / p, Path.cwd() / p, ROOT / p]
    return next((q for q in cands if q.exists()), None)


def check(spec, job=None, files=True):
    """Returns (errors, warnings) as lists of human-readable lines."""
    c = Checker(json.loads(SCHEMA_FILE.read_text()))
    if not isinstance(spec, dict): return ["reel.json: must be a JSON object"], []
    v = spec.get("version", VERSION)
    if _is(v, "integer") and v > VERSION:
        return [f"version: this reel.json is format {v}, this reelsmith reads format {VERSION}: update reelsmith"], []
    c.walk(spec, c.schema, "")
    segs = [s for s in spec.get("segments") or [] if isinstance(s, dict)]
    ids = [s.get("id") for s in segs]
    for d in sorted({i for i in ids if ids.count(i) > 1 and isinstance(i, str)}):
        c.errors.append(f"segments: id \"{d}\" is used more than once")
    known = set(ids)
    for i, st in enumerate(spec.get("stamps") or []):
        if isinstance(st, dict):
            for sid in st.get("seg") if isinstance(st.get("seg"), list) else [st.get("seg")]:
                if sid not in known: c.errors.append(f"stamps[{i}].seg: no segment with id \"{sid}\"")
    orbit = spec.get("orbit")
    if isinstance(orbit, dict) and "seg" in orbit:
        seg = next((s for s in segs if s.get("id") == orbit["seg"]), None)
        if not seg: c.errors.append(f"orbit.seg: no segment with id \"{orbit['seg']}\"")
        elif not seg.get("cut"): c.warnings.append(f"orbit.seg: segment \"{orbit['seg']}\" needs \"cut\": true for the text to pass behind the person")
    used = _anchors({k: x for k, x in spec.items() if k not in ("script", "caption", "subs", "segments")}, [])
    if used and not (spec.get("vo") and spec.get("script")):
        c.errors.append(f"\"@word\" times ({', '.join(used[:3])}{', …' if len(used) > 3 else ''}) need both \"vo\" and \"script\"")
    dur = sum(s["dur"] for s in segs if _is(s.get("dur"), "number"))
    end = spec.get("end")
    if dur and isinstance(end, dict) and _is(end.get("from"), "number") and end["from"] >= dur:
        c.errors.append(f"end.from: {end['from']} s is after the last segment ends ({dur:.2f} s)")
    if files and job is not None:
        need = [(f"segments[{i}]{_label(s)}.{k}", s[k]) for i, s in enumerate(segs) for k in ("clip", "img", "board") if isinstance(s.get(k), str)]
        if isinstance(spec.get("vo"), dict) and isinstance(spec["vo"].get("file"), str): need.append(("vo.file", spec["vo"]["file"]))
        if isinstance(spec.get("music"), str) and spec["music"] != "synth": need.append(("music", spec["music"]))
        for path, f in need:
            if not resolve(job, f): c.errors.append(f"{path}: file not found: {f}")
    return c.errors, c.warnings


def check_file(path, files=True):
    p = Path(path).expanduser().resolve()
    f = p / "reel.json" if p.is_dir() else p
    try:
        spec = json.loads(f.read_text())
    except FileNotFoundError:
        return [f"{f}: not found"], []
    except json.JSONDecodeError as e:
        return [f"{f.name}: not valid JSON, line {e.lineno} column {e.colno}: {e.msg}"], []
    return check(spec, f.parent, files)


def main(argv):
    files = "--no-files" not in argv
    paths = [a for a in argv if not a.startswith("--")]
    if not paths: sys.exit(__doc__)
    bad = 0
    for p in paths:
        errors, warnings = check_file(p, files)
        print(f"{p}: " + ("✓ ok" if not errors else f"{len(errors)} error(s)") + (f", {len(warnings)} warning(s)" if warnings else ""))
        for e in errors: print("  ✗", e)
        for w in warnings: print("  ·", w)
        bad += bool(errors)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
