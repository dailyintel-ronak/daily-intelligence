"""Collect -> pick stories -> read articles -> write EN/HI/GU with the AI writer -> content_DATE.json.
usage: daily_content.py OUT.json [--max 7]   (env DI_AI + provider key). Only public news text is sent to the AI."""
import sys, os, re, json, html, time, datetime as dt, urllib.request, argparse, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'collector'))
import collect, ai_writer, quality
PICK = [('india', ['india', 'politics', 'mumbai'], 2), ('world', ['world'], 2), ('business', ['business'], 1),
        ('tech', ['tech', 'science'], 1), ('health', ['health'], 1), ('sports', ['sports'], 1),
        ('mumbai', ['mumbai'], 1), ('environment', ['environment'], 1), ('education', ['education'], 1)]
EXTRA = {'mumbai', 'environment', 'education'}   # own tab only, not in the full briefing
UA = {'User-Agent': 'Mozilla/5.0 (family-news-reader; personal non-commercial)'}
def article_text(url):
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read().decode('utf-8', 'ignore')
    except Exception: return ''
    raw = re.sub(r'(?is)<(script|style|nav|footer|header|aside)[^>]*>.*?</\1>', ' ', raw)
    ps = [html.unescape(re.sub(r'<[^>]+>', '', p)).strip() for p in re.findall(r'(?is)<p[^>]*>(.*?)</p>', raw)]
    return '\n'.join(p for p in ps if len(p) > 60)[:6000]
def _is_news(txt, title):
    """Skip site index pages: need real paragraphs and words from the headline in the body."""
    words = {w for w in re.findall(r'[a-z]{5,}', title.lower())}
    low = txt.lower()
    hits = sum(1 for w in words if w in low)
    return len([p for p in txt.split('\n') if len(p) > 80]) >= 3 and hits >= min(2, len(words))
def choose(stories, cap):
    chosen, used = [], set()
    for gid, tags, n in PICK:
        pool = [s for s in stories if set(s.get('genres', [])) & set(tags) and not set(s.get('genres', [])) & {'entertainment'} and s['id'] not in used]
        isp = lambda x: all(i['publisher'].startswith('Press Information') for i in x['items'])
        pool = [x for x in pool if gid == 'india' or not isp(x)]   # official PIB releases only appear in the India section
        pool.sort(key=lambda s: (-len({i['publisher'] for i in s['items']}), s['first_published']))
        if gid == 'india':   # keep one official PIB release as the second India story when there is one
            off = [x for x in pool if any(i['publisher'].startswith('Press Information') for i in x['items'])]
            news = [x for x in pool if not isp(x)]
            pool = (news[:1] + [off[0]] + news[1:]) if off and news else news
        for s in pool[:n * 3]:
            if len([c for c in chosen if c[0] == gid]) >= n: break
            txt = ''
            for it in s['items'][:3]:
                cand = article_text(it['url'])
                if len(cand) <= 700: continue
                if not _is_news(cand, it['title']): continue
                if quality.is_correction_notice(it['title'], cand):
                    print('skipping correction/notice item:', it['title'][:60], flush=True); continue
                src = it; txt = cand; break
            if not txt: continue
            if any(quality.same_event(src['title'] + ' ' + txt[:800], c[2]['title'] + ' ' + c[3][:800]) for c in chosen):
                print('dedupe: same event as an earlier pick, skipping:', src['title'][:60], flush=True); continue
            chosen.append((gid, s, src, txt)); used.add(s['id'])
    core = [c for c in chosen if c[0] not in EXTRA][:cap]
    return core + [c for c in chosen if c[0] in EXTRA]
import unicodedata
def _nums(t):
    t = ''.join(str(unicodedata.digit(c)) if c.isdigit() else c for c in t)
    return {n.strip('.,').replace(',', '') for n in re.findall(r'\d[\d,]*\.?\d*', t)}

def write_story(gid, s, src, txt):
    base = ("Source: %s, %s\nHeadline: %s\n\n%s" % (src['publisher'], src['url'], src['title'], txt))
    task = ("Write ONE spoken paragraph of 55 to 65 words for a neutral news audio bulletin, in each of three languages: English, Hindi (Devanagari), Gujarati (Gujarati script). "
            "Neutral news reporting only: never address the listener or any audience - no greetings (no 'Good morning', 'Hello everyone', 'namaste'), no 'you' or 'your', no sign-offs. Start straight with the topic. "
            "Cover only the single event in the headline; do not mention other news items, even in one line. "
            "Begin by naming the topic naturally, mention the source (%s) for the key claim. Attribute each claim to whoever is named in the text (the police, a court, a minister, an organisation). Say 'the government says' ONLY when the source is a government press release. "
            "Plain text, no bullet points, no markdown, no emojis. Write every number as digits exactly as in the source text (for example 1.54 trillion, 11%%); if you are not sure of a number, leave it out. "
            "Output exactly three lines, each starting with its tag and nothing else before it: EN: ... then HI: ... then GU: ..." % src['publisher'])
    for attempt in range(2):
      try: return _parse(ai_writer.write(task, base, 'English, Hindi and Gujarati', tries=6).replace('*', ''), base)
      except RuntimeError as e:
        if attempt: raise
        print('retry story:', e, flush=True)
def _parse(raw, base=None):
    out = {}
    known = _nums(base) if base is not None else None
    for lang in ('en', 'hi', 'gu'):
        m = re.search(r'(?m)^\s*%s:\s*(.+)$' % lang.upper(), raw)
        if not m or len(m.group(1).split()) < 20: raise RuntimeError('bad format ' + lang)
        t = quality.strip_greeting(m.group(1), lang); rng = {'en': 'A-Za-z', 'hi': '\u0900-\u097f', 'gu': '\u0a80-\u0aff'}[lang]
        if len(re.findall('[%s]' % rng, t)) < 0.6 * len(re.findall(r'[^\W\d_]', t)): raise RuntimeError('wrong script for ' + lang)
        if known is not None:
            bad = [n for n in _nums(t) if n not in known and not (n.isdigit() and int(n) <= 12) and n.rstrip('0.') not in known]
            if bad: raise RuntimeError('number not in source: ' + ','.join(sorted(bad)))
            if lang == 'en':
                fe = quality.foreign_entities(t, base)
                if len(fe) >= 2: raise RuntimeError('off-source entities: ' + ','.join(fe[:5]))
        out[lang] = [t.strip()]
    time.sleep(8)
    return out
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--max', type=int, default=7); a = ap.parse_args()
    summ, health, stories = collect.run(types.SimpleNamespace(now=None, hours=24, only=None, fixtures=None, out='/tmp/di_collect'))
    ist = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
    picked = choose(stories, a.max); res = []
    for gid, s, src, txt in picked:
        try: w = write_story(gid, s, src, txt)
        except Exception as e:
            print('skip', gid, e, flush=True); continue
        res.append({'genre': gid, 'id': s['id'], 'headline': src['title'], 'source': src['publisher'], 'url': src['url'], 'extra': gid in EXTRA, **w})
        print('story', gid, src['publisher'], flush=True)
    n = len(res); date = ist.date().isoformat()
    words = sum(len(r['en'][0].split()) for r in res if not r.get('extra'))
    mins = max(1, round((words + 60) / 125)); core = len([r for r in res if not r.get('extra')])
    spoken = {'en': 'Good morning! This is your Daily Intelligence for %s. %d stories, in about %d minutes.' % (ist.strftime('%A, the %d of %B'), core, mins),
              'hi': 'नमस्ते! ये है आपका डेली इंटेलिजेंस, %s। %d ख़बरें, लगभग %d मिनट में।' % (date, core, mins),
              'gu': 'નમસ્તે! આ છે તમારું ડેલી ઇન્ટેલિજન્સ, %s. %d સમાચાર, લગભગ %d મિનિટમાં.' % (date, core, mins)}
    bye = {'en': "And that's your briefing. These stories were written by an AI from named news sources. Thanks for listening.",
           'hi': 'और ये था आपका ब्रीफ़िंग। ये ख़बरें एक एआई ने नामित समाचार स्रोतों से लिखी हैं। सुनने के लिए शुक्रिया।',
           'gu': 'અને આ હતું તમારું બ્રીફિંગ. આ સમાચાર એક એઆઈએ નામાંકિત સમાચાર સ્રોતોમાંથી લખ્યા છે. સાંભળવા બદલ આભાર.'}
    json.dump({'date': date, 'label': ist.strftime('%A, %d %B %Y'), 'intro': {l: [spoken[l]] for l in spoken}, 'outro': {l: [bye[l]] for l in bye}, 'stories': res}, open(a.out, 'w'), ensure_ascii=False, indent=1)
    print('wrote', a.out, n, 'stories')
main()
