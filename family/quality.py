"""Deterministic quality gates for the daily briefing, shared by daily_content.py and build_day.py.

- same_event(a, b): event-level dedupe across outlets. Two picked stories from different publishers
  can cover the same event (Dec 2 2026: two GDP stories; Dec 4 2026: the Nobel Peace Committee chair
  story from two outlets). The collector clusters by source item, not by event, so we compare the
  chosen candidates here on shared signals: numbers, capitalized names and rare content words.
- foreign_entities(text, base): a written story must stay inside its source text. Capitalized names
  that appear in the English paragraph but nowhere in the source article mean the writer imported
  another news item (Dec 4 2026: a Nagpur FIR story that ended with an unrelated delimitation line).
- fix_intro_minutes(text, lang, mins): rewrite the "about N minutes" claim in the intro so it matches
  the real audio length measured by build_day.py, per language. Returns the text unchanged when no
  duration phrase is found (safe default: never invent a new sentence).
"""
import re, unicodedata

_STOP = set('''about after again against ahead amid among before being below between could during every first found
from given gives government house india indian into later made make makes more most much over said says say
than that their them then there these they this those three through under until upon were what when where
which while will with would year years daily intelligence stories minutes morning today the confirmed
independently reports report news hello turning regarding talk looking quick update family really according
hindustan times economic mint scroll guardian bbc ndtv hindu reuters outlet journal press information'''.split())
_MONTHS = set('january february march april may june july august september october november december'.split())

def _nums(t):
    t = ''.join(str(unicodedata.digit(c)) if c.isdigit() else c for c in t)
    return {n.strip('.,').replace(',', '') for n in re.findall(r'\d[\d,]*\.?\d*', t)}

def _numbers(t):
    """Distinctive numbers: skip 1-12, years, and bare zeros."""
    out = set()
    for n in _nums(t):
        if not n or set(n) <= {'0', '.'}:
            continue
        if n.isdigit() and (int(n) <= 12 or 1900 < int(n) < 2100):
            continue
        out.add(n)
    return out

def _names(t):
    names = set()
    for m in re.findall(r'\b([A-Z][a-zA-Z]{2,})\b', t):
        w = m.lower()
        if w not in _STOP and w not in _MONTHS:
            names.add(w)
    return names

def _name_bigrams(t):
    """Consecutive capitalized word pairs (person and organisation names), needing one token of 6+ letters
    so generic institutions like Lok Sabha or High Court do not count. Pairs built from role words or
    constantly recurring public figures (Prime Minister, Narendra Modi, Donald Trump) do not count either:
    they appear in unrelated stories every day."""
    out = set()
    roles = {'prime', 'minister', 'president', 'chief', 'narendra', 'modi', 'donald', 'trump'}
    toks = re.findall(r'\b([A-Z][a-zA-Z]{2,})\b', t)
    cap = {w.lower() for w in toks} - _STOP - _MONTHS
    for m in re.findall(r'\b[A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})+\b', t):
        words = [w.lower() for w in m.split()]
        if any(w in cap and len(w) >= 6 for w in words):
            for i in range(len(words) - 1):
                if words[i] not in roles and words[i + 1] not in roles:
                    out.add(words[i] + ' ' + words[i + 1])
    return out

def signals(t):
    """Distinctive tokens of a headline or story: numbers, capitalized names, rare long words."""
    nums = {n for n in _nums(t) if not (n.isdigit() and (len(n) == 4 and 1900 < int(n) < 2100 or int(n) <= 12))}
    rare = {w for w in re.findall(r'[a-z]{7,}', t.lower()) if w not in _STOP}
    return nums | _names(t) | rare

def same_event(a, b):
    """a and b are texts (headline plus a bit of body). True when both cover the same event.
    Primary rule: broad overlap plus one hard anchor (a shared distinctive number or a shared name
    bigram). Fallback without an anchor only when the texts are near-identical in signal space.
    Tuned on the real editions of Nov 29 - Dec 4 2026: catches the Dec 1 GDP pair, the Dec 3 Buffett
    pair and the Dec 4 Nobel pair; does not merge a story that only mentions another event in passing."""
    sa, sb = signals(a), signals(b)
    if not sa or not sb:
        return False
    shared = sa & sb
    if len(shared) < 3:
        return False
    if _numbers(a) & _numbers(b):
        return True
    if _name_bigrams(a) & _name_bigrams(b):
        return True
    return len(shared) >= 4 and len(shared) / min(len(sa), len(sb)) >= 0.4

def foreign_entities(text, base):
    """Capitalized names in the story that never appear in the source text (case-insensitive)."""
    low = base.lower()
    out = []
    for m in re.findall(r'\b([A-Z][a-zA-Z]{3,})\b', text):
        w = m.lower()
        if w in _STOP or w in _MONTHS:
            continue
        if w not in low and w + 's' not in low and w[:-1] not in low:
            out.append(m)
    seen = []
    for m in out:
        if m.lower() not in {x.lower() for x in seen}:
            seen.append(m)
    return seen

_PAT = {
    'en': re.compile(r'\b(?:in )?about \d+ minutes?\b'),
    'hi': re.compile(r'लगभग\s*\d+\s*मिनट'),
    'gu': re.compile(r'લગભગ\s*\d+\s*મિનિટ'),
}
_REP = {
    'en': lambda n: 'in about %d minutes' % n,
    'hi': lambda n: 'लगभग %d मिनट' % n,
    'gu': lambda n: 'લગભગ %d મિનિટ' % n,
}

def fix_intro_minutes(text, lang, mins):
    """Replace the stated duration with the measured one; unchanged text when no phrase is present."""
    pat = _PAT.get(lang)
    if not pat:
        return text
    m = pat.search(text)
    if not m or int(re.search(r'\d+', m.group(0)).group(0)) == mins:
        return text
    return text[:m.start()] + _REP[lang](mins) + text[m.end():]

_CORR_TITLE = re.compile(
    r'^\s*(?:(?:author|publisher|editorial)\s+)?'
    r'(?:correction|corrigendum|erratum|errata|retraction(?:\s+note)?|expression of concern)s?'
    r'(?:\s+(?:to|of|for|in))?\s*[:\-\u2013\u2014]', re.I)
_CORR_OPEN = re.compile(
    r'\b(author correction|publisher correction|this (?:article|paper|story) (?:has been|was) corrected|'
    r'an earlier version of this|corrects? an earlier (?:version|article)|published in error)\b', re.I)

def is_correction_notice(title, text=''):
    """True when the item IS a correction, erratum, retraction or publisher notice, so it is not news.
    Label-style titles count ('Author Correction: ...', 'Correction to: ...', 'Retraction Note: ...',
    'Expression of Concern: ...'); a colon or dash must follow the label, so reporting about corrections
    ('Corrections to the scientific record need to be ...') is kept. Otherwise the item must identify
    itself as a correction in its own opening lines, which ordinary reporting does not."""
    if _CORR_TITLE.search(title or ''):
        return True
    return bool(_CORR_OPEN.search((text or '')[:400]))

_GREETING = {
 'en': re.compile(r'^\s*(?:good\s+(?:morning|afternoon|evening|day)|hello|hi|hey|namaste|namaskar)\b(?:\s*[,]?\s*(?:family|everyone|friends|all|listeners|dear\s+listeners))?[\s,.!]+', re.I),
 'hi': re.compile(r'^\s*(?:नमस्ते|नमस्कार|सुप्रभात|शुभ\s*प्रभात)(?:\s*[,]?\s*(?:दोस्तों|परिवार|सभी))?[\s,.!।]+'),
 'gu': re.compile(r'^\s*(?:નમસ્તે|નમસ્કાર|સુપ્રભાત)(?:\s*[,]?\s*(?:મિત્રો|પરિવાર|બધા))?[\s,.!]+'),
}

def strip_greeting(text, lang='en'):
    """Remove a stray greeting ('Good evening.', 'Good morning,') from the narrator's own opening words.
    Only the very start of the paragraph is touched, never quoted or later text. Nothing is stripped
    when no greeting matches, so ordinary openings pass through unchanged."""
    pat = _GREETING.get(lang)
    if not pat:
        return text
    out = pat.sub('', text, count=1).lstrip()
    return out if out else text

