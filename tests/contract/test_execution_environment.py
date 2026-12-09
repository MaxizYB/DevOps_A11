import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from a11_devops.draft import execution


class ExecutionHandoffTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.job = 'job-' + 'c' * 32
        self.image = 'sha256:' + 'a' * 64
        self.record = dict(trace_id='trace-A', image_id=self.image,
                           runtime=str(self.root), project_profile='teaching')
        self.data = dict(self.record, job_id=self.job, project=str(self.root/'base-project'),
                         out=str(self.root/'baseline-full'))
        (self.root/'base-project').mkdir()

    def test_role_can_only_mount_its_registered_snapshot(self):
        _, paths = execution.worker_paths('buildchecker', self.data, self.record)
        self.assertEqual(paths, [(self.root/'base-project', 'ro')])
        for changes in (dict(image_id=None), dict(image_id='latest'), dict(image_id='sha256:'+'b'*64),
                        dict(trace_id='trace-B'), dict(project_profile='cjson'),
                        dict(out=str(self.root.parent/'baseline-full')), dict(project='/other/base-project')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                execution.worker_paths('buildchecker', dict(self.data, **changes), self.record)

    def test_job_cannot_reuse_another_verified_registration(self):
        with patch.object(execution, 'REGISTRY', self.root/'private'):
            execution.register(self.data, self.image, self.root)
            self.assertEqual(json.loads(execution.registration(self.job).read_text()), self.record)
            with self.assertRaisesRegex(ValueError, 'different'):
                execution.register(self.data, 'sha256:'+'d'*64, self.root)
            with self.assertRaises(FileNotFoundError):
                execution.execute('buildchecker', dict(self.data, job_id='job-'+'d'*32))

    def test_role_refuses_missing_environment_before_contacting_engine(self):
        for data in ({}, {'image_id': 'project:latest'}):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, 'image_id'):
                execution.request_execution('buildchecker', data)
