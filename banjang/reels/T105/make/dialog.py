"""특가반장 커플 대화 릴스 합성. python3 dialog.py <spec.json> [--audio]
spec: lines[{who:f|m, wav, gap(앞 쉼 초), subs[[글, 비중?]]}], cuts[{line, sub, src, ss,px,py,z0,z1,warm,ai}], price{line,sub,big,small}, title[[글,크기,y]], speed, bgm, bgm_below, out
첫 3초는 대화로 시작하고, 여자 자막은 흰색, 남자 자막은 노란색."""
import json, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
S = json.load(open(sys.argv[1])); W, H, FPS, SR = 1080, 1920, 30, 44100
O = Path(S['out']); O.mkdir(parents=True, exist_ok=True); F = Path('/home/user/jupjup-cards/fonts')
def ff(*a, **k): return subprocess.run(['ffmpeg', '-y', '-hide_banner', '-nostats', '-nostdin', *map(str, a)], capture_output=True, check=True, timeout=120, **k)
def lufs(f): return float(ff('-i', f, '-af', 'ebur128', '-f', 'null', '-').stderr.decode().split('I:')[-1].split('LUFS')[0])
def load(f, sp):
    x = np.frombuffer(ff('-i', f, '-af', f'atempo={sp},highpass=f=80', '-ac', '1', '-ar', SR, '-f', 'f32le', '-').stdout, '<f4').copy()
    h = SR // 100; r = np.sqrt((x[:len(x) // h * h].reshape(-1, h) ** 2).mean(1)); on = np.where(r > max(.006, r.max() * .04))[0]
    x = x[max(0, on[0] - 3) * h:(on[-1] + 6) * h]; h2 = SR // 100; r = np.sqrt((x[:len(x) // h2 * h2].reshape(-1, h2) ** 2).mean(1)); q = r < .008; keep = np.ones(len(x), bool); i = 0
    while i < len(q):                                             # 줄 안의 긴 쉼은 0.16초까지만
        j = i
        while j < len(q) and q[j]: j += 1
        if j - i > 16: keep[(i + 8) * h2:(j - 8) * h2] = False
        i = max(j, i + 1)
    x = x[keep]; v = r[r > .02]; return x * (.12 / (np.sqrt((v ** 2).mean()) + 1e-6))   # 두 목소리 크기 맞춤
t = 0; V = []; subs = []; at = {}
for li, l in enumerate(S['lines']):
    x = load(l['wav'], l.get('speed', S.get('speed', 1.1))); t += l.get('gap', .05); V.append((t, x)); d = len(x) / SR
    ws = [s[1] if len(s) > 1 else len(s[0].replace(' ', '')) for s in l['subs']]; a = t
    for si, (s, w) in enumerate(zip(l['subs'], ws)): at[li, si] = a; subs.append((round(a * FPS), s[0], l['who'], (li, si))); a += d * w / sum(ws)
    t += d
total = round((t + S.get('tail', .5)) * FPS) / FPS; N = round(total * FPS); subs[0] = (0, *subs[0][1:])
cuts = S['cuts']; B = [0] + [round((at[c['line'], c.get('sub', 0)] + c.get('off', 0)) * FPS) for c in cuts[1:]] + [N]
print('전체', total, '컷', [round((b - a) / FPS, 2) for a, b in zip(B, B[1:])]); print('자막', [(round(a / FPS, 2), s) for a, s, *_ in subs])
if '--audio' not in sys.argv:
    def frames(c, n):
        p = Path(c['src'])
        if p.suffix == '.jpg': im = Image.open(p).convert('RGB'); return (im for _ in range(n))
        sw, sh = map(int, subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', str(p)], capture_output=True, text=True).stdout.strip().split(',')[:2])
        raw = ff('-ss', c.get('ss', 0), '-i', p, '-vf', f"setpts=PTS*{c.get('slow', 1)},minterpolate=fps={FPS}:mi_mode=blend,tpad=stop_mode=clone:stop=-1", '-frames:v', n, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-').stdout
        return (Image.frombuffer('RGB', (sw, sh), raw[k * sw * sh * 3:(k + 1) * sw * sh * 3], 'raw', 'RGB', 0, 1) for k in range(n))
    def crop(im, px, py, z):
        k = min(im.width / W, im.height / H) / z; cw, ch = W * k, H * k; x0, y0 = max(0, (im.width - cw) * px), max(0, (im.height - ch) * py)
        im = im.resize((W, H), Image.BICUBIC, box=(x0, y0, min(im.width, x0 + cw), min(im.height, y0 + ch))); return im.filter(ImageFilter.UnsharpMask(2, 55, 2))
    LUT = [int(min(255, 255 * min(1, (v / 255) * a + b))) for a, b in ((1.05, .008), (1., .002), (.9, .004)) for v in range(256)]
    WL = [int(min(255, 255 * (v / 255) ** 1.12 * m)) for m in (1.03, .95, .85) for v in range(256)]
    font = lambda n, s: ImageFont.truetype(str(F / f'Pretendard-{n}.otf'), s)
    COL = {'f': (255, 255, 255, 255), 'm': (255, 222, 105, 255)}
    def text(draws, st=3, blur=8):
        sd = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(sd)
        for s, f, y, c in draws: d.text(((W - d.textlength(s, font=f)) / 2, y + 3), s, font=f, fill=(0, 0, 0, 190), stroke_width=st + 5, stroke_fill=(0, 0, 0, 190))
        im = sd.filter(ImageFilter.GaussianBlur(blur)); d = ImageDraw.Draw(im)
        for s, f, y, c in draws: d.text(((W - d.textlength(s, font=f)) / 2, y), s, font=f, fill=c, stroke_width=st, stroke_fill=(15, 12, 10, 255))
        return im
    title = text([(s, font('Black', z), y, COL['f'] if i != len(S['title']) - 1 else COL['m']) for i, (s, z, y) in enumerate(S['title'])], 4, 12)
    P = S['price']; subim = []
    for _, s, who, key in subs:
        if list(key) == [P['line'], P['sub']]: subim.append(text([(P['small'], font('Bold', 66), 800, COL['f']), (P['big'], font('Black', 196), 880, COL['f'])], 5, 16))
        else: subim.append(text([(s, font('Bold', 80), 1000, COL[who])]))
    base = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(base); d.text((W - 170, 250), '[광고]', font=font('Medium', 34), fill=(255, 255, 255, 215), stroke_width=2, stroke_fill=(0, 0, 0, 110))
    f = font('SemiBold', 34); s = '@sale_banjang'; d.text(((W - d.textlength(s, font=f)) / 2, 1290), s, font=f, fill=(255, 255, 255, 105))
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', str(O / 'silent.mp4')], stdin=subprocess.PIPE)
    k = 0; TF = S.get('title_frames', 4); cache = {}
    for ci, c in enumerate(cuts):
        n = B[ci + 1] - B[ci]
        for i, im in enumerate(frames(c, n)):
            e = i / max(1, n - 1); z0, z1 = c.get('z0', 1.), c.get('z1', 1.03); fr = ImageEnhance.Color(crop(im, c.get('px', .5), c.get('py', .5), z0 + (z1 - z0) * e)).enhance(c.get('sat', 1.)).point(LUT)
            if c.get('warm'): fr = fr.point(WL)
            if k == 2: b = fr.copy(); [b.paste(l, (0, 0), l) for l in (base, title)]; b.save(O / 'cover.jpg', quality=93)
            key = 'T' if k < TF else max(j for j, s in enumerate(subs) if s[0] <= k)
            if key not in cache: cache[key] = Image.alpha_composite(base, title if key == 'T' else subim[key])
            fr.paste(cache[key], (0, 0), cache[key]); p.stdin.write(fr.tobytes()); k += 1
    p.stdin.close(); p.wait()
A = np.zeros(int(total * SR) + SR, 'float32')
for a, x in V: i = int(a * SR); A[i:i + len(x)] += x
A = A[:int(total * SR)]; w = wave.open(str(O / 'sv.wav'), 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((A.clip(-1, 1) * 32767).astype('<i2').tobytes()); w.close()
VV, D = O / 'sv.wav', O / 'sd.wav'; g = 0; lv = lufs(VV)
def duck(g): ff('-ss', S.get('bgm_ss', 0), '-t', total, '-i', S['bgm'], '-i', VV, '-filter_complex', f'[0:a]aformat=channel_layouts=mono,volume={g:.2f}dB,aresample={SR}[b];[b][1:a]sidechaincompress=threshold=0.08:ratio=2:attack=20:release=300[d]', '-map', '[d]', '-t', total, D)
for _ in range(4): duck(g); g += lv - S.get('bgm_below', 9) - lufs(D)
duck(g); print('목소리', lv, '음악', lufs(D)); G = 0
ff('-i', VV, '-i', D, '-filter_complex', f'amix=inputs=2:duration=first:normalize=0,afade=t=out:st={total - .3:.2f}:d=0.3', O / 'mix.wav'); G = -14 - lufs(O / 'mix.wav')
for _ in range(3): ff('-i', O / 'mix.wav', '-af', f'volume={G:.2f}dB,alimiter=limit=0.82:level=false', '-ar', SR, O / 'final.wav'); G += -14 - lufs(O / 'final.wav')
ff('-i', O / 'silent.mp4', '-i', O / 'final.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', O / 'reel.mp4')
