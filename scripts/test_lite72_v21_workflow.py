import json
import unittest
from copy import deepcopy

import lite72_v21_workflow as workflow


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(workflow.MANIFEST.read_text())

    def test_optional_live_check_retains_frozen_task_264(self):
        plan = workflow.make_plan(self.manifest, optional=True)
        self.assertEqual(plan['live_required'], [219])
        self.assertEqual(plan['optional_live_diagnostics'], [264])
        self.assertEqual(len(plan['frozen_required']), 71)
        self.assertIn(264, plan['frozen_required'])
        self.assertEqual(plan['required_task_count'], 72)

    def test_rejects_undeclared_endpoint(self):
        manifest = deepcopy(self.manifest)
        manifest['data_access']['required_live']['219']['endpoints'].append('https://example.org/')
        with self.assertRaisesRegex(ValueError, 'Endpoint scope'):
            workflow.make_plan(manifest)

    def test_optional_network_failure_is_not_a_reference_error_or_gate(self):
        plan = workflow.make_plan(self.manifest, optional=True)
        protocol = self.manifest['t1_protocol_sha256']
        incident = dict(task=264, stage='visualization', kind='upstream_transport_failure', recovered=False)
        report = dict(
            version=workflow.VERSION, t1_protocol_sha256=protocol, plan=plan, model_trials=0,
            scores_published=False, historical_scores_changed=False, default_ready=True,
            frozen=dict(checked=71, stages={
                s: dict(missing_inputs=[], reference_errors=[], diagnostic_errors=[],
                        function_only=[281] if s == 'processing' else []) for s in workflow.STAGES}),
            required_live=dict(task=219, passed=True, network_failures=[], stages={}),
            optional_live=dict(task=264, passed=False, network_failures=[incident],
                               stages={'visualization': {'reference_error': False}}),
            network_failures=[incident], required_reference_passes={'processing': 71, 'visualization': 72})
        summary = workflow.summarize(report, plan, protocol)
        self.assertTrue(summary['default_ready'])
        self.assertFalse(summary['optional_ps1_passed'])
        self.assertEqual(summary['live_reference_errors']['optional_264'], [])
        self.assertEqual(summary['network_failures'], [incident])


if __name__ == '__main__':
    unittest.main()
