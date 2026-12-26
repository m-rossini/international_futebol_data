import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile


class ResultsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / "data"
        self.data.mkdir()
        module = runpy.run_path(str(Path(__file__).with_name("deploy-results.py")))
        self.deploy = module["deploy"]
        self.receive = module["receive"]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name in module["FILES"]:
                (self.data / name).write_bytes(b"old")
                archive.writestr(name, b"new")
        self.payload = buffer.getvalue()
        self.verify = Mock()
        self.commands = Mock()
        self.download = Mock(side_effect=self.fetch)
        overrides = patch.dict(
            self.deploy.__globals__,
            ROOT=self.root,
            verify=self.verify,
            download=self.download,
            subprocess=self.commands,
        )
        overrides.start()
        self.addCleanup(overrides.stop)

    def fetch(self, url):
        if url.endswith("latest"):
            return json.dumps({"tag_name": "data-" + "a" * 40}).encode()
        if url.endswith("SHA256SUMS"):
            return (hashlib.sha256(self.payload).hexdigest() + "  results.zip").encode()
        return self.payload

    def test_same_size_update_then_noop(self):
        self.deploy()
        self.assertEqual((self.data / "results.csv").read_bytes(), b"new")
        calls = self.commands.run.call_args_list
        self.assertEqual(
            [c.args[0][0:2] for c in calls],
            [["podman", "exec"], ["podman", "restart"], ["ssh", "-oBatchMode=yes"]],
        )
        self.assertEqual(calls[-1].kwargs["input"], self.payload)
        self.commands.reset_mock()
        self.deploy()
        self.commands.run.assert_not_called()

    def test_failed_dev_rolls_back_and_blocks_production(self):
        self.verify.side_effect = [None, RuntimeError("bad summary"), None]
        with self.assertRaisesRegex(RuntimeError, "bad summary"):
            self.deploy()
        for path in self.data.iterdir():
            self.assertEqual(path.read_bytes(), b"old")
        self.assertTrue(
            all(c.args[0][0] == "podman" for c in self.commands.run.call_args_list)
        )
        self.assertFalse((self.root / ".results-deployed").exists())

    def test_failed_ssh_retries_without_restarting_dev(self):
        self.commands.run.side_effect = [None, None, RuntimeError("ssh")]
        with self.assertRaisesRegex(RuntimeError, "ssh"):
            self.deploy()
        self.commands.reset_mock(side_effect=True)
        self.deploy()
        self.commands.run.assert_called_once()
        self.assertEqual(self.commands.run.call_args.args[0][0], "ssh")

    def test_restricted_production_key(self):
        for command in ("", "id", "deploy-results data-" + "b" * 40):
            with self.assertRaises(SystemExit):
                self.receive(command, io.BytesIO(self.payload))
        self.receive("check-results", io.BytesIO())
        self.verify.assert_called_once_with("docker")
        command = "deploy-results data-" + "a" * 40
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.receive(command, io.BytesIO(b"not from GitHub"))
        self.commands.run.assert_not_called()
        self.receive(command, io.BytesIO(self.payload))
        self.assertEqual(
            self.commands.run.call_args.args[0], ["docker", "restart", "futebol-api"]
        )

    def test_checksum_failure_stops_before_changes(self):
        self.download.side_effect = [self.fetch("latest"), self.payload, b"bad"]
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.deploy()
        self.commands.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
