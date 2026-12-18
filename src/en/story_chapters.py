"""Pan a story chapter map right to its next playable node, and stop Story once the chapter has none left.

Story's handlers play a node only once it is on screen, and the game centres the map on the last node played, so a
chapter whose next node sat off to the right left Story idle until the stuck stop ended the run as Failed. When nothing
else takes the map, Story drags it right, and a drag at the map's right end that shows the same nodes again ends the run
as Done.
"""

import time

from ok import Logger
from ok.device.interaction_methods.post_message import PostMessageInteraction

from src.en import skip_tutorial
from src.en.handlers import append, register
from src.en.runs import forgetting, stop
from src.en.screen import centre_of, in_region
from src.en.story_relay import NODE, NODE_REGION, chapter_map

logger = Logger.get_logger(__name__)

# Set on Story while it stands on a chapter map nothing else takes: the node numbers in view, when they were first and
# last offered, the coarse pans of this stretch, the fine pans since its last coarse one, and the node numbers a coarse
# pan started from.
IDLE = "_en_story_map_idle"
# Set on Story: the coarse pans of the whole run, and its fine pans.
PANS = "_en_story_map_pans"
FINES = "_en_story_map_fines"
MARKS = (IDLE, PANS, FINES)
# How long the same nodes have to be offered before Story pans: an entrance fades in 0.6-1.4 s after an episode. A longer
# gap than `SETTLE_GAP` between offers means another handler took the screen, which starts a new stretch.
SETTLE = 3.0
SETTLE_GAP = 5.0
# The drags, as screen fractions along a row below every node and label (they sit at y 0.28-0.73). The coarse one moved the
# map 0.82-1.01 of the screen, the fine one 0.065-0.081, so a node at the right edge walks in instead of being thrown past
# x 0.10, left of where Story looks for Observe.
DRAG_Y = 0.85
COARSE = (0.70, 0.40)
FINE = (0.55, 0.47)
EDGE = 0.85
# The label under a Chaos stage's node, which has no node number of its own.
CHAOS_LABEL = "explorationarchivelv"
# The pill on a node to play.
OBSERVE = "观测"
# Seconds handed to ok-script's swipe, which glides one step per 10 ms of it: 0.2 s makes the 20 quick steps the pans were measured
# with. Then how long the map takes to spring back and settle after.
DRAG_DURATION = 0.2
AFTER_DRAG = 1.5
# Coarse pans before Story gives up: per stretch twice what Chapter 2 needs from its left end (four), and per run. Fine
# pans count toward neither; at most `FINE_STREAK` follow each other, so a map that does not move still gets the coarse
# pan that tells its end. A node reads at x 0.98 at most, and three fine pans move it under `EDGE`. A frame that misses
# the chapter title starts a new stretch and so a new streak, so fine pans have a cap of their own per run: the streak
# each coarse pan may follow, with room for such breaks.
STRETCH_CAP = 8
RUN_CAP = 20
FINE_STREAK = 3
FINE_CAP = (FINE_STREAK + 1) * RUN_CAP
NOTHING_LEFT = "Story has nothing left to play on this chapter: every episode in reach is cleared or locked. Start Story again when a new episode opens."
PANNED = "Story panned the chapter map {n} times and found nothing to play. Check the map, then start Story again."
NO_DRAG = "Story cannot pan the chapter map with this input setting. Switch the interaction to PostMessage in the app's settings, then start Story again."
# A handler only Story carries, which keeps the pan out of the other modes.
MODE_ANCHOR = "handle_enter_story_or_battle"

_patched = False


def nodes_in_view(task):
    """Read the chapter map's node numbers and where each sits across the screen.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        A dict of node number, such as `#07`, to its x as a fraction of the screen.
    """
    found = {}
    for box in task.all_texts:
        if not in_region(box, NODE_REGION, task.width, task.height):
            continue
        for match in NODE.finditer(box.name):
            # OCR can join the number to the end of its title, so it is placed where it sits in the box, not at the box's centre.
            x = (box.x + box.width * (match.start() + match.end()) / 2 / len(box.name)) / task.width
            found[match.group()] = max(x, found.get(match.group(), 0.0))
    return found


def at_edge(task, found):
    """Say whether a node or a Chaos stage's label sits at the right edge, where a coarse drag would throw it out of reach.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.
        found: What `nodes_in_view` read.

    Returns:
        True when the fine drag should be used.
    """
    return (max(found.values(), default=0.0) >= EDGE
            or any(CHAOS_LABEL in box.name.casefold().replace(" ", "") and centre_of(box, task.width, task.height)[0] >= EDGE
                   for box in task.all_texts))


def handle_chapter_map_idle(task):
    """Pan a chapter map nothing else took right until a node Story can play comes into view.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the map was panned or Story stopped, which claims the frame.
    """
    # Story's own handler takes an Observe, except one at the screen's left edge: a node is still to play there, so neither a
    # pan nor Done may follow, and the stuck stop reports the run.
    if not chapter_map(task) or any(OBSERVE in box.name for box in task.all_texts):
        vars(task).pop(IDLE, None)
        return False
    now = time.monotonic()
    found = nodes_in_view(task)
    nodes = frozenset(found)
    idle = vars(task).get(IDLE)
    if idle is None or now - idle["last"] > SETTLE_GAP:
        setattr(task, IDLE, {"nodes": nodes, "since": now, "last": now, "pans": 0, "fine": 0, "panned_from": None})
        return False
    idle["last"] = now
    if nodes != idle["nodes"]:
        idle.update(nodes=nodes, since=now, panned_from=None)
        return False
    if now - idle["since"] < SETTLE:
        return False
    if idle["panned_from"] == nodes:
        return stop(task, NOTHING_LEFT, failed=False)
    pans = vars(task).get(PANS, 0)
    if idle["pans"] >= STRETCH_CAP or pans >= RUN_CAP:
        return stop(task, PANNED.format(n=idle["pans"] if idle["pans"] >= STRETCH_CAP else pans))
    fines = vars(task).get(FINES, 0)
    if fines >= FINE_CAP:
        # Every drag of the run, so the message never names fewer pans than the player saw.
        return stop(task, PANNED.format(n=pans + fines))
    # Only PostMessage lets go where the drag ends; other interactions can let go mid-screen, on a node.
    if not isinstance(getattr(getattr(task, "executor", None), "interaction", None), PostMessageInteraction):
        return stop(task, NO_DRAG)
    fine = idle["fine"] < FINE_STREAK and at_edge(task, found)
    start, end = FINE if fine else COARSE
    skip_tutorial.check(task, [(int(task.width * start), int(task.height * DRAG_Y)), (int(task.width * end), int(task.height * DRAG_Y))], "drag")
    task.log_info("nothing to play on the chapter map in view, panning right")
    task.swipe_relative(start, DRAG_Y, end, DRAG_Y, duration=DRAG_DURATION)
    task.sleep(AFTER_DRAG)
    if fine:
        idle["fine"] += 1
        setattr(task, FINES, fines + 1)
    else:
        idle.update(pans=idle["pans"] + 1, fine=0)
        setattr(task, PANS, pans + 1)
    # A fine drag can move the map without bringing a node in or pushing one out, so only a coarse one tells the right end.
    # The gap that starts a new stretch counts from the last offer or, as here, from the end of the pan's own drag.
    after = time.monotonic()
    idle.update(since=after, last=after, panned_from=None if fine else nodes)
    return True


def install():
    """Put the pan last in Story's list, behind the dialogue tap, so it is offered only a frame every other handler declined."""
    append(handle_chapter_map_idle, MODE_ANCHOR)


def apply():
    """Have Story pan a chapter map to its next node and stop at the chapter's end."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, a map pan count of one run may count towards the next run's cap")
    else:
        # A Story stopped for any reason starts its next run with no pans counted.
        BaseTask.disable = forgetting(MARKS, BaseTask.disable)
        # A Stop that lands between the pan's wait and its count leaves the count behind; the next Start drops it.
        BaseTask.enable = forgetting(MARKS, BaseTask.enable)
    register(install)
    _patched = True
