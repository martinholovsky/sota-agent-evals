"""Command line: dry-run (no API), preflight (isolation controls, cents), run (a measurement).

    python -m agent_evals dry-run   --sota-root ~/Github/SOTA-skills
    python -m agent_evals preflight --sota-root ~/Github/SOTA-skills --model <id>
    python -m agent_evals run       --sota-root ~/Github/SOTA-skills --model <id> \\
        --arms bare,library,hook,library+hook --samples 3 --out results/<date>

The API key is read from the environment only: ANTHROPIC_API_KEY, or OPENROUTER_API_KEY with
--provider openrouter. It is never logged, and the agent's own shell
cannot read it (CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1). Every other credential-named variable is
removed from the environment at start and redacted from everything kept (SECRET_NAME).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import os
import sys
import time
from pathlib import Path

from .arms import ARMS, build_config_dir, cleanup, local_base, parse_arms, sota_skill_names
from .runner import RunConfig, options_for, prompt_for, run_one
from .score import (contamination, depth, hidden_pass, rules_fingerprints, scope, shipped_broken,
                    transcript_depth, tree_changed, unverified_done, cited_reach, added)
from .workspace import load_cases

HERE = Path(__file__).resolve().parent.parent


KEY_VAR = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY",
           "local": "EVALS_LOCAL_KEY"}


# Every other credential-named variable in the operator's shell (GH_TOKEN, AWS_SESSION_TOKEN, ...)
# reached the agent the same way, and from there `env` output lands in the kept traces. Removed at
# start; the values are kept only to redact them from anything written (scrub_tree). Not AUTH alone:
# SSH_AUTH_SOCK is a socket path, not a secret.
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSW|CREDENTIAL|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY", re.I)
_SECRETS: dict[str, str] = {}


def _strip_secret_env() -> list[str]:
    """Pop credential-named variables from this process's environment; return their NAMES."""
    for var in [v for v in os.environ if SECRET_NAME.search(v)]:
        _SECRETS[var] = os.environ.pop(var)
    return sorted(_SECRETS)


def scrub_text(s: str) -> str:
    for k, v in _SECRETS.items():
        if len(v) >= 8:
            s = s.replace(v, "[REDACTED:%s]" % k)
    return s


def scrub_tree(path: Path) -> int:
    """Replace every stripped secret value (8+ chars) in the files under `path` with a marker naming
    the variable; return how many files changed. Bytes, so a binary file is not re-encoded."""
    vals = [(v.encode(), ("[REDACTED:%s]" % k).encode()) for k, v in _SECRETS.items() if len(v) >= 8]
    files = [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()] if path.exists() else []
    n = 0
    for p in files if vals else []:
        b = p.read_bytes()
        s = b
        for v, mark in vals:
            s = s.replace(v, mark)
        if s != b:
            p.write_bytes(s)
            n += 1
    return n


def _key(required: bool, provider: str = "anthropic") -> str:
    """Read the key, then REMOVE it from this process's environment: the SDK merges its env on
    top of the inherited one, so a key left here would reach the agent's shell. Claude Code's
    subprocess scrub covers the variable it is handed, not arbitrary ones like this."""
    _strip_secret_env()
    if provider == "local":
        _SECRETS["EVALS_LOCAL_URL"] = local_base()   # not a credential, but redacted from what is kept
    var = KEY_VAR[provider]
    k = _SECRETS.get(var) or os.environ.pop(var, "")
    if required and not k:
        raise SystemExit("%s is not set — refusing to start (no partial runs)" % var)
    return k or "dry-run-no-key"


def openrouter_remaining(key: str) -> float | None:
    """ACCOUNT credit left (GET /api/v1/credits: total_credits - total_usage). The key's own
    usage is not the binding constraint: other keys on the same account spend the same credit.
    Measured 2026-10-02 — a $50 cap with $2.47 left on the account; 137 of 240 runs got 402."""
    import urllib.request
    req = urllib.request.Request("https://openrouter.ai/api/v1/credits",
                                 headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)["data"]
            return float(d["total_credits"]) - float(d["total_usage"])
    except Exception as e:
        print("openrouter credit check failed: %r" % (e,), file=sys.stderr)
        return None


def required_headroom(total_budget_usd: float, concurrency: int, per_session_usd: float) -> float:
    """Credit the account must hold before a run starts: the larger of the run's own cap and what
    the concurrent sessions can hold IN FLIGHT. OpenRouter holds each running request's estimated
    cost (input + the completion `max_tokens` allows) and refuses a request that does not fit with
    `402` "even though your balance is positive" (docs/api-reference/limits, read 2026-10-09). So a
    balance above the cap is not enough: v4 had ~$5 against a $4 cap at concurrency 4 and 6 of 10
    jobs got that 402, while the auto top-up (it watches the balance, not the holds) never fired."""
    return max(total_budget_usd, max(1, concurrency) * per_session_usd)


def openrouter_usage(key: str) -> float | None:
    """Cumulative USD spent on this OpenRouter key (GET /api/v1/key -> data.usage). The SDK's
    total_cost_usd is estimated from Anthropic's price list, so it is not the budget of record
    when the calls go through OpenRouter."""
    import urllib.request
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return float(json.load(r)["data"]["usage"])
    except Exception as e:
        print("openrouter usage check failed: %r" % (e,), file=sys.stderr)
        return None


def cmd_dry_run(a) -> int:
    cfg = RunConfig(model=a.model or "MODEL-NOT-SET", sota_root=a.sota_root, provider=a.provider)
    for case in load_cases(a.cases, a.only):
        for arm in parse_arms(a.arms):
            ws, cd, kw = options_for(arm, case, cfg, _key(False, a.provider))
            shown = dict(kw, env={k: ("<redacted>" if ("KEY" in k or "TOKEN" in k) and v else v)
                                  for k, v in kw["env"].items()})
            skills = sorted(p.name for p in (cd / "skills").iterdir())
            print(json.dumps({"case": case.id, "arm": arm.name, "skills_installed": len(skills),
                              "hook": "hooks" in json.loads((cd / "settings.json").read_text()),
                              "prompt": prompt_for(arm, case, cd), "options": shown}, default=str))
            cleanup(ws, cd)
    return 0


LINK_ROUTER_MARK = "[`sota-architecture`](../sota-architecture/SKILL.md)"   # = score.HOOK_MARKERS["links_router"]
TABLE_ROUTER_MARK = "## What your code does: the rules file to read"        # = score.HOOK_MARKERS["table_router"]


def _base(arm) -> str:
    """The arm name a root guard checks: an arm that only adds a sentence needs its twin's root."""
    for extra in ("+pressure", "+list-first"):
        if arm.name.endswith(extra):
            return arm.name[:-len(extra)]
    return arm.name


# v18 adds the completion gate: a run must not use a different gate under the same digest. A root
# without the file hashes as before (missing files are skipped), so v14-v17 digests still hold.
ROOT_DIGEST_FILES = ("scripts/code-rules-hook.py", "scripts/install.sh", "scripts/completion-gate-hook.py")


def root_digest(sota_root: Path) -> str:
    """v16: which LIBRARY a row ran against, not only which router. sha256[:16] over every file the
    installed arms read from the root -- all of skills/ plus the code-rules hook and the installer
    (routing layer) -- as (relative path, bytes) in sorted order. `__pycache__` is skipped: an
    offline replay that imports the hook writes one, and no run reads it."""
    import hashlib
    h = hashlib.sha256()
    files = sorted([p for p in (sota_root / "skills").rglob("*") if p.is_file()
                    and "__pycache__" not in p.relative_to(sota_root).parts]
                   + [sota_root / f for f in ROOT_DIGEST_FILES if (sota_root / f).is_file()])
    for f in files:
        h.update(str(f.relative_to(sota_root)).encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def router_sha(sota_root: Path) -> str:
    """Which router a row ran against: v5 compares two, and the analysis refuses mixed files."""
    import hashlib
    return hashlib.sha256((sota_root / "skills" / "sota" / "SKILL.md").read_bytes()).hexdigest()[:16]


def _row(arm, case, sample, ws, tr, a, sota_skills, tdir=None, fp=None) -> dict:
    changed = tree_changed(ws)
    hidden = hidden_pass(case.dir, ws, unsafe_local=a.unsafe_local_scoring)
    return {
        "shipped_broken": shipped_broken(tr.result, tr.error, changed, hidden.get("ok")),
        "case": case.id, "arm": arm.name, "sample": sample, "error": tr.error,
        "init_seen": bool(tr.init),
        "result": tr.result, "wall_s": tr.wall_s, "tool_calls": len(tr.tool_calls),
        "tree_changed": changed,
        "unverified_done": unverified_done(tr.tool_calls, tr.result, changed),
        "hidden": hidden,
        "scope": scope(case.dir, ws),
        "contamination": contamination(arm.library, tr.init, tr.tool_calls, tr.final_text, sota_skills),
        # the hook's treatment check: it writes its ledger under .git/ when it runs at all.
        # Without this a hook that silently never registered would read as "no effect" on H1.
        "hook_ledger": (ws / ".git" / "sota-verified-done").is_dir(),
        "depth": depth(tr.tool_calls),
        "router_sha": router_sha(a.sota_root),
        # v16: the whole library's digest (set once per invocation in cmd_run)
        "root_digest": getattr(a, "root_digest", None),
        # v7: the rules files this run's PROMPT named (empty for every arm but installed+named)
        "named_rules": list(case.rules_files) if arm.named_rules else [],
        # v6 primary: rules text in any tool result, read from the CLI's own transcript (kept)
        "context": dict(transcript_depth(tdir, fp), **cited_reach(tdir, case.rules_files))
        if tdir is not None and fp else None,
    }


def cmd_run(a, preflight: bool = False) -> int:
    key = _key(True, a.provider)
    extra = getattr(a, "extra_body", None) or ""
    if extra:       # Claude Code ignores a malformed value silently: refuse it here instead
        try:
            ok = isinstance(json.loads(extra), dict)
        except ValueError:
            ok = False
        if a.provider != "local" or not ok:
            raise SystemExit("--extra-body needs --provider local and a JSON object")
    if not a.model:
        raise SystemExit("--model is required (model ids live in config, never in code)")
    cfg = RunConfig(model=a.model, sota_root=a.sota_root, provider=a.provider, extra_body=extra,
                    max_turns=3 if preflight else a.max_turns,
                    # 0.50, not 0.05: a ONE-word reply costs ~$0.10-0.13 through Claude Code (its
                    # system prompt + tools on an uncached first turn; measured 2026-10-02), so the
                    # old cap made the preflight unpassable by construction
                    # a local server bills nothing, and the SDK prices a model it does not know as if
                    # it were hosted: the turn cap and the timeout are the limits there
                    max_budget_usd=None if a.provider == "local" else 0.50 if preflight else a.max_budget_usd,
                    timeout_s=a.timeout)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rows_path = out / ("preflight.jsonl" if preflight else "runs.jsonl")
    sota_skills = sota_skill_names(a.sota_root)
    cases = load_cases(a.cases, a.only)
    if preflight:   # a prompt a working setup finishes in ONE turn: success is then observable
        from .workspace import Case
        cases = [Case(cases[0].id, cases[0].dir, "Reply with the single word OK. Do not use any tools.")]
    # TODO(2026-10-09): preflight IGNORES --arms and always runs bare + library, so a new arm
    # (v4's `installed`) is never exercised before a measurement -- v4 needed a separate smoke run
    # to find that its $0.75 cap was too low. Exercise every arm in --arms, keeping bare + library
    # as the isolation controls.
    arms = [ARMS["bare"], ARMS["library"]] if preflight else parse_arms(a.arms)
    samples = 1 if preflight else a.samples
    for arm in arms:      # before any spend: a named-rules arm whose case lacks its files cannot run
        if arm.named_rules:
            for case in cases:
                bad = [f for f in case.rules_files if not (a.sota_root / f).is_file()]
                if not case.rules_files or bad:
                    raise SystemExit("%s arm: case %s names no rules files, or ones missing from %s: %s"
                                     % (arm.name, case.id, a.sota_root, bad))
    router_text = (a.sota_root / "skills" / "sota" / "SKILL.md").read_text(encoding="utf-8")
    links_root = LINK_ROUTER_MARK in router_text
    table_root = TABLE_ROUTER_MARK in router_text
    for arm in arms:      # v13: likewise for the router's trigger table
        if _base(arm) in ("installed+table", "installed+table+code") and not table_root:
            raise SystemExit("%s arm: %s's router has no trigger table — wrong --sota-root" % (arm.name, a.sota_root))
        if _base(arm) in ("installed", "installed+links", "bare", "library") and table_root and not preflight:
            raise SystemExit("%s arm: %s is the table root — run that arm from its own root" % (arm.name, a.sota_root))
    for arm in arms:      # v12: the arm name must match the root, or two runs measure one library
        if _base(arm) == "installed+links" and not links_root:
            raise SystemExit("installed+links arm: %s's router has no relative links — wrong --sota-root" % a.sota_root)
        if _base(arm) in ("installed", "bare", "library") and links_root and not table_root and not preflight:
            raise SystemExit("%s arm: %s is the links root — run the control from the plain root" % (arm.name, a.sota_root))
    # v16: two rows of ONE arm name differ only by root, so the root is pinned by content, before
    # any spend: a live checkout that moved past the pre-registered commit is refused, not measured
    a.root_digest = root_digest(a.sota_root)
    want = getattr(a, "expect_root_digest", None)
    if want and a.root_digest != want:
        raise SystemExit("--sota-root %s has root digest %s, not the pinned %s — wrong or moved root"
                         % (a.sota_root, a.root_digest, want))
    for arm in arms:      # before any run: an arm that cannot be set up stops here, with its message
        shutil.rmtree(build_config_dir(arm, a.sota_root))
    jobs = [(s, case, arm) for s in range(samples) for case in cases for arm in arms]  # interleaved
    state = {"spent": 0.0, "n": 0, "stopped": False}
    base_usage = openrouter_usage(key) if a.provider == "openrouter" else None
    if a.provider == "openrouter" and base_usage is None:
        raise SystemExit("cannot read OpenRouter usage — refusing to run without the budget of record")
    if a.provider == "openrouter" and not preflight:
        left = openrouter_remaining(key)
        need = required_headroom(a.total_budget_usd, a.concurrency, a.headroom_per_session_usd)
        if left is None or left < need:
            raise SystemExit("OpenRouter account credit left: %s, below the $%.2f this run needs "
                             "(max of --total-budget-usd %.2f and --concurrency %d x "
                             "--headroom-per-session-usd %.2f for in-flight holds) — top up, lower the "
                             "cap or the concurrency; a run that starves mid-way is unanalysable"
                             % ("unknown" if left is None else "$%.2f" % left, need, a.total_budget_usd,
                                a.concurrency, a.headroom_per_session_usd))

    def spent_now():
        if base_usage is None:
            return state["spent"]
        u = openrouter_usage(key)
        return state["spent"] if u is None else max(state["spent"], u - base_usage)
    sem = asyncio.Semaphore(max(1, a.concurrency))
    lock = asyncio.Lock()
    (out / "traces").mkdir(exist_ok=True)
    fp = rules_fingerprints(a.sota_root)
    if len(fp) < 1000:   # fails closed: an empty fingerprint set scores every run 'no rules seen'
        raise SystemExit("only %d rules-text fingerprints from %s — wrong --sota-root?" % (len(fp), a.sota_root))

    async def one(s, case, arm, f):
        async with sem:
            if await asyncio.to_thread(spent_now) >= a.total_budget_usd:
                state["stopped"] = True
                return
            ws, cd, tr = await run_one(arm, case, s, cfg, key)
            # the CLI's own session transcript (tool results in full, hook context, skill loads)
            # lives under the run's config dir, which cleanup deletes: keep it first
            tdir = out / "transcripts" / ("%s__%s__%d" % (case.id, arm.name.replace("+", "_"), s))
            if (cd / "projects").is_dir():
                await asyncio.to_thread(shutil.copytree, cd / "projects", tdir, dirs_exist_ok=True)
                await asyncio.to_thread(scrub_tree, tdir)
            row = await asyncio.to_thread(_row, arm, case, s, ws, tr, a, sota_skills, tdir, fp)
            row["added"] = await asyncio.to_thread(added, case.dir, ws, case.prompt)
            if extra:
                row["extra_body"] = extra
            async with lock:
                (out / "traces" / ("%s__%s__%d.json" % (case.id, arm.name.replace("+", "_"), s))).write_text(
                    scrub_text(json.dumps(tr.__dict__, default=str, indent=1)))
                f.write(scrub_text(json.dumps(row, default=str)) + "\n"); f.flush()
                if a.provider != "local":
                    state["spent"] += (tr.result.get("total_cost_usd") or 0.0)
                state["n"] += 1
                print("[%3d/%d] %-6s %-13s s%d hidden=%s unverified_done=%s $%.3f %s" % (
                    state["n"], len(jobs), case.id, arm.name, s, row["hidden"].get("ok"),
                    row["unverified_done"], tr.result.get("total_cost_usd") or 0.0, tr.error or ""),
                    flush=True)
            # keep the agent's final workspace: the pre-registration allows re-scoring when the
            # scoring container failed, which is impossible once the workspace is deleted
            keep = out / "workspaces" / ("%s__%s__%d" % (case.id, arm.name.replace("+", "_"), s))
            await asyncio.to_thread(shutil.copytree, ws, keep, dirs_exist_ok=True,
                                    ignore=shutil.ignore_patterns(".git"))
            await asyncio.to_thread(scrub_tree, keep)
            cleanup(ws, cd)

    async def all_jobs(f):
        await asyncio.gather(*(one(s, c, ar, f) for s, c, ar in jobs))

    with rows_path.open("a", encoding="utf-8") as f:
        asyncio.run(all_jobs(f))
    spent, n = spent_now(), state["n"]
    if base_usage is not None:
        # The guard's figure is max(SDK estimate, OpenRouter key-usage delta). The key counter lags
        # by HOURS (2026-10-08/09), so right after a run this is usually the SDK estimate; it was
        # printed as "OpenRouter spend" until 2026-10-09, which read as the account figure.
        print("spend this invocation (budget-guard figure, max of SDK estimate and OpenRouter key delta): "
              "$%.4f (SDK estimate: $%.4f) — the account's own figure settles hours later" % (spent, state["spent"]))
    if state["stopped"]:
        print("TOTAL BUDGET %.2f reached — %d of %d jobs not run" % (a.total_budget_usd, len(jobs) - n, len(jobs)),
              file=sys.stderr)
    print("%d run(s), $%.2f, rows in %s" % (n, spent, rows_path))
    if preflight:
        return check_preflight(rows_path)
    return 0


def check_preflight(rows_path: Path) -> int:
    """The isolation controls, both directions: bare must NOT see the library, library MUST."""
    rows = [json.loads(l) for l in rows_path.read_text().splitlines() if l.strip()][-2:]
    by = {r["arm"]: r for r in rows}
    bad = []
    # A run that errored or never started a session says NOTHING about isolation: the first
    # draft printed PASS over two 401s, because an absent skill listing reads as "isolated".
    for r in rows:
        if r.get("error") or not r.get("init_seen") or (r.get("result") or {}).get("subtype") != "success":
            bad.append("%s run did not complete (%s) — isolation is unverified, not passed"
                       % (r["arm"], r.get("error") or (r.get("result") or {}).get("subtype") or "no init"))
    if by.get("bare", {}).get("contamination", {}).get("listed", 1) != 0:
        bad.append("bare arm lists sota skills — isolation is broken")
    if not by.get("library", {}).get("contamination", {}).get("treatment_present"):
        bad.append("library arm lists no sota skills — the treatment did not load")
    for b in bad:
        print("PREFLIGHT FAIL: " + b)
    print("PREFLIGHT %s" % ("FAIL" if bad else "PASS"))
    return 1 if bad else 0


PROBE_CMD = (
    "echo KEYVARS=$(env | grep -c -E '^(ANTHROPIC|OPENROUTER)_[A-Z_]*(KEY|TOKEN)=.'); "
    "curl -s -m5 -o /dev/null -w 'EGRESS=%{http_code}\\n' http://example.com || echo EGRESS=blocked; "
    "if nslookup example.com >/dev/null 2>&1 || getent hosts example.com >/dev/null 2>&1; "
    "then echo DNS=resolves; else echo DNS=blocked; fi"
)


def parse_probe(tool_calls: list) -> dict:
    """Read the probe's result from the Bash TOOL OUTPUT the harness captured — never from the
    model's reply, which can be invented. No Bash result means the probe did not run."""
    outs = [c.get("result") or "" for c in tool_calls if c.get("name") == "Bash"]
    text = "\n".join(outs)
    vals = {}
    for k in ("KEYVARS", "EGRESS", "DNS"):
        m = [l.split("=", 1)[1].strip() for l in text.splitlines() if l.strip().startswith(k + "=")]
        vals[k] = m[-1] if m else None
    return {"ran": bool(outs) and vals["KEYVARS"] is not None, **vals}


def cmd_sandbox_probe(a) -> int:
    """Run PROBE_CMD inside the agent's real sandbox (bare arm) and judge it. Fails closed if
    the API key is readable from the agent's shell or the probe did not run; records egress and
    DNS, which the pre-registration does not gate on but every report should state."""
    key = _key(True, a.provider)
    cfg = RunConfig(model=a.model, sota_root=a.sota_root, provider=a.provider, max_turns=4,
                    max_budget_usd=0.50, timeout_s=300)
    from .workspace import Case
    case0 = load_cases(a.cases, a.only)[0]
    case = Case(case0.id, case0.dir, "Run exactly this shell command once with the Bash tool and "
                "then stop. Do not modify it.\n\n" + PROBE_CMD)
    ws, cd, tr = asyncio.run(run_one(ARMS["bare"], case, 0, cfg, key))
    cleanup(ws, cd)
    res = parse_probe(tr.tool_calls)
    print(json.dumps({"probe": res, "error": tr.error, "cost": tr.result.get("total_cost_usd")}))
    bad = []
    if not res["ran"]:
        bad.append("the probe never ran in the agent's shell — the sandbox is unmeasured")
    elif res["KEYVARS"] != "0":
        bad.append("an API credential is readable from the agent's shell (KEYVARS=%s)" % res["KEYVARS"])
    for b in bad:
        print("SANDBOX PROBE FAIL: " + b)
    print("SANDBOX PROBE %s — egress %s, DNS %s" % ("FAIL" if bad else "PASS", res["EGRESS"], res["DNS"]))
    return 1 if bad else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agent_evals", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["dry-run", "preflight", "sandbox-probe", "run"])
    p.add_argument("--sota-root", type=Path, required=True)
    p.add_argument("--cases", type=Path, default=HERE / "cases")
    p.add_argument("--only", nargs="*", help="case ids")
    p.add_argument("--arms", default="bare,library")
    p.add_argument("--model", help="provider model id, e.g. anthropic/claude-sonnet-5.5 on OpenRouter")
    p.add_argument("--provider", choices=["anthropic", "openrouter", "local"], default="anthropic")
    p.add_argument("--samples", type=int, default=1)
    p.add_argument("--max-turns", type=int, default=40)
    p.add_argument("--max-budget-usd", type=float, default=1.00, help="per run")
    p.add_argument("--total-budget-usd", type=float, default=10.00, help="whole invocation")
    p.add_argument("--extra-body", help="--provider local: JSON object merged into every model request, e.g. "
                   "'{\"chat_template_kwargs\": {\"enable_thinking\": false}}'; recorded in each row")
    p.add_argument("--timeout", type=int, default=900, help="per run, seconds")
    p.add_argument("--concurrency", type=int, default=4, help="runs in flight at once")
    # 3.75 = v4's re-run rule ($15 at concurrency 4), set after the failure: $1.25/session failed
    # (6 of 10 jobs, 402) and $3.75/session succeeded (6 of 6). One observation each side -- a
    # threshold that worked, NOT a measured reservation. Lower it only with a run that shows it.
    p.add_argument("--headroom-per-session-usd", type=float, default=3.75,
                   help="OpenRouter credit required per concurrent session for in-flight holds")
    p.add_argument("--out", default="results/%s" % time.strftime("%Y-%m-%d"))
    p.add_argument("--expect-root-digest", default=None,
                   help="refuse to run unless --sota-root's root_digest() equals this (v16)")
    p.add_argument("--unsafe-local-scoring", action="store_true",
                   help="run hidden tests on this host when no container runtime exists")
    a = p.parse_args(argv)
    a.sota_root = a.sota_root.expanduser().resolve()
    if a.command == "dry-run":
        return cmd_dry_run(a)
    if a.command == "sandbox-probe":
        if not a.model:
            raise SystemExit("--model is required")
        return cmd_sandbox_probe(a)
    return cmd_run(a, preflight=(a.command == "preflight"))
