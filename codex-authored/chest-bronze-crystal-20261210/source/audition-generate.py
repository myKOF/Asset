"""Five original chest-opening audition sounds. No recordings or sound libraries.

Python 3 + numpy/scipy. Deterministic modal synthesis, filtered noise and room taps.
This is an audition artifact, not a game runtime module. Time zero is lid opening,
after the game's existing 1.5-second shake. No shake or leading delay is baked in.
"""
from pathlib import Path
import hashlib
import html
import json
import math
import subprocess
import wave

import numpy as np
from scipy import signal
import imageio_ffmpeg

RATE = 48000
OUT = Path(__file__).resolve().parent
TAU = 2 * np.pi


class Scene:
    def __init__(self, seconds, seed):
        self.audio = np.zeros((round(seconds * RATE), 2), dtype=np.float64)
        self.rng = np.random.default_rng(seed)

    def add(self, sound, at, gain=1.0, pan=0.0):
        start = round(at * RATE)
        count = min(len(sound), len(self.audio) - start)
        if count <= 0:
            return
        stereo = np.array([np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)])
        self.audio[start:start + count] += sound[:count, None] * stereo * gain

    def modes(self, at, duration, frequencies, decays, gains, gain=1, pan=0):
        t = np.arange(round(duration * RATE)) / RATE
        y = np.zeros_like(t)
        for freq, decay, amp in zip(frequencies, decays, gains):
            y += amp * np.sin(TAU * freq * t) * np.exp(-t / decay)
        y *= np.minimum(t / 0.0008, 1) * np.minimum((duration - t) / 0.02, 1)
        self.add(y, at, gain, pan)

    def noise(self, at, duration, low, high, gain, decay, pan=0, swell=False):
        t = np.arange(round(duration * RATE)) / RATE
        y = self.rng.normal(size=len(t))
        sos = signal.butter(2, [low, high], btype='bandpass', fs=RATE, output='sos')
        y = signal.sosfilt(sos, y)
        y /= max(np.std(y), 1e-9)
        envelope = np.exp(-t / decay) * np.minimum(t / 0.004, 1)
        if swell:
            envelope *= np.sin(np.pi * t / duration) ** 1.4
        envelope *= np.minimum((duration - t) / 0.04, 1)
        self.add(y * envelope, at, gain, pan)

    def latch(self, at=0, gain=0.4, pitch=1):
        self.noise(at, 0.055, 1300, 11500, gain * 0.35, 0.006)
        self.modes(at, .16, np.array([1250, 2180, 3610, 5220]) * pitch,
                   [.016, .027, .015, .01], [1, .5, .25, .08], gain)
        self.modes(at + .026, .14, np.array([810, 1660, 3070]) * pitch,
                   [.02, .028, .014], [1, .4, .18], gain * .55, -.08)

    def wood(self, at, gain=.6, pitch=1):
        self.modes(at, .4, np.array([104, 177, 291, 477, 823]) * pitch,
                   [.035, .047, .038, .025, .014], [1, .78, .52, .27, .1], gain)
        self.noise(at, .09, 180, 4200, gain * .35, .016)

    def hinge(self, at, duration=.27, gain=.13, pitch=1, pan=0):
        t = np.arange(round(duration * RATE)) / RATE
        grain = self.rng.normal(size=len(t))
        grain = signal.sosfilt(signal.butter(2, [180, 2900], 'bandpass', fs=RATE, output='sos'), grain)
        mod = (.45 + .55 * np.sin(TAU * (34 * t + 40 * t ** 2)) ** 6)
        freq = pitch * (190 + 72 * np.sin(np.pi * t / duration) + 8 * np.sin(TAU * 39 * t))
        phase = np.cumsum(freq) * TAU / RATE
        friction = .65 * grain + .11 * np.sin(phase) + .06 * np.sin(2.12 * phase)
        env = np.sin(np.pi * t / duration) ** .7
        self.add(friction * mod * env, at, gain, pan)

    def bell(self, at, freq, gain, duration=.8, pan=0, crystal=False):
        ratios = [1, 2, 3.01, 4.21] if crystal else [1, 2.76, 5.4]
        self.modes(at, duration, np.array(ratios) * freq,
                   [.24, .13, .075, .045][:len(ratios)],
                   [1, .27, .09, .03][:len(ratios)], gain, pan)

    def coin(self, at, gain, pitch, pan):
        self.modes(at, .38, np.array([2070, 3120, 4710, 6990]) * pitch,
                   [.045, .07, .035, .017], [1, .4, .22, .07], gain, pan)
        self.noise(at, .021, 2400, 10500, gain * .27, .004, pan)

    def bloom(self, at, duration, freqs, gain, pan=0):
        t = np.arange(round(duration * RATE)) / RATE
        y = np.zeros_like(t)
        for i, freq in enumerate(freqs):
            # Gently detuned sine partials, no external oscillator presets.
            y += (np.sin(TAU * freq * t + .018 * np.sin(TAU * 4.2 * t)) +
                  .25 * np.sin(TAU * freq * 2.002 * t)) / (1 + i * .5)
        env = (1 - np.exp(-t / .035)) * np.exp(-t / .34)
        env *= np.minimum((duration - t) / .15, 1)
        self.add(y * env, at, gain, pan)

    def room(self, amount=.1, decay=.2):
        dry = self.audio.copy()
        # Finite, filtered stereo early reflections; never feed a tap into itself.
        wet = signal.sosfilt(signal.butter(1, 5800, fs=RATE, output='sos'), dry, axis=0)
        for i, seconds in enumerate([.019, .031, .047, .067, .089, .127, .173, .229, .301]):
            offset = round(seconds * RATE)
            tap = wet[:-offset, ::-1] if i % 2 else wet[:-offset]
            self.audio[offset:] += tap * amount * np.exp(-seconds / decay)

    def finish(self):
        y = signal.sosfilt(signal.butter(2, 42, btype='highpass', fs=RATE, output='sos'), self.audio, axis=0)
        y = signal.sosfilt(signal.butter(2, 14500, fs=RATE, output='sos'), y, axis=0)
        # Smooth bus saturation before loudness matching, not hard clipping.
        y = np.tanh(y * 1.15) / 1.15
        win = round(.4 * RATE)
        mono_energy = (y ** 2).mean(axis=1)
        cumulative = np.r_[0, np.cumsum(mono_energy)]
        rms400 = np.sqrt(np.max((cumulative[win:] - cumulative[:-win]) / win))
        gain = min(10 ** (-19 / 20) / max(rms400, 1e-9),
                   10 ** (-2 / 20) / max(abs(y).max(), 1e-9))
        y *= gain
        fade_in, fade_out = round(.0008 * RATE), round(.09 * RATE)
        y[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
        y[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
        y[0] = y[-1] = 0
        return y


def make_sounds():
    a = Scene(1.35, 121001)
    a.latch(gain=.32, pitch=.85)
    a.wood(.047, .67)
    a.hinge(.04, .22, .65)
    a.wood(.195, .16, 1.38)
    a.bell(.23, 1174.66, .105, .7, -.12)
    a.bell(.32, 1567.98, .07, .7, .12)
    a.room(.085, .15)

    b = Scene(1.70, 121002)
    b.latch(gain=.34, pitch=1.1)
    b.wood(.04, .49, 1.2)
    b.hinge(.03, .16, .35, 1.25)
    b.noise(.075, .24, 1300, 6200, .07, .16, swell=True)
    for i in range(24):
        at = .105 + .90 * (i / 23) ** 1.5 + b.rng.uniform(-.007, .007)
        gain = .135 * np.exp(-i / 18) * b.rng.uniform(.65, 1.15)
        b.coin(at, gain, b.rng.uniform(.7, 1.35), b.rng.uniform(-.52, .52))
    b.room(.10, .19)

    c = Scene(1.85, 121003)
    c.latch(gain=.19, pitch=1.25)
    c.wood(.04, .28, 1.35)
    c.noise(.035, .42, 650, 9200, .065, .25, swell=True)
    c.bloom(.06, 1.4, [523.25, 783.99, 1046.5], .12)
    for i, freq in enumerate([1046.5, 1318.51, 1567.98, 2093, 2637.02]):
        c.bell(.09 + i * .063, freq, .135 * .85 ** i, 1.2, -.33 + i * .165, True)
    c.room(.16, .34)

    d = Scene(1.65, 121004)
    d.latch(gain=.40, pitch=.52)
    d.wood(.038, .62, .68)
    d.modes(.045, .65, [59, 93, 138, 247], [.14, .1, .06, .04], [.5, 1, .43, .21], .44)
    d.hinge(.025, .36, .80, .64)
    d.noise(.06, .35, 90, 1700, .16, .12, swell=True)
    d.modes(.22, .9, [392, 588, 1060, 1720], [.22, .17, .09, .045], [1, .35, .15, .04], .135)
    d.bell(.315, 783.99, .065, .9, .15)
    d.room(.16, .28)

    e = Scene(2.10, 121005)
    e.latch(gain=.3)
    e.wood(.035, .56, .93)
    e.hinge(.022, .17, .34)
    e.noise(.025, .42, 250, 8500, .11, .23, swell=True)
    e.bloom(.07, 1.65, [261.63, 392, 523.25, 659.25, 783.99], .14)
    for i, freq in enumerate([783.99, 1046.5, 1318.51, 1567.98]):
        e.bell(.085 + i * .055, freq, .14 * .86 ** i, 1.25, -.3 + i * .2, True)
    for i in range(8):
        e.coin(.22 + i * .067, .043 * .87 ** i, e.rng.uniform(.75, 1.2), e.rng.uniform(-.5, .5))
    e.bell(.57, 2093, .055, 1.2, .15, True)
    e.room(.18, .4)
    return [a, b, c, d, e]


DEFS = [
    ('01-wooden-latch', '木箱機關', '清脆解鎖、木蓋開啟，尾端輕微亮音。'),
    ('02-gold-cascade', '金幣湧出', '開蓋後接一串金幣碰撞，財寶感明顯。'),
    ('03-crystal-magic', '魔法水晶', '柔和開蓋、空氣感與向上閃耀的水晶聲。'),
    ('04-ancient-vault', '厚重寶庫', '低沉箱體、鐵製機關與較厚實的共鳴。'),
    ('05-grand-reward', '華麗獎勵', '開蓋衝擊、明亮和聲及少量金幣，尾韻較飽滿。'),
]


def write_wav(path, samples):
    pcm = np.rint(np.clip(samples, -.999, .999) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(pcm.tobytes())


def run_ffmpeg(*args):
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-nostdin', '-y', *args],
                            capture_output=True, text=True, check=True)
    return result.stderr


def normalize_audition(path):
    text = run_ffmpeg('-i', str(path), '-af', 'loudnorm=I=-21:TP=-2:LRA=7:print_format=json', '-f', 'null', '-')
    measured = json.loads(text[text.rfind('{'):text.rfind('}') + 1])
    norm = ('loudnorm=I=-21:TP=-2:LRA=7:linear=true:' +
            ':'.join(f'{target}={measured[source]}' for target, source in
                     [('measured_I', 'input_i'), ('measured_TP', 'input_tp'),
                      ('measured_LRA', 'input_lra'), ('measured_thresh', 'input_thresh'),
                      ('offset', 'target_offset')]))
    temp = path.with_name(path.stem + '-normalized.wav')
    run_ffmpeg('-i', str(path), '-af', norm, '-ar', str(RATE), '-c:a', 'pcm_s16le', str(temp))
    temp.replace(path)
    run_ffmpeg('-i', str(path), '-codec:a', 'libmp3lame', '-b:a', '160k', '-map_metadata', '-1', str(path.with_suffix('.mp3')))
    with wave.open(str(path), 'rb') as f:
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2').reshape(-1, 2).astype(float) / 32768
    return samples


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    entries, segments = [], []
    cursor = 0
    for scene, (stem, title, desc) in zip(make_sounds(), DEFS):
        samples = scene.finish()
        path = OUT / (stem + '.wav')
        write_wav(path, samples)
        samples = normalize_audition(path)
        mono = samples.mean(axis=1)
        entry = dict(id=stem, title=title, description=desc, file=path.name,
                     duration_seconds=len(samples) / RATE, sample_rate=RATE, channels=2,
                     pcm_bits=16, peak_dbfs=round(20 * np.log10(abs(samples).max()), 2),
                     preview_mp3=path.with_suffix('.mp3').name, loudness_target_lufs=-21,
                     rms_dbfs=round(20 * np.log10(np.sqrt(np.mean(samples ** 2))), 2),
                     stereo_correlation=round(float(np.corrcoef(samples.T)[0, 1]), 4),
                     mono_rms_dbfs=round(20 * np.log10(np.sqrt(np.mean(mono ** 2))), 2),
                     sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                     comparison_start_seconds=round(cursor, 2))
        entries.append(entry)
        segments.append(samples)
        cursor += len(samples) / RATE
        if len(entries) < 5:
            segments.append(np.zeros((round(.7 * RATE), 2)))
            cursor += .7
    write_wav(OUT / '00-all-five-comparison.wav', np.concatenate(segments))
    run_ffmpeg('-i', str(OUT / '00-all-five-comparison.wav'), '-codec:a', 'libmp3lame', '-b:a', '160k', '-map_metadata', '-1', str(OUT / '00-all-five-comparison.mp3'))
    manifest = dict(task='CHEST-OPEN-SFX-AUDITION-20261210', status='audition-only',
                    origin='Codex original procedural synthesis; no external audio, samples, recordings, models or sound libraries.',
                    source='generate.py', dependencies=['numpy', 'scipy', 'imageio-ffmpeg'],
                    intended_trigger='Beginning of lid opening, after actual shake animation finishes. No leading 1.5-second delay is baked into these assets.',
                    game_modified=False, notes='Audition candidates only; not committed, exported to game, or installed as runtime assets.',
                    files=entries)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    cards = '\n'.join(f'''<article><h2>{i}. {html.escape(x['title'])} <small>{x['duration_seconds']:.2f} 秒</small></h2>
      <p>{html.escape(x['description'])}</p><audio controls preload="metadata" src="{x['file']}"></audio>
      <button data-shake="{x['file']}">模擬搖晃 1.5 秒後播放</button><a href="{x['file']}" download>下載 WAV</a></article>'''
      for i, x in enumerate(entries, 1))
    page = '''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>寶箱開啟音效 · 五款試聽</title><style>
    *{box-sizing:border-box}body{margin:0;background:#15171c;color:#eee;font:16px/1.6 system-ui,sans-serif}
    main{max-width:850px;margin:40px auto;padding:0 24px}h1{font-size:28px}p{color:#bbc1ca}article{padding:18px 24px;margin:16px 0;background:#22262e;border:1px solid #3b414b;border-radius:14px}
    h2{font-size:20px;margin:0 0 6px}small{font-size:14px;color:#b7bfcc;font-weight:400;margin-left:12px}audio{width:100%;display:block;margin:14px 0}button,a{font:inherit}button{padding:7px 14px;background:#d9b96f;border:0;border-radius:6px;cursor:pointer;margin-right:16px}a{color:#e6cc91}
    #status{position:sticky;top:0;background:#15171cf2;padding:12px;border-bottom:1px solid #555;min-height:52px}footer{color:#a4adba;font-size:14px;margin:24px 0}
    </style><main><h1>寶箱開啟音效 · 五款試聽</h1><p>每款都從開蓋瞬間起音。模擬按鈕會先等待既有搖晃的 1.5 秒；WAV 本身沒有這段等待。預設試聽音量 65%。</p>
    <div id="status" role="status" aria-live="polite">選擇音效開始試聽</div><article><h2>五款依序比較</h2><p>順序 1 → 5，款式之間間隔 0.7 秒。</p><audio controls preload="metadata" src="00-all-five-comparison.wav"></audio><button id="stop">停止播放</button></article>''' + cards + '''<footer>原創程序合成：木頭／金屬共鳴、濾波噪音、音調與短殘響。沒有使用第三方錄音或音色庫。此頁只供挑選，尚未接入遊戲。</footer></main>
    <script>
    let pending=null, delayed=null;const players=[...document.querySelectorAll('audio')],status=document.querySelector('#status');
    function stopAll(){clearTimeout(pending);pending=null;if(delayed){delayed.pause();delayed.currentTime=0;delayed=null}players.forEach(a=>{a.pause();a.currentTime=0})}
    players.forEach(a=>{a.volume=.65;a.addEventListener('play',()=>{clearTimeout(pending);if(delayed)delayed.pause();players.forEach(b=>{if(a!==b)b.pause()});status.textContent='正在播放：'+a.getAttribute('src')})});
    document.querySelector('#stop').onclick=()=>{stopAll();status.textContent='已停止'};
    document.querySelectorAll('[data-shake]').forEach(b=>b.onclick=async()=>{stopAll();const a=new Audio(b.dataset.shake);a.volume=.65;delayed=a;
      try{a.muted=true;await a.play();a.pause();a.currentTime=0;a.muted=false;status.textContent='搖晃中… 1.5 秒';pending=setTimeout(()=>{status.textContent='開蓋！ '+b.dataset.shake;a.play().catch(()=>status.textContent='請使用上方音訊播放鍵');},1500)}catch(e){status.textContent='請使用上方音訊播放鍵'}
    });window.addEventListener('pagehide',stopAll);
    </script></html>'''
    (OUT / 'index.html').write_text(page, encoding='utf-8')
    print(json.dumps(entries, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
