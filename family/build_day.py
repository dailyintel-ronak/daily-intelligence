"""Build one day: content/DATE.json -> encrypted static site in site/ (keeps the last 7 days).
content JSON: {"date","label","stories":[{"genre","id","en":[paras],"hi":[...],"gu":[...]}], "intro":{en,hi,gu}, "outro":{...}}
Full briefing = intro + all stories + outro; each genre = its stories only. Voices: Edge neural, male + female, same text.
usage: build_day.py CONTENT.json OUTDIR [--quick] [--data-only]   env FAMILY_KEY (passphrase), or FAMILY_KEY_FILE"""
import hashlib, sys, os, json, base64, asyncio, shutil, subprocess, tempfile, re
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import edge_tts
import quality
VOICES={'m':{'en':'en-IN-PrabhatNeural','hi':'hi-IN-MadhurNeural','gu':'gu-IN-NiranjanNeural'},
        'f':{'en':'en-IN-NeerjaNeural','hi':'hi-IN-SwaraNeural','gu':'gu-IN-DhwaniNeural'}}
GENRES={'india':'India and politics','world':'World','business':'Business and markets','tech':'Science and tech','health':'Health','sports':'Sports','bollywood':'Bollywood','social':'Social media','beauty':'Beauty','mumbai':'Mumbai and Maharashtra','environment':'Nature and climate','education':'Education and exams'}
CACHE=os.environ.get('DI_TTS_CACHE','/tmp/di/ttscache'); ITER=600000; GAP=0.4; STORY_GAP=0.9
def sents(t): return [x.strip() for x in re.split(r'(?<=[.!?।])\s+',t.strip()) if x.strip()]
async def tts1(text,voice,path):
    for i in range(4):
        try: await edge_tts.Communicate(text,voice).save(path); return
        except Exception as e: err=e; await asyncio.sleep(2+i*3)
    raise RuntimeError(f'tts failed {voice}: {err}')
async def tts(text,voice,path):
    text=re.sub(r'[^\w\s.,!?;:\'"()%\-\u0964\u0900-\u097f\u0a80-\u0aff]',' ',text); text=re.sub(r'\s+',' ',text).strip()
    try: return await tts1(text,voice,path)
    except Exception as e:
        print('TTS whole paragraph failed',voice,len(text),repr(text[:60]),'; trying sentence by sentence',flush=True)
        with open(path,'wb') as out:
            for s in sents(text):
                await tts1(s,voice,path+'.s'); out.write(open(path+'.s','rb').read())
        os.remove(path+'.s')
def _duration(path):
    r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',path],capture_output=True,text=True)
    try: return float(r.stdout.strip())
    except ValueError: return 0.0
def audio(paras,voice,out,tmp):
    """one mp3 per paragraph, trimmed silence, joined with small gaps"""
    files=[]
    for i,p in enumerate(paras):
        os.makedirs(CACHE,exist_ok=True); f=f'{CACHE}/'+hashlib.md5((voice+p).encode()).hexdigest()+'.mp3'
        if not os.path.exists(f): asyncio.run(tts(p,voice,f+'.part')); os.rename(f+'.part',f)
        files.append(f)
    lst=f'{tmp}/l.txt'; sil=f'{tmp}/sil.mp3'
    subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i','anullsrc=r=24000:cl=mono','-t',str(STORY_GAP),'-q:a','9',sil],check=True)
    with open(lst,'w') as h:
        for i,f in enumerate(files):
            t=f'{tmp}/'+os.path.basename(f)+'.t.mp3'; subprocess.run(['ffmpeg','-y','-loglevel','error','-i',f,'-af','silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,aresample=24000,pan=mono|c0=c0','-q:a','5',t],check=True)
            h.write(f"file '{t}'\nfile '{sil}'\n")
    subprocess.run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i',lst,'-c:a','libmp3lame','-q:a','5',out],check=True)
def main():
    content,out=sys.argv[1],sys.argv[2]; quick='--quick' in sys.argv
    C=json.load(open(content)); date=C['date']
    pw=os.environ.get('FAMILY_KEY') or open(os.environ['FAMILY_KEY_FILE']).read().strip()
    cfg=f'{out}/config.json'
    if os.path.exists(cfg): salt=base64.b64decode(json.load(open(cfg))['salt'])
    else: salt=os.urandom(16)
    key=PBKDF2HMAC(hashes.SHA256(),32,salt,ITER).derive(pw.encode())
    enc=lambda d:(lambda iv:iv+AESGCM(key).encrypt(iv,d,None))(os.urandom(12))
    os.makedirs(out,exist_ok=True)
    data_only='--data-only' in sys.argv   # Instinct edition: keep the live salt (config.json must already be in OUT), do not copy app files
    if data_only and not os.path.exists(cfg): sys.exit('--data-only needs the live config.json in OUTDIR')
    if not data_only:
        for f in os.listdir(os.path.dirname(__file__)+'/pwa'): shutil.copy(os.path.dirname(__file__)+'/pwa/'+f,out)
        json.dump({'salt':base64.b64encode(salt).decode(),'iter':ITER},open(cfg,'w'))
    stories=C['stories'][:2] if quick else C['stories']
    genres=sorted({s['genre'] for s in stories}); items={}
    def put(name,data):
        p=f'd-{date}_{name}.enc'; open(f'{out}/{p}','wb').write(enc(data)); return p
    with tempfile.TemporaryDirectory() as tmp:
        for l in ('en','hi','gu'):
            full=C['intro'][l]+[p for s in stories if not s.get('extra') for p in s[l]]+C['outro'][l]
            items[f'all_{l}']={'paras':full}
            sets=[('all',full)]+[(g,[p for s in stories if s['genre']==g for p in s[l]]) for g in genres]
            for g,paras in sets:
                if g!='all': items[f'{g}_{l}']={'paras':paras}
                if g=='all': continue   # built after the genre sets so the intro can state the real length
                gsecs=0.0
                for v in 'mf':
                    o=f'{tmp}/{g}_{l}_{v}.mp3'; audio(paras,VOICES[v][l],o,tmp)
                    gsecs=max(gsecs,_duration(o))
                    items[f'{g}_{l}'][f'audio_{v}']=put(f'{g}_{l}_{v}',open(o,'rb').read())
                    print('audio',g,l,v,flush=True)
                items[f'{g}_{l}']['secs']=round(gsecs,1)   # measured length, so the app can show it instead of guessing from words
            allmp3={}
            for v in 'mf':
                o=f'{tmp}/all_{l}_{v}.mp3'; audio(full,VOICES[v][l],o,tmp); allmp3[v]=o
            secs=max(_duration(allmp3[v]) for v in 'mf')
            fixed=quality.fix_intro_minutes(full[0],l,max(1,round(secs/60)))
            if fixed!=full[0]:
                print('intro minutes corrected to',max(1,round(secs/60)),'for',l,flush=True)
                full[0]=fixed; items[f'all_{l}']['paras']=full
                for v in 'mf':
                    o=f'{tmp}/all_{l}_{v}_fix.mp3'; audio(full,VOICES[v][l],o,tmp); allmp3[v]=o
            if fixed!=full[0]: secs=max(_duration(allmp3[v]) for v in 'mf')
            items[f'all_{l}']['secs']=round(secs,1)   # measured length, same number the intro states
            for v in 'mf':
                items[f'all_{l}'][f'audio_{v}']=put(f'all_{l}_{v}',open(allmp3[v],'rb').read())
                print('audio','all',l,v,flush=True)
    idxp=f'{out}/index.enc'; days=[]
    if os.path.exists(idxp):
        b=open(idxp,'rb').read()
        try: days=[d for d in json.loads(AESGCM(key).decrypt(b[:12],b[12:],None))['days'] if d['date']!=date]
        except Exception: days=[]
    days=sorted(days+[{'date':date,'label':C['label'],'genres':genres,'items':items}],key=lambda d:d['date'],reverse=True)[:7]
    keep={d['date'] for d in days}
    for f in os.listdir(out):
        if f.startswith('d-') and f[2:12] not in keep: os.remove(f'{out}/{f}')
    ag=sorted({g for d in days for g in d['genres']})
    open(idxp,'wb').write(enc(json.dumps({'genres':[{'id':g,'name':GENRES.get(g,g)} for g in ag],'days':days}).encode()))
    print('done',date,len(days),'days')
main()
