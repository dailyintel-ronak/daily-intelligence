"""Publish the built site dir to gh-pages with a normal commit (never force), preserving the live instinct/ tree.
usage: publish_site.py SITE_DIR
env: GH_TOKEN or GH_TOKEN_FILE (repo contents write; not needed for local file:// tests), REPO_URL (default the project repo)
Why: the old step force-pushed a tree checked out at job start, wiping any Instinct edition published while the
Free build was running (happened on Dec 3 2026). This script clones the CURRENT gh-pages at push time, replaces
everything except instinct/ with the new build, and retries from a fresh clone if the push is rejected because
someone else published meanwhile. Both publish orders are then safe:
  Free-then-Instinct: instinct_publish clones after this push and adds its day on top.
  Instinct-then-Free: this push keeps the newer live instinct/ instead of the stale one from the job checkout.
"""
import os, sys, subprocess, shutil, base64
URL = os.environ.get('REPO_URL', 'https://github.com/dailyintel-ronak/daily-intelligence.git')

def git(*a, cwd, auth=False, check=True):
    cmd = ['git']
    if auth and URL.startswith('https://'):
        tok = os.environ.get('GH_TOKEN') or open(os.environ['GH_TOKEN_FILE']).read().strip()
        cmd += ['-c', 'http.extraheader=Authorization: basic ' + base64.b64encode(('x-access-token:' + tok).encode()).decode()]
    r = subprocess.run(cmd + list(a), cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError('git %s failed: %s' % (a[0], r.stderr.strip()[:300]))
    return r

def main():
    site = os.path.abspath(sys.argv[1])
    shutil.rmtree(os.path.join(site, '.git'), ignore_errors=True)
    open(os.path.join(site, '.nojekyll'), 'a').close()
    entries = [e for e in os.listdir(site) if e != 'instinct']
    tmp = site + '-publish-tmp'
    for attempt in range(1, 4):
        shutil.rmtree(tmp, ignore_errors=True)
        git('clone', '-q', '--depth', '1', '--branch', 'gh-pages', URL, tmp, cwd=os.path.dirname(site), auth=True)
        for e in os.listdir(tmp):
            if e in ('.git', 'instinct'):
                continue
            p = os.path.join(tmp, e)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        for e in entries:
            s = os.path.join(site, e); d = os.path.join(tmp, e)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
        git('add', '-A', cwd=tmp)
        if not git('status', '--porcelain', cwd=tmp).stdout.strip():
            print('nothing changed'); return
        git('-c', 'user.name=daily-bot', '-c', 'user.email=bot@users.noreply.github.com',
            'commit', '-qm', 'daily build', cwd=tmp)
        r = git('push', '-q', 'origin', 'gh-pages', cwd=tmp, auth=True, check=False)
        if r.returncode == 0:
            print('published; live instinct/ preserved'); return
        print('push rejected (attempt %d): %s' % (attempt, r.stderr.strip()[:200]), file=sys.stderr)
    sys.exit('push failed 3 times')

main()
