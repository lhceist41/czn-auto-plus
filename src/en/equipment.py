"""Decide who gets a piece of equipment, what is worth buying, what to extract, and refuse to pass over a Mythic one.

Nine narrow changes inside `handle_equipment`, the shop and the Tasks page. None copies a handler. The Equipment
screen marks the row with a free slot of the right kind "Recommended", and upstream never reads it - it picks
by the save-scum target instead, or by whoever is listed first on every Sortie run, since only Chaos carries
that setting.
"""

from ok import Logger

from src.en import rewards
from src.en.dashboard import TEAM_GEAR
from src.en.game_quality import EQUIPMENT_RARITY
from src.en.handlers import StandIn, loaded, register, standing_in, wrap
from src.en.overrides import EXTRACT_SPARE
from src.en.quality import EQUIPMENT_INDEX, grade
from src.en.rewards import EQUIPMENT_KEYS
from src.en.screen import (COMBATANT_NAME_POINTS, PAGE_CLOSE, centre_of, combatant_names, combatant_slot_points, lines_in,
                           text_in_region)
from src.en.state import GEAR, say_once

logger = Logger.get_logger(__name__)

# The caption on the banner. `ocr.po` rewrites the client's "Recommended" into this literal.
RECOMMENDED = "推荐"
# Where the banner can appear, as (x1, y1, x2, y2). It is drawn over the combatant column on the right, so
# the left bound keeps the card being offered - which reaches to about 0.54 - out of the search.
BANNER_REGION = (0.560, 0.150, 1.000, 0.950)
# One row's pitch, measured off the captured screen as 241px of 1080. A tag further below the banner than
# this belongs to a lower row, not the banner's own.
ROW_PITCH = 0.223

# The caption the client prints under a Mythic piece. Matched in English because nothing in `ok_tasks/` looks
# for it, so there is no Chinese literal for the catalog to rewrite it into.
MYTHIC = "mythic"
# Where that caption sits, as (x1, y1, x2, y2). Under the offered piece on the left, well clear of the
# combatant column, where item names would otherwise supply the same word.
MYTHIC_REGION = (0.050, 0.660, 0.600, 0.800)
# The violet the client frames a Mythic slot in, as (red, green, blue). Measured off the Equipment screen,
# where all six Mythic slots two captures showed sat within three of it, and no other slot within ninety.
# Nothing in `ok_tasks/` has a constant for it - upstream names Normal and Epic and calls the rest Mythic.
MYTHIC_RGB = (137, 82, 164)
# Where the equipment handler taps to hand a piece over. The x is upstream's own and the y picks the row, so a
# tap here is the piece changing hands - the one thing the screen cannot be read for, because the client has
# not drawn it yet when the slots are read.
HANDOVER_X = 0.756
# Upstream's install-screen caption and where it reads it.
INSTALL_HINT = "请选择主战员"
INSTALL_HINT_POINT = (0.921, 0.135)
# The bottom band upstream reads its buttons from, and the captions that show it has finished sliding in. Until then the slots
# are mid-fade, and upstream reads any colour it does not know as its top grade.
BUTTON_BAND = (0.013, 0.881, 0.992, 0.994)
BUTTONS = ("提炼", "确认", "取消", "购买")
# Names each change in the shared record of what a function already carries.
RECOMMENDED_TAG = "recommended combatant"
MYTHIC_TAG = "mythic equipment"
SLOT_TAG = "every combatant's slots"
PLACEMENT_TAG = "mythic placement"
TEAM_GEAR_TAG = "team equipment"
PICK_TAG = "mythic pick"
SELECTED_TAG = "recommended already selected"
UPGRADE_TAG = "upgrades only"
LISTS_TAG = "lists empty while extracting"
DRAWN_TAG = "waits for the install screen"
# The client's own grade for a Mythic piece, in `EQUIPMENT_RARITY`.
MYTHIC_GRADE = "UNIQUE"


# Where the run keeps what it last saw of every combatant's three equipment slots, as a list per combatant.
# Upstream keeps the same thing for the save-data combatant alone, and only ever for the slot it is filling.
SLOTS = "_en_slots"
# The credits a shop visit needs in hand to start buying generated equipment. Below this, without a spree already
# open, the run leaves the shelf's equipment alone and keeps what it has for the cards.
SPREE_START = 600
# Where an open spree stops. Inclusive: at exactly this many credits the spree is over.
SPREE_END = 300
# Where the run keeps the shop visit its spree belongs to, so the spree ends with the visit.
SPREE = "_en_spree"
# Upstream `handle_shop`'s shelf geometry: the band its credit icons are found in, and where each item's price and name
# sit from an icon's centre. The name band is (left, top, right, bottom) offsets.
SHELF_ICONS = (0.019, 0.761, 0.979, 0.890)
SHELF_PRICE = (0.099, -0.001)
SHELF_NAME = (-0.013, -0.247, 0.120, -0.105)
# What the colour read hands back for a slot with nothing in it. `None` means it could not see, which is a
# different thing and must not be read as room to spare.
EMPTY_SLOT = ""
# What a slot with nothing in it is called in the Tasks page's row. A dash rather than a word, because most of
# the nine slots read this way early in a run and the row scans better when only what is worn carries a name.
EMPTY_TIER = "-"
# What the top bucket is called once a colour has confirmed it, and what an unconfirmed one is called instead.
# Upstream has no second answer - folding the unplaceable into its top bucket is how a toast-dimmed slot came
# to read as the rarest thing in the game.
MYTHIC_TIER = "Mythic"
UNKNOWN_TIER = "?"
# What each of upstream's own quality buckets is called on this client, where every one of its names is a tier
# out. Thirteen pieces the logs name, checked against the client's own rarity table: `普通` is RARE, `史诗` is
# LEGEND, and `传说` is UNIQUE - which the client itself calls Mythic in the only line where it names a tier,
# so that is the word the row uses. The top bucket is missing on purpose: upstream puts every colour it cannot
# place there, so it is the one answer that has to be checked rather than translated.
BUCKET_TIERS = {EMPTY_SLOT: EMPTY_TIER, "普通": "Rare", "史诗": "Legend"}
# Upstream's top quality bucket. Nothing in `ok_tasks/` knows the word Mythic, but the colour it reads off a
# Mythic piece - a violet no other tier uses - is the one that falls through to this, so the two coincide.
TOP_QUALITY = "传说"

_patched = False


def recording_offers(read_info):
    """Make a stand-in for `_equipment_info` that keeps every piece it reads.

    Args:
        read_info: The reader to stand in for, upstream's or another patch's.

    Returns:
        The list the pieces collect in, and the stand-in.
    """
    offered = []

    def noted(task, *args, **kwargs):
        info = read_info(task, *args, **kwargs)
        if info:
            offered.append(info)
        return info

    return offered, noted


def recommended_banner(task):
    """Find the client's "Recommended" banner in the current OCR pass.

    Args:
        task: The running task, whose `all_texts` holds that pass.

    Returns:
        The banner's box, or None when no row carries one.
    """
    return text_in_region(task, RECOMMENDED, BANNER_REGION)


def recommended_row(task, banner, level_tags):
    """Say which combatant row the banner belongs to.

    Paired by taking the nearest level tag below the banner, which leaves most of a row's height of slack
    either way. A log trap follows: upstream numbers combatants by that same list, so `第N号主战员` counts
    from the recommended row rather than from the top of the screen.

    Args:
        task: The running task, for the screen's size.
        banner: The banner's box, or None.
        level_tags: The level tags `_find_member_level_tags` found, top to bottom.

    Returns:
        The index of the banner's row, or None when it cannot be paired with one.
    """
    if banner is None or not level_tags:
        return None
    banner_y = (banner.y + banner.height / 2) / task.height
    nearest = None
    for index, tag in enumerate(level_tags):
        gap = (tag.y + tag.height / 2) / task.height - banner_y
        # Only a tag below the banner and inside the same row. A tag above belongs to the row before it, and
        # one a full pitch below belongs to the row after.
        if gap <= 0 or gap >= ROW_PITCH:
            continue
        if nearest is None or gap < nearest[1]:
            nearest = (index, gap)
    return nearest[0] if nearest else None


def mythic_offer(task):
    """Report whether the piece on offer is Mythic.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the client's one-per-combatant caption is under the offered piece.
    """
    return text_in_region(task, MYTHIC, MYTHIC_REGION) is not None


def is_mythic_colour(utils, rgb):
    """Say whether an equipment slot's frame colour is the violet the client draws around a Mythic piece.

    Args:
        utils: The module carrying the colour compare, so the tolerance stays upstream's one.
        rgb: The colour read off the slot, or None when it could not be read.

    Returns:
        True only on a positive match, so an unreadable slot is never one.
    """
    return utils._rgb_is_close(rgb, MYTHIC_RGB)


def has_room_for_mythic(utils, colours, slot):
    """Say whether a combatant could legally take the Mythic on offer.

    Decided by matching `MYTHIC_RGB` outright rather than by upstream's top bucket, which is only reliable in
    one direction: every Mythic lands in it, but so does any slot too dim to match a constant - an empty slot
    at `RGB=(24, 37, 46)` read as one, and the toast drawn over a refused click dims a whole row into it.

    Args:
        utils: The module carrying the colour compare.
        colours: That combatant's three slot frame colours, in slot order.
        slot: The slot the piece on offer belongs in.

    Returns:
        True unless a Mythic already sits in one of the other two slots. One in the slot being filled is only a
        swap, which leaves the combatant wearing the single Mythic the client allows.
    """
    return not any(index != slot and is_mythic_colour(utils, rgb) for index, rgb in enumerate(colours))


def row_readings(task, utils, rows):
    """Read every combatant's three equipment slots off the screen listing them.

    Upstream's row reader already probes those points and throws the colours away behind a quality bucket.
    Borrowing it, rather than measuring the offsets again here, keeps the positions upstream's own, and one
    pass answers both questions - the bucket the shop compares against, and the colour a tier is named from.

    Args:
        task: The running task, holding the frame to read.
        utils: The module carrying the row reader and the colour probe.
        rows: The combatants' level tags, which the offsets are measured from.

    Returns:
        A `(qualities, colours)` pair, each one list of three entries per row in slot order. A colour is None
        where the slot could not be read.
    """
    original = utils._equipment_quality_at
    colours = []

    def probed(task_, point, allow_empty=False):
        quality, rgb = original(task_, point, allow_empty)
        colours[-1].append(rgb)
        return quality, rgb

    qualities = []
    with standing_in(utils, _equipment_quality_at=probed):
        for row in rows:
            colours.append([])
            qualities.append(utils._member_equipment_qualities(task, row))
    return qualities, colours


def tier_of(utils, quality, rgb):
    """Name the tier behind one slot reading.

    Args:
        utils: The module carrying the colour compare, whose tolerance is upstream's own.
        quality: The bucket upstream placed the slot in, which is `EMPTY_SLOT` for a slot holding nothing.
        rgb: The colour the slot's frame was drawn in, or None where it could not be read.

    Returns:
        The client's name for that tier, or `UNKNOWN_TIER` for a colour upstream could not place and the
        Mythic violet does not match either.
    """
    if quality in BUCKET_TIERS:
        return BUCKET_TIERS[quality]
    return MYTHIC_TIER if is_mythic_colour(utils, rgb) else UNKNOWN_TIER


def slot_tier(task, utils, point):
    """Name the tier held in the equipment slot framed at a point.

    Args:
        task: The running task, holding the frame to read.
        utils: The module carrying the colour read, whose buckets and tolerances are upstream's own.
        point: Where on the slot's frame to sample, as `(x, y)` in screen fractions.

    Returns:
        The client's name for that tier.
    """
    return tier_of(utils, *utils._equipment_quality_at(task, point, allow_empty=True))


def worn_line(columns):
    """Write out what a team is wearing as the one line the Equipment row holds.

    Args:
        columns: One list of three tier names per combatant, in the order the screen lists them.

    Returns:
        The line. Empty when not one slot could be read, because a frame that gave nothing must leave the row
        saying what it already said rather than overwrite it with unknowns.
    """
    if all(tier == UNKNOWN_TIER for tiers in columns for tier in tiers):
        return ""
    return ", ".join("/".join(tiers) for tiers in columns)


def report_worn(task, columns):
    """Leave what the team is wearing where the Tasks page's Equipment row reads it.

    Both screens that show all three combatants report through here, so the row's wording and its
    leave-it-alone rule are written once.

    Args:
        task: The running task, which is where the row is read back from.
        columns: One list of three tier names per combatant.

    Returns:
        The line, empty when the reading gave nothing and the row was left as it was.
    """
    line = worn_line(columns)
    if line and line != getattr(task, TEAM_GEAR, None):
        setattr(task, TEAM_GEAR, line)
        logger.info(f"the team is wearing {line}")
    return line


def team_equipment(task, utils, columns=range(len(COMBATANT_NAME_POINTS))):
    """Read every combatant's three equipment slots off the Combatants screen.

    Args:
        task: The running task, holding the frame to read.
        utils: The module carrying the colour read.
        columns: Which columns to read, counted from the left. All three by default, and only the named ones for a smaller team.

    Returns:
        One list of three tier names per combatant, left to right, so a list's place is which combatant it
        belongs to.
    """
    return [[slot_tier(task, utils, point) for point in combatant_slot_points(column)]
            for column in columns]


def reading_the_team_gear(handler, utils, utils_chaos):
    """Wrap `handle_archive_target_member` so the team's gear is read while its page is still open.

    The capture's last act is to tap the page closed and sleep a second, and `all_texts` survives that while
    `frame` does not - a read afterwards gets the names off the held OCR pass and the pixels off whatever the
    client has drawn since, which reported nine slots as empty and unknown. Riding its taps puts the read back
    on the frame it was looking at. The first tap made while all three names are on screen is the one: the tap
    before it selects the tab and happens ahead of the capture's own OCR, so the names are not all there yet.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module carrying the name and colour reads.
        utils_chaos: The module the capture taps through, which is the seam the read rides.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        original = utils_chaos._move_and_click
        worn = []

        def tapped(task_, x, y):
            names = [] if worn else combatant_names(task_, utils)
            # A team of fewer than three never fills every column, so the close tap reads the columns that have a name.
            if names and (all(names) or ((x, y) == PAGE_CLOSE and any(names))):
                worn.append(report_worn(task_, team_equipment(task_, utils, [column for column, name in enumerate(names) if name])))
            return original(task_, x, y)

        with standing_in(utils_chaos, _move_and_click=tapped):
            handled = handler(task)
        if handled and not worn:
            # Loud on purpose. The read is placed by shape rather than by name, so a capture that stops
            # tapping while its names are up would leave the row quietly saying what it said before.
            logger.warning("the Combatants page was captured without its equipment being read, so the "
                           "Equipment row keeps what it had")
        return handled

    return wrapped


def offering_mythic_where_it_fits(handler, utils):
    """Wrap `handle_equipment` so a Mythic is only ever offered to a combatant that can wear it.

    Rows are withheld rather than the click intercepted, because upstream already knows what to do with each
    case. Fewer rows and it picks among the ones left. None at all and it extracts the piece, or cancels when a
    shop is the one offering it. All three are the right answer, and none needs a handler of its own.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `_equipment_info` and `_find_member_level_tags`, the seams this reads through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        read_info, find_rows = utils._equipment_info, utils._find_member_level_tags
        slot = None

        def noted(task_, *args, **kwargs):
            nonlocal slot
            info = read_info(task_, *args, **kwargs)
            if info:
                slot = info["slot"]
            return info

        def fitting(task_, *args, **kwargs):
            rows = find_rows(task_, *args, **kwargs)
            # Read here rather than up front: this is only reached on a confirmed install-equipment page, and
            # the rows are only worth probing for a piece the one-per-combatant rule applies to at all.
            if not rows or slot is None or not mythic_offer(task_):
                return rows
            _, colours = row_readings(task_, utils, rows)
            fits = [row for row, rgbs in zip(rows, colours) if has_room_for_mythic(utils, rgbs, slot)]
            if len(fits) < len(rows):
                logger.info(f"{len(rows) - len(fits)} of {len(rows)} combatants already wear a Mythic outside slot {slot + 1}, so this one is not offered to them")
            return fits

        with standing_in(utils, _equipment_info=noted, _find_member_level_tags=fitting):
            return handler(task)

    return wrapped


class RecommendedChoice(StandIn):
    """Stands in for `random` while the equipment handler runs, so a random pick of combatants takes the recommended one.

    Upstream hands whatever the save-data combatant turns down to `random.choice` of the other rows. Anything
    that is not a list holding the recommended row falls through to the real module.
    """

    # The recommended row's level tag, once the handler has read the rows. A class attribute, so the lookup never
    # reaches `StandIn.__getattr__`.
    row = None

    def choice(self, sequence):
        """Take the recommended row when it is on offer, otherwise defer to the real module.

        Args:
            sequence: Whatever upstream is choosing between.

        Returns:
            One item from the sequence.
        """
        # By identity: the rows upstream chooses from are the same tag boxes the row reader handed it.
        if self.row is not None and any(item is self.row for item in sequence):
            logger.info("giving it to the recommended combatant rather than a random one")
            return self.row
        return self.original.choice(sequence)


def insisting_on_mythic(handler, utils):
    """Wrap `handle_equipment` so a Mythic piece is never passed over for a configured one.

    Upstream weighs the per-slot priority list before quality, so a configured piece already in the slot refuses
    anything not on that list, a Mythic included. A Mythic outranks any list entry, since there is no way to get a
    better one and only one may be worn at a time. The override stops at a slot already holding a Mythic, where
    swapping gains nothing, and upstream's one-per-combatant rule still runs after this.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `_should_install_equipment`, the seam the decision is changed through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        original = utils._should_install_equipment

        def insisted(task_, current_name, current_quality, new_equipment):
            install, reason = original(task_, current_name, current_quality, new_equipment)
            # Read here rather than up front: this is only reached on a confirmed equipment page, where the
            # caption is worth looking for, instead of on every frame of the run.
            if install or current_quality == TOP_QUALITY or not mythic_offer(task_):
                return install, reason
            logger.info(f"taking a Mythic over the configured piece, which upstream refused: {reason}")
            return True, "Mythic outranks the configured equipment"

        with standing_in(utils, _should_install_equipment=insisted):
            return handler(task)

    return wrapped


def is_mythic(task, piece):
    """Say whether the piece on offer is Mythic, by the client's grade table or the caption under it.

    Args:
        task: The running task, whose OCR pass carries the Mythic caption.
        piece: The offered piece as `_equipment_info` reports it.

    Returns:
        True for a Mythic.
    """
    # The caption scan last, as the only one that walks the OCR pass.
    return game_grade(piece) == MYTHIC_GRADE or mythic_offer(task)


def upgrading_only(handler, utils):
    """Wrap `handle_equipment` so a piece only goes to a combatant it upgrades, and with `EXTRACT_SPARE` on only a Mythic goes anywhere.

    Rows are withheld, as for a Mythic, so upstream's own branches finish the job: with none left it extracts the piece, or cancels
    a shop's purchase. A free slot shows as the banner and a listed piece outranks rarity, so both are left to the patches placing them.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding the row reader, `_equipment_info`, the quality ranks and the config reader, the seams this reads through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        find_rows = utils._find_member_level_tags
        offered, noted = recording_offers(utils._equipment_info)

        def upgraded(task_, *args, **kwargs):
            rows = find_rows(task_, *args, **kwargs)
            if not rows or not offered or is_mythic(task_, offered[-1]):
                return rows
            piece = offered[-1]
            if utils._get_config_value(task_, EXTRACT_SPARE, False):
                logger.info(f"{EXTRACT_SPARE} is on and {piece['name']} is not Mythic, so nobody is offered it")
                return []
            ranks = utils._EQUIPMENT_QUALITY_RANKS
            # An unread grade leaves every row, rather than extracting a piece that may have been worth keeping.
            if piece.get("rank") is not None or not piece.get("quality") or recommended_banner(task_) is not None:
                return rows
            qualities, _ = row_readings(task_, utils, rows)
            slot, offered_rank = piece["slot"], ranks[piece["quality"]]
            # Empty slots are filled before any worn piece is replaced.
            empty = [row for row, held in zip(rows, qualities) if held[slot] == EMPTY_SLOT]
            if empty:
                if len(empty) < len(rows):
                    logger.info(f"slot {slot + 1} is empty on {len(empty)} of {len(rows)} combatants, so only they are offered {piece['name']}")
                return empty
            # An unread slot keeps its row, as upstream would have offered it anyway.
            kept = [row for row, held in zip(rows, qualities) if held[slot] is None or ranks.get(held[slot], 0) < offered_rank]
            if len(kept) < len(rows):
                logger.info(f"{piece['name']} upgrades slot {slot + 1} on {len(kept)} of {len(rows)} combatants, so only they are offered it")
            return kept

        with standing_in(utils, _equipment_info=noted, _find_member_level_tags=upgraded):
            return handler(task)

    return wrapped


def waiting_for_the_buttons(handler, utils):
    """Wrap `handle_equipment` so it skips an install screen whose buttons have not slid in yet.

    The frame is claimed, so no later handler acts on the half-drawn screen either, and the next frame is read once it settles.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `find_box_at_point`.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        hint = utils.find_box_at_point(task, *INSTALL_HINT_POINT)
        if hint and INSTALL_HINT in hint.name and not any(text_in_region(task, button, BUTTON_BAND) for button in BUTTONS):
            say_once(task, GEAR, "the install screen is still drawing, so it is read on the next frame")
            return True
        return handler(task)

    return wrapped


def listing_nothing_while_extracting(priority, utils):
    """Wrap `_equipment_priority` so the Equipment Slot lists read empty while `EXTRACT_SPARE` is on.

    Every non-Mythic piece is extracted then, so a listed one is too, and the Dellang Shop, which buys by these lists, never sells a Mythic.

    Args:
        priority: The list reader to wrap, upstream's or another patch's.
        utils: The module holding the config reader.

    Returns:
        The wrapped reader.
    """
    def wrapped(task, slot):
        return [] if utils._get_config_value(task, EXTRACT_SPARE, False) else priority(task, slot)

    return wrapped


def preferring_recommended(handler, utils):
    """Wrap `handle_equipment` so the recommended combatant is the one it gives to.

    It becomes the row upstream falls back to, and for a piece the user's priority list does not name, the row
    the save-data combatant stands down in favour of. A named piece, and a Mythic, still go where upstream's
    own comparison sends them. Sortie is left alone, having no save-data combatant to stand down.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding the row reader, the save-data binding, the install decision and `random`.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        read_rows, bind = utils._find_member_level_tags, utils._find_target_member_index
        decide = utils._should_install_equipment
        chooser = RecommendedChoice(utils.random)
        recommended, bound = [], []

        def preferred(task_, *args, **kwargs):
            tags = read_rows(task_, *args, **kwargs)
            # Read here rather than up front: upstream calls this once, on a confirmed install-equipment page,
            # so the banner is looked for on those frames instead of on every frame of the run. Reading the
            # task from the call rather than closing over the outer one also keeps a 6MB frame from being
            # captured by anything that outlives this call.
            row = recommended_row(task_, recommended_banner(task_), tags)
            if row is not None:
                chooser.row = tags[row]
                recommended.append(row)
            if not row:
                # Row 0 too: it is already where upstream falls back to, so there is nothing to move.
                return tags
            logger.info(f"the client recommends combatant {row + 1} of {len(tags)}, so it is preferred")
            return [tags[row], *tags[:row], *tags[row + 1:]]

        def noted(task_, *args, **kwargs):
            index = bind(task_, *args, **kwargs)
            bound.append(index)
            return index

        def decided(task_, current_name, current_quality, new_equipment):
            install, reason = decide(task_, current_name, current_quality, new_equipment)
            if not install or new_equipment.get("rank") is not None or not recommended:
                return install, reason
            # Nothing to stand down for in a mode carrying no save-data combatant, which falls to the banner
            # already, nor for a Mythic, whose banner row may have been dropped for having no room.
            if "刷存档主战员" not in getattr(task_, "default_config", {}) or mythic_offer(task_):
                return install, reason
            # The reorder above leaves the banner's row first, so a save-data combatant bound anywhere else is
            # one the banner is not on. Unbound, upstream gives the piece away without being asked to.
            if not bound or bound[-1] in (None, 0):
                return install, reason
            logger.info(f"the client recommends another combatant and the priority list does not name this "
                        f"piece, so the save-data combatant stands down: {reason}")
            return False, "the client recommends another combatant"

        with standing_in(utils, _find_member_level_tags=preferred, _find_target_member_index=noted,
                         _should_install_equipment=decided, random=chooser):
            return handler(task)

    return wrapped


def game_grade(piece):
    """Look up the client's own grade for a piece, since the choice screen's colour read samples one point for both pieces.

    Args:
        piece: A piece as `_equipment_info` reports it.

    Returns:
        The grade, such as `MYTHIC_GRADE`, or None for a name the client's table does not hold.
    """
    found = grade(piece.get("ocr_name") or piece.get("name") or "", EQUIPMENT_RARITY, EQUIPMENT_INDEX)
    return found[1] if found else None


def picking_mythic(handler, utils):
    """Wrap `handle_equipment` so the two-piece choice screen takes a Mythic over the other piece.

    Upstream picks by its priority list, then by an empty slot, then at random, and a live run took a Legend for an empty slot over a
    Mythic. The tap is redirected rather than the choice rewritten, so all three of upstream's branches are covered.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `_equipment_info` and `_move_and_click`, the seams this reads through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        tap = utils._move_and_click
        offered, noted = recording_offers(utils._equipment_info)

        def mythic_first(task_, x, y):
            # Upstream sets `click_position` on each piece after reading it, so only the choice screen's pieces carry one.
            picked = next((piece for piece in offered if piece.get("click_position") == (x, y)), None)
            mythic = next((piece for piece in offered if piece.get("click_position") and game_grade(piece) == MYTHIC_GRADE), None)
            if picked is not None and mythic is not None and game_grade(picked) != MYTHIC_GRADE:
                logger.info(f"taking the Mythic {mythic['name']} over {picked['name']}")
                x, y = mythic["click_position"]
            return tap(task_, x, y)

        with standing_in(utils, _equipment_info=noted, _move_and_click=mythic_first):
            return handler(task)

    return wrapped


def leaving_recommended_selected(handler, utils):
    """Wrap `handle_equipment` so a handover to the recommended row is not tapped when the client has already selected it.

    The client selects the recommended combatant itself when its slot for the piece is open, which leaves only Confirm to press.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding the row reader, `_equipment_info` and `_move_and_click`, the seams this reads through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        find_rows, tap = utils._find_member_level_tags, utils._move_and_click
        banner_tag = []
        offered, noted = recording_offers(utils._equipment_info)

        def found(task_, *args, **kwargs):
            tags = find_rows(task_, *args, **kwargs)
            row = recommended_row(task_, recommended_banner(task_), tags)
            if not banner_tag and row is not None:
                banner_tag.append(tags[row])
            return tags

        def handed_over(task_, x, y):
            if x == HANDOVER_X and banner_tag and offered and abs(centre_of(banner_tag[0], task_.width, task_.height)[1] - y) < ROW_PITCH / 2:
                qualities, _ = row_readings(task_, utils, banner_tag)
                if qualities[0][offered[-1]["slot"]] == EMPTY_SLOT:
                    logger.info(f"the client already selected the recommended combatant, whose slot {offered[-1]['slot'] + 1} is open, so it is not tapped")
                    return None
            return tap(task_, x, y)

        with standing_in(utils, _find_member_level_tags=found, _equipment_info=noted, _move_and_click=handed_over):
            return handler(task)

    return wrapped


def bare_slots(task):
    """Say which equipment slots are still empty on somebody.

    Args:
        task: The running task.

    Returns:
        The slot numbers standing empty on at least one combatant. Every slot when no equipment screen has
        been seen yet, which is not merely permissive - a run opens with all three combatants stripped.
    """
    remembered = getattr(task, SLOTS, None)
    if not remembered:
        return {0, 1, 2}
    return {slot for member in remembered
            for slot, quality in enumerate(member) if quality == EMPTY_SLOT}


def receiving_row(task, rows, tapped_y):
    """Say which combatant a handover tap was aimed at.

    Args:
        task: The running task, whose height the tap's fraction is measured against.
        rows: The combatants' level tags, in the order the screen lists them.
        tapped_y: Where the tap landed, as a fraction of screen height.

    Returns:
        That row's index. Nearest rather than exact, so a tap upstream rounds differently still lands.
    """
    def distance(index):
        return abs(centre_of(rows[index], task.width, task.height)[1] - tapped_y)

    return min(range(len(rows)), key=distance)


def handed_tier(task, utils, piece):
    """Name the tier of the piece being handed over.

    Args:
        task: The running task, whose OCR pass carries the Mythic caption.
        utils: The module carrying the colour compare `tier_of` names a tier through.
        piece: The offered piece as `_equipment_info` reports it.

    Returns:
        The client's name for its tier. The caption decides a Mythic, because upstream's top bucket also holds
        every colour it could not place, and there is no colour to tell the two apart by here.
    """
    return MYTHIC_TIER if mythic_offer(task) else tier_of(utils, piece.get("quality"), None)


def remembering_slots(handler, utils):
    """Wrap `handle_equipment` so every combatant's slots are read and the Equipment row follows an install.

    The install screen is the one place all three are on screen at once, and upstream is already there with
    their rows in hand - it just reads the slots of whichever combatant it is about to equip and throws the
    other two rows away. Reading all three costs three pixel probes each and is the only way the shop, which
    shows no combatants at all, can know whether a piece would fill a gap or replace something.

    The same reading is what the Equipment row needs. Without it the row only ever changed when a run reached
    the Combatants screen, which is once a run, so every piece picked up afterwards left it saying what the
    team wore before. The piece being handed over is written in on top, because the slots are read before the
    client has drawn it.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module whose row reader, colour reader, offered-piece reader and tap the handler resolves
            through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        find_rows, read_info, tap = utils._find_member_level_tags, utils._equipment_info, utils._move_and_click
        rows, readings, offered, handed_y = [], [], None, None

        def recorded(task_, *args, **kwargs):
            # The first read is the combatant column. The handler makes no other, and taking the first is
            # steadier than matching the page label it passes, which only ever reaches a log.
            found = find_rows(task_, *args, **kwargs)
            if not rows and found:
                rows.extend(found)
                # Read now, before the handler taps: an Extract tap dims every row under its confirm dialog.
                readings.append(row_readings(task_, utils, found))
            return found

        def noted(task_, *args, **kwargs):
            nonlocal offered
            info = read_info(task_, *args, **kwargs)
            if info:
                offered = info
            return info

        def handed_over(task_, x, y):
            nonlocal handed_y
            if x == HANDOVER_X:
                handed_y = y
            return tap(task_, x, y)

        with standing_in(utils, _find_member_level_tags=recorded, _equipment_info=noted,
                         _move_and_click=handed_over):
            handled = handler(task)
        if readings:
            qualities, colours = readings[0]
            setattr(task, SLOTS, qualities)
            worn = [[tier_of(utils, quality, rgb) for quality, rgb in zip(*slots)]
                    for slots in zip(qualities, colours)]
            if handed_y is not None and offered:
                worn[receiving_row(task, rows, handed_y)][offered["slot"]] = handed_tier(task, utils, offered)
            report_worn(task, worn)
        return handled

    return wrapped


def on_spree(task, credit):
    """Open, hold or close this shop visit's equipment spree.

    Args:
        task: The running task. The spree is kept on it, keyed by the run and the node the shop is on, and by the run's
            `node_status` itself when it has one.
        credit: The credits the shop screen shows now.

    Returns:
        True while the spree is open.
    """
    status = getattr(task, "node_status", None)
    place = status or {}
    visit = (getattr(task, "start_time", None), place.get("pass_final_boss_count"), place.get("node_count"))
    # Every run of a task keeps its start time and can reach a shop on the same floor and node, but upstream builds each run
    # a new status, so only the status itself tells the next run's visit from this one.
    run = status if isinstance(status, dict) else None
    if credit <= SPREE_END:
        setattr(task, SPREE, None)
        return False
    spree = getattr(task, SPREE, None)
    if spree is not None and spree[0] == visit and spree[1] is run:
        return True
    if credit >= SPREE_START:
        setattr(task, SPREE, (visit, run))
        return True
    return False


def shelf_within(task, utils, budget):
    """Read the names of the Dellang shelf's items costing at most `budget`, with prices read the way upstream `handle_shop` reads them.

    Args:
        task: The running task, on the shop screen.
        utils: The loaded `utils` module, for its price parser and box lookup.
        budget: The most an item may cost, in credits.

    Returns:
        The names as the shelf prints them. Empty off the shop screen.
    """
    left, top, right, bottom = SHELF_NAME
    shelf = []
    for icon in task.find_feature(feature_name="credit_icon", box=task.box_of_screen(*SHELF_ICONS)) or []:
        x, y = (icon.x + icon.width / 2) / task.width, (icon.y + icon.height / 2) / task.height
        price_box = utils.find_box_at_point(task, x + SHELF_PRICE[0], y + SHELF_PRICE[1])
        price = utils._parse_discounted_price(price_box.name) if price_box else None
        if price is None or price > budget:
            continue
        name = lines_in(task, (max(0.0, x + left), max(0.0, y + top), min(1.0, x + right), min(1.0, y + bottom))).strip()
        if name:
            shelf.append(name)
    return shelf


def buying_on_spree(generate, utils_of):
    """Wrap `rewards.generated_list` so a generated equipment list only offers pieces for a bare slot.

    On a spree, anything listed is on offer. Off one, only a piece that leaves at least `SPREE_END` credits.

    Upstream buys any equipment its priority list names and the run can afford, which spends a run's credits
    on replacing gear it is already wearing. Gating the generated list, rather than the list the shop reads, is what
    leaves a list the user configured alone - it never passes through here. Withholding the list rather than
    intercepting the click keeps the rest of upstream's shop intact: it finds no match and refreshes, or leaves.

    Args:
        generate: The list builder to wrap, `rewards`' own.
        utils_of: Returns the loaded `utils` module, whose credit reader the shop's own reading goes through.

    Returns:
        The wrapped builder.
    """
    # The rest goes straight through, so a parameter `rewards` adds cannot break this wrapper.
    def generated(task, key, *args):
        listed = generate(task, key, *args)
        slot = EQUIPMENT_KEYS.get(key)
        # Read after the list, so a slot nothing is offered for costs no reading at all.
        if slot is None or not listed:
            return listed
        utils = utils_of()
        credit = utils._get_current_credit(task)
        spree = on_spree(task, credit)
        if slot not in bare_slots(task):
            say_once(task, GEAR, f"slot {slot + 1} is filled on every combatant, so its equipment is left")
            return []
        if spree:
            say_once(task, GEAR, f"slot {slot + 1} is bare and there are {credit} credits, "
                                 f"so the shelf's equipment is on offer until {SPREE_END}")
            return listed
        # Off a spree a bare slot still takes a piece cheap enough to keep the spree's floor in hand.
        budget = credit - SPREE_END
        shelf = shelf_within(task, utils, budget)
        cheap = [name for name in listed if any(utils._match_equipment_name(shown, [name])[0] for shown in shelf)]
        if not cheap:
            say_once(task, GEAR, f"{credit} credits and no spree open, so the shelf's equipment is left")
            return []
        say_once(task, GEAR, f"slot {slot + 1} is bare, so equipment costing up to {budget} of the {credit} credits is on offer")
        return cheap

    return generated


def install(utils, utils_chaos=None):
    """Wrap the equipment handler wherever the run reaches it, and the capture the team is read from.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
        utils_chaos: The loaded `utils_chaos` module, which carries the capture the team is read off. Left
            out or None until it is imported, and on a load that never imports it there is no capture to ride.
    """
    if utils_chaos is not None and utils is not None:
        wrap(utils_chaos, "handle_archive_target_member",
             lambda handler: reading_the_team_gear(handler, utils, utils_chaos), TEAM_GEAR_TAG)
    if utils is None:
        return
    wrap(utils, "_equipment_priority", lambda priority: listing_nothing_while_extracting(priority, utils), LISTS_TAG)
    # First, which puts their row readers innermost of those that stand in for one, so the rows they drop are
    # dropped last - after `remembering_slots` has recorded every combatant the screen actually shows.
    wrap(utils, "handle_equipment", lambda handler: upgrading_only(handler, utils), UPGRADE_TAG)
    wrap(utils, "handle_equipment", lambda handler: offering_mythic_where_it_fits(handler, utils), PLACEMENT_TAG)
    wrap(utils, "handle_equipment", lambda handler: preferring_recommended(handler, utils), RECOMMENDED_TAG)
    wrap(utils, "handle_equipment", lambda handler: insisting_on_mythic(handler, utils), MYTHIC_TAG)
    wrap(utils, "handle_equipment", lambda handler: remembering_slots(handler, utils), SLOT_TAG)
    # After it, so their taps are the last stand-ins called and `remembering_slots` still sees a handover that is skipped.
    wrap(utils, "handle_equipment", lambda handler: picking_mythic(handler, utils), PICK_TAG)
    wrap(utils, "handle_equipment", lambda handler: leaving_recommended_selected(handler, utils), SELECTED_TAG)
    # Last, so nothing inside it taps a screen that is still sliding in.
    wrap(utils, "handle_equipment", lambda handler: waiting_for_the_buttons(handler, utils), DRAWN_TAG)


def apply():
    """Prefer the recommended combatant, place or extract a Mythic, buy on a spree, and report what is worn."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils"), loaded("utils_chaos")))
    rewards.generated_list = buying_on_spree(rewards.generated_list, lambda: loaded("utils"))
    _patched = True
