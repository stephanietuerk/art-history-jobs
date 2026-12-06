This is a simple data processor designed to grab and parse data from Academic Jobs Wiki pages on Wikia.

## Workflows

### To update `main_data.csv`:

`data/main/main_data.csv` is the working and long-term archive of processed and manually-validated jobs. **It should never be (over)written programmatically.**

requirement: [uv](https://docs.astral.sh/uv/) (`brew install uv`); it installs Python and dependencies automatically

1. ensure that you are in the `data-processor` directory
2. if you are scraping jobs from a new year of data, add that year in the appropriate location in `config.yml`. You may also need to edit the `make_page_names` method in `wikia_handler.py` if the wikia url does not have two four digit years in it.
   - Check which heading layout the new page uses and list the year under `years_with_h2h3h4_format` (TT/non-TT = h2, fields = h3, jobs = h4) or `years_with_h1h2h4_format` (h1, h2, h4). Years in neither list use the original layout (h2 fields, h3 jobs). If the scrape returns no rows for the new year, the layout is the likely cause; add a layout in `get_page_data` if it is a new one.
3. Scrape data from Wiki with `uv run python main.py`
   - This will create or update `data/out/jobs_all_years.csv` with the results of the scrape.
4. Get newly added jobs with `uv run python process_scrape.py`
   - This will diff `data/out/jobs_all_years.csv` with an existing, processed file of jobs.
   - Jobs not in the existing processed file will be written to `data/out/newly_retrieved_jobs.csv`, using `main_data.csv`'s column order. `institution`, `country` and `id` are proposed by `modules/enrich_new_jobs.py` (institution only when the headline exactly matches a name already in `main_data.csv` or in `dicts/institution_aliases.csv`; otherwise blank, with a note in the trailing `review` column, which you drop when merging). Add an alias there for abbreviations like `NYU`. `emergent_field` and `field_tags` are blank.
   - At the end of the script, `jobs_all_years.csv` will be duplicated as `data/processed/processed_scraped_jobs.csv`.
   - If there are no new jobs, no file will be written and a message will appear that no new jobs were found.
   - When `newly_retrieved_jobs.csv` does not exist, this will serve as a log of unedited/uncorrected jobs which have validated entries in `main_data.csv`.
5. Manually inspect `newly_retrieved_jobs` and validate / correct `field`, `rank`, and `is_tt` fields.
6. Manually add corrected new jobs to `main_data.csv`
7. Delete `newly_retrieved_jobs`.
   - Deleting will allow the script to compare the new scrape (`jobs_all_years.csv`) to unedited jobs (`processed_scraped_jobs.csv`) next time the `process_scrape.py` script is run.
   - Otherwise `process_scrape.py` will diff against `main_data.csv` and jobs that have been manually edited will show up in `newly_retrieved_jobs.csv`. (This isn't the end of the world, they will just have to be manually ignored.)

### To aggregate `main_data.csv` (by year/field/tenure/rank, and by institution):

requirement: [uv](https://docs.astral.sh/uv/) (`brew install uv`); it installs Python and dependencies automatically

1. ensure that you are in the `data-processor` directory
2. `uv run python aggregate_results.py`
   - Warnings point to rows to check in `main_data.csv`, such as rows of one job that disagree on rank or `is_tt`
3. Commit `main_data.csv` together with the regenerated `aggregated_data.csv` and `main_data_by_school.json`. The "Check aggregates" GitHub Action fails a PR whose aggregates don't match `main_data.csv`.

### To copy the aggregated data to the site (`home` repo):

1. ensure that you are in the `data-processor` directory
2. `./sync_to_home.sh` (or `./sync_to_home.sh path/to/home` if `home` isn't next to this repo)
   - Copies `aggregated_data.csv`, and `main_data_by_school.json` as `jobsByCountry.json`, into `home/src/assets/artHistoryJobs/` and formats the JSON with the site's Prettier
3. Commit and open a PR in `home`

### To get a list of fields in the scrape with years in which they appear:

requirement: [uv](https://docs.astral.sh/uv/) (`brew install uv`); it installs Python and dependencies automatically

1. ensure that you are in the `data-processor` directory
2. `uv run python fields.py`

### To aggregate `main_data.csv` by institution:

This now runs as part of `aggregate_results.py` (above), which writes both `aggregated_data.csv` and `main_data_by_school.json`. The old Deno script `aggregate_by_school.ts` is no longer needed.
