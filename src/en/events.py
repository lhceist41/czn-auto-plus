"""Take the most valuable option an Unidentified Area offers, instead of ending the event.

Upstream clicks any option in the upper half of the option band outright, before the blacklist, the user's
priority lists, the combat option and its random pick ever run - so on this client the shortcut and the random
pick decide almost every event between them, and the user's own priority list rarely runs at all.
"""

import re

import cv2
import numpy as np
from ok import Logger

from src.en import desire, farm_start, fates, quality
from src.en.handlers import StandIn, insert_before, loaded, register, standing_in, wrap
from src.en.memory_limit import CANCEL, CANCEL_REGION
from src.en.screen import centre_of, frame_of, in_region, lines_in, text_in_region, white_mask

logger = Logger.get_logger(__name__)

# Names this change in the shared record of what a function already carries, so it is applied once.
TAG = "ranked events"

# Ranks, best first. Descriptions are folded to lower case before matching, so these are lower case too.
# "End the event" and "Initiate Battle" are fixed literals in the client's own data
# (`encounter_option_eff@eff_description@*`), shared by 134 and 174 options.
SPARK = ("epiphany", "闪光")
QUIT = ("end the event",)
ATTACK = ("initiate battle",)
# An option leading into a follow-up event, named in brackets: "Event Encounter: [Interpretation of the Ending]".
ENCOUNTER = ("event encounter",)
# An option that only reads out lore, worded "Check Information [Their Intentions]", "Check [Lost Memories] Information" or
# "Confirm information on The Suspicious One's Identity". The verb and subject need not touch, since a bracketed name can split them.
# The verb is needed because "Extract information" and "Request information" hand over cards.
DIALOGUE = ("check", "confirm")
DIALOGUE_SUBJECT = ("information",)
# An event handing out a Desire card says so. The faction is named separately, and both have to be present:
# "Claim" and "Control" are ordinary English words that turn up in options having nothing to do with Desire.
DESIRE = ("desire",)
# An option that permanently cuts max Health, whatever else it hands over. Wording taken from the captured
# "Increase max Health by 15%", since no run has logged the cut yet.
HEALTH_COST = ("decrease max health",)
# An option that forces a Curse card into the deck, whatever else it hands over. Both captured wordings,
# "Forcefully obtain Curse Card(s) [Desire]" and "Forcefullyobtain Curse Card(s) [Paras", fold to this.
CURSE = ("obtain curse",)
# An option whose reward is credits. A pattern rather than the plain containment the other markers use,
# because the count sits inside the second wording and so leaves no fixed substring to look for. Both wordings
# come from the 221 options logged off this client: "Increase Credits by N", and "Add N Credits".
# The groups hold the amount, empty when OCR split it off into a box of its own.
CREDIT = re.compile(r"increasecredits(?:by)?(\d*)|add(\d+)credits")
# What makes an option worth more than the credits riding along with it. The client does pair them - "Ask
# about the corpse: Obtain Equipment [Psionic Combat Suit], Increase Credits" - and that option is worth the
# equipment. Ranked before this, a spark or a Desire card already stands the credit check down on its own.
BESIDES_CREDITS = ("obtain", "remove", "recover")
# Upstream takes any template match at 0.70 as an option. Every real option logged on this client scored 0.85 or more,
# and every match under 0.75 sat on something else: the magnifier's "Q", the Exploration record card, a key hint. The
# word rule backs the floor up, since a real option always names what it does.
MIN_OPTION_CONFIDENCE = 0.80
WORD = re.compile(r"[^\W\d_]{2,}")

SPARK_RANK = 0
# A Desire card of the faction the run is chasing. Below a spark, which permanently upgrades a card, and
# above an ordinary reward, because points in one faction compound towards a team-wide bonus at 3, 5 and 7.
DESIRE_RANK = 1
# A follow-up event, which tends to pay more than the single item an ordinary reward hands over.
ENCOUNTER_RANK = 2
REWARD_RANK = 3
# A Desire card of some other faction. Every combatant is meant to reach three points, so it is still worth more than
# a battle, but the random-faction option ranks as a reward ahead of it because it can land on the faction being chased.
OFF_FACTION_RANK = 4
# Credits and nothing else. Below every reward that changes how the run plays, and above a battle, which
# costs health and time for a reward that is not guaranteed to be better.
CREDIT_RANK = 5
ATTACK_RANK = 6
QUIT_RANK = 7
# Worse than quitting, because the cut lasts the rest of the run. Still ahead of lore, which never moves the run on.
HEALTH_COST_RANK = 8
# Priced like a max Health cut, because the card stays in the deck for the rest of the run.
CURSE_RANK = HEALTH_COST_RANK
# Worse than quitting. Ending the event at least moves the run on, while reading lore puts the same screen
# straight back up.
DIALOGUE_RANK = 9
# An option handing over a Fate it names. A random pick of three Fates ranks as a reward, so a named Fate worth less than that is ranked
# below it: one that only pays out in a deck the run rarely has with the credits, and one that adds a Curse, Penance or Distrust with them.
FORETOLD = ("foretold fate",)
FATE_TIER_RANKS = {fates.WEAK: CREDIT_RANK, fates.AVOID: CURSE_RANK}
# Equipment rarities that settle a tie between options, best first. An option counts by the equipment it names or the rarity it spells out,
# as in "Obtain random Legendary Equipment". A tie between options naming none of them stays random.
TIE_RARITIES = ("LEGEND", "UNIQUE")

# `_get_region_text` glues the OCR boxes together with no separator and in an unstable order, and the reader
# loses or invents spaces at line breaks - the same option was captured as "Spark an Epiphany for a" and
# "Spark an Epiphanyfor a". Dropping everything that is not a letter or digit makes those the same string.
INSIGNIFICANT = re.compile(r"[^\w%]+", re.UNICODE)

# A marker that folds away to nothing would be "in" every description and match everything, so each one
# has to survive folding. Two is the floor rather than four because a marker can legitimately be a
# two-character Chinese word: the catalog rewrites a box reading exactly "Epiphany" into "闪光" before a
# description is assembled, which is how Chinese reaches an otherwise English string.
MIN_MARKER_LENGTH = 2
# Latin markers have no such excuse - a two-letter fragment would match far too much, so they are
# written as whole phrases and held to a longer floor.
MIN_LATIN_MARKER_LENGTH = 4

# The marker the client pins over anything that can be tapped in a scene, such as a chest: a badge whose art changes by
# event, a dotted stem, and a solid white square on the object. Only the badge takes a tap. Sizes are pixels of a 1080p frame.
PIN_HEIGHT = 1080
# A stem dot is 2-3px across, and the dots sit ~7.5px apart.
PIN_DOT_AREA = (3, 12)
PIN_DOT_SIZE = 4
PIN_DOT_GAP = (6, 9.5)
PIN_DOT_RADIUS = 2.6
# How far before the nearest dot the square's centre may sit. A diagonal stem sits it closer.
PIN_SQUARE_BACK = (12, 13, 14, 15)
# Half the side of the square's core, which must be solid white. The square can touch white art behind it, such as a
# chest lid, so only the core is checked.
PIN_SQUARE_CORE = 3
PIN_SQUARE_FILL = 0.95
# Every channel of a real square reads 244 or more. Lilac and pink highlights that pass `white_mask` read 235 or less.
PIN_SQUARE_WHITE = 240
# The stem runs from the square's edge to just past its second dot, and nothing but the dots may be white this far to
# either side of it.
PIN_STEM_START = 5.5
PIN_STEM_PAST = 3
PIN_STEM_WIDTH = 5
# The ground beside a square can be white too, such as snow, so a stem that is clear only from just before its nearest
# dot passes when the pin's key label, a box reading "F1" or "F2", sits over the badge. Offsets are fractions of the frame.
PIN_LABEL = re.compile(r"F\d+")
PIN_LABEL_REGION = (0, 0.1, 1, 0.9)
PIN_LABEL_ACROSS = 0.02
PIN_LABEL_ABOVE = (0.03, 0.055)
# How far past the square, along the stem, the badge's centre sits.
PIN_BADGE = 75
# Clicks a pin gets at one spot while pins stay on screen, so one that never goes away cannot hold the run.
PIN_TRIES = 2
# Set on the task: how often each pin spot was clicked, cleared once a frame shows none.
PIN_CLICKS = "_en_pin_clicks"
# Set in `task.node_status` by upstream once Memory Refinement is visited. Upstream then leaves on "就此离开", which the
# Global client prints as "Leave / End the event".
REFINED = "precision_memory_visited"
# Seconds between the tap that selects an event option and the one that confirms it.
CONFIRM_GAP = 0.2
# The dialog raised when a picked option's reward can no longer be had, such as an Epiphany past its limit, and
# the line under it naming what is handed out instead: "Alternative Reward: Increase Credits by 150".
SUBSTITUTE_NOTICE = "Unavailable rewards will be substituted"
ALTERNATIVE = "Alternative Reward"
ALTERNATIVE_PREFIX = re.compile(r"^.*?alternative\s*reward\s*:?\s*", re.IGNORECASE)
NOTICE_REGION = (0.1, 0.3, 0.9, 0.55)
# Half the height of the band read for the alternative line, so a reward OCR boxed apart from its label is kept.
LINE_HALF_HEIGHT = 0.015
# Options sit at least 0.207 apart across the screen, so anything nearer than this is the same slot.
SAME_SLOT = 0.1
# The last option tapped, as `(others, picked, target)`: the options beside it, it, and the Desire faction then chased.
PICKED = "_en_event_picked"
# The slot x of each option turned down for its substitute, until another option is tapped.
SUBSTITUTES = "_en_event_substitutes"
# The handler the substitute dialog is answered ahead of, so its Confirm is not pressed blindly.
ANCHOR = "handle_center_confirm"
# Upstream's Equipment title and where `handle_equipment` reads it. It hands its frame on after picking a row, and the rows' LEVEL tags can
# match an event option template, so the event pass stays off that screen.
EQUIPMENT_TITLE = "装备"
EQUIPMENT_TITLE_POINT = (0.499, 0.126)

_patched = False


def fold(text):
    """Reduce a description to the form the markers are matched against.

    Args:
        text: The option text as `recognize_event_options` assembled it.

    Returns:
        The text, lower cased with punctuation and spacing removed.
    """
    return INSIGNIFICANT.sub("", (text or "").casefold())


def contains(text, markers):
    """Report whether any marker appears in an already-folded description.

    Args:
        text: The folded description.
        markers: The markers to look for, unfolded.

    Returns:
        True when at least one marker is present.
    """
    return any(fold(marker) in text for marker in markers)


def rank(description, target=None):
    """Score how much an event option is worth taking, lowest first.

    Plain containment on purpose. The OCR boxes behind a description arrive in an unpredictable order, so
    anything positional would rank the same option differently between frames, and `is_subsequence` - which
    upstream uses for the user's own keywords - matches characters in order and is far too loose on English.

    Args:
        description: The option text.
        target: The Desire faction the run is chasing, or None when it is not being tracked.

    Returns:
        `SPARK_RANK`, `DESIRE_RANK`, `ENCOUNTER_RANK`, `REWARD_RANK`, `OFF_FACTION_RANK`, `CREDIT_RANK`,
        `ATTACK_RANK`, `QUIT_RANK`, `HEALTH_COST_RANK`, `CURSE_RANK` or `DIALOGUE_RANK`.
    """
    text = fold(description)
    # Ahead of every other marker, so a spark or reward on the same option does not hide the cut.
    if contains(text, HEALTH_COST):
        return HEALTH_COST_RANK
    if contains(text, SPARK):
        return SPARK_RANK
    # After the spark, which is worth carrying a Curse for, and ahead of the "obtain" that would rank it a reward.
    if contains(text, CURSE):
        return CURSE_RANK
    if contains(text, FORETOLD) and (tier := quality.longest_named(fates.SORTIE_WORDS, text)) in FATE_TIER_RANKS:
        return FATE_TIER_RANKS[tier]
    if contains(text, DIALOGUE) and contains(text, DIALOGUE_SUBJECT):
        return DIALOGUE_RANK
    if contains(text, QUIT):
        return QUIT_RANK
    if target and contains(text, DESIRE):
        if contains(text, (target,)):
            return DESIRE_RANK
        if contains(text, desire.FACTIONS):
            return OFF_FACTION_RANK
    if contains(text, ENCOUNTER):
        return ENCOUNTER_RANK
    if contains(text, ATTACK):
        return ATTACK_RANK
    # After every marker that names a gain, so credits only decide the rank when they are the whole of it.
    if CREDIT.search(text) and not contains(text, BESIDES_CREDITS):
        return CREDIT_RANK
    # Anything unrecognised counts as a reward. Most options naming no known marker still hand something over,
    # and ranking them below a battle would trade a real gain for a fight.
    return REWARD_RANK


def tie_order(description):
    """Order options tied on rank by the rarest equipment each names or spells out, lowest first.

    Args:
        description: The option text.

    Returns:
        The index in `TIE_RARITIES` of the rarity it names, or the length of `TIE_RARITIES` when it names none of those.
    """
    text = fold(description)
    rarity = quality.longest_named(quality.EQUIPMENT_WORDS, text) or next((tier for tier in TIE_RARITIES if tier.casefold() in text), None)
    return TIE_RARITIES.index(rarity) if rarity in TIE_RARITIES else len(TIE_RARITIES)


def credits(description):
    """Read how many credits an option hands out.

    Args:
        description: The option text, or an alternative reward read off the substitute dialog.

    Returns:
        The amount, or 0 when it names no credits or OCR lost the number.
    """
    match = CREDIT.search(fold(description))
    return int(next((group for group in match.groups() if group), 0)) if match else 0


def is_turned_down(task, option):
    """Check whether an option was turned down for its substitute, matched by its place across the screen since that holds still between frames.

    Args:
        task: The running task, holding the options turned down under `SUBSTITUTES`.
        option: One option from `recognize_event_options`.

    Returns:
        True when it was turned down.
    """
    x = center_of(option)[0]
    return any(abs(slot - x) < SAME_SLOT for slot in getattr(task, SUBSTITUTES, None) or ())


def real_options(options):
    """Drop what upstream read as an option off something else on the screen.

    Args:
        options: Every recognised option.

    Returns:
        The options scoring at least `MIN_OPTION_CONFIDENCE` whose text holds a word, which may be none.
    """
    kept = []
    for option in options:
        if option.get("confidence", 0) >= MIN_OPTION_CONFIDENCE and WORD.search(option["description"]):
            kept.append(option)
        else:
            logger.info(f"not an event option: {option['description']}, {option.get('feature_name')} at {option.get('confidence', 0):.4f}")
    return kept


def still_on_offer(task, options):
    """Drop the options already turned down for their substitute, so they are not picked again.

    Ranking one lower is not enough: the game leaves a cancelled option raised, and upstream takes a raised option before anything is ranked.

    Args:
        task: The running task, holding the options turned down under `SUBSTITUTES`.
        options: Every recognised option.

    Returns:
        The options not turned down, or all of them when nothing else is left.
    """
    return [option for option in options if not is_turned_down(task, option)] or options


def take_substitute(alternative, others, target=None):
    """Decide whether an unavailable option's substitute is worth more than every other option on offer.

    A tie goes to the substitute, since turning it down costs a round trip for nothing. Credits against credits
    is the one tie worth breaking, by the amount.

    Args:
        alternative: The alternative reward read off the dialog.
        others: The other options on the event screen.
        target: The Desire faction the run is chasing, or None.

    Returns:
        True to take the substitute, False to go back and pick another option.
    """
    if not others:
        return True
    descriptions = [option.get("description", "") for option in others]
    alternative_rank = rank(alternative, target)
    best = min(rank(description, target) for description in descriptions)
    if alternative_rank != best:
        return alternative_rank < best
    if best != CREDIT_RANK:
        return True
    return credits(alternative) >= max(credits(description) for description in descriptions)


def remember_pick(task, options, picked, target):
    """Note which option was tapped and what it was up against, for the substitute dialog it may raise.

    Args:
        task: The running task, where the pick is kept under `PICKED`.
        options: Every option read this pass, the picked one included.
        picked: The option tapped.
        target: The Desire faction the run is chasing, or None.
    """
    others = [option for option in options if abs(center_of(option)[0] - center_of(picked)[0]) >= SAME_SLOT]
    setattr(task, PICKED, (others, picked, target))
    # Tapping anything but a turned-down option moves the event on, so what was turned down no longer applies.
    if not is_turned_down(task, picked):
        setattr(task, SUBSTITUTES, set())


def handle_unavailable_reward(task):
    """Weigh the reward offered in place of an unavailable one against the other options, and cancel if it loses.

    Upstream's `handle_center_confirm` confirms the dialog outright, which once swapped a 140-credit option for
    100 credits. A substitute worth taking is left to it.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        True when this frame was claimed.
    """
    if not text_in_region(task, SUBSTITUTE_NOTICE, NOTICE_REGION):
        return False
    line = text_in_region(task, ALTERNATIVE, NOTICE_REGION)
    picked = getattr(task, PICKED, None)
    if line is None or picked is None:
        task.log_info("Unavailable reward dialog on screen, but its alternative or the option picked is unknown, confirming")
        return False
    middle = centre_of(line, task.width, task.height)[1]
    alternative = ALTERNATIVE_PREFIX.sub("", lines_in(task, (0.0, middle - LINE_HALF_HEIGHT, 1.0, middle + LINE_HALF_HEIGHT)))
    others, option, target = picked
    if take_substitute(alternative, others, target):
        task.log_info(f"Reward unavailable, taking the alternative: {alternative}")
        setattr(task, PICKED, None)
        setattr(task, SUBSTITUTES, set())
        return False
    cancel = text_in_region(task, CANCEL, CANCEL_REGION)
    # Claimed even without a Cancel to click, so the Confirm below this handler never gets the frame.
    if cancel is None:
        task.log_info("Unavailable reward's alternative loses to another option, but no Cancel button was read")
        return True
    task.log_info(f"Reward unavailable and its alternative ({alternative}) loses to another option, clicking Cancel")
    setattr(task, SUBSTITUTES, {*(getattr(task, SUBSTITUTES, None) or ()), center_of(option)[0]})
    setattr(task, PICKED, None)
    task.click_box(cancel)
    task.sleep(1)
    return True


def drop_unwanted(options, target=None):
    """Withhold the options that give nothing or cost max Health or a Curse, unless they are all that is on offer.

    This is what makes "never end or stall the event while something else is available" a guarantee rather than
    a preference. Upstream's upper-half shortcut runs before any ranking and cannot be reasoned with, so those
    options are kept out of its reach entirely.

    Args:
        options: Every recognised option.
        target: The Desire faction the run is chasing, or None.

    Returns:
        The options worth considering.
    """
    if not options:
        return options
    ranked = [(rank(option.get("description", ""), target), option) for option in options]
    # Every option worth taking ranks at `ATTACK_RANK` or better, so the cutoff only rises above it on a screen
    # offering nothing but ways to end or stall the event - and then only far enough to leave something to click.
    cutoff = max(min(tier for tier, _ in ranked), ATTACK_RANK)
    kept = [option for tier, option in ranked if tier <= cutoff]
    # Naming what was dropped, not just how many. The next lore wording to loop will be one nobody has seen
    # yet, and this line is what makes it obvious from a run's log rather than needing a repro.
    withheld = [f"rank {tier}: {option.get('description', '')}" for tier, option in ranked if tier > cutoff]
    if withheld:
        logger.info(f"withholding {len(withheld)} option(s) that give nothing or cost max Health or a Curse - {' | '.join(withheld)}")
    return kept


def leave_after_refinement(task, options):
    """Offer only the way out of the Memory Refinement event once it has been visited.

    Args:
        task: The running task, whose `node_status` upstream keeps the visited flag in.
        options: Every recognised option.

    Returns:
        The options ending the event, or None when the atelier has not been visited or nothing ends the event.
    """
    status = getattr(task, "node_status", None)
    if not isinstance(status, dict) or not status.get(REFINED):
        return None
    leave = [option for option in options if contains(fold(option.get("description", "")), QUIT)]
    if not leave:
        return None
    # Cleared here, so a later event offering "End the event" is not forced out too.
    status[REFINED] = False
    logger.info("Memory Refinement already visited, ending its event")
    return leave


def order(options, priority_keywords, is_subsequence, target=None):
    """Sort options so the best one is first.

    Upstream's upper-half shortcut takes the first option it can, before the blacklist or the user's lists are
    ever consulted. Sorting here is what lets that shortcut pick well, and it restores the precedence upstream
    intended: the user's own keywords first, in their configured order, then the ranking.

    Args:
        options: The options to sort.
        priority_keywords: The user's configured keywords, best first.
        is_subsequence: Upstream's matcher, so configured keywords behave exactly as they always have.
        target: The Desire faction the run is chasing, or None.

    Returns:
        A new list, best first. Equal entries keep their original order.
    """
    def key(numbered):
        index, option = numbered
        description = option.get("description", "")
        for position, keyword in enumerate(priority_keywords):
            if keyword and is_subsequence(keyword, description):
                return (0, position, 0, index)
        tier = rank(description, target)
        # Among Epiphany options, put curse-free ones ahead of options that also force a Curse card.
        cursed = 1 if tier == SPARK_RANK and contains(fold(description), CURSE) else 0
        return (1, tier, cursed, index)

    return [option for _, option in sorted(enumerate(options), key=key)]


def pin_square(mask, frame, dot, step):
    """Find the solid white square a stem dot leads back to.

    Args:
        mask: The frame's `white_mask`.
        frame: The 1080p frame the mask was taken from.
        dot: The stem dot nearest the square, as `(x, y)` pixels.
        step: The unit vector from that dot towards the next one, away from the square.

    Returns:
        The square's centre as `(x, y)` pixels, or None when no pure white square sits there.
    """
    best_fill, best = 0, None
    for back in PIN_SQUARE_BACK:
        centre = dot - step * back
        x, y = np.rint(centre).astype(int)
        core = mask[max(0, y - PIN_SQUARE_CORE):y + PIN_SQUARE_CORE + 1, max(0, x - PIN_SQUARE_CORE):x + PIN_SQUARE_CORE + 1]
        fill = (core > 0).mean() if core.shape == (2 * PIN_SQUARE_CORE + 1,) * 2 else 0
        if fill > best_fill:
            best_fill, best = fill, centre
    if best_fill < PIN_SQUARE_FILL:
        return None
    x, y = np.rint(best).astype(int)
    inner = PIN_SQUARE_CORE - 1
    # The colour check skips the core's rim, which JPEG blurs into the background.
    if frame[y - inner:y + inner + 1, x - inner:x + inner + 1].min() < PIN_SQUARE_WHITE:
        return None
    return best


def stem_is_clear(mask, square, step, dots, start=PIN_STEM_START):
    """Check that nothing but its two dots is white along the stem.

    Args:
        mask: The frame's `white_mask`.
        square: The square's centre as `(x, y)` pixels.
        step: The unit vector from the square along the stem.
        dots: The stem's two dots as `(x, y)` pixels, nearest first.
        start: How far from the square's centre, along the stem, the check begins, in pixels.

    Returns:
        True when the stem looks like a pin's.
    """
    end = float(np.dot(dots[1] - square, step)) + PIN_STEM_PAST
    reach = int(np.ceil(end + PIN_STEM_WIDTH))
    left, top = max(0, int(square[0]) - reach), max(0, int(square[1]) - reach)
    window = mask[top:int(square[1]) + reach, left:int(square[0]) + reach] > 0
    ys, xs = np.mgrid[top:top + window.shape[0], left:left + window.shape[1]]
    along = (xs - square[0]) * step[0] + (ys - square[1]) * step[1]
    across = np.abs((ys - square[1]) * step[0] - (xs - square[0]) * step[1])
    on_stem = (along >= start) & (along <= end)
    on_dot = np.min([np.hypot(xs - x, ys - y) for x, y in dots], axis=0) <= PIN_DOT_RADIUS
    return not np.any(window & on_stem & (across <= PIN_STEM_WIDTH) & ~on_dot)


def is_labelled(badge, labels):
    """Say whether a pin's key label sits just above its badge.

    Args:
        badge: The badge centre as `(x, y)` fractions of the frame.
        labels: The key labels' centres as `(x, y)` fractions of the frame.

    Returns:
        True when one of the labels sits over the badge.
    """
    return any(abs(x - badge[0]) <= PIN_LABEL_ACROSS and PIN_LABEL_ABOVE[0] <= badge[1] - y <= PIN_LABEL_ABOVE[1] for x, y in labels)


def find_pins(frame, labels=()):
    """Find the markers pinned over the things in a scene that can be tapped.

    Each pin is found from two dots of its stem and the square they lead back to, since the badge's art changes by event.

    Args:
        frame: The frame to read, or None when there is none.
        labels: The centres of the OCR boxes reading a pin's key label, such as "F1", as `(x, y)` fractions of the frame.

    Returns:
        A list of `(x, y)` badge centres in fractions of the frame, left to right. Empty when there is no frame.
    """
    if frame is None or frame.size == 0:
        return []
    height, width = frame.shape[:2]
    if height != PIN_HEIGHT:
        frame = cv2.resize(frame, (round(width * PIN_HEIGHT / height), PIN_HEIGHT))
        width = frame.shape[1]
    mask = white_mask(frame)
    _, _, stats, centres = cv2.connectedComponentsWithStats(mask, connectivity=8)
    area, box_width, box_height = stats[1:, 4], stats[1:, 2], stats[1:, 3]
    dots = centres[1:][(area >= PIN_DOT_AREA[0]) & (area <= PIN_DOT_AREA[1]) & (box_width <= PIN_DOT_SIZE) & (box_height <= PIN_DOT_SIZE)]
    squares, labelled = [], []
    # One dot at a time rather than a full pair matrix, which a busy frame of ~1,700 dots would grow to ~45MB.
    for near in dots:
        steps = dots - near
        gaps = np.hypot(steps[:, 0], steps[:, 1])
        for far in np.flatnonzero((gaps >= PIN_DOT_GAP[0]) & (gaps <= PIN_DOT_GAP[1])):
            step = steps[far] / gaps[far]
            square = pin_square(mask, frame, near, step)
            if square is None or any(np.hypot(*(square - seen)) < 2 * PIN_SQUARE_CORE for seen, _ in squares):
                continue
            stem = (near, dots[far])
            if stem_is_clear(mask, square, step, stem):
                squares.append((square, step))
            elif (labels and is_labelled(badge_of(square, step, width), labels)
                  and stem_is_clear(mask, square, step, stem, float(np.dot(near - square, step)) - PIN_DOT_RADIUS - 1)):
                labelled.append((square, step))
    # Label-confirmed squares join last, so one seen first cannot hide a pin its stem alone shows on the same square.
    for square, step in labelled:
        if not any(np.hypot(*(square - seen)) < 2 * PIN_SQUARE_CORE for seen, _ in squares):
            squares.append((square, step))
    return sorted((float(x), float(y)) for x, y in (np.clip(badge_of(square, step, width), 0, 1) for square, step in squares))


def badge_of(square, step, width):
    """Place a pin's badge from its square and stem.

    Args:
        square: The square's centre as `(x, y)` pixels of a 1080p frame.
        step: The unit vector from the square along the stem.
        width: The 1080p frame's width in pixels.

    Returns:
        The badge centre as `(x, y)` fractions of the frame, past its edge when the badge is drawn partly off screen.
    """
    return (square + step * PIN_BADGE) / (width, PIN_HEIGHT)


def key_labels(task):
    """Find the key labels the client draws over its pins, such as "F1", in the current OCR pass.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The labels' centres as `(x, y)` fractions of the screen.
    """
    return [centre_of(box, task.width, task.height) for box in getattr(task, "all_texts", None) or []
            if PIN_LABEL.fullmatch(box.name.strip()) and in_region(box, PIN_LABEL_REGION, task.width, task.height)]


def tap_a_pin(task, utils):
    """Click the next pin in the scene, such as an unopened chest or a Shattered Memory, before any option is picked.

    Upstream knows only some badges by template, misses others when the backdrop changes, and has none for the dialogue
    badge, so every pin is tapped here first. Upstream's upper-half shortcut would otherwise click "End the event" first.

    Args:
        task: The running task.
        utils: Upstream's `utils` module, for `_move_and_click`.

    Returns:
        True when a pin was clicked.
    """
    pins = find_pins(frame_of(task), key_labels(task))
    clicks = task.__dict__.setdefault(PIN_CLICKS, {})
    if not pins:
        clicks.clear()
        return False
    # Rounded to 0.01 of the screen, so the same pin read a pixel apart is still one spot.
    spots = {(round(x, 2), round(y, 2)): (x, y) for x, y in pins}
    key = next((key for key in spots if clicks.get(key, 0) < PIN_TRIES), None)
    if key is None:
        return False
    clicks[key] = clicks.get(key, 0) + 1
    x, y = spots[key]
    logger.info(f"{len(pins)} pin(s) on screen, tapping the badge at ({x:.3f}, {y:.3f})")
    utils._move_and_click(task, x, y)
    task.sleep(2)
    return True


def center_of(option):
    """Find where upstream taps an event option.

    Args:
        option: One option from `recognize_event_options`.

    Returns:
        The middle of its description, worked out the same way upstream's `click_event_option` does.
    """
    left, top, right, bottom = option["description_region"]
    return (left + right) / 2, (top + bottom) / 2


def double_clicking(original, centers, target=None):
    """Build a `_move_and_click` that taps an event option twice, so it is selected and confirmed in one pass.

    Upstream taps an option once to select it and leaves the confirming tap to the next frame. Every other tap,
    such as the close button, still goes through once.

    Args:
        original: The real `_move_and_click`.
        centers: The options read this pass by their centers, filled in as options are recognized.
        target: The Desire faction the run is chasing, or None, kept with the pick for the substitute dialog.

    Returns:
        The replacement.
    """
    # Named for the handler it stands in for: `_move_and_click` logs the name of the frame that called it.
    def handle_event_task(task, x, y):
        original(task, x, y)
        if (x, y) in centers:
            remember_pick(task, list(centers.values()), centers[(x, y)], target)
            task.sleep(CONFIRM_GAP)
            task.click(x, y)

    return handle_event_task


class RankingChoice(StandIn):
    """Stands in for the `random` module for one call, ranking event options instead of picking blindly.

    Upstream reaches for `random.choice` once its own ladder has run out of opinions, which is the decision
    worth improving and the only `random` call inside the function. Anything that is not a list of event
    options falls through to the real module, so an unrelated call still behaves normally.

    This is the path most event screens actually reach, so it has to be told which Desire faction the run is
    chasing. A live Chaos run ranked an option handing out the faction it wanted as an ordinary reward,
    because the sort that knew about factions was never the thing deciding.
    """

    def __init__(self, original, target=None):
        """Hold the module being stood in for, and the faction to steer towards.

        Args:
            original: The `random` module upstream would otherwise have used.
            target: The Desire faction the run is chasing, or None when it is not being tracked.
        """
        super().__init__(original)
        # Set here rather than lazily: `StandIn.__getattr__` would otherwise forward the lookup to `random`.
        self.target = target

    def choice(self, sequence):
        """Pick the best-ranked event option, or defer when this is not an event choice.

        Args:
            sequence: Whatever upstream is choosing between.

        Returns:
            One item from the sequence.
        """
        options = list(sequence)
        if not options or not all(isinstance(option, dict) and "description" in option for option in options):
            return self.original.choice(sequence)
        best = min(rank(option["description"], self.target) for option in options)
        candidates = [option for option in options if rank(option["description"], self.target) == best]
        if best == SPARK_RANK:
            clean = [option for option in candidates if not contains(fold(option["description"]), CURSE)]
            if clean:
                candidates = clean
        # Live, a free Rare tied a 50-credit Legend and the pick was left to chance. Past the rarity ties stay random,
        # so a repeated event does not always take an identical path.
        ties = [tie_order(option["description"]) for option in candidates]
        candidates = [option for option, tie in zip(candidates, ties) if tie == min(ties)]
        chosen = self.original.choice(candidates)
        logger.info(f"ranked {len(options)} options, {len(candidates)} tied at rank {best}, taking: "
                    f"{chosen['description']}")
        return chosen


def ranking(utils):
    """Build the fork-local change to wrap `handle_event_task` in.

    Over one logged Chaos run the upper-half shortcut fired 38 times and chose "End the event" five times, the
    random pick fired 40 times, and the user's own priority list never ran once. What upstream sees is adjusted
    rather than its two hundred lines copied, so the taskreward feature, the forbidden-event filter, the
    blacklist and the priority lists all still run untouched.

    Args:
        utils: Upstream's `utils` module, which the wrapper stands in on for the length of each call.

    Returns:
        A factory taking the handler currently installed and returning the one to run in its place.
    """
    def factory(original_handle_event_task):
        original_recognize = utils.recognize_event_options

        def ranked_recognize(task, *args, **kwargs):
            options = real_options(original_recognize(task, *args, **kwargs) or [])
            if not options:
                return options
            if farm_start.farming_start(task, utils):
                # Upstream's own farm check decides here, and ranking would withhold the max-Health Legendary option it farms for.
                return farm_start.marked(options)
            options = still_on_offer(task, options)
            leave = leave_after_refinement(task, options)
            if leave:
                return leave
            priority = []
            for slot in range(1, 4):
                priority.extend(utils._get_card_list(task, f"装备{slot}号位优先级"))
            priority.extend(utils._get_card_list(task, "任务优先级"))
            target = desire.target_faction(task, utils)
            return order(drop_unwanted(options, target), priority, utils.is_subsequence, target)

        def patched_handle_event_task(task):
            title = utils.find_box_at_point(task, *EQUIPMENT_TITLE_POINT)
            if title and title.name == EQUIPMENT_TITLE:
                return False
            if tap_a_pin(task, utils):
                return True
            original_find_feature = task.find_feature
            centers = {}

            def find_feature(feature_name=None, *args, **kwargs):
                # Hiding this one feature stops combat being clicked before anything is ranked. Set on the
                # instance, so it lasts one call, and find_one() goes through self.find_feature too.
                if feature_name == "attack_event":
                    return []
                return original_find_feature(feature_name, *args, **kwargs)

            def recognize(task, *args, **kwargs):
                options = ranked_recognize(task, *args, **kwargs)
                centers.update((center_of(option), option) for option in options or [])
                return options

            target = desire.target_faction(task, utils)
            with (standing_in(utils, random=RankingChoice(utils.random, target), recognize_event_options=recognize,
                              _move_and_click=double_clicking(utils._move_and_click, centers, target)),
                  standing_in(task, find_feature=find_feature)):
                return original_handle_event_task(task)

        return patched_handle_event_task

    return factory


def install(utils):
    """Rank event options wherever `handle_event_task` is registered.

    Args:
        utils: Upstream's `utils` module, or None when it has not been imported yet.
    """
    if utils is None:
        return
    wrap(utils, "handle_event_task", ranking(utils), TAG)


def apply():
    """Rank event options wherever `handle_event_task` is registered."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    register(lambda: insert_before(ANCHOR, handle_unavailable_reward))
    _patched = True
