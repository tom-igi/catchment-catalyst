# Operating the dashboard

Just the essentials. For the details, see [README.md](README.md).

Run every command in a WSL terminal, in the project folder (`catchment-catalyst`).

---

## 1. Run it on your machine (dev)

```bash
docker compose up -d
```

Starts the database, the admin page and the dashboard. They keep running until you stop them.

The first time, and after getting new code, run these as well:

```bash
docker compose up -d --build
docker compose run --rm schema apply
```

The first builds the latest code. The second creates or updates the database tables (it asks
before changing anything).

To stop everything (the data is kept):

```bash
docker compose down
```

---

## 2. Run it on the live server

*To be added once the live server and its web address are set up.*

---

## 3. View the dashboard

- Dev: <http://localhost:8080>
- Live: *to be added*

It shows the data as it was when it was last published (see step 5, "Then publish the dashboard").

---

## 4. View the tables in the database

- **Any table, in Excel:** go to the admin page, <http://localhost:8000/admin> (login
  `admin` / `admin`), click the table and click **Download as Excel**. (Catchment outlines
  and river lines are left out: they're thousands of map coordinates.)
- **Every table:** connect a database client such as DBeaver: host `localhost`, port `5434`,
  database, user and password all `catalyst`.
- **What each table and column means:** the admin page shows every table. Click one to see
  its columns.

---

## 5. Update the tables in the database

Most tables are updated in one of the two ways below; the admin page (step 4) marks each table
**Worked out** or **Typed in** (both from a workbook), or **Downloaded**. Locations are the
exception, and are changed with the commands after that.

### Tables in a workbook (e.g. Livestock, River Status Text)

Two Excel workbooks fill them: **Catchment data** and **EA classification facts**. Each has its
own box at the top of the admin page, with **Download** and **Upload**. Each workbook's About
sheet explains its colours: blue for the files we're sent, as they came; green for the tables
worked out from them; orange for the tables typed in; grey for downloaded data (don't change it).

1. Go to <http://localhost:8000/admin> and log in.
2. Click the workbook's **Download**.
3. In Excel, type into an orange sheet, or paste a new file into its blue sheet (the About
   sheet says how). Save it.
4. Click the workbook's **Upload** and choose the file. Check the preview (it shows what
   changes in each table), and click **Approve**.

Always start from a fresh download: a workbook downloaded before another was approved is
refused. To go back to an earlier version, use **Put it back** under the box's **Earlier
versions**, then open the file in Excel, save it and upload it.

### Tables filled from an outside source (e.g. Catchments, from the Environment Agency)

Each has its own import command, which downloads the data, shows what will change, and asks
before saving. On the admin page, each command's box on the left (**How to update**) shows
the command, with a Copy button, and the website the data comes from. `imports/catchments.json` says which catchments to import (now all of North
Devon's rivers). Import the catchments first, then the rest:

```bash
docker compose run --rm importer catchments imports/catchments.json   # a few minutes
docker compose run --rm importer classifications
docker compose run --rm importer storm-overflows                      # a minute or two
docker compose run --rm importer river-obstacles
docker compose run --rm importer postcodes                            # for the postcode search
```

Run them again whenever the EA updates its data (classifications about once a year, storm
overflow returns each spring). Ordnance Survey updates the postcodes every three months.

To see every import command:

```bash
docker compose run --rm importer --help
```

### Locations

To add a location, with the IDs of its catchments (put in your own name and IDs):

```bash
docker compose exec db psql -U catalyst -c "INSERT INTO locations (name, catchment_ids) VALUES ('North Devon', ARRAY['GB108050008080', 'GB108050008100'])"
```

To change a location's catchments (list all of them, not just the new ones):

```bash
docker compose exec db psql -U catalyst -c "UPDATE locations SET catchment_ids = ARRAY['GB108050008080', 'GB108050008100'] WHERE name = 'North Devon'"
```

Or give North Devon every river imported from its management catchment (`3062`):

```bash
docker compose exec db psql -U catalyst -c "UPDATE locations SET catchment_ids = (SELECT array_agg(id ORDER BY id) FROM catchments WHERE management_catchment_id = 3062 AND waterbody_type = 'River') WHERE name = 'North Devon'"
```

### Then publish the dashboard

**The dashboard doesn't change until it's published.** On the admin page, the **Public
dashboard** box at the top says how many uploads have been approved since the last publish.
Click its **Publish** button to rebuild the dashboard from the database (it takes a few
seconds). You can approve several uploads first, check them, then publish once.

After running an import command, publish too: the box only counts uploads. Or publish
from the command line, which does exactly the same:

```bash
docker compose run --rm publish
```

---

## 6. Add or remove an admin login

```bash
docker compose run --rm admin hash-password <name>
```

Asks for the person's password and prints a line for them. Put it in the `.env` file as
`ADMIN_USERS=<the line>`, separating people with commas. If there's no `.env` file yet, make
one first with `cp .env.example .env`. Then restart the admin page:

```bash
docker compose up -d
```

To remove someone, delete their entry from `ADMIN_USERS` and run `docker compose up -d` again.
Until `ADMIN_USERS` is set, the login is `admin` / `admin`.
