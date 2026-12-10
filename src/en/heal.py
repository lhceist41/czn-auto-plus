"""Take a Combatant in Deep Trauma to the Epione Center on the Global client, stop there before any treatment, and never delete their memories.

Upstream's Nightmare Mode check reads a Chinese title Global never draws, and it sits behind `handle_confirm`, so the run starts untreated.
Its Delete Memories confirm reads one label at a point Global's two-line label straddles, and the treatment ends on an English line it never
taps. It also spends a Communication Pass whenever one is held unless its pay-with-Credits switch is on, and that switch is off the card.
Upstream's heal switch only gates the Breakdown screen, so with it off a run that still reaches the Trauma Center with someone to treat
stops there rather than paying. With it on the run stops there too: the treatment upstream taps leads to Delete Memories, which deletes the
combatant's save data and costs Units. Whatever the switches say, the run also stops at that confirm, both early in Chaos's list and
outside the English tap that would press it.
"""

from ok import Logger

from src.en.handlers import answering, insert_before, loaded, register, wrap
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# Upstream's switch, read by `handle_trauma_center` in `utils_chaos`. `overrides.DROPPED` takes it off the card.
PAY_CREDITS = "优先使用金币治疗"
# Upstream's Treat Breakdown switch, which `handle_mental_breakdown` reads.
TREAT = "治疗崩溃"
# The title `handle_trauma_center` recognises the Trauma Center by, where it reads it, and the line it leaves on, with nothing but a
# back tap, when nobody is in treatment.
TITLE = "创伤中心"
TITLE_POINT = (0.125, 0.049)
NOBODY_RECOVERING = "没有恢复中的战员"
# The Nightmare Mode banner names Deep Trauma only when a combatant needs treating, not when the player turned the mode on.
DEEP_TRAUMA = "deep trauma"
BANNER_REGION = (0.300, 0.020, 0.990, 0.110)
# The Nightmare Mode screen's Epione Center button. `ocr.po` already rewrites its English into this literal.
CENTER = "创伤中心"
CENTER_REGION = (0.000, 0.860, 0.250, 0.980)
# The confirm dialog's orange Delete Memories button, as (x1, y1, x2, y2). Its label wraps onto two lines.
DELETE_REGION = (0.507, 0.655, 0.811, 0.750)
# The words of that label, and the label and point `handle_memory_elimination` reads it by.
DELETE_WORDS = ("delete", "memories")
MEMORY_ELIMINATION = "记忆消除"
MEMORY_ELIMINATION_POINT = (0.589, 0.703)
# The line the treatment cutscene ends on.
DELETED = "memory deletion complete"
TAG = "always heals with Credits"
# The centred Confirm upstream presses, which the early Delete Memories check goes in front of.
CONFIRM = "handle_center_confirm"
DELETE_TAG = "english delete memories"
DELETED_TAG = "english deletion complete"
STOP_TAG = "stops at delete memories"
TREATMENT_MESSAGE = ("Stopped at the Epione Center: the treatment here may delete this combatant's save data. Treat the combatant "
                     "yourself, then press Start again.")
HEALING_OFF_MESSAGE = "Stopped at the Epione Center: healing is off. Treat the combatant yourself, then press Start again."
STOP_MESSAGE = ("Stopped at Delete Memories: it deletes this combatant's save data and costs Units. Treat the combatant yourself, "
                "then press Start again.")

_patched = False
_stop_patched = False


def at_the_trauma_center(task, utils_chaos):
    """Say whether the screen is the Trauma Center, by upstream's own check.

    Args:
        task: The running task.
        utils_chaos: Upstream's Chaos module, for its box and game text helpers.

    Returns:
        True when the title sits where upstream reads it.
    """
    box = utils_chaos.find_box_at_point(task, *TITLE_POINT)
    return bool(box and utils_chaos._get_game_text(task, TITLE) in box.name)


def someone_to_treat(task, utils_chaos):
    """Say whether upstream would go on to the treatment taps, by its own check for an empty Trauma Center.

    Args:
        task: The running task, on the Trauma Center.
        utils_chaos: Upstream's Chaos module, for its text helpers.

    Returns:
        False when the screen says nobody is recovering.
    """
    return utils_chaos.find_text(task, utils_chaos._get_game_text(task, NOBODY_RECOVERING)) is None


def paying_credits(handler, utils_chaos):
    """Run upstream's Trauma Center handler with its pay-with-Credits switch read as on, or stop the run there when someone is to be treated.

    With healing on the stop stands in for the treatment taps, since they lead to Delete Memories. Left to upstream, an empty
    Trauma Center still gets its back tap.

    Args:
        handler: `handle_trauma_center`, as currently installed.
        utils_chaos: Upstream's Chaos module, whose `_get_config_value` the handler reads the switch through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        if at_the_trauma_center(task, utils_chaos) and someone_to_treat(task, utils_chaos):
            # Imported lazily: `dashboard` imports `overrides`, which imports `PAY_CREDITS` from here.
            from src.en.dashboard import give_up
            give_up(task, TREATMENT_MESSAGE if utils_chaos._get_config_value(task, TREAT, True) else HEALING_OFF_MESSAGE)
            return True
        with answering(utils_chaos, PAY_CREDITS, lambda task_, setting: True):
            return handler(task)

    return wrapped


def handle_deep_trauma(task):
    """Open the Epione Center from the Nightmare Mode screen while a Combatant is in Deep Trauma and Treat Breakdown is on.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it tapped the Epione Center button.
    """
    if text_in_region(task, DEEP_TRAUMA, BANNER_REGION) is None or not loaded("utils_chaos")._get_config_value(task, TREAT, True):
        return False
    button = text_in_region(task, CENTER, CENTER_REGION)
    if button is None:
        return False
    logger.info("a Combatant is in Deep Trauma, so the run visits the Epione Center first")
    task.click_box(button)
    task.sleep(1)
    return True


def reading_english(handler, needles, region, message):
    """Wrap an upstream handler so it also taps an English caption it cannot read.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        needles: Words that all have to be in `region`. The first one's box is tapped.
        region: Where to look, as (x1, y1, x2, y2).
        message: What to log when the fallback taps.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        if handler(task):
            return True
        boxes = []
        for needle in needles:
            boxes.append(text_in_region(task, needle, region))
            if boxes[-1] is None:
                return False
        logger.info(message)
        task.click_box(boxes[0])
        task.sleep(0.5)
        return True

    return wrapped


def pressing_delete(handler):
    """Wrap `handle_memory_elimination` so it presses the confirm's Delete Memories button.

    Args:
        handler: The handler to wrap, upstream's or another patch's.

    Returns:
        The wrapped handler.
    """
    return reading_english(handler, ("delete", "memories"), DELETE_REGION, "the Delete Memories confirm is pressed")


def tapping_through(handler):
    """Wrap `handle_treat_approve` so it taps past the treatment's last line.

    Args:
        handler: The handler to wrap, upstream's or another patch's.

    Returns:
        The wrapped handler.
    """
    return reading_english(handler, (DELETED,), (0.0, 0.0, 1.0, 1.0), "the treatment is done, so its last line is tapped")


def at_delete_memories(task, utils_chaos):
    """Say whether the Delete Memories confirm is up, by its English label or by upstream's own read of it.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        utils_chaos: Upstream's Chaos module, for its box and game text helpers.

    Returns:
        True when either read finds the button.
    """
    if all(text_in_region(task, word, DELETE_REGION) is not None for word in DELETE_WORDS):
        return True
    box = utils_chaos.find_box_at_point(task, *MEMORY_ELIMINATION_POINT)
    return bool(box and utils_chaos._get_game_text(task, MEMORY_ELIMINATION) in box.name)


def stopping_at_delete(handler, utils_chaos):
    """Wrap `handle_memory_elimination`, outside every tap that would press Delete Memories, so the run stops there instead.

    Keyed on the screen alone, not on Treat Breakdown: the confirm deletes a save and costs Units however the run got there.

    Args:
        handler: The handler to wrap, upstream's with the English tap over it.
        utils_chaos: Upstream's Chaos module, for its box and game text helpers.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        if not at_delete_memories(task, utils_chaos):
            return handler(task)
        from src.en.dashboard import give_up
        give_up(task, STOP_MESSAGE)
        return True

    return wrapped


def handle_delete_memories(task):
    """Stop the run on the Delete Memories confirm, ahead of every Chaos handler that could take that frame.

    The wrapper on `handle_memory_elimination` sits late in the list, behind the Trauma Center, whose title may still read
    under the confirm.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the confirm is up and the run was stopped.
    """
    return stopping_at_delete(lambda task_: False, loaded("utils_chaos"))(task)


def install(utils_chaos):
    """Wrap the Epione Center handlers and put the Nightmare Mode check ahead of Confirm, in Chaos only.

    Args:
        utils_chaos: Upstream's Chaos module, or None when it is not importable yet.
    """
    if utils_chaos is None:
        return
    wrap(utils_chaos, "handle_trauma_center", lambda handler: paying_credits(handler, utils_chaos), TAG)
    wrap(utils_chaos, "handle_memory_elimination", pressing_delete, DELETE_TAG)
    wrap(utils_chaos, "handle_treat_approve", tapping_through, DELETED_TAG)
    insert_before("handle_confirm", handle_deep_trauma, only=("utils_chaos",))


def apply():
    """Treat Deep Trauma at the Epione Center, always paying Credits."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils_chaos")))
    _patched = True


def install_delete_stop(utils_chaos):
    """Put the Delete Memories stop over `handle_memory_elimination` and early in the list, in Chaos only.

    Args:
        utils_chaos: Upstream's Chaos module, or None when it is not importable yet.
    """
    if utils_chaos is not None:
        wrap(utils_chaos, "handle_memory_elimination", lambda handler: stopping_at_delete(handler, utils_chaos), STOP_TAG)
        # Where the Rescue stop sits, ahead of the centred Confirm and everything behind it.
        insert_before(CONFIRM, handle_delete_memories, only=("utils_chaos",))


def apply_delete_stop():
    """Stop every Chaos run at Delete Memories. Applied after `apply`, so the stop wraps the English tap from outside."""
    global _stop_patched
    if _stop_patched:
        return
    register(lambda: install_delete_stop(loaded("utils_chaos")))
    _stop_patched = True
