"""Lidl Bulgaria weekly brochure PDF -> structured promo offers (same schema as kaufland_parser).
Usage: python lidl_parser.py brochure.pdf out_prefix [year]"""
import re, sys, json, csv, pdfplumber
from kaufland_parser import lines_of, blocks_of, box_dist, unit_price

PRICE = re.compile(r'^(\d{1,4}\.\d{2})€(\*{0,3})$')
OLD   = re.compile(r'^\d{1,4}\.\d{2}$')
DAYS  = r'(?:понеделник|вторник|сряда|четвъртък|петък|събота|неделя)'
JUNK  = re.compile(r'^(Цена за|В асортимента|Гаранция|от \d|Този артикул|Да се консумира|Редовна цена|До \d)', re.I)

CAT_RULES = [
 ('Нехранителни', r'№\s?\d{6}'),
 ('Плодове и зеленчуци', r'домат|ябълк|печурк|салата айсберг|портокал|мандарин|грейпфрут|лимон|броколи|манго|авокадо|личи|гъби|картоф|нар\b|райска'),
 ('Месо', r'свинск|телешк|говежд|пилешк|кайма|джолан|стек|бонфиле|сланина|суджук|контрафиле|наденич|топчета'),
 ('Колбаси', r'шпек|\bсалам\b|луканк|старец|прошуто|хамон|бекон|брезаола|пастърма|пръчиц|желиран'),
 ('Хлебни изделия', r'хляб|багета|баница|кроасан|донат|\bзакуска|кори\b|пица'),
 ('Сирена и млечни', r'сирен|кашкавал|мляко|масло\b|извара|ементал|гауда|чедър|горгонзола|крем за мазане|ньофшател'),
 ('Напитки', r'бира|вино|просеко|шампанско|уиски|водка|\bром\b|бренди|\bузо\b|ликьор|\bвода\b|напитка|\bсок\b|нектар|\bкола\b'),
 ('Кафе и сладкиши', r'кафе|торта|сладк|бонбон|баклава|чийзкейк|тирамису|бисквит|курабии|кремшнит|десерт|крем брюле|нутела|какаов'),
 ('Дрогерия и дом', r'шампоан|паста за зъби|сапун|гел|дезодорант|део спрей|препарат|пране|омекотител|тоалетна|кърпи|салфетки|хартия|перли|бръснене|вода за уста|балсам'),
 ('Цветя', r'роз[иа]|букет|хризантем|коледниче|коледна звезда|растение|дръвче'),
]
def category(name):
    n = name.lower()
    for c, rx in CAT_RULES:
        if re.search(rx, n): return c
    return 'Основни храни'

def parse_qty(name):
    t = name.replace(',', '.')
    m = re.search(r'Цена за (?:1 )?(kg|бр|l)\b', t)
    if m: return 1.0, {'kg':'кг','бр':'бр','l':'л'}[m[1]]
    m = re.search(r'(\d+)\s*[xх]\s*(\d+(?:\.\d+)?)\s*(kg|g|l|ml)\b', t)
    if m: return int(m[1])*float(m[2]), {'kg':'кг','g':'г','l':'л','ml':'мл'}[m[3]]
    m = re.search(r'(\d+(?:\.\d+)?)\s*(kg|g|l|ml)\s*/\s*(?:опаковка|onakoвka|бр)', t)
    if m: return float(m[1]), {'kg':'кг','g':'г','l':'л','ml':'мл'}[m[2]]
    m = re.search(r'(\d+)\s*бр\.?\s*/\s*(?:опаковка|onakoвka)', t)
    if m: return float(m[1]), 'бр'
    m = re.search(r'(\d+(?:\.\d+)?)\s*(kg|g|l|ml)\b', t)
    if m: return float(m[1]), {'kg':'кг','g':'г','l':'л','ml':'мл'}[m[2]]
    if re.search(r'Цена за (комплект|бр|букет|опаковка|onakoвka)', t): return 1.0, 'бр'
    return None, None

def ddmm(s, yr): d, m = s.split('.')[:2]; return f"{yr}-{m}-{d}"

def parse(path, year):
    out = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            page = page.dedupe_chars()
            W = page.extract_words(extra_attrs=['size', 'fontname'], x_tolerance=1.5)
            ptxt = ' '.join(w['text'] for w in W)
            hdr = re.search(r'От\s+' + DAYS + r'\s+(\d\d\.\d\d)\.\s+до\s+(\d\d\.\d\d)\.', ptxt)
            prices = [w for w in W if 'Price' in w['fontname'] and PRICE.match(w['text'])]
            prices = [p for p in prices if float(PRICE.match(p['text'])[1]) >= 0.05]   # skip Lidl-points 0.01 offers
            olds  = [w for w in W if 'Book' in w['fontname'] and 7.5 <= w['size'] <= 11 and OLD.match(w['text'])]
            labs  = [w for w in W if re.match(r'^-?\d{1,2}[%﹪]$|^Акция$|^\d\+\d$', w['text']) and w['size'] >= 12]
            dates = [w for w in W if w['text'] == 'от' and 'Bold' in w['fontname'] and w['size'] >= 9]
            textw = [w for w in W if 'Cond' in w['fontname'] and 7.5 <= w['size'] <= 11]
            blocks = [b for b in blocks_of(lines_of(textw))
                      if b['lines'][0]['size'] >= 9.5 and not JUNK.search(b['lines'][0]['text'])]
            tags = []
            for p in prices:
                parts = [p] + [o for o in olds + labs if -10 < o['x0'] - p['x0'] < 110 and -14 < p['top'] - o['top'] < 40]
                tags.append(dict(x0=min(q['x0'] for q in parts), x1=max(q['x1'] for q in parts),
                                 top=min(q['top'] for q in parts), bottom=p['bottom'], parts=parts))
            def score(t, b):
                d = box_dist(t, b)
                if b['x0'] >= t['x1'] - 2: d += 8
                return d
            pairs = sorted((score(tags[i], b), i, j) for i in range(len(prices)) for j, b in enumerate(blocks))
            used_p, used_b = set(), set()
            for d, i, j in pairs:
                if i in used_p or j in used_b or d > 150: continue
                used_p.add(i); used_b.add(j)
                p, t, b = prices[i], tags[i], blocks[j]
                m = PRICE.match(p['text']); price = float(m[1])
                full = re.sub(r'\s+', ' ', ' '.join(l['text'] for l in b['lines'])).strip()
                # display name = bold lines (brand + product) + first descriptor line
                name = re.split(r' (?:В асортимента|Цена за|До \d|Редовна цена)', full)[0].strip()
                old = [o for o in t['parts'] if o in olds]
                oldp = float(old[0]['text']) if old else None
                if oldp is not None and oldp <= price: oldp = None
                lab = [o['text'].replace('﹪', '%') for o in t['parts'] if o in labs]
                near = ' '.join(w['text'] for w in W if box_dist(w, {'x0': t['x0']-15, 'x1': t['x1']+60, 'top': t['top']-30, 'bottom': t['bottom']}) == 0)
                plus = 'Plus' in near or (oldp is not None and 'по-евтино' in near and not any(l.startswith('-') for l in lab))
                disc = next((l for l in lab if l.startswith('-')), None) or (('-' + lab[0]) if lab and lab[0][0].isdigit() and '%' in lab[0] else None) \
                       or (f"-{round((1-price/oldp)*100)}%" if oldp else None)
                vf, vt = (ddmm(hdr[1], year), ddmm(hdr[2], year)) if hdr else (None, None)
                dl = [w for w in dates if abs(w['x0'] - p['x0']) < 25 and 0 < w['top'] - p['top'] < 50]
                if dl:
                    seg = re.search(r'от (\d\d\.\d\d)\. до (\d\d\.\d\d)\.', ' '.join(x['text'] for x in W if abs(x['top'] - dl[0]['top']) < 2 and x['x0'] >= dl[0]['x0'] - 1)[:40])
                    if seg: vf, vt = ddmm(seg[1], year), ddmm(seg[2], year)
                qty, unit = parse_qty(full)
                up, upl = unit_price(price, qty, unit)
                out.append(dict(store='Lidl', page=pno, category=category(full), name=name, price_eur=price,
                                old_price_eur=oldp, discount=disc, card_only=plus,
                                while_stocks_last=bool(m[2]), qty=qty, unit=unit, unit_price=up,
                                unit_price_label=upl, valid_from=vf, valid_to=vt))
    return out

if __name__ == '__main__':
    src, prefix = sys.argv[1], sys.argv[2]
    year = sys.argv[3] if len(sys.argv) > 3 else '2026'
    rows, seen = [], set()
    for r in parse(src, year):                      # brochure repeats some offers on several pages
        k = (r['name'], r['price_eur'])
        if k not in seen: seen.add(k); rows.append(r)
    json.dump(rows, open(prefix + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open(prefix + '.csv', 'w', newline='', encoding='utf-8-sig') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    print(len(rows), 'offers')
