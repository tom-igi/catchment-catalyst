# Screenshots of the dashboard panels

The screenshots on the right of the admin page, in the "On the dashboard" column. Each is a page of the
published dashboard with one panel picked out (a yellow and black frame, the rest faded), beside how that
panel is worked out from the tables (`catalyst/admin/worked.py`).

- **The panels** are the `VIEWS` list in `worked.py`: each one's page, its address and its CSS selector, and
  how it's worked out. The tables it's worked out from are the ones diagram.yaml's `dashboard` list gives it.
- **The screenshots** (`<id>.webp`) and `screenshots.json` (when they were taken, of which waterbody, and
  each one's size) are made by `take.mjs`. Don't edit them by hand. The admin page only shows what
  `screenshots.json` lists.
- **The waterbody** is Lower Little River Dart (`WATERBODY` in `worked.py`), as it has something in every
  panel. The calculation beside each screenshot uses its numbers too.

## Taking them again

Take them again when a panel is added to `worked.py`, or its page changes how it looks.

1. Publish the dashboards and start the admin page: `docker compose up -d`, then
   `docker compose run --rm publish`.
2. From the project's folder:

   ```bash
   node backend/catalyst/admin/screenshots/take.mjs
   ```

   (`ONLY=land-use-habitat node …` takes just that one and keeps the rest.)

It needs Node.js 22 or later and a Chromium browser. By default it uses the newest Playwright
`chrome-headless-shell` in `~/.cache/ms-playwright/` (`npx -y playwright@latest install
chromium-headless-shell`); set `CHROME` to use another (e.g. `CHROME=/usr/bin/chromium`). It logs in to
the admin page as `admin` / `admin` (or `ADMIN_NAME` and `ADMIN_PASSWORD`) to read the panels.

On Ubuntu under WSL, the headless shell needs three libraries it doesn't come with, and the
dashboard's font (Segoe UI) is only on Windows. Without installing anything:

```bash
mkdir -p ~/shot-libs && cd ~/shot-libs
apt-get download libnspr4 libnss3 libasound2t64
for f in *.deb; do dpkg-deb -x "$f" root; done
mkdir -p fonts && cp /mnt/c/Windows/Fonts/segoeui*.ttf /mnt/c/Windows/Fonts/arial*.ttf fonts/
cat > fonts.conf <<EOF
<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig><include ignore_missing="yes">/etc/fonts/fonts.conf</include><dir>$HOME/shot-libs/fonts</dir>
<selectfont><rejectfont><glob>*/calibri*</glob></rejectfont></selectfont></fontconfig>
EOF
cd -
LD_LIBRARY_PATH=~/shot-libs/root/usr/lib/x86_64-linux-gnu FONTCONFIG_FILE=~/shot-libs/fonts.conf \
  node backend/catalyst/admin/screenshots/take.mjs
```

It prints each screenshot as it's saved, and stops if a panel isn't on its page any more (so the
dashboard changed: update its selector in `worked.py`).
