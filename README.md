# HTB Academy → Obsidian

A desktop tool that exports your **Hack The Box Academy** modules into a clean,
ready-to-use **[Obsidian](https://obsidian.md/)** vault — with a GUI, so you don't
need the command line unless you want it.

It fetches a module through HTB Academy's API, converts each section to tidy
Markdown, fixes code fences and image links (optionally downloading images for
offline use), and writes everything into a proper Obsidian vault structure
(folders per module, a configured `.obsidian/` workspace, `#9FEF00` accent 💚).

> This is a Python + GUI reimagining of the original Go CLI
> [**Tut-k0/htb-academy-to-md**](https://github.com/Tut-k0/htb-academy-to-md).
> Credit for the original idea and the HTB Academy 2.0 API work goes there — I
> rebuilt it in Python and added a graphical interface, multi-module export and
> local image downloading.

## Features

- 🖥️ **GUI** (customtkinter) with a CLI fallback — paste your session cookie, paste module URLs, export
- 📦 **Multi-module export** in one run
- 🧹 **Markdown cleanup** — fixes code fences, adds missing titles, sanitizes filenames
- 🖼️ **Image handling** — rewrites CDN URLs, or downloads images locally for an offline vault
- 🗂️ **Obsidian-native output** — generates the vault folder + `.obsidian/` config so it opens cleanly

## Install

```bash
pip install -r requirements.txt
```

Requires Python 3.9+. Dependencies: `requests`, `customtkinter`.

## Usage

**GUI** (easiest):

```bash
python app.py
```

…or just double-click `launch.bat` on Windows.

**CLI:**

```bash
python app.py -m <module_url> -c "<session_cookies>" [-o <output_dir>] [--local-images]
```

| Flag | Meaning |
|---|---|
| `-m, --module` | Module URL (repeat `-m` for several modules) |
| `-c, --cookies` | Your HTB Academy session cookies |
| `-o, --output` | Output directory (default: `~/HTB-Vault`) |
| `--vault-name` | Vault folder name (default: `HTB Academy`) |
| `--local-images` | Download images locally instead of linking the CDN |

### Getting your session cookies

You need to be logged in to HTB Academy, with the module **unlocked**. Copy your
session cookies from your browser's dev tools (Application → Cookies) and paste
them into the cookie field. They're only used to authenticate your own requests
and are never stored.

## Project layout

```
app.py            # entry point: GUI + CLI
fetcher.py        # HTB Academy API client (auth + section fetch)
processor.py      # markdown cleanup, code-fence & image fixing, local image download
vault_builder.py  # builds the Obsidian vault folder + .obsidian config
```

## ⚠️ Disclaimer

For **personal use only**. This tool just exports modules **you have legitimately
unlocked** on your own account, for your own offline notes. Do **not** share,
upload or redistribute the exported HTB Academy content — it belongs to Hack The
Box. Use responsibly and in line with HTB's terms.
