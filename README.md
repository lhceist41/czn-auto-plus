<div align="center">
  <h1 align="center">
    <img src="icons/icon.png" width="200" alt="CZN Auto+ icon"/>
    <br/>
    CZN Auto+
  </h1>

  <p>
    Automation for the Global (English) PC client of Chaos Zero Nightmare. It does your daily chores and plays Chaos
    Manifestation, Sortie and Story for you by reading the screen and pressing buttons, built on
    <a href="https://github.com/ok-oldking/ok-script">ok-script</a>.
  </p>

  <p><i>It only simulates mouse and keyboard input. It never reads game memory or touches game files.</i></p>
</div>

<div align="center">

[![Latest release](https://img.shields.io/github/v/release/lhceist41/czn-auto-plus)](https://github.com/lhceist41/czn-auto-plus/releases/latest)
![Platform](https://img.shields.io/badge/platform-Windows-blue)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-informational)](CHANGELOG.md)

</div>

- **Daily:** claims attendance, all mail, the ready Activity rewards and achievements, the Nightmare Carnival's attendance and The
  Path of a Captain's tiers, runs Nightmare Dream Park with the park's own profit while the event is on, and promotes and
  levels the Combatants you name from materials you already own. With Spend Aether in Simulation on, it also spends
  spare Aether in Simulation on what those Combatants are short of, or on Combatant Level Up Materials when you name
  none. It approves waiting policies in Ark City's Policy Office and claims the ready Exploration rewards of The Blue
  Pot.
- **Chaos Manifestation:** walks from the Lobby to The Blue Pot and plays whole runs: routes, events, cards, shops,
  equipment and fights.
- **Sortie:** plays whole Sortie runs and picks every card in its fights itself.
- **Story:** skips story scenes, plays story fights and a chapter's open Battle Missions, and hands a chapter's Chaos
  stage to Chaos mode and back.
- **Safe by default:** stops instead of spending Crystals or money, deleting saves or abandoning a run nobody asked to
  leave. See [what the bot changes on your account](#what-the-bot-changes-on-your-account).
- **Tells you why it stops:** most stops raise a Windows notification with the reason and what to do; the
  [few that do not](#stops-and-notifications) are logged.

**Get started:** [download the latest release](https://github.com/lhceist41/czn-auto-plus/releases/latest), then follow
[Download and install](#download-and-install) and [Before your first run](#before-your-first-run). Use at your own
risk: read the [disclaimer](#disclaimer).

> [!NOTE]
> CZN Auto+ by lhceist41 is built on [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english), which
> started as a fork of [baoxin1100/ok-kes](https://github.com/baoxin1100/ok-kes). It is built and tested for the
> **Global PC client** only. It has drifted far enough from ok-kes that the Chinese clients will likely run into
> trouble, so use ok-kes for those.

## Disclaimer

A free tool for personal use. Use it at your own risk: this project is not responsible for anything that happens to
your account. Third-party tools that automate a game can break its terms of service and may lead to penalties or a
suspended account.

## Requirements

- Windows, and the Global PC client of Chaos Zero Nightmare, started through STOVE.
- The game at 16:9, at least 1280x720 (1920x1080 works well).
- Administrator rights: the game runs elevated, so without them Windows silently drops every click the app sends.

## Download and install

1. Open the [latest release](https://github.com/lhceist41/czn-auto-plus/releases/latest) and download one installer
   from its **Assets**:
   - `czn-auto-plus-win32-en-setup-<version>.exe`, the full installer (the large file), with Python and the app packed
     in. Take this one if unsure.
   - `czn-auto-plus-win32-online-setup-<version>.exe`, a small setup that downloads Python and the app on its first
     start.

   Leave the **Source code** archives alone: they hold no installer.
2. **Optional check:** the release page lists a SHA-256 for each file. In PowerShell, run `Get-FileHash` on the file you
   downloaded, for example `Get-FileHash $HOME\Downloads\czn-auto-plus-win32-en-setup-v1.0.0.exe`, and compare its
   Hash with the one on the page (upper or lower case does not matter).
3. **SmartScreen:** the installer is not code-signed, so Windows may show "Windows protected your PC". Press
   **More info**, then **Run anyway**. Your browser may warn about the download for the same reason.
4. **Administrator rights:** Windows asks for them when the app starts (and may ask during the install). Press **Yes**.
   The game runs elevated, so the app has to as well.
5. **Windows Defender:** the app may offer to add its folder to Defender's exclusions. This avoids false alarms on the
   app's files. It is your choice; if you skip it and Defender later blocks the app, add the exclusion then.

The installer adds a `czn-auto-plus` shortcut to the desktop and the Start menu, and the app's window is titled
**CZN Auto+**. By default it installs to a `czn-auto-plus` folder on your first drive other than C: when you have one,
otherwise under Program Files or your user's local app data.

To uninstall, use **Settings > Apps** in Windows and pick `czn-auto-plus`. The uninstaller offers to delete the app's
data. On a PC with only a C: drive the app's folder is that data, so ticking it also deletes your settings: copy the
`configs` folder somewhere else first if you want to keep them.

Prefer to run it from source? See [Running from source](#running-from-source).

## First start

Starting the shortcut opens the launcher window first. With the full installer the app starts right away; the online
setup first downloads Python and the app, which takes a while. Then the **CZN Auto+** window opens.

- **Start with Windows:** on the app's **Settings** page, the **App Launcher** section's **Auto Start CZN Auto+**
  starts the launcher when you sign in to Windows. Off by default.
- **Your settings** live in the `configs` folder inside the app's folder. To open that folder, press the game
  connection button at the left of the bar under the window's title, then **Open folder**, **Install Folder**.

## Updates

By default the app updates itself from this repository's releases when it starts.

- **Update by hand:** on the **Settings** page, set the **App Launcher** section's **Auto Update** to
  **Manual Update**. The app then only tells you when a new version is out.
- **Pick a version:** on the **About** page, press **Check for updates**, pick a version from the list and press
  **Update**, or **Downgrade** for an older one. To stay on an older version, set Auto Update to Manual Update first,
  or the next start moves you to the newest again.
- **Your version** shows on the About page, for example `v1.0.0`.
- **Only this repository:** every version updates from this repository alone, so an update never moves you to
  steve's version, and steve's version never updates into this one.

Every release and its files: [releases page](https://github.com/lhceist41/czn-auto-plus/releases). What changed,
newest first: [CHANGELOG.md](CHANGELOG.md).

## Coming from steve's ok-czn-english

CZN Auto+ is a separate app with its own folder, shortcut and uninstall entry, so you can install it next to steve's
version.

1. Install CZN Auto+ as above.
2. **Settings (optional):** with both apps closed, copy the `configs` folder from steve's version's folder into
   CZN Auto+'s folder (in each app: game connection button, **Open folder**, **Install Folder**). Check them once on
   the Settings page afterwards.
3. Uninstall steve's version from **Settings > Apps** in Windows, where it is listed as `ok-czn`.

**Never run both at once:** both drive the same game window.

## Before your first run

1. **Game window and rights:** keep the game at 16:9, at least 1280x720, and let the app run as administrator (press
   **Yes** when Windows asks).
2. **Show Keybinds:** in the game's Settings, Keybinds tab, set **Show Keybinds** to ON. The fights the bot plays
   itself (Sortie, Story fights, and Chaos fights before Captain Lv 30) play cards by these keys.
3. **Game Language:** keep it on **English** on the app's Settings page. If it does not match the game, the run stops
   and says what to change.
4. **Story Auto and Fast Forward:** nothing to set. The bot presses Skip on story scenes and turns the dialogue bar's
   Auto and Fast Forward on by itself.
5. **Start screen:** open the screen the mode starts from, pick the mode on the **Tasks** page and press **Run task**.
   Open the game yourself first: the app does not start it, and waits up to 2 minutes for its window.

| Mode | Start it on |
| --- | --- |
| Daily | The Lobby, or the game's title screen |
| Chaos | The Lobby, the Chaos hub, the Chaos Manifestation map, or the prompt to resume a run still open |
| Sortie | Sortie's own screens in the game |
| Story | Inside Story, on a chapter |

## The app

<img src="docs/images/tasks_page.png" alt="The Tasks page with Chaos selected: the four modes on the left, Chaos's everyday settings on the right and the folded sections below them" width="800" />

Pick a mode on the left. Its settings open on the right, and **Run task** starts it. Only one mode runs at a time.

Once Chaos or Sortie has run, an **Info** tab shows how the run went: time elapsed, the last thing the bot did, floor,
credits, runs against your stop limit, one row per combatant with their equipment, and the cards removed and gained
this run.

The **Settings** page holds the settings shared by every mode:

- **Game Language:** the language the game shows. English for the Global client.
- **OCR Backend:** how the screen is read. Auto uses ONNX Runtime; OpenVINO is an option on Intel machines. Restart the
  app after changing it.
- **Input Variance:** spreads clicks around the middle of each button, varies how long each press is held and waits a
  short reaction delay before acting on a new screen, all on by default. Breaks are off by default.
- **Auto Analysis:** off by default. Records what the game's own Auto plays, for studying it.

## Modes

### Daily

Starts on the Lobby and closes its entry popups, claims the daily attendance reward and all mail, then the rewards that
read ready in the Activity window (Growth Guide, the daily and weekly schedules, Achievement Log) and on the Achievement
screen (Claim All in each category). While the Nightmare Carnival runs it opens it from the Lobby's banner and claims
every pending attendance day, never Check-In Make-Up or the Exchange. In the Event list it claims each reached tier of
The Path of a Captain, then visits Nightmare
Dream Park while the event runs. In the park it ranks up, builds and upgrades rides, buys the park skills AI Automation
and Another Happy Day and claims the park's achievements, all with the park's own profit: it presses a price only when it
reads as park profit, and stops on a Crystal or money price. Daily stops on the Lobby and presses nothing else, except
for an unlock banner's caption (below), `TOUCH TO START` when it starts on the game's title screen (at most 3 taps a
run), one press when a chore sits on a screen Daily does not know for 30 seconds, and the X of Graphic Settings when
that press opens it. That press is the popup's X when the screen shows a popup with a white X at the right of its title
bar, as Dream Park's Recruit Manager does, and otherwise one press back. Daily then skips that chore and goes on with
the next, at most twice a run, and the finish message names each skip. On a dialog, while a spend awaits its
outcome, or when the screen stays unknown after that press, it stops with nothing more pressed.

When the game shows a banner for something your level or the story just unlocked, Daily closes it with a tap on its
`Tap the screen.` caption, at most 3 times for the same banner, and stops naming the banner if it still shows. While a
banner is still fading in, Daily waits with nothing pressed. A banner with Proceed with Tutorial or Go Now stops Daily at
once with nothing pressed, since starting a tutorial or a story move stays your choice: press it, finish what it opens,
then press Start again.

With **Goal Combatants** set, Daily then invests in them, one at a time in the list's order, from materials and Units
you already hold: each one's Promotion, Level Up to the cap, its Partner's Promotion and Level Up, and Potential node 01,
plus node 02 for the first in the list. It presses a spend only when the game's own button reads Promotions, Level Up or
Activate, the counter shows enough and the Units left stay at or above **Units to Keep** (300,000 by default). It never
merges, replenishes, dismantles or buys, so a button offering one of those counts as short. Each Combatant and Partner is
promoted at most once a run, and a Combatant later in the list is not levelled while one before it is below its level cap
or has a Promotion ready that only Units to Keep holds back, so the Combat Memories, Support Data and Units the first can
use stay for it. What each one is
still short of is written to `data/farm_goals.json` and named in the finish message. The file is written again each time
Daily learns more, so a stop keeps what was read (a stop before Daily first writes it leaves the file from the run
before). It marks each Goal Combatant `visited`, `partial` or `unvisited`. `visited` means Daily got through the whole
visit with every panel read whole and every spend taking effect. `partial` means the visit ended early or the step
stopped during it, or a panel or its counter was left unread, the Stats button at the level cap did not read
Promotions, the Partner's upgrade button did not read, a Potential node opened a panel with another name, or a spend
changed nothing; such a Combatant may be short of more than its lines show. A Promotion panel whose button does not
read Promotions, or a Potential node panel whose button does not read Activate, is left by its back arrow even when its
counter does not read. It is written as short only once it has read the same way for 3 seconds, and where the finish
message names it, it says "counter unread". A Combatant whose card is not on the Combatant List's visible row is
skipped. Empty, the default, skips this step.

With **Spend Aether in Simulation** on (off by default), Daily spends Aether in Combat Training's Simulation stages
after Dream Park and before investing. It farms the Promotion and Potential materials `data/farm_goals.json` says the
Goal Combatants are short of: the first in the list first, and for each one its Promotion before its Partner's
Promotion and its Potential nodes. That file is the one an earlier Daily's invest step wrote, and it counts only when
it is less than 3 days old. When there is no such file, or it marks a Goal Combatant `unvisited` or leaves one out, as
after you add one to the list, Daily invests first and spends the Aether right after, on what the invest step just
wrote down. With nothing in it to farm, or no such file, Daily farms the Potential Materials stage of
the first Goal Combatant's attribute, or Combatant Level Up Materials when Goal Combatants is empty. Each stage is
entered at Difficulty 3, or at Difficulty 2 where 3 is locked or was lost in the last 7 days; a loss at Difficulty 2
ends the step. One run costs 20 Aether and Combat Efficiency multiplies it, up to x6: Daily sets it to what the
material still needs and the Aether allows, and enters a Difficulty 3 stage it has not won there in the last 7 days at
x1 first. It spends only Aether above **Aether to Keep** (0 by default) and never more than it read when the step
began, makes at most 12 entries a Daily, starts none once the step has run 9 minutes and stops if the step runs 15. In
the fight it presses the game's Auto only after Auto has shown off for 5 seconds, and never once it has shown on in
that fight; on the result it presses Confirm, never Retry or Next Difficulty. It never
recharges Aether and never uses Aether Cells, items or Crystals. On the Recharge Aether dialog it presses at most the
X, nothing at all when the dialog does not read clearly, and then stops. After every fight it stops unless Aether fell
by no more than that entry's cost and the Aether Cells count stayed the same. Aether that rises during a fight by more
than it refills by itself ends the step for this run. The step is skipped while an open Chaos run locks Simulation.
Unlike the other chores it is never skipped on a screen Daily does not know: Daily stops there with nothing pressed and
says where the game is and how to get back. `data/sim_record.json` keeps each stage's wins, losses and entries for the
next Daily, and a material whose count has not risen after farming it on two days is left alone for 7 days. After a
fight Daily stopped during, the next Difficulty 3 entry on that stage is a single run at Combat Efficiency x1; only a
loss Daily saw, or two such fights in a row, sends the stage to Difficulty 2 for 7 days. Neither file needs editing.
The finish message says how much Aether went into how
many entries, on which stage, Difficulty and Combat Efficiency, the Aether count before and after, why the step ended,
and any material left alone.

While the Lobby shows waiting policies, Daily then opens Ark City's Policy Office and approves them with the stamp, up to
3 a run. It scores both options of a document: their Policy Points, plus 10 for each Research Note, which is what
Nono's Shop asks for one. On a tie the option that lowers fewer indices wins, then the one that raises them more, then
the right one. Daily stamps a document only when that rule picks its right option, both options have read for 2 seconds
and nothing on it shows a price or Crystals other than an option's `Obtain Crystals` reward, and it tries a stamp that
did not take once more. A document whose rule picks the left option stays pending, and the finish message names it,
because Daily cannot place that stamp yet. It never presses Propose policy.

When the Simulation step made an entry or the invest step a spend, Daily then opens the Activity window once more
and claims what those earned on its tabs, the same way as before. The finish message adds those claims to the
Activity counts.

Last, Daily presses the Lobby's Chaos, opens Chaos Manifestation and The Blue Pot, presses its Reward Info and claims the
Exploration Record's ready First Achievement Rewards, then goes back to the Lobby by the back arrows. It never presses
The Blue Pot's Enter, the Team Formation or anything else that starts a run. When the game asks whether to enter a
Chaos run still open, Daily presses nothing on that prompt and stops after 10 seconds: finish or leave the run in Chaos,
then press Start again. A Lobby without its Chaos caption skips this step.

### Chaos Manifestation

- Started on the Lobby, the Chaos hub or the Chaos Manifestation map, it walks to **The Blue Pot** and starts there.
  On the prompt to resume an open run it presses only Enter. Other Chaos maps are not walked to yet.
- Closes an unlock banner with a tap on its `Tap the screen.` caption, at most 3 times for the same banner, and stops
  naming it if it still shows. A banner with Proceed with Tutorial or Go Now stops the run with nothing pressed, so
  starting a tutorial or a story move stays your choice. In a run Story handed over, a banner is never tapped, and only
  one with a button stops the run.
- Plays whole runs: routes, Unidentified Areas, card rewards, removals, Epiphanies, shops, Safe Zones and equipment.
- The game's own auto-battle unlocks at Captain Lv 30, and from then the bot turns it on. Until then the bot plays the
  cards itself, as in Sortie, and stops the run if a fight makes no progress for 3 minutes.
- Re-observes the Chaos start page while it carries a modifier on your blacklist (Anxiety and Plague by default), as
  far as your event currency allows. On by default.
- Can hunt a Zero System Codex for the Chaos, season and save limit you want.
- Handles the season mechanics: Season 3 Persona cards, the Season 4 **Desire Faction** you pick, and Season 5 Memory
  cards and End of Memory.
- Claims the Settlement's Additional Loot with the weekly Loot Certification Cards only.
- Stops after a set number of runs, or pauses before a chosen boss so you can take over. **First Floor Only** does not
  leave a run yet: after the first floor the run waits on its menu until the five-minute stop ends it.

### Sortie

- Plays whole Sortie runs and fights every battle itself. **Smart Card Play** spends each turn's Action Points on the
  cards worth the most, from each card's cost, type and effect text, and finishes an enemy a sure attack can kill
  first.
- Each combatant has their own kit, so the bot knows what their cards combo with.
- Drafts combatants by your priority list, or by role when you have not set one.
- Claims the Chaos Loot at the end with Reason only, never charging Reason with Aether.
- Each run costs Aether: Sortie starts a run only while your Aether covers the cost shown on the formation, and stops
  with nothing pressed when it runs short or cannot read the numbers.

### Story

- Presses Skip on story scenes and plays story fights.
- Plays a chapter's open Battle Missions left to right on the game's Auto.
- Hands a chapter's Chaos stage to Chaos mode and takes the chapter back once the run ends. That run spends and
  deletes nothing, whatever your Chaos settings say.
- Stops at a lock, at a Battle Missions list with nothing open, at the growth tutorial and on the Lobby.

## Cards and equipment

- **Epiphanies** go on a card your build preset pinned when one is offered, then on a card from your list, and
  otherwise on the strongest card that has none yet. When every card already carries one, only a listed card takes it.
- **Removals** follow your list and keep pinned cards. **Copies** take only cards on your list.
- **Meditation**, at a Safe Zone, re-rolls the Epiphany on a card your build preset pinned. On by default.
- **Shop cards** stay on the shelf with Buy Shop Cards off, so Credits go only to removals and equipment.
  **Monster Card** rewards can be skipped on their own switch.
- **Equipment** goes to the combatant the game marks "Recommended", and a Mythic piece is never passed over. Extracting
  spare equipment for Credits is off by default.

## What the bot changes on your account

- **Never:** it is built never to spend Crystals or money. A dialog that would spend account currency, delete or
  retreat when nobody asked is cancelled and the run stopped. It never presses a run's Escape, never taps Skip
  Tutorial, and stops on every Rescue screen without pressing anything, so pulls stay your choice.
- **Spends inside a run:** in-run Credits on shops, card removals, Meditation and Extract. A shop is never rerolled for
  Credits after its free refreshes unless you set a threshold.
  A shop item is bought only when its price reads and fits the run's Credits.
- **May spend outside a run:** event currency for Re-observe (on by default), and Credits or Chaos Orbs for Zero System
  merges, up to 3 per Codex by default. Daily spends Dream Park's own profit and, for the Goal Combatants you set, the
  Units, Manuals, certificates, Combat Memories, Support Data and Growth Stones a Promotion, Level Up or Potential node
  costs, never below Units to Keep. With Spend Aether in Simulation on, Daily also spends Aether in Simulation, never
  below Aether to Keep; it never recharges Aether or uses Aether Cells for it.
- **Weekly and daily items:** Loot Certification Cards for Chaos loot and Reason for Sortie loot. When Chaos runs out
  of cards, the rest of that run's loot is left. When Sortie runs out of Reason with **Claim Chaos Loot** on, it stops
  with nothing pressed; turn that setting off to keep running Sortie without claiming loot. Aether is never used for loot.
- **Deletes only what you set:** after a run it can delete stored saves worth a size you set or less. The default, 0,
  keeps every save. The run that reaches **Stop After This Many Runs** keeps all its saves. **Treat Breakdown** is off
  by default. With it on, a run visits the Epione Center for a Mental Breakdown or a combatant in Deep Trauma and stops
  there before any treatment, since the treatment may delete the combatant's save data: treat them yourself, then press
  Start again. It never presses **Delete Memories**, which deletes the save and costs Units.
- **Game prompts:** it ticks "Do not show" on both Story skip dialogs (until your next login) and on Battle Prep (for
  the day).
- **Policies:** Daily approves waiting policies in Ark City's Policy Office by the rule under [Daily](#daily), which
  changes the city's indices the way that option says.
- **Your settings stay on your PC:** the config sharing the base project offers is switched off.

## Stops and notifications

The app sends a Windows notification:

- when a mode starts, and when a Chaos or Sortie run finishes;
- in Chaos and Sortie, after a minute on one unchanged screen, repeated every few minutes while it lasts;
- when the bot stops a mode with a message of its own, with the reason and what to do: for example a dialog that would
  spend or delete, Skip Tutorial, an unlock banner with Proceed with Tutorial or Go Now, the five-minute stop below,
  Daily's stops, and Sortie started on the Lobby, or Chaos when it cannot walk from there.

A few stops the base project makes on screens a mode does not handle send no notification and show only in the log:
Story on the Lobby, and the Ark City screen.

Every mode stops once the screen has not changed for five minutes.

**Leave the mouse alone over the game while it runs.** Each click borrows your cursor and puts it back, and keys move it
to an empty strip of the screen, so your own mouse movement can land a click somewhere else.

## Settings

Every setting has an English name and description. The everyday ones sit at the top, and the rest fold into sections
in the order a run meets them: Map, Battle, Cards, Equipment, Safe Zone, Saves, one per season, and Zero System. A
**Changed** tag marks anything you moved off its default, and a folded section counts its changes.

Card, combatant and equipment lists are picked from the game's own names, so a typo can never quietly stop a setting
from working. Hover an option to see what it does in game. A few keyword settings, such as the Unidentified Area
options, stay free text.

<img src="docs/images/option_picker.png" alt="The list picker for cards to remove, with one card's effect shown on hover" width="600" />

## Troubleshooting

1. **Clicks do nothing:** the app needs administrator rights. Close it, start it again from its shortcut and press
   **Yes** when Windows asks. Running from source, start it from a PowerShell opened as Administrator.
2. **Antivirus:** add the app's folder to your exceptions, Windows Defender included.
3. **Wrong reads:** keep **Game Language** on English, turn off graphics card filters and sharpening, keep the game's
   default brightness, and close overlays that draw over the game.
4. **Resolution:** run the game at 16:9, at least 1280x720.
5. **Still stuck:** update (About page, **Check for updates**) and try again, then [report a bug](#reporting-a-bug).

## Reporting a bug

Open a [bug report](https://github.com/lhceist41/czn-auto-plus/issues/new/choose) and fill in the form:

- your version, from the About page;
- the mode, and the screen you started it on;
- what was on screen when it went wrong, and what the bot did or did not do;
- the log zip: press the game connection button at the left of the bar under the window's title, then
  **Export Logs**. The app saves `CZN Auto+-log.zip` to your Downloads folder and shows it. Attach that file.

Export the logs before you restart the app: it empties its screenshots folder at each start. The zip holds the app's
logs and its screenshots of the game, so look through it first if you mind sharing those.

---

## Developer Zone

### Running from source

You need [Git](https://git-scm.com/) and [Python 3.12](https://www.python.org/downloads/). Open **PowerShell as
Administrator** (without it Windows drops the app's clicks on the game) and clone the repository. These lines put it
in `czn-auto-plus` inside your user folder:

```powershell
cd $HOME
git clone https://github.com/lhceist41/czn-auto-plus.git
cd czn-auto-plus
```

Use Python 3.12 in a `.venv` inside the checkout:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt

python main.py          # release mode
python main_debug.py    # debug mode, with extra logging and a local control port
```

```powershell
.\run_tests.ps1         # every tests\Test*.py, in one process bar the manifest check
```

`requirements-dev.txt` adds only developer tooling; to just run the app, `pip install -r requirements.txt` is
enough. Next time, open PowerShell as Administrator, `cd` into the checkout, then run `.\.venv\Scripts\Activate.ps1`
and `python main.py`.

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process Bypass` in that window first. It
lasts only for that window and changes nothing permanent.

To update, run `git pull` in the checkout, then `pip install -r requirements.txt` again. A checkout from source does
not update itself.

### Layout

| Path | Holds |
| --- | --- |
| `ok_tasks/` | The original game automation, treated as vendored |
| `src/en/` | Everything this fork changes, applied as runtime patches |
| `src/en/kits/` | One module per combatant's kit |
| `i18n/` | The two translation catalogs |
| `scripts/` | Offline tools, not shipped |

Local files the app writes: `configs/` (your settings), `logs/`, `screenshots/` (emptied at each start),
`data/fights.jsonl`, a record of every fight the bot plays itself, kept to two files of about 8 MB at most, and two
files of Daily's. `data/farm_goals.json` holds what each Goal Combatant is still short of, and the Simulation step
reads it. Daily's invest step writes it only with Goal Combatants set, whole again each time it learns more, so an
edit lasts only until the next invest step. `data/sim_record.json` holds the Simulation step's wins, losses and
entries and what it farmed. Daily writes it only with Spend Aether in Simulation on, at each entry and each result.
Deleting it resets what the step remembers: each stage is tried at Difficulty 3 again, first at x1, and materials it
had left alone are farmed again.

### Translations

The two catalogs under `i18n/` run in **opposite directions**:

| Catalog | Direction | Holds |
| --- | --- | --- |
| `ok.po` | Chinese to English | The app's own labels, mode names and setting descriptions |
| `ocr.po` | English to Chinese | Game text read off the screen, rewritten into the Chinese the handlers compare against |

> [!CAUTION]
> **Never put UI strings in `ocr.po`.** It rewrites what the bot reads, so a stray entry there breaks recognition.

The app only reads the compiled `.mo` files, so run `python scripts/compile_i18n.py` after editing a `.po`.

### Offline tools

| Script | Does |
| --- | --- |
| `scripts/capture_window.py <name>` | Saves the game window to `captures/<name>.png` |
| `scripts/ocr_dump.py <image>` | Prints what OCR reads, marking text `ocr.po` does not cover yet |
| `scripts/check_vocab.py` | Reports how much of the handlers' Chinese `ocr.po` covers |
| `scripts/check_points.py <dir>` | Finds hardcoded click points that no longer land on text |
| `scripts/replay_fights.py` | Re-runs the card picker over recorded fights and reports where its choices changed |
| `scripts/study_auto.py` | Reports how often the card picker would choose what the game's own Auto played |
| `scripts/render_readme_images.py` | Renders this README's app images from the real widgets, with no game |

### Releases

Releases are built on demand by `.github/workflows/release-en.yml` from a version written as `MAJOR.MINOR.PATCH`
(tag `v1.0.0` and up). It refuses to build unless [CHANGELOG.md](CHANGELOG.md) has exactly one section headed with
that tag, for example `## v1.0.0`, and that section becomes the release notes.

## Credits

* [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english) - the project CZN Auto+ is built on
* [baoxin1100/ok-kes](https://github.com/baoxin1100/ok-kes) - the original project
* [ok-script](https://github.com/ok-oldking/ok-script)
* [OnnxOCR](https://github.com/ok-oldking/OnnxOCR)
* [pyappify](https://github.com/ok-oldking/pyappify) - the installer, launcher and updater
