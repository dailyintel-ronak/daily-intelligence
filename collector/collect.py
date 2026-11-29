"""Daily Intelligence collector (Phase 2). Independent code. Standard library only.
Fetches the feeds in sources.json, keeps the last 24 hours, removes duplicates, groups items about the same
story, and writes data/stories/<date>.json and data/health.json. No AI is used. No verification is claimed:
every story is written with verification "UNASSIGNED". Stores only title, link, date, publisher and a short
feed snippet (max 280 chars), never full articles.
Usage: python3 collect.py [--now ISO] [--hours 24] [--only id,id] [--fixtures DIR] [--out DIR]"""
import argparse, concurrent.futures as cf, difflib, email.utils, hashlib, html, json, os, re, sys, time, urllib.request, urllib.parse
import datetime as dt
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import genres as genres_mod
HERE = os.path.dirname(os.path.abspath(__file__))
UA = 'DailyIntelligenceFamilyReader/0.1 (private family use, non-commercial)'
STOP = set('a an the of to in on for and or as at by with from is are was were be has have had it its this that after over into new says say said amid will'.split())
GROUP = {'BBC News': 'BBC', 'BBC Sport': 'BBC', 'The Hindu': 'The Hindu', 'The Indian Express': 'Indian Express',
         'The Economic Times': 'Times Group', 'Times of India': 'Times Group', 'Hindustan Times': 'HT Media', 'Mint': 'HT Media',
         'Free Press Journal': 'FPJ Group', 'Mid-Day': 'Mid-Day'}   # same owner counts as one voice
WIRES = ['pti', 'ians', 'ani', 'reuters', 'associated press', 'afp', 'bloomberg']
KEYWORDS = {
 'sports': r'\b(cricket|ipl|test match|odi|t20|football|fifa|tennis|badminton|hockey|olympic|wicket|goal)\b',
 'business': r'\b(sensex|nifty|rbi|inflation|gdp|stock|shares|ipo|rupee|bank|tariff|startup)\b',
 'health': r'\b(hospital|disease|vaccine|cancer|health|medical|virus|diabetes|who says)\b',
 'tech': r'\b(ai|artificial intelligence|chip|semiconductor|cyber|software|robot|openai|google|microsoft)\b',
 'science': r'\b(nasa|isro|space|astronom|physics|biology|chemistry|research|study finds)\b',
 'environment': r'\b(climate|pollution|emission|wildlife|forest|biodiversity|renewable|aqi)\b',
 'education': r'\b(exam|neet|jee|cbse|university|admission|scholarship|school|students)\b',
 'entertainment': r'\b(film|movie|bollywood|actor|actress|music|netflix|series|box office|album)\b',
 'mumbai': r'\b(mumbai|bmc|thane|navi mumbai|maharashtra|pune|nagpur)\b',
 'infra': r'\b(metro|railway|airport|highway|road|housing|flyover|bridge|urban)\b',
 'factcheck': r'\b(fact.?check|misleading|fake|viral|debunk)\b',
 'politics': r'\b(election|parliament|lok sabha|minister|bjp|congress|assembly|bill)\b',
}
def norm_url(u):
    p = urllib.parse.urlsplit(u.strip()); q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith(('utm_', 'fbclid', 'gclid', 'ref', 'source'))]
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower().removeprefix('www.'), p.path.rstrip('/'), urllib.parse.urlencode(q), ''))
def tokens(s): return {w for w in re.findall(r'[a-z0-9]+', s.lower()) if w not in STOP and len(w) > 1}
def clean(s, n=280):
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s or '')); s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + '...'
def parse_date(s):
    if not s: return None
    try: d = email.utils.parsedate_to_datetime(s.strip())
    except Exception:
        try: d = dt.datetime.fromisoformat(re.sub(r'\s+T', 'T', s.strip()).replace(' Z', '+00:00').replace('Z', '+00:00'))
        except Exception: return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
ROUNDUP = re.compile(r"\bhoroscope\b|\bzodiac signs?\b|\bpanchang\b|\bshare price highlights\b|\bstock price history\b|\b(morning|evening|news) (digest|briefing|bulletin|wrap)\b|\bnews in brief\b|\btop \d+ (news|headlines|stories)\b|\bheadlines? (for|today|at)\b|\bassembly (news )?headlines\b|\bday'?s? (top )?(news|headlines)\b", re.I)
def local(tag): return tag.rsplit('}', 1)[-1]
def parse_feed(data):
    root = ET.fromstring(data); items = []
    for el in root.iter():
        if local(el.tag) not in ('item', 'entry'): continue
        f = {}
        for c in el:
            k = local(c.tag)
            if k == 'link': f.setdefault('link', (c.get('href') or c.text or '').strip() if (c.get('rel') in (None, 'alternate') or c.text) else '')
            elif k in ('title', 'description', 'summary', 'pubDate', 'published', 'updated', 'date', 'guid', 'id', 'encoded'): f.setdefault(k, (c.text or ''))
        link = f.get('link') or (f.get('guid') if (f.get('guid') or '').startswith('http') else '')
        if not (f.get('title') and link): continue
        items.append({'title': clean(f['title'], 300), 'url': link, 'published': parse_date(f.get('pubDate') or f.get('published') or f.get('updated') or f.get('date')), 'snippet': clean(f.get('description') or f.get('summary') or '')})
    return items
def fetch(src, fixtures=None, timeout=12):
    t0 = time.time(); r = {'id': src['id'], 'ok': False, 'http': None, 'items': 0, 'error': None}
    try:
        if fixtures:
            data = open(os.path.join(fixtures, src['id'] + '.xml'), 'rb').read(); r['http'] = 200
        else:
            req = urllib.request.Request(src['url'], headers={'User-Agent': UA, 'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, */*'})
            with urllib.request.urlopen(req, timeout=timeout) as resp: r['http'] = resp.status; data = resp.read(6_000_000)
        items = parse_feed(data); r['ok'] = True; r['items'] = len(items)
    except Exception as e:
        items = []; r['error'] = (str(e) or type(e).__name__)[:120]; r['http'] = getattr(e, 'code', r['http'])
    r['ms'] = int((time.time() - t0) * 1000)
    return r, items
def same_story(a, b):
    if a['nurl'] == b['nurl']: return True
    ta, tb = a['tok'], b['tok']; inter = len(ta & tb)
    if inter >= 3 and inter / len(ta | tb) >= 0.55: return True
    return inter >= 5 and inter / min(len(ta), len(tb)) >= 0.8
def guess_genres(item, src):
    return genres_mod.guess(item['title'], item['snippet'], src['genres'], src.get('type', ''))
def origins(ms, synd):
    """Count distinct ORIGINS of reporting, not outlets. An outlet whose title or snippet names a wire agency is credited to that wire.
    Outlets with near-identical snippets are merged. Several outlets naming the same wire = ONE origin. Own-reporting outlets count once per owner group.
    Still not proof of independence: unnamed shared sources (press releases, one official statement) cannot be seen from feeds."""
    o = set()
    for m in ms:
        g = GROUP.get(m['publisher'], m['publisher'])
        if g in synd or m['type'] == 'factcheck': continue
        txt = m['snippet'] + ' ' + m['title']
        w = next((w for w in WIRES if re.search(r'\b' + w + r'\b', txt, re.I)), None)
        o.add('wire:' + w if w else ('primary:' if m['type'] == 'primary' else 'own:') + g)
    return len(o)
def cluster(items):
    stories = []; index = {}   # token -> story numbers (blocking, keeps this fast)
    for it in sorted(items, key=lambda i: i['published']):
        cands = {n for w in it['tok'] for n in index.get(w, ())}; hit = None
        for n in sorted(cands):
            if any(same_story(it, m) for m in stories[n]['_m'][:6]): hit = n; break
        if hit is None: stories.append({'_m': [it]}); hit = len(stories) - 1
        else: stories[hit]['_m'].append(it)
        for w in it['tok']: index.setdefault(w, set()).add(hit)
    out = []
    for s in stories:
        ms = s['_m']; seen = set(); items_out = []
        for m in ms:
            if m['nurl'] in seen: continue
            seen.add(m['nurl']); items_out.append({'source_id': m['source_id'], 'publisher': m['publisher'], 'type': m['type'], 'url': m['url'], 'title': m['title'], 'published': m['published'].isoformat()})
        groups = {GROUP.get(m['publisher'], m['publisher']) for m in ms}
        # syndication check: near identical snippets from different publishers count as one voice
        synd = set()
        for i, a in enumerate(ms):
            for b in ms[i + 1:]:
                if a['publisher'] != b['publisher'] and a['snippet'] and difflib.SequenceMatcher(None, a['snippet'], b['snippet']).ratio() >= 0.9: synd.add(GROUP.get(b['publisher'], b['publisher']))
        wires = sorted({w for m in ms for w in WIRES if re.search(r'\b' + w + r'\b', m['snippet'] + ' ' + m['title'], re.I)})
        genres = {}
        for m in ms:
            for g in m['genres']: genres[g] = genres.get(g, 0) + 1
        gl = [g for g, _ in sorted(genres.items(), key=lambda x: -x[1])]
        first = min(ms, key=lambda m: m['published'])
        out.append({'id': hashlib.sha1(first['nurl'].encode()).hexdigest()[:10], 'headline': max((m['title'] for m in ms), key=len) if len(ms) == 1 else first['title'],
                    'genres': gl[:3], 'first_published': first['published'].isoformat(), 'items': items_out,
                    'publishers_reporting': len(groups - synd), 'independent_origins': origins(ms, synd), 'possible_syndication': sorted(synd), 'wire_mentions': wires,
                    'snippet': first['snippet'], 'verification': 'UNASSIGNED', 'verification_note': 'Not assessed. publishers_reporting counts distinct publisher groups after removing near-identical snippets. It is NOT proof of independent reporting: outlets may share one wire or one source.'})
    out.sort(key=lambda x: (-x['publishers_reporting'], x['first_published']), reverse=False)
    return out
def run(a):
    reg = json.load(open(os.path.join(HERE, 'sources.json'))); srcs = [s for s in reg['sources'] if s.get('enabled', True)]
    if a.only: srcs = [s for s in srcs if s['id'] in a.only.split(',')]
    now = dt.datetime.fromisoformat(a.now).astimezone(dt.timezone.utc) if a.now else dt.datetime.now(dt.timezone.utc)
    cut = now - dt.timedelta(hours=a.hours); health = []; items = []; stats = {'fetched': 0, 'undated': 0, 'old': 0, 'future': 0}
    with cf.ThreadPoolExecutor(16) as ex: results = list(ex.map(lambda s: fetch(s, a.fixtures), srcs))
    for s, (h, its) in zip(srcs, results):
        n = 0
        for it in its:
            stats['fetched'] += 1
            if not it['published'] and s.get('undated_ok'): it['published'] = now; it['date_estimated'] = True   # feed has no dates: treat as first seen now
            if not it['published']: stats['undated'] += 1; continue
            if ROUNDUP.search(it['title']): stats['roundup'] = stats.get('roundup', 0) + 1; continue
            if it['published'] > now + dt.timedelta(hours=1): stats['future'] += 1; continue
            if it['published'] < cut: stats['old'] += 1; continue
            n += 1; it.update(source_id=s['id'], publisher=s['publisher'], type=s['type'], nurl=norm_url(it['url']), tok=tokens(it['title'])); it['genres'] = guess_genres(it, s); items.append(it)
        ds = [i['published'] for i in its if i['published']]
        h['in_window'] = n; h['undated'] = sum(1 for i in its if not i['published']); h['newest'] = max(ds).isoformat() if ds else None
        h['stale'] = bool(ds) and max(ds) < now - dt.timedelta(days=7); health.append(h)
    seen = {}; uniq = 0
    for it in items:
        if it['nurl'] in seen: continue
        seen[it['nurl']] = it
    uniq_items = list(seen.values()); stories = cluster(uniq_items)
    out = a.out or os.path.join(HERE, 'data'); os.makedirs(os.path.join(out, 'stories'), exist_ok=True)
    date = now.astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).date().isoformat()
    summary = {'date': date, 'window_hours': a.hours, 'generated_utc': now.isoformat(), 'sources_total': len(srcs), 'sources_ok': sum(h['ok'] for h in health), 'items_fetched': stats['fetched'], 'items_in_window': len(items), 'unique_items': len(uniq_items), 'stories': len(stories), 'dropped': stats}
    json.dump({'summary': summary, 'stories': stories}, open(os.path.join(out, 'stories', date + '.json'), 'w'), ensure_ascii=False, indent=1)
    hp = os.path.join(out, 'health.json'); hist = json.load(open(hp)) if os.path.exists(hp) else {'runs': []}
    hist['runs'] = (hist['runs'] + [{'generated_utc': now.isoformat(), 'sources': health}])[-14:]; json.dump(hist, open(hp, 'w'), indent=1)
    return summary, health, stories
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--now'); ap.add_argument('--hours', type=int, default=24); ap.add_argument('--only'); ap.add_argument('--fixtures'); ap.add_argument('--out'); a = ap.parse_args()
    s, h, st = run(a); print(json.dumps(s, indent=1)); bad = [x for x in h if not x['ok']]
    print('FAILED', len(bad)); [print(' ', x['id'], x['http'], x['error']) for x in bad]
