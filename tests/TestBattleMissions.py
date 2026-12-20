"""Check that Story plays a chapter's open Battle Missions left to right and stops, pressing nothing, at anything else.

The screens are the boxes OCR read off the Story hub, the Battle Missions list, a mission's detail, formation, fight and
result, a lock popup and the growth tutorial, as the bot sees them once the catalog has mapped them, over the pixels cut
from the same captures. What Story must never do: tap a card it cannot name, start a mission a third time, act on a list
still settling, press through a lock or the tutorial, or press Next Mission.
"""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
import utils_story  # noqa: E402

from src.en import battle_missions, dashboard, story  # noqa: E402
from src.en.handlers import WRAPS  # noqa: E402
from src.en.runs import forgetting  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402

IMAGES = REPO_ROOT / "tests" / "images"
INSTALLS = 3
START = 1_000.0

# The Story hub.
HUB = (("故事", 0.106, 0.048), ("N", 0.973, 0.031), ("故事", 0.331, 0.773), ("N", 0.452, 0.732),
       ("Act 1- Chapter 1, Episode 7", 0.269, 0.816), ("Battle Missions", 0.713, 0.773), ("Chapter 1 B2", 0.661, 0.816))
# The list on the tutorial's first visit, dimmed by its hint, with OCR reading B1's arrow as a trailing I.
LIST_TUTORIAL = (
    ("Battle Missions", 0.151, 0.046), ("Chapter1", 0.603, 0.04), ("N", 0.648, 0.023), ("Skip Tutorial", 0.88, 0.055),
    ("Safe trip, Captain. Don't worry too much", 0.249, 0.188), ("Black Rose", 0.165, 0.459), ("Batte Missions", 0.465, 0.437),
    ("N", 0.593, 0.461), ("Battle Missions", 0.73, 0.436), ("B1I", 0.563, 0.503), ("B2", 0.806, 0.503),
    ("0/18", 0.359, 0.932), ("NORMAL", 0.522, 0.933), ("HARD", 0.703, 0.932), ("ABYSS", 0.883, 0.932),
)
# The list after B1: B1 keeps its stars, the arrow has moved to B2, B3 is locked.
LIST_B2 = (
    ("Battle Missions", 0.151, 0.046), ("Chapter 1", 0.571, 0.040), ("N", 0.615, 0.023), ("Battle Missions", 0.200, 0.437),
    ("Battle Missions", 0.466, 0.438), ("N", 0.593, 0.462), ("Battle Missions", 0.731, 0.437), ("triggers", 0.029, 0.549),
    ("🌟🌟🌟", 0.174, 0.522), ("B1", 0.307, 0.504), ("🌟🌟🌟", 0.441, 0.522), ("B2", 0.566, 0.504), ("B3", 0.807, 0.504),
    ("3/18", 0.359, 0.932), ("NORMAL", 0.522, 0.933), ("HARD", 0.703, 0.932), ("ABYSS", 0.883, 0.932),
)
# The list after B3, scrolled by itself: B3 cleared, B4 and B5 locked until the story moves on.
LIST_CLEARED = (
    ("Battle Missions", 0.151, 0.046), ("Chapter 1", 0.470, 0.040), ("Battle Missions", 0.465, 0.437),
    ("Battle Missions", 0.730, 0.437), ("Battle", 0.967, 0.437), ("B3", 0.041, 0.503), ("B4", 0.541, 0.503),
    ("B5", 0.806, 0.505), ("9/18", 0.358, 0.932), ("NORMAL", 0.522, 0.933), ("HARD", 0.703, 0.932), ("ABYSS", 0.883, 0.932),
)
# B2's detail, open over the list, which still shows B2's arrow.
DETAIL_B2 = (
    ("Battle Missions", 0.151, 0.045), ("Chapter 1", 0.557, 0.039), ("Client information", 0.748, 0.144),
    ("Battle Missions", 0.082, 0.437), ("Battle Missions", 0.349, 0.435), ("Win the battle", 0.719, 0.441),
    ("B1", 0.191, 0.503), ("B2", 0.449, 0.505), ("Reward", 0.665, 0.733), ("3/18", 0.358, 0.932), ("NORMAL", 0.523, 0.932),
    ("进入", 0.817, 0.931),
)
# B2's formation: all three level labels read, Enter bottom right.
FORMATION_B2 = (
    ("主战员配置", 0.155, 0.045), ("Chapter 1. Black Rose", 0.765, 0.140), ("#B2 Battle Missions", 0.778, 0.188),
    ("推荐", 0.740, 0.253), ("LV.1", 0.909, 0.254), ("Monsters That Appear", 0.762, 0.313), ("Win the battle", 0.761, 0.493),
    ("等级", 0.058, 0.606), ("等级", 0.272, 0.606), ("等级", 0.485, 0.606), ("01", 0.485, 0.640),
    ("First Achievement Reward", 0.776, 0.706), ("15000 TB", 0.167, 0.806), ("24900 TB", 0.378, 0.806),
    ("15000TB", 0.596, 0.806), ("Preset", 0.143, 0.919), ("进入", 0.930, 0.913),
)
# B1's formation under the tutorial's dimming: one level label read of three.
FORMATION_B1 = (
    ("主战员配置", 0.156, 0.047), ("Chapter 1. Black Rose", 0.765, 0.141), ("#B1 Battle Missions", 0.778, 0.189), ("推荐", 0.74, 0.254),
    ("Monsters That Appear", 0.763, 0.314), ("Win the battle", 0.761, 0.494), ("等级", 0.271, 0.606),
    ("First Achievement Reward", 0.776, 0.705), ("15000 TB", 0.167, 0.807), ("15000 TB", 0.382, 0.808), ("15000 TB", 0.596, 0.807),
    ("Preset", 0.142, 0.919), ("进入", 0.93, 0.912),
)
# B3's formation with the forced growth tutorial over it.
FORMATION_GROWTH = (
    ("主战员配置", 0.155, 0.046), ("Skip Tutorial", 0.879, 0.055), ("#B3 Battle Missions", 0.778, 0.189),
    ("等级", 0.058, 0.606), ("等级", 0.272, 0.606), ("等级", 0.486, 0.606),
    ("Some Combatants do not meet the", 0.231, 0.748), ("Please go to the Agent details screen to", 0.247, 0.816),
    ("recommended level for this mission.", 0.235, 0.783), ("15000 TB", 0.597, 0.807), ("proceed with their growth.", 0.201, 0.850),
    ("Preset", 0.142, 0.919), ("进入", 0.930, 0.912),
)
# B4's lock popup.
LOCKED_B4 = (("Content locked", 0.502, 0.401), ("Clear Chapter 1, B3 Battle Missions", 0.347, 0.514),
             ("Clear Story Act 1 - Chapter 1 #09 [Faded Memories]", 0.411, 0.602), ("点击屏幕关闭窗口", 0.501, 0.935))
# ABYSS's lock popup, with OCR reading two icons as text beside the unlock line.
LOCKED_ABYSS = (("日", 0.500, 0.330), ("Content locked", 0.502, 0.446), ("▲", 0.799, 0.481),
                ("Clear Chapter 3 Hard, B6 Battle Missions", 0.369, 0.560), ("D", 0.771, 0.559), ("点击屏幕关闭窗口", 0.501, 0.935))
# The list after B3 under the window that offers the next story's tutorial: no card label reads through it.
LIST_POPUP = (
    ("Battle Missions", 0.151, 0.046), ("Chapter1", 0.536, 0.040), ("N", 0.973, 0.030), ("A Promise Renewed", 0.501, 0.465),
    ("You can progress through a new story.", 0.499, 0.510), ("Proceed with Tutorial", 0.505, 0.636), ("9/18", 0.359, 0.931),
    ("NORMAL", 0.522, 0.932), ("HARD", 0.703, 0.933), ("日", 0.773, 0.933), ("ABYSS", 0.883, 0.933), ("日", 0.953, 0.933),
)
# Chapter 3's list with B4 to B6 cleared and the Promotion Mission's card at its right edge, no card open.
LIST_PROMOTION_EDGE = (
    ("Battle Missions", 0.151, 0.046), ("Chapter 3", 0.471, 0.040), ("N", 0.515, 0.023), ("D", 0.746, 0.044), ("N", 0.973, 0.029),
    ("Battle Missions", 0.199, 0.437), ("Batle Missions", 0.466, 0.438), ("B4", 0.040, 0.504), ("🌟🌟🌟", 0.174, 0.522),
    ("B5", 0.306, 0.504), ("🌟🌟🌟", 0.441, 0.522), ("B6", 0.572, 0.504), ("Promotion", 0.916, 0.482), ("Missions", 0.925, 0.517),
    ("18/ 18", 0.359, 0.932), ("NORMAL", 0.522, 0.933), ("HARD", 0.703, 0.932), ("C", 0.773, 0.932), ("ABYSS", 0.883, 0.932),
)
# The same list scrolled to the Promotion Mission's card, which reads its level requirement and no card label.
LIST_PROMOTION = (
    ("Battle Missions", 0.151, 0.046), ("4", 0.261, 0.044), ("Chapter 3", 0.403, 0.040), ("N", 0.447, 0.022), ("N", 0.973, 0.031),
    ("Promotion Missions", 0.476, 0.416), ("日04", 0.891, 0.469), ("Requires Lv. 30", 0.578, 0.530),
    ("Blooming Resolve", 0.830, 0.534), ("18/ 18", 0.360, 0.932), ("NORMAL", 0.522, 0.932), ("HARD", 0.703, 0.932),
    ("C", 0.773, 0.932), ("ABYSS", 0.883, 0.932),
)
# Chapter 2's list on its cleared Promotion Mission.
LIST_PROMOTION_COMPLETE = (
    ("Battle Missions", 0.151, 0.046), ("4", 0.261, 0.044), ("Chapter 2", 0.402, 0.038), ("Chapter 3", 0.606, 0.040),
    ("N", 0.650, 0.023), ("N", 0.760, 0.023), ("N", 0.973, 0.030), ("Promotion complete", 0.476, 0.416), ("03", 0.903, 0.470),
    ("Requires Lv. 20", 0.579, 0.530), ("Pilgrims' Walk", 0.848, 0.533), ("18/ 18", 0.359, 0.932), ("NORMAL", 0.522, 0.932),
    ("HARD", 0.703, 0.932), ("C", 0.773, 0.932), ("ABYSS", 0.883, 0.932),
)
# Chapter 4's list on B1 with its tab bar of two, NORMAL selected, which the bar's growing to the left puts where Chapter
# 3's HARD and ABYSS sit.
LIST_CH4 = (
    ("Battle Missions", 0.151, 0.046), ("N", 0.276, 0.024), ("Chapter 3", 0.403, 0.040), ("N", 0.446, 0.023),
    ("Chapter 4", 0.605, 0.040), ("N", 0.649, 0.023), ("D", 0.746, 0.043), ("N", 0.973, 0.030),
    ("04 Blooming Resolve", 0.179, 0.455), ("Battle Missions", 0.465, 0.436), ("N", 0.593, 0.462),
    ("Battle Missions", 0.731, 0.437), ("美Battle", 0.967, 0.434), ("B1", 0.562, 0.504), ("Promotion", 0.918, 0.481),
    ("Clashing wills. When no one backs", 0.187, 0.547), ("Missions", 0.927, 0.517),
    ("down, resolve blooms like a lotus in the", 0.201, 0.582), ("mud.", 0.087, 0.623), ("0/18", 0.538, 0.932),
    ("NORMAL", 0.703, 0.933), ("HARD", 0.882, 0.932),
)
# Chapter 4's B1 with its detail open, whose panel covers both tabs, and the list once the panel's X closed it. One line
# of the client's message is left out.
DETAIL_CH4_B1 = (
    ("Battle Missions", 0.151, 0.045), ("N", 0.276, 0.024), ("Chapter 3", 0.393, 0.039), ("N", 0.436, 0.022), ("Chapter", 0.588, 0.039),
    ("…", 0.651, 0.019), ("Client information", 0.749, 0.143), ("Chaos Expeditionary Alliance of Neutral Nations", 0.825, 0.18),
    ("Chaos we've discovered with some valuable", 0.785, 0.294), ("resources, but it's beyond our reach. Help us retrieve", 0.814, 0.329),
    ("it, and we'll make sure you're well rewarded!", 0.785, 0.361), ("Blooming Resolve", 0.085, 0.459), ("Battle Missions", 0.349, 0.435),
    ("Battle:", 0.59, 0.436), ("Win the battle", 0.719, 0.441), ("B1I", 0.445, 0.504), ("ng wills. When no one backs", 0.094, 0.545),
    ("Win the battle within 15 turns", 0.77, 0.544), ("resolve blooms like a lotus in the", 0.109, 0.584), ("Win the battle within 12 turns", 0.769, 0.646),
    ("Reward", 0.665, 0.733), ("800", 0.677, 0.854), ("30", 0.74, 0.853), ("10", 0.859, 0.854), ("5", 0.921, 0.854), ("72,000", 0.965, 0.853),
    ("0/18", 0.538, 0.932), ("进入", 0.817, 0.931),
)
LIST_CH4_B1 = (
    ("Battle Missions", 0.151, 0.046), ("N", 0.276, 0.024), ("Chapter 3", 0.393, 0.04), ("N", 0.436, 0.023), ("Chapter 4", 0.597, 0.04),
    ("N", 0.973, 0.03), ("Blooming Resolve", 0.084, 0.46), ("Battle Missions", 0.348, 0.436), ("Battle Missions", 0.616, 0.436),
    ("Battle Missions", 0.878, 0.435), ("B1", 0.444, 0.503), ("B2", 0.69, 0.503), ("Promotion", 0.921, 0.481),
    ("ng wills. When no one backs", 0.093, 0.547), ("Missions", 0.93, 0.517), ("resolve blooms like a lotus in the", 0.109, 0.584),
    ("0/18", 0.538, 0.932), ("NORMAL", 0.703, 0.933), ("HARD", 0.882, 0.932),
)
# Chapter 4's list after B1 was won: B2 is open, but the Promotion Missions callout at the screen's right edge covers its
# label and arrow, so the only label read is B1's.
LIST_CH4_B2_COVERED = (
    ("Battle Missions", 0.151, 0.046), ("N", 0.276, 0.024), ("Chapter 3", 0.403, 0.04), ("N", 0.446, 0.023),
    ("Chapter 4", 0.605, 0.04), ("N", 0.649, 0.023), ("D", 0.746, 0.043), ("N", 0.973, 0.031),
    ("04 Blooming Resolve", 0.179, 0.456), ("Battle Missions", 0.465, 0.436), ("Battle Missions", 0.731, 0.437),
    ("美Battle", 0.967, 0.434), ("B1", 0.573, 0.504), ("Promotion", 0.918, 0.482), ("Clashing wills. When no one backs", 0.187, 0.547),
    ("🌟🌟🌟", 0.441, 0.522), ("Missions", 0.926, 0.517), ("down, resolve blooms like a lotus in the", 0.202, 0.584),
    ("mud.", 0.086, 0.623), ("3/18", 0.539, 0.932), ("NORMAL", 0.703, 0.933), ("HARD", 0.882, 0.932),
)
# Where Story taps B2 on that list: the middle of the part the callout leaves showing.
COVERED_B2 = (0.728, 0.505)
# Chapter 3's Promotion Mission detail, open over the list with its card left of the panel, as read on its first visit
# and again after a lost attempt: the same title, NORMAL tab and Enter as any mission's detail.
DETAIL_PROMOTION = (
    ("Battle Missions", 0.151, 0.045), ("N", 0.276, 0.024), ("Chapter 3", 0.403, 0.04), ("N", 0.447, 0.022),
    ("Chaos Operations Assessment Officer", 0.826, 0.18), ("Client information", 0.749, 0.144), ("①Win the battle", 0.696, 0.262),
    ("You uncovered the atrocities of Crux Cardinalis", 0.796, 0.331), ("Judas. The Silver Order has requested a", 0.771, 0.368),
    ("Promotion Missions", 0.474, 0.415), ("reassessment of your ship's Chaos operation", 0.788, 0.403),
    ("capabilities. If you pass the evaluation, you will be", 0.804, 0.437), ("granted the title of [Veteran Captain].", 0.761, 0.469),
    ("Requires Lv.3", 0.573, 0.529), ("Reward", 0.665, 0.731), ("500", 0.677, 0.854), ("20", 0.739, 0.854), ("5", 0.803, 0.853),
    ("48,000", 0.907, 0.854), ("18/18", 0.359, 0.931), ("NORMAL", 0.523, 0.932), ("进入", 0.817, 0.931),
)
DETAIL_PROMOTION_AGAIN = tuple({"Requires Lv.3": ("Requires Lv. 3", 0.572, 0.527), "500": ("500", 0.678, 0.854)}.get(box[0], box)
                               for box in DETAIL_PROMOTION)
# Where the Promotion card's play arrow would sit on that list in view, beside its caption. Synthetic: the account's card
# needs Lv. 30, so no capture shows it open.
PROMOTION_ARROW = (0.620, 0.505)
# B1's result.
RESULT_B1 = (
    ("Lv.06", 0.61, 0.114), ("+400", 0.868, 0.122), ("(800/1500)", 0.931, 0.122), ("MVP", 0.087, 0.2),
    ("Chapter 1. Black Rose", 0.713, 0.238), ("B1 Battle Missions", 0.693, 0.272), ("Win the battle", 0.662, 0.357),
    ("Win the battle within 15 turns", 0.71, 0.43), ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.606, 0.626),
    ("45", 0.615, 0.746), ("36,000", 0.779, 0.746), ("Next Mission", 0.693, 0.918), ("确认", 0.917, 0.917),
)
# A story chapter's node panel: its Enter where a mission's detail has one, and the same play arrow on its node.
CHAPTER_NODE = (
    ("故事", 0.106, 0.047), ("Chapter 1", 0.418, 0.040), ("#08", 0.697, 0.176), ("I hear Rei has come back to us.", 0.739, 0.333),
    ("The Reason We Fight", 0.365, 0.436), ("#07", 0.032, 0.504), ("#08", 0.419, 0.504), ("Reward", 0.665, 0.731),
    ("28,000", 0.907, 0.854), ("进入", 0.817, 0.931),
)
NEXT_MISSION = (0.693, 0.918)
CONFIRM = (0.917, 0.917)

# Where each crop in `tests/images/` was cut from, as `(top, left)` pixels of a 1080p capture.
CROPS = {
    "mission_list_tutorial": (500, 0), "mission_list_b2": (500, 0), "mission_list_cleared": (500, 0), "mission_detail_b2": (500, 0),
    "team_battle_clean": (625, 0), "team_battle_dimmed": (625, 0), "mission_result_buttons": (940, 1080),
    "battle_auto_off": (0, 1344), "battle_auto_on": (0, 1344), "battle_auto_off_dark": (0, 1344), "battle_auto_on_dark": (0, 1344),
    "story_bar_off": (0, 1344), "mission_tabs_normal": (960, 0), "mission_tabs_tutorial": (960, 0), "mission_tabs_popup": (960, 0),
    "mission_detail_tabs": (960, 0), "mission_title_bar": (0, 0), "mission_title_tutorial": (0, 0),
    "story_hub_title_bar": (0, 0), "chapter_node_title_bar": (0, 0), "mission_list_ch4": (500, 0), "mission_tabs_ch4": (960, 0),
    "mission_detail_ch4_b1": (500, 0), "mission_detail_ch4_tabs": (960, 0), "mission_list_ch4_b1": (500, 0), "mission_tabs_ch4_b1": (960, 0),
    "mission_list_ch4_b2_covered": (470, 0), "mission_tabs_ch4_b2_covered": (960, 0), "mission_list_ch4_b2_locked_covered": (470, 0),
    "mission_detail_promotion_tabs": (960, 0), "mission_detail_promotion_again_tabs": (960, 0),
}
# The difficulty tabs under each list crop, NORMAL selected: plain, under the tutorial's dimming, and under a window. A
# detail's panel covers the HARD and ABYSS pills with its Enter, so only NORMAL's shows there.
TAB_ROWS = {"mission_list_tutorial": "mission_tabs_tutorial", "mission_list_b2": "mission_tabs_normal",
            "mission_list_cleared": "mission_tabs_normal", "mission_detail_b2": "mission_detail_tabs",
            "mission_list_ch4": "mission_tabs_ch4", "mission_detail_ch4_b1": "mission_detail_ch4_tabs",
            "mission_list_ch4_b1": "mission_tabs_ch4_b1", "mission_list_ch4_b2_covered": "mission_tabs_ch4_b2_covered"}
ONLY_ENTER = (("进入", 0.817, 0.931),)
# Each tab's pill as pixel x ranges of equal width, centred on its caption.
PILLS = {"NORMAL": (830, 1175), "HARD": (1178, 1523), "ABYSS": (1523, 1868)}
TABS_TOP, TABS_BOTTOM = 960, 1060
# Each formation slot's column in the formation bands, as pixel x ranges, for blanking one out.
SLOT_COLUMNS = ((0, 307), (326, 710), (730, 1114))
# The arrows on the two lists, read off the captures.
B1_ARROW = (0.581, 0.505)
B2_ARROW = (0.579, 0.505)
CH4_B1_ARROW = (0.581, 0.504)
LIVE_CH4_B1_ARROW = (0.462, 0.504)
ENTER = (0.817, 0.931)
# Chapter 3's list on HARD where OCR read the HARD caption as `NORMAL` and missed the other two: one caption alone puts
# the bar where Chapter 4 has it, so it must not move the pills it did not read.
LIST_B2_HARD_AS_NORMAL = tuple(("NORMAL", x, y) if name == "HARD" else (name, x, y)
                               for name, x, y in LIST_B2 if name not in ("NORMAL", "ABYSS"))
# Where Auto sits on a Battle Mission's bar.
BATTLE_AUTO = (0.830, 0.052)


def frame_with(*crops, empty=()):
    """Put crops of a capture back into an otherwise black frame.

    Args:
        *crops: Base names of crops in `tests/images/`, keys of `CROPS`.
        empty: Indexes of formation slots to paint over with the formation's grey, as a card with no level plate.

    Returns:
        A `(height, width, 3)` BGR array.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    for crop in crops + tuple(TAB_ROWS[crop] for crop in crops if crop in TAB_ROWS):
        patch = cv2.imread(str(IMAGES / f"{crop}.png"))
        top, left = CROPS[crop]
        frame[top:top + patch.shape[0], left:left + patch.shape[1]] = patch
        for slot in empty:
            start, end = SLOT_COLUMNS[slot]
            frame[top:top + patch.shape[0], start:end] = (52, 52, 52)
    return frame


def pills_moved(frame, source, target, swap=True):
    """Paint one tab's pill over another's, as a list on a tab no capture shows.

    Synthetic: HARD and ABYSS are locked on the account the captures come from, so no capture has them selected.
    Swapping NORMAL's selected pill with theirs draws them the way the game draws NORMAL selected.

    Args:
        frame: A frame whose tab row came from a capture.
        source: The pill to copy, such as "NORMAL".
        target: The pill to paint over.
        swap: Whether `target`'s pill goes to `source`'s place in turn, or `source` keeps its own.

    Returns:
        A copy of the frame with the pills moved.
    """
    frame = frame.copy()
    (from_left, from_right), (to_left, to_right) = PILLS[source], PILLS[target]
    moved = frame[TABS_TOP:TABS_BOTTOM, from_left:from_right].copy()
    if swap:
        frame[TABS_TOP:TABS_BOTTOM, from_left:from_right] = frame[TABS_TOP:TABS_BOTTOM, to_left:to_right]
    frame[TABS_TOP:TABS_BOTTOM, to_left:to_right] = moved
    return frame


def detail_on(tab):
    """Draw B2's detail as the game would on HARD or ABYSS.

    Synthetic like `pills_moved`: the panel keeps covering the HARD and ABYSS pills, and NORMAL's place gets the list's
    unselected pill of `tab`, so no pill reads selected.

    Args:
        tab: "HARD" or "ABYSS".

    Returns:
        A `(height, width, 3)` BGR array.
    """
    frame = frame_with("mission_detail_b2")
    row = frame_with("mission_tabs_normal")
    (left, right), (from_left, from_right) = PILLS["NORMAL"], PILLS[tab]
    frame[TABS_TOP:TABS_BOTTOM, left:right] = row[TABS_TOP:TABS_BOTTOM, from_left:from_right]
    return frame


def titled(frame, bar="mission_title_bar"):
    """Paint a title bar into a frame's top left corner, which the other crops leave black.

    Args:
        frame: The frame to paint on.
        bar: The bar's crop, such as "story_hub_title_bar".

    Returns:
        A copy with the bar drawn.
    """
    frame = frame.copy()
    patch = cv2.imread(str(IMAGES / f"{bar}.png"))
    frame[:patch.shape[0], :patch.shape[1]] = patch
    return frame


def dimmed(frame, factor):
    """Darken a frame the way the tutorial's hint does, only further.

    Args:
        frame: The frame to darken.
        factor: The share of its brightness left, such as 0.1.

    Returns:
        A darkened copy.
    """
    return (frame.astype(np.float32) * factor).astype(np.uint8)


def without_tabs(frame, pill=None):
    """Black out a frame's tab row, or one pill of it.

    Args:
        frame: A frame with a tab row.
        pill: The one pill to black out, such as "HARD", or None for the whole row.

    Returns:
        A copy with nothing drawn there.
    """
    frame = frame.copy()
    left, right = PILLS[pill] if pill else (0, WIDTH)
    frame[TABS_TOP:TABS_BOTTOM, left:right] = 0
    return frame


def replaced(texts, old, new):
    """Swap one box's text.

    Args:
        texts: `(name, x, y)` triples.
        old: The text to replace.
        new: What to put in its place, or None to drop the box.

    Returns:
        The triples with that box changed.
    """
    return tuple((new, x, y) if name == old else (name, x, y) for name, x, y in texts if not (name == old and new is None))


class StoryMode:
    """Story mode as its handlers see it: the screen, the input it sends, and its start and stop."""

    width, height = WIDTH, HEIGHT
    name = "StoryMode"

    def __init__(self):
        self.enabled = True
        self.all_texts = []
        self.frame = None
        self.config = {}
        self.taps = []
        self.logged = []
        self.notifications = []

    def show(self, texts, frame=None):
        """Put a screen in front of Story.

        Args:
            texts: `(name, x, y)` triples, placed as fractions of the screen.
            frame: The capture, or None.

        Returns:
            Story.
        """
        self.all_texts = [FakeBox(name, x, y) for name, x, y in texts]
        # OCR places its boxes on whole pixels, which upstream slices the frame with.
        for box in self.all_texts:
            box.x, box.y = round(box.x), round(box.y)
        self.frame = frame
        return self

    def move_relative(self, x, y):
        pass

    def sleep(self, seconds):
        pass

    def click(self, x, y, after_sleep=0):
        self.taps.append((x, y))

    def click_box(self, box):
        self.taps.append(((box.x + box.width / 2) / self.width, (box.y + box.height / 2) / self.height))

    def find_feature(self, *args, **kwargs):
        return []

    def find_one(self, *args, **kwargs):
        return None

    def box_of_screen(self, *args, **kwargs):
        return None

    def _disable(self):
        self.enabled = False

    # As `apply` wraps `BaseTask.disable` in the app.
    disable = forgetting(battle_missions.MARKS, _disable)

    def log_info(self, message, notify=False):
        self.logged.append(message)

    def notification(self, message, title=None, error=False, tray=False, **kwargs):
        self.notifications.append(message)


class Clocked(unittest.TestCase):
    """Runs Story on a clock the test moves, a second per pass as the app's run loop does."""

    def setUp(self):
        self.now = START
        patcher = mock.patch.object(battle_missions.time, "monotonic", lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.saved = Path(folder.name) / "unknown"
        saving = mock.patch.object(battle_missions, "SAVED_FOLDER", self.saved)
        saving.start()
        self.addCleanup(saving.stop)
        self.story = StoryMode()

    def passes(self, handler, texts, frame, count):
        """Show the same screen for several passes and run one handler on each.

        Args:
            handler: The handler under test.
            texts: The screen's boxes.
            frame: The screen's pixels.
            count: How many passes.

        Returns:
            What the handler answered on each pass.
        """
        answers = []
        for _ in range(count):
            if not self.story.enabled:
                break
            answers.append(handler(self.story.show(texts, frame)))
            self.now += 1
        return answers

    def assertTappedAt(self, point):
        self.assertEqual(1, len(self.story.taps))
        self.assertAlmostEqual(point[0], self.story.taps[0][0], delta=0.01)
        self.assertAlmostEqual(point[1], self.story.taps[0][1], delta=0.01)


class TestHub(Clocked):

    def test_the_hub_opens_battle_missions(self):
        self.assertTrue(battle_missions.handle_story_hub(self.story.show(HUB)))
        self.assertTappedAt((0.713, 0.773))
        self.assertTrue(self.story.enabled)

    def test_only_the_hub_is_tapped(self):
        """Without the hub's title or its card, and on every other screen, the hub tap declines."""
        for name, texts in (("no title", replaced(HUB, "故事", None)), ("no card", replaced(HUB, "Battle Missions", None)),
                            ("list", LIST_B2), ("detail", DETAIL_B2), ("formation", FORMATION_B2), ("result", RESULT_B1),
                            ("lock", LOCKED_B4)):
            with self.subTest(screen=name):
                self.assertFalse(battle_missions.handle_story_hub(self.story.show(texts)))
        self.assertEqual([], self.story.taps)

    def test_a_hub_that_does_not_open_the_list_stops_story(self):
        taps = battle_missions.HUB_TAPS
        self.assertEqual([True] * (taps + 1), self.passes(battle_missions.handle_story_hub, HUB, None, taps + 1))
        self.assertEqual(taps, len(self.story.taps))
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.HUB_STOP.format(taps=taps)], self.story.notifications)

    def test_reaching_the_list_resets_the_hub_count(self):
        for _ in range(battle_missions.HUB_TAPS):
            self.assertTrue(battle_missions.handle_story_hub(self.story.show(HUB)))
        battle_missions.handle_mission_list(self.story.show(LIST_B2, frame_with("mission_list_b2")))
        self.assertTrue(battle_missions.handle_story_hub(self.story.show(HUB)))
        self.assertTrue(self.story.enabled)
        self.assertEqual(battle_missions.HUB_TAPS + 1, len(self.story.taps))


class TestList(Clocked):

    def test_story_starts_the_card_with_the_arrow_once_the_list_has_settled(self):
        for name, texts, crop, arrow, mission in (("tutorial", LIST_TUTORIAL, "mission_list_tutorial", B1_ARROW, "B1"),
                                                  ("after B1", LIST_B2, "mission_list_b2", B2_ARROW, "B2")):
            with self.subTest(screen=name):
                self.setUp()
                answers = self.passes(battle_missions.handle_mission_list, texts, frame_with(crop), 3)
                self.assertEqual([True, True, True], answers)
                self.assertTappedAt(arrow)
                self.assertEqual({mission: 1}, vars(self.story)[battle_missions.STARTS])
                self.assertTrue(self.story.enabled)

    def test_nothing_is_tapped_before_the_list_has_held_still(self):
        """A list still scrolling to the next card reads differently from pass to pass."""
        frame = frame_with("mission_list_b2")
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 2)
        self.assertEqual([], self.story.taps)
        self.passes(battle_missions.handle_mission_list, LIST_CLEARED, frame_with("mission_list_cleared"), 2)
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 2)
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)

    def test_a_reading_left_for_a_while_starts_over(self):
        frame = frame_with("mission_list_b2")
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 2)
        self.now += battle_missions.GAP + 1
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 1)
        self.assertEqual([], self.story.taps)

    def test_a_list_with_no_open_card_stops_story_and_names_the_cards(self):
        answers = self.passes(battle_missions.handle_mission_list, LIST_CLEARED, frame_with("mission_list_cleared"), 5)
        self.assertEqual([True, True, True], answers)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertIn("no open mission is left on the list (cards read: B3, B4, B5)", self.story.notifications[0])

    def test_a_mission_is_started_twice_at_most(self):
        """The second start is the one retry after a loss; the third stops."""
        frame = frame_with("mission_list_b2")
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 3)
        self.now += battle_missions.GAP + 1
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 3)
        self.assertEqual(2, len(self.story.taps))
        self.now += battle_missions.GAP + 1
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 5)
        self.assertEqual(2, len(self.story.taps))
        self.assertFalse(self.story.enabled)
        self.assertIn("B2 was started 2 times this run and is still open", self.story.notifications[0])
        # A start whose detail ignored Enter and was closed again ran no fight, so the stop does not claim one was lost.
        self.assertIn("its fight was likely lost or did not begin. Strengthen the team or check the game",
                      self.story.notifications[0])

    def test_a_card_not_labelled_b1_to_b6_is_left_alone(self):
        frame = frame_with("mission_list_b2")
        for name, texts, says in (("promotion", replaced(LIST_B2, "B2", "Promotion"), "reads 'Promotion'"),
                                  ("B7", replaced(LIST_B2, "B2", "B7"), "reads 'B7'"),
                                  ("unread", replaced(LIST_B2, "B2", None), "has no label Story could read")):
            with self.subTest(card=name):
                self.setUp()
                self.passes(battle_missions.handle_mission_list, texts, frame, 5)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertIn(says, self.story.notifications[0])
                self.assertIn("may be the Promotion Mission", self.story.notifications[0])

    def test_a_detail_open_over_the_list_is_left_to_enter(self):
        """The detail keeps the list's title, tab and B2's arrow; its Enter is `handle_enter`'s."""
        answers = self.passes(battle_missions.handle_mission_list, DETAIL_B2, frame_with("mission_detail_b2"), 4)
        self.assertEqual([False] * 4, answers)
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)

    def test_screens_that_are_not_the_list_are_declined(self):
        frame = frame_with("mission_list_b2")
        for name, texts in (("no title", replaced(LIST_B2, "Battle Missions", None)), ("no tab", replaced(LIST_B2, "NORMAL", None)),
                            ("hub", HUB), ("formation", FORMATION_B2), ("result", RESULT_B1)):
            with self.subTest(screen=name):
                self.assertEqual([False] * 3, self.passes(battle_missions.handle_mission_list, texts, frame, 3))
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)

    def test_labels_read_with_the_arrow_or_spaces_name_their_mission(self):
        for name, mission in (("B1I", "B1"), ("B 2", "B2"), ("b6", "B6"), ("B11", "B1"), ("B0", None), ("B7", None),
                              ("Promotion", None), ("", None), ("Battle Missions", None)):
            with self.subTest(label=name):
                self.assertEqual(mission, battle_missions.mission_of(name))

    def test_a_stop_ends_the_run_and_the_next_run_counts_afresh(self):
        frame = frame_with("mission_list_b2")
        self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 3)
        self.story.disable()
        for mark in battle_missions.MARKS:
            self.assertNotIn(mark, vars(self.story))

    def test_a_window_over_the_list_is_named_when_no_card_reads(self):
        answers = self.passes(battle_missions.handle_mission_list, LIST_POPUP, frame_with("mission_tabs_popup"), 5)
        self.assertEqual([True, True, True], answers)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertEqual(["Battle Missions: a window covers the list (A Promise Renewed; You can progress through a new story.; "
                          "Proceed with Tutorial), so no card could be read. Story stopped."], self.story.notifications)

    def test_a_list_that_reads_its_cards_is_not_taken_for_a_window(self):
        """A stray line read in the middle of the list leaves the stop naming the cards it read."""
        texts = LIST_CLEARED + (("Chapter 1 complete", 0.500, 0.650),)
        self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_cleared"), 5)
        self.assertFalse(self.story.enabled)
        self.assertIn("no open mission is left on the list (cards read: B3, B4, B5)", self.story.notifications[0])

    def test_the_stop_names_a_promotion_mission_the_list_shows(self):
        """Story never plays it, so the player learns it is theirs, and the stop says nothing about whether it is open."""
        for name, texts, cards, note in (
                ("at the edge", LIST_PROMOTION_EDGE, "B4, B5, B6", "A Promotion Mission is on the list."),
                ("in view", LIST_PROMOTION, "none", "A Promotion Mission is on the list (Requires Lv. 30).")):
            with self.subTest(list=name):
                self.setUp()
                self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_cleared"), 5)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertEqual([f"Battle Missions: no open mission is left on the list (cards read: {cards}). The rest are "
                                  f"cleared or locked. {note} Story does not play it, so it is left to you. Story stopped."],
                                 self.story.notifications)

    def test_a_cleared_or_missing_promotion_mission_is_not_named(self):
        without = tuple(box for box in LIST_PROMOTION_EDGE if box[0] not in ("Promotion", "Missions"))
        for name, texts, cards in (("complete", LIST_PROMOTION_COMPLETE, "none"), ("none on the list", without, "B4, B5, B6"),
                                   ("chapter 1", LIST_CLEARED, "B3, B4, B5")):
            with self.subTest(list=name):
                self.setUp()
                self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_cleared"), 5)
                self.assertFalse(self.story.enabled)
                self.assertEqual([f"Battle Missions: no open mission is left on the list (cards read: {cards}). The rest are "
                                  "cleared or locked. Story stopped."], self.story.notifications)

    def test_a_cleared_promotion_caption_read_as_two_boxes_is_not_taken_for_a_window(self):
        texts = replaced(LIST_PROMOTION_COMPLETE, "Promotion complete", None) + (("Promotion", 0.455, 0.416), ("complete", 0.515, 0.416))
        self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_cleared"), 5)
        self.assertFalse(self.story.enabled)
        self.assertEqual(["Battle Missions: no open mission is left on the list (cards read: none). The rest are cleared or locked. "
                          "Story stopped."], self.story.notifications)

    def test_a_list_whose_labels_do_not_read_is_not_taken_for_a_window(self):
        """Its card captions, the one-letter marks and the star rows sit where a window would write."""
        texts = tuple(box for box in LIST_B2 if box[0] not in ("B1", "B2", "B3"))
        self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_cleared"), 5)
        self.assertFalse(self.story.enabled)
        self.assertIn("no open mission is left on the list (cards read: none)", self.story.notifications[0])

    def test_no_open_mission_reads_done_while_a_window_over_the_list_reads_failed(self):
        def stamped(task):
            task.info = {}
            task.start_time = START
            task.executor = types.SimpleNamespace(is_executor_thread=lambda: True)
            task.info_set = lambda key, value: task.info.__setitem__(key, value)
            orig = task.disable
            wrapped = dashboard.stamping_elapsed(lambda running: orig(), lambda _: "stamped")
            task.disable = lambda: wrapped(task)
            return task

        stamped(self.story)
        self.passes(battle_missions.handle_mission_list, LIST_CLEARED, frame_with("mission_list_cleared"), 5)
        self.assertFalse(self.story.enabled)
        self.assertEqual(1, len(self.story.notifications))
        self.assertEqual("Done in stamped", self.story.info[dashboard.RESULT])

        self.story = stamped(StoryMode())
        self.passes(battle_missions.handle_mission_list, LIST_POPUP, frame_with("mission_tabs_popup"), 5)
        self.assertFalse(self.story.enabled)
        self.assertEqual(1, len(self.story.notifications))
        self.assertIn("a window covers the list", self.story.notifications[0])
        self.assertEqual(["Failed in stamped", self.story.notifications[0]], self.story.info[dashboard.RESULT].splitlines())


class TestTabs(Clocked):
    """Story plays the NORMAL tab only, and stops on any other or on a tab row it cannot read."""

    def test_the_selected_tab_is_read_off_its_pill(self):
        normal = frame_with("mission_list_b2")
        for name, frame, tab in (("NORMAL", normal, "NORMAL"), ("NORMAL dimmed", frame_with("mission_list_tutorial"), "NORMAL"),
                                 ("NORMAL under a window", frame_with("mission_tabs_popup"), "NORMAL"),
                                 ("HARD", pills_moved(normal, "NORMAL", "HARD"), "HARD"),
                                 ("ABYSS", pills_moved(normal, "NORMAL", "ABYSS"), "ABYSS"),
                                 ("HARD dimmed", pills_moved(frame_with("mission_list_tutorial"), "NORMAL", "HARD"), "HARD"),
                                 ("none selected", pills_moved(normal, "HARD", "NORMAL", swap=False), None),
                                 ("two selected", pills_moved(normal, "NORMAL", "HARD", swap=False), None),
                                 ("HARD pill blacked out", without_tabs(normal, "HARD"), None),
                                 ("tab row blacked out", without_tabs(normal), None), ("black", np.zeros_like(normal), None),
                                 ("detail", frame_with("mission_detail_b2"), "NORMAL"), ("detail on HARD", detail_on("HARD"), None),
                                 ("detail on ABYSS", detail_on("ABYSS"), None),
                                 ("HARD dimmed to 10%", dimmed(pills_moved(normal, "NORMAL", "HARD"), 0.1), None),
                                 ("no frame", None, None)):
            with self.subTest(tabs=name):
                self.assertEqual(tab, battle_missions.selected_tab(self.story.show(()), frame))

    def test_a_list_on_hard_or_abyss_stops_story_with_nothing_pressed(self):
        """B2's arrow and label are on the list, so only the tab keeps Story from starting it."""
        for tab in ("HARD", "ABYSS"):
            with self.subTest(tab=tab):
                self.setUp()
                frame = pills_moved(frame_with("mission_list_b2"), "NORMAL", tab)
                answers = self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 5)
                self.assertEqual([True, True, True], answers)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertEqual([f"Battle Missions: the {tab} tab is selected and Story plays NORMAL only, so it stopped. "
                                  "Select NORMAL, then start Story again."], self.story.notifications)
                self.assertNotIn(battle_missions.STARTS, vars(self.story))

    def test_a_tab_row_story_cannot_read_stops_story_with_nothing_pressed(self):
        normal = frame_with("mission_list_b2")
        for name, frame in (("none selected", pills_moved(normal, "HARD", "NORMAL", swap=False)),
                            ("two selected", pills_moved(normal, "NORMAL", "HARD", swap=False)),
                            ("tab row blacked out", without_tabs(normal))):
            with self.subTest(tabs=name):
                self.setUp()
                self.passes(battle_missions.handle_mission_list, LIST_B2, frame, 5)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])

    def test_a_tab_read_for_a_moment_does_not_stop_story(self):
        """A reading of another tab that does not hold, as on a list still fading in, never stops Story."""
        normal = frame_with("mission_list_b2")
        self.passes(battle_missions.handle_mission_list, LIST_B2, pills_moved(normal, "NORMAL", "HARD"), 2)
        self.passes(battle_missions.handle_mission_list, LIST_B2, normal, 3)
        self.assertTrue(self.story.enabled)
        self.assertTappedAt(B2_ARROW)


class TestOffNormal(Clocked):
    """A list or detail on another tab is held and stopped even on a pass where OCR misses the list's title or caption."""

    def off_normal(self, crop, tab):
        frame = frame_with(crop)
        return without_tabs(frame) if tab is None else pills_moved(frame, "NORMAL", tab)

    def detail_off_normal(self, tab):
        return without_tabs(frame_with("mission_detail_b2")) if tab is None else detail_on(tab)

    def assertClosedThenStopped(self, answers):
        """A detail whose tab does not read is closed by its X twice, then Story stops with Enter never pressed."""
        self.assertTrue(all(answers))
        self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES,
                         [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
        self.story.taps = []
        self.assertStoppedOn(None, [True])

    def assertStoppedOn(self, tab, answers):
        self.assertTrue(all(answers))
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        if tab is None:
            self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])
        else:
            self.assertEqual([f"Battle Missions: the {tab} tab is selected and Story plays NORMAL only, so it stopped. "
                              "Select NORMAL, then start Story again."], self.story.notifications)

    def test_a_list_pass_ocr_did_not_fully_read_is_held_and_stopped_off_normal(self):
        for tab in ("HARD", "ABYSS", None):
            for name, texts in (("title missed", replaced(LIST_B2, "Battle Missions", None)),
                                ("NORMAL caption missed", replaced(LIST_B2, "NORMAL", None)),
                                ("only HARD read", (("HARD", 0.703, 0.932),)), ("only ABYSS read", (("ABYSS", 0.883, 0.932),))):
                with self.subTest(tab=tab, texts=name):
                    self.setUp()
                    answers = self.passes(battle_missions.handle_list_off_normal, texts, self.off_normal("mission_list_b2", tab), 5)
                    self.assertStoppedOn(tab, answers)

    def test_a_list_on_hard_or_abyss_with_no_line_read_is_known_by_its_arrow(self):
        for tab in ("HARD", "ABYSS"):
            with self.subTest(tab=tab):
                self.setUp()
                answers = self.passes(battle_missions.handle_list_off_normal, (), self.off_normal("mission_list_b2", tab), 5)
                self.assertStoppedOn(tab, answers)

    def test_a_list_off_normal_with_no_line_and_no_tab_read_is_known_by_its_title(self):
        normal = frame_with("mission_list_b2")
        for name, frame in (("tab row unreadable", titled(without_tabs(normal))),
                            ("HARD dimmed to 10%", dimmed(titled(pills_moved(normal, "NORMAL", "HARD")), 0.1)),
                            ("tutorial", titled(without_tabs(frame_with("mission_list_tutorial")), "mission_title_tutorial"))):
            with self.subTest(screen=name):
                self.setUp()
                self.assertIsNone(battle_missions.selected_tab(self.story.show(()), frame))
                self.assertStoppedOn(None, self.passes(battle_missions.handle_list_off_normal, (), frame, 5))

    def test_a_detail_off_normal_is_held_closed_and_stopped_before_enter(self):
        """The panel covers the HARD and ABYSS pills, so a detail on either reads as no tab at all."""
        for tab in ("HARD", "ABYSS", None):
            for name, texts in (("read", DETAIL_B2), ("title missed", replaced(DETAIL_B2, "Battle Missions", None)),
                                ("NORMAL caption missed", replaced(DETAIL_B2, "NORMAL", None))):
                with self.subTest(tab=tab, texts=name):
                    self.setUp()
                    answers = self.passes(battle_missions.handle_detail_off_normal, texts, self.detail_off_normal(tab), 15)
                    self.assertClosedThenStopped(answers)

    def test_a_detail_off_normal_with_only_enter_read_is_held_and_stopped_with_nothing_pressed(self):
        """Its title shows, but with nothing read beside Enter it is held like any such screen, so a title that shows on
        some passes and not on others reads the same either way."""
        for name, frame in (("HARD", titled(detail_on("HARD"))), ("ABYSS", titled(detail_on("ABYSS"))),
                            ("no tab read", titled(self.detail_off_normal(None))),
                            ("HARD dimmed to 10%", dimmed(titled(detail_on("HARD")), 0.1)),
                            ("HARD under the tutorial's title", titled(detail_on("HARD"), "mission_title_tutorial"))):
            with self.subTest(screen=name):
                self.setUp()
                answers = self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, frame, 15)
                self.assertTrue(all(answers))
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_an_enter_read_alone_over_a_title_that_comes_and_goes_still_stops_story(self):
        frames = (titled(detail_on("HARD")), np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8))
        answers = []
        for index in range(40):
            if not self.story.enabled:
                break
            answers.append(battle_missions.handle_detail_off_normal(self.story.show(ONLY_ENTER, frames[index % 2])))
            self.now += 1
        self.assertTrue(all(answers))
        self.assertLess(len(answers), 10)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_an_enter_read_with_stray_marks_alone_is_held_and_stops_story(self):
        """Upstream presses Enter once the marks are stripped, so the hold must strip them as well."""
        for name in ("进·入", "进入!", " 进入 "):
            with self.subTest(enter=name):
                self.setUp()
                answers = self.passes(battle_missions.handle_detail_off_normal, ((name, 0.817, 0.931),),
                                      np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8), 5)
                self.assertTrue(all(answers))
                self.assertEqual([], self.story.taps)
                self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_a_lone_enter_stop_saves_its_frame_and_ocr(self):
        frame = titled(detail_on("HARD"))
        self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, frame, 5)
        self.assertFalse(self.story.enabled)
        saved = sorted(path.name for path in self.saved.iterdir())
        self.assertEqual(2, len(saved))
        png, texts = (self.saved / name for name in saved)
        self.assertTrue(png.name.endswith("_story_lone_enter.png"))
        self.assertTrue(texts.name.endswith("_story_lone_enter.texts.json"))
        self.assertTrue(np.array_equal(frame, cv2.imread(str(png))))
        self.assertEqual([{"text": "进入", "x": 0.817, "y": 0.931}], json.loads(texts.read_text(encoding="utf-8")))

    def test_a_lone_enter_stop_that_cannot_save_still_stops_and_leaves_no_file(self):
        with mock.patch.object(Path, "write_bytes", side_effect=OSError("disk full")):
            self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, titled(detail_on("HARD")), 5)
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)
        self.assertEqual([], list(self.saved.iterdir()) if self.saved.exists() else [])

    def test_the_title_image_marks_battle_missions_off_normal_only(self):
        normal = frame_with("mission_list_b2")
        for name, frame, tab, marked in (
                ("list, no tab read", titled(without_tabs(normal)), None, True),
                ("list on HARD", titled(pills_moved(normal, "NORMAL", "HARD")), "HARD", True),
                ("tutorial list", titled(without_tabs(normal), "mission_title_tutorial"), None, True),
                ("list on NORMAL", titled(normal), "NORMAL", False),
                ("Story hub", titled(without_tabs(normal), "story_hub_title_bar"), None, False),
                ("chapter node", titled(without_tabs(normal), "chapter_node_title_bar"), None, False),
                ("no title", without_tabs(normal), None, False), ("no frame", None, None, False)):
            with self.subTest(screen=name):
                self.assertEqual(marked, battle_missions.mission_screen(self.story.show(()), frame, tab))

    def test_normal_is_left_as_it_was(self):
        list_b2, detail = frame_with("mission_list_b2"), frame_with("mission_detail_b2")
        for name, handler, texts, frame in (
                ("list, title missed", battle_missions.handle_list_off_normal, replaced(LIST_B2, "Battle Missions", None),
                 list_b2),
                ("list, caption missed", battle_missions.handle_list_off_normal, replaced(LIST_B2, "NORMAL", None), list_b2),
                ("list, dimmed", battle_missions.handle_list_off_normal, replaced(LIST_TUTORIAL, "NORMAL", None),
                 frame_with("mission_list_tutorial")),
                ("list, no line read, title shown", battle_missions.handle_list_off_normal, (), titled(list_b2)),
                ("detail", battle_missions.handle_detail_off_normal, DETAIL_B2, detail),
                ("detail, only Enter read, title shown", battle_missions.handle_detail_off_normal, ONLY_ENTER, titled(detail))):
            with self.subTest(screen=name):
                self.assertEqual([False] * 3, self.passes(handler, texts, frame, 3))
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)

    def test_screens_that_are_not_battle_missions_are_declined(self):
        """A chapter node shows the same arrow and Enter, and lobby, Chaos and rescue screens read as HARD or ABYSS."""
        unreadable = without_tabs(frame_with("mission_list_b2"))
        hard_row = pills_moved(frame_with("mission_tabs_normal"), "NORMAL", "HARD")
        for name, texts, frame in (("chapter node", CHAPTER_NODE, unreadable), ("HARD read, no arrow", HUB, hard_row),
                                   ("formation", FORMATION_B2, hard_row), ("result", RESULT_B1, hard_row),
                                   ("chapter node, its title shown", CHAPTER_NODE, titled(unreadable, "chapter_node_title_bar")),
                                   ("Story hub, no line read", (), titled(unreadable, "story_hub_title_bar"))):
            for handler in (battle_missions.handle_list_off_normal, battle_missions.handle_detail_off_normal):
                with self.subTest(screen=name, handler=handler.__name__):
                    self.assertEqual([False] * 3, self.passes(handler, texts, frame, 3))
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)

    def test_an_enter_read_with_nothing_else_is_held_and_stops_story_once_that_holds(self):
        """Whose Enter it is cannot be told: a chapter node's, or a mission detail's whose title, tab and panel all
        missed. A pass that reads more lets it through."""
        unreadable = without_tabs(frame_with("mission_list_b2"))
        for name, frame in (("blank", np.zeros_like(unreadable)), ("chapter node's title", titled(unreadable, "chapter_node_title_bar")),
                            ("Story hub's title", titled(unreadable, "story_hub_title_bar"))):
            with self.subTest(screen=name):
                self.setUp()
                answers = self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, frame, 2)
                self.assertEqual([True, True], answers)
                self.assertTrue(self.story.enabled)
                self.assertEqual([False], self.passes(battle_missions.handle_detail_off_normal, CHAPTER_NODE, frame, 1))
                # The pass that read more starts the count over.
                self.assertEqual([True, True], self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, frame, 2))
                self.assertTrue(self.story.enabled)
                answers = self.passes(battle_missions.handle_detail_off_normal, ONLY_ENTER, frame, 5)
                self.assertTrue(all(answers))
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_a_detail_without_enter_is_left_to_the_list(self):
        texts = replaced(DETAIL_B2, "进入", None)
        frame = titled(detail_on("HARD"))
        self.assertEqual([False] * 3, self.passes(battle_missions.handle_detail_off_normal, texts, frame, 3))

    def test_a_reading_that_gives_way_to_normal_counts_afresh(self):
        """A detail still fading in reads no tab for a moment; once NORMAL reads, a later moment like it starts over."""
        normal = frame_with("mission_detail_b2")
        self.passes(battle_missions.handle_detail_off_normal, DETAIL_B2, without_tabs(normal), 2)
        self.passes(battle_missions.handle_detail_off_normal, DETAIL_B2, normal, 1)
        self.assertEqual([True], self.passes(battle_missions.handle_detail_off_normal, DETAIL_B2, without_tabs(normal), 1))
        self.assertTrue(self.story.enabled)
        self.assertEqual([], self.story.taps)


class TestTabBars(Clocked):
    """Each pill is read under its own caption, however many tabs the chapter's bar has and wherever it sits."""

    def chapter_four(self, tab="NORMAL"):
        """Draw Chapter 4's list with `tab` selected.

        Synthetic for HARD, as in `pills_moved`: the bar's two pills sit where Chapter 3's HARD and ABYSS do, so swapping
        those draws HARD selected.
        """
        frame = frame_with("mission_list_ch4")
        return frame if tab == "NORMAL" else pills_moved(frame, "HARD", "ABYSS")

    def test_the_selected_tab_is_read_under_its_caption_on_bars_of_two_and_three(self):
        list_b2 = frame_with("mission_list_b2")
        for name, texts, frame, tab in (
                ("two tabs", LIST_CH4, self.chapter_four(), "NORMAL"),
                ("two tabs, HARD read as HAR", replaced(LIST_CH4, "HARD", "HAR"), self.chapter_four(), "NORMAL"),
                ("two tabs, only NORMAL read", replaced(LIST_CH4, "HARD", None), self.chapter_four(), None),
                ("two tabs, only HARD read", replaced(LIST_CH4, "NORMAL", None), self.chapter_four(), None),
                ("two tabs on HARD", LIST_CH4, self.chapter_four("HARD"), "HARD"),
                ("two tabs on HARD, only HARD read", replaced(LIST_CH4, "NORMAL", None), self.chapter_four("HARD"), None),
                ("three tabs", LIST_B2, list_b2, "NORMAL"),
                ("three tabs on HARD", LIST_B2, pills_moved(list_b2, "NORMAL", "HARD"), "HARD"),
                ("three tabs on ABYSS", replaced(LIST_B2, "NORMAL", None), pills_moved(list_b2, "NORMAL", "ABYSS"), "ABYSS"),
                ("three tabs dimmed", LIST_TUTORIAL, frame_with("mission_list_tutorial"), "NORMAL"),
                ("detail", DETAIL_B2, frame_with("mission_detail_b2"), "NORMAL")):
            with self.subTest(bar=name):
                self.assertEqual(tab, battle_missions.selected_tab(self.story.show(texts), frame))

    def test_captions_that_cannot_place_every_pill_read_no_tab(self):
        list_b2 = frame_with("mission_list_b2")
        for name, texts, frame in (
                ("three tabs on HARD, HARD read as a lone NORMAL", LIST_B2_HARD_AS_NORMAL,
                 pills_moved(list_b2, "NORMAL", "HARD")),
                ("HARD read past the right edge", (("NORMAL", 0.770, 0.933), ("HARD", 0.950, 0.932)), self.chapter_four()),
                ("ABYSS read past the right edge, two read pills left",
                 (("NORMAL", 0.629, 0.933), ("HARD", 0.810, 0.932), ("ABYSS", 0.990, 0.932)), self.chapter_four()),
                ("two tabs on HARD, a lone NORMAL far right", (("NORMAL", 0.880, 0.933),), self.chapter_four("HARD"))):
            with self.subTest(bar=name):
                self.assertIsNone(battle_missions.tab_pills(self.story.show(texts)))
                self.assertIsNone(battle_missions.selected_tab(self.story.show(texts), frame))

    def test_a_lone_misread_caption_on_a_hard_list_stops_story_with_nothing_pressed(self):
        self.passes(battle_missions.handle_mission_list, LIST_B2_HARD_AS_NORMAL,
                    pills_moved(frame_with("mission_list_b2"), "NORMAL", "HARD"), 5)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])

    def test_a_bar_of_two_has_no_abyss_pill(self):
        self.assertEqual(["NORMAL", "HARD"], [name for name, _, _ in battle_missions.tab_pills(self.story.show(LIST_CH4))])

    def test_chapter_fours_list_starts_b1(self):
        answers = self.passes(battle_missions.handle_mission_list, LIST_CH4, self.chapter_four(), 3)
        self.assertEqual([True, True, True], answers)
        self.assertTrue(self.story.enabled)
        self.assertTappedAt(CH4_B1_ARROW)
        self.assertEqual({"B1": 1}, vars(self.story)[battle_missions.STARTS])

    def test_chapter_fours_list_on_normal_is_not_held(self):
        for handler in (battle_missions.handle_list_off_normal, battle_missions.handle_detail_off_normal):
            with self.subTest(handler=handler.__name__):
                self.assertEqual([False] * 3, self.passes(handler, LIST_CH4, self.chapter_four(), 3))
        self.assertTrue(self.story.enabled)
        self.assertEqual([], self.story.taps)

    def test_chapter_fours_list_on_hard_stops_story_with_nothing_pressed(self):
        for name, handler, texts in (("list", battle_missions.handle_mission_list, LIST_CH4),
                                     ("list, title missed", battle_missions.handle_list_off_normal,
                                      replaced(LIST_CH4, "Battle Missions", None))):
            with self.subTest(screen=name):
                self.setUp()
                self.passes(handler, texts, self.chapter_four("HARD"), 5)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)
                self.assertEqual(["Battle Missions: the HARD tab is selected and Story plays NORMAL only, so it stopped. "
                                  "Select NORMAL, then start Story again."], self.story.notifications)

    def test_captions_that_disagree_on_where_the_bar_sits_stop_story_with_nothing_pressed(self):
        """NORMAL where Chapter 3 has it and HARD where Chapter 4 has it fit no bar, so no pill can be trusted."""
        texts = tuple((name, 0.882, y) if name == "HARD" else (name, x, y) for name, x, y in LIST_B2)
        self.assertIsNone(battle_missions.tab_pills(self.story.show(texts)))
        self.passes(battle_missions.handle_mission_list, texts, frame_with("mission_list_b2"), 5)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])

    def test_a_bar_of_two_with_no_caption_read_still_stops_story_with_nothing_pressed(self):
        """With no caption to place them by, the pills stay where Chapter 3 has them, and Chapter 4's NORMAL reads as no
        NORMAL there."""
        frame = titled(self.chapter_four())
        self.assertNotEqual("NORMAL", battle_missions.selected_tab(self.story.show(()), frame))
        answers = self.passes(battle_missions.handle_list_off_normal, (), frame, 5)
        self.assertTrue(all(answers))
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)


class TestStops(Clocked):

    def test_a_lock_popup_stops_story_with_its_unlock_text(self):
        self.assertTrue(battle_missions.handle_mission_stop(self.story.show(LOCKED_B4)))
        self.assertFalse(self.story.enabled)
        self.assertEqual(["Story stopped on a locked screen: Content locked (Clear Chapter 1, B3 Battle Missions; "
                          "Clear Story Act 1 - Chapter 1 #09 [Faded Memories])."], self.story.notifications)
        self.assertEqual([], self.story.taps)

    def test_the_lock_message_leaves_out_icons_read_as_text(self):
        self.assertTrue(battle_missions.handle_mission_stop(self.story.show(LOCKED_ABYSS)))
        self.assertEqual(["Story stopped on a locked screen: Content locked (Clear Chapter 3 Hard, B6 Battle Missions)."],
                         self.story.notifications)

    def test_content_locked_outside_the_popup_band_is_no_lock(self):
        """The popup's caption reads at y 0.401 and 0.446; the same words elsewhere, as on a tile, stop nothing."""
        for name, point in (("below", (0.502, 0.48)), ("above", (0.502, 0.28)), ("left", (0.15, 0.40)), ("right", (0.85, 0.40))):
            with self.subTest(place=name):
                self.assertFalse(battle_missions.handle_mission_stop(self.story.show((("Content locked",) + point,) + LIST_B2)))
        self.assertTrue(self.story.enabled)
        self.assertEqual([], self.story.notifications)

    def test_the_growth_tutorial_stops_story_and_skip_tutorial_is_never_pressed(self):
        self.assertTrue(battle_missions.handle_mission_stop(self.story.show(FORMATION_GROWTH, frame_with("team_battle_clean"))))
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.GROWTH_STOP], self.story.notifications)
        self.assertEqual([], self.story.taps)

    def test_ordinary_screens_pass_the_stops(self):
        for name, texts in (("hub", HUB), ("list", LIST_B2), ("detail", DETAIL_B2), ("formation", FORMATION_B2),
                            ("result", RESULT_B1)):
            with self.subTest(screen=name):
                self.assertFalse(battle_missions.handle_mission_stop(self.story.show(texts)))
        self.assertTrue(self.story.enabled)


class TestFormation(Clocked):

    def test_battle_mission_formations_count_as_full(self):
        for name, texts, crop in (("B2", FORMATION_B2, "team_battle_clean"), ("B1 dimmed", FORMATION_B1, "team_battle_dimmed")):
            with self.subTest(formation=name):
                self.assertFalse(story.handle_team_formation(self.story.show(texts, frame_with(crop))))
                self.assertTrue(self.story.enabled)

    def test_an_empty_slot_still_stops_story_once_the_reading_holds(self):
        texts = tuple(box for box in FORMATION_B2 if not (box[0] == "等级" and box[1] == 0.272))
        answers = self.passes(story.handle_team_formation, texts, frame_with("team_battle_clean", empty=(1,)), 6)
        self.assertEqual([True] * (int(story.SHORT_TEAM_SETTLE) + 1), answers)
        self.assertFalse(self.story.enabled)
        self.assertEqual([], self.story.taps)
        self.assertEqual(1, len(self.story.notifications))
        self.assertIn("Team Formation has 2 of 3 combatants", self.story.notifications[0])

    def test_a_team_read_short_while_it_loads_and_then_full_plays_on(self):
        """A team still loading reads short on its first pass."""
        loading = tuple(box for box in FORMATION_B2 if box[0] != "等级")
        self.assertEqual([True], self.passes(story.handle_team_formation, loading, None, 1))
        self.assertTrue(self.story.enabled)
        self.assertEqual([False] * 4, self.passes(story.handle_team_formation, FORMATION_B2, frame_with("team_battle_clean"), 4))
        self.assertTrue(self.story.enabled)
        self.assertEqual([], self.story.taps)
        self.assertEqual([], self.story.notifications)
        # A full reading in between starts the wait over.
        self.assertEqual([True] * 3, self.passes(story.handle_team_formation, loading, None, 3))
        self.assertTrue(self.story.enabled)


class TestBattleAuto(Clocked):

    def test_a_battle_missions_auto_is_turned_on_only_while_off(self):
        """It is drawn as crossed swords, which the dialogue's play icon does not match."""
        for crop, taps in (("battle_auto_off", 1), ("battle_auto_on", 0), ("battle_auto_off_dark", 1), ("battle_auto_on_dark", 0)):
            with self.subTest(crop=crop):
                self.story.taps.clear()
                self.assertTrue(story.turning_auto_on(lambda _: True)(self.story.show((), frame_with(crop))))
                self.assertEqual(taps, len(self.story.taps))
                for x, y in self.story.taps:
                    self.assertAlmostEqual(BATTLE_AUTO[0], x, delta=0.01)
                    self.assertAlmostEqual(BATTLE_AUTO[1], y, delta=0.02)

    def test_the_dialogue_icon_alone_misses_the_battle_missions_auto(self):
        self.assertIsNone(story.auto_off(frame_with("battle_auto_off")))
        self.assertIsNotNone(story.battle_auto_off(frame_with("battle_auto_off")))

    def test_off_the_battle_nothing_is_tapped(self):
        self.assertFalse(story.turning_auto_on(lambda _: False)(self.story.show((), frame_with("battle_auto_off"))))
        self.assertEqual([], self.story.taps)

    def test_the_battle_icon_does_not_match_the_dialogue_bar(self):
        """The dialogue bar keeps its own Auto and its own handler."""
        self.assertIsNone(story.button_off(frame_with("story_bar_off"), story.BATTLE_AUTO_IMAGE, story.AUTO_REGION))


def stand_in_story():
    """Build a copy of Story's own handler list under its module name, with the fork's handlers that matter here installed.

    Returns:
        The stand-in module.
    """
    module = types.ModuleType("utils_story")
    module.PAGE_HANDLERS = list(utils_story.PAGE_HANDLERS)
    return module


class StoryList(Clocked):
    """Runs Story's own handler list, with the missions installed into a copy of it."""

    def setUp(self):
        super().setUp()
        self.module = stand_in_story()
        held = sys.modules.get("utils_story")
        sys.modules["utils_story"] = self.module
        self.addCleanup(sys.modules.__setitem__, "utils_story", held)
        for _ in range(INSTALLS):
            battle_missions.install()

    def names(self):
        return [handler.__name__ for handler in self.module.PAGE_HANDLERS]

    def through_entrance(self, texts, frame):
        """Run Story's list up to its entrance tap once over a screen.

        In a full run other modules' installs put handlers behind the entrance that this stand-in Story cannot serve.

        Returns:
            The name of the handler that claimed the frame, or None.
        """
        self.story.show(texts, frame)
        self.now += 1
        for handler in self.module.PAGE_HANDLERS[:self.names().index(battle_missions.ENTRANCE) + 1]:
            if handler(self.story):
                return handler.__name__
        return None

    def with_arrow_feature(self, point):
        """Have upstream's `enterbattle` template find a play arrow, as it does on the list at 0.99.

        Args:
            point: The arrow's centre as screen fractions.
        """
        arrow = FakeBox("enterbattle", *point, width=30, height=37)
        arrow.confidence = 0.99
        self.story.find_feature = lambda feature_name=None, **kwargs: [arrow] if feature_name == "enterbattle" else []

    def one_pass(self, texts, frame=None):
        """Run Story's list once over a screen, as its run loop does.

        Args:
            texts: The screen's boxes.
            frame: The screen's pixels.

        Returns:
            The name of the handler that claimed the frame, or None.
        """
        self.story.show(texts, frame)
        self.now += 1
        for handler in self.module.PAGE_HANDLERS:
            if handler(self.story):
                return handler.__name__
        return None


class TestStoryList(StoryList):

    def test_each_handler_goes_in_once_where_it_must(self):
        names = self.names()
        for name in ("handle_mission_stop", "handle_story_hub", "handle_mission_list"):
            self.assertEqual(1, names.count(name))
        self.assertLess(names.index("handle_mission_stop"), names.index("handle_center_confirm"))
        self.assertLess(names.index("handle_mission_stop"), names.index("handle_close_page"))
        self.assertLess(names.index("handle_mission_list"), names.index("handle_enter_story_or_battle"))
        self.assertLess(names.index("handle_story_hub"), names.index("handle_enter_story_or_battle"))
        self.assertLess(names.index("handle_enter"), names.index("handle_mission_list"))
        self.assertEqual(1, names.count("handle_list_off_normal"))
        self.assertEqual(1, names.count("handle_detail_off_normal"))
        self.assertEqual(names.index("handle_mission_list") + 1, names.index("handle_list_off_normal"))
        self.assertEqual(names.index("handle_list_off_normal") + 1, names.index("handle_enter_story_or_battle"))
        self.assertEqual(names.index("handle_detail_off_normal") + 1, names.index("handle_enter"))

    def test_no_other_mode_gets_them(self):
        """Even a mode holding every handler they go in front of."""
        module = types.ModuleType("utils_sortie")
        module.PAGE_HANDLERS = [utils.handle_center_confirm, utils.handle_enter, utils_story.handle_enter_story_or_battle]
        # Taken back out afterwards when it was not loaded before, rather than left behind as None.
        with mock.patch.dict(sys.modules, {"utils_sortie": module}):
            battle_missions.install()
        self.assertEqual(["handle_center_confirm", "handle_enter", "handle_enter_story_or_battle"],
                         [handler.__name__ for handler in module.PAGE_HANDLERS])

    def test_the_result_goes_through_confirm_and_never_next_mission(self):
        self.assertEqual("handle_confirm", self.one_pass(RESULT_B1, frame_with("mission_result_buttons")))
        self.assertTappedAt(CONFIRM)
        self.assertNotAlmostEqual(NEXT_MISSION[0], self.story.taps[0][0], delta=0.1)

    def test_the_detail_and_formation_go_through_enter(self):
        for name, texts, crop in (("detail", DETAIL_B2, "mission_detail_b2"), ("formation", FORMATION_B2, "team_battle_clean")):
            with self.subTest(screen=name):
                self.story.taps.clear()
                self.assertEqual("handle_enter", self.one_pass(texts, frame_with(crop)))
                self.assertEqual(1, len(self.story.taps))

    def test_a_lock_popup_is_never_closed_and_tapped_again(self):
        self.assertEqual("handle_mission_stop", self.one_pass(LOCKED_B4))
        self.assertEqual([], self.story.taps)

    def test_a_list_on_hard_never_reaches_storys_own_arrow_tap(self):
        frame = pills_moved(frame_with("mission_list_b2"), "NORMAL", "HARD")
        claimed = {self.one_pass(LIST_B2, frame) for _ in range(5)}
        self.assertEqual({"handle_mission_list"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)

    def test_a_list_off_normal_that_ocr_did_not_fully_read_never_reaches_storys_own_arrow_tap(self):
        self.with_arrow_feature(B2_ARROW)
        for tab in ("HARD", "ABYSS"):
            for name, texts in (("title missed", replaced(LIST_B2, "Battle Missions", None)),
                                ("NORMAL caption missed", replaced(LIST_B2, "NORMAL", None))):
                with self.subTest(tab=tab, texts=name):
                    self.story.enabled, self.story.taps = True, []
                    frame = pills_moved(frame_with("mission_list_b2"), "NORMAL", tab)
                    claimed = {self.one_pass(texts, frame) for _ in range(5)}
                    self.assertEqual({"handle_list_off_normal"}, claimed)
                    self.assertEqual([], self.story.taps)
                    self.assertFalse(self.story.enabled)

    def test_a_lone_misread_caption_with_the_title_missed_never_reaches_storys_own_arrow_tap(self):
        self.with_arrow_feature(B2_ARROW)
        texts = replaced(LIST_B2_HARD_AS_NORMAL, "Battle Missions", None)
        claimed = {self.one_pass(texts, pills_moved(frame_with("mission_list_b2"), "NORMAL", "HARD")) for _ in range(5)}
        self.assertEqual({"handle_list_off_normal"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)

    def test_captions_read_as_har_mark_the_list_with_its_title_missed(self):
        """Two `HAR` boxes that disagree on where the bar sits read no tab, and with no title read or shown only the
        captions say it is the list."""
        self.with_arrow_feature(B2_ARROW)
        texts = replaced(replaced(replaced(LIST_B2, "Battle Missions", None), "NORMAL", None), "ABYSS", None)
        texts = replaced(texts, "HARD", "HAR") + (("HAR", 0.882, 0.932),)
        claimed = {self.one_pass(texts, pills_moved(frame_with("mission_list_b2"), "NORMAL", "HARD")) for _ in range(5)}
        self.assertEqual({"handle_list_off_normal"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])

    def test_a_normal_list_ocr_did_not_fully_read_is_left_for_the_list_to_read(self):
        """Story's own arrow tap names no card, so it waits for a pass the list's own handler can read."""
        self.with_arrow_feature(B2_ARROW)
        normal = frame_with("mission_list_b2")
        for name, texts, frame in (("title missed", replaced(LIST_B2, "Battle Missions", None), normal),
                                   ("NORMAL caption missed", replaced(LIST_B2, "NORMAL", None), normal),
                                   ("no line read, title shown", (), titled(normal))):
            with self.subTest(list=name):
                self.assertIsNone(self.through_entrance(texts, frame))
        self.assertEqual([], self.story.taps)
        self.assertTrue(self.story.enabled)
        self.assertEqual("handle_mission_list", self.one_pass(LIST_B2, normal))

    def test_storys_own_tap_never_opens_the_promotion_card_on_a_list_pass_ocr_did_not_fully_read(self):
        """The Promotion card in view, its arrow found by upstream's template, and the list's title or captions missed:
        the list's own handlers decline, and the entrance would tap the leftmost arrow with no label read. Also with
        the callout covering the arrow, and with a card opened on NORMAL before."""
        promotion = frame_with("mission_list_cleared")
        covered = tuple(box for box in LIST_CH4_B2_COVERED if box[:2] != ("Battle Missions", 0.151))
        for name, texts, frame, arrow in (
                ("title missed", replaced(LIST_PROMOTION, "Battle Missions", None), promotion, PROMOTION_ARROW),
                ("only the captions read", tuple(box for box in LIST_PROMOTION if box[0] in ("NORMAL", "HARD", "ABYSS")),
                 promotion, PROMOTION_ARROW),
                ("no line read, title shown", (), titled(promotion), PROMOTION_ARROW),
                ("callout, title missed", covered, frame_with("mission_list_ch4_b2_covered"), (0.918, 0.505))):
            for marked in (False, True):
                with self.subTest(list=name, marked=marked):
                    self.setUp()
                    self.with_arrow_feature(arrow)
                    if marked:
                        setattr(self.story, battle_missions.OPENED_ON_NORMAL, True)
                    claimed = {self.through_entrance(texts, frame) for _ in range(4)}
                    self.assertEqual({None}, claimed)
                    self.assertEqual([], self.story.taps)
                    self.assertTrue(self.story.enabled)

    def test_storys_own_tap_never_taps_where_only_a_details_header_reads(self):
        """A detail whose title, title image, tab captions and Enter all missed, its panel's header read: the entrance
        alone still keeps off the list under it."""
        self.with_arrow_feature(PROMOTION_ARROW)
        entrance = next(entry for entry in self.module.PAGE_HANDLERS if entry.__name__ == battle_missions.ENTRANCE)
        header = (("Client information", 0.749, 0.144),)
        self.assertFalse(entrance(self.story.show(header, np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8))))
        self.assertEqual([], self.story.taps)

    def test_storys_own_tap_still_takes_a_chapter_maps_arrow(self):
        """Neither the list's title, its captions, its title image nor a detail's header shows on a chapter map."""
        self.with_arrow_feature((0.420, 0.505))
        texts = replaced(CHAPTER_NODE, "进入", None)
        for name, frame in (("its title shown", titled(without_tabs(frame_with("mission_list_b2")), "chapter_node_title_bar")),
                            ("blank", np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8))):
            with self.subTest(screen=name):
                self.story.taps = []
                self.assertEqual("handle_enter_story_or_battle", self.through_entrance(texts, frame))
                self.assertTappedAt((0.420, 0.505))

    def test_the_promotion_missions_detail_is_closed_by_its_x_and_never_entered(self):
        """Its tab reads NORMAL as on any mission's detail, also when Story opened a card from the list on NORMAL just
        before. Closed twice, then Story stops."""
        for name, texts, crop in (("first visit", DETAIL_PROMOTION, "mission_detail_promotion_tabs"),
                                  ("after a lost attempt", DETAIL_PROMOTION_AGAIN, "mission_detail_promotion_again_tabs")):
            frame = frame_with(crop)
            for marked in (False, True):
                with self.subTest(detail=name, marked=marked):
                    self.setUp()
                    self.with_arrow_feature(PROMOTION_ARROW)
                    self.assertEqual("NORMAL", battle_missions.selected_tab(self.story.show(texts), frame))
                    if marked:
                        setattr(self.story, battle_missions.OPENED_ON_NORMAL, True)
                    with mock.patch.object(battle_missions, "stop", wraps=battle_missions.stop) as stopped:
                        claimed = {self.one_pass(texts, frame) for _ in range(20) if self.story.enabled}
                    self.assertEqual({"handle_detail_off_normal"}, claimed)
                    self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES,
                                     [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
                    self.assertFalse(self.story.enabled)
                    self.assertEqual([battle_missions.PROMOTION_STOP], self.story.notifications)
                    self.assertTrue(stopped.call_args.kwargs.get("failed", True))
                    self.assertIn("Battle Missions: the Promotion Mission's detail is open and Story never plays it, closing it",
                                  self.story.logged)

    def test_a_promotion_missions_detail_read_once_is_never_entered_on_a_pass_that_misses_its_card(self):
        """Its card's two lines missed on the next pass, or on a pass after the first X left the detail open: until the
        list reads again it is still the Promotion Mission's detail, closed twice, then Story stops."""
        frame = frame_with("mission_detail_promotion_tabs")
        missed = tuple(box for box in DETAIL_PROMOTION if box[0] not in ("Promotion Missions", "Requires Lv.3"))
        for name, read in (("next pass", 1), ("after the first X", 3)):
            with self.subTest(missed=name):
                self.setUp()
                claimed = [self.one_pass(DETAIL_PROMOTION, frame) for _ in range(read)]
                claimed += [self.one_pass(missed, frame) for _ in range(20) if self.story.enabled]
                self.assertEqual({"handle_detail_off_normal"}, set(claimed))
                self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES,
                                 [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
                self.assertEqual([battle_missions.PROMOTION_STOP], self.story.notifications)

    def test_a_detail_whose_enter_is_missed_now_and_then_is_still_closed_twice_at_most(self):
        """A pass that misses Enter reads as the list under it, but the panel's header still reads, so the closes made
        so far still count: the X is tapped `PANEL_CLOSES` times, then Story stops."""
        for name, texts, frame, stopped in (
                ("Promotion Mission", DETAIL_PROMOTION, frame_with("mission_detail_promotion_tabs"), battle_missions.PROMOTION_STOP),
                ("HARD", DETAIL_B2, detail_on("HARD"), "could not tell which difficulty tab is selected")):
            with self.subTest(detail=name):
                self.setUp()
                no_enter = replaced(texts, "进入", None)
                passes = ([texts] * 3 + [no_enter]) * 10
                claimed = {self.one_pass(seen, frame) for seen in passes if self.story.enabled}
                self.assertNotIn("handle_enter", claimed)
                self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES,
                                 [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
                self.assertFalse(self.story.enabled)
                self.assertEqual(1, len(self.story.notifications))
                self.assertIn(stopped, self.story.notifications[0])

    def test_a_missions_detail_is_not_taken_for_the_promotion_missions(self):
        """The card a detail opened sits left of its panel; the next card along, the Promotion Mission's too, sits under
        the panel's edge, so Story's own detail still gets its Enter."""
        beside = DETAIL_B2 + (("Promotion Missions", 0.600, 0.415), ("Requires Lv. 30", 0.700, 0.529))
        for name, texts in (("Chapter 1's B2", DETAIL_B2), ("next to the Promotion Mission's card", beside)):
            with self.subTest(detail=name):
                self.setUp()
                self.assertFalse(battle_missions.promotion_detail(self.story.show(texts)))
                self.assertEqual("handle_enter", self.one_pass(texts, frame_with("mission_detail_b2")))
                self.assertTappedAt(ENTER)
        self.assertTrue(battle_missions.promotion_detail(self.story.show(DETAIL_PROMOTION)))

    def test_a_hard_detail_right_after_an_enter_on_normal_is_closed_not_entered(self):
        """The Enter on Story's own detail, whose tab read NORMAL, spends the mark, so a detail on another tab that follows
        it with no list read between is closed by its X."""
        normal = frame_with("mission_list_b2")
        self.assertEqual(["handle_mission_list"] * 3, [self.one_pass(LIST_B2, normal) for _ in range(3)])
        self.assertEqual("handle_enter", self.one_pass(DETAIL_B2, frame_with("mission_detail_b2")))
        self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        self.story.taps = []
        claimed = [self.one_pass(DETAIL_B2, detail_on("HARD")) for _ in range(3)]
        self.assertEqual(["handle_detail_off_normal"] * 3, claimed)
        self.assertEqual([battle_missions.PANEL_CLOSE], [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
        self.assertTrue(self.story.enabled)

    def test_a_pass_another_handler_takes_breaks_a_run_of_lone_enters(self):
        blank = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        self.assertEqual("handle_detail_off_normal", self.one_pass(ONLY_ENTER, blank))
        self.assertEqual("handle_confirm", self.one_pass(RESULT_B1, frame_with("mission_result_buttons")))
        self.story.taps = []
        self.assertEqual("handle_detail_off_normal", self.one_pass(ONLY_ENTER, blank))
        self.assertTrue(self.story.enabled)
        claimed = {self.one_pass(ONLY_ENTER, blank) for _ in range(5) if self.story.enabled}
        self.assertEqual({"handle_detail_off_normal"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_a_list_off_normal_with_no_line_and_no_tab_read_never_reaches_storys_own_arrow_tap(self):
        self.with_arrow_feature(B2_ARROW)
        normal = frame_with("mission_list_b2")
        for name, frame in (("HARD dimmed to 10%", dimmed(titled(pills_moved(normal, "NORMAL", "HARD")), 0.1)),
                            ("tab row unreadable", titled(without_tabs(normal)))):
            with self.subTest(screen=name):
                self.story.enabled, self.story.taps = True, []
                claimed = {self.one_pass((), frame) for _ in range(5)}
                self.assertEqual({"handle_list_off_normal"}, claimed)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)

    def test_a_detail_off_normal_never_reaches_enter(self):
        """A detail on HARD or ABYSS reads as no tab, since its panel covers those pills: it gets its X, never Enter. With
        only Enter read it is held and stopped, X and all."""
        self.with_arrow_feature(B2_ARROW)
        for tab in ("HARD", "ABYSS"):
            for name, texts, frame, closes in (("all read", DETAIL_B2, detail_on(tab), battle_missions.PANEL_CLOSES),
                                               ("only Enter read", ONLY_ENTER, titled(detail_on(tab)), 0)):
                with self.subTest(tab=tab, texts=name):
                    self.setUp()
                    self.with_arrow_feature(B2_ARROW)
                    claimed = {self.one_pass(texts, frame) for _ in range(15) if self.story.enabled}
                    self.assertEqual({"handle_detail_off_normal"}, claimed)
                    self.assertEqual([battle_missions.PANEL_CLOSE] * closes,
                                     [(round(x, 3), round(y, 3)) for x, y in self.story.taps])
                    self.assertFalse(self.story.enabled)

    def test_a_normal_detail_with_only_enter_read_still_goes_through_enter(self):
        self.assertEqual("handle_enter", self.one_pass(ONLY_ENTER, titled(frame_with("mission_detail_b2"))))
        self.assertEqual(1, len(self.story.taps))

    def test_a_chapter_node_still_goes_through_enter(self):
        unreadable = without_tabs(frame_with("mission_list_b2"))
        for name, frame in (("no title", unreadable), ("its title shown", titled(unreadable, "chapter_node_title_bar"))):
            with self.subTest(screen=name):
                self.story.taps = []
                self.assertEqual("handle_enter", self.one_pass(CHAPTER_NODE, frame))
                self.assertEqual(1, len(self.story.taps))

    def test_a_fights_enemy_card_hint_still_goes_through_enter(self):
        """A live capture of the card a fight opens with, keyboard hints shown, its name and tags left out: only the
        hint's "进入" reads, at the bottom middle, where no detail or chapter node puts its Enter."""
        hint = (("进入", 0.499, 0.980),)
        for name, marked in (("no mark", False), ("marked", True)):
            with self.subTest(mark=name):
                self.setUp()
                if marked:
                    setattr(self.story, battle_missions.OPENED_ON_NORMAL, True)
                self.assertEqual("handle_enter", self.one_pass(hint, np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)))
                self.assertTappedAt((0.499, 0.980))

    def test_a_chapter_node_whose_first_pass_reads_only_enter_goes_through_enter_on_the_next(self):
        frame = titled(without_tabs(frame_with("mission_list_b2")), "chapter_node_title_bar")
        self.assertEqual("handle_detail_off_normal", self.one_pass(ONLY_ENTER, frame))
        self.assertEqual([], self.story.taps)
        self.assertEqual("handle_enter", self.one_pass(CHAPTER_NODE, frame))
        self.assertTappedAt(ENTER)
        self.assertTrue(self.story.enabled)

    def test_the_list_never_reaches_storys_own_arrow_tap(self):
        """Story's entrance tap would take whatever play arrow it saw, the Promotion card's included."""
        texts = replaced(LIST_B2, "B2", "Promotion")
        claimed = {self.one_pass(texts, frame_with("mission_list_b2")) for _ in range(5)}
        self.assertEqual({"handle_mission_list"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)



class TestCoveredTabs(StoryList):
    """Chapter 4's mission detail covers both difficulty tabs with its panel, as captured on the live client."""

    def setUp(self):
        super().setUp()
        self.list = frame_with("mission_list_ch4_b1")
        self.detail = frame_with("mission_detail_ch4_b1")

    def taps(self):
        return [(round(x, 3), round(y, 3)) for x, y in self.story.taps]

    def open_from_the_list(self):
        """Let Story start B1 from the Chapter 4 list on NORMAL, which opens its detail."""
        claimed = [self.one_pass(LIST_CH4_B1, self.list) for _ in range(3)]
        self.assertEqual(["handle_mission_list"] * 3, claimed)
        self.assertTappedAt(LIVE_CH4_B1_ARROW)
        self.story.taps = []

    def test_the_captured_detail_reads_no_tab_and_its_closed_list_reads_normal(self):
        self.assertIsNone(battle_missions.selected_tab(self.story.show(DETAIL_CH4_B1), self.detail))
        self.assertEqual("NORMAL", battle_missions.selected_tab(self.story.show(LIST_CH4_B1), self.list))

    def test_a_detail_story_opened_from_the_normal_list_goes_through_enter(self):
        self.open_from_the_list()
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertTappedAt(ENTER)
        self.assertTrue(self.story.enabled)

    def test_a_covered_detail_story_did_not_open_is_closed_by_its_x_and_the_list_decides(self):
        claimed = [self.one_pass(DETAIL_CH4_B1, self.detail) for _ in range(3)]
        self.assertEqual(["handle_detail_off_normal"] * 3, claimed)
        self.assertEqual([battle_missions.PANEL_CLOSE], self.taps())
        self.assertIn("Battle Missions: a mission's detail covers the difficulty tabs, closing it to read the tab on the list", self.story.logged)
        self.story.taps = []
        self.open_from_the_list()
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertTappedAt(ENTER)
        self.assertTrue(self.story.enabled)

    def test_a_detail_that_stays_after_two_closes_stops_story_with_enter_never_pressed(self):
        claimed = {self.one_pass(DETAIL_CH4_B1, self.detail) for _ in range(20) if self.story.enabled}
        self.assertEqual({"handle_detail_off_normal"}, claimed)
        self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES, self.taps())
        self.assertFalse(self.story.enabled)
        self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])

    def test_a_list_on_hard_under_a_closed_detail_stops_story_with_enter_never_pressed(self):
        for _ in range(3):
            self.one_pass(DETAIL_CH4_B1, self.detail)
        self.story.taps = []
        hard = pills_moved(self.list, "HARD", "ABYSS")
        self.assertEqual("HARD", battle_missions.selected_tab(self.story.show(LIST_CH4_B1), hard))
        for _ in range(5):
            if self.story.enabled:
                self.one_pass(LIST_CH4_B1, hard)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertIn("the HARD tab is selected", self.story.notifications[0])

    def test_a_tab_read_off_normal_drops_the_mark_so_a_covered_detail_is_closed_not_entered(self):
        """One pass of a list on HARD, read whole, with its title missed, or with only its tab row drawn so that upstream's
        arrow tap takes it, or of a list on ABYSS with its title missed, and the next covered detail never gets Enter."""
        hard = pills_moved(self.list, "HARD", "ABYSS")
        # Chapter 3's bar, where the pills stay when no caption reads.
        fading = np.zeros_like(hard)
        fading[TABS_TOP:TABS_BOTTOM] = pills_moved(frame_with("mission_list_b2"), "NORMAL", "HARD")[TABS_TOP:TABS_BOTTOM]
        self.assertEqual("HARD", battle_missions.selected_tab(self.story.show(()), fading))
        self.assertFalse(battle_missions.mission_screen(self.story, fading, "HARD"))
        for name, texts, frame, handler in (
                ("read whole", LIST_CH4_B1, hard, "handle_mission_list"),
                ("title missed", replaced(LIST_CH4_B1, "Battle Missions", None), hard, "handle_list_off_normal"),
                ("ABYSS, title missed", replaced(LIST_B2, "Battle Missions", None),
                 pills_moved(frame_with("mission_list_b2"), "NORMAL", "ABYSS"), "handle_list_off_normal"),
                ("only the tab row drawn", (), fading, "handle_enter_story_or_battle")):
            with self.subTest(list=name):
                self.setUp()
                self.with_arrow_feature(LIVE_CH4_B1_ARROW)
                self.open_from_the_list()
                self.assertEqual(handler, self.one_pass(texts, frame))
                self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
                self.story.taps = []
                claimed = [self.one_pass(DETAIL_CH4_B1, self.detail) for _ in range(3)]
                self.assertEqual(["handle_detail_off_normal"] * 3, claimed)
                self.assertEqual([battle_missions.PANEL_CLOSE], self.taps())
                self.assertTrue(self.story.enabled)

    def test_one_open_from_the_normal_list_buys_one_enter(self):
        self.open_from_the_list()
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertTappedAt(ENTER)
        self.story.taps = []
        self.assertEqual("handle_detail_off_normal", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertEqual([], self.story.taps)
        self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))

    def test_a_list_read_on_normal_with_its_title_missed_keeps_the_mark_for_the_detail(self):
        self.with_arrow_feature(LIVE_CH4_B1_ARROW)
        self.open_from_the_list()
        texts = replaced(LIST_CH4_B1, "Battle Missions", None)
        self.assertIsNone(self.through_entrance(texts, self.list))
        self.assertEqual([], self.story.taps)
        self.assertIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertTappedAt(ENTER)

    def test_a_list_whose_tab_reads_none_is_held_with_the_mark_set_and_nothing_tapped(self):
        """The mark stands only for a detail: a list fading in, no Enter on it, still waits for its tab."""
        self.with_arrow_feature(LIVE_CH4_B1_ARROW)
        self.open_from_the_list()
        texts = replaced(LIST_CH4_B1, "Battle Missions", None)
        frame = without_tabs(self.list)
        self.assertIsNone(battle_missions.selected_tab(self.story.show(texts), frame))
        claimed = [self.one_pass(texts, frame) for _ in range(5) if self.story.enabled]
        self.assertEqual({"handle_list_off_normal"}, set(claimed))
        self.assertEqual([], self.story.taps)

    def test_a_covered_detail_with_its_title_missed_is_known_by_its_panel_and_never_entered(self):
        """Title text and title image both missed, no tab read and no mark: the panel's header still says it is a
        mission's detail, so it gets its X, never Enter."""
        texts = tuple(box for box in DETAIL_CH4_B1 if box[:2] != ("Battle Missions", 0.151))
        self.assertIsNone(battle_missions.selected_tab(self.story.show(texts), self.detail))
        self.assertFalse(battle_missions.mission_screen(self.story, self.detail, None))
        with mock.patch.object(battle_missions, "stop", wraps=battle_missions.stop) as stopped:
            claimed = {self.one_pass(texts, self.detail) for _ in range(20) if self.story.enabled}
        self.assertEqual({"handle_detail_off_normal"}, claimed)
        self.assertEqual([battle_missions.PANEL_CLOSE] * battle_missions.PANEL_CLOSES, self.taps())
        self.assertFalse(self.story.enabled)
        self.assertIn("could not tell which difficulty tab is selected", self.story.notifications[0])
        self.assertEqual(1, stopped.call_count)
        self.assertTrue(stopped.call_args.kwargs.get("failed", True))

    def test_a_lone_enter_with_no_mark_is_never_pressed(self):
        blank = np.zeros_like(self.detail)
        with mock.patch.object(battle_missions, "stop", wraps=battle_missions.stop) as stopped:
            claimed = {self.one_pass(ONLY_ENTER, blank) for _ in range(5) if self.story.enabled}
        self.assertEqual({"handle_detail_off_normal"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)
        self.assertEqual(1, stopped.call_count)
        self.assertTrue(stopped.call_args.kwargs.get("failed", True))

    def test_a_lone_enter_after_a_normal_open_waits_with_the_mark_for_the_detail(self):
        """The mark buys Enter on Story's own detail, not on a pass that reads nothing else, also one whose title shows."""
        for name, frame in (("blank", np.zeros_like(self.detail)), ("title shown", titled(self.detail))):
            with self.subTest(screen=name):
                self.setUp()
                self.open_from_the_list()
                claimed = [self.one_pass(ONLY_ENTER, frame) for _ in range(2)]
                self.assertEqual(["handle_detail_off_normal"] * 2, claimed)
                self.assertEqual([], self.story.taps)
                self.assertIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
                self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
                self.assertTappedAt(ENTER)
                self.assertTrue(self.story.enabled)

    def test_a_lone_enter_that_holds_after_a_normal_open_stops_story_with_nothing_pressed(self):
        """Neither Enter nor the X: the X would cost the start Story just counted."""
        self.open_from_the_list()
        claimed = {self.one_pass(ONLY_ENTER, titled(self.detail)) for _ in range(5) if self.story.enabled}
        self.assertEqual({"handle_detail_off_normal"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)
        self.assertEqual([battle_missions.LONE_ENTER_STOP], self.story.notifications)

    def test_the_panel_x_is_where_the_live_capture_shows_it(self):
        self.assertEqual((0.963, 0.045), battle_missions.PANEL_CLOSE)

    def test_the_list_reading_again_restarts_the_close_count(self):
        for _ in range(3):
            self.one_pass(DETAIL_CH4_B1, self.detail)
        self.assertEqual(1, vars(self.story)[battle_missions.PANEL_CLOSED])
        setattr(self.story, battle_missions.PROMOTION_OPEN, True)
        self.one_pass(LIST_CH4_B1, self.list)
        self.assertFalse({battle_missions.PANEL_CLOSED, battle_missions.PROMOTION_OPEN} & set(vars(self.story)))

    def test_a_stop_forgets_the_mark_and_the_close_count(self):
        self.open_from_the_list()
        setattr(self.story, battle_missions.PANEL_CLOSED, 1)
        setattr(self.story, battle_missions.PROMOTION_OPEN, True)
        self.story.disable()
        self.assertFalse({battle_missions.OPENED_ON_NORMAL, battle_missions.PANEL_CLOSED, battle_missions.PROMOTION_OPEN}
                         & set(vars(self.story)))

    def test_storys_own_tap_on_a_pass_whose_tab_reads_nothing_spends_the_mark(self):
        """A list fading in whose tab, title and captions all miss, where upstream's template still finds an arrow: the
        detail that tap opens could be on any tab, so it is closed, never entered."""
        self.with_arrow_feature(LIVE_CH4_B1_ARROW)
        self.open_from_the_list()
        blank = np.zeros_like(self.list)
        self.assertIsNone(battle_missions.selected_tab(self.story.show(()), blank))
        self.assertFalse(battle_missions.mission_screen(self.story, blank, None))
        self.assertEqual("handle_enter_story_or_battle", self.one_pass((), blank))
        self.assertTappedAt(LIVE_CH4_B1_ARROW)
        self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        self.story.taps = []
        claimed = [self.one_pass(DETAIL_CH4_B1, self.detail) for _ in range(3)]
        self.assertEqual(["handle_detail_off_normal"] * 3, claimed)
        self.assertEqual([battle_missions.PANEL_CLOSE], self.taps())
        self.assertTrue(self.story.enabled)

    def test_a_pass_whose_tab_reads_nothing_and_that_nothing_taps_keeps_the_mark(self):
        """The transition between the card tap and its detail reads no tab either, and must not cost the mark."""
        self.open_from_the_list()
        blank = np.zeros_like(self.list)
        # Up to Story's entrance tap only: in a full run other modules' installs put handlers behind it that this
        # stand-in Story cannot serve, and none of them touches the mark.
        through_entrance = self.module.PAGE_HANDLERS[:self.names().index(battle_missions.ENTRANCE) + 1]
        self.story.show((), blank)
        self.assertFalse(any(handler(self.story) for handler in through_entrance))
        self.assertEqual([], self.story.taps)
        self.assertIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, self.detail))
        self.assertTappedAt(ENTER)

    def test_storys_own_tap_is_wrapped_once_in_storys_list_alone(self):
        entrance = self.module.PAGE_HANDLERS[self.names().index(battle_missions.ENTRANCE)]
        self.assertEqual(1, getattr(entrance, WRAPS, ()).count(battle_missions.ENTRANCE_TAG))
        self.assertIs(utils_story.handle_enter_story_or_battle, entrance.__wrapped__)
        sortie = types.ModuleType("utils_sortie")
        sortie.PAGE_HANDLERS = [utils_story.handle_enter_story_or_battle]
        with mock.patch.dict(sys.modules, {"utils_sortie": sortie}):
            battle_missions.install()
        self.assertIs(utils_story.handle_enter_story_or_battle, sortie.PAGE_HANDLERS[0])
        self.assertIs(entrance, self.module.PAGE_HANDLERS[self.names().index(battle_missions.ENTRANCE)])


def covered_by_a_locked_card(frame):
    """Paint a locked B2 under the callout into the list where B2 is open, from a capture of the same list before B1.

    Both captures have the list scrolled alike, B2's caption read at x 0.731 on each.

    Args:
        frame: A frame built from `mission_list_ch4_b2_covered`.

    Returns:
        A copy with B2's stretch, from its left edge to the callout, taken from the locked capture.
    """
    frame = frame.copy()
    locked = frame_with("mission_list_ch4_b2_locked_covered")
    left, right = int(0.65 * WIDTH), int(battle_missions.CALLOUT_LEFT * WIDTH)
    frame[470:615, left:right] = locked[470:615, left:right]
    return frame


class TestCardUnderCallout(StoryList):
    """Chapter 4's list after B1, captured live, where the Promotion Missions callout hides the open B2's label and arrow."""

    def setUp(self):
        super().setUp()
        self.list = frame_with("mission_list_ch4_b2_covered")

    def run_list(self, texts, frame, count=5):
        return [self.one_pass(texts, frame) for _ in range(count) if self.story.enabled]

    def assertStoppedWithNothingTapped(self, texts, frame):
        claimed = set(self.run_list(texts, frame))
        self.assertEqual({"handle_mission_list"}, claimed)
        self.assertEqual([], self.story.taps)
        self.assertFalse(self.story.enabled)

    def test_the_captured_list_reads_normal_with_no_arrow_and_b1_alone(self):
        story = self.story.show(LIST_CH4_B2_COVERED)
        self.assertEqual("NORMAL", battle_missions.selected_tab(story, self.list))
        self.assertIsNone(battle_missions.find_icon(self.list, battle_missions.ARROW_IMAGE, battle_missions.ARROW_MATCH,
                                                    battle_missions.CARD_ROW, battle_missions.grey))
        self.assertEqual(["B1"], battle_missions.missions_read(story))

    def test_the_open_card_under_the_callout_is_started_on_normal(self):
        claimed = self.run_list(LIST_CH4_B2_COVERED, self.list, 3)
        self.assertEqual(["handle_mission_list"] * 3, claimed)
        self.assertTappedAt(COVERED_B2)
        self.assertLess(self.story.taps[0][0], battle_missions.CALLOUT_LEFT - battle_missions.CALLOUT_GAP)
        self.assertEqual({"B2": 1}, vars(self.story)[battle_missions.STARTS])
        self.assertIn("Battle Missions: starting B2 (attempt 1 of 2), its card under the Promotion Missions callout",
                      self.story.logged)
        self.assertTrue(self.story.enabled)

    def test_its_covered_detail_then_goes_through_enter(self):
        """Chapter 4's detail panel covers the tabs, so its Enter rests on the tap having come from the NORMAL list."""
        self.run_list(LIST_CH4_B2_COVERED, self.list, 3)
        self.story.taps = []
        self.assertEqual("handle_enter", self.one_pass(DETAIL_CH4_B1, frame_with("mission_detail_ch4_b1")))
        self.assertTappedAt(ENTER)

    def test_a_covered_card_is_started_twice_at_most(self):
        self.run_list(LIST_CH4_B2_COVERED, self.list, 3)
        self.now += battle_missions.GAP + 1
        self.run_list(LIST_CH4_B2_COVERED, self.list, 3)
        self.now += battle_missions.GAP + 1
        self.run_list(LIST_CH4_B2_COVERED, self.list, 5)
        self.assertEqual(2, len(self.story.taps))
        self.assertFalse(self.story.enabled)
        self.assertIn("B2 was started 2 times this run and is still open", self.story.notifications[0])

    def test_a_locked_card_under_the_callout_is_not_tapped(self):
        frame = covered_by_a_locked_card(self.list)
        self.assertIsNone(battle_missions.card_under_callout(self.story.show(LIST_CH4_B2_COVERED), frame))
        self.assertStoppedWithNothingTapped(LIST_CH4_B2_COVERED, frame)
        self.assertEqual(["Battle Missions: no open mission is left on the list (cards read: B1). The rest are cleared or "
                          "locked. A Promotion Mission is on the list. Story does not play it, so it is left to you. "
                          "Story stopped."], self.story.notifications)

    def test_the_captured_locked_card_has_no_gold_frame(self):
        """The capture before B1 was won, where B1 still had its arrow and the locked B2 sat under the callout."""
        story = self.story.show(LIST_CH4_B2_COVERED)
        locked = frame_with("mission_list_ch4_b2_locked_covered")
        self.assertIsNone(battle_missions.card_under_callout(story, locked))
        left, right = 0.731 - battle_missions.CARD_INSET, battle_missions.CALLOUT_LEFT - battle_missions.CALLOUT_GAP
        for band in battle_missions.FRAME_BANDS:
            with self.subTest(band=band):
                self.assertEqual(1.0, battle_missions.framed(self.list, left, right, band))
                self.assertEqual(0.0, battle_missions.framed(locked, left, right, band))

    def test_a_card_is_tapped_only_where_every_check_holds(self):
        """No callout read, no label to name the card by, B6 to its left (the Promotion Mission follows B6), its own
        label read, a caption left of where the callout covers a label or so far right that only a sliver of its card
        shows, or the tutorial's dimming over the frame. A lit card with no label to name it by is found, unnamed."""
        def caption_at(x):
            """The covered card's caption read at `x`, with B1's label still where it reads beside that card."""
            texts = replaced(replaced(LIST_CH4_B2_COVERED, "Battle Missions", None), "B1", None)
            return texts + (("Battle Missions", 0.151, 0.046), ("Battle Missions", x, 0.437), ("B1", x - 0.158, 0.504))

        for name, texts, frame, unnamed in (
                ("no callout", replaced(LIST_CH4_B2_COVERED, "Promotion", None), self.list, False),
                ("no label left of it", replaced(LIST_CH4_B2_COVERED, "B1", None), self.list, True),
                ("B6 left of it", replaced(LIST_CH4_B2_COVERED, "B1", "B6"), self.list, False),
                ("its label read", LIST_CH4_B2_COVERED + (("B2", 0.839, 0.504),), self.list, False),
                ("caption clear of the callout", caption_at(0.600), self.list, False),
                ("too little of the card showing", caption_at(0.800), self.list, False),
                ("dimmed", LIST_CH4_B2_COVERED, dimmed(self.list, 0.5), False)):
            with self.subTest(list=name):
                self.setUp()
                found = battle_missions.card_under_callout(self.story.show(texts), frame)
                if unnamed:
                    (x, y), mission = found
                    self.assertAlmostEqual(COVERED_B2[0], x, delta=0.01)
                    self.assertAlmostEqual(COVERED_B2[1], y, delta=0.01)
                    self.assertIsNone(mission)
                else:
                    self.assertIsNone(found)
                self.run_list(texts, frame)
                self.assertEqual([], self.story.taps)
                self.assertFalse(self.story.enabled)

    def test_a_lit_covered_card_story_cannot_name_stops_as_failed_with_nothing_tapped(self):
        """B1's label missed and another card's read instead: the card is open, so the run is no success."""
        texts = replaced(LIST_CH4_B2_COVERED, "B1", None) + (("B4", 0.300, 0.504),)
        self.assertEqual(["B4"], battle_missions.missions_read(self.story.show(texts)))
        with mock.patch.object(battle_missions, "stop", wraps=battle_missions.stop) as stopped:
            self.assertStoppedWithNothingTapped(texts, self.list)
        self.assertEqual(1, stopped.call_count)
        self.assertTrue(stopped.call_args.kwargs.get("failed", True))
        self.assertEqual(["Battle Missions: the next open card is under the Promotion Missions callout, and the card left "
                          "of it has no label Story could read, so it cannot tell which mission it is. Story leaves it "
                          "to you and stopped."], self.story.notifications)
        self.assertNotIn("no open mission is left", self.story.notifications[0])

    def test_a_covered_reading_after_an_arrow_reading_of_the_same_card_waits_out_its_own_settle(self):
        """The arrow read B2 on one list and the callout covers B2 on the next: the second is a new reading."""
        self.one_pass(LIST_B2, frame_with("mission_list_b2"))
        self.now += battle_missions.SETTLE + 0.1
        self.assertEqual("handle_mission_list", self.one_pass(LIST_CH4_B2_COVERED, self.list))
        self.assertEqual([], self.story.taps)
        self.run_list(LIST_CH4_B2_COVERED, self.list, 2)
        self.assertTappedAt(COVERED_B2)

    def test_a_cleared_card_under_the_callout_is_not_tapped(self):
        """The captured list's cleared B1 painted where B2 shows: its gold stars light part of the band below, nothing
        above. And B2's own stretch with only the band above it from B1: the band below alone never marks a card."""
        shift = int((0.731 - 0.465) * WIDTH)
        left, right = int(0.65 * WIDTH), int(battle_missions.CALLOUT_LEFT * WIDTH)
        cleared = self.list.copy()
        cleared[470:615, left:right] = self.list[470:615, left - shift:right - shift]
        upper = (int(battle_missions.FRAME_BANDS[0][0] * HEIGHT), int(battle_missions.FRAME_BANDS[0][1] * HEIGHT))
        unframed_above = self.list.copy()
        unframed_above[upper[0]:upper[1], left:right] = self.list[upper[0]:upper[1], left - shift:right - shift]
        story = self.story.show(LIST_CH4_B2_COVERED)
        stretch = (0.731 - battle_missions.CARD_INSET, battle_missions.CALLOUT_LEFT - battle_missions.CALLOUT_GAP)
        for name, frame in (("cleared card", cleared), ("no frame above", unframed_above)):
            with self.subTest(frame=name):
                self.assertEqual(0.0, battle_missions.framed(frame, *stretch, battle_missions.FRAME_BANDS[0]))
                self.assertIsNone(battle_missions.card_under_callout(story, frame))
        self.assertEqual(1.0, battle_missions.framed(unframed_above, *stretch, battle_missions.FRAME_BANDS[1]))

    def test_the_promotion_missions_caption_is_never_a_card_caption(self):
        for name, caption in (("Battle Missions", True), ("Batle Missions", True), ("Batte Missions", True),
                              ("Promotion Missions", False), ("Promotion complete", False), ("美Battle", False)):
            with self.subTest(caption=name):
                self.assertEqual(caption, bool(battle_missions.CAPTION.fullmatch(name.casefold().replace(" ", ""))))

    def test_the_callouts_edge_follows_its_caption_and_never_goes_right_of_the_measured_one(self):
        def callout_at(x):
            return replaced(replaced(LIST_CH4_B2_COVERED, "Promotion", None), "Missions", None) + (
                ("Promotion", x, 0.482), ("Missions", x + 0.008, 0.517))

        for name, texts, edge in (("captured", LIST_CH4_B2_COVERED, battle_missions.CALLOUT_LEFT),
                                  ("drawn further left", callout_at(0.858), 0.716),
                                  ("read further right", callout_at(0.950), battle_missions.CALLOUT_LEFT),
                                  ("read twice", callout_at(0.918) + (("Promotion", 0.870, 0.500),), 0.728),
                                  ("no callout", replaced(LIST_CH4_B2_COVERED, "Promotion", None), None)):
            with self.subTest(callout=name):
                found = battle_missions.callout_left(self.story.show(texts))
                if edge is None:
                    self.assertIsNone(found)
                else:
                    self.assertAlmostEqual(edge, found, delta=0.001)

    def callout_drawn_left(self):
        """The captured list with the callout's pixels and caption moved 0.06 left, its edge now at 0.716.

        Returns:
            The list's boxes and pixels.
        """
        shift = int(0.06 * WIDTH)
        frame = self.list.copy()
        frame[470:615, 1480 - shift:WIDTH - shift] = self.list[470:615, 1480:WIDTH]
        texts = replaced(replaced(LIST_CH4_B2_COVERED, "Promotion", None), "Missions", None) + (
            ("Promotion", 0.858, 0.482), ("Missions", 0.866, 0.517))
        return texts, frame

    def test_a_card_beside_a_callout_drawn_further_left_is_not_tapped_on_the_callout(self):
        """Too little of B2 shows left of the moved callout to tap."""
        texts, frame = self.callout_drawn_left()
        self.assertIsNone(battle_missions.card_under_callout(self.story.show(texts), frame))
        self.assertStoppedWithNothingTapped(texts, frame)

    def test_an_arrow_under_a_callout_drawn_further_left_is_never_tapped(self):
        """Under the moved callout, though left of where it is captured, beside a B label."""
        texts, frame = self.callout_drawn_left()
        texts += (("B2", 0.710, 0.504),)
        real = battle_missions.find_icon

        def arrow(shown, image, *args):
            return (0.750, 0.505) if image == battle_missions.ARROW_IMAGE else real(shown, image, *args)

        with mock.patch.object(battle_missions, "find_icon", arrow):
            self.assertStoppedWithNothingTapped(texts, frame)
        self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))

    def test_an_arrow_under_the_callout_is_never_tapped(self):
        """No card's arrow shows under the callout, so a match there, even beside a B label, is left alone. Left of the
        callout the same match is the card's own arrow."""
        real = battle_missions.find_icon

        def arrow_at(point):
            return lambda frame, image, *args: point if image == battle_missions.ARROW_IMAGE else real(frame, image, *args)

        texts = LIST_CH4_B2_COVERED + (("B2", 0.760, 0.504),)
        with mock.patch.object(battle_missions, "find_icon", arrow_at((0.800, 0.505))):
            self.assertStoppedWithNothingTapped(texts, self.list)
        self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        self.assertIn("so it may be the Promotion Mission", self.story.notifications[0])
        self.setUp()
        with mock.patch.object(battle_missions, "find_icon", arrow_at((0.700, 0.505))):
            self.run_list(LIST_CH4_B2_COVERED + (("B2", 0.660, 0.504),), self.list, 3)
        self.assertTappedAt((0.700, 0.505))

    def test_storys_own_tap_never_takes_an_arrow_under_the_callout_and_drops_the_mark(self):
        """The list's title missed, so the list's own handlers decline and upstream's template tap would take the
        leftmost arrow it finds, here under the callout."""
        texts = tuple(box for box in LIST_CH4_B2_COVERED if box[:2] != ("Battle Missions", 0.151))
        # Up to Story's entrance tap only, as in `test_a_pass_whose_tab_reads_nothing_and_that_nothing_taps_keeps_the_mark`.
        through_entrance = self.module.PAGE_HANDLERS[:self.names().index(battle_missions.ENTRANCE) + 1]
        for name, marked in (("no mark", False), ("marked", True)):
            with self.subTest(mark=name):
                self.setUp()
                self.with_arrow_feature((0.918, 0.505))
                if marked:
                    setattr(self.story, battle_missions.OPENED_ON_NORMAL, True)
                for _ in range(4):
                    self.story.show(texts, self.list)
                    self.now += 1
                    self.assertFalse(any(handler(self.story) for handler in through_entrance))
                self.assertEqual([], self.story.taps)
                self.assertNotIn(battle_missions.OPENED_ON_NORMAL, vars(self.story))
        # An arrow left of the callout is left alone too while the list's captions read, also beside one under it.
        arrows = [FakeBox("enterbattle", x, 0.505, width=30, height=37) for x in (0.918, 0.700)]
        for arrow in arrows:
            arrow.confidence = 0.99
        self.story.find_feature = lambda feature_name=None, **kwargs: arrows if feature_name == "enterbattle" else []
        self.story.show(texts, self.list)
        self.assertFalse(through_entrance[-1](self.story))
        self.assertEqual([], self.story.taps)

    def test_the_covered_list_on_hard_stops_story_with_nothing_pressed(self):
        hard = pills_moved(self.list, "HARD", "ABYSS")
        self.assertEqual("HARD", battle_missions.selected_tab(self.story.show(LIST_CH4_B2_COVERED), hard))
        self.assertStoppedWithNothingTapped(LIST_CH4_B2_COVERED, hard)
        self.assertIn("the HARD tab is selected", self.story.notifications[0])


if __name__ == "__main__":
    unittest.main()
