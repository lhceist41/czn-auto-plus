"""Pick a new Policy Office operation's objective by the reward the player wants most.

Upstream never visits the Policy Office. Every operation starts by offering three of the game's 35 objectives, and the one picked decides
what its review pays, 26 to 52 policy days later. The reward is drawn only as an icon, so it is looked up here by the objective's title.
"""

from difflib import SequenceMatcher

import numpy as np

from src.en.daily_screens import EVERYWHERE
from src.en.daily_screens import JobFailed
from src.en.daily_screens import looks
from src.en.overrides import OBJECTIVE_REWARDS
from src.en.screen import colour_share
from src.en.screen import frame_of
from src.en.screen import lines_in
from src.en.screen import patch_of
from src.en.screen import text_in_region
from src.en.story import tap

# Reward -> the objectives that pay it, in the order a list that names none of them falls back on.
REWARDS = {
    "Potential Disk": (
        "Emergency Recovery System Establishment", "Chaos Energy Utilization Research", "Plasma Reverse Engineering Research",
        "Creature Mutation Research and Response", "Resource Recovery and Utilization"),
    "Combatant EXP": (
        "Shield Reinforcement", "Electromagnetic Field Stabilization", "Radiation Shielding System Enhancement",
        "Dark Matter Research and Understanding", "Precision Maneuver Evasion Project"),
    "Partner EXP": (
        "Asteroid Resource Mining", "Dimension Distortion Research", "Energy Release and Control System Development",
        "Time Distortion Prevention Protocol", "Deploy Omnidirectional Shield"),
    "Memory Materials": (
        "Observation System Sophistication", "Deployment of Storm Exploration Drone", "Construct Magnetic Field Shield",
        "Vortex Bypass Navigation Development", "Crew Safety Securing Project"),
    "Combatant and Partner Promotions": (
        "High-Risk Asteroid Removal", "Epione Center Expansion", "Atmospheric Purification and Circulation Optimization Project",
        "Dimension Travel Preparation Project", "Meteorite Analysis and Identification Project", "Seismic Design Reinforcement",
        "Emergency Closure and Evacuation Drills", "Emergency medical system advancement", "Information Disturbance Prevention Project",
        "Damage Control and Recovery Protocol"),
    "Units": (
        "Navigation Optimization", "Chaos Energy Absorption and Conversion", "High Heat Shield Reconstruction Project",
        "Gravity Stabilization Project", "Automatic Interception System Construction"),
}
# How alike a title and what OCR read have to be. The closest two titles in the game are 0.71 alike.
MIN_ALIKE = 0.8
# Shown while an objective is picked, and while the aides for it are.
OBJECTIVE = "operations objective"
AIDES = "Operations Aide"
# The three cards' titles, and the middle of each card.
TITLES = ((0.03, 0.30, 0.33, 0.41), (0.35, 0.30, 0.65, 0.41), (0.67, 0.30, 0.97, 0.41))
CARDS = ((0.18, 0.58), (0.50, 0.58), (0.82, 0.58))
AUTO_ASSIGN = (0.557, 0.934)
# The button at the bottom right that ends either step, its plain middle, and the blue it is filled with once something is picked, as
# OpenCV HSV bounds. Its share measured 0.84 and 0.94 blue against 0.00 grey.
COMPLETE = (0.82, 0.934)
COMPLETE_FILL = (0.68, 0.905, 0.96, 0.960)
BLUE_LOW = np.array((95, 130, 130), dtype=np.uint8)
BLUE_HIGH = np.array((115, 255, 255), dtype=np.uint8)
MIN_BLUE = 0.5
# Seconds the three titles get to become readable.
READ_LIMIT = 4


def letters(text: str) -> str:
    """Keep only a title's letters, in lower case, since OCR drops spaces and hyphens.

    Args:
        text: The title.
    """
    return "".join(char for char in text.casefold() if char.isalpha())


def reward_of(title: str) -> str | None:
    """Look up what an objective pays.

    Args:
        title: The objective's title as OCR read it.

    Returns:
        A key of `REWARDS`, or None when the title is none the game is known to have.
    """
    read = letters(title)
    alike, reward = max((SequenceMatcher(None, letters(known), read).ratio(), reward) for reward, titles in REWARDS.items() for known in titles)
    return reward if alike >= MIN_ALIKE else None


def best_card(rewards: list[str | None], wanted: list[str]) -> int | None:
    """Pick the card whose reward comes first on the player's list.

    Args:
        rewards: What each card pays, left to right, with None for one that could not be told.
        wanted: The Objective Reward Priority setting. Rewards it leaves out come after the ones on it, in the order of `REWARDS`.

    Returns:
        The card's position, or None when no card's reward is known. A tie goes to the left one.
    """
    order = [*wanted, *(reward for reward in REWARDS if reward not in wanted)]
    known = [position for position, reward in enumerate(rewards) if reward is not None]
    return min(known, key=lambda position: order.index(rewards[position]), default=None)


def pick_card(task) -> None:
    """Tap the objective that pays what the player wants most.

    Args:
        task: The running task, on the screen with the three objectives.

    Raises:
        JobFailed: If none of the three could be told, which leaves the pick to the player.
    """
    rewards = []
    for _ in looks(task, READ_LIMIT):
        rewards = [reward_of(lines_in(task, region)) for region in TITLES]
        if None not in rewards:
            break
    card = best_card(rewards, task.config.get(OBJECTIVE_REWARDS) or [])
    if card is None:
        raise JobFailed("pick the next operation's objective at the Policy Office")
    task.log_info(f"Policies: the next operation offers {rewards}, picking {rewards[card]}")
    tap(task, CARDS[card])


def start_operation(task) -> bool:
    """Take one step through starting an operation: pick its objective, have the game assign the aides, or confirm either.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        False when neither step is on screen, so nothing was tapped.

    Raises:
        JobFailed: If no objective could be told from the others.
    """
    picking = text_in_region(task, OBJECTIVE, EVERYWHERE)
    if not picking and not text_in_region(task, AIDES, EVERYWHERE):
        return False
    if colour_share(patch_of(frame_of(task), COMPLETE_FILL), BLUE_LOW, BLUE_HIGH) >= MIN_BLUE:
        tap(task, COMPLETE)
    elif picking:
        pick_card(task)
    else:
        # Aides only add lines of dialogue, so the game's own pick is as good as any.
        tap(task, AUTO_ASSIGN)
    return True
