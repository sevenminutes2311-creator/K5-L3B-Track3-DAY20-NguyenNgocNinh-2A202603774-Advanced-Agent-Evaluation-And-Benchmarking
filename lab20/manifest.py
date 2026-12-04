"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_harness_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    runs = sum(v["full_runs"] for v in sprint_plan["sprints"].values()) + sprint_plan["regression_runs"]
    raw = round(full_run_cost_usd * runs * (1 + sprint_plan["safety_margin"]), 6)
    return math.ceil(raw * 100) / 100


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    guard = load_yaml(CONFIG / "eval_config.yaml")["guardrails"]
    pin = json.loads((BENCH_DIR / "PIN.json").read_text())
    rel = baseline["reliability"]
    econ = baseline["economics"]
    bench_check = preflight.verify_pin(BENCH_DIR)
    if not bench_check["ok"]:
        raise ValueError("benchmark tree does not match PIN.json: refusing to build the manifest")
    lock = preflight.check_lockfile(ROOT / "requirements.lock")
    if not lock["ok"]:
        raise ValueError("installed packages do not match requirements.lock: " + "; ".join(lock["mismatches"]))
    harness_pin = preflight.verify_harness_pin(HARNESS_DIR)
    hc = harness_commit_sha(HARNESS_DIR)
    sprint_plan = load_yaml(CONFIG / "sprint_plan.yaml")
    prompt_path = ROOT / registry["harnesses"][baseline["metadata"]["config"]["harness"]]["system_prompt"]
    task_file = SLICES / "retail_dev_task_ids.json"
    sums = {k: v for k, v in (line.split(maxsplit=1)[::-1] for line in
                              (SLICES / "SHA256SUMS").read_text().splitlines()
                              if line.strip() and not line.startswith("#"))}
    task_sha = sha256_file(task_file)
    if task_sha != sums["retail_dev_task_ids.json"]:
        raise ValueError("retail_dev_task_ids.json does not match SHA256SUMS")
    n_tasks = len(json.loads(task_file.read_text())["task_ids"])
    excluded = sorted({e["id"] for e in exclusions})
    excl_log = [{"id": e["id"], "reason": e["reason"]} for e in sorted(exclusions, key=lambda e: e["id"])]
    tm = registry["targets"][model]
    sm = registry["simulators"][simulator]
    cap = compute_budget_cap(baseline["economics"]["full_run_cost_usd"], sprint_plan)
    rel_ci = rel["pass_k_bootstrap_ci"]
    m = {
        "team_name": team_name,
        "frozen_at": frozen_at or datetime.now(ICT).isoformat(timespec="seconds"),
        "benchmark": {
            "name": "tau2-bench-retail (tau2-bench-lite)",
            "repo_commit_sha": pin["commit_sha"],
            "tree_sha256": bench_check["computed_tree_sha256"],
            "task_ids_file": "slices/retail_dev_task_ids.json",
            "task_ids_sha256": task_sha,
            "total_tasks": n_tasks,
            "evaluated_tasks": n_tasks - len(excluded),
            "audit_exclusions": excl_log,
        },
        "harness": {
            "git_commit_sha": hc["sha"],
            "sha_source": hc["source"],
            "dirty": hc["dirty"],
            "release_sha": harness_pin["release_sha"],
            "release_tree_match": harness_pin["ok"],
            "system_prompt_path": prompt_path.relative_to(ROOT).as_posix(),
            "system_prompt_sha256": sha256_file(prompt_path),
        },
        "models": {
            "target_model": tm["snapshot"],
            "target_params": tm.get("params", {}),
            "user_simulator": sm["snapshot"],
            "user_simulator_params": sm.get("params", {}),
        },
        "protocol": {
            "k": k,
            "n_trials": n_trials,
            "max_turns": guard["max_turns"],
            "max_retries": guard["max_retries"],
            "seed": load_yaml(CONFIG / "eval_config.yaml")["seed"],
            "hard_budget_cap_usd_n21_n23": cap,
        },
        "baseline_metrics": {
            "pass_1": round(rel["pass_1"], 4),
            "pass_k": round(rel["pass_k"], 4),
            "ci_95_pass_k": [round(rel_ci[0], 4), round(rel_ci[1], 4)],
            "pass_1_wilson_ci_95": [round(x, 4) for x in rel["pass_1_wilson_ci"]],
            "cost_per_solved_task_usd": round(econ["cost_per_solved_task_usd"], 4),
            "latency_per_solved_task_sec": round(econ["latency_per_solved_task_sec"], 2),
            "p50_latency_sec": round(econ["p50_latency_sec"], 2),
            "p95_latency_sec": round(econ["p95_latency_sec"], 2),
            "eval_overhead_usd": round(econ["eval_overhead_usd"], 4),
            "full_run_cost_usd": round(econ["full_run_cost_usd"], 4),
        },
        "environment": {
            "python": lock["python"],
            "requirements_lock_sha256": sha256_file(ROOT / "requirements.lock"),
            "installed": lock["packages"],
        },
    }
    return m



def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    problems = []
    name = str(m.get("team_name") or "")
    if not name or "<" in name or ">" in name:
        problems.append("team_name missing or a template placeholder")
    try:
        ts = datetime.fromisoformat(str(m.get("frozen_at")))
        if ts.tzinfo is None or ts.utcoffset() is None:
            problems.append("frozen_at has no timezone offset")
    except (TypeError, ValueError):
        problems.append("frozen_at is not ISO-8601")
    b, h = m.get("benchmark", {}), m.get("harness", {})
    if not SHA1_RE.match(str(b.get("repo_commit_sha", ""))):
        problems.append("benchmark.repo_commit_sha is not 40 lowercase hex")
    if not SHA1_RE.match(str(h.get("git_commit_sha", ""))):
        problems.append("harness.git_commit_sha is not 40 lowercase hex")
    if not SHA256_RE.match(str(b.get("task_ids_sha256", ""))):
        problems.append("benchmark.task_ids_sha256 is not 64 lowercase hex")
    if not SHA256_RE.match(str(h.get("system_prompt_sha256", ""))):
        problems.append("harness.system_prompt_sha256 is not 64 lowercase hex")
    mods = m.get("models", {})
    for key in ("target_model", "user_simulator"):
        v = str(mods.get(key, ""))
        if not v:
            problems.append(f"models.{key} missing")
        elif "latest" in v or "preview" in v:
            problems.append(f"models.{key} is a moving alias ({v}), must be a snapshot")
    p = m.get("protocol", {})
    k, n = p.get("k"), p.get("n_trials")
    if not (isinstance(k, int) and isinstance(n, int) and not isinstance(k, bool) and 1 <= k <= n):
        problems.append("protocol: need ints with 1 <= k <= n_trials")
    cap = p.get("hard_budget_cap_usd_n21_n23")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap <= 0:
        problems.append("protocol.hard_budget_cap_usd_n21_n23 must be > 0")
    bm = m.get("baseline_metrics", {})
    for key in ("pass_1", "pass_k"):
        v = bm.get(key)
        if not isinstance(v, (int, float)) or not 0 <= v <= 1:
            problems.append(f"baseline_metrics.{key} not in [0, 1]")
    ci = bm.get("ci_95_pass_k")
    if not (isinstance(ci, list) and len(ci) == 2 and ci[0] <= bm.get("pass_k", -1) <= ci[1]):
        problems.append("ci_95_pass_k must be [lo, hi] with lo <= pass_k <= hi")
    for key in ("cost_per_solved_task_usd", "latency_per_solved_task_sec", "p95_latency_sec", "eval_overhead_usd"):
        v = bm.get(key)
        if not isinstance(v, (int, float)) or v < 0:
            problems.append(f"baseline_metrics.{key} must be >= 0")
    for e in b.get("audit_exclusions", []):
        if not isinstance(e, dict) or not e.get("id") or e.get("reason") not in ("Ambiguous-Instruction", "Checker-Bug"):
            problems.append(f"audit exclusion entry invalid: {e}")
    if h.get("dirty") is True:
        problems.append("harness.dirty is True: a manifest from uncommitted harness changes is not reproducible")
    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
