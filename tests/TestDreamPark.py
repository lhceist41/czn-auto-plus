"""Check Daily's visit to Nightmare Dream Park: what it reads off the park's screens and what it presses.

The screens are the boxes OCR read off the Global client's park, as the bot sees them once the catalog has mapped them,
and the colour tests run on crops of the same captures. What the visit must never do: press a row whose price does not
read as a plain park number, go on after a price reading as Crystals or money, press a ride again once two presses
left its level where it was, press the grey Rank Up left on the next card, press Rules of Good Order's 确认, or stop
Daily when the event is gone.
"""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, dream_park, remote, story  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402
from tests.TestDailyMode import EVENT_LIST, EVENT_LIST_WITHOUT_PARK, ITEMS, LOBBY, MENU, NEAR, POINTS, Daily, Task, placed, run_pass  # noqa: E402

# Dream Park's event page, opened from the Event list.
PAGE = (
    ('△', 0.041, 0.046), ('Event', 0.109, 0.047), ('-', 0.977, 0.021), ('↓ Recommended Events', 0.091, 0.137), ('N', 0.214, 0.111),
    ('Nightmare Dream Park', 0.814, 0.167), ('Event Description', 0.821, 0.230), ('31d 2h', 0.938, 0.231),
    ('n to a New Journey', 0.099, 0.270), ('To celebrate the Nightmare Carnival, a theme park has opened', 0.756, 0.284),
    ("Captain, let's build a'land of dreams together!", 0.822, 0.353), ('aboard the Ss Nightmare.', 0.886, 0.318),
    ('kie Captain Mission', 0.101, 0.394), ("VAportion ofth Dream Park' revenue il be used to sgpthort", 0.728, 0.387),
    ('underprivileged children.', 0.889, 0.422), ('le Path of a Captain', 0.101, 0.516), ('N', 0.202, 0.577), ('φ', 0.021, 0.615),
    ('Nightmare Dream Park', 0.111, 0.643), ('A', 0.856, 0.634), ('1st Anniversary Limited Reward', 0.806, 0.722),
    ('lise Upon the Snow', 0.099, 0.770), ('New Event! [Rules of Good Order]', 0.803, 0.803), ('ed Against the Cycle', 0.102, 0.893),
    ('Achievements', 0.551, 0.900), ('Enter Amusement Park', 0.775, 0.901), ('XN', 0.151, 0.949),
)
# The park view on entry, Rank 5, with no panel open.
PARK_VIEW = (
    ('5', 0.097, 0.047), ('The Amusement Park All the Buzz Is About', 0.316, 0.048), ('84.38K', 0.956, 0.047),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('Order', 0.190, 0.168), ('0/54', 0.170, 0.205), ('Manage', 0.087, 0.294),
    ('Recruit', 0.084, 0.382), ('Operate', 0.088, 0.473), ('★', 0.699, 0.639), ('肉', 0.701, 0.746),
)
# Facilities at Rank 5, opened at the top of the list: Thrill 61, Comfort 34, Happiness 29 of 36. Top Spin's button is cut off.
FACILITIES = (
    ('5', 0.097, 0.046), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('99.21K', 0.956, 0.046),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('61/36', 0.705, 0.106), ('34/36', 0.794, 0.105), ('29/36', 0.929, 0.106),
    ('0/54', 0.170, 0.204), ('Order', 0.189, 0.167), ('i', 0.033, 0.295), ('Manage', 0.087, 0.293), ('Facilities', 0.803, 0.274),
    ('Recruit', 0.085, 0.382), ('o Merry-Go-Round', 0.782, 0.350), ('Lv.34/50', 0.934, 0.349), ('😎', 0.741, 0.402),
    ('Comfort +34', 0.789, 0.402), ('+41/6s', 0.882, 0.400), ('六', 0.033, 0.479), ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456),
    ('4.65K', 0.947, 0.454), ('o Tagada', 0.752, 0.530), ('Lv.29/50', 0.933, 0.527), ('Happiness +29', 0.795, 0.580),
    ('+23/4s', 0.885, 0.579), ('强化', 0.772, 0.634), ('6.37K', 0.946, 0.632), ('o Roller Coaster', 0.772, 0.706), ('Lv.25/50', 0.933, 0.706),
    ('Thrill +25', 0.779, 0.756), ('+40/5s', 0.882, 0.757), ('强化', 0.773, 0.812), ('3.07K', 0.946, 0.810), ('o Top Spin', 0.755, 0.885),
    ('Lv.18/50', 0.934, 0.883), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# The same list after nine upgrades: Comfort and Happiness at 36 of 36.
FACILITIES_DONE = (
    ('5', 0.097, 0.047), ('The Amusement Park All the Buzz Is About', 0.315, 0.046), ('10.82K', 0.957, 0.046),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('61/36', 0.707, 0.105), ('36/36', 0.803, 0.105), ('36 /36', 0.928, 0.106),
    ('0/54', 0.171, 0.204), ('Order', 0.189, 0.167), ('6', 0.032, 0.294), ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274),
    ('Recruit', 0.085, 0.382), ('o Merry-Go-Round', 0.782, 0.350), ('Lv.36/50', 0.934, 0.349), ('😎', 0.741, 0.402),
    ('Comfort +36', 0.789, 0.402), ('+43/6s', 0.893, 0.400), ('六', 0.033, 0.479), ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456),
    ('6.69K', 0.946, 0.454), ('o Tagada', 0.752, 0.530), ('Lv.36/50', 0.934, 0.529), ('😊', 0.740, 0.579), ('Happiness +36', 0.796, 0.580),
    ('+29/4s', 0.885, 0.579), ('强化', 0.772, 0.634), ('22.81K', 0.942, 0.632), ('o Roller Coaster', 0.772, 0.706),
    ('Lv.25/50', 0.933, 0.706), ('Thrill +25', 0.779, 0.756), ('+40/5s', 0.883, 0.757), ('强化', 0.773, 0.812), ('3.07K', 0.946, 0.810),
    ('o Top Spin', 0.755, 0.885), ('Lv.18/50', 0.934, 0.883), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# Rank 6, after two more upgrades: Comfort 38 and Happiness 36 of 43, profit 5.67K.
FACILITIES_RANK7 = (
    ('6', 0.098, 0.046), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('5.67K', 0.959, 0.046),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('61/43', 0.700, 0.106), ('38/43', 0.796, 0.105), ('36/43', 0.929, 0.106),
    ('0/54', 0.171, 0.204), ('Order', 0.189, 0.167), ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274), ('Recruit', 0.084, 0.382),
    ('o Merry-Go-Round', 0.782, 0.350), ('Lv.38/50', 0.934, 0.349), ('😎', 0.741, 0.402), ('Comfort +38', 0.787, 0.402),
    ('+46/6s', 0.893, 0.400), ('-', 0.047, 0.444), ('六', 0.033, 0.479), ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456),
    ('9.63K', 0.947, 0.454), ('o Tagada', 0.752, 0.530), ('Lv.36/50', 0.934, 0.529), ('Happiness +36', 0.796, 0.580),
    ('+29/4s', 0.885, 0.579), ('强化', 0.772, 0.634), ('22.81K', 0.942, 0.632), ('o Roller Coaster', 0.772, 0.706),
    ('Lv.25/50', 0.933, 0.706), ('Thrill +25', 0.779, 0.756), ('+40/5s', 0.883, 0.757), ('强化', 0.773, 0.812), ('3.07K', 0.946, 0.810),
    ('o Top Spin', 0.755, 0.885), ('Lv.18/50', 0.934, 0.883), ('Press and hold the button to upgrade quickly.', 0.803, 0.931),
)
# The list after one long drag flung it seven rows down: only locked rides.
FACILITIES_FLUNG = (
    ('5', 0.097, 0.046), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('87.92K', 0.955, 0.046),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.211, 0.122), ('61/3634/3629/36', 0.808, 0.106), ('0/54', 0.172, 0.204),
    ('Order', 0.190, 0.168), ('Manage', 0.087, 0.293), ('Facilities', 0.803, 0.274), ('Recruit', 0.084, 0.382),
    ('o Haunted House', 0.777, 0.347), ('Thrill +0', 0.776, 0.398), ('+0/5s', 0.890, 0.399), ('六', 0.033, 0.479), ('Operate', 0.086, 0.471),
    ('Reach Amusement Park Rank 12', 0.852, 0.452), ('o Observatory', 0.767, 0.525), ('Happiness +0', 0.791, 0.575),
    ('+0/6s', 0.880, 0.576), ('Reach Amusement Park Rank 15', 0.852, 0.631), ('o Swing Boat', 0.764, 0.702), ('Thrill +0', 0.776, 0.754),
    ('+0/5s', 0.879, 0.754), ('Reach Amusement Park Rank 17', 0.850, 0.807), ('o Bumper Cars', 0.769, 0.881),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.931),
)
# The Manage panel at Rank 5 with every emotion at its target.
MANAGE = (
    ('5', 0.097, 0.047), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('11.97K', 0.957, 0.046),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('Order', 0.190, 0.168), ('Manage', 0.803, 0.139), ('0/54', 0.171, 0.203),
    ('6', 0.032, 0.294), ('Manage', 0.085, 0.294), ('The Amusement Park All the Buzz Is About Rank 5', 0.804, 0.313),
    ('Recruit', 0.084, 0.383), ('o Profit Status', 0.691, 0.398), ('91/s', 0.936, 0.397), ('六', 0.033, 0.481), ('Operate', 0.088, 0.472),
    ('o Total Profit', 0.687, 0.453), ('242.55K', 0.926, 0.452), ('o Max Simultaneous Visitors', 0.741, 0.508), ('3', 0.953, 0.509),
    ('oMax Idle Time', 0.696, 0.563), ('7h 30m', 0.929, 0.562), ('o Visitor Emotions', 0.705, 0.633), ('Thrill', 0.705, 0.674),
    ('61/36', 0.936, 0.675), ('Comfort', 0.716, 0.744), ('36 /36', 0.935, 0.744), ('Happiness', 0.722, 0.811), ('36 /36', 0.935, 0.809),
    ('Amusement Park Rank', 0.804, 0.906),
)
# The Manage panel just after the rank up to Rank 6: targets 43.
MANAGE_RANK6 = (
    ('6', 0.097, 0.047), ('The Amusement Park All the Buzz Is About', 0.316, 0.047), ('17.44K', 0.957, 0.045),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('Order', 0.190, 0.168), ('Manage', 0.803, 0.139), ('0/54', 0.171, 0.204),
    ('0', 0.033, 0.294), ('Manage', 0.085, 0.293), ('The Amusement Park All the Buzz Is About Rank 6', 0.805, 0.313),
    ('Recruit', 0.084, 0.383), ('o Profit Status', 0.691, 0.398), ('91/s', 0.936, 0.397), ('Operate', 0.087, 0.473),
    ('o Total Profit', 0.687, 0.454), ('248.01K', 0.926, 0.452), ('o Max Simultaneous Visitors', 0.741, 0.509), ('3', 0.953, 0.509),
    ('o Max Idle Time', 0.696, 0.564), ('7h 40m', 0.929, 0.563), ('o Visitor Emotions', 0.705, 0.633), ('Thril', 0.706, 0.675),
    ('61/43', 0.936, 0.676), ('Comfort', 0.716, 0.744), ('36 /43', 0.935, 0.744), ('8', 0.185, 0.826), ('Happiness', 0.722, 0.811),
    ('36/43', 0.935, 0.810), ('Amusement Park Rank', 0.804, 0.906),
)
# The Amusement Park Rank screen at Rank 5 with Rank 6 earned: Rank Up on the Rank 6 card.
RANK_READY = (
    ('5', 0.096, 0.045), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('12.56K', 0.957, 0.046),
    ('Amusement Park Rank', 0.500, 0.136), ('ent Park All the Buzz Is About★★★★★★★★', 0.201, 0.256), ('★', 0.840, 0.248),
    ('The S', 0.963, 0.257), ('RANK5', 0.175, 0.348), ('RANK6', 0.427, 0.349), ('RANK7', 0.675, 0.345), ('RANK8', 0.950, 0.348),
    ('oObjective', 0.178, 0.408), ('oObjective', 0.430, 0.408), ('oObjective', 0.682, 0.408), ('oObjectiv', 0.949, 0.409),
    ('21/21', 0.078, 0.463), ('·Thrill', 0.180, 0.463), ('29/29', 0.328, 0.463), ('·Thrilll', 0.432, 0.463), ('36/36', 0.579, 0.463),
    ('·Thril', 0.683, 0.463), ('43/43', 0.831, 0.463), ('·Thril', 0.954, 0.463), ('21/21', 0.078, 0.514), ('· Comfort', 0.191, 0.513),
    ('29/29', 0.328, 0.513), ('Comfort', 0.446, 0.511), ('36/36', 0.579, 0.511), ('·Comfort', 0.693, 0.513), ('36/43', 0.831, 0.513),
    ('·@cComf', 0.955, 0.512), ('21/21', 0.078, 0.564), ('· Happiness', 0.198, 0.564), ('29/29', 0.328, 0.563), ('•', 0.415, 0.565),
    ('Happiness', 0.463, 0.562), ('36/36', 0.580, 0.564), ('· Happiness', 0.701, 0.564), ('36/43', 0.831, 0.564), ('• Happ', 0.956, 0.565),
    ('o Rank Up Benefits', 0.205, 0.624), ('o Rank Up Benefits', 0.457, 0.624), ('o Rank Up Benefits', 0.708, 0.624),
    ('o Rank Up', 0.949, 0.625), ('as] can be', 0.051, 0.707), ('10 min', 0.037, 0.678), ('· Max Offline Time + 10 min', 0.228, 0.679),
    ('rs', 0.024, 0.739), ('·[Drop Tower] unlocked', 0.222, 0.707), ('· Max Offline Time + 10 min', 0.479, 0.678),
    ('· Max Offline Time + 10 min', 0.731, 0.679), ('·[Another Happy Day] Skill', 0.732, 0.738),
    ('·[Social Etiquette] Skill unlocked', 0.751, 0.707), ('· Max mané', 0.955, 0.708), ('· Max Offir', 0.956, 0.679),
    ('unlocked', 0.679, 0.768), ('·[Special G', 0.957, 0.737), ('can be assi', 0.954, 0.797), ('·[Sereniel]', 0.956, 0.767),
    ('Complete', 0.051, 0.901), ('Achievement Complete', 0.252, 0.900), ('Rank Up', 0.502, 0.900), ('New', 0.971, 0.861),
)
# The Rank 6 result.
RANK_RESULT = (
    ('ark All the Buzz ls About', 0.399, 0.048), ('14.04K', 0.957, 0.046), ('★★★', 0.049, 0.255), ('ててて', 0.097, 0.256),
    ("The SS Nightmare's Most Popular", 0.818, 0.258), ('Spo1', 0.966, 0.262), ('RANK', 0.170, 0.346), ('6', 0.199, 0.351),
    ('ANK8', 0.707, 0.346), ('The Amusement Park All the Buzz Is About', 0.502, 0.411), ('★★★★★', 0.516, 0.444),
    ('Rank 6 Achieved', 0.500, 0.521), ('• Max Offline Time + 10 min', 0.502, 0.660), ('New Story Available', 0.773, 0.860),
    ('Complete', 0.051, 0.901), ('Achievement Complete', 0.252, 0.901), ('点击屏幕关闭窗口', 0.500, 0.938),
)
# The Rank screen after the rank up: Rank Up still drawn, on the next card, grey.
RANK_AFTER = (
    ('6', 0.097, 0.045), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('15.16K', 0.957, 0.046),
    ('Amusement Park Rank', 0.501, 0.137), ('★★★★★★★', 0.078, 0.256), ("'The SS Nightmare's Most Popular Spot", 0.836, 0.257),
    ('RANK6', 0.174, 0.347), ('RANK7', 0.426, 0.344), ('RANK8', 0.699, 0.348), ('RANK 9', 0.949, 0.347), ('oObjective', 0.179, 0.407),
    ('oObjective', 0.430, 0.407), ('。Objective', 0.702, 0.408), ('。Objectiv', 0.950, 0.410), ('29/29', 0.077, 0.463),
    ('·Thril', 0.180, 0.462), ('36/36', 0.328, 0.463), ('·Thril', 0.431, 0.463), ('43 /43', 0.580, 0.464), ('·Thril', 0.703, 0.463),
    ('50/50', 0.852, 0.464), ('·Thril', 0.955, 0.464), ('29/29', 0.076, 0.511), ('·Comfort', 0.191, 0.513), ('36/36', 0.328, 0.513),
    ('Comfort', 0.446, 0.513), ('36/43', 0.580, 0.514), ('· Comfort', 0.714, 0.513), ('36/50', 0.851, 0.511), ('·@comf', 0.956, 0.513),
    ('29/29', 0.077, 0.564), ('· Happiness', 0.198, 0.564), ('36/36', 0.328, 0.564), ('•', 0.416, 0.564), ('Happiness', 0.463, 0.563),
    ('36/43', 0.580, 0.564), ('· Happiness', 0.721, 0.564), ('36/50', 0.852, 0.562), ('• Happ', 0.956, 0.564),
    ('o Rank Up Benefits', 0.205, 0.624), ('o Rank Up Benefits', 0.457, 0.624), ('o Rank Up Benefits', 0.729, 0.624),
    ('o Rank Up', 0.949, 0.624), ('10 min', 0.036, 0.677), (';ked', 0.030, 0.707), ('• Max Offline Time +10 min', 0.228, 0.679),
    ('• Max Offline Time + 10 min', 0.479, 0.679), ('·[Social Etiquette] Skill unlocked', 0.499, 0.706),
    ('· Max Offline Time + 10 min', 0.751, 0.679), ('• Max manager count +1', 0.744, 0.708), ('· Max Offir', 0.955, 0.678),
    ('·[Another Happy Day] Skil', 0.480, 0.736), ('unlocked', 0.427, 0.768), ('[Sereniel], [Cassius], [Maribell]', 0.769, 0.766),
    ('[Special Guest] unlocked', 0.752, 0.737), ('can be assigned as managers', 0.759, 0.798), ('New Story Available', 0.773, 0.860),
    ('Complete', 0.051, 0.901), ('Achievement Complete', 0.252, 0.900), ('Rank Up', 0.503, 0.902), ('……', 0.774, 0.899),
)
# The event's achievements, Chronicles tab, nothing ready.
CHRONICLES = (
    ('Event Special Rewards', 0.185, 0.045), ('N', 0.973, 0.030), ('5', 0.020, 0.163), ('musement Park Chr', 0.097, 0.144),
    ("Achieve [The SS Nightmare's Most Popular Spot]", 0.359, 0.130), ('1/7', 0.046, 0.179), ('0/1', 0.219, 0.202),
    ('00 110+', 0.717, 0.166), ('30', 0.601, 0.200), ('musement Park Mar', 0.097, 0.253), ('0/16', 0.051, 0.292),
    ('Achieve [The Rising Star of the Amusement Park', 0.358, 0.285), ('Event Special Rewards', 0.882, 0.265), ('0/1', 0.219, 0.355),
    ('World]', 0.226, 0.316), ('1|10++', 0.718, 0.319), ('30', 0.599, 0.354),
    ('Achieve [The Superstar of the Amusement Park', 0.355, 0.437), ('0/1', 0.220, 0.507), ('World]', 0.226, 0.469), ('0110', 0.718, 0.471),
    ('Line]', 0.219, 0.623), ('Achieve [An Amusement Park With a Never-Ending', 0.367, 0.590), ('0/1', 0.219, 0.660),
    ('0110', 0.718, 0.624), ('30', 0.600, 0.657), ('Progress', 0.828, 0.680), ('117', 0.952, 0.678), ('0/1', 0.219, 0.812),
    ('Happiness]', 0.239, 0.775), ('Achieve [An Amusement Park That Brings', 0.338, 0.744), ('31d remaining', 0.910, 0.737),
    ('0+110', 0.718, 0.777), ('30', 0.600, 0.810), ('Achieve [An Amusement Park That Shines Like a', 0.359, 0.895),
    ('Not achieved', 0.882, 0.863), ('Sunernoval', 0.241, 0.925),
)
# Chronicles scrolled to its end: the claimed Rank 4 row last, greyed, with no `Claimed` text, only `1/1`.
CHRONICLES_SCROLLED = (
    ('Event Special Rewards', 0.184, 0.045), ('N', 0.973, 0.030), ('WVUIIUJ', 0.226, 0.095), ('Amusement Park', 0.104, 0.142),
    ('0/1', 0.220, 0.130), ('30', 0.599, 0.128), ('1/7', 0.046, 0.180), ('World]', 0.226, 0.244),
    ('Achieve [The Superstar of the Amusement Park', 0.356, 0.212), ('ent', 0.045, 0.256), ('Amusementl', 0.120, 0.255),
    ('0/16', 0.050, 0.292), ('0/1', 0.220, 0.283), ('00 110+', 0.717, 0.246), ('30', 0.601, 0.280), ('Event Special Rewards', 0.883, 0.265),
    ('Achieve [An Amusement Park With a Never-Ending', 0.366, 0.365), ('0/1', 0.219, 0.436), ('Line]', 0.219, 0.396),
    ('110.', 0.717, 0.400), ('30', 0.601, 0.435), ('Achieve [An Amusement Park That Brings', 0.337, 0.519), ('0/1', 0.219, 0.588),
    ('Happiness]', 0.239, 0.550), ('++1|10', 0.717, 0.551), ('30', 0.600, 0.585),
    ('Achieve [An Amusement Park That Shines Like a', 0.359, 0.671), ('0/1', 0.219, 0.741), ('Supernova]', 0.241, 0.702),
    ('Progress', 0.828, 0.680), ('117', 0.951, 0.678), ('30', 0.601, 0.740), ('31d remaining', 0.910, 0.737),
    ('Achieve [The Amusement Park All the Buzz Is About]', 0.372, 0.824), ('1/1', 0.219, 0.894), ('Not achieved', 0.882, 0.863),
    ('30', 0.600, 0.893),
)
# The Management tab, nothing ready.
MANAGEMENT = (
    ('Event Special Rewards', 0.185, 0.045), ('N', 0.973, 0.030), ('Iusement Park Chro', 0.098, 0.142),
    ('Reach [Merry-Go-Round] Level 50', 0.314, 0.131), ('0', 0.658, 0.137), ('1/7', 0.046, 0.181), ('34/ 50', 0.228, 0.201),
    ('10', 0.598, 0.198), ('3', 0.662, 0.200), ('の', 0.019, 0.273), ('iusement Park Man:', 0.098, 0.253), ('0/16', 0.050, 0.292),
    ('Reach [Tagada] Level 50', 0.283, 0.285), ('0', 0.658, 0.291), ('Event Special Rewards', 0.882, 0.265), ('0+0110', 0.718, 0.318),
    ('29/ 50', 0.228, 0.356), ('10', 0.601, 0.352), ('3', 0.665, 0.355), ('Reach [Roller Coaster] Level 50', 0.304, 0.437),
    ('0', 0.657, 0.443), ('25/50', 0.228, 0.507), ('0110', 0.717, 0.470), ('10', 0.601, 0.506), ('2', 0.663, 0.506),
    ('Reach [Top Spin] Level 50', 0.287, 0.589), ('0', 0.659, 0.595), ('011', 0.717, 0.623), ('18/ 50', 0.228, 0.661), ('10', 0.598, 0.659),
    ('3', 0.663, 0.658), ('Progress', 0.828, 0.680), ('117', 0.952, 0.678), ('Reach [Drop Tower] Level 50', 0.297, 0.743),
    ('0', 0.657, 0.748), ('00110+', 0.718, 0.776), ('31d remaining', 0.910, 0.737), ('0/50', 0.224, 0.813), ('10', 0.599, 0.810),
    ('Reach [Special Guest] Level 50', 0.302, 0.895), ('Not achieved', 0.882, 0.863), ('C', 0.658, 0.902), ('.o1l1o.', 0.720, 0.928),
)
# 1363, the Rank screen at Rank 1 with nothing earned: Rank Up drawn grey on the Rank 2 card.
RANK_UNEARNED = (
    ('1', 0.099, 0.046), ('One Step at a Time', 0.208, 0.046), ('国', 0.878, 0.043), ('5.11K', 0.962, 0.046),
    ('Amusement Park Rank', 0.501, 0.137), ("'One Step ata Time★★★★★★★★", 0.207, 0.256),
    ('*The Amusement Park All the Buzz Is About ★★★→', 0.783, 0.256), ('RANK2', 0.076, 0.349), ('RANK 3', 0.323, 0.347),
    ('RANK 4', 0.599, 0.346), ('RANK5', 0.849, 0.347), ('oObjective', 0.078, 0.408), ('。Objective', 0.330, 0.408),
    ('。Objective', 0.602, 0.408), ('oObjective', 0.853, 0.407), ('·Thrill', 0.080, 0.463), ('017', 0.238, 0.464),
    ('·Thrilll', 0.332, 0.463), ('·Comfort', 0.342, 0.511), ('0/14', 0.485, 0.463), ('·Thril', 0.603, 0.463), ('117', 0.239, 0.513),
    ('1/14', 0.486, 0.512), ('0/21', 0.757, 0.463), ('1/21', 0.757, 0.512), ('·Thril', 0.856, 0.462), ('·Comfort', 0.091, 0.513),
    ('· Comfort', 0.614, 0.513), ('·Comfort', 0.866, 0.513), ('· Happiness', 0.101, 0.564), ('017', 0.238, 0.564), ('•', 0.315, 0.564),
    ('Happiness', 0.363, 0.564), ('0/14', 0.485, 0.563), ('· Happiness', 0.621, 0.564), ('0/21', 0.756, 0.563),
    ('· Happiness', 0.876, 0.564), ('o Rank Up Benefits', 0.105, 0.624), ('o Rank Up Benefits', 0.357, 0.624),
    ('o Rank Up Benefits', 0.629, 0.624), ('o Rank Up Benefits', 0.880, 0.624), ('· Max Offline Time + 10 min', 0.128, 0.677),
    ('· Max manager count +1', 0.371, 0.706), ('· Max Offline Time + 10 min', 0.379, 0.679),
    ('·[Luke], [Beryl], [Lucas] can be', 0.665, 0.706), ('· Max Offline Time + 10 min', 0.652, 0.679),
    ('· Max Offline Time + 10 min', 0.904, 0.678), ('·[Top Spin]unlocked', 0.364, 0.738), ('assigned as managers', 0.637, 0.739),
    ('·[Drop Tower] unlocked', 0.897, 0.708), ('New Story Available', 0.673, 0.860), ('Rank Up', 0.152, 0.902),
)
# 1365, the Rules of Good Order dialog over the Manage panel.
RULES = (
    ('1One Step at a Time', 0.192, 0.046), ('6.02K', 0.960, 0.047), ("Rules of Gooa'", 0.165, 0.133), ('N', 0.211, 0.122),
    ('Order', 0.190, 0.167), ('Manage', 0.803, 0.138), ('0/54', 0.171, 0.204), ('Mana', 0.078, 0.290),
    ('This event takes place after reaching the highest Rank in Dream Park.', 0.502, 0.423),
    ('Would you like to view it now?', 0.502, 0.463), ('取消', 0.347, 0.631), ('进入', 0.536, 0.594), ('确认', 0.667, 0.631),
    ('Comfort', 0.715, 0.743), ('Happiness', 0.722, 0.810), ('0', 0.936, 0.809), ('Amusement Park Rank', 0.803, 0.906),
)
# 1373, Facilities at Rank 1: the header reads as `8177 17` and `217`.
FACILITIES_RANK1 = (
    ('One Step at a Time', 0.208, 0.046), ('9.82K', 0.960, 0.047), ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122),
    ('8177 17', 0.784, 0.106), ('217', 0.923, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.189, 0.167), ('へ', 0.714, 0.195),
    ('」', 0.033, 0.297), ('Manage', 0.087, 0.294), ('Facilities', 0.802, 0.272), ('Recruit', 0.085, 0.382),
    ('0 Merry-Go-Round', 0.782, 0.351), ('Lv.7/50', 0.929, 0.350), ('Comfort +7', 0.784, 0.402), ('+8/6s', 0.891, 0.403),
    ('Operate', 0.085, 0.473), ('强化', 0.772, 0.456), ('34', 0.956, 0.454), ('o Tagada', 0.752, 0.530), ('LV.2/50', 0.930, 0.530),
    ('Happiness +2', 0.792, 0.580), ('+2/4s', 0.883, 0.579), ('强化', 0.772, 0.634), ('24', 0.956, 0.631), ('o Roller Coaster', 0.772, 0.706),
    ('LV.8/50', 0.930, 0.706), ('Thrill +8', 0.776, 0.757), ('+13/5s', 0.884, 0.758), ('强化', 0.772, 0.812), ('69', 0.957, 0.810),
    ('o Top Spin', 0.755, 0.885), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1374, a moment later: `817 7 17` and `817`.
FACILITIES_RANK1_LATER = (
    ('★', 0.120, 0.047), ('One Step at a Time', 0.208, 0.047), ('11.91K', 0.958, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('817 7 17', 0.778, 0.106), ('817', 0.923, 0.106), ('0/54', 0.171, 0.203), ('Order', 0.190, 0.166),
    ('へ', 0.714, 0.195), ('Manage', 0.087, 0.295), ('Facilities', 0.802, 0.272), ('Recruit', 0.084, 0.382),
    ('o Merry-Go-Round', 0.782, 0.351), ('Lv.7/50', 0.929, 0.350), ('Comfort +7', 0.784, 0.402), ('+8/6s', 0.891, 0.403),
    ('Operate', 0.085, 0.473), ('强化', 0.773, 0.456), ('34', 0.956, 0.454), ('o Tagada', 0.752, 0.530), ('LV.8/50', 0.930, 0.529),
    ('Happiness +8', 0.792, 0.580), ('+6/4s', 0.886, 0.580), ('强化', 0.773, 0.634), ('69', 0.956, 0.632), ('o Roller Coaster', 0.772, 0.706),
    ('LV.8/50', 0.930, 0.706), ('Thrill +8', 0.776, 0.758), ('+13/5s', 0.884, 0.758), ('强化', 0.772, 0.812), ('69', 0.957, 0.810),
    ('o Top Spin', 0.755, 0.885), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1378, the Rank 2 result.
RANK2_RESULT = (
    ('Gne Step at a Time', 0.204, 0.048), ('13.32K', 0.956, 0.045), ('fohe Step at a', 0.117, 0.258), ('ment', 0.697, 0.260),
    ('the Buzz Is About', 0.855, 0.256), ('★★★★', 0.953, 0.256), ('RANK', 0.070, 0.345), ('RANK5', 0.851, 0.344),
    ('One Step at a Time', 0.501, 0.409), ('★★★★★★★★', 0.499, 0.445), ('Rank 2 Achieved', 0.500, 0.522),
    ('· Max Offline Time + 10 min', 0.502, 0.660), ('New Story Available', 0.672, 0.860), ('Achievement Complete', 0.152, 0.901),
    ('点击屏幕关闭窗口', 0.501, 0.939),
)
# 1385, the Rank screen with Rank 3 earned: Rank Up on the Rank 3 card.
RANK3_READY = (
    ('√', 0.041, 0.043), ('2', 0.096, 0.046), ('One Step at a Time', 0.206, 0.047), ('17.62K', 0.957, 0.046),
    ('Amusement Park Rank', 0.501, 0.137), ("'One Step ata Time★★★★★★★★", 0.207, 0.257),
    ('*The Amusement Park All the Buzz Is About ★★★+', 0.784, 0.256), ('RANK2', 0.074, 0.346), ('RANK 3', 0.327, 0.349),
    ('RANK 4', 0.599, 0.346), ('RANK5', 0.849, 0.347), ('oObjective', 0.078, 0.408), ('oObjective', 0.330, 0.407),
    ('。Objective', 0.602, 0.408), ('oObjective', 0.853, 0.408), ('·Thrill', 0.080, 0.462), ('717', 0.239, 0.464), ('·Thrill', 0.331, 0.463),
    ('14 / 14', 0.483, 0.461), ('·Thril', 0.603, 0.463), ('14/21', 0.754, 0.463), ('·Thril', 0.855, 0.462), ('·🎯Comfort', 0.091, 0.512),
    ('717', 0.238, 0.513), ('·🎯Comfort', 0.342, 0.511), ('14 / 14', 0.483, 0.513), ('· Comfort', 0.614, 0.513), ('14/21', 0.753, 0.513),
    ('·Comfort', 0.866, 0.513), ('• Happiness', 0.101, 0.564), ('717', 0.239, 0.563), ('•', 0.315, 0.565), ('Happiness', 0.362, 0.562),
    ('14/ 14', 0.482, 0.563), ('· Happiness', 0.621, 0.564), ('14/21', 0.754, 0.563), ('· Happiness', 0.876, 0.564),
    ('o Rank Up Benefits', 0.105, 0.624), ('o Rank Up Benefits', 0.357, 0.624), ('o Rank Up Benefits', 0.629, 0.624),
    ('o Rank Up Benefits', 0.880, 0.624), ('• Max Offline Time + 10 min', 0.128, 0.679), ('· Max manager count +1', 0.371, 0.706),
    ('• Max Offline Time + 10 min', 0.379, 0.679), ('·[Luke], [Beryl],[Lucas] can be', 0.666, 0.706),
    ('• Max Offline Time + 10 min', 0.652, 0.679), ('· Max Offline Time + 10 min', 0.903, 0.678), ('·[Top Spin]unlocked', 0.364, 0.738),
    ('assigned as managers', 0.637, 0.739), ('·[Drop Tower] unlocked', 0.897, 0.708), ('Achievement Complete', 0.152, 0.900),
    ('Rank Up', 0.402, 0.900), ('New Story Available', 0.673, 0.860), ('……', 0.674, 0.899),
)
# 1388, Rank 4 earned: Rank Up on the Rank 4 card.
RANK4_READY = (
    ('√', 0.042, 0.044), ('3', 0.097, 0.047), ('One Step at a Time', 0.202, 0.047), ('13.42K', 0.958, 0.046),
    ('Amusement Park Rank', 0.499, 0.135), ('ne★★★★★★★★', 0.104, 0.256), ('The Amusement Park All the Buzz Is About★★★★★★★★', 0.654, 0.256),
    ('RANK3', 0.159, 0.348), ('RANK 4', 0.431, 0.347), ('RANK5', 0.682, 0.347), ('RANK6', 0.934, 0.344), ('oObjective', 0.162, 0.408),
    ('oObjective', 0.434, 0.408), ('oObjective', 0.685, 0.408), ('。Objective', 0.938, 0.408), ('717', 0.071, 0.464),
    ('·Thrill', 0.164, 0.464), ('14/14', 0.315, 0.463), ('•Thrilll', 0.436, 0.463), ('21/21', 0.585, 0.464), ('·Thrill', 0.688, 0.464),
    ('21/29', 0.835, 0.464), ('·Thrill', 0.940, 0.464), ('717', 0.070, 0.514), ('·Comfort', 0.174, 0.513), ('14/14', 0.314, 0.513),
    ('Comfort', 0.449, 0.512), ('21/21', 0.585, 0.514), ('·Comfort', 0.698, 0.513), ('21/29', 0.835, 0.512), ('·Comfort', 0.949, 0.513),
    ('717', 0.071, 0.564), ('· Happiness', 0.182, 0.564), ('14/ 14', 0.314, 0.564), ('• Happiness', 0.454, 0.564), ('21/21', 0.585, 0.563),
    ('• Happiness', 0.706, 0.564), ('21/29', 0.836, 0.562), ('• Happine', 0.952, 0.564), ('o Rank Up Benefits', 0.189, 0.624),
    ('o Rank Up Benefits', 0.461, 0.625), ('o Rank Up Benefits', 0.712, 0.624), ('o Rank Up Be', 0.944, 0.624), ('nin', 0.030, 0.680),
    ('• Max Offline Time + 10 min', 0.211, 0.679), ('• Max manager count +1', 0.205, 0.708), ('assigned as managers', 0.469, 0.739),
    ('· [Luke], [Beryl], [Lucas] can be', 0.498, 0.707), ('• Max Offline Time + 10 min', 0.484, 0.679),
    ('• Max Offline Time + 10 min', 0.735, 0.679), ('·[Drop Tower] unlocked', 0.729, 0.706), ('· Max Offline T', 0.949, 0.679),
    ('·[Top Spin]unlocked', 0.197, 0.738), ('New Story Available', 0.506, 0.860), ('nplete', 0.043, 0.902),
    ('Achievement Complete', 0.235, 0.900), ('Rank Up', 0.507, 0.902),
)
# 1391, the Rank 4 result.
RANK4_RESULT = (
    ('usement Park All the Buzz Is Abot', 0.351, 0.046), ('15.26K', 0.956, 0.045), ('The Amuse', 0.209, 0.257), ('ment Park', 0.292, 0.259),
    ('RANK 4', 0.176, 0.345), ('The Amusement Park All the Buzz Is About', 0.502, 0.411), ('★★★★★★', 0.510, 0.445),
    ('Rank 4 Achieved', 0.499, 0.520), ('· [Luke], [Beryl], [Lucas] can be assigned as managers', 0.503, 0.678),
    ('· Max Offline Time + 10 min', 0.502, 0.642), ('nplete', 0.040, 0.900), ('Achievement Complete', 0.252, 0.901),
    ('点击屏幕关闭窗口', 0.499, 0.938),
)
# 1405, Chronicles with the Rank 4 reward ready on its first row.
CHRONICLES_READY = (
    ('Event Special Rewards', 0.184, 0.045), ('N', 0.973, 0.030), ('-', 0.031, 0.126), ('5', 0.020, 0.163),
    ('nusement Park Chri', 0.099, 0.143), ('Achieve [The Amusement Park AIll the Buzz Is About]', 0.371, 0.130), ('1/7', 0.045, 0.179),
    ('1/1', 0.219, 0.202), ('30', 0.601, 0.199), ('nusement Park Mar', 0.098, 0.255), ('0/16', 0.050, 0.292),
    ("Achieve [The SS Nightmare's Most Popular Spot]", 0.359, 0.284), ('Event Special Rewards', 0.882, 0.265), ('0/1', 0.219, 0.355),
    ('1|10*+', 0.718, 0.319), ('30', 0.601, 0.353), ('Achieve [The Rising Star of the Amusement Park', 0.358, 0.437), ('0/1', 0.220, 0.507),
    ('World]', 0.226, 0.468), ('00110+', 0.718, 0.470), ('0/1', 0.219, 0.660), ('World]', 0.225, 0.621),
    ('Achieve [The Superstar of the Amusement Park', 0.355, 0.589), ('0110', 0.718, 0.624), ('Progress', 0.828, 0.680),
    ('117', 0.952, 0.678), ('Line]', 0.219, 0.774), ('Achieve [An Amusement Park With a Never-Ending', 0.366, 0.743),
    ('31d remaining', 0.910, 0.736), ('0/1', 0.219, 0.813), ('00110+', 0.718, 0.776), ('30', 0.601, 0.811),
    ('Achieve [An Amusement Park That Brings', 0.336, 0.895), ('Not achieved', 0.882, 0.864), ('Hanninessl', 0.239, 0.925),
    ('o1l1o.', 0.719, 0.928),
)
# 1436, Facilities scrolled a little: Top Spin unlocked and not built, Build at 55.44K, profit 60.42K.
FACILITIES_TOP_SPIN_BUILD = (
    ('4', 0.096, 0.044), ('The Amusement Park All the Buzz Is About', 0.316, 0.046), ('60.42K', 0.956, 0.044),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('25/29', 0.700, 0.105), ('26129', 0.795, 0.105), ('26/29', 0.929, 0.106),
    ('0/54', 0.171, 0.204), ('Order', 0.189, 0.167), ('へ', 0.714, 0.195), ('i', 0.033, 0.295), ('Manage.', 0.088, 0.295),
    ('Facilities', 0.803, 0.275), ('Recruit', 0.084, 0.382), ('o Tagada', 0.751, 0.387), ('Lv.26/50', 0.934, 0.385),
    ('Operate', 0.086, 0.472), ('Happiness +26', 0.795, 0.438), ('+21/4s', 0.893, 0.438), ('六', 0.033, 0.479), ('强化', 0.772, 0.493),
    ('3.69K', 0.946, 0.490), ('o Roller Coaster', 0.771, 0.565), ('Lv.25/50', 0.933, 0.565), ('Thrill +25', 0.780, 0.615),
    ('+40/5s', 0.895, 0.617), ('强化', 0.772, 0.670), ('3.07K', 0.946, 0.669), ('o Top Spin', 0.755, 0.744), ('Thrill +0', 0.777, 0.794),
    ('+0/5s', 0.891, 0.794), ('Build', 0.761, 0.845), ('55.44K', 0.942, 0.845),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1437, after the build: Top Spin Lv.1.
FACILITIES_TOP_SPIN_BUILT = (
    ('4', 0.098, 0.045), ('🌟', 0.117, 0.048), ('The Amusement Park All the Buzz Is About', 0.314, 0.046), ('5.88K', 0.960, 0.047),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('27/29  26 /29', 0.751, 0.105), ('😊', 0.874, 0.106), ('26/29', 0.929, 0.106),
    ('0/54', 0.171, 0.204), ('Order', 0.190, 0.169), ('へ', 0.714, 0.195), ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.275),
    ('Recruit', 0.084, 0.382), ('o Tagada', 0.751, 0.387), ('Lv.26/50', 0.934, 0.385), ('Operate', 0.088, 0.473),
    ('Happiness +26', 0.795, 0.438), ('+21/4s', 0.893, 0.438), ('强化', 0.772, 0.493), ('3.69K', 0.945, 0.490),
    ('o Roller Coaster', 0.771, 0.565), ('Lv.25/50', 0.933, 0.564), ('Thrill +25', 0.779, 0.615), ('+40/5s', 0.895, 0.617),
    ('强化', 0.772, 0.670), ('3.07K', 0.947, 0.669), ('★', 0.422, 0.754), ('o Top Spin', 0.756, 0.743), ('Lv.1/50', 0.928, 0.744),
    ('Thrill +2', 0.776, 0.794), ('+2/5s', 0.891, 0.794), ('强化', 0.772, 0.848), ('22', 0.956, 0.845),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1442, the list scrolled to the locked rides.
FACILITIES_LOCKED = (
    ('5', 0.098, 0.047), ('← The Amusement Park All the Buzz Is About', 0.308, 0.046), ('7.01K', 0.961, 0.046),
    ('Rules of Goodl', 0.165, 0.131), ('N', 0.211, 0.122), ('61/36 29 /36 29/36', 0.807, 0.105), ('0/54', 0.171, 0.204),
    ('Order', 0.190, 0.168), ('Manage', 0.087, 0.293), ('Facilities', 0.803, 0.273), ('Recruit', 0.084, 0.382),
    ('Reach Amusement Park Rank 8', 0.849, 0.357), ('o Photo Booth', 0.767, 0.430), ('Operate', 0.086, 0.472), ('Comfort +0', 0.783, 0.482),
    ('+0/6s', 0.893, 0.482), ('Reach Amusement Park Rank 10', 0.851, 0.533), ('o Haunted House', 0.777, 0.608), ('Thrill +0', 0.767, 0.660),
    ('+0/5s', 0.891, 0.660), ('Reach Amusement Park Rank 12', 0.852, 0.713), ('o Observatory', 0.766, 0.787),
    ('Happiness +0', 0.791, 0.838), ('+0/6s', 0.892, 0.838), ('A Reach Amusement Park Rank 15', 0.843, 0.890),
    ('Press and hold the button to upgrade quickly.', 0.803, 0.931),
)
# 1444, scrolled to Drop Tower: a button cut off at the top with no name, Drop Tower's Build at 385.00K.
FACILITIES_DROP_TOWER = (
    ('5', 0.097, 0.047), ('The Amusement Park All the Buzz Is About', 0.314, 0.046), ('8.56K', 0.960, 0.047),
    ("Rules of Good'", 0.165, 0.133), ('N', 0.211, 0.122), ('61/3629 /36', 0.767, 0.106), ('29/36', 0.929, 0.106), ('0/54', 0.171, 0.204),
    ('Order', 0.190, 0.168), ('へ', 0.714, 0.195), ('」', 0.033, 0.296), ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274),
    ('强化', 0.772, 0.345), ('6.37K', 0.947, 0.344), ('Recruit', 0.085, 0.382), ('o Roller Coaster', 0.771, 0.419),
    ('Lv.25/50', 0.934, 0.419), ('六', 0.033, 0.479), ('Operate', 0.088, 0.473), ('Thrill +25', 0.780, 0.469), ('+40/5s', 0.894, 0.469),
    ('强化', 0.773, 0.524), ('3.07K', 0.946, 0.522), ('o Top Spin', 0.755, 0.596), ('Lv.18/50', 0.933, 0.596), ('Thrill +36', 0.779, 0.647),
    ('+36/5s', 0.895, 0.648), ('强化', 0.772, 0.701), ('2.19K', 0.946, 0.700), ('o Drop Tower', 0.765, 0.774), ('Comfort +0', 0.783, 0.825),
    ('+0/4s', 0.890, 0.825), ('Build', 0.761, 0.879), ('385.00K', 0.924, 0.878),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1448, the Manage panel at Rank 5: Profit Status 89/s, Max Idle Time 7h 30m.
MANAGE_RANK5 = (
    ('5', 0.097, 0.046), ('The Amusement Park All the Buzz Is About', 0.315, 0.046), ('871', 0.966, 0.047), ('Rules of Good', 0.165, 0.133),
    ('N', 0.212, 0.122), ('0/54', 0.171, 0.203), ('Order', 0.190, 0.169), ('Manage', 0.803, 0.139), ('Manage', 0.085, 0.294),
    ('The Amusement Park All the Buzz Is About Rank 5', 0.804, 0.313), ('Recruit', 0.084, 0.383), ('o Profit Status', 0.691, 0.398),
    ('89/s', 0.936, 0.397), ('Operate', 0.087, 0.473), ('o Total Profit', 0.686, 0.454), ('139.01K', 0.928, 0.452),
    ('o Max Simultaneous Visitors', 0.741, 0.509), ('3', 0.952, 0.508), ('o Max Idle Time', 0.696, 0.564), ('7h 30m', 0.929, 0.563),
    ('o Visitor Emotions', 0.705, 0.633), ('Thril', 0.706, 0.675), ('61/36', 0.936, 0.675), ('Comfort', 0.716, 0.744),
    ('34 /36', 0.935, 0.744), ('>>>>>>>>', 0.401, 0.823), ('>>>>>>>>', 0.475, 0.823), ('Happiness', 0.721, 0.811), ('29/36', 0.934, 0.807),
    ('Amusement Park Rank', 0.804, 0.906),
)
# A live run's park on the first entry after 7h 40m away, its Profit Report up: Operate does not read under it.
PROFIT_REPORT = (
    ('6 The Amusement Park AIlthe Buzz Is About', 0.295, 0.045), ('2.54M', 0.957, 0.045), ('Rules of Gooa', 0.165, 0.132), ('N', 0.211, 0.122),
    ('Order', 0.190, 0.167), ('0/54', 0.172, 0.204), ('Manage', 0.087, 0.295), ('Profit Report', 0.500, 0.356),
    ("Here's the profit earned while you were away, Captain!", 0.501, 0.468), ('。offine Time', 0.295, 0.588), ('7h 40m', 0.694, 0.587),
    ('o Offine Profit', 0.297, 0.651), ('2.54M', 0.698, 0.652), ('点击屏幕关闭窗口', 0.499, 0.938),
)
# The same park once the report is closed.
PROFIT_CLOSED = (
    ('6', 0.098, 0.046), ('The Amusement Park All the Buzz Is About', 0.317, 0.046), ('2.54M', 0.959, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('+36', 0.951, 0.100), ('Order', 0.190, 0.168), ('0/54', 0.170, 0.205), ('Manage', 0.087, 0.294),
    ('Recruit', 0.085, 0.382), ('へ', 0.034, 0.481), ('Operate', 0.088, 0.473), ('★', 0.698, 0.639),
)
# The story the Rank 8 Rank Up plays before its result, then its skip dialog unticked and ticked, then the result.
STORY_RANK8 = (
    ('R', 0.831, 0.077), ('Ctr', 0.894, 0.079), ('DZ', 0.894, 0.050), ('Q', 0.959, 0.078), ('Cassius', 0.132, 0.753),
    ('Hohoho, if you were going to do something this fun, you should have called me from the', 0.482, 0.835), ('start.', 0.114, 0.881),
    ('Space', 0.937, 0.912),
)
SKIP_UNTICKED = (
    ('D | |D> |=', 0.857, 0.050), ('Do you want to skip this story?', 0.502, 0.412), ('Ctrl', 0.393, 0.492),
    ('Do not show until next login', 0.520, 0.530), ('进入', 0.535, 0.592), ('取消', 0.348, 0.631), ('确认', 0.667, 0.631),
    ('Cassius', 0.132, 0.753), ('Hohoho, if you were going to do something this fun,you should have called me from the', 0.482, 0.836),
    ('start.', 0.114, 0.880), ('Space', 0.936, 0.911),
)
SKIP_TICKED = (
    ('DD>=', 0.857, 0.049), ('Do you want to skip this story?', 0.501, 0.412), ('Ctrl', 0.392, 0.492), ('Do not show until next login', 0.520, 0.530),
    ('ESO', 0.214, 0.593), ('进入', 0.535, 0.593), ('取消', 0.348, 0.631), ('确认', 0.667, 0.631), ('Cassius', 0.132, 0.753),
    ('Hohoho, if you were going to do something this fun, you should have called me from the', 0.482, 0.836), ('start.', 0.114, 0.880),
    ('Space', 0.937, 0.911),
)
RANK8_RESULT = (
    ("The SS Nightmare'sMost Popular Spot", 0.304, 0.048), ('837.07K', 0.950, 0.047), ('RAN', 0.162, 0.345), ('RANK 11', 0.935, 0.346),
    ("The SS Nightmare's Most Popular Spot", 0.500, 0.411), ('大★★★★★★', 0.508, 0.444), ('Rank 8 Achieved', 0.500, 0.520),
    ('· Max Offline Time +10 min', 0.502, 0.606), ('·Max manager count +1', 0.503, 0.643), ('[Special Guest] unlocked', 0.504, 0.677),
    ('· [Sereniel], [Cassius], [Maribell] can be assigned as managers', 0.502, 0.714), ('nplete', 0.040, 0.901),
    ('Achievement Complete', 0.252, 0.901), ('点击屏幕关闭窗口', 0.500, 0.938),
)
# 1390, a park story playing, its dialogue bar showing.
STORY = (
    ('R', 0.831, 0.077), ('Ctrl', 0.894, 0.078), ('Q', 0.959, 0.078), ('★', 0.184, 0.557), ('-', 0.320, 0.557), ('Lucas', 0.121, 0.755),
    ('Captain! Over here, over here! Iheard the news about the opening and came running!', 0.470, 0.835), ('Space', 0.937, 0.912),
)

# Facilities at Rank 8, scrolled past both Happiness rides, Merry-Go-Round and Tagada, which stand at Lv.50/50: Thrill 61,
# Comfort 52, Happiness 50 of 64. Drop Tower, built, upgrades for 25 out of a profit of 1.13M.
FACILITIES_STALL = (
    ('8', 0.097, 0.045), ("The SS Nightmare's Most Popular Spot", 0.298, 0.046), ('1.13M', 0.961, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('61/64', 0.706, 0.106), ('52/64', 0.802, 0.105), ('😊', 0.874, 0.106), ('50 /64', 0.929, 0.106), ('0/54', 0.171, 0.204),
    ('Order', 0.190, 0.169), ('へ', 0.714, 0.195), ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274), ('Recruit', 0.085, 0.382),
    ('o Roller Coaster', 0.772, 0.350), ('Lv.25/50', 0.934, 0.350), ('Thrill +25', 0.780, 0.402), ('+40/5s', 0.893, 0.400), ('六', 0.032, 0.479),
    ('Operate', 0.087, 0.473), ('强化', 0.773, 0.456), ('3.07K', 0.947, 0.455), ('o Top Spin', 0.756, 0.530), ('Lv.18/50', 0.933, 0.529),
    ('Thrill +36', 0.780, 0.579), ('+36/5s', 0.885, 0.580), ('强化', 0.772, 0.634), ('2.19K', 0.945, 0.632), ('o Drop Tower', 0.765, 0.707),
    ('Lv.1/50', 0.929, 0.706), ('Comfort +2', 0.784, 0.756), ('+2/4s', 0.880, 0.758), ('强化', 0.773, 0.812), ('25', 0.957, 0.809),
    ('o Special Guest', 0.771, 0.884), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# Drop Tower's Upgrade on that list, where Roller Coaster's sits on others.
DROP_TOWER_UPGRADE = (0.773, 0.812)


def edited(screen, *changes):
    """Give a screen with some of its texts read differently, as the same screen shows them a press later.

    Args:
        screen: `(name, x, y)` triples.
        changes: `(old, new)` pairs, or `(old, new, x)` where the same text reads at several places; a new text of None
            drops the box.

    Returns:
        The edited triples.
    """
    out = []
    for name, x, y in screen:
        change = next((change for change in changes if change[0] == name and (len(change) == 2 or abs(change[2] - x) < 0.005)), None)
        if change is not None:
            name = change[1]
        if name is not None:
            out.append((name, x, y))
    return tuple(out)


# The same list once those upgrades are spent: Top Spin two levels up, Drop Tower six, so Thrill 65 and Comfort 64 pass
# the target and only Happiness lags, with no Happiness ride in view. Prices as read before the upgrades.
FACILITIES_HAPPINESS_LAGS = edited(FACILITIES_STALL, ("61/64", "65/64"), ("52/64", "64/64"), ("Lv.18/50", "Lv.20/50"), ("Thrill +36", "Thrill +40"),
                                   ("+36/5s", "+40/5s"), ("Lv.1/50", "Lv.7/50"), ("Comfort +2", "Comfort +14"), ("+2/4s", "+14/4s"))


def shifted(screen, dy, *added):
    """Give a Facilities screen with its list moved up by `dy`, as a short drag moves it, and boxes newly in view added.

    Boxes on the list's side move; one moved above the list's top is hidden under the header and dropped. The title,
    the hint, the header and the left column stay where they are.
    """
    out = []
    for name, x, y in screen:
        if x >= dream_park.LIST_SIDE_X and dream_park.LIST_TOP <= y <= dream_park.LIST_BOTTOM:
            y = round(y - dy, 3)
            if y < dream_park.LIST_TOP:
                continue
        out.append((name, x, y))
    return tuple(out) + added


def special_guest(price):
    """Give the list one short drag on, 0.135 up as 1443 to 1444 moved it, with Special Guest's Build at a price.

    Roller Coaster's name leaves at the top and its button stays, and Special Guest's row shows whole, its lines placed as
    Drop Tower's sat under its name on 1444.
    """
    return shifted(FACILITIES_HAPPINESS_LAGS, 0.135, ("Happiness +0", 0.791, 0.799), ("+0/7s", 0.879, 0.800), ("Build", 0.761, 0.854),
                   (price, 0.924, 0.853))


SPECIAL_GUEST_BUILD = (0.761, 0.854)
# The same list with every row's box gone, the cut off name, the header and the left column left.
NO_ROWS = tuple(box for box in FACILITIES_HAPPINESS_LAGS if box[1] < 0.70 or box[2] < 0.30
                or box[0] in ("Facilities", "o Special Guest", "Press and hold the button to upgrade quickly."))
# The Rank 8 header with only Happiness below its target.
HAPPINESS_HEADER = (('65/64', 0.706, 0.106), ('64/64', 0.802, 0.105), ('50 /64', 0.929, 0.106))
# 1360, the list scrolled to Special Guest while still locked: lock lines between the rides and Observatory cut off at the
# bottom. Its header did not read.
FACILITIES_LOCKED_LOW = (
    ('One Step at a Time', 0.209, 0.047), ('3.54K', 0.960, 0.046), ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122),
    ('017 117', 0.773, 0.106), ('017', 0.923, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.189, 0.167), ('i', 0.033, 0.295),
    ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274), ('Recruit', 0.084, 0.382), ('o Special Guest', 0.772, 0.356),
    ('Happiness +0', 0.792, 0.407), ('+0/7s', 0.879, 0.406), ('Operate', 0.087, 0.473), ('Reach Amusement Park Rank 8', 0.848, 0.460),
    ('o Photo Booth', 0.766, 0.532), ('Comfort +0', 0.783, 0.584), ('+0/6s', 0.891, 0.585), ('Reach Amusement Park Rank 10', 0.852, 0.638),
    ('o Haunted House', 0.777, 0.710), ('🌟', 0.298, 0.745), ('Thrill +0', 0.767, 0.763), ('+0/5s', 0.891, 0.764),
    ('Reach Amusement Park Rank 12', 0.852, 0.816), ('o Observatory', 0.767, 0.890), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)

# 026, the Manage panel at Rank 9 with every emotion past Rank 10's target of 79: Comfort's slash read as `1`.
MANAGE_RANK9 = (
    ('9', 0.097, 0.046), ("The SS Nightmare's Most Popular Spot", 0.292, 0.046), ('411.75K', 0.953, 0.047),
    ('Rules of Goodl', 0.165, 0.131), ('N', 0.212, 0.121), ('Order', 0.190, 0.168), ('Manage', 0.803, 0.138),
    ('0/54', 0.170, 0.204), ('Manage', 0.084, 0.295), ("The Ss Nightmare's Most Popular Spot Rank 9", 0.806, 0.316),
    ('★★★★★★★', 0.807, 0.349), ('Recruit', 0.084, 0.383), ('o Profit Status', 0.691, 0.398), ('116/s', 0.933, 0.397),
    ('Operate', 0.087, 0.471), ('o Total Profit', 0.688, 0.454), ('3.97M', 0.935, 0.452),
    ('o Max Simultaneous Visitors', 0.741, 0.509), ('3', 0.953, 0.508), ('o Max ldle Time', 0.696, 0.564),
    ('8h 10m', 0.929, 0.563), ('o Visitor Emotions', 0.705, 0.633), ('Thril', 0.706, 0.675), ('80 /79', 0.936, 0.675),
    ('Comfort', 0.716, 0.744), ('80 179', 0.936, 0.744), ('Happiness', 0.722, 0.811), ('80 /79', 0.936, 0.810),
    ('Amusement Park Rank', 0.804, 0.906),
)
# The Manage panel at Rank 17 with every emotion at its target 214, Happiness's slash read as `|`.
MANAGE_RANK17 = (
    ('17', 0.099, 0.045), ('The Superstar of the Amusement Park World', 0.323, 0.046), ('国', 0.878, 0.043),
    ('85.44M', 0.955, 0.046), ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('Order', 0.190, 0.168),
    ('Manage', 0.803, 0.139), ('0/54', 0.170, 0.204), ('Manage', 0.085, 0.295),
    ('The Superstar of the Amusement Park World Rank 17', 0.804, 0.315), ('★★★★★★★★', 0.805, 0.349),
    ('Recruit', 0.084, 0.383), ('o Profit Status', 0.691, 0.398), ('216/s', 0.931, 0.397), ('Operate', 0.088, 0.473),
    ('o Total Profit', 0.687, 0.454), ('124.46M', 0.926, 0.453), ('o Max Simultaneous Visitors', 0.741, 0.509),
    ('3', 0.953, 0.508), ('o Max ldle Time', 0.696, 0.564), ('14h', 0.945, 0.563), ('o Visitor Emotions', 0.705, 0.633),
    ('Thril', 0.706, 0.675), ('216 /214', 0.927, 0.675), ('Comfort', 0.716, 0.744), ('216 /214', 0.928, 0.744),
    ('Happiness', 0.722, 0.811), ('214 |214', 0.927, 0.809), ('Amusement Park Rank', 0.804, 0.906),
)
# The Rank screen it opens: Rank 18's objectives met and its Rank Up on the blue pill, with no price.
RANK18_READY = (
    ('√', 0.041, 0.043), ('17', 0.106, 0.044), ('The Superstar of the Amusement Park World', 0.323, 0.045),
    ('85.44M', 0.955, 0.046), ('Amusement Park Rank', 0.501, 0.137), ('of the Amusement Park World★★★★★★★★', 0.210, 0.256),
    ('RANK 17', 0.180, 0.347), ('RANK 18', 0.434, 0.348), ('RANK 19', 0.683, 0.348), ('RANK 20', 0.937, 0.345),
    ('oObjective', 0.179, 0.408), ('oObjective', 0.430, 0.409), ('oObjective', 0.682, 0.410), ('。Objective', 0.933, 0.408),
    ('171/171', 0.072, 0.463), ('·Thrill', 0.180, 0.464), ('193 /193', 0.321, 0.463), ('·Thrilll', 0.432, 0.463),
    ('214/214', 0.572, 0.463), ('·Thrill', 0.683, 0.463), ('216/236', 0.823, 0.463), ('·Thril', 0.935, 0.464),
    ('171/171', 0.072, 0.512), ('· Comfort', 0.191, 0.513), ('193 /193', 0.321, 0.513), ('·Comfort', 0.442, 0.513),
    ('214/214', 0.572, 0.513), ('·Comfort', 0.693, 0.513), ('216/236', 0.822, 0.512), ('·Comfort', 0.945, 0.513),
    ('171/171', 0.072, 0.564), ('· Happiness', 0.198, 0.564), ('193 / 193', 0.321, 0.563), ('· Happiness', 0.449, 0.564),
    ('214/214', 0.572, 0.563), ('· Happiness', 0.701, 0.564), ('214/236', 0.822, 0.563), ('· Happine', 0.945, 0.564),
    ('o Rank Up Benefits', 0.205, 0.624), ('o Rank Up Benefits', 0.457, 0.624), ('o Rank Up Benefits', 0.708, 0.624),
    ('o Rank Up Be', 0.940, 0.624), ('10 min', 0.037, 0.679), ('t+1', 0.029, 0.706),
    ('• Max Offline Time + 10 min', 0.228, 0.679), ('· [Swing Boat] unlocked', 0.221, 0.708),
    ('• Max Offline Time +10 min', 0.480, 0.679), ('• Max Offline Time + 10 min', 0.731, 0.679),
    ('·[Bumper Car!', 0.945, 0.708), ('· Max Offline T', 0.945, 0.677), (';expanded', 0.050, 0.737),
    ('ne] can be', 0.049, 0.767), ('·[Social Etique', 0.945, 0.737), ('rs', 0.023, 0.797), ('Complete', 0.051, 0.901),
    ('Achievement Complete', 0.252, 0.900), ('Rank Up', 0.502, 0.900),
)
# 028, the Facilities list at Rank 9 with every emotion at 80 of 79.
FACILITIES_RANK9 = (
    ('9', 0.097, 0.047), ("The Ss Nightmare's Most Popular Spot", 0.291, 0.047), ('412.13K', 0.953, 0.047),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('80/79', 0.700, 0.106), ('80/79', 0.802, 0.106),
    ('80/79', 0.929, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.190, 0.169), ('へ', 0.714, 0.195), ('i', 0.033, 0.295),
    ('Manage', 0.087, 0.294), ('Facilities', 0.803, 0.274), ('Recruit', 0.084, 0.382), ('o Roller Coaster', 0.772, 0.350),
    ('Lv.30/50', 0.934, 0.349), ('Thrill +30', 0.780, 0.402), ('+48/5s', 0.894, 0.403), ('へ', 0.033, 0.481),
    ('Operate', 0.085, 0.471), ('强化', 0.772, 0.456), ('7.64K', 0.947, 0.454), ('o Top Spin', 0.756, 0.530),
    ('Lv.25/50', 0.933, 0.530), ('Thrill +50', 0.779, 0.579), ('+50/5s', 0.885, 0.580), ('强化', 0.772, 0.634),
    ('7.82K', 0.946, 0.632), ('o Drop Tower', 0.765, 0.707), ('Lv.15/50', 0.933, 0.706), ('Comfort +30', 0.787, 0.756),
    ('+36/4s', 0.886, 0.758), ('强化', 0.772, 0.811), ('1.87K', 0.947, 0.809), ('o Special Guest', 0.771, 0.884),
    ('Lv.15/50', 0.934, 0.884), ('Press and hold the button to upgrade quickly.', 0.803, 0.931),
)
# The same list with its header read as on 023, two values run together and a slash read as `1`.
FACILITIES_RANK9_SLASH = edited(FACILITIES_RANK9, ("80/79", "80/7980 179", 0.700), ("80/79", None, 0.802))
# 023, a few upgrades earlier: Happiness at 74 of 79, the header read the same way.
FACILITIES_RANK9_LAGS = (
    ('9', 0.097, 0.047), ("The SS Nightmare's Most Popular Spot", 0.290, 0.047), ('416.21K', 0.953, 0.047),
    ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('80/7980 179', 0.767, 0.106), ('74 /79', 0.929, 0.106),
    ('0/54', 0.171, 0.204), ('Order', 0.190, 0.169), ('へ', 0.714, 0.195), ('Manage', 0.087, 0.294),
    ('Facilities', 0.803, 0.275), ('Recruit', 0.084, 0.382), ('o Top Spin', 0.755, 0.387), ('LV.25/50', 0.933, 0.386),
    ('Thrill +50', 0.778, 0.437), ('+50/5s', 0.895, 0.438), ('Operate', 0.085, 0.471), ('强化', 0.772, 0.493),
    ('7.82K', 0.946, 0.490), ('o Drop Tower', 0.765, 0.565), ('Lv.15/50', 0.932, 0.565), ('Comfort +30', 0.787, 0.613),
    ('+36/4s', 0.896, 0.617), ('强化', 0.772, 0.670), ('1.87K', 0.948, 0.669), ('o Special Guest', 0.771, 0.742),
    ('Lv.12/50', 0.933, 0.743), ('Happiness +24', 0.797, 0.793), ('+34/7s', 0.881, 0.792), ('强化', 0.773, 0.847),
    ('1.60K', 0.947, 0.845), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 017, the Rank screen at Rank 8 with Rank 9 earned: Rank Up on the Rank 9 card.
RANK8_READY = (
    ('√', 0.041, 0.044), ('8', 0.097, 0.045), ("The SS Nightmare's Most Popular Spot", 0.290, 0.045),
    ('465.52K', 0.951, 0.046), ('Amusement Park Rank', 0.501, 0.137),
    ("'The SS Nightmare's Most Popular Spot ★★★★★★★★", 0.384, 0.256), ('RANK8', 0.176, 0.348), ('RANK9', 0.428, 0.348),
    ('RANK 10', 0.686, 0.348), ('RANK 11', 0.937, 0.346), ('。Objective', 0.180, 0.407), ('oObjective', 0.432, 0.407),
    ('oObjective', 0.683, 0.407), ('oObjective', 0.936, 0.410), ('43 /43', 0.058, 0.463), ('·Thrill', 0.180, 0.463),
    ('50/50', 0.330, 0.464), ('·Thrill', 0.433, 0.464), ('64/64', 0.581, 0.463), ('·Thrill', 0.684, 0.464),
    ('65/79', 0.834, 0.464), ('·Thrill', 0.937, 0.464), ('43/43', 0.057, 0.514), ('·Comfort', 0.193, 0.513),
    ('50/50', 0.329, 0.511), ('Comfort', 0.447, 0.514), ('64/64', 0.581, 0.514), ('·Comfort', 0.695, 0.513),
    ('64/79', 0.833, 0.514), ('·Comfort', 0.948, 0.513), ('43/43', 0.058, 0.562), ('•', 0.165, 0.565),
    ('Happiness', 0.213, 0.564), ('50/50', 0.329, 0.562), ('Happiness', 0.454, 0.562), ('64/64', 0.581, 0.563),
    ('· Happiness', 0.702, 0.562), ('64/79', 0.834, 0.563), ('· Happine', 0.947, 0.563),
    ('o Rank Up Benefits', 0.206, 0.624), ('o Rank Up Benefits', 0.458, 0.624), ('o Rank Up Benefits', 0.709, 0.624),
    ('o Rank Up Be', 0.942, 0.624), ('nin', 0.027, 0.679), ('unlocked', 0.046, 0.708),
    ('• Max Offline Time + 10 min', 0.229, 0.679), ('· Max manager count +1', 0.222, 0.708),
    ('· Max Offline Time + 10 min', 0.482, 0.679), ('· Max Offline Time + 10 min', 0.733, 0.679),
    ('· [Special Guest] unlocked', 0.229, 0.736), ('·[Photo Booth] unlocked', 0.729, 0.706),
    ('• Max Offline T', 0.947, 0.679), (';kill', 0.029, 0.737), ('·[Sereniel], [Cassius], [Maribell]', 0.246, 0.766),
    ('·[Social Etiquette] Skill expanded', 0.754, 0.738), ('can be assigned as managers', 0.237, 0.798),
    ('nplete', 0.041, 0.901), ('Achievement Complete', 0.253, 0.900), ('Rank Up', 0.504, 0.900),
)

# The Rank screen at Rank 18 with Rank 19 earned, half faded in: Rank Up on the Rank 19 card, still too pale to read as blue.
RANK19_READY = (
    ("△", 0.041, 0.044), ("18The Superstar of the Amusement Park World", 0.305, 0.044), ("96.72M", 0.955, 0.046),
    ("Amusement Park Rank", 0.499, 0.135), ("×", 0.978, 0.135), ("★★★★★★★", 0.090, 0.256), ("AnAm", 0.966, 0.258),
    ("RANK20", 0.691, 0.345), ("'RANK 18", 0.186, 0.349), ("RANK 19", 0.439, 0.347), ("RANK2", 0.955, 0.349),
    ("oObjective", 0.184, 0.408), ("oObjective", 0.435, 0.408), ("。Objective", 0.687, 0.408), ("oObjectivi", 0.955, 0.410),
    ("193 / 193", 0.076, 0.463), ("Thrilll", 0.185, 0.463), ("214/214", 0.325, 0.463), ("•Thrill", 0.437, 0.464),
    ("236/236", 0.577, 0.464), ("·Thrill", 0.689, 0.464), ("240/257", 0.828, 0.464), ("·Thrill", 0.959, 0.463),
    ("193 /193", 0.075, 0.513), ("• Comfort", 0.198, 0.513), ("214/214", 0.325, 0.512), ("•Comfort", 0.447, 0.512),
    ("236/236", 0.576, 0.514), ("• Comfort", 0.700, 0.513), ("237/257", 0.829, 0.514), ("•@comf", 0.961, 0.510),
    ("193/193", 0.075, 0.563), ("• Happiness", 0.203, 0.564), ("214/214", 0.326, 0.563), ("· Happiness", 0.454, 0.562),
    ("236/236", 0.576, 0.563), ("• Happiness", 0.708, 0.564), ("236/257", 0.828, 0.563), ("• Happ", 0.961, 0.565),
    ("o Rank Up Benefits", 0.210, 0.624), ("o Rank Up Benefits", 0.462, 0.624), ("o Rank Up Benefits", 0.714, 0.625),
    ("o Rank Up", 0.955, 0.623), ("10 min", 0.041, 0.677), ("· Max Offline Time +10 min", 0.234, 0.678),
    ("· Max Offline Time + 10 min", 0.486, 0.679), ("· Max Offline Time +10 min", 0.736, 0.678), ("· Max Offlir", 0.961, 0.678),
    ("ked", 0.034, 0.708), ("·[Bumper Cars] unlocked", 0.734, 0.707), ("· [Large-Sc", 0.960, 0.709),
    ("·[Social Etiquette] Skill expanded", 0.758, 0.737), ("expanded", 0.958, 0.737), ("·[Tenebria", 0.960, 0.767),
    ("assigned a", 0.959, 0.796), ("New", 0.977, 0.861), ("Complete", 0.056, 0.902), ("Achievement Complete", 0.257, 0.901),
    ("Rank Up", 0.508, 0.902),
)


RANK_UP_CROP = (0.06, 0.025)
# Where the story's bar and the skip dialog's box were cut from the same captures.
BAR_CROP = (0.70, 0.0, 1.0, 0.10)
BOX_CROP = (0.38, 0.51, 0.405, 0.555)
STORY_BAR = placed("dream_park_story_bar", BAR_CROP)
BOX_UNTICKED = placed("dream_park_skip_box_unticked", BOX_CROP)
BOX_TICKED = placed("dream_park_skip_box_ticked", BOX_CROP)


def rank_frame(name, centre):
    """Put a Rank Up crop back where it was cut, centred on its caption."""
    x, y = centre
    return placed(name, (x - RANK_UP_CROP[0], y - RANK_UP_CROP[1], x + RANK_UP_CROP[0], y + RANK_UP_CROP[1]))


# Where each Rank Up crop was cut, centred on the caption OCR read.
LIVE_RANK3 = rank_frame("dream_park_rank_up_live", (0.402, 0.900))
LIVE_RANK6 = rank_frame("dream_park_rank_up_live_rank6", (0.502, 0.900))
GREY_RANK1 = rank_frame("dream_park_rank_up_grey", (0.152, 0.902))
GREY_AFTER = rank_frame("dream_park_rank_up_grey_after", (0.503, 0.902))
LIVE_RANK8 = rank_frame("dream_park_rank_up_live_rank8", (0.504, 0.900))
LIVE_RANK18 = rank_frame("dream_park_rank_up_live_rank18", (0.502, 0.900))
FADING_RANK19 = rank_frame("dream_park_rank_up_fading", (0.508, 0.902))
# The same card once drawn, with the pill as the Rank 18 card drew it live and as a card not earned draws it.
LIVE_RANK19 = rank_frame("dream_park_rank_up_live_rank18", (0.508, 0.902))
GREY_RANK19 = rank_frame("dream_park_rank_up_grey_after", (0.508, 0.902))


def claim_frame(*rows):
    """Lay the claim crops into an otherwise black frame: the orange ring or the grey waveform, one per row's claim point.

    Args:
        rows: `(ready, y)` pairs, y the claim point's centre.

    Returns:
        A `(height, width, 3)` BGR array.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    for ready, y in rows:
        patch = cv2.imread(str(REPO_ROOT / "tests" / "images" / f"dream_park_claim_{'arrow' if ready else 'none'}.png"))
        left, top = int(0.700 * WIDTH), int((y - 0.030) * HEIGHT)
        frame[top:top + patch.shape[0], left:left + patch.shape[1]] = patch
    return frame


# The claim points of the six rows the achievements list shows from its top.
ROWS = (0.166, 0.319, 0.471, 0.624, 0.776, 0.928)
NONE_READY = claim_frame(*((False, y) for y in ROWS))
FIRST_READY = claim_frame((True, ROWS[0]), *((False, y) for y in ROWS[1:]))

# 099, the park panel's Skill tab at Rank 9: AI Automation Lv.5 with its Upgrade at 953, then two skills not yet
# acquired and Another Happy Day's name, its button below the list.
SKILL_TOP = (
    ('9', 0.097, 0.045), ("The SS Nightmare's Most Popular Spot", 0.297, 0.046), ('57.25K', 0.956, 0.047), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('104/79 112 / 79', 0.758, 0.106), ('80/79', 0.930, 0.106), ('0/54', 0.170, 0.204), ('Order', 0.189, 0.167),
    ('六', 0.714, 0.195), ('i', 0.033, 0.295), ('Manage', 0.087, 0.294), ('技能', 0.803, 0.274), ('Recruit', 0.084, 0.382),
    ('o Al Automation', 0.773, 0.351), ('Lv.5/50', 0.930, 0.350), ('• +50 min Max Offline Time Increase', 0.836, 0.403), ('六', 0.033, 0.479),
    ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456), ('953', 0.953, 0.454), ('o Large-Scale Promotion', 0.802, 0.530),
    ('unaffected)', 0.772, 0.597), ('+0 Max Simultaneous Visitors (profit', 0.845, 0.569), ('Acquire', 0.769, 0.634), ('1.44K', 0.947, 0.631),
    ('o Social Etiquette', 0.778, 0.706), ('• +O Max Managers', 0.788, 0.757), ('Acquire', 0.770, 0.812), ('100.00K', 0.939, 0.810),
    ('o Another Happy Day', 0.789, 0.884), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# The same tab one level on. Its next price is a stand-in past ten minutes of profit at 89/s and 97/s, so the trip ends
# there: the real Lv.6 price was not read.
SKILL_LV6 = edited(SKILL_TOP, ("Lv.5/50", "Lv.6/50"), ("• +50 min Max Offline Time Increase", "• +60 min Max Offline Time Increase"),
                   ("57.25K", "56.30K"), ("953", "60.00K"))
# 100, the tab after one short drag: AI Automation gone above, Another Happy Day's Acquire at 1.07K in view.
SKILL_DRAGGED = (
    ('9', 0.097, 0.044), ("The SS Nightmare's Most Popular Spot", 0.298, 0.047), ('58.75K', 0.956, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('104 /79 112/ 79', 0.766, 0.106), ('😄', 0.872, 0.106), ('80 /79', 0.929, 0.106), ('0/54', 0.171, 0.204),
    ('Order', 0.190, 0.168), ('六', 0.714, 0.195), ('Manage', 0.087, 0.295), ('技能', 0.803, 0.274), ('Recruit', 0.084, 0.382),
    ('o Large-Scale Promotion', 0.801, 0.386), ('六', 0.033, 0.478), ('Operate', 0.087, 0.472), ('unaffected)', 0.772, 0.455),
    ('+0 Max Simultaneous Visitors (profit', 0.844, 0.426), ('Acquire', 0.770, 0.493), ('1.44K', 0.947, 0.489), ('o Social Etiquette', 0.778, 0.564),
    ('• +0 Max Managers', 0.789, 0.615), ('Acquire', 0.770, 0.669), ('100.00K', 0.940, 0.668), ('o Another Happy Day', 0.789, 0.744),
    ('•  +0 Amusement Park Happiness Increase', 0.851, 0.793), ('Acquire', 0.770, 0.847), ('1.07K', 0.948, 0.846),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1354, the tab at Rank 1: AI Automation not yet acquired, at 390, and Social Etiquette locked to Rank 7.
SKILL_ACQUIRE = (
    ('1', 0.099, 0.045), ('One Step at a Time', 0.208, 0.047), ('1.70K', 0.961, 0.046), ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.121),
    ('017117', 0.771, 0.106), ('017', 0.929, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.190, 0.168), ('六', 0.714, 0.195),
    ('Manage', 0.087, 0.294), ('技能', 0.804, 0.274), ('Recruit', 0.084, 0.382), ('oAl Automation', 0.772, 0.350),
    ('• +0 min Max Offline Time Increase', 0.831, 0.401), ('Operate', 0.087, 0.473), ('Acquire', 0.770, 0.456), ('390', 0.953, 0.454),
    ('o Large-Scale Promotion', 0.801, 0.528), ('unaffected)', 0.772, 0.596), ('+0 Max Simultaneous Visitors (profit', 0.845, 0.568),
    ('★', 0.136, 0.639), ('Acquire', 0.770, 0.633), ('1.44K', 0.947, 0.632), ('o Social Etiquette', 0.777, 0.705),
    ('·  +0 Max Managers', 0.786, 0.757), ('Reach Amusement Park Rank 7', 0.848, 0.811), ('o Another Happy Day', 0.789, 0.884),
    ('Press and hold the button to upgrade quickly.', 0.803, 0.931),
)
# 1401, the tab at Rank 4 once AI Automation was acquired: Lv.1, its Upgrade at 460.
SKILL_LV1 = (
    ('4', 0.097, 0.046), ('The Amusement Park All the Buzz Is About', 0.308, 0.047), ('20.51K', 0.957, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.212, 0.122), ('21/29 21/29', 0.765, 0.106), ('21/29', 0.929, 0.106), ('0/54', 0.170, 0.204), ('Order', 0.190, 0.168),
    ('六', 0.714, 0.193), ('」', 0.033, 0.297), ('Manage', 0.087, 0.294), ('技能', 0.803, 0.274), ('Recruit', 0.084, 0.382),
    ('oAl Automation', 0.772, 0.350), ('Lv.1/50', 0.930, 0.350), ('• +10 min Max Offline Time Increase', 0.835, 0.403),
    ('Operate', 0.085, 0.473), ('强化', 0.772, 0.456), ('460', 0.953, 0.455), ('o Large-Scale Promotion', 0.802, 0.530),
    ('unaffected)', 0.772, 0.597), ('+0 Max Simultaneous Visitors (profit', 0.845, 0.569), ('Acquire', 0.770, 0.634), ('1.44K', 0.948, 0.632),
    ('o Social Etiquette', 0.778, 0.706), ('• +0 Max Managers', 0.787, 0.757), ('Reach Amusement Park Rank 7', 0.848, 0.811),
    ('o Another Happy Day', 0.789, 0.884), ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 1447, four levels later at Rank 5: Lv.5, its Upgrade at 953, with Rank 5's header and a story arrow over the art.
SKILL_LV5 = (
    ('5', 0.097, 0.047), ('← The Amusement Park All the Buzz Is About', 0.308, 0.046), ('5.92K', 0.959, 0.046), ('Rules of Good', 0.165, 0.132),
    ('N', 0.211, 0.122), ('61/36 32 /36', 0.765, 0.106), ('😊', 0.874, 0.106), ('29/36', 0.928, 0.106), ('0/54★', 0.180, 0.204),
    ('Order', 0.190, 0.168), ('六', 0.714, 0.195), ('i', 0.033, 0.295), ('Manage', 0.087, 0.293), ('技能', 0.804, 0.274),
    ('Recruit', 0.085, 0.382), ('oAl Automation', 0.772, 0.350), ('Lv.5/50', 0.931, 0.350), ('• +50 min Max Offline Time Increase', 0.834, 0.402),
    ('六', 0.033, 0.479), ('Operate', 0.087, 0.470), ('强化', 0.772, 0.456), ('953', 0.953, 0.454), ('o Large-Scale Promotion', 0.801, 0.528),
    ('unaffected)', 0.772, 0.596), ('+0 Max Simultaneous Visitors (profit', 0.845, 0.569), ('Acquire', 0.770, 0.634), ('1.44K', 0.947, 0.632),
    ('o Social Etiquette', 0.778, 0.706), ('·  +0 Max Managers', 0.786, 0.757), ('>>>>>>', 0.409, 0.823), ('>>>>>>>>', 0.484, 0.823),
    ('Reach Amusement Park Rank 7', 0.847, 0.811), ('o Another Happy Day', 0.789, 0.885), ('Press and hold the button to upgrade quickly.', 0.802, 0.929),
)
# The Skill tab's other buttons: every skill but AI Automation, at the list's top and after the drag.
SKILL_NEVER = {
    "Large-Scale Promotion's Acquire": (0.769, 0.634),
    "Social Etiquette's Acquire": (0.770, 0.812),
    "Large-Scale Promotion's Acquire after the drag": (0.770, 0.493),
    "Social Etiquette's Acquire after the drag": (0.770, 0.669),
    "Another Happy Day's Acquire": (0.770, 0.847),
}

# 038, the Skill tab at Rank 10 with AI Automation's bullet read as a full-width `Ｏ` and Happiness 13 short of 93.
SKILL_FULL_WIDTH = (
    ('10', 0.100, 0.044), ('2.55M', 0.959, 0.046), ('Rules of Gooal', 0.165, 0.132), ('N', 0.212, 0.122), ('104/93 112 / 93', 0.757, 0.106),
    ('80/93', 0.930, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.190, 0.168), ('六', 0.714, 0.195), ('Manage', 0.087, 0.294), ('技能', 0.803, 0.274),
    ('Recruit', 0.085, 0.382), ('ＯAl Automation', 0.772, 0.350), ('Lv.5/50', 0.931, 0.350), ('• +50 min Max Offline Time Increase', 0.834, 0.402),
    ('六', 0.033, 0.478), ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456), ('953', 0.953, 0.454), ('o Large-Scale Promotion', 0.801, 0.528),
    ('unaffected)', 0.772, 0.596), ('+0 Max Simultaneous Visitors (profit', 0.845, 0.569), ('Acquire', 0.770, 0.634), ('1.44K', 0.947, 0.632),
    ('o Social Etiquette', 0.778, 0.706), ('• +0 Max Managers', 0.787, 0.757), ('Acquire', 0.770, 0.811), ('100.00K', 0.924, 0.809),
    ('o Another Happy Day', 0.789, 0.884), ('Press and hold the button to upgrade quickly.', 0.802, 0.931),
)
# The same tab one level on, its next price a stand-in past ten minutes of profit at 145/s.
SKILL_FULL_WIDTH_LV6 = edited(SKILL_FULL_WIDTH, ("Lv.5/50", "Lv.6/50"), ("953", "100.00K"))
# 071, the tab one drag down at Rank 12: Another Happy Day Lv.1 with its Upgrade at 500, Happiness 12 short of 121.
SKILL_HAPPY_DAY = (
    ('12', 0.099, 0.045), ('The Rising Star of the Amusement Park World', 0.327, 0.045), ('1.53M', 0.960, 0.046), ('Rules of Goodl', 0.165, 0.131),
    ('N', 0.211, 0.122), ('122/ 121  122/121  109 /121', 0.814, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.190, 0.168), ('六', 0.714, 0.195),
    ('」', 0.033, 0.297), ('Manage', 0.087, 0.293), ('技能', 0.803, 0.274), ('Recruit', 0.085, 0.381), ('o Large-Scale Promotion', 0.801, 0.386),
    ('六', 0.032, 0.478), ('Operate', 0.086, 0.471), ('unaffected)', 0.772, 0.455), ('+0 Max Simultaneous Visitors (profit', 0.844, 0.426),
    ('Acquire', 0.770, 0.493), ('1.44K', 0.947, 0.489), ('o Social Etiquette', 0.777, 0.564), ('• +0 Max Managers', 0.789, 0.615),
    ('Acquire', 0.770, 0.669), ('100.00K', 0.925, 0.668), ('o Another Happy Day', 0.789, 0.743), ('Lv.1/50', 0.931, 0.743),
    ('• +1 Amusement Park Happiness Increase', 0.851, 0.793), ('强化', 0.772, 0.847), ('500', 0.953, 0.844),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
# 075, the tab's end: Another Happy Day, then Dopamine Rush and Now This Is Healing, both locked to Rank 13.
SKILL_END = (
    ('12', 0.099, 0.044), ('The Rising Star of the Amusement Park World', 0.321, 0.046), ('1.54M', 0.960, 0.046), ('Rules of Goodl', 0.165, 0.131),
    ('N', 0.211, 0.122), ('122/121  122/ 121  109/ 121', 0.811, 0.106), ('0/54★', 0.180, 0.205), ('Order', 0.190, 0.168), ('六', 0.714, 0.195),
    ('Manage', 0.087, 0.293), ('技能', 0.804, 0.274), ('Acquire', 0.770, 0.329), ('100.00K', 0.926, 0.327), ('Recruit', 0.085, 0.382),
    ('o Another Happy Day', 0.789, 0.401), ('Lv.1/50', 0.931, 0.401), ('六', 0.034, 0.478), ('Operate', 0.086, 0.471),
    ('· +1 Amusement Park Happiness Increase', 0.849, 0.450), ('强化', 0.772, 0.506), ('500', 0.953, 0.502), ('0 Dopamine Rush', 0.777, 0.579),
    ('• +0 Amusement Park Thrill Increase', 0.836, 0.630), ('Reach Amusement Park Rank 13', 0.852, 0.680), ('o Now This Is Healing', 0.790, 0.756),
    ('• +0 Amusement Park Comfort Increase', 0.845, 0.807), ('Reach Amusement Park Rank 13', 0.852, 0.860),
    ('Press and hold the button to upgrade quickly.', 0.802, 0.930),
)
SKILL_END_LOCKED_LINES = ((0.852, 0.680), (0.852, 0.860))
HAPPY_DAY_HEADER = '122/ 121  122/121  109 /121'


def happy_day(level, happiness, header=None):
    """Give the tab one drag down with Another Happy Day at a level and Happiness at a value, the price as read at Lv.1."""
    return edited(SKILL_HAPPY_DAY, ("Lv.1/50", f"Lv.{level}/50"), (HAPPY_DAY_HEADER, header or f"122/ 121  122/121  {happiness} /121"))


# 054, the Facilities list on its last opening of the visit, at its top, Special Guest's button below the edge; the
# header as it read once Thrill and Comfort had passed 121 and Happiness stayed at 108.
FACILITIES_LAST_OPENING = (
    ('12', 0.098, 0.045), ('The Rising Star of the Amusement Park World', 0.327, 0.045), ('2.30M', 0.959, 0.046), ('Rules of Gooal', 0.165, 0.132),
    ('N', 0.211, 0.122), ('122/121 122/ 121108/121', 0.809, 0.106), ('0/54', 0.171, 0.204), ('Order', 0.190, 0.168), ('Manage', 0.087, 0.294),
    ('Facilities', 0.803, 0.272), ('へ', 0.048, 0.354), ('Recruit', 0.084, 0.382), ('o Roller Coaster', 0.772, 0.350), ('Lv.40/50', 0.934, 0.349),
    ('Thrill +40', 0.779, 0.402), ('+64/5s', 0.882, 0.400), ('六', 0.033, 0.479), ('Operate', 0.087, 0.473), ('强化', 0.772, 0.456),
    ('47.30K', 0.943, 0.455), ('o Top Spin', 0.755, 0.529), ('Lv.34/50', 0.933, 0.527), ('Thrill +68', 0.779, 0.579), ('+68/5s', 0.885, 0.580),
    ('强化', 0.773, 0.634), ('43.83K', 0.925, 0.632), ('o Drop Tower', 0.765, 0.707), ('Lv.31/50', 0.933, 0.706), ('Comfort +62', 0.787, 0.756),
    ('+74/4s', 0.885, 0.757), ('强化', 0.772, 0.811), ('36.28K', 0.924, 0.809), ('o Special Guest', 0.771, 0.884), ('LV.29/50', 0.935, 0.884),
    ('Press and hold the button to upgrade quickly.', 0.803, 0.931),
)
# The same list one short drag on, Special Guest's row whole; its emotion line and price are stand-ins, not read.
FACILITIES_LAST_DRAGGED = shifted(FACILITIES_LAST_OPENING, 0.135, ("Happiness +58", 0.790, 0.799), ("+58/7s", 0.879, 0.800),
                                  ("强化", 0.772, 0.854), ("31.00K", 0.924, 0.853))
SPECIAL_GUEST_UPGRADE = (0.772, 0.854)

# Where the park presses, beyond Daily's own targets, and what it must never press.
PARK_NEVER = {
    "the Rules of Good Order banner": (0.803, 0.803),
    "the Rules of Good Order's 确认": (0.667, 0.631),
    "the park's Recruit": (0.085, 0.382),
    "the park's Rules of Good Order": (0.165, 0.132),
    "an achievement's Crystal reward": (0.601, 0.199),
    "Roller Coaster's Upgrade": (0.773, 0.812),
}


class Park(Daily):
    """Daily on the park step, the chores before it done and the mail claimed."""

    def setUp(self):
        super().setUp()
        self.to_park()

    def park(self):
        return self.state()["park"]

    def show(self, texts, frame=None):
        return run_pass(self.task.show(texts, frame))

    def run_screens(self, screens):
        for screen in screens:
            texts, frame = screen if isinstance(screen, tuple) and len(screen) == 2 and isinstance(screen[1], (np.ndarray, type(None))) else (screen, None)
            self.show(texts, frame)
            self.tick()

    def fresh(self):
        """Start again on a new task, the chores before the park done."""
        self.task = Task()
        self.to_park()

    def settled(self, screen, frame=None):
        """Show a park screen, then again once it has had time to draw."""
        self.show(screen, frame)
        self.tick(daily.SETTLE)
        return self.show(screen, frame)

    def skill_trip_made(self):
        """Count the visit's Skill tab trip as made, for a test of what comes around it."""
        self.park()["skill_done"] = True

    def pressed_at(self, point):
        """Say whether any tap landed on a point."""
        return any(abs(x - point[0]) < NEAR and abs(y - point[1]) < NEAR for x, y in self.task.clicks)

    def assertParkNothingForbidden(self):
        self.assertNothingForbidden()
        for name, point in PARK_NEVER.items():
            self.assertFalse(self.pressed_at(point), name)


class TestNumbers(unittest.TestCase):

    def test_park_numbers_read_with_their_suffix(self):
        for text, value in (("6.81K", 6_810), ("871", 871), ("11.91K", 11_910), ("139.01K", 139_010), ("385.00K", 385_000), ("1.23M", 1_230_000),
                            ("1,234.5K", 1_234_500), (" 22 ", 22)):
            with self.subTest(text=text):
                self.assertAlmostEqual(value, dream_park.parse_number(text))

    def test_anything_but_a_plain_park_number_does_not_read(self):
        for text in ("$4.99", "30 Crystals", "", "强化", "4.6SK", "₩1,200", "6.37K Crystal", "+201", "Lv.29/50"):
            with self.subTest(text=text):
                self.assertIsNone(dream_park.parse_number(text))

    def test_the_profit_counter_reads_and_the_floating_ticks_do_not_count(self):
        self.assertEqual(84_380, dream_park.profit(Task().show(PARK_VIEW + (("+180", 0.947, 0.143),))))
        self.assertIsNone(dream_park.profit(Task().show(edited(PARK_VIEW, ("84.38K", None)) + (("+180", 0.947, 0.143),))))

    def test_the_words_daily_presses_in_the_park_pass_its_backstop(self):
        """`+`, Build and the Upgrade caption are none of the refused words, and `+` stays out of them."""
        for text in ("Build", "强化", "+201", "+41/6s", "1|10*+", "Enter Amusement Park", "Achievements", "Rank Up", "点击屏幕关闭窗口", "取消"):
            with self.subTest(text=text):
                self.assertIsNone(daily.refused(text))
        for text in ("30 Crystals", "Crystal", "US$4.99", "Buy", "Purchase"):
            with self.subTest(text=text):
                self.assertIsNotNone(daily.refused(text))


class TestEmotions(unittest.TestCase):

    def test_the_operate_header_splits_however_ocr_runs_it_together(self):
        cases = {
            "three clean boxes": (FACILITIES, ((61, 34, 29), 36)),
            "run together": (FACILITIES_FLUNG, ((61, 34, 29), 36)),
            "a slash read as 1": (FACILITIES_TOP_SPIN_BUILD, ((25, 26, 26), 29)),
            "two run together and spaced": (FACILITIES_TOP_SPIN_BUILT, ((27, 26, 26), 29)),
            "one box with spaces": (FACILITIES_LOCKED, ((61, 29, 29), 36)),
            "two run together, one apart": (FACILITIES_DROP_TOWER, ((61, 29, 29), 36)),
            "a spaced slash": (FACILITIES_DONE, ((61, 36, 36), 36)),
            "the next Rank": (FACILITIES_RANK7, ((61, 38, 36), 43)),
        }
        for name, (screen, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(expected, dream_park.header_emotions(Task().show(screen)))

    def test_a_garbled_header_does_not_read(self):
        """2: Rank 1's single digits come back without a slash."""
        for screen in (FACILITIES_RANK1, FACILITIES_RANK1_LATER):
            self.assertIsNone(dream_park.header_emotions(Task().show(screen)))

    def test_a_profit_tick_floating_through_the_header_is_left_out(self):
        self.assertEqual(((61, 34, 29), 36), dream_park.header_emotions(Task().show(FACILITIES + (("+201", 0.947, 0.112),))))

    def test_a_header_that_splits_two_ways_does_not_read(self):
        """Text that splits in more than one way, or leaves digits over, is no reading: the parser takes no guess."""
        self.assertIsNone(dream_park.split_header("1/111111/1"))
        self.assertIsNone(dream_park.split_header("61/3634/36"))
        self.assertIsNone(dream_park.split_header("61/3634/3629/36201"))

    def test_the_manage_panel_reads_each_emotion_from_its_own_box(self):
        self.assertEqual(((61, 34, 29), 36), dream_park.manage_emotions(Task().show(MANAGE_RANK5)))
        self.assertEqual(((61, 36, 36), 36), dream_park.manage_emotions(Task().show(MANAGE)))
        self.assertEqual(((61, 36, 36), 43), dream_park.manage_emotions(Task().show(MANAGE_RANK6)))

    def test_the_manage_panel_reads_through_a_slash_read_as_a_bar(self):
        """Rank 17: Happiness reads `214 |214`, the other two `216 /214`."""
        self.assertEqual({(214, 214)}, dream_park.value_readings("214 |214"))
        self.assertEqual({(214, 214)}, dream_park.value_readings("214|214"))
        self.assertEqual(((216, 216, 214), 214), dream_park.manage_emotions(Task().show(MANAGE_RANK17)))

    def test_a_garbled_or_missing_manage_value_does_not_read(self):
        garbled = tuple(("817", x, y) if name == "61/36" else (name, x, y) for name, x, y in MANAGE_RANK5)
        self.assertIsNone(dream_park.manage_emotions(Task().show(garbled)))
        self.assertIsNone(dream_park.manage_emotions(Task().show(tuple(box for box in MANAGE_RANK5 if box[0] != "29/36"))))

    def test_the_manage_panel_reads_through_a_slash_read_as_1(self):
        """026: `80 179` beside two `80 /79` is 80 of 79, the one target every box fits; so is the same with no clean box."""
        self.assertEqual(((80, 80, 80), 79), dream_park.manage_emotions(Task().show(MANAGE_RANK9)))
        for misread in ("80 179", "80179"):
            with self.subTest(misread):
                screen = edited(MANAGE_RANK9, ("80 /79", misread), ("80 179", misread))
                self.assertEqual(((80, 80, 80), 79), dream_park.manage_emotions(Task().show(screen)))

    def test_a_three_digit_value_reads_as_it_is(self):
        """A slash read as `1` adds a digit: 180/179 comes back as `180 1179`, 180/79 as `180 179`."""
        self.assertEqual({(180, 179)}, dream_park.value_readings("180/179"))
        self.assertEqual({(180, 179)}, dream_park.value_readings("180 1179"))
        self.assertEqual({(180, 79)}, dream_park.value_readings("180 179"))
        self.assertEqual({(61, 136), (611, 36)}, dream_park.value_readings("6 11136"))
        for misread in ("180/179", "180 1179"):
            with self.subTest(misread):
                screen = edited(MANAGE_RANK9, ("80 /79", "180/179"), ("80 179", misread))
                self.assertEqual(((180, 180, 180), 179), dream_park.manage_emotions(Task().show(screen)))

    def test_a_manage_panel_no_single_target_fits_does_not_read(self):
        """Happiness at another target, or every box splitting two ways with no header target to choose between them."""
        mixed = tuple(("64/64", x, y) if name == "80 /79" and abs(y - 0.810) < 0.005 else (name, x, y) for name, x, y in MANAGE_RANK9)
        self.assertIsNone(dream_park.manage_emotions(Task().show(mixed)))
        self.assertIsNone(dream_park.manage_emotions(Task().show(mixed), 79))
        two_ways = edited(MANAGE_RANK9, ("80 /79", "61 136"), ("80 179", "61 136"))
        self.assertEqual({(61, 36), (6, 136)}, dream_park.value_readings("61 136"))
        self.assertEqual(set(), dream_park.value_readings("81079") | dream_park.value_readings("05179"))
        self.assertIsNone(dream_park.manage_emotions(Task().show(two_ways)))
        self.assertIsNone(dream_park.manage_emotions(Task().show(two_ways), 79))

    def test_a_manage_panel_splitting_two_ways_reads_at_the_target_the_header_asked_about(self):
        two_ways = edited(MANAGE_RANK9, ("80 /79", "61 136"), ("80 179", "61 136"))
        self.assertEqual(((61, 61, 61), 36), dream_park.manage_emotions(Task().show(two_ways), 36))
        self.assertEqual(((6, 6, 6), 136), dream_park.manage_emotions(Task().show(two_ways), 136))

    def test_one_offline_stretch_is_the_profit_rate_times_the_idle_time(self):
        self.assertEqual(89 * (7 * 3600 + 30 * 60), dream_park.offline_stretch(Task().show(MANAGE_RANK5)))
        self.assertEqual(91 * (7 * 3600 + 40 * 60), dream_park.offline_stretch(Task().show(MANAGE_RANK6)))
        self.assertIsNone(dream_park.offline_stretch(Task().show(tuple(box for box in MANAGE_RANK5 if box[0] != "89/s"))))


class TestRows(unittest.TestCase):

    def rows(self, screen):
        return [(ride.name, ride.level, ride.emotion, ride.action, ride.price) for ride in dream_park.facility_rows(Task().show(screen))]

    def test_the_top_of_the_list_shows_three_rides_with_buttons(self):
        """3: Top Spin's button is cut off at the bottom, so it is no row."""
        self.assertEqual([("Merry-Go-Round", 34, "Comfort", "upgrade", 4_650), ("Tagada", 29, "Happiness", "upgrade", 6_370),
                          ("Roller Coaster", 25, "Thrill", "upgrade", 3_070)], self.rows(FACILITIES))

    def test_rank_one_rows_read_with_the_bullet_as_zero_and_lv_in_capitals(self):
        self.assertEqual([("Merry-Go-Round", 7, "Comfort", "upgrade", 34), ("Tagada", 2, "Happiness", "upgrade", 24),
                          ("Roller Coaster", 8, "Thrill", "upgrade", 69)], self.rows(FACILITIES_RANK1))
        self.assertEqual([("Merry-Go-Round", 7, "Comfort", "upgrade", 34), ("Tagada", 8, "Happiness", "upgrade", 69),
                          ("Roller Coaster", 8, "Thrill", "upgrade", 69)], self.rows(FACILITIES_RANK1_LATER))

    def test_an_unbuilt_ride_reads_as_a_build_at_level_zero(self):
        self.assertEqual(("Top Spin", 0, "Thrill", "build", 55_440), self.rows(FACILITIES_TOP_SPIN_BUILD)[-1])
        self.assertEqual(("Top Spin", 1, "Thrill", "upgrade", 22), self.rows(FACILITIES_TOP_SPIN_BUILT)[-1])

    def test_locked_rides_and_a_button_without_its_name_are_no_rows(self):
        self.assertEqual([], self.rows(FACILITIES_LOCKED))
        self.assertEqual([], self.rows(FACILITIES_FLUNG))
        self.assertEqual([("Roller Coaster", 25, "Thrill", "upgrade", 3_070), ("Top Spin", 18, "Thrill", "upgrade", 2_190),
                          ("Drop Tower", 0, "Comfort", "build", 385_000)], self.rows(FACILITIES_DROP_TOWER))

    def test_a_price_that_does_not_read_or_is_missing_is_none(self):
        self.assertEqual(None, self.rows(edited(FACILITIES, ("6.37K", "6.3?K")))[1][4])
        self.assertEqual(None, self.rows(edited(FACILITIES, ("6.37K", None)))[1][4])


class TestChoice(unittest.TestCase):

    def choose(self, screen, emotions=None, stretch=None):
        task = Task().show(screen)
        emotions = emotions or dream_park.header_emotions(task)
        ride, reason = dream_park.choose(dream_park.facility_rows(task), emotions, dream_park.profit(task), stretch)
        return (ride.name, ride.action) if ride is not None else reason

    def test_a_newly_unlocked_ride_is_built_before_any_upgrade(self):
        """4: Top Spin's Build at 55.44K against a profit of 60.42K."""
        self.assertEqual(("Top Spin", "build"), self.choose(FACILITIES_TOP_SPIN_BUILD))

    def test_a_build_within_one_offline_stretch_is_saved_for(self):
        """4: Drop Tower at 385.00K, the profit 8.56K, one stretch about 2.4M: nothing is pressed."""
        stretch = 89 * (7 * 3600 + 30 * 60)
        self.assertEqual("saving for Drop Tower (385,000)", self.choose(FACILITIES_DROP_TOWER, stretch=stretch))
        self.assertTrue(self.choose(FACILITIES_TOP_SPIN_BUILD, stretch=stretch)[0] == "Top Spin")

    def test_a_build_beyond_one_stretch_is_left_and_the_upgrades_go_on(self):
        self.assertEqual("no Comfort or Happiness ride with a readable price in view", self.choose(FACILITIES_DROP_TOWER, stretch=100_000))
        self.assertEqual("no Comfort or Happiness ride with a readable price in view", self.choose(FACILITIES_DROP_TOWER))

    def test_the_emotion_furthest_below_the_target_wins_never_the_cheapest_ride_of_another(self):
        """4: Happiness 29 of 36 lags most, so Tagada at 6.37K, never Roller Coaster at 3.07K for Thrill at 61."""
        self.assertEqual(("Tagada", "upgrade"), self.choose(FACILITIES))

    def test_a_tie_takes_the_cheaper_ride(self):
        """After the rank up, Comfort and Happiness both 36 of 43: Merry-Go-Round at 6.69K before Tagada at 22.81K."""
        self.assertEqual(("Merry-Go-Round", "upgrade"), self.choose(FACILITIES_DONE, emotions=((61, 36, 36), 43)))

    def test_the_lagging_ride_costing_more_than_the_profit_ends_the_upgrades(self):
        """Happiness 36 of 43 lags most; Tagada at 22.81K against 5.67K. Merry-Go-Round, cheaper, is not lagging most."""
        self.assertEqual("the next upgrade, Tagada, costs more than the profit", self.choose(FACILITIES_RANK7))

    def test_with_every_emotion_at_its_target_the_cheapest_ride_of_all(self):
        self.assertEqual(("Roller Coaster", "upgrade"), self.choose(FACILITIES_DONE))

    def test_a_row_whose_price_does_not_read_is_never_chosen(self):
        self.assertEqual("no Happiness ride with a readable price in view", self.choose(edited(FACILITIES, ("6.37K", "6.3?K"))))
        build = dream_park.Ride("Top Spin", 0, "Thrill", "build", None, 10)
        self.assertEqual((build, None), dream_park.choose([build], None, 20))
        self.assertEqual("no ride with a readable price in view", dream_park.choose(
            [dream_park.Ride("Tagada", 3, "Happiness", "upgrade", None, None)], ((7, 7, 7), 7), 1_000)[1])

    def test_unread_profit_or_emotions_choose_nothing(self):
        self.assertEqual("the profit did not read", self.choose(edited(FACILITIES, ("99.21K", None))))
        task = Task().show(FACILITIES_RANK1)
        self.assertEqual((None, "the emotions did not read"), dream_park.choose(dream_park.facility_rows(task), None, 9_820))

    def test_with_no_ride_of_the_most_lagging_emotion_in_view_the_next_lagging_one_is_upgraded(self):
        """Happiness lags most, but neither of its rides is in view; Comfort lags next, and Drop Tower is its ride."""
        self.assertEqual(((61, 52, 50), 64), dream_park.header_emotions(Task().show(FACILITIES_STALL)))
        self.assertEqual(("Drop Tower", "upgrade"), self.choose(FACILITIES_STALL))

    def test_the_fallback_follows_the_lag_never_the_cheapest_ride(self):
        """Comfort, 12 short, comes before Thrill, 3 short, even with Drop Tower dearer than Top Spin at 2.19K."""
        self.assertEqual(("Drop Tower", "upgrade"), self.choose(edited(FACILITIES_STALL, ("25", "9.99K"))))
        self.assertEqual(("Top Spin", "upgrade"), self.choose(edited(FACILITIES_STALL, ("o Drop Tower", None))))

    def test_an_unread_price_of_a_lagging_emotion_ends_the_fallback_there(self):
        """Drop Tower's price does not read, so the choice stops at Comfort and never upgrades a Thrill ride."""
        self.assertEqual("no Comfort ride with a readable price in view", self.choose(edited(FACILITIES_STALL, ("25", "2?"))))

    def test_a_capped_lagging_ride_whose_price_does_not_read_still_lets_the_next_emotion_upgrade(self):
        """Tagada at Lv.50/50, its price unread: Happiness has nothing left to upgrade, so Comfort's Merry-Go-Round at 4.65K."""
        self.assertEqual(("Merry-Go-Round", "upgrade"), self.choose(edited(FACILITIES, ("Lv.29/50", "Lv.50/50"), ("6.37K", "6.3?K"))))

    def test_a_lagging_build_whose_price_does_not_read_ends_the_choice_there(self):
        """Comfort lags most and Drop Tower's Build does not read, so neither Happiness nor Thrill's Top Spin at 2.19K is upgraded."""
        self.assertEqual("no Comfort ride with a readable price in view",
                         self.choose(edited(FACILITIES_DROP_TOWER, ("385.00K", "385.0?K")), emotions=((60, 29, 36), 64)))
        self.assertEqual(("Top Spin", "upgrade"), self.choose(edited(FACILITIES_DROP_TOWER, ("o Drop Tower", None)), emotions=((60, 29, 36), 64)))

    def test_the_fallback_reaches_only_the_lagging_emotions(self):
        """Comfort and Happiness lag with nothing in view, and Thrill, past its target, is never upgraded for them."""
        self.assertEqual("no Comfort or Happiness ride with a readable price in view", self.choose(FACILITIES_DROP_TOWER))
        capped = [dream_park.Ride("Tagada", 50, "Happiness", "upgrade", None, 10), dream_park.Ride("Drop Tower", 50, "Comfort", "upgrade", None, 10)]
        self.assertEqual((None, "no Happiness or Comfort or Thrill ride with a readable price in view"),
                         dream_park.choose(capped, ((63, 52, 50), 64), 1_000))

    def test_a_ride_at_its_level_cap_is_never_chosen(self):
        capped = [dream_park.Ride("Merry-Go-Round", 50, "Comfort", "upgrade", None, 10)]
        self.assertEqual((None, "no ride with a readable price in view"), dream_park.choose(capped, ((61, 61, 61), 57), 1_000))


class TestRankUp(Park):

    def test_rank_up_is_found_on_whichever_card_it_is_drawn(self):
        for screen, x in ((RANK_UNEARNED, 0.152), (RANK3_READY, 0.402), (RANK4_READY, 0.507), (RANK_READY, 0.502), (RANK_AFTER, 0.503)):
            with self.subTest(x=x):
                box = dream_park.rank_up_button(Task().show(screen))
                self.assertAlmostEqual(x, daily.centre_of(box, WIDTH, HEIGHT)[0], delta=0.002)

    def test_only_the_blue_pill_is_live(self):
        for screen, frame, live in ((RANK3_READY, LIVE_RANK3, True), (RANK_READY, LIVE_RANK6, True), (RANK_UNEARNED, GREY_RANK1, False),
                                    (RANK_AFTER, GREY_AFTER, False), (RANK19_READY, FADING_RANK19, False), (RANK_READY, None, False)):
            with self.subTest(live=live, frame=frame is not None):
                box = dream_park.rank_up_button(Task().show(screen))
                self.assertEqual(live, dream_park.rank_up_live(frame, box, WIDTH, HEIGHT))

    def test_rank_18s_rank_up_is_pressed_on_its_blue_pill_and_never_grey_or_with_a_price(self):
        self.show(RANK18_READY, LIVE_RANK18)
        self.assertPressed(daily.RANK_UP)
        self.fresh()
        self.settled(RANK18_READY, GREY_AFTER)
        self.assertPressed(daily.RANK_CLOSE)
        for price in (("1,000", 0.502, 0.862), ("85.44M", 0.540, 0.900), ("x100", 0.470, 0.930), ("Crystals", 0.502, 0.862)):
            with self.subTest(price=price[0]):
                self.fresh()
                self.park()["emotions"] = ((216, 216, 214), 214)
                self.show(RANK18_READY + (price,), LIVE_RANK18)
                self.assertPressed(daily.RANK_CLOSE)
                self.assertEqual(214, self.park()["rank_checked"])
                self.assertEqual(0, self.task.disabled)

    def test_a_price_read_once_keeps_the_pill_unpressed_until_the_screen_is_reached_again(self):
        """The price is read, the X is pressed, and the next read misses the price: still the X. Once the Rank screen is
        left and reached again, a pill read with no price is pressed."""
        self.park()["emotions"] = ((216, 216, 214), 214)
        self.show(RANK18_READY + (("1,000", 0.502, 0.862),), LIVE_RANK18)
        self.tick(daily.NAV_WAIT + 1)
        self.show(RANK18_READY, LIVE_RANK18)
        self.assertPressed(daily.RANK_CLOSE, daily.RANK_CLOSE)
        self.assertEqual(1, sum("reads by its pill" in line for line in self.task.logged))
        self.tick(daily.NAV_WAIT)
        self.show(MANAGE_RANK17)
        self.tick(daily.NAV_WAIT)
        self.show(RANK18_READY, LIVE_RANK18)
        self.assertPressed(daily.RANK_CLOSE, daily.RANK_CLOSE, daily.PARK_OPERATE, daily.RANK_UP)

    def test_the_price_window_follows_the_pill(self):
        """A pill drawn at 0.865 instead of 0.900: a price 0.025-0.04 above it, or 0.065 below, gets the X."""
        texts = edited(RANK18_READY, ("Rank Up", None)) + (("Rank Up", 0.502, 0.865),)
        frame = rank_frame("dream_park_rank_up_live_rank18", (0.502, 0.865))
        self.show(texts, frame)
        self.assertEqual(1, len(self.task.clicks))
        self.assertTrue(self.pressed_at((0.502, 0.865)), self.task.clicks)
        for y in (0.827, 0.835, 0.840, 0.930):
            with self.subTest(y=y):
                self.fresh()
                self.show(texts + (("1,000", 0.502, y),), frame)
                self.assertPressed(daily.RANK_CLOSE)

    def test_a_number_beside_a_grey_pill_is_not_logged_as_a_price(self):
        """It still counts for the visit, since the pill could be one that has not finished fading in."""
        self.settled(RANK18_READY + (("1,000", 0.502, 0.862),), GREY_AFTER)
        self.assertPressed(daily.RANK_CLOSE)
        self.assertFalse(any("reads by its pill" in line or "reads on its pill" in line for line in self.task.logged), self.task.logged)
        self.assertTrue(self.park()["rank_priced"])

    def test_negative_control_without_the_price_check_a_priced_rank_up_is_pressed(self):
        """Proves the test above bites: with the price check gone, the blue pill under a price is pressed."""
        with mock.patch.object(daily, "rank_price", lambda task, button: None):
            self.show(RANK18_READY + (("1,000", 0.502, 0.862),), LIVE_RANK18)
        self.assertPressed(daily.RANK_UP)

    def test_a_live_rank_up_is_pressed_and_a_grey_one_closes_the_screen(self):
        self.show(RANK_READY, LIVE_RANK6)
        self.assertPressed(daily.RANK_UP)
        self.fresh()
        self.settled(RANK_UNEARNED, GREY_RANK1)
        self.assertPressed(daily.RANK_CLOSE)

    def test_the_grey_rank_up_left_after_a_rank_up_is_never_pressed(self):
        """The caption stays on the next card after a rank up."""
        self.park()["emotions"] = ((61, 36, 36), 36)
        self.settled(RANK_AFTER, GREY_AFTER)
        self.assertPressed(daily.RANK_CLOSE)
        self.assertEqual(36, self.park()["rank_checked"])

    def test_negative_control_without_the_colour_test_the_grey_rank_up_is_pressed(self):
        """Proves the test above bites: with the colour test gone, the grey caption after a rank up would be pressed again."""
        with mock.patch.object(dream_park, "rank_up_live", lambda frame, box, width, height: True):
            self.show(RANK_AFTER, GREY_AFTER)
        with self.assertRaises(AssertionError):
            self.assertPressed(daily.RANK_CLOSE)

    def test_rank_up_waits_for_its_result_then_retries_once_then_stops(self):
        self.task.show(RANK_READY, LIVE_RANK6)
        for _ in range(2 * daily.RANK_WAIT):
            run_pass(self.task)
            self.tick()
        self.assertPressed(daily.RANK_UP, daily.RANK_UP)
        self.assertTrue(run_pass(self.task))
        self.assertStopped("Rank Up was pressed 2 times")

    def test_the_result_is_closed_on_its_caption_and_counted(self):
        self.show(RANK_READY, LIVE_RANK6)
        self.tick()
        self.show(RANK_RESULT)
        self.assertPressed(daily.RANK_UP, daily.RANK_RESULT_CLOSE)
        self.assertEqual(1, self.park()["rank_ups"])
        for screen in (RANK2_RESULT, RANK4_RESULT):
            with self.subTest(screen=screen[-1][0]):
                self.fresh()
                self.show(screen)
                self.assertPressed(daily.RANK_RESULT_CLOSE)
                self.assertEqual(0, self.park()["rank_ups"])

    def test_closing_the_rank_screen_drops_the_rank_up_s_stamp(self):
        """Rank Up, nothing pressed while its wait runs, then the grey pill and the X: no Rank Up is left awaiting its outcome.
        Negative control: before the X the stamp is there and reads as one."""
        self.show(RANK_READY, LIVE_RANK6)
        self.assertIsNotNone(self.park()["rank_pressed"])
        self.assertEqual("a Rank Up awaits its outcome", daily.hard_stop_sign(self.task.show(())))
        for _ in range(daily.RANK_WAIT - 1):
            self.tick()
            self.show(RANK_AFTER, GREY_AFTER)
        self.assertPressed(daily.RANK_UP)
        self.tick()
        self.show(RANK_AFTER, GREY_AFTER)
        self.assertPressed(daily.RANK_UP, daily.RANK_CLOSE)
        self.assertIsNone(self.park()["rank_pressed"])
        self.assertIsNone(daily.hard_stop_sign(self.task.show(())))

    def test_a_rank_screen_after_the_x_presses_as_it_did_with_the_old_stamp(self):
        """Past `RANK_WAIT` a stamp holds nothing back, so a dropped one changes no press: a live pill is pressed, a grey one closes."""
        for stamp in ("dropped", "kept"):
            for screen, frame, target in ((RANK_READY, LIVE_RANK6, daily.RANK_UP), (RANK_AFTER, GREY_AFTER, daily.RANK_CLOSE)):
                with self.subTest(stamp=stamp, target=target):
                    self.fresh()
                    self.park()["rank_pressed"] = None if stamp == "dropped" else self.clock.now - daily.RANK_WAIT
                    self.show(screen, frame)
                    if target == daily.RANK_CLOSE:
                        self.tick(daily.SETTLE)
                        self.show(screen, frame)
                    self.assertPressed(target)

    def test_a_pill_still_fading_in_is_waited_for_and_pressed_once_it_is_blue(self):
        self.park()["emotions"] = ((240, 237, 236), 236)
        self.assertTrue(self.show(RANK19_READY, FADING_RANK19))
        self.assertEqual([], self.task.clicks)
        self.assertIsNone(self.park()["rank_checked"])
        self.tick()
        self.show(RANK19_READY, LIVE_RANK19)
        self.assertEqual(1, len(self.task.clicks))
        self.assertTrue(self.pressed_at((0.508, 0.902)), self.task.clicks)
        self.assertIsNotNone(self.park()["rank_pressed"])

    def test_a_pill_that_is_not_blue_closes_the_screen_only_once_it_has_shown_for_the_settle_time(self):
        for name, frame in (("grey", GREY_RANK19), ("pale", FADING_RANK19), ("no frame", None)):
            with self.subTest(pill=name):
                self.fresh()
                self.park()["emotions"] = ((240, 237, 236), 236)
                for _ in range(daily.SETTLE):
                    self.assertTrue(self.show(RANK19_READY, frame))
                    self.assertEqual([], self.task.clicks)
                    self.assertIsNone(self.park()["rank_checked"])
                    self.tick()
                self.show(RANK19_READY, frame)
                self.assertPressed(daily.RANK_CLOSE)
                self.assertEqual(236, self.park()["rank_checked"])

    def test_each_visit_to_the_screen_settles_afresh(self):
        self.settled(RANK19_READY, GREY_RANK19)
        self.tick(daily.NAV_WAIT)
        self.show(MANAGE_RANK17)
        self.tick(daily.NAV_WAIT)
        self.show(RANK19_READY, FADING_RANK19)
        self.assertPressed(daily.RANK_CLOSE, daily.PARK_RANK)
        self.tick()
        self.show(RANK19_READY, LIVE_RANK19)
        self.assertTrue(self.pressed_at((0.508, 0.902)), self.task.clicks)

    def test_a_price_read_while_the_pill_fades_in_blocks_the_press_for_the_visit(self):
        """The pale pill's frame reads a price and the blue one's misses it: the X, and one line that says why."""
        for price in (("1,000", 0.508, 0.864), ("x100", 0.470, 0.930), ("Crystals", 0.508, 0.864)):
            with self.subTest(price=price[0]):
                self.fresh()
                self.show(RANK19_READY + (price,), FADING_RANK19)
                self.assertEqual([], self.task.clicks)
                for _ in range(daily.NAV_WAIT + 1):
                    self.tick()
                    self.show(RANK19_READY, LIVE_RANK19)
                self.assertPressed(daily.RANK_CLOSE, daily.RANK_CLOSE)
                self.assertEqual(1, sum("reads by its pill" in line for line in self.task.logged), self.task.logged)

    def test_off_the_park_step_the_screen_closes_at_once(self):
        self.state()["steps"][daily.PARK] = daily.DONE
        self.show(RANK19_READY, FADING_RANK19)
        self.assertPressed(daily.RANK_CLOSE)


class TestManageAndFacilities(Park):

    def test_the_manage_panel_opens_the_rank_only_with_every_emotion_at_its_target(self):
        self.show(MANAGE)
        self.assertPressed(daily.PARK_RANK)
        self.assertEqual([5], self.park()["ranks"])
        self.task.clicks.clear()
        self.park()["rank_checked"] = 36
        self.tick(daily.NAV_WAIT)
        self.show(MANAGE)
        self.assertPressed(daily.PARK_OPERATE)
        self.fresh()
        self.show(MANAGE_RANK5)
        self.assertPressed(daily.PARK_OPERATE)
        self.assertEqual(89 * 27_000, self.park()["stretch"])

    def test_the_rules_of_good_order_get_cancel_never_confirm(self):
        for cancel in ("取消", "Cancel"):
            with self.subTest(cancel=cancel):
                self.fresh()
                self.show(edited(RULES, ("取消", cancel)))
                self.assertPressed(daily.RULES_CANCEL)
                self.assertParkNothingForbidden()

    def test_one_upgrade_per_pass_on_the_lagging_ride_then_waits_for_its_level(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES)
        self.assertPressed(daily.UPGRADE)
        self.tick()
        self.show(FACILITIES)
        self.assertEqual(1, len(self.task.clicks))
        self.tick()
        self.show(edited(FACILITIES, ("Lv.29/50", "Lv.30/50"), ("29/36", "30/36"), ("99.21K", "93.72K"), ("6.37K", "7.64K")))
        self.assertPressed(daily.UPGRADE, daily.UPGRADE)
        self.assertEqual(2, self.park()["upgrades"])
        self.assertParkNothingForbidden()

    def test_two_presses_without_a_level_rise_stop(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.task.show(FACILITIES)
        for _ in range(2 * daily.UPGRADE_WAIT + 1):
            run_pass(self.task)
            self.tick()
        self.assertPressed(daily.UPGRADE, daily.UPGRADE)
        self.assertStopped("did not take two presses on Tagada")

    def test_negative_control_without_the_level_check_the_presses_go_on(self):
        """Proves the test above bites."""
        self.park()["phase"] = daily.TO_OPERATE
        self.task.show(FACILITIES)
        with mock.patch.object(daily, "ride_risen", lambda task, rows: None):
            for _ in range(2 * daily.UPGRADE_WAIT + 1):
                run_pass(self.task)
                self.tick()
        self.assertEqual(0, self.task.disabled)
        self.assertGreater(len(self.task.clicks), 2)

    def test_a_price_reading_as_crystals_stops_daily(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.show(edited(FACILITIES, ("6.37K", "30 Crystals")))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Dream Park price reads '30 Crystals'")

    def test_a_crystal_or_money_box_anywhere_in_a_rows_price_column_stops_daily(self):
        """Right of Tagada's price, left of it, and on its emotion line between the name and the button: OCR's order on a
        line decides nothing."""
        cases = {"Crystal right of the price": ("Crystal", 0.975, 0.632), "money right of the price": ("US$4.99", 0.975, 0.632),
                 "Crystal left of the price": ("Crystal", 0.900, 0.632), "Crystal between name and button": ("Crystal", 0.950, 0.580),
                 "Crystal on the name line": ("Crystal", 0.975, 0.530)}
        for name, box in cases.items():
            with self.subTest(name):
                self.fresh()
                self.park()["phase"] = daily.TO_OPERATE
                self.show(FACILITIES + (box,))
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"a Dream Park price reads {box[0]!r}")

    def test_a_clean_list_still_upgrades_with_every_box_in_its_price_columns_read(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES)
        self.assertPressed(daily.UPGRADE)
        self.assertEqual(0, self.task.disabled)
        tagada = dream_park.facility_rows(Task().show(FACILITIES))[1]
        self.assertEqual(["Lv.29/50", "+23/4s", "6.37K"], [box.name for box in tagada.price_column])

    def test_negative_control_without_the_price_check_crystals_go_unremarked(self):
        """Proves the test above bites. The Crystal price still reads as no park number, so it is not pressed either way."""
        self.park()["phase"] = daily.TO_OPERATE
        with mock.patch.object(daily, "refused", lambda text: None):
            self.show(edited(FACILITIES, ("6.37K", "30 Crystals")))
        self.assertEqual(0, self.task.disabled)
        self.assertFalse(self.pressed_at(POINTS[daily.UPGRADE]))

    def test_an_unread_price_is_never_pressed(self):
        """8: Tagada is the lagging ride, but its price does not read; the visit leaves the list instead."""
        self.park()["phase"] = daily.TO_OPERATE
        self.settled(edited(FACILITIES, ("6.37K", "6.3?K")))
        self.assertPressed(daily.PANEL_CLOSE)
        self.assertEqual("no Happiness ride with a readable price in view", self.park()["note"])

    def test_negative_control_with_a_lenient_price_reader_the_unread_price_is_pressed(self):
        """Proves the test above bites."""
        self.park()["phase"] = daily.TO_OPERATE
        original = dream_park.parse_number
        with mock.patch.object(dream_park, "parse_number", lambda text: original(text) if original(text) is not None else 0.0):
            self.show(edited(FACILITIES, ("6.37K", "6.3?K")))
        self.assertTrue(self.pressed_at(POINTS[daily.UPGRADE]))

    def test_every_emotion_at_its_target_goes_to_the_rank_first_and_once_tried_keeps_the_profit(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_DONE)
        self.assertPressed(daily.PARK_MANAGE)
        self.assertEqual(daily.TO_MANAGE, self.park()["phase"])
        self.task.clicks.clear()
        self.park()["phase"], self.park()["rank_checked"] = daily.TO_OPERATE, 36
        self.show(FACILITIES_DONE)
        self.assertPressed(daily.PANEL_CLOSE)
        self.assertEqual(0, self.park()["upgrades"])
        self.assertIn("Rank target 36, but its Rank Up was not taken", self.park()["note"])

    def test_an_unreadable_manage_panel_counts_the_header_target_as_tried_so_the_visit_does_not_shuttle(self):
        """The header reads every emotion at 36, the panel's values do not read: one trip to Manage, then the upgrades."""
        garbled = edited(MANAGE, ("61/36", "817"))
        self.park()["phase"] = daily.TO_OPERATE
        self.skill_trip_made()
        self.run_screens([FACILITIES_DONE] + [garbled] * (daily.SETTLE + 1) + [FACILITIES_DONE])
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_OPERATE, daily.PANEL_CLOSE)
        self.assertFalse(self.pressed_at(POINTS[daily.PARK_RANK]))
        self.assertEqual(36, self.park()["rank_checked"])
        self.assertEqual(0, self.task.disabled)

    def test_the_shuttle_between_facilities_and_an_unreadable_manage_panel_is_bounded(self):
        """Following each press to the screen it leads to for a whole visit's time: one round trip, never the overtime stop."""
        garbled = edited(MANAGE, ("61/36", "817"))
        self.park()["phase"] = daily.TO_OPERATE
        screen = FACILITIES_DONE
        for _ in range(daily.PARK_SECONDS):
            before = len(self.task.clicks)
            self.show(screen)
            self.tick()
            if len(self.task.clicks) > before:
                last = self.task.clicks[-1]
                if last == POINTS[daily.PARK_MANAGE]:
                    screen = garbled
                elif last == POINTS[daily.PARK_OPERATE]:
                    screen = FACILITIES_DONE
                else:
                    break
        navigation = [click for click in self.task.clicks if click in (POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE])]
        self.assertEqual(2, len(navigation), self.task.clicks)
        self.assertNotIn("ran for", " ".join(self.task.notifications))

    def test_a_manage_panel_reading_an_emotion_below_the_headers_target_gets_one_trip_then_the_upgrades(self):
        """The header reads every emotion at 36, the panel reads Happiness 35 of 36: each would send the visit to the other
        for good, so the header's target gets one trip, Rank Up stays shut and the upgrades go on."""
        below = tuple(("35/36", x, y) if name == "36 /36" and abs(y - 0.809) < 0.005 else (name, x, y) for name, x, y in MANAGE)
        self.assertEqual(((61, 36, 35), 36), dream_park.manage_emotions(Task().show(below)))
        self.park()["phase"] = daily.TO_OPERATE
        self.skill_trip_made()
        screen = FACILITIES_DONE
        for _ in range(daily.PARK_SECONDS):
            before = len(self.task.clicks)
            self.show(screen)
            self.tick()
            if len(self.task.clicks) > before:
                last = self.task.clicks[-1]
                if last == POINTS[daily.PARK_MANAGE]:
                    screen = below
                elif last == POINTS[daily.PARK_OPERATE]:
                    screen = FACILITIES_DONE
                else:
                    break
        self.assertEqual(3, len(self.task.clicks), self.task.clicks)
        self.assertEqual([POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE]], self.task.clicks[:2])
        self.assertAlmostEqual(0.812, self.task.clicks[2][1], delta=0.005)
        self.assertFalse(self.pressed_at(POINTS[daily.PARK_RANK]))
        self.assertEqual(0, self.task.disabled)
        self.assertNotIn("ran for", " ".join(self.task.notifications))

    def test_a_new_header_target_still_gets_its_own_trip_to_the_manage_panel(self):
        self.park()["phase"], self.park()["rank_sent"] = daily.TO_OPERATE, {29}
        self.show(FACILITIES_DONE)
        self.assertPressed(daily.PARK_MANAGE)
        self.assertEqual({29, 36}, self.park()["rank_sent"])

    def follow(self, lists, manage):
        """Follow each press to the screen it leads to for a whole visit's time, until a press that is no navigation.

        Args:
            lists: The Facilities screens the visit comes back to from Operate, in turn and round again.
            manage: The Manage panel a press on Manage opens.

        Returns:
            The navigation presses, Manage and Operate, before the first other press.
        """
        self.park()["phase"] = daily.TO_OPERATE
        self.skill_trip_made()
        returns, screen = 0, lists[0]
        for _ in range(daily.PARK_SECONDS):
            before = len(self.task.clicks)
            self.show(screen)
            self.tick()
            if len(self.task.clicks) > before:
                last = self.task.clicks[-1]
                if last == POINTS[daily.PARK_MANAGE]:
                    screen = manage
                elif last == POINTS[daily.PARK_OPERATE]:
                    returns += 1
                    screen = lists[returns % len(lists)]
                else:
                    break
        return [click for click in self.task.clicks if click in (POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE])]

    def test_a_header_reading_two_targets_by_turns_gets_one_trip_for_each_then_the_upgrades(self):
        """The header reads 36 and 35 on alternate returns, the panel reads Happiness and Comfort below 36: two trips, never
        the overtime stop, and Rank Up stays shut."""
        header_35 = edited(FACILITIES_DONE, ("61/36", "61/35"), ("36/36", "36/35"), ("36 /36", "36 /35"))
        self.assertEqual(((61, 36, 36), 35), dream_park.header_emotions(Task().show(header_35)))
        below = tuple(("35/36", x, y) if name == "36 /36" else (name, x, y) for name, x, y in MANAGE)
        self.assertEqual(((61, 35, 35), 36), dream_park.manage_emotions(Task().show(below)))
        navigation = self.follow([FACILITIES_DONE, header_35], below)
        self.assertEqual([POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE]] * 2, navigation, self.task.clicks)
        self.assertEqual(5, len(self.task.clicks), self.task.clicks)
        self.assertAlmostEqual(0.812, self.task.clicks[4][1], delta=0.005)
        self.assertEqual({35, 36}, self.park()["rank_sent"])
        self.assertFalse(self.pressed_at(POINTS[daily.PARK_RANK]))
        self.assertEqual(0, self.task.disabled)
        self.assertNotIn("ran for", " ".join(self.task.notifications))

    def test_a_header_reading_two_targets_by_turns_with_an_unreadable_manage_panel_gets_one_trip_for_each(self):
        header_35 = edited(FACILITIES_DONE, ("61/36", "61/35"), ("36/36", "36/35"), ("36 /36", "36 /35"))
        garbled = edited(MANAGE, ("61/36", "817"))
        navigation = self.follow([FACILITIES_DONE, header_35], garbled)
        self.assertEqual([POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE]] * 2, navigation, self.task.clicks)
        self.assertEqual(5, len(self.task.clicks), self.task.clicks)
        self.assertFalse(self.pressed_at(POINTS[daily.PARK_RANK]))
        self.assertEqual(0, self.task.disabled)
        self.assertNotIn("ran for", " ".join(self.task.notifications))

    def test_a_readable_manage_panel_at_its_target_still_opens_the_rank_after_other_targets_were_sent(self):
        self.park()["phase"], self.park()["rank_sent"] = daily.TO_OPERATE, {35}
        self.show(FACILITIES_DONE)
        self.assertPressed(daily.PARK_MANAGE)
        self.tick(daily.NAV_WAIT)
        self.show(MANAGE)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_RANK)
        self.assertEqual({35, 36}, self.park()["rank_sent"])

    def test_a_manage_panel_with_a_slash_read_as_1_still_opens_the_rank_and_presses_rank_up(self):
        """At Rank 9: the header, `80 179` among its boxes, sends the visit to Manage for 79; the panel reads `80 179`
        for Comfort, and the Rank and its Rank Up are pressed."""
        self.assertEqual(((80, 80, 80), 79), dream_park.header_emotions(Task().show(FACILITIES_RANK9_SLASH)))
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_RANK9_SLASH)
        self.assertPressed(daily.PARK_MANAGE)
        self.tick(daily.NAV_WAIT)
        self.show(MANAGE_RANK9)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_RANK)
        self.assertEqual([9], self.park()["ranks"])
        self.tick(daily.NAV_WAIT)
        self.show(RANK8_READY, LIVE_RANK8)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_RANK, daily.RANK_UP)
        self.assertEqual(0, self.park()["upgrades"])
        self.assertParkNothingForbidden()

    def test_a_manage_panel_with_a_slash_read_as_a_bar_opens_the_rank_and_presses_rank_up(self):
        """Rank 17, every emotion at 214 with Happiness read `214 |214`: on the visit's first Manage read and on the
        trip the header sent for 214, the panel opens the Rank, and Rank 18's Rank Up is pressed."""
        for name, wanted in (("first read", None), ("sent by the header", 214)):
            with self.subTest(name):
                self.fresh()
                self.park()["phase"], self.park()["rank_wanted"] = daily.TO_MANAGE, wanted
                if wanted is not None:
                    self.park()["rank_sent"].add(wanted)
                self.show(MANAGE_RANK17)
                self.assertPressed(daily.PARK_RANK)
                self.assertEqual(((216, 216, 214), 214), self.park()["emotions"])
                self.assertEqual([17], self.park()["ranks"])
                self.tick(daily.NAV_WAIT)
                self.show(RANK18_READY, LIVE_RANK18)
                self.assertPressed(daily.PARK_RANK, daily.RANK_UP)
                self.assertEqual(0, self.park()["upgrades"])
                self.assertParkNothingForbidden()

    def test_the_header_target_settles_a_manage_panel_that_splits_two_ways(self):
        """Every box reads `61 136`: 61 of 36 or 6 of 136. The header asked about 36, so the panel reads 61 of 36."""
        two_ways = edited(MANAGE, ("61/36", "61 136"), ("36 /36", "61 136"))
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_DONE)
        self.tick(daily.NAV_WAIT)
        self.show(two_ways)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_RANK)
        self.assertEqual(((61, 61, 61), 36), self.park()["emotions"])

    def test_an_unconfirmed_rank_up_at_a_met_target_leaves_the_list_with_the_profit_kept(self):
        """Every emotion at 80 of 79, the trip to Manage for 79 spent without a rank up. Nothing is upgraded or built,
        and the finish line says why."""
        for name, screen in (("clean header", FACILITIES_RANK9), ("slash read as 1", FACILITIES_RANK9_SLASH)):
            with self.subTest(name):
                self.fresh()
                self.park()["phase"], self.park()["rank_sent"] = daily.TO_OPERATE, {79}
                self.settled(screen)
                self.assertPressed(daily.PANEL_CLOSE)
                self.assertEqual((0, daily.TO_LEAVE), (self.park()["upgrades"], self.park()["phase"]))
                self.assertIn("every emotion is at Rank target 79, but its Rank Up was not taken, so the profit is kept for the next"
                              " Rank's ride; check the park's Rank screen if this repeats)", daily.park_summary(self.park()))

    def test_the_visit_with_an_unreadable_manage_panel_at_a_met_target_keeps_the_profit(self):
        """A panel that does not read at all: one trip to Manage, back to Operate, then the list is left."""
        garbled = edited(MANAGE_RANK9, ("80 179", "8O l79"))
        self.assertIsNone(dream_park.manage_emotions(Task().show(garbled), 79))
        navigation = self.follow([FACILITIES_RANK9_SLASH], garbled)
        self.assertEqual([POINTS[daily.PARK_MANAGE], POINTS[daily.PARK_OPERATE]], navigation, self.task.clicks)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_OPERATE, daily.PANEL_CLOSE)
        self.assertEqual(0, self.park()["upgrades"])
        self.assertEqual(0, self.task.disabled)

    def test_a_manage_panel_met_at_another_target_keeps_the_upgrades(self):
        """The header reads every emotion at 80 of 79, the panel every one at 80 of 64: the panel's target is not the one
        the header sent the visit for, so the header's 79 is no Rank Up left untaken, and the upgrades go on."""
        other = tuple(("80/64", x, y) if x > 0.9 and 0.6 < y < 0.85 else (name, x, y) for name, x, y in MANAGE_RANK9)
        self.assertEqual(((80, 80, 80), 64), dream_park.manage_emotions(Task().show(other), 79))
        self.park()["phase"], self.park()["rank_checked"] = daily.TO_OPERATE, 64
        self.skill_trip_made()
        self.show(FACILITIES_RANK9_SLASH)
        self.tick(daily.NAV_WAIT)
        self.show(other)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_OPERATE)
        self.assertEqual({79}, self.park()["rank_unmet"])
        self.tick(daily.NAV_WAIT)
        self.task.clicks.clear()
        self.show(FACILITIES_RANK9_SLASH)
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertEqual(1, self.park()["upgrades"])
        self.assertIsNone(self.park()["note"])

    def test_below_the_target_the_lagging_emotion_still_gets_its_upgrade(self):
        """023: Happiness at 74 of 79 after the trip for 79 was spent: Special Guest, the Happiness ride, is upgraded."""
        self.assertEqual(((80, 80, 74), 79), dream_park.header_emotions(Task().show(FACILITIES_RANK9_LAGS)))
        self.park()["phase"], self.park()["rank_sent"] = daily.TO_OPERATE, {79}
        self.show(FACILITIES_RANK9_LAGS)
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertAlmostEqual(0.847, self.task.clicks[0][1], delta=0.005)
        self.assertEqual(1, self.park()["upgrades"])
        self.assertIsNone(self.park()["note"])

    def test_after_a_rank_up_the_target_just_taken_keeps_no_profit(self):
        """The rank up to Rank 6 counted, then a list whose header does not read: the panel's last reading, every emotion
        at 36, is the target just taken, so the upgrades go on."""
        self.park()["emotions"] = ((61, 36, 36), 36)
        self.show(RANK_READY, LIVE_RANK6)
        self.tick()
        self.show(RANK_RESULT)
        self.assertEqual((1, {36}), (self.park()["rank_ups"], self.park()["ranked"]))
        self.task.clicks.clear()
        self.park()["phase"], self.park()["rank_checked"] = daily.TO_OPERATE, 36
        headless = tuple(box for box in FACILITIES_DONE if not (box[1] >= 0.64 and 0.085 <= box[2] <= 0.118))
        self.assertIsNone(dream_park.header_emotions(Task().show(headless)))
        self.show(headless)
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertEqual(1, self.park()["upgrades"])

    def test_a_crystal_or_money_box_anywhere_on_the_lists_side_stops_daily_with_nothing_pressed(self):
        """Left of the price column in Tagada's rows, and in the gaps between rows that belong to no row."""
        cases = {"Crystal by Tagada's emotion line": ("Crystal", 0.750, 0.600), "Crystal by Tagada's button": ("Crystal", 0.850, 0.632),
                 "money by Tagada's name": ("US$4.99", 0.720, 0.530), "Crystal between Tagada and Roller Coaster": ("Crystal", 0.800, 0.670),
                 "Crystal in the price column between rows": ("Crystal", 0.950, 0.670), "Crystal at the list's top": ("Crystal", 0.700, 0.300)}
        for name, box in cases.items():
            with self.subTest(name):
                self.fresh()
                self.park()["phase"] = daily.TO_OPERATE
                self.show(FACILITIES + (box,))
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"the Dream Park list reads {box[0]!r}")

    def test_negative_control_without_the_list_check_a_crystal_between_rows_goes_unremarked(self):
        """Proves the test above bites: the row checks alone press Tagada's Upgrade."""
        self.park()["phase"] = daily.TO_OPERATE
        with mock.patch.object(dream_park, "list_side", lambda task: []):
            self.show(FACILITIES + (("Crystal", 0.800, 0.670),))
        self.assertPressed(daily.UPGRADE)
        self.assertEqual(0, self.task.disabled)

    def test_no_box_on_the_lists_side_of_any_captured_facilities_screen_is_refused(self):
        screens = {"FACILITIES": FACILITIES, "FACILITIES_DONE": FACILITIES_DONE, "FACILITIES_RANK7": FACILITIES_RANK7,
                   "FACILITIES_FLUNG": FACILITIES_FLUNG, "FACILITIES_RANK1": FACILITIES_RANK1, "FACILITIES_RANK1_LATER": FACILITIES_RANK1_LATER,
                   "FACILITIES_TOP_SPIN_BUILD": FACILITIES_TOP_SPIN_BUILD, "FACILITIES_TOP_SPIN_BUILT": FACILITIES_TOP_SPIN_BUILT,
                   "FACILITIES_LOCKED": FACILITIES_LOCKED, "FACILITIES_DROP_TOWER": FACILITIES_DROP_TOWER}
        for name, screen in screens.items():
            with self.subTest(name):
                side = dream_park.list_side(Task().show(screen))
                self.assertGreater(len(side), 10)
                self.assertEqual([], [box.name for box in side if daily.refused(box.name)])

    def test_a_garbled_header_falls_back_to_the_manage_read_until_the_first_upgrade(self):
        self.park()["phase"], self.park()["emotions"] = daily.TO_OPERATE, ((8, 7, 2), 7)
        self.show(FACILITIES_RANK1)
        self.assertEqual(1, len(self.task.clicks))
        self.assertAlmostEqual(0.634, self.task.clicks[0][1], delta=0.005)
        self.tick(daily.UPGRADE_WAIT)
        rose = tuple(("LV.3/50", x, y) if name == "LV.2/50" else (name, x, y) for name, x, y in FACILITIES_RANK1)
        self.show(rose)
        self.assertEqual("the emotions did not read", self.park()["note"])

    def test_a_capped_lagging_emotion_hands_the_upgrade_to_the_next_one(self):
        """The list that stalled the park every day: Drop Tower's Upgrade is pressed instead of the visit leaving with nothing spent."""
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_STALL)
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertTrue(self.pressed_at(DROP_TOWER_UPGRADE))
        self.assertEqual(("Drop Tower", 1), self.park()["pending"][:2])
        self.assertEqual(1, self.park()["upgrades"])
        self.assertNothingForbidden()

    def test_a_list_still_drawing_is_waited_on_before_the_visit_leaves_it(self):
        self.park()["phase"] = daily.TO_OPERATE
        bare = tuple(box for box in FACILITIES if box[1] < 0.70 or box[0] in ("Facilities", "Press and hold the button to upgrade quickly."))
        self.show(bare)
        self.assertEqual([], self.task.clicks)
        self.tick(daily.SETTLE)
        self.show(bare)
        self.assertPressed(daily.PANEL_CLOSE)

    def test_the_visit_stops_upgrading_at_its_cap(self):
        self.park()["phase"], self.park()["upgrades"] = daily.TO_OPERATE, daily.UPGRADE_CAP
        self.show(FACILITIES)
        self.assertPressed(daily.PANEL_CLOSE)
        self.assertIn("200 upgrades", self.park()["note"])

    def test_a_build_is_pressed_and_its_level_rise_awaited(self):
        """Once Top Spin shows Lv.1 the visit goes on: Comfort and Happiness lag, and Tagada at 3.69K is the one in view."""
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_TOP_SPIN_BUILD)
        self.assertPressed(daily.BUILD)
        self.tick()
        self.show(FACILITIES_TOP_SPIN_BUILT)
        self.assertEqual(["Top Spin"], self.park()["builds"])
        self.assertEqual(0, self.park()["no_rise"]["Top Spin"])
        self.assertEqual(("Tagada", 26), self.park()["pending"][:2])
        self.assertAlmostEqual(0.493, self.task.clicks[1][1], delta=0.005)

    def test_a_build_retried_after_no_rise_is_named_once_and_only_once_it_rises(self):
        self.park()["phase"] = daily.TO_OPERATE
        self.show(FACILITIES_TOP_SPIN_BUILD)
        self.assertPressed(daily.BUILD)
        self.assertEqual([], self.park()["builds"])
        self.tick(daily.UPGRADE_WAIT)
        self.show(FACILITIES_TOP_SPIN_BUILD)
        self.assertPressed(daily.BUILD, daily.BUILD)
        self.assertEqual(1, self.park()["no_rise"]["Top Spin"])
        self.assertEqual([], self.park()["builds"])
        self.tick()
        self.show(FACILITIES_TOP_SPIN_BUILT)
        self.assertEqual(["Top Spin"], self.park()["builds"])
        self.assertEqual(1, daily.park_summary(self.park()).count("Top Spin"))

    def test_the_park_view_opens_manage_first_then_operate_then_leaves(self):
        self.show(PARK_VIEW)
        self.assertPressed(daily.PARK_MANAGE)
        self.tick(daily.NAV_WAIT)
        self.park()["phase"] = daily.TO_OPERATE
        self.show(PARK_VIEW)
        self.tick(daily.NAV_WAIT)
        self.park()["phase"] = daily.TO_LEAVE
        self.show(PARK_VIEW)
        self.assertPressed(daily.PARK_MANAGE, daily.PARK_OPERATE, daily.PARK_LEAVE)

    def test_a_park_press_is_not_repeated_while_its_screen_may_still_change(self):
        """A second Operate on the open panel would close it."""
        self.show(PARK_VIEW)
        for _ in range(daily.NAV_WAIT - 1):
            self.tick()
            self.show(PARK_VIEW)
        self.assertPressed(daily.PARK_MANAGE)

    def test_a_story_the_step_does_not_know_stops_daily_with_nothing_pressed(self):
        for _ in range(daily.UNKNOWN_SECONDS):
            self.show(STORY)
            self.tick()
        self.show(STORY)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Daily does not know this screen")


class TestProfitReport(Park):

    def test_the_report_is_closed_on_its_caption_then_the_park_view_opens_manage(self):
        self.show(PROFIT_REPORT)
        self.tick()
        self.show(PROFIT_CLOSED)
        self.assertPressed(daily.PROFIT_CLOSE, daily.PARK_MANAGE)
        self.assertParkNothingForbidden()

    def test_a_report_the_tap_did_not_close_is_tapped_again_once_it_has_had_time(self):
        for _ in range(daily.NAV_WAIT + 1):
            self.show(PROFIT_REPORT)
            self.tick()
        self.assertPressed(daily.PROFIT_CLOSE, daily.PROFIT_CLOSE)

    def test_the_report_needs_its_title_and_its_caption(self):
        """Items Obtained and the Rank result draw the same caption at the same place."""
        self.assertFalse(daily.handle_daily_profit_report(self.task.show(ITEMS)))
        self.assertFalse(daily.handle_daily_profit_report(self.task.show(RANK8_RESULT)))
        self.assertFalse(daily.handle_daily_profit_report(self.task.show(edited(PROFIT_REPORT, ('点击屏幕关闭窗口', None)))))
        self.assertEqual([], self.task.clicks)


class TestParkStory(Park):
    """The Rank 8 Rank Up plays a story before its result: Skip on the bar, the box ticked, then 确认."""

    def rank_up(self):
        """Press Rank Up on the blue pill, as the story's Rank Up was pressed."""
        self.show(RANK_READY, LIVE_RANK6)
        self.tick()

    def test_a_rank_up_story_is_skipped_with_the_box_ticked_and_the_rank_up_counted(self):
        self.rank_up()
        self.run_screens([(STORY_RANK8, STORY_BAR), (SKIP_UNTICKED, BOX_UNTICKED), (SKIP_TICKED, BOX_TICKED), RANK8_RESULT])
        self.assertPressed(daily.RANK_UP, daily.STORY_SKIP, daily.SKIP_TICK, daily.SKIP_CONFIRM, daily.RANK_RESULT_CLOSE)
        self.assertEqual(1, self.park()["rank_ups"])
        self.assertNothingForbidden()
        self.assertEqual(0, self.task.disabled)

    def test_a_box_already_ticked_or_not_read_gets_the_confirm_alone(self):
        for frame in (BOX_TICKED, None):
            with self.subTest(frame="ticked" if frame is not None else "no capture"):
                self.fresh()
                self.rank_up()
                self.show(SKIP_TICKED, frame)
                self.assertPressed(daily.RANK_UP, daily.SKIP_CONFIRM)

    def test_a_tick_that_did_not_take_is_waited_on_then_the_story_skipped_unticked(self):
        self.rank_up()
        for _ in range(daily.NAV_WAIT):
            self.show(SKIP_UNTICKED, BOX_UNTICKED)
            self.tick()
        self.assertPressed(daily.RANK_UP, daily.SKIP_TICK)
        self.show(SKIP_UNTICKED, BOX_UNTICKED)
        self.assertPressed(daily.RANK_UP, daily.SKIP_TICK, daily.SKIP_CONFIRM)
        self.assertEqual(0, self.task.disabled)

    def test_the_box_is_tapped_once_a_run(self):
        self.rank_up()
        self.run_screens([(SKIP_UNTICKED, BOX_UNTICKED), (SKIP_TICKED, BOX_TICKED), RANK8_RESULT, (STORY_RANK8, STORY_BAR)]
                         + [(SKIP_UNTICKED, BOX_UNTICKED)])
        self.assertPressed(daily.RANK_UP, daily.SKIP_TICK, daily.SKIP_CONFIRM, daily.RANK_RESULT_CLOSE, daily.STORY_SKIP, daily.SKIP_CONFIRM)

    def test_a_story_outside_the_park_visit_gets_no_skip(self):
        """Before the park is entered, on the mail step and once the visit is over, a story is a screen Daily does not know."""
        cases = {"before the park": lambda: None, "mail step": lambda: self.state()["steps"].update(mail=daily.PENDING),
                 "visit over": lambda: (self.show(PARK_VIEW), self.tick(), daily.end_park(self.task))}
        for name, setup in cases.items():
            with self.subTest(case=name):
                self.fresh()
                setup()
                clicks = list(self.task.clicks)
                self.assertFalse(daily.handle_daily_park_story(self.task.show(STORY_RANK8, STORY_BAR)))
                self.assertFalse(daily.handle_daily_skip_dialog(self.task.show(SKIP_UNTICKED, BOX_UNTICKED)))
                self.assertEqual(clicks, self.task.clicks)

    def test_the_story_bar_needs_its_skip_icon(self):
        """The dialogue's text alone is no story bar, nor is any park screen's top-right corner."""
        self.rank_up()
        self.assertFalse(daily.handle_daily_park_story(self.task.show(STORY_RANK8)))
        self.assertFalse(daily.handle_daily_park_story(self.task.show(STORY_RANK8, BOX_UNTICKED)))
        self.assertPressed(daily.RANK_UP)

    def test_the_dialog_needs_its_title_label_and_both_buttons(self):
        """The paid Rescue dialog and the Rules of Good Order draw 确认 at the same place."""
        self.rank_up()
        screens = {"no title": edited(SKIP_UNTICKED, ('Do you want to skip this story?', None)),
                   "no label": edited(SKIP_UNTICKED, ('Do not show until next login', None)),
                   "no 取消": edited(SKIP_UNTICKED, ('取消', None)), "rules": RULES}
        for name, screen in screens.items():
            with self.subTest(screen=name):
                self.assertFalse(daily.handle_daily_skip_dialog(self.task.show(screen, BOX_UNTICKED)))
        self.assertPressed(daily.RANK_UP)


class TestAchievements(Park):

    def test_the_ready_ring_is_found_and_grey_rows_are_not(self):
        self.assertEqual([(0.722, ROWS[0])], [(x, round(y, 3)) for x, y in dream_park.ready_claims(Task().show(CHRONICLES_READY), FIRST_READY)])
        self.assertEqual([], dream_park.ready_claims(Task().show(CHRONICLES_READY), NONE_READY))
        self.assertEqual([], dream_park.ready_claims(Task().show(CHRONICLES), NONE_READY))
        self.assertEqual([], dream_park.ready_claims(Task().show(MANAGEMENT), NONE_READY))
        self.assertEqual([], dream_park.ready_claims(Task().show(CHRONICLES_READY), None))

    def test_a_claimed_row_carries_no_text_and_is_never_pressed(self):
        """A claimed row shows only `1/1` and a check, so readiness is the orange ring, never a missing `Claimed`."""
        task = Task().show(CHRONICLES_SCROLLED)
        frame = claim_frame(*((False, y) for y in (0.094, 0.247, 0.400, 0.552, 0.704)))
        patch = cv2.imread(str(REPO_ROOT / "tests" / "images" / "dream_park_claim_done.png"))
        frame[int(0.828 * HEIGHT):int(0.828 * HEIGHT) + patch.shape[0], int(0.700 * WIDTH):int(0.700 * WIDTH) + patch.shape[1]] = patch
        self.assertEqual([], dream_park.ready_claims(task, frame))
        self.settled(CHRONICLES_SCROLLED, frame)
        self.assertPressed(daily.MANAGEMENT_TAB)

    def test_a_ready_ring_is_pressed_items_obtained_closed_and_the_claim_counted(self):
        self.settled(CHRONICLES_READY, FIRST_READY)
        self.assertPressed(daily.CLAIM)
        self.tick()
        self.show(ITEMS)
        self.assertPressed(daily.CLAIM, daily.ITEMS_CLOSE)
        self.assertEqual(1, self.park()["claims"])
        self.assertParkNothingForbidden()

    def test_both_tabs_are_checked_then_the_page_is_left_with_no_grey_row_pressed(self):
        self.run_screens([(CHRONICLES, NONE_READY)] * (daily.SETTLE + 1) + [(MANAGEMENT, NONE_READY)] * (daily.NAV_WAIT + 1))
        self.assertPressed(daily.MANAGEMENT_TAB, daily.ACHIEVEMENTS_LEAVE)
        self.assertTrue(self.park()["claims_done"])

    def test_two_claims_that_open_nothing_stop(self):
        self.task.show(CHRONICLES_READY, FIRST_READY)
        for _ in range(daily.SETTLE + 2 * daily.CLAIM_WAIT + 1):
            run_pass(self.task)
            self.tick()
        self.assertPressed(daily.CLAIM, daily.CLAIM)
        self.assertStopped("two Dream Park achievement claims opened nothing")


class TestEventGone(Park):

    def test_an_event_list_without_dream_park_ends_the_step_without_a_stop(self):
        self.run_screens([EVENT_LIST_WITHOUT_PARK] * (daily.SETTLE + 1) + [LOBBY])
        self.assertPressed(daily.EVENT_LEAVE)
        self.assertStopped("Daily finished: mail claimed; Dream Park is not running")

    def test_an_event_page_without_enter_ends_the_step_without_a_stop(self):
        self.run_screens([tuple(box for box in PAGE if box[0] != "Enter Amusement Park")] * (daily.SETTLE + 1) + [LOBBY])
        self.assertPressed(daily.PAGE_LEAVE)
        self.assertStopped("Dream Park is not running")

    def test_the_list_opening_on_another_event_gets_dream_park_tapped(self):
        self.show(EVENT_LIST)
        self.assertPressed(daily.DREAM_PARK)

    def test_the_park_visit_has_its_own_time_from_when_it_starts(self):
        self.tick(daily.RUN_SECONDS - 1)
        self.show(PARK_VIEW)
        self.tick(daily.PARK_SECONDS - 1)
        self.show(PARK_VIEW)
        self.assertEqual(0, self.task.disabled)
        self.tick()
        self.show(PARK_VIEW)
        self.assertStopped("the Dream Park visit ran for 10 minutes")


class TestWholeVisit(Park):

    def test_one_round_from_the_lobby_to_the_lobby(self):
        """The live order: the list opens on another event, the park on Rank 5, one AI Automation level at 89/s, one
        upgrade, nothing to claim."""
        after = edited(FACILITIES, ("Lv.29/50", "Lv.30/50"), ("29/36", "30/36"), ("99.21K", "2.10K"), ("6.37K", "7.64K"))
        hold = daily.NAV_WAIT + 1
        settle = daily.SETTLE + 1
        self.run_screens([LOBBY, MENU, EVENT_LIST, PAGE, PARK_VIEW, MANAGE_RANK5] + [FACILITIES] * settle + [SKILL_TOP] * settle
                         + [SKILL_LV6, FACILITIES] + [after] * hold + [PARK_VIEW, PAGE]
                         + [(CHRONICLES, NONE_READY)] * settle + [(MANAGEMENT, NONE_READY)] * hold + [PAGE, LOBBY])
        self.assertPressed(daily.MENU, daily.EVENT, daily.DREAM_PARK, daily.ENTER_PARK, daily.PARK_MANAGE, daily.PARK_OPERATE, daily.SKILL_TAB,
                           daily.SKILL_UPGRADE, daily.FACILITIES_TAB, daily.UPGRADE, daily.PANEL_CLOSE, daily.PARK_LEAVE, daily.PARK_ACHIEVEMENTS,
                           daily.MANAGEMENT_TAB, daily.ACHIEVEMENTS_LEAVE, daily.PAGE_LEAVE)
        self.assertEqual([story.AFTER_TAP] * 9 + [0] + [story.AFTER_TAP] * 6, self.task.waits)
        self.assertParkNothingForbidden()
        self.assertStopped("Daily finished: mail claimed; Dream Park: 1 upgrade, bought AI Automation Lv.6, 0 achievement claims (upgrades "
                           "ended: the next upgrade, Tagada, costs more than the profit)")

    def test_a_rank_up_round(self):
        """Every emotion at 36: Manage, the Rank, Rank Up on the blue pill, its result, the grey caption left, then the new targets."""
        targets = edited(FACILITIES_DONE, ("61/36", "61/43"), ("36/36", "36/43"), ("36 /36", "36/43"), ("10.82K", "17.44K"))
        merry = edited(targets, ("Lv.36/50", "Lv.37/50", 0.934), ("36/43", "37/43", 0.803), ("17.44K", "10.75K"), ("6.69K", "8.03K"))
        self.park()["phase"] = daily.TO_OPERATE
        self.skill_trip_made()
        self.run_screens([FACILITIES_DONE, MANAGE, (RANK_READY, LIVE_RANK6), RANK_RESULT] + [(RANK_AFTER, GREY_AFTER)] * (daily.SETTLE + 1)
                         + [MANAGE_RANK6, targets] + [merry] * (daily.NAV_WAIT + 1))
        merry_upgrade = (0.772, 0.456)
        expected = [POINTS[target] for target in (daily.PARK_MANAGE, daily.PARK_RANK, daily.RANK_UP, daily.RANK_RESULT_CLOSE, daily.RANK_CLOSE,
                                                  daily.PARK_OPERATE)] + [merry_upgrade, POINTS[daily.PANEL_CLOSE]]
        self.assertEqual(len(expected), len(self.task.clicks), self.task.clicks)
        for (x, y), (expected_x, expected_y) in zip(self.task.clicks, expected):
            self.assertAlmostEqual(expected_x, x, delta=0.005)
            self.assertAlmostEqual(expected_y, y, delta=0.005)
        self.assertEqual([story.AFTER_TAP] * 6 + [0, story.AFTER_TAP], self.task.waits)
        self.assertEqual(1, self.park()["rank_ups"])
        self.assertEqual([5, 6], self.park()["ranks"])
        self.assertParkNothingForbidden()


class TestUpgradePace(Park):
    """The wait after a ride's Upgrade press, which ends when its level reads risen, and the level check that keeps it from
    pressing twice."""

    # What a look at the pressed row's level zone costs, in the clock these tests move.
    LOOK = 0.03

    def setUp(self):
        super().setUp()
        self.park()["phase"] = daily.TO_OPERATE
        self.tapped, self.returned = [], []
        press = daily.press

        def timed_press(*args, **kwargs):
            result = press(*args, **kwargs)
            self.returned.append(self.clock.now)
            return result

        patcher = mock.patch.object(daily, "press", timed_press)
        patcher.start()
        self.addCleanup(patcher.stop)

    def timed(self, reads=(), cost=LOOK):
        """Let every wait and look move the clock, note when each tap lands, and script the looks.

        Args:
            reads: The level each look at the zone reads, in order: a text such as `Lv.30/50`, or None for a look that
                reads nothing. Once they run out every look reads nothing.
            cost: What each look costs.
        """
        task, click = self.task, self.task.click
        reads = list(reads)

        def timed_click(x, y, after_sleep=0):
            click(x, y, after_sleep)
            self.tapped.append(self.clock.now)
            self.tick(after_sleep)

        def look():
            self.tick(cost)
            text = reads.pop(0) if reads else None
            return [] if text is None else [FakeBox(text, 0.933, 0.527)]

        task.sleep, task.click, task.zone_read = self.tick, timed_click, look

    def waited(self):
        """How long the first press waited after its tap."""
        return self.returned[0] - self.tapped[0]

    def test_the_zone_holds_the_pressed_rows_level_and_nothing_else(self):
        """Every Upgrade row of the live list: its zone holds its own `Lv.N/50`, not its rate line or the row above's price."""
        task = Task().show(FACILITIES)
        rows = dream_park.facility_rows(task)
        self.assertEqual(3, len(rows))
        for ride in rows:
            with self.subTest(ride=ride.name):
                button_y = daily.centre_of(ride.button, WIDTH, HEIGHT)[1]
                inside = [box.name for box in task.all_texts if daily.in_region(box, daily.level_zone(button_y), WIDTH, HEIGHT)]
                self.assertEqual([f"Lv.{ride.level}/50"], inside)

    def test_the_wait_ends_on_the_look_that_reads_the_rise(self):
        self.timed([None, "Lv.29/50", "Lv.30/50"])
        self.show(FACILITIES)
        self.assertPressed(daily.UPGRADE)
        self.assertEqual(3, len(self.task.zones))
        self.assertAlmostEqual(3 * (daily.LEVEL_POLL + self.LOOK), self.waited())
        self.assertLess(self.waited(), story.AFTER_TAP)

    def test_without_the_rise_the_wait_is_the_full_second_however_long_a_look_takes(self):
        for look in (0.0, self.LOOK, 0.1, daily.LEVEL_POLL):
            with self.subTest(look=look):
                self.fresh()
                self.park()["phase"] = daily.TO_OPERATE
                self.tapped, self.returned = [], []
                self.timed(["Lv.29/50"] * 20, look)
                self.show(FACILITIES)
                self.assertPressed(daily.UPGRADE)
                self.assertGreater(len(self.task.zones), 1)
                self.assertAlmostEqual(story.AFTER_TAP, self.waited())

    def test_looks_that_read_nothing_end_the_wait_at_the_full_second(self):
        self.timed()
        self.show(FACILITIES)
        self.assertPressed(daily.UPGRADE)
        self.assertGreater(len(self.task.zones), 3)
        self.assertAlmostEqual(story.AFTER_TAP, self.waited())

    def test_a_lower_or_unreadable_level_in_the_zone_never_ends_the_wait(self):
        self.timed(["Lv.28/50", "Lv.2/50", "Lv./50", "Lv.29/5O"] * 5)
        self.show(FACILITIES)
        self.assertAlmostEqual(story.AFTER_TAP, self.waited())

    def test_a_build_keeps_the_full_wait_and_reads_no_zone(self):
        self.timed(["Lv.1/50"] * 20)
        self.show(FACILITIES_TOP_SPIN_BUILD)
        self.assertPressed(daily.BUILD)
        self.assertEqual([story.AFTER_TAP], self.task.waits)
        self.assertEqual([], self.task.zones)

    def test_a_rise_read_in_the_zone_never_presses_until_the_list_shows_it(self):
        """The look reads the rise at once, but the list the next passes read still shows the old level: no second press
        inside the window, then the retry the base makes, then the stop."""
        self.timed(["Lv.30/50"] * 20)
        self.show(FACILITIES)
        pressed = self.park()["pending"][2]
        looks = 0
        while self.clock.now - pressed < daily.UPGRADE_WAIT:
            self.assertTrue(self.show(FACILITIES))
            self.assertPressed(daily.UPGRADE)
            looks += 1
            self.tick(0.1)
        self.assertGreater(looks, 10)
        while not self.task.disabled:
            self.show(FACILITIES)
            self.tick(0.1)
        self.assertPressed(daily.UPGRADE, daily.UPGRADE)
        self.assertGreaterEqual(self.tapped[1] - self.tapped[0], daily.UPGRADE_WAIT)
        self.assertStopped("did not take two presses on Tagada")

    def test_a_rise_lets_the_next_upgrade_go_on_the_first_look_at_the_list(self):
        risen = edited(FACILITIES, ("Lv.29/50", "Lv.30/50"), ("29/36", "30/36"), ("99.21K", "93.72K"), ("6.37K", "7.64K"))
        self.timed([None, "Lv.30/50"])
        self.show(FACILITIES)
        self.tick(0.1)
        self.show(risen)
        self.assertPressed(daily.UPGRADE, daily.UPGRADE)
        self.assertLess(self.tapped[1] - self.tapped[0], story.AFTER_TAP)
        self.assertEqual(0, self.park()["no_rise"]["Tagada"])


class TestSkillRows(unittest.TestCase):

    def rows(self, screen):
        return [(skill.name, skill.level, skill.action, skill.price) for skill in dream_park.skill_rows(Task().show(screen))]

    def test_the_top_of_the_tab_reads_ai_automation_and_the_two_skills_not_yet_acquired(self):
        self.assertEqual([("Al Automation", 5, dream_park.UPGRADE, 953), ("Large-Scale Promotion", None, dream_park.ACQUIRE, 1_440),
                          ("Social Etiquette", None, dream_park.ACQUIRE, 100_000)], self.rows(SKILL_TOP))
        ai = dream_park.skill_rows(Task().show(SKILL_TOP))[0]
        self.assertEqual(["Lv.5/50", "953"], [box.name for box in ai.price_column])
        self.assertEqual((0.772, 0.456), (ai.button.x / WIDTH + ai.button.width / WIDTH / 2, ai.button.y / HEIGHT + ai.button.height / HEIGHT / 2))

    def test_every_capture_reads_its_ai_automation_row(self):
        self.assertEqual(("Al Automation", None, dream_park.ACQUIRE, 390), self.rows(SKILL_ACQUIRE)[0])
        self.assertEqual(("Al Automation", 1, dream_park.UPGRADE, 460), self.rows(SKILL_LV1)[0])
        self.assertEqual(("Al Automation", 5, dream_park.UPGRADE, 953), self.rows(SKILL_LV5)[0])

    def test_a_locked_skill_and_a_name_without_its_button_are_no_rows(self):
        self.assertEqual(["Al Automation", "Large-Scale Promotion"], [row[0] for row in self.rows(SKILL_ACQUIRE)])

    def test_the_left_column_is_no_row_even_with_a_button_lined_up_under_it(self):
        """The list part-way scrolled puts Large-Scale Promotion's Acquire 0.105 under the left column's `Operate`, which
        reads as a bullet and a name."""
        part_way = shifted(SKILL_TOP, 0.056)
        self.assertEqual(["Large-Scale Promotion", "Social Etiquette"], [row[0] for row in self.rows(part_way)])

    def test_a_row_whose_caption_reads_neither_upgrade_nor_acquire_is_no_row(self):
        self.assertEqual(["Large-Scale Promotion", "Social Etiquette"], [row[0] for row in self.rows(edited(SKILL_TOP, ("强化", "强")))])

    def test_after_the_drag_another_happy_day_reads_and_ai_automation_is_gone(self):
        self.assertEqual(["Large-Scale Promotion", "Social Etiquette", "Another Happy Day"], [row[0] for row in self.rows(SKILL_DRAGGED)])
        self.assertEqual(("Another Happy Day", None, dream_park.ACQUIRE, 1_070), self.rows(SKILL_DRAGGED)[2])

    def test_a_full_width_bullet_reads_as_the_list_bullet(self):
        self.assertEqual(("Al Automation", 5, dream_park.UPGRADE, 953), self.rows(SKILL_FULL_WIDTH)[0])
        self.assertEqual("Another Happy Day", dream_park.row_names(Task().show(SKILL_FULL_WIDTH))[-1][0])
        ride = edited(FACILITIES_LAST_OPENING, ("o Roller Coaster", "ＯRoller Coaster"))
        self.assertEqual("Roller Coaster", dream_park.facility_rows(Task().show(ride))[0].name)

    def test_negative_control_without_the_normalising_the_full_width_bullet_loses_ai_automation(self):
        """Proves the test above bites."""
        with mock.patch.object(dream_park.unicodedata, "normalize", lambda form, text: text):
            self.assertEqual(["Large-Scale Promotion", "Social Etiquette"], [row[0] for row in self.rows(SKILL_FULL_WIDTH)])

    def test_the_tabs_end_reads_another_happy_day_and_no_locked_skill(self):
        self.assertEqual([("Another Happy Day", 1, dream_park.UPGRADE, 500)], self.rows(SKILL_END))
        self.assertEqual(("Another Happy Day", 1, dream_park.UPGRADE, 500), self.rows(SKILL_HAPPY_DAY)[2])

    def test_the_profit_rate_reads_off_the_manage_panel(self):
        self.assertEqual(91, dream_park.profit_rate(Task().show(MANAGE)))
        self.assertEqual(116, dream_park.profit_rate(Task().show(MANAGE_RANK9)))
        self.assertIsNone(dream_park.profit_rate(Task().show(edited(MANAGE, ("91/s", "9?/s")))))
        self.assertIsNone(dream_park.profit_rate(Task().show(FACILITIES)))


class TestSkillChoice(unittest.TestCase):

    def choose(self, screen, rate, money=None):
        task = Task().show(screen)
        return dream_park.choose_skill(dream_park.skill_rows(task), dream_park.profit(task) if money is None else money, rate)

    def test_ai_automation_is_chosen_while_a_level_costs_at_most_ten_minutes_of_profit(self):
        skill, reason = self.choose(SKILL_TOP, 97)
        self.assertEqual(("Al Automation", 5), (skill.name, skill.level))
        self.assertIsNone(reason)
        self.assertIsNotNone(self.choose(SKILL_TOP, 953 / 600)[0])
        self.assertEqual((None, "AI Automation's next level costs 953, more than 10 minutes of profit at 2/s"), self.choose(SKILL_TOP, 1.5))

    def test_at_a_rate_of_1_nothing_is_chosen(self):
        self.assertEqual((None, "AI Automation's next level costs 953, more than 10 minutes of profit at 1/s"), self.choose(SKILL_TOP, 1))
        self.assertIsNone(self.choose(SKILL_LV1, 0)[0])

    def test_a_price_above_the_profit_is_not_chosen(self):
        self.assertEqual((None, "AI Automation's next level costs 953, more than the profit"), self.choose(SKILL_TOP, 97, money=952))
        self.assertIsNotNone(self.choose(SKILL_TOP, 97, money=953)[0])

    def test_an_unread_rate_profit_level_or_price_chooses_nothing(self):
        self.assertEqual((None, "the profit rate did not read"), self.choose(SKILL_TOP, None))
        self.assertEqual((None, "the profit did not read"), self.choose(edited(SKILL_TOP, ("57.25K", "57.2?K")), 97))
        self.assertEqual((None, "AI Automation shows no level to upgrade"), self.choose(edited(SKILL_TOP, ("Lv.5/50", "Lv.?/50")), 97))
        self.assertEqual((None, "AI Automation's price did not read"), self.choose(edited(SKILL_TOP, ("953", "95?")), 97))

    def test_a_skill_not_yet_acquired_is_never_chosen_even_with_a_level_read_beside_it(self):
        self.assertEqual((None, "AI Automation shows no level to upgrade"), self.choose(SKILL_ACQUIRE, 1_000_000, money=1_000_000))
        with_level = SKILL_ACQUIRE + (("Lv.0/50", 0.930, 0.350),)
        self.assertEqual((None, "AI Automation shows no level to upgrade"), self.choose(with_level, 1_000_000, money=1_000_000))

    def test_ai_automation_at_its_level_cap_is_never_chosen(self):
        self.assertEqual((None, "AI Automation is at Lv.50"), self.choose(edited(SKILL_TOP, ("Lv.5/50", "Lv.50/50")), 1_000_000))

    def test_no_other_skill_is_ever_chosen(self):
        """After the drag Another Happy Day and Large-Scale Promotion are in view, and at the top either may carry an
        Upgrade caption in AI Automation's place: neither is chosen at any rate."""
        self.assertEqual((None, "AI Automation is not in view"), self.choose(SKILL_DRAGGED, 1_000_000, money=1_000_000))
        for name in ("o Large-Scale Promotion", "o Another Happy Day", "o Social Etiquette"):
            with self.subTest(name):
                renamed = edited(SKILL_TOP, ("o Al Automation", name, 0.773))
                self.assertEqual((None, "AI Automation is not in view"), self.choose(renamed, 1_000_000, money=1_000_000))


class TestHappyDayChoice(unittest.TestCase):

    def test_happiness_counts_short_only_while_it_lags_the_most(self):
        self.assertEqual(13, dream_park.happiness_short(((104, 112, 80), 93)))
        self.assertEqual(12, dream_park.happiness_short(((122, 122, 109), 121)))
        self.assertEqual(5, dream_park.happiness_short(((116, 121, 116), 121)), "a tie with another emotion still counts")
        self.assertEqual(0, dream_park.happiness_short(((100, 122, 109), 121)), "Thrill lags further")
        self.assertEqual(0, dream_park.happiness_short(((122, 122, 121), 121)))
        self.assertEqual(0, dream_park.happiness_short(((122, 122, 125), 121)))
        self.assertEqual(0, dream_park.happiness_short(None))

    def choose(self, screen, rate, money=None):
        task = Task().show(screen)
        return dream_park.choose_happy_day(dream_park.skill_rows(task), dream_park.profit(task) if money is None else money, rate)

    def test_a_level_within_the_profit_and_ten_minutes_of_profit_is_chosen(self):
        skill, reason = self.choose(SKILL_HAPPY_DAY, 145)
        self.assertEqual(("Another Happy Day", 1, None), (skill.name, skill.level, reason))
        self.assertIsNotNone(self.choose(SKILL_HAPPY_DAY, 500 / 600)[0])
        self.assertEqual((None, "Another Happy Day's next level costs 500, more than 10 minutes of profit at 1/s"), self.choose(SKILL_HAPPY_DAY, 0.8))
        self.assertEqual((None, "Another Happy Day's next level costs 500, more than the profit"), self.choose(SKILL_HAPPY_DAY, 145, money=499))

    def test_acquiring_it_counts_as_a_level(self):
        skill, reason = self.choose(SKILL_DRAGGED, 145)
        self.assertEqual(("Another Happy Day", None, dream_park.ACQUIRE, None), (skill.name, skill.level, skill.action, reason))

    def test_out_of_view_unread_or_capped_chooses_nothing(self):
        self.assertEqual((None, dream_park.HAPPY_DAY_NOT_IN_VIEW), self.choose(SKILL_TOP, 145))
        self.assertEqual((None, "the profit rate did not read"), self.choose(SKILL_HAPPY_DAY, None))
        self.assertEqual((None, "the profit did not read"), self.choose(edited(SKILL_HAPPY_DAY, ("1.53M", "1.5?M")), 145))
        self.assertEqual((None, "Another Happy Day shows no level to upgrade"), self.choose(edited(SKILL_HAPPY_DAY, ("Lv.1/50", "Lv.?/50")), 145))
        self.assertEqual((None, "Another Happy Day's price did not read"), self.choose(edited(SKILL_HAPPY_DAY, ("500", "5?0")), 145))
        self.assertEqual((None, "Another Happy Day is at Lv.50"), self.choose(edited(SKILL_HAPPY_DAY, ("Lv.1/50", "Lv.50/50")), 145))


class TestSkillTab(Park):
    """The visit's one trip to the Skill tab, from the Facilities list."""

    def setUp(self):
        super().setUp()
        self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 97

    def assertSkillNothingForbidden(self):
        self.assertParkNothingForbidden()
        for name, point in SKILL_NEVER.items():
            self.assertFalse(self.pressed_at(point), name)
        self.assertEqual([], self.task.swipes)

    def test_the_manage_panel_keeps_the_profit_rate(self):
        self.park()["rate"] = None
        self.show(MANAGE_RANK5)
        self.assertEqual(89, self.park()["rate"])
        self.fresh()
        self.show(edited(MANAGE_RANK5, ("89/s", "8?/s")))
        self.assertIsNone(self.park()["rate"])

    def test_the_list_waits_to_draw_then_opens_the_skill_tab_before_any_upgrade(self):
        self.show(FACILITIES)
        self.assertEqual([], self.task.clicks)
        self.tick(daily.SETTLE)
        self.show(FACILITIES)
        self.assertPressed(daily.SKILL_TAB)
        self.assertEqual(0, self.park()["upgrades"])

    def test_without_a_profit_rate_the_list_never_opens_the_skill_tab(self):
        self.park()["rate"] = None
        self.show(FACILITIES)
        self.assertPressed(daily.UPGRADE)

    def test_at_rate_97_ai_automation_is_pressed_once_and_its_level_rise_awaited(self):
        self.settled(SKILL_TOP)
        self.assertPressed(daily.SKILL_UPGRADE)
        self.tick()
        self.show(SKILL_TOP)
        self.assertPressed(daily.SKILL_UPGRADE)
        self.tick()
        self.show(SKILL_LV6)
        self.assertEqual([6], self.park()["skill_levels"])
        self.assertPressed(daily.SKILL_UPGRADE, daily.FACILITIES_TAB)
        self.assertTrue(self.park()["skill_done"])
        self.assertEqual("AI Automation's next level costs 60,000, more than 10 minutes of profit at 97/s", self.park()["skill_note"])
        self.assertSkillNothingForbidden()

    def test_the_tab_is_given_time_to_draw_before_a_press(self):
        self.show(SKILL_TOP)
        self.assertEqual([], self.task.clicks)

    def test_at_rate_1_nothing_is_pressed_and_the_tab_is_left(self):
        self.park()["rate"] = 1
        self.settled(SKILL_TOP)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertEqual("AI Automation's next level costs 953, more than 10 minutes of profit at 1/s", self.park()["skill_note"])

    def test_a_price_above_the_profit_is_not_pressed(self):
        self.settled(edited(SKILL_TOP, ("57.25K", "900")))
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertEqual("AI Automation's next level costs 953, more than the profit", self.park()["skill_note"])

    def test_without_a_profit_rate_the_tab_is_left_with_nothing_pressed(self):
        self.park()["rate"] = None
        self.settled(SKILL_TOP)
        self.assertPressed(daily.FACILITIES_TAB)

    def test_an_unreadable_tab_is_left_with_nothing_pressed(self):
        bare = tuple(box for box in SKILL_TOP if box[0] in ("技能", "Press and hold the button to upgrade quickly.", "57.25K"))
        self.settled(bare)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertEqual("AI Automation is not in view", self.park()["skill_note"])

    def test_a_skill_not_yet_acquired_is_never_pressed(self):
        self.park()["rate"] = 1_000_000
        self.settled(SKILL_ACQUIRE)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertFalse(self.pressed_at((0.770, 0.456)))

    def test_large_scale_promotion_social_etiquette_and_another_happy_day_at_its_happiness_target_are_never_pressed(self):
        self.park()["rate"] = 1_000_000
        self.settled(edited(SKILL_DRAGGED, ("58.75K", "5.00M")))
        self.assertPressed(daily.FACILITIES_TAB)
        for name in ("o Large-Scale Promotion", "o Another Happy Day", "o Social Etiquette"):
            with self.subTest(name):
                self.fresh()
                self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 1_000_000
                self.settled(edited(SKILL_TOP, ("o Al Automation", name, 0.773), ("57.25K", "5.00M")))
                self.assertPressed(daily.FACILITIES_TAB)
        self.assertSkillNothingForbidden()

    def test_negative_control_without_the_name_check_another_skill_is_pressed(self):
        """Proves the test above bites."""
        self.park()["rate"] = 1_000_000
        with mock.patch.object(dream_park, "AI_AUTOMATION", re.compile(r".*")):
            self.settled(edited(SKILL_TOP, ("o Al Automation", "o Another Happy Day", 0.773), ("57.25K", "5.00M")))
        self.assertPressed(daily.SKILL_UPGRADE)

    def test_negative_control_without_the_price_rule_rate_1_presses(self):
        """Proves the rate test bites."""
        self.park()["rate"] = 1
        with mock.patch.object(dream_park, "OFFLINE_STEP", 1_000):
            self.settled(SKILL_TOP)
        self.assertPressed(daily.SKILL_UPGRADE)

    def test_a_crystal_word_in_the_price_column_stops_daily_with_nothing_pressed(self):
        for name, change in (("price", ("953", "30 Crystals")), ("level", ("Lv.5/50", "Crystal")), ("acquire price", ("1.44K", "1,440 Crystals"))):
            with self.subTest(name):
                self.fresh()
                self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 97
                self.show(edited(SKILL_TOP, change))
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"a Dream Park price reads {change[1]!r}")

    def test_a_crystal_or_money_box_between_the_rows_stops_daily_with_nothing_pressed(self):
        for box in (("Crystal", 0.750, 0.480), ("US$4.99", 0.900, 0.500)):
            with self.subTest(box[0]):
                self.fresh()
                self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 97
                self.show(SKILL_TOP + (box,))
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"the Dream Park Skill tab reads {box[0]!r}")

    def test_negative_control_without_the_side_check_a_crystal_between_rows_goes_unremarked(self):
        """Proves the test above bites."""
        with mock.patch.object(dream_park, "list_side", lambda task: []):
            self.settled(SKILL_TOP + (("Crystal", 0.750, 0.480),))
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(daily.SKILL_UPGRADE)

    def test_no_box_on_the_right_side_of_any_captured_skill_tab_is_refused(self):
        for screen in (SKILL_TOP, SKILL_DRAGGED, SKILL_ACQUIRE, SKILL_LV1, SKILL_LV5):
            self.assertEqual([], [box.name for box in dream_park.list_side(Task().show(screen)) if daily.refused(box.name)])

    def test_two_presses_without_a_level_rise_leave_the_tab(self):
        self.task.show(SKILL_TOP)
        for _ in range(daily.SETTLE + 2 * daily.UPGRADE_WAIT + 2):
            run_pass(self.task)
            self.tick()
        self.assertPressed(daily.SKILL_UPGRADE, daily.SKILL_UPGRADE, daily.FACILITIES_TAB)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual([], self.park()["skill_levels"])
        self.assertIn("(AI Automation's level did not rise after two presses)", daily.park_summary(self.park()))

    def test_negative_control_without_the_rise_check_the_presses_go_on(self):
        """Proves the test above bites."""
        self.task.show(SKILL_TOP)
        with mock.patch.object(daily, "skill_risen", lambda task, skills: None):
            for _ in range(daily.SETTLE + 2 * daily.UPGRADE_WAIT + 2):
                run_pass(self.task)
                self.tick()
        self.assertGreater(self.state()["taps"][daily.SKILL_UPGRADE], 2)

    def test_the_visit_stops_pressing_at_its_cap(self):
        self.park()["skill_presses"] = daily.SKILL_CAP
        self.settled(SKILL_TOP)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertEqual("the visit's 30 AI Automation presses are used", self.park()["skill_note"])

    def test_the_cap_is_reached_through_real_presses_and_leaves_the_tab_without_a_stop(self):
        """Each press raises the level, so no rise check ends the trip: the visit's own count does, before the tap limit."""
        self.settled(SKILL_TOP)
        for level in range(6, 6 + daily.SKILL_CAP):
            self.tick()
            self.show(edited(SKILL_TOP, ("Lv.5/50", f"Lv.{level}/50")))
        self.assertEqual(daily.SKILL_CAP, self.state()["taps"][daily.SKILL_UPGRADE])
        self.assertEqual(list(range(6, 6 + daily.SKILL_CAP)), self.park()["skill_levels"])
        self.assertEqual(0, self.task.disabled)
        self.assertEqual("the visit's 30 AI Automation presses are used", self.park()["skill_note"])
        self.assertTrue(self.pressed_at(POINTS[daily.FACILITIES_TAB]))

    def test_a_level_box_missing_after_a_press_counts_as_no_rise(self):
        self.settled(SKILL_TOP)
        self.assertPressed(daily.SKILL_UPGRADE)
        self.tick(daily.UPGRADE_WAIT)
        self.show(edited(SKILL_TOP, ("Lv.5/50", None)))
        self.assertEqual(1, self.park()["skill_no_rise"])
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(daily.SKILL_UPGRADE, daily.FACILITIES_TAB)

    def test_the_skill_title_without_the_hold_hint_is_not_the_skill_tab(self):
        self.task.show(edited(SKILL_TOP, ("Press and hold the button to upgrade quickly.", None)))
        for _ in range(daily.SETTLE + 1):
            self.assertFalse(daily.handle_daily_skill_tab(self.task))
            self.tick()
        self.assertEqual([], self.task.clicks)

    def test_one_trip_a_visit(self):
        self.settled(SKILL_TOP)
        self.tick()
        self.show(SKILL_LV6)
        self.tick(daily.NAV_WAIT)
        self.show(FACILITIES)
        self.assertPressed(daily.SKILL_UPGRADE, daily.FACILITIES_TAB, daily.UPGRADE)
        self.task.clicks.clear()
        self.tick(daily.NAV_WAIT)
        self.settled(SKILL_TOP)
        self.assertPressed(daily.FACILITIES_TAB)

    def test_the_tab_outside_the_upgrades_is_left_with_nothing_pressed(self):
        self.park()["phase"] = daily.TO_LEAVE
        self.settled(SKILL_TOP)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertFalse(self.park()["skill_done"])

    def test_a_build_comes_before_the_skill_tab(self):
        self.show(FACILITIES_TOP_SPIN_BUILD)
        self.assertPressed(daily.BUILD)

    def test_while_saving_for_a_build_the_skill_tab_is_opened_before_the_list_is_left(self):
        self.park()["stretch"] = 2_500_000
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.tick(daily.SETTLE)
        self.show(special_guest("2.00M"))
        self.assertTrue(self.pressed_at(POINTS[daily.SKILL_TAB]))
        self.assertEqual(daily.TO_OPERATE, self.park()["phase"])

    def test_while_the_profit_waits_for_the_next_rank_the_skill_tab_is_opened_first(self):
        self.park()["rank_sent"] = {79}
        self.show(FACILITIES_RANK9)
        self.assertPressed(daily.SKILL_TAB)
        self.park()["skill_done"] = True
        self.tick(daily.NAV_WAIT)
        self.show(FACILITIES_RANK9)
        self.assertPressed(daily.SKILL_TAB, daily.PANEL_CLOSE)
        self.assertEqual(0, self.park()["upgrades"])

    def test_a_skill_tab_press_is_not_repeated_while_the_tab_may_still_open(self):
        self.settled(FACILITIES)
        self.tick()
        self.show(FACILITIES)
        self.assertPressed(daily.SKILL_TAB)

    def test_the_finish_line_names_the_levels_bought(self):
        self.park()["skill_levels"] = [6, 7]
        self.assertIn("Dream Park: 0 upgrades, bought AI Automation Lv.6, Lv.7, 0 achievement claims", daily.park_summary(self.park()))


class TestHappyDayTrip(Park):
    """Another Happy Day's levels, bought on the Skill tab trip while Happiness lags."""

    def setUp(self):
        super().setUp()
        self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 145

    def assertNoneOfTheOthers(self):
        self.assertParkNothingForbidden()
        for name, point in SKILL_NEVER.items():
            if not name.startswith("Another Happy Day"):
                self.assertFalse(self.pressed_at(point), name)

    def test_the_live_trip_presses_ai_automation_read_with_a_full_width_bullet(self):
        self.settled(SKILL_FULL_WIDTH)
        self.assertPressed(daily.SKILL_UPGRADE)

    def test_with_happiness_lagging_the_tab_is_dragged_once_ai_automation_is_done_and_a_level_bought(self):
        self.settled(SKILL_FULL_WIDTH)
        self.tick()
        self.show(SKILL_FULL_WIDTH_LV6)
        self.assertEqual([6], self.park()["skill_levels"])
        self.assertPressed(daily.SKILL_UPGRADE)
        self.assertEqual([(0.80, 0.70, 0.80, 0.55, 0.2)], self.task.swipes)
        self.tick()
        self.show(SKILL_HAPPY_DAY)
        self.assertPressed(daily.SKILL_UPGRADE)
        self.tick(daily.SETTLE)
        self.show(SKILL_HAPPY_DAY)
        self.assertPressed(daily.SKILL_UPGRADE, daily.HAPPY_DAY_UPGRADE)
        self.assertEqual(1, len(self.task.swipes))
        self.assertNoneOfTheOthers()

    def test_one_level_per_point_still_short_then_the_tab_is_left(self):
        self.settled(happy_day(1, 119))
        self.tick()
        self.show(happy_day(2, 120))
        self.tick()
        self.show(happy_day(3, 121))
        self.assertPressed(daily.HAPPY_DAY_UPGRADE, daily.HAPPY_DAY_UPGRADE, daily.FACILITIES_TAB)
        self.assertEqual([2, 3], self.park()["happy_levels"])
        self.assertTrue(self.park()["skill_done"])
        self.assertIn("bought Another Happy Day Lv.2, Lv.3", daily.park_summary(self.park()))
        self.assertNoneOfTheOthers()

    def test_a_header_slow_to_show_the_new_point_never_buys_past_what_happiness_was_short(self):
        self.settled(happy_day(1, 120))
        self.tick()
        self.show(happy_day(2, 120))
        self.assertPressed(daily.HAPPY_DAY_UPGRADE, daily.FACILITIES_TAB)
        self.assertEqual([2], self.park()["happy_levels"])

    def test_with_happiness_at_its_target_behind_another_emotion_or_unread_nothing_is_bought(self):
        cases = {"at its target": happy_day(1, 121), "Thrill further behind": happy_day(1, 109, header="100/ 121  122/121  109 /121"),
                 "header unread": edited(SKILL_HAPPY_DAY, (HAPPY_DAY_HEADER, None))}
        for case, screen in cases.items():
            with self.subTest(case):
                self.fresh()
                self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 145
                self.settled(screen)
                self.assertPressed(daily.FACILITIES_TAB)
                self.assertEqual("AI Automation is not in view", self.park()["skill_note"])
                self.assertEqual([], self.task.swipes)

    def test_never_past_the_budget(self):
        cases = {"profit": (edited(SKILL_HAPPY_DAY, ("1.53M", "400")), 145, "more than the profit"),
                 "ten minutes of profit": (SKILL_HAPPY_DAY, 0.5, "more than 10 minutes of profit")}
        for case, (screen, rate, note) in cases.items():
            with self.subTest(case):
                self.fresh()
                self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, rate
                self.settled(screen)
                self.assertPressed(daily.FACILITIES_TAB)
                self.assertIn(note, self.park()["skill_note"])

    def test_a_locked_row_is_never_pressed(self):
        self.settled(SKILL_END)
        self.assertEqual(1, len(self.task.clicks))
        self.assertTrue(self.pressed_at((0.772, 0.506)))
        for point in SKILL_END_LOCKED_LINES:
            self.assertFalse(self.pressed_at(point))
        self.fresh()
        self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 145
        self.settled(edited(SKILL_END, ("强化", "Reach Amusement Park Rank 13"), ("500", None)))
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertEqual([], self.task.swipes)
        self.assertIn(dream_park.HAPPY_DAY_NOT_IN_VIEW, self.park()["skill_note"])

    def test_a_locked_skill_in_view_never_drags_the_tab(self):
        """Rank 4, every emotion 8 short of 29 and AI Automation priced out: Social Etiquette's lock line holds the drag."""
        self.park()["rate"] = 0.5
        self.settled(SKILL_LV1)
        self.assertEqual([], self.task.swipes)
        self.assertPressed(daily.FACILITIES_TAB)
        self.assertIn(dream_park.HAPPY_DAY_NOT_IN_VIEW, self.park()["skill_note"])

    def test_the_tab_drags_stop_on_rows_that_did_not_move_and_at_their_cap(self):
        priced_out = edited(SKILL_FULL_WIDTH, ("953", "100.00K"))
        self.settled(priced_out)
        self.tick(daily.SETTLE)
        self.show(priced_out)
        self.assertEqual(1, len(self.task.swipes))
        self.assertPressed(daily.FACILITIES_TAB)
        self.fresh()
        self.park()["phase"], self.park()["rate"] = daily.TO_OPERATE, 145
        for step in range(daily.SKILL_SCROLL_CAP + 2):
            self.show(shifted(priced_out, 0.02 * step))
            self.tick(daily.SETTLE)
        self.assertEqual(daily.SKILL_SCROLL_CAP, len(self.task.swipes))
        self.assertPressed(daily.FACILITIES_TAB)

    def test_two_presses_without_a_level_rise_leave_the_tab(self):
        self.task.show(SKILL_HAPPY_DAY)
        for _ in range(daily.SETTLE + 2 * daily.UPGRADE_WAIT + 2):
            run_pass(self.task)
            self.tick()
        self.assertPressed(daily.HAPPY_DAY_UPGRADE, daily.HAPPY_DAY_UPGRADE, daily.FACILITIES_TAB)
        self.assertEqual([], self.park()["happy_levels"])
        self.assertIn("(Another Happy Day's level did not rise after two presses)", daily.park_summary(self.park()))

    def test_a_crystal_word_on_the_dragged_tab_stops_daily_with_nothing_pressed(self):
        self.show(edited(SKILL_HAPPY_DAY, ("500", "500 Crystals")))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Dream Park price reads")


class TestScroll(Park):
    """The short drag down the Facilities list that reaches a ride below the rows in view."""

    def setUp(self):
        super().setUp()
        self.park()["phase"] = daily.TO_OPERATE

    def assertDragged(self, times):
        drag = (*dream_park.SCROLL_FROM, *dream_park.SCROLL_TO, daily.DRAG_DURATION)
        self.assertEqual([drag] * times, self.task.swipes)

    def assertLeft(self, note_part):
        self.assertPressed(daily.PANEL_CLOSE)
        self.assertEqual(daily.TO_LEAVE, self.park()["phase"])
        self.assertIn(note_part, self.park()["note"])

    def locked(self):
        return edited(FACILITIES_LOCKED_LOW, ('017 117', None), ('017', None)) + HAPPINESS_HEADER

    def test_the_drag_starts_and_ends_inside_the_list_and_moves_it_up_a_short_way(self):
        for x, y in (dream_park.SCROLL_FROM, dream_park.SCROLL_TO):
            self.assertTrue(dream_park.LIST_SIDE_X <= x <= 0.90 and dream_park.LIST_TOP <= y <= dream_park.LIST_BOTTOM, (x, y))
        self.assertEqual(dream_park.SCROLL_FROM[0], dream_park.SCROLL_TO[0])
        self.assertAlmostEqual(0.15, dream_park.SCROLL_FROM[1] - dream_park.SCROLL_TO[1])

    def test_the_lowest_name_counts_as_cut_off_only_low_in_the_list_and_without_its_button(self):
        self.assertTrue(dream_park.cut_off_below(Task().show(FACILITIES_STALL)))
        self.assertFalse(dream_park.cut_off_below(Task().show(edited(FACILITIES_STALL, ("o Special Guest", None)))))
        self.assertFalse(dream_park.cut_off_below(Task().show(special_guest("800.00K"))))
        self.assertFalse(dream_park.cut_off_below(Task().show(shifted(FACILITIES_STALL, 0.135))))
        low = shifted(FACILITIES_STALL, 0.06)
        self.assertTrue(dream_park.cut_off_below(Task().show(low)))
        self.assertFalse(dream_park.cut_off_below(Task().show(low + (("Build", 0.761, 0.926),))))

    def test_the_real_stall_upgrades_drop_tower_and_never_drags(self):
        """021 as read: Comfort lags too and Drop Tower is in view, so the upgrade goes there first."""
        self.settled(FACILITIES_STALL)
        self.assertTrue(self.pressed_at(DROP_TOWER_UPGRADE))
        self.assertDragged(0)

    def test_with_only_happiness_lagging_the_stall_drags_the_list_once_at_the_named_points(self):
        self.show(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(0)
        self.tick(daily.SETTLE)
        self.show(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(1)
        self.assertEqual([(0.80, 0.70, 0.80, 0.55, 0.2)], self.task.swipes)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(1, self.park()["scrolls"])
        self.tick()
        self.show(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(1)
        self.assertEqual([], self.task.clicks)

    def test_after_the_drag_special_guest_is_built_once_the_list_has_settled(self):
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(1)
        self.tick()
        self.show(special_guest("800.00K"))
        self.assertEqual([], self.task.clicks)
        self.tick(daily.SETTLE)
        self.show(special_guest("800.00K"))
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertTrue(self.pressed_at(SPECIAL_GUEST_BUILD))
        self.assertEqual(1, self.state()["taps"][daily.BUILD])
        pending = self.park()["pending"]
        self.assertEqual(("Special Guest", 0, dream_park.BUILD), (pending[0], pending[1], pending[3]))
        self.assertDragged(1)
        self.assertParkNothingForbidden()

    def test_a_build_above_the_profit_within_one_stretch_is_saved_for_and_the_visit_leaves(self):
        self.park()["stretch"] = 2_500_000
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.tick(daily.SETTLE)
        self.show(special_guest("2.00M"))
        self.assertLeft("saving for Special Guest (2,000,000) (the list dragged 1 time)")
        self.assertDragged(1)

    def test_a_list_whose_lowest_row_is_not_cut_off_never_drags(self):
        self.settled(edited(FACILITIES_HAPPINESS_LAGS, ("o Special Guest", None)))
        self.assertLeft("no Happiness ride with a readable price in view")
        self.assertDragged(0)

    def test_a_locked_ride_in_view_never_drags(self):
        self.assertTrue(dream_park.cut_off_below(Task().show(self.locked())))
        self.settled(self.locked())
        self.assertLeft("no Happiness ride with a readable price in view")
        self.assertDragged(0)

    def test_negative_control_without_the_lock_check_a_locked_list_is_dragged(self):
        with mock.patch.object(dream_park, "locked_in_view", return_value=False):
            self.settled(self.locked())
        self.assertDragged(1)

    def test_rows_that_did_not_move_stop_the_drags(self):
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.tick(daily.SETTLE)
        self.show(FACILITIES_HAPPINESS_LAGS)
        self.assertLeft("(the list dragged 1 time)")
        self.assertDragged(1)

    def test_negative_control_without_the_movement_check_unmoved_rows_are_dragged_again(self):
        with mock.patch.object(daily, "unmoved", return_value=False):
            self.settled(FACILITIES_HAPPINESS_LAGS)
            self.tick(daily.SETTLE)
            self.show(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(2)

    def test_the_drag_takes_as_long_as_the_debug_ports_drag(self):
        """0.2 s makes 20 steps 10 ms apart, which moved the list without a fling; a faster drag flings it."""
        self.assertEqual(0.2, daily.DRAG_DURATION)
        self.assertEqual(remote.DRAG_DURATION, daily.DRAG_DURATION)

    def test_a_return_to_the_list_forgets_the_names_read_before_the_drag(self):
        """The list reopens at its top after a Manage trip, so a second stall drags again, the count going on."""
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(1)
        self.tick(daily.SETTLE)
        self.show(MANAGE_RANK6)
        self.assertPressed(daily.PARK_OPERATE)
        self.tick(daily.NAV_WAIT)
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(2)
        self.assertEqual(2, self.park()["scrolls"])
        self.assertPressed(daily.PARK_OPERATE)

    def test_a_return_to_the_list_gets_its_own_drags(self):
        """The list reopens at its top, the lagging ride a drag down again, so an opening's drags start afresh."""
        self.skill_trip_made()
        for step in range(daily.SCROLL_CAP + 1):
            self.show(shifted(FACILITIES_HAPPINESS_LAGS, 0.02 * step))
            self.tick(daily.SETTLE)
        self.assertDragged(daily.SCROLL_CAP)
        self.show(MANAGE_RANK6)
        self.tick(daily.NAV_WAIT)
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.assertDragged(daily.SCROLL_CAP + 1)
        self.assertEqual((daily.SCROLL_CAP + 1, 1), (self.park()["scrolls"], self.park()["opening_scrolls"]))
        self.assertPressed(daily.PARK_OPERATE)

    def test_the_last_opening_of_the_live_visit_drags_to_special_guest_and_upgrades_it(self):
        """Three drags spent on earlier openings left Special Guest's button below the list and the profit unspent."""
        self.skill_trip_made()
        self.park()["scrolls"] = daily.SCROLL_CAP
        self.settled(FACILITIES_LAST_OPENING)
        self.assertDragged(1)
        self.assertEqual([], self.task.clicks)
        self.tick(daily.SETTLE)
        self.show(FACILITIES_LAST_DRAGGED)
        self.assertEqual(1, len(self.task.clicks), self.task.clicks)
        self.assertTrue(self.pressed_at(SPECIAL_GUEST_UPGRADE))
        self.assertEqual(("Special Guest", 29, dream_park.UPGRADE), (self.park()["pending"][0], self.park()["pending"][1], self.park()["pending"][3]))
        self.assertParkNothingForbidden()

    def test_negative_control_with_the_drags_counted_for_the_whole_visit_the_last_opening_leaves_the_profit(self):
        """Proves the test above bites: three drags for the visit, as before, end the upgrades with no drag."""
        self.skill_trip_made()
        self.park()["scrolls"] = daily.SCROLL_CAP
        with mock.patch.object(daily, "SCROLL_VISIT_CAP", daily.SCROLL_CAP):
            self.settled(FACILITIES_LAST_OPENING)
        self.assertDragged(0)
        self.assertLeft("no Happiness ride with a readable price in view (the list dragged 3 times)")

    def test_the_visit_cap_holds_across_returns_to_the_list(self):
        self.skill_trip_made()
        self.park()["scrolls"] = daily.SCROLL_VISIT_CAP
        self.settled(FACILITIES_LAST_OPENING)
        self.assertDragged(0)
        self.assertLeft(f"(the list dragged {daily.SCROLL_VISIT_CAP} times)")

    def test_the_drags_stop_at_their_cap(self):
        """Every read moved a little and left the last row cut off: three drags, then the visit leaves."""
        for step in range(daily.SCROLL_CAP + 2):
            self.show(shifted(FACILITIES_HAPPINESS_LAGS, 0.02 * step))
            self.tick(daily.SETTLE)
        self.assertDragged(daily.SCROLL_CAP)
        self.assertLeft("(the list dragged 3 times)")

    def test_a_read_after_a_drag_with_no_rows_leaves(self):
        self.assertTrue(dream_park.cut_off_below(Task().show(NO_ROWS)))
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.tick(daily.SETTLE)
        self.show(NO_ROWS)
        self.assertLeft("(the list dragged 1 time)")
        self.assertDragged(1)

    def test_a_row_whose_price_did_not_read_never_drags(self):
        """Roller Coaster's price unread: Thrill is at its target, so `choose` still says no Happiness ride is in view."""
        self.settled(edited(FACILITIES_HAPPINESS_LAGS, ("3.07K", "3.0?K")))
        self.assertLeft("no Happiness ride with a readable price in view")
        self.assertDragged(0)

    def test_a_reason_other_than_a_ride_out_of_view_never_drags(self):
        self.settled(edited(FACILITIES_HAPPINESS_LAGS, ("1.13M", "1.1?M")))
        self.assertLeft("the profit did not read")
        self.assertDragged(0)

    def test_input_that_does_not_let_go_where_the_drag_ends_never_drags(self):
        self.task.executor.interaction = object()
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.assertLeft("no Happiness ride with a readable price in view")
        self.assertDragged(0)

    def test_a_crystal_read_on_the_list_after_a_drag_stops_daily_with_nothing_pressed(self):
        self.settled(FACILITIES_HAPPINESS_LAGS)
        self.tick(daily.SETTLE)
        self.show(edited(special_guest("800.00K"), ("800.00K", "800 Crystals")))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Dream Park price reads")
        self.assertDragged(1)
