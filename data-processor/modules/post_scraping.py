import csv
from os.path import exists

import pandas as pd
from modules.config import Config
from modules.enrich_new_jobs import enrich, load_aliases


class PostScrapingHandler(): 
    def __init__(self):
        config = Config()
        self.scraping_config = config.get_scraping_config()
        self.parsing_config = config.get_parsing_config()
        self.out_config = config.get_out_config()
        self.main_config = config.get_main_config()
        self.processed_config = config.get_processed_config()
        self.main_file = f"{self.main_config['path']}/{self.main_config['main_file']}"
        self.newly_retrieved_file = f"{self.out_config['path']}/{self.out_config['newly_retrieved_file']}"
        self.processed_file = f"{self.processed_config['path']}/{self.processed_config['processed_file']}"
        self.scraped_file = f"{self.out_config['path']}/{self.out_config['new_scrape_file']}"
    
    def process_scraped(self):
        scraped_jobs = self.get_scraped_jobs()
        diff_with_processed_jobs = exists(self.processed_file) and not exists(self.newly_retrieved_file)
        if (diff_with_processed_jobs):
            print('diffing with processed jobs file')
            processed_jobs = self.get_processed_jobs()
        else:
            print('diffing with main jobs file')
            processed_jobs = self.get_main_jobs()
            print('writing scraped jobs to processed jobs file')
            self.write_processed_jobs(scraped_jobs)
        self.diff_jobs(scraped_jobs, processed_jobs, diff_with_processed_jobs)

    def diff_jobs(self, scraped_jobs, jobs_to_diff, diff_with_processed_jobs=False):
        newly_scraped_jobs = []
        for job in scraped_jobs:
            match = False
            for existing_job in jobs_to_diff:
                if job['year'] == existing_job['year'] and job['headline'] == existing_job['headline'] and job['original_field'] == existing_job['original_field'] and job['text']:
                    match = True
            if not match:
                newly_scraped_jobs.append(job)
        if len(newly_scraped_jobs) > 0:
            self.write_new_jobs(newly_scraped_jobs)
        if not newly_scraped_jobs:
            print('No new jobs found')
        elif diff_with_processed_jobs:
            print('appending newly scraped jobs to processed jobs file')
            self.append_to_processed_jobs(newly_scraped_jobs)
        
    def get_scraped_jobs(self):
        with open(self.scraped_file, mode='r', encoding='utf-8-sig') as infile:
            return list(csv.DictReader(infile))

    def get_file_to_diff(self):
        processed_jobs = self.get_processed_jobs()
        if (processed_jobs):
            print('diffing with processed jobs file')
            return processed_jobs
        else:
            print('diffing with main jobs file')
            return self.get_main_jobs()

    def get_processed_jobs(self):
        with open(f"{self.processed_file}", mode='r', encoding='utf-8-sig') as infile:
            return list(csv.DictReader(infile))

    
    def get_main_jobs(self):
        with open(self.main_file, mode='r', encoding='utf-8-sig') as infile:
            return list(csv.DictReader(infile))

    def write_new_jobs(self, data):
        """Write new jobs in main_data.csv's column order, with proposed institution, country and id
        (see enrich_new_jobs.py) and a trailing `review` column to drop when you merge."""
        main_jobs = self.get_main_jobs()
        aliases = load_aliases(self.parsing_config['institution_aliases'])
        columns = list(main_jobs[0].keys()) + ['review']
        rows = [{col: job.get(col, '') for col in columns} for job in enrich(data, main_jobs, aliases)]
        for row in rows:
            # main_data.csv writes TRUE/FALSE; the scraper's Python bools come out as True/False.
            # 'manual' (undecided) is left as is so it stands out.
            if row['is_tt'] in ('True', 'False'):
                row['is_tt'] = row['is_tt'].upper()
        self.write_file(self.newly_retrieved_file, rows)

    def write_processed_jobs(self, data):
        path = self.processed_file
        self.write_file(path, data)

    def append_to_processed_jobs(self, data):
        path = self.processed_file
        self.append_to_file(path, data)

    def write_file(self, path, data):
        keys = data[0].keys() 
        with open(f"{path}", 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, keys)
            writer.writeheader()
            writer.writerows(data)

    def append_to_file(self, path, data):
        keys = data[0].keys() 
        with open(f"{path}", 'a', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, keys)
            writer.writerows(data)

    def aggregate_main_jobs(self):
        aggregation_variables = ['year', 'field', 'is_tt', 'rank'] 
        headers = ['year', 'field', 'is_tt', 'rank', 'count']
        aggregated = []
        main_jobs = self.get_main_jobs()
        main = pd.DataFrame(main_jobs)
        main['count'] = main['count'].astype(float)
        year_options = self.scraping_config['year_fields']
        field_options = list(main['field'].unique())
        is_tt_options = list(main['is_tt'].unique())
        rank_options = list(main['rank'].unique())
        data_by_years = main.groupby(['year'])
        print(data_by_years.head(20))
        for year, frame in data_by_years:
            count = frame['count'].sum().round(0)
            row = [year, 'all', 'all', 'all', count]
            aggregated.append(row)
            data_by_fields = frame.groupby(['field'])
            for field, frame in data_by_fields:
                count = frame['count'].sum().round(0)
                row = [year, field, 'all', 'all', count]
                aggregated.append(row)
                data_by_is_tt = frame.groupby(['is_tt'])
                for is_tt, frame in data_by_is_tt:
                    count = frame['count'].sum().round(0)
                    row = [year, field, is_tt, 'all', count]
                    aggregated.append(row)
                    data_by_ranks = frame.groupby(['rank'])
                    for rank, frame in data_by_ranks:
                        count = frame['count'].sum().round(0)
                        row = [year, field, is_tt, rank, count]
                        aggregated.append(row)
        print(pd.DataFrame(aggregated, columns=headers).head(20))
