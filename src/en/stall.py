"""End a frozen battle's turn by its button, and stop a run whose screen never moves again.

Upstream's stuck fallback only logs and clicks a random card, every frame, with no limit. On the Global client a battle hand can lock
mid-turn so that card keys, Enter and E all go unanswered while the end-turn button still takes a click, and the bot pressed E into it
for as long as it was left running.
"""

from src.en import ego
from src.en.dashboard import give_up
from src.en.handlers import loaded, register, wrap
from src.en.notify import announce
from src.en.stuck import CLOCK, frozen_for

# Seconds a battle sits unchanged with the end-turn button up before the button is clicked.
END_TURN_AFTER = 90
# Seconds any screen sits unchanged before the run stops. Nothing the bot waits on takes this long.
GIVE_UP_AFTER = 600
# Set on the task to the stuck clock's value when the button was clicked, so one frozen spell gets one click.
CLICKED_AT = "_en_stall_clicked_at"
TAG = "a frozen battle ends its turn by the button"

_patched = False


def recovering(original):
    """Wrap the stuck-screen handler so a frozen battle ends its turn by the button and a frozen run stops.

    Args:
        original: The stuck-screen handler as the patches before this one left it.

    Returns:
        The wrapped handler.
    """
    def handle_stuck_log(task):
        handled = original(task)
        seconds = frozen_for(task)
        if seconds is None or seconds < END_TURN_AFTER:
            return handled
        if seconds >= GIVE_UP_AFTER:
            reason = f"Stuck on the same screen for {int(seconds) // 60} minutes, so the run stops."
            announce(task, reason)
            give_up(task, reason)
            return True
        spell = getattr(task, CLOCK)
        if getattr(task, CLICKED_AT, None) == spell:
            return handled
        button = ego.finish_turn_button(task)
        if button is None:
            return handled
        setattr(task, CLICKED_AT, spell)
        task.log_info(f"the battle has not moved for {int(seconds)}s, so the end-turn button is clicked instead of pressing E")
        task.click_box(button)
        return True

    return handle_stuck_log


def install(utils):
    """Wrap the stuck-screen handler in every mode that carries it.

    Args:
        utils: Upstream's `utils` module, or None when it has not been imported yet.
    """
    if utils is not None:
        wrap(utils, "handle_stuck_log", recovering, TAG)


def apply():
    """End a frozen battle's turn by its button, and stop a run frozen for good."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    _patched = True
