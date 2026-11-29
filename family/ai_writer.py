"""Swappable AI writer. Provider chosen by env DI_AI = gemini | groq | openrouter | none.
Keys come from env (GitHub Actions secrets): GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY.
'none' means: use a hand-written script file (current system). Only public news text is ever sent to a provider."""
import json, os, time, urllib.request, urllib.error
RULES = ("You write calm, warm, conversational news briefings for a family. Use ONLY facts in the source text. "
 "Attribute claims ('X says'). No alarming words, no opinions, no invented numbers or names. Plain spoken language, short sentences.")
def _post(url, body, headers):
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json', **headers})
    return json.load(urllib.request.urlopen(req, timeout=90))
def _gemini(prompt):
    k = os.environ['GEMINI_API_KEY']
    ms = [m for m in os.environ.get('DI_MODEL', 'gemini-3.5-flash,gemini-3.5-flash-lite').split(',') if m]
    last = None
    for m in ms:   # each model has its own free daily quota: fall through on 429/404
        try:
            r = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent', {'contents': [{'parts': [{'text': prompt}]}]}, {'x-goog-api-key': k})
            return r['candidates'][0]['content']['parts'][0]['text']
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 404, 503): raise
    raise last
def _openai_style(url, key_env, model_default):
    def f(prompt):
        r = _post(url, {'model': os.environ.get('DI_MODEL', model_default), 'messages': [{'role': 'user', 'content': prompt}]}, {'Authorization': 'Bearer ' + os.environ[key_env]})
        return r['choices'][0]['message']['content']
    return f
PROVIDERS = {'gemini': _gemini,
  'groq': _openai_style('https://api.groq.com/openai/v1/chat/completions', 'GROQ_API_KEY', 'llama-3.3-70b-versatile'),
  'openrouter': _openai_style('https://openrouter.ai/api/v1/chat/completions', 'OPENROUTER_API_KEY', 'meta-llama/llama-3.3-70b-instruct:free')}
def write(task, source_text, lang='English', tries=3):
    name = os.environ.get('DI_AI', 'none')
    if name == 'none': raise RuntimeError('DI_AI=none: use the hand-written script')
    prompt = f"{RULES}\nWrite in {lang}.\nTask: {task}\n\nSOURCE TEXT:\n{source_text}"
    for i in range(tries):
        try: return PROVIDERS[name](prompt).strip()
        except Exception as e: err = e; time.sleep(20 * (i + 1) if '429' in str(e) else 5 * (i + 1))
    raise RuntimeError(f'{name} failed: {err}')
