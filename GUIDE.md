# CZN Auto+ guide

> [!CAUTION]
> **CZN Auto+ is paused and outdated. Do not use it.** The game's PC client detects the bot since the update of 23 December 2026, and using it puts your account at risk of a ban. See the notice at the top of the [README](README.md).

The full detail behind the [README](README.md): every mode, every limit and every setting that matters. Skim the headings and open what you need.

Contents:

- [The app](#the-app)
- [Daily](#daily)
- [Chaos Manifestation](#chaos-manifestation)
- [Sortie](#sortie)
- [Story](#story)
- [Cards and equipment](#cards-and-equipment)
- [What the bot changes on your account](#what-the-bot-changes-on-your-account)
- [Stops and notifications](#stops-and-notifications)
- [Settings](#settings)
- [Developer Zone](#developer-zone)

## The app

<img src="docs/images/tasks_page.png" alt="The Tasks page with Chaos selected: the four modes on the left, Chaos's everyday settings on the right and the folded sections below them" width="800" />

Pick a mode on the left. Its settings open on the right, and **Run task** starts it. Only one mode runs at a time.

Once Chaos or Sortie has run, an **Info** tab shows how the run went:

- time elapsed and the last thing the bot did;
- floor, credits, and runs against your stop limit;
- one row per combatant with their equipment;
- the cards removed and gained this run.

The **Settings** page holds the settings shared by every mode:

| Setting | Default | What it does |
| --- | --- | --- |
| **Game Language** | English | The language the game shows. English for the Global client. |
| **OCR Backend** | Auto | How the screen is read. Auto uses ONNX Runtime. OpenVINO is an option on Intel machines. Restart the app after changing it. |
| **Input Variance** | On | Spreads clicks around the middle of each button. Varies how long each press is held. Waits a short reaction delay before acting on a new screen. Breaks are off by default. |
| **Auto Analysis** | Off | Records what the game's own Auto plays, for studying it. |

## Daily

Daily starts on the Lobby and works through the steps below in order. It stops on the Lobby and presses nothing else, apart from the exceptions listed under [When a screen is unknown](#when-a-screen-is-unknown).

1. **Entry popups, attendance and mail.** It closes the Lobby's entry popups, then claims the daily attendance reward (on the Emergency Rescue Protocol check-in popup too, while the game shows it) and all mail.
2. **Activity window and Achievements.** It claims the rewards that read ready in two places:
   - the Activity window: Growth Guide, the daily and weekly schedules, and Achievement Log;
   - the Achievement screen: Claim All in each category.
3. **Nightmare Carnival.** While it runs, Daily opens it from the Lobby's banner and claims every pending attendance day. It never presses Check-In Make-Up or the Exchange.
4. **The Path of a Captain.** In the Event list, it claims each reached tier.
5. **Nightmare Dream Park,** while the event runs.
   - It ranks up, builds and upgrades rides, buys the park skills AI Automation and Another Happy Day, and claims the park's achievements.
   - It pays for all of it with the park's own profit. It presses a price only when it reads as park profit, and stops on a Crystal or money price.
6. **Spend Aether in Simulation** (off by default). See [Simulation step](#simulation-step).
7. **Invest in Goal Combatants** (when you set some). See [Invest step](#invest-step).
8. **Policy Office.** See [Policy Office](#policy-office).
9. **Activity window once more,** when the Simulation step made an entry or the invest step a spend.
   - Daily claims what those earned on the Activity window's tabs, the same way as before.
   - The finish message adds those claims to the Activity counts.
10. **The Blue Pot.** See [The Blue Pot](#the-blue-pot).

### Unlock banners

<details>
<summary>Banner rules</summary>

When the game shows a banner for something your level or the story just unlocked:

- Daily closes it with a tap on its `Tap the screen.` caption, at most 3 times for the same banner. It then stops naming the banner if it still shows.
- While a banner is still fading in, Daily waits with nothing pressed.
- A banner with Proceed with Tutorial or Go Now stops Daily at once with nothing pressed. Starting a tutorial or a story move stays your choice: press it, finish what it opens, then press Start again.

</details>

### When a screen is unknown

<details>
<summary>Which presses are allowed and when it stops</summary>

Daily presses nothing beyond its chores, with these exceptions:

- An unlock banner's caption (above).
- `TOUCH TO START`, when it starts on the game's title screen. This is at most 3 taps a run.
- One press when a chore sits on a screen Daily does not know for 30 seconds.
- The X of Graphic Settings, when that press opens it.

What that one press is:

- The popup's X, when the screen shows a popup with a white X at the right of its title bar, as Dream Park's Recruit Manager does.
- Otherwise one press back.

After it, Daily skips that chore and goes on with the next. It does this at most twice a run, and the finish message names each skip.

Daily stops with nothing more pressed:

- on a dialog;
- while a spend awaits its outcome;
- when the screen stays unknown after that press.
- on the game's Content Download dialog or its Downloading Resources screen, at once. Download in the game, then close and restart the game before you press Start again.

</details>

### Invest step

<details>
<summary>Invest rules and limits</summary>

Set **Goal Combatants** to make Daily invest in them. Empty, the default, skips this step.

Daily works through the list one Combatant at a time, in the list's order, using materials and Units you already hold. For each one it does:

- the Promotion;
- Level Up to the cap;
- the Partner's Promotion and Level Up;
- Potential node 01, plus node 02 for the first Combatant in the list.

It presses a spend only when all of these hold:

- the game's own button reads Promotions, Level Up or Activate;
- the counter shows enough;
- the Units left stay at or above **Units to Keep** (**300,000** by default).

Limits:

- It never merges, replenishes, dismantles or buys. A button offering one of those counts as short.
- Each Combatant and Partner is promoted at most once a run.
- A Combatant later in the list is not levelled in two cases. One is that a Combatant before it is below its level cap. The other is that a Combatant before it has a Promotion ready that only Units to Keep holds back. The Combat Memories, Support Data and Units the first can use stay for it.
- A Combatant whose card is not on the Combatant List's visible row is skipped.

**What each one is still short of** is written to `data/farm_goals.json` and named in the finish message.

- The file is written again each time Daily learns more, so a stop keeps what was read.
- A stop before Daily first writes it leaves the file from the run before.
- A Promotion panel whose button does not read Promotions is left by its back arrow, even when its counter does not read.
- A Potential node panel whose button does not read Activate is left the same way.
- A Potential node 01 that is already active, with a greyed Max Level Reached button, counts as done: Daily goes on to the next node and the next Combatant.
- When the counter does not read, the shortfall is written only once the panel has read the same way for 3 seconds. The finish message says "counter unread" for it.

</details>

The file marks each Goal Combatant:

| Mark | Meaning |
| --- | --- |
| `visited` | Daily got through the whole visit with every panel read whole and every spend taking effect. |
| `partial` | The visit ended early, or the step stopped during it. Or one of these happened: a panel or its counter was left unread; the Stats button at the level cap did not read Promotions; the Partner's upgrade button did not read; a Potential node opened a panel with another name; a spend changed nothing. Such a Combatant may be short of more than its lines show. |
| `unvisited` | Nothing of it was read yet. |

### Simulation step

<details>
<summary>What it farms and how each stage runs</summary>

**Spend Aether in Simulation** is off by default. When on, Daily spends Aether in Combat Training's Simulation stages after Dream Park and before investing.

What it farms:

- It farms the Promotion and Potential materials that `data/farm_goals.json` says the Goal Combatants are short of. The first in the list comes first. For each one, its Promotion comes before its Partner's Promotion and its Potential nodes.
- That file is the one an earlier Daily's invest step wrote. It counts only when it is less than 3 days old.
- When there is no such file, or it marks a Goal Combatant `unvisited` or leaves one out (as after you add one to the list), Daily invests first. It spends the Aether right after, on what the invest step just wrote down.
- With nothing in it to farm, or no such file, Daily farms the Potential Materials stage of the first Goal Combatant's attribute. When Goal Combatants is empty it farms Combatant Level Up Materials.

How each stage is run:

- Each stage is entered at Difficulty 3, or at Difficulty 2 where 3 is locked or was lost in the last 7 days. A loss at Difficulty 2 ends the step.
- One run costs 20 Aether, and Combat Efficiency multiplies it, up to x6. Daily sets it to what the material still needs and the Aether allows.
- A Difficulty 3 stage it has not won in the last 7 days is entered at x1 first.
- In the fight it presses the game's Auto only after Auto has shown off for 5 seconds. It never presses it once Auto has shown on in that fight.
- On the result it presses Confirm, never Retry or Next Difficulty.

</details>

Spending limits:

| Limit | Value |
| --- | --- |
| **Aether to Keep** | 0 by default. Daily spends only Aether above it. |
| Aether per Daily | Never more than it read when the step began. |
| Entries per Daily | At most 12. |
| Step time | Starts no entry once the step has run 9 minutes. Stops if the step runs 15. |

<details>
<summary>When it stops, what it remembers and the finish message</summary>

What it never does:

- It never recharges Aether and never uses Aether Cells, items or Crystals.
- On the Recharge Aether dialog it presses at most the X, nothing at all when the dialog does not read clearly, and then stops.

When it stops:

- After every fight it stops unless Aether fell by no more than that entry's cost and the Aether Cells count stayed the same.
- Aether that rises during a fight by more than it refills by itself ends the step for this run.
- The step is skipped while an open Chaos run locks Simulation.
- Unlike the other chores it is never skipped on a screen Daily does not know. Daily stops there with nothing pressed and says where the game is and how to get back.

What it remembers:

- `data/sim_record.json` keeps each stage's wins, losses and entries for the next Daily.
- A material whose count has not risen after farming it on two days is left alone for 7 days.
- After a fight Daily stopped during, the next Difficulty 3 entry on that stage is a single run at Combat Efficiency x1. Only a loss Daily saw, or two such fights in a row, sends the stage to Difficulty 2 for 7 days.
- Neither file needs editing.

The finish message says:

- how much Aether went into how many entries, on which stage, Difficulty and Combat Efficiency;
- the Aether count before and after;
- why the step ended, and any material left alone.

</details>

### Policy Office

<details>
<summary>How it picks and when it stamps</summary>

While the Lobby shows waiting policies, Daily opens Ark City's Policy Office and approves them with the stamp, up to 3 a run.

How it chooses:

- It scores both options of a document: their Policy Points, plus 10 for each Research Note, which is what Nono's Shop asks for one.
- On a tie, the option that lowers fewer indices wins, then the one that raises them more, then the right one.

When it stamps:

- Only when that rule picks the document's right option.
- Only when both options have read for 2 seconds.
- Only when nothing on the document shows a price or Crystals, other than an option's `Obtain Crystals` reward.
- A stamp that did not take is tried once more.

A document whose rule picks the left option stays pending. The finish message names it, because Daily cannot place that stamp yet. Daily never presses Propose policy.

</details>

### The Blue Pot

<details>
<summary>What it presses and never presses</summary>

Last, Daily presses the Lobby's Chaos, opens Chaos Manifestation and The Blue Pot, and presses its Reward Info. It claims the Exploration Record's ready First Achievement Rewards, then goes back to the Lobby by the back arrows.

- It never presses The Blue Pot's Enter, the Team Formation or anything else that starts a run.
- When the game asks whether to enter a Chaos run still open, Daily presses nothing on that prompt and stops after 10 seconds. Finish or leave the run in Chaos, then press Start again.
- A Lobby without its Chaos caption skips this step.

</details>

## Chaos Manifestation

Start and unlock banners:

- Started on the Lobby, the Chaos hub or the Chaos Manifestation map, it walks to **The Blue Pot** and starts there. Other Chaos maps are not walked to yet.
- On the prompt to resume an open run it presses only Enter.
- It closes an unlock banner with a tap on its `Tap the screen.` caption, at most 3 times for the same banner. It stops naming it if it still shows.
- A banner with Proceed with Tutorial or Go Now stops the run with nothing pressed, so starting a tutorial or a story move stays your choice.
- In a run Story handed over, a banner is never tapped. Only one with a button stops the run.

Play:

- It plays whole runs: routes, Unidentified Areas, card rewards, removals, Epiphanies, shops, Safe Zones and equipment.
- The game's own auto-battle unlocks at Captain Lv 30, and from then the bot turns it on. Until then the bot plays the cards itself, as in Sortie, and stops the run if a fight makes no progress for 3 minutes.
- It claims the Settlement's Additional Loot with the weekly Loot Certification Cards only.

Options:

- **Re-observe:** it re-observes the Chaos start page while it carries a modifier on your blacklist (Anxiety and Plague by default), as far as the season's Chaos currency allows. On by default.
- **Zero System Codex:** it can hunt a Codex for the Chaos, season and save limit you want.
- **Seasons:** it handles Season 3 Persona cards, the Season 4 **Desire Faction** you pick, and Season 5 Memory cards and End of Memory.
- **Stopping:** it stops after a set number of runs, or pauses before a chosen boss so you can take over.
- **First Floor Only** does not leave a run yet. After the first floor the run waits on its menu until the five-minute stop ends it.

## Sortie

- It plays whole Sortie runs and fights every battle itself.
- **Smart Card Play** spends each turn's Action Points on the cards worth the most, from each card's cost, type and effect text. It finishes an enemy a sure attack can kill first.
- Each combatant has their own kit, so the bot knows what their cards combo with.
- It drafts combatants by your priority list, or by role when you have not set one.
- It claims the Chaos Loot at the end with Reason only, never charging Reason with Aether.
- Each run costs Aether. Sortie starts a run only while your Aether covers the cost shown on the formation. It stops with nothing pressed when Aether runs short or it cannot read the numbers.

## Story

- It presses Skip on story scenes and plays story fights.
- It plays a chapter's open Battle Missions left to right on the game's Auto.
- It hands a chapter's Chaos stage to Chaos mode and takes the chapter back once the run ends. That run spends and deletes nothing, whatever your Chaos settings say.
- Started on the Lobby, it presses the Lobby's Story key and taps the Story card on the Story hub, which opens the newest chapter. With a tutorial guide on the Lobby it stops with nothing pressed.
- **Daily Chaos Run Limit** (0 by default, no limit): it hands a Chaos stage to Chaos mode only while fewer Chaos runs than this have finished since the daily reset at 18:00 UTC. Every Chaos run the bot finishes counts, handed over or not. At the limit it stops on the stage with nothing pressed.
- It stops at a lock, at a Battle Missions list with nothing open, at the growth tutorial and when it gets back to the Lobby later in a run.

## Cards and equipment

- **Epiphanies** go on a card your build preset pinned when one is offered, then on a card from your list. Otherwise they go on the strongest card that has none yet. When every card already carries one, only a listed card takes it.
- **Removals** follow your list and keep pinned cards. **Copies** take only cards on your list.
- **Meditation**, at a Safe Zone, re-rolls the Epiphany on a card your build preset pinned. On by default.
- **Shop cards** stay on the shelf with Buy Shop Cards off, so Credits go only to removals and equipment.
- **Monster Card** rewards can be skipped on their own switch.
- **Equipment** goes to the combatant the game marks "Recommended", and a Mythic piece is never passed over.
- **Extracting** spare equipment for Credits is off by default.

## What the bot changes on your account

**Never:**

- It is built never to spend Crystals or money.
- A dialog that would spend account currency, delete or retreat when nobody asked is cancelled and the run stopped.
- It never presses a run's Escape and never taps Skip Tutorial.
- It stops on every Rescue screen without pressing anything, so pulls stay your choice.

**Spends inside a run:**

- In-run Credits on shops, card removals, Meditation and Extract.
- A shop is never rerolled for Credits after its free refreshes unless you set a threshold.
- A shop item is bought only when its price reads and fits the run's Credits.

**May spend outside a run:**

- The season's Chaos currency for Re-observe (on by default).
- Credits or Chaos Orbs for Zero System merges, up to 3 per Codex by default.
- Daily spends Dream Park's own profit.
- For the Goal Combatants you set, Daily spends what a Promotion, Level Up or Potential node costs. That means Units, Manuals, certificates, Combat Memories, Support Data and Growth Stones. It never goes below Units to Keep.
- With Spend Aether in Simulation on, Daily also spends Aether in Simulation, never below Aether to Keep. It never recharges Aether or uses Aether Cells for it.

**Weekly and daily items:**

- Loot Certification Cards for Chaos loot and Reason for Sortie loot. Aether is never used for loot.
- When Chaos runs out of cards, the rest of that run's loot is left.
- When Sortie runs out of Reason with **Claim Chaos Loot** on, it stops with nothing pressed. Turn that setting off to keep running Sortie without claiming loot.

**Deletes only what you set:**

- After a run it can delete stored saves worth a size you set or less. The default, **0**, keeps every save.
- The run that reaches **Stop After This Many Runs** keeps all its saves.
- **Treat Breakdown** is off by default. With it on, a run visits the Epione Center for a Mental Breakdown or a combatant in Deep Trauma. It stops there before any treatment, since the treatment may delete the combatant's save data. Treat them yourself, then press Start again.
- It never presses **Delete Memories**, which deletes the save and costs Units.

**Game prompts:** it ticks "Do not show" on both Story skip dialogs (until your next login) and on Battle Prep (for the day).

**Policies:** Daily approves waiting policies in Ark City's Policy Office by the rule under [Policy Office](#policy-office). This changes the city's indices the way that option says.

**Your settings stay on your PC:** the config sharing the base project offers is switched off.

## Stops and notifications

The app sends a Windows notification:

- when a mode starts, and when a Chaos or Sortie run finishes;
- in Chaos and Sortie, after a minute on one unchanged screen, repeated every few minutes while it lasts;
- when the bot stops a mode with a message of its own, with the reason and what to do.

Examples of stops with a message:

- a dialog that would spend or delete;
- Skip Tutorial;
- an unlock banner with Proceed with Tutorial or Go Now;
- the five-minute stop below;
- a fight whose Fast Forward icon is crossed out for 30 seconds, in Chaos, Sortie, Story or Daily's Simulation: the game has locked it, so close the game and start it again;
- the game's dialog saying you cannot enter as it exceeds the possession limit of Save Data or Memory Fragments, in Chaos, Sortie or Story: free some space in the game, then press Start again;
- Daily's stops;
- Sortie started on the Lobby;
- Chaos started where it cannot walk from.

A few stops send no notification and show only in the log. The base project makes them on screens a mode does not handle: Story back on the Lobby later in a run, and the Ark City screen.

Every mode stops once the screen has not changed for five minutes.

**Leave the mouse alone over the game while it runs.** Each click borrows your cursor and puts it back. Keys move it to an empty strip of the screen. Your own mouse movement can land a click somewhere else.

## Settings

Every setting has an English name and description. The everyday ones sit at the top. The rest fold into sections in the order a run meets them: Map, Battle, Cards, Equipment, Safe Zone, Saves, one per season, and Zero System.

A **Changed** tag marks anything you moved off its default, and a folded section counts its changes.

Card, combatant and equipment lists are picked from the game's own names, so a typo can never quietly stop a setting from working. Hover an option to see what it does in game. A few keyword settings, such as the Unidentified Area options, stay free text.

<img src="docs/images/option_picker.png" alt="The list picker for cards to remove, with one card's effect shown on hover" width="600" />

The settings shared by every mode are under [The app](#the-app). The ones Daily reads:

| Setting | Default | What it does |
| --- | --- | --- |
| **Goal Combatants** | Empty | The Combatants Daily invests in, in order. Empty skips the invest step. |
| **Units to Keep** | 300,000 | Units the invest step never spends below. |
| **Spend Aether in Simulation** | Off | Lets Daily spend Aether in Combat Training's Simulation stages. |
| **Aether to Keep** | 0 | Aether the Simulation step never spends below. |

---

## Developer Zone

### Running from source

You need [Git](https://git-scm.com/) and [Python 3.12](https://www.python.org/downloads/). Open **PowerShell as Administrator**, because without it Windows drops the app's clicks on the game. Then clone the repository. These lines put it in `czn-auto-plus` inside your user folder; change the first line to put it somewhere else:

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

`requirements-dev.txt` adds only developer tooling. To just run the app, `pip install -r requirements.txt` is enough. Next time, open PowerShell as Administrator, `cd` into the checkout, then run `.\.venv\Scripts\Activate.ps1` and `python main.py`.

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process Bypass` in that window first. It lasts only for that window and changes nothing permanent.

To update, run `git pull` in the checkout, then `pip install -r requirements.txt` again. A checkout from source does not update itself.

### Layout

| Path | Holds |
| --- | --- |
| `ok_tasks/` | The original game automation, treated as vendored |
| `src/en/` | Everything this fork changes, applied as runtime patches |
| `src/en/kits/` | One module per combatant's kit |
| `i18n/` | The two translation catalogs |
| `scripts/` | Offline tools, not shipped |

Local files the app writes:

| Path | Holds |
| --- | --- |
| `configs/` | Your settings |
| `logs/` | The app's logs |
| `screenshots/` | The app's screenshots of the game, emptied at each start |
| `data/fights.jsonl` | A record of every fight the bot plays itself, kept to two files of about 8 MB at most |
| `data/farm_goals.json` | What each Goal Combatant is still short of. The Simulation step reads it. |
| `data/sim_record.json` | The Simulation step's wins, losses and entries, and what it farmed |

Two of those files belong to Daily:

- Daily's invest step writes `data/farm_goals.json` only with Goal Combatants set, whole again each time it learns more. An edit lasts only until the next invest step.
- Daily writes `data/sim_record.json` only with Spend Aether in Simulation on, at each entry and each result. Deleting it resets what the step remembers: each stage is tried at Difficulty 3 again, first at x1, and materials it had left alone are farmed again.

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
| `scripts/render_readme_images.py` | Renders the README's and this guide's app images from the real widgets, with no game |

### Releases

Releases are built on demand by `.github/workflows/release-en.yml` from a version written as `MAJOR.MINOR.PATCH`. Tags start at `v1.0.0`.

The build refuses to run unless [CHANGELOG.md](CHANGELOG.md) has exactly one section headed with that tag, for example `## v1.0.0`. That section becomes the release notes.
