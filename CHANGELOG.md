# Changelog

All notable changes to **CZN Auto+** are documented in this file.

CZN Auto+ is automation for the Global PC client of Chaos Zero Nightmare. It is built on [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english), which started as a fork of baoxin1100's ok-kes. Thanks to both.

The newest changes come first. Releases are numbered `vMAJOR.MINOR.PATCH` from `v1.0.0` on, and each release has a section headed with its version, for example `## v1.0.0`; that section is also the release's notes on GitHub. The sections headed with a date, written as `YYYY-MM-DD`, are the days changes reached the project before the first release. Each section opens with a one-line summary, then lists what you need to do, what is new, changed and fixed, what came in from steve's version, and known issues when there are any. The layout is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## v1.0.0

The first release of CZN Auto+, with an installer: it does your daily chores and plays Chaos Manifestation, Sortie and Story on the Global PC client of Chaos Zero Nightmare by reading the screen and pressing buttons. It holds every change in the [changelog](https://github.com/lhceist41/czn-auto-plus/blob/master/CHANGELOG.md) so far.

### What you need to do

- **Install:** from this release's Assets, download `czn-auto-plus-win32-en-setup-v1.0.0.exe` (the full installer) or `czn-auto-plus-win32-online-setup-v1.0.0.exe` (a small setup that downloads Python and the app on its first start). The installer is not code-signed, so on "Windows protected your PC" press **More info**, then **Run anyway**. The app asks for administrator rights when it starts, because the game runs elevated. Then follow [Before your first run](https://github.com/lhceist41/czn-auto-plus#first-start).
- **Coming from steve's ok-czn-english:** CZN Auto+ installs next to it, in its own folder. Copy the `configs` folder across if you want your settings, uninstall the old one, and never run both at once. [The steps](https://github.com/lhceist41/czn-auto-plus#coming-from-steves-ok-czn-english).
- **Use at your own risk:** third-party tools that automate a game can break its terms of service and may lead to penalties or a suspended account.

### What it does

- **Daily:** claims attendance, all mail, the ready Activity rewards and achievements, the Nightmare Carnival's attendance and The Path of a Captain's tiers, runs Nightmare Dream Park with the park's own profit while the event is on, and promotes and levels the Combatants you name from materials you already own. With Spend Aether in Simulation on (off by default), it first spends spare Aether in Simulation on what those Combatants are short of.
- **Chaos Manifestation:** walks from the Lobby to The Blue Pot and plays whole runs: routes, events, cards, shops, equipment and fights.
- **Sortie:** plays whole Sortie runs and picks every card in its fights itself.
- **Story:** skips story scenes, plays story fights and a chapter's open Battle Missions, and hands a chapter's Chaos stage to Chaos mode and back. With **Daily Chaos Run Limit** set (0, no limit, by default), it hands a Chaos stage over only while fewer Chaos runs than that have finished since the daily reset, and otherwise stops on the stage with nothing pressed.
- **Safe by default:** stops instead of spending Crystals or money, deleting saves or abandoning a run nobody asked to leave, and most stops raise a Windows notification saying why. See [what the bot changes on your account](https://github.com/lhceist41/czn-auto-plus/blob/master/GUIDE.md#what-the-bot-changes-on-your-account).
- **Updates:** by default the app updates itself from this repository's releases when it starts, never from or to steve's version. You can switch to manual updates or pick a version on the About page.
- **Bug reports:** [open a bug report](https://github.com/lhceist41/czn-auto-plus/issues/new/choose) with your version from the About page and the log zip from **Export Logs**.

### Fixed

- **Daily:** Simulation reads Aether and Aether Cells written with a thousands separator, such as 1,539, and no longer waits on Combat Training's list without end: when the counts still do not read steady after 30 seconds, it skips Simulation for that run and goes on with the other chores.
- **Daily:** the Policy Office stamp is dragged the way the game picks it up, so Daily approves policies again instead of leaving them pending.
- **Daily:** the Activity window opens on the season's Operation tab, which Daily now leaves for its own tabs without pressing anything on it, and a skipped Activity chore closes the window by its X, so Daily no longer stops there.
- **Daily:** a goal Combatant whose name the Combatant List reads with an `l` for the `i`, such as Rei read as Rel, is found instead of skipped.
- **Daily:** when approving a policy unlocks a Battle Mission, Daily closes the "has been unlocked" popup with Cancel, never Go Now, and goes on with the approvals instead of stopping.
- **Daily:** when the Lobby shows "Awaiting policies" without a number, Daily still opens the Policy Office and goes by the office's own count, instead of skipping the policies.
- **Daily:** when an approval completes a policy chain, Daily closes the chain's "Completed" card with its one Confirm and goes on with the policies, instead of stopping there.
- **Daily:** in Nightmare Dream Park, Daily reads the visitor emotions on the Manage panel reliably, so once the park has earned its next Rank it opens the Rank screen and takes the free Rank Up, instead of keeping the profit back for it. It leaves a Rank Up alone when a price shows beside its button.
- **Daily:** when the invest step misses a Goal Combatant's name on the Combatant List, as happened with Rei, it now reads the row of names a second time, enlarged, before skipping that Combatant.
- **Daily:** when a Chaos energy storm hits Ark City, Daily closes its "Detecting a Chaos energy storm" card and goes on with the other chores instead of stopping there. It never picks the Calamity Relief objective the game then asks for: it goes back, leaves the policies for that run and tells you that an objective waits for you in the Policy Office.
- **Daily:** in Nightmare Dream Park, Daily waits until the Rank screen has finished fading in before it decides that no Rank Up is ready, so an earned free Rank Up is no longer missed.
- **Story:** Battle Missions reads which difficulty tab is selected under the tab's own name, so on a chapter with only NORMAL and HARD, such as Chapter 4, Story opens the next mission instead of stopping with "the HARD tab is selected" while NORMAL is.
- **Story:** started on the Lobby, it now presses the Lobby's Story key, opens the newest chapter from the Story hub and plays on. Before, it stopped at once. With a tutorial guide on the Lobby it stops with nothing pressed, so you can follow the guide first.
- **Story:** on an account whose story is finished, where the Lobby shows "Chapter 4 Completed", Story started on the Lobby now opens the Story hub and plays the open Battle Missions instead of stopping at once.
- **Story:** on a chapter where a mission's page covers the difficulty tabs, such as Chapter 4, Story now enters the mission it opened from the NORMAL list. A mission page it did not open itself is closed by its X first, so the list shows which tab is selected.
- **Story:** when the "Promotion Missions" sign at the right edge of the Battle Missions list covers the next open mission, Story now finds that mission and plays it on NORMAL instead of stopping with "no open mission is left". If it cannot tell which mission that is, it stops and says so instead of reporting the list as done. It still never plays the Promotion Mission itself.
- **Story:** Battle Missions never presses Enter on a mission it cannot place on NORMAL: a mission's detail whose title did not read is now known by its panel and closed so the list decides, and a screen where only Enter reads is waited out and stops Story if nothing more reads. Story also never taps a play arrow under the "Promotion Missions" sign.
- **Story:** never starts the Promotion Mission, even when the screen reads poorly: if its detail opens, Story closes it and stops so you can play it yourself. When Story stops because it can read nothing but Enter, it saves that screen and the text it read to `logs/unknown` for a bug report.
- **Story:** after a Chaos stage, Story closes the "Chaos Exploration" popup with Confirm and plays on, instead of tapping the middle of the screen. It never presses Head to Chaos.

### From steve's version

- **Sortie:** a run that opens on a Combatant draft first opens the team page to read who is in the team, and waits up to 3 seconds for all three offers to show. It no longer drafts for the last run's team or from a row still dealing in.
- **Chaos Manifestation:** with **Re-observe Bad Modifiers** on, when the start page's list of modifiers is cut off, the bot scrolls it down to judge every modifier. A modifier from your **Modifier Blacklist** further down now also re-observes the run, which spends the season's Chaos currency like every re-observe. The list goes back up only before re-observing for a modifier found there.
- **About page:** an update lists each release's notes once, instead of repeating the notes of the version you already have.
- **The framework:** the app now runs on ok-script 3.0.23 and the pyappify 1.0.27 updater.
- **Not taken:** steve's version also spends free Command Delegations in Chaos Manifestation, ticks "do not show again" on popups, and shortens the pauses after each tap. CZN Auto+ leaves all three out for now: a delegated run skips the fights the bot plans, and a ticked box can hide a warning you still want.

CZN Auto+ is built on [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english), which started as a fork of baoxin1100's ok-kes, and runs on [ok-script](https://github.com/ok-oldking/ok-script) with the [pyappify](https://github.com/ok-oldking/pyappify) installer. Thanks to all of them.

## 2026-12-09

Chaos and Sortie events pick a curse-free Epiphany over a cursed one when the two tie, Daily's Simulation no longer stops over one regenerated Aether point, and a Sortie Risk Modifier saved under its old name stays on. From steve's version, Chaos, Sortie and Story stop when Save Data or Memory Fragments is full, and the Tasks page shows how each run ended.

### What you need to do

- **Full Save Data or Memory Fragments:** when Chaos, Sortie or Story stops because the game says you cannot enter as it exceeds the possession limit of Save Data or Memory Fragments, free some space in the game, then press Start again.

### Changed

- **Chaos Manifestation** and **Sortie:** when two event options tie as Epiphanies, the option that does not also force a Curse card now goes first, both in the order the bot ranks them and when it picks between tied options. Ties between other kinds of options are decided as before.
- **Daily:** in Simulation, one point of Aether regenerating while Daily waits after pressing Enter no longer counts as a changed formation. Before, the stop for a changed formation fired on it. A formation that changed in any other way still stops Daily, and so does Aether that dropped by anything other than the fight's cost.

### Fixed

- **Sortie:** a Risk Modifier you saved under its old name, "On Ravage, unable to gain AP", is carried over to the game's new name, "On Ravage by allies, unable to gain AP", so it stays on. Before, the settings form could drop it and Sortie would not turn it on.

### From steve's version

- **Chaos Manifestation**, **Sortie** and **Story:** a full Save Data or Memory Fragments collection now stops the run with a Windows notification and a screenshot, saying which one is full and to free some space. Before, the bot pressed Confirm on the game's dialog, which only closed it, and the next Enter opened it again, so the run looped there.
- **The Tasks page:** the Info table has a new Result row under Log that says how the run ended: **Done**, **Stopped** (you pressed Stop) or **Failed**, each with the run's time, in green, grey and red. A failed run gives its reason on its own line. A mode shows its Info rows before its first run, and each row grows to fit its text.
- **The run bar:** it names the capture method in use for an emulator too, and for the PC window it names a method your Windows can run.

### Known issues

- **Result row:** when one of CZN Auto+'s own safety stops ends a run for a problem, the Result row can still say **Done**. The Windows notification and the log give the real reason. A fix is planned.

## 2026-12-07

The Card Epiphany screen no longer loops on a PC where one pass of the bot takes over 3 seconds, and it waits afresh for the variants after a re-roll.

### Fixed

- **Chaos Manifestation** and **Sortie:** on a slower PC, where the bot takes over 3 seconds to read the screen once, the Epiphany variant screen could be treated as a new screen on every read, so no variant was ever chosen. The bot now stops waiting for the variants at its first read once 8 seconds have passed since it first read the screen, and then picks from what it sees. The log says so when an Epiphany screen has been waiting for 30 seconds.
- **Chaos Manifestation** and **Sortie:** after a re-roll, including Epiphany Again, the bot waits afresh for the new variants to deal in. Before, its first read could agree with the variants from before the re-roll, and it tapped one as the old variants left.

## 2026-12-05

Chaos, Story, Sortie and Daily's Simulation stop with a clear message when the game has locked a fight's controls, and Daily's policy approvals drag the stamp more slowly and settle before letting go. From steve's version, Chaos plays Dahlia, a frozen battle ends its turn by the button, garbled card names match by closeness and card rewards wait for the cards to land.

### What you need to do

- **Fights the game has locked:** if a fight shows Fast Forward crossed out and the bot stops on it, close the game and start it again. Finish any tutorial the game shows by its own steps before the next fight. The game locks fights this way while one of its tutorials is unfinished or after an in-game download.

### Changed

- **Daily:** the policy approvals now hold the stamp for half a second after picking it up, move it across the document in 20 small steps over about a second, and rest on the target for a third of a second before letting go. Before, the stamp was dragged in one quick motion, which the game could miss. Which options Daily stamps, and when it leaves a document pending, is unchanged.
- **Chaos Manifestation**, **Story** and **Sortie:** a fight whose Fast Forward icon is crossed out and whose hand counter reads is a fight the game has locked. The bot now presses no card keys, Enter or E in it, and stops after 30 seconds with a Windows notification that says to close the game, start it again and finish any tutorial the game shows. Before, it kept pressing card keys, Enter and E into the locked fight.
- **Daily:** in Simulation, the stop on a fight that shows no key hints (R, Ctrl, Q) for 30 seconds now says why. With Fast Forward crossed out the message says the game has locked the fight and tells you to close the game, start it again and finish any tutorial the game shows. With Fast Forward working it tells you to turn on Show Keybinds in the game's Keybinds settings, and no longer asks you to restart the game.

### From steve's version

- **Chaos Manifestation:** Dahlia now has her own play. The bot lays Rendez-vous before the attacks it raises, holds Promise LUV for a turn so the next Anticipation stacks Bind on it, and counts what each card adds to her end-of-turn Blooming Energy hit. The game data is also updated to the December 2 patch.
- **Chaos Manifestation** and **Sortie:** a frozen battle now ends its turn by clicking the end-turn button. When a fight's screen has not changed for 90 seconds and the end-turn button shows, the bot clicks it once for that stretch instead of pressing E again and again. A fight whose Fast Forward icon is crossed out stops after 30 seconds instead, as above.
- **Chaos Manifestation**, **Sortie** and **Story:** cards the bot could not read are handled better. A card whose name reads garbled is matched to the real card that its letters are overall closest to, when one is clearly closest. A hand row that reads blank is read again from the row alone, and again once after a play when a card was still rising. Raised cards are played before the turn ends, including one whose name never reads, found from the type label under it. A guessed turn end is taken back when the same hand returns. Cards that open with an Extra Attack now count as that much damage when the bot picks a play, and a Status Ailment that draws a card when played is cleared from the hand like the others.
- **Chaos Manifestation** and **Sortie:** the Card Reward screen now waits for the cards to land before it picks, as Sortie's Obtain Card screen already did, so a reward is no longer skipped because only the first card had dealt in. Between two cards of the same rarity, a card of one of your team's members now goes first.

## 2026-12-04

Daily stops instead of pressing when a fight or an unlock banner appears where it should not, and stops at once on the game's Content Download. It also claims and closes the Emergency Rescue Protocol check-in popup, and leaves a Potential node 01 that is already at its top.

### What you need to do

- **After an in-game download:** when Daily stops on Content Download or Downloading Resources, finish the download, close the game and start it again before you press Start. After an in-game download the game can ignore fight input until it restarts.

### New

- **Daily:** the Emergency Rescue Protocol check-in popup, which the game shows on the first Lobby of a day with a countdown such as `18d 16h` under its title, is now claimed and closed like the attendance popup. Daily presses today's Claim Reward, takes the reward, and closes the popup with its X. The countdown reads with or without a space, as `18d16h`. When the game shows the other attendance popup after it, that one gets its own claim and its own close.
- **Daily:** on the title screen, Daily now stops at once, with nothing pressed, when the game shows its Content Download dialog or the Downloading Resources screen. The message tells you to download in the game, then close and restart the game before pressing Start.
- **Daily:** in Simulation, a fight that shows with none of the R, Ctrl and Q key hints, but with the party's HP and the hand counter at the bottom, now counts as a fight that has shown, whichever dialog or banner covers it. With nothing covering it, Daily presses nothing on it and stops after 30 seconds, saying what to check.

### Changed

- **Daily:** in Simulation, an unlock banner over a result no longer gets its caption pressed. Whenever an unlock banner shows outside the Lobby while a Simulation result (its Stage with Reward or a loss line, or both loss lines), `Retry` or `Next Difficulty` reads, Daily stops with nothing pressed and tells you to go back to the Lobby. This holds with the Simulation setting off and while an entry is under way, and it no longer depends on Stage reading. A banner caption that shows alone during an entry is waited out with nothing pressed, and stops Daily once the screen has stayed unknown for 30 seconds.
- **Daily:** in Simulation, when the setting was off as a result showed, the Aether and Aether Cells check after the fight now starts counting its 30 seconds once Simulation is back in play. The 30 second wait on a Battle Prep, higher Difficulty or Content locked dialog over a fight now restarts on any plain fight frame, with the Simulation setting off too.

### Fixed

- **Daily:** in Daily's invest step, a Potential node 01 that is already active and shows a greyed `Max Level Reached` button is now treated as having nothing left to buy. Daily leaves it and goes on to the next node and the next Combatant.

## 2026-12-03

Daily's Simulation stops more reliably instead of pressing over a fight, and it still records an entry's result when you switch the setting off mid-entry.

### Changed

- **Daily:** in Simulation, a fight that reads under a dialog or banner is now counted as shown. Once it has shown, Daily presses neither Enter on Battle Prep or the higher Difficulty dialog, nor Auto for as long as the dialog covers the fight. A fight frame that also reads one of those dialog titles no longer leads to an Auto press, and the 5 second wait before Daily presses Auto restarts after any dialog or held screen.
- **Daily:** in Simulation, a Battle Prep, higher Difficulty or Content locked dialog that stays over a fight for 30 seconds now stops Daily, saves a screenshot of the screen in the app's `logs\unknown` folder and says which dialog it was.
- **Daily:** in Simulation, the 5 minute limit on a fight now also applies while a dialog or banner caption reads over the fight, unless a result reads on that same frame while Simulation is in play and no unlock banner caption shows, in which case the result is recorded first and the fight is not stopped. The limit stops Daily with a message to check that game Auto is on.
- **Daily:** in Simulation, a fight that reads under a dialog or banner outside an entry Daily made, or after an entry's result, now stops Daily at once with the fight words, with nothing pressed and with a screenshot saved.

### Fixed

- **Daily:** in Simulation, when you switch the setting off partway through an entry, Daily still records that entry's win or loss when its result shows, still starts the check of Aether and Aether Cells after the fight, and still stops at once, pressing nothing, on a win at a different Stage than the Difficulty it chose. Before, the result of such an entry went unrecorded.

## 2026-12-02

Daily's Simulation stops with the fight's own words, and saves a screenshot, when a fight shows where it should not, and it no longer turns the game's Auto off by pressing it after a dialog covered the lit icon.

### Changed

- **Daily:** in Simulation, a fight that shows outside an entry Daily made, or after an entry's result, now stops Daily with nothing pressed. The message says a fight showed, where the game is and what to do, and a screenshot of the screen is saved in the app's `logs\unknown` folder. This includes a fight that shows on the same frame as Battle Prep or the higher Difficulty dialog.
- **Daily:** in Simulation, Battle Prep that shows after an entry's result now says so, instead of saying it showed outside an entry.

### Fixed

- **Daily:** in Simulation, a dialog that covers the fight no longer hides its lit Auto icon from Daily. A lit Auto read on any frame of an entry that carries the fight's marks is remembered, so a later frame where the icon looks white no longer leads Daily to press Auto and turn it off. A Battle Prep or higher Difficulty dialog is recognised from its title and Enter alone when the fight's marks read on the same frame, so neither Auto nor Enter is pressed over it.

## 2026-11-29

Daily's Simulation step no longer stops on its own fight once the game has taken the Aether, the policy approvals now stamp Special Grade documents, and when a run reaches **Stop After This Many Runs**, Chaos waits for the screen the game settles on, so the stop line names it.

### Fixed

- **Daily:** in Simulation, the formation stays on screen for a moment while the fight loads, with your Aether already down by the cost. Daily now takes that as the fight starting: it presses nothing, waits for the fight and never presses Enter again for that entry. A point of Aether that refilled in those seconds is allowed for. Any other change on the formation still stops Daily with nothing pressed, and so does a formation still showing 30 seconds after the cost was taken. Before, Daily stopped there while the fight was starting, and that fight's win or loss was not recorded.
- **Daily:** in Simulation, once Daily has pressed Enter on Battle Prep or on the higher Difficulty dialog, or the fight has shown, it never presses the formation's Enter again for that entry. If the formation still shows unchanged 30 seconds later, Daily stops with nothing pressed and tells you to finish or leave the fight first. A stop on a formation that changed after Enter now says the same, since the fight may be loading. Once the fight has shown, Battle Prep and the higher Difficulty dialog get nothing pressed either: if one still shows 30 seconds after the fight showed, Daily stops and tells you to finish or leave the fight first. The stops after a dialog's Enter that did not move the screen on, and on a formation that does not read whole during an entry before its result, now say the same. A fight that reads on the same screen as the dialog counts as shown too, and the stops 30 seconds after the fight, a dialog's Enter or the cost being taken now say "30s or more", since the screen may first show later than that. Before, a formation that still showed unchanged 10 seconds after such an Enter got the formation's Enter a second time, even if the game was already starting the fight.
- **Daily:** the policy approvals now recognise Special Grade documents and handle them like the other grades: Daily stamps the option the rule picks, and leaves the document pending when the rule picks the left option or a price shows, or Crystal text other than an option's Crystal reward shows. Before, Daily waited 30 seconds on a Special Grade document and skipped the rest of the policy approvals.
- **Chaos Manifestation:** when a run reaches **Stop After This Many Runs**, Chaos now stops on the screen the game settles on. The Chaos Manifestation map and The Blue Pot's detail turn into the Team Formation by themselves, so Chaos waits past them with nothing pressed and stops once the Team Formation, the Chaos hub or the Lobby has shown for 3 seconds. The 45 second limit on the closing screens still applies, and if it runs out on the map or the detail, the stop names that screen. Before, Chaos could stop on The Blue Pot's detail while the game was still moving on to the Team Formation, so the stop line named a screen the game then left.

## 2026-11-28

Sortie starts its next run by itself until your Aether cannot pay for one, stops with nothing pressed once your Reason runs out while **Claim Chaos Loot** is on, and a run shop's purchase pages press Buy only once the price has read. From steve's version, Sortie gets settings for its tier, the Drafted Combatant, Hardcore Mode and the Lv.80 Risk Modifiers, and card play waits for each play to resolve.

### Changed

- **Sortie:** once your Reason has run out, Sortie now stops with nothing pressed and says why, instead of starting more runs whose loot it cannot claim. It stops on the Settlement page when your Reason reads 0, and on the Charge Reason dialog if Obtain opens it. Your **Claim Chaos Loot** setting stays as you set it, and with it off Sortie keeps chaining runs as before. Chaos Manifestation still declines the dialog and plays on.
- **Sortie:** on the formation page with the slot empty and your Aether already short, Sortie now stops with nothing pressed instead of tapping the slot.

### Fixed

- **Chaos Manifestation** and **Sortie:** on a run shop's Purchase Card and equipment purchase pages, the bot now presses Buy only once it has read the price. A discounted item, whose old price is shown struck through beside the new one, is bought at the new price, and only when the run's Credits cover it. A price that does not read, or reads as 0, is read again for 2 seconds, and if it still does not read the bot presses Cancel and the run goes on. After a second Cancel on these pages in one shop visit, whatever the reason (a price that does not read, too few Credits, or an item the bot does not want or cannot place), the bot leaves the shop instead of picking the same item again. Before, it bought without knowing the price.

### From steve's version

- **Sortie:** runs now chain. After the last boss Sortie presses `Send Coordinates` to end the run, and on the Sortie lobby it presses Enter to start the next one, so one press of Start keeps playing runs until **Stop After This Many Runs (0 = never)** is reached or your Aether cannot pay for the next run. That setting is 0 by default, so by default Sortie plays until the Aether runs short, spending the cost shown on the formation page for every run. Then it stops with nothing pressed and says why. A won run now also counts as won in the Runs row and the finish notice.
- **Sortie:** four new settings. **Sortie Level** is the tier each run starts on (default Keep current, the lobby's own tier). **Drafted Combatant** is who fills the formation's slot (default Auto, the week's red Drafted Combatant) and replaces **Deployed Combatant Priority**, whose saved list is no longer read. **Hardcore Mode** is off by default, and **Risk Modifiers** (Lv.80 only) picks none by default. With these defaults Sortie switches the formation's Hardcore Mode off, and at Lv.80 turns every Risk Modifier off, before each run, whatever you had set in the game.
- **Sortie:** the run shop's card removal now takes only a Curse or a Basic card, and is left alone when the deck holds neither. Chaos Manifestation is unchanged.
- **Chaos Manifestation** and **Sortie:** an equipment slot that is still bare on a combatant now gets a cheap piece from the run shop even outside a buying spree, as long as 300 Credits stay in hand after it. The equipment purchase page's price check still applies.
- **Chaos Manifestation** and **Sortie:** at an event, an option that names a Foretold Fate ranks by that Fate's tier, and when two options rank the same, the bot takes the one naming the rarer equipment (Legendary or Unique), even if it costs Credits, for example a Legendary piece for 50 Credits over a free Rare one.
- **Sortie**, **Story** and **Chaos Manifestation:** in the fights the bot plays itself (in Chaos Manifestation, those before Captain Lv 30, with Auto locked), card play waits for each play to resolve instead of a fixed 2 seconds after Enter, plays Lead cards first and aims at the leading boss. A damage card whose hit the bot learns from still gets the full 2 seconds, so the Health it reads afterwards has dropped.
- **Sortie:** the draft now takes a Healer second.

## 2026-11-27

Sortie recognises its Combatant Formation page and presses Enter there while your Aether covers the run's cost, a Recharge Aether dialog is also recognised by its title, so the bot cancels it instead of confirming, and Daily no longer holds a Simulation stage at Difficulty 2 for 7 days after a fight it stopped during. From steve's version, Sortie gets a **Draft Least Played** switch, off by default, that drafts the combatant who has played the fewest cards so far instead of the role the team lacks, and Chaos Manifestation and Sortie choose a Fate by a ranking instead of at random, passing over costly ones such as a Fate that adds a Curse.

### Fixed

- **Sortie:** the formation page, titled `Combatant Formation`, is now recognised. With a combatant set, Sortie presses Enter, which starts the run and spends the Aether cost shown beside it, but only while your Aether covers that cost. So Sortie keeps starting runs until **Stop After This Many Runs** is reached or your Aether runs short. Then it stops with nothing pressed and says why, as it also does when it cannot read the cost or your Aether. With the slot empty, it taps the slot to choose a combatant. Before, Sortie did not recognise the page. Story, if started on this page, now stops there with nothing pressed instead of pressing its Enter.
- **Chaos Manifestation**, **Sortie** and **Story:** a Recharge Aether dialog is now also recognised by its title, so the bot presses Cancel and stops even on a screen where the dialog's other lines do not read. Its Confirm spends Aether Cells or Crystals.
- **Sortie:** on the formation page, one misread of your Aether or the page caught before its numbers appear no longer ends the session. Sortie presses nothing while the cost or your Aether does not read, and stops only if that lasts 5 seconds.
- **Daily:** in Simulation, a fight Daily stopped during, such as one that ran 5 minutes, no longer sends its stage to Difficulty 2 for 7 days. The next Difficulty 3 entry on that stage is a single run at x1 instead, and full Combat Efficiency comes back once that run is won. Only a loss Daily saw, or two such fights in a row, still sends the stage to Difficulty 2 for 7 days.

### From steve's version

- **Sortie:** a new **Draft Least Played** switch in the Settings page's Auto Analysis section, off by default. Turned on, the Sortie draft takes the offered combatant who has played the fewest cards so far, rerolling first to find one who has never played, so every kit gets played, and the bot counts card plays only while it is on. Off, the draft fills the role the team lacks.
- **Chaos Manifestation** and **Sortie:** on the `Choose your fate` screen, the bot now takes the Fate ranked best for the mode instead of one at random, and aims at the Fates' names instead of the lines below them. Fates that give equipment come first, then those that add combat power for the rest of the run, and it passes over the ones that cost more than they give, such as a Fate that adds a Curse or takes half the team's Health. When all three on offer are such Fates, it still takes one of them, at random. A Fate whose name does not read counts as an average one.

## 2026-11-26

Daily approves waiting policies whose rule picks the right document and claims the ready Exploration rewards, logs in from the game's title screen by itself, spends Aether in Simulation after investing when it does not yet know what the Goal Combatants are short of, claims the Activity rewards its own Simulation and invest steps earned, Chaos finishes the last run's closing screens and keeps its saves before **Stop After This Many Runs** stops it, a skip on a Dream Park popup that ignores Esc now closes the popup by its X, and the app drives only the game window and never starts or contacts an Android emulator. From steve's version, the shop can leave every card on the shelf, Chaos takes a combatant in Deep Trauma to the Epione Center and stops there for you to treat them, and the pause before a boss now sends a notification and lets Resume carry on into the fight.

### New

- **Daily:** two new chores. While the Lobby shows waiting policies, Daily opens Ark City's Policy Office after the invest step and approves them with the stamp, up to 3 a run. It scores both options of a document by their Policy Points plus 10 for each Research Note; on a tie the option that lowers fewer indices wins, then the one that raises them more, then the right one. It stamps only when that rule picks the right option, both options have read for 2 seconds and nothing shows a price or Crystals, and retries a stamp that did not take once. A document whose rule picks the left option stays pending, and the finish message names it. Last of all, Daily opens The Blue Pot's Reward Info from the Lobby's Chaos, claims the Exploration Record's ready First Achievement Rewards and goes back to the Lobby. It never presses The Blue Pot's Enter or anything that starts a run, and when the game asks whether to enter a Chaos run still open, it presses nothing on that prompt and stops after 10 seconds. A Lobby without its Chaos caption skips that chore. The finish message names the approvals and the Exploration claim.

### Changed

- **Daily:** started on the game's title screen, Daily now taps `TOUCH TO START` to log in, at most once every 5 seconds and 3 times a run. If the title still shows after that, Daily stops 30 seconds later, as on any screen it does not know.
- **Daily:** started on the Chaos Manifestation Team Formation, The Blue Pot's detail, the Chaos Manifestation map or the Chaos hub, where Chaos stops after its last run, Daily now presses each screen's back arrow until the Lobby shows, then does its chores. It presses nothing else on the way, and nothing while the arrow is dimmed or a dialog shows; a back arrow still on screen after 3 presses stops Daily. On any other Chaos screen, such as a run, its result or Save Data, Daily still stops after 30 seconds with nothing pressed.
- **Daily:** with Spend Aether in Simulation on and Goal Combatants set, when `data/farm_goals.json` is missing, more than 3 days old, or marks a Goal Combatant `unvisited` or leaves one out (as after you add one to the list), Daily now invests first and spends the Aether in Simulation right after, on what the invest step just found short. Before, it farmed the first Goal Combatant's Potential Materials stage when the file was missing or old, and left a newly added Combatant out. Otherwise the order stays Simulation, then investing. If Daily stops during the invest step, the Simulation step does not run that Daily.
- **Daily:** when its Simulation step made an entry or its invest step a spend, Daily now opens the Activity window once more at the end and claims what is ready on the Growth Guide, the daily and weekly schedules and the Achievement Log, such as the daily schedule's Claim All those steps unlocked. The finish message adds these claims to the Activity counts. Without an entry or a spend, Daily finishes as before.
- **Daily:** in the finish message, a Goal Combatant's upgrade that waits on something farming cannot bring, such as a Promotion Mission, now reads `waits on` followed by the button's text instead of `short:` with a counter, and is no longer listed under `no farming stage for`.

### Fixed

- **Daily:** the policy approvals now open documents of every grade, not only C-Grade, and get past Nono's greeting on the day's first visit to Ark City with up to 3 taps. An option that pays Crystals, read as `Obtain Crystals x10`, now counts as a reward, so the rule can stamp that document; any other Crystal text on a document still leaves it pending. Before, Daily stopped on an A-Grade or B-Grade document and on the greeting.
- **Daily:** when Daily skips a chore on a popup that dims the back arrow and draws a white X at the right of its title bar, as Dream Park's Recruit Manager does, its one press is now that X instead of Esc, which such popups ignore. Before, the popup stayed open and Daily stopped 30 seconds later. Otherwise the press is the lit back arrow or Esc, as before.
- **Chaos Manifestation:** when a run reaches **Stop After This Many Runs**, Chaos now passes that run's closing screens with the presses every other run gets: Next on Exploration Results, Confirm on the run result and Next on Save Data. It stops once the Team Formation, The Blue Pot's detail, the Chaos Manifestation map, the Chaos hub or the Lobby shows. It presses nothing else on the way and stops with nothing pressed when a dialog or a save's details open there, or when the closing screens have not finished after 45 seconds. The save threshold is not applied to that last run, so all its saves are kept. Before, Chaos stopped on the run result with its Confirm still up and the run's saves not yet stored.
- **Chaos Manifestation:** when the run that reaches **Stop After This Many Runs** is lost, Chaos now also presses Confirm on its result, which shows `Battle failed` and no MVP, and then Next on Save Data, so that run's saves are stored. A TIP page with upgrade suggestions can follow a lost run. Chaos does not pass it, so it stops there after 45 seconds with nothing more pressed. Before, Chaos stopped with the lost run's result still on screen and its saves not yet stored.
- **Story:** a Chaos stage that Story hands to Chaos mode now ignores **Stop After This Many Runs**, so the handed-over run is never stopped before it gets back to the chapter map. Each hand-over starts the run count again.
- **Story:** started on a Chaos Manifestation screen (a run's closing screens, The Blue Pot's detail, its Team Formation, the map or the Chaos hub), Story now stops with nothing pressed and says why. Before, it pressed Enter on the Team Formation or the detail and started a Chaos run it cannot play.
- **Game window:** the app now drives only the Chaos Zero Nightmare window. Open the game yourself first: the app does not start it, and a mode started before the game is open waits up to 2 minutes for the game's window instead of taking the first device in the list. The app never launches or contacts an Android emulator such as MuMu Player installed on the same PC, and the device list shows only the game window. Before, a start made while the game was closed could pick an installed emulator and launch it, and the app asked running emulators for a screenshot whenever it listed devices.

### From steve's version

- **Chaos Manifestation** and **Sortie:** the shop switch is now **Buy Shop Cards**. Turned off, the shop buys no cards at all, so Credits go only to card removals and equipment. Before, it only left Monster Cards on the shelf. A saved **Buy Monster Cards** setting carries over.
- **Sortie:** the unused **Discard Priority** list is gone from the settings. Nothing ever read it.
- **Chaos Manifestation:** with **Treat Breakdown** on, a run whose Nightmare Mode banner names a combatant in Deep Trauma now opens the Epione Center instead of starting untreated, and stops there before any treatment, since the treatment may delete the combatant's save data: treat the combatant yourself, then press Start again. Whatever the settings, Chaos also stops at the **Delete Memories** confirm without pressing it, since that deletes the save and costs Units, and says so in a notification.
- **Chaos Manifestation** and **Sortie:** with **Auto-Pause Before Boss on Floor** set, the pause before that floor's boss now sends a notification, the Tasks page shows the mode as **Paused** with **Resume**, as it also does after the top bar's **Pause**, and Resume carries on into the boss fight. Before, the pause was silent, the mode still showed as Running, and Resume paused again on the same boss.

## 2026-11-25

Daily can spend spare Aether in Simulation on what the Goal Combatants are short of (off by default, never recharging), Daily skips a chore stuck on a screen it does not know instead of stopping, saves a picture of that screen and goes on investing after a Level Up reaches the cap, Daily and Chaos close the game's unlock banners and stop on one that offers a tutorial or a story move, Chaos waits a moment for The Blue Pot on a map still fading in, the fight record tells wins and losses on the Global client, the finish message says when Dream Park was skipped, and the Recharge Aether dialog is cancelled more reliably.

### New

- **Daily:** new **Spend Aether in Simulation** setting, off by default, and **Aether to Keep** (0 by default). With it on, Daily spends Aether in Combat Training's Simulation stages after Dream Park and before investing, on the Promotion and Potential materials `data/farm_goals.json` says the Goal Combatants are short of: the first in the list first, and for each one its Promotion before its Partner's Promotion and its Potential nodes. That file is the one an earlier Daily's invest step wrote, and it counts only when it is less than 3 days old. With nothing in it to farm, or no such file, Daily farms the Potential Materials stage of the first Goal Combatant's attribute, or Combatant Level Up Materials when Goal Combatants is empty. Each stage is entered at Difficulty 3, or at Difficulty 2 where 3 is locked or was lost in the last 7 days; a loss at Difficulty 2 ends the step. One run costs 20 Aether and Combat Efficiency multiplies it, up to x6: Daily sets it to what the material still needs and the Aether allows, and enters a Difficulty 3 stage it has not won there in the last 7 days at x1 first. It spends only Aether above Aether to Keep and never more than it read when the step began, makes at most 12 entries a Daily, starts none once the step has run 9 minutes and stops if the step runs 15. In the fight it presses the game's Auto only after Auto has shown off for 5 seconds, and never once it has shown on in that fight; on the result it presses Confirm, never Retry or Next Difficulty. When Daily stops on a Simulation fight it did not start, one that has run 5 minutes, or one whose Auto is still off after two presses, it first saves that screen as a picture in the `logs\unknown` folder. `data/sim_record.json` keeps each stage's wins, losses and entries for the next Daily (an entry Daily stopped during counts as a loss), and a material whose count has not risen after farming it on two days is left alone for 7 days. Neither file needs editing. The finish message says how much Aether went into how many entries, on which stage, Difficulty and Combat Efficiency, the Aether count before and after, why the step ended, and any material left alone. With the setting off, Daily runs as before.
- **Spending safety:** Daily's Simulation step never recharges Aether and never uses Aether Cells, items or Crystals. On the Recharge Aether dialog it presses at most the X, nothing at all when the dialog does not read clearly, and then stops. After every fight it stops unless Aether fell by no more than that entry's cost and the Aether Cells count stayed the same, and Aether that rises during a fight by more than it refills by itself ends the step for this run. The step is skipped while an open Chaos run locks Simulation. Unlike the other chores it is never skipped on a screen Daily does not know: Daily stops there with nothing pressed and says where the game is, how to get back to the Lobby and, when a fight may still be running, to finish or leave it first.
- **Daily:** when Daily stops on a screen it does not know, it first saves that screen as a picture in the `logs\unknown` folder, named by the date and time, and the log names the file. Attach it when you report the stop. The stop and its message are as before, and if the picture cannot be saved, Daily still stops.
- **Daily and Chaos Manifestation:** when the game shows a banner for something your level or the story just unlocked, Daily and Chaos now deal with it. A banner that closes with `Tap the screen.` is closed by a tap on that caption, at most 3 times for the same banner, and each new banner gets its own 3 taps. If the same banner still shows after that, the bot stops and names it: close it, then press Start again. A banner with Proceed with Tutorial or Go Now stops the run at once with nothing pressed, and the message names the banner and its button, because starting a tutorial or a story move stays your choice: press it, finish what it opens, then press Start again. Daily waits with nothing pressed while a banner is still fading in. In a Chaos run that Story handed over, a banner is never tapped, and only one with a button stops the run. Skip Tutorial and Rescue are still never pressed.

### Changed

- **Daily:** when one of Daily's chores (the mail, the Activity rewards, the achievements, the Carnival attendance, the Event list visit with The Path of a Captain and Dream Park, or the invest step) sits on a screen Daily does not know for 30 seconds, Daily now skips that chore instead of stopping. It saves the screen as a picture in `logs\unknown`, named by the date, the time and the chore, and makes one press back: the screen's back arrow when it shows lit in the top-left corner, otherwise Esc, which is not pressed while the screen may be the Lobby. If that Esc opens Graphic Settings, Daily closes it by its X. It then leaves the chore's screens it knows the way it always does and goes on with the next chore from the Lobby. The log names the chore it skips, and the finish message says `skipped` for it and names its picture. A skipped invest step keeps what it read in `data/farm_goals.json`.
- **Daily:** Daily still stops with nothing pressed, so the press back never lands on a dialog or interrupts a spend, when the screen shows Confirm, Cancel, Enter, Replenish or a button Daily never presses (the Lobby's own Rescue button, which still reads under a popup over the Lobby, does not count here, and it is never pressed), while a ride upgrade, a Rank Up, a park skill or an invest spend waits for its outcome (a Rank Up no longer counts as waiting once Daily has closed the Rank screen by its X), when no chore is under way, and when two chores have already been skipped in that run. When the screen is still unknown 30 seconds after the press back, Daily stops and says it could not get back to the Lobby. Each of these stops saves its picture too, and when chores were skipped earlier in the run, its message names them.

### Fixed

- **Daily:** when the Dream Park visit was skipped, the finish message now says `Dream Park skipped` instead of park counts for a visit that did not happen.
- **Spending safety:** the Recharge Aether dialog is now cancelled and the run stopped even when its line naming Aether does not read: the bot also knows the dialog by its Select recharging method line and by the line saying what the chosen amount will recharge. Before, a misread of that one word could let the bot press the dialog's Confirm. Card text such as Recharging or Recharge Tenacity is not taken for the dialog, so a shop or reward dialog over those cards is confirmed as before.
- **Chaos Manifestation:** on the walk from the Lobby, Chaos no longer stops on its first look at the Chaos Manifestation map while the map is still fading in. It waits up to 6 seconds with nothing pressed and opens The Blue Pot as soon as it reads. Only when The Blue Pot still has not read after the wait does it stop, with the usual message.
- **Fights:** the fight record in the `data` folder now ends a fight on the Global client as lost when the screen shows Battle failed, and as won when its result screen shows MVP beside Reward, instead of leaving the result unknown when neither a card reward, the team's HP nor a next fight in the same run told it.
- **Daily:** with Goal Combatants set, Daily no longer stops on an unknown screen when a Level Up reaches the cap, the game opens that Combatant's Promotion panel by itself, its button reads something other than Promotions and its material counter does not read, for example a short counter whose red first number is missed. It leaves the panel by its back arrow, marks that Combatant `partial` and goes on to the Partner, Potential and the next Combatant. A Potential node panel whose button reads something other than Activate and whose counter does not read is now left the same way instead of being taken for a screen Daily does not know. Such a panel is written as short only once it has read the same way for 3 seconds, so a Promotions or Activate button misread for a moment does not skip a ready spend. Nothing new can be spent: a Promotions or Activate button is still pressed only with its counter read whole. Where the finish message names such a Promotion or node as short, it says "counter unread".
- **Daily:** `data/farm_goals.json` is now written each time Daily notes what a Goal Combatant is short of or finishes with one, and once more at the end, so a stop keeps what was read (a stop before the first note leaves the file from the run before). The file now lists every Goal Combatant first, marked `visited`, `partial` or `unvisited`, then the short actions. A Combatant is marked `visited` only when Daily got through its whole visit with every panel read whole and every spend taking effect. It is marked `partial` when the visit ended early or the step stopped during it, and also when a panel or its counter was left unread, its Stats button at the level cap did not read Promotions, its Partner's upgrade button did not read, a Potential node opened a panel with another name, or a spend changed nothing. A Combatant marked `partial` may be short of more than its lines show.

## 2026-11-24

Daily claims the Activity rewards, achievements, the Carnival's attendance and The Path of a Captain's tiers and can invest in the Combatants you name, Chaos opens the chests in event rooms, kill plans skip an enemy that shrugs off hits and hit a boss's summons with damage to all before it eats them, and the bot presses nothing while a run's menu is open or one of its safety rules is missing.

### New

- **Daily:** after the mail, Daily claims every reward that reads ready in the Activity window: Growth Guide cards and stage rewards, the daily schedule's Claim All, finished weekly goals and milestones, and the Achievement Log's reward. Then it presses Claim All in each of the Achievement screen's four categories. A claim is pressed only while its button reads ready, never a Move button that leaves the window, and Daily stops when two claims in a row open nothing. The finish message counts what was taken: weekly goals, milestone tiers, Achievement Log levels, Carnival days and Path of a Captain tiers, even when one press took several, and names each Claim All press.
- **Daily:** while the Nightmare Carnival runs, Daily opens it from the Lobby's banner and claims every pending attendance day with one press. It never presses Check-In Make-Up or the Exchange, and once the banner is gone the chore is skipped.
- **Daily:** on the Event list, Daily opens The Path of a Captain before Dream Park and claims each tier your Captain level has reached.
- **Daily:** new **Goal Combatants** and **Units to Keep** settings. With Goal Combatants set, Daily ends by investing in the listed Combatants, one at a time in the list's order, from materials and Units already owned: each one's Promotion, Level Up to the cap, its Partner's Promotion and Level Up, Potential node 01, and node 02 for the first in the list. A spend is pressed only when the game's button reads Promotions, Level Up or Activate, the counter shows enough and the Units left stay at or above Units to Keep (300,000 by default). Activate is pressed once per node level, and a node's panel that shows again afterwards is left by its back arrow. Nothing is merged, replenished, dismantled or bought. A Combatant later in the list is not levelled while one before it is below its cap or has a Promotion ready that only Units to Keep holds back. What each Combatant is still short of goes to `data/farm_goals.json` and the finish message. Empty, the default, skips the step.
- **Spending safety:** Chaos, Sortie, Story and Daily now check as they start that each of the bot's safety rules for that mode is in place, such as the ones that keep it off a run's Escape, heal only with Credits and claim Sortie loot with Reason only. When one is missing, the mode stops before any press and the notification reads "Safety guard missing:" with the rules' names.

### Changed

- **Fights:** in the fights the bot plays itself, an enemy that loses only 1 or 2 HP to a hit planned to take 20 or more, or nothing to two such hits, such as the Aether Eater, is no longer aimed at as a kill, its share of damage that hits all enemies no longer counts toward a card's worth, and it teaches the bot no hit values. A later hit that takes 20 HP or more from it makes it a target again.
- **Fights:** in the fights the bot plays itself, when a boss's intro or Enemy Info says it devours or kills the monsters beside it, cards that hit all enemies are played before the kills while one of its summons stands, and no hit on a single enemy is planned to kill a summon. Attacks that kill the boss for sure count as ending the fight, summons and all. This holds for that fight only and is forgotten once its result screen shows.
- **Spending safety:** while a run's menu is open (Chaos Info or Stage Info) in Chaos, Sortie or Story, the bot presses nothing, so a misread caption can no longer press the menu's Escape, which abandons the run. Only the retreat that **First Floor Only**, or in Chaos **Farm a Specific Epiphany on Floor 1**, asks for is still allowed there, in Chaos and Sortie, and it does not leave the run yet (see Known issues).

### Fixed

- **Chaos Manifestation:** in an Unidentified Area event such as the treasure room, the bot no longer presses the event's grey Enter, which made it treat the run as just started and stay in the room. It now opens the room's chests and carries on with Continue. A lit Enter is still pressed.
- **Chaos Manifestation:** **Farm Gaps** and **Farm Starting Card** no longer try to restart a run on the Global client, which only opened the run's menu and left the run waiting there until the five-minute stop. The run plays on and the log says so once a run, and Farm Gaps leaves the Chaos start page's Adaptation Distortion switch as it is. Farm Gaps' card removal and Farm Starting Card's place at the top of the card reward priority stay as they were.
- **Fights:** the bot no longer learns how hard a combatant hits from a card after which an enemy disappeared from the board, which could record a wrong value.

### Known issues

- **Chaos Manifestation** and **Sortie:** **First Floor Only**, and in Chaos **Farm a Specific Epiphany on Floor 1**, do not leave the run yet. After the first floor the bot opens the run's menu but looks for a Retreat button where the menu shows Escape, so the run waits on the menu until the five-minute stop.
- **Chaos Manifestation**, **Sortie** and **Story:** the bot does not close a run's menu left open. The run waits on it, and the five-minute stop ends the mode with its usual notification.
- **Daily:** a screen in the Activity window, on the Achievement screen or on The Path of a Captain that Daily does not know yet, such as a reward animation, stops Daily after 30 seconds with nothing pressed, before Dream Park. A Nightmare Carnival window that does not read is left by its back arrow instead, and the finish message says so.
- **Daily:** with Goal Combatants set, a Combatant screen Daily does not know yet, such as a first-visit explainer or a dialog over an upgrade panel, stops Daily after 30 seconds with nothing pressed. The step runs last, so every other chore is done by then.

## 2026-11-23

Chaos now walks itself from the Lobby to The Blue Pot, the fights the bot plays itself plan kills, Dream Park buys Another Happy Day while Happiness lags, and the bot's fallback presses leave a run's Escape alone.

### New

- **Chaos Manifestation:** started on the Lobby, the Chaos hub, the Chaos Manifestation map or the prompt to resume a run still open, Chaos now walks itself to The Blue Pot's Team Formation and starts. On the resume prompt it presses only Enter, never Cancel or Escape.
- **Dream Park:** while Happiness lags its Rank target the most, Daily buys levels of the park skill Another Happy Day with the park's profit, under the same price rule as AI Automation.
- **App and settings:** the bot keeps a record of every fight it plays itself (what it saw, what it played and how the fight ended) in the `data` folder, two files of about 8 MB at most, and remembers there how hard each combatant hits, so the first fights of a run can already plan a kill.
- **Spending safety:** the bot's fallback presses now leave a run's Escape alone, which abandons the run. An Enter that may be that Escape is not pressed, a frozen Chaos or Sortie screen showing Escape gets no random tap, a dialog that would escape a run nobody asked to leave is cancelled and the run stopped, and Daily and the Chaos walk stop before a press on Escape or Retreat.

### Changed

- **Fights:** in the fights the bot plays itself (Sortie, and Chaos and Story fights where the game's Auto is locked), an enemy that a sure attack can kill is finished first, before buffs. A card that hits the enemy you pick is aimed at the enemy it can finish, and damage that lands on a random enemy is counted on a kill only when one enemy is left.
- **Fights:** the bot no longer spends Action Points on a card that would do nothing, and plays Upgrade, shield and heal cards only when the fight needs them.
- **Fights:** each enemy's HP and action counter are read off a closer look, enemies that already acted this turn are still read, and round scenery that looks like the targeting reticle is ignored.
- **Chaos Manifestation:** Chaos opens the team page on every layer, as Sortie does, so later layers play with the current deck and team instead of the first layer's.
- **Chaos Manifestation** and **Sortie:** an Epiphany goes on a card from your "Cards to Epiphany" list when one is offered, or else on the strongest card that has none yet. When every card already carries one, or the deck has not been read, only a listed card takes it.
- **Chaos Manifestation**, **Sortie** and **Story:** after a Confirm, Continue, Leave, Next, Settlement or tap-the-screen tap, the bot moves on as soon as the caption leaves the screen, never later than before. Taps that buy, remove or equip keep the full wait.
- **Dream Park:** Daily finds AI Automation even when its row reads with a wider bullet, drags the facilities list again each time it opens, and moves on from a ride upgrade as soon as the ride's level reads risen.

### Fixed

- **Chaos Manifestation:** the card reward skip is confirmed when a card behind its dialog reads Crystallization, Retreat or Elimination, instead of stopping the run.
- **Chaos Manifestation:** the next run no longer carries on the last run's fight or its shop's equipment buying when it reaches the same floor and node, and every task starts with an empty deck.
- **Daily:** a faded Lobby is woken for the daily chores even when its character's speech bubble shows.

### Known issues

- **Chaos Manifestation:** the walk from the Lobby goes only to The Blue Pot, and stops when the map does not show it.

## 2026-11-22

Daily claims the attendance reward, and Dream Park takes its earned Rank Ups, builds Special Guest and upgrades its AI Automation skill.

### New

- **Daily:** claims today's card on the daily attendance popup, then closes it.
- **Dream Park:** once a visit, Daily upgrades the park skill AI Automation one level at a time while a level costs no more than the profit and no more than what the park earns in the 10 minutes of offline time the level adds, so it pays for itself by the next visit. No other skill is pressed.
- **Dream Park:** when the ride Daily wants sits further down the facilities list, it drags the list a short way, a few times a visit at most, so rides such as Special Guest get built.

### Changed

- **Dream Park:** when the emotion furthest behind has no ride to upgrade in view, Daily upgrades a ride of the next emotion behind instead of stopping the upgrades.
- **Dream Park:** while an earned Rank Up is still to be taken, the profit is kept for the new ride the next Rank brings rather than spent on the cheapest rides, and the Manage panel is visited at most once for each Rank target.
- **Spending safety:** Dream Park stops the visit when any line of the facilities list reads a word for Crystals, other account currency, real money or a purchase.

### Fixed

- **Dream Park:** an earned Rank Up is taken even when the Manage panel reads a slash in the emotion values as a 1.
- **Dream Park:** Daily closes the Profit Report the park opens on after time away, and skips a story a Rank Up starts, with "Do not show" ticked.
- **Daily:** the Lobby's Menu is pressed on a blank screen only when that screen is the faded Lobby.
- **Story:** "Do not show" is ticked on the smaller story skip dialog too, and a line of dialogue showing under that dialog no longer stops Story.

### From steve's version

- **Fights:** a turn whose hand counter keeps reading empty after the deal is ended instead of waited on.
- **Chaos Manifestation** and **Sortie:** every pin in an event's scene, such as an unopened chest or a Shattered Memory, is tapped before an option is picked.

## 2026-11-21

A new Daily task with a Nightmare Dream Park visit, Story plays Battle Missions and hands Chaos stages to Chaos, Chaos plays its own fights until the game's Auto unlocks, and more stops that keep your account safe.

### What you need to do

- **App and settings:** set Game Language to the language your game shows. Chaos, Sortie and Story now stop at the start with a message naming the value to set when it does not match.
- **Chaos Manifestation:** you no longer need the game's auto-battle on before Captain Lv 30, where it unlocks. Keep **Show Keybinds** on in the game's Settings, Keybinds tab.

### New

- **Daily:** a new Daily task. Start it on the Lobby: it closes the entry popups, claims all mail and stops back on the Lobby. It wakes a faded Lobby, never presses mail deletion, the Shop, a purchase, Crystals or Rescue, and presses nothing on a screen it does not know.
- **Dream Park:** while Nightmare Dream Park runs, Daily visits it: it takes earned Rank Ups, builds newly unlocked rides, upgrades the rides of the emotion furthest behind its Rank target and claims the park's achievements. It spends only the park's own profit, and presses a row only when its price reads as a plain park number. When the event is not running, Daily skips the park.
- **Chaos Manifestation:** while the game's Auto is still locked (it unlocks at Captain Lv 30), Chaos plays its fights itself with Sortie's card picking, and stops the run when a locked fight makes no progress for 3 minutes.
- **Chaos Manifestation:** with "Claim Additional Loot with Loot Certification Cards" on, Chaos claims the final Settlement's Additional Loot with a card before it leaves, skips the claim when the counter reads 0/4 and keeps the setting on. It stops the run if the loot question keeps coming back.
- **Story:** from the Story hub, Story opens Battle Missions and plays the chapter's open NORMAL missions left to right on the game's Auto, turning on Auto in their fights.
- **Story:** when Story reaches a chapter's Chaos stage with a full team, it hands the stage to the Chaos task and takes the chapter back after the run. For that run, re-observing, Loot Certification Cards, Breakdown treatment, Zero System merges and save deletion stay off, whatever your Chaos settings say.
- **Spending safety:** Chaos, Sortie, Story and Daily stop on a Rescue screen or dialog without pressing anything, so pulls and their records stay your choice.
- **Tutorial:** while the tutorial's Skip Tutorial button shows, every mode refuses any tap on it and stops the run. Daily stops before it presses anything there.

### Changed

- **Chaos Manifestation:** a card removal takes Basic cards and never a card your build preset pinned, instead of any card on one combatant's row, unique ones included.
- **Story:** "Do not show" is ticked on the story skip dialog and on Battle Prep before they are confirmed, and the skip dialog's story summary no longer stops Story on a word that sounds like spending.
- **Story:** Story stops on the Lobby, on a screen that has not changed for 5 minutes, and when it reaches a Chaos stage again that the last Chaos run did not clear.

### Fixed

- **Chaos Manifestation:** Chaos enters at the current difficulty on the Chaos Manifestation Entry Guide, leaving its "Do not show" box to you, and closes the Exploration record notice after a run.
- **Chaos Manifestation:** things on screen that only look like event options, such as the magnifier or the Exploration record card, are no longer taken for one.
- **Chaos Manifestation** and **Sortie:** started on the Lobby, they say in English why they stopped and what to open.
- **Chaos Manifestation:** a dice result is no longer taken as failed while its caption is still blank.

### Known issues

- **Story:** Battle Missions stops when no open mission is left, at a lock, at a card that is not B1 to B6 (such as the Promotion Mission), at the growth tutorial, on a list not on its NORMAL tab, and after a mission's one retry.
- **Daily:** Daily stops, pressing nothing, on any screen it does not know for 30 seconds.

## 2026-11-20

CZN Auto+ starts: the bot refuses dialogs that spend account currency, delete or retreat unasked, stops a frozen run, and starts with every save kept and Breakdown treatment off.

### What you need to do

- **App and settings:** saved settings are kept. If yours come from steve's version, check "Treat Breakdown" (it now starts off) and "Delete Saves Worth This Many TB or Less" (it now starts at 0, which keeps every save).
- **App and settings:** there is no installer yet. Run the app from source, as the README describes.

### New

- **Spending safety:** a centred Confirm on a dialog that would spend Crystals, Aether or other account currency, pay real money, buy something not priced in Credits, delete something nobody asked to delete or retreat from a run nobody asked to leave is not confirmed: the bot presses its Cancel when one reads, otherwise nothing, and the run stops with a message. Credits inside a run stay allowed, for the shop, card removal and the like.
- **Spending safety:** in Chaos and Sortie, the bot no longer taps at random on a frozen screen that can spend or discard anything.
- **Chaos Manifestation** and **Sortie:** a run whose screen has not changed for 5 minutes stops with a message instead of looping until someone looks.
- **Chaos Manifestation:** with "Treat Breakdown" off, a run that reaches the Epione Center with a combatant to treat stops there instead of paying.

### Changed

- **App and settings:** the app is now called CZN Auto+ and credits steve1316 and baoxin1100.
