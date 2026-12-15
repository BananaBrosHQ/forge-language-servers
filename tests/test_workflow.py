import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/publish-packs.yml").read_text()


class PublishWorkflowTests(unittest.TestCase):
    def test_all_six_targets_build_on_push_pull_request_and_manual_release(self):
        for trigger in ("push:", "pull_request:", "workflow_dispatch:"):
            with self.subTest(trigger=trigger):
                self.assertIn(trigger, WORKFLOW)

        targets = set(re.findall(r"^\s+- target: ([a-z0-9-]+)$", WORKFLOW, re.MULTILINE))
        self.assertEqual(
            targets,
            {
                "linux-x64", "linux-arm64", "macos-x64", "macos-arm64",
                "windows-x64", "windows-arm64",
            },
        )

    def test_release_job_runs_only_for_manual_dispatch(self):
        publish_job = re.search(
            r"(?ms)^  publish:\n(.*?)(?=^  [A-Za-z0-9_-]+:|\Z)", WORKFLOW
        )
        self.assertIsNotNone(publish_job)
        self.assertRegex(
            publish_job.group(1),
            r"(?m)^    if: github\.event_name == 'workflow_dispatch'$",
        )

    def test_manifest_arguments_are_part_of_the_python_command(self):
        self.assertRegex(
            WORKFLOW,
            r"(?m)^          python scripts/create_manifest\.py \\\n"
            r"            --release-version \"\$RELEASE_VERSION\" \\\n"
            r"            --index dist/build-index\.json \\\n"
            r"            --asset-dir dist \\\n"
            r"            --output dist/manifest\.json$",
        )

    def test_native_pack_build_receives_the_github_api_token(self):
        self.assertRegex(
            WORKFLOW,
            r"(?ms)^      - name: Download and package this native target\n"
            r"        env:\n"
            r"          GITHUB_TOKEN: \$\{\{ github\.token \}\}\n"
            r"        run: python scripts/build_native_packs\.py",
        )

    def test_windows_arm64_uses_a_runner_with_native_visual_studio_tools(self):
        self.assertRegex(
            WORKFLOW,
            r"(?m)^          - target: windows-arm64\n"
            r"            runner: windows-11-vs2026-arm$",
        )


if __name__ == "__main__":
    unittest.main()
