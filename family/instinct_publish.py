"""Publish the Instinct edition: content JSON -> encrypted files -> gh-pages/instinct/ (normal commit, never force).
usage: instinct_publish.py CONTENT.json [--dry-run] [--with-app]   (--with-app also copies the current app files, family/pwa/*, to the site root)
env: FAMILY_KEY or FAMILY_KEY_FILE (passphrase), GH_TOKEN or GH_TOKEN_FILE (fine-grained token, contents write), REPO_URL (default the project repo)
Only encrypted files are written. The live config.json (salt) is reused so the same family key opens both editions.
If the push is rejected because the Free build published meanwhile, the whole publish is retried from a fresh clone
(the TTS cache makes rebuilds cheap), up to 3 attempts."""
import os, sys, subprocess, shutil, tempfile, base64
URL=os.environ.get('REPO_URL','https://github.com/dailyintel-ronak/daily-intelligence.git')
here=os.path.dirname(os.path.abspath(__file__))
def git(*a,cwd,auth=False,check=True):
    cmd=['git']
    if auth and URL.startswith('https://'):
        tok=os.environ.get('GH_TOKEN') or open(os.environ['GH_TOKEN_FILE']).read().strip()
        cmd+=['-c','http.extraheader=Authorization: basic '+base64.b64encode(('x-access-token:'+tok).encode()).decode()]
    r=subprocess.run(cmd+list(a),cwd=cwd,capture_output=True,text=True)
    if check and r.returncode: raise RuntimeError('git %s failed: %s'%(a[0],r.stderr.strip()[:300]))
    return r
def main():
    content=os.path.abspath(sys.argv[1]); dry='--dry-run' in sys.argv
    for attempt in range(1,4):
        with tempfile.TemporaryDirectory() as tmp:
            gp=tmp+'/gp'
            git('clone','-q','--depth','1','--branch','gh-pages',URL,gp,cwd=tmp,auth=True)
            out=tmp+'/out'; os.makedirs(out)
            shutil.copy(gp+'/config.json',out)
            if os.path.isdir(gp+'/instinct'):   # keep earlier days for the archive
                for f in os.listdir(gp+'/instinct'): shutil.copy(gp+'/instinct/'+f,out)
            subprocess.run([sys.executable,here+'/build_day.py',content,out,'--data-only'],check=True)
            os.remove(out+'/config.json')
            if '--with-app' in sys.argv:
                for f in os.listdir(here+'/pwa'): shutil.copy(here+'/pwa/'+f,gp+'/'+f)
            shutil.rmtree(gp+'/instinct',ignore_errors=True); shutil.copytree(out,gp+'/instinct')
            git('add','-A',cwd=gp)
            if not git('status','--porcelain',cwd=gp).stdout.strip(): print('nothing changed'); return
            git('-c','user.name=instinct-edition','-c','user.email=bot@users.noreply.github.com','commit','-qm','instinct edition',cwd=gp)
            if dry: print('dry run: committed locally only,',len(os.listdir(gp+'/instinct')),'files'); return
            r=git('push','-q','origin','gh-pages',cwd=gp,auth=True,check=False)
            if r.returncode==0: print('published',len(os.listdir(gp+'/instinct')),'files'); return
            print('push rejected (attempt %d), retrying from a fresh clone'%attempt,file=sys.stderr)
    sys.exit('push failed 3 times')
main()
