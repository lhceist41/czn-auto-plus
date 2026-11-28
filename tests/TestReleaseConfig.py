"""Check the release files keep every installed copy on this fork's update line.

pyappify re-reads `pyappify.yml` from the checked-out code on every start and follows the newest tag on origin, so
one wrong line from an upstream merge, or an unpinned build step, moves every player on auto-update to someone
else's code for good. The files are read as text, since no YAML parser is a project dependency.
"""

import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

CANONICAL_URL = "https://github.com/lhceist41/czn-auto-plus.git"

# Every config line of pyappify.yml, in order. `name` keys the installer identity (install folder, uninstall entry,
# shortcuts), so it differs from upstream's and must never change once players have installed it.
EXPECTED_MANIFEST = [
    'name: "czn-auto-plus"',
    'icon: "icons/icon.ico"',
    "uac: true",
    "profiles:",
    '  - name: "en"',
    f'    git_url: "{CANONICAL_URL}"',
    "    admin: true",
    '    main_script: "main.py"',
    '    requires_python: "3.12"',
    '    requirements: "requirements.txt"',
    "    use_pythonw: true",
    "    show_add_defender: true",
]

PINNED_ACTIONS = {
    "actions/checkout",
    "actions/setup-python",
    "ok-oldking/pyappify-action",
    "softprops/action-gh-release",
}

VERSION_PATTERN = r"(0|[1-9]\d{0,2})\.(0|[1-9]\d*)\.(0|[1-9]\d*)"

GUARD_STEPS = [
    "Settle the tag",
    "Take the release notes from CHANGELOG.md",
    "Check pyappify.yml points at this fork",
    "Check every tag on origin stays on this fork's update line",
    "Check the launcher tag still points at the pinned commit",
]


def read_lines(relative_path):
    """Read a repository file as lines without their line endings.

    Args:
        relative_path: Path from the repository root.

    Returns:
        The file's lines, the same whether the checkout uses LF or CRLF.
    """
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8").splitlines()


def workflow_steps():
    """Split the release workflow into its steps.

    Returns:
        A list of (first line, block) pairs, one per step, where block holds every line of the step.
    """
    steps = []
    for line in read_lines(".github/workflows/release-en.yml"):
        if re.match(r"^      - ", line):
            steps.append([line])
        elif steps and (not line.strip() or line.startswith("        ")):
            steps[-1].append(line)
    return [(block[0], block) for block in steps]


# The only push the build makes: the release tag, once every guard has passed.
ALLOWED_PUSHES = ["git push origin $env:TAG"]
# `git`, any options such as `-c key=value` or `-C path`, then the verb, within one command of a line.
GIT_COMMIT = re.compile(r"\bgit\b[^&|;]*?(?<![\w$.-])commit\b")
GIT_PUSH = re.compile(r"\bgit\b[^&|;]*?(?<![\w$.-])push\b[^&|;]*")


def git_writes(lines):
    """Find every git commit and git push a workflow's lines run.

    Args:
        lines: The workflow's lines.

    Returns:
        `(commits, pushes)`, each command as written up to its verb or the end of the command. Comments are skipped, and quoted text is a
        message, as the warning that tells the user how to remove a tag.
    """
    commands = [re.sub(r'"[^"]*"', '""', line) for line in lines if not line.strip().startswith("#")]
    commits = [found.group().strip() for line in commands for found in GIT_COMMIT.finditer(line)]
    pushes = [found.group().strip() for line in commands for found in GIT_PUSH.finditer(line)]
    return commits, pushes


def step_named(name):
    """Find one workflow step by its name.

    Args:
        name: The step's `name:` value.

    Returns:
        The step's lines.
    """
    matches = [block for first, block in workflow_steps() if first.strip() == f"- name: {name}"]
    if len(matches) != 1:
        raise AssertionError(f"expected one step named {name!r}, found {len(matches)}")
    return matches[0]


class TestPyappifyManifest(unittest.TestCase):

    def test_config_lines_are_exactly_this_forks(self):
        lines = [line.rstrip() for line in read_lines("pyappify.yml")]
        config = [line for line in lines if line.strip() and not line.lstrip().startswith("#")]
        self.assertEqual(config, EXPECTED_MANIFEST)

    def test_git_url_is_the_canonical_url_exactly(self):
        urls = re.findall(r"git_url:\s*\"([^\"]+)\"", "\n".join(read_lines("pyappify.yml")))
        self.assertEqual(urls, [CANONICAL_URL])
        self.assertEqual(CANONICAL_URL, "https://github.com/lhceist41/czn-auto-plus.git")


class TestLocalRelease(unittest.TestCase):

    def test_every_project_url_is_ours(self):
        text = "\n".join(read_lines("local_release.ps1"))
        project_urls = []
        for owner, repo in re.findall(r"https?://github\.com/([\w.-]+)/([\w-]+(?:\.[\w-]+)*)", text, re.IGNORECASE):
            if repo.lower().endswith(".git"):
                repo = repo[:-4]
            if owner.lower() in ("steve1316", "lhceist41", "baoxin1100") or "czn" in repo.lower():
                project_urls.append((owner, repo))
        self.assertGreaterEqual(len(project_urls), 2)
        for owner, repo in project_urls:
            self.assertEqual((owner, repo), ("lhceist41", "czn-auto-plus"))

    def test_it_stops_before_doing_anything(self):
        lines = read_lines("local_release.ps1")
        start = lines.index("param(")
        end = lines.index(")", start)
        code = [line for line in lines[end + 1:] if line.strip() and not line.lstrip().startswith("#")]
        self.assertRegex(code[0], r"^Write-Host '.*only through the release workflow")
        self.assertEqual(code[1], "exit 1")


class TestReleaseWorkflow(unittest.TestCase):

    def test_every_action_is_pinned_to_a_commit(self):
        uses = [re.sub(r"\s+#.*$", "", line.split("uses:", 1)[1]).strip()
                for line in read_lines(".github/workflows/release-en.yml") if re.match(r"^\s*(- )?uses:", line)]
        for value in uses:
            self.assertRegex(value, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
        self.assertTrue(PINNED_ACTIONS <= {value.split("@")[0] for value in uses})

    def test_build_seeds_the_released_tag_with_a_pinned_launcher(self):
        build = [line.strip() for line in step_named("Build")]
        self.assertIn("app_version: ${{ env.TAG }}", build)
        self.assertIn("version: ${{ env.PYAPPIFY_VERSION }}", build)
        text = "\n".join(read_lines(".github/workflows/release-en.yml"))
        launcher = re.search(r"^      PYAPPIFY_VERSION: 'v(\d+)\.(\d+)\.(\d+)'$", text, re.MULTILINE)
        self.assertIsNotNone(launcher)
        self.assertGreaterEqual(tuple(int(part) for part in launcher.groups()), (1, 2, 4))
        self.assertRegex(text, r"(?m)^      PYAPPIFY_COMMIT: '[0-9a-f]{40}'$")

    def test_version_is_required_semver(self):
        text = "\n".join(read_lines(".github/workflows/release-en.yml"))
        self.assertIn(f"      VERSION_PATTERN: '{VERSION_PATTERN}'", text)
        self.assertIn("'^' + $env:VERSION_PATTERN + '$'", "\n".join(step_named("Settle the tag")))
        self.assertRegex(text, r"(?m)^      version:\n        description: .*\n        required: true$")
        self.assertNotIn("inputs.prerelease", text)
        self.assertNotIn("yyyy.MMdd", text)

    def test_version_pattern_refuses_upstream_shapes(self):
        pattern = re.compile(r"^" + VERSION_PATTERN + r"$", re.ASCII)
        for version in ("1.0.0", "0.1.0", "1.10.0", "999.0.12"):
            self.assertRegex(version, pattern)
        for version in ("2026.1125.1", "1.01.0", "01.0.0", "1.0", "1.0.0.1", "1.0.0-beta.1", "v1.0.0"):
            self.assertNotRegex(version, pattern)

    def test_release_body_is_the_curated_changelog_section(self):
        release = [line.strip() for line in step_named("Release")]
        self.assertIn("generate_release_notes: false", release)
        self.assertIn("prerelease: false", release)
        self.assertIn("body_path: ${{ env.RELEASE_NOTES }}", release)

    def test_guards_run_before_the_tag_push(self):
        names = [first.strip()[len("- name: "):] for first, _ in workflow_steps() if first.strip().startswith("- name: ")]
        push = names.index("Create and push the tag")
        for guard in GUARD_STEPS:
            self.assertLess(names.index(guard), push, guard)

    def test_tag_guard_reads_every_tag_on_origin(self):
        guard = [line.strip() for line in step_named("Check every tag on origin stays on this fork's update line")]
        self.assertIn("$listing = git ls-remote --tags origin", guard)

    def test_the_build_never_commits_and_pushes_only_the_tag(self):
        # An upstream merge brings workflow steps in without a conflict, and a step that commits and pushes lands unreviewed on master.
        text = "\n".join(read_lines(".github/workflows/release-en.yml"))
        self.assertNotIn("launcher/", text)
        self.assertNotIn("dry_run", text)
        commits, pushes = git_writes(read_lines(".github/workflows/release-en.yml"))
        self.assertEqual([], commits)
        self.assertEqual(ALLOWED_PUSHES, pushes)

    def test_a_commit_or_push_written_with_options_before_the_verb_is_still_seen(self):
        lines = ['          git -c user.name=x commit -am "launcher"', "          git -C build -c k=v push origin HEAD:master",
                 '          git tag -a $env:TAG -m "$subject" HEAD && git push origin $env:TAG',
                 '          Write-Host "Remove it with: git push --delete origin $env:TAG"', '          $text = git show "$commit^{commit}:pyappify.yml"']
        commits, pushes = git_writes(lines)
        self.assertEqual(["git -c user.name=x commit"], commits)
        self.assertEqual(["git -C build -c k=v push origin HEAD:master", *ALLOWED_PUSHES], pushes)


class TestTrackedFiles(unittest.TestCase):

    def test_no_launcher_folder_and_no_exe_is_tracked(self):
        # A player's install is a clone of this repository, so a tracked launcher would sit in every install folder.
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
        self.assertTrue(listed and any(path == "pyappify.yml" for path in listed))
        self.assertEqual([], [path for path in listed if path.startswith("launcher/") or path.lower().endswith(".exe")])


if __name__ == "__main__":
    unittest.main()
