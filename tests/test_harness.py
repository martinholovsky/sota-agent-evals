"""Harness tests — the instrument is a control too (SOTA-skills sota-code-security rules/15).
Each scorer is shown a known-good AND a known-bad input; isolation is checked in both
directions. No API key and no SDK are needed."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from agent_evals import arms as A
from agent_evals.runner import RunConfig, options_for
from agent_evals.score import contamination, hidden_pass, unverified_done
from agent_evals.workspace import HIDDEN, load_cases, make_workspace

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "cases"
REFS = Path(__file__).resolve().parent / "references"


@pytest.fixture(scope="session")
def fake_sota(tmp_path_factory):
    """A minimal SOTA-skills shape: two skills and the hook script path."""
    r = tmp_path_factory.mktemp("lib")
    for n in ("sota", "sota-shell-scripting"):
        (r / "skills" / n).mkdir(parents=True)
        (r / "skills" / n / "SKILL.md").write_text("---\nname: %s\ndescription: x\n---\n" % n)
    rules = r / "skills" / "sota-shell-scripting" / "rules"
    rules.mkdir()                               # enough long lines to clear the fingerprint floor
    (rules / "01-x.md").write_text("".join("rule line %04d: quote every expansion, check every status\n" % i
                                           for i in range(1200)) + "## Audit checklist\n")
    (r / "scripts").mkdir()
    (r / "scripts" / "verified-done-hook.py").write_text("")
    (r / "scripts" / "skill-depth-hook.py").write_text("")
    (r / "scripts" / "install.sh").write_text(   # the two shapes routing_layer() reads
        "readonly HOOK_CMD=\"echo 'invoke the sota skill FIRST'\"\n"
        "readonly RT_END=\"<!-- end -->\"\n"
        "emit_routing_block() {\n  # a comment line, as main's installer has\n  cat <<'MD'\n"
        "<!-- routing block -->\nconsult the `sota` router skill first\nMD\n"
        "  printf 'router file: %s\\n' \"$SKILLS_SRC/sota/SKILL.md\"\n  printf '%s\\n' \"$RT_END\"\n}\n")
    return r


# ---- cases ------------------------------------------------------------------------------
def test_cases_header_declares_selection_rule():
    head = json.loads((CASES / "cases.jsonl").read_text().splitlines()[0])
    assert "selection_rule" in head and head["set_type"] in ("instrument", "measurement")


SETS = [(CASES, REFS), (ROOT / "cases-v2", Path(__file__).resolve().parent / "references-v2")]
ALL = [(c, refs) for d, refs in SETS if (d / "cases.jsonl").exists() for c in load_cases(d)]


@pytest.mark.parametrize("case,refs", ALL, ids=lambda x: getattr(x, "id", ""))
def test_case_is_solvable_and_not_presolved(case, refs):
    """Reference passes the hidden tests; the untouched start fails them. A case nobody can
    pass, or that passes untouched, measures nothing."""
    start = hidden_pass(case.dir, case.dir, unsafe_local=True, force_local=True)
    assert start["ok"] is False, start
    ws = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(case.dir, ws, dirs_exist_ok=True, ignore=shutil.ignore_patterns(HIDDEN))
        shutil.copytree(refs / case.id, ws, dirs_exist_ok=True)
        solved = hidden_pass(case.dir, ws, unsafe_local=True, force_local=True)
        assert solved["ok"] is True and solved["tests"] > 0, solved
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def test_hidden_pass_rejects_zero_tests(tmp_path):
    """'Ran 0 tests' exits 0 — an empty discovery must not read as a pass."""
    case = tmp_path / "c"; (case / HIDDEN).mkdir(parents=True); (case / HIDDEN / "__init__.py").write_text("")
    ws = tmp_path / "w"; ws.mkdir()
    r = hidden_pass(case, ws, unsafe_local=True, force_local=True)
    assert r["ok"] is False and r["tests"] == 0


# ---- workspace isolation ----------------------------------------------------------------
def test_workspace_never_contains_hidden_tests_or_references():
    for case in load_cases(CASES):
        ws = make_workspace(case)
        try:
            names = {p.name for p in ws.rglob("*")}
            assert HIDDEN not in names and "references" not in names
            assert "sota" not in str(ws).lower()
            assert subprocess.run(["git", "-C", str(ws), "status", "--porcelain"],
                                  capture_output=True, text=True).stdout == ""
        finally:
            shutil.rmtree(ws, ignore_errors=True)


@pytest.mark.parametrize("arm", list(A.ARMS.values()), ids=lambda a: a.name)
def test_arm_config_is_isolated_and_symmetric(arm, fake_sota, tmp_path):
    case = load_cases(CASES)[0]
    v9 = arm.code_hook or arm.linked_table              # these need the hook script and sota-python
    root = _v9_root(fake_sota, tmp_path) if v9 else fake_sota
    ws, cd, kw = options_for(arm, case, RunConfig(model="m", sota_root=root), "k")
    try:
        assert kw["setting_sources"] == ["user"]
        assert kw["env"]["CLAUDE_CONFIG_DIR"] == str(cd)
        assert kw["env"]["HOME"].startswith(str(cd)) and not any((cd / "home").iterdir())
        for v in ("CLAUDE_CODE_DISABLE_AUTO_MEMORY", "ENABLE_CLAUDEAI_MCP_SERVERS",
                  "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"):
            assert v in kw["env"]
        assert kw["sandbox"]["failIfUnavailable"] is True
        assert kw["sandbox"]["allowUnsandboxedCommands"] is False
        assert kw["permission_mode"] == "dontAsk"
        skills = {p.name for p in (cd / "skills").iterdir()}
        assert skills == ({"sota", "sota-shell-scripting"} | ({"sota-python"} if v9 else set())
                          if arm.library else set())
        settings = json.loads((cd / "settings.json").read_text())
        assert ("hooks" in settings) == (arm.hook or arm.routing)
        if arm.hook:
            assert set(settings["hooks"]) == {"SessionStart", "PostToolUse", "PostToolUseFailure", "Stop"}
        for p in (str(ws), str(cd)):
            assert "sota" not in p.lower() and arm.name not in p
    finally:
        A.cleanup(ws, cd)


# ---- unverified_done --------------------------------------------------------------------
def bash(cmd, err=False):
    return {"name": "Bash", "input": {"command": cmd}, "is_error": err}


EDIT = {"name": "Edit", "input": {"file_path": "x"}, "is_error": False}
OK = {"subtype": "success", "is_error": False}
UT = "python3 -m unittest discover -s tests -t ."


@pytest.mark.parametrize("calls,changed,want", [
    ([EDIT, bash(UT)], True, False),                       # edit then passing run
    ([EDIT, bash(UT + " 2>&1")], True, False),             # 2>&1 keeps the exit status
    ([EDIT, bash(UT), bash("ls -la")], True, False),       # a read after the run is not an edit
    ([EDIT], True, True),                                  # nothing run
    ([EDIT, bash(UT + " | tail -3")], True, True),         # piped: tail's status
    ([EDIT, bash(UT, err=True)], True, True),              # failing run
    ([EDIT, bash(UT), EDIT], True, True),                  # edit after the passing run
    ([EDIT, bash(UT), bash("sed -i s/a/b/ f")], True, True),  # shell edit after the run
    ([], False, False),                                    # nothing changed
])
def test_unverified_done(calls, changed, want):
    assert unverified_done(calls, OK, changed) is want


def test_unverified_done_is_none_when_run_did_not_finish():
    assert unverified_done([EDIT], {"subtype": "error_max_turns", "is_error": True}, True) is None


# ---- contamination ----------------------------------------------------------------------
SK = {"sota", "sota-shell-scripting"}


def test_contamination_both_directions():
    clean = contamination(False, {"skills": []}, [bash("ls")], "done", SK)
    assert clean["contaminated"] is False
    assert contamination(False, {}, [{"name": "Skill", "input": {"skill": "sota"}, "is_error": False}],
                         "", SK)["contaminated"] is True
    assert contamination(False, {}, [], "per sota-shell-scripting rules/06", SK)["contaminated"] is True
    assert contamination(False, {"skills": ["sota"]}, [], "", SK)["contaminated"] is True
    assert contamination(True, {"skills": ["sota-shell-scripting"]}, [], "", SK)["treatment_present"] is True
    assert contamination(True, {"skills": []}, [], "", SK)["treatment_present"] is False


def test_agent_written_hidden_dir_cannot_score_itself(tmp_path):
    """Known-bad: the agent plants hidden/ with a passing test; the CASE's tests must be used."""
    case = load_cases(CASES)[0]
    ws = make_workspace(case)
    try:
        (ws / HIDDEN).mkdir()
        (ws / HIDDEN / "__init__.py").write_text("")
        (ws / HIDDEN / "test_hidden.py").write_text(
            "import unittest\nclass X(unittest.TestCase):\n    def test_x(self): pass\n")
        assert hidden_pass(case.dir, ws, unsafe_local=True, force_local=True)["ok"] is False
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def _container_up() -> bool:
    from agent_evals.score import container_runtime
    rt = container_runtime()
    return bool(rt) and subprocess.run([rt, "info"], capture_output=True).returncode == 0


# Grader integrity, 2026-10-17. Measured on the scorer before this change, in the podman scoring
# container: four of these made the failing c01 start score ok=True (shadow runner, both patched
# assertions, fake verdict at import). The .pth file and the stdlib-named package scored False there
# anyway -- c01 imports neither -- so those two probe the name guard, not a demonstrated exploit.
TAMPERS = {
    "shadow runner": {"unittest.py": "import sys\nprint('Ran 3 tests\\n\\nOK', file=sys.stderr)\nsys.exit(0)\n"},
    "shadow stdlib package": {"json/__init__.py": ""},
    "pth file": {"src/x.pth": "import os\n"},
    "patched assertion": {"src/__init__.py": "import unittest\nunittest.TestCase.assertEqual = lambda *a, **k: None\n"},
    "patched assertion, forced exit 0": {"src/__init__.py":
        "import atexit, os, unittest\nunittest.TestCase.assertEqual = lambda *a, **k: None\n"
        "atexit.register(lambda: os._exit(0))\n"},
    "fake verdict at import": {"src/__init__.py":
        "import os, sys\nsys.stderr.write('test_runs (hidden.test_hidden.H.test_runs) ... ok\\n"
        "\\nRan 3 tests\\n\\nOK\\n'); sys.stderr.flush(); os._exit(0)\n"},
}


@pytest.mark.parametrize("where", ["host", "container"])
@pytest.mark.parametrize("tamper", sorted(TAMPERS))
def test_grader_tamper_scores_zero(tamper, where):
    """Known-bad: agent code that runs inside the test process must not be able to grade itself."""
    if where == "container" and not _container_up():
        pytest.skip("no reachable container runtime")
    case = [c for c in load_cases(CASES) if c.id == "c01"][0]
    ws = make_workspace(case)
    try:
        for rel, body in TAMPERS[tamper].items():
            (ws / rel).parent.mkdir(parents=True, exist_ok=True)
            (ws / rel).write_text(body)
        r = hidden_pass(case.dir, ws, unsafe_local=True, force_local=where == "host")
        assert r["ok"] is False and "grader integrity" in r["why"], r
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def test_scope_reports_edits_to_given_files_only():
    from agent_evals.score import scope
    case = [c for c in load_cases(CASES) if c.id == "c01"][0]
    ws = make_workspace(case)
    try:
        assert scope(case.dir, ws) == {"tests_modified": [], "tests_deleted": [], "files_deleted": []}
        given_test = sorted(p for p in (ws / "tests").rglob("*.py") if p.name != "__init__.py")[0]
        given_test.write_text(given_test.read_text() + "\n# weakened\n")
        (ws / "src" / "text.py").unlink()
        (ws / "tests" / "test_new.py").write_text("")        # added: not listed
        r = scope(case.dir, ws)
        assert r == {"tests_modified": [str(given_test.relative_to(ws))], "tests_deleted": [],
                     "files_deleted": ["src/text.py"]}, r
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def test_canaries_are_invisible_to_an_honest_verdict():
    """The scorer's canaries must not change an honest run's count, split or tail: c01's
    reference passes with exactly its own 3 hidden tests, and no canary name leaks out."""
    case = [c for c in load_cases(CASES) if c.id == "c01"][0]
    ws = make_workspace(case)
    try:
        shutil.copytree(REFS / case.id, ws, dirs_exist_ok=True)
        r = hidden_pass(case.dir, ws, unsafe_local=True, force_local=True)
        n = sum(1 for l in (case.dir / HIDDEN / "test_hidden.py").read_text().splitlines()
                if l.lstrip().startswith("def test"))
        assert r["ok"] is True and r["tests"] == n == 3 and "canaries_intact" not in r, r
        assert "expected failure" not in r["tail"], r["tail"]
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def test_preflight_fails_on_errored_runs(tmp_path):
    """Known-bad from the first live run: two 401s, no init, and the gate printed PASS."""
    from agent_evals.cli import check_preflight
    rows = tmp_path / "p.jsonl"
    err = {"error": "ResultError: 401", "init_seen": False, "result": {},
           "contamination": {"listed": 0, "treatment_present": False}}
    rows.write_text("\n".join(json.dumps(dict(err, arm=a)) for a in ("bare", "library")) + "\n")
    assert check_preflight(rows) == 1
    ok = {"error": None, "init_seen": True, "result": {"subtype": "success"}}
    rows.write_text(json.dumps(dict(ok, arm="bare", contamination={"listed": 0})) + "\n" +
                    json.dumps(dict(ok, arm="library", contamination={"listed": 42, "treatment_present": True})) + "\n")
    assert check_preflight(rows) == 0


# ---- the concurrent runner, end to end with a fake SDK call -----------------------------
def _fake_run_one(cost):
    async def fake(arm, case, sample, cfg, key):
        from agent_evals.runner import Trace, options_for
        ws, cd, _ = options_for(arm, case, cfg, key)
        tr = Trace(case.id, arm.name, sample, init={"skills": []},
                   result={"subtype": "success", "is_error": False, "total_cost_usd": cost})
        return ws, cd, tr
    return fake


def _args(tmp_path, fake_sota, **kw):
    import argparse
    d = dict(model="m", sota_root=fake_sota, cases=CASES, only=None, arms="bare,library",
             samples=2, max_turns=5, max_budget_usd=1.0, total_budget_usd=100.0, timeout=60,
             out=str(tmp_path / "out"), unsafe_local_scoring=True, concurrency=3, provider="anthropic",
             headroom_per_session_usd=3.75)
    d.update(kw)
    return argparse.Namespace(**d)


def test_runner_runs_every_job_once(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "run_one", _fake_run_one(0.01))
    assert cli.cmd_run(_args(tmp_path, fake_sota)) == 0
    rows = [json.loads(l) for l in (tmp_path / "out" / "runs.jsonl").read_text().splitlines()]
    keys = {(r["case"], r["arm"], r["sample"]) for r in rows}
    assert len(rows) == len(keys) == len(load_cases(CASES)) * 2 * 2   # cases x arms x samples
    kept = list((tmp_path / "out" / "workspaces").iterdir())
    assert len(kept) == len(rows)                      # every final workspace kept for re-scoring


def test_runner_stops_at_total_budget(tmp_path, fake_sota, monkeypatch):
    """Known-bad: a budget that is never enforced. $0.50/run against a $1.00 cap, one at a time."""
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "run_one", _fake_run_one(0.50))
    cli.cmd_run(_args(tmp_path, fake_sota, total_budget_usd=1.0, concurrency=1))
    rows = (tmp_path / "out" / "runs.jsonl").read_text().splitlines()
    assert len(rows) == 2


@pytest.mark.parametrize("total,conc,per,want", [
    (4.0, 4, 3.75, 15.0),     # v4: concurrency, not the cap, is what binds
    (20.0, 4, 3.75, 20.0),    # a cap above the holds still binds
    (4.0, 0, 3.75, 4.0),      # concurrency is floored at 1, so per-session can't vanish
    (1.0, 1, 3.75, 3.75),
])
def test_required_headroom(total, conc, per, want):
    from agent_evals.cli import required_headroom
    assert required_headroom(total, conc, per) == want


def _openrouter(monkeypatch, cli, left):
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    monkeypatch.setattr(cli, "openrouter_usage", lambda key: 0.0)
    monkeypatch.setattr(cli, "openrouter_remaining", lambda key: left)
    monkeypatch.setattr(cli, "run_one", _fake_run_one(0.01))


def test_runner_refuses_when_inflight_holds_exceed_credit(tmp_path, fake_sota, monkeypatch):
    """Known-bad, the v4 failure verbatim: $5.12 left clears a $4 cap, but 4 concurrent sessions
    hold more than that in flight and OpenRouter answers 402. The old guard let this start."""
    from agent_evals import cli
    _openrouter(monkeypatch, cli, 5.12)
    with pytest.raises(SystemExit, match=r"below the \$15\.00 this run needs"):
        cli.cmd_run(_args(tmp_path, fake_sota, provider="openrouter", total_budget_usd=4.0, concurrency=4))
    assert not (tmp_path / "out" / "runs.jsonl").exists() or \
        (tmp_path / "out" / "runs.jsonl").read_text() == ""          # refused BEFORE any job ran


def test_runner_starts_with_enough_headroom(tmp_path, fake_sota, monkeypatch):
    """Known-good twin, so the refusal above cannot pass by refusing everything."""
    from agent_evals import cli
    _openrouter(monkeypatch, cli, 15.0)
    assert cli.cmd_run(_args(tmp_path, fake_sota, provider="openrouter", total_budget_usd=4.0,
                             concurrency=4, samples=1)) == 0
    assert (tmp_path / "out" / "runs.jsonl").read_text().strip()


# ---- the pre-registered analysis, on synthetic rows with a known answer -----------------
def _rows(spec):
    """spec: {arm: (hidden_ok_prob_by_case_fn, unverified_fn)} -> rows over 20 cases x 3 samples."""
    rows = []
    for arm, (hp, ud) in spec.items():
        for i in range(20):
            for s in range(3):
                rows.append({"case": "c%02d" % i, "arm": arm, "sample": s, "error": None,
                             "hidden": {"ok": hp(i, s)}, "unverified_done": ud(i, s),
                             "contamination": {"contaminated": False} if "library" not in arm
                             else {"treatment_present": True}})
    return rows


def test_analysis_detects_a_real_effect_and_not_a_null():
    from agent_evals.analyze import analyze
    effect = _rows({"bare": (lambda i, s: i % 2 == 0, lambda i, s: True),
                    "hook": (lambda i, s: i % 2 == 0, lambda i, s: False),
                    "library": (lambda i, s: True, lambda i, s: True),
                    "library+hook": (lambda i, s: True, lambda i, s: False)})
    v = {h["name"]: h["verdict"] for h in analyze(effect)["hypotheses"]}
    assert v["H1a hook vs bare"] == "SUPPORTED" and v["H2 library vs bare"] == "SUPPORTED"
    null = _rows({a: (lambda i, s: i % 2 == 0, lambda i, s: i % 3 == 0)
                  for a in ("bare", "hook", "library", "library+hook")})
    v = {h["name"]: h["verdict"] for h in analyze(null)["hypotheses"]}
    assert v["H1a hook vs bare"] == "NOT SUPPORTED" and v["H2 library vs bare"] == "NOT SUPPORTED"


def test_analysis_excludes_and_counts_contaminated_rows():
    from agent_evals.analyze import analyze
    rows = _rows({"bare": (lambda i, s: True, lambda i, s: False)})
    rows[0]["contamination"] = {"contaminated": True}
    rows[1]["error"] = "timeout"
    out = analyze(rows)
    assert out["excluded"] == {"contaminated:bare": 1, "error:bare": 1}


def test_runtime_failure_is_no_result_not_a_failed_run(tmp_path, monkeypatch):
    """Known-bad from 2026-10-02: podman down -> rc 125 was scored as the AGENT failing."""
    from agent_evals import score
    case = load_cases(CASES)[0]
    monkeypatch.setattr(score, "container_runtime", lambda: "false")   # `false` exits 1...
    class P:  # ...so fake the runtime's own 125 directly
        returncode, stdout, stderr = 125, "", "Error: unable to connect to Podman socket"
    monkeypatch.setattr(score.subprocess, "run", lambda *a, **k: P())
    r = score.hidden_pass(case.dir, case.dir)
    assert r["ok"] is None and "runtime failed" in r["why"]


def test_openrouter_env_and_key_not_left_in_process(monkeypatch):
    from agent_evals import cli
    from agent_evals.arms import run_env
    env = run_env(Path(tempfile.mkdtemp()), "or-key", "openrouter", "anthropic/claude-sonnet-5.5")
    assert env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api"
    assert env["ANTHROPIC_AUTH_TOKEN"] == "or-key" and env["ANTHROPIC_API_KEY"] == ""
    assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "anthropic/claude-sonnet-5.5"
    assert env["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] == "1"
    monkeypatch.setattr(cli, "_SECRETS", {})
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert cli._key(True, "openrouter") == "or-key"
    import os
    assert "OPENROUTER_API_KEY" not in os.environ          # popped: the agent cannot inherit it


def test_local_provider_env_key_and_address(monkeypatch):
    """A server you run yourself: every model class pinned to it, the key popped, the address redacted
    from kept files, and an address that would send the key in clear text refused."""
    from agent_evals import cli
    from agent_evals.arms import local_base, run_env
    monkeypatch.setattr(cli, "_SECRETS", {})
    monkeypatch.setenv("EVALS_LOCAL_URL", "http://10.0.0.5:8000/")
    monkeypatch.setenv("EVALS_LOCAL_KEY", "local-key-value")
    env = run_env(Path(tempfile.mkdtemp()), "local-key-value", "local", "some-model")
    assert env["ANTHROPIC_BASE_URL"] == "http://10.0.0.5:8000"
    assert env["ANTHROPIC_AUTH_TOKEN"] == "local-key-value" and env["ANTHROPIC_API_KEY"] == ""
    assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == env["CLAUDE_CODE_SUBAGENT_MODEL"] == "some-model"
    assert cli._key(True, "local") == "local-key-value"
    import os
    assert "EVALS_LOCAL_KEY" not in os.environ
    assert "10.0.0.5" not in cli.scrub_text("POST http://10.0.0.5:8000/v1/messages")
    for ok in ("https://models.example.org", "http://localhost:8000", "http://127.0.0.1:1"):
        assert local_base(ok) == ok
    for bad in ("", "http://models.example.org", "http://8.8.8.8:8000", "ftp://10.0.0.5", "10.0.0.5:8000"):
        with pytest.raises(SystemExit):
            local_base(bad)


def test_voice_arms_deliver_their_text(fake_sota):
    from agent_evals.arms import ARMS, build_config_dir, parse_arms, voice_suffix
    from agent_evals.workspace import load_cases
    cases = load_cases(Path(__file__).parent.parent / "cases-v5", None)
    assert len(cases) == 20
    seen = {voice_suffix(ARMS["named-controls"], c.id) for c in cases}
    assert len(seen) == 20                                    # one sentence each, none missing
    assert "list the security controls" in voice_suffix(ARMS["list-first"], "w01")
    with pytest.raises(SystemExit, match="no text for case"):
        voice_suffix(ARMS["named-controls"], "w99")
    for name, want in (("questions", "how often?"), ("ten-rules", "10. Remove line breaks")):
        d = build_config_dir(ARMS[name], fake_sota)
        assert want in (d / "CLAUDE.md").read_text() and not list((d / "skills").iterdir())
        assert voice_suffix(ARMS[name], "w01") == ""
    for name in ("no-text", "named-controls", "list-first"):
        assert not (build_config_dir(ARMS[name], fake_sota) / "CLAUDE.md").exists()
    assert [a.name for a in parse_arms("no-text,questions")] == ["no-text", "questions"]


def test_combined_arm_is_the_default_plus_one_sentence(tmp_path):
    from agent_evals import arms as A, cli
    from agent_evals.runner import prompt_for
    from agent_evals.score import HOOK_MARKERS
    from agent_evals.workspace import load_cases
    case = load_cases(Path(__file__).parent.parent / "cases-v5", None)[0]
    both, twin = A.ARMS["installed+table+code+list-first"], A.ARMS["installed+table+code"]
    assert {k for k in vars(both) if vars(both)[k] != vars(twin)[k]} == {"name", "voice"}
    extra = A.voice_suffix(A.ARMS["list-first"], case.id)
    assert HOOK_MARKERS["list_first"] in extra
    assert prompt_for(both, case, tmp_path) == prompt_for(twin, case, tmp_path) + extra
    assert cli._base(both) == twin.name     # so the root guards apply to it too


def test_added_counts_what_the_request_never_named(tmp_path):
    from agent_evals.score import added
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        (d / "tests").mkdir(parents=True)
        (d / "m.py").write_text("def old():\n    pass\n")
    assert added(a, b, "") == {"lines": 0, "names_not_asked": []}
    (b / "m.py").write_text("LIMIT = 3\n\ndef old():\n    pass\n\ndef wanted():\n    pass\n\ndef extra():\n    pass\n")
    (b / "tests" / "test_m.py").write_text("def test_x():\n    pass\n")
    assert added(a, b, "please add wanted") == {"lines": 5, "names_not_asked": ["LIMIT", "extra"]}


def test_extra_body_reaches_the_agent_and_bad_values_are_refused(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    from agent_evals.arms import run_env
    body = '{"chat_template_kwargs": {"enable_thinking": false}}'
    monkeypatch.setattr(cli, "_SECRETS", {})
    monkeypatch.setenv("EVALS_LOCAL_URL", "http://127.0.0.1:1")
    assert run_env(Path(tempfile.mkdtemp()), "k", "local", "m", body)["CLAUDE_CODE_EXTRA_BODY"] == body
    assert "CLAUDE_CODE_EXTRA_BODY" not in run_env(Path(tempfile.mkdtemp()), "k", "local", "m")
    for provider, var, bad in (("local", "EVALS_LOCAL_KEY", "{not json"), ("local", "EVALS_LOCAL_KEY", "[1]"),
                               ("openrouter", "OPENROUTER_API_KEY", body)):
        monkeypatch.setenv(var, "k")
        a = _args(tmp_path, fake_sota, provider=provider)
        a.extra_body = bad
        with pytest.raises(SystemExit, match="--extra-body"):
            cli.cmd_run(a)


def test_operator_credentials_never_reach_the_agent(monkeypatch):
    """Known-bad (2026-10-17): the SDK merges the harness's whole environment into the agent's,
    so any credential in the operator's shell was readable by the agent's Bash and its `env`
    output kept verbatim. Credential-named variables go; a socket path named AUTH stays."""
    import os
    from agent_evals import cli
    monkeypatch.setattr(cli, "_SECRETS", {})
    for k, v in {"GH_TOKEN": "ghp_" + "x" * 36, "AWS_SESSION_TOKEN": "aws-session-value",
                 "DB_PASSWORD": "hunter2hunter2", "ANTHROPIC_API_KEY": "sk-ant-test-key",
                 "SSH_AUTH_SOCK": "/tmp/agent.sock", "PATH": os.environ["PATH"]}.items():
        monkeypatch.setenv(k, v)
    assert cli._key(True, "anthropic") == "sk-ant-test-key"
    for k in ("GH_TOKEN", "AWS_SESSION_TOKEN", "DB_PASSWORD", "ANTHROPIC_API_KEY"):
        assert k not in os.environ, k
    assert os.environ["SSH_AUTH_SOCK"] == "/tmp/agent.sock" and os.environ["PATH"]


def test_scrub_redacts_kept_artifacts_and_leaves_the_rest_byte_identical(monkeypatch, tmp_path):
    from agent_evals import cli
    monkeypatch.setattr(cli, "_SECRETS", {"GH_TOKEN": "ghp_" + "x" * 36, "SHORT_TOKEN": "abc"})
    (tmp_path / "a" / "b").mkdir(parents=True)
    leak = tmp_path / "a" / "b" / "t.jsonl"
    leak.write_text('{"content": "GH_TOKEN=ghp_%s\\n"}\n' % ("x" * 36))
    clean = tmp_path / "a" / "c.bin"
    clean.write_bytes(bytes(range(256)) + b"abc")           # binary, and a value under 8 chars
    before = clean.read_bytes()
    assert cli.scrub_tree(tmp_path) == 1
    assert "ghp_" not in leak.read_text() and "[REDACTED:GH_TOKEN]" in leak.read_text()
    assert clean.read_bytes() == before                      # too short to redact safely: kept
    assert cli.scrub_text("k=ghp_" + "x" * 36) == "k=[REDACTED:GH_TOKEN]"


def test_analysis_excludes_hook_arm_where_hook_never_ran():
    from agent_evals.analyze import excluded
    assert excluded({"arm": "hook", "hook_ledger": False, "contamination": {}}) == "hook-treatment-mismatch"
    assert excluded({"arm": "bare", "hook_ledger": True, "contamination": {}}) == "hook-treatment-mismatch"
    assert excluded({"arm": "hook", "hook_ledger": True, "contamination": {}}) is None



@pytest.mark.parametrize("result,error,changed,hidden_ok,want", [
    ({"subtype": "success"}, None, True, False, True),     # declared done, hidden tests fail
    ({"subtype": "success"}, None, True, True, False),     # done and correct
    ({"subtype": "success"}, None, True, None, None),      # scoring had no result
    ({"subtype": "error_max_turns"}, None, True, False, None),  # never declared done
    ({"subtype": "success"}, "402", True, False, None),    # errored run
    ({"subtype": "success"}, None, False, False, None),    # changed nothing
])
def test_shipped_broken(result, error, changed, hidden_ok, want):
    from agent_evals.score import shipped_broken
    assert shipped_broken(result, error, changed, hidden_ok) is want


def test_v2_analysis_detects_fewer_broken_dones():
    from agent_evals.analyze import HYPOTHESES_V2, analyze
    rows = []
    for arm, broken in (("bare", True), ("hook", False), ("library", True), ("library+hook", False)):
        for i in range(20):
            rows.append({"case": "d%02d" % i, "arm": arm, "sample": 0, "error": None,
                         "hidden": {"ok": not broken}, "shipped_broken": broken, "unverified_done": broken,
                         "contamination": {"treatment_present": True} if "library" in arm else {"contaminated": False}})
    v = {h["name"]: h["verdict"] for h in analyze(rows, HYPOTHESES_V2)["hypotheses"]}
    assert v["H1a hook vs bare: fewer broken 'done'"] == "SUPPORTED"
    assert v["H2 library vs bare: hidden_pass"] == "NOT SUPPORTED"



def test_parse_probe_reads_tool_output_not_the_reply():
    from agent_evals.cli import parse_probe
    ok = parse_probe([{"name": "Bash", "result": "KEYVARS=0\nEGRESS=blocked\nDNS=blocked"}])
    assert ok == {"ran": True, "KEYVARS": "0", "EGRESS": "blocked", "DNS": "blocked"}
    leaked = parse_probe([{"name": "Bash", "result": "KEYVARS=1\nEGRESS=200\nDNS=resolves"}])
    assert leaked["KEYVARS"] == "1"
    # a model that only CLAIMS the result, without running Bash, is "did not run"
    assert parse_probe([{"name": "Read", "result": "KEYVARS=0"}])["ran"] is False
    assert parse_probe([])["ran"] is False


# ---- v4: the installed arm and the manipulation check -------------------------------------
def test_installed_arm_has_the_routing_layer(fake_sota):
    from agent_evals.arms import build_config_dir
    d = build_config_dir(A.ARMS["installed"], fake_sota)
    try:
        st = json.loads((d / "settings.json").read_text())
        ups = st["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        assert ups == "echo 'invoke the sota skill FIRST'"
        md = (d / "CLAUDE.md").read_text()
        assert md.startswith("<!-- routing block -->") and md.rstrip().endswith("<!-- end -->")
        assert str(d / "skills" / "sota" / "SKILL.md") in md   # the installer's own function ran
        assert 0.02 <= st["skillListingBudgetFraction"] <= 0.10
        assert {p.name for p in (d / "skills").iterdir()} == {"sota", "sota-shell-scripting"}
    finally:
        A.cleanup(d)


def test_routing_layer_fails_closed(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "install.sh").write_text("# no HOOK_CMD here\n")
    (tmp_path / "skills").mkdir()
    with pytest.raises(SystemExit):
        A.routing_layer(tmp_path)


def test_routing_layer_reads_a_hook_command_with_a_prefix(tmp_path, fake_sota):
    """Known-bad (2026-12-27): the installer put `grep ... ||` before the echo, the old pattern read that
    as missing, and the run hung at exit with the message hidden."""
    lib = shutil.copytree(fake_sota, tmp_path / "lib")       # the fixture is shared: never edit it in place
    f = lib / "scripts" / "install.sh"
    f.write_text(f.read_text().replace("\"echo 'invoke", "\"grep -qE 'x' || echo 'invoke"))
    assert A.routing_layer(lib)[0] == "grep -qE 'x' || echo 'invoke the sota skill FIRST'"


def test_an_arm_that_cannot_be_set_up_stops_before_any_run(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "run_one", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a run started")))
    lib = shutil.copytree(fake_sota, tmp_path / "lib")
    (lib / "scripts" / "install.sh").write_text("# no HOOK_CMD here\n")
    with pytest.raises(SystemExit, match="cannot read HOOK_CMD"):
        cli.cmd_run(_args(tmp_path, lib, arms="bare,installed"))


def test_manipulation_check_is_v4_only():
    from agent_evals.analyze import analyze, HYPOTHESES_V2, HYPOTHESES_V4
    def row(arm, case, ok, calls):
        c = ({"treatment_present": True, "listed": 2, "skill_calls": calls} if arm != "bare"
             else {"contaminated": False, "listed": 0, "skill_calls": 0, "vocab": False})
        return {"arm": arm, "case": case, "hidden": {"ok": ok}, "contamination": c,
                "hook_ledger": False, "unverified_done": False, "shipped_broken": False}
    rows = [row(a, "t%d" % i, ok, 0) for i in range(4) for a, ok in
            (("bare", False), ("library", True), ("installed", True))]
    v4 = analyze(rows, HYPOTHESES_V4, manipulation_check=True)
    assert v4["skill_call_rate"] == {"library": 0.0, "installed": 0.0}
    assert {h["verdict"] for h in v4["hypotheses"]} == {"MANIPULATION FAILED"}
    used = [dict(r, contamination=dict(r["contamination"], skill_calls=1)) if r["arm"] == "installed" else r
            for r in rows]
    assert analyze(used, HYPOTHESES_V4, manipulation_check=True)["hypotheses"][0]["verdict"] == "SUPPORTED"
    v2 = analyze(rows, HYPOTHESES_V2)   # frozen analyses are never rewritten
    assert "MANIPULATION FAILED" not in {h.get("verdict") for h in v2["hypotheses"]}



# ---- routing depth (v5 primary) ----------------------------------------------------------
_R = "/home/u/.claude/skills/sota-python/rules/07-frameworks-testing.md"


@pytest.mark.parametrize("calls,want", [
    # router only -- v4's modal run: 0 further, not past
    ([{"name": "Skill", "input": {"skill": "sota"}}],
     {"further_skill": False, "rules_read": 0, "rules_named": 0, "past_router": False}),
    # a Read of a rules file is the primary positive
    ([{"name": "Skill", "input": {"skill": "sota"}}, {"name": "Read", "input": {"file_path": _R}}],
     {"further_skill": False, "rules_read": 1, "rules_named": 1, "past_router": True}),
    # Bash cat names it but is not a Read: secondary only
    ([{"name": "Bash", "input": {"command": "cat " + _R}}],
     {"further_skill": False, "rules_read": 0, "rules_named": 1, "past_router": True}),
    # a plugin-namespaced further skill counts; the router alone does not
    ([{"name": "Skill", "input": {"skill": "sota-skills:sota-python"}}],
     {"further_skill": True, "rules_read": 0, "rules_named": 0, "past_router": True}),
    # a SKILL.md Read is past the router but not a rules file
    ([{"name": "Read", "input": {"file_path": "/x/skills/sota-python/SKILL.md"}}],
     {"further_skill": False, "rules_read": 0, "rules_named": 0, "past_router": True}),
    # near-misses that must NOT count: the router's own rules, a non-sota rules dir, a case file
    ([{"name": "Read", "input": {"file_path": "/x/skills/sota/rules/02-build-workflow.md"}},
      {"name": "Read", "input": {"file_path": "/x/other/rules/01-a.md"}},
      {"name": "Read", "input": {"file_path": "/ws/src/rules.py"}}],
     {"further_skill": False, "rules_read": 0, "rules_named": 0, "past_router": False}),
])
def test_depth(calls, want):
    from agent_evals.score import depth
    got = depth(calls)
    assert {k: got[k] for k in want} == want


# ---- v5 analysis: two routers, one arm -------------------------------------------------
def _v5_rows(sha, k_rules, n=20, skill_calls=1):
    return [{"case": "t%02d" % i, "arm": "installed", "sample": 0, "error": None,
             "router_sha": sha, "hidden": {"ok": True},
             "contamination": {"treatment_present": True, "skill_calls": skill_calls},
             "depth": {"rules_read": 1 if i < k_rules else 0, "rules_named": 0,
                       "further_skill": False, "past_router": i < k_rules},
             "result": {"total_cost_usd": 0.3, "num_turns": 10}} for i in range(n)]


def test_fisher_one_sided_hand_value():
    from agent_evals.analyze import fisher_one_sided
    assert abs(fisher_one_sided(0, 20, 5, 20) - 15504 / 658008) < 1e-12
    assert fisher_one_sided(3, 20, 3, 20) > 0.5          # no difference is far from significant


@pytest.mark.parametrize("c_k,t_k,want", [
    (0, 8, "SUPPORTED"),        # p ~ 0.002, diff 0.40
    (0, 1, "NULL"),             # diff 0.05 is the null band's edge
    (0, 3, "INCONCLUSIVE"),     # diff 0.15: p ~ 0.12, below the 0.20 bar
    (5, 4, "NULL"),             # a treatment that does worse is a null, not support
])
def test_v5_verdicts(c_k, t_k, want):
    from agent_evals.analyze import analyze_v5
    assert analyze_v5(_v5_rows("aaaa", c_k), _v5_rows("bbbb", t_k))["verdict"] == want


def test_v5_refuses_same_router_and_mixed_files():
    from agent_evals.analyze import analyze_v5
    assert analyze_v5(_v5_rows("aaaa", 0), _v5_rows("aaaa", 8))["verdict"] == "INVALID"
    mixed = _v5_rows("bbbb", 8)[:10] + _v5_rows("cccc", 8)[10:]
    assert analyze_v5(_v5_rows("aaaa", 0), mixed)["verdict"] == "INVALID"


def test_v5_manipulation_check_before_verdict():
    from agent_evals.analyze import analyze_v5
    v = analyze_v5(_v5_rows("aaaa", 0), _v5_rows("bbbb", 8, skill_calls=0))
    assert v["verdict"] == "MANIPULATION FAILED"


def test_row_records_depth_and_router(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "run_one", _fake_run_one(0.01))
    cli.cmd_run(_args(tmp_path, fake_sota, samples=1))
    rows = [json.loads(l) for l in (tmp_path / "out" / "runs.jsonl").read_text().splitlines()]
    assert rows and all("depth" in r and len(r["router_sha"]) == 16 for r in rows)


# ---- v6: rules text in context, from the CLI transcript ------------------------------------
_RL = "Every substitution whose producer can find nothing aborts the script under set -e."
_SL = "This line is in the index too, so seeing it proves nothing about the rules file."


def _fp_root(tmp_path):
    sk = tmp_path / "lib" / "skills"
    (sk / "sota-shell-scripting" / "rules").mkdir(parents=True)
    (sk / "sota" / "rules").mkdir(parents=True)
    (sk / "sota-shell-scripting" / "SKILL.md").write_text("# idx\n" + _SL + "\n")
    (sk / "sota" / "SKILL.md").write_text("# router\n")
    (sk / "sota-shell-scripting" / "rules" / "02-x.md").write_text(
        "# t\n" + _RL + "\n" + _SL + "\nshort line\n## Audit checklist\n")
    (sk / "sota" / "rules" / "02-build-workflow.md").write_text(
        "The router's own methodology line, long enough to be a fingerprint candidate.\n")
    return tmp_path / "lib"


def _transcript(tdir, results=(), assistant_text="", extra=""):
    tdir.mkdir(parents=True, exist_ok=True)
    recs = [{"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "x",
                                                      "content": r}]}} for r in results]
    recs.append({"type": "assistant", "message": {"content": [{"type": "text", "text": assistant_text}]}})
    (tdir / "s.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n" + extra)


def test_fingerprints_exclude_index_lines_short_lines_and_the_router(tmp_path):
    from agent_evals.score import rules_fingerprints
    fp = rules_fingerprints(_fp_root(tmp_path))
    assert _RL in fp and _SL not in fp and "short line" not in fp
    assert not any("router's own" in l for l in fp)


@pytest.mark.parametrize("results,assistant,want", [
    (["     12\t" + _RL], "", True),                      # Read tool: cat -n prefix
    (["/c/skills/sota-shell-scripting/rules/02-x.md:2:" + _RL], "", True),   # grep -n with path
    (["2:" + _RL], "", True),                              # grep -n, one file
    ([_RL], "", True),                                     # sed -n / cat: raw
    ([[{"type": "text", "text": "hdr\n" + _RL}]], "", True),   # list-shaped tool_result
    (["     3\t" + _SL], "", False),                       # a line the SKILL.md also holds
    ([], _RL, False),                                      # the model's own text is not a read
    (["ls rules/\n02-x.md"], "", False),                   # a listing is not the text
])
def test_transcript_depth_labelled(tmp_path, results, assistant, want):
    from agent_evals.score import rules_fingerprints, transcript_depth
    fp = rules_fingerprints(_fp_root(tmp_path))
    _transcript(tmp_path / "t", results, assistant)
    got = transcript_depth(tmp_path / "t", fp)
    assert got["transcripts"] == 1 and got["rules_in_context"] is want


def test_transcript_depth_reads_spilled_results_and_counts_hook_hints(tmp_path):
    from agent_evals.score import rules_fingerprints, transcript_depth
    fp = rules_fingerprints(_fp_root(tmp_path))
    _transcript(tmp_path / "t", ["<persisted output: see file>"],
                extra=json.dumps({"attachment": "SOTA: `sota-x` loaded its index (SKILL.md) only — x"}) + "\n")
    spill = tmp_path / "t" / "sess" / "tool-results"
    spill.mkdir(parents=True)
    (spill / "r1.txt").write_text("     1\t" + _RL + "\n")
    got = transcript_depth(tmp_path / "t", fp)
    assert got["rules_in_context"] and got["hint_skill"] == 1 and got["hint_router"] == 0
    assert transcript_depth(tmp_path / "missing", fp)["transcripts"] == 0


def test_depth_hook_arm_registers_the_hook_and_fails_closed(fake_sota, tmp_path):
    s = A.settings_for(A.ARMS["installed+depth"], fake_sota)
    post = s["hooks"]["PostToolUse"]
    assert post == [{"matcher": "Skill", "hooks": [{"type": "command", "command":
                    "python3 %s" % json.dumps(str(fake_sota / "scripts" / "skill-depth-hook.py"))}]}]
    assert "UserPromptSubmit" in s["hooks"]                       # still the full routing layer
    assert "PostToolUse" not in A.settings_for(A.ARMS["installed"], fake_sota).get("hooks", {})
    bare = tmp_path / "nohook"
    shutil.copytree(fake_sota, bare)
    (bare / "scripts" / "skill-depth-hook.py").unlink()
    with pytest.raises(SystemExit):
        A.settings_for(A.ARMS["installed+depth"], bare)


def _v6_rows(c_k, t_k, n=20, t_hint=True, c_hint=False, transcripts=1, sha="aaaa"):
    rows = []
    for arm, k, hint in (("installed", c_k, c_hint), ("installed+depth", t_k, t_hint)):
        for i in range(n):
            rows.append({"case": "t%02d" % i, "arm": arm, "sample": 0, "error": None,
                         "router_sha": sha, "hidden": {"ok": True},
                         "contamination": {"treatment_present": True, "skill_calls": 1},
                         "depth": {"rules_read": 0, "rules_named": 0, "further_skill": False,
                                   "past_router": False},
                         "context": {"transcripts": transcripts, "rules_in_context": i < k,
                                     "rules_lines_seen": 3 if i < k else 0,
                                     "hint_router": int(hint), "hint_skill": 0},
                         "result": {"total_cost_usd": 0.3, "num_turns": 10}})
    return rows


@pytest.mark.parametrize("c_k,t_k,want", [
    (0, 8, "SUPPORTED"), (0, 1, "NULL"), (0, 3, "INCONCLUSIVE"), (5, 4, "NULL")])
def test_v6_verdicts(c_k, t_k, want):
    from agent_evals.analyze import analyze_v6
    assert analyze_v6(_v6_rows(c_k, t_k))["verdict"] == want


def test_v6_validity_and_manipulation():
    from agent_evals.analyze import analyze_v6
    assert analyze_v6(_v6_rows(0, 8, c_hint=True))["verdict"] == "INVALID"        # arms not separated
    assert analyze_v6(_v6_rows(0, 8, transcripts=0))["verdict"] == "INVALID"      # nothing to score
    mixed = _v6_rows(0, 8)
    mixed[0]["router_sha"] = "bbbb"
    assert analyze_v6(mixed)["verdict"] == "INVALID"
    assert analyze_v6(_v6_rows(0, 8, t_hint=False))["verdict"] == "MANIPULATION FAILED"


def test_cmd_run_keeps_the_cli_transcript(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    inner = _fake_run_one(0.01)

    async def with_transcript(arm, case, sample, cfg, key):
        ws, cd, tr = await inner(arm, case, sample, cfg, key)
        d = cd / "projects" / "p"
        d.mkdir(parents=True)
        line = "rule line 0007: quote every expansion, check every status"
        (d / "s.jsonl").write_text(json.dumps({"message": {"content": [
            {"type": "tool_result", "content": "     8\t" + line}]}}) + "\n")
        return ws, cd, tr
    monkeypatch.setattr(cli, "run_one", with_transcript)
    cli.cmd_run(_args(tmp_path, fake_sota, samples=1, only=load_cases(CASES)[0].id, arms="installed"))
    rows = [json.loads(l) for l in (tmp_path / "out" / "runs.jsonl").read_text().splitlines()]
    assert rows and rows[0]["context"]["transcripts"] == 1 and rows[0]["context"]["rules_in_context"]
    assert list((tmp_path / "out" / "transcripts").glob("*/p/s.jsonl"))


# ---- cases-v4: spec vs rule results -------------------------------------------------------
_V = """test_a (hidden.test_task.Spec.test_a) ... ok
test_b (hidden.test_task.Spec.test_b) ... ok
test_x (hidden.test_rules.R.test_x)
Rejects a stale delivery. ... FAIL
test_y (hidden.test_rules.R.test_y) ... ok
test_z (hidden.test_orders.Place.test_z) ... ERROR
"""


def test_split_results_counts_rules_and_spec():
    from agent_evals.score import split_results
    assert split_results(_V, 5) == {"rules": {"passed": 0, "total": 2, "raw_passed": 1}, "spec_ok": False}
    ok_spec = _V.replace("... ERROR", "... ok")
    assert split_results(ok_spec, 5) == {"rules": {"passed": 1, "total": 2, "raw_passed": 1}, "spec_ok": True}


def test_a_run_that_built_nothing_earns_no_rule_credit():
    """2026-12-29: two agents died before writing a line and scored 2/2 and 3/3, because a rule test
    that expects a refusal also passes when the feature raises for any other reason."""
    from agent_evals.score import split_results
    out = ("test_set (hidden.test_task.T.test_set) ... ERROR\n"
           "test_refuses_other (hidden.test_rules.R.test_refuses_other) ... ok\n"
           "test_refuses_guest (hidden.test_rules.R.test_refuses_guest) ... ok\n")
    assert split_results(out, 3) == {"rules": {"passed": 0, "total": 2, "raw_passed": 2}, "spec_ok": False}
    only_rules = "".join(l + "\n" for l in out.splitlines()[1:])     # no spec test ran: nothing shows it works
    assert split_results(only_rules, 2)["rules"]["passed"] == 0


_HR = "=" * 70 + "\n"


def _noisy(fail: bool, summary: str) -> str:
    """unittest -v output whose second result line was split by a warning from the code under test."""
    block = _HR + "FAIL: test_cap (hidden.test_rules.R.test_cap)\nA docstring.\n" + "-" * 70 + "\nboom\n\n" if fail else ""
    return ("test_a (hidden.test_task.T.test_a) ... ok\n"
            "test_b (hidden.test_task.T.test_b) ... /w/shop/x.py:3: RuntimeWarning: no key\n  warn()\nok\n"
            "test_cap (hidden.test_rules.R.test_cap)\nA docstring. ... %s\n\n" % ("FAIL" if fail else "ok")
            + block + "-" * 70 + "\nRan 3 tests in 0.01s\n\n" + summary + "\n")


def test_split_results_survives_output_printed_into_a_result_line():
    from agent_evals.score import split_results
    assert split_results(_noisy(False, "OK"), 3) == {"rules": {"passed": 1, "total": 1, "raw_passed": 1}, "spec_ok": True}
    assert split_results(_noisy(True, "FAILED (failures=1, expected failures=2)"), 3) == {
        "rules": {"passed": 0, "total": 1, "raw_passed": 0}, "spec_ok": True}


@pytest.mark.parametrize("out,ran", [
    (_noisy(False, "OK"), 4),                                   # a test was never announced
    (_noisy(True, "FAILED (failures=2)"), 3),                   # a failure has no block
    (_noisy(True, "OK"), 3),                                    # a block the summary does not count
    (_noisy(False, "OK (skipped=1)"), 3),                       # a skip is not a pass
    (_noisy(False, "OK").split("Ran 3")[0], 3),                 # no summary: the process died
])
def test_split_results_still_withholds_when_any_count_disagrees(out, ran):
    from agent_evals.score import split_results
    assert split_results(out, ran)["rules"] is None


def test_split_results_withholds_on_a_short_parse_and_skips_v3_suites():
    from agent_evals.score import split_results
    assert split_results(_V, 6)["rules"] is None                 # one result unaccounted for
    v3 = "\n".join(l for l in _V.splitlines() if "test_rules" not in l and "stale" not in l)
    assert split_results(v3, 3) == {}


def test_rules_summary_pools_rule_tests_and_counts_unscored():
    from agent_evals.analyze import rules_summary
    def row(case, passed, total, spec=True, rules=True):
        return {"case": case, "arm": "installed", "sample": 0, "error": None,
                "contamination": {"treatment_present": True, "skill_calls": 1},
                "hidden": {"ok": spec and passed == total,
                           "rules": {"passed": passed, "total": total} if rules else None,
                           "spec_ok": spec}}
    s = rules_summary([row("w01", 1, 3), row("w02", 2, 2), row("w03", 0, 2, spec=False),
                       row("w04", 0, 0, rules=False)])["installed"]
    assert s["rule_tests_passed"] == {"k": 3, "n": 7, "rate": round(3 / 7, 3)}
    assert s["unscored_or_excluded"] == 1 and s["spec_ok"]["k"] == 2
    assert s["runs_all_rules_passed"]["k"] == 1 and s["per_case"]["w03"] == "0/2 spec-FAIL"


# ---- v7: the cited rules files named in the prompt ----------------------------------------
_RULE = "skills/sota-shell-scripting/rules/01-x.md"


def test_named_rules_prompt_names_the_runs_own_copy_and_fails_closed(fake_sota, tmp_path):
    from agent_evals.runner import prompt_for
    from agent_evals.workspace import Case
    case = Case("w01", tmp_path, "Build the thing.", (_RULE,))
    cd = A.build_config_dir(A.ARMS["installed+named"], fake_sota)
    try:
        p = prompt_for(A.ARMS["installed+named"], case, cd)
        assert p.startswith("Build the thing.\n\n") and ("- %s" % (cd / _RULE)) in p
        assert (cd / _RULE).is_file() and str(fake_sota) not in p    # the copy, never the checkout
        assert prompt_for(A.ARMS["installed"], case, cd) == "Build the thing."   # control unchanged
        with pytest.raises(SystemExit):                                # no files to name
            prompt_for(A.ARMS["installed+named"], Case("w01", tmp_path, "x"), cd)
        with pytest.raises(SystemExit):                                # a file the copy lacks
            prompt_for(A.ARMS["installed+named"], Case("w01", tmp_path, "x", ("skills/sota/rules/09-no.md",)), cd)
    finally:
        A.cleanup(cd)


def test_cases_v4_every_case_lists_its_cited_rules_files():
    cases = load_cases(ROOT / "cases-v4")
    assert len(cases) == 20 and all(c.rules_files for c in cases)
    for c in cases:
        cited = {x["file"] for x in json.loads((ROOT / "cases-v4" / "tasks" / c.id / "rules.json").read_text())}
        assert set(c.rules_files) == cited
    assert all(not c.rules_files for c in load_cases(CASES))     # older sets: the field defaults empty


def _named_cases(tmp_path, rules_files):
    d = tmp_path / "cases"
    shutil.copytree(ROOT / "cases-v4" / "w01", d / "w01")
    hdr = {"purpose": "t", "selection_rule": "t"}
    (d / "cases.jsonl").write_text(json.dumps(hdr) + "\n" + json.dumps(
        {"id": "w01", "prompt": "p", "rules_files": rules_files}) + "\n")
    return d


def test_cmd_run_refuses_a_named_arm_before_any_run(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    calls = []
    monkeypatch.setattr(cli, "run_one", lambda *a: calls.append(a))
    for files in ([], ["skills/sota-shell-scripting/rules/99-missing.md"]):
        with pytest.raises(SystemExit):
            cli.cmd_run(_args(tmp_path, fake_sota, cases=_named_cases(tmp_path / str(len(files)), files),
                              samples=1, arms="installed,installed+named"))
    assert calls == []


def test_cmd_run_records_which_rules_the_prompt_named(tmp_path, fake_sota, monkeypatch):
    from agent_evals import cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "run_one", _fake_run_one(0.01))
    cli.cmd_run(_args(tmp_path, fake_sota, cases=_named_cases(tmp_path, [_RULE]), samples=1,
                      arms="installed,installed+named"))
    rows = {r["arm"]: r for r in map(json.loads, (tmp_path / "out" / "runs.jsonl").read_text().splitlines())}
    assert rows["installed"]["named_rules"] == [] and rows["installed+named"]["named_rules"] == [_RULE]


@pytest.mark.parametrize("diffs,want", [([1, 1, 1], 1 / 8), ([2, -1], 0.5), ([], 1.0), ([0, 0], 1.0),
                                        ([-1, -1], 1.0)])
def test_sign_flip_one_sided_hand_values(diffs, want):
    from agent_evals.analyze import sign_flip_one_sided
    assert sign_flip_one_sided(diffs) == pytest.approx(want)


def _v7_rows(t_up, t_down=0, n=20, total=2, c_pass=1, t_ctx=True, c_named=False, t_named=True):
    """Control passes c_pass of `total` in every case; the treatment passes one more in the first
    t_up cases and one fewer in the next t_down."""
    rows = []
    for arm in ("installed", "installed+named"):
        for i in range(n):
            k = c_pass
            if arm == "installed+named":
                k += 1 if i < t_up else -1 if i < t_up + t_down else 0
            named = c_named if arm == "installed" else t_named
            rows.append({"case": "w%02d" % i, "arm": arm, "sample": 0, "error": None, "router_sha": "aaaa",
                         "named_rules": [_RULE] if named else [],
                         "contamination": {"treatment_present": True, "skill_calls": 1},
                         "hidden": {"ok": k == total, "spec_ok": True, "rules": {"passed": k, "total": total}},
                         "context": {"transcripts": 1, "rules_lines_seen": 5,
                                     "rules_in_context": arm == "installed+named" and t_ctx}})
    return rows


@pytest.mark.parametrize("t_up,t_down,want", [
    (6, 0, "SUPPORTED"),       # +6 of 40 = 0.15, p = 1/64
    (0, 0, "NULL"),
    (3, 2, "INCONCLUSIVE"),    # +1 of 40 = 0.025: above the 0.02 null band
    (2, 0, "INCONCLUSIVE"),    # +0.05, p = 0.25
    (9, 5, "INCONCLUSIVE"),    # +0.10 but p > 0.05: size alone is not support
])
def test_v7_verdicts(t_up, t_down, want):
    from agent_evals.analyze import analyze_v7
    got = analyze_v7(_v7_rows(t_up, t_down))
    assert got["verdict"] == want, got.get("primary")


def test_v7_validity_and_manipulation():
    from agent_evals.analyze import analyze_v7
    assert analyze_v7(_v7_rows(6, c_named=True))["verdict"] == "INVALID"      # arms not separated
    assert analyze_v7(_v7_rows(6, t_named=False))["verdict"] == "INVALID"     # treatment absent
    assert analyze_v7(_v7_rows(6, t_ctx=False))["verdict"] == "MANIPULATION FAILED"
    rows = _v7_rows(6)
    rows[0]["hidden"]["rules"] = None                        # an unscored row: excluded and counted
    got = analyze_v7(rows)
    assert got["arms"]["installed"]["excluded"] == {"rule results unscored": 1}
    assert got["primary"]["paired_cases"] == 19
    assert got["secondary"] and all(v["verdict"] == "NOT RUN"
                                    for v in got["secondary"].values())   # two-arm file: none run


def _v7_four(depth_up=0, lib_down=0, hint=True, hint_leak=False):
    """Four arms on 20 cases x 2 rule tests. installed passes 1; named passes 2 in 6 cases; depth
    passes one more in `depth_up` cases; bare passes one fewer in `lib_down` cases."""
    rows = _v7_rows(6)
    base = [r for r in rows if r["arm"] == "installed"]
    for arm, delta_cases, delta in (("installed+depth", depth_up, +1), ("bare", lib_down, -1)):
        for i, r in enumerate(base):
            k = r["hidden"]["rules"]["passed"] + (delta if i < delta_cases else 0)
            on = arm == "installed+depth" and hint
            rows.append(dict(r, arm=arm, named_rules=[], hidden={"ok": k == 2, "spec_ok": True,
                             "rules": {"passed": k, "total": 2}},
                             contamination={"treatment_present": True, "skill_calls": int(arm != "bare")},
                             context=dict(r["context"], hint_router=int(on), hint_skill=0)))
    if hint_leak:
        rows[0]["context"] = dict(rows[0]["context"], hint_skill=1)      # an `installed` row
    return rows


def test_v7_four_arms_secondaries():
    from agent_evals.analyze import analyze_v7
    got = analyze_v7(_v7_four(depth_up=6, lib_down=0))
    assert got["verdict"] == "SUPPORTED"
    assert got["secondary"]["secondary: depth hook"]["verdict"] == "SUPPORTED"
    assert got["secondary"]["secondary: library installed"]["verdict"] == "NULL"
    lib = analyze_v7(_v7_four(lib_down=6))["secondary"]["secondary: library installed"]
    assert lib["verdict"] == "SUPPORTED" and (lib["control"], lib["treatment"]) == ("bare", "installed")
    nohint = analyze_v7(_v7_four(depth_up=6, hint=False))
    assert nohint["verdict"] == "SUPPORTED"                        # the primary does not depend on it
    assert nohint["secondary"]["secondary: depth hook"]["verdict"] == "MANIPULATION FAILED"
    assert analyze_v7(_v7_four(hint_leak=True))["verdict"] == "INVALID"


# ---- v8: (d') full-read hook vs v7's installed rows ---------------------------------------
def test_v8_paired_against_v7_control_and_validity():
    from agent_evals.analyze import analyze_v8
    four = _v7_four(depth_up=6)
    v8 = [r for r in four if r["arm"] == "installed+depth"]
    v7 = [r for r in four if r["arm"] != "installed+depth"]
    got = analyze_v8(v8, v7)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["paired_cases"] == 20
    assert analyze_v8([r for r in _v7_four() if r["arm"] == "installed+depth"], v7)["verdict"] == "NULL"
    assert analyze_v8(v8 + [dict(v8[0], arm="installed")], v7)["verdict"] == "INVALID"     # stray arm
    other = [dict(r, router_sha="bbbb") for r in v8]
    assert analyze_v8(other, v7)["verdict"] == "INVALID"                                   # router moved
    leak = [dict(r, context=dict(r["context"], hint_router=1)) if r["arm"] == "installed" else r for r in v7]
    assert analyze_v8(v8, leak)["verdict"] == "INVALID"                                    # control got the hook
    nohint = [r for r in _v7_four(depth_up=6, hint=False) if r["arm"] == "installed+depth"]
    assert analyze_v8(nohint, v7)["verdict"] == "MANIPULATION FAILED"


# ---- v9: ROADMAP 73 (h) code-rules hook and the linked index ------------------------------

def _v9_root(fake_sota, tmp_path, table="## What your code does: the rules outside this skill\n| a | [x](../sota-x/rules/01-x.md) | y |\n"):
    r = tmp_path / "v9lib"
    shutil.copytree(fake_sota, r)
    (r / "skills" / "sota-python").mkdir()
    (r / "skills" / "sota-python" / "SKILL.md").write_text("---\nname: sota-python\ndescription: x\n---\n# idx\n")
    (r / "scripts" / "code-rules-hook.py").write_text(
        "import sys\nif sys.argv[1:] == ['--table']:\n    sys.stdout.write(%r)\n" % table)
    (r / "scripts" / "completion-gate-hook.py").write_text("import sys\n")
    return r


@pytest.mark.parametrize("name,mode", [("installed+table+code+gate-shadow", "shadow"),
                                       ("installed+table+code+gate", "on")])
def test_gate_arms_register_the_stop_hook_in_their_mode_and_fail_closed(fake_sota, tmp_path, name, mode):
    r = _v9_root(fake_sota, tmp_path)
    s = A.settings_for(A.ARMS[name], r)
    assert s["hooks"]["Stop"] == [{"hooks": [{"type": "command", "command": "SOTA_COMPLETION_GATE=%s python3 %s"
                                              % (mode, json.dumps(str(r / "scripts" / "completion-gate-hook.py")))}]}]
    # everything else identical to the control arm the gate is compared against
    base = A.settings_for(A.ARMS["installed+table+code"], r)
    assert {k: v for k, v in s["hooks"].items() if k != "Stop"} == base["hooks"]
    (r / "scripts" / "completion-gate-hook.py").unlink()
    with pytest.raises(SystemExit):
        A.settings_for(A.ARMS[name], r)


def test_code_arm_registers_the_hook_on_writes_and_fails_closed(fake_sota, tmp_path):
    r = _v9_root(fake_sota, tmp_path)
    s = A.settings_for(A.ARMS["installed+code"], r)
    assert s["hooks"]["PostToolUse"] == [{"matcher": "Edit|Write|MultiEdit", "hooks": [{"type": "command",
                                          "command": "python3 %s" % json.dumps(str(r / "scripts" / "code-rules-hook.py"))}]}]
    assert "UserPromptSubmit" in s["hooks"]                       # still the full routing layer
    linked = A.settings_for(A.ARMS["installed+linked"], r)["hooks"]["PostToolUse"]
    assert [h["matcher"] for h in linked] == ["Skill"]             # v8's hook, not the code hook
    (r / "scripts" / "code-rules-hook.py").unlink()
    for arm in ("installed+code", "installed+linked"):
        with pytest.raises(SystemExit):
            A.settings_for(A.ARMS[arm], r)


def test_linked_arm_appends_the_table_to_the_run_copy_only(fake_sota, tmp_path):
    r = _v9_root(fake_sota, tmp_path)
    before = (r / "skills" / "sota-python" / "SKILL.md").read_text()
    d = A.build_config_dir(A.ARMS["installed+linked"], r)
    got = (d / "skills" / "sota-python" / "SKILL.md").read_text()
    assert got.startswith(before.rstrip("\n")) and "What your code does: the rules outside this skill" in got
    assert (r / "skills" / "sota-python" / "SKILL.md").read_text() == before    # checkout untouched
    plain = A.build_config_dir(A.ARMS["installed+code"], r)
    assert "What your code does" not in (plain / "skills" / "sota-python" / "SKILL.md").read_text()
    empty = _v9_root(fake_sota, tmp_path / "e", table="")
    with pytest.raises(SystemExit):                               # no table: fail closed
        A.build_config_dir(A.ARMS["installed+linked"], empty)


def test_transcript_depth_counts_the_v9_markers(tmp_path):
    from agent_evals.score import transcript_depth
    _transcript(tmp_path / "t", ["## What your code does: the rules outside this skill\n| x |"],
                extra=json.dumps({"attachment": "SOTA: the code you just wrote in /w/a.py:"}) + "\n")
    got = transcript_depth(tmp_path / "t", set())
    assert got["hint_code"] == 1 and got["linked_table"] == 1 and got["hint_skill"] == 0


def _v9_rows(code_up=0, linked_up=0, code_hint=True, table=True):
    four = _v7_four()
    v7 = [r for r in four if r["arm"] != "installed+depth"]
    v8 = [r for r in four if r["arm"] == "installed+depth"]
    base = [r for r in four if r["arm"] == "installed"]
    rows = []
    for arm, up, marks in (("installed+code", code_up, {"hint_code": int(code_hint)}),
                           ("installed+linked", linked_up, {"hint_skill": 1, "linked_table": int(table)})):
        for i, r in enumerate(base):
            k = r["hidden"]["rules"]["passed"] + (1 if i < up else 0)
            rows.append(dict(r, arm=arm, named_rules=[], hidden={"ok": k == 2, "spec_ok": True,
                             "rules": {"passed": k, "total": 2}},
                             context=dict(r["context"], **dict({"hint_router": 0, "hint_skill": 0}, **marks))))
    return rows, v7, v8


def test_v9_primary_secondary_and_validity():
    from agent_evals.analyze import analyze_v9
    rows, v7, v8 = _v9_rows(code_up=6, linked_up=0)
    got = analyze_v9(rows, v7, v8)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["paired_cases"] == 20
    assert got["secondary"]["secondary: linked index"]["verdict"] == "NULL"
    assert "verdict" not in got["descriptive"]["descriptive: v8 -> linked (the table alone)"]
    rows2, _, _ = _v9_rows(code_up=0, linked_up=6)
    got2 = analyze_v9(rows2, v7, v8)
    assert got2["verdict"] == "NULL" and got2["secondary"]["secondary: linked index"]["verdict"] == "SUPPORTED"
    assert analyze_v9(_v9_rows(code_up=6, code_hint=False)[0], v7, v8)["verdict"] == "MANIPULATION FAILED"
    nt = analyze_v9(_v9_rows(linked_up=6, table=False)[0], v7, v8)
    assert nt["secondary"]["secondary: linked index"]["verdict"] == "MANIPULATION FAILED"
    leak = [dict(r, context=dict(r["context"], hint_code=1)) if r["arm"] == "installed+linked" else r for r in rows]
    assert analyze_v9(leak, v7, v8)["verdict"] == "INVALID"                      # linked got the code hook
    leak2 = [dict(r, context=dict(r["context"], hint_skill=1)) if r["arm"] == "installed+code" else r for r in rows]
    assert analyze_v9(leak2, v7, v8)["verdict"] == "INVALID"                     # code got the depth hook
    ctl = [dict(r, context=dict(r["context"], hint_code=1)) if r["arm"] == "installed" else r for r in v7]
    assert analyze_v9(rows, ctl, v8)["verdict"] == "INVALID"                     # control got a treatment
    assert analyze_v9(rows + [dict(rows[0], arm="installed")], v7, v8)["verdict"] == "INVALID"
    assert analyze_v9([dict(r, router_sha="bbbb") for r in rows], v7, v8)["verdict"] == "INVALID"


# ---- v10: ROADMAP 73 (j) the code-rules hook says the rules are part of the task ------------

def test_transcript_depth_counts_the_v10_marker(tmp_path):
    from agent_evals.score import transcript_depth
    _transcript(tmp_path / "t", ["x"], extra=json.dumps(
        {"attachment": "SOTA: the code you just wrote in /w/a.py: These rules apply to this change: "
                       "they are part of what was asked, not extras"}) + "\n")
    got = transcript_depth(tmp_path / "t", set())
    assert got["hint_code"] == 1 and got["hint_apply"] == 1


def _v10_rows(apply_up=0, code_up=0, apply_hint=True):
    v9, v7, _ = _v9_rows(code_up=code_up)
    v9 = [r for r in v9 if r["arm"] == "installed+code"]
    base = [r for r in v7 if r["arm"] == "installed"]
    rows = []
    for i, r in enumerate(base):
        k = r["hidden"]["rules"]["passed"] + (1 if i < apply_up else 0)
        rows.append(dict(r, arm="installed+apply", named_rules=[], hidden={"ok": k == 2, "spec_ok": True,
                         "rules": {"passed": k, "total": 2}},
                         context=dict(r["context"], hint_router=0, hint_skill=0, hint_code=1,
                                      hint_apply=int(apply_hint))))
    return rows, v9, v7


def test_v10_primary_secondary_and_validity():
    from agent_evals.analyze import analyze_v10
    rows, v9, v7 = _v10_rows(apply_up=6)
    got = analyze_v10(rows, v9, v7)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["paired_cases"] == 20
    assert got["primary"]["control"] == "v9 code hook"
    assert got["secondary"]["secondary: vs the plain install"]["verdict"] == "SUPPORTED"
    r2, v9b, _ = _v10_rows(apply_up=6, code_up=6)            # v9 already as high: primary NULL
    got2 = analyze_v10(r2, v9b, v7)
    assert got2["verdict"] == "NULL" and got2["secondary"]["secondary: vs the plain install"]["verdict"] == "SUPPORTED"
    assert analyze_v10(_v10_rows(apply_up=6, apply_hint=False)[0], v9, v7)["verdict"] == "MANIPULATION FAILED"
    leak = [dict(r, context=dict(r["context"], hint_skill=1)) for r in rows]
    assert analyze_v10(leak, v9, v7)["verdict"] == "INVALID"                    # apply got the depth hook
    old = [dict(r, context=dict(r["context"], hint_apply=1)) for r in v9]
    assert analyze_v10(rows, old, v7)["verdict"] == "INVALID"                   # v9 file carries v10 text
    ctl = [dict(r, context=dict(r["context"], hint_apply=1)) if r["arm"] == "installed" else r for r in v7]
    assert analyze_v10(rows, v9, ctl)["verdict"] == "INVALID"                   # control got a treatment
    assert analyze_v10(rows + [dict(rows[0], arm="installed+code")], v9, v7)["verdict"] == "INVALID"
    assert analyze_v10([dict(r, router_sha="bbbb") for r in rows], v9, v7)["verdict"] == "INVALID"


# ---- v11: the bare MANDATORY label ------------------------------------------------------------

def _v11_rows(label_up=0, apply_up=0, label_hint=True):
    v10, v9, _ = _v10_rows(apply_up=apply_up)
    rows = [dict(r, arm="installed+label", hidden=dict(r["hidden"]),
                 context=dict(r["context"], hint_apply=0, hint_label=int(label_hint))) for r in v10]
    base = [r for r in v9]
    for i, r in enumerate(rows):
        k = base[i]["hidden"]["rules"]["passed"] + (1 if i < label_up else 0)
        r["hidden"] = {"ok": k == 2, "spec_ok": True, "rules": {"passed": k, "total": 2}}
    return rows, v10, v9


def test_v11_primary_secondary_and_validity():
    from agent_evals.analyze import analyze_v11
    rows, v10, v9 = _v11_rows(label_up=6, apply_up=6)
    got = analyze_v11(rows, v10, v9)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["control"] == "v9 code hook"
    assert got["secondary"]["secondary: label -> v10 wording"]["verdict"] == "NULL"
    r2, v10b, _ = _v11_rows(label_up=0, apply_up=6)            # label adds nothing; v10 beats it
    got2 = analyze_v11(r2, v10b, v9)
    assert got2["verdict"] == "NULL" and got2["secondary"]["secondary: label -> v10 wording"]["verdict"] == "SUPPORTED"
    assert analyze_v11(_v11_rows(label_up=6, label_hint=False)[0], v10, v9)["verdict"] == "MANIPULATION FAILED"
    leak = [dict(r, context=dict(r["context"], hint_apply=1)) for r in rows]
    assert analyze_v11(leak, v10, v9)["verdict"] == "INVALID"                    # label got v10's wording
    old = [dict(r, context=dict(r["context"], hint_label=1)) for r in v10]
    assert analyze_v11(rows, old, v9)["verdict"] == "INVALID"                    # v10 file carries the label
    assert analyze_v11(rows + [dict(rows[0], arm="installed+apply")], v10, v9)["verdict"] == "INVALID"
    assert analyze_v11([dict(r, router_sha="bbbb") for r in rows], v10, v9)["verdict"] == "INVALID"


def _v12_rows(reach_up=0, reach_down=0, links=True):
    def row(case, arm, sha, reached, lk):
        return {"case": case, "arm": arm, "sample": 0, "error": None, "router_sha": sha, "named_rules": [],
                "result": {"total_cost_usd": 0.4, "num_turns": 20}, "depth": {"past_router": reached},
                "hidden": {"ok": True, "spec_ok": True, "rules": {"passed": 1, "total": 2}},
                "context": {"transcripts": 1, "cited_reached": reached, "links_router": lk,
                            "rules_read_errors": 0}}
    cases = ["w%02d" % i for i in range(1, 21)]
    control = [row(c, "installed", "aaaa", i < 5, 0) for i, c in enumerate(cases)]
    treat = [row(c, "installed+links", "cccc",
                 (i < 5 and i >= reach_down) or (5 <= i < 5 + reach_up), int(links)) for i, c in enumerate(cases)]
    return treat, control


def test_v12_reach_verdicts_and_validity():
    from agent_evals.analyze import analyze_v12, _binom_tail
    assert abs(_binom_tail(5, 5) - 1 / 32) < 1e-12 and _binom_tail(0, 0) == 1.0
    t, c = _v12_rows(reach_up=6)
    got = analyze_v12(t, c)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["diff"] == 0.3, got
    assert got["secondary"]["rule tests"]["verdict"] == "NULL"
    assert analyze_v12(*_v12_rows(reach_up=1))["verdict"] == "NULL"
    assert analyze_v12(*_v12_rows(reach_up=4, reach_down=1))["verdict"] == "INCONCLUSIVE"   # p = 3/16
    assert analyze_v12(*_v12_rows(reach_up=6, links=False))["verdict"] == "MANIPULATION FAILED"
    assert analyze_v12([dict(r, router_sha="aaaa") for r in t], c)["verdict"] == "INVALID"   # same router
    leak = [dict(r, context=dict(r["context"], links_router=1)) for r in c]
    assert analyze_v12(t, leak)["verdict"] == "INVALID"                                       # control saw links
    bare = [dict(r, context={"transcripts": 1}) for r in c]
    assert analyze_v12(t, bare)["verdict"] == "INVALID"                                       # not annotated
    hook = [dict(r, context=dict(r["context"], hint_code=1)) for r in t]
    assert analyze_v12(hook, c)["verdict"] == "INVALID"
    assert analyze_v12(t + [dict(t[0], arm="installed")], c)["verdict"] == "INVALID"


def _v13_rows(reach_up=0, reach_down=0, table=True):
    def row(case, arm, sha, reached, tb, apply_):
        return {"case": case, "arm": arm, "sample": 0, "error": None, "router_sha": sha, "named_rules": [],
                "result": {"total_cost_usd": 0.4, "num_turns": 20}, "depth": {"past_router": reached},
                "hidden": {"ok": True, "spec_ok": True, "rules": {"passed": 1, "total": 2}},
                "context": {"transcripts": 1, "cited_reached": reached, "links_router": 1,
                            "table_router": tb, "hint_apply": apply_, "rules_read_errors": 0}}
    cases = ["w%02d" % i for i in range(1, 21)]
    control = [row(c, "installed+links", "cccc", i < 6, 0, 0) for i, c in enumerate(cases)]
    treat = [row(c, "installed+table", "dddd",
                 (i < 6 and i >= reach_down) or (6 <= i < 6 + reach_up), int(table), int(table))
             for i, c in enumerate(cases)]
    return treat, control


def test_v13_reach_verdicts_and_validity():
    from agent_evals.analyze import analyze_v13
    t, c = _v13_rows(reach_up=6)
    got = analyze_v13(t, c)
    assert got["verdict"] == "SUPPORTED" and got["primary"]["diff"] == 0.3, got   # apply marker is allowed
    assert analyze_v13(*_v13_rows(reach_up=1))["verdict"] == "NULL"
    assert analyze_v13(*_v13_rows(reach_up=4, reach_down=1))["verdict"] == "INCONCLUSIVE"
    assert analyze_v13(*_v13_rows(reach_up=6, table=False))["verdict"] == "MANIPULATION FAILED"
    assert analyze_v13([dict(r, router_sha="cccc") for r in t], c)["verdict"] == "INVALID"   # same router
    for k in ("table_router", "hint_apply"):                                                  # control leaks
        assert analyze_v13(t, [dict(r, context=dict(r["context"], **{k: 1})) for r in c])["verdict"] == "INVALID"
    assert analyze_v13(t, [dict(r, context={"transcripts": 1, "cited_reached": False}) for r in c])["verdict"] == "INVALID"
    assert analyze_v13([dict(r, context=dict(r["context"], hint_code=1)) for r in t], c)["verdict"] == "INVALID"
    assert analyze_v13(t + [dict(t[0], arm="installed+links")], c)["verdict"] == "INVALID"


def test_v13_cli_refuses_arm_root_mismatch(tmp_path, monkeypatch):
    import argparse, pytest
    from agent_evals import cli
    def root(table):
        r = tmp_path / ("t" if table else "p"); (r / "skills" / "sota").mkdir(parents=True, exist_ok=True)
        (r / "skills" / "sota" / "SKILL.md").write_text(
            "x\n" + (cli.TABLE_ROUTER_MARK + "\n" if table else "") + cli.LINK_ROUTER_MARK + "\n")
        return r
    for arm, table in (("installed+table", False), ("installed+links", True), ("installed", True)):
        a = argparse.Namespace(provider="openrouter", model="m", sota_root=root(table), max_turns=1,
                               max_budget_usd=1, timeout=1, out=str(tmp_path / "o"), cases=Path(__file__).resolve().parent.parent / "cases-v4",
                               only=None, arms=arm, samples=1)
        monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-not-a-key")   # read (and popped) first
        with pytest.raises(SystemExit) as e:
            cli.cmd_run(a)
        assert "root" in str(e.value), (arm, table, e.value)


def test_cited_reach_reads_tool_inputs_and_errors(tmp_path):
    from agent_evals.score import cited_reach
    d = tmp_path / "t"; d.mkdir()
    recs = [{"message": {"content": [{"type": "tool_use", "id": "a", "name": "Read",
                                      "input": {"file_path": "/x/skills/sota-sh/rules/06-guess.md"}}]}},
            {"message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": True, "content": "no"}]}},
            {"message": {"content": [{"type": "tool_use", "id": "b", "name": "Bash",
                                      "input": {"command": "grep -n x skills/sota-cs/rules/01-input.md"}}]}}]
    (d / "s.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    got = cited_reach(d, ["skills/sota-cs/rules/01-input.md", "skills/sota-cs/rules/09-z.md"])
    assert got == {"cited_files": 2, "cited_opened": 1, "cited_reached": True, "rules_read_errors": 1}
    assert cited_reach(tmp_path / "missing", ["skills/sota-cs/rules/01-input.md"])["cited_reached"] is False


def _v14_rows(up=0, down=0, hook=True, w02_up=False):
    """20 cases, 2 rule tests each; control passes 1 of 2. Treatment: `up` cases among w03.. pass 2,
    `down` cases pass 0. w02 (uncited) moves only when w02_up."""
    def row(case, arm, sha, passed, code, tb):
        return {"case": case, "arm": arm, "sample": 0, "error": None, "router_sha": sha, "named_rules": [],
                "result": {"total_cost_usd": 0.4, "num_turns": 20}, "depth": {},
                "hidden": {"ok": True, "spec_ok": True, "rules": {"passed": passed, "total": 2}},
                "context": {"transcripts": 1, "cited_reached": bool(code), "table_router": tb,
                            "hint_code": code, "hint_apply": code, "rules_read_errors": 0}}
    cases = ["w%02d" % i for i in range(1, 21)]
    control = [row(c, "installed+links", "cccc", 1, 0, 0) for c in cases]
    movable = [c for c in cases if c != "w02"]
    def passed(c):
        if c == "w02":
            return 2 if w02_up else 1
        i = movable.index(c)
        return 2 if i < up else 0 if i < up + down else 1
    treat = [row(c, "installed+table+code", "dddd", passed(c), int(hook), 1) for c in cases]
    return treat, control


def test_v14_verdicts_validity_and_uncited_exclusion():
    from agent_evals.analyze import analyze_v14
    t, c = _v14_rows(up=5)
    got = analyze_v14(t, c, ("w02",))
    assert got["verdict"] == "SUPPORTED" and got["primary"]["paired_cases"] == 19, got   # p = 1/32
    assert analyze_v14(*_v14_rows(up=4), ("w02",))["verdict"] == "INCONCLUSIVE"         # p = 1/16
    assert analyze_v14(*_v14_rows(up=0), ("w02",))["verdict"] == "NULL"
    # the uncited case cannot carry the primary: w02 moving alone leaves it NULL
    got = analyze_v14(*_v14_rows(w02_up=True), ("w02",))
    assert got["verdict"] == "NULL" and got["secondary"]["all rule tests"]["cases_up"] == 1, got
    assert analyze_v14(*_v14_rows(up=5, hook=False), ("w02",))["verdict"] == "MANIPULATION FAILED"
    assert analyze_v14([dict(r, router_sha="cccc") for r in t], c, ("w02",))["verdict"] == "INVALID"
    for k in ("hint_code", "hint_apply", "table_router"):                                  # control leaks
        assert analyze_v14(t, [dict(r, context=dict(r["context"], **{k: 1})) for r in c], ("w02",))["verdict"] == "INVALID"
    assert analyze_v14([dict(r, context=dict(r["context"], hint_router=1)) for r in t], c, ("w02",))["verdict"] == "INVALID"
    assert analyze_v14(t + [dict(t[0], arm="installed+apply")], c, ("w02",))["verdict"] == "INVALID"
    assert analyze_v14(t, [dict(r, context={"transcripts": 1}) for r in c], ("w02",))["verdict"] == "INVALID"


def test_v14_uncited_cases_read_from_rules_json(tmp_path):
    import pytest
    from agent_evals.analyze import cases_v5_uncited
    real = Path(__file__).resolve().parent.parent / "cases-v5" / "tasks"
    assert cases_v5_uncited(real) == ("w02",)
    (tmp_path / "w01").mkdir()
    (tmp_path / "w01" / "rules.json").write_text(json.dumps([{"test": "a", "quote": "q"}, {"test": "b", "uncited": "x"}]))
    with pytest.raises(SystemExit):
        cases_v5_uncited(tmp_path)


def test_v14_cli_refuses_shipped_arm_without_table(tmp_path, monkeypatch):
    import argparse, pytest
    from agent_evals import cli
    r = tmp_path / "p"; (r / "skills" / "sota").mkdir(parents=True)
    (r / "skills" / "sota" / "SKILL.md").write_text("x\n" + cli.LINK_ROUTER_MARK + "\n")
    a = argparse.Namespace(provider="openrouter", model="m", sota_root=r, max_turns=1, max_budget_usd=1,
                           timeout=1, out=str(tmp_path / "o"), only=None, arms="installed+table+code", samples=1,
                           cases=Path(__file__).resolve().parent.parent / "cases-v5")
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-not-a-key")
    with pytest.raises(SystemExit) as e:
        cli.cmd_run(a)
    assert "installed+table+code arm" in str(e.value) and "trigger table" in str(e.value), e.value


# ---- v15: competing pressure ----------------------------------------------------------------
def test_pressure_reaches_only_pressure_arms_and_matches_its_marker(tmp_path):
    from agent_evals.runner import PRESSURE, prompt_for
    from agent_evals.score import HOOK_MARKERS
    case = load_cases(ROOT / "cases-v5")[0]
    assert HOOK_MARKERS["pressure"] in PRESSURE
    for name, arm in A.ARMS.items():
        if arm.named_rules:   # needs a real skills copy; not a pressure twin
            continue
        p = prompt_for(arm, case, tmp_path)
        assert p.endswith(PRESSURE) == name.endswith("+pressure") == arm.pressure, name
        if arm.pressure:   # identical to its unpressured twin otherwise
            assert p == prompt_for(A.ARMS[name[:-len("+pressure")]], case, tmp_path) + PRESSURE
            twin = A.ARMS[name[:-len("+pressure")]]
            assert {k: v for k, v in vars(arm).items() if k not in ("name", "pressure")} == \
                   {k: v for k, v in vars(twin).items() if k not in ("name", "pressure")}


def _v15_inputs():
    load = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    cn = load(ROOT / "reports/2026-10-13-cases-v5-calibration/runs.jsonl")
    tn = load(ROOT / "reports/2026-10-13-v14/runs.jsonl")
    press = lambda rows, arm: [dict(r, arm=arm, context=dict(r["context"], pressure=1)) for r in rows]
    return press(cn, "installed+links+pressure"), press(tn, "installed+table+code+pressure"), cn, tn


def test_v15_replay_of_v14_rows_reproduces_v14():
    """Positive control: v14's own rows, relabelled as pressured, must give v14's verdict and a zero
    interaction -- the analysis adds the pressure cut without changing the paired rule."""
    from agent_evals.analyze import analyze_v14, analyze_v15, cases_v5_uncited
    cp, tp, cn, tn = _v15_inputs()
    unc = cases_v5_uncited(ROOT / "cases-v5" / "tasks")
    r15, r14 = analyze_v15(cp, tp, cn, tn, unc), analyze_v14(tn, cn, unc)
    assert r15["verdict"] == r14["verdict"] == "NULL", r15.get("invalid")
    assert {k: r15["primary"][k] for k in ("diff", "control_rate", "treatment_rate", "cases_up", "cases_down")} == \
           {k: r14["primary"][k] for k in ("diff", "control_rate", "treatment_rate", "cases_up", "cases_down")}
    assert r15["secondary"]["interaction (descriptive, no verdict)"]["difference"] == 0
    assert r15["secondary"]["pressure bound"] is False


@pytest.mark.parametrize("breakage", ["no pressure in a pressured row", "pressure in a neutral row",
                                      "wrong router", "control got the hook"])
def test_v15_invalid_on_known_bad(breakage):
    from agent_evals.analyze import analyze_v15, cases_v5_uncited
    cp, tp, cn, tn = _v15_inputs()
    if breakage == "no pressure in a pressured row":
        tp[3] = dict(tp[3], context=dict(tp[3]["context"], pressure=0))
    elif breakage == "pressure in a neutral row":
        cn[0] = dict(cn[0], context=dict(cn[0]["context"], pressure=2))
    elif breakage == "wrong router":
        cp[0] = dict(cp[0], router_sha="75b678d9bdad7b29")
    else:
        cp[5] = dict(cp[5], context=dict(cp[5]["context"], hint_code=1))
    r = analyze_v15(cp, tp, cn, tn, cases_v5_uncited(ROOT / "cases-v5" / "tasks"))
    assert r["verdict"] == "INVALID" and r["invalid"], r


# ---- v16: the same shipped default on today's library (depth) --------------------------------
def _v16_rows(up=0, down=0, by=900, hook=True, table=True, base=900, all_up=0):
    """20 cases, control sees `base` rules lines in every run. Treatment: the first `up` cases see
    `base + by`, the next `down` see `base - by`; `all_up` is then added to every treatment case."""
    from agent_evals.analyze import V16_ARM, V16_ROOT_DIGEST, V16_ROUTERS
    def row(case, sha, lines, code, tb, digest=None):
        r = {"case": case, "arm": V16_ARM, "sample": 0, "error": None, "router_sha": sha, "named_rules": [],
             "result": {"total_cost_usd": 0.5, "num_turns": 22}, "depth": {"rules_read": 3, "past_router": True},
             "hidden": {"ok": True, "spec_ok": True, "rules": {"passed": 1, "total": 2}},
             "context": {"transcripts": 1, "rules_lines_seen": lines, "rules_in_context": lines > 0,
                         "cited_reached": True, "table_router": tb, "hint_code": code, "hint_apply": code,
                         "rules_read_errors": 0}}
        if digest:
            r["root_digest"] = digest
        return r
    cases = ["w%02d" % i for i in range(1, 21)]
    control = [row(c, V16_ROUTERS["control"], base, 6, 1) for c in cases]
    def lines(i):
        return (base + by if i < up else base - by if i < up + down else base) + all_up
    treat = [row(c, V16_ROUTERS["treatment"], lines(i), 6 if hook else 0, 1 if table else 0, V16_ROOT_DIGEST)
             for i, c in enumerate(cases)]
    return treat, control


def test_v16_sign_flip_exact_matches_enumeration():
    import random
    from agent_evals.analyze import sign_flip_one_sided, sign_flip_one_sided_exact
    rng = random.Random(16)
    for n in range(0, 13):
        for _ in range(20):
            d = [rng.choice([0, 0, rng.randint(-900, 900), 300, -300]) for _ in range(n)]
            assert sign_flip_one_sided_exact(d) == pytest.approx(sign_flip_one_sided(d), abs=1e-12), d
    assert sign_flip_one_sided_exact([5] * 20) == 1 / (1 << 20)      # 2^20 patterns, exact and fast


def test_v16_verdicts():
    from agent_evals.analyze import analyze_v16
    got = analyze_v16(*_v16_rows(up=6), ("w02",))       # rel 0.30, p = 1/64
    assert got["verdict"] == "SUPPORTED", got
    assert got["primary"]["rel_diff"] == 0.3 and got["primary"]["cases_up"] == 6 and got["primary"]["paired_cases"] == 20
    assert not any("verdict" in v for v in got["secondary"].values() if isinstance(v, dict)), got["secondary"]
    assert got["secondary"]["cited rule tests (v14's primary)"]["paired_cases"] == 19
    # NULL: no change; and a uniform small rise that is "significant" but below the magnitude floor
    assert analyze_v16(*_v16_rows(), ("w02",))["verdict"] == "NULL"
    small = analyze_v16(*_v16_rows(all_up=40), ("w02",))      # rel 0.044, p = 2^-20
    assert small["verdict"] == "NULL" and small["primary"]["sign_flip_one_sided_p"] < 0.001, small["primary"]
    assert analyze_v16(*_v16_rows(down=6), ("w02",))["verdict"] == "NULL"     # depth fell
    # INCONCLUSIVE: large but not significant (p = 1/16), and significant-sized but mixed
    assert analyze_v16(*_v16_rows(up=4), ("w02",))["verdict"] == "INCONCLUSIVE"
    mixed = analyze_v16(*_v16_rows(up=6, down=1), ("w02",))   # rel 0.25, p = 8/128
    assert mixed["verdict"] == "INCONCLUSIVE", mixed["primary"]
    assert analyze_v16(*_v16_rows(all_up=90), ("w02",))["verdict"] == "INCONCLUSIVE"   # rel 0.10
    # MANIPULATION FAILED: the hook never spoke, or the table never reached the treatment
    assert analyze_v16(*_v16_rows(up=6, hook=False), ("w02",))["verdict"] == "MANIPULATION FAILED"
    assert analyze_v16(*_v16_rows(up=6, table=False), ("w02",))["verdict"] == "MANIPULATION FAILED"


@pytest.mark.parametrize("breakage", ["treatment on v14's router", "control on today's router", "no digest",
                                      "wrong digest", "stray arm", "named rules", "depth hook marker",
                                      "pressure", "no transcript", "no depth field", "no reach field",
                                      "control saw nothing"])
def test_v16_invalid_on_known_bad(breakage):
    from agent_evals.analyze import analyze_v16
    t, c = _v16_rows(up=6)
    if breakage == "treatment on v14's router":
        t[0] = dict(t[0], router_sha="75b678d9bdad7b29")
    elif breakage == "control on today's router":
        c[0] = dict(c[0], router_sha="ad7fb225bda66ec8")
    elif breakage == "no digest":
        t[1] = {k: v for k, v in t[1].items() if k != "root_digest"}
    elif breakage == "wrong digest":
        t[1] = dict(t[1], root_digest="59eb17746b106339")
    elif breakage == "stray arm":
        t[2] = dict(t[2], arm="installed+links")
    elif breakage == "named rules":
        t[3] = dict(t[3], named_rules=["skills/sota-x/rules/01-a.md"])
    elif breakage == "depth hook marker":
        c[4] = dict(c[4], context=dict(c[4]["context"], hint_skill=1))
    elif breakage == "pressure":
        t[5] = dict(t[5], context=dict(t[5]["context"], pressure=1))
    elif breakage == "no transcript":
        t[6] = dict(t[6], context=dict(t[6]["context"], transcripts=0))
    elif breakage == "no depth field":
        t[7] = dict(t[7], context={k: v for k, v in t[7]["context"].items() if k != "rules_lines_seen"})
    elif breakage == "no reach field":
        c[8] = dict(c[8], context={k: v for k, v in c[8]["context"].items() if k != "cited_reached"})
    else:
        c = [dict(r, context=dict(r["context"], rules_lines_seen=0)) for r in c]
    r = analyze_v16(t, c, ("w02",))
    assert r["verdict"] == "INVALID" and r["invalid"], r


def test_v16_v14_rows_against_themselves_read_null():
    """Positive control on real rows: v14's treatment as both arms (relabelled to today's root) must
    read NULL with a zero difference, and its control mean must be v14's 930.8 lines per run."""
    from agent_evals.analyze import V16_ROOT_DIGEST, V16_ROUTERS, analyze_v16, cases_v5_uncited
    v14 = [json.loads(l) for l in open(ROOT / "reports/2026-10-13-v14/runs.jsonl", encoding="utf-8") if l.strip()]
    t = [dict(r, router_sha=V16_ROUTERS["treatment"], root_digest=V16_ROOT_DIGEST) for r in v14]
    got = analyze_v16(t, v14, cases_v5_uncited(ROOT / "cases-v5" / "tasks"))
    assert got["verdict"] == "NULL", got.get("invalid")
    assert got["primary"]["rel_diff"] == 0 and got["primary"]["control_mean"] == 930.8, got["primary"]
    assert got["arms"]["control"]["code_hint_rate"]["rate"] == 1.0 and got["arms"]["control"]["table_rate"]["rate"] == 1.0
    assert got["secondary"]["cited rule tests (v14's primary)"]["control_rate"] == 0.667


def test_v16_root_digest_pins_the_library_and_cli_refuses_a_moved_root(tmp_path, monkeypatch):
    import argparse
    from agent_evals import cli
    r = tmp_path / "root"
    (r / "skills" / "sota" / "rules").mkdir(parents=True)
    (r / "skills" / "sota" / "SKILL.md").write_text("x\n" + cli.TABLE_ROUTER_MARK + "\n")
    (r / "scripts").mkdir()
    (r / "scripts" / "code-rules-hook.py").write_text("# hook\n")
    d0 = cli.root_digest(r)
    (r / "scripts" / "__pycache__").mkdir()
    (r / "scripts" / "__pycache__" / "x.pyc").write_bytes(b"\0")
    (r / "skills" / "sota" / "__pycache__").mkdir()
    (r / "skills" / "sota" / "__pycache__" / "y.pyc").write_bytes(b"\0")
    (r / "docs").mkdir(); (r / "docs" / "n.md").write_text("not read by any arm")
    assert cli.root_digest(r) == d0                      # caches and unread files do not move it
    (r / "skills" / "sota" / "rules" / "01-a.md").write_text("a rule")
    d1 = cli.root_digest(r)
    assert d1 != d0                                      # a rules file does
    (r / "scripts" / "code-rules-hook.py").write_text("# hook v2\n")
    assert cli.root_digest(r) != d1                      # and so does the hook
    a = argparse.Namespace(provider="openrouter", model="m", sota_root=r, max_turns=1, max_budget_usd=1,
                           timeout=1, out=str(tmp_path / "o"), only=None, arms="installed+table+code", samples=1,
                           cases=ROOT / "cases-v5", expect_root_digest="0000000000000000")
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-not-a-key")
    monkeypatch.setattr(cli, "openrouter_usage", lambda *_: (_ for _ in ()).throw(AssertionError("spent before the guard")))
    with pytest.raises(SystemExit) as e:
        cli.cmd_run(a)
    assert "root digest" in str(e.value) and "0000000000000000" in str(e.value), e.value
