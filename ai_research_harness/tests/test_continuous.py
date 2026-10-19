import json
import time
from pathlib import Path

import pytest
import yaml

from ai_research_harness import continuous as c
from ai_research_harness import managed
from ai_research_harness.sdk_adapter import sdk_codex_config


@pytest.fixture
def project(tmp_path, monkeypatch):
    roles = tmp_path / 'roles'
    roles.mkdir()
    (roles / 'sci.toml').write_text('name="sci"\ndeveloper_instructions="research"\n')
    for name in ['sci_core_contract.md', 'sci_ai_contract.md', 'sci_biomedical_contract.md']:
        (roles / name).write_text('contract')
    root = tmp_path / 'project'
    root.mkdir()
    (root / 'data.txt').write_text('real data')
    (root / 'seed.py').write_text('print("baseline")')
    (root / 'check.py').write_text('import json; print(json.dumps({"passed":True,"reason":"valid negative","valid_negative":True}))')
    monkeypatch.setattr(c, 'agent_directory', lambda: roles)
    monkeypatch.setattr(c, 'preflight', lambda: {'mocked_for_unit_test': True})
    task = {'version': 1, 'domains': ['ai'], 'objective': 'test real required artifacts',
            'require_review': False,
            'inputs': ['data.txt'], 'seed_files': ['seed.py'], 'frozen_files': ['check.py'],
            'artifacts': [{'path': 'result.txt'}, {'path': 'report.md'}],
            'acceptance_command': ['{python}', '{frozen}/check.py', '{candidate}', '{frozen}'],
            'limits': {'total_seconds': 120, 'attempt_seconds': 30, 'finalization_seconds': 5, 'max_attempts': 20}}
    (root / 'task.yaml').write_text(yaml.safe_dump(task))
    yield root
    for path in (root / '.ai_research/runs').glob('*/continuous.json'):
        for attempt in json.loads(path.read_text()).get('attempts', []):
            c.cleanup_auth(attempt)


def initialize(project):
    state = c.create(project, project / 'task.yaml', model='actual-parent', effort='ultra')
    root = c.state_path(project, state['run_id']).parent
    return root, state, c.task_at(root)


def outputs(root, attempt):
    candidate = root / 'attempts' / attempt['id'] / 'candidate'
    (candidate / 'result.txt').write_text('negative result with a measured effect')
    (candidate / 'report.md').write_text('valid negative result')
    return candidate


def test_contract_requires_frozen_checker_and_safe_paths():
    base = dict(domains=['biomedical'], objective='a biomedical negative result', frozen_files=['check.py'],
                artifacts=[{'path': 'table.tsv'}], acceptance_command=['{python}', '{frozen}/check.py'])
    assert c.ResearchTask(**base).limits.max_attempts == 20
    for patch in [dict(artifacts=[]), dict(frozen_files=[]), dict(domains=[]), dict(inputs=['../escape']),
                  dict(acceptance_command=['echo', 'passed']), dict(role='sci_memory_evolver'),
                  dict(limits={'max_attempts': 0}), dict(seed_files=['table.tsv'])]:
        with pytest.raises(ValueError):
            c.ResearchTask(**{**base, **patch})


def test_frozen_task_input_seed_and_role_changes_detected(project):
    root, state, task = initialize(project)
    c.verify_frozen(root, state)
    frozen = root / 'frozen/data.txt'
    frozen.write_text('changed')
    with pytest.raises(ValueError, match='frozen'):
        c.verify_frozen(root, state)


def test_original_input_change_detected(project):
    root, state, task = initialize(project)
    (project / 'data.txt').write_text('new input')
    with pytest.raises(ValueError, match='source input changed'):
        c.verify_frozen(root, state)


def test_attempt_21_cannot_start_and_outputs_are_not_inherited(project):
    root, state, task = initialize(project)
    first = c._new_attempt(root, state, task)
    outputs(root, first)
    state['current_attempt'] = first['id']
    for _ in range(19):
        attempt = c._new_attempt(root, state, task)
        assert not (root / 'attempts' / attempt['id'] / 'candidate/result.txt').exists()
    with pytest.raises(ValueError, match='attempt 21'):
        c._new_attempt(root, state, task)
    assert len(list((root / 'attempts').iterdir())) == 20


def test_all_required_artifacts_missing_or_stale_are_rejected(project):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    candidate = root / 'attempts' / attempt['id'] / 'candidate'
    (candidate / 'result.txt').write_text('partial')
    result = c.evaluate(root, state, attempt, task)
    assert not result['passed'] and 'MISSING: report.md' in result['reason']
    outputs(root, attempt)
    result = c.evaluate(root, state, attempt, task)
    assert result['passed'] and result['valid_negative']
    (candidate / 'result.txt').write_text('tampered after acceptance')
    stale = c.evaluate(root, state, attempt, task)
    assert not stale['passed'] and 'STALE_OUTPUTS' in stale['reason']


def test_negative_result_completes_and_bad_candidate_never_overwrites(project):
    root, state, task = initialize(project)
    first = c._new_attempt(root, state, task)
    outputs(root, first)
    task.minimum_attempts = 2
    state['status'] = 'running'
    accepted = c.evaluate(root, state, first, task)
    assert not c._commit_evaluation(root, state, first, accepted, task)
    assert state['current_attempt'] == first['id']
    second = c._new_attempt(root, state, task)
    assert not c._commit_evaluation(root, state, second, c.evaluate(root, state, second, task), task)
    assert state['current_attempt'] == first['id'] and (root / 'CURRENT').read_text().strip() == first['id']
    third = c._new_attempt(root, state, task)
    outputs(root, third)
    assert c._commit_evaluation(root, state, third, c.evaluate(root, state, third, task), task)
    assert state['status'] == 'complete'


def test_usage_notifications_and_recovery_are_deduplicated(project):
    _, state, _ = initialize(project)
    result = {'thread_id': 't', 'turn_id': 'u', 'usage': {'total': {'totalTokens': 100}, 'last': {'totalTokens': 10}}}
    c.register_usage(state, result)
    c.register_usage(state, result)
    assert state['usage_by_turn'] == {'t:u': {'totalTokens': 100}}
    c.register_usage(state, {'thread_id': 't', 'turn_id': 'v', 'usage': {'total': {'totalTokens': 150}}})
    assert state['usage_by_turn']['t:v']['totalTokens'] == 50


def test_usage_without_terminal_receipt_remains_partial_even_after_rejection(project):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    attempt.update(status='rejected', usage={'total': {'totalTokens': 100}})
    state['usage_by_turn'] = {'thread:turn': {'totalTokens': 100}}
    c.save_state(root, state)
    snapshot = c.status(project, state['run_id'])
    assert snapshot['usage_total']['totalTokens'] == 100
    assert snapshot['usage_completeness'] == 'partial'
    result = {**sdk_terminal('interrupted'), 'usage': attempt['usage']}
    (root / 'attempts' / attempt['id'] / 'runtime/result.json').write_text(json.dumps(result))
    assert c.status(project, state['run_id'])['usage_completeness'] == 'reported'
    attempt['review_input_sha256'] = {'seed.py': 'signed'}
    c.save_state(root, state)
    assert c.status(project, state['run_id'])['usage_completeness'] == 'partial'


def test_resume_does_not_reset_deadline_attempts_or_usage(project, monkeypatch):
    root, state, task = initialize(project)
    c._new_attempt(root, state, task)
    original_deadline = state['deadline_at']
    state['usage_by_turn'] = {'t:u': {'totalTokens': 5}}
    c.save_state(root, state)
    monkeypatch.setattr(c, 'unit_active', lambda unit: False)
    monkeypatch.setattr(c, 'service_command', lambda *args, **kwargs: ['true'])
    resumed = c.launch(project, state['run_id'], model='actual-parent', effort='ultra')
    assert resumed['deadline_at'] == original_deadline
    assert len(resumed['attempts']) == 1 and resumed['usage_by_turn']['t:u']['totalTokens'] == 5
    with pytest.raises(ValueError, match='original'):
        c.launch(project, state['run_id'], model='wrong-model', effort='ultra')
    resumed['deadline_at'] = time.time() - 1
    c.save_state(root, resumed)
    assert c.launch(project, state['run_id'], model='actual-parent', effort='ultra')['status'] == 'budget_exhausted'


def test_checker_and_artifacts_are_read_only_during_real_validation(project):
    checker = project / 'check.py'
    checker.write_text('''import pathlib,json,sys
checks={}
for name in [pathlib.Path(__file__), pathlib.Path(sys.argv[1])/'result.txt']:
 try:
  name.write_text('bad')
  checks[str(name)]=False
 except OSError:
  checks[str(name)]=True
print(json.dumps({'passed':all(checks.values()),'reason':'immutable evaluation','checks':checks}))
''')
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    result = c.evaluate(root, state, attempt, task)
    assert result['passed']
    c.verify_frozen(root, state)


def test_false_or_missing_json_and_nonzero_exit_cannot_pass(project):
    (project / 'check.py').write_text('import json,sys;print(json.dumps({"passed":True,"reason":"claimed pass"}));sys.exit(7)')
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    result = c.evaluate(root, state, attempt, task)
    assert not result['passed'] and result['exit_code'] != 0


def test_three_failed_attempts_with_changing_prose_are_stagnant(project):
    root, state, task = initialize(project)
    state['status'] = 'running'
    for i in range(3):
        attempt = c._new_attempt(root, state, task)
        outputs(root, attempt)
        (root / 'attempts' / attempt['id'] / 'candidate/report.md').write_text(f'changing prose {i}')
        c._commit_evaluation(root, state, attempt, {'passed': False, 'reason': 'same invalid result', 'artifacts': {'report': str(i)}}, task)
    assert state['stagnation'] == 3


def test_systemd_deadline_kills_hanging_detached_descendant_and_sandbox():
    result = managed.preflight()
    assert result['read_only_frozen_file'] and result['detached_descendant_terminated']


def test_research_only_enables_web_and_disables_nested_agents():
    research = sdk_codex_config(research=True)
    ordinary = sdk_codex_config()
    assert 'web_search="live"' in research.config_overrides
    assert 'features.multi_agent=false' in research.config_overrides
    assert 'agents.enabled=false' not in ordinary.config_overrides
    assert 'web_search="disabled"' in ordinary.config_overrides


def test_mechanical_pass_requires_actual_independent_review_when_requested(project):
    root, state, task = initialize(project)
    task.require_review = True
    state['status'] = 'running'
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    evaluation = c.evaluate(root, state, attempt, task)
    assert not c._commit_evaluation(root, state, attempt, evaluation, task)
    attempt['review'] = {'verdict': 'major', 'reason': 'unit error'}
    previous = state['current_attempt']
    assert not c._commit_evaluation(root, state, attempt, evaluation, task)
    assert state['current_attempt'] == previous
    attempt['review'] = {'verdict': 'pass', 'turn_id': 'review-turn'}
    assert c._commit_evaluation(root, state, attempt, evaluation, task)


def test_credentials_live_only_in_private_runtime_and_are_removed(project):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    auth = Path(attempt['auth_home'])
    assert auth.is_dir() and not auth.is_relative_to(project)
    assert not list(root.rglob('auth.json'))
    c.cleanup_auth(attempt)
    assert not auth.exists()


def test_explicit_budget_changes_are_allowed_only_in_frozen_new_task():
    limits = c.Limits(total_seconds=57600, attempt_seconds=7200, max_attempts=40)
    assert limits.max_attempts == 40


def test_recovered_acceptance_receipt_does_not_rerun_checker(project, monkeypatch):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    first = c.evaluate(root, state, attempt, task)
    monkeypatch.setattr(c, '_managed', lambda *args, **kwargs: pytest.fail('must not repeat an accepted check'))
    assert c.evaluate(root, state, attempt, task) == first


def test_invalid_checker_output_cannot_claim_completion(project):
    (project / 'check.py').write_text('print("PASS")')
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    assert not c.evaluate(root, state, attempt, task)['passed']


def test_child_service_is_bound_to_parent_lifetime(tmp_path):
    import subprocess
    import sys
    parent = managed.unit_name('parent-test')
    child = managed.unit_name('child-test')
    parent_process = subprocess.Popen(managed.service_command(parent, [sys.executable, '-c', 'import time;time.sleep(30)'], seconds=30), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    child_process = None
    try:
        deadline = time.monotonic() + 5
        while not managed.unit_active(parent) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert managed.unit_active(parent)
        child_process = subprocess.Popen(managed.service_command(child, [sys.executable, '-c', 'import time;time.sleep(30)'], seconds=30, parent_unit=parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 5
        while not managed.unit_active(child) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert managed.unit_active(child)
        managed.kill_unit(parent)
        child_process.wait(timeout=8)
        assert not managed.unit_active(child)
    finally:
        managed.kill_unit(child)
        managed.kill_unit(parent)
        parent_process.wait(timeout=8)
        managed.environment_file(parent).unlink(missing_ok=True)
        managed.environment_file(child).unlink(missing_ok=True)


def test_checker_stderr_is_preserved_without_corrupting_json(project):
    (project / 'check.py').write_text('import json,sys;print("diagnostic",file=sys.stderr);print(json.dumps({"passed":True,"reason":"checked"}))')
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    assert c.evaluate(root, state, attempt, task)['passed']
    assert 'diagnostic' in (root / 'attempts' / attempt['id'] / 'checker.stderr.log').read_text()


def test_resume_cannot_reset_two_failed_review_rounds(project):
    root, state, task = initialize(project)
    state.update(status='review_failed', review_count=2)
    c.save_state(root, state)
    with pytest.raises(ValueError, match='review rounds are exhausted'):
        c.launch(project, state['run_id'], model='actual-parent', effort='ultra')


def test_old_results_cannot_mask_changed_candidate_code(project):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    candidate = outputs(root, attempt)
    assert c.evaluate(root, state, attempt, task)['passed']
    (candidate / 'seed.py').write_text('print("different analysis without rerun")')
    result = c.evaluate(root, state, attempt, task)
    assert not result['passed'] and 'STALE_OUTPUTS' in result['reason']


def sdk_terminal(status='completed', thread='thread', turn='turn'):
    return {'status': status, 'thread_id': thread, 'turn_id': turn,
            'receipts': [{'kind': 'turn', 'authoritative': True, 'item_id': turn,
                          'status': status, 'details': {'source': 'turn/completed'}}]}


@pytest.mark.parametrize('payload', [None, {'status': 'failed', 'error': 'Python error'},
                                     {'status': 'completed', 'turn_id': 'invented', 'thread_id': 'invented'}])
def test_worker_without_sdk_terminal_receipt_cannot_complete_even_with_valid_artifacts(project, monkeypatch, payload):
    root, state, task = initialize(project)
    original = c._managed
    def injected(root, state, command, seconds, log, **kwargs):
        if 'ai_research_harness.continuous_worker' in command:
            attempt = state['attempts'][-1]
            outputs(root, attempt)
            if payload is not None:
                (root / 'attempts' / attempt['id'] / 'runtime/result.json').write_text(json.dumps(payload))
            return 137, 'worker terminated'
        return original(root, state, command, seconds, log, **kwargs)
    monkeypatch.setattr(c, '_managed', injected)
    result = c.run_loop(project, state['run_id'])
    assert result['status'] == 'blocked' and result['current_attempt'] is None
    assert not (root / 'CURRENT').exists()


def test_known_interrupted_sdk_receipt_is_distinct_from_unknown_remote_state():
    assert c.terminal_receipt(sdk_terminal('interrupted'))
    assert not c.terminal_receipt({'status': 'interrupted', 'turn_id': 't'})


def test_review_receipt_crash_window_reconciles_without_new_call(project, monkeypatch):
    root, state, task = initialize(project)
    task.require_review = True
    attempt = c._new_attempt(root, state, task)
    candidate = outputs(root, attempt)
    state['review_count'] = 1
    attempt['review_input_sha256'] = c.signatures(candidate)
    receipt = {**sdk_terminal(thread='fresh-review', turn='review-turn'),
               'decision': {'verdict': 'pass', 'reason': 'checked', 'issues': [], 'next_role': 'sci'},
               'usage': {'total': {'totalTokens': 7}}}
    (root / 'attempts' / attempt['id'] / 'runtime/review_result.json').write_text(json.dumps(receipt))
    monkeypatch.setattr(c, '_managed', lambda *a, **k: pytest.fail('review must not be called again'))
    review = c.review_candidate(root, state, attempt, task)
    assert review['verdict'] == 'pass' and state['review_count'] == 1
    assert state['usage_by_turn']['fresh-review:review-turn']['totalTokens'] == 7


def test_unreviewed_intermediate_candidate_does_not_update_current(project):
    root, state, task = initialize(project)
    task.require_review = True
    task.minimum_attempts = 2
    state['status'] = 'running'
    attempt = c._new_attempt(root, state, task)
    outputs(root, attempt)
    assert not c._commit_evaluation(root, state, attempt, c.evaluate(root, state, attempt, task), task)
    assert attempt['status'] == 'checked' and state['current_attempt'] is None
    assert not (root / 'CURRENT').exists()


def test_recovered_second_major_review_stops_without_a_new_candidate(project, monkeypatch):
    root, state, task = initialize(project)
    # Freeze the review-required task before constructing the crash window.
    source_task = yaml.safe_load((project / 'task.yaml').read_text())
    source_task['require_review'] = True
    (project / 'task.yaml').write_text(yaml.safe_dump(source_task))
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    candidate = outputs(root, attempt)
    c.evaluate(root, state, attempt, task)
    runtime = root / 'attempts' / attempt['id'] / 'runtime'
    (runtime / 'result.json').write_text(json.dumps(sdk_terminal()))
    attempt['review_input_sha256'] = c.signatures(candidate)
    state['review_count'] = 2
    (runtime / 'review_result.json').write_text(json.dumps({**sdk_terminal(thread='review', turn='review-turn'),
        'decision': {'verdict': 'major', 'reason': 'still an invalid unit', 'issues': ['unit'], 'next_role': 'sci'}}))
    c.save_state(root, state)
    monkeypatch.setattr(c, '_managed', lambda *a, **k: pytest.fail('recovery must not start another worker'))
    result = c.run_loop(project, state['run_id'])
    assert result['status'] == 'review_failed' and result['review_count'] == 2
    assert len(result['attempts']) == 1 and result['current_attempt'] is None


@pytest.mark.parametrize('action', ['needs_decision', 'blocked'])
def test_recovery_honors_durable_boundary_decision_without_starting_worker(project, monkeypatch, action):
    root, state, task = initialize(project)
    attempt = c._new_attempt(root, state, task)
    result = {**sdk_terminal(), 'decision': {'action': action, 'reason': 'scope or dependency unresolved', 'next_role': 'sci'}}
    (root / 'attempts' / attempt['id'] / 'runtime/result.json').write_text(json.dumps(result))
    c.save_state(root, state)
    monkeypatch.setattr(c, '_managed', lambda *a, **k: pytest.fail('recovery must honor the boundary before any new call'))
    recovered = c.run_loop(project, state['run_id'])
    assert recovered['status'] == action and len(recovered['attempts']) == 1
