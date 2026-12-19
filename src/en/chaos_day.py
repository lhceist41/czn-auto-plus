"""Count the Chaos runs finished since the game's daily reset, so Story hands a chapter's Chaos stage over only below the player's limit.

Chaos counts its runs per start only, and every start sets that count back to 0, so a run Story hands over would never see the
runs played earlier that day. This count lives in a file under `data/` (in `.gitignore`), carries across modes and restarts of the
app, and starts over at the daily reset.
"""

import json
import os
import threading
from contextlib import suppress
from datetime import date, datetime, timedelta, timezone

from ok import Logger

from src.en.handlers import insert_before, register

logger = Logger.get_logger(__name__)

CHAOS_MODE = "ChaosMode"
STORY_MODE = "StoryMode"
# Story's setting, an English key with its `ok.po` entry like Daily's own.
LIMIT_SETTING = "Daily Chaos Run Limit"
LIMIT_DESCRIPTION = ("Story hands a chapter's Chaos stage to Chaos mode only while fewer Chaos runs than this have finished since the "
                     "daily reset, counting every Chaos run the bot finished. At the limit Story stops on the stage with nothing pressed. "
                     "0 means no limit.")
COUNT_FILE = os.path.join("data", "chaos_runs.json")
# The game's daily reset, as an offset into the UTC day: the in-game notices give 18:00 UTC for the attendance check-ins.
RESET_UTC = timedelta(hours=18)
ROUNDS = "total_rounds"
# Parked on the Chaos task: the run count of its last pass, so a rise is counted once, and the run count of a rise not yet
# written, so its warning comes once.
SEEN = "_en_chaos_day_seen"
PENDING = "_en_chaos_day_pending"
# A stop from the app's window can look at the run count while the run loop does.
_counting = threading.Lock()

_patched = False


def game_day(now=None):
    """Name the game day a moment falls in.

    Args:
        now: An aware datetime, the current time when None.

    Returns:
        The UTC date the game day started on, as `YYYY-MM-DD`.
    """
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return (moment - RESET_UTC).date().isoformat()


def load(path=None, now=None):
    """Read the count file.

    Args:
        path: The file, `COUNT_FILE` when None.
        now: The current time, for tests.

    Returns:
        The record, `{}` when there is no file yet, or None when the file is there but cannot be read as a count. A day
        written any other way than `YYYY-MM-DD`, or later than the current game day, cannot be read: taken as an earlier
        day, it would read as no runs.
    """
    path = path or COUNT_FILE
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("day"), str):
        return None
    try:
        day = date.fromisoformat(data["day"])
    except ValueError:
        return None
    if day.isoformat() != data["day"] or day > date.fromisoformat(game_day(now)):
        return None
    runs = data.get("runs")
    return data if isinstance(runs, int) and not isinstance(runs, bool) and runs >= 0 else None


def runs_today(path=None, now=None):
    """Count the Chaos runs finished in the current game day.

    Args:
        path: The count file, `COUNT_FILE` when None.
        now: The current time, for tests.

    Returns:
        The count, or None when the file cannot be read.
    """
    record = load(path, now)
    if record is None:
        return None
    return record["runs"] if record.get("day") == game_day(now) else 0


def note_finished(count, path=None, now=None, warn=True):
    """Add finished runs to the current game day's count, through a file beside it so a failed write leaves the old one.

    A file that cannot be read is left as it is: written over, it would restart the day's count below the runs played.

    Args:
        count: How many runs finished.
        path: The count file, `COUNT_FILE` when None.
        now: The current time, for tests.
        warn: Whether a count left unwritten is logged.

    Returns:
        True once the count is written, False when it is not, so the caller can try again.
    """
    path = path or COUNT_FILE
    record = load(path, now)
    if record is None:
        if warn:
            logger.warning(f"the Chaos run count in {path} cannot be read, so it is left as it is and {count} finished run(s) are "
                           "not counted yet")
        return False
    day = game_day(now)
    runs = record.get("runs", 0) if record.get("day") == day else 0
    folder = os.path.dirname(path)
    partial = path + ".tmp"
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(partial, "w", encoding="utf-8") as file:
            json.dump({"day": day, "runs": runs + count}, file)
        os.replace(partial, path)
    except OSError as error:
        if warn:
            logger.warning(f"could not write the Chaos run count: {error}")
        with suppress(OSError):
            os.remove(partial)
        return False
    logger.info(f"Chaos runs finished since the daily reset: {runs + count}")
    return True


def limit_of(task):
    """Read Story's Daily Chaos Run Limit.

    Args:
        task: Story mode.

    Returns:
        The limit, or 0 for no limit, which is also what anything but a whole number above 0 reads as.
    """
    value = (getattr(task, "config", None) or {}).get(LIMIT_SETTING, 0)
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def count_runs(task):
    """Count a rise in a Chaos task's run count since its last look.

    Args:
        task: The running mode.
    """
    if type(task).__name__ != CHAOS_MODE:
        return
    status = getattr(task, "node_status", None)
    rounds = status.get(ROUNDS) if isinstance(status, dict) else None
    if not isinstance(rounds, int):
        return
    with _counting:
        seen = vars(task).get(SEEN)
        # A start sets the count back to 0, which is no run. A rise not yet written stays pending for the next look or the stop.
        if seen is not None and rounds > seen and not note_finished(rounds - seen, warn=vars(task).get(PENDING) != rounds):
            setattr(task, PENDING, rounds)
            return
        vars(task).pop(PENDING, None)
        setattr(task, SEEN, rounds)


def count_chaos_runs(task):
    """Count the runs finished since the last pass, at the head of Chaos's list.

    Upstream counts a run on its Exploration Results and carries on down the list on the same pass, so this sees the rise on the
    next one.

    Args:
        task: Chaos mode.

    Returns:
        False, so the frame goes on down the list.
    """
    count_runs(task)
    return False


def counting(method):
    """Wrap `BaseTask.disable` so a run counted on a mode's last pass is not lost when it stops.

    Args:
        method: The `disable` being replaced.

    Returns:
        The replacement.
    """
    def disable(self):
        try:
            count_runs(self)
        except Exception as error:
            logger.warning(f"could not count the Chaos runs on stop: {error}")
        return method(self)

    return disable


def install():
    """Put the count ahead of the stuck stop at the head of Chaos's list, so no stop or hand-back on a pass comes before it."""
    insert_before("stop_when_stuck", count_chaos_runs, only=("utils_chaos",))


def apply():
    """Count the day's Chaos runs."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, a Chaos run that ends as the mode stops is not counted")
    else:
        BaseTask.disable = counting(BaseTask.disable)
    register(install)
    _patched = True
