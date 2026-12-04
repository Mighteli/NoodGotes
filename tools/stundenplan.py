#!/usr/bin/env python3
"""Holt den Stundenplan der Physiotherapieschule Cham und schreibt ihn als JSON.

Wird von der GitHub-Action .github/workflows/stundenplan.yml regelmäßig ausgeführt.
Die Datei ändert sich nur, wenn sich am Plan selbst etwas ändert.
"""
import datetime
import json
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

URL = 'https://stundenplan.physiotherapieschule-cham.de/'
DAYS = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
BLOCK = {'p', 'div', 'section', 'article', 'header', 'footer', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
         'li', 'ul', 'ol', 'hr', 'table', 'caption', 'center', 'main', 'body', 'br'}
COURSE = re.compile(r'\b(OK|MK|UK)\s*-?\s*(\d{1,3})\b')
WEEK = re.compile(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2,4})\s*(?:bis|-|–|—)\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2,4})')
TIME = re.compile(r'(\d{1,2})[.:](\d{2})\s*(?:Uhr)?\s*(?:bis|-|–|—)\s*(\d{1,2})[.:](\d{2})')


class Doc(HTMLParser):
    """Zerlegt die Seite in Text vor jeder Tabelle und die Tabellen als Zeilen/Zellen."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []          # Text außerhalb von Tabellen (fortlaufend)
        self.tables = []        # [{'before': str, 'rows': [[cell,...]], 'caption': str}]
        self.depth = 0
        self.cur = None
        self.cell = None
        self.row = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1
            return
        if tag == 'table':
            self.depth += 1
            if self.depth == 1:
                self.cur = {'before': ''.join(self.text)[-600:], 'rows': [], 'caption': ''}
                self.tables.append(self.cur)
            return
        if self.depth >= 1:
            if tag == 'tr':
                self.row = []
                self.cur['rows'].append(self.row)
            elif tag in ('td', 'th'):
                if self.row is None:
                    self.row = []
                    self.cur['rows'].append(self.row)
                self.cell = {'t': '', 'cs': _int(a.get('colspan')), 'rs': _int(a.get('rowspan'))}
                self.row.append(self.cell)
            elif tag == 'br' and self.cell is not None:
                self.cell['t'] += '\n'
            elif tag in ('p', 'div', 'li') and self.cell is not None and self.cell['t'].strip():
                self.cell['t'] += '\n'
            elif tag == 'caption':
                self.cell = {'t': '', 'cap': True}
            return
        if tag in BLOCK:
            self.text.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.skip = max(0, self.skip - 1)
            return
        if tag == 'table':
            self.depth = max(0, self.depth - 1)
            if self.depth == 0:
                self.cur = None
                self.text.append('\n')
            return
        if self.depth >= 1:
            if tag in ('td', 'th'):
                self.cell = None
            elif tag == 'caption' and self.cell is not None:
                self.cur['caption'] = self.cell['t']
                self.cell = None
            elif tag == 'tr':
                self.row = None
            return
        if tag in BLOCK:
            self.text.append('\n')

    def handle_data(self, data):
        if self.skip:
            return
        if self.depth >= 1:
            if self.cell is not None:
                self.cell['t'] += data
            return
        self.text.append(data)


def _int(v):
    try:
        return max(1, min(50, int(v)))
    except (TypeError, ValueError):
        return 1


def clean(s):
    lines = [re.sub(r'[ \t ]+', ' ', x).strip() for x in (s or '').split('\n')]
    return '\n'.join(x for x in lines if x)


def grid(rows):
    """Füllt colspan/rowspan auf, damit jede Zeile gleich viele Spalten hat."""
    out, carry = [], {}
    for r in rows:
        line, col = [], 0
        cells = list(r)
        while cells or col in carry:
            if col in carry:
                txt, left = carry[col]
                line.append(txt)
                if left > 1:
                    carry[col] = (txt, left - 1)
                else:
                    del carry[col]
                col += 1
                continue
            c = cells.pop(0)
            txt = clean(c.get('t', ''))
            for _ in range(c.get('cs', 1)):
                line.append(txt)
                if c.get('rs', 1) > 1:
                    carry[col] = (txt, c['rs'] - 1)
                col += 1
        out.append(line)
    return out


def iso(d, m, y):
    y = int(y)
    if y < 100:
        y += 2000
    try:
        return datetime.date(y, int(m), int(d)).isoformat()
    except ValueError:
        return None


def hm(h, m):
    return '%02d:%02d' % (int(h), int(m))


def split_cell(txt):
    lines = [x for x in txt.split('\n') if x.strip()]
    if not lines:
        return None
    return {'s': lines[0], 'l': ' · '.join(lines[1:])}


def parse_table(t, extra=''):
    g = grid(t['rows'])
    if not g:
        return None
    ctx = t['before'] + '\n' + extra + '\n' + t.get('caption', '')
    # Titelzeilen innerhalb der Tabelle (z. B. eine Zeile über alle Spalten)
    head_i = None
    for i, line in enumerate(g[:6]):
        joined = ' '.join(line)
        if sum(1 for d in DAYS[:5] if d.lower() in joined.lower()) >= 3:
            head_i = i
            break
        ctx += '\n' + joined
    if head_i is None:
        return None
    head = g[head_i]
    cols = []
    for ci, h in enumerate(head):
        for di, d in enumerate(DAYS):
            if d.lower() in h.lower() or h.strip().lower() in (d[:2].lower(), d[:2].lower() + '.'):
                dm = re.search(r'(\d{1,2})\.(\d{1,2})\.?(\d{2,4})?', h)
                cols.append((ci, di, dm.groups() if dm else None))
                break
    if len(cols) < 3:
        return None
    course = None
    for m in COURSE.finditer(ctx):
        course = m
    week = None
    for m in WEEK.finditer(ctx):
        week = m
    slots = []
    for line in g[head_i + 1:]:
        if not line:
            continue
        first = line[0] if line else ''
        tm = TIME.search(first.replace('\n', ' '))
        cells = []
        for ci, di, _ in cols:
            v = line[ci] if ci < len(line) else ''
            cells.append(split_cell(v))
        if not tm and not any(cells):
            continue
        slot = {'label': first.replace('\n', ' ').strip(), 'cells': cells}
        if tm:
            slot['t0'] = hm(tm.group(1), tm.group(2))
            slot['t1'] = hm(tm.group(3), tm.group(4))
        slots.append(slot)
    if not slots:
        return None
    res = {
        'course': (course.group(1) + ' ' + course.group(2)) if course else 'Kurs %d' % (len(slots)),
        'id': (course.group(1) + course.group(2)) if course else None,
        'days': [DAYS[di] for _, di, _ in cols],
        'slots': slots,
    }
    if week:
        res['from'] = iso(*week.group(1, 2, 3))
        res['to'] = iso(*week.group(4, 5, 6))
    dates = [c[2] for c in cols]
    if all(dates) and week:
        y = week.group(3)
        res['dates'] = [iso(d[0], d[1], d[2] or y) for d in dates]
    return res


def parse(html):
    p = Doc()
    p.feed(html)
    p.close()
    weeks = {}
    # Die Schule schreibt Kurs und Woche in eine eigene kleine Kopf-Tabelle direkt
    # vor jedem Plan. Text aus solchen Tabellen gilt als Überschrift für den nächsten Plan.
    head = ''
    for t in p.tables:
        r = parse_table(t, head)
        if not r:
            head += '\n' + '\n'.join(' '.join(clean(c.get('t', '')) for c in row) for row in t['rows'])
            continue
        head = ''
        key = (r.get('from') or '', r.get('to') or '')
        w = weeks.setdefault(key, {'from': r.get('from'), 'to': r.get('to'), 'courses': []})
        r.pop('from', None)
        r.pop('to', None)
        if not r['id']:
            r['id'] = 'K%d' % (len(w['courses']) + 1)
        w['courses'].append(r)
    return sorted(weeks.values(), key=lambda w: w['from'] or '')


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'NoodGotes-Stundenplan/1.0 (+https://mighteli.github.io/NoodGotes/)'})
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read()
        cs = r.headers.get_content_charset() or 'utf-8'
    try:
        return raw.decode(cs)
    except (LookupError, UnicodeDecodeError):
        return raw.decode('utf-8', 'replace')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'stundenplan.json'
    src = sys.argv[2] if len(sys.argv) > 2 else None
    html = open(src, encoding='utf-8').read() if src else fetch(URL)
    if os.environ.get('SP_RAW'):
        with open(os.environ['SP_RAW'], 'w', encoding='utf-8') as f:
            f.write(html)
    weeks = parse(html)
    if not weeks:
        print('Keine Stundenplan-Tabellen gefunden – alte Datei bleibt.', file=sys.stderr)
        return 2
    old = None
    try:
        with open(out, encoding='utf-8') as f:
            old = json.load(f)
    except (OSError, ValueError):
        pass
    if old and old.get('weeks') == weeks:
        print('Unverändert.')
        return 0
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    data = {'v': 1, 'src': URL, 'updated': now, 'weeks': weeks}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write('\n')
    n = sum(len(w['courses']) for w in weeks)
    print('Aktualisiert: %d Wochen, %d Pläne.' % (len(weeks), n))
    return 0


if __name__ == '__main__':
    sys.exit(main())
