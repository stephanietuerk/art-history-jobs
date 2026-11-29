import csv
import re
import unicodedata

import bs4
from modules import utils
from modules.config import Config
from modules.fandom import FandomClient


class WikiaHandler():
    def __init__(self):
        config = Config()
        self.scraping_config = config.get_scraping_config()
        self.parsing_config = config.get_parsing_config()
        self.out_config = config.get_out_config()
        self.client = FandomClient(self.scraping_config['main_wiki'])
        self.make_page_names()

    def make_page_names(self):
        years = self.scraping_config['years']
        page_name = self.scraping_config['sub_page']
        names = [f'{page_name} {year}-{year+1}' for year in years]
        names = [x.replace('Art History 2018-2019','Art History 2018-19') for x in names]
        names = [x.replace('Art History 2019-2020','Art History Jobs 2019-20') for x in names]
        names = [x.replace('Art History 2020-2021','Art History 2020-21') for x in names]
        names = [x.replace('Art History 2021-2022','Art History 2021-22') for x in names]
        names = [x.replace('Art History 2022-2023','Art History 2022-23') for x in names]
        names = [x.replace('Art History 2023-2024','Art History 2023-24') for x in names]
        self.page_names = names

    def create_fields_file(self):
        data = []
        for page_name in self.page_names:
            print(f'Begin processing {page_name}')
            year = self.get_year_from_page_name(page_name)
            html = self.get_html_for_page(page_name)
            sections = utils.get_sections_for_tag(html, 'h2')
            fields_in_page = []
            for section in sections:
                soup = bs4.BeautifulSoup(section, 'html.parser')
                section_title_list = soup.select('h2 .mw-headline')
                if self.is_field_title(section_title_list):
                    field = self.clean_text(section_title_list[0].text)
                    if field not in fields_in_page:
                        fields_in_page.append(field)
                        if len(data) > 0:
                            fields_in_list = []
                            for item in data:
                                fields_in_list.append(item['field'])
                            fields_in_list = set(fields_in_list)
                            if field not in fields_in_list:
                                item = {'field': field, 'years': year}
                                data.append(item)
                            else:
                                for item in data:
                                    if field == item['field']:
                                        item['years'] = item['years'] + ',' + year
                        else:
                            item = {'field': field, 'years': year} 
                            data.append(item)
        self.write_fields_file(data)

    def get_year_from_page_name(self, page_name):
        year_regex = re.compile(r'\d{4,}(?=-)')
        return year_regex.search(page_name).group()

    def get_html_for_page(self, page_name):
        return self.client.get_page_html(page_name)

    def get_sections_for_tag(self, html, tag):
        sections = html.split(f'<{tag}>')
        sections = [f'<{tag}>' + section for section in sections][1:]
        return sections

    def write_fields_file(self, data):
        keys = data[0].keys()
        with open(f"{self.out_config}/{self.out_config['fields_file']}", 'w', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, keys)
            writer.writeheader()
            writer.writerows(data)

    def is_field_title(self, section_title_list):
        return len(section_title_list) > 0 and not self.section_is_excluded(section_title_list[0].text) and not self.scraping_config['tt_key'] in section_title_list[0].text and not self.scraping_config['non_tt_key'] in section_title_list[0].text

    def create_scrape_file(self):
        self.get_fields_dict()
        data = []
        for page in self.page_names:
            print(f'Begin processing {page}')
            page_data = self.get_page_data(page)
            data.extend(page_data)
        keys = data[0].keys()
        print(keys)
        print(data[0])
        self.weight_jobs(data)
        with open(f"{self.out_config['path']}/{self.out_config['new_scrape_file']}", 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, keys)
            writer.writeheader()
            writer.writerows(data)
    
    def get_fields_dict(self):
        with open(self.parsing_config['fields_dictionary'], mode='r') as infile:
            reader = csv.reader(infile)
            self.fields_dict = {rows[0]:rows[1] for rows in reader}
        self.check_fields_dict()

    def check_fields_dict(self):
        """Every dictionary value must be a canonical field (or 'manual' for headings to classify by hand)."""
        with open(self.parsing_config['canonical_fields'], encoding='utf-8') as infile:
            canonical = {row['field'] for row in csv.DictReader(infile)}
        unknown = {v for v in self.fields_dict.values() if v != 'manual'} - canonical
        if unknown:
            raise ValueError(
                f'{self.parsing_config["fields_dictionary"]} maps to fields that are not in '
                f'{self.parsing_config["canonical_fields"]}: {sorted(unknown)}'
            )

    def get_page_data(self, page_name):
        html = self.get_html_for_page(page_name)
        self.current_year = self.get_year_from_page_name(page_name)
        # Newer pages put TT/non-TT, fields and jobs on different heading levels (see layout_tags below)
        # Layouts by year: (tt/non-tt tag, field tag, job tag). None = the original h2/h3 layout.
        year = int(self.current_year)
        self.layout_tags = None
        if year in self.scraping_config.get('years_with_h2h3h4_format', []):
            self.layout_tags = ('h2', 'h3', 'h4')
        elif year in self.scraping_config.get('years_with_h1h2h4_format', []):
            self.layout_tags = ('h1', 'h2', 'h4')
        if self.page_is_segmented_by_tt_status(html):
            data = self.process_page_segmented_by_tt_status(html)
        else:
            data = self.process_unsegmented_page(html)
        return data

    def page_is_segmented_by_tt_status(self, html):
        soup = bs4.BeautifulSoup(html, 'html.parser')
        return soup.find(id='TENURE_TRACK_JOBS') is not None

    def process_page_segmented_by_tt_status(self, html):
        # 2024-25: h2=TT/Non-TT, h3=fields, h4=jobs. 2026: h1=TT/Non-TT, h2=fields, h4=jobs.
        # Old format: h2=both TT/Non-TT headers AND fields, h3=jobs
        if self.layout_tags:
            main_tag, field_tag, job_tag = self.layout_tags
            jobs = []
            for main_section in utils.get_sections_for_tag(html, main_tag):
                section_title_list = utils.get_selection_from_content(main_section, f'{main_tag} .mw-headline')
                if not section_title_list:
                    continue
                section_title = section_title_list[0].text
                if self.scraping_config['tt_key'] in section_title:
                    is_tt = True
                elif self.scraping_config['non_tt_key'] in section_title:
                    is_tt = False
                else:
                    continue  # e.g. "Demographics", "Word on the Street"
                jobs.extend(self.get_jobs_from_fields(main_section, is_tt, field_tag, job_tag))
            return jobs
        else:
            # Original logic for h2 format (h2=TT/Non-TT headers AND fields, h3=jobs)
            sections = utils.get_sections_for_tag(html, 'h2')
            jobs = []
            grouped_sections = self.group_sections_by_tt_status(sections)
            for section in grouped_sections['tt']:
                tt_jobs = self.get_jobs_from_field_section(section, True)
                jobs.extend(tt_jobs)
            for section in grouped_sections['non_tt']:
                non_tt_jobs = self.get_jobs_from_field_section(section, False)
                jobs.extend(non_tt_jobs)
            return jobs

    def process_unsegmented_page(self, html):
        sections = utils.get_sections_for_tag(html, 'h2')
        jobs = []
        for section in sections:
            section_title_list = utils.get_selection_from_content(section, 'h2 .mw-headline')
            if len(section_title_list) > 0 and not self.section_is_excluded(section_title_list[0].text):
                data = self.get_jobs_from_field_section(section)
                jobs.extend(data)
        return jobs

    def group_sections_by_tt_status(self, sections):
        tt_sections = []
        non_tt_sections = []
        section_type = None
        for section in sections:
            section_title_list = utils.get_selection_from_content(section, 'h2 .mw-headline')
            if len(section_title_list) > 0 and not self.section_is_excluded(section_title_list[0].text):
                section_title = section_title_list[0].text
                if self.scraping_config['tt_key'] in section_title or self.scraping_config['non_tt_key'] in section_title:
                    if self.scraping_config['tt_key'] in section_title:
                        section_type = 'tt'
                    if self.scraping_config['non_tt_key'] in section_title:
                        section_type = 'non_tt'
                else:
                    if section_type == 'tt':
                        tt_sections.append(section)
                    if section_type == 'non_tt':
                        non_tt_sections.append(section)
        return {'tt': tt_sections, 'non_tt': non_tt_sections}

    def section_is_excluded(self, section_title):
        excluded_sections = self.scraping_config['excluded_sections']
        for excluded_section in excluded_sections:
            if excluded_section in section_title:
                return True
        return False

    def get_jobs_from_field_section(self, html, isTt=None, field_tag='h2', job_tag='h3'):
        """A field section starts with a <field_tag> header and contains <job_tag> job listings."""
        field_header = utils.get_selection_from_content(html, f'{field_tag} .mw-headline')
        original_field = self.clean_text(field_header[0].text)
        jobs = []
        for job_html in utils.get_sections_for_tag(html, job_tag):
            job = self._make_job(job_html, job_tag, original_field, isTt)
            if job is not None:
                jobs.append(job)
        return jobs

    def get_jobs_from_fields(self, html, is_tt, field_tag, job_tag):
        """Within a TT/non-TT section, <field_tag> headings are fields and <job_tag> headings are jobs.

        Wiki editors sometimes post a job at the field level by mistake. If a field-level
        title is not a known field, treat it as a job belonging to the most recent real field.
        """
        jobs = []
        last_field = None
        for field_section in utils.get_sections_for_tag(html, field_tag):
            title_list = utils.get_selection_from_content(field_section, f'{field_tag} .mw-headline')
            if not title_list or self.section_is_excluded(title_list[0].text):
                continue
            title = self.clean_text(title_list[0].text)
            if title in self.fields_dict:
                last_field = title
                jobs.extend(self.get_jobs_from_field_section(field_section, is_tt, field_tag, job_tag))
            elif last_field is not None:
                print(f'WARNING: {field_tag} {title!r} is not a known field; treating it as a job under {last_field!r}')
                job = self._make_job(field_section, field_tag, last_field, is_tt)
                if job is not None:
                    jobs.append(job)
            else:
                raise KeyError(f'Unknown field {title!r}; add it to {self.parsing_config["fields_dictionary"]}')
        return jobs

    def _make_job(self, job_html, job_tag, original_field, is_tt):
        """Build one job record from a chunk of HTML that starts with a <job_tag> headline."""
        title_list = utils.get_selection_from_content(job_html, f'{job_tag} .mw-headline')
        if not title_list:
            return None
        headline = self.clean_text(title_list[0].get_text())
        if 'see also' in headline.lower():
            return None
        body = bs4.BeautifulSoup(job_html, 'html.parser').get_text()
        if self.scraping_config['end_marker'] in body:
            body = body.split(self.scraping_config['end_marker'])[0]
        body = self.clean_text(body)
        job_type_keys = self.get_job_type_keys(headline, body)
        if len(job_type_keys) == 0:
            print('No job type keys found', headline)
        if original_field == 'Fellowships':
            is_tt = False
        return {
            'year': self.current_year,
            'field': self.normalize_field(original_field),
            'original_field': self.clean_text(original_field),
            'keys': ', '.join(job_type_keys),
            'is_tt': self.get_tenure_status(job_type_keys, is_tt),
            'rank': self.get_rank(job_type_keys),
            'headline': headline,
            'text': self.clean_body(body),
        }

    def normalize_field(self, field):
        return self.fields_dict[field]

    def clean_text(self, text):
        for string in self.parsing_config['strip']:
            if string == '\xa0':
                print(text, string)
            text = text.replace(string, ' ')
            text = unicodedata.normalize('NFKD', text)
        return text

    def clean_body(self, body):
        weird_stuff_regex = r'[][[:cntrl:]]'
        return re.sub(weird_stuff_regex, '', body)

    def get_location_from_headline(self, headline):
        location_regex = re.compile(r'\([^\n)]*[A-Z]{2}\)')
        return location_regex.search(headline).group().replace('(', '').replace(')', '') if location_regex.search(headline) else None
    
    def get_job_type_keys(self, headline, body):
        title_keys = self.get_matching_keys(headline, self.parsing_config['HEADLINE'])
        text_keys = self.get_matching_keys(body, self.parsing_config['BODY'])
        return title_keys + text_keys
    
    def get_tenure_status(self, keys, isTt):
        if isTt == False:
            return False
        elif len(keys) == 0:
            return 'manual'
        elif 'tt' in keys or isTt == True:
            if 'non_tt' in keys or 'vap' in keys or 'lecturer' in keys or 'postdoc' in keys or 'contract' in keys or isTt == False:
                return 'manual'
            else:
                return True
        elif ('tt' not in keys) and ('assistant_prof' in keys or 'associate_prof' in keys or 'full_prof' in keys):
            if ('vap' not in keys and 'lecturer' not in keys and 'postdoc' not in keys and 'contract' not in keys):
                return True
            else: 
                return 'manual'
        elif len(keys) == 1 and 'open_rank' in keys:
            return 'manual'
        else: 
            return False

    def get_rank(self, keys):
        keys = list(set(keys))
        if 'tt' in keys:
            keys.remove('tt')
        if 'non_tt' in keys:
            keys.remove('non_tt')
        return ', '.join(keys)

    def get_matching_keys(self, text, job_type_dict):
        types = []
        for key, value in job_type_dict.items():
            if self.any_in_list_in_text(value, text):
                types.append(key)
        return types

    def any_in_list_in_text(self, words, text):
        """True if any of `words` appears in `text`.

        Short words like 'tt' and 'vap' must stand alone: a plain substring test matched the
        'tt' in 'Massachusetts' and 'Pittsburgh'. Longer words and phrases still match anywhere
        (so 'lecturer' also matches 'lecturers').
        """
        text = text.lower()
        for word in words:
            if len(word) <= 3:
                if re.search(rf'(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])', text):
                    return True
            elif word in text:
                return True
        return False

    def weight_jobs(self, jobs):
        for job in jobs:
            matches = []
            matches.append(job)
            for job_to_compare in jobs:
                if job_to_compare['year'] == job['year'] and job_to_compare['headline'] == job['headline'] and job_to_compare['text'] == job['text'] and job_to_compare['original_field'] is not job['original_field']:
                    matches.append(job_to_compare)
            job['count'] = 1 / len(matches)
        
    
