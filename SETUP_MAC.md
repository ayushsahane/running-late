# Running Late — setup on your Mac (stage 1: data collection)

Do the steps in order. Stop at **step 4** and send the output to Claude before going further.

## 1. Put the project in place

Unzip `running-late.zip` into `~/Documents/Ayush_Projects/` so you have
`~/Documents/Ayush_Projects/running-late`. Open that folder in VS Code
(File → Open Folder), then open a terminal in VS Code (Terminal → New Terminal).

## 2. Create the Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```

The tests should end with `17 passed`.

## 3. Add your keys

```bash
cp .env.example .env
```

Open `.env` in VS Code and paste your keys after the `=` signs (no spaces, no quotes):

```
TFNSW_API_KEY=your-sydney-key
VIC_API_KEY=your-melbourne-key
MOTHERDUCK_TOKEN=your-motherduck-token
```

Leave the `# WAREHOUSE=...` line commented for now. Save.
`.env` is in `.gitignore`, so it never goes to GitHub.

## 4. First live test (no database) → send Claude the output

```bash
python scripts/collect.py --dry-run
```

Each feed prints one line: `OK` or `ERR`, size, trips, how many rows have a known delay,
and the median delay. **Copy the whole output into the chat.** It tells us whether each
city's feed works as expected before anything is stored.

---

## 5. Store data locally and load Adelaide's timetable

```bash
python scripts/collect.py
python scripts/load_static.py --city adelaide
```

## 6. Switch to MotherDuck

In `.env`, remove the `#` in front of `WAREHOUSE=md:running_late`, save, then:

```bash
python scripts/collect.py
python scripts/load_static.py --city adelaide
```

Open app.motherduck.com: you should see a `running_late` database with a `raw` schema.

## 7. Push to GitHub and let it run every 10 minutes

```bash
git init -b main
git add .
git commit -m "Stage 1: live data collector for Adelaide, Sydney and Melbourne"
git remote add origin https://github.com/ayushsahane/running-late.git
git push -u origin main
```

On GitHub: **Settings → Secrets and variables → Actions → New repository secret**, add three
secrets with exactly these names: `MOTHERDUCK_TOKEN`, `TFNSW_API_KEY`, `VIC_API_KEY`.

Then **Actions** tab → **collect** → **Run workflow**. When it's green, it will also run on its
own every 10 minutes. Run **static-timetables** once by hand too (it loads all three cities'
timetables, ~10 minutes).
