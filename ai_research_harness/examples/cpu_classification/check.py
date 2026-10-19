"""Frozen independent evaluator: refit the declared candidate and verify bytes."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

candidate, frozen = map(Path, sys.argv[1:3])
checks = {}
try:
    def read(name):
        values = np.genfromtxt(frozen / 'data' / f'{name}.csv', delimiter=',', skip_header=1)
        return values[:, 1:-1], values[:, -1].astype(int), values[:, 0].astype(int)
    X_train, y_train, train_ids = read('train')
    X_val, y_val, val_ids = read('validation')
    X_test, y_test, test_ids = read('test')
    checks['disjoint_fixed_split'] = not (set(train_ids) & set(val_ids) or set(train_ids) & set(test_ids) or set(val_ids) & set(test_ids))
    reported = json.loads((candidate / 'result/metrics.json').read_text())
    C = reported['C']
    checks['declared_candidate'] = C in [0.01, 0.1, 1.0, 10.0, 100.0]
    if not checks['declared_candidate']:
        raise ValueError('unsupported candidate parameter')
    baseline = DummyClassifier(strategy='most_frequent').fit(X_train, y_train)
    model = make_pipeline(StandardScaler(), LogisticRegression(C=C, random_state=19, max_iter=2000)).fit(X_train, y_train)
    with (candidate / 'result/predictions.csv').open() as handle:
        rows = list(csv.DictReader(handle))
    checks['complete_unique_test_units'] = [int(row['sample_id']) for row in rows] == test_ids.tolist()
    checks['baseline_predictions'] = [int(row['baseline']) for row in rows] == baseline.predict(X_test).tolist()
    checks['candidate_predictions'] = [int(row['candidate']) for row in rows] == model.predict(X_test).tolist()
    expected = {'n_train': len(y_train), 'n_validation': len(y_val), 'n_test': len(y_test),
        'baseline_validation_accuracy': accuracy_score(y_val, baseline.predict(X_val)),
        'candidate_validation_accuracy': accuracy_score(y_val, model.predict(X_val)),
        'candidate_validation_balanced_accuracy': balanced_accuracy_score(y_val, model.predict(X_val))}
    checks['reported_metrics'] = all(abs(reported[key] - value) < 1e-10 for key, value in expected.items())
    report = (candidate / 'result/report.md').read_text()
    checks['report_has_verified_values'] = all(f'{expected[key]:.6f}' in report for key in ['baseline_validation_accuracy', 'candidate_validation_accuracy'])
    metrics = {'baseline_test_accuracy': accuracy_score(y_test, baseline.predict(X_test)),
               'candidate_test_accuracy': accuracy_score(y_test, model.predict(X_test)), **expected}
    passed = all(checks.values())
    print(json.dumps({'passed': passed, 'reason': 'frozen split, independent refit, predictions and report agree' if passed else 'independent verification failed',
        'checks': checks, 'metrics': metrics, 'valid_negative': metrics['candidate_test_accuracy'] <= metrics['baseline_test_accuracy']}))
    sys.exit(0 if passed else 1)
except Exception as exc:
    print(json.dumps({'passed': False, 'reason': str(exc), 'checks': checks}))
    sys.exit(1)
