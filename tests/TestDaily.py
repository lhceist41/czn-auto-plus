"""Check that Daily runs each switched-on job once, and that no job can take the rest of the day down with it.

The screen helpers and the Garden Cafe are here too, since every Daily job gets to its screen through them.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from ok import TaskDisabledException  # noqa: E402

from src.en import daily  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402


def job(key, outcome, ran):
    """Build a stand-in job.

    Args:
        key: The job's setting name.
        outcome: The summary it returns, or an exception it raises.
        ran: The list its key is added to when it runs.

    Returns:
        A `Job`.
    """
    def run(task):
        ran.append(key)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return daily.Job(key, run)


class TestDailyMode(unittest.TestCase):

    def run_day(self, *outcomes, switched_off=()):
        """Run a day of stand-in jobs named "job 0", "job 1" and so on.

        Args:
            outcomes: What each job returns or raises, in order.
            switched_off: The keys of the jobs whose switch is off.

        Returns:
            A `(task, ran)` pair: the mode after its run, and the keys of the jobs that ran.
        """
        ran = []
        jobs = [job(f"job {number}", outcome, ran) for number, outcome in enumerate(outcomes)]
        task = daily.DailyMode(SimpleNamespace(scene=None), None)
        task.config = {entry.key: entry.key not in switched_off for entry in jobs}
        self.task, self.ran = task, ran
        with (mock.patch.object(daily, "JOBS", jobs), mock.patch.object(task, "disable") as self.disable,
              mock.patch.object(task, "log_error"), mock.patch.object(daily, "give_up") as self.give_up):
            task.run()
        return task, ran

    def test_one_failed_job_does_not_end_the_day(self):
        for error in (JobFailed("x"), ValueError("x")):
            with self.subTest(error=type(error).__name__):
                task, ran = self.run_day(error, "ok")
                self.assertEqual(["job 0", "job 1"], ran)
                self.assertEqual(("Failed: x", "ok"), (task.info["job 0"], task.info["job 1"]))
                self.disable.assert_called_once_with()
                self.give_up.assert_not_called()

    def test_stop_ends_the_day(self):
        with self.assertRaises(TaskDisabledException):
            self.run_day(TaskDisabledException(), "ok")
        self.assertEqual(["job 0"], self.ran)

    def test_a_job_switched_off_is_not_run(self):
        _, ran = self.run_day("ok", "ok", switched_off=("job 0",))
        self.assertEqual(["job 1"], ran)

    def test_a_day_where_nothing_worked_ends_as_failed(self):
        # Done would tell the user their claims are in. Both ways of doing nothing have to say so.
        for switched_off in ((), ("job 0",)):
            with self.subTest(switched_off=switched_off):
                self.run_day(JobFailed("x"), switched_off=switched_off)
                self.give_up.assert_called_once()


if __name__ == "__main__":
    unittest.main()
