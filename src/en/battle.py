"""Play a Sortie battle from what the cards do, instead of pressing every hotkey and hoping.

Upstream's `handle_battle_page` plays the first hand card matching the user's Play Priority list. That list
starts empty on the Global client, so every turn falls through to `_try_all_card_keys`, which presses each
hotkey from the hand size down at about a second and a half a press - thirteen seconds of blind input at nine
cards, playing whatever sat under the last key that worked. That fallback is the only thing replaced. Upstream
keeps the frame around it, and a card the Play Priority list names is still played by upstream unchanged.
"""

import collections
import itertools
import json
import math
import os
import re
import time
from pathlib import Path

import cv2
import numpy as np
from ok import Logger

from src.en import board, cards, ego, fight_log, kits, observe, story, tested
from src.en.dashboard import give_up
from src.en.handlers import StandIn, insert_before, loaded, register, replace, standing_in
from src.en.overrides import SMART_CARD_PLAY
from src.en.quality import fold, one_edit_apart
from src.en.screen import centre_of, frame_of, hsv_of, in_region, patch_of, text_in_region

logger = Logger.get_logger(__name__)

# Parked on the task for the length of a battle, the way upstream parks `_play_stuck_count` and
# `_last_attempted_card`. One attribute, so starting a fresh turn is one assignment rather than three that
# have to agree. The prefix keeps it clear of anything upstream owns.
TURN = "_en_turn"
# Remembers one frame's hand reading, keyed on the OCR pass it came from. `SortieMode.run` builds a fresh
# `all_texts` list every frame, so identity tells frames apart, and a matching list can only ever produce a
# matching hand. Upstream reads the hand twice a frame already; this makes all of those one reading.
HAND_CACHE = "_en_hand_for"
# Upstream's type labels, which `ocr.po` rewrites the English ones under each card into. One raised with no name beside it marks a card
# OCR could not name: live, a crop of the hand row read only the 技能 under a raised Other Side of Nightmares.
RAISED_LABELS = ("攻击", "强化", "技能", "咒术", "状态异常", "诅咒")
# How far right of a card name's left edge its type label's centre sits. Median over 3,292 raised pairs in a live log, 5-95% at 0.023-0.038.
LABEL_INSET = 0.034
# The fewest letters an English reading needs before it counts as a type label rather than a stray glyph.
LABEL_LETTERS = 4
# How long a blank hand right after a play waits before one more look at the hand row. Live, ~1 in 7 blank reads on the first frame
# after a play was a card still rising, and a whole frame's wait on the rest would cost more than the game's warning does.
SECOND_LOOK = 0.25
# The combatants in the party, parked on the task. Read off the Combatants screen at the start of a run, then topped up from the
# owners of cards read in hand.
PARTY = "_en_party"
# Each combatant's hits per 100% printed, kept across runs so a run's first fights can already plan a kill. `data/` is in `.gitignore`,
# and deleting the file only costs the hits a run needs to see again before it plans one.
HITS_FILE = os.path.join("data", "hits.json")
# Set by Sortie's team read when a turn had a card or end turn in flight, so the next turn opens with a frame spare for the tap.
TEAM_WANTED = "_en_team_wanted"
# Set while the boss of the fight on screen eats its own summons: the fight and node status its intro or Enemy Info was read under, and
# when a battle frame was last seen. Story counts no nodes, so there its result screen or a gap off the battle screen ends the fight.
DEVOURS = "_en_devours"
# Seconds off the battle screen after which the flag is dropped, as the fight record splits fights.
DEVOUR_GAP = fight_log.FIGHT_GAP
# A fight's result screen, as whole boxes: the loot panel's title beside the MVP or the defeat line. A promotion's detail shows the title
# and an exploration result the MVP on their own, so it takes both.
RESULT_LOOT = fold("Reward")
RESULT_ENDS = (fold("MVP"), fold("Battle failed"))

# Upstream's own timings for playing a card. Upstream sleeps all of `AFTER_CONFIRM`, which is only the most a play now waits.
# Timed live, half of 67 plays had resolved by 0.5s, and a fifth still had the card up at 2s.
AFTER_KEY = 1
AFTER_CONFIRM = 2
# The key that ends a turn, as upstream sends it.
END_TURN_KEY = "e"
CONFIRM_KEY = "enter"
# The key that moves a raised attack card's reticle to the next enemy. Clicking an enemy does not, and an enemy with Taunt holds it.
TAB_KEY = "tab"
AFTER_TAB = 0.5
# How far a reticle can sit from its enemy's HP number, against 0.002 in both captures. Enemies stand at least 0.1 apart.
RETICLE_SLACK = 0.03
# TAB presses for one card, more than a lap of the 4 enemies a fight has shown, so a ring misread every frame cannot hold the card up.
MAX_TABS = 5
# Upstream's template for the Attack button a fight entered from an event opens on, and the box Chaos looks for it in.
# It scores 0.997 on the Global client's button and at most 0.41 on the 711 other captures.
START_ATTACK = "start_attack_event"
START_ATTACK_REGION = (0.394, 0.779, 0.600, 0.858)
# The toast the game puts up when a card costs more than is left. It is the one sure reading of an empty turn: a
# lowered hand spills card art over the readout `board.has_action_points` judges, which then reads as lit.
NO_POINTS = "Not enough AP"
# Where that toast sits, across the middle of the screen. Measured at (0.502, 0.501).
NO_POINTS_REGION = (0.30, 0.42, 0.70, 0.58)
# How often a key's wait looks for that toast, and the most it waits for one to clear, in seconds.
TOAST_POLL = 0.25
TOAST_FADE = 2
# Where a key's card shows its name once picked, lifted out of the hand and enlarged over the middle. Measured at (0.505, 0.593) on keys 2 and 3.
PICKED_REGION = (0.42, 0.56, 0.60, 0.63)
# One read covers both answers a key can get, the toast and the picked card.
KEY_ANSWER_REGION = (0.30, 0.42, 0.70, 0.63)
# Upstream's hand row, from `_hand_card_names`, and one read covering it and the picked card, for telling when a play has resolved.
HAND_ROW = (0.159, 0.683, 0.836, 0.831)
RESOLVE_REGION = (0.15, 0.42, 0.85, 0.85)
# How long a key waits for its card to come up. Live, a key to a lowered card neither lifted it nor put up the toast.
PICKED_WAIT = 2
# What `key_answer` returns once the card is up.
PICKED = "picked"
# The Action Point digit, a little wider than `board.ACTION_POINTS`. OCR finds it only once the crop is enlarged and padded with black,
# and then reads every count but most 1s and digits under a skill's flash: 51 of 76 lit frames, from 1 to 6, all of them right.
POINTS_DIGIT = (0.478, 0.888, 0.538, 0.958)
POINTS_ZOOMS = (3, 2)
POINTS_MARGIN = 20
POINTS_SURE = 0.9
# What a count that does not read is taken as once the turn has played a card. Live, 10 of 19 such reads came with one point left, and planning
# them as three bought filler that the plan then played ahead of the better card, so one is tried first and three only when nothing fits.
UNREAD_MID_TURN = 1
# The game's own check when a turn is ended with a card it would still play, so it is the one reading that knows the
# Action Points: it followed 2 of 18 empty-read turn ends in the logs, exactly the 2 that had cards left to play.
CARDS_LEFT = "can still be used"
CARDS_LEFT_REGION = (0.15, 0.20, 0.85, 0.60)
# The check's Cancel button, which the catalog reads back as Chinese.
CANCEL = "取消"
CANCEL_REGION = (0.15, 0.45, 0.55, 0.80)
# The title of the pick between created cards that an Ego such as Archetype Resonance raises. Upstream has no handler for it, so it sat 11s
# for the stuck-screen fallback's random click. Its title reads above the cards' names, which sit at y ~0.29.
ATTRIBUTE_CHOICE = "Select an attribute"
# Nia's Curiosity raises the same kind of pick among cards checked in the Draw Pile, and sat 11s the same way. Its caption is rewritten,
# unless OCR reads the arrow in front of it, as in "→ Select 1 card(s) to place in hand.".
PLACE_IN_HAND = ("放入手牌", "place in hand")
# G Chord's pick of one more card to proc, "Select 1 additional card(s) to proc.", which sat 13s the same way.
PROC = "card(s) to proc"
ATTRIBUTE_CHOICE_REGION = (0.20, 0.00, 0.80, 0.26)
# Parked on the task while the hand reads empty under a counter that says it is not: how many times the end of the turn
# has been called back since, or None once the hand reads again.
UNREAD_HAND = "_en_unread_hand"
# Callbacks before the game's check is taken as final, so a hand that never reads cannot stall the turn for good. Each
# one takes about 3s, and a hand has stayed lowered for up to 12s after a play.
CALLBACKS = 4
# Parked on the task while keys are pressed blind into an unread hand, as a `Blind`. Kept off `Turn`, which a card drawn
# mid-turn starts afresh.
BLIND = "_en_blind"
# Where the hand lays out its cards, by hand size: the left edge of the first and of the last card's name. Medians
# over ~2,600 fully read hands in the September logs, one sighting at 8. Wider hands are taken to span as 7 does.
HAND_SPAN = {2: (0.393, 0.541), 3: (0.328, 0.605), 4: (0.259, 0.675), 5: (0.240, 0.696),
             6: (0.233, 0.711), 7: (0.220, 0.721)}
WIDEST_SPAN = (0.218, 0.730)
# Only keys 1-9 exist, so a tenth card has no key to press.
MAX_KEY = 9
# How many times a card has to stay in hand after its key is pressed before it is left for the rest of the turn.
REFUSALS = 2
# Sortie's battle screens in its own order: the prompts a card can raise mid-fight, then the fight itself. Story and Chaos
# borrow them for the fights where the game's Auto is locked, since their own handler only turns Auto on and waits.
BATTLE_SCREENS = ("handle_battle_crash", "handle_discard_hand_card", "handle_battle_hand_select", "handle_curiosity_activate",
                  "handle_extra_card_use", "handle_card_function_select", "handle_return_to_draw_pile", "handle_weakness_info",
                  "handle_battle_page")
# Story's and Chaos's Auto handler, which the borrowed screens sit behind. Matched as a prefix, because the recorder renames it.
AUTO_CHECK = "handle_battle_auto_check"
# The padlock a fight that does not allow Auto shows in Auto's place, cut from a 1080p capture, and the slot around it as
# `(left, top, right, bottom)` screen fractions.
LOCK_IMAGE = Path(__file__).with_name("images") / "story_auto_locked.png"
AUTO_SLOT = (0.805, 0.010, 0.855, 0.095)
# The flat grey the padlock is drawn in, as OpenCV HSV bounds.
LOCK_LOW = np.array((0, 0, 120), dtype=np.uint8)
LOCK_HIGH = np.array((180, 30, 215), dtype=np.uint8)
# How closely the padlock has to match. It scored 1.00 on the fight it was cut from, at most 0.32 on any dialogue bar with Auto
# off or lit, and at most 0.23 over the 847 pre-update captures.
LOCK_MATCH = 0.6
# Fast Forward icon region at the top right, used to tell a locked fight (crossed out, no amber) from a normal one.
FAST_FORWARD_SLOT = (0.875, 0.025, 0.915, 0.085)
# Amber Fast Forward (on) scores 0.075 to 0.263 in this HSV range; locked captures score 0.000.
FAST_FORWARD_AMBER_LOW = np.array((8, 60, 120), dtype=np.uint8)
FAST_FORWARD_AMBER_HIGH = np.array((35, 255, 255), dtype=np.uint8)
FAST_FORWARD_AMBER_MAX = 0.02
# Bright neutral stroke of the lower-left to upper-right slash across the dimmed arrows.
FAST_FORWARD_STROKE_LOW = np.array((0, 0, 165), dtype=np.uint8)
FAST_FORWARD_STROKE_HIGH = np.array((180, 50, 255), dtype=np.uint8)
# Slash endpoints as fractions of `FAST_FORWARD_SLOT`, sample count, minimum coverage (locked: 1.00, grey normal: <=0.88),
# and minimum share of bright pixels inside the slash corridor (locked: 0.984 to 1.000, grey normal or white: <=0.226).
FAST_FORWARD_SLASH_FROM = (0.18, 0.74)
FAST_FORWARD_SLASH_TO = (0.76, 0.24)
FAST_FORWARD_SLASH_SAMPLES = 25
FAST_FORWARD_SLASH_COVER = 0.90
FAST_FORWARD_SLASH_SHARE = 0.65
# How long a fight whose controls are locked by the game (Fast Forward crossed out) waits before stopping the mode.
# Stops at 30s so stall recovery (90s) never clicks End Turn into a locked fight.
LOCKED_CONTROLS_SECONDS = 30
LOCKED_CONTROLS_STOP = (
    "Stopped: the game has locked this fight's controls (Fast Forward crossed out, no key hints) for 30s. "
    "The game does this while one of its tutorials is unfinished or after an in-game download. "
    "Close the game and start it again, and finish any tutorial the game shows by its own steps before the next fight."
)
# Parked on the task while controls stay locked: `(since, last)` monotonic timestamps, or None when unlocked.
LOCKED_CONTROLS = "_en_controls_locked_since"
# A button this bright is drawn plainly: the padlock peaks at 170 to 181, and Auto lit gold or white at 255. A prompt's shade
# drops the padlock to 74, or to 123 under Chaos's lighter one, too dim to match, so a shaded button keeps the answer its last
# plain reading gave. With no plain reading yet, the prompt screens get to look, since Auto's own check would only wait on a prompt.
PLAIN_BUTTON = 150
# Parked on the task, so a prompt in a locked fight is still known to be one.
AUTO_LOCKED = "_en_auto_locked"
# How long a Chaos fight with Auto locked may show the same turn and hand before the run stops. An enemy turn or an Ego takes
# seconds, and with Auto locked nothing else plays the fight, so it would sit there for good.
STALL_SECONDS = 180
# A longer gap between two locked battle frames means the loop was not looking (a hold, a pause, another screen), so the clock
# starts again rather than count time nobody watched.
STALL_GAP = 30
STALL_MESSAGE = ("Stopped: a Chaos fight with the game's Auto locked (it unlocks at Captain Lv 30) made no progress for "
                 "3 minutes. Check the game, then press Start again.")
# Parked on the task: what the last locked battle frame showed, since when it has shown that, and when it was seen.
STALL = "_en_locked_stall"
# Frames a turn may sit waiting on a kit before playing on regardless, and the pause each one takes. Rossweisse's Shards read
# alone for 1-2s before they fuse, so five half-second frames cover it however fast the loop runs.
KIT_WAIT = 5
KIT_PAUSE = 0.5
# Frames a read that lost cards the last one held is waited on, a hand size at a time. Live, a Rhythm's hit still played over the hand
# 2s after its key, and the read caught 1 of 6 cards.
SETTLE_WAIT = 2
# A hand this big overlaps, and OCR reads about half of it, a different half each frame. Live, 33 of 35 waits on a card a read lost
# never brought it back, nearly all of them in hands of 7 or more.
CROWDED_HAND = 7
# Frames in a row the counter may read 00/10 with the end-turn button up before the turn is taken as still open. The deal lands 1-2
# frames after the Start Turn banner shows 00/10. The enemy's turn hides the button, so a long one does not count towards it.
DEAL_WAIT = 4
DEAL_WAITS = "_en_deal_waits"
# The shortest reading taken for a card the turn last read whole, give or take one letter. Live, a crowded hand read Void Fragment as
# "Void" and "foid", too short for the roster's `cards.MIN_STUB`, and the free card was never played.
REMEMBERED_STUB = 4
# The toast a draw puts down the left while its cards are still on their way to the hand, as "Draw 2 card(s)", measured at
# (0.104, 0.416) and (0.104, 0.471). Live, a key pressed under it landed after the draw had shifted the hand, and played Multishot for
# Quiver Reload. Waited on for up to `SETTLE_WAIT` frames in a row.
DRAWING = "card(s)"
DRAWING_REGION = (0.0, 0.35, 0.25, 0.55)
# The whole column those toasts climb as later effects arrive under them. Live, a Rhapsody's "Draw 1 card(s)" had climbed to (0.102, 0.249).
FEED_REGION = (0.0, 0.1, 0.25, 0.55)
# Where upstream's hand prompts read the hand cards they choose between.
PROMPT_HAND = (0.116, 0.697, 0.859, 0.908)
# The hand prompt as upstream finds it: its caption, rewritten to Chinese by `ocr_text.py`, over a hand counter reading "5/10".
PROMPT_CAPTION = (0.5, 0.111)
PROMPT_ASKS = re.compile(r"请选择(?=.*卡牌).*?\d+张")
# The word `ocr_text.py` keeps for the top of the Draw Pile, where the card picked comes straight back next turn.
PROMPT_TOP = "抽牌堆顶"
# The "at most" `ocr_text.py` keeps for an Exhaust that may take no card at all.
PROMPT_OPTIONAL = "至多"
HAND_COUNTER = (0.505, 0.971)
HAND_TOTAL = re.compile(r"\d+/10")
# The prompt's own "0/1" under its caption. The full-screen pass never reads it, and a crop of it read 1/1 at 0.99 on both captures.
PROMPT_PROGRESS = (0.40, 0.14, 0.60, 0.20)
PROGRESS = re.compile(r"(\d+)\s*/\s*(\d+)")
# Card text whose prompt picks a hand card to boost rather than give up, as Growth Acceleration, Dark Condensation and Sir Kowalski do.
# `kind` narrows the pick to Attack cards or cards so named, and `own` to the played card's combatant. An Epiphany of Dark Condensation
# reads "Choose 1 Attack Card(s) in hand, +X% Damage Amount", with the boost straight after the comma.
BOOST = re.compile(r"(?:select|choose) (?:up to )?\d+ (?P<kind>[a-z ]*?) ?cards?(?:\(s\))?(?P<own> of this unit)? in hand,? (?:(?:then|and) (?!move)|(?=\+))",
                   re.I)
# How a card's text marks the line its Retain effect runs, which a boost that activates Retain needs to be worth anything.
RETAIN_LINE = "Retain:"
# How far below a card's name to tap it, onto its art. Upstream tapped a type label's fragment and the prompt stayed at 0/1.
CARD_BODY = 0.07
# Frames a prompt gets without its counter moving before upstream's random pick takes over. A frame with no card read counts,
# since the prompt can open before the hand's names do.
PROMPT_TAPS = 3
PROMPT_CONFIRM = (0.934, 0.883)
# A prompt that picks from the Draw Pile or Discard Pile instead, as Joker's does: no hand counter, a label top left, the cards laid out in a
# grid and its Select button lower down. Its caption and counter sit where the hand prompt's do.
PILE = "Pile"
PILE_LABEL = (0.0, 0.08, 0.40, 0.20)
PILE_GRID = (0.03, 0.22, 0.93, 0.88)
PILE_CONFIRM = (0.94, 0.93)
# Parked on the task while a hand prompt is being answered, as a `Prompt`.
PROMPT = "_en_prompt"

_patched = False
# Whether `HITS_FILE` has been read this run.
_hits_loaded = False


Blind = collections.namedtuple("Blind", [
    # The last key pressed, or None before the first.
    "key",
    # Keys known to hold a card the game would not take, as a frozenset of key strings.
    "refused",
    # Whether the game played the last key's card, as `play_key` read its answer.
    "played",
    # Whether the last key tried the card that slid onto a key that just played at 0 AP. If it is refused, the game is asked again.
    "probe",
])


class Prompt:
    """What answering one hand prompt has done so far, kept between frames."""

    def __init__(self):
        # How many cards the prompt's counter read as chosen last frame.
        self.chosen = 0
        # Frames spent since that count last moved, tapping or waiting for the hand to read.
        self.taps = 0
        # Canonical names of the cards the counter has confirmed taken, so a prompt asking for two does not tap the first again.
        self.picked = []
        # The card tapped last, which joins `picked` once the counter moves.
        self.tapped = None


class EgoChoice(StandIn):
    """Stands in for the module's `random` while one battle frame runs.

    Only the Ego question is answered here. Every other call - and there are several in that module, for
    picking a card to drag at a Secret Enemy and for the hand-select screens - is handed to the real `random`
    untouched, which is what `StandIn` is for.
    """

    def __init__(self, task, original):
        """Stand in for one frame.

        Args:
            task: The task the frame is running against, whose screen holds the answer.
            original: The module's real `random`, which everything else still goes to.
        """
        super().__init__(original)
        self.task = task

    def choice(self, options):
        """Answer a random choice, narrowing the Ego question to what the EP bar can pay for.

        The defect being fixed is that upstream picks an Ego it cannot afford, not that it picks at random.
        So the choice stays random and only the shortlist changes, which keeps a repeated fight from always
        firing the same Ego.

        Args:
            options: What upstream is choosing between.

        Returns:
            One of the affordable Ego keys when that is the question being asked and the screen gives an
            answer, otherwise whatever the real `random` says.
        """
        if list(options) == list(board.EGO_KEYS):
            ready = board.affordable_egos(self.task)
            if ready:
                firing = self.original.choice(ready)
                logger.info(f"the EP bar covers {', '.join(ready)}, firing {firing}")
                return firing
            # Upstream reads the bar as full and fires anyway, so this is the case worth naming.
            logger.info("the EP bar covers no Ego, so upstream's pick would not have played")
        return self.original.choice(options)


def kept_boxes(boxes):
    """Find the hand cards a kit is keeping among some OCR boxes, judged against the boxes that read as cards.

    Args:
        boxes: OCR boxes off the hand, which may hold cost digits and card text as well as names.

    Returns:
        The `id` of every box a kit is keeping.
    """
    named = []
    for box in boxes:
        name = cards.canonical(getattr(box, "name", ""))
        if name in cards.CARD_COST or kits.active([name]):
            named.append((box, name))
    names = [name for _, name in named]
    hand = cards.Board(hand=tuple(names))
    return {id(box) for box, name in named if kits.held(name, hand)}


class KeepHeld(StandIn):
    """Stands in for the module's `random` while a hand prompt runs, so it never gives up a card a kit is keeping."""

    def choice(self, options):
        """Choose at random among the hand cards on offer, leaving out the ones a kit is keeping.

        Args:
            options: What upstream is choosing between, the OCR boxes of the hand cards for a hand prompt.

        Returns:
            One of the options no kit is keeping, or one of all of them when a kit would keep every one.
        """
        options = list(options)
        kept = kept_boxes(options)
        if kept:
            logger.info(f"leaving {[option.name for option in options if id(option) in kept]} out of the hand prompt")
        return self.original.choice([option for option in options if id(option) not in kept] or options)


def choose(hand, board, refused, made=None):
    """Pick the card to play next, or nothing when the turn is done.

    A turn is planned against the points the readout shows, or a full three when it does not read. The game refuses
    a card there is no room for, so a wrong guess corrects itself against the game.

    Args:
        hand: Hand cards as `_hand_cards` reads them.
        board: The `cards.Board` to decide against.
        refused: Names the game has already declined to play this turn.
        made: A list the cards offered, the points and the plan are added to, for the fight record. None for no record.

    Returns:
        The hand card to play, or None when nothing is left worth playing.
    """
    playable = [card for card in hand if card.get("key") and card["name"] not in refused]
    chosen = cards.plan(playable, board)
    if made is not None:
        made.append((playable, board.action_points, chosen))
    if chosen:
        return chosen[0]
    # Nothing is worth playing for its own sake, so what is left goes on getting rid of cards that hurt while held.
    # Live, three Bleeds sat out turn after turn with all three points unspent.
    clearing = [card for card in playable
                if cards.worth_clearing(card["name"]) and cards.price(card) <= board.action_points]
    return min(clearing, key=lambda card: cards.clearing_order(card["name"]), default=None)


def was_refused(attempted, copies, hand_names, drew=False):
    """Say whether the card tried last frame is still sitting in hand.

    How many copies are left is what settles it: one fewer than there were means the game took it. Neither the
    size of the hand nor the presence of the card answers it, since a card that draws replaces itself and a
    deck holds several copies of one name.

    Args:
        attempted: The card name tried last frame, or None when nothing was.
        copies: How many of that card were in hand when its key was pressed.
        hand_names: The names now in hand.
        drew: Whether the card draws and a draw toast has come up since its key, from `draws_shown`. Live, Inferno Rhapsody drew
            another Rhapsody from the eight Exorcist's Formation made, and was left for the turn as refused.

    Returns:
        True when the game would not play it, so it should be passed over for the rest of the turn.
    """
    return attempted is not None and not drew and hand_names.count(attempted) >= copies


def new_turn(before, after, ended):
    """Say whether the hand has been dealt again since the last frame.

    A hand also grows mid-turn, when a card draws or creates cards - Luke's Stealth Reload adds bullets - so a bigger
    hand only means a new deal once the turn has been ended.

    Args:
        before: The hand size last frame, or None on the first frame of a battle.
        after: The hand size now.
        ended: Whether end turn has been pressed since the turn began.

    Returns:
        True when a fresh turn has started, so what the last turn refused no longer applies.
    """
    return before is None or (ended and after > before)


def fight_of(task):
    """Say which fight the battle screen belongs to, from the map node upstream counts on leaving the route screen.

    Args:
        task: The running task, whose `node_status` Sortie and Chaos keep.

    Returns:
        The run, floor and node the fight is on, or None in a mode that counts no nodes.
    """
    status = getattr(task, "node_status", None)
    if status is None:
        return None
    return getattr(task, "start_time", None), status.get("pass_final_boss_count"), status.get("node_count")


def fight_devours(task, seen=False):
    """Say whether the boss of the fight on screen eats its own summons, dropping a flag a fight that has ended left behind.

    Args:
        task: The running task, which the flag is parked on.
        seen: Whether this is a battle frame, which keeps the flag for another `DEVOUR_GAP`.

    Returns:
        True while the flag stands for the fight on screen.
    """
    held = getattr(task, DEVOURS, None)
    if held is None:
        return False
    fight, status, at = held
    now = time.monotonic()
    if fight != fight_of(task) or status is not getattr(task, "node_status", None) or now - at > DEVOUR_GAP:
        setattr(task, DEVOURS, None)
        return False
    if seen:
        setattr(task, DEVOURS, (fight, status, now))
    return True


def fight_result(task):
    """Say whether the screen is a fight's result, won or lost.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        True when a `Reward` box stands beside an `MVP` or `Battle failed` box.
    """
    read = {fold(box.name) for box in getattr(task, "all_texts", None) or []}
    return RESULT_LOOT in read and any(end in read for end in RESULT_ENDS)


def handle_devour_text(task):
    """Note a boss's intro or Enemy Info saying it eats its own summons, for the fight it opens, drop it on a fight's result screen, and
    leave the screen to its handler.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        False, always.
    """
    if fight_result(task):
        # Story's next fight can start inside `DEVOUR_GAP`, and only this screen tells it from the one that ended.
        setattr(task, DEVOURS, None)
    elif board.devours_summons(task):
        if not fight_devours(task):
            task.log_info("the boss eats its own summons, so damage to all enemies goes first while one stands this fight")
        setattr(task, DEVOURS, (fight_of(task), getattr(task, "node_status", None), time.monotonic()))
    return False


def same_card(one, other):
    """Say whether two readings off the hand are the same card, one of them cut short.

    Args:
        one: A name read on one frame.
        other: A name read on another.

    Returns:
        True when the shorter starts the longer, give or take one letter, and is long enough to tell.
    """
    short, long = sorted((fold(one), fold(other)), key=len)
    return len(short) >= REMEMBERED_STUB and (long.startswith(short) or one_edit_apart(short, long[:len(short)]))


def unsettled(turn, names, count, limit=SETTLE_WAIT, points=None):
    """Find the cards a short read lost since the last one, counting the frame it is about to wait.

    Args:
        turn: The `Turn` in progress, holding the hand last read and the card pressed since.
        names: The canonical names read this frame.
        count: The hand size the counter read.
        limit: Frames a hand size is waited on, longer while a Finale would end the turn on what is left.
        points: The Action Points left, 0 once the readout goes dark, or None when the count did not read.

    Returns:
        The cards missing besides the one pressed, empty when the read is whole, the hand is `CROWDED_HAND` or more, or this hand size
        has been waited on enough.
    """
    expected = collections.Counter(turn.hand)
    if turn.attempted:
        expected[turn.attempted] -= 1
    read = collections.Counter(names)
    lost = expected - read
    # A card read in part on one frame and whole on the other is still in hand. Live, ~1 in 4 settle frames waited on one.
    extra = list((read - expected).elements())
    for stub in list(lost.elements()):
        match = next((name for name in extra if same_card(stub, name)), None)
        if match is not None:
            extra.remove(match)
            lost[stub] -= 1
    lost = +lost
    # A card the turn cannot afford is dimmed and its name stops reading, so waiting on it never brings it back.
    # Live, ~1 in 3 plays of a Sortie run waited 2s on an Overpower or a Vulture Ejection left with 1 point to spend.
    if points is not None:
        lost = collections.Counter({name: copies for name, copies in lost.items() if cards.cost(name) <= points})
    size, waits = turn.settling
    waits = waits if size == count else 0
    if not count or count >= CROWDED_HAND or len(names) >= count or not lost or waits >= limit:
        return []
    turn.settling = (count, waits + 1)
    return sorted(lost.elements())


class Turn:
    """What one turn has learnt: the hand it last saw, the card it tried, and what the game would not play.

    The weakness the enemies show belongs here rather than to the frame. It is a property of the fight, it
    costs a pass over a third of the screen to read, and an attack landing over an enemy hides its badge for
    a frame or two - so it is read once and kept, and a turn that never manages to read one keeps trying.
    """

    def __init__(self, hand_count, last_turn=(), kept=(), earlier=(), fight=None, retrieved=(), status=None, shrugging=((), ())):
        """Start a turn that has learnt nothing yet.

        Args:
            hand_count: The hand size this turn opened with.
            last_turn: The cards the turn before played, oldest first.
            kept: The cards the turn before ended holding.
            earlier: The cards the turns before played this battle, oldest first.
            fight: The fight it belongs to, from `fight_of`.
            retrieved: How many times each card has come back to hand this battle, from the turn before.
            status: The task's `node_status` the fight began under, None in a mode that keeps none.
            shrugging: Where each enemy stands that shrugs off hits this fight, and each that took one aimed hit whole, from the turn before.
        """
        self.hand_count = hand_count
        self.fight = fight
        self.status = status
        self.earlier = tuple(earlier)
        # Plays of a card with Retrieve that it came back to hand from, this battle, against its `cards.RETRIEVES` allowance.
        self.retrieved = collections.Counter(retrieved)
        self.attempted = None
        # Whether the hand row has had its second look since `attempted` was pressed, so a blank hand is looked at once a play.
        self.looked_again = False
        self.attempted_copies = 0
        # The board the card tried was chosen against and the enemy a planned kill aimed it at, so the frame that shows it played can
        # say what it did to them.
        self.attempted_board = None
        self.attempted_target = None
        # Where each enemy stands that shrugs off hits and each that took one aimed hit whole, from `cards.shrugging_after`, kept for the fight.
        self.shrugging, self.absorbed = shrugging
        # The draw toasts up when that card's key was pressed, so one it brings up can be told from those already there.
        self.draws_at_press = 0
        self.refused = set()
        # How many frames each card has stayed in hand after its key was pressed, since one can be a frame too soon.
        self.misses = collections.Counter()
        # Keys pressed for a card the counter says is there but OCR never read, each tried once a turn.
        self.blind = set()
        # Cards passed over for costing more than was left, held when the turn was ended for want of points. A cost can
        # drop mid-fight - Rossweisse's Sword Resonance showed 0 against the data's 1 - so the game may still take one.
        self.priced_out = []
        # Whether the game has already said a card can still be played after the picker ended the turn this turn.
        self.objected = False
        self.weakness = None
        # Whether a frame of this turn has said what it opened holding.
        self.opened = False
        # Frames spent waiting on a kit this turn, and whether the last frame was one.
        self.kit_waits = 0
        self.kit_waited = False
        # The hand size last waited on for a read that lost cards, and how many frames it has waited.
        self.settling = (None, 0)
        # Whether the turn's first read came up short and was given a frame for the deal to settle.
        self.dealt = False
        # Frames in a row spent waiting on a draw's toast.
        self.drawing = 0
        # Cards the game took this turn, oldest first, and those the turn before took, for kits that count plays.
        self.played = []
        self.last_turn = tuple(last_turn)
        # The hand last read this turn, less a card pressed after it, and the one the turn before ended with.
        self.hand = []
        self.kept = tuple(kept)
        # Whether end turn has been pressed, by the picker or by upstream, and not called back since.
        self.ended = False
        # Whether `ended` is only a guess from a frame that looked off the battle screen, taken back if the same hand returns.
        self.off_screen = False
        # Egos fired this turn, whether a press has already failed to take, and whether holding EP has been logged.
        self.ego_fires = 0
        self.ego_missed = False
        self.ego_held = False
        # The Ego fired since the last card key was pressed, whose effect can open a hand prompt the way a card does.
        self.ego_opened = None
        # Whether an enemy shows Absolute Invincibility, from `watch_invulnerable`, so the picker holds its attacks.
        self.invulnerable = False
        # The fewest enemies a frame of this turn has shown, by `board.enemy_counters` or `board.enemies`. 0 until a frame shows one.
        self.enemies = 0

    def settle(self):
        """Count the card last pressed as played. Settled once, so a frame that returns before picking again cannot count it twice."""
        self.played.append(self.attempted)
        self.attempted = None


def play_key(task, key, name=None, target=None, foes=(), unread=False):
    """Play the card on a key, confirming it only once the game has picked it up.

    The game answers the key by lifting the card to the middle, or with its "Not enough AP." toast. A key that gets neither, as on a lowered
    card, is refused too.

    Args:
        task: The running task.
        key: The hotkey of the card to play.
        name: The card's canonical name, so one that hits a picked enemy is aimed. None for a key pressed blind.
        target: Where the enemy a planned kill is aimed at stands, as `Foe.x`. None to aim at the boss.
        foes: Where every enemy read stands, to tell which one the reticle is over.
        unread: Whether more enemies were counted than read, so a reticle over no enemy read may be on one of those.

    Returns:
        False when the game refused the card, True when it was confirmed.
    """
    aims = bool(name) and cards.aimed(name)
    # Read before the key, while `all_texts` still holds the HP numbers of the frame the card was chosen on.
    boss = board.boss_x(task) if aims and target is None else None
    task.send_key(key)
    answer = key_answer(task)
    if answer != PICKED:
        if answer == NO_POINTS:
            task.log_info(f"the game says not enough AP for key {key}")
            # Waited out, since the next frame would read a toast still up as a spent turn.
            toast_cleared(task)
        else:
            # Live, a locked hand ignored every key for 80 minutes, and the old log read that as being out of AP.
            task.log_info(f"key {key} got no answer from the game")
        return False
    if aims and target is not None:
        aim(task, lambda on: board.aimed_at(on, foes) == target, f"the enemy it can kill, marked at {target:.3f}",
            lambda on: board.aimed_at(on, foes) is not None, unread)
    elif boss is not None:
        aim(task, lambda on: abs(on - boss) <= RETICLE_SLACK, f"the boss at {boss:.3f}")
    waited = confirm(task)
    if name and cards.features(name).damage:
        # The hit is learnt from the next frame, which an early resolve can bring before the HP has dropped, so it keeps the old wait.
        # Counted from the sleeps, so the reads between them only add to it and the waits do not drift with the PC's load.
        rest = AFTER_CONFIRM - waited
        if rest > 0:
            task.sleep(rest)
    return True


def aim(task, there, what, over_enemy=None, unread=False):
    """Press TAB until a raised card's reticle sits over the enemy it is meant for.

    That is the boss, so the card is not spent on minions the boss summons again each turn, or the enemy a planned kill needs.

    Args:
        task: The running task, with an aimed card raised.
        there: Says whether a reticle at a given x is over that enemy.
        what: That enemy, for the log.
        over_enemy: Says whether a reticle at a given x is over any enemy read, so a ring elsewhere is taken as unread. None to trust
            every ring.
        unread: Whether some enemies were counted but not read, so a ring over no enemy read may sit on one of those and is TABbed past.
    """
    seen = []
    for _ in range(MAX_TABS):
        on = board.reticle_x(frame_of(task))
        elsewhere = on is not None and over_enemy is not None and not over_enemy(on)
        if on is None or elsewhere and not unread:
            if over_enemy is not None:
                task.log_info(f"no reticle read over an enemy, so the card goes where the game raised it, not for sure to {what}")
            return
        if there(on):
            return
        if any(abs(on - was) <= RETICLE_SLACK for was in seen):
            # A Taunt holds the reticle where it is, and a full lap means the enemy was never one of the stops.
            task.log_info(f"TAB did not bring the reticle to {what}, so the card goes to the enemy at {on:.3f}")
            return
        seen.append(on)
        where = "over an enemy not read" if elsewhere else "on the enemy"
        task.log_info(f"the reticle is {where} at {on:.3f}, pressing TAB to move it to {what}")
        task.send_key(TAB_KEY)
        task.sleep(AFTER_TAB)


def polls(task, limit):
    """Sleep once per poll until `limit` seconds are up, counting a slow capture as well as the sleeps.

    Args:
        task: The running task, whose sleep drops the frame so each OCR after it reads a new one.
        limit: The most seconds to keep polling.

    Yields:
        The seconds waited so far.
    """
    started = time.monotonic()
    for poll in itertools.count(1):
        task.sleep(TOAST_POLL)
        waited = max(poll * TOAST_POLL, time.monotonic() - started)
        yield waited
        if waited >= limit:
            return


def key_answer(task):
    """Watch fresh frames for the game's answer to a card's key.

    Args:
        task: The running task, whose sleep drops the frame so each OCR reads a new one.

    Returns:
        `PICKED` once the card is lifted, `NO_POINTS` once the toast shows, or None when neither comes up within `PICKED_WAIT`.
    """
    for _ in polls(task, PICKED_WAIT):
        boxes = task.ocr(*KEY_ANSWER_REGION) or []
        if any(fold(NO_POINTS) in fold(box.name) for box in boxes):
            return NO_POINTS
        if any(in_region(box, PICKED_REGION, task.width, task.height) for box in boxes):
            return PICKED
    return None


def toast_cleared(task):
    """Watch fresh frames for the game's "Not enough AP." toast to clear, for at most `TOAST_FADE` seconds.

    Args:
        task: The running task, whose sleep drops the frame so each OCR reads a new one.
    """
    for _ in polls(task, TOAST_FADE):
        if not any(fold(NO_POINTS) in fold(box.name) for box in task.ocr(*NO_POINTS_REGION) or []):
            return


def confirm(task):
    """Press Enter on the card a key raised, and wait for the play to resolve.

    Args:
        task: The running task.

    Returns:
        The seconds slept waiting, from `resolve`.
    """
    task.send_key(CONFIRM_KEY)
    return resolve(task)


def resolve(task):
    """Wait until the played card has left the middle and two polls in a row read the same hand, for at most `AFTER_CONFIRM` seconds.

    Args:
        task: The running task, just after Enter, whose sleep drops the frame so each OCR reads a new one.

    Returns:
        The seconds slept, not counting the reads between the sleeps.
    """
    last = None
    slept = 0
    for poll, _ in enumerate(polls(task, AFTER_CONFIRM), 1):
        slept = poll * TOAST_POLL
        boxes = task.ocr(*RESOLVE_REGION) or []
        if any(in_region(box, PICKED_REGION, task.width, task.height) for box in boxes):
            last = None
            continue
        hand = [box.name for box in sorted(boxes, key=lambda box: box.x) if in_region(box, HAND_ROW, task.width, task.height)]
        if hand == last:
            logger.debug(f"the play resolved {slept:.2f}s after Enter")
            return slept
        last = hand
    return slept


def unread_key(hand, count, tried):
    """Find a key the hand counter says holds a card that OCR did not read, and that has not been tried yet.

    Args:
        hand: The hand cards read this frame, keyed by position when the read came up short.
        count: The hand size the hand counter reads.
        tried: Keys already pressed blind this turn.

    Returns:
        The key as a string, or None when every card is accounted for.
    """
    read = {card.get("key") for card in hand}
    return next((str(key) for key in range(1, min(count, MAX_KEY) + 1) if str(key) not in read | tried), None)


def is_label(reading):
    """Say whether a reading off the hand is the type label printed under a card, in either language.

    Args:
        reading: The text of one OCR box inside the hand row.

    Returns:
        True when it is a label rather than a name, a key or stray glyphs.
    """
    folded = fold(reading)
    # The fork's matcher takes the first letter or two of a label as one, and a stray glyph must not pass for a raised card.
    return any(label in reading for label in RAISED_LABELS) or (len(folded) >= LABEL_LETTERS and cards.looks_like_label(folded))


def start_attack(task, utils_sortie):
    """Press the Attack button a fight entered from an event opens on.

    Chaos presses it from its own battle handler, but Sortie's never looks. The button hides the end-turn
    button, so upstream's Sortie frame waits for that forever.

    Args:
        task: The running task, whose current frame is searched.
        utils_sortie: Upstream's Sortie module, whose hand count says this is a battle screen at all.

    Returns:
        True when the button was on screen and has been pressed.
    """
    # The hand count is up behind the button, so as in Chaos it keeps the search off every other screen.
    if utils_sortie._read_hand_count(task) is None:
        return False
    button = task.find_one(feature_name=START_ATTACK, box=task.box_of_screen(*START_ATTACK_REGION))
    if not button:
        return False
    task.log_info(f"the fight is waiting on its Attack button, pressing it (match {button.confidence:.2f})")
    # `click_box` waits a second after the click itself.
    task.click_box(button)
    return True


def key_at(left_x, count):
    """Say which key plays the card whose name starts at a given point, from where the hand puts each card.

    Upstream gives the leftmost card it read key 1 and counts on from there, which is wrong whenever OCR missed the
    real first card - a lowered hand read as its one raised card, the fourth, and pressed 1 for a minute.

    Args:
        left_x: The left edge of the card's name, as a screen fraction, from `_hand_cards`.
        count: The hand size the hand counter reads.

    Returns:
        The key as a string, or None for a card beyond the ninth.
    """
    if count <= 1:
        return "1"
    first, last = HAND_SPAN.get(count, WIDEST_SPAN)
    slot = min(max(round((left_x - first) / (last - first) * (count - 1)), 0), count - 1)
    return str(slot + 1) if slot < MAX_KEY else None


def name_start(box, width):
    """Say where a hand card's name begins, reaching back over the letters OCR cut off its front.

    Args:
        box: The card's name box, from `_hand_card_names`.
        width: The frame width in pixels, from `task.width`.

    Returns:
        The left edge of the whole name, as a screen fraction.
    """
    read = fold(box.name)
    cut = fold(cards.canonical(box.name, deck=frozenset(cards.DECK))).find(read) if read else -1
    if cut <= 0:
        return box.x / width
    # Each letter cut off is taken to be as wide as the letters read. Upstream's `x` is the left edge too, so it cannot give the width.
    return (box.x - box.width * cut / len(read)) / width


def padded(image, zoom):
    """Enlarge the Action Point digit and pad it out with black, without which OCR does not find it.

    Args:
        image: The digit, cut from the frame by `task.ocr`.
        zoom: How many times to enlarge it, from `POINTS_ZOOMS`.

    Returns:
        The enlarged digit inside a black border.
    """
    margin = POINTS_MARGIN * zoom
    return cv2.copyMakeBorder(cv2.resize(image, None, fx=zoom, fy=zoom), margin, margin, 2 * margin, 2 * margin, cv2.BORDER_CONSTANT, value=(0, 0, 0))


def points_left(task, frame):
    """Read how many Action Points the turn has left.

    Args:
        task: The running task, for its OCR.
        frame: The frame to read, from `frame_of`.

    Returns:
        The points, or None when no read is sure.
    """
    for zoom in POINTS_ZOOMS:
        read = [box.name.strip() for box in task.ocr(*POINTS_DIGIT, frame=frame, threshold=POINTS_SURE, frame_processor=lambda image: padded(image, zoom)) or []]
        if len(read) == 1 and len(read[0]) == 1 and read[0].isdigit():
            return int(read[0])
    return None


def load_hits():
    """Add the hits earlier runs saved to `cards.HITS`, once a run, ahead of any seen this run."""
    global _hits_loaded
    if _hits_loaded:
        return
    _hits_loaded = True
    try:
        with open(HITS_FILE, encoding="utf-8") as saved:
            for who, figures in json.load(saved).items():
                kept = usable_hits(figures)
                if kept:
                    cards.HITS[who] = collections.deque([*kept, *cards.HITS.get(who, ())], maxlen=cards.HIT_MEMORY)
    except FileNotFoundError:
        pass
    except Exception as error:
        logger.warning(f"could not read the saved hits from {HITS_FILE}, learning them again: {error}")


def usable_hits(figures):
    """Keep the saved hits a plan can count on.

    The file can be edited by hand. A null sorted among the numbers stops the fight, and a NaN reads every sure enemy as killed.

    Args:
        figures: One combatant's value in the saved file.

    Returns:
        Its finite numbers above 0, in order, none for a value that is not a list.
    """
    if not isinstance(figures, list):
        return []
    return [figure for figure in figures
            if isinstance(figure, (int, float)) and not isinstance(figure, bool) and math.isfinite(figure) and figure > 0]


def save_hits():
    """Write every combatant's hits to `HITS_FILE`, so the next run starts with them. A failed write is logged and never ends the fight."""
    try:
        os.makedirs(os.path.dirname(HITS_FILE), exist_ok=True)
        with open(HITS_FILE, "w", encoding="utf-8") as file:
            json.dump({who: [round(figure, 1) for figure in figures] for who, figures in sorted(cards.HITS.items())}, file)
    except Exception as error:
        logger.warning(f"could not save the hits to {HITS_FILE}: {error}")


def team_share(task):
    """Read the share of the team's HP it has now off the readout over the team bar, as "1850/3116".

    Args:
        task: The running task, whose `all_texts` holds the readout.

    Returns:
        The share, 1.0 at full HP, or None when the readout does not read.
    """
    for box in getattr(task, "all_texts", None) or []:
        read = ego.TEAM_HP.search(box.name) if in_region(box, ego.TEAM_READOUT, task.width, task.height) else None
        if read and int(read.group(2)):
            return min(1.0, int(read.group(1)) / int(read.group(2)))
    return None


def board_line(state, unread):
    """Write down what a plan was made against, so a run's decisions can be judged afterwards from its log.

    Args:
        state: The `cards.Board` the plan was made against.
        unread: Whether the Action Point count did not read, so `action_points` is the stand-in for one.

    Returns:
        One line of JSON holding only what the battle screen showed.
    """
    return json.dumps({"action_points": state.action_points, "points_read": not unread, "hand": list(state.hand), "played": list(state.played),
                       "weakness": state.weakness, "invulnerable": state.invulnerable, "enemies": state.enemies,
                       "health": None if state.health is None else round(state.health, 3), "foes": [foe._asdict() for foe in state.foes],
                       "team": state.team},
                      ensure_ascii=False)


def out_of_points(task):
    """Say whether the game has just refused a card for want of Action Points.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        True while the game's "Not enough AP." toast is up.
    """
    return text_in_region(task, NO_POINTS, NO_POINTS_REGION) is not None


def drawing(task):
    """Say whether a card's draw is still on its way to the hand.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        True while a "Draw N card(s)" toast is up.
    """
    box = text_in_region(task, DRAWING, DRAWING_REGION)
    return box is not None and box.name.strip().casefold().startswith("draw")


def draws_shown(task):
    """Count the "Draw N card(s)" toasts anywhere in the effect feed.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        How many are up.
    """
    return sum(fold(box.name).startswith("draw") and DRAWING in box.name and in_region(box, FEED_REGION, task.width, task.height)
               for box in task.all_texts or [])


def attribute_handler(utils):
    """Build the handler that answers a pick among offered cards, created or checked in the Draw Pile, with the one the card picker rates highest.

    Args:
        utils: The loaded `utils` module, for its card reader and click.

    Returns:
        The handler.
    """

    def handle_attribute_choice(task):
        """Take the best of the cards on offer.

        Args:
            task: The running task, whose `all_texts` is the current screen.

        Returns:
            True when a card was taken.
        """
        if not any(text_in_region(task, caption, ATTRIBUTE_CHOICE_REGION) for caption in (ATTRIBUTE_CHOICE, *PLACE_IN_HAND, PROC)):
            return False
        offered = utils.recognize_cards(task, page="attribute choice")
        if not offered:
            return False
        state = cards.Board(health=board.team_after_hit(frame_of(task)))
        named = [(cards.described(card["name"], card["description"]), card) for card in offered]
        name, card = max(named, key=lambda pair: cards.value(pair[0], state))
        task.log_info(f"choosing {name} of {[each for each, _ in named]}")
        utils._move_and_click(task, card["x"], card["y"])
        task.sleep(AFTER_KEY)
        return True

    return handle_attribute_choice


def shown_cost(task, frame, box, printed):
    """Read a hand card's cost off the screen when an effect has lowered it.

    Args:
        task: The running task, for its OCR.
        frame: The frame to read, from `frame_of`.
        box: The card's cost digit, from `board.cost_digit`.
        printed: What the data says the card costs, from `cards.CARD_COST`. None for a name it does not know, whose digit is all there is.

    Returns:
        The lowered cost, or None when the digit is not drawn lowered or reads no lower than the data.
    """
    if printed in (0, cards.X_COST) or not board.cost_lowered(frame, box):
        return None
    if printed == 1:
        # A lowered 1 can only be 0.
        return 0
    read = ego.read_digit(task, frame, box)
    if read is None:
        # OCR seldom reads a lone 0. Live, Mutation's free Ecstasy of Violence was taken for 8 and left unplayed, and a card
        # that really costs more is only refused.
        return None if printed is None else 0
    return read if printed is None or read < printed else None


def remembered(name, hand):
    """Take a reading the data cannot place for the one card of the last hand read that it starts like.

    Args:
        name: The reading, after `cards.canonical` has left it as read.
        hand: The canonical names the turn last read, from `Turn.hand`.

    Returns:
        That card, or `name` when the data knows it, it is too short or a label, or it fits no card or several.
    """
    stub = fold(name)
    if name in cards.CARD_COST or len(stub) < REMEMBERED_STUB or cards.looks_like_label(stub):
        return name
    fits = {real for real in hand if real in cards.CARD_COST and (fold(real).startswith(stub) or one_edit_apart(stub, fold(real)[:len(stub)]))}
    return fits.pop() if len(fits) == 1 else name


def priced(task, utils_sortie, hand):
    """Give each hand card an effect has lowered the cost it shows, since the data only knows the printed one.

    Args:
        task: The running task, on a battle screen.
        utils_sortie: Upstream's Sortie module, for the name boxes the hand was read from.
        hand: Hand cards as `_hand_cards` reads them, with canonical names.

    Returns:
        The hand, each lowered card carrying its shown cost as `cost`.
    """
    frame = frame_of(task)
    names = {box.x / task.width: box for box in utils_sortie._hand_card_names(task) or []}
    shown_hand = []
    for card in hand:
        box = names.get(card.get("left_x"))
        # Live, "rbidenEctasyofVolence" took the assumed cost of 1 and so read as lowered to 0, for a card at 8.
        printed = cards.CARD_COST.get(cards.canonical(card["name"]))
        # From the name as read, not the canonical one. Live, "dden: Dispos" put the box 5 letters right of the digit, and a free
        # Forbidden: Disposable Ego was taken for 1 AP.
        digit = None if box is None else board.cost_digit(name_start(box, task.width), (box.y + box.height / 2) / task.height)
        shown = None if box is None else shown_cost(task, frame, digit, printed)
        if shown is not None:
            logger.debug(f"{card['name']} shows {shown} AP, lowered from {printed}")
            card = {**card, "cost": shown}
        shown_hand.append(card)
    return shown_hand


def note_hand_read(task, utils_sortie):
    """Remember whether this frame's hand read came up empty while the counter still showed cards.

    A card the turn cannot afford is drawn lowered, below the band upstream reads names in. So is every card for a
    moment after a play or a deal, and upstream ends the turn on an empty read either way.

    Args:
        task: The running task, which the note is parked on.
        utils_sortie: Upstream's Sortie module, for its hand counter and name reader.

    Returns:
        The hand size the counter read, or None when it read nothing.
    """
    count = utils_sortie._read_hand_count(task)
    if not count:
        return count
    if utils_sortie._hand_card_names(task):
        setattr(task, UNREAD_HAND, None)
        setattr(task, BLIND, None)
    elif getattr(task, UNREAD_HAND, None) is None:
        setattr(task, UNREAD_HAND, 0)
    return count


def watch_invulnerable(task, turn):
    """Read whether an enemy is invulnerable, logging each change.

    It runs every battle frame, since a boss can turn invulnerable partway through a turn on crossing a health threshold.

    Args:
        task: The running task, on a battle screen.
        turn: The battle's `Turn`, which keeps the reading for the Ego planner and the picker.
    """
    invulnerable = board.enemy_invulnerable(frame_of(task))
    if invulnerable != turn.invulnerable:
        turn.invulnerable = invulnerable
        task.log_info("an enemy is invulnerable this turn, holding attacks that only deal damage" if invulnerable
                      else "no enemy is invulnerable any more, attacking again")


def handle_cards_left(task):
    """Cancel the end of a turn once the game says a card can still be played, when the bot may have missed one.

    That is an end upstream called on an unread hand, or one the picker called holding cards it passed over for cost or the game refused.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        True when the end was called back. False leaves the check to upstream's centre Confirm, which is how an end
        the picker chose on purpose still goes through.
    """
    callbacks = getattr(task, UNREAD_HAND, None)
    unread = callbacks is not None and callbacks < CALLBACKS
    turn = getattr(task, TURN, None)
    # Live, the game refused every card for a turn with all three points to spend, then warned that they could still be played.
    passed = turn is not None and not turn.objected and (turn.priced_out or sorted(turn.refused))
    if not (unread or passed) or not text_in_region(task, CARDS_LEFT, CARDS_LEFT_REGION):
        return False
    cancel = text_in_region(task, CANCEL, CANCEL_REGION)
    if not cancel:
        return False
    if unread:
        task.log_info("the game says cards can still be played, so the hand was not raised yet - cancelling the end of turn")
        setattr(task, UNREAD_HAND, callbacks + 1)
    else:
        task.log_info(f"the game says a card can still be played, so one of {passed} gets another try")
        turn.objected = True
        turn.refused.clear()
    if turn is not None:
        turn.ended = False
    # `click_box` waits a second after the click itself, so a second wait here only held up the cards left to play.
    task.click_box(cancel)
    return True


def press_unread(task, count):
    """Try the hand's keys blind once the game has said a card can still be played but the hand still reads empty.

    Live, a 0 AP card stayed unread over its holographic art while every other card sat lowered out of the name band.

    Args:
        task: The running task, which the presses and the callback count are parked on.
        count: The hand size the hand counter reads.

    Returns:
        True when a key was pressed. Once every key has been tried, the game's next check is left to confirm.
    """
    callbacks = getattr(task, UNREAD_HAND, None)
    if not count or not callbacks or callbacks >= CALLBACKS:
        return False
    last = getattr(task, BLIND, None) or Blind(None, frozenset(), False, False)
    refused = last.refused
    probe = ask_again = False
    if last.key and last.played:
        # The last key played, and every card right of it slid one key left, so the card now on that key is tried next.
        # Going back through end turn instead cost 6.5s a card, for the game to say the same thing again.
        refused = frozenset(key for key in refused if int(key) < int(last.key))
        # At 0 AP only that one card is tried. Live, the sweep pressed every other key into a hand the points could not pay for, 4s each,
        # but a run of holographic 0 AP cards went back through end turn once a card.
        probe = not board.has_action_points(task)
    elif last.key:
        refused |= {last.key}
        ask_again = last.probe
    key = unread_key([], count, refused)
    if key is None:
        setattr(task, UNREAD_HAND, CALLBACKS)
        return False
    if ask_again:
        setattr(task, UNREAD_HAND, 0)
        setattr(task, BLIND, Blind(None, refused, False, False))
        return False
    task.log_info(f"the game says a card can still be played but none of {count} reads, trying key {key}")
    # The game answers the key in the same frame. Live, waiting a frame to confirm each key, then another to see the hand shrink, cost
    # ~3.5s a key, and a 7-card sweep ran 25s.
    setattr(task, BLIND, Blind(key, refused, play_key(task, key), probe))
    return True


def unheld_texts(task):
    """Read the screen without the hand cards a kit is keeping, for a prompt that takes the first card it finds.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        The OCR boxes, less any kept card inside `PROMPT_HAND`.
    """
    kept = kept_boxes([box for box in task.all_texts if in_region(box, PROMPT_HAND, task.width, task.height)])
    return [box for box in task.all_texts if id(box) not in kept]


def prompt_progress(task, utils_sortie):
    """Read upstream's hand prompt, or the pile prompt that shares its caption, off the screen: how many cards it has and how many it asks for.

    Args:
        task: The running task, whose `all_texts` is the current screen.
        utils_sortie: Upstream's Sortie module, for its `find_box_at_point`.

    Returns:
        A `(chosen, need, to_top, from_pile, optional)` tuple, `to_top` True when the cards go to the top of the Draw Pile, `from_pile` True
        when they are picked from a pile into the hand and `optional` True when it may take fewer, or None when this is not the prompt
        or its counter will not read.
    """
    caption = utils_sortie.find_box_at_point(task, *PROMPT_CAPTION)
    total = utils_sortie.find_box_at_point(task, *HAND_COUNTER)
    in_hand = bool(total and HAND_TOTAL.search(total.name))
    from_pile = not in_hand and text_in_region(task, PILE, PILE_LABEL) is not None
    if not (caption and PROMPT_ASKS.search(caption.name) and (in_hand or from_pile)):
        return None
    # Spaced, since a stray glyph beside the counter is read as its own box: live, "0/3" and "1" ran together into "0/31".
    read = PROGRESS.search(" ".join(box.name for box in task.ocr(*PROMPT_PROGRESS) or []))
    return (int(read.group(1)), int(read.group(2)), PROMPT_TOP in caption.name, from_pile, PROMPT_OPTIONAL in caption.name) if read else None


def giving_up_order(name, box, kept, board_now, to_top=False, opener=None):
    """Order the hand cards a prompt could take: dealt-to-you cards first, then by what they do, Upgrades, Mental Breakdown and kit-kept cards last.

    A card sent to the top of the Draw Pile is drawn again next turn, so there the order flips: the most expensive card first, since it
    is the one this turn's Action Points are least likely to cover, then the best of those, and a dealt-to-you card last.

    Args:
        name: The card's canonical name.
        box: The OCR box of its name.
        kept: The `id` of every box a kit is keeping, from `kept_boxes`.
        board_now: A `cards.Board` to rate the card against.
        to_top: Whether the prompt sends the card to the top of the Draw Pile, from `prompt_progress`.
        opener: The card whose play raised the prompt, from `Turn.attempted`, for a kit that feeds it certain cards first.

    Returns:
        A sort key, the card best taken being smallest.
    """
    dealt = cards.category(name) in cards.DEALT_TO_YOU
    # Playing a Mental Breakdown card is how its combatant recovers, so one is only given up once nothing else is left.
    breakdown = name in cards.BREAKDOWN_CARDS
    rating = cards.value(name, board_now)
    if to_top:
        # A card that spends every Action Point left costs the most of all.
        price = cards.cost(name)
        return id(box) in kept, breakdown, dealt, -(math.inf if price == cards.X_COST else price), -rating
    # An Upgrade rates no higher than a basic card, though the turn plays it first for the rest of the fight.
    return -kits.fodder(opener, name, board_now), id(box) in kept, breakdown, not dealt, cards.category(name) == cards.SETUP_CATEGORY, rating


def boost_order(played):
    """Rank the hand for a prompt that boosts a card, if the card that opened it is one that does.

    Args:
        played: The card whose key was pressed last, from `Turn.attempted`, or the Ego fired after it, or None.

    Returns:
        A sort key over `(name, board)`, the card best boosted being smallest, or None when the prompt gives a card up.
    """
    text = cards.description(played) if played else ""
    read = BOOST.search(text)
    if read is None:
        return None
    kind = read["kind"].strip().lower()
    owner = cards.owner(played)
    retain = "Retain effect" in text

    def order(name, board_now):
        if read["own"]:
            # Creations such as Orlea's Swiftie carry no owner in the data, so an unowned card may be the unit's own.
            fits = cards.owner(name) in (owner, None)
        elif kind == "attack":
            fits = cards.category(name) == cards.ATTACK_CATEGORY
        else:
            fits = kind in name.lower()
        return (not fits, retain and RETAIN_LINE not in cards.description(name), cards.category(name) in cards.DEALT_TO_YOU,
                -cards.rated(name, board_now))

    return order


def prompt_cards(task, texts, region=PROMPT_HAND):
    """Pick out the cards a prompt shows.

    Args:
        task: The running task, for the frame size.
        texts: OCR boxes, from the full-screen pass or a read of `region`.
        region: Where the prompt lays its cards out, `PROMPT_HAND` or `PILE_GRID`.

    Returns:
        `(name, box)` for every box inside `region` that names a known card.
    """
    named = [(cards.canonical(box.name), box) for box in texts if in_region(box, region, task.width, task.height)]
    return [(name, box) for name, box in named if name in cards.CARD_COST]


def answer_prompt(task, utils_sortie, chosen, need, to_top=False, from_pile=False, optional=False):
    """Tap the card the hand can best spare, or confirm once the prompt's own counter says enough are chosen.

    A prompt is taken to be giving a card up - to the discard pile, the Draw Pile or Exhaust - unless it sends it to the top of the Draw Pile,
    or the card just played boosts the one picked, or it picks from a pile into the hand.

    Args:
        task: The running task, which the prompt's progress is parked on.
        utils_sortie: Upstream's Sortie module, for its `_move_and_click`.
        chosen: How many cards the prompt's counter reads as chosen.
        need: How many it asks for.
        to_top: Whether the cards go to the top of the Draw Pile, which takes the best card rather than the worst.
        from_pile: Whether the cards are picked from a pile into the hand, which takes the best card and confirms on `PILE_CONFIRM`.
        optional: Whether the prompt may Exhaust fewer than `need`, which takes only cards dealt to the team and then confirms.

    Returns:
        True when the frame was spent tapping or waiting, False once `PROMPT_TAPS` frames pass with no change, for upstream's random pick to try.
    """
    prompt = getattr(task, PROMPT, None)
    if prompt is None:
        prompt = Prompt()
        setattr(task, PROMPT, prompt)
    if chosen > prompt.chosen and prompt.tapped is not None:
        prompt.picked.append(prompt.tapped)
        prompt.taps = 0
    prompt.chosen = chosen
    if chosen >= need:
        task.log_info(f"hand prompt reads {chosen}/{need}, confirming")
        setattr(task, PROMPT, None)
        utils_sortie._move_and_click(task, *(PILE_CONFIRM if from_pile else PROMPT_CONFIRM))
        task.sleep(1)
        return True
    # Under a prompt's glow the full-screen pass can miss every name in the hand, which a read of the hand alone still finds.
    region = PILE_GRID if from_pile else PROMPT_HAND
    hand = prompt_cards(task, task.all_texts, region) or prompt_cards(task, task.ocr(*region) or [], region)
    for picked in prompt.picked:
        taken = next((card for card in hand if card[0] == picked), None)
        if taken is not None:
            hand.remove(taken)
    if prompt.taps >= PROMPT_TAPS:
        task.log_info(f"hand prompt reads {chosen}/{need} after {prompt.taps} tries, leaving it to upstream's random pick")
        setattr(task, PROMPT, None)
        return False
    prompt.taps += 1
    if optional:
        # Live, Unity of Attack and Defense's Epiphany Exhausted two Strikes a play for a turn of Morale, until the Draw Pile was empty.
        hand = [card for card in hand if cards.category(card[0]) in cards.DEALT_TO_YOU]
        if not hand:
            # The prompt stays parked, so a confirm the game refuses still falls to upstream's pick after `PROMPT_TAPS` frames.
            prompt.tapped = None
            task.log_info(f"hand prompt reads {chosen}/{need} with nothing worth Exhausting, confirming")
            utils_sortie._move_and_click(task, *PROMPT_CONFIRM)
            task.sleep(1)
            return True
    if not hand:
        prompt.tapped = None
        task.log_info(f"hand prompt reads {chosen}/{need} but no card in hand reads yet, waiting")
        task.sleep(1)
        return True
    board_now = cards.Board(hand=tuple(name for name, _ in hand))
    turn = getattr(task, TURN, None)
    # Live, Field Overview's "apply Linked" to 2 cards was read as a discard and gave up Water Arrow.
    boost = boost_order((turn.ego_opened or turn.attempted) if turn else None)
    if from_pile:
        # The card goes to hand to be played, so the best one, and a dealt-to-you card only when nothing else is there.
        prompt.tapped, box = min(hand, key=lambda card: (cards.category(card[0]) in cards.DEALT_TO_YOU, -cards.rated(card[0], board_now)))
        doing = "taking"
    elif boost:
        prompt.tapped, box = min(hand, key=lambda card: boost(card[0], board_now))
        doing = "boosting"
    else:
        kept = kept_boxes([box for _, box in hand])
        opener = turn.attempted if turn else None
        prompt.tapped, box = min(hand, key=lambda card: giving_up_order(*card, kept, board_now, to_top, opener))
        doing = "moving to the top" if to_top else "giving up"
    task.log_info(f"hand prompt reads {chosen}/{need}, {doing} {prompt.tapped}")
    x, y = centre_of(box, task.width, task.height)
    utils_sortie._move_and_click(task, x, y + CARD_BODY)
    task.sleep(1)
    return True


def kit_waiting(task, utils_sortie, count):
    """Let a kit hold the turn while the game is about to change the hand by itself.

    An empty read straight after a wait keeps waiting too: a hand reads empty mid-fusion, and upstream ends the turn on one.

    Args:
        task: The running task, which the turn is parked on.
        utils_sortie: Upstream's Sortie module, for its hand reader.
        count: The hand size the counter read.

    Returns:
        True when this frame is spent waiting, capped at `KIT_WAIT` a turn so a change that never comes cannot stall it.
    """
    turn = getattr(task, TURN, None)
    if turn is None:
        return False
    names = [cards.canonical(card["name"]) for card in utils_sortie._hand_cards(task) or []]
    kit = kits.waiting(names, count) if names and count else None
    still = turn.kit_waited and not names and 0 < (count or 0) <= turn.hand_count
    turn.kit_waited = (kit is not None or still) and turn.kit_waits < KIT_WAIT
    if not turn.kit_waited:
        return False
    turn.kit_waits += 1
    task.log_info(f"{kit.name if kit else 'still'} waiting on the hand {names} ({turn.kit_waits}/{KIT_WAIT})")
    task.sleep(KIT_PAUSE)
    return True


def met(task, read):
    """Add the owner of every card read in hand to the party parked on the task.

    Args:
        task: The running task, which the party is parked on.
        read: The hand cards upstream read this frame, with their names as OCR spelled them.

    Returns:
        Every combatant whose card has been read so far, as a frozenset so `cards.canonical` can cache on it.
    """
    party = getattr(task, PARTY, frozenset()) | {cards.owner(cards.canonical(card["name"])) for card in read} - {None}
    setattr(task, PARTY, party)
    return party


def turn_of(task, hand_count):
    """Bring the per-turn bookkeeping up to date and hand it back.

    Args:
        task: The running task, which the state is parked on.
        hand_count: The hand size read this frame.

    Returns:
        The `Turn` in progress, fresh when the hand has just been dealt again.
    """
    turn = getattr(task, TURN, None)
    fight = fight_of(task)
    status = getattr(task, "node_status", None)
    # Upstream builds a new status whenever a run starts, even one whose result page went unread, so the status tells two runs'
    # fights on the same floor and node apart where the place cannot.
    if turn is None or turn.fight != fight or turn.status is not status:
        turn = Turn(hand_count, fight=fight, status=status)
        setattr(task, TURN, turn)
    elif new_turn(turn.hand_count, hand_count, turn.ended):
        # A Finale ends the turn before its press settles, so the deal after it is what says it played.
        played = [*turn.played, turn.attempted] if turn.attempted else turn.played
        if turn.attempted:
            fight_log.resolved(task, turn.attempted, "played", "deal")
        # With no node to tell fights apart, the battle is only known back to the turn before.
        earlier = (*turn.earlier, *played) if fight is not None else played
        turn = Turn(hand_count, played, turn.hand, earlier, fight, turn.retrieved if fight is not None else (), status,
                    (turn.shrugging, turn.absorbed) if fight is not None else ((), ()))
        setattr(task, TURN, turn)
    turn.hand_count = hand_count
    return turn


def end_of_turn(task):
    """Note that end turn was pressed, which settles the card tried last as played since upstream only ends an empty hand.

    Args:
        task: The running task, which the turn is parked on.
    """
    turn = getattr(task, TURN, None)
    if turn is None:
        return
    if turn.attempted is not None:
        if turn.attempted in turn.hand:
            turn.hand.remove(turn.attempted)
        fight_log.resolved(task, turn.attempted, "played", "end turn")
        turn.settle()
    turn.ended = True
    turn.off_screen = False


def noting_end_of_turn(task):
    """Wrap a task's `send_key` so an end turn upstream presses closes the picker's turn too.

    Args:
        task: The running task.

    Returns:
        A stand-in for `task.send_key` that notes an end turn, then presses the key as the task would.
    """
    send_key = task.send_key

    def send(key, *args, **kwargs):
        if key == END_TURN_KEY:
            end_of_turn(task)
        return send_key(key, *args, **kwargs)

    return send


def install():
    """Put the card picker in place of upstream's press-every-key fallback.

    `handle_battle_page` reaches `_try_all_card_keys` as a module global, which Python resolves when the call
    is made, so rebinding it on the module is enough. That leaves every other line of upstream's battle frame
    running exactly as it did. It has two callers, and rebinding takes over both - the other is the escape
    hatch upstream reaches for after a card the list *did* name has failed to play three times running, which
    is usually one there are no Action Points for, so choosing a different card beats flailing at every key.

    Runs once per task load, so it has to be safe to call again: a replacement already in place is left alone
    rather than wrapped in a second one.
    """
    utils = loaded("utils")
    utils_sortie = loaded("utils_sortie")
    if utils is None or utils_sortie is None:
        return
    # Before the guard below, so a mode list loaded after the picker went in still gets it. Story loads last.
    insert_before("handle_center_confirm", handle_cards_left)
    insert_before("handle_card_function_select", attribute_handler(utils))
    # Ahead of whatever closes a boss's intro: tap-to-close in Sortie and Chaos, and in Story also the Enter and Confirm listed before it.
    insert_before("handle_close_page", handle_devour_text, only=("utils_sortie", "utils_chaos"))
    insert_before("handle_center_confirm", handle_devour_text, only=("utils_story",))
    if getattr(utils_sortie._try_all_card_keys, "_en_picker", False):
        return
    blind_fallback = utils_sortie._try_all_card_keys
    read_names = utils_sortie._hand_card_names
    read_hand = utils_sortie._hand_cards

    def _hand_cards(task):
        """Read the hand, keying it by where each card sits whenever OCR read fewer or more cards than the counter.

        Upstream counts keys on from the leftmost card it read, so a missed card shifts every key after it. Done
        here rather than in the picker, because upstream's Play Priority list and the battle recorder read keys
        from this too.

        Args:
            task: The running task.

        Returns:
            The hand cards as upstream reads them, with their keys corrected when the read came up short.
        """
        hand = read_hand(task)
        count = utils_sortie._read_hand_count(task)
        stray = count and any(str(card.get("key") or "").isdigit() and int(card["key"]) > count for card in hand)
        if stray:
            # A key past the hand size cannot exist, so text that is not a card got into the read. Live, a Bleed tooltip
            # was read as "Damage on" and "Combatants" in a hand of 4, pushing the real Bleed to key 9. The data names
            # every real card, so only what it knows is kept and keyed by position below.
            hand = [card for card in hand if cards.canonical(card["name"]) in cards.CARD_COST]
        # Even once the count comes out right: live, Unity of Attack and Defense wrapped onto two lines, read as two cards that halved
        # the spacing upstream keys by, and keyed 1, 3, 5, 5, 7 in a hand of 5.
        if hand and count and (stray or len(hand) != count):
            boxes = {box.x / task.width: box for box in utils_sortie._hand_card_names(task) or []}
            hand = [{**card, "key": key_at(name_start(boxes[card["left_x"]], task.width) if card["left_x"] in boxes else card["left_x"], count)} for card in hand]
            task.log_info(f"read {len(hand)} of {count} cards, so keys come from where each sits: "
                          f"{[(card['name'], card['key']) for card in hand]}")
        return hand

    def read_row(task):
        """Read the hand row on its own, for a name the full-frame pass missed.

        Args:
            task: The running task, inside `standing_in` with upstream's per-box log dropped to debug.

        Returns:
            The name boxes the row reads, and the type label boxes raised in it.
        """
        row = utils._simplify_texts(task.ocr(*HAND_ROW))
        with standing_in(task, all_texts=row):
            names = read_names(task)
        return names, [box for box in row if in_region(box, HAND_ROW, task.width, task.height) and is_label(box.name)]

    def _hand_card_names(task):
        """Read the hand's card names once per OCR pass rather than once per caller.

        Upstream calls this twice a frame - directly, and again inside `_hand_cards` - and the picker would
        have made it three. Each call walks `all_texts` and logs a line for every box on screen, which on a
        battle screen is the noisiest thing the bot does.

        Args:
            task: The running task.

        Returns:
            The name boxes, from this frame's reading or the one already taken from the same OCR pass.
        """
        read_for, names, _ = getattr(task, HAND_CACHE, (None, None, None))
        if read_for is task.all_texts:
            return names
        # Upstream prints one line per box on screen here, plus two summaries - about 26,700 lines of a
        # 244,000-line day. It is a debugging aid for its own region filter, shipped at info level, so it is
        # dropped to debug rather than removed: `python main_debug.py` still shows it when the filter misreads.
        with standing_in(task, log_info=logger.debug):
            names = read_names(task)
            # Holo art on a free card can hide its name from the full-frame pass, and an empty read ends the turn
            # with that card still raised. A crop of just the row reads it. Only an empty read is checked, since
            # a partial one still plays a card and the crop would otherwise run on every frame with a lowered card.
            unnamed = []
            if not names and utils_sortie._read_hand_count(task):
                names, labels = read_row(task)
                if names:
                    logger.debug(f"the hand row alone read {[box.name for box in names]} where the full frame read none")
                else:
                    # Where each raised card's name would start, from the type label under it, for a card whose name never reads.
                    unnamed = [centre_of(box, task.width, task.height)[0] - LABEL_INSET for box in labels]
        setattr(task, HAND_CACHE, (task.all_texts, names, unnamed))
        return names

    def raised_unread_key(task, count, tried):
        """Find the key of a raised card OCR could not name, from the type label printed under it.

        Args:
            task: The running task, whose hand read this frame came up blank.
            count: The hand size the hand counter reads.
            tried: Keys already pressed blind this turn.

        Returns:
            The key as a string, or None when no label shows a raised card on an untried key.
        """
        # Read for what it caches alongside the names: a hit on this frame's reading, never a second OCR pass.
        utils_sortie._hand_card_names(task)
        _, _, unnamed = getattr(task, HAND_CACHE)
        return next((key for key in (key_at(left, count) for left in unnamed) if key and key not in tried), None)

    def second_look(task):
        """Read the hand row once more on a fresh frame, for a card still rising after a play.

        Args:
            task: The running task, whose hand read came up blank on the first frame after a play.

        Returns:
            The names, or failing those the type labels, raised in the hand row. Empty when it is still blank.
        """
        task.sleep(SECOND_LOOK)
        with standing_in(task, log_info=logger.debug):
            names, labels = read_row(task)
        return [box.name for box in names or labels]

    def _try_all_card_keys(task, count):
        """Play the best card in hand, in place of pressing every key in turn.

        Args:
            task: The running task.
            count: The hand size upstream read off the hand counter, which holds steady while OCR drops cards.
        """
        if not utils._get_config_value(task, SMART_CARD_PLAY, True):
            blind_fallback(task, count)
            return

        # Canonical, because OCR spells a name differently from frame to frame and a refusal has to match the
        # card it was about across them.
        read = utils_sortie._hand_cards(task) or []
        party = met(task, read)
        turn = turn_of(task, count)
        named = [{**card, "name": remembered(cards.canonical(card["name"], party, cards.HELD), turn.hand)} for card in read]
        hand = priced(task, utils_sortie, kits.reading(named, count))
        names = [card["name"] for card in hand]
        if drawing(task) and turn.drawing < SETTLE_WAIT:
            turn.drawing += 1
            task.log_info("a draw is still on its way to the hand, so the hand gets a frame to settle")
            task.sleep(KIT_PAUSE)
            return
        turn.drawing = 0
        if not turn.opened and not turn.dealt and count and len(names) < count:
            # Live, a key pressed on the deal's first frame, with 5 of 6 read, played Stealth Reload for Chain Fire.
            turn.dealt = True
            task.log_info(f"the turn's first read has {len(names)} of {count} cards, so the deal gets a frame to settle")
            task.sleep(KIT_PAUSE)
            return
        # Live, Rapid Fire and Sir Kowalski sat lowered out of the name band for 2s after Firing Preparation, and a Reloading played
        # alone ended the turn with two points left. A turn out of points has its cards dimmed for good, so only a lit count waits.
        lit = board.has_action_points(task)
        finale = lit and any(kits.ends_turn(name) for name in names)
        ap = points_left(task, frame_of(task)) if lit and not out_of_points(task) else 0
        lost = unsettled(turn, names, count, KIT_WAIT if finale else SETTLE_WAIT, ap)
        if lost:
            task.log_info(f"read {names} without {lost} from the last frame, so the hand gets a frame to settle")
            task.sleep(KIT_PAUSE)
            return
        turn.hand = list(names)
        load_hits()
        foes = board.enemies(task)

        drew = bool(cards.DRAW.search(cards.description(turn.attempted or ""))) and draws_shown(task) > turn.draws_at_press
        if turn.attempted is not None and not was_refused(turn.attempted, turn.attempted_copies, names, drew):
            chosen_on = turn.attempted_board or cards.Board()
            shrugging, turn.absorbed = cards.shrugging_after(turn.attempted, turn.attempted_target, chosen_on, foes, turn.absorbed)
            for x in sorted(set(shrugging) - set(turn.shrugging)):
                task.log_info(f"the enemy at {x:.3f} shrugged off {turn.attempted}, so no kill is planned on it this fight")
            for x in sorted(set(turn.shrugging) - set(shrugging)):
                task.log_info(f"the enemy at {x:.3f} lost HP to a hit after all, so kills are planned on it again")
            turn.shrugging = shrugging
            # The marks the card was chosen against count too, so the frame that clears one teaches nothing.
            hit = cards.note_hit(turn.attempted, chosen_on.foes, foes, (*chosen_on.shrugging, *shrugging))
            if hit is not None:
                task.log_info(f"{turn.attempted} hit for {hit:.0f} per 100% printed, {len(cards.HITS[cards.owner(turn.attempted)])} hit(s) seen")
                save_hits()
            fight_log.resolved(task, turn.attempted, "played", "hand", foes, hit)
            turn.settle()
        elif turn.attempted is not None and turn.retrieved[turn.attempted] < cards.RETRIEVES.get(turn.attempted, 0):
            # Live, Harmonization: Residual Herb shielded and came straight back, and was given up on as refused.
            task.log_info(f"{turn.attempted} came back to hand on its Retrieve")
            turn.retrieved[turn.attempted] += 1
            fight_log.resolved(task, turn.attempted, "played", "retrieve", foes)
            turn.settle()
        elif turn.attempted is not None:
            turn.misses[turn.attempted] += 1
            # Live, Magnetic Field stayed in hand once with all three points to spend, and was given up on for the turn.
            # Once the game has said a card plays, each one tried is a guess, so a single miss is enough to move on.
            if turn.misses[turn.attempted] >= (1 if turn.objected else REFUSALS):
                turn.refused.add(turn.attempted)
                task.log_info(f"the game would not play {turn.attempted}, leaving it for the rest of this turn")
                fight_log.resolved(task, turn.attempted, "refused", "hand", foes)

        # A turn whose count does not read is planned against a full three and corrected by what the game will actually accept.
        unread = ap is None
        points = (UNREAD_MID_TURN if turn.played else cards.BASE_ACTION_POINTS) if unread else ap
        # An attack's flash can pass for extra counters, and an enemy that dies stays gone. Too few only values all-enemy damage as before.
        # The enemies read also count those behind an X diamond, read or not, while one read at 0 HP is dying and stays out of both.
        seen = max(len(board.enemy_counters(frame_of(task))), len(foes))
        # A raised card dims the counters it is not aimed at, so its frame would hold the turn's count low.
        if seen and not board.card_raised(frame_of(task)):
            turn.enemies = min(turn.enemies or seen, seen)
        if turn.weakness is None:
            # Read again until a frame shows one. Live, a turn's first frame showed none and its second showed Order.
            turn.weakness = board.weakness(task)
            if turn.weakness and turn.opened:
                task.log_info(f"enemies turn out weak to {turn.weakness}")
        if not turn.opened:
            turn.opened = True
            against = f"enemies weak to {turn.weakness}" if turn.weakness else "no shared enemy weakness"
            budget = f"{points} Action Points to spend" if points else "no Action Points"
            task.log_info(f"turn opens with {budget}, {turn.enemies} enemy counter(s), {against}, hand {names}")
        state = cards.Board(action_points=points, weakness=turn.weakness, hand=tuple(names), played=tuple(turn.played),
                            last_turn=turn.last_turn, battle=(*turn.earlier, *turn.played), hand_size=count or 0, kept=turn.kept, invulnerable=turn.invulnerable, enemies=turn.enemies or 1,
                            health=board.team_after_hit(frame_of(task)), foes=foes, team=team_share(task), shrugging=turn.shrugging,
                            devours=fight_devours(task))
        task.log_info(f"board {board_line(state, unread)}")
        made = []
        card = choose(hand, state, turn.refused, made)
        if card is None and unread and points < cards.BASE_ACTION_POINTS:
            card = choose(hand, state._replace(action_points=cards.BASE_ACTION_POINTS), turn.refused, made)
        if card is None and (turn.objected or not lit):
            # The game said a card is still playable, or the readout is dark while a card read by name sits raised, which only a playable
            # card does. Either way the best of those passed over for cost is tried as if affordable, since the data's cost can be wrong
            # for this copy, as for a Distortion card read without its prefix.
            card = choose([held for held in hand if cards.price(held) > 0], state._replace(action_points=cards.BASE_ACTION_POINTS),
                          turn.refused, made)
        fight_log.planned(task, turn, state, hand, made, card, unread)
        turn.priced_out = []
        if card is None and not names:
            # Upstream ends an empty hand itself, so there is nothing here to do and nothing to say.
            return
        turn.attempted = None
        # A card OCR missed is still in hand. Live, an unread Cobalt Light was left behind with points to spend,
        # so each missing key is tried once before giving up on the turn. At 0 AP only once the game says a card still plays,
        # since live a crowded hand read 1 of 7 and the 0 AP card among the other 6 was never tried.
        blind = unread_key(hand, count, turn.blind) if points or turn.objected else None
        # It also goes ahead of a dealt card only being cleared. Live, a Distortion took the point an unread Hew needed.
        if blind and (card is None or not cards.worth_playing(card["name"])):
            passed = "none worth playing" if card is None else f"only {card['name']} to clear"
            task.log_info(f"read {len(names)} of {count} cards and {passed}, trying unread key {blind}")
            turn.blind.add(blind)
            if not play_key(task, blind):
                task.log_info(f"key {blind} did not play, moving on")
            return
        if card is None:
            if not points:
                turn.priced_out = [name for name in names if cards.cost(name) > 0 and name not in turn.refused]
            spent = "" if points else ", no Action Points left"
            task.log_info(f"nothing left worth playing in {names}{spent}, ending the turn")
            end_of_turn(task)
            task.send_key(END_TURN_KEY)
            task.sleep(AFTER_KEY)
            return

        name = card["name"]
        task.log_info(f"playing {name} for {cards.price(card)} AP on key {card['key']}, "
                      f"worth {cards.value(name, state):.0f}{', to kill an enemy' if card.get('kills') else ''}")
        turn.attempted = name
        turn.looked_again = False
        turn.ego_opened = None
        turn.attempted_copies = names.count(name)
        turn.attempted_board = state
        turn.attempted_target = card.get("target")
        turn.draws_at_press = draws_shown(task)
        tested.played(name)
        if not play_key(task, card["key"], name, card.get("target"), tuple(foe.x for foe in state.foes), state.enemies > len(state.foes)):
            # Live, each unaffordable key waited out its Enter, a few seconds a card. The toast already says it stays in hand.
            task.log_info(f"{name} did not play, moving on")
            turn.refused.add(name)
            turn.attempted = None
            fight_log.resolved(task, name, "refused", "toast")
        elif kits.ends_turn(name):
            # A Finale ends the turn with no end-turn key, and the next deal only starts a fresh turn once one has been ended. The press
            # still settles as played or refused like any other, since the game can refuse a Finale too.
            turn.ended = True

    original_page = utils_sortie.handle_battle_page

    def handle_battle_page(task):
        """Start a fight still waiting on its Attack button, otherwise run upstream's battle frame with the Ego choice answered from the screen.

        Args:
            task: The running task.

        Returns:
            True when the Attack button was pressed, otherwise whatever upstream's own handler returns.
        """
        if controls_locked_wait(task, utils_sortie):
            return True
        if start_attack(task, utils_sortie):
            return True
        count = note_hand_read(task, utils_sortie)
        if count is not None:
            fight_devours(task, seen=True)
        if kit_waiting(task, utils_sortie, count) or press_unread(task, count):
            return True
        turn = getattr(task, TURN, None)
        if count is None and turn is not None and task.all_texts and not utils_sortie._hand_card_names(task):
            # Off the battle screen, which is also how a fight won by a card ends without anyone pressing end turn. An Ego's cut-in
            # blanks the whole screen instead, and a hand prompt rising hides only the counter. Live, the cards each added then grew
            # the hand into a false new turn.
            turn.ended = turn.off_screen = True
            record = getattr(task, fight_log.RECORD, None)
            ending = record is not None and not record.closed
            fight_log.left(task)
            if ending and record.closed:
                # Story counts no nodes, so a fight starting inside `DEVOUR_GAP` would otherwise inherit the flag and keep it.
                setattr(task, DEVOURS, None)
        elif count == 0 and turn is not None and turn.ended:
            # The hand is discarded at end turn, so the next deal is a new turn even when it is no bigger than what was left.
            turn.hand_count = 0
        waiting = count == 0 and (turn is None or turn.ended)
        waits = getattr(task, DEAL_WAITS, 0) + 1 if waiting and ego.finish_turn_up(task) else 0
        setattr(task, DEAL_WAITS, waits)
        if waiting:
            # The counter reads 00/10 under the Start Turn banner, before the deal. Live, upstream ended a Story fight's first turn on it.
            if waits <= DEAL_WAIT:
                task.log_info("the hand counter reads 0 before the deal, so it gets a frame to settle")
                return True
            # Live, a turn that played out its hand was taken as ended and then waited on 00/10 for good, so upstream ends it.
            task.log_info(f"the hand counter has read 0 for {DEAL_WAIT} frames with the turn still open, so it is ended")
            setattr(task, DEAL_WAITS, 0)
        if count:
            turn = turn_of(task, count)
            if turn.off_screen:
                # A hit's numbers over a hidden hand look the same for a frame. Live, that guess ended a turn holding 3 cards and points.
                logger.debug("the hand counter is back with no new deal, so the frame off the battle screen did not end the turn")
                turn.ended = turn.off_screen = False
            if getattr(task, TEAM_WANTED, False) and not (turn.played or turn.attempted):
                setattr(task, TEAM_WANTED, False)
                return True
            watch_invulnerable(task, turn)
            if ego.take_turn(task, utils_sortie, turn):
                return True
            # Upstream ends the turn on a blank read, and the game did not warn. Live, Flower of Devoured Fate's discard closed with
            # Last-Ditch Assault and its 5 bullets still lowered, and the turn ended on 2 points.
            if not turn.ended and not utils_sortie._hand_card_names(task):
                if unsettled(turn, [], count):
                    task.log_info(f"the hand reads blank under a counter of {count}, so it gets a frame to settle")
                    task.sleep(KIT_PAUSE)
                    return True
                key = raised_unread_key(task, count, turn.blind)
                if key:
                    task.log_info(f"the hand reads blank but a card's type label is raised on key {key}, so it is played rather than ending the turn")
                    turn.blind.add(key)
                    if not play_key(task, key):
                        task.log_info(f"key {key} did not play, moving on")
                    return True
                if turn.attempted is not None and not turn.looked_again:
                    turn.looked_again = True
                    raised = second_look(task)
                    if raised:
                        task.log_info(f"a second look {SECOND_LOOK}s after {turn.attempted} found {raised} rising, so the turn goes on")
                        return True
                    logger.debug(f"a second look {SECOND_LOOK}s after {turn.attempted} found the hand still blank")
        with standing_in(utils_sortie, random=EgoChoice(task, utils_sortie.random)), standing_in(task, send_key=noting_end_of_turn(task)):
            return original_page(task)

    replace("handle_battle_page", handle_battle_page)
    original_hand_select = utils_sortie.handle_battle_hand_select
    original_return = utils_sortie.handle_return_to_draw_pile

    def handle_battle_hand_select(task):
        """Answer the hand prompt card by card against its own counter, or run upstream's random pick among the cards no kit is keeping.

        Args:
            task: The running task.

        Returns:
            True when this frame answered the prompt, otherwise whatever upstream's own handler returns.
        """
        progress = prompt_progress(task, utils_sortie)
        if progress is not None and answer_prompt(task, utils_sortie, *progress):
            return True
        with standing_in(utils_sortie, random=KeepHeld(utils_sortie.random)):
            return original_hand_select(task)

    def handle_return_to_draw_pile(task):
        """Run upstream's return-to-draw-pile prompt, which takes the leftmost card, over a hand without the cards a kit is keeping.

        Args:
            task: The running task.

        Returns:
            Whatever upstream's own handler returns.
        """
        with standing_in(task, all_texts=unheld_texts(task)):
            return original_return(task)

    replace("handle_battle_hand_select", handle_battle_hand_select)
    replace("handle_return_to_draw_pile", handle_return_to_draw_pile)

    # Marked so a later task load recognises the replacement and does not wrap it in itself.
    _try_all_card_keys._en_picker = True
    utils_sortie._try_all_card_keys = _try_all_card_keys
    utils_sortie._hand_card_names = _hand_card_names
    utils_sortie._hand_cards = _hand_cards
    # Upstream's own card-name filter excludes the type label printed under each card, but it lists only the
    # Chinese labels. On the Global client they are drawn in English, so every one of them passed straight
    # through and was read as a card in hand. Wrapped rather than replaced: the catalog rewrites some English
    # labels back into Chinese, and upstream's list is what catches those.
    reads_as_card = utils_sortie._is_card_name

    def _is_card_name(name):
        """Say whether a reading off the hand names a card, in either language.

        Args:
            name: The text the reader returned for one hand card.

        Returns:
            True when both upstream's filter and this fork's agree it is a card.
        """
        return bool(reads_as_card(name)) and cards.is_card_name(name)

    utils_sortie._is_card_name = _is_card_name
    logger.info("sortie battles now pick a card instead of pressing every key")


def padlock_mask(patch):
    """Keep only the padlock's flat grey, so it matches whatever the fight draws behind it.

    Args:
        patch: The pixels to reduce, in BGR.

    Returns:
        A single-channel image, 255 where the pixel is the padlock's grey and 0 elsewhere.
    """
    return cv2.inRange(hsv_of(patch), LOCK_LOW, LOCK_HIGH)


def auto_locked(task):
    """Say whether the fight shows the padlock of one that does not allow Auto, remembering it through a shaded prompt.

    Args:
        task: The running task, whose frame is the battle screen.

    Returns:
        True when the last plainly drawn Auto button was the padlock, or when none has been drawn plainly yet.
    """
    frame = frame_of(task)
    patch = patch_of(frame, AUTO_SLOT)
    # The brightest channel is the HSV value, so this needs no conversion.
    if patch is not None and patch.size and patch.max() >= PLAIN_BUTTON:
        setattr(task, AUTO_LOCKED, story.find_icon(frame, LOCK_IMAGE, LOCK_MATCH, AUTO_SLOT, padlock_mask) is not None)
    return getattr(task, AUTO_LOCKED, True)


def fight_controls_locked(task):
    """Say whether Fast Forward is drawn crossed out with a diagonal slash and no amber, as in a locked fight.

    Returns:
        True when the Fast Forward patch shows the bright lower-left to upper-right slash without amber, else False.
    """
    patch = patch_of(frame_of(task), FAST_FORWARD_SLOT)
    if patch is None or not patch.size:
        return False
    hsv = hsv_of(patch)
    amber = cv2.inRange(hsv, FAST_FORWARD_AMBER_LOW, FAST_FORWARD_AMBER_HIGH).mean() / 255.0
    if amber > FAST_FORWARD_AMBER_MAX:
        return False
    bright = cv2.inRange(hsv, FAST_FORWARD_STROKE_LOW, FAST_FORWARD_STROKE_HIGH) > 0
    total = int(bright.sum())
    if total == 0:
        return False
    height, width = bright.shape
    radius = max(1, round(0.03 * min(height, width)))
    x0, y0 = FAST_FORWARD_SLASH_FROM[0] * (width - 1), FAST_FORWARD_SLASH_FROM[1] * (height - 1)
    x1, y1 = FAST_FORWARD_SLASH_TO[0] * (width - 1), FAST_FORWARD_SLASH_TO[1] * (height - 1)
    hits = 0
    for step in range(FAST_FORWARD_SLASH_SAMPLES):
        fraction = step / (FAST_FORWARD_SLASH_SAMPLES - 1)
        px = int(round(x0 + fraction * (x1 - x0)))
        py = int(round(y0 + fraction * (y1 - y0)))
        if bright[max(0, py - radius):min(height, py + radius + 1), max(0, px - radius):min(width, px + radius + 1)].any():
            hits += 1
    if hits / FAST_FORWARD_SLASH_SAMPLES < FAST_FORWARD_SLASH_COVER:
        return False
    yy, xx = np.mgrid[0:height, 0:width]
    dx, dy = x1 - x0, y1 - y0
    distance = np.abs(dy * (xx - x0) - dx * (yy - y0)) / np.hypot(dx, dy)
    band = max(2.0, 0.065 * min(height, width))
    return int((bright & (distance <= band)).sum()) / total >= FAST_FORWARD_SLASH_SHARE


def controls_locked_wait(task, utils_sortie):
    """Hold the turn without input while Fast Forward is crossed out, stopping after `LOCKED_CONTROLS_SECONDS`.

    Args:
        task: The running task, whose frame and hand counter are checked.
        utils_sortie: The loaded Sortie module, for the hand counter.

    Returns:
        True when the frame is claimed (either waiting or stopped), False when controls are normal or off a turn.
    """
    if not fight_controls_locked(task):
        setattr(task, LOCKED_CONTROLS, None)
        return False
    if utils_sortie._read_hand_count(task) is None:
        return False
    now = time.monotonic()
    stored = getattr(task, LOCKED_CONTROLS, None)
    since = now if stored is None or now - stored[1] > STALL_GAP else stored[0]
    setattr(task, LOCKED_CONTROLS, (since, now))
    if now - since < LOCKED_CONTROLS_SECONDS:
        return True
    setattr(task, LOCKED_CONTROLS, None)
    give_up(task, LOCKED_CONTROLS_STOP)
    return True


def unless_locked(auto_check, stalled=None, name="handle_story_auto", utils_sortie=None):
    """Wrap a mode's Auto handler so it lets a fight with Auto locked through to the borrowed screens.

    Args:
        auto_check: The mode's `handle_battle_auto_check`, which turns Auto on and claims every battle frame.
        stalled: Answers a locked frame instead, True when it stopped the run, or None to always let it through.
        name: The replacement's name. It does not start with the Auto handler's, so installing again leaves it alone.
        utils_sortie: The loaded Sortie module, so a fight with controls locked stops before Auto or card keys run.

    Returns:
        The replacement.
    """
    def handle_story_auto(task):
        if utils_sortie is not None and controls_locked_wait(task, utils_sortie):
            return True
        if auto_locked(task):
            return stalled is not None and stalled(task)
        return auto_check(task)

    handle_story_auto.__name__ = name
    return handle_story_auto


def auto_check_at(handlers):
    """Find a mode's Auto handler in its list.

    Args:
        handlers: The mode's page handlers.

    Returns:
        Its index, or None once it has been wrapped or when the list has none.
    """
    names = [getattr(handler, "__name__", "") for handler in handlers]
    return next((at for at, name in enumerate(names) if name.startswith(AUTO_CHECK)), None)


def borrowed_screens(utils_sortie, skipped=()):
    """Take Sortie's battle screens from its list rather than the module, so they carry the card picker `install` put there.

    Args:
        utils_sortie: The loaded Sortie module.
        skipped: Names to leave out.

    Returns:
        The handlers, in Sortie's order.
    """
    return [handler for handler in utils_sortie.PAGE_HANDLERS
            if getattr(handler, "__name__", "") in BATTLE_SCREENS and handler.__name__ not in skipped]


def fight_story_battles():
    """Have Story mode play the battles that lock the game's Auto with Sortie's screens, and leave Auto to the rest."""
    utils_sortie = loaded("utils_sortie")
    utils_story = loaded("utils_story")
    if utils_sortie is None or utils_story is None:
        return
    index = auto_check_at(utils_story.PAGE_HANDLERS)
    if index is None:
        return
    screens = borrowed_screens(utils_sortie)
    utils_story.PAGE_HANDLERS[index:index + 1] = [unless_locked(utils_story.PAGE_HANDLERS[index], utils_sortie=utils_sortie), *screens]
    logger.info(f"story battles with Auto locked now play with Sortie's screens: {[handler.__name__ for handler in screens]}")


def stalling(utils_sortie):
    """Build the check that stops Chaos once a fight with Auto locked has stopped moving on.

    Args:
        utils_sortie: The loaded Sortie module, for the hand counter.

    Returns:
        The check, taking the task and answering True when it stopped the run.
    """
    def stalled(task):
        count = utils_sortie._read_hand_count(task)
        if count is None:
            return False
        turn = getattr(task, TURN, None)
        # A card played, a hand read differently, end turn pressed or a fresh deal all change this.
        seen = (count,) if turn is None else (count, turn, len(turn.played), tuple(turn.hand), turn.ended)
        now = time.monotonic()
        last_seen, since, last = getattr(task, STALL, (None, now, now))
        if seen != last_seen or now - last > STALL_GAP:
            since = now
        setattr(task, STALL, (seen, since, now))
        if now - since < STALL_SECONDS:
            return False
        give_up(task, STALL_MESSAGE)
        return True

    return stalled


def fight_chaos_battles():
    """Have Chaos play the battles that lock the game's Auto with Sortie's screens, stopping on one that stops moving on."""
    utils_sortie = loaded("utils_sortie")
    utils_chaos = loaded("utils_chaos")
    if utils_sortie is None or utils_chaos is None:
        return
    # The recorder finds the Auto handler by its exact name, which the gate takes away, so it goes in first and the gate
    # keeps locked frames from it as well.
    observe.install()
    handlers = utils_chaos.PAGE_HANDLERS
    index = auto_check_at(handlers)
    if index is None:
        return
    # Chaos already checks for a crash and the weakness panel ahead of its Auto handler.
    ahead = {getattr(handler, "__name__", "") for handler in handlers[:index]}
    screens = borrowed_screens(utils_sortie, ahead)
    handlers[index:index + 1] = [unless_locked(handlers[index], stalling(utils_sortie), "handle_chaos_auto", utils_sortie=utils_sortie), *screens]
    logger.info(f"chaos battles with Auto locked now play with Sortie's screens: {[handler.__name__ for handler in screens]}")


def apply():
    """Have the card picker stand in for upstream's fallback, and Story and Chaos fight their own battles, once the modes have been imported."""
    global _patched
    if _patched:
        return
    register(install)
    register(fight_story_battles)
    register(fight_chaos_battles)
    _patched = True
