"""Puts today's festival banner first on the app home page (F-248).

Run every night by .github/workflows/festival-banners.yml. It only ever adds or
removes banners whose picture is in this folder; the normal banners and the rest
of the page are never touched. If anything is wrong it stops and changes nothing.

Try it for any day, without changing a file:
    python3 festival_banners/update_banners.py --date 2027-01-10 --dry-run
"""
import argparse
import copy
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parent
IST = timezone(timedelta(hours=5, minutes=30))
IMAGES = ('https://raw.githubusercontent.com/ILOVETNE/TNE-APP-4.8.0/'
          'refs/heads/main/festival_banners/')
DAY = re.compile(r'^(\d{4}-)?(\d{2})-(\d{2})$')


def check_day(text, name):
    match = DAY.match(str(text))
    if not match:
        raise ValueError(f'{name}: "{text}" is not a date like 2027-01-06 or 01-06')
    # 2028 is a leap year, so 02-29 is allowed for a yearly festival.
    date(int((match[1] or '2028-')[:4]), int(match[2]), int(match[3]))
    return str(text)


def is_on(banner, today):
    start, end = banner['from'], banner['until']
    yearly = len(start) == 5
    now = today.strftime('%m-%d') if yearly else today.isoformat()
    if yearly and start > end:  # runs over New Year, such as 12-28 to 01-03
        return now >= start or now <= end
    return start <= now <= end


def read_calendar(path, images_folder):
    """Checks every entry, also those not due, so a mistake shows at once."""
    calendar = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(calendar.get('enabled'), bool):
        raise ValueError('"enabled" must be true or false')
    for banner in calendar['banners']:
        name = banner['name']
        if not isinstance(banner.get('approved'), bool):
            raise ValueError(f'{name}: "approved" must be true or false')
        start, end = check_day(banner['from'], name), check_day(banner['until'], name)
        if len(start) != len(end):
            raise ValueError(f'{name}: give the year in both dates or in neither')
        if len(start) == 10 and start > end:
            raise ValueError(f'{name}: ends before it starts')
        image = banner['image']
        if '/' in image or not (images_folder / image).is_file():
            raise ValueError(f'{name}: picture "{image}" is not in festival_banners')
        if not banner.get('sites'):
            raise ValueError(f'{name}: no site given')
        for site, link in banner['sites'].items():
            if not re.fullmatch(r'\d+', str(link.get('category', ''))):
                raise ValueError(f'{name}: give a category number for {site}')
    return calendar


def banner_item(banner, site):
    return {
        'type': 'image',
        'image': IMAGES + banner['image'],
        'category': str(banner['sites'][site]['category']),
        'products': [],
        'productLength': 3,
        'showSubcategory': False,
        'bannerWithProduct': False,
        'defaultShowProduct': False,
    }


def update_page(page, calendar, site, today):
    """Returns the page with today's festival banners first."""
    page = copy.deepcopy(page)
    slider = next((b for b in page['HorizonLayout']
                   if b.get('layout') == 'bannerImage'), None)
    if slider is None:
        raise ValueError(f'{site}: no banner slider on the home page')
    normal = [i for i in slider['items']
              if not str(i.get('image', '')).startswith(IMAGES)]
    due = [b for b in calendar['banners']
           if calendar['enabled'] and b['approved'] and site in b['sites']
           and is_on(b, today)]
    slider['items'] = [banner_item(b, site) for b in due] + normal
    if not slider['items']:
        raise ValueError(f'{site}: the slider would be empty')
    return page, [b['name'] for b in due]


def main(argv=None, root=ROOT, folder=FOLDER):
    parser = argparse.ArgumentParser()
    parser.add_argument('--date', help='pretend it is this day, 2027-01-10')
    parser.add_argument('--dry-run', action='store_true', help='change no file')
    args = parser.parse_args(argv)
    today = (date.fromisoformat(args.date) if args.date
             else datetime.now(IST).date())

    calendar = read_calendar(folder / 'festival_banners.json', folder)
    sites = {s for b in calendar['banners'] for s in b['sites']}
    sites |= {p.parent.name for p in root.glob('tne_*/config_en.json')}
    results = []
    for site in sorted(sites):
        path = root / site / 'config_en.json'
        old = json.loads(path.read_text(encoding='utf-8'))
        new, names = update_page(old, calendar, site, today)
        results.append((path, old, new))
        print(f'{today} {site}: {", ".join(names) or "normal banners"}'
              f'{"" if new != old else " (no change)"}')
    if args.dry_run:
        return
    # Written only after every site passed.
    for path, old, new in results:
        if new != old:
            path.write_text(json.dumps(new, ensure_ascii=False, indent=0,
                                       separators=(',', ':')) + '\n',
                            encoding='utf-8')
    # GitHub stops nightly jobs in a public repository after 60 quiet days.
    # One small change a month keeps this one running.
    month = folder / 'last_checked_month.txt'
    text = today.strftime('%Y-%m\n')
    if not month.exists() or month.read_text() != text:
        month.write_text(text)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        sys.exit(f'Nothing was changed. {type(error).__name__}: {error}')
