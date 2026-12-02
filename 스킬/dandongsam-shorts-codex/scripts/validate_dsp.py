# -*- coding: utf-8 -*-
"""만든 .dsp 를 편집기에서 열기 전에 검사해요. 사용: python validate_dsp.py <파일.dsp> [--folder 영상폴더] [--settings 편집설정.json]
오류(✗)가 있으면 종료코드 1."""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import info, nfc

FONTS = {'Cafe24 Ssurround', 'Cafe24 Dangdanghae', 'Cafe24 Danjunghae', 'Cafe24 Dongdong', 'Cafe24 Ohsquare', 'Cafe24 Syongsyong',
         'Cafe24 Supermagic OTF Bold', 'Kyobo Handwriting 2019', 'Ownglyph PDH Regular', 'omyu pretty', 'AndongKaturi',
         'Ownglyph yuntaeng Regular', 'insungit Cutelively jisu', 'KCC-Chassam', 'Single Day',
         'NanumMyeongjo', 'NanumMyeongjo Bold', 'NanumMyeongjo ExtraBold', 'Black Han Sans', 'Do Hyeon'}


MG_KEYS = ('type', 'tpl', 'style', 'title', 'items', 'at', 'text', 'value', 'label', 'from', 'left', 'right', 'win', 'clear', 'html')
def mg_lift(x, is_clip=False):   # 편집기처럼 mg 묶음 없이 바로 적은 것({"kind":"mg","type":"steps",...})도 알아들어요
    if not isinstance(x, dict) or isinstance(x.get('mg'), dict): return
    if isinstance(x.get('mg'), str): x['mg'] = {'html': x['mg']} if x['mg'].lower().endswith(('.html', '.htm')) else {'type': x['mg']}; return
    if x.get('kind') in ('mg', 'motion') or (is_clip and x.get('type') == 'mg'):
        if not is_clip: x['kind'] = 'mg'
        x['mg'] = {k: x[k] for k in MG_KEYS if k in x and not (is_clip and k == 'type' and x[k] == 'mg')}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dsp'); ap.add_argument('--folder'); ap.add_argument('--settings'); a = ap.parse_args()
    err, warn = [], []
    raw = open(a.dsp, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'): warn.append('파일 맨 앞에 BOM 이 있어요 (UTF-8 BOM 없이 저장하세요)')
    try: j = json.loads(raw.decode('utf-8-sig'))
    except Exception as e: sys.exit(f'✗ JSON 형식이 아니에요: {e}')
    d = j.get('data') or j
    folder = a.folder or os.path.dirname(os.path.abspath(a.dsp))
    if not a.folder and os.path.basename(folder) == '결과': folder = os.path.dirname(folder)
    settings = None
    sp = a.settings or os.path.join(folder, '편집설정.json')
    if os.path.exists(sp): settings = json.load(open(sp, encoding='utf-8-sig'))
    media, clips, audio, texts = d.get('media') or {}, d.get('clips') or [], d.get('audio') or [], d.get('texts') or []
    if isinstance(media, list): media = {(m.get('id') if isinstance(m, dict) else None) or f'#{i}': m for i, m in enumerate(media)}   # 목록 모양도 받아요
    fonts = set(FONTS) | {(settings or {}).get(k, {}).get('font') for k in ('subtitle', 'title') if isinstance((settings or {}).get(k), dict)}   # 사용자가 고른 글꼴도 인정
    ids = [x.get('id') for x in clips + audio + texts]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup: err.append(f'id 중복: {sorted(map(str, dup))}')
    present = {nfc(f) for f in os.listdir(folder)} if os.path.isdir(folder) else set()
    dur, vert = {}, {}
    for k, m in media.items():
        nm = m.get('name') if isinstance(m, dict) else m
        if not nm: err.append(f'media {k}: 이름이 없어요'); continue
        p = os.path.join(folder, nm)
        if not os.path.exists(p):
            near = [f for f in present if f.lower() == nfc(nm).lower()]
            err.append(f'media {k}: 폴더에 "{nm}" 파일이 없어요' + (f' (대소문자만 다른 파일: {near[0]})' if near else ' (이름·확장자·공백·괄호까지 똑같아야 해요)')); continue
        try: inf = info(p); dur[k] = inf['duration']; vert[k] = bool(inf.get('ratio') and inf['ratio'] < 1)
        except Exception as e: err.append(f'media {k}: 열 수 없어요 ({e})')
    for c in clips: mg_lift(c, True)
    for x in texts: mg_lift(x)
    for x in clips:   # 모션그래픽 조각(mg)은 편집기가 영상으로 만들어요 → 길이(dur)만 확인
        if isinstance(x.get('mg'), dict):
            if not float(x.get('dur', 0) or 0) > 0: err.append(f"{x.get('id')}: 모션그래픽 조각에 dur(초)가 없어요")
            x['in'], x['out'] = 0, float(x.get('dur', 0) or 0)
    for x in [c for c in clips if not isinstance(c.get('mg'), dict)] + audio:
        k = x.get('mediaId')
        if k not in media: err.append(f"{x.get('id')}: mediaId '{k}' 가 media 에 없어요"); continue
        i, o = float(x.get('in', 0)), float(x.get('out', 0))
        if not i < o: err.append(f"{x.get('id')}: in < out 이어야 해요 ({i}, {o})")
        if k in dur and o > dur[k] + 0.05: err.append(f"{x.get('id')}: out {o} 이 원본 길이 {dur[k]} 보다 길어요")
    for x in texts:
        if not float(x.get('start', 0)) < float(x.get('end', 0)): err.append(f"{x.get('id')}: start < end 이어야 해요")
        if x.get('kind') == 'mg' and not isinstance(x.get('mg'), dict): err.append(f"{x.get('id')}: kind mg 에는 mg 설계도가 있어야 해요")
        if x.get('kind') in ('sub', 'text') and x.get('font') not in fonts: warn.append(f"{x.get('id')}: 글꼴 '{x.get('font')}' 은 목록에 없어요")
    if d.get('canvas') not in ('16:9', '9:16', 'original', '1:1', '4:3'): err.append(f"canvas 값이 이상해요: {d.get('canvas')}")
    vt = sum((float(c['out']) - float(c['in'])) / (float(c.get('speed', 1)) or 1) for c in clips if 'out' in c and 'in' in c)
    ae = max([float(x.get('start', 0)) + float(x['out']) - float(x['in']) for x in audio if 'out' in x and 'in' in x] or [0])
    se = max([float(t['end']) for t in texts if t.get('kind') == 'sub'] or [0])
    print(f'영상 조각 합계 {vt:.2f}초 · 더빙 끝 {ae:.2f}초 · 마지막 자막 끝 {se:.2f}초 · 영상 {len(clips)}컷 · 더빙 {len(audio)}조각 · 자막 {sum(1 for t in texts if t.get("kind") == "sub")}줄')
    if audio and abs(vt - ae) > 0.3: warn.append(f'영상 합계({vt:.2f})와 더빙 끝({ae:.2f})이 달라요')
    if se > max(vt, ae) + 0.3: warn.append('자막이 영상보다 길어요')
    def overlaps(kind, gap=0.0):   # 같은 종류끼리 시간이 겹치는 곳
        L = sorted((float(t.get('start', 0)), float(t.get('end', 0)), t.get('id')) for t in texts if t.get('kind') == kind and int(t.get('lane') or 0) == 0)
        return [(L[i][2], L[i + 1][2]) for i in range(len(L) - 1) if L[i + 1][0] < L[i][1] - gap]
    ov = overlaps('sub', 0.05)
    if ov: warn.append(f'자막 {len(ov)}곳이 시간이 겹쳐요 (예: {ov[0][0]} 과 {ov[0][1]})')
    oz = overlaps('zoom')
    if oz: warn.append(f'확대(zoom) {len(oz)}곳이 겹쳐요 (예: {oz[0][0]} 과 {oz[0][1]})')
    short = [t['id'] for t in texts if t.get('kind') == 'sub' and float(t.get('end', 0)) - float(t.get('start', 0)) < 0.3]
    if short: warn.append(f'0.3초보다 짧은 자막 {len(short)}줄 (예: {short[0]})')
    import re as _re; from difflib import SequenceMatcher as _SM
    SB = sorted((t for t in texts if t.get('kind') == 'sub'), key=lambda t: float(t.get('start', 0)))
    nm = [_re.sub(r'[^\w]', '', str(t.get('text', ''))) for t in SB]
    dup = [(SB[i]['id'], SB[j]['id']) for i in range(len(SB)) for j in range(i + 1, min(i + 3, len(SB)))
           if len(nm[i]) >= 4 and len(nm[j]) >= 4 and (nm[i] == nm[j] or _SM(None, nm[i], nm[j]).ratio() >= 0.8)]
    if dup: warn.append(f'같은 말이 반복된 자막 {len(dup)}곳 (예: {dup[0][0]} 과 {dup[0][1]}) → 다시 말한 앞부분을 잘랐는지 확인 (repeats.py --pieces)')
    if audio and any(not c.get('mute') and c.get('vol', 100) > 0 for c in clips): warn.append('더빙이 있는데 영상 조각의 소리가 켜져 있어요 (mute: true, vol: 0 권장)')
    if d.get('canvas') == '16:9' and (settings or {}).get('portrait', 'rot90') != 'keep':
        miss = [c['id'] for c in clips if vert.get(c.get('mediaId')) and int(c.get('rot') or 0) % 360 not in (90, 270)]
        if miss: warn.append(f"세로로 찍은 영상 {len(miss)}컷이 가로 캔버스에서 안 돌려졌어요 (rot 90 또는 270 필요, 예: {miss[0]})")
    if settings:
        if settings.get('canvas') and d.get('canvas') != settings['canvas']: warn.append(f"canvas 가 편집설정({settings['canvas']})과 달라요")
        if settings.get('tpl') != d.get('tpl'): warn.append('tpl 이 편집설정.json 과 달라요 (fitMid 포함 그대로 복사)')
        ss = settings.get('subtitle') or {}
        bad = [t['id'] for t in texts if t.get('kind') == 'sub' and any(t.get(k) != v for k, v in ss.items() if k != 'kind')]
        if bad: warn.append(f'자막 {len(bad)}줄이 편집설정의 자막 스타일과 달라요 (예: {bad[0]})')
        if settings.get('title') and not any(t.get('kind') == 'text' for t in texts): warn.append('편집설정에 제목이 있는데 제목 글자(kind: text)가 없어요')
        if settings.get('genre') == 'overseas':   # 해외 영상 요약: 원본은 짧게
            long_ = [c['id'] for c in clips if (float(c.get('out', 0)) - float(c.get('in', 0))) / (float(c.get('speed', 1)) or 1) > 6.05]
            if long_: warn.append(f'원본 조각이 길어요: 6초 넘는 조각 {len(long_)}개 (예: {long_[0]}) → 2~4초로 나눠 주세요')
            for k in {c.get('mediaId') for c in clips}:
                used = sum(float(c.get('out', 0)) - float(c.get('in', 0)) for c in clips if c.get('mediaId') == k)
                if dur.get(k) and used > dur[k] * 0.3 + 0.05: warn.append(f'원본 {k} 를 {used:.1f}초 썼어요 (원본 {dur[k]:.1f}초의 30% 넘음)')
            run, worst = 0, 0
            for c in clips:
                run = run + 1 if c.get('mediaId') in dur else 0; worst = max(worst, run)
            if worst > 3 and not any(t.get('kind') in ('text', 'zoom', 'shape') for t in texts): warn.append('원본 조각만 이어져 있어요 (해설 글자·확대·도형을 사이사이 넣어 주세요)')
    # 강의·화면 녹화: 확대와 눌러야 할 곳 표시(손가락·화살표·테두리)를 빠뜨리지 않았는지
    total = 0.0
    for c in clips:
        try: total += float(c['dur']) if isinstance(c.get('mg'), dict) else (float(c.get('out', 0)) - float(c.get('in', 0))) / (float(c.get('speed', 1)) or 1)
        except Exception: pass
    nz = sum(1 for t in texts if t.get('kind') == 'zoom'); ns = sum(1 for t in texts if t.get('kind') == 'shape')
    lect = bool(settings and (settings.get('lecture') or settings.get('genre') == 'lecture'))
    if lect and total > 20:
        if nz == 0: err.append('강의·화면 녹화인데 확대(zoom)가 하나도 없어요 → 작은 글씨·버튼·결과를 봐야 하는 곳을 확대해 주세요')
        elif nz < int(total // 60): warn.append(f'확대가 {nz}개뿐이에요 ({total / 60:.1f}분 영상, 1분에 1개 이상이 기본)')
        if ns == 0: err.append('강의·화면 녹화인데 눌러야 할 곳 표시(손가락 hand·handclick, 화살표 arrow, 테두리 rect·ellipse)가 하나도 없어요')
        elif ns < int(total // 60) * 2: warn.append(f'표시 도형이 {ns}개뿐이에요 ({total / 60:.1f}분 영상, 1분에 2개 이상이 기본)')
    elif total > 30 and nz + ns == 0: warn.append('확대·도형이 하나도 없어요 (화면 녹화 영상이면 확대와 손가락·화살표 표시를 넣어 주세요)')
    stray = [f for f in present if f.lower().endswith(('.mp4', '.mov', '.wav', '.mp3', '.m4a', '.mkv')) and f not in {nfc((m.get('name') if isinstance(m, dict) else m) or '') for m in media.values()}]
    if stray: print('참고: 프로젝트에서 안 쓰는 파일이 폴더에 있어요 →', ', '.join(sorted(stray)[:6]))
    for w in warn: print('△', w)
    for e in err: print('✗', e)
    print('결과:', '문제 없음 ✓' if not err and not warn else f'오류 {len(err)} · 주의 {len(warn)}')
    sys.exit(1 if err else 0)
main()
