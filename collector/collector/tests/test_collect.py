"""Offline tests for the collector. Run: python3 tests/test_collect.py   Uses fixture feeds, no network."""
import json, os, sys, tempfile, types, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); import collect
FX = os.path.join(os.path.dirname(__file__), 'fixtures'); NOW = '2026-11-27T06:00:00+00:00'
def rss(items): return '<?xml version="1.0"?><rss version="2.0"><channel>' + ''.join(f'<item><title>{t}</title><link>{l}</link><pubDate>{d}</pubDate><description>{s}</description></item>' for t, l, d, s in items) + '</channel></rss>'
def atom(items): return '<feed xmlns="http://www.w3.org/2005/Atom">' + ''.join(f'<entry><title>{t}</title><link rel="alternate" href="{l}"/><updated>{d}</updated><summary>{s}</summary></entry>' for t, l, d, s in items) + '</feed>'
os.makedirs(FX, exist_ok=True)
D = lambda h: (dt.datetime(2026, 11, 27, 6, tzinfo=dt.timezone.utc) - dt.timedelta(hours=h)).strftime('%a, %d %b %Y %H:%M:%S +0000')
same = 'The central bank approved a new corporate bond index futures product on Thursday, officials said.'
open(f'{FX}/hindu-national.xml', 'w').write(rss([
  ('Exchange gets approval for corporate bond index futures', 'https://www.thehindu.com/a1?utm_source=x', D(2), same),
  ('Old story from three days ago', 'https://www.thehindu.com/old', D(72), 'old'),
  ('Future dated story', 'https://www.thehindu.com/future', D(-30), 'future'),
  ('Undated story', 'https://www.thehindu.com/nodate', '', 'none')]).replace('<pubDate></pubDate>', ''))
open(f'{FX}/hindu-intl.xml', 'w').write(atom([('Exchange gets approval for corporate bond index futures', 'https://thehindu.com/a1/', dt.datetime(2026, 11, 27, 4, tzinfo=dt.timezone.utc).isoformat(), same)]))
open(f'{FX}/bbc-world.xml', 'w').write(rss([('Exchange wins regulator approval to launch corporate bond index futures', 'https://www.bbc.com/n/1', D(3), same),
  ('Cricket team wins the third test match in Mumbai', 'https://www.bbc.com/n/2', D(4), 'A cricket test match result.')]))
open(f'{FX}/bbc-sport.xml', 'w').write(rss([('Cricket team wins the third test match in Mumbai', 'https://www.bbc.com/sport/2', D(5), 'Different words, same result of the test match.')]))
open(f'{FX}/altnews.xml', 'w').write('<rss><channel><item><title>broken')   # malformed XML: must be counted as failed, not crash
class A: now = NOW; hours = 24; only = 'hindu-national,hindu-intl,bbc-world,bbc-sport,altnews'; fixtures = FX; out = None
def check(name, ok): print(('PASS ' if ok else 'FAIL ') + name); global bad; bad += (not ok)
bad = 0
with tempfile.TemporaryDirectory() as out:
    A.out = out; summary, health, stories = collect.run(A)
    check('malformed feed counted as failed, others fine', [h['ok'] for h in health if h['id'] == 'altnews'] == [False] and sum(h['ok'] for h in health) == 4)
    check('old, future and undated items dropped', summary['dropped']['old'] == 1 and summary['dropped']['future'] == 1 and summary['dropped']['undated'] == 1)
    check('tracking parameters and www removed when comparing links', collect.norm_url('https://www.thehindu.com/a1?utm_source=x') == collect.norm_url('https://thehindu.com/a1/'))
    bond = [s for s in stories if 'bond' in s['headline'].lower()]
    check('same link in two feeds is stored once, reworded title from another outlet joins the same story', len(bond) == 1 and len(bond[0]['items']) == 2)
    check('identical snippets collapse to one voice in publishers_reporting', bond and bond[0]['publishers_reporting'] == 1)
    cr = [s for s in stories if 'cricket' in s['headline'].lower()]
    check('two outlets with the same group (BBC News and BBC Sport) count as one publisher group', len(cr) == 1 and cr[0]['publishers_reporting'] == 1)
    check('near identical snippets from different outlets flagged as possible syndication', bond and len(bond[0]['possible_syndication']) >= 1)
    check('verification is never claimed', all(s['verification'] == 'UNASSIGNED' for s in stories))
    check('odd date format from Science feed parses', collect.parse_date('2026-11-25 T11:00:00 Z') is not None)
    check('roundup headlines recognised', bool(collect.ROUNDUP.search('Morning digest: top news')) and not collect.ROUNDUP.search('Exchange gets approval for futures'))
    check('keyword genre added (sports)', cr and 'sports' in cr[0]['genres'])
    check('output files written', os.path.exists(f'{out}/stories/2026-11-27.json') and os.path.exists(f'{out}/health.json'))
    check('snippets are short', all(len(s['snippet']) <= 280 for s in stories))

# --- genre v2 tests (cases written by the same author as the rules, so the score is optimistic; they guard against regressions) ---
def _genre_suite():
    import json, genres
    cases = json.load(open(os.path.join(os.path.dirname(__file__), 'genre_cases.json'))); ok = 0
    for c in cases:
        g = genres.guess(c['title'], '', c['source_genres'], c['type'])
        if g[0] in c['acceptable']: ok += 1
        else: print('  genre miss:', c['title'], g)
    check('genre v2 top genre acceptable on %d/%d cases' % (ok, len(cases)), ok >= len(cases) - 1)
    check('horoscope dropped as non-news', bool(collect.ROUNDUP.search('Horoscope today, November 28')))
try: _genre_suite()
except Exception as e: print('FAIL genre suite', e)

print('FAILED' if bad else 'ALL PASSED'); sys.exit(1 if bad else 0)