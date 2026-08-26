# Polaris Steam Sync

Scans your installed Steam library and adds the games as shortcuts in
[Polaris](https://github.com/papi-ux/polaris) (a Sunshine-family game
streaming host), so you can launch them straight from Moonlight.

![Polaris Steam Sync](assets/screenshot.png)

## What it does

- Lists every installed game across all your Steam library folders
  (parses `libraryfolders.vdf` + `appmanifest_*.acf`).
- Shows local cover art where Steam has already cached it.
- Adds selected games to Polaris via `POST /api/apps` using
  `source: steam` + `steam-appid` - Polaris resolves the launch command
  and downloads box art itself, no manual cover upload needed.
- Re-syncing a game updates its existing Polaris entry (matched by
  `uuid`) instead of creating a duplicate.
- Choose per-sync whether games launch through Steam Big Picture or
  directly (`steam-launch-mode`).

## Install

Needs Python 3.11+ and Polaris running on the same machine.

```bash
git clone https://github.com/FabianZettl/polaris-steam-sync.git
cd polaris-steam-sync
pip install -r requirements.txt   # or: pacman -S python-pyqt6 python-requests python-vdf
python main.py
```

Or grab the prebuilt binary from the [Releases](../../releases) page -
no Python setup required.

## Using it

1. Start Polaris.
2. Launch the app. The API key is auto-filled from
   `~/.config/polaris/polaris_state.json` if Polaris has already run once.
3. Click **Verbindung testen** to confirm it can reach Polaris.
4. Click **Steam-Bibliothek scannen**.
5. Pick the games you want, choose a start mode (`big-picture` or
   `direct`), and click **Ausgewählte zu Polaris hinzufügen**.

## How it works

```
  Steam library                 Sync tool                     Polaris
  ---------------           -------------------            --------------
  libraryfolders.vdf \
  appmanifest_*.acf   >  scan -> list games        --->   POST /api/apps
  appcache/librarycache /  local cover (optional)          (source: steam,
                                                             steam-appid: N;
                                                             dedup by uuid)
```

## Layout

```
main.py               Entry point
gui.py                 PyQt6 GUI
steam_scanner.py        Steam library scanner
polaris_client.py       Polaris REST API client
```

## Credits

Architecture inspired by [SunSync](https://github.com/OscarTienda/SunSync)
(the equivalent tool for Sunshine) - reimplemented from scratch here
against Polaris's own API, which differs from vanilla Sunshine in a few
ways (native `source: steam` / `steam-appid` handling with automatic
artwork and launch-command resolution, and `uuid`-based dedup instead of
positional `index`).

## License

[MIT](LICENSE)
