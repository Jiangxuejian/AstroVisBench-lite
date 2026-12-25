#!/usr/bin/env python3
"""Print the v2.1 task plan or summarize a prepared operator's preflight."""
import argparse
import json
from pathlib import Path
from uuid import UUID

import live_hcv_v3 as hcv
import live_ps1_crab as ps1
from select_lite72_subset import sha256

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'docs/data/lite72-frozen-first-v2.1.json'
VERSION = 'lite72-frozen-first-v2.1'
STAGES = ('processing', 'visualization')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def make_plan(manifest, *, optional=False):
    require(manifest['suite'] == VERSION and manifest['task_count'] == 72
            and manifest['stage_count'] == 144, 'Wrong Lite-72 version or task count')
    tasks = manifest['tasks']
    indices = [task['index_1based'] for task in tasks]
    uids = {UUID(task['uid']) for task in tasks}
    require(indices == sorted(set(indices)) and len(indices) == len(uids) == 72
            and all(type(index) is int and 1 <= index <= 432 for index in indices),
            'Invalid task indices or UIDs')
    require({219, 251, 264} <= set(indices) and 253 not in indices, 'Unexpected task roster')
    policy = manifest['data_access']
    require(policy['default'] == 'frozen' and policy['network_failures'] == 'infrastructure_only'
            and set(policy['required_live']) == {'219'} and set(policy['optional_live']) == {'264'},
            'Unexpected live-data mode')
    hcv_rule, ps1_rule = policy['required_live']['219'], policy['optional_live']['264']
    require(hcv_rule['fallback_to_cached_answer'] is False
            and ps1_rule['replaces_default_result'] is False
            and ps1_rule['mode'] == 'separate_diagnostic', 'Optional or fallback policy changed')
    for rule, module in ((hcv_rule, hcv), (ps1_rule, ps1)):
        require(set(rule['endpoints']) == {'https://' + module.HOST + path for path in module.PATHS},
                'Endpoint scope does not match the broker')
    return dict(version=VERSION, frozen_required=[i for i in indices if i != 219],
                live_required=[219], optional_live_diagnostics=[264] if optional else [],
                required_task_count=72)


def summarize(report, plan, protocol_sha256):
    require(report['version'] == VERSION and report['t1_protocol_sha256'] == protocol_sha256,
            'Preflight version or T1 protocol differs from the plan')
    for key, value in plan.items():
        require(report['plan'].get(key) == value, f'Preflight does not match the plan: {key}')
    require(report['model_trials'] == 0 and report['scores_published'] is False
            and report['historical_scores_changed'] is False, 'Expected a reference-only report')
    require(report['frozen']['checked'] == 71 and report['required_live']['task'] == 219,
            'Wrong frozen task count or required live task')
    optional = report['optional_live']
    require(bool(optional) == bool(plan['optional_live_diagnostics'])
            and (not optional or optional['task'] == 264), 'Optional evidence does not match the plan')
    network = report['required_live']['network_failures'] + (optional['network_failures'] if optional else [])
    require(report['network_failures'] == network, 'Network incident ledger does not match stage records')
    for live, task in ((report['required_live'], 219), (optional, 264)):
        if live is not None:
            require(all(row['task'] == task for row in live['network_failures']),
                    'Inconsistent network incident task')
    frozen = report['frozen']['stages']
    missing = {stage: frozen[stage]['missing_inputs'] for stage in STAGES}
    reference_errors = {stage: frozen[stage]['reference_errors'] for stage in STAGES}
    diagnostics = {stage: frozen[stage]['diagnostic_errors'] for stage in STAGES}
    live_errors = {stage: sorted(s for s, row in record['stages'].items() if row['reference_error'])
                   for stage, record in [('required_219', report['required_live']),
                                         ('optional_264', optional)] if record}
    live_diagnostics = {str(r['task']): r['diagnostic_error'] for r in
                        (report['required_live'], optional) if r and 'diagnostic_error' in r}
    ready = (report['required_live']['passed']
             and report['required_reference_passes'] == {'processing': 71, 'visualization': 72}
             and frozen['processing']['function_only'] == [281]
             and not any((*missing.values(), *reference_errors.values(), *diagnostics.values())))
    require(ready == report['default_ready'], 'Inconsistent required reference verdict')
    return dict(version=VERSION, default_ready=ready, reference_passes=report['required_reference_passes'],
                function_only=frozen['processing']['function_only'], missing_inputs=missing,
                frozen_reference_errors=reference_errors, live_reference_errors=live_errors,
                diagnostic_errors=diagnostics, live_diagnostic_errors=live_diagnostics, network_failures=network,
                optional_ps1_passed=optional['passed'] if optional else None,
                historical_scores_changed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-ps1-live', action='store_true', help='Ask for a separate Task 264 diagnostic')
    parser.add_argument('--check-report', type=Path, help='Read an existing operator preflight-report.json')
    args = parser.parse_args()
    try:
        manifest = json.loads(MANIFEST.read_text())
        require(sha256(ROOT/'submission/t1_protocol.json') == manifest['t1_protocol_sha256'],
                'T1 protocol checksum mismatch')
        require(sha256(ROOT/'exec_bench.py') == manifest['executor_sha256'], 'Upstream executor checksum mismatch')
        plan = make_plan(manifest, optional=args.with_ps1_live)
        result = plan
        if args.check_report:
            report = json.loads(args.check_report.read_text())
            require(report['frozen']['input_snapshot_sha256'] == manifest['offline_input_manifest_sha256'],
                    'Wrong frozen input snapshot')
            result = summarize(report, plan, manifest['t1_protocol_sha256'])
        print(json.dumps(result, indent=2))
        return 1 if args.check_report and not result['default_ready'] else 0
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
