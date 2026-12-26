"""Kaufland Bulgaria brochure PDF -> structured promo offers (JSON/CSV).
Usage: python kaufland_parser.py brochure.pdf out_prefix
Works on the text layer of the official Kaufland PDF (no OCR needed)."""
import re, sys, json, csv, pdfplumber

PRICE = re.compile(r'^\d{1,3}\.\d{2}\*{0,2}$')
DISC  = re.compile(r'^-\d{1,2}%$')
JUNK  = re.compile(r'(ТОП|ЦЕНА|КЛАС|ВИТРИНА|ПЕКАРНА|НОВО|XXL|XTRA|ПОНЕДЕЛНИК|КУПОН|АКТИВИРАЙ|S\d+-BG|kaufland|Цена\s+\d|НА ПОКУПКА|ДО НА|ОТ СВЕЖАТА|ОТ НАШАТА)', re.I)

CATS = {'TS':'Топ оферти','RS':'Топ оферти','OG':'Плодове и зеленчуци','EXOTIC':'Плодове и зеленчуци',
  'BLUMEN':'Цветя','TOGO':'Готови храни','XMAS':'Празнична трапеза','BACKSHOP':'Хлебни изделия',
  'FLEISCH':'Месо','WURST':'Колбаси','KAESE':'Сирена','FISH':'Риба и деликатеси','MOPRO':'Млечни и замразени',
  'NMP':'Основни храни','COFFEE':'Кафе и сладкиши','BEER':'Бира и снакс','ALKOHOL':'Спиртни напитки',
  'GEP':'Вино и сокове','AKTION':'Дрогерия и дом','DRP':'Дрогерия и дом','WEEKEND':'Уикенд оферти',
  'ONLINE':'Други','COUPONS':'Купони'}

def fam(w): return w['fontname'].split('+')[-1]

def lines_of(words):
    rows = []
    for w in sorted(words, key=lambda w: w['top']):
        for r in rows:
            if abs(r[0]['top'] - w['top']) < 2.5: r.append(w); break
        else: rows.append([w])
    lines = []
    for r in rows:
        r.sort(key=lambda w: w['x0'])
        cur = None
        for w in r:
            if cur and -2 < w['x0'] - cur['x1'] < 8:
                gap = w['x0'] - cur['x1']
                last = cur['text'].split(' ')[-1]
                glue = gap < 3.5 and len(w['text']) == 1 and w['text'].isalpha() and last[-1:].isalpha() and cur.get('lw')
                cur['text'] += ('' if glue else ' ') + w['text']
                cur['x1'] = w['x1']; cur['size'] = max(cur['size'], w['size'])
                cur['lw'] = len(w['text']) == 1
            else:
                cur = dict(text=w['text'], x0=w['x0'], x1=w['x1'], top=w['top'], bottom=w['bottom'],
                           size=w['size'], lw=len(w['text']) == 1)
                lines.append(cur)
    return lines

def blocks_of(lines):
    lines = sorted(lines, key=lambda l: (l['top'], l['x0']))
    blocks = []
    for l in lines:
        for b in blocks:
            if 0 <= l['top']-b['bottom'] < 5 and abs(l['x0']-b['x0']) < 12:
                b['lines'].append(l); b['bottom'] = l['bottom']; b['x1'] = max(b['x1'], l['x1']); break
        else:
            blocks.append(dict(lines=[l], x0=l['x0'], x1=l['x1'], top=l['top'], bottom=l['bottom']))
    return [b for b in blocks if max(x['size'] for x in b['lines']) >= 7.0 and len(b['lines']) >= 2]

def box_dist(a, b):
    dx = max(0, max(a['x0'], b['x0']) - min(a['x1'], b['x1']))
    dy = max(0, max(a['top'], b['top']) - min(a['bottom'], b['bottom']))
    return (dx*dx + dy*dy) ** .5

def parse_unit(name):
    t = name.replace(',', '.')
    m = re.search(r'(\d+)\s*\+\s*(\d+)\s*[xх]\s*(\d+(?:\.\d+)?)\s*(кг|г|л|мл)(?![а-яa-z])', t)
    if m: return (int(m[1])+int(m[2]))*float(m[3]), m[4]
    m = re.search(r'(\d+)\s*[xх]\s*(\d+(?:\.\d+)?)\s*(кг|г|л|мл)(?![а-яa-z])', t)
    if m: return int(m[1])*float(m[2]), m[3]
    m = re.search(r'(\d+(?:\.\d+)?)(?:\s*-\s*\d+(?:\.\d+)?)?\s*(кг|г|л|мл|бр)(?![а-я])', t)
    if m: return float(m[1]), m[2]
    if re.search(r'(^|\s)кг$', t.strip()): return 1.0, 'кг'
    if re.search(r'(^|\s)бр\.?$', t.strip()): return 1.0, 'бр'
    return None, None

def unit_price(price, qty, unit):
    if not qty: return None, None
    if unit == 'г':  return round(price/qty*1000, 2), '€/кг'
    if unit == 'кг': return round(price/qty, 2), '€/кг'
    if unit == 'мл': return round(price/qty*1000, 2), '€/л'
    if unit == 'л':  return round(price/qty, 2), '€/л'
    if unit == 'бр': return round(price/qty, 2), '€/бр'
    return None, None

def parse(path):
    out = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            page = page.dedupe_chars()
            ptxt = page.extract_text() or ''
            code = re.search(r'S\d+-BG-KW\d+-LFT-([A-Za-z]+)', ptxt)
            category = CATS.get(code[1].upper(), 'Други') if code else 'Други'
            hdr = re.search(r'ОТ\s+(?:ПОНЕДЕЛНИК|ВТОРНИК|СРЯДА|ЧЕТВЪРТЪК|ПЕТЪК|СЪБОТА|НЕДЕЛЯ)\s+(\d\d)\.(\d\d)\.(?:\s*ДО\s+\w+\s+(\d\d)\.(\d\d)\.)?', ptxt)
            W = page.extract_words(extra_attrs=['size', 'fontname'], x_tolerance=1.5, keep_blank_chars=False)
            prices = [w for w in W if fam(w)=='Kaufland-Heavy' and w['size']>=14 and PRICE.match(w['text'])]
            olds   = [w for w in W if fam(w)!='Kaufland-Heavy' and 7.5<=w['size']<=12.5 and PRICE.match(w['text'])]
            discs  = [w for w in W if DISC.match(w['text'])]
            textw  = [w for w in W if fam(w)!='Kaufland-Heavy' and 6.5<=w['size']<=11.5
                      and not PRICE.match(w['text']) and not DISC.match(w['text'])]
            blocks = [b for b in blocks_of(lines_of(textw))
                      if not JUNK.search(b['lines'][0]['text']) and len(' '.join(l['text'] for l in b['lines'])) > 3]
            tags = []
            for p in prices:
                cx = (p['x0']+p['x1'])/2
                parts = [p] + [o for o in olds+discs if abs((o['x0']+o['x1'])/2-cx) < 45 and 0 <= p['top']-o['top'] < 45]
                tags.append(dict(x0=min(q['x0'] for q in parts), x1=max(q['x1'] for q in parts),
                                 top=min(q['top'] for q in parts), bottom=p['bottom']))
            def score(t, b):
                d = box_dist(t, b)
                if b['x0'] >= t['x1'] - 2: d += 6          # names are usually left of / above the tag
                if b['top'] > t['bottom']: d += 10          # rarely below the tag
                return d
            pairs = sorted(((score(tags[i], b), i, j) for i in range(len(prices)) for j, b in enumerate(blocks)))
            used_p, used_b = set(), set()
            for d, i, j in pairs:
                if i in used_p or j in used_b or d > 140: continue
                used_p.add(i); used_b.add(j)
                p, b = prices[i], blocks[j]
                cx = (p['x0']+p['x1'])/2
                old = [o for o in olds if abs((o['x0']+o['x1'])/2-cx) < 45 and -30 < p['top']-o['top'] < 30 and o['top'] <= p['top']]
                dis = [x for x in discs if abs((x['x0']+x['x1'])/2-cx) < 60 and 0 <= p['top']-x['top'] < 50]
                name = ' '.join(l['text'] for l in b['lines'])
                name = re.sub(r'\s+', ' ', name).split(' * ')[0]
                name = re.sub(r'\s*Цена\s.*$', '', name).strip()
                name = re.sub(r'(\d) (\d{2,3}) ?(г|мл)\b', r'\1\2 \3', name)
                if not re.search(r'[А-Яа-я]{4,}|[A-Z]{4,}', name): continue
                price = float(p['text'].strip('*'))
                qty, unit = parse_unit(name)
                up, upu = unit_price(price, qty, unit)
                oldp = float(min(old, key=lambda o: abs(o['top']-p['top']))['text'].strip('*')) if old else None
                if oldp is not None and oldp <= price: oldp = None
                near = ' '.join(w['text'] for w in W if box_dist(w, {'x0':p['x0']-60,'x1':p['x1']+60,'top':p['top']-50,'bottom':p['bottom']+5})==0)
                out.append(dict(store='Kaufland', page=pno, category=category,
                                page_from=(hdr[2]+'-'+hdr[1]) if hdr else None,
                                page_to=(hdr[4]+'-'+hdr[3]) if hdr and hdr[3] else None, name=name, price_eur=price, old_price_eur=oldp,
                                discount=(min(dis, key=lambda x: p['top']-x['top'])['text'] if dis else
                                          (f"-{round((1-price/oldp)*100)}%" if oldp else None)),
                                card_only=('XTRA' in near) or bool(dis and min(dis, key=lambda x: p['top']-x['top'])['size'] <= 17), while_stocks_last=p['text'].endswith('*'),
                                qty=qty, unit=unit, unit_price=up, unit_price_label=upu))
    return out

if __name__ == '__main__':
    src, prefix = sys.argv[1], sys.argv[2]
    rows = parse(src)
    m = re.search(r'(\d{2})-(\d{2})-(\d{4})-(\d{2})-(\d{2})-(\d{4})', src)
    valid = (f"{m[3]}-{m[2]}-{m[1]}", f"{m[6]}-{m[5]}-{m[4]}") if m else (None, None)
    yr = valid[0][:4] if valid[0] else ''
    for r in rows:
        r['valid_from'] = f"{yr}-{r['page_from']}" if r['page_from'] else valid[0]
        r['valid_to'] = f"{yr}-{r['page_to']}" if r['page_to'] else valid[1]
        del r['page_from'], r['page_to']
    json.dump(rows, open(prefix+'.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open(prefix+'.csv', 'w', newline='', encoding='utf-8-sig') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    print(len(rows), 'offers')
