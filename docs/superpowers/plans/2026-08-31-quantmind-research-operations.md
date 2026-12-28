# QuantMind-Inspired Research Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make research, paper observation, and manual live review easier to audit by producing versioned, read-only evidence artifacts from existing experiment and paper state.

**Architecture:** Add a small `experiments.operations` module that only normalizes existing `ExperimentSpec`, `ExperimentResult`, `PromotionDecision`, paper-session, and runtime-summary data. Extend the experiment CLI with explicit artifact commands; artifacts are written only to caller-specified paths. Paper execution and live configuration remain untouched, and no artifact can authorize a live configuration change.

**Tech Stack:** Python standard library (`dataclasses`, `json`, `pathlib`, `datetime`), existing `trading_strategy.experiments` adapters, `unittest`.

## Global Constraints

- Artifacts are read-only descriptions; they must never mutate experiment manifests, paper state, live state, or runtime configuration.
- Preserve the existing promotion contract: only `approved_for_paper` plus a matching candidate fingerprint can start a paper session.
- A live review remains manual-only; no command may promote, configure, submit, cancel, or alter a live order.
- Do not write generated artifact data under tracked `data/`; callers must choose an output path or use an ignored runtime/report directory.
- Keep artifact payloads deterministic except for explicit `created_at` fields and sort JSON keys on disk.
- Run `python -m unittest tests.test_experiments tests.test_quant_research_os`, `python -m unittest tests.test_live`, and `python -m compileall src tests` after implementation.

---

### Task 1: Add a versioned experiment-evidence bundle

**Files:**

- Create: `src/trading_strategy/experiments/operations.py`
- Modify: `src/trading_strategy/experiments/__init__.py`
- Modify: `tests/test_experiments.py`

**Interfaces:**

- Consumes: `ExperimentSpec`, `ExperimentResult`, and `PromotionDecision` from the existing experiments package.
- Produces: `build_experiment_evidence_bundle(spec, results, decision=None, comparison=None) -> dict` and `write_experiment_evidence_bundle(path, spec, results, decision=None, comparison=None) -> Path`.
- Payload shape: `{schema_version: 1, kind: "experiment_evidence", manifest, dataset, results, promotion_decision, comparison}`. `promotion_decision` and `comparison` are `null` when not supplied.

- [ ] **Step 1: Write failing contract tests**

```python
def test_experiment_evidence_bundle_is_deterministic_and_preserves_fingerprints(self):
    from trading_strategy.experiments import build_experiment_evidence_bundle

    spec = ExperimentSpec.from_mapping(self._payload())
    row = ExperimentResult("sample", spec.fingerprint, "fixture", "trend", 120, ("BTC",), 3, 1.0, 2.0, 0.4, {}, dataset_fingerprint="dataset-sha")
    payload = build_experiment_evidence_bundle(spec, [row])

    self.assertEqual(payload["schema_version"], 1)
    self.assertEqual(payload["manifest"]["fingerprint"], spec.fingerprint)
    self.assertEqual(payload["dataset"]["fingerprint"], "dataset-sha")
    self.assertEqual(payload["results"][0]["net_pnl_pct"], 1.0)
    self.assertIsNone(payload["promotion_decision"])
```

- [ ] **Step 2: Verify the new test fails**

Run: `python -m unittest tests.test_experiments.ExperimentSpecTest.test_experiment_evidence_bundle_is_deterministic_and_preserves_fingerprints`

Expected: FAIL with an import error for `build_experiment_evidence_bundle`.

- [ ] **Step 3: Implement the normalized bundle builder and writer**

```python
def build_experiment_evidence_bundle(spec, results, *, decision=None, comparison=None):
    rows = [row.to_dict() for row in results]
    fingerprints = sorted({row.get("dataset_fingerprint", "") for row in rows if row.get("dataset_fingerprint")})
    return {
        "schema_version": 1,
        "kind": "experiment_evidence",
        "manifest": {"name": spec.name, "fingerprint": spec.fingerprint, "target_environment": spec.target_environment},
        "dataset": {"id": spec.dataset.id, "path": spec.dataset.path, "fingerprint": fingerprints[0] if len(fingerprints) == 1 else ""},
        "results": rows,
        "promotion_decision": decision.to_dict() if decision else None,
        "comparison": comparison,
    }
```

Validate all results match the supplied manifest fingerprint and reject a mismatched result with `ValueError`; write with `json.dumps(payload, sort_keys=True, indent=2)`.

- [ ] **Step 4: Export the two public helpers and run focused tests**

Run: `python -m unittest tests.test_experiments`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/trading_strategy/experiments/operations.py src/trading_strategy/experiments/__init__.py tests/test_experiments.py
git commit -m "Add experiment evidence bundles"
```

### Task 2: Produce paper-operation reports from isolated paper sessions

**Files:**

- Modify: `src/trading_strategy/experiments/operations.py`
- Modify: `src/trading_strategy/experiments/__init__.py`
- Modify: `tests/test_quant_research_os.py`

**Interfaces:**

- Consumes: a `session.json` created by `PaperExperimentAdapter` and an optional in-memory paper state mapping.
- Produces: `build_paper_operation_report(session_path, state=None, *, created_at=None) -> dict` and `write_paper_operation_report(path, session_path, state=None, *, created_at=None) -> Path`.
- Payload shape: `{schema_version: 1, kind: "paper_operation_report", session, approval, observation_boundary, progress, state_summary, limitations}`.

- [ ] **Step 1: Write a failing isolated-session test**

```python
def test_paper_operation_report_uses_session_and_state_without_mutating_them(self):
    from trading_strategy.experiments import build_paper_operation_report

    with tempfile.TemporaryDirectory() as directory:
        session_path = Path(directory) / "session.json"
        session_path.write_text(json.dumps({"status": "observing", "session": {"manifest_fingerprint": "abc"}, "approval": {"status": "approved_for_paper"}, "progress": {"closed_trades": 2}}), encoding="utf-8")
        report = build_paper_operation_report(session_path, {"balance": 1100.0, "positions": [{"coin": "BTC"}], "history": [{"exit_reason": "SL"}]})

    self.assertEqual(report["state_summary"]["positions_count"], 1)
    self.assertEqual(report["state_summary"]["closed_trades"], 1)
    self.assertTrue(report["limitations"]["paper_only"])
```

- [ ] **Step 2: Verify it fails**

Run: `python -m unittest tests.test_quant_research_os.QuantResearchOsTest.test_paper_operation_report_uses_session_and_state_without_mutating_them`

Expected: FAIL with an import error for `build_paper_operation_report`.

- [ ] **Step 3: Implement a defensive, read-only session report**

```python
def build_paper_operation_report(session_path, state=None, *, created_at=None):
    session_payload = _load_json_mapping(session_path)
    state = dict(state or {})
    history = list(state.get("history") or [])
    return {
        "schema_version": 1,
        "kind": "paper_operation_report",
        "created_at": _iso_timestamp(created_at),
        "session": session_payload.get("session", {}),
        "approval": session_payload.get("approval", {}),
        "observation_boundary": session_payload.get("observation_boundary", {}),
        "progress": session_payload.get("progress", {}),
        "state_summary": {"balance": state.get("balance"), "positions_count": len(state.get("positions") or []), "closed_trades": len(history), "exit_reason_counts": _count_exit_reasons(history)},
        "limitations": {"paper_only": True, "does_not_authorize_live": True, "state_is_a_snapshot": True},
    }
```

Raise a clear `ValueError` for a missing/non-object session file; never call `update_paper_session_progress`, `save_shared_state`, or mutate the supplied mapping.

- [ ] **Step 4: Run focused paper and experiment tests**

Run: `python -m unittest tests.test_experiments tests.test_quant_research_os`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/trading_strategy/experiments/operations.py src/trading_strategy/experiments/__init__.py tests/test_quant_research_os.py
git commit -m "Add paper operation reports"
```

### Task 3: Expose explicit artifact commands and strengthen the manual review bundle

**Files:**

- Modify: `src/trading_strategy/experiments/cli.py`
- Modify: `src/trading_strategy/experiments/live_review.py`
- Modify: `tests/test_experiments.py`
- Modify: `tests/test_quant_research_os.py`
- Modify: `docs/experiment_workflow.md`

**Interfaces:**

- Adds `backtest/backtest_runner.py evidence --experiment PATH --output PATH`.
- Adds `backtest/backtest_runner.py promote-evidence --experiment PATH --output PATH`.
- Both commands require explicit `--output`; neither starts paper nor accesses live configuration.
- `build_live_review_bundle` retains `manual_only=True` and gains optional `experiment_evidence_path` and `paper_operation_report_path` fields recorded as caller-supplied relative artifact references only.

- [ ] **Step 1: Write failing CLI and live-review tests**

```python
def test_evidence_command_writes_only_the_requested_artifact(self):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "evidence.json"
        run_command(["evidence", "--experiment", str(self._manifest_path(directory)), "--output", str(output)])
        self.assertTrue(output.is_file())
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["kind"], "experiment_evidence")

def test_live_review_bundle_keeps_manual_only_when_evidence_is_attached(self):
    bundle = build_live_review_bundle(..., experiment_evidence_path="reports/evidence.json", paper_operation_report_path="reports/paper.json")
    self.assertTrue(bundle["manual_only"])
    self.assertEqual(bundle["evidence_refs"]["experiment"], "reports/evidence.json")
```

- [ ] **Step 2: Verify the tests fail**

Run: `python -m unittest tests.test_experiments tests.test_quant_research_os`

Expected: FAIL because the `evidence` subcommand and evidence-reference fields do not exist.

- [ ] **Step 3: Add explicit CLI commands without changing existing command behavior**

```python
evidence_parser = subparsers.add_parser("evidence")
evidence_parser.add_argument("--experiment", required=True)
evidence_parser.add_argument("--output", required=True)

promotion_evidence_parser = subparsers.add_parser("promote-evidence")
promotion_evidence_parser.add_argument("--experiment", required=True)
promotion_evidence_parser.add_argument("--output", required=True)
```

`evidence` loads the manifest, runs the existing adapter once, and writes the evidence bundle. `promote-evidence` loads the baseline already declared by `evaluation.baseline`, uses the existing `evaluate_candidate`, includes the config diff, and writes the resulting evidence bundle. Keep `run`, `compare`, and `promote` output and return types unchanged.

- [ ] **Step 4: Add documentation to the canonical workflow**

Document these commands and their explicit non-goals:

```bash
python backtest/backtest_runner.py evidence --experiment experiments/trend_baseline.json --output /tmp/trend-evidence.json
python backtest/backtest_runner.py promote-evidence --experiment experiments/trend_paper_candidate.json --output /tmp/trend-promotion-evidence.json
```

State that artifacts support research and manual review only; a paper session still requires the normal fingerprint-matched approval result and live configuration never reads these artifacts.

- [ ] **Step 5: Run complete required verification**

Run: `python -m unittest tests.test_experiments tests.test_quant_research_os`

Expected: PASS.

Run: `python -m unittest tests.test_live`

Expected: PASS.

Run: `python -m compileall src tests`

Expected: exit 0.

Run: `python backtest/backtest_runner.py evidence --experiment experiments/trend_baseline.json --output /tmp/trend-evidence.json`

Expected: exit 0 and `/tmp/trend-evidence.json` contains `kind: "experiment_evidence"`.

- [ ] **Step 6: Commit**

```bash
git add src/trading_strategy/experiments/cli.py src/trading_strategy/experiments/live_review.py tests/test_experiments.py tests/test_quant_research_os.py docs/experiment_workflow.md
git commit -m "Export research operation evidence"
```

### Task 4: Review, document the decision, and publish only the scoped branch

**Files:**

- Modify: `.agents/current_targets.md`
- Modify: `.agents/current_decisions.md`
- Modify: `docs/restruct.md`

**Interfaces:**

- Documents the new report-only surface as research/paper observability, not as a strategy or live-execution feature.
- Records the three artifact schemas and their non-authority for runtime configuration.

- [ ] **Step 1: Add a current-target entry**

Record that evidence artifacts are a P2 research-operations capability and that generated output remains ignored/runtime-local.

- [ ] **Step 2: Add a decision-register constraint**

Add: “Evidence artifacts do not constitute paper approval, live approval, or runtime configuration authority.”

- [ ] **Step 3: Update module-boundary documentation**

Document `trading_strategy.experiments.operations` as an artifact builder with no exchange/runtime dependency.

- [ ] **Step 4: Review the exact diff and public boundary**

Run: `git diff --check`

Expected: no whitespace errors.

Run: `git diff --name-only origin/main...HEAD`

Expected: only the files listed in Tasks 1–4.

- [ ] **Step 5: Commit and publish the isolated branch**

```bash
git add .agents/current_targets.md .agents/current_decisions.md docs/restruct.md
git commit -m "Document research operation artifacts"
git push -u origin codex/quantmind-research-ops
```

