"""Plan Daily's Simulation entries: which stage, at which Difficulty and Combat Efficiency, for what the goal list is short of.

Nothing here reads the screen or presses anything. Daily's Simulation step asks `next_entry` on each formation it meets
and presses only what the screen then proves. The plan reads the goal file the invest step wrote: each short action
names the stage that drops its material, and the Units cost tells the material's tier, so lines of one stage and tier
share one stock. The goal list's order decides which unit is served first; inside one unit its Promotion comes before
its Partner's Promotion and its Potential nodes. Whatever the plan wants, it never spends below `Aether to Keep`, never
more than the Aether read when the step started, and never more than `MAX_ENTRIES` entries a Daily.

The record file keeps what the next Daily must know: each stage's last win, loss and entry by Difficulty, the entry before
it when no outcome followed that one, and when each material was last farmed with the count read then. A material whose
count has not risen over two goal files read after farming it is left alone for `DROP_DAYS`, so a stage that does not
drop what the plan expects cannot take every day's Aether. `data/` is in `.gitignore`.
"""

import json
import math
import os
from collections import namedtuple
from datetime import datetime, timedelta

from src.en.game_battle import COMBATANT_ATTRIBUTE
from src.en.game_quality import COMBATANT_CLASS
from src.en.invest import NODE_01, NODE_02, PARTIAL, PARTNER_CLASS, PARTNER_PROMOTION, PROMOTION, VISITED
from src.en.spend_guard import folded

RECORD_FILE = os.path.join("data", "sim_record.json")
# A goal file or line older than this is stale: Daily runs daily, so a skipped day changes nothing in between.
GOALS_AGE = timedelta(hours=72)
# How long a loss at Difficulty 3 keeps a stage at Difficulty 2, how long a win spares the next entries the probe, and
# how long a material that did not move is left alone.
LOSS_DAYS = timedelta(days=7)
WIN_DAYS = timedelta(days=7)
DROP_DAYS = timedelta(days=7)
# One run costs 20 Aether at every Difficulty, and Combat Efficiency multiplies it, at most 6 times.
RUN_COST = 20
MAX_EFFICIENCY = 6
MAX_ENTRIES = 12
# What the materials with an unknown yield or an unread count may take together in one Daily.
UNKNOWN_AETHER = 120
HARD, NORMAL = 3, 2
# The Difficulty each `Recommended` level stands for. The strip's digits misread (`5` for `2`), the level does not.
DIFFICULTY_OF_LEVEL = {1: 1, 10: 2, 20: 3, 30: 4, 40: 5}

LEVEL_UP_STAGE = "Combatant Level Up Materials"
COMBATANT_PROMOTION, PARTNER, POTENTIAL, GROWTH = "combatant promotion", "partner promotion", "potential", "growth"
# Each stage family by the start of its name, with the Combat Training tab that lists it.
FAMILIES = (("Combatant Promotion Materials - ", COMBATANT_PROMOTION, "Combatants"), ("Partner Promotion Materials - ", PARTNER, "Partners"),
            ("Potential Materials - ", POTENTIAL, "Potential"), (LEVEL_UP_STAGE, GROWTH, "Growth"))
SINGULAR_PARTNER = "Partner Promotion Material - "
# The material tier by the short action's Units cost. The Combatant's 70,000 and 150,000 Promotions take the same blue
# Manual; 250,000 and up take premium Manuals v1 never plans. A Partner's 10 to 20 takes a brown Certificate (12,000), its
# 20 to 30 a blue one (28,000). A Potential node's cost tells its stone.
TIERS = {
    COMBATANT_PROMOTION: {30_000: "brown", 70_000: "blue", 150_000: "blue", 250_000: None, 500_000: None},
    PARTNER: {12_000: "brown", 28_000: "blue"},
    POTENTIAL: {3_000: "small", 12_000: "large"},
}
# Materials per run by family, tier and Difficulty, pessimistic. None is unknown: one entry a Daily. 0 is never planned there.
YIELDS = {
    (COMBATANT_PROMOTION, "brown"): {NORMAL: 6, HARD: 4.5},
    (COMBATANT_PROMOTION, "blue"): {NORMAL: 0.4, HARD: 1.5},
    (PARTNER, "brown"): {NORMAL: 5, HARD: 5},
    (PARTNER, "blue"): {NORMAL: 0, HARD: None},
    (POTENTIAL, "small"): {NORMAL: 6, HARD: 6},
    (POTENTIAL, "large"): {NORMAL: 2, HARD: 2},
}
# Inside one goal unit: its own Promotion lifts its level cap, so it comes first, then its Partner's, then its nodes.
ACTION_RANK = {PROMOTION: 0, PARTNER_PROMOTION: 1, NODE_01: 2, NODE_02: 2}

Key = namedtuple("Key", "id stage tier family unit rank need have short read_at unknown units")
Plan = namedtuple("Plan", "stage difficulty efficiency key why unknown")


def family_of(stage):
    """Give a stage's family and its Combat Training tab, or `(None, None)` for a name no family starts.

    The list writes one Partner row `Partner Promotion Material - Vanguard`, so `Material` counts as `Materials` there.
    """
    named = "Partner Promotion Materials - " + stage[len(SINGULAR_PARTNER):] if stage.startswith(SINGULAR_PARTNER) else stage
    return next(((family, tab) for start, family, tab in FAMILIES if named.startswith(start)), (None, None))


def known_stages():
    """Give every stage name a goal line may name, as the Simulation list writes it."""
    classes = {name.title() for name in COMBATANT_CLASS.values()}
    return ({f"Combatant Promotion Materials - {name}" for name in classes}
            | {f"Partner Promotion Materials - {name}" for name in PARTNER_CLASS.values()}
            | {f"Potential Materials - {name}" for name in COMBATANT_ATTRIBUTE.values()})


def same_stage(text, stage):
    """Say whether a box reads a stage's name, folded, with `Material` and `Materials` taken as one."""
    def plain(words):
        return folded(words).replace("materials", "material")
    return plain(text) == plain(stage)


def difficulty_of_level(text):
    """Give the Difficulty a `Recommended` level such as `LV.20` stands for, or None when it reads as none of them."""
    digits = "".join(char for char in folded(text) if char.isdigit())
    return DIFFICULTY_OF_LEVEL.get(int(digits)) if digits and folded(text).startswith("lv") else None


def when(text):
    """Parse a time the goal or record file holds, or None for anything else, a time with a zone included.

    The files hold local times without a zone, and a zoned one cannot be compared with them.
    """
    try:
        moment = datetime.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return None
    return moment if moment is None or moment.tzinfo is None else None


def zoned(text):
    """Say whether a time the files hold carries a time zone, which neither file is ever written with."""
    try:
        return isinstance(text, str) and datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        return False


def damaged_line(line):
    """Say whether a goal line has a shape the invest step never writes: a list or dict for a name or time, or a zoned time."""
    return isinstance(line, dict) and (any(isinstance(line.get(field), (list, dict)) for field in ("unit", "stage", "action", "read_at"))
                                       or zoned(line.get("read_at")))


def damaged_record(data):
    """Say whether the record has a shape Daily never writes: an entry that is not a dict, or a time or count of the wrong kind."""
    for part, counts in (("results", ()), ("farmed", ("have", "flat"))):
        for entry in data[part].values():
            if not isinstance(entry, dict):
                return True
            for field, value in entry.items():
                wanted = int if field in counts else str
                if value is not None and (not isinstance(value, wanted) or isinstance(value, bool) or zoned(value)):
                    return True
    return False


def load_goals(path, now):
    """Read the goal file's lines, or None when it is missing, malformed, damaged, the old bare list or older than `GOALS_AGE`.

    Args:
        path: The goal file.
        now: The time now.

    Returns:
        The list of lines, or None.
    """
    data = read_goal_file(path, now)
    return data["lines"] if data is not None else None


def unread_units(path, now, units):
    """Name the goal units a fresh goal file has not read, neither whole nor in part.

    Args:
        path: The goal file.
        now: The time now.
        units: The goal units, in goal order.

    Returns:
        The list of those units, in goal order, or None when there is no fresh goal file.
    """
    data = read_goal_file(path, now)
    if data is None:
        return None
    read = {row.get("unit"): row.get("read") for row in data["units"] if isinstance(row, dict)}
    return [unit for unit in units if read.get(unit) not in (VISITED, PARTIAL)]


def read_goal_file(path, now):
    """Read the goal file whole, or None when it is missing, malformed, damaged, the old bare list or older than `GOALS_AGE`."""
    try:
        if now - datetime.fromtimestamp(os.path.getmtime(path)) > GOALS_AGE:
            return None
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list) or not isinstance(data.get("units"), list):
        return None
    if any(damaged_line(line) for line in data["lines"]):
        return None
    return data


def count(value):
    """Give a counter number the goal file holds, or None for a missing or misread one."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def material_keys(lines, units, now):
    """Merge the goal lines worth farming into one key per stage and tier, in the order they are farmed.

    A line counts only for a goal unit, a known stage and a read within `GOALS_AGE`; a gate line names no stage and drops
    out, and so does one already met. Lines of one stage and tier share one stock: the need adds up, the stock is the one
    read last. A key with no counted line but a line whose counter did not read is planned as an unknown count.

    Args:
        lines: The goal file's lines.
        units: The goal units in order.
        now: The time now.

    Returns:
        The keys, ordered by the first goal unit each serves, then by that unit's own order of needs.
    """
    stages = known_stages()
    merged = {}
    for line in lines:
        if not isinstance(line, dict) or line.get("unit") not in units or line.get("stage") not in stages:
            continue
        read_at = when(line.get("read_at"))
        if read_at is None or now - read_at > GOALS_AGE or line.get("action") not in ACTION_RANK:
            continue
        family, _ = family_of(line["stage"])
        cost = count(line.get("units"))
        tier = TIERS.get(family, {}).get(cost, f"cost {cost}") if cost is not None else "cost unread"
        if tier is None:
            continue
        have, need = count(line.get("have")), count(line.get("need"))
        if have is not None and need is not None and have >= need:
            continue
        place = (units.index(line["unit"]), ACTION_RANK[line["action"]])
        entry = merged.setdefault((line["stage"], tier), {"place": place, "family": family, "need": 0, "have": None, "read": None,
                                                          "latest": read_at, "counted": False, "units": []})
        entry["place"] = min(entry["place"], place)
        entry["latest"] = max(entry["latest"], read_at)
        if line["unit"] not in entry["units"]:
            entry["units"].append(line["unit"])
        if have is None or need is None:
            continue
        entry["need"] += need
        if not entry["counted"] or read_at >= entry["read"]:
            entry["have"], entry["read"] = have, read_at
        entry["counted"] = True
    keys = []
    for (stage, tier), entry in merged.items():
        short = entry["need"] - entry["have"] if entry["counted"] else None
        if short is not None and short <= 0:
            continue
        unit_index, rank = entry["place"]
        keys.append(Key(f"{stage}|{tier}", stage, tier, entry["family"], unit_index, rank, entry["need"] if entry["counted"] else None,
                        entry["have"], short, entry["latest"], not entry["counted"], entry["units"]))
    return sorted(keys, key=lambda key: (key.unit, key.rank, key.unknown))


def load_record(path=None):
    """Read the record file, or an empty record when it is missing, malformed or damaged."""
    try:
        with open(path or RECORD_FILE, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        data = {}
    for part in ("results", "farmed"):
        if not isinstance(data.get(part), dict):
            data[part] = {}
    return {"results": {}, "farmed": {}} if damaged_record(data) else data


def save_record(record, path=None):
    """Write the record file whole, through a file beside it, so a failed write leaves the old one as it was."""
    path = path or RECORD_FILE
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    partial = path + ".tmp"
    try:
        with open(partial, "w", encoding="utf-8") as file:
            json.dump(record, file, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(partial, path)
    except BaseException:
        if os.path.exists(partial):
            os.remove(partial)
        raise


def stamp(moment):
    """Write a time as the record holds it."""
    return moment.isoformat(timespec="seconds")


def result_of(record, stage, difficulty):
    """Give one stage's results at one Difficulty from the record, creating the entry."""
    return record["results"].setdefault(f"{stage}|{difficulty}", {})


def note_entered(record, plan, key, now):
    """Mark an entry as made before its fight, and the material as farmed with the count the plan read.

    When no win or loss followed the entry before it, that entry is kept as `unresolved`: two entries in a row with no
    outcome count as lost, so fights that keep ending on a screen Daily does not know cannot keep the stage at Difficulty 3.
    """
    result = result_of(record, plan.stage, plan.difficulty)
    earlier = open_entry(result, now)
    if earlier is not None:
        result["unresolved"] = stamp(earlier)
    else:
        result.pop("unresolved", None)
    result["entered"] = stamp(now)
    if key is not None:
        farmed = record["farmed"].setdefault(key.id, {})
        farmed.update({"at": stamp(now), "read": stamp(key.read_at), "have": key.have})


def note_outcome(record, stage, difficulty, won, now):
    """Mark the latest entry at a stage and Difficulty as won or lost."""
    result_of(record, stage, difficulty)["won" if won else "lost"] = stamp(now)


def latest_outcome(result):
    """Give when one stage and Difficulty last ended in a win or a loss, or None."""
    return max((moment for moment in (when(result.get("won")), when(result.get("lost"))) if moment is not None), default=None)


def open_entry(result, started):
    """Give when the last entry at one stage and Difficulty was made, if that was before `started` and no outcome followed it."""
    entered, outcome = when(result.get("entered")), latest_outcome(result)
    return entered if entered is not None and entered < started and (outcome is None or entered > outcome) else None


def last_loss(record, stage, difficulty, started):
    """Give when a stage was last lost at a Difficulty.

    A loss is one Daily saw, or the second of two entries in a row made before this step with no outcome after either.
    One such entry alone is no loss: a timeout or a stop says nothing about the fight, so the next entry probes instead.
    """
    result = record["results"].get(f"{stage}|{difficulty}", {})
    lost, entered, earlier, outcome = when(result.get("lost")), open_entry(result, started), when(result.get("unresolved")), latest_outcome(result)
    if entered is not None and earlier is not None and earlier < entered and (outcome is None or outcome < earlier):
        lost = max(lost, entered) if lost is not None else entered
    return lost


def last_win(record, stage, difficulty):
    """Give when a stage was last won at a Difficulty, or None."""
    return when(record["results"].get(f"{stage}|{difficulty}", {}).get("won"))


def observe(record, keys, now):
    """Judge each material farmed since its last read against the goal file read after it, once per farming.

    A count that rose clears the material. One that did not, two farmings in a row, leaves it alone for `DROP_DAYS`.

    Args:
        record: The record, changed in place.
        keys: The keys from the goal file read now.
        now: The time now.

    Returns:
        The words for each material dropped now.
    """
    words = []
    for key in keys:
        farmed = record["farmed"].get(key.id)
        if not farmed or when(farmed.get("read")) is None or key.read_at <= when(farmed["read"]) or farmed.get("judged") == farmed["read"]:
            continue
        farmed["judged"] = farmed["read"]
        risen = key.have is not None and isinstance(farmed.get("have"), int) and key.have > farmed["have"]
        farmed["flat"] = 0 if risen else farmed.get("flat", 0) + 1
        if farmed["flat"] >= 2:
            farmed["flat"] = 0
            farmed["dropped"] = stamp(now + DROP_DAYS)
            words.append(f"{key.stage} ({key.tier}): no change after farming it on two days, left alone for {DROP_DAYS.days} days; check the panel")
    return words


def dropped(record, key, now):
    """Say whether a material is left alone for now."""
    until = when(record["farmed"].get(key.id, {}).get("dropped"))
    return until is not None and now < until


def read_before_farmed(record, key, started):
    """Say whether a material was farmed by an earlier Daily after the goal file's last read of it, so its count is stale."""
    at = when(record["farmed"].get(key.id, {}).get("at"))
    return at is not None and at < started and key.read_at < at


def difficulty_for(record, stage, today, now, started):
    """Choose a stage's Difficulty: 3, unless it is locked today or was lost at 3 within `LOSS_DAYS`, then 2."""
    if stage in today["locked"]:
        return NORMAL
    lost = last_loss(record, stage, HARD, started)
    return NORMAL if lost is not None and now - lost < LOSS_DAYS else HARD


def probing(record, stage, difficulty, now, started):
    """Say whether an entry is the Efficiency 1 probe.

    That is Difficulty 3 on a stage with no win there within `WIN_DAYS`, or whose last entry there before this step has no outcome.
    """
    won = last_win(record, stage, HARD)
    unresolved = open_entry(record["results"].get(f"{stage}|{HARD}", {}), started) is not None
    return difficulty == HARD and (won is None or now - won >= WIN_DAYS or unresolved)


def budget(aether, keep, start, spent):
    """Give the Aether the next entry may use: above the keep, and never more than the step started with."""
    return max(min(aether - keep, start - keep - spent), 0)


def next_entry(keys, record, today, aether, keep, start, now, started, units):
    """Plan the next entry, or say why there is none.

    Args:
        keys: The materials from `material_keys`, in order, or None when there is no fresh goal file.
        record: The record.
        today: This Daily's state: `entries` made (dicts with `key`, `stage`, `difficulty`, `efficiency`), `locked` stages
            where Difficulty 3 cannot be chosen today, `missing` stages the list did not show, and `notes`, a set of words
            already said.
        aether: The Aether read now.
        keep: `Aether to Keep`.
        start: The Aether read when the step started.
        now: The time now.
        started: When the step started.
        units: The goal units in order.

    Returns:
        A `Plan`, or a string saying why no entry is planned.
    """
    entries = today["entries"]
    if len(entries) >= MAX_ENTRIES:
        return f"{MAX_ENTRIES} entries made"
    spent = sum(entry["efficiency"] * RUN_COST for entry in entries)
    left = budget(aether, keep, start, spent)
    if left < RUN_COST:
        return "the Aether for today is spent" if entries else f"Aether {aether} is under one run ({RUN_COST})"
    unknown_spent = sum(entry["efficiency"] * RUN_COST for entry in entries if entry.get("unknown"))
    for key in keys or ():
        if key.stage in today["missing"] or dropped(record, key, now) or read_before_farmed(record, key, started):
            continue
        difficulty = difficulty_for(record, key.stage, today, now, started)
        rate = YIELDS.get((key.family, key.tier), {}).get(difficulty)
        if rate == 0:
            today["notes"].add(f"{key.stage} ({key.tier}) needs Difficulty 3")
            continue
        made = [entry for entry in entries if entry["key"] == key.id]
        if key.unknown or rate is None:
            if made:
                continue
            wanted = (UNKNOWN_AETHER - unknown_spent) // RUN_COST
            why = "count unread" if key.unknown else "yield unknown"
            unknown = True
        else:
            wanted = math.ceil(key.short / rate) - sum(entry["efficiency"] for entry in made)
            why, unknown = f"{key.have}/{key.need}", False
        if wanted < 1:
            continue
        efficiency = 1 if probing(record, key.stage, difficulty, now, started) else min(MAX_EFFICIENCY, left // RUN_COST, wanted)
        return Plan(key.stage, difficulty, efficiency, key, why, unknown)
    stage = fallback_stage(units, today)
    if stage is None:
        return "no stage left to farm"
    difficulty = difficulty_for(record, stage, today, now, started)
    efficiency = 1 if probing(record, stage, difficulty, now, started) else min(MAX_EFFICIENCY, left // RUN_COST)
    return Plan(stage, difficulty, efficiency, None, "no fresh goal file" if keys is None else "fallback", False)


def fallback_stage(units, today):
    """Give the stage farmed when no goal line takes the Aether: the first goal unit's Potential stones, else Level Up materials."""
    first = COMBATANT_ATTRIBUTE.get(units[0]) if units else None
    for stage in ((f"Potential Materials - {first}",) if first else ()) + (LEVEL_UP_STAGE,):
        if stage not in today["missing"]:
            return stage
    return None
