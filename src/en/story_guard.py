"""Stop Story on a Chaos Manifestation screen, where its Enter, Confirm and Next handlers would press as if it were a chapter.

Story has no handler for a Chaos run, yet on the Manifestation's Team Formation and The Blue Pot's detail its Enter starts
one, and on a run's closing screens it presses what Chaos would. A chapter's own Chaos stage stays with Story, which hands
it to Chaos mode (`src/en/story_relay.py`).
"""

from src.en.chaos_entry import (HUB_CARD_REGION, HUB_TITLE_REGION, MAP_INTRODUCTION, MAP_TITLE_REGION, box_in, reads_chaos,
                                reads_manifestation)
from src.en.handlers import insert_before, register
from src.en.run_end import RESULT_TITLE, RESULT_TITLE_REGION, REWARD, REWARD_REGION, save_data
from src.en.runs import stop
from src.en.screen import text_in_region
from src.en.story import team_formation
from src.en.story_relay import CHAOS_MISSIONS, CHAOS_MISSIONS_REGION

STORY_MODE = "StoryMode"
# Ahead of Story's Confirm, Enter and Next handlers, all of which come after upstream's centred Confirm.
ANCHOR = "handle_center_confirm"
ONLY = ("utils_story",)
# A Chaos run's result, won or lost, names the run's size at (0.693-0.694, 0.273-0.277). Story's Battle Mission result reads
# `MVP`, `Reward` and Confirm in the same places, with the mission's name where the size would be.
CHAOS_SIZE = "Chaos Size"
CHAOS_SIZE_REGION = (0.55, 0.24, 0.85, 0.31)
# Save Data also opens from a story Team Formation, so its line does not call it a Chaos screen. Neither line sends the player
# to Chaos: a Chaos start on Save Data deletes the saves under its threshold and begins a new run.
SAVE_DATA_SCREEN = "a Save Data screen"
STOPPED = "Story stopped on {} and pressed nothing. Open a Story chapter, then press Start again."
STOPPED_IN_CHAOS = "Story stopped on {}, a Chaos Manifestation screen, and pressed nothing. Open a Story chapter, then press Start again."

_patched = False


def chaos_screen(task):
    """Name the Chaos Manifestation screen on show, for the stop line.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The screen's name, or None on any other screen, the Lobby and a chapter's own Chaos stage among them.
    """
    # The Battle Missions tutorial's Team Formation reads `Save Data equipped by your` where a save's details read `Save Data`.
    if save_data(task) and not team_formation(task):
        return SAVE_DATA_SCREEN
    if text_in_region(task, RESULT_TITLE, RESULT_TITLE_REGION) is not None:
        return "Exploration Results"
    if text_in_region(task, REWARD, REWARD_REGION) is not None and text_in_region(task, CHAOS_SIZE, CHAOS_SIZE_REGION) is not None:
        return "a Chaos run's result"
    # A chapter's Chaos stage reads `Chaos Missions` where this Formation reads Chaos Manifestation.
    if (team_formation(task) and box_in(task, reads_manifestation, CHAOS_MISSIONS_REGION) is not None
            and text_in_region(task, CHAOS_MISSIONS, CHAOS_MISSIONS_REGION) is None):
        return "the Chaos Manifestation Team Formation"
    if box_in(task, reads_manifestation, MAP_TITLE_REGION) is not None:
        return "the Chaos Manifestation map" if text_in_region(task, *MAP_INTRODUCTION) is not None else "The Blue Pot's detail"
    if box_in(task, reads_chaos, HUB_TITLE_REGION) is not None and box_in(task, reads_manifestation, HUB_CARD_REGION) is not None:
        return "the Chaos hub"
    return None


def handle_chaos_screen(task):
    """Stop Story with nothing pressed on a Chaos Manifestation screen.

    Args:
        task: The running mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when Story has been stopped, which claims the frame.
    """
    if type(task).__name__ != STORY_MODE:
        return False
    screen = chaos_screen(task)
    if screen is None:
        return False
    return stop(task, (STOPPED if screen == SAVE_DATA_SCREEN else STOPPED_IN_CHAOS).format(screen))


def install():
    """Put the stop in Story's list just ahead of upstream's centred Confirm."""
    insert_before(ANCHOR, handle_chaos_screen, only=ONLY)


def apply():
    """Have Story stop on a Chaos Manifestation screen instead of pressing on it."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
