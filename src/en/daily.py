"""Run the daily chores from the Lobby: close its popups, claim attendance, mail, Activity rewards, achievements and the Carnival's attendance, visit Dream Park, invest in the goal Combatants, approve policies, claim the Exploration rewards, stop on the Lobby.

The Lobby, its menu and the Mail screen sit next to buttons that delete mail, open the Shop, refill Aether with Crystals,
open Rescue or quit the game. So Daily presses only the fixed targets in `TARGETS`, each on the one screen it belongs to,
every press goes through `press`, which refuses a box that reads as any of those, and each target has a per-run limit.
The tutorial stops it with nothing pressed, and so does a screen Daily does not know for 30 seconds, unless one of
its chores is under way: that chore is then skipped with one press back, and the run goes on from the Lobby. An unlock
banner is closed on its `Tap the screen.`, and one that offers a tutorial or a story move stops Daily with nothing pressed.

The Activity window and the Achievement screen pay out for free, one tap per claim. A claim is pressed only while its
button reads ready, by its caption or its orange or blue face, never a `Move` that leaves the window, and two claims in
a row that open nothing stop Daily. The Activity window's two unlabelled middle tabs are never pressed. While the
Lobby shows the Nightmare Carnival's banner, one press on a pending attendance day claims every pending day; without
the banner the chore is skipped. The Event list visit opens The Path of a Captain first and claims each reached tier.
The finish line counts what left the screen where that reads reliably, and the presses where it does not. Once the
Simulation step has made an entry or the invest step a spend, the Activity window is opened once more at the end, for
what those earned.

The park spends only its own profit, a free counter that refills while the player is away. Its rows are read by
`dream_park`, and one is pressed only when its price reads as a plain park number. When the ride it wants is further
down, the list is dragged a short way, a few times a visit at most. Once a visit, the panel's Skill tab gets AI Automation
upgraded while one level pays for itself by the next visit, then Another Happy Day while Happiness lags, and no other
skill is ever pressed.

With a goal list set, one of the last chores invests in the listed Combatants, one at a time in the list's order, from materials
the account already holds: a Promotion, Level Up to the cap, the assigned Partner's Promotion and Level Up, Potential node
01 on each and node 02 on the first. `invest` reads every panel, and a spend is pressed only when its button reads the go
word on the same pass as a met counter and a Units cost that leaves the Units to keep. What each one is still short of, and
how far each was read, is written to `invest.GOALS_FILE` as the step goes. Nothing is merged, replenished, bought or dismantled.

With `Spend Aether in Simulation` on, a step before investing, or after it when no fresh goal file has read every goal
unit, spends the Aether that refills by itself in Combat Training on
what that file says the goal units are short of, as `farm_plan` plans it, down to `Aether to Keep`. Aether Cells, orbs and
Crystals are spent only through Recharge Aether's `确认`, which nothing presses: any line of that dialog gets its X and a
stop. `Enter` is pressed only on the planned stage, Difficulty and cost read on one pass with a lit face, a result's
`确认` once, never `Retry` or `Next Difficulty`, and after every fight the Aether and Aether Cells counts must show no more
than the entry's cost went.

While the Lobby shows waiting policies, the Policy Office's documents are stamped when the choice rule picks the right
option (`policy_choice`), each on a fresh read whole for 2 seconds with nothing `press` refuses on the screen but an
option's `Obtain Crystals x<number>`, a reward. A document the rule decides for the left option is left pending: no drop on
the left document has worked on the live client. Nono's greeting on the day's first Ark City visit gets up to 3 taps. The
objective a Chaos energy storm asks for there is never chosen: its screen gets the back arrow, and the policies end.
Last, The Blue Pot's Reward Info is opened from the Lobby's Chaos to claim the Exploration Record's ready rewards. The
detail's Enter is never pressed, and on the prompt to resume an open run nothing is pressed and no key is sent.

Imported by ok-script before `ok_tasks/` is on `sys.path`, so upstream is reached only through `handlers.loaded`.
"""

import math
import re
import time
from collections import Counter, namedtuple
from contextlib import suppress
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from ok import Logger, TriggerTask
from ok.device.interaction_methods.post_message import PostMessageInteraction

from src.en import battle, chaos_entry, dream_park, farm_plan, invest, runs, unlock_banner
from src.en.handlers import loaded
from src.en.screen import centre_of, colour_share, frame_of, hsv_of, in_region, patch_of, text_in_region
from src.en.dialog_ticks import UNTICKED, box_state
from src.en.game_data import COMBATANTS
from src.en.spend_guard import (ACCOUNT, DELETION, MONEY, PURCHASE, RESCUE_HEADER, RESCUE_PHRASES, RETREAT, COMPACT_SKIP_DIALOG, cleaned,
                                folded, handle_rescue_screen, marker_in, shown)
from src.en.story import AFTER_TAP, SKIP_IMAGE, SKIP_MATCH, find_icon, grey, tap
from src.en.story_relay import SAVE_LIMIT, SAVE_LIMIT_REGION
from src.en.stuck_stop import HELD

logger = Logger.get_logger(__name__)

# The modes Daily may never run beside. Their own `enable`s know nothing of Daily, so `apply` teaches them.
OTHER_MODES = ("ChaosMode", "SortieMode", "StoryMode")

# What Daily presses, by name. A point is fixed by the screen's layout; None is a text button, pressed on the box OCR read.
BANNER_CLOSE = "the entry banner's X"
NOTICE_CLOSE = "the Notice board's X"
MENU = "the Lobby's Menu"
ENVELOPE = "the menu's Mail"
MENU_CLOSE = "the menu's X"
CLAIM_ALL = "Claim All"
ITEMS_CLOSE = "the Items Obtained caption"
MAIL_CLOSE = "the Mail popup's X"
WAKE = "the faded Lobby's sky"
EVENT = "the menu's Event"
DREAM_PARK = "the Event list's Dream Park"
EVENT_LEAVE = "the Event list's back arrow"
ENTER_PARK = "Enter Amusement Park"
PARK_ACHIEVEMENTS = "the event page's Achievements"
PAGE_LEAVE = "the event page's back arrow"
PARK_MANAGE = "the park's Manage"
PARK_OPERATE = "the park's Operate"
PANEL_CLOSE = "the park panel's back arrow"
PARK_LEAVE = "the park's back arrow"
PARK_RANK = "Amusement Park Rank"
RANK_UP = "Rank Up"
RANK_CLOSE = "the Rank screen's X"
RANK_RESULT_CLOSE = "the Rank result's caption"
UPGRADE = "a ride's Upgrade"
BUILD = "a ride's Build"
CLAIM = "an achievement's claim ring"
MANAGEMENT_TAB = "the Achievements' Management tab"
ACHIEVEMENTS_LEAVE = "the Achievements' back arrow"
RULES_CANCEL = "the Rules of Good Order's 取消"
PROFIT_CLOSE = "the Profit Report's caption"
STORY_SKIP = "the story bar's Skip"
SKIP_TICK = "the skip dialog's Do not show box"
SKIP_CONFIRM = "the skip dialog's 确认"
ATTENDANCE_CLAIM = "the attendance popup's Claim Reward"
ATTENDANCE_CLOSE = "the attendance popup's X"
SKILL_TAB = "the park panel's Skill tab"
FACILITIES_TAB = "the park panel's Facilities tab"
SKILL_UPGRADE = "AI Automation's Upgrade"
HAPPY_DAY_UPGRADE = "Another Happy Day's Upgrade"
ACTIVITY = "the menu's Activity"
GUIDE_TAB = "the Activity window's Growth Guide tab"
SCHEDULE_TAB = "the Activity window's daily schedule tab"
WEEKLY_TAB = "the Activity window's weekly schedule tab"
LOG_TAB = "the Activity window's Achievement Log tab"
ACTIVITY_CLOSE = "the Activity window's X"
GUIDE_CLAIM = "a Growth Guide card's Claim Reward"
STAGE_CLAIM = "the Growth Guide's stage reward"
SCHEDULE_CLAIM = "the daily schedule's Claim All"
GOAL_CLAIM = "a weekly goal's Goal Achieved"
MILESTONE_CLAIM = "a weekly milestone"
LOG_CLAIM = "the Achievement Log's claim"
ACHIEVEMENT_ENTRY = "the menu's Achievement"
JOURNEY_CARD = "the Achievement screen's Journey Log card"
CATEGORY_TABS = ("the Achievement screen's Journey Log tab", "the Achievement screen's Exploration Attitude tab",
                 "the Achievement screen's Traces of Obliteration tab", "the Achievement screen's Overcoming Adversity tab")
CATEGORY_CLAIM = "an achievement category's Claim All"
CARDS_LEAVE = "the Achievement screen's back arrow"
CATEGORY_LEAVE = "an achievement category's back arrow"
CARNIVAL_BANNER = "the Lobby's Nightmare Carnival banner"
CARNIVAL_TAB = "the Carnival's Attendance Check tab"
CARNIVAL_DAY = "a pending Carnival attendance day"
CARNIVAL_LEAVE = "the Carnival's back arrow"
CAPTAIN_ENTRY = "the Event list's The Path of a Captain"
CAPTAIN_CLAIM = "a Path of a Captain tier's Claim Reward"
INVEST_ENTRY = "the Lobby's Combatants"
UNIT_CARD = "a goal Combatant's card"
LIST_LEAVE = "the Combatant List's back arrow"
DETAILS_LEAVE = "the Details screen's back arrow"
STATS_TAB = "the Details screen's Stats tab"
PARTNERS_TAB = "the Details screen's Partners tab"
POTENTIAL_TAB = "the Details screen's Potential tab"
OPEN_PROMOTION = "the Stats tab's Promotions"
OPEN_LEVEL_UP = "the Stats tab's Level Up"
PARTNER_UPGRADE = "the Partners tab's 强化"
PROMOTE = "a Promotions panel's Promotions"
AUTO_REGISTER = "the Level Up panel's Auto Register"
LEVEL_UP = "the Level Up panel's Level Up"
PANEL_LEAVE = "an upgrade panel's back arrow"
NODE_01_ENTRY = "Potential node 01"
NODE_02_ENTRY = "Potential node 02"
ACTIVATE = "a node panel's Activate"
NODE_LEAVE = "the node panel's back arrow"
RESULT_CLOSE = "an upgrade result's caption"
ESCAPE_BACK = "the back arrow on a screen Daily does not know"
POPUP_CLOSE = "the X of a popup Daily does not know"
GRAPHICS_CLOSE = "the Graphic Settings' X"
TITLE_TAP = "the title screen's TOUCH TO START"
UNLOCK_CLOSE = "the unlock banner's caption"
SIM_ENTRY = "the Lobby's Simulation"
COMBAT_TRAINING = "the Simulation hub's Combat Training"
SIM_TABS = {tab: f"Combat Training's {tab} tab" for tab in ("Growth", "Combatants", "Partners", "Potential")}
SIM_STAGE = "a Combat Training stage row"
DIFF_RIGHT = "the next Difficulty up"
DIFF_LEFT = "the next Difficulty down"
LOCKED_CLOSE = "the Content locked caption"
EFF_MINUS = "Combat Efficiency's minus"
EFF_PLUS = "Combat Efficiency's plus"
SIM_ENTER = "the formation's 进入"
HIGHER_ENTER = "the higher Difficulty dialog's 进入"
PREP_TICK = "Battle Prep's Do not show again box"
PREP_ENTER = "Battle Prep's 进入"
AUTO = "the fight's Auto"
RESULT_CONFIRM = "the Simulation result's 确认"
RECHARGE_CLOSE = "Recharge Aether's X"
FORMATION_BACK = "the formation's back arrow"
LIST_BACK = "the stage list's back arrow"
HUB_BACK = "the Simulation hub's back arrow"
CHAOS_ENTRY = "the Lobby's Chaos"
CHAOS_CARD = "the Chaos hub's Chaos Manifestation"
PLANET = "the map's The Blue Pot"
REWARD_INFO = "The Blue Pot's Reward Info"
RECORD_CLAIM = "the Exploration Record's claim"
RECORD_CLOSE = "the Exploration Record's X"
DETAIL_BACK = "The Blue Pot's back arrow"
MAP_BACK = "the Chaos Manifestation map's back arrow"
CHAOS_BACK = "the Chaos hub's back arrow"
CHAOS_FORMATION_BACK = "the Chaos Manifestation formation's back arrow"
ARK_ENTRY = "the Lobby's Ark City"
OFFICE_ENTRY = "Ark City's Policy Office"
POLICY_CARD = "the Policy Office's policy card"
POLICY_RESULT_CLOSE = "the approved policy's result"
UNLOCK_POPUP_CANCEL = "the mission unlock popup's 取消"
CHAIN_CARD_CONFIRM = "the completed policy chain's 确认"
DOCUMENT_BACK = "the policy document's back arrow"
OFFICE_BACK = "the Policy Office's back arrow"
ARK_BACK = "Ark City's back arrow"
GREETING_NEXT = "Nono's greeting"
STORM_CLOSE = "the Chaos energy storm card's caption"
RELIEF_BACK = "the relief choice's back arrow"
# Every Dream Park screen draws its back arrow at the same place, and each press of it takes one screen back. The
# Achievement screen draws its own there too.
BACK = (0.041, 0.046)
# The Simulation screens draw theirs a little higher. The Difficulty strip keeps the selected Difficulty at x 0.832 and
# its neighbours at 0.783 and 0.880; the Efficiency buttons and Auto are drawn without a caption.
SIM_BACK = (0.042, 0.044)
TARGETS = {
    BANNER_CLOSE: (0.968, 0.049),
    NOTICE_CLOSE: (0.911, 0.120),
    MENU: (0.959, 0.046),
    ENVELOPE: (0.962, 0.280),
    MENU_CLOSE: (0.961, 0.049),
    MAIL_CLOSE: (0.936, 0.093),
    WAKE: (0.300, 0.420),
    CLAIM_ALL: None,
    ITEMS_CLOSE: None,
    EVENT: (0.783, 0.088),
    DREAM_PARK: None,
    EVENT_LEAVE: BACK,
    ENTER_PARK: None,
    PARK_ACHIEVEMENTS: None,
    PAGE_LEAVE: BACK,
    PARK_MANAGE: (0.087, 0.294),
    PARK_OPERATE: (0.087, 0.473),
    PANEL_CLOSE: BACK,
    PARK_LEAVE: BACK,
    PARK_RANK: (0.804, 0.906),
    RANK_UP: None,
    RANK_CLOSE: (0.977, 0.137),
    RANK_RESULT_CLOSE: None,
    UPGRADE: None,
    BUILD: None,
    CLAIM: None,
    MANAGEMENT_TAB: (0.100, 0.270),
    ACHIEVEMENTS_LEAVE: BACK,
    RULES_CANCEL: None,
    PROFIT_CLOSE: None,
    STORY_SKIP: None,
    SKIP_TICK: (0.392, 0.532),
    SKIP_CONFIRM: None,
    ATTENDANCE_CLAIM: None,
    ATTENDANCE_CLOSE: (0.933, 0.127),
    SKILL_TAB: (0.892, 0.185),
    FACILITIES_TAB: (0.714, 0.185),
    SKILL_UPGRADE: None,
    HAPPY_DAY_UPGRADE: None,
    ACTIVITY: None,
    GUIDE_TAB: (0.057, 0.120),
    SCHEDULE_TAB: (0.057, 0.231),
    WEEKLY_TAB: (0.057, 0.340),
    LOG_TAB: (0.057, 0.680),
    ACTIVITY_CLOSE: (0.940, 0.115),
    GUIDE_CLAIM: None,
    STAGE_CLAIM: (0.873, 0.247),
    SCHEDULE_CLAIM: None,
    GOAL_CLAIM: None,
    MILESTONE_CLAIM: None,
    LOG_CLAIM: (0.800, 0.290),
    ACHIEVEMENT_ENTRY: None,
    JOURNEY_CARD: (0.141, 0.600),
    CATEGORY_TABS[0]: (0.111, 0.138),
    CATEGORY_TABS[1]: (0.111, 0.220),
    CATEGORY_TABS[2]: (0.111, 0.302),
    CATEGORY_TABS[3]: (0.111, 0.387),
    CATEGORY_CLAIM: None,
    CARDS_LEAVE: BACK,
    CATEGORY_LEAVE: BACK,
    CARNIVAL_BANNER: None,
    CARNIVAL_TAB: (0.120, 0.330),
    CARNIVAL_DAY: None,
    CARNIVAL_LEAVE: BACK,
    CAPTAIN_ENTRY: None,
    CAPTAIN_CLAIM: None,
    INVEST_ENTRY: None,
    UNIT_CARD: None,
    LIST_LEAVE: BACK,
    DETAILS_LEAVE: BACK,
    STATS_TAB: None,
    PARTNERS_TAB: None,
    POTENTIAL_TAB: None,
    OPEN_PROMOTION: None,
    OPEN_LEVEL_UP: None,
    PARTNER_UPGRADE: None,
    PROMOTE: None,
    AUTO_REGISTER: None,
    LEVEL_UP: None,
    PANEL_LEAVE: BACK,
    # The Potential map writes no caption on either node, so each is pressed at the point that opened it on the live
    # client: node 01 always, node 02 only while its counter reads just below, at (0.442, 0.887).
    NODE_01_ENTRY: (0.309, 0.814),
    NODE_02_ENTRY: (0.442, 0.835),
    ACTIVATE: None,
    NODE_LEAVE: BACK,
    RESULT_CLOSE: None,
    ESCAPE_BACK: BACK,
    POPUP_CLOSE: None,
    GRAPHICS_CLOSE: (0.932, 0.091),
    TITLE_TAP: None,
    UNLOCK_CLOSE: None,
    SIM_ENTRY: None,
    COMBAT_TRAINING: None,
    **{tab: None for tab in SIM_TABS.values()},
    SIM_STAGE: None,
    DIFF_RIGHT: (0.880, 0.295),
    DIFF_LEFT: (0.783, 0.295),
    LOCKED_CLOSE: None,
    EFF_MINUS: (0.695, 0.830),
    EFF_PLUS: (0.968, 0.831),
    SIM_ENTER: None,
    HIGHER_ENTER: None,
    PREP_TICK: (0.403, 0.723),
    PREP_ENTER: None,
    AUTO: (0.831, 0.054),
    RESULT_CONFIRM: None,
    RECHARGE_CLOSE: (0.797, 0.133),
    FORMATION_BACK: SIM_BACK,
    LIST_BACK: SIM_BACK,
    HUB_BACK: SIM_BACK,
    CHAOS_ENTRY: None,
    CHAOS_CARD: None,
    PLANET: None,
    REWARD_INFO: None,
    RECORD_CLAIM: (0.341, 0.806),
    RECORD_CLOSE: (0.940, 0.143),
    DETAIL_BACK: BACK,
    MAP_BACK: BACK,
    CHAOS_BACK: BACK,
    CHAOS_FORMATION_BACK: BACK,
    ARK_ENTRY: None,
    # The overview reads the Policy Office and the Starshine Diner as one box, so the office is pressed where it opened on
    # the live client, on the building above the label's left half.
    OFFICE_ENTRY: (0.220, 0.880),
    POLICY_CARD: (0.730, 0.550),
    # The result has no caption: a tap on its open middle closes it, kept above where an unlock banner draws its button.
    POLICY_RESULT_CLOSE: (0.500, 0.570),
    UNLOCK_POPUP_CANCEL: None,
    CHAIN_CARD_CONFIRM: None,
    DOCUMENT_BACK: BACK,
    OFFICE_BACK: BACK,
    ARK_BACK: BACK,
    # Each tap on the greeting's lower middle shows its next line, and the one after its last opens the overview. Esc
    # does nothing there.
    GREETING_NEXT: (0.500, 0.820),
    STORM_CLOSE: None,
    RELIEF_BACK: BACK,
}
# How many upgrades one park visit may press, one level each, so the cap only bounds a loop that has gone wrong, and how
# many achievement claims: the event has 23 achievements.
UPGRADE_CAP = 200
CLAIM_CAP = 30
# How many AI Automation presses one visit may make, and as many for Another Happy Day; the price rule and the Happiness
# still needed end them far sooner.
SKILL_CAP = 30
# How many short drags down the Facilities list each opening of it may make, and the whole visit: the list opens at its
# top after every Rank Up and Skill tab trip, and the lagging ride sat one drag down on each of four openings in one
# visit. Then how many down the Skill tab one trip may make, how far a name must move for a drag to count as having
# moved the list, and the seconds handed to ok-script's swipe, as the debug port hands them: 20 steps 10 ms apart.
SCROLL_CAP = 3
SCROLL_VISIT_CAP = 12
SKILL_SCROLL_CAP = 2
SCROLL_MOVED = 0.01
DRAG_DURATION = 0.2
# How often each target may be pressed in one run. Claim All, the wake tap, Rank Up and Claim Reward get one retry for a
# tap the game ignored, and the skip dialog's box is tapped once a run; the rest allow two retries for a screen slow to
# change. A target leading to another screen counts only until that screen shows (`ARRIVALS`), so a later step, or the
# next round of the park, may press it again. The Activity claims only bound a loop gone wrong: a Growth Guide stage has
# up to 10 cards and the next stage may have ready ones, and one milestone press took every reached tier. An achievement
# category's Claim All counts afresh for each category. One press on a Carnival day took every pending day, and The Path
# of a Captain has five tiers. The invest step's way between its screens counts afresh as each screen shows
# (`INVEST_ARRIVALS`), and its spends afresh for each goal unit, so each spend limit is that unit's own. The presses
# of a skip count afresh for each skip, so each is made once a skip at most. The unlock banner's caption counts afresh
# for each banner, told by its line, since one level can raise two banners in a row. A Simulation entry's presses count
# afresh for each entry, and the Difficulty steps for each formation visit; Recharge Aether's X goes once a run.
# Reward Info, the Exploration Record's claim and the relief choice's back arrow get one retry, the stamp's result two
# closes for each approval.
TAP_LIMITS = {BANNER_CLOSE: 3, NOTICE_CLOSE: 3, MENU: 3, ENVELOPE: 3, MENU_CLOSE: 3, MAIL_CLOSE: 3, WAKE: 2, CLAIM_ALL: 2, ITEMS_CLOSE: 3,
              EVENT: 3, DREAM_PARK: 3, EVENT_LEAVE: 3, ENTER_PARK: 3, PARK_ACHIEVEMENTS: 3, PAGE_LEAVE: 3, PARK_MANAGE: 3, PARK_OPERATE: 3,
              PANEL_CLOSE: 3, PARK_LEAVE: 3, PARK_RANK: 3, RANK_UP: 2, RANK_CLOSE: 3, RANK_RESULT_CLOSE: 3, UPGRADE: UPGRADE_CAP, BUILD: 3,
              CLAIM: CLAIM_CAP, MANAGEMENT_TAB: 3, ACHIEVEMENTS_LEAVE: 3, RULES_CANCEL: 3, PROFIT_CLOSE: 3, STORY_SKIP: 3, SKIP_TICK: 1,
              SKIP_CONFIRM: 3, ATTENDANCE_CLAIM: 2, ATTENDANCE_CLOSE: 3, SKILL_TAB: 3, FACILITIES_TAB: 3, SKILL_UPGRADE: SKILL_CAP,
              HAPPY_DAY_UPGRADE: SKILL_CAP, ACTIVITY: 3, GUIDE_TAB: 3, SCHEDULE_TAB: 3, WEEKLY_TAB: 3, LOG_TAB: 3, ACTIVITY_CLOSE: 3,
              GUIDE_CLAIM: 15, STAGE_CLAIM: 3, SCHEDULE_CLAIM: 2, GOAL_CLAIM: 6, MILESTONE_CLAIM: 2, LOG_CLAIM: 2, ACHIEVEMENT_ENTRY: 3,
              JOURNEY_CARD: 3, **{tab: 3 for tab in CATEGORY_TABS}, CATEGORY_CLAIM: 2, CARDS_LEAVE: 3, CATEGORY_LEAVE: 3,
              CARNIVAL_BANNER: 3, CARNIVAL_TAB: 2, CARNIVAL_DAY: 2, CARNIVAL_LEAVE: 3, CAPTAIN_ENTRY: 3, CAPTAIN_CLAIM: 6,
              INVEST_ENTRY: 3, UNIT_CARD: 3, LIST_LEAVE: 3, DETAILS_LEAVE: 3, STATS_TAB: 3, PARTNERS_TAB: 3, POTENTIAL_TAB: 3,
              OPEN_PROMOTION: 3, OPEN_LEVEL_UP: 3, PARTNER_UPGRADE: 3, PANEL_LEAVE: 3, NODE_01_ENTRY: 3, NODE_02_ENTRY: 3, NODE_LEAVE: 3,
              RESULT_CLOSE: 3, PROMOTE: 2, LEVEL_UP: 6, AUTO_REGISTER: 8, ACTIVATE: 10, ESCAPE_BACK: 1, POPUP_CLOSE: 1, GRAPHICS_CLOSE: 1, TITLE_TAP: 3,
              UNLOCK_CLOSE: 3, SIM_ENTRY: 3, COMBAT_TRAINING: 3, **{tab: 3 for tab in SIM_TABS.values()}, SIM_STAGE: 3, DIFF_RIGHT: 3,
              DIFF_LEFT: 3, LOCKED_CLOSE: 2, EFF_MINUS: 10, EFF_PLUS: 10, SIM_ENTER: 2, HIGHER_ENTER: 1, PREP_TICK: 1, PREP_ENTER: 2, AUTO: 2,
              RESULT_CONFIRM: 2, RECHARGE_CLOSE: 1, FORMATION_BACK: 3, LIST_BACK: 3, HUB_BACK: 3, CHAOS_ENTRY: 3, CHAOS_CARD: 3, PLANET: 3,
              REWARD_INFO: 2, RECORD_CLAIM: 2, RECORD_CLOSE: 3, DETAIL_BACK: 3, MAP_BACK: 3, CHAOS_BACK: 3, ARK_ENTRY: 3, OFFICE_ENTRY: 3,
              POLICY_CARD: 3, POLICY_RESULT_CLOSE: 2, UNLOCK_POPUP_CANCEL: 3, CHAIN_CARD_CONFIRM: 1, DOCUMENT_BACK: 3, OFFICE_BACK: 3, ARK_BACK: 3,
              GREETING_NEXT: 3, STORM_CLOSE: 3, RELIEF_BACK: 2, CHAOS_FORMATION_BACK: 3}
# What one goal unit may spend in a run: one Promotion for the Combatant and one for its Partner, three Level Up presses
# on each of their panels, and ten node levels in all.
LEVEL_CYCLES = 3
ACTIVATE_CAP = 10
TOWARD_MAIL = (MENU, ENVELOPE)

# What `press` refuses whatever it was asked to press: mail deletion, the Shop, a purchase, Crystals or any account
# currency, a real price, Rescue, and a retreat word such as the Escape that abandons an open run. Read off the box under
# the point, folded as the spend guard folds it.
REFUSED_GROUPS = (ACCOUNT, PURCHASE, DELETION, MONEY, RETREAT)
SHOP = ("shop", "商店")

# Each screen as `(left, top, right, bottom)` screen fractions around where its captions read on the Global client.
# The Lobby: Story where upstream's own Lobby stop reads it, at (0.884, 0.156), and Combatants at (0.867, 0.617). The open
# menu slides that column left, Story to (0.581, 0.091), so the Lobby never reads as itself under the menu.
LOBBY_STORY = ("故事", (0.85, 0.12, 0.92, 0.20))
LOBBY_COMBATANTS = ("Combatants", (0.82, 0.58, 0.92, 0.66))
# The Lobby's Rescue button, read as `营救` at (0.885-0.887, 0.703-0.705), also under the popups drawn over the Lobby.
LOBBY_RESCUE_REGION = (0.85, 0.68, 0.92, 0.73)
# The open menu: Achievement at (0.808, 0.520) and Arkhianon Supply at (0.825, 0.160).
MENU_ACHIEVEMENT = ("Achievement", (0.76, 0.49, 0.86, 0.55))
MENU_SUPPLY = ("Arkhianon Supply", (0.77, 0.13, 0.88, 0.19))
# The Notice board's two tabs, at (0.216, 0.119) and (0.403, 0.119).
NOTICE_TAB = ("Notice", (0.15, 0.08, 0.30, 0.16))
UPDATE_TAB = ("Update", (0.33, 0.08, 0.47, 0.16))
# The Mail popup's title at (0.107, 0.090) and its `003 / 100` count at (0.844, 0.090). Its X sits 0.024 right of a
# column of three dots, and the envelope beside the title, which OCR reads as `√`, is no back arrow.
MAIL_TITLE = ("Mail", (0.06, 0.06, 0.16, 0.12))
MAIL_COUNT_REGION = (0.78, 0.06, 0.90, 0.12)
MAIL_COUNT = re.compile(r"\d{3}/100")
# Claim All, read at (0.194, 0.904). `Delete read mail` reads 0.19 to its right, so the band stops short of it.
CLAIM_ALL_REGION = (0.12, 0.86, 0.28, 0.95)
# Claim All's face between its icon and its caption: orange while there is mail to claim, a flat grey (195, 195, 195) once
# there is none. A press on the grey button opens nothing and only shows `All items in the mail have been received.`,
# centred at (0.500, 0.275).
CLAIM_ALL_FACE = (0.085, 0.880, 0.150, 0.925)
GREYED_LOW = np.array((0, 0, 150))
GREYED_HIGH = np.array((180, 30, 230))
GREYED_SHARE = 0.9
MAIL_EMPTY = ("All items in the mail have been received", (0.30, 0.22, 0.70, 0.33))
# Items Obtained's title at (0.502, 0.377) and its close caption at (0.501, 0.935), above the `进入` at (0.500, 0.978).
ITEMS_TITLE = ("Items Obtained", (0.40, 0.33, 0.60, 0.42))
ITEMS_CAPTION = ("点击屏幕关闭窗口", (0.40, 0.90, 0.60, 0.965))
# The daily attendance popups the game opens on the first Lobby of a game day: `Invitation to a New Journey` at
# (0.690, 0.169) with `Permanent` at (0.833, 0.229), or `Emergency Rescue Protocol` at (0.686, 0.171) with a countdown
# such as `18d 16h` at (0.844, 0.228), and seven day cards whose today's card shows an orange Claim Reward. The X at
# (0.933, 0.127) is drawn before the claim too, though OCR reads it as `X` only after. The Event list's pages read
# their titles and tags outside both regions.
ATTENDANCE_TITLE_REGION = (0.60, 0.15, 0.76, 0.19)
ATTENDANCE_TITLES = ("Invitation to a New Journey", "Emergency Rescue Protocol")
ATTENDANCE_TAG_REGION = (0.79, 0.21, 0.87, 0.25)
ATTENDANCE_TAG = ("Permanent", ATTENDANCE_TAG_REGION)
ATTENDANCE_COUNTDOWN = re.compile(r"^(\d+d( ?\d+h)?|\d+h( ?\d+m)?|\d+m)$")
ATTENDANCE_CARDS = ("Claim Reward", (0.38, 0.25, 0.90, 0.90))
# The tutorial's Skip Tutorial pill, read at (0.879, 0.055) wherever it shows. Its outline spans x 0.818-0.992 and
# y 0.020-0.091, over the Lobby's Menu, the banner's X and the menu's X, and a tap on it skips the tutorial.
SKIP_TUTORIAL = ("Skip Tutorial", (0.0, 0.0, 1.0, 1.0))

# The entry banner shows no stable text, so it is told by its X with the three dots beside it, cut from a 1080p capture.
# The X scored 1.00 on the banner it was cut from; the plain X of a node or mission detail, at the same place, at most 0.835
# over 439 captures, and the Lobby and the open menu 0.21 at most.
BANNER_CLOSE_IMAGE = Path(__file__).with_name("images") / "lobby_banner_close.png"

# The Event list: its title at (0.109, 0.048) and the column heading at (0.091, 0.138). It opens on its first event, not
# the last one viewed. Dream Park's page: its title at (0.814, 0.167), Enter Amusement Park at (0.775, 0.901) and
# Achievements at (0.551, 0.900); the `New Event! [Rules of Good Order]` banner at (0.803, 0.803) is never pressed.
EVENT_TITLE = ("Event", (0.06, 0.02, 0.16, 0.08))
EVENT_HEADING = ("Recommended Events", (0.0, 0.10, 0.20, 0.17))
PARK_TITLE = ("Nightmare Dream Park", (0.70, 0.13, 0.93, 0.20))
PARK_ENTER = ("Enter Amusement Park", (0.68, 0.87, 0.87, 0.93))
PARK_ACHIEVEMENTS_BUTTON = ("Achievements", (0.48, 0.87, 0.62, 0.93))
# The park's left column, Manage at (0.087, 0.294) and Operate at (0.087, 0.473), drawn on the park view and beside each panel.
PARK_MANAGE_TAB = ("Manage", (0.03, 0.26, 0.14, 0.32))
PARK_OPERATE_TAB = ("Operate", (0.03, 0.44, 0.14, 0.50))
# The Manage panel: Visitor Emotions at (0.705, 0.633), Amusement Park Rank at (0.804, 0.906), and its title naming the
# Rank, `The Amusement Park All the Buzz Is About Rank 5` at (0.804, 0.313).
MANAGE_EMOTIONS = ("Visitor Emotions", (0.62, 0.60, 0.80, 0.66))
MANAGE_RANK = ("Amusement Park Rank", (0.72, 0.88, 0.89, 0.93))
MANAGE_TITLE_REGION = (0.65, 0.29, 0.97, 0.34)
RANK_NUMBER = re.compile(r"rank\s*(\d+)\s*$", re.I)
# The Facilities list: its title at (0.803, 0.274) and the hint under it at (0.802, 0.930).
FACILITIES_TITLE = ("Facilities", (0.75, 0.25, 0.86, 0.30))
FACILITIES_HINT = ("Press and hold", (0.70, 0.90, 0.90, 0.96))
# The same panel's Skill tab, opened on the star tab at (0.892, 0.185) beside Facilities' tent at (0.714, 0.185): its
# title at (0.803, 0.274) and the same hint under it.
SKILL_TITLE = ("技能", (0.75, 0.25, 0.86, 0.30))
# The Amusement Park Rank screen's title at (0.501, 0.137), and the result over it: `Rank 6 Achieved` at (0.500, 0.521)
# with its close caption at (0.500, 0.938).
RANK_TITLE = ("Amusement Park Rank", (0.40, 0.10, 0.60, 0.17))
RANK_ACHIEVED = re.compile(r"rank\s*\d+\s*achieved", re.I)
RANK_ACHIEVED_REGION = (0.35, 0.47, 0.65, 0.57)
RANK_CAPTION = ("点击屏幕关闭窗口", (0.40, 0.90, 0.60, 0.97))
# Every Rank Up seen so far was free: nothing else read within 0.07 above or below its pill, the card's benefit lines
# ending at 0.80 over a pill at 0.90. A box there with a digit, or one `press` refuses, is a price, and Daily pays none.
# Cards stand 0.25 apart.
RANK_PRICE_HALF_WIDTH = 0.10
RANK_PRICE_HALF_HEIGHT = 0.07
# The event's achievements: `Event Special Rewards` at (0.184, 0.045); its second tab lists the ride-level rewards as
# `Reach [Merry-Go-Round] Level 50`.
ACHIEVEMENTS_TITLE = ("Event Special Rewards", (0.08, 0.0, 0.30, 0.09))
# The dialog a tap on the park's Rules of Good Order raises, a timed game Daily never plays: its line at (0.502, 0.423)
# and its 取消 at (0.347, 0.631), with 确认 at (0.667, 0.631).
RULES_LINE = ("This event takes place after reaching the highest Rank", (0.25, 0.38, 0.75, 0.48))
RULES_BUTTONS = (("取消", (0.28, 0.60, 0.42, 0.66)), ("Cancel", (0.28, 0.60, 0.42, 0.66)))
# The Profit Report the park opens on after time away, its caption where the Rank result draws its own: title at
# (0.500-0.501, 0.356) and caption at (0.499-0.500, 0.938). Under it the park's Operate does not read.
PROFIT_TITLE = ("Profit Report", (0.40, 0.32, 0.60, 0.40))
PROFIT_CAPTION = ("点击屏幕关闭窗口", (0.40, 0.90, 0.60, 0.97))
BANNER_CORNER = (0.90, 0.0, 1.0, 0.12)
BANNER_MATCH = 0.92

# The open menu's Activity, at (0.790, 0.232). The Activity window is told by its tab's title at (0.17-0.21, 0.112), which
# OCR reads with a stray `I` or `|` in front at times. The Achievement screen's `Journey Log` tab label reads at
# (0.09-0.11, 0.138), inside that band, and never holds a title. The order is the order the tabs are visited in.
MENU_ACTIVITY = ("Activity", (0.75, 0.21, 0.83, 0.26))
ACTIVITY_TITLE_REGION = (0.10, 0.08, 0.40, 0.14)
GUIDE, SCHEDULE, WEEKLY, LOG = "Growth Guide", "Achievement schedule", "Weekly Schedule", "Achievement Log"
ACTIVITY_TABS = {GUIDE: GUIDE_TAB, SCHEDULE: SCHEDULE_TAB, WEEKLY: WEEKLY_TAB, LOG: LOG_TAB}
ACTIVITY_PHASES = tuple(ACTIVITY_TABS)
# The season tab the window opens on by the game's own choice, whichever tab was used last. Nothing on its pane is ever
# pressed: Daily leaves it for the next tab in `ACTIVITY_PHASES`. Its pane's own texts tell the window when the title does not read.
OPERATION = "Operation"
OPERATION_SIGNS = (("Galactic Medal", (0.75, 0.17, 0.95, 0.25)), ("Seasonal Chaos", (0.10, 0.60, 0.50, 0.80)))
# The ready faces' colours, in OpenCV's HSV: orange on the Activity window, blue on the Achievement screen. A greyed
# button or ring has none of either.
ORANGE_LOW, ORANGE_HIGH = np.array((5, 120, 150)), np.array((25, 255, 255))
BLUE_LOW, BLUE_HIGH = np.array((100, 120, 150)), np.array((125, 255, 255))
FACE_SHARE = 0.5
# Growth Guide: ready cards read `Claim Reward` at y 0.854, x 0.391, 0.584 and 0.780, and sort first; a fourth card is
# cut at the right edge (`Clai` at 0.934), outside the band. Unfinished cards read `Move`, which leaves the window. Once
# every card is claimed the stage ring at (0.873, 0.247) turns orange: 0.25-0.31 of its patch, against 0.0 otherwise.
GUIDE_CLAIMS = ("Claim Reward", (0.30, 0.82, 0.86, 0.89))
STAGE_RING = (0.858, 0.225, 0.888, 0.270)
STAGE_SHARE = 0.15
# Daily schedule: Claim All at (0.226, 0.838), its face orange (0.87) while a reached tier waits and a flat grey after.
SCHEDULE_BUTTON_REGION = (0.12, 0.80, 0.30, 0.87)
SCHEDULE_FACE = (0.12, 0.81, 0.27, 0.87)
# Weekly schedule: a finished goal's button reads `Goal Achieved` at y 0.869, its face orange (0.75-0.77) around the
# caption; `Mission Records Shop` at (0.188, 0.844) lies left of the band. A goal opens no Items Obtained: its card leaves
# the row and the progress at (0.176, 0.560), `220/1000`, rises by 100. A reached, unclaimed milestone draws its label
# (100, 200, 400, 600) orange, 0.13 of the label's patch against 0.0 claimed or unreached, and one press on its icon above
# took every reached tier.
GOAL_REGION = (0.30, 0.84, 0.86, 0.90)
GOAL_FACE_HALF = (0.055, 0.02)
WEEKLY_PROGRESS_REGION = (0.12, 0.54, 0.24, 0.58)
WEEKLY_PROGRESS = re.compile(r"(\d+)/\d+")
MILESTONES = (((0.405, 0.22), (0.385, 0.290, 0.430, 0.320)), ((0.545, 0.22), (0.525, 0.290, 0.570, 0.320)),
              ((0.685, 0.22), (0.665, 0.290, 0.710, 0.320)), ((0.825, 0.22), (0.805, 0.290, 0.850, 0.320)))
MILESTONE_SHARE = 0.05
# Achievement Log: reached, unclaimed levels sort first, and the top row's claim at (0.800, 0.290) is then orange
# (0.17-0.32); claimed or unreached it shows a grey waveform (0.0). One press takes every reached level.
LOG_RING = (0.785, 0.265, 0.815, 0.315)
LOG_SHARE = 0.1
# What a claim press must never land on, besides what `press` refuses: the `Move` that leaves the window for a mission,
# and on the Carnival `Check-In Make-Up`, which sells missed days, and Exchange's `Go`, which opens the shop.
NEVER_CLAIM = ("move", "go")
NEVER_CLAIM_PARTS = ("makeup",)
# The Achievement screen: its title at (0.143, 0.045). It opens on four category cards, `Journey Log` captioned at
# (0.141, 0.689); inside a category the same name labels the first left tab at (0.105, 0.138), and the open category's
# name heads the list at (0.376-0.428, 0.131), read as `Exploratin Atitude` at times, so each is told by its start.
# Claim All at (0.910, 0.163) has a blue face (0.81) while anything in that category is ready and a flat grey after.
ACHIEVEMENT_TITLE = ("Achievement", (0.08, 0.02, 0.22, 0.08))
CARDS_JOURNEY = ("Journey Log", (0.08, 0.66, 0.20, 0.72))
CATEGORY_JOURNEY_TAB = ("Journey Log", (0.04, 0.11, 0.18, 0.17))
CATEGORY_HEADER_REGION = (0.25, 0.10, 0.60, 0.16)
CATEGORY_NAMES = ("journey", "explor", "traces", "overcom")
CATEGORY_BUTTON_REGION = (0.84, 0.12, 0.98, 0.20)
CATEGORY_FACE = (0.85, 0.14, 0.97, 0.19)
# Claim All as OCR reads it: `Claim AIl`, `Claim AlI` and `Claim AIll` as well.
CLAIM_ALL_TEXT = re.compile(r"clalmal{2,3}")
# How many Achievement Log levels a press took, read off the screen: every reached level's orange ring in the claim
# column, 0.00048 of a 1080p frame each, three of them at y 0.291, 0.503 and 0.653 before one press took all three,
# against none after.
LOG_COLUMN = (0.77, 0.22, 0.83, 0.97)
LOG_RING_AREA = 0.00025

# The Lobby's Nightmare Carnival banner, read at (0.101, 0.396) while the event runs. Another banner in its place reads
# otherwise, so the chore is skipped rather than its spot tapped. The Carnival window: its title at (0.169, 0.047), the
# `Attendance Check` tab label at (0.109, 0.369), which takes a tap only on its left part, and the open tab's heading,
# `Attendance` at (0.795, 0.165); Exchange and Welcome Gift head their tabs at (0.906, 0.169) and (0.880, 0.164).
LOBBY_CARNIVAL = ("Nightmare Carnival", (0.02, 0.36, 0.20, 0.43))
CARNIVAL_TITLE = ("Nightmare Carnival", (0.08, 0.02, 0.30, 0.08))
CARNIVAL_ATTENDANCE_TAB = ("Attendance Check", (0.04, 0.33, 0.18, 0.41))
CARNIVAL_HEADING = ("Attendance", (0.70, 0.13, 0.88, 0.20))
# How long a Carnival window with only its title or only its tab label reading, as under a popup or after one OCR miss,
# is given before the chore is left by the back arrow: the settle time plus a navigation wait.
CARNIVAL_UNREAD_WAIT = 5
# A pending day's bar under its card, y 0.872-0.915, is filled violet (HSV 133, 148, 215) round a white download icon;
# a claimed or unreached day's bar is dark (value 72-103). Columns of violet or white, at least half the strip, make a
# bar; a run of them 0.06 wide and mostly violet is a pending day, 0.107 wide on the capture. A card cut at the list's
# left edge shows 0.013 of its bar and is left. `Check-In Make-Up` at (0.811, 0.398) and Exchange's `Go` lie outside it.
CARNIVAL_BARS = (0.22, 0.875, 0.99, 0.912)
CARNIVAL_DAY_Y = 0.885
BAR_LOW, BAR_HIGH = np.array((120, 90, 170)), np.array((145, 220, 255))
BAR_WHITE_LOW, BAR_WHITE_HIGH = np.array((0, 0, 200)), np.array((180, 70, 255))
BAR_COLUMN_SHARE = 0.5
BAR_VIOLET_SHARE = 0.5
BAR_WIDTH = 0.06

# The Event list's The Path of a Captain, read cut as `le Path of a Captain` or joined as `The Path of aCaptain`. Its
# page: the title at (0.823, 0.166) and one button per Captain level tier at y 0.914, `Claim Reward` under a reached,
# unclaimed tier, `Claimed` or `Insufficient level` under the others.
CAPTAIN_ENTRY_TEXT = "pathofacaptain"
CAPTAIN_TITLE = ("The Path of a Captain", (0.70, 0.13, 0.95, 0.20))
CAPTAIN_CLAIMS = ("Claim Reward", (0.25, 0.89, 0.99, 0.94))
# The Blue Pot's detail, behind the Chaos hub and map that `chaos_entry` reads: the planet named at (0.761, 0.215), Reward
# Info at (0.334, 0.900) and the Enter that starts a run at (0.935, 0.899), which nothing here presses.
DETAIL_PLANET_REGION = (0.65, 0.18, 0.87, 0.25)
REWARD_INFO_CAPTION = ("Reward Info", (0.25, 0.87, 0.42, 0.93))
# That Enter is drawn over by the first visit's tutorial dialogue, so the way out of Chaos needs it read.
DETAIL_ENTER = ("进入", (0.88, 0.86, 0.99, 0.94))
# The Exploration Record panel over it, and its first card's claim icon: purple on a ready card (0.301 of the patch on the
# live capture), grey on a claimed or locked one (0.000).
RECORD_TITLE = ("Exploration Record", (0.25, 0.12, 0.45, 0.19))
RECORD_FIRST = ("First Achievement Reward", (0.25, 0.39, 0.50, 0.45))
RECORD_ICON = (0.32, 0.78, 0.36, 0.83)
PURPLE_LOW = np.array((120, 60, 80))
PURPLE_HIGH = np.array((160, 255, 255))
RECORD_READY_SHARE = 0.10
# How long the map may read without The Blue Pot, as on the walk into Chaos, and how long the prompt to resume an open run
# may show before Daily stops on it. Nothing on that prompt is pressed: its Escape abandons the run.
PLANET_WAIT = 6
RESUME_WAIT = 10
# The Lobby's waiting policies, read as `Awaiting policies 3` at (0.855, 0.555) under Ark City at (0.883, 0.522), and as
# `Awaiting policies` alone at (0.850-0.851, 0.553-0.554) while one policy waited.
LOBBY_POLICIES_REGION = (0.78, 0.535, 0.93, 0.575)
LOBBY_POLICIES = re.compile(r"awaitingpolicies(\d*)", re.ASCII)
LOBBY_ARK = ("方舟城市", (0.84, 0.50, 0.93, 0.545))
# Ark City's overview: its title, and the Policy Office's label, which OCR reads together with the Starshine Diner's.
ARK_TITLE = ("方舟城市", (0.06, 0.02, 0.20, 0.08))
ARK_OFFICE = ("policyoffice", (0.18, 0.89, 0.40, 0.95))
# Nono's greeting on the day's first Ark City visit, drawn over the whole screen: her name at (0.122, 0.755), which OCR
# reads as `Nono` or `Vono`, over her line at (0.18-0.20, 0.835), `Captain! Welcome back!` and then `How was your day?`.
GREETING_NAME_REGION = (0.07, 0.72, 0.18, 0.79)
GREETING_NAMES = ("nono", "vono")
GREETING_LINE_REGION = (0.05, 0.80, 0.70, 0.88)
GREETING_LINE = re.compile(r"[a-z]{3}", re.ASCII)
# A story scene where Nono speaks draws the same name and line, plus the story bar top right (`Ctrl` at (0.894, 0.079));
# the greeting draws nothing there.
STORY_BAR_REGION = (0.74, 0.0, 1.0, 0.10)
# The Policy Office: its title, its bottom line and count, and the waiting policy's card, named at (0.692, 0.545). Propose
# policy at (0.654, 0.494) is never pressed. The bottom line reads `Policies in need of review` at 3/3 only; below that
# `Policy Recruitment in progress` and its timer stand in its place, beside the count `2/3`.
OFFICE_TITLE = ("Policy Office", (0.06, 0.02, 0.22, 0.08))
OFFICE_LINES = ("policiesinneedofreview", "policyrecruitmentinprogress")
OFFICE_LINE_REGION = (0.60, 0.90, 0.85, 0.95)
OFFICE_COUNT = re.compile(r"([0-3])/3", re.ASCII)
OFFICE_COUNT_REGION = (0.90, 0.90, 0.97, 0.95)
OFFICE_CARD_REGION = (0.60, 0.52, 0.80, 0.62)
PROPOSE = "proposepolicy"
# A document: its grade and name over the two options, and the caption under the stamp. The left option is drawn at x
# 0.50-0.72 and the right one at 0.755-0.98, from y 0.14 to 0.72, the right one slightly higher.
DOCUMENT_GRADE = re.compile(r"(?:[A-Z]-|Special ?)Grade", re.ASCII)
DOCUMENT_GRADE_REGION = (0.28, 0.03, 0.42, 0.08)
DOCUMENT_NAME_REGION = (0.45, 0.03, 0.72, 0.08)
DOCUMENT_CAPTION = ("Drag the stamp onto the document to approve it", (0.55, 0.93, 0.92, 0.97))
OPTION_COLUMNS = {"left": (0.50, 0.17, 0.74, 0.72), "right": (0.74, 0.17, 1.0, 0.72)}
# OCR splits a reward from its amount (`Obtain Policy Point` over `×10`, `Increase Public Order` over `Index by 2`), so a
# box this far below the item above it is part of that item. Inside an item the next box sits up to 0.036 below, the next
# item's label from 0.049, so a label whose first word is misread stays out of the item above it.
ITEM_GAP = 0.042
ITEM_STARTS = ("obtain", "increase", "reduce")
# A line's triangle or reward icon can read as a leading mark (`▲ 10`, `= Economic Activity`, `。Administrative Index`), so
# marks before the first letter are no part of the item. An item word in a box that starts no item, or a box ending in an
# amount with its `×` or `by` that joins none, means a line Daily could not read; `Day(s) Reduced` is the duration, not a
# `Reduce` line.
ITEM_LEAD = re.compile(r"^[^a-z]+", re.ASCII)
ITEM_WORD = re.compile(r"(?:obtain|increase|reduce)(?!d)", re.ASCII)
ITEM_AMOUNT = re.compile(r"(?:[x×]|by)\d+$", re.ASCII)
POLICY_POINTS = re.compile(r"obtainpolicypoints?\D*(\d+)", re.ASCII)
# An option's Crystal reward, read whole in one box. It costs nothing, so on a document it is no price; any other Crystal
# text there still is.
CRYSTAL_REWARD = re.compile(r"obtaincrystals[x×]\d+", re.ASCII)
# An option that takes a payment, as `policy.CHARGES` reads one: `Consume 1,000 Units`, `Set Tax Rate to 4% for 2 hours`.
# Each box is matched alone, and OCR can split a line (`Consume` over `1,000 Units`, `Set Tax` over `Rate ...`), so either
# word anywhere in a box is enough; a wrong refusal only leaves a policy pending. No captured document reads either word.
DOCUMENT_CHARGE = re.compile(r"consume|tax", re.ASCII)
RESEARCH_NOTES = re.compile(r"obtainresearch\D*notes?\D*(\d+)", re.ASCII)
INCREASE = re.compile(r"increase\D*by(\d+)", re.ASCII)
REDUCE = re.compile(r"reduce\D*by(\d+)", re.ASCII)
# An index line's amount. One belongs to each `Increase` or `Reduce` item and to no reward, so an option title that starts
# with `Reduce` has none, and a misread index line glued to an item adds one where it does not belong.
INDEX_AMOUNT = re.compile(r"by\d+", re.ASCII)
# Words of the rewards Daily scores. A reward item that holds one without reading as that reward is half read, not an
# unknown reward worth nothing.
REWARD_WORDS = ("polic", "point", "research", "note")
# What a Research Note is worth in Policy Points: Nono's Shop sells one for 10.
NOTE_POINTS = 10
# The stamp's body, where a drag picks it up, and a point inside the right document, where it is dropped: the debug
# port's drags between these points took the stamp on the live client. No drop on the left document has worked there
# yet, so a document whose rule picks the left option is left pending. The drag is ok-script's swipe, as the debug
# port's: a slower hold-and-step drag left the stamp on its stand.
STAMP_FROM = (0.734, 0.78)
STAMP_TO_RIGHT = (0.86, 0.40)
# How long a document must have read whole before its stamp, how long its options may fail to read before the step
# ends, how long a drag waits for its result before one retry, and how many approvals, drags on one document and drags
# in all one run may make: the office holds 3 policies at most.
DOCUMENT_SETTLE = 2
DOCUMENT_WAIT = 5
STAMP_WAIT = 2
APPROVAL_CAP = 3
DOCUMENT_DRAGS = 2
STAMP_CAP = 6
# The screen after an approval: Items Obtained at (0.599, 0.351-0.420) with no caption to tap, and the review timer.
POLICY_RESULT = ("Time remaining until operations review", (0.55, 0.82, 0.85, 0.87))
# The popup an approval raises over its result when an index rise unlocks a Battle Mission: title `Battle Missions` at
# (0.501, 0.466), `Battle Mission Chapter 3 B5-1 has been unlocked.` at (0.500, 0.509), `取消` at (0.345, 0.633) and `Go Now`
# at (0.665, 0.635). The result under it takes no tap while it shows, and Go Now leaves for the mission.
UNLOCK_POPUP_TITLE = ("Battle Missions", (0.40, 0.44, 0.60, 0.49))
UNLOCK_POPUP_LINE = re.compile(r"battlemission\w*hasbeenunlocked", re.ASCII)
UNLOCK_POPUP_LINE_REGION = (0.25, 0.49, 0.75, 0.53)
UNLOCK_POPUP_BUTTON = ("取消", (0.28, 0.60, 0.42, 0.66))
UNLOCK_POPUP_GO = ("Go Now", (0.58, 0.60, 0.75, 0.66))
# The card the last approval of a policy chain opens: the chain's name at (0.685, 0.345), `<chain> Completed` at
# (0.767, 0.394), three index lines, `Achievement Reward` at (0.651, 0.703) over its items, and its only button,
# `确认` at (0.917, 0.918), which leads to Ark City's overview.
CHAIN_CARD_DONE = ("Completed", (0.55, 0.37, 0.98, 0.42))
CHAIN_CARD_REWARD = ("Achievement Reward", (0.58, 0.68, 0.72, 0.73))
CHAIN_CARD_BUTTON = ("确认", (0.87, 0.89, 0.96, 0.95))
# The card a Chaos energy storm raises on the way into the Policy Office: its title at (0.353, 0.443), four city indexes and
# the caption where Items Obtained draws its own. Esc does nothing on it. Closed, it leads to Calamity Relief Operations,
# titled at (0.201, 0.045) over `Begin Calamity Relief Operations` at (0.334, 0.143) and three objectives to choose from,
# whose back arrow leads to Ark City's overview.
STORM_TITLE = ("Detecting a Chaos energy storm", (0.20, 0.41, 0.52, 0.48))
RELIEF_TITLE = ("Calamity Relief Operations", (0.06, 0.02, 0.36, 0.08))
RELIEF_BEGIN = ("Begin Calamity Relief Operations", (0.20, 0.11, 0.50, 0.18))

# How long the screen may stay one Daily does not know before it stops, and how long a Lobby read stays good for a
# Lobby whose UI has faded out after a few idle seconds, which OCR reads as nothing but the odd low-confidence scrap:
# `rort` at 0.585 off the art on one capture, against 0.8 and up for every caption Daily reads.
UNKNOWN_SECONDS = 30
# Where the frame of that stop or skip goes, since a release run keeps no frames of its own.
UNKNOWN_FOLDER = Path("logs") / "unknown"
# How many chores one run may skip on a screen Daily does not know, and how long the screen may then stay unknown in a
# row before Daily gives up on getting back to the Lobby. Both waits stay well under `stuck_stop`'s frozen-screen limit.
SKIP_CAP = 2
LEAVE_SECONDS = 30
# The back arrow is drawn in two styles: a white button with a dark triangle (the park, the Event list and its pages,
# the Achievement screens, the Carnival) and a dark button with a white triangle (the park's Event Special Rewards, the
# Combatant List, Details and its panels). Both cut from 1080p captures inside the button and matched on the near-white
# pixels, so an arrow dimmed under a popup does not match: over 4,604 saved captures every match scored 0.886 or more,
# every other frame, covered arrows among them, 0.365 at most, and no frame matched both.
BACK_ARROWS = tuple(Path(__file__).with_name("images") / f"back_arrow_{style}.png" for style in ("light", "dark"))
BACK_ARROW_REGION = (0.0, 0.0, 0.09, 0.095)
BACK_ARROW_MATCH = 0.8
# A popup the park draws across the whole width, as Recruit Manager, closes on the white X at the right of its title bar
# and ignores Esc. Cut from Recruit Manager at 1080p and matched on the near-white pixels: its X, at (0.976, 0.137) on
# the bar, and the Amusement Park Rank screen's X in the same style scored 0.965 or more over 5,248 saved captures, every
# other frame 0.32 at most. The region starts below the Skip Tutorial pill, the Lobby's Menu and the banner's X, and
# right of the Notice board's, the Mail popup's, the attendance popup's and Graphic Settings' X, so none of those fits.
POPUP_CLOSE_IMAGE = Path(__file__).with_name("images") / "popup_close.png"
POPUP_CLOSE_REGION = (0.94, 0.095, 1.0, 0.19)
POPUP_CLOSE_MATCH = 0.8
# What reads on a screen where one press could commit something: a dialog's buttons, the Enter key's hint under a card,
# and Replenish, compared whole except Replenish, since `Enter Amusement Park` is a plain button.
DIALOG_WORDS = ("确认", "confirm", "取消", "cancel", "进入", "enter")
# The dialog buttons that rule out closing an unlock banner by its caption.
UNLOCK_REFUSED = ("确认", "confirm", "取消", "cancel")
# The dialog buttons that rule out the way out of Chaos, also read with a key hint or a neighbour attached, and `OK` read
# alone. Not `进入`: The Blue Pot's detail and its formation carry their own.
LEAVE_REFUSED = ("确认", "取消", "确定")
LEAVE_REFUSED_WORDS = re.compile(r"\b(?:cancel|confirm)\b", re.IGNORECASE)
# During the Simulation step a result's own buttons rule it out as well, folded: the caption lies inside `Next Difficulty`.
UNLOCK_SIM_REFUSED = ("retry", "nextdifficulty")
REPLENISH = "replenish"
# Esc on the Lobby opens this page, which its X closes with nothing changed.
GRAPHICS_TITLE = ("Graphic Settings", (0.10, 0.06, 0.28, 0.12))
# The title screen's caption, read as `TOUCHTOSTART` at (0.501-0.503, 0.800-0.801) on every game start captured. One tap
# on it logs in and opens the Notice board; `Repair Resources` at (0.124, 0.887) is never pressed. A tap the game is still
# answering is not repeated before `TITLE_WAIT`.
TITLE_CAPTION = ("TOUCH TO START", (0.40, 0.76, 0.60, 0.84))
TITLE_WAIT = 5
# After a patch the title shows a `Content Download` dialog or downloads resources; after an in-game download the game
# can ignore fight input until it restarts, so Daily stops at once on either screen and presses nothing.
DOWNLOAD_DIALOG_TITLE = ("Content Download", (0.40, 0.27, 0.60, 0.34))
DOWNLOAD_DIALOG_CANCEL = ("取消", (0.28, 0.66, 0.42, 0.73))
DOWNLOAD_DIALOG_CONFIRM = ("确认", (0.60, 0.66, 0.74, 0.73))
DOWNLOADING_TITLE = ("Downloading Resources", (0.04, 0.87, 0.24, 0.93))
DOWNLOADING_SIZE_REGION = (0.82, 0.87, 0.94, 0.93)
DOWNLOADING_SIZE = re.compile(r"\d+/\d+mb")
FADED_SECONDS = 20
FADED_CONFIDENCE = 0.7
# Right of this the Lobby writes its captions, Story to Combatants, and the right of its top bar. A faded Lobby reads at
# most its character's speech bubble, read at (0.258, 0.278).
CAPTION_SIDE = 0.70
# The faded Lobby without a Lobby read, as at a start on an idle Lobby, is told by its scene: the ring's left arm, cut
# from a 1080p capture, which the Lobby's level and name cover while its UI shows. It scored 0.94 to 0.96 on four
# other faded Lobby captures, the character standing or gone, and 0.46 at most over 651 other captures, black, loading,
# cut-scenes and the Lobby with its UI among them. The wake taps open sky, which brings the UI back.
FADED_SCENE_IMAGE = Path(__file__).with_name("images") / "lobby_faded_scene.png"
FADED_SCENE_REGION = (0.0, 0.02, 0.23, 0.28)
FADED_SCENE_MATCH = 0.8
# How long the UI gets to come back after the wake tap before it is tapped again.
WAKE_WAIT = 3
# How long Claim All gets to open Items Obtained before it is pressed again, or taken as having had nothing to claim.
CLAIM_WAIT = 5
# The run's chores before the park, then the park visit, then the invest step, each get their own time. The late Activity
# claims get the chores' time again on their own clock, since they start long after the run did.
RUN_SECONDS = 600
PARK_SECONDS = 600
INVEST_SECONDS = 600
# The invest step: how long a spend panel must read unchanged before its button is pressed, since a tap in its first
# moments has been ignored; how long a press that opens a panel or a node gets to show it before the unit is skipped; how
# long a spend gets to show its result card or change its panel; and how long Auto Register gets to fill the slots.
PANEL_SETTLE = 3
PANEL_WAIT = 10
SPEND_WAIT = 5
REGISTER_WAIT = 5
# Spends in a row that changed nothing before Daily stops.
NO_EFFECT_STOP = 2
# The goal list and the Units to keep, Daily's two settings.
GOALS_SETTING = "Goal Combatants"
FLOOR_SETTING = "Units to Keep"
UNITS_FLOOR = 300_000
# The Simulation step's two settings.
SIM_SETTING = "Spend Aether in Simulation"
KEEP_SETTING = "Aether to Keep"
# The step's own time, the time a fight may take, and how late in the step an entry may still start so that its whole
# fight fits. How long a formation may offer no allowed press, or the counters stay unread after a fight, before the step
# ends or Daily stops; how long a result waits before its `确认` is pressed again; how long an entry's formation must
# stand unchanged before `Enter` is pressed again; how long a fight shows before Auto is judged, and how long Auto must
# read white with no other read between, longer than the 3 s a banner was seen to cover it; one Aether a 6 minutes.
SIM_SECONDS = 900
FIGHT_SECONDS = 300
ENTER_CUTOFF = SIM_SECONDS - (FIGHT_SECONDS + 60)
SIM_IDLE_SECONDS = 30
RESULT_RETRY = 5
ENTER_RETRY = 10
AUTO_DELAY = 3
AUTO_HOLD = 5
REGEN_SECONDS = 360
# The `Recommended` level Battle Prep shows for each Difficulty.
PLAN_LEVEL = {1: 1, 2: 10, 3: 20, 4: 30}
# Each Simulation screen as read on the Global client at 1920x1080. The Lobby's Simulation at (0.867-0.874, 0.353-0.354).
LOBBY_SIMULATION = ("simulation", (0.84, 0.33, 0.92, 0.38))
# The hub: its title at (0.130, 0.047), Combat Training at (0.144, 0.690), Use save data at (0.890, 0.937).
HUB_TITLE_REGION = (0.08, 0.02, 0.20, 0.07)
HUB_TRAINING_REGION = (0.09, 0.66, 0.20, 0.72)
HUB_SAVE_REGION = (0.84, 0.91, 0.95, 0.96)
# The stage list: titled `Combat Training`, or `Simulation` when come back to from a formation; the four tabs down the
# left; the Aether counter at (0.822-0.830, 0.047) with the Cells count at (0.715, 0.048); stage names at x 0.76-0.79.
LIST_TITLE_REGION = (0.08, 0.02, 0.22, 0.07)
LIST_TABS = {"growth": (0.08, 0.14, 0.20, 0.19), "combatants": (0.08, 0.25, 0.21, 0.30), "partners": (0.08, 0.36, 0.20, 0.41),
             "potential": (0.08, 0.47, 0.20, 0.52)}
LIST_AETHER_REGION = (0.78, 0.02, 0.87, 0.07)
LIST_CELLS_REGION = (0.69, 0.02, 0.74, 0.07)
ROWS_REGION = (0.70, 0.15, 0.88, 0.97)
LIST_DRAG_FROM = (0.78, 0.80)
LIST_DRAG_TO = (0.78, 0.30)
# A formation: `主战员配置`, `Difficulty`, the stage name, `Recommended` `LV.N`, `Combat Efficiency: N`, the cost, `进入`,
# the Aether counter at (0.945-0.952, 0.045) and the Cells count at (0.837, 0.048). A padlock right of the selected
# Difficulty reads `日` at y 0.266.
FORMATION_HEADER_REGION = (0.10, 0.02, 0.21, 0.07)
# The Blue Pot's formation reads the same header and Difficulty caption, with Chaos Manifestation at (0.759, 0.102) and
# The Blue Pot at (0.744, 0.154) where a Simulation stage writes its name. Daily presses nothing on it.
CHAOS_FORMATION_REGION = (0.70, 0.08, 0.96, 0.18)
DIFFICULTY_REGION = (0.80, 0.19, 0.86, 0.24)
STAGE_NAME_REGION = (0.70, 0.13, 0.96, 0.18)
RECOMMENDED_REGION = (0.86, 0.36, 0.95, 0.40)
EFFICIENCY_REGION = (0.78, 0.77, 0.89, 0.81)
COST_REGION = (0.92, 0.89, 0.98, 0.94)
ENTER_REGION = (0.69, 0.89, 0.76, 0.94)
FORMATION_AETHER_REGION = (0.90, 0.02, 0.99, 0.07)
FORMATION_CELLS_REGION = (0.80, 0.02, 0.87, 0.07)
PADLOCK_REGION = (0.86, 0.24, 0.92, 0.29)
# A count with or without thousands separators: the formation header writes `1,539` Aether Cells, Recharge `1539`. A
# comma out of place, as in `15,39`, reads as nothing.
COUNT = r"\d{1,3}(?:,\d{3})+|\d+"
AETHER = re.compile(rf"({COUNT})/({COUNT})[+十÷]?")
CELLS = re.compile(COUNT)
EFFICIENCY = re.compile(r"(?i)combatefficiency[:：]?(\d+)")
COST = re.compile(r"\d+")
# `Enter`'s face: lit, every pixel above saturation 60 on 12 saved frames; grey, none on 8 (Aether short or padlocked).
ENTER_FACE = (0.78, 0.895, 0.86, 0.935)
LIT_LOW = np.array((0, 61, 0))
LIT_HIGH = np.array((180, 255, 255))
LIT_SHARE = 0.5
# The Efficiency buttons' white faces, 0.85-0.92 of the patch near white on every saved formation; Recharge Aether's
# `确认` and Battle Prep's `进入`, drawn over the minus point, 0.14 at most.
MINUS_FACE = (0.686, 0.815, 0.704, 0.850)
PLUS_FACE = (0.958, 0.815, 0.978, 0.850)
WHITE_LOW = np.array((0, 0, 171))
WHITE_HIGH = np.array((180, 39, 255))
WHITE_SHARE = 0.6
# Content locked: its title at (0.502, 0.446) and close caption at (0.501, 0.935).
LOCKED_TITLE_REGION = (0.40, 0.42, 0.60, 0.47)
LOCKED_CAPTION_REGION = (0.40, 0.90, 0.60, 0.965)
# The higher Difficulty dialog: `Simulation` at (0.501, 0.388), its line at (0.501, 0.505), `取消` at (0.347, 0.745) and
# `进入` at (0.664, 0.745). OCR has read the line's `difficulty` as `dlifficulty`.
HIGHER_TITLE_REGION = (0.45, 0.36, 0.55, 0.41)
HIGHER_LINE_REGION = (0.25, 0.47, 0.75, 0.54)
HIGHER_CANCEL_REGION = (0.30, 0.72, 0.40, 0.77)
HIGHER_ENTER_REGION = (0.61, 0.72, 0.72, 0.77)
HIGHER_LINE = re.compile(r"higherd\w{0,2}ifficultyisunlocked")
# Battle Prep: title (0.501, 0.169), `Recommended Lv. N` (0.501, 0.244), the tick line (0.521, 0.721) with `√` at (0.404,
# 0.723) once ticked, `取消` (0.347, 0.830), `进入` (0.666, 0.831).
PREP_TITLE_REGION = (0.40, 0.15, 0.60, 0.19)
PREP_LEVEL_REGION = (0.40, 0.22, 0.60, 0.27)
PREP_LEVEL = re.compile(r"(?i)recommendedlv\.?(\d+)")
PREP_TICK_LINE_REGION = (0.42, 0.70, 0.62, 0.74)
PREP_TICKED_REGION = (0.38, 0.70, 0.43, 0.75)
PREP_CANCEL_REGION = (0.30, 0.80, 0.40, 0.86)
PREP_ENTER_REGION = (0.60, 0.80, 0.73, 0.86)
# A fight: the R, Ctrl and Q keycaps at y 0.08 and the party's HP `N/N` at (0.212, 0.038). Auto's icon at (0.831, 0.054)
# is a gold ring when lit and a white one when off, over a backdrop that moves. On every frame of three live fights the
# lit ring was 0.05-0.55 of the patch in gold and the white one 0.000, with 0.15-0.20 near white; a fight's banner
# over it was 0.11-0.12 near white and no gold. A share of all saturated pixels read the backdrop instead.
KEYCAPS = (("r", (0.81, 0.06, 0.85, 0.10)), ("ctrl", (0.87, 0.06, 0.92, 0.10)), ("q", (0.94, 0.06, 0.98, 0.10)))
PARTY_HP_REGION = (0.17, 0.02, 0.26, 0.06)
HP = re.compile(r"\d+/\d+")
HAND_COUNTER_REGION = (0.45, 0.95, 0.55, 0.99)
HAND_COUNTER = re.compile(r"\d+/\d+$")
AUTO_ICON = (0.820, 0.035, 0.842, 0.072)
AUTO_GOLD_LOW = np.array((8, 61, 120))
AUTO_GOLD_HIGH = np.array((35, 255, 255))
AUTO_WHITE_LOW = np.array((0, 0, 190))
AUTO_WHITE_HIGH = np.array((180, 40, 255))
AUTO_GOLD_ON = 0.02
AUTO_GOLD_OFF = 0.005
AUTO_WHITE_OFF = 0.14
# A result: `Reward` (0.607, 0.627), `Stage N` (0.914, 0.275), `Retry` (0.615, 0.919) and `确认` (0.917, 0.917). After a
# win below the highest unlocked Difficulty, `Next Difficulty` (0.484, 0.918) also shows, left of `Retry`, whose key
# hint becomes F2; the unlock banner's caption lies inside `Next Difficulty`. A loss is assumed to read like the
# Promotion Mission's.
RESULT_REWARD_REGION = (0.57, 0.60, 0.65, 0.65)
RESULT_STAGE_REGION = (0.88, 0.25, 0.95, 0.30)
RESULT_STAGE = re.compile(r"(?i)stage(\d+)")
RESULT_RETRY_REGION = (0.57, 0.89, 0.66, 0.95)
RESULT_CONFIRM_REGION = (0.88, 0.89, 0.96, 0.95)
LOSS_WORDS = ("battlefailed", "nolootacquired")
# Any of Recharge Aether's lines: the title, `Select recharging method`, the method sentence, `Until full recharge`,
# `Until next recharge`, `In Possession`. Its title at (0.502, 0.138), its X at (0.797, 0.133).
RECHARGE_STEM = "recharg"
IN_POSSESSION = "inpossession"
RECHARGE_TITLE_REGION = (0.42, 0.11, 0.58, 0.17)
# A fight reads the hand's card names, and `Recharging` is a card, so on a fight frame only the dialog's own phrases count.
RECHARGE_PHRASES = ("rechargeaether", "rechargingmethod", "torecharge", "fullrecharge", "nextrecharge", "inpossession")
# What no Simulation press may land on, beside `press`'s own refusals: a box containing a stem, or equal to a word, folded.
SIM_REFUSED_STEMS = ("retry", "nextdifficulty", "recharg", "memoryfrag", "challenge", "usesavedata", "preset", "contentintro", "basin",
                     "spiral", "fullscale", "dismant", "merg")
SIM_REFUSED_WORDS = ("levelup", "levelupd", "assignpartner", "assignpartnerd")
# A formation never shows a dialog's buttons, so its presses refuse a frame that reads one; the Efficiency buttons read as
# their sign or not at all, so anything else under their point is something drawn over them.
FORMATION_PRESSES = (DIFF_RIGHT, DIFF_LEFT, EFF_MINUS, EFF_PLUS, SIM_ENTER, FORMATION_BACK)
FORMATION_REFUSED = UNLOCK_REFUSED
EFFICIENCY_SIGNS = ("-", "−", "+")
# How long a park screen gets to change after a press before the same target is pressed again: a second Operate or
# Manage on the open panel would close it. How long a screen gets to draw before what it lacks counts, how long a ride's
# level gets to rise after its press, and how long Rank Up gets to show its result.
NAV_WAIT = 3
SETTLE = 2
UPGRADE_WAIT = 2
# How often a pressed ride's level is read while its press waits, and where it reads: `Lv.N/50` sits 0.106-0.108 above
# the button at x 0.93, with the rate line 0.055 above the button and the row above's price 0.18 above it, both outside.
LEVEL_POLL = 0.15
LEVEL_ZONE = (0.86, 0.135, 0.08)
RANK_WAIT = 5
# Why the Skill tab was left when a skill stopped taking presses, which the finish line names.
NO_SKILL_RISE = "AI Automation's level did not rise after two presses"
NO_HAPPY_DAY_RISE = "Another Happy Day's level did not rise after two presses"

# Parked on the task for one run: dropped by `disable`, so every start begins afresh.
RUN = "_en_daily_run"

PENDING, DONE, SKIPPED = "pending", "done", "skipped"
Step = namedtuple("Step", "name lobby_entry menu_entry")
# One entry per chore, in the order they run. Each starts from the Lobby with its entry tap and ends back on the Lobby.
# The Carnival opens from the Lobby's banner, not the menu, so it comes after the menu's chores.
# The invest step comes after the claims and the park, so a stop on one of its screens costs none of them.
# The Simulation step comes before it: its Aether refills whatever happens, and what it farms today is invested today.
# Without a fresh goal file that has read every goal unit, it waits for the invest step instead (`sim_waits_for_invest`),
# so it farms what the goal units are short of. The late claims take what those two earned, whichever ran last.
# The policies come after the established chores, so a stop on their screens costs none of them, and before the late claims,
# which take what an approval earned. The Exploration claim comes last of all, since it walks Chaos screens.
STEPS = (Step("mail", MENU, ENVELOPE), Step("activity", MENU, ACTIVITY), Step("achievement", MENU, ACHIEVEMENT_ENTRY),
         Step("carnival", CARNIVAL_BANNER, None), Step("dream_park", MENU, EVENT), Step("sim", SIM_ENTRY, None), Step("invest", INVEST_ENTRY, None),
         Step("policies", ARK_ENTRY, None), Step("late_claims", MENU, ACTIVITY), Step("exploration", CHAOS_ENTRY, None))
# The claims whose count is read off the screen after Items Obtained closes, as what left it, rather than one per press.
RECOUNTED = ("milestone", "log", "carnival", "captain")
PARK = "dream_park"
INVEST = "invest"
SIM = "sim"
LATE = "late_claims"
POLICIES = "policies"
EXPLORATION = "exploration"
# Each chore in the player's words, for a skip.
CHORE_WORDS = {"mail": "the mail", "activity": "the Activity rewards", "achievement": "the achievements",
               "carnival": "the Carnival attendance", PARK: "the Dream Park visit", SIM: "the Simulation step", INVEST: "the invest step",
               POLICIES: "the policy approvals", LATE: "the late Activity rewards", EXPLORATION: "the Exploration rewards"}
# The menu captions pressed by the box OCR read, for the chores whose menu entry is a text button.
MENU_ENTRIES = {ACTIVITY: MENU_ACTIVITY, ACHIEVEMENT_ENTRY: MENU_ACHIEVEMENT}
# Where the park visit stands: reading the Manage panel, upgrading in Facilities, or on its way out to the achievements.
TO_MANAGE, TO_OPERATE, TO_LEAVE = "manage", "operate", "leave"
# The targets that lead into each park screen, which count afresh once it shows. None is pressed on the screen it leads to.
ARRIVALS = {
    "event list": (MENU, EVENT),
    "event page": (MENU, EVENT, DREAM_PARK, PARK_LEAVE, ACHIEVEMENTS_LEAVE),
    "profit report": (ENTER_PARK,),
    "park": (ENTER_PARK, PANEL_CLOSE, PROFIT_CLOSE, STORY_SKIP, SKIP_CONFIRM),
    "manage": (PARK_MANAGE, RANK_CLOSE),
    "facilities": (PARK_OPERATE, FACILITIES_TAB),
    "skill": (SKILL_TAB,),
    "rank": (PARK_RANK, RANK_RESULT_CLOSE),
    "rank result": (RANK_UP, STORY_SKIP, SKIP_CONFIRM),
    "achievements": (PARK_ACHIEVEMENTS, ITEMS_CLOSE),
}
# The targets that lead into each invest screen, which count afresh once it shows.
INVEST_ARRIVALS = {
    "list": (INVEST_ENTRY, DETAILS_LEAVE),
    "stats": (UNIT_CARD, STATS_TAB, PANEL_LEAVE),
    "partners": (PARTNERS_TAB, PANEL_LEAVE),
    "map": (POTENTIAL_TAB, NODE_LEAVE),
    "panel": (OPEN_PROMOTION, OPEN_LEVEL_UP, PARTNER_UPGRADE, RESULT_CLOSE),
    "node": (NODE_01_ENTRY, NODE_02_ENTRY, RESULT_CLOSE),
}
# The targets that lead into each Simulation screen, which count afresh once it shows.
SIM_ARRIVALS = {
    "hub": (SIM_ENTRY, LIST_BACK, *SIM_TABS.values()),
    "list": (COMBAT_TRAINING, FORMATION_BACK, DIFF_RIGHT, DIFF_LEFT),
    "formation": (SIM_STAGE, LOCKED_CLOSE, *SIM_TABS.values()),
}
# The spends, which count afresh for each goal unit.
INVEST_SPENDS = (PROMOTE, LEVEL_UP, AUTO_REGISTER, ACTIVATE)
# The screens whose reading OCR may vary on without the screen changing: a press made on one is not repeated while it shows.
STEADY_SCREENS = ("stats", "partners", "map", "list")
# Where a goal unit's visit stands: its Promotion, its Level Up, its Partner's, its Potential nodes, then done.
TO_PROMOTE, TO_LEVEL, TO_PARTNER, TO_POTENTIAL, VISITED = "promote", "level", "partner", "potential", "visited"
# The screens inside the park, where a Rank Up can start one of the park's stories.
IN_PARK = ("profit report", "park", "manage", "facilities", "rank", "rank result")
# A press on a point the OCR read nothing at, shaped as a box for `press`.
Spot = namedtuple("Spot", "name x y width height")

_patched = False


def run_state(task):
    """Give the run's state, starting it on first use.

    Args:
        task: The Daily task.

    Returns:
        A dict: each step's state, the presses per target, when the run started, when the Lobby was last read, when an
        unknown screen, the Mail screen and the attendance popup were first seen, when Claim All, the wake, Claim Reward
        and the attendance popup's X were last pressed, what the mail step found, the park visit's own state and the Activity
        and Achievement claims' own state, and the invest step's. Then the chore whose own entry was pressed and that is
        not done yet, each skip as `(step name, frame path or None)`, the way back to the Lobby after a skip, or None, the
        line of the unlock banner whose caption was last pressed, when a frame last passed the bot unheld, the
        Simulation step's own state, when the title screen's caption was last tapped, and when the late claims started.
        Then the policy approvals' and the Exploration claim's own state, since when the prompt to resume a run shows,
        and the fight's Auto read cached for the current pass, or None.
    """
    state = vars(task).get(RUN)
    if state is None:
        state = {"steps": {step.name: PENDING for step in STEPS}, "taps": Counter(), "started": time.monotonic(),
                 "lobby_seen": None, "unknown_since": None, "mail_seen": None, "claim_pressed": None, "woken": None, "mail": None,
                 "attendance_popup": None, "attendance_seen": None, "attendance_claimed": None, "attendance_closed": None, "park": new_park(), "claims": new_claims(),
                 "invest": new_invest(), "entered": None, "skips": [], "leaving": None, "banner_line": None, "unheld": None,
                 "sim": new_sim(), "title_tapped": None, "late": {"started": None}, "policies": new_policies(),
                 "exploration": new_exploration(), "resume_seen": None, "auto_read": None}
        setattr(task, RUN, state)
    return state


def new_park():
    """Start the park visit's state.

    Returns:
        A dict: when the visit started, where it stands, the screen it is on and since when, when each target was last
        pressed, the last emotions read off the Manage panel and how many upgrades had been pressed then, what one
        offline stretch earns, the Rank target whose Rank Up was found grey or could not be checked, the target the
        Operate header sent the visit to the Manage panel for, every one it has sent it there for and those the panel
        then read below, the targets whose Rank Up was taken, when Rank Up was pressed, whether a price read by its pill
        and whether that was logged, the press whose level rise is awaited and what it was, presses without a rise per
        ride, how many times the Facilities list was dragged, when last and the ride names it showed before that drag, whether the achievements were visited, when a claim ring was
        pressed and how many claims in a row opened nothing, the counts for the finish line and why the upgrades ended.
        Then the Profit Status rate, whether the Skill tab trip is done, the skill press whose level rise is awaited,
        presses without a rise, AI Automation presses made, the levels bought and why the trip ended; Another Happy
        Day's presses and levels, the Happiness it was short when first weighed, how many drags down the Skill tab
        the trip made, when last and the names before that drag; and the drags of the Facilities list's current opening.
    """
    return {"started": None, "phase": TO_MANAGE, "screen": None, "screen_since": None, "pressed": {}, "emotions": None, "emotions_at": 0,
            "stretch": None, "rate": None, "skill_done": False, "skill_pending": None, "skill_no_rise": 0, "skill_presses": 0,
            "skill_levels": [], "skill_note": None, "happy_presses": 0, "happy_levels": [], "happy_need": None,
            "skill_scrolls": 0, "skill_scrolled": None, "skill_scroll_names": None,
            "rank_checked": None, "rank_wanted": None, "rank_sent": set(), "rank_unmet": set(),
            "ranked": set(), "rank_pressed": None, "rank_priced": False, "rank_price_told": False, "pending": None, "no_rise": Counter(),
            "scrolls": 0, "opening_scrolls": 0, "scrolled": None, "scroll_names": None,
            "claims_done": False, "claim_pressed": None, "claim_misses": 0, "ranks": [], "rank_ups": 0,
            "upgrades": 0, "builds": [], "claims": 0, "note": None, "result": None}


def new_sim():
    """Start the Simulation step's state.

    Returns:
        A dict: when its clock started, the Aether and its cap read at its start and when, the goal units, the materials
        short or None without a fresh goal file, the record, today's entries with the stages locked at Difficulty 3 and
        missing from the list, the plan, the entry under way, the after-fight check awaited, the counters the pass before
        read, the screen showing and since when, when guarded targets and any Simulation target were last pressed, when a
        formation started offering no press, since when the stage list's counters have not read steady, whether the
        list was dragged this visit, why the step ended, whether the Lobby read since, why no more entries go today,
        the Aether last checked, the notes for the finish line, and whether the step waits for the invest step, None
        until the Lobby decides it.
    """
    return {"started": None, "start": None, "cap": None, "opened": None, "units": None, "keys": None, "record": None,
            "today": {"entries": [], "locked": set(), "missing": set(), "notes": set()}, "plan": None, "entry": None, "check": None,
            "last_counters": None, "screen": None, "since": None, "pressed": {}, "pressed_at": None, "idle_since": None,
            "unsteady_since": None, "dragged": False, "ended": None, "home": False, "no_more": None, "aether_now": None, "notes": [], "after_invest": None}


def new_claims():
    """Start the Activity and Achievement claims' state.

    Returns:
        A dict: the claim screen showing and since when, when each of their targets was last pressed, the Activity tab
        and the achievement category being worked through, the claim press awaiting its outcome, the claim awaiting its
        count once its screen settles, how many claims in a row opened nothing, the claims counted for the finish line,
        and what the Carnival and The Path of a Captain came to.
    """
    return {"screen": None, "since": None, "pressed": {}, "phase": 0, "category": 0, "pending": None, "recount": None, "misses": 0,
            "claimed": Counter(), "carnival": None, "captain": None}


def new_invest():
    """Start the invest step's state.

    Returns:
        A dict: when the step started, the goal units and the Units to keep once read, which goal unit is next and the
        visit under way, the units holding the shared materials back, the goal file's lines by unit and action, the spends
        made, the notes for the finish line, spends in a row that changed nothing, the screen showing and since when, the
        screen the last corner or node press was made on, the spend awaiting its effect, when and on what screen each
        target was last pressed, whether every goal unit has been visited, why the goal file could not be written, how
        far each goal unit whose visit ended was read, and whether the Lobby read since a skip.
    """
    return {"started": None, "goals": None, "floor": None, "index": 0, "visit": None, "held": set(), "lines": {}, "spends": [],
            "notes": [], "misses": 0, "screen": None, "since": None, "guard": None, "spend": None, "pressed": {}, "ended": False,
            "unwritten": None, "read": {}, "home": False}


def new_policies():
    """Start the policy approvals' state.

    Returns:
        A dict: when the step started, the screen showing and since when, the document read whole and since when, the
        stamp awaiting its result, the drags on the document showing and in all, the approvals as `(policy, option)`, why
        policies were left pending, and whether the Lobby read since.
    """
    return {"started": None, "screen": None, "since": None, "whole": None, "whole_since": None, "stamp": None, "drags": 0,
            "stamps": 0, "approved": [], "notes": [], "home": False}


def new_exploration():
    """Start the Exploration claim's state.

    Returns:
        A dict: when the step started, the screen showing and since when, since when the map has read without The Blue
        Pot, the claim awaiting Items Obtained and when it was pressed, claims that opened something and claims in a row
        that left the card ready, why the step ended, and whether the Lobby read since.
    """
    return {"started": None, "screen": None, "since": None, "no_planet": None, "claim_pressed": None, "claims": 0, "misses": 0,
            "result": None, "home": False}


def pending_step(task):
    """Find the first chore not yet done, passing over a Simulation step that waits for the invest step while that is pending.

    Args:
        task: The Daily task.

    Returns:
        The step, or None when every chore is done.
    """
    state = run_state(task)
    steps = state["steps"]
    waiting = state["sim"]["after_invest"] and steps[INVEST] == PENDING
    return next((step for step in STEPS if steps[step.name] == PENDING and not (waiting and step.name == SIM)), None)


def finish_step(task, name):
    """Count a chore as done, so no skip can be laid on it any more."""
    state = run_state(task)
    state["steps"][name] = DONE
    if state["entered"] == name:
        state["entered"] = None


def skipped_words(task):
    """Name each chore skipped so far in this run, with its frame, for a stop's message or the finish line.

    Returns:
        The words, starting with a semicolon, or "" when nothing was skipped or no run is under way.
    """
    state = vars(task).get(RUN)
    if not state or not state["skips"]:
        return ""
    parts = []
    for name, frame in state["skips"]:
        words = f"skipped {CHORE_WORDS[name]} on an unknown screen ({f'frame {frame}' if frame else 'its frame was not saved'}"
        if name == INVEST and state["invest"]["goals"]:
            words += f"; {invest.GOALS_FILE} holds what was read before the skip"
        parts.append(words + ")")
    return "; " + "; ".join(parts)


def stop(task, message):
    """Stop Daily with a message, naming each chore skipped before it.

    Args:
        task: The Daily task.
        message: The line to show.

    Returns:
        True, which claims the frame.
    """
    skipped = skipped_words(task)
    return runs.stop(task, f"{message} Before this, Daily {skipped[2:]}." if skipped else message)


def recognised(task, keep_white=False):
    """Note that Daily knows this screen, which restarts the unknown-screen clock and breaks a fight's white Auto hold.

    Args:
        task: The Daily task.
        keep_white: True only for the fight handler, which manages `entry["white"]` itself.
    """
    state = run_state(task)
    state["unknown_since"] = None
    if not keep_white:
        entry = state["sim"]["entry"]
        if entry is not None:
            entry["white"] = None


def refused(text):
    """Say whether a box reads as something Daily must never press.

    Args:
        text: The box's text.

    Returns:
        What gave it away, or None.
    """
    texts = [folded(text)]
    for group in REFUSED_GROUPS:
        marker = marker_in(texts, group)
        if marker:
            return marker
    if any(word in texts[0] for word in SHOP):
        return text
    if any(phrase.search(text.casefold()) for phrase in RESCUE_PHRASES) or cleaned(text) in RESCUE_HEADER:
        return text
    return None


def boxes_at(task, point):
    """Find the OCR boxes a tap at a point would land on.

    Args:
        task: The Daily task.
        point: `(x, y)` screen fractions.

    Returns:
        The boxes containing the point.
    """
    x, y = point[0] * task.width, point[1] * task.height
    return [box for box in getattr(task, "all_texts", None) or [] if box.x <= x <= box.x + box.width and box.y <= y <= box.y + box.height]


def level_zone(button_y):
    """Give where a ride's level reads, from its Upgrade button's height.

    Args:
        button_y: The button's centre down the screen, as a fraction.

    Returns:
        The zone as `(left, top, right, bottom)` screen fractions.
    """
    left, above, below = LEVEL_ZONE
    return left, button_y - above, 1.0, button_y - below


def tap_upgrade(task, point, level):
    """Press a ride's Upgrade, then wait until its level reads risen, never longer than any other press waits.

    Only the row's own level is read, a small zone, so a look costs far less than a pass. What it reads never presses:
    the next pass reads the whole list and `ride_risen` decides as before. Without a rise the wait is `AFTER_TAP`, as for
    any other press.

    Args:
        task: The Daily task, whose sleep drops the frame so each look reads a new one.
        point: The button's centre as `(x, y)` screen fractions.
        level: The ride's level before the press.
    """
    tap(task, point, 0)
    deadline = time.monotonic() + AFTER_TAP
    for _ in range(math.ceil(AFTER_TAP / LEVEL_POLL)):
        # A look starts only while it and the sleep before it fit in what is left: a zone read took 13-48ms offline.
        if deadline - time.monotonic() < 2 * LEVEL_POLL:
            break
        task.sleep(LEVEL_POLL)
        read = (dream_park.LEVEL.search(box.name) for box in task.ocr(*level_zone(point[1])) or [])
        if any(found and int(found.group(1)) > level for found in read):
            return
    task.sleep(max(deadline - time.monotonic(), 0))


def press(task, target, box=None, level=None):
    """Press one of Daily's targets, unless its limit is reached or what lies under it must never be pressed.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box for a text button, None for a fixed point.
        level: For a ride's Upgrade, the ride's level before the press, which ends the wait once it reads risen.

    Returns:
        True, which claims the frame: the target was pressed, or Daily has stopped.
    """
    taps = run_state(task)["taps"]
    if taps[target] >= TAP_LIMITS[target]:
        return stop(task, f"Stopped: {target} was pressed {taps[target]} times and the screen did not move on. Check the game, then press Start again.")
    point = centre_of(box, task.width, task.height) if box is not None else TARGETS[target]
    under = [box] if box is not None else []
    for hit in under + boxes_at(task, point):
        marker = refused(hit.name)
        if marker:
            task.log_info(f"not pressing {target}: the box there reads {hit.name!r} ({marker!r})")
            return stop(task, f"Stopped: {target} would have pressed {hit.name!r}. Check the game, then press Start again.")
    taps[target] += 1
    task.log_info(f"pressing {target}")
    if target == UPGRADE and level is not None:
        tap_upgrade(task, point, level)
    else:
        tap(task, point)
    return True


def showing(task, caption):
    """Find a caption in its region.

    Args:
        task: The Daily task.
        caption: A `(text, region)` pair from the constants above.

    Returns:
        The box, or None.
    """
    return text_in_region(task, *caption)


def on_lobby(task):
    """Say whether the screen is the Lobby with its menu closed."""
    return showing(task, LOBBY_STORY) is not None and showing(task, LOBBY_COMBATANTS) is not None


def on_menu(task):
    """Say whether the Lobby's menu is open."""
    return showing(task, MENU_ACHIEVEMENT) is not None and showing(task, MENU_SUPPLY) is not None


def on_notice(task):
    """Say whether the Notice board is open."""
    return showing(task, NOTICE_TAB) is not None and showing(task, UPDATE_TAB) is not None


def on_mail(task):
    """Say whether the Mail screen is open."""
    if showing(task, MAIL_TITLE) is None:
        return False
    return any(MAIL_COUNT.fullmatch(folded(box.name)) and in_region(box, MAIL_COUNT_REGION, task.width, task.height)
               for box in getattr(task, "all_texts", None) or [])


def claim_all_button(task):
    """Find Claim All on the Mail screen.

    OCR has read it as `Claim AIl` and `Claim AlI`, so capital I and small l count as one letter.

    Args:
        task: The Daily task.

    Returns:
        The box, or None.
    """
    wanted = folded(CLAIM_ALL).replace("i", "l")
    for box in getattr(task, "all_texts", None) or []:
        if folded(box.name).replace("i", "l") == wanted and in_region(box, CLAIM_ALL_REGION, task.width, task.height):
            return box
    return None


def claim_all_greyed(task):
    """Say whether Claim All is drawn greyed out, with nothing left to claim.

    Args:
        task: The Daily task.

    Returns:
        True when its face is grey. False when it is orange, or there is no frame to read.
    """
    return colour_share(patch_of(frame_of(task), CLAIM_ALL_FACE), GREYED_LOW, GREYED_HIGH) >= GREYED_SHARE


def reads_as_faded_lobby(task):
    """Say whether OCR read no more than a Lobby whose UI has faded out shows.

    That is no Lobby caption, and at most one confident line, the character's speech bubble, left of where the Lobby
    writes its captions. The scene still has to tell the faded Lobby from any other screen reading as little.
    """
    if showing(task, LOBBY_STORY) is not None:
        return False
    confident = [box for box in getattr(task, "all_texts", None) or [] if box.name.strip() and getattr(box, "confidence", 1.0) >= FADED_CONFIDENCE]
    return len(confident) <= 1 and all(centre_of(box, task.width, task.height)[0] < CAPTION_SIDE for box in confident)


def handle_daily_tutorial(task):
    """Stop while the tutorial's Skip Tutorial pill shows, ahead of every handler that presses.

    OCR read the pill, white on black, on every capture that shows it, so this is Daily's own stop for it. A frame where
    OCR misses the pill falls to the handlers below, and a press of the Lobby's Menu, the banner's X or the menu's X
    there is left to the guard in `skip_tutorial`, which refuses any tap on the pill in every mode.
    """
    if showing(task, SKIP_TUTORIAL) is None:
        return False
    return stop(task, "Stopped: the tutorial is running (Skip Tutorial shows), and Daily never skips it. Finish the tutorial, then press Start again.")


def handle_daily_content_download(task):
    """Stop on the title's `Content Download` dialog or its `Downloading Resources` screen, ahead of every handler that presses.

    After an in-game download the game can ignore fight input until it restarts, so Daily presses nothing and asks the
    player to restart the game after downloading.
    """
    if showing(task, DOWNLOAD_DIALOG_TITLE) is not None and (
            showing(task, DOWNLOAD_DIALOG_CANCEL) is not None or showing(task, DOWNLOAD_DIALOG_CONFIRM) is not None):
        return stop(task, "Stopped: the game wants to download an update (Content Download). Download it in the game, then close and "
                    "restart the game before you press Start again: after an in-game download the game can ignore fight input until it restarts.")
    if showing(task, DOWNLOADING_TITLE) is not None and any(
            DOWNLOADING_SIZE.fullmatch(folded(box.name)) and in_region(box, DOWNLOADING_SIZE_REGION, task.width, task.height)
            for box in getattr(task, "all_texts", None) or []):
        return stop(task, "Stopped: the game is downloading an update. Let it finish, then close and restart the game before you press "
                    "Start again: after an in-game download the game can ignore fight input until it restarts.")
    return False


def handle_daily_unlock_banner(task):
    """Close an unlock banner on its `Tap the screen.`, or stop on one with a button, ahead of every handler that presses.

    The banner leaves the Lobby's Story readable, and its button layout Combatants too, so the Lobby's Menu would
    otherwise be pressed into it. A caption read without its title and line is a banner still fading in: the frame is
    taken with nothing pressed, and during a Simulation entry it uses the in-entry unknown-screen timeout instead of
    restarting the clock. The same line still showing after `TAP_LIMITS[UNLOCK_CLOSE]` presses stops Daily.
    """
    banner = unlock_banner.read(task)
    if banner is None:
        if not unlock_banner.fading_in(task):
            return False
        entry = run_state(task)["sim"]["entry"]
        if entry is not None and entry["entered"] is not None:
            return handle_daily_sim_in_entry(task)
        recognised(task)
        return True
    recognised(task)
    if banner.layout == unlock_banner.BUTTON:
        return stop(task, unlock_banner.button_stop(banner))
    state = run_state(task)
    line = cleaned(banner.line.name)
    if state["banner_line"] != line:
        state["banner_line"] = line
        state["taps"][UNLOCK_CLOSE] = 0
    if state["taps"][UNLOCK_CLOSE] >= TAP_LIMITS[UNLOCK_CLOSE]:
        return stop(task, unlock_banner.stuck_stop(banner, TAP_LIMITS[UNLOCK_CLOSE]))
    # A dialog's button anywhere on the frame means something else is up as well, and so, during a Simulation entry or over
    # a Simulation screen, where a banner follows a result, does any word no press may touch. The Lobby is left out: its
    # rotating ad reads `Crystal Bonuses`. What lies under the caption is `press`'s own check.
    under = [banner.control] + boxes_at(task, centre_of(banner.control, task.width, task.height))
    lobby = on_lobby(task)
    in_step = (sim_in_play(task) or entry_under_way(task)) and not lobby
    strict = in_step and (entry_under_way(task) or on_sim_screen(task))
    for box in task.all_texts:
        # A result's button counts even under the caption, since `press` does not know it.
        result_button = not lobby and box is not banner.control and any(word in folded(box.name) for word in UNLOCK_SIM_REFUSED)
        if not result_button and (box in under or lobby_rescue(task, box)):
            continue
        if result_button or cleaned(box.name) in UNLOCK_REFUSED or (strict and refused(box.name)):
            task.log_info(f"not closing the unlock banner: the screen reads {box.name!r}")
            return stop(task, f"Stopped: an unlock banner showed with {box.name.strip()!r} on the screen, and Daily pressed nothing. "
                              "Go back to the Lobby, then press Start again.")
    stage = None if lobby else sim_result_marks(task)
    if stage is not None:
        task.log_info(f"not closing the unlock banner: the screen reads {stage.name!r}")
        return stop(task, f"Stopped: an unlock banner showed with {stage.name.strip()!r} on the screen, and Daily pressed nothing. "
                          "Go back to the Lobby, then press Start again.")
    task.log_info(unlock_banner.closing(banner))
    return press(task, UNLOCK_CLOSE, banner.control)


def handle_daily_held_time(task):
    """Move the overtime clocks on past a hold through the debug port, taking a frame only to stop on a Simulation fight
    that reads outside an entry while Simulation is in play, after an entry's result, or at or past `FIGHT_SECONDS`
    (skipped only when a result reads while Simulation is in play and no unlock banner caption reads).

    Ahead of the stuck stop, which takes `remote`'s hold marker off on its first pass after a hold. The marker says only
    that a hold came since this last ran, so the whole gap is moved past: the hold and the frame before it. Also records
    an in-entry fight (keycapped or without key hints) and a lit Auto on keycapped frames before an overlay handler claims them.
    """
    state = run_state(task)
    now = time.monotonic()
    last, state["unheld"] = state["unheld"], now
    if last is not None and vars(task).get(HELD):
        held = now - last
        state["started"] += held
        if state["unknown_since"] is not None:
            state["unknown_since"] += held
        for clock in (state["park"], state["invest"], state["sim"], state["late"], state["policies"], state["exploration"]):
            if clock["started"] is not None:
                clock["started"] += held
        entry = state["sim"]["entry"]
        if entry is not None:
            entry["white"] = None
            if entry["fight"] is not None:
                entry["fight"] += held
            if entry["title_since"] is not None:
                entry["title_since"] += held
        check = state["sim"]["check"]
        if check is not None and check["since"] is not None:
            check["since"] += held
        if state["sim"]["unsteady_since"] is not None:
            state["sim"]["unsteady_since"] += held
    seen = note_sim_auto_lit(task, now)
    if seen is True:
        return True
    state["auto_read"] = seen
    return False


def handle_daily_overtime(task):
    """Stop a run that has gone on far longer than its chores take, the park visit and every chore after it each timed on its own while under way."""
    state = run_state(task)
    now = time.monotonic()
    step = pending_step(task)
    if step is None:
        return False
    clocks = {PARK: (state["park"], PARK_SECONDS, "the Dream Park visit"), SIM: (state["sim"], SIM_SECONDS, "the Simulation step"),
              INVEST: (state["invest"], INVEST_SECONDS, "the invest step"), LATE: (state["late"], RUN_SECONDS, "the late Activity claims"),
              POLICIES: (state["policies"], RUN_SECONDS, "the policy approvals"), EXPLORATION: (state["exploration"], RUN_SECONDS, "the Exploration claim")}
    if step.name in clocks:
        clock, seconds, what = clocks[step.name]
        if clock["started"] is None:
            clock["started"] = now
        if now - clock["started"] < seconds:
            return False
        if step.name == SIM:
            return sim_stop(task, f"the Simulation step ran for {seconds // 60} minutes without finishing", "a Simulation screen", fight=entry_under_way(task))
        return stop(task, f"Stopped: {what} ran for {seconds // 60} minutes without finishing. Check the game, then press Start again.")
    if now - state["started"] < RUN_SECONDS:
        return False
    return stop(task, f"Stopped: Daily ran for {RUN_SECONDS // 60} minutes without finishing. Check the game, then press Start again.")


def handle_daily_items_obtained(task):
    """Close Items Obtained, counting what opened it: the mail's Claim All, a park achievement's ring, an Activity or Achievement claim, or the Exploration Record's."""
    if showing(task, ITEMS_TITLE) is None:
        return False
    caption = showing(task, ITEMS_CAPTION)
    if caption is None:
        return False
    recognised(task)
    state = run_state(task)
    if state["claim_pressed"] is not None and state["steps"]["mail"] == PENDING:
        finish_step(task, "mail")
        state["mail"] = "claimed"
    park = state["park"]
    if park["claim_pressed"] is not None:
        park["claim_pressed"], park["claim_misses"] = None, 0
        park["claims"] += 1
    claims = state["claims"]
    if claims["pending"] is not None:
        kind, _, before = claims["pending"]
        if kind in RECOUNTED:
            claims["recount"] = (kind, before)
        else:
            claims["claimed"][kind] += 1
        claims["pending"], claims["misses"] = None, 0
        # The screen under it redraws its cards, so it gets time to settle again before it is read.
        claims["screen"] = None
    exploration = state["exploration"]
    if exploration["claim_pressed"] is not None:
        exploration["claim_pressed"], exploration["misses"], exploration["screen"] = None, 0, None
        exploration["claims"] += 1
    return press(task, ITEMS_CLOSE, caption)


def attendance_popup(task):
    """Read a daily attendance popup by its title and tag (`Permanent` or a countdown), returning the title name or None."""
    title = next((name for name in ATTENDANCE_TITLES if showing(task, (name, ATTENDANCE_TITLE_REGION)) is not None), None)
    if title is None:
        return None
    if showing(task, ATTENDANCE_TAG) is not None:
        return title
    if any(ATTENDANCE_COUNTDOWN.fullmatch(box.name.strip()) and in_region(box, ATTENDANCE_TAG_REGION, task.width, task.height)
           for box in getattr(task, "all_texts", None) or []):
        return title
    return None


def handle_daily_attendance(task):
    """Claim today's card on the daily attendance popup, then close the popup on its X.

    Claim Reward opens Items Obtained, which `handle_daily_items_obtained` closes, and the stamped popup under it shows no
    Claim Reward. A popup without one is given a moment to draw before it counts as claimed, and a claim that opened
    nothing is retried once, then the popup is closed all the same. Items Obtained's caption counts afresh while the
    popup shows, as a screen's arrival does, so the claim's Items Obtained and the mail's each get the caption's limit.
    """
    popup = attendance_popup(task)
    if popup is None:
        return False
    recognised(task)
    state = run_state(task)
    if state["attendance_popup"] != popup:
        state["attendance_popup"] = popup
        state["attendance_seen"] = None
        state["attendance_claimed"] = None
        state["attendance_closed"] = None
        state["taps"][ATTENDANCE_CLAIM] = 0
        state["taps"][ATTENDANCE_CLOSE] = 0
    state["taps"][ITEMS_CLOSE] = 0
    now = time.monotonic()
    if state["attendance_seen"] is None:
        state["attendance_seen"] = now
    claimed = state["attendance_claimed"]
    if claimed is not None and now - claimed < CLAIM_WAIT:
        return True
    claim = showing(task, ATTENDANCE_CARDS)
    if claim is not None and state["taps"][ATTENDANCE_CLAIM] < TAP_LIMITS[ATTENDANCE_CLAIM]:
        state["attendance_claimed"] = now
        return press(task, ATTENDANCE_CLAIM, claim)
    closed = state["attendance_closed"]
    if now - state["attendance_seen"] < SETTLE or (closed is not None and now - closed < NAV_WAIT):
        return True
    state["attendance_closed"] = now
    return press(task, ATTENDANCE_CLOSE)


def nothing_to_claim(task, reason):
    """Count the mail as done with nothing claimed, and close the Mail popup.

    Args:
        task: The Daily task.
        reason: Why, for the log.

    Returns:
        True, which claims the frame.
    """
    task.log_info(f"{reason}, so there is no mail to claim")
    state = run_state(task)
    finish_step(task, "mail")
    state["mail"] = "nothing to claim"
    return press(task, MAIL_CLOSE)


def handle_daily_mail(task):
    """Press Claim All while the mail is pending, wait for Items Obtained, and close the popup once it is done.

    A greyed Claim All is waited on like a missing one, since the popup may still be drawing, then taken as an empty mailbox.
    """
    if not on_mail(task):
        return False
    recognised(task)
    state = run_state(task)
    now = time.monotonic()
    for target in TOWARD_MAIL:
        state["taps"][target] = 0
    if state["mail_seen"] is None:
        state["mail_seen"] = now
    if state["steps"]["mail"] != PENDING:
        return press(task, MAIL_CLOSE)
    if showing(task, MAIL_EMPTY) is not None:
        return nothing_to_claim(task, "the game says every mail has been received")
    pressed = state["claim_pressed"]
    if pressed is not None and now - pressed < CLAIM_WAIT:
        return True
    if state["taps"][CLAIM_ALL] >= TAP_LIMITS[CLAIM_ALL]:
        return nothing_to_claim(task, "Claim All opened nothing")
    button = claim_all_button(task)
    greyed = button is not None and claim_all_greyed(task)
    if (button is None or greyed) and now - state["mail_seen"] < CLAIM_WAIT:
        return True
    if greyed:
        return nothing_to_claim(task, "Claim All is greyed out")
    if button is None:
        return nothing_to_claim(task, "no Claim All on the Mail screen")
    state["claim_pressed"] = now
    return press(task, CLAIM_ALL, button)


def claim_step_active(task, name):
    """Say whether the named claim chore, `activity` or `achievement`, is the one under way; the late claims count as `activity`."""
    step = pending_step(task)
    return step is not None and (step.name == name or name == "activity" and step.name == LATE)


def claims_state(task):
    """Give the Activity and Achievement claims' state."""
    return run_state(task)["claims"]


def arrive_claim_screen(task, screen, entries):
    """Note that a claim screen shows: restart the unknown-screen clock and count afresh the targets that lead to it.

    Items Obtained's caption counts afresh too, as under the attendance popup, since every claim here opens it and its
    run limit would otherwise stop Daily at the third claim.

    Args:
        task: The Daily task.
        screen: What shows, for how long it has shown.
        entries: The targets that lead to this screen.

    Returns:
        How long, in seconds, this screen has shown without another claim screen or Items Obtained in between.
    """
    recognised(task)
    taps = run_state(task)["taps"]
    for target in (ITEMS_CLOSE, *entries):
        taps[target] = 0
    claims = claims_state(task)
    now = time.monotonic()
    if claims["screen"] != screen:
        claims["screen"], claims["since"] = screen, now
    return now - claims["since"]


def press_settled(task, target, box=None):
    """Press a claim screen's tab, card or exit, unless it was pressed moments ago and the screen may still be changing.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box for a text button, None for a fixed point.

    Returns:
        True, which claims the frame.
    """
    pressed = claims_state(task)["pressed"]
    now = time.monotonic()
    if target in pressed and now - pressed[target] < NAV_WAIT:
        return True
    pressed[target] = now
    return press(task, target, box)


def face_share(task, region, low, high):
    """Say how much of a region of the frame is drawn in one band of colour, 0 when there is no frame."""
    return colour_share(patch_of(frame_of(task), region), low, high)


def captions_in(task, caption):
    """Find every box of a caption in its region, left to right.

    Args:
        task: The Daily task.
        caption: A `(text, region)` pair.

    Returns:
        The boxes.
    """
    wanted, region = folded(caption[0]), caption[1]
    boxes = (box for box in getattr(task, "all_texts", None) or [] if wanted in folded(box.name) and in_region(box, region, task.width, task.height))
    return sorted(boxes, key=lambda box: box.x)


def claim_all_in(task, region):
    """Find a Claim All button in a region, however OCR mixed up its capital I and small l.

    Args:
        task: The Daily task.
        region: A `(left, top, right, bottom)` tuple in screen fractions.

    Returns:
        The box, or None.
    """
    return next((box for box in getattr(task, "all_texts", None) or []
                 if CLAIM_ALL_TEXT.fullmatch(folded(box.name).replace("i", "l")) and in_region(box, region, task.width, task.height)), None)


def weekly_progress(task):
    """Read the weekly schedule's progress points, or None when they do not read."""
    for box in getattr(task, "all_texts", None) or []:
        found = WEEKLY_PROGRESS.fullmatch(folded(box.name))
        if found and in_region(box, WEEKLY_PROGRESS_REGION, task.width, task.height):
            return int(found.group(1))
    return None


def goal_lit(task, box):
    """Say whether a `Goal Achieved` button is drawn orange around its caption."""
    x, y = centre_of(box, task.width, task.height)
    half_x, half_y = GOAL_FACE_HALF
    return face_share(task, (x - half_x, y - half_y, x + half_x, y + half_y), ORANGE_LOW, ORANGE_HIGH) >= FACE_SHARE


def ready_activity_claim(task, tab):
    """Find the next ready claim on an Activity tab.

    Args:
        task: The Daily task.
        tab: The tab's title, a key of `ACTIVITY_TABS`.

    Returns:
        `(target, kind, box)` for `press_claim`, the box None for a fixed point, or None when nothing on the tab is ready.
    """
    if tab == GUIDE:
        cards = captions_in(task, GUIDE_CLAIMS)
        if cards:
            return GUIDE_CLAIM, "guide", cards[0]
        if face_share(task, STAGE_RING, ORANGE_LOW, ORANGE_HIGH) >= STAGE_SHARE:
            return STAGE_CLAIM, "stage", None
    elif tab == SCHEDULE:
        button = claim_all_in(task, SCHEDULE_BUTTON_REGION)
        if button is not None and face_share(task, SCHEDULE_FACE, ORANGE_LOW, ORANGE_HIGH) >= FACE_SHARE:
            return SCHEDULE_CLAIM, "schedule", button
    elif tab == WEEKLY:
        goal = next((box for box in captions_in(task, ("Goal Achieved", GOAL_REGION)) if goal_lit(task, box)), None)
        if goal is not None:
            return GOAL_CLAIM, "goal", goal
        for (x, y), label in MILESTONES:
            if face_share(task, label, ORANGE_LOW, ORANGE_HIGH) >= MILESTONE_SHARE:
                return MILESTONE_CLAIM, "milestone", Spot("milestone", x * task.width - 1, y * task.height - 1, 2, 2)
    elif tab == LOG:
        if face_share(task, LOG_RING, ORANGE_LOW, ORANGE_HIGH) >= LOG_SHARE:
            return LOG_CLAIM, "log", None
    return None


def never_claimed(text):
    """Say whether a box reads as something no claim press may land on: a `Move`, Make-Up or `Go`."""
    word = folded(text)
    return word in NEVER_CLAIM or any(part in word for part in NEVER_CLAIM_PARTS)


def press_claim(task, target, kind, box=None, before=None):
    """Press a ready claim and await what it opens, unless a `Move`, Make-Up or `Go` lies under it.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        kind: What is claimed, a key of the finish line's counts.
        box: The OCR box or spot pressed, None for the target's fixed point.
        before: For a claim in `RECOUNTED`, how many of its kind read ready when it was pressed.

    Returns:
        True, which claims the frame.
    """
    point = centre_of(box, task.width, task.height) if box is not None else TARGETS[target]
    hit = next((hit for hit in ([box] if box is not None else []) + boxes_at(task, point) if never_claimed(hit.name)), None)
    if hit is not None:
        task.log_info(f"not pressing {target}: the box there reads {hit.name!r}")
        return stop(task, f"Stopped: {target} would have pressed {hit.name!r}. Check the game, then press Start again.")
    if kind == "goal":
        before = (weekly_progress(task), goals_shown(task))
    claims_state(task)["pending"] = (kind, time.monotonic(), before)
    return press(task, target, box)


def goals_shown(task):
    """Count the weekly goals reading `Goal Achieved`."""
    return len(captions_in(task, ("Goal Achieved", GOAL_REGION)))


def goals_taken(task, before):
    """Count the weekly goals a press took: the cards that left the row, or one when only the progress rose.

    Args:
        task: The Daily task.
        before: The progress and the number of `Goal Achieved` buttons when it was pressed.

    Returns:
        How many were taken, 0 when nothing changed.
    """
    progress, goals = before
    left = goals - goals_shown(task)
    if left > 0:
        return left
    now = weekly_progress(task)
    return 1 if progress is not None and now is not None and now > progress else 0


def lit_milestones(task):
    """Count the weekly milestones reached and unclaimed, by their orange labels."""
    return sum(face_share(task, label, ORANGE_LOW, ORANGE_HIGH) >= MILESTONE_SHARE for _, label in MILESTONES)


def log_rings(task):
    """Count the Achievement Log's reached, unclaimed levels by the orange rings in its claim column, 0 without a frame."""
    hsv = hsv_of(patch_of(frame_of(task), LOG_COLUMN))
    if hsv is None:
        return 0
    lit = (cv2.inRange(hsv, ORANGE_LOW, ORANGE_HIGH) > 0).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(lit)
    least = LOG_RING_AREA * task.width * task.height
    return sum(1 for stat in stats[1:count] if stat[cv2.CC_STAT_AREA] >= least)


def pending_days(task):
    """Find the Carnival's pending attendance days by their violet bars.

    Args:
        task: The Daily task.

    Returns:
        Each pending day's bar as `(left, right)` screen fractions, left to right, empty without a frame.
    """
    patch = patch_of(frame_of(task), CARNIVAL_BARS)
    hsv = hsv_of(patch)
    if hsv is None:
        return []
    violet = cv2.inRange(hsv, BAR_LOW, BAR_HIGH) > 0
    bar = (violet | (cv2.inRange(hsv, BAR_WHITE_LOW, BAR_WHITE_HIGH) > 0)).mean(axis=0) >= BAR_COLUMN_SHARE
    left, _, right, _ = CARNIVAL_BARS
    scale = (right - left) / bar.size
    edges = np.flatnonzero(np.diff(np.concatenate(([0], bar.astype(np.int8), [0]))))
    return [(left + start * scale, left + end * scale) for start, end in zip(edges[::2], edges[1::2])
            if (end - start) * scale >= BAR_WIDTH and violet[:, start:end].mean() >= BAR_VIOLET_SHARE]


def captain_claims(task):
    """Find The Path of a Captain's ready tiers, by their `Claim Reward`, left to right."""
    return captions_in(task, CAPTAIN_CLAIMS)


# What reads, on each claim's own screen, how many of its kind are still ready.
COUNTERS = {"milestone": lit_milestones, "log": log_rings, "carnival": lambda task: len(pending_days(task)),
            "captain": lambda task: len(captain_claims(task))}


def settle_recount(task, here=()):
    """Count a claim whose Items Obtained has closed, as how many of its kind left the screen.

    At least one counts, since Items Obtained showed. Off its own screen nothing can be read, so it counts as one.

    Args:
        task: The Daily task.
        here: The kinds the screen showing can count.
    """
    claims = claims_state(task)
    if claims["recount"] is None:
        return
    kind, before = claims["recount"]
    claims["recount"] = None
    left = before - COUNTERS[kind](task) if kind in here and before is not None else 1
    claims["claimed"][kind] += max(left, 1)


def claim_outcome(task):
    """Await the last claim press's outcome, and count one that opened nothing.

    Items Obtained clears the press when it shows. A weekly goal opens none, so it counts by `goals_taken` instead.

    Args:
        task: The Daily task.

    Returns:
        True while the outcome is awaited or once Daily has stopped on a second claim in a row that opened nothing, None
        when the screen may be read.
    """
    claims = claims_state(task)
    if claims["pending"] is None:
        return None
    kind, pressed, before = claims["pending"]
    if time.monotonic() - pressed < CLAIM_WAIT:
        return True
    claims["pending"] = None
    taken = goals_taken(task, before) if kind == "goal" else 0
    if taken:
        claims["claimed"][kind] += taken
        claims["misses"] = 0
        return None
    claims["misses"] += 1
    task.log_info(f"the {kind} claim opened nothing")
    if claims["misses"] >= 2:
        return stop(task, "Stopped: two claims in a row opened nothing. Check the game, then press Start again.")
    return None


# Which recounted claims each Activity tab can count.
TAB_COUNTS = {WEEKLY: ("milestone",), LOG: ("log",)}


def activity_tab(task):
    """Give the title of the Activity tab that shows, or None when the Activity window does not.

    The title can also be `Operation`, the season tab, which is not a key of `ACTIVITY_TABS`: guard before indexing.
    """
    return next((title for title in (*ACTIVITY_PHASES, OPERATION) if text_in_region(task, title, ACTIVITY_TITLE_REGION) is not None), None)


def activity_window_open(task):
    """Say whether the Activity window shows on any tab, its title read or not, so a skip may close it by its X."""
    return activity_tab(task) is not None or any(showing(task, sign) is not None for sign in OPERATION_SIGNS)


def handle_daily_activity(task):
    """Claim what is ready on the Activity window's Growth Guide, daily schedule, weekly schedule and Achievement Log, then close it.

    The tabs are worked through in that order, each given time to draw before what it lacks counts, and a tab with
    nothing ready hands over to the next. The late claims work through them the same way. Off those two steps the window
    is only closed.
    """
    tab = activity_tab(task)
    if tab is None:
        return False
    shown_for = arrive_claim_screen(task, tab, (MENU, ACTIVITY) + ((ACTIVITY_TABS[tab],) if tab in ACTIVITY_TABS else ()))
    if not claim_step_active(task, "activity"):
        return press_settled(task, ACTIVITY_CLOSE)
    waiting = claim_outcome(task)
    if waiting is not None:
        return waiting
    claims = claims_state(task)
    if claims["recount"] is not None:
        if shown_for < SETTLE:
            return True
        settle_recount(task, TAB_COUNTS.get(tab, ()))
    while claims["phase"] < len(ACTIVITY_PHASES):
        wanted = ACTIVITY_PHASES[claims["phase"]]
        if tab != wanted:
            return press_settled(task, ACTIVITY_TABS[wanted])
        if shown_for < SETTLE:
            return True
        claim = ready_activity_claim(task, tab)
        if claim is not None:
            target, kind, box = claim
            return press_claim(task, target, kind, box, max(COUNTERS[kind](task), 1) if kind in RECOUNTED else None)
        claims["phase"] += 1
    finish_step(task, pending_step(task).name)
    return press_settled(task, ACTIVITY_CLOSE)


def category_shown(task):
    """Say which achievement category is open.

    Returns:
        Its index in `CATEGORY_TABS`, -1 when a category shows but its heading does not read, or None when none shows.
    """
    if showing(task, ACHIEVEMENT_TITLE) is None or showing(task, CATEGORY_JOURNEY_TAB) is None:
        return None
    for box in getattr(task, "all_texts", None) or []:
        if in_region(box, CATEGORY_HEADER_REGION, task.width, task.height):
            index = next((index for index, start in enumerate(CATEGORY_NAMES) if start in folded(box.name)), None)
            if index is not None:
                return index
    return -1


def handle_daily_achievement_category(task):
    """Press Claim All in each of the four achievement categories in turn while its face is blue, then go back."""
    index = category_shown(task)
    if index is None:
        return False
    entries = (MENU, ACHIEVEMENT_ENTRY, JOURNEY_CARD) + ((CATEGORY_TABS[index],) if index >= 0 else ())
    shown_for = arrive_claim_screen(task, ("achievement category", index), entries)
    if not claim_step_active(task, "achievement"):
        return press_settled(task, CATEGORY_LEAVE)
    waiting = claim_outcome(task)
    if waiting is not None:
        return waiting
    claims = claims_state(task)
    while claims["category"] < len(CATEGORY_TABS):
        if shown_for < SETTLE:
            return True
        if index != claims["category"]:
            return press_settled(task, CATEGORY_TABS[claims["category"]])
        button = claim_all_in(task, CATEGORY_BUTTON_REGION)
        if button is not None and face_share(task, CATEGORY_FACE, BLUE_LOW, BLUE_HIGH) >= FACE_SHARE:
            return press_claim(task, CATEGORY_CLAIM, "category", button)
        claims["category"] += 1
        run_state(task)["taps"][CATEGORY_CLAIM] = 0
    finish_step(task, "achievement")
    return press_settled(task, CATEGORY_LEAVE)


def handle_daily_achievement_cards(task):
    """Open the first category from the Achievement screen's four cards, or go back once the achievements are done."""
    if showing(task, ACHIEVEMENT_TITLE) is None or showing(task, CARDS_JOURNEY) is None:
        return False
    arrive_claim_screen(task, "achievement cards", (MENU, ACHIEVEMENT_ENTRY))
    return press_settled(task, JOURNEY_CARD if claim_step_active(task, "achievement") else CARDS_LEAVE)


def end_carnival(task, result="visited"):
    """Count the Carnival chore as done, with what it came to for the finish line."""
    claims_state(task)["carnival"] = result
    finish_step(task, "carnival")


def handle_daily_carnival(task):
    """Claim every pending Carnival attendance day with one press on one of them, then go back to the Lobby.

    The window is told by its title and its Attendance Check tab before anything is pressed. With only one of them
    reading, nothing but the back arrow is pressed, once the window has had time to read, and the chore ends with a
    note rather than Daily stopping. On another tab, the Attendance Check tab is pressed, twice at most, and a tab that
    will not open ends the chore. Off the chore the window is only left.
    """
    read = showing(task, CARNIVAL_TITLE) is not None, showing(task, CARNIVAL_ATTENDANCE_TAB) is not None
    if not any(read):
        return False
    heading = showing(task, CARNIVAL_HEADING) if all(read) else None
    shown_for = arrive_claim_screen(task, ("carnival", all(read), heading is not None), (CARNIVAL_BANNER, WAKE))
    if not claim_step_active(task, "carnival"):
        return press_settled(task, CARNIVAL_LEAVE)
    waiting = claim_outcome(task)
    if waiting is not None:
        return waiting
    if not all(read):
        if shown_for < CARNIVAL_UNREAD_WAIT:
            return True
        settle_recount(task)
        end_carnival(task, "Carnival: its window did not read")
        return press_settled(task, CARNIVAL_LEAVE)
    if shown_for < SETTLE:
        return True
    settle_recount(task, ("carnival",) if heading is not None else ())
    if heading is None:
        if run_state(task)["taps"][CARNIVAL_TAB] < TAP_LIMITS[CARNIVAL_TAB]:
            return press_settled(task, CARNIVAL_TAB)
        end_carnival(task, "Carnival: its Attendance Check did not open")
        return press_settled(task, CARNIVAL_LEAVE)
    days = pending_days(task)
    if days:
        x, y = (days[0][0] + days[0][1]) / 2 * task.width, CARNIVAL_DAY_Y * task.height
        return press_claim(task, CARNIVAL_DAY, "carnival", Spot("pending day", x - 1, y - 1, 2, 2), len(days))
    end_carnival(task)
    return press_settled(task, CARNIVAL_LEAVE)


def counted(number, label):
    """Put a count before a label, the label plural unless the count is one."""
    return f"{number} {label}{'s' if number != 1 else ''}"


def claims_summary(claims, skipped=()):
    """Say in a few words what the Activity, Achievement, Carnival and The Path of a Captain claims took, for the finish line.

    Growth Guide cards and stage rewards take one reward a press. Weekly goals, milestone tiers, Achievement Log levels,
    Carnival days and Path of a Captain tiers count what left the screen. The daily schedule's and each achievement
    category's Claim All take every ready row at once, which no screen counts, so they are told as presses.

    Args:
        claims: The claims' state.
        skipped: The names of the chores skipped, which claimed nothing reads as skipped rather than as nothing to claim.

    Returns:
        The words.
    """
    claimed = claims["claimed"]
    labels = (("guide", "Growth Guide card"), ("stage", "Growth Guide stage reward"), ("schedule", None), ("goal", "weekly goal"),
              ("milestone", "weekly milestone tier"), ("log", "Achievement Log level"))
    parts = [counted(claimed[kind], label) if label else
             f"Claim All on the daily schedule{'' if claimed[kind] == 1 else ' ' + counted(claimed[kind], 'time')}"
             for kind, label in labels if claimed[kind]]
    categories = claimed["category"]
    unclaimed = {name: "skipped" if name in skipped else "nothing to claim" for name in ("activity", "achievement")}
    achievements = f"Claim All in {categories} categor{'ies' if categories != 1 else 'y'}" if categories else unclaimed["achievement"]
    summary = f"Activity: {', '.join(parts) if parts else unclaimed['activity']}; Achievements: {achievements}"
    carnival = claims["carnival"]
    if carnival is not None:
        summary += "; " + (carnival if carnival != "visited" else
                           f"Carnival: {counted(claimed['carnival'], 'attendance day') if claimed['carnival'] else 'nothing to claim'}")
    if claims["captain"] == "visited":
        summary += f"; The Path of a Captain: {counted(claimed['captain'], 'tier') if claimed['captain'] else 'nothing to claim'}"
    return summary


def park_active(task):
    """Say whether the park visit is the chore under way."""
    step = pending_step(task)
    return step is not None and step.name == PARK


def park_state(task):
    """Give the park visit's state."""
    return run_state(task)["park"]


def arrive(task, screen):
    """Note that a park screen shows: restart the unknown-screen clock and count afresh the targets that lead to it.

    Args:
        task: The Daily task.
        screen: A key of `ARRIVALS`.

    Returns:
        How long, in seconds, this screen has shown without another park screen in between.
    """
    recognised(task)
    taps = run_state(task)["taps"]
    for target in ARRIVALS.get(screen, ()):
        taps[target] = 0
    park = park_state(task)
    now = time.monotonic()
    if park["screen"] != screen:
        park["screen"], park["screen_since"] = screen, now
    return now - park["screen_since"]


def press_once(task, target, box=None):
    """Press a park target, unless it was pressed moments ago and its screen may still be changing.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box for a text button, None for a fixed point.

    Returns:
        True, which claims the frame.
    """
    pressed = park_state(task)["pressed"]
    now = time.monotonic()
    if target in pressed and now - pressed[target] < NAV_WAIT:
        return True
    pressed[target] = now
    return press(task, target, box)


def end_park(task, result=None):
    """Count the park visit as done, with why it ended early when it did.

    Args:
        task: The Daily task.
        result: The finish line's words for a visit that never reached the park, or None.
    """
    state = run_state(task)
    finish_step(task, PARK)
    if result is not None:
        state["park"]["result"] = result


def park_summary(park):
    """Say in a few words what the park visit did, for the finish line.

    Args:
        park: The park visit's state.

    Returns:
        The words.
    """
    if park["result"] is not None:
        return park["result"]
    parts = [f"{park['upgrades']} upgrade{'s' if park['upgrades'] != 1 else ''}"]
    if park["rank_ups"]:
        parts.append(f"ranked up to Rank {park['ranks'][-1]}" if park["ranks"] else f"ranked up {park['rank_ups']} time(s)")
    if park["builds"]:
        parts.append(f"built {', '.join(park['builds'])}")
    if park["skill_levels"]:
        parts.append(f"bought AI Automation Lv.{', Lv.'.join(str(level) for level in park['skill_levels'])}")
    if park["happy_levels"]:
        parts.append(f"bought Another Happy Day Lv.{', Lv.'.join(str(level) for level in park['happy_levels'])}")
    parts.append(f"{park['claims']} achievement claim{'s' if park['claims'] != 1 else ''}")
    summary = "Dream Park: " + ", ".join(parts)
    summary += f" (upgrades ended: {park['note']})" if park["note"] else ""
    return summary + (f" ({park['skill_note']})" if park["skill_note"] in (NO_SKILL_RISE, NO_HAPPY_DAY_RISE) else "")


def handle_daily_rules_dialog(task):
    """Decline the Rules of Good Order, a timed game Daily never plays, with its 取消 and never its 确认."""
    if showing(task, RULES_LINE) is None:
        return False
    button = next((box for box in (showing(task, caption) for caption in RULES_BUTTONS) if box is not None), None)
    if button is None:
        return False
    recognised(task)
    return press_once(task, RULES_CANCEL, button)


def handle_daily_profit_report(task):
    """Close the Profit Report the park opens on after time away, on its caption."""
    if showing(task, PROFIT_TITLE) is None:
        return False
    caption = showing(task, PROFIT_CAPTION)
    if caption is None:
        return False
    arrive(task, "profit report")
    return press_once(task, PROFIT_CLOSE, caption)


def in_park(task):
    """Say whether the park visit is under way and has reached a screen inside the park."""
    return park_active(task) and park_state(task)["screen"] in IN_PARK


def handle_daily_skip_dialog(task):
    """Tick "Do not show until next login" on a park story's skip dialog, once a run, then press its 确认.

    A box that did not take is left unticked and the story skipped all the same.
    """
    if not shown(task, COMPACT_SKIP_DIALOG) or not in_park(task):
        return False
    recognised(task)
    if box_state(frame_of(task), TARGETS[SKIP_TICK]) == UNTICKED:
        ticked = park_state(task)["pressed"].get(SKIP_TICK)
        if ticked is None:
            return press_once(task, SKIP_TICK)
        if time.monotonic() - ticked < NAV_WAIT:
            return True
    confirm = next(box for box in getattr(task, "all_texts", None) or []
                   if cleaned(box.name) == "确认" and in_region(box, COMPACT_SKIP_DIALOG.buttons_region, task.width, task.height))
    return press_once(task, SKIP_CONFIRM, confirm)


def handle_daily_park_story(task):
    """Press Skip on the dialogue bar of a story the park plays, as the Rank 8 Rank Up does before its result."""
    if not in_park(task):
        return False
    point = find_icon(frame_of(task), SKIP_IMAGE, SKIP_MATCH)
    if point is None:
        return False
    recognised(task)
    x, y = point[0] * task.width, point[1] * task.height
    return press_once(task, STORY_SKIP, Spot("Skip", x - 1, y - 1, 2, 2))


def handle_daily_rank_result(task):
    """Close the Rank result, counting the rank up."""
    if not any(RANK_ACHIEVED.search(box.name) and in_region(box, RANK_ACHIEVED_REGION, task.width, task.height)
               for box in getattr(task, "all_texts", None) or []):
        return False
    caption = showing(task, RANK_CAPTION)
    if caption is None:
        return False
    arrive(task, "rank result")
    park = park_state(task)
    if park["rank_pressed"] is not None:
        park["rank_ups"] += 1
        park["rank_pressed"] = None
        if park["emotions"] is not None:
            park["ranked"].add(park["emotions"][1])
    return press_once(task, RANK_RESULT_CLOSE, caption)


def rank_price(task, button):
    """Find a box on, above or below the Rank Up pill that reads as a price, or None."""
    x, y = centre_of(button, task.width, task.height)
    for box in getattr(task, "all_texts", None) or []:
        if box is button:
            continue
        box_x, box_y = centre_of(box, task.width, task.height)
        if (abs(box_x - x) <= RANK_PRICE_HALF_WIDTH and abs(box_y - y) <= RANK_PRICE_HALF_HEIGHT
                and (re.search(r"\d", box.name) or refused(box.name))):
            return box
    return None


def handle_daily_rank_screen(task):
    """Press Rank Up only on the blue pill of an earned Rank with no price on it, else close the screen.

    The caption is drawn on the next Rank's card whether or not it is earned, and stays on the next, grey card after a rank
    up, so the caption alone would press it again and again. A price once read keeps the pill unpressed until the screen
    is reached again, also on a later pass whose read misses it. The screen fades in, and a live pill half drawn is too pale
    to read as blue, so any other pill closes the screen only once it has shown for `SETTLE` seconds.
    """
    if showing(task, RANK_TITLE) is None:
        return False
    park = park_state(task)
    if park["screen"] != "rank":
        park["rank_priced"] = park["rank_price_told"] = False
    shown_for = arrive(task, "rank")
    now = time.monotonic()
    pressed = park["rank_pressed"]
    if pressed is not None and now - pressed < RANK_WAIT:
        return True
    button = dream_park.rank_up_button(task) if park_active(task) else None
    price = rank_price(task, button) if button is not None else None
    if price is not None:
        park["rank_priced"] = True
    if button is not None and dream_park.rank_up_live(frame_of(task), button, task.width, task.height):
        if not park["rank_priced"]:
            park["rank_pressed"] = now
            return press(task, RANK_UP, button)
        if not park["rank_price_told"]:
            park["rank_price_told"] = True
            seen = repr(price.name.strip()) if price is not None else "a price"
            task.log_info(f"not pressing {RANK_UP}: {seen} reads by its pill, and Daily pays no price for a Rank Up")
    elif park_active(task) and shown_for < SETTLE:
        return True
    if park["emotions"] is not None:
        park["rank_checked"] = park["emotions"][1]
    # Past `RANK_WAIT` the stamp no longer holds a press back, so dropping it here changes nothing on this screen; kept,
    # it would read as a Rank Up awaiting its outcome to every later unknown screen of the run.
    park["rank_pressed"] = None
    return press_once(task, RANK_CLOSE)


def handle_daily_manage_panel(task):
    """Read the emotions, the profit rate and the idle time, then open the Rank when every emotion has reached its target."""
    if showing(task, MANAGE_EMOTIONS) is None or showing(task, MANAGE_RANK) is None:
        return False
    shown_for = arrive(task, "manage")
    park = park_state(task)
    if not park_active(task) or park["phase"] == TO_LEAVE:
        return press_once(task, PANEL_CLOSE)
    emotions = dream_park.manage_emotions(task, park["rank_wanted"])
    if emotions is None and shown_for < SETTLE:
        return True
    rank = next((RANK_NUMBER.search(box.name) for box in getattr(task, "all_texts", None) or []
                 if in_region(box, MANAGE_TITLE_REGION, task.width, task.height) and RANK_NUMBER.search(box.name)), None)
    if rank is not None and (not park["ranks"] or park["ranks"][-1] != int(rank.group(1))):
        park["ranks"].append(int(rank.group(1)))
    stretch = dream_park.offline_stretch(task)
    if stretch is not None:
        park["stretch"] = stretch
    rate = dream_park.profit_rate(task)
    if rate is not None:
        park["rate"] = rate
    wanted, park["rank_wanted"] = park["rank_wanted"], None
    if emotions is not None:
        park["emotions"], park["emotions_at"] = emotions, park["upgrades"]
        values, target = emotions
        if wanted is not None and (target != wanted or any(value < target for value in values)):
            park["rank_unmet"].add(wanted)
        if all(value >= target for value in values) and park["rank_checked"] != target:
            return press_once(task, PARK_RANK)
    elif wanted is not None:
        # The header said every emotion reached this target, but the panel does not read them, so Rank Up cannot be
        # checked. Counting the target as tried keeps a later reading of the panel at that target from opening the Rank.
        park["rank_checked"] = wanted
    park["phase"] = TO_OPERATE
    return press_once(task, PARK_OPERATE)


def ride_risen(task, rows):
    """Check the last upgrade or build took, once its level has had time to rise.

    Args:
        task: The Daily task.
        rows: The Facilities rows now in view.

    Returns:
        None to go on, True to wait for the level, or the stop's claim of the frame after two presses without a rise.
    """
    park = park_state(task)
    pending = park["pending"]
    if pending is None:
        return None
    name, level, pressed, action = pending
    ride = next((ride for ride in rows if ride.name == name), None)
    if ride is not None and ride.level > level:
        park["pending"], park["no_rise"][name] = None, 0
        if action == dream_park.BUILD:
            park["builds"].append(name)
        return None
    if time.monotonic() - pressed < UPGRADE_WAIT:
        return True
    park["pending"] = None
    park["no_rise"][name] += 1
    if park["no_rise"][name] >= 2:
        return stop(task, f"Stopped: Dream Park did not take two presses on {name} (its level did not rise). Check the game, then press Start again.")
    return None


def leave_facilities(task, note):
    """Stop upgrading for this visit and close the Facilities list."""
    park = park_state(task)
    if park["scrolls"]:
        note += f" (the list dragged {park['scrolls']} time{'s' if park['scrolls'] != 1 else ''})"
    park["phase"], park["note"] = TO_LEAVE, note
    return press_once(task, PANEL_CLOSE)


def may_scroll(task, rows, reason):
    """Say whether a short drag down the Facilities list may bring the ride `choose` wants into view.

    Only when the ride it wants is not in view, no row in view waits on its price, the lowest row is cut off at the
    bottom, no locked ride shows, the last drag moved the list and left rows to read, this opening of the list and the
    visit have drags left, and the drag lets go where it ends, which ok-script's PostMessage input does.

    Args:
        task: The Daily task.
        rows: The Facilities rows now in view.
        reason: Why `choose` pressed nothing.

    Returns:
        True when the list may be dragged.
    """
    park = park_state(task)
    if not dream_park.NOT_IN_VIEW.fullmatch(reason) or park["opening_scrolls"] >= SCROLL_CAP or park["scrolls"] >= SCROLL_VISIT_CAP:
        return False
    if any(ride.price is None and ride.level < dream_park.MAX_LEVEL for ride in rows):
        return False
    if not dream_park.cut_off_below(task) or dream_park.locked_in_view(task):
        return False
    if park["opening_scrolls"] and (not rows or unmoved(park["scroll_names"], dream_park.row_names(task))):
        return False
    return lets_go(task)


def lets_go(task):
    """Say whether a drag lets go where it ends, which ok-script's PostMessage input does."""
    return isinstance(getattr(task.executor, "interaction", None), PostMessageInteraction)


def unmoved(before, after):
    """Say whether two reads of the list show the same ride names at the same places."""
    return (before is not None and len(before) == len(after)
            and all(a[0] == b[0] and abs(a[1] - b[1]) < SCROLL_MOVED for a, b in zip(before, after)))


def scroll_facilities(task):
    """Drag the Facilities list a short way down, through ok-script's own swipe, so the rows below it come into view."""
    park = park_state(task)
    park["scrolls"] += 1
    park["opening_scrolls"] += 1
    park["scroll_names"] = dream_park.row_names(task)
    task.log_info(f"dragging the Facilities list from {dream_park.SCROLL_FROM} to {dream_park.SCROLL_TO} ({park['opening_scrolls']} of {SCROLL_CAP} "
                  f"this opening, {park['scrolls']} of {SCROLL_VISIT_CAP} this visit)")
    task.swipe_relative(*dream_park.SCROLL_FROM, *dream_park.SCROLL_TO, duration=DRAG_DURATION)
    park["scrolled"] = time.monotonic()
    return True


def handle_daily_facilities(task):
    """Build or upgrade one ride per pass with the park's profit, re-reading the list after every press.

    Any box reading as Crystals, a currency or a purchase in a row's price column, or anywhere on the list's right side,
    stops Daily, and a row whose price does not read is never pressed. When every emotion has reached its target and its
    Rank Up has not been tried at that target, the visit goes to the Manage panel first, at most once for each target in
    a visit, however the targets the header reads come and go. Once tried without a rank up, the list is left with no
    press; the upgrades go on only when the Manage panel read an emotion below that target or read another target, or
    that target was just ranked up. When the ride `choose` wants may be further down, the list is dragged a short way
    and given time to come to rest before its rows count. Once a build is done and before any upgrade, or before leaving
    the list, the visit makes its one trip to the Skill tab, when the Manage panel's rate has read.
    """
    if showing(task, FACILITIES_TITLE) is None or showing(task, FACILITIES_HINT) is None:
        return False
    reopened = park_state(task)["screen"] != "facilities"
    shown_for = arrive(task, "facilities")
    park = park_state(task)
    if reopened:
        # The list opens at its top each time, so names read before an earlier drag say nothing of this opening, and
        # the ride it needs may again sit a drag down.
        park["scroll_names"], park["scrolled"], park["opening_scrolls"] = None, None, 0
    if not park_active(task) or park["phase"] == TO_LEAVE:
        return press_once(task, PANEL_CLOSE)
    if park["phase"] == TO_MANAGE:
        return press_once(task, PARK_MANAGE)
    rows = dream_park.facility_rows(task)
    for ride in rows:
        hit = next((box for box in ride.price_column if refused(box.name)), None)
        if hit is not None:
            return stop(task, f"Stopped: a Dream Park price reads {hit.name!r}, and Daily spends only the park's profit. Check the game, then press Start again.")
    hit = next((box for box in dream_park.list_side(task) if refused(box.name)), None)
    if hit is not None:
        return stop(task, f"Stopped: the Dream Park list reads {hit.name!r}, and Daily spends only the park's profit. Check the game, then press Start again.")
    if park["scrolled"] is not None and time.monotonic() - park["scrolled"] < SETTLE:
        return True
    waiting = ride_risen(task, rows)
    if waiting is not None:
        return waiting
    emotions = dream_park.header_emotions(task)
    if emotions is None and park["emotions_at"] == park["upgrades"]:
        emotions = park["emotions"]
    if (emotions is not None and all(value >= emotions[1] for value in emotions[0]) and park["rank_checked"] != emotions[1]
            and emotions[1] not in park["rank_sent"]):
        # At most one trip for each target in a visit: when the Manage panel reads an emotion below the target the
        # header shows, or does not read at all, another trip for that target would read the same and send the visit
        # back here, round and round until the visit runs out of time, also when the header reads two targets by turns.
        park["phase"], park["rank_wanted"] = TO_MANAGE, emotions[1]
        park["rank_sent"].add(emotions[1])
        return press_once(task, PARK_MANAGE)
    if (emotions is not None and all(value >= emotions[1] for value in emotions[0]) and emotions[1] not in park["rank_unmet"]
            and emotions[1] not in park["ranked"]):
        # Each Rank so far has brought a new ride with a large build price, so the profit waits for that ride rather
        # than going on the cheapest rides while the Rank Up the header shows as earned stays untaken. An AI Automation
        # level that passes its price rule earns its price back by the next visit, so it is bought all the same.
        if skill_due(task):
            return press_once(task, SKILL_TAB)
        return leave_facilities(task, f"every emotion is at Rank target {emotions[1]}, but its Rank Up was not taken, so the profit is kept for the next Rank's ride; check the park's Rank screen if this repeats")
    if park["upgrades"] >= UPGRADE_CAP:
        return leave_facilities(task, f"the visit's {UPGRADE_CAP} upgrades are used")
    ride, reason = dream_park.choose(rows, emotions, dream_park.profit(task), park["stretch"])
    if ride is None:
        if shown_for < SETTLE:
            return True
        if may_scroll(task, rows, reason):
            return scroll_facilities(task)
        if skill_due(task):
            return press_once(task, SKILL_TAB)
        return leave_facilities(task, reason)
    if ride.action != dream_park.BUILD and skill_due(task):
        return True if shown_for < SETTLE else press_once(task, SKILL_TAB)
    park["pending"] = (ride.name, ride.level, time.monotonic(), ride.action)
    if ride.action == dream_park.BUILD:
        return press(task, BUILD, ride.button)
    park["upgrades"] += 1
    return press(task, UPGRADE, ride.button, ride.level)


def skill_due(task):
    """Say whether the visit still owes its one trip to the Skill tab, which needs the Manage panel's rate."""
    park = park_state(task)
    return not park["skill_done"] and park["rate"] is not None


def skill_risen(task, skills):
    """Check the last skill press took, once its level has had time to rise.

    Args:
        task: The Daily task.
        skills: The Skill tab's rows now in view.

    Returns:
        None to go on, True to wait for the level, or the claim of the frame leaving the tab after two presses without
        a rise.
    """
    park = park_state(task)
    pending = park["skill_pending"]
    if pending is None:
        return None
    pattern, level, pressed = pending
    happy = pattern is dream_park.ANOTHER_HAPPY_DAY
    skill = next((skill for skill in skills if pattern.fullmatch(skill.name)), None)
    if skill is not None and skill.level is not None and skill.level > level:
        park["skill_pending"], park["skill_no_rise"] = None, 0
        park["happy_levels" if happy else "skill_levels"].append(skill.level)
        return None
    if time.monotonic() - pressed < UPGRADE_WAIT:
        return True
    park["skill_pending"] = None
    park["skill_no_rise"] += 1
    if park["skill_no_rise"] >= 2:
        return leave_skills(task, NO_HAPPY_DAY_RISE if happy else NO_SKILL_RISE)
    return None


def leave_skills(task, note):
    """End the visit's Skill tab trip and go back to the Facilities list."""
    park = park_state(task)
    park["skill_done"], park["skill_note"] = True, note
    task.log_info(f"leaving the Skill tab: {note}")
    return press_once(task, FACILITIES_TAB)


def happiness_left(task):
    """Say how many Another Happy Day levels the trip may still buy.

    Args:
        task: The Daily task.

    Returns:
        The Happiness the header shows short while it lags the most, never past what it was short when first weighed
        less the levels bought since; 0 when the header does not read.
    """
    park = park_state(task)
    short = dream_park.happiness_short(dream_park.header_emotions(task))
    if short and park["happy_need"] is None:
        park["happy_need"] = short
    if park["happy_need"] is None:
        return 0
    return min(short, park["happy_need"] - len(park["happy_levels"]))


def may_scroll_skills(task):
    """Say whether a short drag down the Skill tab may bring Another Happy Day's button into view.

    Only when the lowest name is cut off at the bottom, no locked skill shows, the last drag moved the list, the trip
    has drags left, and the drag lets go where it ends.
    """
    park = park_state(task)
    if park["skill_scrolls"] >= SKILL_SCROLL_CAP or not dream_park.cut_off_below(task) or dream_park.locked_in_view(task):
        return False
    if park["skill_scrolls"] and unmoved(park["skill_scroll_names"], dream_park.row_names(task)):
        return False
    return lets_go(task)


def scroll_skills(task):
    """Drag the Skill tab a short way down, as the Facilities list is dragged."""
    park = park_state(task)
    park["skill_scrolls"] += 1
    park["skill_scroll_names"] = dream_park.row_names(task)
    task.log_info(f"dragging the Skill tab from {dream_park.SCROLL_FROM} to {dream_park.SCROLL_TO} ({park['skill_scrolls']} of {SKILL_SCROLL_CAP})")
    task.swipe_relative(*dream_park.SCROLL_FROM, *dream_park.SCROLL_TO, duration=DRAG_DURATION)
    park["skill_scrolled"] = time.monotonic()
    return True


def handle_daily_skill_tab(task):
    """Upgrade AI Automation one level per pass while a level pays for itself by the next visit, then Another Happy Day
    while Happiness lags, then go back to Facilities.

    Any box reading as Crystals, a currency or a purchase in a row's price column, or anywhere on the panel's right
    side, stops Daily. AI Automation's own Upgrade is pressed first, with taps. Then, while Happiness lags the other
    emotions and the next Rank's target, Another Happy Day's Acquire or Upgrade, one level per point still short and
    under AI Automation's budget, the tab dragged a short way down when its button is below the edge. Two presses
    without a level rise, the visit's press cap, or a tab that does not read end the trip with no further press.
    """
    if showing(task, SKILL_TITLE) is None or showing(task, FACILITIES_HINT) is None:
        return False
    shown_for = arrive(task, "skill")
    park = park_state(task)
    if not park_active(task) or park["phase"] != TO_OPERATE or park["skill_done"]:
        return press_once(task, FACILITIES_TAB)
    skills = dream_park.skill_rows(task)
    for skill in skills:
        hit = next((box for box in skill.price_column if refused(box.name)), None)
        if hit is not None:
            return stop(task, f"Stopped: a Dream Park price reads {hit.name!r}, and Daily spends only the park's profit. Check the game, then press Start again.")
    hit = next((box for box in dream_park.list_side(task) if refused(box.name)), None)
    if hit is not None:
        return stop(task, f"Stopped: the Dream Park Skill tab reads {hit.name!r}, and Daily spends only the park's profit. Check the game, then press Start again.")
    if shown_for < SETTLE or (park["skill_scrolled"] is not None and time.monotonic() - park["skill_scrolled"] < SETTLE):
        return True
    waiting = skill_risen(task, skills)
    if waiting is not None:
        return waiting
    if park["skill_presses"] >= SKILL_CAP:
        return leave_skills(task, f"the visit's {SKILL_CAP} AI Automation presses are used")
    money = dream_park.profit(task)
    skill, reason = dream_park.choose_skill(skills, money, park["rate"])
    if skill is not None:
        park["skill_pending"] = (dream_park.AI_AUTOMATION, skill.level, time.monotonic())
        park["skill_presses"] += 1
        return press(task, SKILL_UPGRADE, skill.button)
    if happiness_left(task) <= 0:
        return leave_skills(task, reason)
    if park["happy_presses"] >= SKILL_CAP:
        return leave_skills(task, f"{reason}; the visit's {SKILL_CAP} Another Happy Day presses are used")
    happy, why = dream_park.choose_happy_day(skills, money, park["rate"])
    if happy is not None:
        park["skill_pending"] = (dream_park.ANOTHER_HAPPY_DAY, happy.level or 0, time.monotonic())
        park["happy_presses"] += 1
        return press(task, HAPPY_DAY_UPGRADE, happy.button)
    if why == dream_park.HAPPY_DAY_NOT_IN_VIEW and may_scroll_skills(task):
        return scroll_skills(task)
    return leave_skills(task, f"{reason}; {why}")


def handle_daily_park_view(task):
    """Open the panel the visit needs next from the park view, or leave the park."""
    if showing(task, PARK_MANAGE_TAB) is None or showing(task, PARK_OPERATE_TAB) is None:
        return False
    arrive(task, "park")
    park = park_state(task)
    if not park_active(task) or park["phase"] == TO_LEAVE:
        return press_once(task, PARK_LEAVE)
    return press_once(task, PARK_MANAGE if park["phase"] == TO_MANAGE else PARK_OPERATE)


def handle_daily_park_achievements(task):
    """Press every orange claim ring on both tabs of the event's achievements, then go back to the event page."""
    if showing(task, ACHIEVEMENTS_TITLE) is None:
        return False
    shown_for = arrive(task, "achievements")
    park = park_state(task)
    if not park_active(task) or park["claims_done"]:
        return press_once(task, ACHIEVEMENTS_LEAVE)
    now = time.monotonic()
    if park["claim_pressed"] is not None:
        if now - park["claim_pressed"] < CLAIM_WAIT:
            return True
        park["claim_pressed"] = None
        park["claim_misses"] += 1
        if park["claim_misses"] >= 2:
            return stop(task, "Stopped: two Dream Park achievement claims opened nothing. Check the game, then press Start again.")
    if shown_for < SETTLE or (MANAGEMENT_TAB in park["pressed"] and now - park["pressed"][MANAGEMENT_TAB] < NAV_WAIT):
        return True
    ready = dream_park.ready_claims(task, frame_of(task))
    if ready:
        x, y = ready[0][0] * task.width, ready[0][1] * task.height
        park["claim_pressed"] = now
        return press(task, CLAIM, Spot("claim ring", x - 1, y - 1, 2, 2))
    if MANAGEMENT_TAB not in park["pressed"]:
        return press_once(task, MANAGEMENT_TAB)
    park["claims_done"] = True
    return press_once(task, ACHIEVEMENTS_LEAVE)


def handle_daily_event_page(task):
    """Enter the park, then open its achievements, then go back to the Lobby; end the step quietly when it cannot be entered."""
    if showing(task, PARK_TITLE) is None or showing(task, EVENT_TITLE) is None:
        return False
    shown_for = arrive(task, "event page")
    park = park_state(task)
    if not park_active(task):
        return press_once(task, PAGE_LEAVE)
    enter = showing(task, PARK_ENTER)
    if enter is None:
        if shown_for < SETTLE:
            return True
        end_park(task, "Dream Park is not running")
        return press_once(task, PAGE_LEAVE)
    if park["phase"] != TO_LEAVE:
        return press_once(task, ENTER_PARK, enter)
    achievements = showing(task, PARK_ACHIEVEMENTS_BUTTON)
    if not park["claims_done"] and achievements is not None:
        return press_once(task, PARK_ACHIEVEMENTS, achievements)
    end_park(task)
    return press_once(task, PAGE_LEAVE)


def handle_daily_captain_page(task):
    """Claim each reached tier on The Path of a Captain, then hand the Event list over to Dream Park.

    Only a tier whose button reads `Claim Reward` is pressed; `Claimed` and `Insufficient level` are left. Once nothing
    reads ready, the page is the Event list's to work on, which opens Dream Park from it.
    """
    if showing(task, CAPTAIN_TITLE) is None or showing(task, EVENT_TITLE) is None:
        return False
    claims = claims_state(task)
    if not park_active(task) or claims["captain"] is not None:
        return False
    shown_for = arrive_claim_screen(task, "captain page", (MENU, EVENT, CAPTAIN_ENTRY))
    waiting = claim_outcome(task)
    if waiting is not None:
        return waiting
    if shown_for < SETTLE:
        return True
    settle_recount(task, ("captain",))
    ready = captain_claims(task)
    if ready:
        return press_claim(task, CAPTAIN_CLAIM, "captain", ready[0], len(ready))
    claims["captain"] = "visited"
    return False


def handle_daily_event_list(task):
    """Open The Path of a Captain, then Dream Park, from the Event list, which opens on another event.

    A list without The Path of a Captain goes straight on to Dream Park, and one without Dream Park ends the step quietly.
    """
    if showing(task, EVENT_TITLE) is None or showing(task, EVENT_HEADING) is None:
        return False
    shown_for = arrive(task, "event list")
    if not park_active(task):
        return press_once(task, EVENT_LEAVE)
    claims = claims_state(task)
    if claims["captain"] is None:
        captain = text_in_region(task, CAPTAIN_ENTRY_TEXT, dream_park.EVENT_LIST_REGION)
        if captain is not None:
            return press_once(task, CAPTAIN_ENTRY, captain)
        if shown_for < SETTLE:
            return True
        task.log_info("The Path of a Captain is not in the Event list, so its tiers are skipped")
        claims["captain"] = "not listed"
    entry = dream_park.event_entry(task)
    if entry is not None:
        return press_once(task, DREAM_PARK, entry)
    if shown_for < SETTLE:
        return True
    end_park(task, "Dream Park is not running")
    return press_once(task, EVENT_LEAVE)


def invest_state(task):
    """Give the invest step's state."""
    return run_state(task)["invest"]


def setting(task, key, default):
    """Read one of Daily's settings, or its default where the task has no config."""
    config = getattr(task, "config", None)
    return config.get(key, default) if config is not None else default


def invest_goals(task):
    """Give the goal units, read from the setting once a run and checked against the game's combatants."""
    inv = invest_state(task)
    if inv["goals"] is None:
        goals = invest.goal_units(setting(task, GOALS_SETTING, []))
        if goals.unknown:
            task.log_info(f"the goal list names {', '.join(goals.unknown)}, which the game data does not know, so they are left out")
            inv["notes"].append(f"left out {', '.join(goals.unknown)} (not a known Combatant)")
        floor = setting(task, FLOOR_SETTING, UNITS_FLOOR)
        inv["goals"] = goals.units
        inv["floor"] = floor if isinstance(floor, int) and not isinstance(floor, bool) and floor >= 0 else UNITS_FLOOR
    return inv["goals"]


def invest_active(task):
    """Say whether the invest step is the chore under way with a goal list to work through."""
    step = pending_step(task)
    return step is not None and step.name == INVEST and bool(invest_goals(task))


def invest_skipped(task):
    """Say whether invest screens are only to be left: the step was skipped and the Lobby has not read since.

    Once home, a Simulation step that waited for it, or the late claims, are under way, and no screen is the invest step's.
    """
    return run_state(task)["steps"][INVEST] == SKIPPED and not invest_state(task)["home"]


def leave_skipped_invest(task, kind, target, box=None):
    """Leave an invest screen on the way back to the Lobby after the step was skipped, by the press the step itself leaves it with.

    Args:
        task: The Daily task.
        kind: A key of `INVEST_ARRIVALS`, or "card".
        target: The screen's own way out.
        box: The OCR box for a text button, None for a fixed point.

    Returns:
        True, which claims the frame.
    """
    invest_arrive(task, kind, (kind, SKIPPED))
    return press_invest_once(task, target, box)


def invest_arrive(task, kind, signature):
    """Note that an invest screen reads in full: restart the unknown-screen clock and count afresh the targets that lead to it.

    A different screen or panel state from the one the last corner or node press was made on frees that place again.

    Args:
        task: The Daily task.
        kind: A key of `INVEST_ARRIVALS`, or "card".
        signature: What the screen reads, compared from pass to pass.

    Returns:
        How long, in seconds, this exact reading has shown.
    """
    recognised(task)
    taps = run_state(task)["taps"]
    for target in INVEST_ARRIVALS.get(kind, ()):
        taps[target] = 0
    inv = invest_state(task)
    now = time.monotonic()
    if inv["screen"] != signature:
        inv["screen"], inv["since"] = signature, now
    if not guard_holds(task, signature):
        inv["guard"] = None
    return now - inv["since"]


def guard_holds(task, signature):
    """Say whether the last corner or node press still bars that place on this reading.

    Only another screen frees it, or on a spend panel another state of it: a Stats tab, Partners tab, list or map read
    again, however its OCR wavers, is the screen the press was made on.

    Args:
        task: The Daily task.
        signature: The screen's reading now, its kind first.

    Returns:
        True while the press must not be repeated.
    """
    guard = invest_state(task)["guard"]
    if guard is None or guard[0] != signature[0]:
        return False
    return guard == signature or signature[0] in STEADY_SCREENS


def press_invest(task, target, box=None):
    """Press an invest target through `press`, refusing first any box under it that reads as a control no invest press may touch.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box for a text button, None for a fixed point.

    Returns:
        True, which claims the frame.
    """
    point = centre_of(box, task.width, task.height) if box is not None else TARGETS[target]
    for hit in ([box] if box is not None else []) + boxes_at(task, point):
        marker = invest.refused(hit.name)
        if marker:
            task.log_info(f"not pressing {target}: the box there reads {hit.name!r} ({marker!r})")
            return stop(task, f"Stopped: {target} would have pressed {hit.name!r}. Check the game, then press Start again.")
    return press(task, target, box)


def press_invest_once(task, target, box=None):
    """Press an invest target, unless it was pressed moments ago on a screen that still reads the same, and may still be changing."""
    inv = invest_state(task)
    now = time.monotonic()
    last = inv["pressed"].get(target)
    if last is not None and now - last[0] < NAV_WAIT and last[1] == inv["screen"]:
        return True
    inv["pressed"][target] = (now, inv["screen"])
    return press_invest(task, target, box)


def guarded_press(task, target, box, signature, opening=True):
    """Make a press that must not be repeated on the screen it was made on: a corner press, or a node's opening press.

    The Stats tab's Promotions and Level Up open a panel whose own button sits on the same spot, so a second tap while the
    panel draws would spend unread.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box, None for a fixed point.
        signature: The screen's reading, which must change before that place is pressed again.
        opening: Whether the press opens a panel or node, whose wait `opening_waits` then times.

    Returns:
        True, which claims the frame.
    """
    inv = invest_state(task)
    if guard_holds(task, signature):
        return True
    inv["guard"] = signature
    if opening:
        inv["visit"]["opened"] = time.monotonic()
    return press_invest(task, target, box)


def new_visit(unit, index):
    """Start one goal unit's visit.

    Returns:
        A dict: the unit and its place in the goal list, whether the Stats tab has read its name since the last screen
        Daily did not know, whether that ever happened, where the visit stands, when the last guarded press was made, the
        spends per action, the actions whose panel was read and left, those whose panel or counter was left unread, those
        whose spend changed nothing, when Auto Register was pressed, whether its Promotion ended ready but for the Units and
        whether below its cap, its Partner's name and what its `强化` was pressed for, the node opened and the nodes done.
    """
    return {"unit": unit, "index": index, "checked": False, "arrived": False, "phase": TO_PROMOTE, "opened": None, "spent": Counter(),
            "read": set(), "unread": set(), "no_effect": set(), "registered": None, "units_short": False, "below_cap": None,
            "partner": None, "partner_action": None, "node": None, "nodes_done": set()}


def note(task, text):
    """Log a line and keep it for the finish line's invest part."""
    task.log_info(text)
    invest_state(task)["notes"].append(text)


def left_unread(task, action, why=None):
    """Count an action's panel or counter as left unread, so the visit ends `partial` unless a later pass reads it whole.

    Args:
        task: The Daily task.
        action: One of the `invest` action names.
        why: Words for the finish line, kept the first time only, or None when a note already says it.
    """
    visit = invest_state(task)["visit"]
    if why is not None and action not in visit["unread"]:
        note(task, why)
    visit["unread"].add(action)


def read_whole(task, action):
    """Count an action's panel as read whole, taking back its unread mark and the name-check note that went with it.

    The mark stays while the goal file keeps a line of that action with no counts: a later pass that reads the go word
    makes no line of its own, so it would leave the null line under a unit read as `visited`.

    Args:
        task: The Daily task.
        action: One of the `invest` action names.
    """
    inv = invest_state(task)
    visit = inv["visit"]
    line = inv["lines"].get((visit["unit"], action))
    if action not in visit["unread"] or (line is not None and line["have"] is None):
        return
    visit["unread"].discard(action)
    words = unread_words(visit, action)
    if words in inv["notes"]:
        inv["notes"].remove(words)


def end_visit(task, why=None):
    """End the goal unit's visit and move on to the next, holding later units' Level Up back when it ended unread, below its cap,
    or with its Promotion ready but for the Units, the one thing a Promotion and a Level Up both spend.

    The unit reads `visited` only when the visit ran to its end with every panel read whole and every spend taking effect.

    Args:
        task: The Daily task.
        why: Why it ended early, for the finish line, or None.
    """
    inv = invest_state(task)
    visit = inv["visit"]
    if why is not None:
        note(task, why)
    if not visit["arrived"] or visit["units_short"] or visit["below_cap"] is not False:
        inv["held"].add(visit["unit"])
    visit["phase"], visit["checked"] = VISITED, False
    inv["index"] = visit["index"] + 1
    whole = why is None and not visit["unread"] and not visit["no_effect"]
    inv["read"][visit["unit"]] = invest.UNVISITED if not visit["arrived"] else invest.VISITED if whole else invest.PARTIAL
    save_goals(task)


def level_held(task):
    """Say whether this goal unit must leave its Level Up for a unit listed before it."""
    inv = invest_state(task)
    return not invest.level_allowed(inv["goals"], inv["visit"]["index"], inv["held"])


def record_short(task, action, have, need, units, caption_box, reason):
    """Keep a short action for the goal file and the finish line.

    The goal file gets a line only when the button reads something other than its go word: a met counter under the Units
    floor, or a go word Daily did not press, writes none.

    Args:
        task: The Daily task.
        action: One of the `invest` action names.
        have: The counter's first number.
        need: Its second.
        units: The Units cost.
        caption_box: The button's box.
        reason: Why it was not pressed.
    """
    inv = invest_state(task)
    visit = inv["visit"]
    caption = folded(caption_box.name)
    task.log_info(f"not investing in {visit['unit']}: {action}, {reason}")
    if caption in (invest.PROMOTE_WORD, invest.ACTIVATE_WORD):
        inv["notes"].append(f"{visit['unit']} {action}: {reason}")
        return
    stage = invest.stage_for(visit["unit"], action, visit["partner"], caption)
    inv["lines"][(visit["unit"], action)] = invest.goal_line(visit["unit"], action, have, need, units, caption_box.name.strip(), stage,
                                                             datetime.now().isoformat(timespec="seconds"))
    save_goals(task)


def spend(task, target, box, action, signature, detail):
    """Press a spend, log it, and wait for its effect.

    Args:
        task: The Daily task.
        target: `PROMOTE`, `LEVEL_UP` or `ACTIVATE`.
        box: The button's box.
        action: One of the `invest` action names.
        signature: The panel's reading, which its effect must change.
        detail: The counter, cost and Units, for the log.

    Returns:
        True, which claims the frame.
    """
    inv = invest_state(task)
    visit = inv["visit"]
    visit["spent"][action] += 1
    # A spend is made only on a panel read whole with its go word and counter.
    read_whole(task, action)
    inv["spend"] = {"action": action, "signature": signature, "at": time.monotonic()}
    task.log_info(f"investing in {visit['unit']}: {action}, {detail}")
    return guarded_press(task, target, box, signature, opening=False)


def amount(value):
    """Write a Units figure for the log, `70,000`, or say it did not read."""
    return f"{value:,}" if isinstance(value, int) else "unread"


def took_effect(task):
    """Count the awaited spend as done."""
    inv = invest_state(task)
    inv["spends"].append((inv["visit"]["unit"], inv["spend"]["action"]))
    inv["spend"], inv["misses"] = None, 0


def awaiting_spend(task, signature):
    """Settle the awaited spend against the screen: its effect shows once the panel reads differently.

    Args:
        task: The Daily task.
        signature: The panel's reading now.

    Returns:
        True while the spend's wait runs on an unchanged panel, or once Daily has stopped: press nothing. False otherwise;
        a spend that changed nothing is then left in the visit's `no_effect`.
    """
    inv = invest_state(task)
    pending = inv["spend"]
    if pending is None:
        return False
    if signature != pending["signature"]:
        took_effect(task)
        return False
    if time.monotonic() - pending["at"] < SPEND_WAIT:
        return True
    return spend_missed(task)


def spend_missed(task):
    """Count the awaited spend as one that changed nothing, leaving its action in the visit's `no_effect`.

    Returns:
        True once Daily has stopped on too many such spends in a row, else False.
    """
    inv = invest_state(task)
    pending = inv["spend"]
    inv["spend"] = None
    inv["misses"] += 1
    inv["visit"]["no_effect"].add(pending["action"])
    note(task, f"{inv['visit']['unit']}: {pending['action']} changed nothing")
    if inv["misses"] >= NO_EFFECT_STOP:
        return stop(task, f"Stopped: {NO_EFFECT_STOP} upgrade presses in a row changed nothing. Check the game, then press Start again.")
    return False


def end_invest(task):
    """Write the goal file a last time once every goal unit is visited.

    The step is done back on the Lobby, and from here on can no longer be skipped.
    """
    invest_state(task)["ended"] = True
    run_state(task)["entered"] = None
    save_goals(task)


def save_goals(task):
    """Write the goal file whole: how far each goal unit was read, and every short action so far, in goal order.

    Written each time a line is kept or a visit ends, so a stop midway leaves what was read, and a goal unit not reached
    reads as such rather than as one short of nothing.
    """
    inv = invest_state(task)
    order = {unit: place for place, unit in enumerate(inv["goals"])}
    lines = [inv["lines"][key] for key in sorted(inv["lines"], key=lambda key: order.get(key[0], len(order)))]
    units = [{"unit": unit, "read": unit_read(inv, unit)} for unit in inv["goals"]]
    try:
        invest.write_goals(units, lines)
    except Exception as error:
        logger.warning(f"could not write {invest.GOALS_FILE}: {error}")
        inv["unwritten"] = str(error)
    else:
        inv["unwritten"] = None


def unit_read(inv, unit):
    """Say how far a goal unit was read: as its visit ended, partly while its name has been read on a visit under way, else not at all."""
    if unit in inv["read"]:
        return inv["read"][unit]
    visit = inv["visit"]
    return invest.PARTIAL if visit is not None and visit["unit"] == unit and visit["arrived"] else invest.UNVISITED


def invest_summary(inv):
    """Say in a few words what the invest step did, for the finish line: each unit's spends and first shortfall, then the rest.

    A shortfall whose button waits on something farming cannot bring, such as a Promotion Mission, reads as waiting on
    it, whatever its counter, and needs no farming stage.

    Args:
        inv: The invest step's state.

    Returns:
        The words, or None when there was no goal list.
    """
    if not inv["goals"]:
        return None
    parts = []
    for unit in inv["goals"]:
        spent = Counter(action for who, action in inv["spends"] if who == unit)
        short = next((line for (who, _), line in inv["lines"].items() if who == unit), None)
        words = ", ".join(f"{action} x{count}" if count > 1 else action for action, count in spent.items()) or "nothing spent"
        if short is not None and gated(short):
            words += f", {short['action']} waits on {short['caption']}"
        elif short is not None:
            counted = f"{short['have']}/{short['need']}" if short["have"] is not None else "counter unread"
            words += f", short: {short['action']} {counted} ({short['caption']})"
        parts.append(f"{unit}: {words}")
    summary = "Invest: " + "; ".join(parts)
    stageless = [f"{line['unit']} {line['action']} ({line['caption']})" for line in inv["lines"].values() if not line["stage"] and not gated(line)]
    if stageless:
        summary += f"; no farming stage for {', '.join(stageless)}"
    if inv["notes"]:
        summary += f" ({'; '.join(inv['notes'])})"
    if inv["unwritten"]:
        summary += f" (the goal file was not written: {inv['unwritten']})"
    return summary


def gated(line):
    """Say whether a goal line's button waits on something farming cannot bring."""
    return invest.is_gate(folded(line["caption"]))


def tab_press(task, word, region, target):
    """Press one of the Details screen's left tabs by its caption, or leave Details when it does not read."""
    box = invest.equal_in(task, word, region)
    if box is None:
        end_visit(task, f"{invest_state(task)['visit']['unit']}: the {word.title()} tab did not read")
        return press_invest_once(task, DETAILS_LEAVE)
    return press_invest_once(task, target, box)


def to_phase(task):
    """Head for the Details tab where the visit stands: Stats for its own rows, Partners, Potential, or out once visited."""
    phase = invest_state(task)["visit"]["phase"]
    if phase in (TO_PROMOTE, TO_LEVEL):
        return tab_press(task, "stats", invest.STATS_TAB_REGION, STATS_TAB)
    if phase == TO_PARTNER:
        return tab_press(task, "partners", invest.PARTNERS_TAB_REGION, PARTNERS_TAB)
    if phase == TO_POTENTIAL:
        return tab_press(task, "potential", invest.POTENTIAL_TAB_REGION, POTENTIAL_TAB)
    return press_invest_once(task, DETAILS_LEAVE)


def opening_waits(task, signature, what):
    """Wait for a panel or node an opening press asked for, skipping the unit once it has not shown in time.

    Args:
        task: The Daily task.
        signature: The screen's reading now.
        what: The press's words, for the note.

    Returns:
        True while it waits, False once the screen has changed since the press, None once the unit was skipped.
    """
    inv = invest_state(task)
    visit = inv["visit"]
    if visit["opened"] is None:
        return False
    if not guard_holds(task, signature):
        visit["opened"] = None
        return False
    if time.monotonic() - visit["opened"] < PANEL_WAIT:
        return True
    visit["opened"] = None
    end_visit(task, f"{visit['unit']}: {what} did not open")
    return None


def handle_daily_invest_card(task):
    """Close a card an upgrade put up, by its caption, never the `进入` the Return item card reads under it."""
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    card = invest.result_card(task)
    if card is None:
        return False
    if skipped:
        return leave_skipped_invest(task, "card", RESULT_CLOSE, card.caption_box)
    invest_arrive(task, "card", ("card", card.kind))
    if invest_state(task)["spend"] is not None:
        took_effect(task)
    return press_invest_once(task, RESULT_CLOSE, card.caption_box)


def handle_daily_invest_list(task):
    """Open the next goal unit's card on the Combatant List's visible row, or leave once every goal unit is visited.

    A goal unit whose name is not on the row is skipped with a note: the list is never dragged or re-sorted.
    """
    skipped = invest_skipped(task)
    if not (skipped or invest_active(task)) or not invest.combatant_list(task):
        return False
    if skipped:
        return leave_skipped_invest(task, "list", LIST_LEAVE)
    shown_for = invest_arrive(task, "list", ("list",))
    inv = invest_state(task)
    visit = inv["visit"]
    if visit is not None and visit["phase"] != VISITED and visit["arrived"]:
        end_visit(task, f"{visit['unit']}: back on the Combatant List before its visit ended")
    elif visit is not None:
        visit["checked"] = False
    goals = inv["goals"]
    while inv["index"] < len(goals) and not inv["ended"]:
        unit = goals[inv["index"]]
        point = invest.card_point(task, unit)
        if point is None:
            if shown_for < SETTLE:
                return True
            if inv["visit"] is None or inv["visit"]["unit"] != unit:
                inv["visit"] = new_visit(unit, inv["index"])
            end_visit(task, f"{unit}: not on the Combatant List's visible row")
            continue
        if inv["visit"] is None or inv["visit"]["unit"] != unit:
            inv["visit"] = new_visit(unit, inv["index"])
            taps = run_state(task)["taps"]
            for target in INVEST_SPENDS:
                taps[target] = 0
        x, y = point[0] * task.width, point[1] * task.height
        return press_invest_once(task, UNIT_CARD, Spot(unit, x - 1, y - 1, 2, 2))
    if not inv["ended"]:
        end_invest(task)
    return press_invest_once(task, LIST_LEAVE)


def handle_daily_invest_stats(task):
    """Check the goal unit's name on its Stats tab, then open its Promotion or Level Up, or go on to its Partner and Potential.

    The name is the one place these screens say whose they are, so every later press of the visit rests on this check.
    """
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    stats = invest.stats_screen(task)
    if stats is None:
        return False
    if skipped:
        return leave_skipped_invest(task, "stats", DETAILS_LEAVE)
    signature = ("stats", folded(stats.name), stats.level, stats.cap, stats.caption)
    invest_arrive(task, "stats", signature)
    visit = invest_state(task)["visit"]
    if visit is None or visit["phase"] == VISITED:
        return press_invest_once(task, DETAILS_LEAVE)
    if not invest.same_name(stats.name, visit["unit"]):
        end_visit(task, f"{visit['unit']}: skipped, its card opened {stats.name}")
        return press_invest_once(task, DETAILS_LEAVE)
    visit["checked"] = visit["arrived"] = True
    visit["below_cap"], visit["registered"] = stats.level < stats.cap, None
    waiting = opening_waits(task, signature, "its upgrade panel")
    if waiting is None:
        return press_invest_once(task, DETAILS_LEAVE)
    if waiting:
        return True
    if visit["phase"] == TO_PROMOTE:
        if stats.level == stats.cap and invest.PROMOTION not in visit["read"]:
            if stats.caption == invest.PROMOTE_WORD:
                return guarded_press(task, OPEN_PROMOTION, stats.caption_box, signature)
            left_unread(task, invest.PROMOTION, f"{visit['unit']}: the Stats button reads {stats.caption_box.name.strip()!r} at the cap, "
                                                "so its Promotion panel was not opened")
        visit["phase"] = TO_LEVEL
    if visit["phase"] == TO_LEVEL:
        if stats.level < stats.cap and stats.caption == invest.LEVEL_UP_WORD and invest.LEVEL not in visit["read"]:
            if not level_held(task):
                return guarded_press(task, OPEN_LEVEL_UP, stats.caption_box, signature)
            note(task, f"{visit['unit']}: Level Up left for a goal unit listed before it")
            visit["read"].add(invest.LEVEL)
        visit["phase"] = TO_PARTNER
    return to_phase(task)


def handle_daily_invest_partners(task):
    """Open the goal unit's Partner's Promotion or Level Up with `强化`, never `Change`, then go on to Potential, at once when it has no Partner."""
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    partner = invest.partners_tab(task)
    if partner is None and not invest.no_partner_tab(task):
        return False
    if skipped:
        return leave_skipped_invest(task, "partners", DETAILS_LEAVE)
    if partner is None:
        return no_partner(task)
    signature = ("partners", folded(partner.name), partner.level, partner.cap, partner.upgrade_box is not None)
    invest_arrive(task, "partners", signature)
    visit = invest_state(task)["visit"]
    if visit is None or visit["phase"] == VISITED:
        return press_invest_once(task, DETAILS_LEAVE)
    if not visit["checked"]:
        return tab_press(task, "stats", invest.STATS_TAB_REGION, STATS_TAB)
    visit["partner"], visit["registered"] = partner.name, None
    waiting = opening_waits(task, signature, "its Partner's upgrade panel")
    if waiting is None:
        return press_invest_once(task, DETAILS_LEAVE)
    if waiting:
        return True
    if visit["phase"] == TO_PARTNER:
        action = invest.PARTNER_PROMOTION if partner.level == partner.cap else invest.PARTNER_LEVEL
        if action not in visit["read"] and action not in visit["no_effect"]:
            if action == invest.PARTNER_LEVEL and level_held(task):
                note(task, f"{visit['unit']}: its Partner's Level Up left for a goal unit listed before it")
            elif partner.upgrade_box is None:
                left_unread(task, action, f"{visit['unit']}: the Partner's 强化 did not read on its own")
            else:
                visit["partner_action"] = action
                return guarded_press(task, PARTNER_UPGRADE, partner.upgrade_box, signature)
        visit["phase"] = TO_POTENTIAL
    return to_phase(task)


def no_partner(task):
    """Go on to Potential from a Partners tab that offers only `Assign Partner`, which is never pressed."""
    invest_arrive(task, "partners", ("partners", None))
    visit = invest_state(task)["visit"]
    if visit is None or visit["phase"] == VISITED:
        return press_invest_once(task, DETAILS_LEAVE)
    if not visit["checked"]:
        return tab_press(task, "stats", invest.STATS_TAB_REGION, STATS_TAB)
    if visit["phase"] == TO_PARTNER:
        note(task, f"{visit['unit']}: no Partner assigned")
        visit["phase"] = TO_POTENTIAL
    return to_phase(task)


def leave_panel(task, owner, action, whole=True):
    """Count a panel's action as read and leave the panel, the visit moving on past it.

    Args:
        task: The Daily task.
        owner: "combatant" or "partner".
        action: The action just read.
        whole: Whether its counter read too; a panel left without it leaves the action unread.

    Returns:
        True, which claims the frame.
    """
    visit = invest_state(task)["visit"]
    visit["read"].add(action)
    if whole:
        read_whole(task, action)
    else:
        left_unread(task, action)
    if owner == "partner":
        visit["phase"] = TO_POTENTIAL
    elif action == invest.LEVEL or visit["phase"] == TO_LEVEL:
        visit["phase"] = TO_PARTNER
    else:
        visit["phase"] = TO_LEVEL
    return press_invest_once(task, PANEL_LEAVE)


def panel_belongs(visit, owner):
    """Say whether an upgrade panel is the one the visit stands at: the Combatant's before its Partner's."""
    return visit["phase"] in (TO_PROMOTE, TO_LEVEL) if owner == "combatant" else visit["phase"] == TO_PARTNER


def name_dropped(visit):
    """Say whether a visit under way has lost the name check its Stats tab passed, so a panel of it showing now is left unread."""
    return visit is not None and visit["phase"] != VISITED and visit["arrived"] and not visit["checked"]


def unread_words(visit, action):
    """Say for the finish line that an action's panel was left unread for want of the name check."""
    return f"{visit['unit']}: its {action} panel was left unread, its name not read again since a screen Daily did not know"


def left_for_name_check(task, visit, action):
    """Count an action's panel as left unread for want of the name check, keeping its words for the finish line only.

    Nothing is logged: the visit heads back to the Stats tab, and a later pass that reads the panel whole takes the mark and
    the words back, so a line logged now would often be taken back.
    """
    if action not in visit["unread"]:
        invest_state(task)["notes"].append(unread_words(visit, action))
    visit["unread"].add(action)


def handle_daily_invest_promotion(task):
    """Promote the goal unit or its Partner once, only when the button equals `Promotions` over a met counter and the Units allow it.

    Any other caption, read whole or garbled, counts as short: it goes to the goal file and the panel is left, at once when
    the counter read, else once that reading has held for `PANEL_SETTLE`.
    """
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    panel = invest.promotion_panel(task)
    if panel is None:
        return False
    if skipped:
        return leave_skipped_invest(task, "panel", PANEL_LEAVE)
    signature = ("promotion", panel.owner, panel.level, panel.cap, panel.next, panel.have, panel.need, panel.cost, panel.caption)
    shown_for = invest_arrive(task, "panel", signature)
    inv = invest_state(task)
    visit = inv["visit"]
    action = invest.PROMOTION if panel.owner == "combatant" else invest.PARTNER_PROMOTION
    if visit is None or visit["phase"] == VISITED or not visit["checked"] or not panel_belongs(visit, panel.owner):
        if name_dropped(visit) and panel_belongs(visit, panel.owner):
            left_for_name_check(task, visit, action)
        return press_invest_once(task, PANEL_LEAVE)
    if awaiting_spend(task, signature):
        return True
    # A go word misread on one frame while the red first number drops would otherwise skip a ready Promotion as short.
    if panel.have is None and shown_for < PANEL_SETTLE:
        return True
    reason = invest.promotion_go(panel, inv["floor"])
    if panel.owner == "combatant":
        visit["below_cap"] = panel.level < panel.cap
        visit["units_short"] = invest.held_by_units(panel, reason)
    # A Promotion is made only where the visit opened the panel for it, so never right after levelling to a new cap.
    opened_for = visit["phase"] == TO_PROMOTE if panel.owner == "combatant" else visit["partner_action"] == invest.PARTNER_PROMOTION
    first = opened_for and action not in visit["read"] and not visit["spent"][action]
    if reason is None and first and action not in visit["no_effect"]:
        if shown_for < PANEL_SETTLE or guard_holds(task, signature):
            return True
        return spend(task, PROMOTE, panel.caption_box, action, signature, f"{panel.have}/{panel.need}, {amount(panel.cost)} of {amount(panel.units)} Units")
    if reason is not None:
        record_short(task, action, panel.have, panel.need, panel.cost, panel.caption_box, reason)
    return leave_panel(task, panel.owner, action, whole=panel.have is not None)


def handle_daily_invest_level(task):
    """Level the goal unit or its Partner: Auto Register first, then `Level Up` while it gives levels, three presses a panel at most."""
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    panel = invest.level_panel(task)
    if panel is None:
        return False
    if skipped:
        return leave_skipped_invest(task, "panel", PANEL_LEAVE)
    signature = ("level", panel.owner, panel.level, panel.gain, panel.cost, panel.caption)
    shown_for = invest_arrive(task, "panel", signature)
    inv = invest_state(task)
    visit = inv["visit"]
    action = invest.LEVEL if panel.owner == "combatant" else invest.PARTNER_LEVEL
    if visit is None or visit["phase"] == VISITED or not visit["checked"] or not panel_belongs(visit, panel.owner):
        if name_dropped(visit) and panel_belongs(visit, panel.owner):
            left_for_name_check(task, visit, action)
        return press_invest_once(task, PANEL_LEAVE)
    if awaiting_spend(task, signature):
        return True
    if panel.owner == "combatant":
        visit["phase"] = TO_LEVEL
    if action in visit["read"] or action in visit["no_effect"] or visit["spent"][action] >= LEVEL_CYCLES:
        return leave_panel(task, panel.owner, action)
    if level_held(task):
        note(task, f"{visit['unit']}: {action} left for a goal unit listed before it")
        return leave_panel(task, panel.owner, action)
    # Any other caption, as a tutorial line's `Space` over the panel, means the panel is not all there is.
    if panel.caption != invest.LEVEL_UP_WORD:
        note(task, f"{visit['unit']} {action}: the button reads {panel.caption_box.name.strip()!r}")
        return leave_panel(task, panel.owner, action)
    if panel.gain == 0:
        if visit["registered"] is None:
            visit["registered"] = time.monotonic()
            return press_invest(task, AUTO_REGISTER, panel.register_box)
        if time.monotonic() - visit["registered"] < REGISTER_WAIT:
            return True
    reason = invest.level_go(panel, inv["floor"])
    if reason is not None:
        note(task, f"{visit['unit']} {action}: {reason}")
        return leave_panel(task, panel.owner, action)
    if shown_for < PANEL_SETTLE or guard_holds(task, signature):
        return True
    visit["registered"] = None
    return spend(task, LEVEL_UP, panel.caption_box, action, signature, f"Lv.{panel.level}+{panel.gain}, {amount(panel.cost)} of {amount(panel.units)} Units")


def handle_daily_invest_map(task):
    """Open node 01 on every goal unit's Potential map and node 02 on the first goal unit's, then leave Details."""
    skipped = invest_skipped(task)
    if not (skipped or invest_active(task)) or not invest.potential_map(task):
        return False
    if skipped:
        return leave_skipped_invest(task, "map", DETAILS_LEAVE)
    signature = ("map", invest.only_match(task, invest.COUNTER, invest.NODE_02_COUNTER_REGION).group(0))
    invest_arrive(task, "map", signature)
    visit = invest_state(task)["visit"]
    if visit is None or visit["phase"] == VISITED:
        return press_invest_once(task, DETAILS_LEAVE)
    if not visit["checked"]:
        return tab_press(task, "stats", invest.STATS_TAB_REGION, STATS_TAB)
    if visit["phase"] != TO_POTENTIAL:
        return to_phase(task)
    waiting = opening_waits(task, signature, f"Potential node {visit['node']}")
    if waiting is None:
        return press_invest_once(task, DETAILS_LEAVE)
    if waiting:
        return True
    nodes = ("01", "02") if visit["index"] == 0 else ("01",)
    # Node 02 at its last level has nothing to buy and no button to read, so it is not opened.
    if "02" in nodes and "02" not in visit["nodes_done"] and invest.node_02_full(task):
        visit["nodes_done"].add("02")
        task.log_info(f"{visit['unit']}: Potential node 02 is at its last level")
    node = next((node for node in nodes if node not in visit["nodes_done"]), None)
    if node is None:
        end_visit(task)
        return press_invest_once(task, DETAILS_LEAVE)
    visit["node"] = node
    return guarded_press(task, NODE_01_ENTRY if node == "01" else NODE_02_ENTRY, None, signature)


def handle_daily_invest_node(task):
    """Activate the opened node while its button equals `Activate` over a met counter and the Units allow it: node 01 once, node 02 to the limit.

    A node panel with nothing left to buy, as an active node 01, counts the node as done.
    """
    skipped = invest_skipped(task)
    if not skipped and not invest_active(task):
        return False
    node = invest.node_panel(task)
    done = invest.done_node(task) if node is None else None
    if node is None and done is None:
        return False
    if skipped:
        return leave_skipped_invest(task, "node", NODE_LEAVE)
    if node is None:
        return node_done(task, done)
    signature = ("node", node.name, node.level, node.have, node.need, node.cost, node.caption)
    inv = invest_state(task)
    pending = inv["spend"]
    # A counterless reading is no sign that an awaited spend took, since a real activation puts up its card first: it is
    # waited out with the corner guard and the panel's clock kept, and the spend counts as one that changed nothing after.
    if node.have is None and pending is not None:
        recognised(task)
        if time.monotonic() - pending["at"] < SPEND_WAIT or spend_missed(task):
            return True
    shown_for = invest_arrive(task, "node", signature)
    visit = inv["visit"]
    if visit is None or visit["phase"] != TO_POTENTIAL or not visit["checked"] or visit["node"] is None:
        return leave_node_unchecked(task)
    if awaiting_spend(task, signature):
        return True
    which = visit["node"]
    # The map opens only a node not done yet, so its panel showing again means the back arrow was not taken.
    if which in visit["nodes_done"]:
        return press_invest_once(task, NODE_LEAVE)
    action = invest.NODE_01 if which == "01" else invest.NODE_02
    if node.name != invest.NODE_NAMES[which] or (which == "02" and node.level is None):
        visit["nodes_done"].add(which)
        left_unread(task, action, f"{visit['unit']}: Potential node {which} opened a panel that reads {node.name!r}")
        return press_invest_once(task, NODE_LEAVE)
    activated = visit["spent"][invest.NODE_01] + visit["spent"][invest.NODE_02]
    done = action in visit["no_effect"] or (which == "01" and visit["spent"][action]) or activated >= ACTIVATE_CAP
    if not done:
        reason = invest.node_go(node, inv["floor"])
        if reason is None:
            if shown_for < PANEL_SETTLE or guard_holds(task, signature):
                return True
            return spend(task, ACTIVATE, node.caption_box, action, signature, f"{node.have}/{node.need}, {amount(node.cost)} of {amount(node.units)} Units")
        # As on a Promotion panel, a counterless short reading counts only once it holds.
        if node.have is None and shown_for < PANEL_SETTLE:
            return True
        record_short(task, action, node.have, node.need, node.cost, node.caption_box, reason)
        if node.have is None:
            left_unread(task, action)
    if node.have is not None:
        read_whole(task, action)
    visit["nodes_done"].add(which)
    return press_invest_once(task, NODE_LEAVE)


def leave_node_unchecked(task):
    """Leave a node panel the visit does not stand at, counting the opened node as left unread when only the name check is missing."""
    visit = invest_state(task)["visit"]
    if name_dropped(visit) and visit["phase"] == TO_POTENTIAL and visit["node"] is not None:
        action = invest.NODE_01 if visit["node"] == "01" else invest.NODE_02
        left_for_name_check(task, visit, action)
    return press_invest_once(task, NODE_LEAVE)


def node_done(task, done):
    """Leave a node panel with nothing left to buy once it has read unchanged for `PANEL_SETTLE`, the node counting as done.

    The wait keeps a panel whose counter and button have not drawn yet from passing for one, and an awaited spend counts
    as done only after it: a single such reading frees the corner guard, and must not also end the spend's wait.
    """
    shown_for = invest_arrive(task, "node", ("node", done.name, "done"))
    inv = invest_state(task)
    visit = inv["visit"]
    if visit is None or visit["phase"] != TO_POTENTIAL or not visit["checked"] or visit["node"] is None:
        return leave_node_unchecked(task)
    if shown_for < PANEL_SETTLE:
        return True
    if inv["spend"] is not None:
        took_effect(task)
    which = visit["node"]
    if which not in visit["nodes_done"]:
        action = invest.NODE_01 if which == "01" else invest.NODE_02
        if done.name != invest.NODE_NAMES[which]:
            left_unread(task, action, f"{visit['unit']}: Potential node {which} opened a panel that reads {done.name!r}")
        else:
            read_whole(task, action)
            task.log_info(f"{visit['unit']}: Potential node {which} has nothing left to buy")
    visit["nodes_done"].add(which)
    return press_invest_once(task, NODE_LEAVE)


def sim_state(task):
    """Give the Simulation step's state."""
    return run_state(task)["sim"]


def sim_on(task):
    """Say whether `Spend Aether in Simulation` is on."""
    return setting(task, SIM_SETTING, False) is True


def sim_keep(task):
    """Give `Aether to Keep`, 0 for anything but a whole number from 0 up."""
    keep = setting(task, KEEP_SETTING, 0)
    return keep if isinstance(keep, int) and not isinstance(keep, bool) and keep >= 0 else 0


def sim_pending(task):
    """Say whether the Simulation step is the chore under way."""
    step = pending_step(task)
    return step is not None and step.name == SIM and sim_on(task)


def sim_leaving(task):
    """Say whether Simulation screens are only to be left: the step ended or was skipped, and the Lobby has not read since."""
    sim = sim_state(task)
    return sim_on(task) and not sim["home"] and (sim["ended"] is not None or run_state(task)["steps"][SIM] == SKIPPED)


def sim_in_play(task):
    """Say whether a Simulation screen is Daily's to handle now."""
    return sim_pending(task) or sim_leaving(task)


def entry_under_way(task):
    """Say whether an entry is between its `Enter` and a formation read settled after its result's `Confirm`."""
    sim = vars(task).get(RUN, {}).get("sim")
    return bool(sim) and sim["entry"] is not None


def recharge_line(task):
    """Find any line of the Recharge Aether dialog on the frame, its title or any line under it.

    On a fight frame only the dialog's own phrases count, so a card such as `Recharging` in the hand does not.

    Returns:
        The box, or None.
    """
    fight = sim_fight(task)
    for box in getattr(task, "all_texts", None) or []:
        text = folded(box.name)
        if any(phrase in text for phrase in RECHARGE_PHRASES) if fight else (RECHARGE_STEM in text or text == IN_POSSESSION):
            return box
    return None


def sim_refused(text):
    """Say whether a box reads as something no Simulation press may touch, beside what `press` refuses."""
    text = folded(text)
    if any(stem in text for stem in SIM_REFUSED_STEMS) or text in SIM_REFUSED_WORDS:
        return text
    return None


def press_sim(task, target, box=None):
    """Press a Simulation target through `press`, after the frame lock and the Simulation refusals.

    Args:
        task: The Daily task.
        target: A key of `TARGETS`.
        box: The OCR box for a text button, None for a fixed point.

    Returns:
        True, which claims the frame.
    """
    if recharge_line(task) is not None:
        return sim_stop(task, f"{target} was asked for while Recharge Aether shows", "the Recharge Aether dialog", fight=sim_fight(task))
    spot = centre_of(box, task.width, task.height) if box is not None else TARGETS[target]
    if target in FORMATION_PRESSES:
        dialog = next((hit for hit in getattr(task, "all_texts", None) or [] if cleaned(hit.name) in FORMATION_REFUSED), None)
        if dialog is not None:
            return sim_stop(task, f"{target} was asked for while {dialog.name.strip()!r} reads on the screen", "a Simulation formation")
    if target in (EFF_MINUS, EFF_PLUS):
        drawn = next((hit for hit in boxes_at(task, spot) if hit.name.strip() not in EFFICIENCY_SIGNS), None)
        if drawn is not None:
            return sim_stop(task, f"{target} would have pressed {drawn.name!r}", "a Simulation formation")
    for hit in ([box] if box is not None else []) + boxes_at(task, spot):
        marker = sim_refused(hit.name)
        if marker:
            task.log_info(f"not pressing {target}: the box there reads {hit.name!r} ({marker!r})")
            return sim_stop(task, f"{target} would have pressed {hit.name!r}", "a Simulation screen")
    sim = sim_state(task)
    sim["pressed_at"] = time.monotonic()
    sim["idle_since"] = None
    return press(task, target, box)


def press_sim_once(task, target, box=None):
    """Press a Simulation target that changes the screen, unless it was pressed moments ago on a screen that still reads the same."""
    sim = sim_state(task)
    now = time.monotonic()
    last = sim["pressed"].get(target)
    if last is not None and now - last[0] < NAV_WAIT and last[1] == sim["screen"]:
        return True
    sim["pressed"][target] = (now, sim["screen"])
    return press_sim(task, target, box)


def sim_stop(task, what, place, fight=False):
    """Stop Daily inside the Simulation step, saying what happened and where the game stands.

    Args:
        task: The Daily task.
        what: What happened, in the player's words.
        place: The screen the game shows.
        fight: Whether a fight may still be running.

    Returns:
        True, which claims the frame.
    """
    first = " Finish or leave the fight first, go" if fight else " Go"
    return stop(task, f"Stopped: {what}. The game is on {place}.{first} back to the Lobby, then press Start again.")


def end_sim(task, words):
    """End the Simulation step with words for the finish line; its screens are then left by their back arrows."""
    sim = sim_state(task)
    if sim["ended"] is None:
        sim["ended"] = words
        task.log_info(f"Simulation: {words}")
    sim["plan"] = None


def number_in(task, region, pattern):
    """Find the first box in a region whose text, spaces out, matches a pattern whole, and give the match."""
    for box in getattr(task, "all_texts", None) or []:
        found = pattern.fullmatch(box.name.replace(" ", ""))
        if found and in_region(box, region, task.width, task.height):
            return found
    return None


def counters(task, aether_region, cells_region):
    """Read the Aether counter and the Aether Cells count in their regions.

    Returns:
        `(aether, cap, cells)`, each None where it did not read.
    """
    aether = number_in(task, aether_region, AETHER)
    cells = number_in(task, cells_region, CELLS)
    return (count_of(aether.group(1)) if aether else None, count_of(aether.group(2)) if aether else None, count_of(cells.group()) if cells else None)


def count_of(text):
    """Give the number a `COUNT` match writes, thousands separators dropped."""
    return int(text.replace(",", ""))


def steady_counters(task, read):
    """Say whether this pass read both counters the same as the pass before, which a spend decision needs."""
    sim = sim_state(task)
    last, sim["last_counters"] = sim["last_counters"], read
    return None not in read and read == last


def box_in(task, region, test):
    """Find the first box in a region whose folded text passes a test."""
    return next((box for box in getattr(task, "all_texts", None) or []
                 if test(folded(box.name)) and in_region(box, region, task.width, task.height)), None)


def equals(word):
    """Build a test for folded text equal to a word."""
    return lambda text: text == word


def letters_equal(word):
    """Build a test for folded text whose letters alone equal a word, so a tab's padlock badge does not hide it."""
    return lambda text: re.sub(r"[^a-z]", "", text) == word


def on_sim_hub(task):
    """Say whether the Simulation hub shows: its title, Combat Training and Use save data in their places."""
    return (box_in(task, HUB_TITLE_REGION, equals("simulation")) is not None and box_in(task, HUB_TRAINING_REGION, equals("combattraining")) is not None
            and box_in(task, HUB_SAVE_REGION, equals("usesavedata")) is not None)


def sim_list(task):
    """Read Combat Training's stage list by its title and the four tabs, both on one pass, and its counters as they read.

    Returns:
        A dict with the tab boxes, the stage rows as boxes and the counters, or None.
    """
    if box_in(task, LIST_TITLE_REGION, lambda text: text in ("combattraining", "simulation")) is None:
        return None
    tabs = {word: box_in(task, region, letters_equal(word)) for word, region in LIST_TABS.items()}
    if None in tabs.values():
        return None
    read = counters(task, LIST_AETHER_REGION, LIST_CELLS_REGION)
    rows = [box for box in getattr(task, "all_texts", None) or [] if in_region(box, ROWS_REGION, task.width, task.height)
            and farm_plan.family_of(box.name.strip())[0] is not None]
    return {"tabs": tabs, "rows": rows, "counters": read}


Formation = namedtuple("Formation", "stage stage_box difficulty efficiency cost enter_box aether cap cells")


def formation_header(task):
    """Say whether a formation's header and Difficulty caption read, whether or not the rest does."""
    return box_in(task, FORMATION_HEADER_REGION, equals("主战员配置")) is not None and box_in(task, DIFFICULTY_REGION, equals("difficulty")) is not None


def chaos_formation(task):
    """Say whether the formation showing is Chaos's, which names Chaos Manifestation and The Blue Pot above its Difficulty strip."""
    return box_in(task, CHAOS_FORMATION_REGION, lambda text: text == chaos_entry.MANIFESTATION or cleaned(text) == chaos_entry.BLUE_POT) is not None


def sim_formation(task):
    """Read a stage's formation whole: header, stage name, `Recommended` level, Combat Efficiency, cost, `进入` and both counters.

    Returns:
        A `Formation`, or None unless every part read on this pass.
    """
    if not formation_header(task):
        return None
    stage_box = box_in(task, STAGE_NAME_REGION, lambda text: farm_plan.family_of(text)[0] is not None or text.startswith(("combatant", "partner", "potential")))
    level = box_in(task, RECOMMENDED_REGION, lambda text: farm_plan.difficulty_of_level(text) is not None)
    efficiency = number_in(task, EFFICIENCY_REGION, EFFICIENCY)
    cost = number_in(task, COST_REGION, COST)
    enter_box = box_in(task, ENTER_REGION, equals("进入"))
    aether, cap, cells = counters(task, FORMATION_AETHER_REGION, FORMATION_CELLS_REGION)
    if None in (stage_box, level, efficiency, cost, enter_box, aether, cells):
        return None
    return Formation(stage_box.name.strip(), stage_box, farm_plan.difficulty_of_level(level.name), int(efficiency.group(1)), int(cost.group()),
                     enter_box, aether, cap, cells)


def enter_lit(task):
    """Say whether the formation's `Enter` is drawn in its lit colour: grey when the Aether is short or the Difficulty locked."""
    return colour_share(patch_of(frame_of(task), ENTER_FACE), LIT_LOW, LIT_HIGH) >= LIT_SHARE


def button_white(task, region):
    """Say whether a Combat Efficiency button shows its white face, never the orange of a dialog's button drawn over it."""
    return colour_share(patch_of(frame_of(task), region), WHITE_LOW, WHITE_HIGH) >= WHITE_SHARE


def padlock_right(task):
    """Say whether a padlock reads right of the selected Difficulty, where `DIFF_RIGHT` would land."""
    return box_in(task, PADLOCK_REGION, equals("日")) is not None


def sim_locked_popup(task):
    """Read the Content locked popup: its title and close caption. Returns the caption box, or None."""
    if box_in(task, LOCKED_TITLE_REGION, equals("contentlocked")) is None:
        return None
    return box_in(task, LOCKED_CAPTION_REGION, equals("点击屏幕关闭窗口"))


def sim_higher_dialog(task):
    """Read the higher Difficulty dialog: its title, its line, `取消` and `进入` in their places, or its title and `进入`
    when the fight's marks read too. Returns the `进入` box, or None."""
    if box_in(task, HIGHER_TITLE_REGION, equals("simulation")) is None:
        return None
    enter = box_in(task, HIGHER_ENTER_REGION, equals("进入"))
    if enter is None:
        return None
    if sim_fight(task):
        return enter
    if box_in(task, HIGHER_LINE_REGION, HIGHER_LINE.search) is None or box_in(task, HIGHER_CANCEL_REGION, equals("取消")) is None:
        return None
    return enter


def sim_prep(task):
    """Read Battle Prep: title, `Recommended Lv. N`, the tick line, `取消` and `进入`, or title and `进入` when the
    fight's marks read too.

    Returns:
        `(level or None, enter box, ticked)`, or None.
    """
    if box_in(task, PREP_TITLE_REGION, equals("battleprepconfirmation")) is None:
        return None
    enter = box_in(task, PREP_ENTER_REGION, equals("进入"))
    if enter is None:
        return None
    level = number_in(task, PREP_LEVEL_REGION, PREP_LEVEL)
    ticked = box_in(task, PREP_TICKED_REGION, equals("√")) is not None
    if sim_fight(task):
        return int(level.group(1)) if level is not None else None, enter, ticked
    if box_in(task, PREP_TICK_LINE_REGION, equals("donotshowagaintoday")) is None or level is None or box_in(task, PREP_CANCEL_REGION, equals("取消")) is None:
        return None
    return int(level.group(1)), enter, ticked


def sim_fight(task):
    """Say whether a fight shows: the R, Ctrl and Q keycaps and the party's HP."""
    return all(box_in(task, region, equals(word)) is not None for word, region in KEYCAPS) and number_in(task, PARTY_HP_REGION, HP) is not None


def sim_unhinted_fight(task):
    """Say whether a fight shows with no key hints: party HP, the hand counter at the bottom, and none of the R, Ctrl or Q keycaps."""
    if number_in(task, PARTY_HP_REGION, HP) is None:
        return False
    if any(box_in(task, region, equals(word)) is not None for word, region in KEYCAPS):
        return False
    return any(HAND_COUNTER.search(box.name.replace(" ", "")) and in_region(box, HAND_COUNTER_REGION, task.width, task.height)
               for box in getattr(task, "all_texts", None) or [])


def auto_on(task):
    """Say whether the fight's Auto icon is lit: True for gold, False for white with no gold, None when the frame cannot tell."""
    patch = patch_of(frame_of(task), AUTO_ICON)
    if patch is None:
        return None
    gold = colour_share(patch, AUTO_GOLD_LOW, AUTO_GOLD_HIGH)
    if gold >= AUTO_GOLD_ON:
        return True
    return False if gold <= AUTO_GOLD_OFF and colour_share(patch, AUTO_WHITE_LOW, AUTO_WHITE_HIGH) >= AUTO_WHITE_OFF else None


def sim_result_marks(task):
    """Find a Simulation result's mark box (`Stage N` with `Reward` or a loss line, or both loss lines without `Stage N`), or None."""
    texts = getattr(task, "all_texts", None) or []
    stage = box_in(task, RESULT_STAGE_REGION, RESULT_STAGE.fullmatch)
    if stage is not None:
        if box_in(task, RESULT_REWARD_REGION, equals("reward")) is not None:
            return stage
        if any(word in folded(box.name) for box in texts for word in LOSS_WORDS):
            return stage
    losses = [next((box for box in texts if word in folded(box.name)), None) for word in LOSS_WORDS]
    if all(box is not None for box in losses):
        return losses[0]
    return None


def sim_result(task):
    """Read a Simulation result: a loss by its failure line, else a win by `Reward` and `Stage N`; each with `Retry` and the confirm box.

    The failure line is read first, so a loss screen that keeps the win's marks is never recorded as a win.

    Returns:
        `(won, stage number or None, confirm box)`, or None.
    """
    confirm = box_in(task, RESULT_CONFIRM_REGION, lambda text: text in ("确认", "confirm"))
    if confirm is None or box_in(task, RESULT_RETRY_REGION, equals("retry")) is None:
        return None
    stage = number_in(task, RESULT_STAGE_REGION, RESULT_STAGE)
    if any(word in folded(box.name) for box in getattr(task, "all_texts", None) or [] for word in LOSS_WORDS):
        return False, int(stage.group(1)) if stage else None, confirm
    if box_in(task, RESULT_REWARD_REGION, equals("reward")) is not None and stage is not None:
        return True, int(stage.group(1)), confirm
    return None


def on_sim_screen(task):
    """Say whether a Simulation screen reads by its own marks: a header, a dialog, Battle Prep, a fight, a result or Recharge Aether."""
    return (formation_header(task) or box_in(task, LIST_TITLE_REGION, lambda text: text in ("combattraining", "simulation")) is not None
            or sim_locked_popup(task) is not None or sim_higher_dialog(task) is not None or sim_prep(task) is not None or sim_fight(task)
            or sim_result(task) is not None or recharge_line(task) is not None)


def sim_arrive(task, kind, signature=None):
    """Note that a Simulation screen reads: restart the unknown clock and count afresh the targets that lead to it.

    Returns:
        How long, in seconds, this exact reading has shown.
    """
    recognised(task, keep_white=kind == "fight")
    taps = run_state(task)["taps"]
    for target in SIM_ARRIVALS.get(kind, ()):
        taps[target] = 0
    sim = sim_state(task)
    now = time.monotonic()
    if sim["screen"] != (kind, signature):
        sim["screen"], sim["since"] = (kind, signature), now
        if kind != "formation":
            sim["idle_since"] = None
    return now - sim["since"]


def settled_press_due(task, seconds):
    """Say whether a formation press may go now: its reading has stood `SETTLE` and no press was made on it, or a press on it went unanswered."""
    sim = sim_state(task)
    if seconds < SETTLE:
        return False
    pressed = sim["pressed_at"]
    return pressed is None or pressed < sim["since"] or time.monotonic() - pressed >= NAV_WAIT + SETTLE


def sim_record(task):
    """Give the Simulation record, read once a run."""
    sim = sim_state(task)
    if sim["record"] is None:
        sim["record"] = farm_plan.load_record()
    return sim["record"]


def write_record(task):
    """Write the Simulation record; a failed write is logged and noted, and changes nothing else."""
    try:
        farm_plan.save_record(sim_record(task))
    except Exception as error:
        logger.warning(f"could not write {farm_plan.RECORD_FILE}: {error}")
        sim_state(task)["notes"].append(f"the Simulation record was not written: {error}")


def start_sim(task, aether, cap):
    """Start the step's plan on the first steady Aether read: the goal file, the record, the Aether to spend from."""
    sim = sim_state(task)
    now = datetime.now()
    sim["start"], sim["cap"], sim["opened"] = aether, cap, now
    sim["units"] = invest_goals(task)
    lines = farm_plan.load_goals(invest.GOALS_FILE, now)
    sim["keys"] = farm_plan.material_keys(lines, sim["units"], now) if lines is not None else None
    for words in farm_plan.observe(sim_record(task), sim["keys"] or [], now):
        sim["notes"].append(words)
    short = "no fresh goal file" if sim["keys"] is None else f"{len(sim['keys'])} materials short"
    task.log_info(f"Simulation: Aether {aether}/{cap}, keep {sim_keep(task)}, {short}")


def plan_next(task, aether):
    """Plan the next entry from the Aether read now, or end the step with the reason there is none.

    Returns:
        The `Plan`, or None once the step ended.
    """
    sim = sim_state(task)
    if sim["no_more"]:
        end_sim(task, sim["no_more"])
        return None
    plan = farm_plan.next_entry(sim["keys"], sim_record(task), sim["today"], aether, sim_keep(task), sim["start"], datetime.now(),
                                sim["opened"], sim["units"])
    if isinstance(plan, str):
        end_sim(task, f"skipped, {plan}" if not sim["today"]["entries"] else plan)
        return None
    sim["plan"] = plan
    task.log_info(f"Simulation: next {plan.stage} at Difficulty {plan.difficulty}, Combat Efficiency {plan.efficiency} ({plan.why})")
    return plan


def handle_daily_sim_recharge(task):
    """Close Recharge Aether by its X and stop, on any of its lines, ahead of every Simulation and Daily handler that presses.

    Its `确认` spends Aether Cells, orbs or Crystals, and the Efficiency minus point lies inside it, so the dialog is told
    by any of its five lines, not its title alone. The X is pressed only while the title reads and no box lies under it.
    """
    if not sim_in_play(task):
        return False
    line = recharge_line(task)
    if line is None:
        return False
    recognised(task)
    fight = sim_fight(task)
    title = box_in(task, RECHARGE_TITLE_REGION, equals("rechargeaether"))
    if title is None or boxes_at(task, TARGETS[RECHARGE_CLOSE]) or run_state(task)["taps"][RECHARGE_CLOSE]:
        return sim_stop(task, f"the Simulation step met Recharge Aether ({line.name.strip()!r}) and pressed nothing on it", "the Recharge Aether dialog",
                        fight=fight)
    press(task, RECHARGE_CLOSE)
    return sim_stop(task, "the Simulation step met Recharge Aether. Daily closed it by its X and used nothing. Check the Aether count",
                    "a fight" if fight else "a Simulation formation", fight=fight)


def note_fight(task, entry, now):
    """Record the first frame on which the entry's fight reads, and count game Auto's presses afresh from it."""
    if entry["fight"] is None:
        entry["fight"] = now
        run_state(task)["taps"][AUTO] = 0


def note_sim_auto_lit(task, now):
    """Record a fight's first frame and a gold Auto read on any in-entry frame carrying the fight's marks, before a
    handler claims the frame. An in-entry unhinted fight is also recorded without reading Auto or stopping. Stops at
    once on a fight outside an entry while Simulation is in play, after an entry's result, or at or past `FIGHT_SECONDS`
    (skipped only when a result reads while Simulation is in play and no unlock banner caption reads).

    Returns:
        True when Daily stopped, a 1-tuple `(state,)` when `auto_on` was read on this pass, else None.
    """
    entry = sim_state(task)["entry"]
    if entry is None or entry["entered"] is None:
        if sim_in_play(task) and sim_fight(task):
            return sim_fight_stop(task, "a fight showed outside an entry Daily made")
        return None
    if not sim_fight(task):
        if entry["result"] is None and sim_unhinted_fight(task):
            note_fight(task, entry, now)
        return None
    if entry["result"] is not None:
        return sim_fight_stop(task, "a fight showed after the entry's result")
    note_fight(task, entry, now)
    if now - entry["fight"] >= FIGHT_SECONDS and not (
            sim_result(task) is not None and sim_in_play(task) and not unlock_banner.fading_in(task)):
        return sim_fight_stop(task, f"a Simulation fight ran for {FIGHT_SECONDS // 60} minutes. Check that game Auto is on")
    if entry["lit"]:
        return None
    state = auto_on(task)
    if state is True:
        entry["lit"] = True
    return (state,)


def dialog_after_fight(task, entry, name, place, fight=False):
    """Take a dialog that shows once the entry's fight has shown: the game may be taking the entry, so its `进入` is never
    pressed. It is waited on for `SIM_IDLE_SECONDS` after the entry's latest sign, then Daily stops.

    A dialog breaks any unbroken white Auto hold, and a dialog frame carrying the fight's marks still records a lit Auto
    so later white frames never turn it off.
    """
    entry["white"] = None
    if fight and not entry["lit"]:
        cached = run_state(task).pop("auto_read", None)
        state = cached[0] if cached is not None else auto_on(task)
        entry["lit"] = state is True
    went_on = entry_went_on(entry)
    if time.monotonic() - went_on[0] < SIM_IDLE_SECONDS:
        return True
    return sim_stop(task, f"{name} showed {SIM_IDLE_SECONDS}s or more after {went_on[1]}", place, fight=True)


def handle_daily_sim_higher(task):
    """Answer the higher Difficulty dialog by its `进入`, once for an entry whose `Enter` was pressed and that has no result yet.

    Its tick box is never pressed, and neither is its `进入` once the entry's fight has shown, on an earlier frame or on
    the dialog's own. The dialog may still draw for a moment after the press, so it is waited on for `NAV_WAIT` before
    it counts as stuck.
    """
    if not sim_in_play(task):
        return False
    enter = sim_higher_dialog(task)
    if enter is None:
        return False
    sim_arrive(task, "higher")
    fight = sim_fight(task)
    entry = sim_state(task)["entry"]
    if entry is None or entry["entered"] is None:
        if fight:
            return sim_fight_stop(task, "a fight showed outside an entry Daily made")
        return sim_stop(task, "the higher Difficulty dialog showed outside an entry Daily made", "the higher Difficulty dialog")
    if entry["result"] is not None:
        if fight:
            return sim_fight_stop(task, "a fight showed after the entry's result")
        return sim_stop(task, "the higher Difficulty dialog showed after the entry's result", "the higher Difficulty dialog")
    if entry["taken"] is not None:
        return sim_stop(task, "the higher Difficulty dialog showed after the entry's Aether was taken", "the higher Difficulty dialog", fight=True)
    if fight:
        note_fight(task, entry, time.monotonic())
    if entry["fight"] is not None:
        return dialog_after_fight(task, entry, "the higher Difficulty dialog", "the higher Difficulty dialog", fight=fight)
    if entry["higher"] is not None:
        if time.monotonic() - entry["higher"] < NAV_WAIT:
            return True
        return sim_stop(task, "the higher Difficulty dialog stayed after its Enter was pressed", "the higher Difficulty dialog", fight=True)
    entry["higher"] = time.monotonic()
    return press_sim(task, HIGHER_ENTER, enter)


def handle_daily_sim_locked(task):
    """Close Content locked by its caption: a Chaos run open skips the step, a padlocked Difficulty locks Difficulty 3 on the stage today."""
    if not sim_in_play(task):
        return False
    caption = sim_locked_popup(task)
    if caption is None:
        return False
    sim_arrive(task, "locked")
    sim = sim_state(task)
    if sim["entry"] is not None:
        return sim_stop(task, "Content locked showed during an entry", "the Content locked popup")
    if any("inprogress" in folded(box.name) for box in task.all_texts):
        end_sim(task, "skipped, a Chaos run is open")
    elif sim["plan"] is not None:
        sim["today"]["locked"].add(sim["plan"].stage)
        sim["plan"] = None
    last = sim["pressed"].get(LOCKED_CLOSE)
    if last is not None and time.monotonic() - last < NAV_WAIT:
        return True
    sim["pressed"][LOCKED_CLOSE] = time.monotonic()
    return press_sim(task, LOCKED_CLOSE, caption)


def handle_daily_sim_prep(task):
    """Tick Battle Prep's Do not show again box once a run, then press its `进入` for the entry under way at the planned level.

    Nothing on it is pressed once the entry's fight has shown, on an earlier frame or on Battle Prep's own.
    """
    if not sim_in_play(task):
        return False
    prep = sim_prep(task)
    if prep is None:
        return False
    sim_arrive(task, "prep")
    fight = sim_fight(task)
    sim = sim_state(task)
    entry, (level, enter, ticked) = sim["entry"], prep
    if entry is None or entry["entered"] is None:
        if fight:
            return sim_fight_stop(task, "a fight showed outside an entry Daily made")
        return sim_stop(task, "Battle Prep showed outside an entry Daily made", "Battle Prep Confirmation")
    if entry["result"] is not None:
        if fight:
            return sim_fight_stop(task, "a fight showed after the entry's result")
        return sim_stop(task, "Battle Prep showed after the entry's result", "Battle Prep Confirmation")
    if entry["taken"] is not None:
        return sim_stop(task, "Battle Prep showed after the entry's Aether was taken", "Battle Prep Confirmation", fight=True)
    if fight:
        note_fight(task, entry, time.monotonic())
    if level is not None and level != PLAN_LEVEL[entry["plan"].difficulty]:
        return sim_stop(task, f"Battle Prep recommends Lv. {level}, not the planned Difficulty {entry['plan'].difficulty}", "Battle Prep Confirmation",
                        fight=entry["fight"] is not None)
    if entry["fight"] is not None:
        return dialog_after_fight(task, entry, "Battle Prep", "Battle Prep Confirmation", fight=fight)
    now = time.monotonic()
    last = sim["pressed"].get("prep")
    if last is not None and now - last < NAV_WAIT:
        return True
    sim["pressed"]["prep"] = now
    taps = run_state(task)["taps"]
    if not ticked and taps[PREP_TICK] < TAP_LIMITS[PREP_TICK] and box_state(frame_of(task), TARGETS[PREP_TICK]) == UNTICKED:
        return press_sim(task, PREP_TICK)
    if taps[PREP_ENTER] >= TAP_LIMITS[PREP_ENTER]:
        return sim_stop(task, f"Battle Prep's Enter was pressed {taps[PREP_ENTER]} times and the screen did not move on", "Battle Prep Confirmation", fight=True)
    entry["prep"] = now
    return press_sim(task, PREP_ENTER, enter)


def sim_fight_stop(task, what):
    """Stop Daily on a Simulation fight, saving its frame first."""
    save_unknown_frame(task)
    return sim_stop(task, what, "a fight", fight=True)


def sim_dialog_title(task):
    """Give `(name, place)` when Battle Prep's or Content locked's title, or the higher Difficulty dialog's title with
    `取消` or `进入`, reads in its place, else None."""
    if box_in(task, PREP_TITLE_REGION, equals("battleprepconfirmation")) is not None:
        return "Battle Prep", "Battle Prep Confirmation"
    if box_in(task, LOCKED_TITLE_REGION, equals("contentlocked")) is not None:
        return "Content locked", "the Content locked popup"
    if box_in(task, HIGHER_TITLE_REGION, equals("simulation")) is not None and (
            box_in(task, HIGHER_CANCEL_REGION, equals("取消")) is not None
            or box_in(task, HIGHER_ENTER_REGION, equals("进入")) is not None):
        return "the higher Difficulty dialog", "the higher Difficulty dialog"
    return None


def handle_daily_sim_fight(task):
    """Watch a Simulation fight and stop one that runs too long. Game Auto is pressed only after its icon has read white for
    `AUTO_HOLD` seconds, and never once it has read lit in the fight: a press then would turn it off."""
    if not sim_in_play(task):
        entry = sim_state(task)["entry"]
        if entry is not None and entry["entered"] is not None and sim_fight(task) and sim_dialog_title(task) is None:
            entry["title_since"] = None
        return False
    if not sim_fight(task):
        return False
    sim_arrive(task, "fight")
    sim = sim_state(task)
    entry = sim["entry"]
    if entry is None or entry["entered"] is None:
        return sim_fight_stop(task, "a fight showed outside an entry Daily made")
    if entry["result"] is not None:
        return sim_fight_stop(task, "a fight showed after the entry's result")
    now = time.monotonic()
    note_fight(task, entry, now)
    if now - entry["fight"] >= FIGHT_SECONDS:
        return sim_fight_stop(task, f"a Simulation fight ran for {FIGHT_SECONDS // 60} minutes. Check that game Auto is on")
    cached = run_state(task).pop("auto_read", None)
    state = cached[0] if cached is not None else auto_on(task)
    entry["lit"] = entry["lit"] or state is True
    dialog = sim_dialog_title(task)
    if dialog is not None:
        entry["white"] = None
        if entry["title_since"] is None:
            entry["title_since"] = now
        if now - entry["title_since"] < SIM_IDLE_SECONDS:
            return True
        name, place = dialog
        save_unknown_frame(task)
        return sim_stop(task, f"{name} showed {SIM_IDLE_SECONDS}s or more after {entry_went_on(entry)[1]}", place, fight=True)
    entry["title_since"] = None
    entry["white"] = (now if entry["white"] is None else entry["white"]) if state is False else None
    pressed = sim["pressed"].get(AUTO)
    if (entry["lit"] or entry["white"] is None or now - entry["white"] < AUTO_HOLD or now - entry["fight"] < AUTO_DELAY
            or (pressed is not None and now - pressed < NAV_WAIT)):
        return True
    if run_state(task)["taps"][AUTO] >= TAP_LIMITS[AUTO]:
        return sim_fight_stop(task, "game Auto did not turn on in the Simulation fight")
    sim["pressed"][AUTO] = now
    entry["white"] = None
    return press_sim(task, AUTO)


def handle_daily_sim_unhinted_fight(task):
    """Watch a Simulation fight that shows no key hints: count it as a fight, press nothing, and stop once that lasts `SIM_IDLE_SECONDS`."""
    if not sim_in_play(task) or sim_fight(task) or not sim_unhinted_fight(task) or sim_dialog_title(task) is not None:
        return False
    seconds = sim_arrive(task, "unhinted_fight")
    entry = sim_state(task)["entry"]
    if entry is None or entry["entered"] is None:
        return sim_fight_stop(task, "a fight showed outside an entry Daily made")
    if entry["result"] is not None:
        return sim_fight_stop(task, "a fight showed after the entry's result")
    now = time.monotonic()
    note_fight(task, entry, now)
    entry["title_since"] = None
    if seconds < SIM_IDLE_SECONDS:
        return True
    if battle.fight_controls_locked(task):
        return sim_fight_stop(
            task,
            f"a Simulation fight has had its controls locked by the game for {SIM_IDLE_SECONDS}s (Fast Forward crossed out, no key hints). "
            "The game does this while one of its tutorials is unfinished or after an in-game download. Close the game and start it again, "
            "and finish any tutorial the game shows by its own steps before the next fight",
        )
    return sim_fight_stop(
        task,
        f"a Simulation fight has shown no key hints (R, Ctrl, Q) for {SIM_IDLE_SECONDS}s while Fast Forward works. "
        "Turn on Show Keybinds in the game's Keybinds settings",
    )


def check_spend(task, read):
    """Check the counters after a fight against the entry's cost: stop on a loss or a Cells change, end on a gain.

    Args:
        task: The Daily task.
        read: `(aether, cap, cells)` read the same on two passes.

    Returns:
        True once Daily stopped, else False with the check passed.
    """
    sim = sim_state(task)
    check, sim["check"] = sim["check"], None
    aether, _, cells = read
    if cells != check["cells"] or aether < check["aether"] - check["cost"]:
        return sim_stop(task, f"Aether or Aether Cells changed by more than the Simulation's cost (Aether {check['aether']} to {aether}, "
                              f"Cells {check['cells']} to {cells})", "a Simulation result or formation")
    regained = 1 + (time.monotonic() - check["at"]) / REGEN_SECONDS
    if aether > check["aether"] - check["cost"] + regained:
        sim["no_more"] = f"Aether rose by {aether - (check['aether'] - check['cost'])} during a Simulation fight; no more entries today"
    sim["aether_now"] = aether
    return False


def check_due(task, read, steady):
    """Run the after-fight check on a pass with both counters steady, or stop when they have not read for `SIM_IDLE_SECONDS`.

    Args:
        task: The Daily task.
        read: `(aether, cap, cells)` read on this pass.
        steady: Whether the pass before read the same.

    Returns:
        True when Daily stopped, False when the check passed, None while it still waits.
    """
    sim = sim_state(task)
    check = sim["check"]
    if check is None:
        return False
    if steady:
        return check_spend(task, read)
    now = time.monotonic()
    if check["since"] is None:
        check["since"] = now
        return None
    if now - check["since"] >= SIM_IDLE_SECONDS:
        return sim_stop(task, "the Aether and Aether Cells counts did not read after a Simulation fight", "a Simulation result or formation")
    return None


def note_sim_result(task, entry, won, now, since):
    """Record a Simulation entry's outcome and arm its after-fight Aether and Aether Cells check."""
    sim = sim_state(task)
    entry["result"] = now
    record_outcome(task, entry["plan"], won)
    sim["check"] = {"aether": entry["aether"], "cost": entry["cost"], "cells": entry["cells"], "at": entry["entered"], "since": since}
    sim["last_counters"] = None


def handle_daily_sim_result(task):
    """Note a Simulation result's outcome, check its Stage against the plan, and press its `确认` once.

    A second press goes only after `RESULT_RETRY` seconds on a result still read whole on two settled passes, since the
    formation's `Enter` lies under the same point once the formation draws. If the Simulation setting was switched off
    mid-entry, a readable result still records its outcome without pressing anything or claiming the frame, while a win
    at another Stage than the plan stops at once with nothing pressed.
    """
    if not sim_in_play(task):
        entry = sim_state(task)["entry"]
        if entry is None or entry["entered"] is None or entry["result"] is not None:
            return False
        result = sim_result(task)
        if result is None:
            return False
        won, stage, _ = result
        plan = entry["plan"]
        if won and stage != plan.difficulty:
            return sim_stop(task, f"the Simulation result shows Stage {stage}, not the Difficulty {plan.difficulty} Daily chose", "a Simulation result")
        note_sim_result(task, entry, won, time.monotonic(), None)
        return False
    result = sim_result(task)
    if result is None:
        return False
    seconds = sim_arrive(task, "result", result[:2])
    sim = sim_state(task)
    entry, (won, stage, confirm) = sim["entry"], result
    if entry is None or entry["entered"] is None:
        return sim_stop(task, "a Simulation result showed outside an entry Daily made", "a Simulation result")
    now = time.monotonic()
    plan = entry["plan"]
    if entry["result"] is None:
        if won and stage != plan.difficulty:
            return sim_stop(task, f"the Simulation result shows Stage {stage}, not the Difficulty {plan.difficulty} Daily chose", "a Simulation result")
        note_sim_result(task, entry, won, now, now)
    read = counters(task, FORMATION_AETHER_REGION, FORMATION_CELLS_REGION)
    if check_due(task, read, steady_counters(task, read)) is True:
        return True
    if entry["confirmed"] is None:
        entry["confirmed"] = now
        return press_sim(task, RESULT_CONFIRM, confirm)
    if now - entry["confirmed"] < RESULT_RETRY or seconds < SETTLE:
        return True
    if run_state(task)["taps"][RESULT_CONFIRM] >= TAP_LIMITS[RESULT_CONFIRM]:
        # An after-fight check still waiting stops by its own words once its counters stay unread.
        if sim["check"] is not None:
            return True
        return sim_stop(task, f"the Simulation result stayed after its Confirm was pressed {TAP_LIMITS[RESULT_CONFIRM]} times", "a Simulation result")
    entry["confirmed"] = now
    return press_sim(task, RESULT_CONFIRM, confirm)


def record_outcome(task, plan, won):
    """Write a result into the record and today's plan: a loss at Difficulty 3 sends the stage to 2, one at 2 ends the step after it."""
    sim = sim_state(task)
    farm_plan.note_outcome(sim_record(task), plan.stage, plan.difficulty, won, datetime.now())
    write_record(task)
    sim["today"]["entries"][-1]["won"] = won
    if won:
        return
    if plan.difficulty == farm_plan.HARD:
        sim["today"]["locked"].add(plan.stage)
        sim["notes"].append(f"lost at Difficulty 3 on {plan.stage}, went on at Difficulty 2")
    else:
        sim["no_more"] = f"lost at Difficulty {plan.difficulty} on {plan.stage}; stopped farming for today"


def formation_signature(form):
    """Give what a formation's reading is compared by from pass to pass."""
    return form.stage, form.difficulty, form.efficiency, form.cost, form.aether, form.cells


def handle_daily_sim_formation(task):
    """Set the planned Difficulty and Combat Efficiency on the planned stage's formation and press `Enter` behind its reads.

    The after-fight check runs first, and until it passes nothing is pressed. A formation of another stage, or one the
    step is done with, is left by its back arrow. `Enter` needs, on one pass: the planned stage, the planned Difficulty
    by its `Recommended` level, a cost of exactly 20 x Combat Efficiency, Aether for it above the keep and within what the
    step started with, a lit face, both counters steady, fewer than `MAX_ENTRIES` entries and time for a whole fight.
    A formation that does not read whole gets nothing during an entry and stops Daily once that lasts `SIM_IDLE_SECONDS`,
    since its back arrow would leave an entry, or a spend not yet checked, behind.
    """
    if not sim_in_play(task) or not formation_header(task) or chaos_formation(task):
        return False
    form = sim_formation(task)
    sim = sim_state(task)
    if form is None:
        seconds = sim_arrive(task, "formation", None)
        if sim["entry"] is None and sim["check"] is None:
            return idle_formation(task, None)
        read = counters(task, FORMATION_AETHER_REGION, FORMATION_CELLS_REGION)
        if check_due(task, read, steady_counters(task, read)) is True or seconds < SIM_IDLE_SECONDS:
            return True
        return sim_stop(task, f"the formation did not read whole for {SIM_IDLE_SECONDS}s during a Simulation entry", "a Simulation formation",
                        fight=sim["entry"] is not None and sim["entry"]["result"] is None)
    seconds = sim_arrive(task, "formation", formation_signature(form))
    sim["dragged"] = False
    read = (form.aether, form.cap, form.cells)
    entry = sim["entry"]
    if entry is not None and entry["confirmed"] is None:
        return enter_retry(task, entry, form, seconds)
    steady = steady_counters(task, read)
    waited = check_due(task, read, steady)
    if waited is True:
        return True
    if entry is not None:
        # After a result's Confirm nothing is pressed until a formation has read the same on two settled passes.
        if not steady or seconds < SETTLE:
            return True
        sim["entry"] = None
    if waited is None:
        return True
    if sim["ended"] is not None or run_state(task)["steps"][SIM] == SKIPPED or sim["start"] is None:
        return press_sim_once(task, FORMATION_BACK)
    if form.cap != sim["cap"]:
        return sim_stop(task, f"the Aether counter reads {form.aether}/{form.cap}, not out of the {sim['cap']} read at the step start", "a Simulation formation")
    plan = sim["plan"] or (plan_next(task, form.aether) if steady else None)
    if plan is None:
        return press_sim_once(task, FORMATION_BACK) if sim["ended"] is not None else True
    if not farm_plan.same_stage(form.stage, plan.stage):
        sim["plan"] = None
        return press_sim_once(task, FORMATION_BACK)
    if not settled_press_due(task, seconds):
        return idle_formation(task, plan)
    if form.difficulty < plan.difficulty:
        if padlock_right(task):
            if plan.difficulty == farm_plan.HARD and form.difficulty == farm_plan.NORMAL:
                sim["today"]["locked"].add(plan.stage)
                sim["plan"] = None
                return True
            return idle_formation(task, plan)
        return press_sim(task, DIFF_RIGHT)
    if form.difficulty > plan.difficulty:
        return press_sim(task, DIFF_LEFT)
    if form.efficiency != plan.efficiency:
        target, face = (EFF_MINUS, MINUS_FACE) if form.efficiency > plan.efficiency else (EFF_PLUS, PLUS_FACE)
        if not button_white(task, face):
            return idle_formation(task, plan)
        if run_state(task)["taps"][target] >= TAP_LIMITS[target]:
            return sim_stop(task, f"Combat Efficiency did not reach {plan.efficiency}", "a Simulation formation")
        return press_sim(task, target)
    return press_enter(task, form, plan, steady)


def idle_formation(task, plan):
    """Take a formation on which no rule allows a press, and end the step by its back arrow once that has lasted `SIM_IDLE_SECONDS`."""
    sim = sim_state(task)
    now = time.monotonic()
    if sim["idle_since"] is None:
        sim["idle_since"] = now
    if now - sim["idle_since"] < SIM_IDLE_SECONDS:
        return True
    end_sim(task, f"could not set Difficulty {plan.difficulty} on {plan.stage}" if plan is not None else "the formation did not read whole")
    return press_sim_once(task, FORMATION_BACK)


def press_enter(task, form, plan, steady):
    """Press the formation's `Enter` for the plan, only behind every read it needs, or end the step where one rules it out for good."""
    sim = sim_state(task)
    today = sim["today"]
    if len(today["entries"]) >= farm_plan.MAX_ENTRIES:
        end_sim(task, f"{farm_plan.MAX_ENTRIES} entries made")
        return press_sim_once(task, FORMATION_BACK)
    if time.monotonic() - sim_clock(task) >= ENTER_CUTOFF:
        end_sim(task, f"stopped after {len(today['entries'])} entries, time ran out")
        return press_sim_once(task, FORMATION_BACK)
    cost = plan.efficiency * farm_plan.RUN_COST
    spent = sum(entry["efficiency"] * farm_plan.RUN_COST for entry in today["entries"])
    if not steady or form.cost != cost or form.aether < cost + sim_keep(task) or spent + cost > sim["start"] - sim_keep(task) or not enter_lit(task):
        return idle_formation(task, plan)
    now = datetime.now()
    farm_plan.note_entered(sim_record(task), plan, plan.key, now)
    write_record(task)
    today["entries"].append({"key": plan.key.id if plan.key else None, "stage": plan.stage, "difficulty": plan.difficulty,
                             "efficiency": plan.efficiency, "unknown": plan.unknown, "won": None})
    sim["entry"] = {"plan": plan, "entered": time.monotonic(), "aether": form.aether, "cells": form.cells, "cost": cost, "signature": formation_signature(form),
                    "retried": False, "taken": None, "higher": None, "prep": None, "fight": None, "white": None, "title_since": None,
                    "lit": False, "result": None, "confirmed": None}
    taps = run_state(task)["taps"]
    for target in (SIM_ENTER, HIGHER_ENTER, PREP_ENTER, EFF_MINUS, EFF_PLUS, RESULT_CONFIRM, DIFF_RIGHT, DIFF_LEFT):
        taps[target] = 0
    sim["plan"] = None
    task.log_info(f"Simulation: entering {plan.stage} at Difficulty {plan.difficulty}, Combat Efficiency {plan.efficiency}, Aether {form.aether}")
    return press_sim(task, SIM_ENTER, form.enter_box)


def entry_taken(entry, form):
    """Say whether an entry's formation reads as its fight having taken the cost: all as at `Enter` but the Aether, down by
    the cost, or by the cost less the one point that may have regenerated since, as `check_spend` allows."""
    stage, difficulty, efficiency, cost, aether, cells = entry["signature"]
    return (form.stage, form.difficulty, form.efficiency, form.cost, form.cells) == (stage, difficulty, efficiency, cost, cells) and (
        form.aether - (aether - entry["cost"]) in (0, 1))


def entry_unchanged(entry, form):
    """Say whether an entry's formation still reads as at `Enter`, allowing at most one regenerated Aether point."""
    stage, difficulty, efficiency, cost, aether, cells = entry["signature"]
    return (form.stage, form.difficulty, form.efficiency, form.cost, form.cells) == (stage, difficulty, efficiency, cost, cells) and (
        form.aether - aether in (0, 1))


def entry_went_on(entry):
    """Give the latest sign that an entry went on past its formation, as (time, words), or None."""
    signs = [(entry[key], words) for key, words in (("higher", "the higher Difficulty dialog's Enter was pressed"),
                                                     ("prep", "Battle Prep's Enter was pressed"), ("fight", "the fight showed"))
             if entry[key] is not None]
    return max(signs) if signs else None


def enter_retry(task, entry, form, seconds):
    """While an entry's formation still shows, press `Enter` once more only after it read unchanged for `ENTER_RETRY` seconds.

    The formation stays on screen for a moment while the fight loads, its Aether already down by the cost. That reading
    counts as the entry taken: from then on nothing is pressed on the formation, and any other reading stops Daily.
    Once a dialog's `Enter` was pressed or the fight showed, the game may be taking the entry, so `Enter` is never pressed
    again: an unchanged formation is waited on for `SIM_IDLE_SECONDS`, then Daily stops. The retry needs the reads the
    first `Enter` did: the cap read at the step start, counters the same as the pass before and `Enter` lit; without
    the last two it waits up to `SIM_IDLE_SECONDS` more, then Daily stops.
    """
    now = time.monotonic()
    steady = steady_counters(task, (form.aether, form.cap, form.cells))
    if entry["result"] is None and entry_taken(entry, form):
        if entry["taken"] is None:
            entry["taken"] = now
            task.log_info(f"Simulation: the fight took {entry['cost']} Aether, waiting for it to start")
        if now - entry["taken"] < SIM_IDLE_SECONDS:
            return True
        return sim_stop(task, f"the Simulation took its Aether but the formation still showed {SIM_IDLE_SECONDS}s or more later",
                        "a Simulation formation", fight=True)
    if entry["result"] is not None or entry["taken"] is not None or not entry_unchanged(entry, form):
        return sim_stop(task, "the formation changed after Enter was pressed", "a Simulation formation", fight=True)
    went_on = entry_went_on(entry)
    if went_on is not None:
        if now - went_on[0] < SIM_IDLE_SECONDS:
            return True
        return sim_stop(task, f"the formation showed unchanged {SIM_IDLE_SECONDS}s or more after {went_on[1]}", "a Simulation formation", fight=True)
    if now - entry["entered"] < ENTER_RETRY or seconds < ENTER_RETRY:
        return True
    if entry["retried"]:
        return sim_stop(task, "Enter did not start the Simulation fight", "a Simulation formation")
    sim = sim_state(task)
    if form.cap != sim["cap"]:
        return sim_stop(task, f"the Aether counter reads {form.aether}/{form.cap}, not out of the {sim['cap']} read at the step start", "a Simulation formation")
    if not steady or not enter_lit(task):
        if now - entry["entered"] < ENTER_RETRY + SIM_IDLE_SECONDS:
            return True
        return sim_stop(task, "Enter did not start the Simulation fight", "a Simulation formation")
    entry["retried"] = True
    entry["entered"] = time.monotonic()
    return press_sim(task, SIM_ENTER, form.enter_box)


def handle_daily_sim_list(task):
    """Open the planned stage from Combat Training's list: its tab, then its row, dragging the list once a visit when the row is further down."""
    if not sim_in_play(task):
        return False
    listed = sim_list(task)
    if listed is None:
        return False
    names = tuple(box.name.strip() for box in listed["rows"])
    sim = sim_state(task)
    if sim["screen"] is None or sim["screen"][0] != "list":
        sim["unsteady_since"] = None
    seconds = sim_arrive(task, "list", names)
    if sim["entry"] is not None:
        return sim_stop(task, "the stage list showed during an entry", "Combat Training's stage list")
    if sim["ended"] is not None or run_state(task)["steps"][SIM] == SKIPPED:
        return press_sim_once(task, LIST_BACK)
    read = listed["counters"]
    steady = steady_counters(task, read)
    if steady:
        sim["unsteady_since"] = None
    if sim["start"] is None:
        if not steady:
            return unsteady_list(task)
        start_sim(task, read[0], read[1])
    elif read[0] is None:
        # Nothing on the list moves while the Aether is unread, as no row's budget can be weighed.
        return unsteady_list(task)
    elif read[1] != sim["cap"]:
        return sim_stop(task, f"the Aether counter reads {read[0]}/{read[1]}, not out of the {sim['cap']} read at the step start", "Combat Training's stage list")
    plan = sim["plan"] or (plan_next(task, read[0]) if steady else None)
    if plan is None:
        if sim["ended"] is not None:
            return press_sim_once(task, LIST_BACK)
        return True if steady else unsteady_list(task)
    row = next((box for box in listed["rows"] if farm_plan.same_stage(box.name, plan.stage)), None)
    pressed = sim["pressed_at"]
    if seconds < SETTLE or (pressed is not None and time.monotonic() - pressed < NAV_WAIT):
        return True
    if row is not None:
        spent = sum(entry["efficiency"] * farm_plan.RUN_COST for entry in sim["today"]["entries"])
        if farm_plan.budget(read[0], sim_keep(task), sim["start"], spent) < farm_plan.RUN_COST:
            end_sim(task, f"skipped, Aether {read[0]} is under one run ({farm_plan.RUN_COST})")
            return press_sim_once(task, LIST_BACK)
        return press_sim_once(task, SIM_STAGE, row)
    family, tab = farm_plan.family_of(plan.stage)
    if not any(farm_plan.family_of(box.name.strip())[0] == family for box in listed["rows"]):
        return press_sim_once(task, SIM_TABS[tab], listed["tabs"][tab.casefold()])
    if not sim["dragged"]:
        sim["dragged"] = True
        task.log_info(f"Simulation: dragging the list for {plan.stage}")
        task.swipe_relative(*LIST_DRAG_FROM, *LIST_DRAG_TO, duration=DRAG_DURATION)
        sim["pressed_at"] = time.monotonic()
        return True
    sim["today"]["missing"].add(plan.stage)
    sim["notes"].append(f"{plan.stage} not found in the list")
    sim["plan"] = None
    return True


def unsteady_list(task):
    """Wait on the stage list while its counters do not read steady, pressing nothing, and end the step once that has
    lasted `SIM_IDLE_SECONDS` since the list showed or last read steady; its back arrow then leaves on a later pass.

    Returns:
        True, which claims the frame.
    """
    sim = sim_state(task)
    now = time.monotonic()
    if sim["unsteady_since"] is None:
        sim["unsteady_since"] = now
    elif now - sim["unsteady_since"] >= SIM_IDLE_SECONDS:
        reason = f"the Aether and Aether Cells counts did not read steady for {SIM_IDLE_SECONDS}s"
        end_sim(task, reason if sim["today"]["entries"] else f"skipped, {reason}")
    return True


def handle_daily_sim_hub(task):
    """Open Combat Training from the Simulation hub, or leave the hub once the step is done."""
    if not sim_in_play(task) or not on_sim_hub(task):
        return False
    sim_arrive(task, "hub")
    sim = sim_state(task)
    if sim["entry"] is not None:
        return sim_stop(task, "the Simulation hub showed during an entry", "the Simulation hub")
    sim["dragged"] = False
    if sim["ended"] is not None or run_state(task)["steps"][SIM] == SKIPPED:
        return press_sim_once(task, HUB_BACK)
    last = sim["pressed"].get(COMBAT_TRAINING)
    if last is not None and time.monotonic() - last < NAV_WAIT:
        return True
    sim["pressed"][COMBAT_TRAINING] = time.monotonic()
    return press_sim(task, COMBAT_TRAINING, box_in(task, HUB_TRAINING_REGION, equals("combattraining")))


def handle_daily_sim_in_entry(task):
    """Take every frame no Simulation reader knows while an entry is under way, pressing nothing, and stop once that lasts `UNKNOWN_SECONDS`.

    Loading frames and the victory scene read nothing, and the banner's and faded Lobby's checks below would press on them.
    """
    if not entry_under_way(task):
        return False
    state = run_state(task)
    state["sim"]["entry"]["white"] = None
    now = time.monotonic()
    if state["unknown_since"] is None:
        state["unknown_since"] = now
    if now - state["unknown_since"] < UNKNOWN_SECONDS:
        return True
    save_unknown_frame(task)
    return sim_stop(task, f"Daily did not know the screen for {UNKNOWN_SECONDS}s during a Simulation entry", "a screen Daily does not know", fight=True)


def sim_clock(task):
    """Give when the Simulation step's clock started."""
    started = sim_state(task)["started"]
    return started if started is not None else time.monotonic()


def sim_summary(task):
    """Say in a few words what the Simulation step did, for the finish line, or None when it left no trace."""
    sim = sim_state(task)
    entries = sim["today"]["entries"]
    if not sim_on(task) or (sim["start"] is None and sim["ended"] is None):
        return None
    words = "Simulation: " + (sim["ended"] or "") if not entries else ""
    if entries:
        spent = sum(entry["efficiency"] * farm_plan.RUN_COST for entry in entries)
        groups = []
        for entry in entries:
            label = f"{entry['stage']} at Difficulty {entry['difficulty']}"
            if groups and groups[-1][0] == label:
                groups[-1][1].append(entry["efficiency"])
            else:
                groups.append((label, [entry["efficiency"]]))
        shown = "; ".join(f"{label} {', '.join(f'x{efficiency}' for efficiency in efficiencies)}" for label, efficiencies in groups)
        words = f"Simulation: {spent} Aether in {len(entries)} {'entry' if len(entries) == 1 else 'entries'}, {shown}"
        if sim["aether_now"] is not None:
            words += f"; Aether {sim['start']} to {sim['aether_now']}"
        if sim["ended"]:
            words += f"; {sim['ended']}"
    if sim["keys"] is None and sim["start"] is not None:
        words += " (no fresh goal file)"
    notes = sorted(sim["today"]["notes"]) + sim["notes"]
    return words + (f" ({'; '.join(notes)})" if notes else "")


def chore_active(task, name):
    """Say whether the named chore is the one under way."""
    step = pending_step(task)
    return step is not None and step.name == name


def chore_in_play(task, name):
    """Say whether the policy or Exploration chore's screens are Daily's to handle: under way, or ended and the Lobby not read since."""
    state = run_state(task)
    return chore_active(task, name) or (state["steps"][name] != PENDING and not state[name]["home"])


def chore_arrive(task, name, screen, entries=()):
    """Note that one of the chore's screens shows: restart the unknown-screen clock and count afresh the targets that lead to it.

    Args:
        task: The Daily task.
        name: `POLICIES` or `EXPLORATION`.
        screen: What shows, for how long it has shown.
        entries: The targets that lead to this screen.

    Returns:
        How long, in seconds, this screen has shown.
    """
    recognised(task)
    state = run_state(task)
    for target in entries:
        state["taps"][target] = 0
    chore = state[name]
    now = time.monotonic()
    if chore["screen"] != screen:
        chore["screen"], chore["since"] = screen, now
    return now - chore["since"]


def handle_daily_resume_prompt(task):
    """Take the prompt to enter a Chaos run still open, pressing nothing on it, and stop once it has shown `RESUME_WAIT` seconds.

    Ahead of every handler that presses: the prompt's Escape abandons the run, and the Esc of a skip might do the same.
    """
    state = run_state(task)
    if not chaos_entry.resume_prompt(task):
        state["resume_seen"] = None
        return False
    recognised(task)
    now = time.monotonic()
    if state["resume_seen"] is None:
        state["resume_seen"] = now
    if now - state["resume_seen"] < RESUME_WAIT:
        return True
    return stop(task, "Stopped: a Chaos run is still open, and Daily left the prompt to enter it untouched. Finish or leave the run in Chaos, "
                      "then press Start again.")


def end_exploration(task, result):
    """Count the Exploration claim as done, with what it came to for the finish line."""
    run_state(task)["exploration"]["result"] = result
    finish_step(task, EXPLORATION)


def record_ready(task):
    """Say whether the Exploration Record's first card shows its purple claim icon."""
    return colour_share(patch_of(frame_of(task), RECORD_ICON), PURPLE_LOW, PURPLE_HIGH) >= RECORD_READY_SHARE


def handle_daily_exploration_record(task):
    """Claim the Exploration Record's ready rewards while its first card shows the claim icon, then close it on its X.

    The claim opens Items Obtained, which `handle_daily_items_obtained` closes and counts. A claim after which the card
    still reads ready without Items Obtained counts as a miss; two misses, or a card still ready after two claims, end
    the chore. Off the chore the panel is only closed.
    """
    if showing(task, RECORD_TITLE) is None or showing(task, RECORD_FIRST) is None or not chore_in_play(task, EXPLORATION):
        return False
    shown_for = chore_arrive(task, EXPLORATION, "record", (REWARD_INFO, ITEMS_CLOSE))
    if not chore_active(task, EXPLORATION):
        return press_settled(task, RECORD_CLOSE)
    exploration = run_state(task)["exploration"]
    now = time.monotonic()
    pressed = exploration["claim_pressed"]
    if pressed is not None:
        if now - pressed < CLAIM_WAIT:
            return True
        exploration["claim_pressed"] = None
        if record_ready(task):
            exploration["misses"] += 1
            task.log_info("the Exploration claim opened nothing")
            if exploration["misses"] >= 2:
                end_exploration(task, "two Exploration claims opened nothing")
                return press_settled(task, RECORD_CLOSE)
        else:
            exploration["claims"] += 1
    if shown_for < SETTLE:
        return True
    if record_ready(task):
        if run_state(task)["taps"][RECORD_CLAIM] >= TAP_LIMITS[RECORD_CLAIM]:
            end_exploration(task, "an Exploration reward still reads ready after two claims")
            return press_settled(task, RECORD_CLOSE)
        exploration["claim_pressed"] = now
        return press(task, RECORD_CLAIM)
    end_exploration(task, "claimed")
    return press_settled(task, RECORD_CLOSE)


def leaving_chaos(task):
    """Say whether Daily was started on a Chaos screen and is on its way out: no Lobby read and no chore entered yet."""
    state = run_state(task)
    return state["lobby_seen"] is None and state["entered"] is None


def dialog_button(text):
    """Say whether a box reads a dialog's button, alone or with something attached such as a key hint or a merged neighbour."""
    word = cleaned(text)
    return word == "ok" or any(button in word for button in LEAVE_REFUSED) or LEAVE_REFUSED_WORDS.search(text) is not None


def leave_chaos(task, target):
    """Press a Chaos screen's back arrow on the way to the Lobby, unless a dialog or a word no press may touch reads, or the arrow is not lit.

    Declining notes nothing, so a screen that keeps declining meets the unknown-screen stop.

    Args:
        task: The Daily task.
        target: The screen's back arrow, a key of `TARGETS`.

    Returns:
        True when the frame is claimed, False when declined.
    """
    for box in getattr(task, "all_texts", None) or []:
        if not lobby_rescue(task, box) and (refused(box.name) or dialog_button(box.name)):
            return False
    if not back_arrow_lit(task):
        return False
    recognised(task)
    return press_settled(task, target)


def handle_daily_blue_pot(task):
    """Open the Exploration Record on The Blue Pot's Reward Info, or leave the detail by its back arrow once the chore is done or on the way out of Chaos.

    The detail's Enter starts a Chaos run and is never pressed. Reward Info is pressed twice at most; still on the detail
    after that, the chore ends.
    """
    if (box_in(task, chaos_entry.MAP_TITLE_REGION, lambda text: text == chaos_entry.MANIFESTATION) is None
            or text_in_region(task, *chaos_entry.MAP_INTRODUCTION) is not None
            or box_in(task, DETAIL_PLANET_REGION, lambda text: cleaned(text) == chaos_entry.BLUE_POT) is None):
        return False
    if not chore_in_play(task, EXPLORATION):
        return leaving_chaos(task) and showing(task, DETAIL_ENTER) is not None and leave_chaos(task, DETAIL_BACK)
    if not chore_active(task, EXPLORATION):
        chore_arrive(task, EXPLORATION, "detail", (PLANET,))
        return press_settled(task, DETAIL_BACK)
    info = showing(task, REWARD_INFO_CAPTION)
    if info is None:
        return False
    chore_arrive(task, EXPLORATION, "detail", (PLANET,))
    if run_state(task)["taps"][REWARD_INFO] >= TAP_LIMITS[REWARD_INFO]:
        end_exploration(task, "Reward Info did not open the Exploration Record")
        return press_settled(task, DETAIL_BACK)
    return press_settled(task, REWARD_INFO, info)


def handle_daily_chaos_map(task):
    """Open The Blue Pot from the Chaos Manifestation map, or leave the map by its back arrow once the chore is done or on the way out of Chaos.

    A map that has not shown The Blue Pot for `PLANET_WAIT` seconds ends the chore. No other planet, Content Introduction
    or the Loot card counter is ever pressed.
    """
    if (box_in(task, chaos_entry.MAP_TITLE_REGION, lambda text: text == chaos_entry.MANIFESTATION) is None
            or text_in_region(task, *chaos_entry.MAP_INTRODUCTION) is None):
        return False
    if not chore_in_play(task, EXPLORATION):
        return leaving_chaos(task) and leave_chaos(task, MAP_BACK)
    chore_arrive(task, EXPLORATION, "map", (CHAOS_CARD,))
    exploration = run_state(task)["exploration"]
    if not chore_active(task, EXPLORATION):
        return press_settled(task, MAP_BACK)
    planet = box_in(task, chaos_entry.PLANET_REGION, lambda text: cleaned(text) == chaos_entry.BLUE_POT)
    if planet is not None:
        exploration["no_planet"] = None
        return press_settled(task, PLANET, planet)
    now = time.monotonic()
    if exploration["no_planet"] is None:
        exploration["no_planet"] = now
    if now - exploration["no_planet"] < PLANET_WAIT:
        return True
    end_exploration(task, "The Blue Pot did not show on the Chaos Manifestation map")
    return press_settled(task, MAP_BACK)


def handle_daily_chaos_hub(task):
    """Open Chaos Manifestation from the Chaos hub, or leave the hub by its back arrow once the chore is done or on the way out of Chaos.

    The Zero System card is never pressed.
    """
    if box_in(task, chaos_entry.HUB_TITLE_REGION, chaos_entry.reads_chaos) is None:
        return False
    card = box_in(task, chaos_entry.HUB_CARD_REGION, lambda text: text == chaos_entry.MANIFESTATION)
    if card is None:
        return False
    if not chore_in_play(task, EXPLORATION):
        return leaving_chaos(task) and leave_chaos(task, CHAOS_BACK)
    chore_arrive(task, EXPLORATION, "hub", (CHAOS_ENTRY,))
    if not chore_active(task, EXPLORATION):
        return press_settled(task, CHAOS_BACK)
    return press_settled(task, CHAOS_CARD, card)


def chaos_manifestation_formation(task):
    """Say whether the formation showing is the one Chaos stops on: its header, Chaos Manifestation itself and the save limit line.

    Not The Blue Pot alone, which a Story stage's formation also names just below where this one does.
    """
    return (formation_header(task) and box_in(task, CHAOS_FORMATION_REGION, equals(chaos_entry.MANIFESTATION)) is not None
            and text_in_region(task, SAVE_LIMIT, SAVE_LIMIT_REGION) is not None)


def handle_daily_chaos_formation(task):
    """Leave Chaos Manifestation's formation by its back arrow on the way out of Chaos. Its Enter, which starts a run, is never pressed."""
    if not leaving_chaos(task) or not chaos_manifestation_formation(task):
        return False
    return leave_chaos(task, CHAOS_FORMATION_BACK)


def open_exploration(task):
    """Press the Lobby's Chaos for the Exploration claim, or end the chore on a Lobby that shows no Chaos caption.

    Returns:
        What the press returned, or None once the chore is done.
    """
    caption = box_in(task, chaos_entry.LOBBY_CHAOS_REGION, chaos_entry.reads_chaos)
    if caption is not None:
        run_state(task)["entered"] = EXPLORATION
        return press(task, CHAOS_ENTRY, caption)
    task.log_info("the Lobby shows no Chaos caption, so the Exploration rewards are skipped")
    end_exploration(task, None)
    return None


def exploration_summary(state):
    """Say in a few words what the Exploration claim came to, or None when it never opened the panel or was skipped on an unknown screen."""
    exploration = state["exploration"]
    if state["steps"][EXPLORATION] != DONE or exploration["result"] is None:
        return None
    if exploration["result"] == "claimed":
        return "Exploration rewards claimed" if exploration["claims"] else "no Exploration reward ready"
    return f"Exploration rewards: {exploration['result']}"


Option = namedtuple("Option", "points notes reductions increase")


def option_of(items):
    """Score one document option from its items, each the folded text of an item and the boxes OCR split off it.

    Args:
        items: The items' texts, top to bottom.

    Returns:
        An `Option`, or None when an item did not read whole: an amount missing or one too many, a known reward read only
        in part, or Policy Points listed twice. Rewards Daily does not know count nothing.
    """
    points = notes = reductions = increase = 0
    listed_points = False
    for item in items:
        amounts = len(INDEX_AMOUNT.findall(item))
        if amounts > (0 if item.startswith("obtain") else 1):
            return None
        if item.startswith("obtainpolicypoint"):
            found = POLICY_POINTS.match(item)
            if found is None or listed_points:
                return None
            listed_points = True
            points += int(found.group(1))
        elif item.startswith("obtainresearch"):
            found = RESEARCH_NOTES.match(item)
            if found is None:
                return None
            notes += int(found.group(1))
        elif item.startswith("obtain"):
            if any(word in item for word in REWARD_WORDS):
                return None
        elif item.startswith("increase"):
            found = INCREASE.match(item)
            if found is None:
                return None
            increase += int(found.group(1))
        elif item.startswith("reduce"):
            if REDUCE.match(item) is None:
                return None
            reductions += 1
    return Option(points, notes, reductions, increase)


def document_options(task):
    """Read both options of the document showing.

    In each column an item starts at a box reading `Obtain`, `Increase` or `Reduce` after any leading marks, and takes in
    each box below it no more than `ITEM_GAP` further down, since OCR splits an item from its amount. Boxes above the
    first item, the option's name and duration, count for nothing. A column with an item line it could not place reads
    as not whole, so a misread line never quietly drops out of the choice.

    Returns:
        A dict of `Option`s by side, `left` and `right`, or None unless both read whole.
    """
    options = {}
    for side, region in OPTION_COLUMNS.items():
        boxes = sorted((box for box in getattr(task, "all_texts", None) or [] if in_region(box, region, task.width, task.height)),
                       key=lambda box: box.y + box.height / 2)
        items, last = [], None
        for box in boxes:
            text, y = folded(box.name), (box.y + box.height / 2) / task.height
            start = ITEM_LEAD.sub("", text)
            if start.startswith(ITEM_STARTS):
                items.append([start])
            elif ITEM_WORD.search(text):
                return None
            elif items and y - last <= ITEM_GAP:
                items[-1].append(text)
            elif ITEM_AMOUNT.search(text):
                return None
            else:
                continue
            last = y
        option = option_of(["".join(parts) for parts in items]) if items else None
        if option is None:
            return None
        options[side] = option
    return options


def policy_score(option):
    """Give an option's worth in Policy Points, a Research Note counted at what Nono's Shop asks for one."""
    return option.points + NOTE_POINTS * option.notes


def policy_choice(left, right):
    """Pick the option the rule approves: the higher score, then fewer index reductions, then the larger index rise, then the right.

    Returns:
        "left" or "right".
    """
    def rank(option):
        return policy_score(option), -option.reductions, option.increase

    return "left" if rank(left) > rank(right) else "right"


def option_words(option):
    """Name what an option pays, for the finish line."""
    parts = []
    if option.points:
        parts.append(counted(option.points, "Policy Point"))
    if option.notes:
        parts.append(counted(option.notes, "Research Note"))
    if option.increase:
        parts.append(f"indices up {option.increase}")
    return " and ".join(parts) or "no known reward"


def end_policies(task, note=None):
    """Count the policy approvals as done, noting why they ended when that is worth telling."""
    policies = run_state(task)["policies"]
    if note is not None:
        task.log_info(note)
        policies["notes"].append(note)
    finish_step(task, POLICIES)


def handle_daily_unlock_popup(task):
    """Close the popup that says a Battle Mission has unlocked by its 取消, never its Go Now, which leaves for the mission.

    It is known only by its title, its line and both buttons read in their places on the same pass; any other popup is
    left to the handlers below it.
    """
    if (showing(task, UNLOCK_POPUP_TITLE) is None or box_in(task, UNLOCK_POPUP_LINE_REGION, UNLOCK_POPUP_LINE.search) is None
            or showing(task, UNLOCK_POPUP_GO) is None):
        return False
    button = box_in(task, UNLOCK_POPUP_BUTTON[1], equals(UNLOCK_POPUP_BUTTON[0]))
    if button is None:
        return False
    recognised(task)
    return press_settled(task, UNLOCK_POPUP_CANCEL, button)


def count_stamp(task):
    """Count the approval whose stamp awaits its outcome, once: on its result, or on the chain card shown instead."""
    policies = run_state(task)["policies"]
    stamp = policies["stamp"]
    if stamp is not None:
        policies["approved"].append((stamp["policy"], stamp["option"]))
        policies["stamp"] = None
        # The next document can read just like this one (the same policy, rewards Daily does not know), and still settles.
        policies["whole"] = policies["whole_since"] = None


def handle_daily_chain_card(task):
    """Close the card a completed policy chain shows by its one 确认, once it has read for `SETTLE` seconds.

    Only inside the policy chore, and only with `Completed` and `Achievement Reward` read in their places; a card that
    stays after its press stops Daily at the next.
    """
    if showing(task, CHAIN_CARD_DONE) is None or showing(task, CHAIN_CARD_REWARD) is None or not chore_in_play(task, POLICIES):
        return False
    button = box_in(task, CHAIN_CARD_BUTTON[1], equals(CHAIN_CARD_BUTTON[0]))
    if button is None:
        return False
    if chore_arrive(task, POLICIES, "chain card") < SETTLE:
        return True
    count_stamp(task)
    return press_settled(task, CHAIN_CARD_CONFIRM, button)


def handle_daily_storm_card(task):
    """Close the card a Chaos energy storm raises over the Policy Office, on its own caption.

    While its caption does not read it is a screen Daily does not know, so no handler below reads the office under it.
    """
    if showing(task, STORM_TITLE) is None or not chore_in_play(task, POLICIES):
        return False
    caption = showing(task, ITEMS_CAPTION)
    if caption is None:
        return handle_daily_unknown_screen(task)
    chore_arrive(task, POLICIES, "storm card")
    return press_settled(task, STORM_CLOSE, caption)


def handle_daily_relief_choice(task):
    """Leave Calamity Relief Operations by its back arrow and end the policy chore, its objective left for the player to choose.

    Ending the chore at once keeps Daily from opening the Policy Office into the same choice again. A choice that comes back
    gets the arrow once more; after that it has `UNKNOWN_SECONDS` to go away before Daily stops.
    """
    if showing(task, RELIEF_TITLE) is None or showing(task, RELIEF_BEGIN) is None or not chore_in_play(task, POLICIES):
        return False
    shown_for = chore_arrive(task, POLICIES, "relief choice")
    spent = run_state(task)["taps"][RELIEF_BACK] >= TAP_LIMITS[RELIEF_BACK]
    if shown_for < (UNKNOWN_SECONDS if spent else SETTLE):
        return True
    if chore_active(task, POLICIES):
        end_policies(task, "Calamity Relief Operations waits for an objective in the Policy Office, choose one there")
    return press_settled(task, RELIEF_BACK)


def handle_daily_policy_result(task):
    """Close the screen an approval opens, counting the approval, with one tap on the open middle of the screen; it has no caption to tap."""
    if showing(task, POLICY_RESULT) is None or showing(task, OFFICE_TITLE) is None or not chore_in_play(task, POLICIES):
        return False
    shown_for = chore_arrive(task, POLICIES, "result")
    count_stamp(task)
    # The mission unlock popup takes the tap while it shows, so a pass that reads only part of it waits for the whole.
    if shown_for < UNKNOWN_SECONDS and (showing(task, UNLOCK_POPUP_TITLE) is not None or showing(task, UNLOCK_POPUP_GO) is not None):
        return True
    return press_settled(task, POLICY_RESULT_CLOSE)


def on_document(task):
    """Say whether the screen is a policy document of any grade, by its grade and the caption under the stamp."""
    return (any(DOCUMENT_GRADE.fullmatch(box.name.strip()) and in_region(box, DOCUMENT_GRADE_REGION, task.width, task.height)
                for box in getattr(task, "all_texts", None) or [])
            and showing(task, DOCUMENT_CAPTION) is not None)


def crystal_reward(task, box):
    """Say whether a box on a document is an option's `Obtain Crystals x<number>`, which pays Crystals instead of costing them."""
    return (CRYSTAL_REWARD.fullmatch(folded(box.name)) is not None
            and any(in_region(box, region, task.width, task.height) for region in OPTION_COLUMNS.values()))


def handle_daily_policy_document(task):
    """Stamp the document showing when the rule picks its right option, or leave it pending and go back.

    A drag needs both options read whole on the pass, for `DOCUMENT_SETTLE` seconds, and nothing on the screen that `press`
    refuses, such as a price or Crystals, but an option's Crystal reward, and no option that consumes Units or sets a tax
    rate. A document whose rule picks the left option is never stamped: no drop on the left document has been seen to
    work. A drag that opens no result is retried once, then the chore ends.
    """
    if not on_document(task) or not chore_in_play(task, POLICIES):
        return False
    policies = run_state(task)["policies"]
    if policies["screen"] != "document":
        policies["drags"] = 0
    shown_for = chore_arrive(task, POLICIES, "document", (POLICY_CARD, POLICY_RESULT_CLOSE, UNLOCK_POPUP_CANCEL))
    if not chore_active(task, POLICIES):
        return press_settled(task, DOCUMENT_BACK)
    now = time.monotonic()
    named = box_in(task, DOCUMENT_NAME_REGION, bool)
    name = named.name.strip() if named is not None else "a policy"
    stamp = policies["stamp"]
    if stamp is not None:
        if now - stamp["at"] < STAMP_WAIT:
            return True
        policies["stamp"] = None
        if policies["drags"] >= DOCUMENT_DRAGS or policies["stamps"] >= STAMP_CAP:
            end_policies(task, f"{stamp['policy']}: the stamp did not take")
            return press_settled(task, DOCUMENT_BACK)
    if len(policies["approved"]) >= APPROVAL_CAP:
        end_policies(task)
        return press_settled(task, DOCUMENT_BACK)
    for box in getattr(task, "all_texts", None) or []:
        marker = not crystal_reward(task, box) and (refused(box.name) or DOCUMENT_CHARGE.search(folded(box.name)))
        if marker:
            end_policies(task, f"{name}: the document reads {box.name.strip()!r}, which Daily never approves")
            return press_settled(task, DOCUMENT_BACK)
    options = document_options(task)
    if options is None:
        policies["whole"] = None
        if shown_for < DOCUMENT_WAIT:
            return True
        end_policies(task, f"{name}: its options did not read")
        return press_settled(task, DOCUMENT_BACK)
    read = (name, options["left"], options["right"])
    if policies["whole"] != read:
        policies["whole"], policies["whole_since"] = read, now
    if now - policies["whole_since"] < DOCUMENT_SETTLE:
        return True
    if policy_choice(options["left"], options["right"]) != "right":
        end_policies(task, f"{name}: the rule picks the left option, which Daily does not approve yet")
        return press_settled(task, DOCUMENT_BACK)
    if policies["drags"] >= DOCUMENT_DRAGS or policies["stamps"] >= STAMP_CAP:
        end_policies(task, f"{name}: the stamp did not take")
        return press_settled(task, DOCUMENT_BACK)
    policies["drags"] += 1
    policies["stamps"] += 1
    task.log_info(f"approving {name}: the rule picks the right option, {option_words(options['right'])}")
    task.swipe_relative(*STAMP_FROM, *STAMP_TO_RIGHT, duration=DRAG_DURATION)
    policies["stamp"] = {"policy": name, "option": option_words(options["right"]), "at": time.monotonic()}
    return True


def office_count(task):
    """Read how many policies the Policy Office says are waiting, or None when its count does not read."""
    box = box_in(task, OFFICE_COUNT_REGION, OFFICE_COUNT.fullmatch)
    return None if box is None else int(OFFICE_COUNT.fullmatch(folded(box.name)).group(1))


def on_office(task):
    """Say whether the screen is the Policy Office, by its title and its bottom line or count, whatever number of policies waits."""
    return showing(task, OFFICE_TITLE) is not None and (
        box_in(task, OFFICE_LINE_REGION, lambda text: any(line in text for line in OFFICE_LINES)) is not None
        or office_count(task) is not None)


def handle_daily_policy_office(task):
    """Open the waiting policy's document from the Policy Office, or go back once none is left or the chore is done.

    The card is pressed only while its name reads, and never where the press would land on Propose policy. An office
    whose count reads 0 ends the chore at once, whatever its card region shows.
    """
    if not on_office(task) or not chore_in_play(task, POLICIES):
        return False
    shown_for = chore_arrive(task, POLICIES, "office", (OFFICE_ENTRY, DOCUMENT_BACK, POLICY_RESULT_CLOSE))
    if not chore_active(task, POLICIES):
        return press_settled(task, OFFICE_BACK)
    if office_count(task) == 0:
        end_policies(task, None if run_state(task)["policies"]["approved"] else "the Policy Office shows no policy waiting")
        return press_settled(task, OFFICE_BACK)
    if shown_for < SETTLE:
        return True
    if len(run_state(task)["policies"]["approved"]) >= APPROVAL_CAP:
        end_policies(task)
        return press_settled(task, OFFICE_BACK)
    card = box_in(task, OFFICE_CARD_REGION, lambda text: len(cleaned(text)) >= 3)
    if card is None:
        end_policies(task)
        return press_settled(task, OFFICE_BACK)
    if any(PROPOSE in folded(box.name) for box in boxes_at(task, TARGETS[POLICY_CARD])):
        end_policies(task, "the policy card's point lies on Propose policy")
        return press_settled(task, OFFICE_BACK)
    return press_settled(task, POLICY_CARD)


def handle_daily_ark_city(task):
    """Open the Policy Office from Ark City's overview, or leave the overview by its back arrow once the chore is done."""
    if (showing(task, ARK_TITLE) is None or box_in(task, ARK_OFFICE[1], lambda text: ARK_OFFICE[0] in text) is None
            or not chore_in_play(task, POLICIES)):
        return False
    chore_arrive(task, POLICIES, "overview", (ARK_ENTRY, OFFICE_BACK, CHAIN_CARD_CONFIRM))
    if not chore_active(task, POLICIES):
        return press_settled(task, ARK_BACK)
    return press_settled(task, OFFICE_ENTRY)


def on_greeting(task):
    """Say whether Nono's greeting shows: her name, and a line of hers under it."""
    return (box_in(task, GREETING_NAME_REGION, lambda text: text in GREETING_NAMES) is not None
            and box_in(task, GREETING_LINE_REGION, GREETING_LINE.search) is not None)


def handle_daily_greeting(task):
    """Tap through Nono's greeting toward Ark City's overview, up to `TAP_LIMITS` times a run, each on a fresh read.

    Esc does nothing on it. Once the taps are spent, a greeting still showing meets the unknown-screen stop, which
    presses nothing there. So does one with a dialog or a word no press may touch over it, such as a story's skip prompt,
    and a story scene where Nono speaks.
    """
    if (not on_greeting(task) or not chore_in_play(task, POLICIES)
            or run_state(task)["taps"][GREETING_NEXT] >= TAP_LIMITS[GREETING_NEXT]):
        return False
    if any(refused(box.name) or cleaned(box.name) in DIALOG_WORDS for box in getattr(task, "all_texts", None) or []):
        return False
    if box_in(task, STORY_BAR_REGION, bool) is not None:
        return False
    chore_arrive(task, POLICIES, "greeting")
    return press_settled(task, GREETING_NEXT)


def lobby_policies(task):
    """Read how many policies the Lobby says are waiting: 0 when it says nothing, None when its caption reads without a count."""
    for box in getattr(task, "all_texts", None) or []:
        found = LOBBY_POLICIES.search(folded(box.name))
        if found and in_region(box, LOBBY_POLICIES_REGION, task.width, task.height):
            return int(found.group(1)) if found.group(1) else None
    return 0


def open_policies(task):
    """Press the Lobby's Ark City while policies wait, or end the chore when none does.

    A caption read without its count counts as waiting: the Policy Office's own count then decides.

    Returns:
        What the press returned, or None once the chore is done.
    """
    waiting = lobby_policies(task)
    if waiting is not None and waiting < 1:
        task.log_info("the Lobby shows no waiting policy, so the policy approvals are skipped")
        finish_step(task, POLICIES)
        return None
    box = showing(task, LOBBY_ARK)
    if box is None:
        end_policies(task, "the Lobby's Ark City did not read")
        return None
    run_state(task)["entered"] = POLICIES
    return press(task, ARK_ENTRY, box)


def policies_summary(state):
    """Say in a few words what the policy approvals came to, or None when they approved nothing and noted nothing, or were skipped on an unknown screen."""
    policies = state["policies"]
    approved = policies["approved"]
    if state["steps"][POLICIES] != DONE or not (approved or policies["notes"]):
        return None
    words = f"policies approved: {len(approved)}"
    if approved:
        words += f" ({', '.join(f'{name} for {option}' for name, option in approved)})"
    return "; ".join([words] + policies["notes"])


def steps_skipped(task, name):
    """Say whether a chore was skipped on a screen Daily did not know."""
    return run_state(task)["steps"][name] == SKIPPED


def handle_daily_notice(task):
    """Close the Notice board."""
    if not on_notice(task):
        return False
    recognised(task)
    return press(task, NOTICE_CLOSE)


def handle_daily_banner(task):
    """Close the entry banner, told by its X and dots on a screen that is none of the others Daily knows."""
    if on_lobby(task) or on_menu(task) or on_notice(task):
        return False
    if find_icon(frame_of(task), BANNER_CLOSE_IMAGE, BANNER_MATCH, BANNER_CORNER) is None:
        return False
    recognised(task)
    return press(task, BANNER_CLOSE)


def handle_daily_lobby_menu(task):
    """Open the next chore from the menu, or close the menu once no chore in it is left.

    A chore whose entry is a caption is opened on the box OCR read; while that caption does not read, the menu counts as
    a screen Daily does not know.
    """
    if not on_menu(task):
        return False
    # The menu fading in over Details reads both, and a press made for either could land on the other.
    if invest.header(task) is not None:
        return handle_daily_unknown_screen(task)
    step = pending_step(task)
    # The late claims are decided on the Lobby, and a menu opened before that read, as a faded Lobby's, decides them here.
    if step is not None and step.name == LATE and not late_claims_due(task):
        finish_step(task, LATE)
        step = pending_step(task)
    entry = step.menu_entry if step is not None and step.menu_entry is not None else MENU_CLOSE
    caption = MENU_ENTRIES.get(entry)
    box = showing(task, caption) if caption is not None else None
    if caption is not None and box is None:
        return handle_daily_unknown_screen(task)
    recognised(task)
    if entry != MENU_CLOSE:
        run_state(task)["entered"] = step.name
    return press(task, entry, box)


def late_claims_due(task):
    """Say whether this run's Simulation step made an entry or its invest step a spend, the progress the late claims are for."""
    state = run_state(task)
    return bool(state["sim"]["today"]["entries"]) or bool(state["invest"]["spends"])


def sim_waits_for_invest(task):
    """Decide once a run, on the Lobby read that would open the Simulation, whether the step waits for the invest step.

    It waits when it is to spend Aether for a goal list the invest step has yet to visit this run, and no fresh goal file
    has read every goal unit: farming first would go to the fallback stage, or miss a unit just added to the list. The
    decision holds for the rest of the run. Waiting, the step's clock starts afresh once it is under way.

    Returns:
        True when the step waits.
    """
    sim = sim_state(task)
    if sim["after_invest"] is None:
        reason = None
        if sim_on(task) and sim["ended"] is None and run_state(task)["steps"][INVEST] == PENDING and invest_goals(task):
            unread = farm_plan.unread_units(invest.GOALS_FILE, datetime.now(), invest_goals(task))
            if unread is None:
                reason = "no fresh goal file"
            elif unread:
                reason = f"the goal file has not read {', '.join(unread)}"
        sim["after_invest"] = reason is not None
        if reason is not None:
            sim["started"] = None
            task.log_info(f"Simulation waits for the invest step: {reason}")
    return sim["after_invest"]


def open_sim(task):
    """Press the Lobby's Simulation for its step, or end the step when it has nothing to do.

    Returns:
        What the press returned, or None once the step is done.
    """
    state = run_state(task)
    sim = state["sim"]
    if sim_on(task) and sim["ended"] is None:
        box = box_in(task, LOBBY_SIMULATION[1], lambda text: LOBBY_SIMULATION[0] in text)
        if box is not None:
            state["entered"] = SIM
            return press_sim_once(task, SIM_ENTRY, box)
        end_sim(task, "skipped, the Lobby's Simulation did not read")
    # With the setting off the step leaves no trace.
    finish_step(task, SIM)
    return None


def handle_daily_lobby(task):
    """Start the next chore from the Lobby, or finish once every chore is done.

    The Carnival opens on its banner as OCR read it. A Lobby without the banner skips the chore, so the event ending
    needs no date: no spot is ever tapped where the banner used to be.
    """
    if not on_lobby(task):
        return False
    recognised(task)
    state = run_state(task)
    if state["lobby_seen"] is None:
        # The way out of Chaos shares its back arrows with the Exploration chore's way home, which gets them all afresh.
        for target in (CHAOS_FORMATION_BACK, DETAIL_BACK, MAP_BACK, CHAOS_BACK):
            state["taps"].pop(target, None)
    state["lobby_seen"] = time.monotonic()
    state["leaving"] = None
    step = pending_step(task)
    if step is not None and step.name == "carnival":
        banner = showing(task, LOBBY_CARNIVAL)
        if banner is not None:
            state["entered"] = step.name
            return press(task, CARNIVAL_BANNER, banner)
        task.log_info("the Lobby shows no Nightmare Carnival banner, so its attendance is skipped")
        end_carnival(task, "Nightmare Carnival is not running")
        step = pending_step(task)
    sim = state["sim"]
    state["taps"][HUB_BACK] = 0
    if sim["ended"] is not None or steps_skipped(task, SIM):
        sim["home"] = True
    if steps_skipped(task, INVEST):
        state["invest"]["home"] = True
    for name in (POLICIES, EXPLORATION):
        if state["steps"][name] != PENDING:
            state[name]["home"] = True
    if step is not None and step.name == SIM and sim_waits_for_invest(task):
        step = pending_step(task)
    if step is not None and step.name == SIM:
        pressed = open_sim(task)
        if pressed is not None:
            return pressed
        step = pending_step(task)
    if step is not None and step.name == INVEST:
        if invest_active(task) and not state["invest"]["ended"]:
            state["entered"] = step.name
            return press_invest(task, INVEST_ENTRY, showing(task, LOBBY_COMBATANTS))
        # Without a goal list the step leaves no trace, not even the goal file.
        finish_step(task, INVEST)
        step = pending_step(task)
    # A Simulation step that waited for the invest step runs now.
    if step is not None and step.name == SIM:
        pressed = open_sim(task)
        if pressed is not None:
            return pressed
        step = pending_step(task)
    if step is not None and step.name == POLICIES:
        pressed = open_policies(task)
        if pressed is not None:
            return pressed
        step = pending_step(task)
    if step is not None and step.name == LATE:
        if late_claims_due(task):
            # Activity's tabs are worked through from the first again, and the tab showing must draw before it counts.
            claims = state["claims"]
            claims["phase"], claims["screen"], claims["misses"] = 0, None, 0
            # Each pass gets the allowance one pass had: a Claim All retried in the first would otherwise stop the second.
            for target in (GUIDE_CLAIM, STAGE_CLAIM, SCHEDULE_CLAIM, GOAL_CLAIM, MILESTONE_CLAIM, LOG_CLAIM, ACTIVITY_CLOSE,
                           *ACTIVITY_TABS.values()):
                state["taps"][target] = 0
        else:
            # Nothing ran since the Activity step that could have earned a claim, so the step leaves no trace.
            finish_step(task, LATE)
            step = pending_step(task)
    if step is not None and step.name == EXPLORATION:
        pressed = open_exploration(task)
        if pressed is not None:
            return pressed
        step = pending_step(task)
    if step is not None:
        return press(task, step.lobby_entry)
    settle_recount(task)
    steps = state["steps"]
    mail = "mail claimed" if state["mail"] == "claimed" else "mail skipped" if steps["mail"] == SKIPPED else "no mail to claim"
    park = "Dream Park skipped" if steps[PARK] == SKIPPED else park_summary(state["park"])
    invested = invest_summary(state["invest"])
    farmed = sim_summary(task) if steps[SIM] != SKIPPED else None
    later = "".join(f"; {words}" for words in (policies_summary(state), exploration_summary(state)) if words)
    skipped = {name for name, value in steps.items() if value == SKIPPED}
    return runs.stop(task, f"Daily finished: {mail}; {park}; {claims_summary(state['claims'], skipped)}"
                           f"{'; ' + farmed if farmed else ''}{'; ' + invested if invested else ''}{later}{skipped_words(task)}.",
                     failed=False)


def handle_daily_faded_lobby(task):
    """Bring back the UI of a Lobby that has faded out.

    Only on the faded Lobby's own scene, since a screen that reads nothing or a single line could be anything else, as a
    popup still loading. Moments after a Lobby read, with a chore pending, it gets the Menu tap the Lobby would get, which
    brings the UI back or opens the menu. Without that read, as at a start on an idle Lobby, or with the Carnival's
    banner next, which only a read Lobby shows, it gets the wake tap on open sky.
    """
    if not reads_as_faded_lobby(task):
        return False
    if find_icon(frame_of(task), FADED_SCENE_IMAGE, FADED_SCENE_MATCH, FADED_SCENE_REGION, grey) is None:
        return False
    state = run_state(task)
    now = time.monotonic()
    seen = state["lobby_seen"]
    step = pending_step(task)
    if seen is not None and now - seen < FADED_SECONDS and step is not None and TARGETS[step.lobby_entry] is not None:
        recognised(task)
        return press(task, step.lobby_entry)
    recognised(task)
    woken = state["woken"]
    if woken is not None and now - woken < WAKE_WAIT:
        return True
    state["woken"] = now
    return press(task, WAKE)


def handle_daily_graphic_settings(task):
    """Close Graphic Settings on its X, where the Esc of a skip opened it over the Lobby; otherwise it is a screen Daily does not know."""
    leaving = run_state(task)["leaving"]
    if leaving is None or not leaving["esc"] or showing(task, GRAPHICS_TITLE) is None:
        return False
    recognised(task)
    now = time.monotonic()
    if leaving["closed"] is not None and now - leaving["closed"] < NAV_WAIT:
        return True
    leaving["closed"] = now
    return press(task, GRAPHICS_CLOSE)


def back_arrow_lit(task):
    """Say whether a back arrow in either style is drawn lit in the top-left corner, not dimmed under a popup."""
    frame = frame_of(task)
    return any(find_icon(frame, path, BACK_ARROW_MATCH, BACK_ARROW_REGION) is not None for path in BACK_ARROWS)


def lobby_rescue(task, box):
    """Say whether a box is the Lobby's own Rescue button, which stays readable under a popup drawn over the Lobby.

    Rescue's own screens title themselves in the top-left corner instead, where `handle_rescue_screen` stops on them.
    """
    return cleaned(box.name) in RESCUE_HEADER and in_region(box, LOBBY_RESCUE_REGION, task.width, task.height)


def hard_stop_sign(task):
    """Find what on an unknown screen rules out a skip and its press: a word no press may touch, a dialog, or a spend awaiting its outcome.

    Args:
        task: The Daily task.

    Returns:
        What gave it away, in words for the log, or None.
    """
    for box in getattr(task, "all_texts", None) or []:
        if lobby_rescue(task, box):
            continue
        if refused(box.name) or cleaned(box.name) in DIALOG_WORDS or REPLENISH in folded(box.name):
            return f"the screen reads {box.name!r}"
    if chore_in_play(task, POLICIES) and on_greeting(task):
        return "Nono's greeting still shows, where Esc does nothing"
    state = run_state(task)
    park = state["park"]
    awaited = {"an invest spend": state["invest"]["spend"], "a ride's upgrade": park["pending"], "a Rank Up": park["rank_pressed"],
               "a park skill": park["skill_pending"], "a Simulation entry": state["sim"]["entry"], "a policy stamp": state["policies"]["stamp"],
               "an Exploration claim": state["exploration"]["claim_pressed"]}
    return next((f"{what} awaits its outcome" for what, marker in awaited.items() if marker is not None), None)


def skip_chore(task, frame):
    """Skip the chore under way and press once toward the Lobby: the lit back arrow, else where the screen cannot be the Lobby a popup's X, else Esc.

    Each chore's own screens then leave by the way the chore leaves them once done, and the Lobby starts the next.

    Args:
        task: The Daily task.
        frame: Where the screen's frame was saved, or None.

    Returns:
        True, which claims the frame.
    """
    state = run_state(task)
    name, state["entered"] = state["entered"], None
    state["steps"][name] = SKIPPED
    state["skips"].append((name, frame))
    state["leaving"] = {"chore": name, "esc": False, "closed": None}
    state["unknown_since"] = time.monotonic()
    claims = state["claims"]
    # A claim pressed before the skip would otherwise count as one that opened nothing on the next chore's screen.
    claims["pending"] = claims["recount"] = None
    for target in (ESCAPE_BACK, POPUP_CLOSE, GRAPHICS_CLOSE):
        state["taps"][target] = 0
    if name == INVEST and state["invest"]["goals"]:
        save_goals(task)
    task.log_info(f"skipping {CHORE_WORDS[name]}: Daily has not known this screen for {UNKNOWN_SECONDS}s")
    if back_arrow_lit(task):
        return press(task, ESCAPE_BACK)
    if on_lobby(task) or reads_as_faded_lobby(task):
        task.log_info("not pressing Esc: the screen may be the Lobby, where Esc opens Graphic Settings")
        return True
    point = find_icon(frame_of(task), POPUP_CLOSE_IMAGE, POPUP_CLOSE_MATCH, POPUP_CLOSE_REGION)
    if point is not None:
        x, y = point[0] * task.width, point[1] * task.height
        return press(task, POPUP_CLOSE, Spot("X", x - 1, y - 1, 2, 2))
    if activity_window_open(task):
        # Esc does nothing on the Activity window, so its own X is the way out.
        return press_settled(task, ACTIVITY_CLOSE)
    state["leaving"]["esc"] = True
    task.log_info("pressing Esc")
    task.send_key("esc")
    return True


def handle_daily_title_screen(task):
    """Tap the title screen's caption to log in, at most once per `TITLE_WAIT` and `TAP_LIMITS` times a run.

    After the last tap the title is a screen Daily does not know, so it stops there as on any other.
    """
    box = showing(task, TITLE_CAPTION)
    state = run_state(task)
    if box is None or state["taps"][TITLE_TAP] >= TAP_LIMITS[TITLE_TAP]:
        return False
    recognised(task)
    now = time.monotonic()
    if state["title_tapped"] is not None and now - state["title_tapped"] < TITLE_WAIT:
        return True
    state["title_tapped"] = now
    return press(task, TITLE_TAP, box)


def handle_daily_unknown_screen(task):
    """Take every frame no handler above knows, and once that has lasted `UNKNOWN_SECONDS`, skip the chore under way or stop.

    Nothing is pressed until then. The chore is skipped, with one press toward the Lobby, only when one other than the
    Simulation step was entered and is not done, nothing on the screen rules a press out, fewer than `SKIP_CAP` were skipped, and no skip is still on its
    way back: then the screen gets `LEAVE_SECONDS` more to turn into one Daily knows. Otherwise Daily stops with nothing
    pressed. The frame is saved either way. During the invest step it also drops the goal unit's name check: until the
    Stats tab reads the name again, nothing the visit owns is pressed.
    """
    state = run_state(task)
    visit = state["invest"]["visit"]
    if visit is not None:
        visit["checked"] = False
    now = time.monotonic()
    if state["unknown_since"] is None:
        state["unknown_since"] = now
    leaving = state["leaving"]
    if now - state["unknown_since"] < (UNKNOWN_SECONDS if leaving is None else LEAVE_SECONDS):
        return True
    if leaving is not None:
        save_unknown_frame(task)
        return stop(task, f"Stopped: Daily skipped {CHORE_WORDS[leaving['chore']]} on a screen it does not know and could not get back to the Lobby. "
                          "Go back to the Lobby, then press Start again.")
    entered = state["entered"]
    if entered == SIM:
        # The Simulation step is never skipped: a skip's back press or Esc would land on a screen nothing read.
        save_unknown_frame(task)
        return sim_stop(task, f"Daily did not know the screen for {UNKNOWN_SECONDS}s during the Simulation step and pressed nothing",
                        "a screen Daily does not know")
    sign = hard_stop_sign(task)
    if sign is not None or entered is None or state["steps"][entered] != PENDING or len(state["skips"]) >= SKIP_CAP:
        if sign is not None:
            task.log_info(f"not skipping: {sign}")
        save_unknown_frame(task)
        return stop(task, f"Stopped: Daily does not know this screen and pressed nothing for {UNKNOWN_SECONDS}s. Go back to the Lobby, then press Start again.")
    return skip_chore(task, save_unknown_frame(task, entered))


def save_unknown_frame(task, chore=None):
    """Save the frame of a screen Daily does not know, as a PNG in `UNKNOWN_FOLDER` named by the time and the chore skipped on it.

    Encoded in memory and written as bytes, since `cv2.imwrite` reports a failed write only by returning False. A failure
    is logged, leaves no part of the file behind and changes nothing else.

    Args:
        task: The running task.
        chore: The step skipped on it, or None for a stop.

    Returns:
        The file's path, or None when nothing was saved.
    """
    frame = frame_of(task)
    if frame is None:
        logger.warning("could not save the screen Daily does not know: there is no frame")
        return None
    path = UNKNOWN_FOLDER / f"{datetime.now():%Y-%m-%d_%H%M%S}{'_' + chore if chore else ''}.png"
    try:
        encoded, png = cv2.imencode(".png", frame)
        if not encoded:
            raise ValueError("the PNG encoder returned nothing")
        UNKNOWN_FOLDER.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png.tobytes())
    except Exception as error:
        logger.warning(f"could not save the screen Daily does not know to {path}: {error}")
        # The warning above already covers a part file that cannot be removed either.
        with suppress(OSError):
            path.unlink(missing_ok=True)
        return None
    logger.info(f"saved the screen Daily does not know to {path}")
    return path


# The run loop takes the first handler returning True. `remote` puts its handler first and `stuck_stop` its stop ahead
# of the Rescue stop, so the held-time check, which takes a frame only when it stops on a Simulation fight, sees a hold
# before the stop forgets it.
# Overlays come before what they cover, the banner's weak check after every text check, and the Lobby
# last of the known screens, so a popup is never taken for a clean Lobby. The park's dialogs and stories come before the
# panels under them, its panels before the park view drawn beside them, and Dream Park's and The Path of a Captain's
# pages before the Event list they sit in. The invest step's result cards come before the panels they cover, its panels
# before the Details tabs under them. Recharge Aether's stop comes right behind the overtime stop, ahead of every handler
# that presses; the Simulation's dialogs come before the screens under them, and while an entry is under way its last
# handler takes every frame the others do not know, so nothing below presses on a loading frame or the victory scene.
# The mission unlock popup and the prompt to resume a Chaos run come right behind the unlock banner, ahead of everything that
# presses. The storm card comes before the Policy Office it covers, the policy result before the document, the Exploration
# Record before The Blue Pot's detail under it.
# The title screen comes after every known screen, so its tap goes only where none of them reads.
# None of upstream's generic handlers is here: its Lobby stop would end Daily on its first frame, and its blind
# taps and centred Confirm press what Daily never reads.
PAGE_HANDLERS = [
    handle_daily_held_time,
    handle_rescue_screen,
    handle_daily_tutorial,
    handle_daily_content_download,
    handle_daily_unlock_banner,
    handle_daily_unlock_popup,
    handle_daily_resume_prompt,
    handle_daily_overtime,
    handle_daily_sim_recharge,
    handle_daily_items_obtained,
    handle_daily_attendance,
    handle_daily_mail,
    handle_daily_activity,
    handle_daily_achievement_category,
    handle_daily_achievement_cards,
    handle_daily_carnival,
    handle_daily_rules_dialog,
    handle_daily_profit_report,
    handle_daily_skip_dialog,
    handle_daily_park_story,
    handle_daily_rank_result,
    handle_daily_rank_screen,
    handle_daily_manage_panel,
    handle_daily_facilities,
    handle_daily_skill_tab,
    handle_daily_park_view,
    handle_daily_park_achievements,
    handle_daily_event_page,
    handle_daily_captain_page,
    handle_daily_event_list,
    handle_daily_invest_card,
    handle_daily_invest_promotion,
    handle_daily_invest_level,
    handle_daily_invest_node,
    handle_daily_invest_stats,
    handle_daily_invest_partners,
    handle_daily_invest_map,
    handle_daily_invest_list,
    handle_daily_sim_higher,
    handle_daily_sim_locked,
    handle_daily_sim_prep,
    handle_daily_sim_result,
    handle_daily_sim_fight,
    handle_daily_sim_unhinted_fight,
    handle_daily_sim_formation,
    handle_daily_chaos_formation,
    handle_daily_sim_list,
    handle_daily_sim_hub,
    handle_daily_sim_in_entry,
    handle_daily_storm_card,
    handle_daily_relief_choice,
    handle_daily_chain_card,
    handle_daily_policy_result,
    handle_daily_policy_document,
    handle_daily_policy_office,
    handle_daily_ark_city,
    handle_daily_greeting,
    handle_daily_exploration_record,
    handle_daily_blue_pot,
    handle_daily_chaos_map,
    handle_daily_chaos_hub,
    handle_daily_graphic_settings,
    handle_daily_notice,
    handle_daily_banner,
    handle_daily_lobby_menu,
    handle_daily_lobby,
    handle_daily_faded_lobby,
    handle_daily_title_screen,
    handle_daily_unknown_screen,
]


class DailyMode(TriggerTask):
    """Claims the day's free rewards from the Lobby, visits Dream Park, invests in the goal Combatants, and stops on the Lobby."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "Daily"
        self.description = ("Start on the Lobby. Closes the entry popups, claims the daily attendance reward, all mail, the ready Activity rewards "
                            "(Growth Guide, daily and weekly schedules, Achievement Log), the ready achievements and, while the Nightmare "
                            "Carnival runs, its pending attendance days. Then opens the Event list, claims each reached tier of The Path of "
                            "a Captain and visits Nightmare Dream Park while it runs: ranks it up, builds and upgrades rides, buys its AI "
                            "Automation and Another Happy Day skills with the park's own profit and claims its achievements. "
                            "Last, with Goal Combatants set, promotes and levels them and their Partners and unlocks Potential "
                            "nodes from materials already owned. With Spend Aether in Simulation on, first spends the Aether that refills by itself in "
                            "Combat Training on what they are short of. While policies wait, approves those whose rule picks the right document in "
                            "Ark City's Policy Office, then claims The Blue Pot's ready Exploration rewards, never entering a Chaos run. Stops on "
                            "the Lobby. Presses nothing else, but for one step back when a chore meets a screen Daily does not know, which skips "
                            "that chore.")
        self.trigger_interval = 1
        self.all_texts = []
        self.default_config['_enabled'] = False
        self.default_config[GOALS_SETTING] = []
        self.config_type[GOALS_SETTING] = {"type": "drop_down", "options_available": COMBATANTS}
        self.config_description[GOALS_SETTING] = (
            "Combatants to invest in, the first listed first. After the chores, each gets its Promotion, Level Up to the cap, its Partner's "
            "Promotion and Level Up and Potential node 01, and the first also node 02, spending only materials and Units "
            "already owned. Empty skips the step.")
        self.default_config[FLOOR_SETTING] = UNITS_FLOOR
        self.config_type[FLOOR_SETTING] = {"min": 0}
        self.config_description[FLOOR_SETTING] = "Never spend Units below this many."
        self.default_config[SIM_SETTING] = False
        self.config_description[SIM_SETTING] = (
            "Spends the Aether that refills by itself in Combat Training on the materials the Goal Combatants are short of, "
            "before investing, or right after it when it does not know them yet. Never uses Aether Cells, items or Crystals.")
        self.default_config[KEEP_SETTING] = 0
        self.config_type[KEEP_SETTING] = {"min": 0}
        self.config_description[KEEP_SETTING] = "Never spend Aether below this many."

    def enable(self):
        """Stop any other mode, and start the run afresh."""
        stop_others(self, OTHER_MODES)
        vars(self).pop(RUN, None)
        run_state(self)
        super().enable()

    def disable(self):
        """Stop, forgetting the run."""
        vars(self).pop(RUN, None)
        super().disable()

    def run(self):
        """Read the screen once and hand it to the first handler that knows it."""
        utils = loaded("utils")
        texts = self.ocr()
        self.all_texts = utils._simplify_texts(texts) if utils is not None else texts
        for handle_page in PAGE_HANDLERS:
            if handle_page(self):
                return


def stop_others(task, class_names):
    """Stop the named modes if they are running.

    Args:
        task: The mode about to start, for its executor.
        class_names: The class names of the modes to stop.
    """
    for name in class_names:
        other = task.executor.get_task_by_class_name(name)
        if other is not None and other is not task and other.enabled:
            other.disable()


def stopping_daily(original_enable, task):
    """Wrap another mode's `enable` so starting it stops Daily first.

    Args:
        original_enable: The mode's own `enable`.
        task: The mode being wrapped.

    Returns:
        The replacement `enable`.
    """
    def enable():
        stop_others(task, (DailyMode.__name__,))
        original_enable()

    return enable


def teaching_modes(original_load_config):
    """Wrap `BaseTask.load_config` so the other modes stop Daily when they start.

    Wrapping here puts it ahead of the run loop and the debug port, which both take their reference to `enable` later.

    Args:
        original_load_config: The unbound `load_config` being replaced.

    Returns:
        The replacement.
    """
    def load_config(self):
        if type(self).__name__ in OTHER_MODES:
            self.enable = stopping_daily(self.enable, self)
        original_load_config(self)

    return load_config


def apply():
    """Have Chaos, Sortie and Story stop Daily when they start."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, starting another mode will not stop Daily")
        _patched = True
        return
    BaseTask.load_config = teaching_modes(BaseTask.load_config)
    _patched = True
