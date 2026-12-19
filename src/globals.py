"""Apply every `src/en/` patch, in an order that matters.

This is the only place the fork's modules are wired in. Each `apply()` below is commented where its position
in the sequence is load-bearing, and the rest may be reordered freely.
"""

from PySide6.QtCore import QObject

from ok import Logger

logger = Logger.get_logger(__name__)


class Globals(QObject):

    def __init__(self, exit_event):
        super().__init__()
        # Everything English-only lives under src/en/ so upstream's files stay untouched.
        from src.en import (  # noqa: E501
            android, battle, battle_missions, boss, chaos_day, chaos_entry, claims, cursor, dashboard, deck, delegate, desire, devices, dialog_ticks, dialogue, dice, draft, enter, epiphany, equipment, etched_memory, events, farm_restart, farm_start, fates, forms, frame_log, game_language, guard_health, heal, hide_notice, humanize,
            kept_forms, language_check, log_text, loot_cards, meditation, memory_limit, monitors, move_on, navigation, obtain, observe, ocr_text, overrides, pauses, persona, picker, piles, pins, reobserve, remote, rest, rewards, storage_full, sections,
            reason, route, run_end, shell, shop, shop_price, shutdown, skip_tutorial, sortie_cost, sortie_loop, sortie_reason, spend_guard, stall, story, story_banner, story_chapters, story_entry, story_guard, story_relay, summary, task_list, templates, notify, stuck, stuck_stop, update_check, update_notes, upload, zero_system,
        )
        from src.en import daily

        # Neither does anything outside a debug run, and nothing else depends on when they start.
        frame_log.apply()
        remote.apply()
        sections.apply()
        forms.apply()
        task_list.apply()
        kept_forms.apply()
        picker.apply()
        ocr_text.apply()
        # Before log_text, so its translation wraps this ordering and the keys arrive here already in English.
        dashboard.apply()
        log_text.apply()
        templates.apply()
        # These edit the mode handler lists, so they must run after the task modules are importable.
        navigation.apply()
        route.apply()
        # Ahead of pins, so the pinned-card wrappers sit outside this one and every page it ranks is already narrowed to the pinned cards.
        epiphany.apply()
        events.apply()
        # Ahead of spend_guard, so its Escape guard wraps this module's English Escape tap from outside and nothing presses Escape unasked.
        farm_start.apply()
        fates.apply()
        enter.apply()
        chaos_entry.apply()
        pins.apply()
        deck.apply()
        desire.apply()
        etched_memory.apply()
        reobserve.apply()
        zero_system.apply()
        persona.apply()
        dice.apply()
        draft.apply()
        # Ahead of sortie_loop: both stop ahead of the formation's Enter, and ours, which stops on an unread number too, claims the page first.
        sortie_cost.apply()
        sortie_loop.apply()
        boss.apply()
        reason.apply()
        # After reason: its Charge Reason decline is the handler Sortie's stop goes in front of.
        sortie_reason.apply()
        loot_cards.apply()
        heal.apply()
        # After heal.apply, so the Delete Memories stop wraps the English tap that would press it from outside.
        heal.apply_delete_stop()
        equipment.apply()
        # After equipment: both read on the capture's close tap, and the gear has to be read before the deck read leaves the Combatants tab.
        piles.apply()
        # Anything wrapping a handler in `rewards.FILLED_IN` goes before rewards, which renames the
        # list entry it builds - after that rename, a later wrapper looking for the original name finds
        # nothing. Order does not otherwise matter: `handlers.wrap` composes rather than replaces.
        shop.apply()
        # After desire, pins, equipment and piles, so the hold on an unread price sits outside every wrapper that could press Buy.
        shop_price.apply()
        farm_restart.apply()
        rewards.apply()
        # Before battle and observe: both take the battle Auto check story.py wraps and build on it under another name.
        story.apply()
        battle.apply()
        observe.apply()
        dialogue.apply()
        overrides.apply()
        game_language.apply()
        upload.apply()
        # Before notify and stall, so spend_guard, then notify, then stall compose their wraps on handle_stuck_log and their tags add up.
        spend_guard.apply()
        # After spend_guard, so the Rescue stop sits ahead of the tick and a Rescue dialog is stopped before its box is read.
        dialog_ticks.apply()
        notify.apply()
        stuck.apply()
        stall.apply()
        stuck_stop.apply()
        # After stuck_stop, so the run-menu handler goes behind the stop, which still ends a run held on a menu.
        spend_guard.apply_run_menus()
        language_check.apply()
        # After story, so a short team stops Story before the hand-over sees it, and after stuck_stop, so the stop stays first in Chaos's list.
        story_relay.apply()
        # After stuck_stop, so the stuck stop the count goes in front of is in Chaos's list.
        chaos_day.apply()
        # After story_relay, so the hand-back to Story sees a relayed run's frames first.
        run_end.apply()
        # Before claims, which wraps the handler lists as it finds them.
        battle_missions.apply()
        # After dialogue, so the map pan is appended behind the dialogue tap, and before claims, which wraps it with the rest.
        story_chapters.apply()
        story_banner.apply()
        # After battle_missions, so the hub's Battle Missions tap the Story card goes in front of is in Story's list.
        story_entry.apply()
        rest.apply()
        meditation.apply()
        obtain.apply()
        move_on.apply()
        memory_limit.apply()
        storage_full.apply()
        summary.apply()
        shutdown.apply()
        devices.apply()
        android.apply()
        cursor.apply()
        # After cursor, so a borrowed cursor lands on the spread point and the reaction delay runs before the player's input is frozen.
        humanize.apply()
        monitors.apply()
        skip_tutorial.apply()
        daily.apply()
        # After every edit that puts a handler ahead of upstream's centred Confirm, so Story's stop on Chaos screens sits right before it.
        story_guard.apply()
        # Last of the handler-list edits, so it wraps the lists every other module has finished shaping.
        claims.apply()
        guard_health.apply()
        # Re-shapes the task lists, so it hooks the window rather than the tasks.
        shell.apply()
        update_notes.apply()
        update_check.apply()
