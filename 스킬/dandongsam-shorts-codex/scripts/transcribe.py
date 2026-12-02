# -*- coding: utf-8 -*-
"""한국어 음성을 단어별 시각과 함께 받아 적어요 (Whisper large-v3-turbo, 내 컴퓨터에서 실행).
사용: python transcribe.py <영상/오디오> --out words.json
      python transcribe.py <파일1> <파일2> ... --out-dir "%TEMP%\\words"   (여러 파일: 모델을 한 번만 불러와요 → <파일이름>.words.json)
옵션: --model large-v3-turbo  --no-vad(말 없는 구간 거르기 끄기)  --force(이미 받아 적은 파일도 다시)
같은 파일을 이미 받아 적었으면(크기·수정 시각이 같으면) 건너뛰어요.
단동샘 편집기에서 [🎤 받아 적기]를 눌러 두었으면(작업 폴더/받아적기/) 그것을 그대로 써요 (--force 로 새로 받아 적기).
없으면 켜져 있는 단동샘 편집기에게 받아 적기를 맡겨요(python 설치가 필요 없고 튕기지 않아요). 편집기가 꺼져 있거나 못 할 때만 python(faster-whisper)으로 해요.
python으로 할 때는 파일을 하나씩 따로 돌려서, 하나가 튕겨도 나머지는 계속하고 튕긴 파일은 낱말 시각 없이 한 번 더 해 봐요.
이 스크립트를 여러 개 동시에 돌리거나 파일을 잘게 나눠 따로 돌리지 마세요(컴퓨터가 버거워 튕기기 쉬워요).
처음 한 번은 모델(약 1.6GB)을 내려받아요. 설치: python -m pip install faster-whisper==1.2.1"""
import sys, os, json, argparse, time, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: F401  (UTF-8 출력 설정)

def stamp(p):
    st = os.stat(p); return {'size': st.st_size, 'mtime': int(st.st_mtime)}

def done_before(src, out):
    try:
        j = json.load(open(out, encoding='utf-8'))
        return j.get('src') == stamp(src)
    except Exception: return False

EDITOR_DIR = '받아적기'   # 단동샘 편집기의 [🎤 받아 적기] 버튼이 작업 폴더에 만들어 두는 곳

def from_editor(src, out):
    """편집기가 이미 받아 적어 둔 파일(작업 폴더/받아적기/<파일이름>.words.json)이 있으면 그대로 옮겨 써요. 파이썬 음성 인식 설치가 필요 없어요."""
    p = os.path.join(os.path.dirname(os.path.abspath(src)), EDITOR_DIR, os.path.basename(src) + '.words.json')
    try:
        with open(p, encoding='utf-8-sig') as f: j = json.load(f)
    except Exception: return False
    if j.get('src') != stamp(src): return False   # 받아 적은 뒤 영상이 바뀌었으면 쓰지 않아요
    if not j.get('segments') and not j.get('noAudio'): return False   # 소리는 있는데 비어 있으면 다시 받아 적어 봐요
    if os.path.abspath(p) != os.path.abspath(out):
        d = os.path.dirname(os.path.abspath(out)); os.makedirs(d, exist_ok=True)
        with open(out, 'w', encoding='utf-8') as fo: json.dump(j, fo, ensure_ascii=False, indent=1)
    print(f'편집기가 받아 적어 둔 것을 써요 → {out} ' + ('(소리가 없는 파일이에요)' if j.get('noAudio') else f'(구간 {len(j["segments"])}개)'))
    return True

EDITOR = 'http://127.0.0.1:' + (os.environ.get('DDS_PORT') or '5178')

def _editor(method, path, body=None, timeout=15):
    """켜져 있는 단동샘 편집기(내 컴퓨터 안)에 물어봐요. 못 하면 예외."""
    import urllib.request, urllib.error
    data = json.dumps(body).encode('utf-8') if body is not None else None
    rq = urllib.request.Request(EDITOR + path, data=data, method=method, headers={'Content-Type': 'application/json'})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 프록시를 거치지 않고 내 컴퓨터로 바로
    try:
        with op.open(rq, timeout=timeout) as r: return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read().decode('utf-8'))
        except Exception: return {'error': f'HTTP {e.code}'}

def ask_editor(folder):
    """편집기에게 이 폴더의 영상을 받아 적어 달라고 맡기고 끝날 때까지 기다려요. 되면 True."""
    from urllib.parse import quote
    q = '/api/auto/stt?path=' + quote(folder)
    try: st = _editor('GET', q, timeout=5)
    except Exception: return False   # 편집기가 꺼져 있어요
    if st.get('error'): print(f'(편집기에게 맡기지 못했어요: {st["error"]})', flush=True); return False
    print(f'단동샘 편집기에게 받아 적기를 맡겨요 → {folder}', flush=True)
    started = False; last = ''; last_t = 0; still = time.time(); last_pct = -1
    while True:
        try:
            if not started:
                msg = '편집기가 준비하는 중이에요'
                r = _editor('POST', '/api/auto/stt', {'path': folder})
                if r.get('ok'): started = True
                elif r.get('downloading'): msg = '편집기가 음성 인식 모델을 내려받는 중이에요'
                elif '이미' in str(r.get('error', '')): msg = '편집기가 다른 것을 받아 적는 중이에요. 끝나면 이어서 해요'
                elif r.get('error'): print(f'(편집기가 받아 적지 못했어요: {r["error"]})', flush=True); return False
                if not started:
                    if msg != last or time.time() - last_t > 30:
                        dl = (_editor('GET', '/api/stt/status').get('dl') or {}) if r.get('downloading') else {}
                        if dl.get('state') == 'error': print(f'(모델을 내려받지 못했어요: {dl.get("msg")})', flush=True); return False
                        print(msg + (f' ({dl.get("msg")})' if dl.get('msg') else ''), flush=True); last, last_t = msg, time.time()
                    time.sleep(5); continue
            j = (_editor('GET', q).get('job') or {})
        except Exception as e:
            print(f'(편집기와 연결이 끊겼어요: {e})', flush=True); return False
        if j.get('mine') and j.get('state') in ('done', 'stopped'): return j.get('state') == 'done'
        if j.get('mine') and j.get('state') == 'error': print(f'(편집기가 받아 적지 못했어요: {j.get("err")})', flush=True); return False
        pct = j.get('pct') or 0
        if pct != last_pct: still, last_pct = time.time(), pct
        elif time.time() - still > 1800: print('(편집기 받아 적기가 30분 넘게 그대로예요. python으로 해 볼게요)', flush=True); return False
        m = f'  편집기: {j.get("msg") or ""} {pct}%'
        if m != last or time.time() - last_t > 30: print(m, flush=True); last, last_t = m, time.time()
        time.sleep(3)

def guess_words(text, s0, s1):
    """낱말 시각을 못 구했을 때: 구간 안에서 글자 수만큼 나눠 대략 맞춰요."""
    ws = text.split()
    if not ws: return []
    tot = sum(len(w) for w in ws) or 1; t = s0; out = []
    for w in ws:
        e = t + (s1 - s0) * len(w) / tot; out.append({'w': ' ' + w, 's': round(t, 3), 'e': round(e, 3)}); t = e
    return out

def child(jobs_file):
    """python 받아 적기(하위 실행). 파일 하나씩 끝날 때마다 바로 저장해요."""
    J = json.load(open(jobs_file, encoding='utf-8'))
    try: from faster_whisper import WhisperModel
    except ImportError: print("[필요] faster-whisper 가 없어요. 'python -m pip install faster-whisper==1.2.1' 를 실행한 뒤 다시 해 주세요. (더 쉬운 방법: 단동샘 편집기를 켜 두고 다시 실행)", flush=True); sys.exit(3)
    try: model = WhisperModel(J['model'], device='auto', compute_type='int8', cpu_threads=min(4, os.cpu_count() or 4))
    except Exception as e: print(f"[실패] 모델을 불러오지 못했어요 ({e}). 인터넷 연결을 확인하거나 --model small 로 해 보세요.", flush=True); sys.exit(3)
    for jb in J['jobs']:
        f, outp, words = jb['f'], jb['out'], jb['words']
        # 말 없는 구간은 걸러요(기본): 조용한 곳에서 없는 말을 지어내는 것을 막아요. 시각은 원본 기준 그대로예요.
        segs, info = model.transcribe(f, language=J['lang'], word_timestamps=words, vad_filter=J['vad'], condition_on_previous_text=False)
        out = {'file': os.path.basename(f), 'src': stamp(f), 'duration': round(info.duration, 3), 'segments': []}
        if not words: out['wordsGuessed'] = True
        print(f'== {os.path.basename(f)}' + ('' if words else ' (낱말 시각은 대략)'), flush=True)
        for s in segs:
            t = s.text.strip()
            ws = [{'w': w.word, 's': round(w.start, 3), 'e': round(w.end, 3)} for w in (s.words or [])] if words else guess_words(t, s.start, s.end)
            out['segments'].append({'start': round(s.start, 3), 'end': round(s.end, 3), 'text': t, 'words': ws})
            print(f"{s.start:7.2f}-{s.end:7.2f}  {t}", flush=True)
        d = os.path.dirname(os.path.abspath(outp)); os.makedirs(d, exist_ok=True)
        with open(outp, 'w', encoding='utf-8') as fo: json.dump(out, fo, ensure_ascii=False, indent=1)
        print(f"저장: {outp}  (구간 {len(out['segments'])}개)\n", flush=True)

def run_python(jobs, a):
    """faster-whisper 를 하위 실행으로 돌려요. 튕기면(프로그램 오류) 그 파일은 낱말 시각 없이 한 번 더, 또 튕기면 건너뛰어요."""
    pending = [{'f': f, 'out': o, 'words': True} for f, o in jobs]; failed = []
    while pending:
        tf = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8')
        json.dump({'model': a.model, 'lang': a.lang, 'vad': not a.no_vad, 'jobs': pending}, tf, ensure_ascii=False); tf.close()
        try: rc = subprocess.run([sys.executable, '-X', 'utf8', os.path.abspath(__file__), '--_child', tf.name]).returncode
        finally:
            try: os.unlink(tf.name)
            except Exception: pass
        if rc == 3: sys.exit(1)   # 설치·모델 문제: 안내는 위에 나왔어요
        pending = [p for p in pending if not done_before(p['f'], p['out'])]
        if not pending: break
        if rc == 0: failed += [p['f'] for p in pending]; break
        p = pending[0]
        if p['words']:
            print(f"[알림] '{os.path.basename(p['f'])}' 받아 적다가 python이 멈췄어요(코드 {rc}). 낱말 시각 없이 한 번 더 해 볼게요.", flush=True); p['words'] = False
        else:
            print(f"[실패] '{os.path.basename(p['f'])}' 은(는) 받아 적지 못했어요.", flush=True); failed.append(p['f']); pending.pop(0)
    if failed:
        sys.exit('[실패] 받아 적지 못한 파일: ' + ', '.join(os.path.basename(f) for f in failed) +
                 ' → 다시 돌리거나 나눠서 돌리지 말고, 사용자에게 "단동샘 편집기에서 🎤 받아 적기를 눌러 주세요"라고 알린 뒤 기다리세요.')

def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--_child': return child(sys.argv[2])
    ap = argparse.ArgumentParser(); ap.add_argument('files', nargs='+'); ap.add_argument('--out'); ap.add_argument('--out-dir')
    ap.add_argument('--model', default='large-v3-turbo'); ap.add_argument('--lang', default='ko')
    ap.add_argument('--vad', action='store_true', help='(예전 옵션, 이제 기본으로 켜져 있어요)'); ap.add_argument('--no-vad', action='store_true')
    ap.add_argument('--force', action='store_true'); ap.add_argument('--no-editor', action='store_true', help='편집기에게 맡기지 않고 python으로만')
    a = ap.parse_args()
    if len(a.files) > 1 and not a.out_dir: sys.exit('[안내] 파일이 여러 개면 --out-dir 로 저장할 폴더를 정해 주세요.')
    jobs = []
    for f in a.files:
        out = a.out if (len(a.files) == 1 and a.out) else os.path.join(a.out_dir or '.', os.path.basename(f) + '.words.json')
        if not a.force and done_before(f, out): print(f'이미 받아 적었어요 → {out} (다시 하려면 --force)'); continue
        if not a.force and from_editor(f, out): continue
        jobs.append((f, out))
    if not jobs: return
    if not a.force and not a.no_editor:
        for folder in sorted({os.path.dirname(os.path.abspath(f)) for f, _ in jobs}):
            if ask_editor(folder): jobs = [(f, o) for f, o in jobs if not from_editor(f, o)]
        if not jobs: return
    run_python(jobs, a)
main()
