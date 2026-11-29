"""Propose `institution`, `country` and `id` for newly scraped jobs.

None of these come from the wiki as separate fields, so they are derived here:

* institution: pulled out of the headline and accepted only if it exactly matches an institution
  already in main_data.csv (or an alias in dicts/institution_aliases.csv) after normalizing.
  Anything else is left blank and flagged, never guessed.
* country: whatever country that institution already has in main_data.csv.
* id: the next unused number; rows with the same year and headline (a job cross-listed in several
  fields) share one id.

Everything is a proposal for you to check, not a ruling.
"""

import csv
import difflib
import re
from collections import Counter

MAX_SPAN = 4  # longest run of headline pieces tried as one institution name


def normalize_name(name: str) -> str:
    """Make 'University of Nebraska-Lincoln' and 'University of Nebraska, Lincoln' compare equal."""
    name = name.lower().replace('&', ' and ').replace('’', "'")
    name = re.sub(r'[^a-z0-9 ]+', ' ', name)
    name = re.sub(r'^(the) ', '', re.sub(r'\s+', ' ', name).strip())
    return name


def load_aliases(path: str) -> dict[str, str]:
    """alias -> canonical institution, from a two-column CSV (alias,institution)."""
    try:
        with open(path, encoding='utf-8-sig', newline='') as infile:
            return {row['alias']: row['institution'] for row in csv.DictReader(infile)}
    except FileNotFoundError:
        return {}


def build_index(main_rows: list[dict[str, str]], aliases: dict[str, str]) -> dict[str, str]:
    """normalized name -> canonical institution name as written in main_data.csv."""
    spellings: dict[str, Counter] = {}
    for row in main_rows:
        if row['institution']:
            spellings.setdefault(normalize_name(row['institution']), Counter())[row['institution']] += 1
    # If main_data spells a name two ways (e.g. 'Cooper Union' / 'The Cooper Union'), use the common one.
    index = {key: counts.most_common(1)[0][0] for key, counts in spellings.items()}
    for alias, canonical in aliases.items():
        index[normalize_name(alias)] = canonical
    return index


def headline_pieces(headline: str) -> list[str]:
    pieces = re.split(r'\s*[:–—]\s*|\s+-\s+|\s*,\s*|\s*[()]\s*', headline)
    return [piece for piece in pieces if piece.strip()]


def guess_institution(headline: str, index: dict[str, str]) -> tuple[str, str]:
    """Return (institution, note). The institution is '' when nothing matched exactly."""
    pieces = headline_pieces(headline)
    best = ''
    for start in range(len(pieces)):
        for end in range(start + 1, min(start + MAX_SPAN, len(pieces)) + 1):
            candidate = normalize_name(' '.join(pieces[start:end]))
            if candidate in index and len(candidate) > len(normalize_name(best)):
                best = index[candidate]
    if best:
        longer = [name for key, name in index.items() if key.startswith(normalize_name(best) + ' ')]
        if longer:  # e.g. 'University of Arkansas' vs 'University of Arkansas, Fayetteville'
            return best, f'check campus: also in data as {sorted(set(longer))[:2]}'
        return best, ''
    close = difflib.get_close_matches(normalize_name(pieces[0]) if pieces else '', list(index), n=1, cutoff=0.85)
    hint = f" (did you mean {index[close[0]]!r}?)" if close else ''
    return '', f'institution not matched{hint}'


def country_by_institution(main_rows: list[dict[str, str]]) -> dict[str, str]:
    """Most common country recorded for each institution."""
    counts: dict[str, Counter] = {}
    for row in main_rows:
        if row['institution'] and row['country']:
            counts.setdefault(row['institution'], Counter())[row['country']] += 1
    return {inst: c.most_common(1)[0][0] for inst, c in counts.items()}


def enrich(jobs: list[dict[str, str]], main_rows: list[dict[str, str]], aliases: dict[str, str]) -> list[dict[str, str]]:
    """Fill institution, country, id (and a `review` note) on copies of the scraped jobs."""
    index = build_index(main_rows, aliases)
    countries = country_by_institution(main_rows)
    next_id = max((int(row['id']) for row in main_rows if row['id'].isdigit()), default=0) + 1
    ids: dict[tuple[str, str], int] = {}
    out = []
    for job in jobs:
        row = dict(job)
        notes = []
        institution, note = guess_institution(job['headline'], index)
        if note:
            notes.append(note)
        row['institution'] = institution
        row['country'] = countries.get(institution, '')
        if institution and not row['country']:
            notes.append('country unknown')
        key = (job['year'], normalize_name(job['headline']))
        if key not in ids:
            ids[key] = next_id
            next_id += 1
        row['id'] = str(ids[key])
        row['review'] = '; '.join(notes)
        out.append(row)
    return out
