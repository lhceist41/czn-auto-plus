<h1 align="center">&#128721; PAUSED AND OUTDATED: DO NOT USE &#128721;</h1>

> [!CAUTION]
> **Do not run CZN Auto+ with the PC client of Chaos Zero Nightmare.** Since the game update of 23 December 2026, the game detects the bot, shows an `uncheater@` notice and closes. Using it puts your account at risk of a ban.
>
> - **Paused:** development stopped on 23 December 2026. There are no updates, fixes or releases until further notice.
> - **Outdated:** everything below and in the [guide](GUIDE.md) describes the app as it was before that update. Please do not follow the install or setup steps.
> - **Already have it?** Keep it closed while the game is running.

<div align="center">
  <h1 align="center">
    <img src="docs/images/banner.png" width="830" alt="CZN Auto+"/>
  </h1>

  <p>
    Automation for the Global (English) PC client of Chaos Zero Nightmare. It does your daily chores and plays Chaos
    Manifestation, Sortie and Story for you by reading the screen and pressing buttons, built on
    <a href="https://github.com/ok-oldking/ok-script">ok-script</a>.
  </p>

  <p><i>It only simulates mouse and keyboard input. It never reads game memory or touches game files.</i></p>

  <img src="docs/images/clip.webp" width="830" alt="CZN Auto+ playing a Chaos Manifestation run and a Daily policy approval on its own"/>
</div>

<div align="center">

[![Latest release](https://img.shields.io/github/v/release/lhceist41/czn-auto-plus)](https://github.com/lhceist41/czn-auto-plus/releases/latest)
![Platform](https://img.shields.io/badge/platform-Windows-blue)
[![Changelog](https://img.shields.io/badge/changelog-CHANGELOG.md-informational)](CHANGELOG.md)
[![Issues](https://img.shields.io/github/issues/lhceist41/czn-auto-plus)](https://github.com/lhceist41/czn-auto-plus/issues)

[Install](#download-and-install) | [Modes](#modes-at-a-glance) | [Guide](GUIDE.md) | [Troubleshooting](#troubleshooting) | [Report a bug](#reporting-a-bug)

</div>

CZN Auto+ does your daily chores and plays Chaos Manifestation, Sortie and Story for you. It reads the screen and presses buttons, like a player would. It stops instead of spending Crystals or money, and most stops send a Windows notification that says why.

> [!IMPORTANT]
> There is no release yet, so there is no installer to download. Until the first release, run CZN Auto+ from source: see [Running from source](GUIDE.md#running-from-source).

**Get started:** [download the latest release](https://github.com/lhceist41/czn-auto-plus/releases/latest), then follow [Download and install](#download-and-install) and [First start](#first-start). Details for every mode are in the [guide](GUIDE.md).

> [!NOTE]
> CZN Auto+ by lhceist41 is built on [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english), which
> started as a fork of ok-kes by [baoxin1100](https://github.com/baoxin1100). It is built and tested for the
> **Global PC client** only. It has drifted far enough from ok-kes that the Chinese clients will likely run into
> trouble. They are not supported.

## Disclaimer

> [!WARNING]
> A free tool for personal use. Use it at your own risk: this project is not responsible for anything that happens to your account. Third-party tools that automate a game can break its terms of service and may lead to penalties or a suspended account.

## Requirements

- Windows, and the Global PC client of Chaos Zero Nightmare, started through STOVE.
- The game at 16:9, at least 1280x720 (1920x1080 works well).
- Administrator rights: the game runs elevated, so without them Windows silently drops every click the app sends.

## Download and install

There is no release yet, so there is no installer to download. Until the first release, [run CZN Auto+ from source](GUIDE.md#running-from-source).

1. Open the [latest release](https://github.com/lhceist41/czn-auto-plus/releases/latest) and download one installer from its **Assets**:
   - `czn-auto-plus-win32-en-setup-<version>.exe`, the full installer (the large file), with Python and the app packed in. Take this one if unsure.
   - `czn-auto-plus-win32-online-setup-<version>.exe`, a small setup that downloads Python and the app on its first start.

   Leave the **Source code** archives alone: they hold no installer.
2. **Optional check:** the release page lists a SHA-256 for each file. In PowerShell, run `Get-FileHash` on the file you downloaded, for example `Get-FileHash $HOME\Downloads\czn-auto-plus-win32-en-setup-v1.0.0.exe`. Compare its Hash with the one on the page (upper or lower case does not matter).
3. **SmartScreen:** the installer is not code-signed, so Windows may show "Windows protected your PC". Press **More info**, then **Run anyway**. Your browser may warn about the download for the same reason.
4. **Administrator rights:** Windows asks for them when the app starts (and may ask during the install). Press **Yes**. The game runs elevated, so the app has to as well.
5. **Windows Defender:** the app may offer to add its folder to Defender's exclusions. This avoids false alarms on the app's files. It is your choice. If you skip it and Defender later blocks the app, add the exclusion then.

The installer adds a `czn-auto-plus` shortcut to the desktop and the Start menu. The app's window is titled **CZN Auto+**.

- **Install location:** by default a `czn-auto-plus` folder on your first drive other than C: when you have one, otherwise under Program Files or your user's local app data.
- **Uninstall:** use **Settings > Apps** in Windows and pick `czn-auto-plus`. The uninstaller offers to delete the app's data.
- **Keep your settings:** on a PC with only a C: drive the app's folder is that data, so ticking it also deletes your settings. Copy the `configs` folder somewhere else first if you want to keep them.

Prefer to run it from source? See [Running from source](GUIDE.md#running-from-source).

## First start

Starting the shortcut opens the launcher window first. With the full installer the app starts right away. The online setup first downloads Python and the app, which takes a while. Then the **CZN Auto+** window opens.

- **Start with Windows:** on the app's **Settings** page, the **App Launcher** section's **Auto Start CZN Auto+** starts the launcher when you sign in to Windows. Off by default.
- **Your settings** live in the `configs` folder. To open the folder that holds it, press the game connection button at the left of the bar under the window's title, then **Open folder**, **Install Folder**.

> [!IMPORTANT]
> Set **Show Keybinds** to ON in the game and keep **Game Language** on English before your first run. The five steps are below.

Before your first run:

1. **Game window and rights:** keep the game at 16:9, at least 1280x720, and let the app run as administrator (press **Yes** when Windows asks).
2. **Show Keybinds:** in the game's Settings, Keybinds tab, set **Show Keybinds** to ON. The fights the bot plays itself (Sortie, Story fights, and Chaos fights before Captain Lv 30) play cards by these keys.
3. **Game Language:** keep it on **English** on the app's Settings page. If it does not match the game, the run stops and says what to change.
4. **Story Auto and Fast Forward:** nothing to set. The bot presses Skip on story scenes and turns the dialogue bar's Auto and Fast Forward on by itself.
5. **Start screen:** open the screen the mode starts from, pick the mode on the **Tasks** page and press **Run task**. Open the game yourself first: the app does not start it, and waits up to 2 minutes for its window.

## Modes at a glance

| Mode | What it does | Start it on | It stops when |
| --- | --- | --- | --- |
| [Daily](GUIDE.md#daily) | Claims attendance, mail, Activity rewards, achievements, the Nightmare Carnival, The Path of a Captain and The Blue Pot's rewards. Runs Nightmare Dream Park, approves waiting policies, and invests in the Combatants you name from materials and Units you already hold. | The Lobby, or the game's title screen | It is back on the Lobby, or a dialog, banner or unknown screen needs you. |
| [Chaos](GUIDE.md#chaos-manifestation) | Walks from the Lobby to The Blue Pot and plays whole runs: routes, events, cards, shops, equipment and fights. | The Lobby, the Chaos hub, the Chaos Manifestation map, or the prompt to resume a run still open | It reaches your run limit or the boss you chose, or something needs you. |
| [Sortie](GUIDE.md#sortie) | Plays whole Sortie runs and picks every card in its fights itself. | Sortie's own screens in the game | Aether cannot pay a run, or Reason runs out with Claim Chaos Loot on. |
| [Story](GUIDE.md#story) | Skips story scenes, plays story fights and a chapter's open Battle Missions, and hands a chapter's Chaos stage to Chaos mode and back. | Inside Story on a chapter, or the Lobby | It meets a lock, an empty Battle Missions list, the growth tutorial, a Lobby later in a run, or the Daily Chaos Run Limit. |

<img src="docs/images/tasks_page.png" alt="The Tasks page with Chaos selected: the four modes on the left, Chaos's everyday settings on the right and the folded sections below them" width="800" />

Pick a mode on the left. Its settings open on the right. Only one mode runs at a time.

Every mode also stops once the screen has not changed for five minutes. Most stops send a Windows notification with the reason and what to do. [The few that do not](GUIDE.md#stops-and-notifications) are logged.

Two stops want a restart of the game before you press Start again: Daily on the game's Content Download or Downloading Resources screen, and any mode on a fight whose Fast Forward icon is crossed out. After an in-game download, or while one of the game's tutorials is unfinished, the game can ignore fight input until it restarts. Finish any tutorial the game shows by its own steps first.

**Leave the mouse alone over the game while it runs.** Each click borrows your cursor, so your own mouse movement can land a click somewhere else.

## What it never does

- It never spends Crystals or money. A dialog that would is cancelled and the run stops.
- It deletes stored saves only up to a size you set. The default keeps every save.
- It never pulls on a Rescue screen, taps Skip Tutorial or presses a run's Escape.
- It never merges, replenishes, dismantles or buys in Daily's invest step.
- It never reads game memory or touches game files. It only simulates mouse and keyboard input.

What it spends and changes, in full: [what the bot changes on your account](GUIDE.md#what-the-bot-changes-on-your-account).

## Updates

By default the app updates itself from this repository's releases when it starts.

- **Update by hand:** on the **Settings** page, set the **App Launcher** section's **Auto Update** to **Manual Update**. The app then only tells you when a new version is out.
- **Pick a version:** on the **About** page, press **Check for updates**, pick a version from the list and press **Update**, or **Downgrade** for an older one.
- **Your version** shows on the About page, for example `v1.0.0`.
- **Only this repository:** every version updates from this repository alone. An update never moves you to steve's version, and steve's version never updates into this one.

> [!NOTE]
> To stay on an older version, set Auto Update to Manual Update first, or the next start moves you to the newest again.

Every release and its files: [releases page](https://github.com/lhceist41/czn-auto-plus/releases). What changed, newest first: [CHANGELOG.md](CHANGELOG.md).

## Coming from steve's ok-czn-english

CZN Auto+ is a separate app with its own folder, shortcut and uninstall entry, so you can install it next to steve's version.

1. Install CZN Auto+ as above.
2. **Settings (optional):** with both apps closed, copy the `configs` folder from steve's version's folder into CZN Auto+'s folder. In each app, use the game connection button, **Open folder**, **Install Folder**. Check them once on the Settings page afterwards.
3. Uninstall steve's version from **Settings > Apps** in Windows, where it is listed as `ok-czn`.

**Never run both at once:** both drive the same game window.

## Troubleshooting

1. **Clicks do nothing:** the app needs administrator rights. Close it, start it again from its shortcut and press **Yes** when Windows asks. Running from source, start it from a PowerShell opened as Administrator.
2. **Antivirus:** add the app's folder to your exceptions, Windows Defender included.
3. **Wrong reads:** keep **Game Language** on English, turn off graphics card filters and sharpening, keep the game's default brightness, and close overlays that draw over the game.
4. **Resolution:** run the game at 16:9, at least 1280x720.
5. **Still stuck:** update (About page, **Check for updates**) and try again, then [report a bug](#reporting-a-bug).

## Reporting a bug

Open a [bug report](https://github.com/lhceist41/czn-auto-plus/issues/new/choose) and fill in the form:

- your version, from the About page;
- the mode, and the screen you started it on;
- what was on screen when it went wrong, and what the bot did or did not do;
- the log zip: press the game connection button at the left of the bar under the window's title, then **Export Logs**. The app saves `CZN Auto+-log.zip` to your Downloads folder and shows it. Attach that file.

Export the logs before you restart the app: it empties its screenshots folder at each start. The zip holds the app's logs and its screenshots of the game, so look through it first if you mind sharing those.

## Credits

* [steve1316/ok-czn-english](https://github.com/steve1316/ok-czn-english) - the project CZN Auto+ is built on
* ok-kes by [baoxin1100](https://github.com/baoxin1100) - the original project
* [ok-script](https://github.com/ok-oldking/ok-script)
* [ok-script-app](https://github.com/ok-oldking/ok-script-app) - the app template ok-kes started from
* [OnnxOCR](https://github.com/ok-oldking/OnnxOCR)
* [pyappify](https://github.com/ok-oldking/pyappify) - the installer, launcher and updater

More: the [guide](GUIDE.md) for every mode and setting, and its [Developer Zone](GUIDE.md#developer-zone) for running from source, layout, translations and releases.
