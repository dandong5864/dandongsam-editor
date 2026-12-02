# -*- coding: utf-8 -*-
"""넣은 확대(zoom)·도형(shape)이 화면의 맞는 곳에 있는지 그림으로 확인해요.
사용: python marks.py "<작업 폴더>/결과/<이름>.dsp" [--width 480] [--out 폴더]
.dsp 의 확대·도형마다 그 시각의 화면을 뽑아 위치를 그려 줘요(9칸씩 한 장).
  - 도형: 빨간 네모 = 도형이 들어가는 자리, 노란 점 = 손가락·화살표가 가리키는 끝
  - 확대: 초록 네모 = 확대했을 때 화면에 남는 부분
칸 왼쪽 위 글자는 '번호 id 종류'. 가리키려던 버튼·글자와 어긋난 것은 x·y·w·h 를 고치거나 지워요.
작업 폴더에는 아무것도 만들지 않아요(임시 폴더에 저장)."""
import sys, os, json, argparse, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import need, info

RATIO = {'16:9': 16 / 9, '9:16': 9 / 16, '1:1': 1.0, '4:3': 4 / 3}


def tip(sh, x, y, w, h, rot):   # 손가락·화살표·포인터가 가리키는 끝 (회전 전 기준)
    import math
    if sh in ('hand', 'handclick'): dx, dy = -0.07 * w, -0.45 * h
    elif sh == 'pointer': dx, dy = -0.5 * w, -0.5 * h
    elif sh == 'arrow': dx, dy = 0.5 * w, 0
    else: return None
    r = math.radians(rot or 0)
    return x + dx * math.cos(r) - dy * math.sin(r), y + dx * math.sin(r) + dy * math.cos(r)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dsp'); ap.add_argument('--width', type=int, default=480); ap.add_argument('--out'); a = ap.parse_args()
    j = json.loads(open(a.dsp, 'rb').read().decode('utf-8-sig')); d = j.get('data') or j
    folder = os.path.dirname(os.path.abspath(a.dsp)); job = os.path.dirname(folder) if os.path.basename(folder) == '결과' else folder
    media = d.get('media') or {}
    if isinstance(media, list): media = {(m.get('id') if isinstance(m, dict) else None) or f'#{i}': m for i, m in enumerate(media)}
    def mpath(mid):
        m = media.get(mid); nm = m.get('name') if isinstance(m, dict) else m
        if not nm: return None
        for base in (job, folder):
            p = os.path.join(base, nm)
            if os.path.exists(p): return p
        return None
    segs, t = [], 0.0   # (시작, 끝, 파일, in, speed)
    for c in d.get('clips') or []:
        if isinstance(c.get('mg'), dict): t += float(c.get('dur') or 0); continue
        sp = float(c.get('speed', 1) or 1); ln = (float(c.get('out', 0)) - float(c.get('in', 0))) / sp
        segs.append((t, t + ln, mpath(c.get('mediaId')), float(c.get('in', 0)), sp)); t += ln
    marks = sorted([x for x in d.get('texts') or [] if x.get('kind') in ('shape', 'zoom')], key=lambda x: float(x.get('start', 0)))
    if not marks: print('확대·도형이 하나도 없어요'); return
    first = next((s[2] for s in segs if s[2]), None)
    R = RATIO.get(d.get('canvas'))
    if not R and first:
        inf = info(first); R = (inf.get('width') or 16) / (inf.get('height') or 9)
    R = R or 16 / 9
    W = a.width; H = int(round(W / R / 2) * 2)
    ff = need('ffmpeg'); tmp = tempfile.mkdtemp(prefix='dds_marks_'); outdir = a.out or tmp; os.makedirs(outdir, exist_ok=True)
    parts, notes = [], []
    for n, x in enumerate(marks, 1):
        s0, e0 = float(x.get('start', 0)), float(x.get('end', 0)); tm = s0 + min(0.6, max(0.0, (e0 - s0) / 2))
        seg = next((s for s in segs if s[0] <= tm < s[1]), None)
        kind = x.get('kind'); lab = f"{n} {x.get('id')} {x.get('shape') if kind == 'shape' else 'zoom'}"
        p = os.path.join(tmp, f'{n:03d}.jpg')
        fit = f'scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black'
        dr = []
        if kind == 'shape':
            cx, cy = float(x.get('x', 50)) / 100 * W, float(x.get('y', 50)) / 100 * H
            w, h = float(x.get('w', 20)) / 100 * W, float(x.get('h', 20)) / 100 * W   # w·h 는 화면 너비 기준 %
            dr.append(f'drawbox=x={cx - w / 2:.0f}:y={cy - h / 2:.0f}:w={max(4, w):.0f}:h={max(4, h):.0f}:color=red@0.9:t=3')
            tp = tip(x.get('shape'), cx, cy, w, h, x.get('rot'))
            if tp: dr.append(f'drawbox=x={tp[0] - 5:.0f}:y={tp[1] - 5:.0f}:w=10:h=10:color=yellow@1:t=fill')
        else:
            sc = max(1.05, float(x.get('scale', 150)) / 100); cx, cy = float(x.get('x', 50)) / 100 * W, float(x.get('y', 50)) / 100 * H
            zw, zh = W / sc, H / sc; zx = min(max(0, cx - zw / 2), W - zw); zy = min(max(0, cy - zh / 2), H - zh)
            dr.append(f'drawbox=x={zx:.0f}:y={zy:.0f}:w={zw:.0f}:h={zh:.0f}:color=lime@0.9:t=3')
        txt = f"drawtext=text='{lab.replace(chr(39), '')}  {tm:.1f}s':x=6:y=6:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.7"
        src = ['-f', 'lavfi', '-i', f'color=c=gray:s={W}x{H}'] if not (seg and seg[2]) else ['-ss', f'{seg[3] + (tm - seg[0]) * seg[4]:.3f}', '-i', seg[2]]
        base = ([fit] if seg and seg[2] else []) + dr
        r = subprocess.run([ff, '-v', 'error', '-y', *src, '-frames:v', '1', '-vf', ','.join(base + [txt]), p], capture_output=True)
        if r.returncode != 0: subprocess.run([ff, '-v', 'error', '-y', *src, '-frames:v', '1', '-vf', ','.join(base) or 'null', p], capture_output=True)
        if os.path.exists(p): parts.append(p); notes.append(lab)
    sheets = []
    for k in range(0, len(parts), 9):
        grp = parts[k:k + 9]; cols = min(3, len(grp)); rows = (len(grp) + cols - 1) // cols
        lst = os.path.join(tmp, f'list{k}.txt')
        with open(lst, 'w', encoding='utf-8') as f:
            for p in grp: f.write("file '" + p.replace(chr(92), '/').replace("'", "'\\''") + "'\n")
        out = os.path.join(outdir, f'확인_{k // 9 + 1}.jpg')
        subprocess.run([ff, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-vf', f'tile={cols}x{rows}', '-frames:v', '1', out], check=True)
        sheets.append(out)
    for i, nt in enumerate(notes, 1): print(f'  칸 {i}: {nt}')
    for s in sheets: print('그림 →', s)
    print('빨간 네모·노란 점이 가리킬 버튼·글자 위에 있는지, 초록 네모 안에 봐야 할 곳이 다 들어가는지 보고 어긋난 것은 고치거나 지우세요.')


main()
