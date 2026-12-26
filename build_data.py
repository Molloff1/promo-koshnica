"""Parse every brochure PDF in ./brochures and write docs/data/offers.json for the website.
Store is detected from the PDF fonts/text, so file names don't matter."""
import glob, json, datetime, re, sys, os
import pdfplumber
sys.path.insert(0, os.path.dirname(__file__))
import kaufland_parser, lidl_parser

def detect(path):
    with pdfplumber.open(path) as pdf:
        pg = pdf.pages[0]
        fonts = ' '.join({c['fontname'] for c in pg.chars[:400]})
        text = (pg.extract_text() or '').lower()
    if 'Kaufland' in fonts or 'kaufland' in text: return 'Kaufland'
    if 'Lidl' in fonts or 'lidl' in text: return 'Lidl'
    if 'fantastico' in text or 'фантастико' in text: return 'Fantastico'
    return None

def fix_year(d, today):
    # brochures without a year: a January date seen in December belongs to next year, and vice versa
    if not d: return d
    y, m = int(d[:4]), int(d[5:7])
    if today.month == 12 and m == 1: y = today.year + 1
    elif today.month == 1 and m == 12: y = today.year - 1
    else: y = today.year
    return f"{y}{d[4:]}"

today = datetime.date.today()
offers, log = [], []
for path in sorted(glob.glob('brochures/*.pdf')):
    store = detect(path)
    if store == 'Kaufland':
        rows = kaufland_parser.parse(path)
        m = re.search(r'(\d{2})-(\d{2})-(\d{4})-(\d{2})-(\d{2})-(\d{4})', os.path.basename(path))
        vf, vt = (f"{m[3]}-{m[2]}-{m[1]}", f"{m[6]}-{m[5]}-{m[4]}") if m else (None, None)
        for r in rows:
            pf, pt = r.pop('page_from', None), r.pop('page_to', None)
            r['valid_from'] = fix_year(f"{today.year}-{pf}", today) if pf else vf
            r['valid_to'] = fix_year(f"{today.year}-{pt}", today) if pt else vt
    elif store == 'Lidl':
        rows = lidl_parser.parse(path, str(today.year))
        for r in rows:
            r['valid_from'], r['valid_to'] = fix_year(r['valid_from'], today), fix_year(r['valid_to'], today)
    else:
        log.append(f"SKIPPED (unknown store / no parser yet): {path}"); continue
    seen = set()
    for r in rows:
        k = (r['store'], r['name'], r['price_eur'])
        if k not in seen: seen.add(k); offers.append(r)
    log.append(f"{store}: {len(rows)} offers from {os.path.basename(path)}")

os.makedirs('docs/data', exist_ok=True)
json.dump({'updated': datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), 'offers': offers},
          open('docs/data/offers.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('\n'.join(log)); print('TOTAL', len(offers))
