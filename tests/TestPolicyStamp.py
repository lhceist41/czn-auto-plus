"""Check that Daily approves waiting policies in Ark City's Policy Office only when the choice rule picks the right document.

The screens are the boxes OCR read off the Global client's Lobby, Nono's greeting, Ark City, the Policy Office, recorded
documents of grades A, B and C and the screen an approval opens. The rule: score is Policy Points plus 10 per Research
Note; on a tie fewer `Reduce` lines, then the larger index rise, then the right document. What Daily must never do: drag
on a document whose rule picks the left option, on one that shows a price or Crystals other than an option's
`Obtain Crystals x<number>`, before the document has read whole for 2 seconds, or more often than its limits; press
Propose policy.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, remote, skip_tutorial  # noqa: E402
from ok.task.exceptions import TaskDisabledException  # noqa: E402
from ok.task.task import ExecutorOperation  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402
from tests.TestDailyMode import MENU, Daily, Task, run_pass  # noqa: E402

# The Lobby with three policies waiting under Ark City.
LOBBY_POLICIES = (
    ("等级", 0.054, 0.047), ("N", 0.136, 0.032), ("42/240+", 0.703, 0.049), ("E", 0.833, 0.048), ("故事", 0.884, 0.156),
    ("Sortie", 0.885, 0.267), ("Simulation", 0.874, 0.354), ("Chaos", 0.891, 0.442), ("方舟城市", 0.883, 0.522), ("Awaiting policies 3", 0.855, 0.555),
    ("Combatants", 0.867, 0.617), ("EVENT", 0.822, 0.704), ("营救", 0.886, 0.705),
)
LOBBY_NONE = tuple(box for box in LOBBY_POLICIES if not box[0].startswith("Awaiting"))
LOBBY_ZERO = LOBBY_NONE + (("Awaiting policies 0", 0.855, 0.555),)
LOBBY_TWO = LOBBY_NONE + (("Awaiting policies 2", 0.855, 0.555),)
# Ark City's overview, the Policy Office's label read together with the Starshine Diner's.
OVERVIEW = (
    ("(cid:)", 0.042, 0.043), ("方舟城市", 0.118, 0.046), ("N", 0.972, 0.031), ("Main Street", 0.308, 0.244), ("Academy", 0.692, 0.231),
    ("Vacation Spot", 0.223, 0.48), ("Administrative District", 0.805, 0.454), ("Policy Office+Starshine Diner", 0.288, 0.922),
    ("Garden Cafe", 0.444, 0.922), ("创伤中心", 0.556, 0.924), ("Research", 0.668, 0.907), ("Facility", 0.668, 0.938), ("Nono's Shop", 0.781, 0.923),
)
# The Policy Office with three policies to review.
OFFICE = (
    ("Policy Office", 0.139, 0.047), ("-", 0.977, 0.021), ("-23", 0.079, 0.151), ("Nono", 0.303, 0.099), ("awaiting your approval. Please", 0.496, 0.297),
    ("Captain! There are 3 policies", 0.497, 0.263), ("C-Grade", 0.763, 0.294), ("have a look at them!", 0.498, 0.331), ("0", 0.091, 0.387),
    ("Propose policy", 0.654, 0.494), ("Current Grade", 0.119, 0.563), ("0", 0.219, 0.563), ("Crisis Management", 0.692, 0.545),
    ("Countermeasure", 0.681, 0.588), ("Happiness", 0.081, 0.634), ("30/100", 0.206, 0.633), ("Lucas", 0.63, 0.644), ("Administrative Index", 0.096, 0.722),
    ("27/100", 0.207, 0.722), ("Economic Activity", 0.098, 0.815), ("27/100", 0.207, 0.817), ("Public Order Index", 0.094, 0.903), ("25", 0.192, 0.908),
    ("/100", 0.215, 0.907), ("Policies in need of review", 0.699, 0.925), ("3/3", 0.936, 0.925),
)
# The office with two policies waiting: the review line gives way to the recruitment line and its timer. Below it the same
# office with none left, its card and Nono's words taken out and the count at 0.
OFFICE_TWO = (
    ("Policy Office", 0.139, 0.047), ("-25", 0.083, 0.150), ("Nono", 0.303, 0.099), ("Captain! There are 2 policies", 0.497, 0.263),
    ("awaiting your approval. Please", 0.497, 0.299), ("-Grad", 0.787, 0.293), ("have a look at them", 0.496, 0.330), ("0", 0.091, 0.387),
    ("Propose policy", 0.678, 0.494), ("Current Grade", 0.119, 0.563), ("Stabilization Field", 0.708, 0.542), ("Control", 0.665, 0.588),
    ("Happiness", 0.081, 0.633), ("30/100", 0.206, 0.633), ("Tressa", 0.657, 0.644), ("Administrative ndex", 0.096, 0.722), ("27/100", 0.207, 0.723),
    ("= Economic Activity", 0.100, 0.815), ("25/100", 0.205, 0.817), ("Public Oorder Index", 0.094, 0.902), ("25", 0.193, 0.908),
    ("O Policy Recruitment in progress | 03:36:48", 0.746, 0.927), ("2/3", 0.935, 0.925),
)
OFFICE_EMPTY = tuple(box for box in OFFICE_TWO if box[0] not in (
    "Captain! There are 2 policies", "awaiting your approval. Please", "have a look at them", "-Grad", "Stabilization Field", "Control", "Tressa",
    "2/3")) + (("0/3", 0.935, 0.925),)
# The two-policy office with only its bottom line read, with only its count read, and with one policy left.
OFFICE_LINE_ONLY = tuple(box for box in OFFICE_TWO if box[0] != "2/3")
OFFICE_COUNT_ONLY = tuple(box for box in OFFICE_TWO if not box[0].startswith("O Policy Recruitment"))
OFFICE_ONE = tuple(("1/3", x, y) if name == "2/3" else ("Crisis Management", x, y) if name == "Stabilization Field"
                   else ("Countermeasure", x, y) if name == "Control" else (name, x, y) for name, x, y in OFFICE_TWO)
# The four documents on record. Today's: Cute Rabbit Doll and 10 Policy Points, or Public Order +2 and 10 Policy Points.
DOC_TODAY = (
    ("Policy Office", 0.14, 0.047), ("C-Grade", 0.345, 0.055), ("Crisis Management Countermeasure", 0.584, 0.055), ("N", 0.973, 0.031), ("D-23", 0.075, 0.15),
    ("Immediate Emergency Repair and", 0.608, 0.22), ("Phased Damage Recovery", 0.861, 0.187), ("Life Support System Restoration", 0.607, 0.256),
    ("and System Restart", 0.86, 0.222), ("1 Day(s) Reduced", 0.586, 0.312), ("1 Day(s) Reduced", 0.839, 0.277), ("Obtain Cute Rabbit", 0.62, 0.364),
    ("Index by 2", 0.803, 0.362), ("Increase Public Order", 0.84, 0.332), ("Dollx1", 0.58, 0.398), ("Obtain Policy Point", 0.622, 0.454), ("×10", 0.82, 0.448),
    ("Obtain Policy Point", 0.873, 0.417), ("×10", 0.57, 0.487), ("Current Grade", 0.118, 0.563), ("Happiness", 0.081, 0.633), ("30/100", 0.206, 0.631),
    ("Administrative Index", 0.097, 0.721), ("27/100", 0.204, 0.724), ("= Economic Activity", 0.095, 0.814), ("27/100", 0.207, 0.816),
    ("Public Order Index", 0.096, 0.905), ("25/100", 0.206, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.951),
)
# The first, under the tutorial's tip: Administrative +3, Public Order -1 and 10 Policy Points, or Administrative +2 and 10.
DOC_FIRST = (
    ("Policy Office", 0.140, 0.047), ("N", 0.972, 0.029), ("C-Grade", 0.346, 0.057), ("Systematic Emergency Evacuation", 0.583, 0.056), ("26", 0.122, 0.154),
    ("Area Closure Process", 0.608, 0.219), ("Improvement", 0.607, 0.257), ("Evacuation Drills", 0.861, 0.222), ("Regularization of", 0.863, 0.186),
    ("①", 0.528, 0.314), (") 1 Day(s) Reduced", 0.595, 0.312), ("1 Day(s) Reduced", 0.838, 0.277), ("Increase Administrative", 0.595, 0.365),
    ("Index by 3", 0.552, 0.399), ("Index by 2", 0.803, 0.362), ("Increase Administrative", 0.847, 0.332), ("Reduce Public Order Index", 0.606, 0.450),
    ("×10", 0.820, 0.448), ("Obtain Policy Point", 0.872, 0.417), ("Management Index will vary depending", 0.289, 0.529),
    ("The Time Required and Effect on City", 0.284, 0.494), ("by1", 0.531, 0.485), ("on the proposal, soread carefully", 0.268, 0.563), ("×10", 0.571, 0.567),
    ("Obtain Policy Point", 0.623, 0.535), ("Happiness", 0.093, 0.634), ("before giving it your stamp of approval!", 0.290, 0.597),
    ("。Administrative Index", 0.096, 0.723), ("25/100", 0.207, 0.723), ("Economic Activity", 0.094, 0.815), ("25/100", 0.206, 0.816), ("®", 0.043, 0.901),
    ("Public Order Index", 0.105, 0.907), ("25/100", 0.206, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.951),
)
# Economic +3, Happiness -1 and 10 Policy Points, or Economic +2 and 1 Research Note.
DOC_NOTES = (
    ("Policy Office", 0.140, 0.047), ("C-Grade", 0.345, 0.057), ("Stabilization Field Control", 0.583, 0.055), ("D-25", 0.076, 0.150),
    ("Activating Gravity", 0.607, 0.221), ("Suppression Field", 0.607, 0.256), ("Stabilization Standards", 0.860, 0.222), ("Raising Environmental", 0.862, 0.187),
    ("1 Day(s) Reduced", 0.586, 0.312), ("①1 Day(s) Reduced", 0.838, 0.279), ("Increase Economic Activity", 0.606, 0.366),
    ("Increase Economic Activity", 0.858, 0.333), ("by2", 0.783, 0.363), ("by3", 0.531, 0.401), ("Reduce Happiness by 1", 0.595, 0.451),
    ("Notes x1", 0.836, 0.448), ("Obtain Research", 0.863, 0.416), ("Current Grade", 0.118, 0.562), ("×10", 0.572, 0.538), ("Obtain Policy Point", 0.623, 0.505),
    ("Happiness", 0.081, 0.633), ("30/100", 0.207, 0.631), ("Administrative Index", 0.107, 0.724), ("27/100", 0.207, 0.724), ("Economic Activity", 0.095, 0.814),
    ("25/100", 0.206, 0.816), ("Public Order Index", 0.096, 0.905), ("25/100", 0.206, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.951),
)
# Public Order +3, Administrative -1 and 10 Policy Points, or 5 Potential Disks and 10 Policy Points.
DOC_DISKS = (
    ("Policy Office", 0.140, 0.047), ("C-Grade", 0.345, 0.055), ("Crisis Management Countermeasure", 0.583, 0.055), ("0-24", 0.076, 0.150),
    ("Immediate Emergency Repair and", 0.608, 0.220), ("Phased Damage Recovery", 0.861, 0.188), ("Life Support System Restoration", 0.607, 0.256),
    ("and System Restart", 0.860, 0.223), ("1 Day(s) Reduced", 0.586, 0.312), ("①1 Day(s) Reduced", 0.839, 0.278), ("Increase Public Order", 0.588, 0.365),
    ("x5", 0.817, 0.362), ("Obtain Potential Disk", 0.879, 0.333), ("Index by 3", 0.551, 0.399), ("Reduce Administrative", 0.592, 0.451),
    ("Index by 1", 0.552, 0.484), ("x10", 0.820, 0.451), ("Obtain Policy Point", 0.872, 0.422), ("Current Grade", 0.118, 0.563),
    ("Obtain Policy Point", 0.623, 0.535), ("×10", 0.572, 0.567), ("Happiness", 0.081, 0.633), ("30/100", 0.207, 0.632), ("Administrative Index", 0.097, 0.721),
    ("27/100", 0.202, 0.724), ("= Economic Activity", 0.095, 0.814), ("27/100", 0.206, 0.816), ("Public Order Index", 0.096, 0.905), ("25/100", 0.206, 0.908),
    ("Drag the stamp onto the document to approve it", 0.735, 0.951),
)
# The screens the two approvals opened.
RESULT_NOTES = (
    ("Policy Office", 0.140, 0.047), ("C-Grade", 0.345, 0.056), ("Stabilization Field Control", 0.583, 0.054), ("D-24", 0.111, 0.149),
    ("This might just be..a lucky break!", 0.643, 0.174), ("Economic Activity", 0.608, 0.350), ("25", 0.844, 0.348), (">", 0.876, 0.350), ("27", 0.939, 0.346),
    ("Items Obtained", 0.599, 0.420), ("Current Grade", 0.117, 0.562), ("Happiness", 0.080, 0.631), ("30/100", 0.206, 0.631),
    ("Administrative Index", 0.107, 0.723), ("27/100", 0.207, 0.724), ("= Economic Activity", 0.095, 0.815), ("27/100", 0.207, 0.816),
    ("Time remaining until operations review", 0.694, 0.845), ("D-24", 0.926, 0.845), ("Public Order Index", 0.096, 0.905), ("25/100", 0.205, 0.908),
    ("Affinity", 0.582, 0.923), ("▲ 10", 0.730, 0.925),
)
RESULT_DISKS = (
    ("Policy Office", 0.140, 0.047), ("C-Grade", 0.345, 0.056), ("Crisis Management Countermeasure", 0.584, 0.054), ("D-23", 0.110, 0.150),
    ("I was just thinking the same thing. We're sympatico!", 0.709, 0.174), ("Items Obtained", 0.599, 0.351), ("5", 0.881, 0.433), ("10", 0.948, 0.433),
    ("Current Grade", 0.118, 0.563), ("Happiness", 0.082, 0.633), ("30/100", 0.207, 0.631), ("Administrative ndex27/100", 0.131, 0.721),
    ("☰ Economic Activity", 0.096, 0.814), ("27/100", 0.207, 0.817), ("Time remaining until operations review", 0.693, 0.845), ("D-23", 0.927, 0.845),
    ("Ppublic Order Index", 0.096, 0.905), ("25/100", 0.205, 0.908), ("Affinity", 0.582, 0.923), ("▲ 10", 0.730, 0.925),
)
# Tonight's A-Grade and B-Grade documents. The A-Grade one: 1 day, 10 Crystals and 10 Policy Points, or 2 days, Public
# Order +6, Happiness +1 and 20 Policy Points; its left `×10` came back as a replacement character. The B-Grade one: Public
# Order +4, Administrative -1 and 10 Policy Points, or a Limited Edition Teddy Bear and 10 Policy Points.
DOC_A_GRADE = (
    ("Policy Office", 0.14, 0.046), ("A-Grade", 0.345, 0.057), ("Intelligent Navigation System", 0.583, 0.056), ("N", 0.973, 0.031), ("0-22", 0.074, 0.15),
    ("Setting Automatic Bypass Routes", 0.608, 0.219), ("Observation Flight After Switching", 0.862, 0.186), ("Based on Gravity Patterns", 0.606, 0.256),
    ("to Manual Navigation Mode", 0.86, 0.221), ("1 Day(s) Reduced", 0.586, 0.312), ("2 Day(s) Reduced", 0.839, 0.278), ("Index by 6", 0.803, 0.362),
    ("Increase Public Order", 0.84, 0.331), ("Obtain Crystals x10", 0.623, 0.38), ("Obtain Policy Point", 0.622, 0.455), ("Increase Happiness by 1", 0.849, 0.417),
    ("�10", 0.57, 0.487), ("Obtain Policy Point", 0.871, 0.472), ("x20", 0.82, 0.502), ("Current Grade", 0.118, 0.563), ("Happiness", 0.081, 0.633),
    ("30/100", 0.207, 0.632), ("Administrative Index 27/100", 0.131, 0.722), ("= Economic Activity", 0.096, 0.814), ("27/100", 0.206, 0.816),
    ("Public Order Index", 0.096, 0.905), ("27/100", 0.207, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.95),
)
DOC_B_GRADE = (
    ("Policy Office", 0.139, 0.046), ("B-Grade", 0.344, 0.056), ("Efficiency Customized Defense!", 0.584, 0.054), ("N", 0.973, 0.031), ("D-20", 0.076, 0.15),
    ("Activating Uniform Shield", 0.608, 0.219), ("and Energy Saving", 0.608, 0.258), ("Based on Threat Detection", 0.861, 0.221),
    ("Partial Reinforced Shield", 0.861, 0.187), ("1 Day(s) Reduced", 0.586, 0.312), ("1 Day(s) Reduced", 0.839, 0.277), ("Increase Public Order", 0.588, 0.365),
    ("Obtain Limited Edition", 0.876, 0.332), ("Index by 4", 0.552, 0.4), ("Teddy Bear x1", 0.852, 0.363), ("Reduce Administrative", 0.592, 0.451),
    ("Index by 1", 0.552, 0.485), ("x10", 0.819, 0.452), ("Obtain Policy Point", 0.873, 0.422), ("Current Grade", 0.117, 0.563), ("x10", 0.572, 0.567),
    ("Obtain Policy Point", 0.624, 0.535), ("Happiness", 0.081, 0.633), ("31/100", 0.208, 0.632), ("Administrative Index27/100", 0.13, 0.721),
    ("Economic Activity", 0.095, 0.814), ("27/100", 0.206, 0.816), ("Public Order Index", 0.096, 0.905), ("33/100", 0.206, 0.908),
    ("Drag the stamp onto the document to approve it", 0.734, 0.95),
)
# A Special Grade document: 1 day, Public Order +6, Economic Activity -1 and 10 Policy Points, or 2 days, Public Order +8,
# Administrative +1 and 20 Policy Points.
DOC_SPECIAL_GRADE = (
    ("Policy Office", 0.14, 0.047), ("Special Grade", 0.344, 0.056), ("Bio-Quarantine System", 0.583, 0.055), ("N", 0.973, 0.031), ("D-16", 0.076, 0.15),
    ("Vaccine Development", 0.606, 0.256), ("Initiating Adaptive", 0.608, 0.219), ("Diagnostic Algorithm", 0.86, 0.223), ("Advanced Bio-", 0.86, 0.187),
    ("1 Day(s) Reduced", 0.585, 0.312), ("①2 Day(s) Reduced", 0.839, 0.278), ("Increase Public Order", 0.588, 0.366), ("Index by 8", 0.803, 0.362),
    ("Increase Public Order", 0.84, 0.332), ("Index by 6", 0.551, 0.399), ("Reduce Economic Activity", 0.604, 0.452), ("by1", 0.532, 0.486),
    ("Index by 1", 0.801, 0.448), ("Increase Administrative", 0.847, 0.418), ("Obtain Policy Point", 0.623, 0.535), ("Obtain Policy Point", 0.871, 0.503),
    ("Current Grade", 0.117, 0.563), ("x20", 0.82, 0.531), ("×10", 0.572, 0.567), ("Happiness", 0.081, 0.633), ("32/100", 0.208, 0.632),
    ("Administrative Index28/100", 0.131, 0.722), ("= Economic Activity", 0.095, 0.814), ("29/100", 0.206, 0.816), ("Public Order Index", 0.095, 0.906),
    ("39/100", 0.206, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.95),
)
CRYSTAL_REWARD = ("Obtain Crystals x10", 0.623, 0.38)
# The popup an approval raised over its result when an index rise unlocked a Battle Mission, and the result once its 取消
# closed it.
UNLOCK_POPUP = (
    ("Policy Office ?", 0.151, 0.044), ("B-Grade", 0.344, 0.056), ("Plasma Front Breakthrough", 0.582, 0.054), ("N", 0.973, 0.03),
    ("From prep.to execution, flawless decision!", 0.673, 0.174), ("Adrninistrative Index", 0.619, 0.35), ("48", 0.843, 0.348), ("56", 0.939, 0.347),
    ("Battle Missions", 0.501, 0.466), ("Battle Mission Chapter 3 B5-1 has been unlocked.", 0.5, 0.509), ("10", 0.948, 0.574),
    ("Happiness", 0.093, 0.634), ("取消", 0.345, 0.633), ("•", 0.534, 0.634), ("Go Now", 0.665, 0.635), ("≤Administrative Index", 0.097, 0.722),
    ("56/100", 0.205, 0.722), ("☰ Economic Activity", 0.095, 0.814), ("30/100", 0.205, 0.816), ("Time remaining until operations review", 0.693, 0.845),
    ("D-3", 0.933, 0.845), ("Public Order Index", 0.106, 0.906), ("48/100", 0.205, 0.908), ("Affinity", 0.581, 0.923), ("10", 0.738, 0.925),
)
RESULT_UNLOCKED = (
    ("Policy Office ?", 0.152, 0.046), ("B-Grade", 0.345, 0.056), ("Plasma Front Breakthrough", 0.583, 0.055), ("N", 0.973, 0.03), ("D", 0.103, 0.153),
    ("From prep to execution, flawless decision!", 0.674, 0.174), ("Administrative Index", 0.618, 0.35), ("48", 0.843, 0.347), (">", 0.876, 0.35),
    ("56", 0.939, 0.347), ("窗", 0.518, 0.42), ("Public Order Index", 0.611, 0.42), ("51", 0.845, 0.418), ("48", 0.94, 0.417),
    ("Items Obtained", 0.6, 0.49), ("Current Grade", 0.117, 0.561), ("10", 0.947, 0.574), ("Happiness", 0.081, 0.633), ("31/100", 0.206, 0.633),
    ("Administrative lndex", 0.096, 0.722), ("56/100", 0.206, 0.723), ("Economic Actity", 0.096, 0.814), ("30/100", 0.205, 0.816),
    ("Time remaining until operations review", 0.693, 0.845), ("D-3", 0.933, 0.845), ("Public Order Index", 0.095, 0.904), ("48/100", 0.205, 0.909),
    ("Affinity", 0.582, 0.923), ("▲ 10", 0.73, 0.925),
)
GO_NOW = (0.665, 0.635)
# The card the second approval of a chain opened, and Ark City's overview its 确认 led to.
CHAIN_CARD = (
    ("Calamity Relief Operations", 0.685, 0.345), ("gation Optimization Completed Na", 0.767, 0.394),
    ("Retain Administrative Index 50 or higher", 0.743, 0.481), ("56/50", 0.927, 0.481),
    ("Retain Economic Activity 55 or higher", 0.736, 0.554), ("30/55", 0.928, 0.553),
    ("Retain Public Order Index 55 or higher", 0.736, 0.625), ("51/55", 0.928, 0.625),
    ("Achievement Reward", 0.651, 0.703), ("=", 0.648, 0.759), ("60", 0.621, 0.840), ("64,000", 0.681, 0.840),
    ("确认", 0.917, 0.918),
)
# The card's `<chain> Completed` line is a marquee: some reads catch only part of it.
CHAIN_CARD_MARQUEE = tuple((":tedNavigationOptimizationComr", x, y) if text == "gation Optimization Completed Na" else (text, x, y)
                           for text, x, y in CHAIN_CARD)
AFTER_CHAIN_CARD = (
    ("方舟城市", 0.123, 0.047), ("?", 0.170, 0.045), ("N", 0.972, 0.031), ("Main Street", 0.308, 0.244), ("Academy", 0.692, 0.231),
    ("Vacation Spot", 0.223, 0.480), ("Administrative District", 0.805, 0.454), ("Policy Office +Starshine Diner", 0.286, 0.922),
    ("Garden Cafe", 0.444, 0.922), ("Research", 0.668, 0.907), ("前", 0.781, 0.869), ("创伤中心", 0.556, 0.924), ("Facility", 0.668, 0.938),
    ("Nono's Shop", 0.781, 0.923),
)
# The Lobby read twice with its waiting policy's caption and no count while one policy waited, the player's name left out.
LOBBY_CAPTION_ONLY = (
    ("等级", 0.055, 0.049), ("36", 0.055, 0.09), ("N", 0.136, 0.033), ("28%", 0.107, 0.084), ("1/240+", 0.709, 0.048), ("月", 0.846, 0.031),
    ("N", 0.972, 0.03), ("FT", 0.775, 0.076), ("★", 0.778, 0.056), ("F2", 0.836, 0.077), ("F3", 0.898, 0.076), ("Q", 0.959, 0.076),
    ("Chapter 4 Completed", 0.844, 0.194), ("故事", 0.884, 0.156), ("0/1", 0.064, 0.261), ("time(s) at the Ark City Resear", 0.146, 0.234),
    ("Operational Command", 0.828, 0.267), ("N", 0.047, 0.336), ("Simulation", 0.874, 0.353), ("F4", 0.035, 0.397), ("Chaos", 0.891, 0.442),
    ("Awaiting policies", 0.851, 0.553), ("方舟城市", 0.883, 0.521), ("Combatants", 0.868, 0.617), ("N", 0.049, 0.736), ("营救", 0.886, 0.705),
    ("3d7h", 0.941, 0.832), ("Dahlia", 0.16, 0.925), ("Rate up", 0.161, 0.893), ("Uponthe SnW", 0.889, 0.925), ("APromrse", 0.895, 0.887),
)
LOBBY_CAPTION_ONLY_LATER = (
    ("等级", 0.055, 0.049), ("N", 0.136, 0.032), ("36", 0.055, 0.091), ("28%", 0.107, 0.084), ("2/240+", 0.707, 0.046), ("FT", 0.777, 0.076),
    ("★", 0.777, 0.053), ("F2", 0.836, 0.077), ("F3", 0.898, 0.076), ("Q", 0.959, 0.076), ("Chapter 4 Completed", 0.844, 0.194), ("故事", 0.884, 0.156),
    ("n 1 time(s) at the Ark City Res", 0.144, 0.234), ("0/1", 0.064, 0.262), ("Operational Command", 0.828, 0.267), ("N", 0.047, 0.336),
    ("Simulation", 0.874, 0.353), ("F4", 0.036, 0.397), ("Chaos", 0.891, 0.442), ("Awaiting policies", 0.851, 0.553), ("方舟城市", 0.883, 0.521),
    ("Combatants", 0.868, 0.617), ("营救", 0.887, 0.705), ("N", 0.049, 0.736), ("C", 0.023, 0.815), ("3d7h", 0.941, 0.832), ("Dahlia", 0.161, 0.926),
    ("Rate up", 0.161, 0.893), ("Uponthe SnW", 0.889, 0.925), ("APromrse", 0.895, 0.887),
)
# Nono's greeting on the day's first Ark City visit: her first line while it types, whole, with her name misread and a
# stray digit, then her second line.
GREETING_TYPING = (("Nono", 0.121, 0.754), ("Captain! W", 0.141, 0.832))
GREETING_FIRST = (("Nono", 0.122, 0.755), ("Captain! Welcome back!", 0.2, 0.835), ("Space", 0.936, 0.912))
GREETING_MISREAD = (("Vono", 0.122, 0.755), ("Captain! Welcome back!", 0.2, 0.835), ("9", 0.417, 0.873), ("Space", 0.937, 0.912))
GREETING_SECOND = (("Nono", 0.122, 0.755), ("How was your day?", 0.179, 0.837), ("Space", 0.936, 0.912))
# The other greeting, two lines, read once with her name misread and a stray digit.
GREETING_OTHER = (
    (("Nono", 0.123, 0.755), ("City Guide Nono, ready for duty!", 0.235, 0.837), ("Space", 0.936, 0.912)),
    (("Nono", 0.123, 0.755), (".Hehe. Sounded a little like an agent there, right?", 0.313, 0.835), ("Space", 0.936, 0.912)),
    (("Vono", 0.123, 0.753), ("City Guide Nono, ready for duty!", 0.235, 0.837), ("9", 0.432, 0.879), ("Space", 0.936, 0.912)),
)
# Ark City's tutorial story, where Nono speaks under the story bar's keys at the top right.
STORY_SCENE = (
    ("M", 0.767, 0.054), ("Z", 0.767, 0.076), ("R", 0.830, 0.079), ("Ctrl", 0.894, 0.079), ("M", 0.894, 0.049), ("(Q", 0.959, 0.079),
    ("Nono", 0.118, 0.754), ("So, what do you think? A safer Ark City, brought to you by Nono", 0.376, 0.835),
)
# A story scene in Ark City with its skip prompt over Nono's line.
STORY_SKIP_PROMPT = (
    ("Do you want to skip this story?", 0.501, 0.413), ("Ctrl", 0.393, 0.492), ("Do not show until next login", 0.520, 0.530),
    ("进入", 0.537, 0.594), ("取消", 0.348, 0.631), ("确认", 0.667, 0.631), ("Nono", 0.118, 0.753),
    ("So, what do you think? A safer Ark City, brought to you by Nono and Elaine!", 0.426, 0.837), ("Space", 0.936, 0.912),
)
# Today's document with the left option paying 20 Policy Points, which the rule picks.
DOC_LEFT = tuple(("×20", x, y) if (name, x) == ("×10", 0.57) else (name, x, y) for name, x, y in DOC_TODAY)
# Today's document with a mark read before an item line, the way OCR reads a line's triangle or reward icon. The rule
# picks the left option in each. A rise: Public Order +3 and 10 Policy Points, or Public Order +2 and 10.
DOC_RISE_MARK = tuple(box for box in DOC_TODAY if box[0] not in ("Obtain Cute Rabbit", "Dollx1")) + (
    ("▲Increase Public Order", 0.62, 0.364), ("Index by 3", 0.58, 0.398))
# A reduction: the Cute Rabbit Doll and 10 Policy Points, or Public Order +2, Happiness -1 and 10.
DOC_REDUCE_MARK = DOC_TODAY + (("▼Reduce Happiness by 1", 0.85, 0.52),)
# A reward icon: Public Order +1 and 10 Policy Points, or 10 Policy Points.
DOC_ICON_MARK = tuple(
    ("回Obtain Policy Point", x, y) if (name, x) == ("Obtain Policy Point", 0.622) else (name, x, y) for name, x, y in DOC_TODAY
    if name not in ("Obtain Cute Rabbit", "Dollx1", "Increase Public Order", "Index by 2")) + (
    ("Increase Public Order", 0.62, 0.364), ("Index by 1", 0.58, 0.398))
# The 20 Policy Points document with its left reward line misread: a mark read as a letter, or the line not read at all.
DOC_LETTER_MARK = tuple(("E Obtain Policy Point", x, y) if (name, x) == ("Obtain Policy Point", 0.622) else (name, x, y)
                        for name, x, y in DOC_LEFT)
DOC_LOST_LINE = tuple(box for box in DOC_LEFT if (box[0], box[1]) != ("Obtain Policy Point", 0.622))
# A reward line read only in part, where the rule picks the left option: misspelt, or `Point` split off its label and read
# a hair higher. And the left option's Policy Points read into the right column as well.
DOC_MISSPELT = tuple(("Obtain Pollcy Point", x, y) if name == "回Obtain Policy Point" else (name, x, y) for name, x, y in DOC_ICON_MARK)
DOC_SPLIT_POINT = tuple(box for box in DOC_ICON_MARK if box[0] != "回Obtain Policy Point") + (
    ("Obtain Policy", 0.60, 0.4545), ("Point", 0.66, 0.454))
DOC_RISE = tuple(("Increase Public Order", x, y) if name == "▲Increase Public Order" else (name, x, y) for name, x, y in DOC_RISE_MARK)
DOC_TWICE = tuple(box for box in DOC_RISE if box[0] not in ("Increase Public Order", "Index by 2") or box[1] < 0.74) + (
    ("Obtain Policy Point", 0.873, 0.52), ("×10", 0.82, 0.55))
# Index lines that must not vanish: a misspelt `Reduce` line on the right, apart, glued under the reward and glued under
# the rise; a `Reduce` line marked by a letter, its amount lost; and a left option whose title begins with `Reduce`.
DOC_MISSPELT_REDUCE = {
    "apart": DOC_TODAY + (("Reduoe Happiness by 1", 0.85, 0.52),),
    "under the reward": DOC_TODAY + (("Reduoe Happiness by 1", 0.85, 0.48),),
    "under the rise": DOC_TODAY + (("Reduoe Happiness by 1", 0.85, 0.39),),
}
DOC_LETTER_REDUCE = DOC_TODAY + (("v Reduce Happiness", 0.85, 0.48),)
DOC_REDUCE_TITLE = tuple(("Reduce Patrol Hours and", x, y) if name == "Immediate Emergency Repair and" else (name, x, y)
                         for name, x, y in DOC_RISE)
# Two more reads of the first document, its left reward label one item gap (0.049) below the `by1` that ends the line above.
DOC_FIRST_ITEM_GAP = {
    "first read": (
        ("Policy Office", 0.140, 0.047), ("N", 0.972, 0.029), ("C-Grade", 0.346, 0.057), ("Systematic Emergency Evacuation", 0.583, 0.056),
        ("26", 0.122, 0.151), ("Area Closure Process", 0.608, 0.219), ("Improvement", 0.607, 0.257), ("Evacuation Drills", 0.861, 0.222),
        ("Regularization of", 0.863, 0.186), ("①", 0.528, 0.314), (") 1 Day(s) Reduced", 0.595, 0.312), ("①1 Day(s) Reduced", 0.838, 0.277),
        ("Increase Administrative", 0.595, 0.365), ("Index by 2", 0.803, 0.362), ("Increase Administrative", 0.847, 0.332), ("Index by 3", 0.552, 0.399),
        ("Reduce Public Order Index", 0.606, 0.450), ("×10", 0.820, 0.448), ("Obtain Policy Point", 0.873, 0.417),
        ("Management Index will vary depending", 0.289, 0.529), ("The Time Required and Effect on City", 0.284, 0.494), ("by1", 0.532, 0.486),
        ("on the proposal, soread carefully", 0.268, 0.563), ("×10", 0.571, 0.567), ("Obtain Policy Point", 0.623, 0.535), ("Happiness", 0.093, 0.634),
        ("before giving it your stamp of approval!", 0.290, 0.597), ("。Administrative Index", 0.096, 0.723), ("25/100", 0.206, 0.724),
        ("Economic Activity", 0.095, 0.815), ("25/100", 0.206, 0.816), ("®", 0.043, 0.901), ("Public Order Index", 0.105, 0.907), ("25/100", 0.206, 0.908),
        ("Drag the stamp onto the document to approve it", 0.735, 0.951),
    ),
    "second read": (
        ("Policy Office", 0.140, 0.047), ("N", 0.972, 0.029), ("C-Grade", 0.346, 0.057), ("Systematic Emergency Evacuation", 0.583, 0.056),
        ("26", 0.122, 0.150), ("Area Closure Process", 0.608, 0.219), ("Improvement", 0.607, 0.257), ("Evacuation Drills", 0.861, 0.222),
        ("Regularization of", 0.863, 0.187), ("1 Day(s) Reduced", 0.586, 0.312), ("①1 Day(s) Reduced", 0.838, 0.277), ("Increase Administrative", 0.595, 0.365),
        ("Increase Administrative", 0.847, 0.332), ("Index by 2", 0.803, 0.362), ("Index by 3", 0.552, 0.399), ("Reduce Public Order Index", 0.606, 0.450),
        ("×10", 0.820, 0.448), ("Obtain Policy Point", 0.872, 0.417), ("Management Index will vary depending", 0.289, 0.529),
        ("The Time Required and Effect on City", 0.284, 0.494), ("by1", 0.532, 0.486), ("before giving it yourstamp of approval!", 0.290, 0.597),
        ("on the proposal, soread carefully", 0.269, 0.563), ("×10", 0.571, 0.567), ("Obtain Policy Point", 0.623, 0.535), ("Happiness", 0.092, 0.634),
        ("。Administrative Index", 0.096, 0.723), ("25/100", 0.206, 0.723), ("☰ Economic Activity", 0.094, 0.815), ("25/100", 0.206, 0.816),
        ("Public Order Index", 0.105, 0.907), ("25/100", 0.206, 0.908), ("Drag the stamp onto the document to approve it", 0.735, 0.951),
    ),
}


def left_pays_twenty(texts, label="Obtain Policy Point"):
    """Make the left option pay 20 Policy Points, which the rule picks, its reward label read as `label`."""
    return tuple((label, x, y) if name == "Obtain Policy Point" and x < 0.74 else ("×20", x, y) if name == "×10" and x < 0.74
                 else (name, x, y) for name, x, y in texts)


MISREAD_OBTAIN = ("Obtaln Policy Point", "0btain Policy Point")
# The stamp's drag as `swipe_relative` gets it: from, to, seconds.
STAMP = daily.STAMP_FROM + daily.STAMP_TO_RIGHT + (daily.DRAG_DURATION,)

# The card a Chaos energy storm raises over the Policy Office.
STORM = (
    ("Detecting a Chaos energy storm", 0.353, 0.443), ("Happiness", 0.737, 0.423), ("V6 25/100", 0.923, 0.424),
    ("An unexpected Chaos energy storm has been detected on a", 0.384, 0.500), ("planet near our flight path", 0.254, 0.535),
    ("Administrative Index", 0.766, 0.502), ("31", 0.895, 0.504), ("25/100", 0.942, 0.505),
    ("The influence of the Chaos energy has caused abnormalities in", 0.396, 0.575), ("Ark City's systems", 0.226, 0.612),
    ("Economic Activity", 0.764, 0.584), ("30/100", 0.943, 0.586),
    ("To defend against further threats, the extent of the damage must", 0.405, 0.649),
    ("be assessed and the systems brought back online.", 0.347, 0.688), ("Public Order Index", 0.765, 0.662), ("2625/100", 0.920, 0.665),
    ("点击屏幕关闭窗口", 0.501, 0.939),
)
# Calamity Relief Operations, which the closed card leads to, before an objective is chosen.
RELIEF = (
    ("Calamity Relief Operations", 0.201, 0.045), ("Begin Calamity Relief Operations", 0.334, 0.143), ("D-26", 0.192, 0.246),
    ("Time remaining until operations review", 0.297, 0.192), ("Electromagnetic Field", 0.138, 0.334), ("Stabilization", 0.101, 0.371),
    ("Chaos Energy Absorption and", 0.491, 0.331), ("Conversion", 0.417, 0.372), ("Dimension Distortion Research", 0.813, 0.369),
    ("Retain Happiness 55 or higher", 0.176, 0.443), ("25/55", 0.096, 0.473), ("Retain Happiness 50 or higher", 0.494, 0.442),
    ("25/50", 0.414, 0.474), ("Retain Happiness 55 or higher", 0.813, 0.460), ("25/50", 0.096, 0.562),
    ("Retain Administrative Index 55 or higher", 0.512, 0.530), ("25/55", 0.733, 0.492),
    ("Retain Administrative Index 50 or higher", 0.195, 0.531), ("25/55", 0.415, 0.562),
    ("Retain Administrative Index 55 or higher", 0.832, 0.550), ("25/55", 0.733, 0.582),
    ("Retain Public Order Index 55 or higher", 0.195, 0.620), ("25/55", 0.096, 0.652), ("25/55", 0.415, 0.652),
    ("Retain Public Order Index 55 or higher", 0.514, 0.620), ("Retain Public Order Index 50 or higher", 0.832, 0.638),
    ("Achievement Reward", 0.122, 0.705), ("Achievement Reward", 0.441, 0.705), ("25/50", 0.734, 0.670), ("B", 0.122, 0.752),
    ("A", 0.192, 0.751), ("B", 0.441, 0.752), ("A", 0.510, 0.751), ("S", 0.579, 0.751), ("Achievement Reward", 0.759, 0.722),
    ("S", 0.260, 0.752), ("B", 0.760, 0.770), ("60", 0.098, 0.831), ("11", 0.168, 0.833), ("11", 0.236, 0.831), ("11", 0.305, 0.833),
    ("60", 0.415, 0.831), ("64,000", 0.473, 0.832), ("64,000", 0.542, 0.832), ("64,000", 0.610, 0.832), ("60", 0.735, 0.852),
    ("10", 0.804, 0.851), ("10", 0.872, 0.851), ("10", 0.941, 0.850),
)
# Ark City's overview, where the choice's back arrow leads.
OVERVIEW_AFTER = (
    ("方舟城市", 0.123, 0.047), ("?", 0.170, 0.045), ("N", 0.972, 0.031), ("Main Street", 0.309, 0.246), ("Academy", 0.692, 0.231),
    ("Vacation Spot", 0.223, 0.480), ("Administrative District", 0.805, 0.454), ("Policy Office+Starshine Diner", 0.288, 0.922),
    ("Garden Cafe", 0.444, 0.922), ("Research", 0.668, 0.907), ("m", 0.781, 0.863), ("创伤中心", 0.555, 0.924), ("Facility", 0.668, 0.938),
    ("Nono's Shop", 0.781, 0.923),
)


class Policies(Daily):
    """Daily with the policy approvals left in, every chore before them done unless a test says otherwise."""

    def setUp(self):
        super().setUp()
        for patcher in self.new_chores_left_out:
            patcher.stop()
        self.before_policies()

    def before_policies(self):
        """Count every chore before the policies as done, the mail claimed."""
        steps = self.state()["steps"]
        for step in daily.STEPS:
            if step.name == daily.POLICIES:
                break
            steps[step.name] = daily.DONE
        self.state()["mail"] = "claimed"

    def passes(self, texts, count=1):
        """Show a screen for `count` passes, a second apart, stopping once Daily has stopped."""
        for _ in range(count):
            if self.task.disabled:
                return
            run_pass(self.task.show(texts))
            self.tick()

    def entered(self):
        self.state()["entered"] = daily.POLICIES

    def options(self, texts):
        return daily.document_options(self.task.show(texts))


class TestChoice(Policies):

    def test_the_four_documents_on_record_each_choose_the_right_option(self):
        for label, texts in (("first", DOC_FIRST), ("notes", DOC_NOTES), ("disks", DOC_DISKS), ("today", DOC_TODAY)):
            with self.subTest(label):
                options = self.options(texts)
                self.assertEqual("right", daily.policy_choice(options["left"], options["right"]))

    def test_the_columns_read_each_item_with_the_amount_ocr_split_off_it(self):
        self.assertEqual({"left": daily.Option(10, 0, 0, 0), "right": daily.Option(10, 0, 0, 2)}, self.options(DOC_TODAY))
        self.assertEqual({"left": daily.Option(10, 0, 1, 3), "right": daily.Option(0, 1, 0, 2)}, self.options(DOC_NOTES))
        self.assertEqual({"left": daily.Option(10, 0, 1, 3), "right": daily.Option(10, 0, 0, 0)}, self.options(DOC_DISKS))
        self.assertEqual({"left": daily.Option(10, 0, 1, 3), "right": daily.Option(10, 0, 0, 2)}, self.options(DOC_FIRST))

    def test_an_item_that_pays_by_its_number_without_its_number_leaves_the_document_unread(self):
        unread = tuple(box for box in DOC_TODAY if (box[0], box[1]) != ("×10", 0.82))
        self.assertIsNone(self.options(unread))
        self.assertIsNone(self.options(tuple(box for box in DOC_TODAY if box[1] < 0.74 or box[1] > 0.95 or box[2] > 0.72)))

    def test_synthetic_documents(self):
        option = daily.Option
        cases = {
            "two Notes beat ten Policy Points": (option(10, 0, 0, 0), option(0, 2, 0, 0), "right"),
            "twenty Policy Points beat one Note": (option(20, 0, 0, 0), option(0, 1, 0, 0), "left"),
            "a reduction loses a tie on the right": (option(10, 0, 0, 0), option(10, 0, 1, 5), "left"),
            "a reduction loses a tie on the left": (option(10, 0, 1, 5), option(10, 0, 0, 0), "right"),
            "the larger rise wins what is left": (option(10, 0, 0, 3), option(10, 0, 0, 2), "left"),
            "a full tie goes right": (option(10, 0, 0, 2), option(10, 0, 0, 2), "right"),
        }
        for label, (left, right, wanted) in cases.items():
            with self.subTest(label):
                self.assertEqual(wanted, daily.policy_choice(left, right))

    def test_a_mark_before_an_item_line_is_no_part_of_the_item(self):
        option = daily.Option
        self.assertEqual({"left": option(10, 0, 0, 3), "right": option(10, 0, 0, 2)}, self.options(DOC_RISE_MARK))
        self.assertEqual({"left": option(10, 0, 0, 0), "right": option(10, 0, 1, 2)}, self.options(DOC_REDUCE_MARK))
        self.assertEqual({"left": option(10, 0, 0, 1), "right": option(10, 0, 0, 0)}, self.options(DOC_ICON_MARK))

    def test_an_item_line_daily_cannot_place_leaves_the_document_unread(self):
        for label, texts in (("letter", DOC_LETTER_MARK), ("lost line", DOC_LOST_LINE)):
            with self.subTest(label):
                self.assertIsNone(self.options(texts))

    def test_a_reward_line_read_only_in_part_or_listed_twice_leaves_the_document_unread(self):
        for label, texts in (("misspelt", DOC_MISSPELT), ("split off", DOC_SPLIT_POINT), ("twice", DOC_TWICE)):
            with self.subTest(label):
                self.assertIsNone(self.options(texts))
        self.assertEqual({"left": daily.Option(10, 0, 0, 3), "right": daily.Option(10, 0, 0, 2)}, self.options(DOC_RISE))

    def test_an_index_line_that_cannot_count_leaves_the_document_unread(self):
        cases = dict(DOC_MISSPELT_REDUCE, letter=DOC_LETTER_REDUCE, title=DOC_REDUCE_TITLE)
        for label, texts in cases.items():
            with self.subTest(label):
                self.assertIsNone(self.options(texts))

    def test_a_misread_reward_label_one_item_gap_below_the_line_above_leaves_the_document_unread(self):
        option = daily.Option
        for read, texts in DOC_FIRST_ITEM_GAP.items():
            with self.subTest(read):
                self.assertEqual({"left": option(10, 0, 1, 3), "right": option(10, 0, 0, 2)}, self.options(texts))
                self.assertEqual({"left": option(20, 0, 1, 3), "right": option(10, 0, 0, 2)}, self.options(left_pays_twenty(texts)))
            for label in MISREAD_OBTAIN:
                with self.subTest(read, label=label):
                    self.assertIsNone(self.options(left_pays_twenty(texts, label)))

    def test_the_duration_line_is_no_reduce_line(self):
        for text in ("1 Day(s) Reduced", "①1 Day(s) Reduced", ") 1 Day(s) Reduced"):
            with self.subTest(text):
                texts = tuple(box for box in DOC_TODAY if (box[0], box[1]) != ("1 Day(s) Reduced", 0.586)) + ((text, 0.586, 0.312),)
                self.assertEqual({"left": daily.Option(10, 0, 0, 0), "right": daily.Option(10, 0, 0, 2)}, self.options(texts))

    def test_negative_control_notes_scored_as_nothing_flip_the_notes_document_left_and_nothing_drags(self):
        with mock.patch.object(daily, "NOTE_POINTS", 0):
            options = self.options(DOC_NOTES)
            self.assertEqual("left", daily.policy_choice(options["left"], options["right"]))
            self.entered()
            self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)


class TestStamp(Policies):

    def setUp(self):
        super().setUp()
        self.entered()

    def test_a_right_document_is_stamped_on_a_fresh_read_two_seconds_after_it_first_read_whole(self):
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE)
        self.assertEqual([], self.task.swipes)
        self.passes(DOC_NOTES)
        self.assertEqual([STAMP], self.task.swipes)
        self.assertEqual([], self.task.clicks)

    def test_the_stamp_is_dragged_by_ok_scripts_swipe_as_the_debug_port_drags(self):
        # The debug port's drag takes the stamp on the live client, from the stamp's body to inside the right document,
        # where a slower down, step and up drag left it on its stand.
        for label, interaction in (("PostMessage", self.task.executor.interaction), ("another interaction", object())):
            with self.subTest(label):
                self.task = Task()
                self.task.executor.interaction = interaction
                self.before_policies()
                self.entered()
                self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
                self.assertEqual([(0.734, 0.78, 0.86, 0.40, 0.2)], self.task.swipes)
                self.assertEqual(remote.DRAG_DURATION, self.task.swipes[0][-1])
                self.assertEqual([], [event for event in self.task.events if event[0] in ("mouse_down", "move", "mouse_up")])

    def test_skip_tutorial_refuses_the_stamp_drag_at_its_ends_before_any_input(self):
        sent = []
        self.task.swipe = types.MethodType(skip_tutorial.guarding_swipe(lambda task, *points, **kwargs: sent.append(points)), self.task)
        self.task.swipe_relative = types.MethodType(ExecutorOperation.swipe_relative, self.task)
        with mock.patch.object(skip_tutorial, "check", side_effect=TaskDisabledException()) as check:
            with self.assertRaises(TaskDisabledException):
                self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        check.assert_called_once_with(self.task, [(1409, 842), (1651, 432)], "drag")
        self.assertEqual([], sent)
        self.assertEqual([], self.task.events)

    def test_a_document_still_drawing_restarts_its_two_seconds(self):
        drawing = tuple(box for box in DOC_NOTES if box[0] != "Notes x1")
        self.passes(DOC_NOTES)
        self.passes(drawing)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE)
        self.assertEqual([], self.task.swipes)
        self.passes(DOC_NOTES)
        self.assertEqual([STAMP], self.task.swipes)

    def test_a_left_document_is_never_stamped_and_the_chore_goes_back_with_a_note(self):
        self.passes(DOC_LEFT, count=daily.DOCUMENT_SETTLE + 1 + daily.NAV_WAIT)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK, daily.DOCUMENT_BACK)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
        self.assertIn("Crisis Management Countermeasure: the rule picks the left option, which Daily does not approve yet",
                      daily.policies_summary(self.state()))

    def test_a_mark_before_an_item_line_never_ends_in_a_drag_against_the_rule(self):
        for label, texts in (("rise", DOC_RISE_MARK), ("reduction", DOC_REDUCE_MARK), ("icon", DOC_ICON_MARK)):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.DOCUMENT_WAIT + 1)
                self.assertEqual([], self.task.swipes)
                self.assertIn(daily.TARGETS[daily.DOCUMENT_BACK], self.task.clicks)
                self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])

    def test_a_document_with_an_item_line_daily_cannot_place_is_never_stamped(self):
        for label, texts in (("letter", DOC_LETTER_MARK), ("lost line", DOC_LOST_LINE)):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.DOCUMENT_WAIT + 1)
                self.assertEqual([], self.task.swipes)
                self.assertPressed(daily.DOCUMENT_BACK)
                self.assertIn("Crisis Management Countermeasure: its options did not read", daily.policies_summary(self.state()))

    def test_a_misread_reward_label_one_item_gap_below_the_line_above_is_never_stamped(self):
        for read, texts in DOC_FIRST_ITEM_GAP.items():
            for label in MISREAD_OBTAIN:
                with self.subTest(read, label=label):
                    self.task = Task()
                    self.before_policies()
                    self.entered()
                    self.passes(left_pays_twenty(texts, label), count=daily.DOCUMENT_WAIT + 1)
                    self.assertEqual([], self.task.swipes)
                    self.assertPressed(daily.DOCUMENT_BACK)
                    self.assertIn("Systematic Emergency Evacuation: its options did not read", daily.policies_summary(self.state()))
            with self.subTest(read, label="clean"):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.DOCUMENT_SETTLE + 1)
                self.assertEqual([STAMP], self.task.swipes)

    def test_a_document_with_a_half_read_reward_or_index_line_is_never_stamped(self):
        cases = {"misspelt reward": DOC_MISSPELT, "split reward": DOC_SPLIT_POINT, "twice": DOC_TWICE, "letter reduce": DOC_LETTER_REDUCE,
                 "reduce title": DOC_REDUCE_TITLE}
        cases.update((f"misspelt reduce {label}", texts) for label, texts in DOC_MISSPELT_REDUCE.items())
        for label, texts in cases.items():
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.DOCUMENT_WAIT + 1)
                self.assertEqual([], self.task.swipes)
                self.assertPressed(daily.DOCUMENT_BACK)
                self.assertIn("its options did not read", daily.policies_summary(self.state()))

    def test_a_second_document_that_reads_like_the_one_approved_waits_its_settle_and_gets_its_own_drags(self):
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(DOC_NOTES, count=daily.STAMP_WAIT)
        self.passes(RESULT_NOTES)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.passes(DOC_NOTES)
        self.assertEqual([STAMP, STAMP, STAMP], self.task.swipes)
        self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])

    def test_no_drag_with_a_price_or_crystals_anywhere_on_the_document(self):
        for word in ("Crystal x60", "Purchase", "$4.99"):
            with self.subTest(word):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(DOC_NOTES + ((word, 0.62, 0.60),), count=daily.DOCUMENT_SETTLE + 1)
                self.assertEqual([], self.task.swipes)
                self.assertPressed(daily.DOCUMENT_BACK)
                self.assertIn("which Daily never approves", daily.policies_summary(self.state()))

    def test_no_drag_when_either_option_charges_units_or_sets_a_tax_rate(self):
        # As steve's policy reader reads a charge: a Units cost, alone, glued under `Notes x1`, OCR's run-together form,
        # split over two boxes or written like a reward, and a tax rate, whole or split, on the right option the rule
        # picks and on the left one. The first box of a split line is the one the note names.
        for boxes in ((("Consume 1,000 Units", 0.86, 0.60),), (("Consume 1,000 Units", 0.86, 0.48),), (("Consume1000 Units", 0.86, 0.60),),
                      (("Set Tax Rate to 4% for 2 hours", 0.86, 0.60),), (("Consume 1,000 Units", 0.62, 0.60),),
                      (("Set Tax Rate to 4% for 2 hours", 0.62, 0.60),), (("Consume", 0.84, 0.60), ("1,000 Units", 0.88, 0.63)),
                      (("Consume Units x1,000", 0.86, 0.60),), (("Set Tax", 0.84, 0.60), ("Rate to 4% for 2 hours", 0.88, 0.63)),
                      (("Consume", 0.60, 0.60), ("1,000 Units", 0.64, 0.63))):
            with self.subTest(boxes=boxes):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(DOC_NOTES + boxes, count=daily.DOCUMENT_SETTLE + 1)
                self.assertEqual([], self.task.swipes)
                self.assertPressed(daily.DOCUMENT_BACK)
                note = f"Stabilization Field Control: the document reads {boxes[0][0]!r}, which Daily never approves"
                self.assertIn(note, self.task.logged)
                self.assertIn(note, daily.policies_summary(self.state()))

    def test_a_stamp_that_opens_nothing_is_retried_once_then_the_chore_goes_back(self):
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(DOC_NOTES, count=daily.STAMP_WAIT)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.passes(DOC_NOTES, count=daily.STAMP_WAIT)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)
        self.assertIn("Stabilization Field Control: the stamp did not take", daily.policies_summary(self.state()))
        self.assertEqual(0, self.task.disabled)

    def test_the_result_is_closed_once_on_its_open_middle_and_the_approval_counted(self):
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_NOTES, count=daily.NAV_WAIT)
        self.assertPressed(daily.POLICY_RESULT_CLOSE)
        self.assertEqual([("Stabilization Field Control", "1 Research Note and indices up 2")], self.state()["policies"]["approved"])

    def test_the_approvals_stop_at_three_a_run(self):
        self.state()["policies"]["approved"].extend([("a", "b")] * daily.APPROVAL_CAP)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)

    def test_the_drags_stop_at_six_a_run(self):
        self.state()["policies"]["stamps"] = daily.STAMP_CAP
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)

    def assertGoNowNeverPressed(self):
        """Check no tap came near the popup's Go Now, which other dialogs share as their 确认's place, so it is no global rule."""
        for x, y in self.task.clicks:
            self.assertFalse(abs(x - GO_NOW[0]) < 0.05 and abs(y - GO_NOW[1]) < 0.03, f"pressed Go Now at ({x:.3f}, {y:.3f})")

    def approved_plasma_front(self):
        """Stand where the stamp on the B-Grade document has just been dragged and its result is awaited."""
        self.state()["policies"]["stamp"] = {"policy": "Plasma Front Breakthrough", "option": "10 Policy Points and indices up 8",
                                             "at": daily.time.monotonic()}

    def test_the_unlock_popup_over_the_result_gets_its_cancel_then_the_result_is_closed_and_counted(self):
        self.approved_plasma_front()
        self.passes(UNLOCK_POPUP)
        self.assertPressed(daily.UNLOCK_POPUP_CANCEL)
        self.passes(RESULT_UNLOCKED, count=daily.NAV_WAIT)
        self.assertPressed(daily.UNLOCK_POPUP_CANCEL, daily.POLICY_RESULT_CLOSE)
        self.assertEqual([("Plasma Front Breakthrough", "10 Policy Points and indices up 8")], self.state()["policies"]["approved"])
        self.assertEqual(0, self.task.disabled)
        self.assertGoNowNeverPressed()
        self.assertNothingForbidden()

    def test_a_pass_that_reads_only_part_of_the_popup_holds_the_result_tap(self):
        self.approved_plasma_front()
        partial = tuple(row for row in UNLOCK_POPUP if row[0] != "Go Now")
        self.passes(partial, count=2 * daily.NAV_WAIT)
        self.assertEqual([], self.task.clicks)
        self.passes(UNLOCK_POPUP)
        self.passes(RESULT_UNLOCKED, count=daily.NAV_WAIT)
        self.assertPressed(daily.UNLOCK_POPUP_CANCEL, daily.POLICY_RESULT_CLOSE)
        self.assertEqual([("Plasma Front Breakthrough", "10 Policy Points and indices up 8")], self.state()["policies"]["approved"])
        self.assertEqual(0, self.task.disabled)

    def test_a_partial_popup_gets_the_result_tap_once_it_has_shown_the_unknown_screen_time(self):
        self.approved_plasma_front()
        partial = tuple(row for row in UNLOCK_POPUP if row[0] != "Go Now")
        self.passes(partial, count=daily.UNKNOWN_SECONDS)
        self.assertEqual([], self.task.clicks)
        self.passes(partial)
        self.assertPressed(daily.POLICY_RESULT_CLOSE)

    def test_each_popup_gets_its_own_cancels(self):
        """Two approvals that each unlock a mission, each popup missing its first 取消: Daily never stops."""
        for document in (DOC_B_GRADE, DOC_NOTES):
            self.passes(document)
            self.approved_plasma_front()
            self.passes(UNLOCK_POPUP, count=daily.NAV_WAIT + 1)
            self.passes(RESULT_UNLOCKED, count=daily.NAV_WAIT)
        self.assertPressed(*[daily.UNLOCK_POPUP_CANCEL, daily.UNLOCK_POPUP_CANCEL, daily.POLICY_RESULT_CLOSE] * 2)
        self.assertEqual(0, self.task.disabled)

    def test_go_now_is_never_pressed_and_a_popup_that_stays_stops_daily_after_three_cancels(self):
        self.approved_plasma_front()
        self.passes(UNLOCK_POPUP, count=4 * daily.NAV_WAIT)
        self.assertPressed(*[daily.UNLOCK_POPUP_CANCEL] * daily.TAP_LIMITS[daily.UNLOCK_POPUP_CANCEL])
        self.assertStopped(f"{daily.UNLOCK_POPUP_CANCEL} was pressed 3 times")
        self.assertGoNowNeverPressed()
        self.assertNothingForbidden()

    def test_any_other_popup_is_left_to_the_handlers_below(self):
        """Without its title, its line or either button read in place it is not this popup, and the cancel is never pressed."""
        line = "Battle Mission Chapter 3 B5-1 has been unlocked."
        for name, texts in (
                ("another title", tuple(("Content locked", x, y) if text == "Battle Missions" else (text, x, y) for text, x, y in UNLOCK_POPUP)),
                ("another line", tuple(("Policy Recruitment is now available.", x, y) if text == line else (text, x, y) for text, x, y in UNLOCK_POPUP)),
                ("no Go Now", tuple(row for row in UNLOCK_POPUP if row[0] != "Go Now")),
                ("确认 for Go Now", tuple(("确认", x, y) if text == "Go Now" else (text, x, y) for text, x, y in UNLOCK_POPUP)),
                ("no 取消", tuple(row for row in UNLOCK_POPUP if row[0] != "取消")),
                ("确认 for 取消", tuple(("确认", x, y) if text == "取消" else (text, x, y) for text, x, y in UNLOCK_POPUP)),
                ("取消 off its place", tuple(("取消", 0.345, 0.733) if text == "取消" else (text, x, y) for text, x, y in UNLOCK_POPUP)),
                ("title off its place", tuple(("Battle Missions", 0.151, 0.046) if text == "Battle Missions" else (text, x, y)
                                              for text, x, y in UNLOCK_POPUP))):
            with self.subTest(name):
                self.assertFalse(daily.handle_daily_unlock_popup(self.task.show(texts)))
        self.assertEqual([], self.task.clicks)

    def test_the_popup_is_answered_ahead_of_the_policy_document_and_result_it_covers(self):
        names = [handler.__name__ for handler in daily.PAGE_HANDLERS]
        popup = names.index("handle_daily_unlock_popup")
        self.assertEqual(names.index("handle_daily_unlock_banner") + 1, popup)
        for later in ("handle_daily_policy_result", "handle_daily_policy_document", "handle_daily_policy_office", "handle_daily_unknown_screen"):
            with self.subTest(later):
                self.assertLess(popup, names.index(later))

    def test_off_the_chore_a_document_only_gets_its_back_arrow(self):
        self.state()["steps"][daily.POLICIES] = daily.DONE
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)

    def test_once_the_lobby_has_read_its_screens_are_no_longer_dailys(self):
        self.state()["steps"][daily.POLICIES] = daily.DONE
        self.state()["policies"]["home"] = True
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)
        self.assertEqual([], self.task.clicks)


class TestWay(Policies):

    def test_the_lobby_opens_ark_city_only_while_policies_wait(self):
        self.passes(LOBBY_POLICIES)
        self.assertPressed(daily.ARK_ENTRY)
        self.assertEqual(daily.POLICIES, self.state()["entered"])

    def test_a_lobby_without_waiting_policies_skips_the_chore_with_no_trace(self):
        for lobby in (LOBBY_NONE, LOBBY_ZERO):
            with self.subTest(lobby=lobby[-1][0]):
                self.task.clicks.clear()
                self.state()["steps"][daily.POLICIES] = daily.PENDING
                self.passes(lobby)
                self.assertNotIn(daily.TARGETS[daily.ARK_ENTRY], self.task.clicks)
                self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
                self.assertIsNone(daily.policies_summary(self.state()))

    def test_a_lobby_caption_without_its_count_opens_ark_city(self):
        for name, lobby in (("first", LOBBY_CAPTION_ONLY), ("later", LOBBY_CAPTION_ONLY_LATER)):
            with self.subTest(lobby=name):
                self.setUp()
                self.assertIsNone(daily.lobby_policies(self.task.show(lobby)))
                self.passes(lobby)
                self.assertPressed(daily.ARK_ENTRY)
                self.assertEqual(daily.POLICIES, self.state()["entered"])

    def test_the_lobby_count_still_reads_and_no_caption_still_reads_none(self):
        for lobby, count in ((LOBBY_POLICIES, 3), (LOBBY_TWO, 2), (LOBBY_ZERO, 0), (LOBBY_NONE, 0)):
            with self.subTest(count=count, caption=any(row[0].startswith("Awaiting") for row in lobby)):
                self.assertEqual(count, daily.lobby_policies(self.task.show(lobby)))

    def test_after_a_caption_without_its_count_an_office_counting_none_ends_the_chore(self):
        self.passes(LOBBY_CAPTION_ONLY)
        self.passes(OVERVIEW)
        self.passes(OFFICE_EMPTY)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.OFFICE_BACK)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
        self.assertIn("the Policy Office shows no policy waiting", daily.policies_summary(self.state()))

    def test_the_overview_opens_the_office_and_the_merged_label_is_no_refusal(self):
        self.entered()
        self.passes(OVERVIEW)
        self.assertPressed(daily.OFFICE_ENTRY)
        self.task.clicks.clear()
        merged = FakeBox("Policy Office+Starshine Diner", 0.288, 0.910, width=300, height=120)
        self.task.all_texts = [merged]
        self.assertEqual([merged], daily.boxes_at(self.task, daily.TARGETS[daily.OFFICE_ENTRY]))
        self.assertTrue(daily.press(self.task, daily.OFFICE_ENTRY))
        self.assertPressed(daily.OFFICE_ENTRY)
        self.assertEqual(0, self.task.disabled)

    def test_the_office_opens_the_card_once_it_has_settled(self):
        self.entered()
        self.passes(OFFICE, count=daily.SETTLE)
        self.assertEqual([], self.task.clicks)
        self.passes(OFFICE)
        self.assertPressed(daily.POLICY_CARD)

    def test_an_office_with_two_waiting_from_the_lobby_opens_its_card(self):
        self.passes(LOBBY_TWO)
        self.passes(OVERVIEW)
        self.passes(OFFICE_TWO, count=daily.SETTLE + 1)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD)
        self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])
        self.assertEqual([], self.state()["skips"])

    def test_the_office_is_known_by_its_bottom_line_alone_or_its_count_alone(self):
        for label, office in (("line", OFFICE_LINE_ONLY), ("count", OFFICE_COUNT_ONLY)):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(office, count=daily.SETTLE + 1)
                self.assertPressed(daily.POLICY_CARD)

    def test_an_office_counting_none_ends_the_chore_at_once_without_a_card_press_and_says_so(self):
        for label, office in (("empty", OFFICE_EMPTY), ("text in the card region", OFFICE_EMPTY + (("Stray words", 0.70, 0.55),))):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(office)
                self.assertPressed(daily.OFFICE_BACK)
                self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
                self.passes(office, count=daily.SETTLE + 1)
                self.assertNotIn(daily.TARGETS[daily.POLICY_CARD], self.task.clicks)
                self.assertEqual("policies approved: 0; the Policy Office shows no policy waiting", daily.policies_summary(self.state()))

    def test_the_card_is_never_pressed_where_propose_policy_lies_under_its_point(self):
        self.entered()
        covered = OFFICE + (("Propose policy", 0.730, 0.550),)
        self.passes(covered, count=daily.SETTLE + 1)
        self.assertPressed(daily.OFFICE_BACK)
        self.assertIn("Propose policy", daily.policies_summary(self.state()))

    def test_an_office_with_nothing_left_ends_the_chore_by_its_back_arrow(self):
        self.entered()
        self.passes(OFFICE_EMPTY, count=daily.SETTLE + 1)
        self.assertPressed(daily.OFFICE_BACK)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])

    def test_two_approvals_from_the_lobby_to_the_lobby_and_the_finish_line_names_them(self):
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(OFFICE, count=daily.SETTLE + 1)
        self.passes(DOC_DISKS, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_DISKS)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_NOTES)
        self.passes(OFFICE_EMPTY, count=daily.SETTLE + 1)
        self.passes(OVERVIEW)
        steps = self.state()["steps"]
        steps[daily.LATE] = steps[daily.EXPLORATION] = daily.DONE
        self.passes(LOBBY_POLICIES)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD, daily.POLICY_RESULT_CLOSE, daily.POLICY_RESULT_CLOSE,
                           daily.OFFICE_BACK, daily.ARK_BACK)
        self.assertStopped("; policies approved: 2 (Crisis Management Countermeasure for 10 Policy Points, "
                           "Stabilization Field Control for 1 Research Note and indices up 2).")

    def test_the_office_after_each_approval_opens_the_next_card_and_the_finish_line_names_them(self):
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(OFFICE, count=daily.SETTLE + 1)
        self.passes(DOC_DISKS, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_DISKS)
        self.passes(OFFICE_TWO, count=daily.SETTLE + 1)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_NOTES)
        self.passes(OFFICE_EMPTY, count=daily.SETTLE + 1)
        self.passes(OVERVIEW)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
        self.assertEqual([], self.state()["skips"])
        self.assertEqual("policies approved: 2 (Crisis Management Countermeasure for 10 Policy Points, "
                         "Stabilization Field Control for 1 Research Note and indices up 2)", daily.policies_summary(self.state()))
        steps = self.state()["steps"]
        steps[daily.LATE] = steps[daily.EXPLORATION] = daily.DONE
        self.passes(LOBBY_POLICIES)
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD, daily.POLICY_RESULT_CLOSE, daily.POLICY_CARD,
                           daily.POLICY_RESULT_CLOSE, daily.OFFICE_BACK, daily.ARK_BACK)
        self.assertStopped("; policies approved: 2 (Crisis Management Countermeasure for 10 Policy Points, "
                           "Stabilization Field Control for 1 Research Note and indices up 2).")

    def test_three_approvals_by_way_of_the_office_each_close_their_result_and_are_named(self):
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(OFFICE, count=daily.SETTLE + 1)
        for document, result, office in ((DOC_DISKS, RESULT_DISKS, OFFICE_TWO), (DOC_NOTES, RESULT_NOTES, OFFICE_ONE),
                                         (DOC_TODAY, RESULT_DISKS, OFFICE_EMPTY)):
            self.passes(document, count=daily.DOCUMENT_SETTLE + 1)
            self.passes(result)
            self.passes(office, count=daily.SETTLE + 1)
        self.passes(OVERVIEW)
        steps = self.state()["steps"]
        steps[daily.LATE] = steps[daily.EXPLORATION] = daily.DONE
        self.passes(LOBBY_POLICIES)
        self.assertEqual([STAMP] * 3, self.task.swipes)
        self.assertEqual([], self.state()["skips"])
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD, daily.POLICY_RESULT_CLOSE, daily.POLICY_CARD,
                           daily.POLICY_RESULT_CLOSE, daily.POLICY_CARD, daily.POLICY_RESULT_CLOSE, daily.OFFICE_BACK, daily.ARK_BACK)
        self.assertStopped("; policies approved: 3 (Crisis Management Countermeasure for 10 Policy Points, "
                           "Stabilization Field Control for 1 Research Note and indices up 2, "
                           "Crisis Management Countermeasure for 10 Policy Points and indices up 2).")

    def test_the_step_runs_after_invest_and_before_the_late_claims(self):
        names = [step.name for step in daily.STEPS]
        self.assertEqual(names.index(daily.INVEST) + 1, names.index(daily.POLICIES))
        self.assertEqual(names.index(daily.POLICIES) + 1, names.index(daily.LATE))

    def test_the_chore_is_timed_from_its_own_start_not_the_runs(self):
        self.state()["started"] -= 10 * daily.RUN_SECONDS
        self.assertFalse(daily.handle_daily_overtime(self.task))
        self.tick(daily.RUN_SECONDS - 1)
        self.assertFalse(daily.handle_daily_overtime(self.task))
        self.tick()
        self.assertTrue(daily.handle_daily_overtime(self.task))
        self.assertStopped("the policy approvals ran for 10 minutes")

    def test_an_awaited_stamp_rules_out_a_skip_on_an_unknown_screen(self):
        self.state()["policies"]["stamp"] = {"policy": "a", "option": "b", "at": 0}
        self.assertEqual("a policy stamp awaits its outcome", daily.hard_stop_sign(self.task.show(())))

    def test_the_new_limits(self):
        for target in (daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD, daily.DOCUMENT_BACK, daily.OFFICE_BACK, daily.ARK_BACK):
            self.assertEqual(3, daily.TAP_LIMITS[target])
        self.assertEqual(2, daily.TAP_LIMITS[daily.POLICY_RESULT_CLOSE])
        self.assertEqual((3, 2, 6), (daily.APPROVAL_CAP, daily.DOCUMENT_DRAGS, daily.STAMP_CAP))


class TestStormAndRelief(Policies):
    """The storm card closes on its caption, and the objective it leads to is left for the player while the run goes on."""

    LINE = "Calamity Relief Operations waits for an objective in the Policy Office, choose one there"

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(daily, "logger")
        patcher.start()
        self.addCleanup(patcher.stop)

    def to_card(self):
        """Walk from the Lobby into the Policy Office, where the card shows."""
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(STORM)

    def test_the_card_is_closed_by_one_press_on_its_caption(self):
        self.to_card()
        self.passes((), count=2)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.STORM_CLOSE)
        self.assertEqual([], self.task.keys)
        self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])

    def test_a_card_still_closing_gets_no_second_press(self):
        self.entered()
        self.passes(STORM, count=daily.NAV_WAIT)
        self.assertPressed(daily.STORM_CLOSE)

    def test_the_card_needs_its_title_and_its_caption_in_their_places(self):
        """Without the caption nothing is pressed either, the office reading under the card included."""
        no_caption = tuple(box for box in STORM if box[0] != "点击屏幕关闭窗口")
        no_title = tuple(box for box in STORM if box[0] != "Detecting a Chaos energy storm")
        for name, texts in (("no caption", no_caption), ("no title", no_title), ("no caption, over the office", no_caption + OFFICE),
                            ("title elsewhere", no_title + (("Detecting a Chaos energy storm", 0.353, 0.700),)),
                            ("caption elsewhere", no_caption + (("点击屏幕关闭窗口", 0.501, 0.700),))):
            with self.subTest(screen=name):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.UNKNOWN_SECONDS)
                self.assertEqual([], self.task.clicks)
                self.assertEqual([], self.task.keys)

    def test_once_the_lobby_has_read_neither_screen_is_dailys(self):
        self.state()["steps"][daily.POLICIES] = daily.DONE
        self.state()["policies"]["home"] = True
        self.assertFalse(daily.handle_daily_storm_card(self.task.show(STORM)))
        self.assertFalse(daily.handle_daily_relief_choice(self.task.show(RELIEF)))
        self.assertEqual([], self.task.clicks)

    def test_the_choice_gets_only_its_back_arrow_and_one_line_and_the_late_claims_start(self):
        self.state()["sim"]["today"]["entries"].append({"stage": "Combatant Promotion Materials - Striker"})
        self.to_card()
        self.passes(())
        self.passes(RELIEF, count=daily.SETTLE)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.STORM_CLOSE)
        self.passes(RELIEF)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
        self.passes(OVERVIEW_AFTER)
        self.passes(LOBBY_POLICIES)
        self.passes(MENU)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.STORM_CLOSE, daily.RELIEF_BACK, daily.ARK_BACK, daily.MENU, daily.ACTIVITY)
        self.assertEqual(daily.LATE, self.state()["entered"])
        self.assertEqual(1, self.task.logged.count(self.LINE))
        self.assertEqual(f"policies approved: 0; {self.LINE}", daily.policies_summary(self.state()))
        self.assertEqual([], self.state()["skips"])
        self.assertEqual(([], 0), (self.task.keys, self.task.disabled))

    def test_a_run_with_nothing_else_to_do_finishes_naming_the_objective(self):
        self.to_card()
        self.passes(RELIEF, count=daily.SETTLE + 1)
        self.passes(OVERVIEW_AFTER)
        self.state()["steps"][daily.EXPLORATION] = daily.DONE
        self.passes(LOBBY_POLICIES)
        self.assertStopped("Daily finished: mail claimed; ")
        self.assertIn(self.LINE, self.task.notifications[0])

    def test_a_choice_that_comes_back_gets_one_more_back_arrow_and_never_an_objective(self):
        self.to_card()
        for _ in range(2):
            self.passes(RELIEF, count=daily.SETTLE + 1)
            self.passes(OVERVIEW_AFTER)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.POLICIES])
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.STORM_CLOSE, daily.RELIEF_BACK, daily.ARK_BACK, daily.RELIEF_BACK, daily.ARK_BACK)
        self.assertEqual([self.LINE], self.state()["policies"]["notes"])
        self.assertEqual(0, self.task.disabled)
        self.passes(RELIEF, count=daily.UNKNOWN_SECONDS)
        self.assertEqual((7, 0), (len(self.task.clicks), self.task.disabled))
        self.passes(RELIEF)
        self.assertEqual(7, len(self.task.clicks))
        self.assertStopped(f"{daily.RELIEF_BACK} was pressed 2 times")

    def test_a_choice_slow_to_leave_is_waited_out_after_its_two_presses(self):
        self.to_card()
        self.passes(RELIEF, count=daily.UNKNOWN_SECONDS - 1)
        self.passes(OVERVIEW_AFTER)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.STORM_CLOSE, daily.RELIEF_BACK, daily.RELIEF_BACK, daily.ARK_BACK)
        self.assertEqual(0, self.task.disabled)

    def test_the_operations_screen_without_its_begin_line_is_no_choice(self):
        """As it may show once an objective is chosen, which no capture shows."""
        self.entered()
        for missing in ("Begin Calamity Relief Operations", "Calamity Relief Operations"):
            with self.subTest(missing=missing):
                texts = tuple(box for box in RELIEF if box[0] != missing)
                self.assertFalse(daily.handle_daily_relief_choice(self.task.show(texts)))
        self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])

    def test_an_approval_made_before_the_choice_stays_named(self):
        self.entered()
        self.state()["policies"]["approved"].append(("Crisis Management Countermeasure", "10 Policy Points"))
        self.passes(RELIEF, count=daily.SETTLE + 1)
        self.assertEqual(f"policies approved: 1 (Crisis Management Countermeasure for 10 Policy Points); {self.LINE}", daily.policies_summary(self.state()))


class TestAnyGrade(Policies):
    """Documents of every grade, and the one Crystal line on a document that is a reward rather than a price."""

    def setUp(self):
        super().setUp()
        self.entered()

    def with_line(self, texts, line, x=0.623, y=0.38):
        """Put another line where the A-Grade document reads its Crystal reward."""
        return tuple(box for box in texts if box != CRYSTAL_REWARD) + ((line, x, y),)

    def assertLeftPending(self):
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.DOCUMENT_BACK)
        self.assertIn("which Daily never approves", daily.policies_summary(self.state()))

    def test_a_b_c_and_special_grade_documents_are_each_known(self):
        for label, texts in (("A", DOC_A_GRADE), ("B", DOC_B_GRADE), ("C", DOC_TODAY), ("Special", DOC_SPECIAL_GRADE)):
            with self.subTest(label):
                self.assertTrue(daily.on_document(self.task.show(texts)))
        for grade in ("Grade", "-Grade", "pgrade", "Upgrade", "Current Grade", "AB-Grade", "Special", "Special Grades", "Special Upgrade",
                      "Very Special Grade"):
            with self.subTest(grade):
                texts = tuple((grade, x, y) if name == "A-Grade" else (name, x, y) for name, x, y in DOC_A_GRADE)
                self.assertFalse(daily.on_document(self.task.show(texts)))

    def test_tonights_documents_read_whole_and_the_rule_picks_right_on_both(self):
        option = daily.Option
        self.assertEqual({"left": option(10, 0, 0, 0), "right": option(20, 0, 0, 7)}, self.options(DOC_A_GRADE))
        self.assertEqual({"left": option(10, 0, 1, 4), "right": option(10, 0, 0, 0)}, self.options(DOC_B_GRADE))
        for texts in (DOC_A_GRADE, DOC_B_GRADE):
            options = self.options(texts)
            self.assertEqual("right", daily.policy_choice(options["left"], options["right"]))

    def test_an_a_grade_document_whose_option_obtains_crystals_is_stamped_as_the_rule_picks(self):
        for label, line in (("x", "Obtain Crystals x10"), ("times sign", "Obtain Crystals ×10")):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(self.with_line(DOC_A_GRADE, line), count=daily.DOCUMENT_SETTLE + 1)
                self.assertEqual([STAMP], self.task.swipes)
                self.assertEqual([], self.task.clicks)
                self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])

    def test_a_b_grade_document_is_stamped_as_the_rule_picks(self):
        self.passes(DOC_B_GRADE, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([STAMP], self.task.swipes)

    def test_a_special_grade_document_reads_whole_and_is_stamped_as_the_rule_picks(self):
        self.assertEqual({"left": daily.Option(10, 0, 1, 6), "right": daily.Option(20, 0, 0, 9)}, self.options(DOC_SPECIAL_GRADE))
        self.passes(DOC_SPECIAL_GRADE, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([STAMP], self.task.swipes)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(daily.PENDING, self.state()["steps"][daily.POLICIES])

    def test_a_special_grade_document_with_a_crystal_cost_is_left_pending(self):
        self.passes(DOC_SPECIAL_GRADE + (("Consume Crystals x5", 0.86, 0.60),), count=daily.DOCUMENT_SETTLE + 1)
        self.assertLeftPending()

    def test_negative_control_the_special_grade_header_without_the_stamp_caption_is_an_unknown_screen_that_ends_the_chore(self):
        no_caption = tuple(box for box in DOC_SPECIAL_GRADE if not box[0].startswith("Drag the stamp"))
        self.assertFalse(daily.on_document(self.task.show(no_caption)))
        self.passes(no_caption, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.swipes)
        self.assertEqual([], self.task.clicks)
        self.assertIn(f"skipping the policy approvals: Daily has not known this screen for {daily.UNKNOWN_SECONDS}s", self.task.logged)
        self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.POLICIES])

    def test_any_other_crystal_line_on_a_document_still_leaves_it_pending(self):
        for line in ("10 Crystals", "Crystals x10", "Use Crystals", "Obtain Crystals", "Obtain Crystals x", "Obtain Crystal x10",
                     "Obtain Crystals x10 Purchase", "Spend Crystals x10"):
            with self.subTest(line):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(self.with_line(DOC_A_GRADE, line), count=daily.DOCUMENT_SETTLE + 1)
                self.assertLeftPending()

    def test_the_crystal_reward_outside_both_options_still_leaves_the_document_pending(self):
        for where in ((0.30, 0.40), (0.583, 0.10), (0.735, 0.80)):
            with self.subTest(where=where):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(DOC_A_GRADE + (("Obtain Crystals x10", *where),), count=daily.DOCUMENT_SETTLE + 1)
                self.assertLeftPending()

    def test_a_cost_beside_the_crystal_reward_still_leaves_the_document_pending(self):
        self.passes(DOC_A_GRADE + (("Consume Crystals x5", 0.86, 0.55),), count=daily.DOCUMENT_SETTLE + 1)
        self.assertLeftPending()

    def test_a_grade_without_the_stamp_caption_is_no_document_and_stops_with_no_drag(self):
        no_caption = tuple(box for box in DOC_A_GRADE if not box[0].startswith("Drag the stamp"))
        self.assertFalse(daily.on_document(self.task.show(no_caption)))
        self.passes(no_caption, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.swipes)
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Daily does not know this screen and pressed nothing")

    def test_a_grade_away_from_its_place_is_no_document(self):
        moved = tuple(("A-Grade", 0.118, 0.563) if name == "A-Grade" else (name, x, y) for name, x, y in DOC_A_GRADE)
        self.assertFalse(daily.on_document(self.task.show(moved)))
        self.passes(moved, count=daily.DOCUMENT_SETTLE + 1)
        self.assertEqual([], self.task.swipes)

    def test_off_a_document_the_crystal_reward_is_still_refused(self):
        self.assertTrue(daily.refused("Obtain Crystals x10"))
        self.assertTrue(daily.refused("Obtain Crystals ×10"))
        no_grade = tuple(box for box in DOC_A_GRADE if box[0] != "A-Grade")
        self.assertFalse(daily.handle_daily_policy_document(self.task.show(no_grade)))
        self.assertEqual("the screen reads 'Obtain Crystals x10'", daily.hard_stop_sign(self.task))
        self.passes(no_grade, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.swipes)
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Daily does not know this screen and pressed nothing")
        self.task = Task()
        self.assertTrue(daily.press(self.task, daily.ARK_ENTRY, FakeBox("Obtain Crystals x10", 0.883, 0.522)))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("would have pressed 'Obtain Crystals x10'")


class TestGreeting(Policies):
    """Nono's greeting on the day's first Ark City visit, which Esc does not close."""

    def setUp(self):
        super().setUp()
        self.entered()

    def test_each_read_of_the_greeting_is_known_and_her_name_alone_is_not(self):
        for label, texts in (("typing", GREETING_TYPING), ("first", GREETING_FIRST), ("misread", GREETING_MISREAD), ("second", GREETING_SECOND)):
            with self.subTest(label):
                self.assertTrue(daily.on_greeting(self.task.show(texts)))
        for label, texts in (("name only", (("Nono", 0.122, 0.755), ("9", 0.417, 0.873), ("Space", 0.936, 0.912))),
                             ("line only", (("Captain! Welcome back!", 0.2, 0.835),)), ("office", OFFICE), ("overview", OVERVIEW)):
            with self.subTest(label):
                self.assertFalse(daily.on_greeting(self.task.show(texts)))

    def test_her_two_lines_get_a_tap_each_and_then_the_overview_opens_the_office(self):
        self.passes(GREETING_FIRST)
        self.passes(GREETING_SECOND, count=daily.NAV_WAIT)
        self.passes(OVERVIEW)
        self.assertPressed(daily.GREETING_NEXT, daily.GREETING_NEXT, daily.OFFICE_ENTRY)
        self.assertEqual([], self.task.keys)
        self.assertEqual(0, self.task.disabled)

    def test_from_the_lobby_the_greeting_is_passed_on_the_way_to_the_office(self):
        self.state()["entered"] = None
        self.passes(LOBBY_POLICIES)
        self.passes(GREETING_TYPING)
        self.passes(GREETING_MISREAD, count=daily.NAV_WAIT)
        self.passes(GREETING_SECOND, count=daily.NAV_WAIT)
        self.passes(OVERVIEW)
        self.assertPressed(daily.ARK_ENTRY, daily.GREETING_NEXT, daily.GREETING_NEXT, daily.GREETING_NEXT, daily.OFFICE_ENTRY)
        self.assertEqual([], self.task.keys)

    def test_a_greeting_still_showing_after_three_taps_meets_the_unknown_screen_stop_without_esc(self):
        taps = daily.TAP_LIMITS[daily.GREETING_NEXT]
        self.assertEqual(3, taps)
        self.passes(GREETING_FIRST, count=(taps - 1) * daily.NAV_WAIT + 1 + daily.UNKNOWN_SECONDS)
        self.assertPressed(*[daily.GREETING_NEXT] * taps)
        self.assertEqual(0, self.task.disabled)
        self.passes(GREETING_FIRST)
        self.assertPressed(*[daily.GREETING_NEXT] * taps)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Daily does not know this screen and pressed nothing for 30s")
        self.assertIn("not skipping: Nono's greeting still shows, where Esc does nothing", self.task.logged)

    def test_the_other_greeting_gets_its_taps_too(self):
        for texts in GREETING_OTHER:
            self.passes(texts, count=daily.NAV_WAIT)
        self.assertPressed(*[daily.GREETING_NEXT] * len(GREETING_OTHER))
        self.assertEqual([], self.task.keys)

    def test_a_story_scene_where_nono_speaks_gets_no_tap_and_no_esc(self):
        for label, texts in (("tutorial", STORY_SCENE), ("greeting under the story bar", GREETING_FIRST + (("Ctrl", 0.894, 0.079),))):
            with self.subTest(label):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.UNKNOWN_SECONDS + 1)
                self.assertEqual([], self.task.clicks)
                self.assertEqual([], self.task.keys)
                self.assertStopped("Daily does not know this screen and pressed nothing for 30s")

    def test_a_word_no_press_may_touch_beside_her_line_gets_no_tap(self):
        self.passes(GREETING_FIRST + (("Nono's Shop", 0.781, 0.923),), count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Daily does not know this screen and pressed nothing for 30s")

    def test_a_dialog_over_her_line_gets_no_tap_and_meets_the_unknown_screen_stop(self):
        self.assertTrue(daily.on_greeting(self.task.show(STORY_SKIP_PROMPT)))
        self.passes(STORY_SKIP_PROMPT, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Daily does not know this screen and pressed nothing for 30s")

    def test_off_the_chore_the_greeting_gets_no_tap(self):
        self.state()["steps"][daily.POLICIES] = daily.DONE
        self.state()["policies"]["home"] = True
        self.assertFalse(daily.handle_daily_greeting(self.task.show(GREETING_FIRST)))
        self.assertIsNone(daily.hard_stop_sign(self.task))
        self.assertEqual([], self.task.clicks)


class TestChainCard(Policies):
    """The card a policy chain shows once its last approval completes it, with `确认` its only button."""

    def setUp(self):
        super().setUp()
        self.entered()
        self.state()["policies"]["approved"] = [("Prediction-based Precision Evasion", "10 Policy Points and indices up 3")] * 2

    def test_the_card_gets_one_confirm_once_it_has_read_and_the_chore_goes_on_from_the_overview(self):
        self.passes(CHAIN_CARD)
        self.assertEqual([], self.task.clicks)
        self.passes(CHAIN_CARD, count=daily.SETTLE)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        self.tick(daily.NAV_WAIT)
        self.passes(AFTER_CHAIN_CARD)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM, daily.OFFICE_ENTRY)
        self.assertEqual([], self.task.keys)
        self.assertEqual(0, self.task.disabled)
        self.assertNothingForbidden()
        self.assertEqual(2, len(self.state()["policies"]["approved"]))

    def test_the_approval_the_card_shows_instead_of_its_result_is_counted_once(self):
        stamp = {"policy": "Stabilization Field Control", "option": "1 Research Note and indices up 2", "at": daily.time.monotonic()}
        self.state()["policies"]["stamp"] = stamp
        self.passes(CHAIN_CARD, count=daily.SETTLE + 3)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        approved = self.state()["policies"]["approved"]
        self.assertEqual(3, len(approved))
        self.assertEqual(("Stabilization Field Control", "1 Research Note and indices up 2"), approved[-1])
        self.assertIsNone(self.state()["policies"]["stamp"])

    def test_a_marquee_read_missing_completed_presses_nothing_and_the_next_whole_read_still_does(self):
        """Live, 11 of 31 card reads caught only part of the `Completed` line, between whole ones."""
        for texts in (CHAIN_CARD, CHAIN_CARD_MARQUEE, CHAIN_CARD_MARQUEE):
            self.passes(texts)
        self.assertEqual([], self.task.clicks)
        self.passes(CHAIN_CARD)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        self.passes(CHAIN_CARD_MARQUEE, count=2)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        self.assertEqual(0, self.task.disabled)

    def test_reads_no_live_card_has_shown_are_pinned_as_they_are(self):
        """No capture shows these; the tests pin what Daily does on them today. `Completed` is matched as part of a
        line, so a `Not Completed` read or a second button still gets the one 确认. A partial card over Ark City's
        overview gets the overview's press, and a partial card without its 确认 gets the unknown screen's skip."""
        for name, texts in (("Not Completed", tuple(("Not Completed", x, y) if text == "gation Optimization Completed Na" else (text, x, y)
                                                     for text, x, y in CHAIN_CARD)),
                            ("a second button", CHAIN_CARD + (("取消", 0.750, 0.918),))):
            with self.subTest(name):
                self.task = Task()
                self.before_policies()
                self.entered()
                self.passes(texts, count=daily.SETTLE + 1)
                self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        partial = tuple(row for row in CHAIN_CARD if row[0] != "gation Optimization Completed Na")
        with self.subTest("over the overview"):
            self.task = Task()
            self.before_policies()
            self.entered()
            self.passes(partial + AFTER_CHAIN_CARD)
            self.assertPressed(daily.OFFICE_ENTRY)
        with self.subTest("without its 确认"):
            self.task = Task()
            self.before_policies()
            self.entered()
            self.passes(tuple(row for row in partial if row[0] != "确认"), count=daily.UNKNOWN_SECONDS + 5)
            self.assertEqual([], self.task.clicks)
            self.assertEqual(["esc"], self.task.keys)
            self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.POLICIES])

    def test_a_card_that_stays_gets_no_second_confirm_and_stops_daily(self):
        self.passes(CHAIN_CARD, count=daily.SETTLE + 2 * daily.NAV_WAIT + 2)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM)
        self.assertStopped(f"{daily.CHAIN_CARD_CONFIRM} was pressed 1 times")

    def test_each_card_of_a_run_gets_its_own_confirm(self):
        for _ in range(2):
            self.passes(CHAIN_CARD, count=daily.SETTLE + 1)
            self.tick(daily.NAV_WAIT)
            self.passes(AFTER_CHAIN_CARD)
            self.tick(daily.NAV_WAIT)
        self.assertPressed(daily.CHAIN_CARD_CONFIRM, daily.OFFICE_ENTRY, daily.CHAIN_CARD_CONFIRM, daily.OFFICE_ENTRY)
        self.assertEqual(0, self.task.disabled)

    def test_a_card_missing_a_phrase_or_its_button_in_place_gets_no_press(self):
        done, reward = "gation Optimization Completed Na", "Achievement Reward"
        for name, texts in (
                ("no Completed", tuple(row for row in CHAIN_CARD if row[0] != done)),
                ("no Achievement Reward", tuple(row for row in CHAIN_CARD if row[0] != reward)),
                ("Completed off its place", tuple((text, 0.3, 0.6) if text == done else (text, x, y) for text, x, y in CHAIN_CARD)),
                ("Achievement Reward off its place", tuple((text, 0.3, 0.2) if text == reward else (text, x, y) for text, x, y in CHAIN_CARD)),
                ("no 确认", tuple(row for row in CHAIN_CARD if row[0] != "确认")),
                ("确认 off its place", tuple(("确认", 0.5, 0.918) if text == "确认" else (text, x, y) for text, x, y in CHAIN_CARD)),
                ("another button", tuple(("Go Now", x, y) if text == "确认" else (text, x, y) for text, x, y in CHAIN_CARD))):
            with self.subTest(name):
                self.assertFalse(daily.handle_daily_chain_card(self.task.show(texts)))
                self.passes(texts, count=daily.SETTLE + 1)
                self.assertEqual([], self.task.clicks)

    def test_outside_the_policy_chore_the_card_is_not_dailys(self):
        for name, setup in (("before the chore", lambda: self.state()["steps"].__setitem__(daily.STEPS[0].name, daily.PENDING)),
                            ("the Lobby read since", lambda: (self.state()["steps"].__setitem__(daily.POLICIES, daily.DONE),
                                                              self.state()["policies"].__setitem__("home", True)))):
            with self.subTest(name):
                self.task = Task()
                self.before_policies()
                setup()
                self.passes(CHAIN_CARD, count=daily.SETTLE + 1)
                self.assertEqual([], self.task.clicks)


class TestChainCardWay(Policies):
    """The card in the run's own flow: the approval it shows for is counted on the finish line."""

    def finish(self):
        self.passes(OFFICE_EMPTY, count=daily.SETTLE + 1)
        self.passes(OVERVIEW)
        steps = self.state()["steps"]
        steps[daily.LATE] = steps[daily.EXPLORATION] = daily.DONE
        self.passes(LOBBY_POLICIES)

    def test_two_approvals_the_second_completing_a_chain_are_both_named(self):
        """A live capture: the first approval's result, then the second's chain card in place of its result."""
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(OFFICE, count=daily.SETTLE + 1)
        self.passes(DOC_DISKS, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(RESULT_DISKS)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(CHAIN_CARD, count=daily.SETTLE + 2)
        self.passes(AFTER_CHAIN_CARD)
        self.finish()
        self.assertEqual([STAMP, STAMP], self.task.swipes)
        self.assertPressed(daily.ARK_ENTRY, daily.OFFICE_ENTRY, daily.POLICY_CARD, daily.POLICY_RESULT_CLOSE, daily.CHAIN_CARD_CONFIRM,
                           daily.OFFICE_ENTRY, daily.OFFICE_BACK, daily.ARK_BACK)
        self.assertStopped("; policies approved: 2 (Crisis Management Countermeasure for 10 Policy Points, "
                           "Stabilization Field Control for 1 Research Note and indices up 2).")

    def test_a_single_approval_completing_a_chain_is_named_and_the_office_not_called_empty(self):
        self.passes(LOBBY_POLICIES)
        self.passes(OVERVIEW)
        self.passes(OFFICE, count=daily.SETTLE + 1)
        self.passes(DOC_NOTES, count=daily.DOCUMENT_SETTLE + 1)
        self.passes(CHAIN_CARD, count=daily.SETTLE + 2)
        self.passes(AFTER_CHAIN_CARD)
        self.finish()
        self.assertStopped("; policies approved: 1 (Stabilization Field Control for 1 Research Note and indices up 2).")
        self.assertNotIn("no policy waiting", self.task.notifications[0])


if __name__ == "__main__":
    unittest.main()
