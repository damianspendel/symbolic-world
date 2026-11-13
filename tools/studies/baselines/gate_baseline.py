#!/usr/bin/env python3
"""Gate baselines on the Study B items: the same 200 items, the same gate
prompt, the same inputs and batch size, with the gate model swapped.

Design and results: docs/experiments/baselines/README.md. Approved by Damian
2026-11-13 (BASELINE.md "Needs a new run").

Runs (working directories are neutral names so a gate that reads paths learns
nothing about the run):

  r1  self-verification: an Opus-family Claude Code subagent (proposer's family)
  r2  auditor family as the gate: gemini-3.1-pro-preview by API
  r3  the current Fable model, as a Claude Code subagent (Study B's own path)

Repeat runs (README "Repeat runs"), the same runner on fresh, blind gates:

  r4, r5  Opus again          r6, r7  Gemini again          r8, r9  Fable again

Study B's mechanism (tools/studies/study_b_gate.py, the jungkg-study-b task):
the prompt is study_b_gate.PROMPT, written to GATE_PROMPT.md; the items are
items.json with paragraph_text joined from the local corpus, in chunks of 25;
one blind subagent judges one chunk and returns a JSON array of
{n, verdict, corrections, reason}. Nothing here changes the prompt or the inputs.

  prepare  RUN              write GATE_PROMPT.md and gate_input_c01..c08.json
                            under pipeline/work/baselines/RUN/ and check them
                            item for item against Study B's own gate inputs
  gemini   [--run R] [--model M]
                            gate r2 (or r6, r7) through the Gemini API, one call per chunk,
                            resumable; usage tokens logged per call
  collect  RUN --model ID   validate raw_cNN.json and write the stamped
                            verdicts to pipeline/work/baselines/RUN/verdicts.jsonl

Run from the repo root. Everything written here is under pipeline/work/
(gitignored): the inputs carry corpus paragraphs and the verdict reasons may
quote them. The tracked results come from score_baseline.py.
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "studies"))
import study_b_gate  # noqa: E402  the Study B prompt and corpus loader, unchanged

STUDY_B_WORK = ROOT / "pipeline" / "work" / "study_b"
BASE = ROOT / "pipeline" / "work" / "baselines"
CHUNK = 25  # Study B's batch size (prepare --chunk 25)
RUNS = ("r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8", "r9")
GEMINI_RUNS = ("r2", "r6", "r7")
GEMINI_MODEL = "gemini-3.1-pro-preview"


def run_dir(run):
    if run not in RUNS:
        raise SystemExit(f"unknown run {run!r}; expected one of {RUNS}")
    return BASE / run


def prepare(run):
    d = run_dir(run)
    d.mkdir(parents=True, exist_ok=True)
    stamp, items = study_b_gate.load_stamp_and_items()
    needed = {(it["volume"], str(it["paragraph"])) for it in items}
    paras = study_b_gate.load_paragraphs(needed)
    missing = needed - set(paras)
    if missing:
        raise SystemExit(f"paragraphs absent from the corpus: {sorted(missing)}")
    (d / "GATE_PROMPT.md").write_text(study_b_gate.PROMPT + "\n", encoding="utf-8")
    for b in range(0, len(items), CHUNK):
        part = items[b:b + CHUNK]
        cid = f"c{b // CHUNK + 1:02d}"
        payload = []
        for it in part:
            row = {k: v for k, v in it.items() if k not in ("volume", "paragraph")}
            row["paragraph_text"] = paras[(it["volume"], str(it["paragraph"]))]
            payload.append(row)
        # identity with Study B's own inputs is the precondition of the comparison
        orig = json.loads((STUDY_B_WORK / f"gate_input_{cid}.json").read_text(encoding="utf-8"))
        if orig != payload:
            raise SystemExit(f"{cid}: rebuilt input differs from Study B's gate_input_{cid}.json")
        (d / f"gate_input_{cid}.json").write_text(
            json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    orig_prompt = (STUDY_B_WORK / "GATE_PROMPT.md").read_text(encoding="utf-8")
    if orig_prompt != study_b_gate.PROMPT + "\n":
        raise SystemExit("GATE_PROMPT.md differs from Study B's")
    print(f"{run}: prompt and {len(items) // CHUNK} chunks written to {d}, "
          f"identical to Study B's inputs")
    return 0


def gemini(model, run="r2"):
    if run not in GEMINI_RUNS:
        raise SystemExit(f"{run} is not a Gemini run; expected one of {GEMINI_RUNS}")
    d = run_dir(run)
    key = (ROOT / "pipeline" / "work" / "gemini.key").read_text().strip()
    prompt = (d / "GATE_PROMPT.md").read_text(encoding="utf-8").rstrip("\n")
    usage_log = d / "usage.jsonl"
    chunks = sorted(d.glob("gate_input_c*.json"))
    if len(chunks) != 8:
        raise SystemExit(f"run `prepare {run}` first")
    consecutive_failures = 0
    for path in chunks:
        cid = path.stem.split("_")[-1]
        out = d / f"raw_{cid}.json"
        if out.exists():
            print(f"{out.name}: already done, skipping")
            continue
        items = json.loads(path.read_text(encoding="utf-8"))
        # the body, endpoint and header are pipeline/crossvendor_run.py run()'s
        body = {"contents": [{"parts": [{"text": prompt + "\n\nITEMS:\n" +
                                         json.dumps(items, ensure_ascii=False)}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
        for attempt in range(1, 6):
            t0 = time.time()
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json", "x-goog-api-key": key})
                resp = json.load(urllib.request.urlopen(req, timeout=900))
                cand = resp["candidates"][0]
                text = "".join(p.get("text", "") for p in cand["content"]["parts"]
                               if not p.get("thought"))
                try:
                    verdicts = json.loads(text)
                except json.JSONDecodeError:
                    verdicts = json.loads(text.rstrip().rstrip(",") + "]")
                expected = {it["n"] for it in items}
                got = {v.get("n") for v in verdicts if isinstance(v, dict)}
                if got != expected:
                    raise KeyError(f"verdicts cover {len(got & expected)}/{len(expected)} "
                                   f"and invent {len(got - expected)}")
                out.write_text(json.dumps(verdicts, indent=1, ensure_ascii=False), encoding="utf-8")
                rec = {"chunk": cid, "model": model, "modelVersion": resp.get("modelVersion"),
                       "finishReason": cand.get("finishReason"),
                       "usageMetadata": resp.get("usageMetadata", {}),
                       "seconds": round(time.time() - t0, 1),
                       "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                       "attempt": attempt}
                with usage_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                u = rec["usageMetadata"]
                print(f"{out.name}: {len(verdicts)} verdicts | in {u.get('promptTokenCount')} "
                      f"out {u.get('candidatesTokenCount')} thoughts {u.get('thoughtsTokenCount')}")
                consecutive_failures = 0
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:2000]
                print(f"{cid} attempt {attempt}: HTTP {e.code}: {msg}")
                consecutive_failures += 1
                if e.code in (400, 401, 403) or "quota" in msg.lower() or "billing" in msg.lower():
                    print("STOP: quota, billing or auth error, reported verbatim above")
                    return 2
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as e:
                print(f"{cid} attempt {attempt}: {type(e).__name__}: {e}")
                consecutive_failures += 1
            if consecutive_failures >= 3:
                print("STOP: three consecutive failures")
                return 2
            time.sleep(30 * attempt)
        else:
            return 2
    print("all chunks complete")
    return 0


def collect(run, model):
    d = run_dir(run)
    stamp, items = study_b_gate.load_stamp_and_items()
    by_n = {it["n"] for it in items}
    rows, seen = [], set()
    for raw_path in sorted(d.glob("raw_c*.json")):
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw.get("verdicts", raw.get("items", []))
        for v in raw:  # validation rules are study_b_gate.collect()'s
            n = int(v["n"])
            if n not in by_n:
                raise SystemExit(f"{raw_path.name}: verdict for unknown item n={n}")
            if n in seen:
                raise SystemExit(f"{raw_path.name}: item n={n} judged twice")
            seen.add(n)
            verdict = str(v["verdict"]).strip().upper()
            if verdict not in study_b_gate.VERDICT_VALUES:
                raise SystemExit(f"n={n}: verdict {verdict!r} is not TRUE/CORRECTED/FALSE")
            reason = (v.get("reason") or "").strip()
            if verdict != "TRUE" and not reason:
                raise SystemExit(f"n={n}: a non-TRUE verdict needs a reason")
            rows.append({**stamp, "n": n, "verdict": verdict,
                         "corrections": v.get("corrections"), "reason": reason,
                         "gate_model": model, "source_file": raw_path.name})
    if seen != by_n:
        raise SystemExit(f"{run}: {len(seen)}/{len(by_n)} items judged; missing "
                         f"{sorted(by_n - seen)[:10]}")
    with (d / "verdicts.jsonl").open("w", encoding="utf-8") as fh:
        for r in sorted(rows, key=lambda r: r["n"]):
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{run}: {len(rows)} verdicts -> {d / 'verdicts.jsonl'}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("run", choices=RUNS)
    g = sub.add_parser("gemini")
    g.add_argument("--run", default="r2", choices=GEMINI_RUNS)
    g.add_argument("--model", default=GEMINI_MODEL)
    c = sub.add_parser("collect")
    c.add_argument("run", choices=RUNS)
    c.add_argument("--model", required=True, help="gate model id stamped on each verdict")
    a = ap.parse_args()
    if a.cmd == "prepare":
        sys.exit(prepare(a.run))
    if a.cmd == "gemini":
        sys.exit(gemini(a.model, a.run))
    sys.exit(collect(a.run, a.model))
