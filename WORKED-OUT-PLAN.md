# How it's worked out, with a screenshot, for every dashboard panel: the plan

Tom (18 December 2026): the admin page should have screenshots on the far right, each with one dashboard
table picked out, and between the data tables and each screenshot, how you get from the tables to it ("it
shows the calculations exactly how you get from the data tables to the screenshots"). One example was built
first, Land Use Data's **Habitat and Land Usage**, and Tom liked it. This plan does the same for every other
panel.

**When:** after [POWERBI-UPDATE-PLAN.md](POWERBI-UPDATE-PLAN.md) is finished. Its steps 3 and 4 rework the
Sewerage Data page and add the EA Inspections tab, so those panels can only be done once they exist.

---

## What the example has

On screens 1280px and wider, the admin page's diagram has two more columns, in the row of the first table a
panel is worked out from:

- **How it's worked out:** a box with the calculation in a few short lines, and a line from each table it
  uses. Clicking it (`/admin#worked-<id>`) opens the calculation with Lower Little River Dart's real
  numbers, worked out from the tables as they are now by the publish step's own code. It shows the
  waterbody's rows in each table, the steps, a table with each row of the panel worked out, and what the
  page shows.
- **On the dashboard:** the panel's page with the panel framed in yellow and black and the rest faded. It
  can be hidden, and clicking it opens it full size.

Narrower screens have both under their row. The code is in `catalyst/admin/worked.py` (the `VIEWS` list:
each panel's page, how to find it on the page, its formulas and its calculation), with the screenshots in
`catalyst/admin/screenshots/` (taken by `take.mjs`: see its README) and the tests in
`tests/test_worked.py`. The tables a panel is worked out from come from diagram.yaml's `dashboard` list.

## Decided (Tom, 18 December 2026)

- **Screenshots are hidden by default**, with **Show all** and **Hide all** at the top of the column.
- **Lines from the Rules tables** (Rating Bands, Rating Values, Livestock Factors, EA Measures, Ranking
  Points) only show when you point at a box, as they feed many panels and would cross the whole page.
- **Screenshots are retaken by hand** with `take.mjs`. There's no need to keep them up to date with the data.
- **Every screenshot is of Lower Little River Dart** (it has something in every panel), so the numbers can
  be compared across panels. The Catchment Dashboard and Intervention Management are for the whole
  location.

## How each panel is done

One entry in `worked.py`: its page, its panel, how to find it on the page (a CSS selector), its formulas,
and its calculation with real numbers. A test checks the calculation's result against the published page.
Then its screenshot is taken (`ONLY=<id> node backend/catalyst/admin/screenshots/take.mjs`).

- **Panels that only show text as it was typed** (e.g. "Why is the river failing?", the text at the
  bottom) get a short box saying so, with no calculation, so they stay small.
- **Risk Levels is split into one panel per tile**, as each tile is worked out differently, so each
  screenshot picks out one tile.
- **Catchment Insights is left out:** its text comes from a file
  (`publish/content/north-devon/catchment-insights.yaml`), not the database.

## Steps

Each step is built, tested and checked in a browser, then stops for Tom to look. Don't commit: Tom commits.

1. **The page:** screenshots hidden by default, Show all / Hide all, and the Rules tables' lines only on
   pointing. Checked on a long page.
2. **The column down the left of every Waterbody tab:** map colours, postcode search, Catchment Ranking
   (the fullest calculation), EA Ecological Classification, Failing Elements, EA RNAGs and the text at the
   bottom.
3. **River Status:** its three texts, Main pressure, the nine Risk Levels tiles and Interventions.
4. **EA Data:** Environment Agency Scoring: the values, thresholds and statuses, the 2025 groups, and the
   message under the table.
5. **Land Use Data:** River Information, Risk Levels, River Obstacles, Number of Farms, Livestock Pressures
   and Phosphate source (Habitat and Land Usage is done).
6. **Sewerage Data** (as reworked by the Power BI plan) **and the new EA Inspections tab.**
7. **Catchment Dashboard** (its ten panels) **and Intervention Management** (its five focus areas).
8. **The "i" info buttons** (Datasets), shown once.
9. **Finish:** take every screenshot, check each calculation against its screenshot, and update PROGRESS.md
   and the screenshots README.

About 55 panels in all, mostly simple text panels. The big ones are the ranking, the risk tiles, the EA
scoring and the Intervention Summary.

## Progress

- **Example** (Habitat and Land Usage): done 18 December 2026, locally. Tom agreed with it.
- **Steps 1 to 9:** to do, after POWERBI-UPDATE-PLAN.md.
