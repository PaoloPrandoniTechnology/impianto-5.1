#!/usr/bin/python3
"""Impianto 5.1 - schermo della TV.

Sfondo "aurora" rilassante guidato dallo spettro musicale (peppyalsa, /run/peppyspectrum),
calcolato a bassa risoluzione e ingrandito dalla GPU; sopra, a piena risoluzione:
brano (titolo, artista, album, avanzamento), telefono, codec, batteria, volume, ora e data.
Gira direttamente su KMS (niente server grafico). Uso: impianto-display.py [--bench S] [--selftest]
"""
import colorsys
import glob
import json
import math
import os
import random
import struct
import sys
import threading
import time

import numpy as np

PIPE = '/run/peppyspectrum'
BANDS = 30
REC = BANDS * 4
AW, AH = 192, 108            # risoluzione di calcolo dell'aurora, ingrandita dalla GPU
FPS = 30
BLEND_NONE, BLEND_ALPHA, BLEND_ADD = 0, 1, 2
GIORNI = ['lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato', 'domenica']
MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto',
        'settembre', 'ottobre', 'novembre', 'dicembre']


# ---------------------------------------------------------------- dati musicali
def parse_latest(buf):
    """Restituisce (ultimo record completo normalizzato 0-1 o None, byte rimanenti)."""
    n = len(buf) // REC
    if n == 0:
        return None, buf
    last = buf[(n - 1) * REC:n * REC]
    return [v / 100.0 for v in struct.unpack('<%dI' % BANDS, last)], buf[n * REC:]


class Spectrum:
    def __init__(self, path=PIPE):
        self.path, self.fd, self.buf = path, None, b''
        self.values = np.zeros(BANDS, np.float32)

    def poll(self):
        if self.fd is None:
            try:
                self.fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                return self.values
        try:
            while True:
                chunk = os.read(self.fd, 8192)
                if not chunk:       # nessuno scrive (musica ferma)
                    break
                self.buf += chunk
        except BlockingIOError:
            pass
        except OSError:
            os.close(self.fd)
            self.fd = None
        latest, self.buf = parse_latest(self.buf)
        target = np.array(latest, np.float32) if latest is not None else self.values * 0.9
        self.values += (target - self.values) * 0.35
        return self.values


def follow(cur, target, attack, release):
    """Inseguimento morbido: sale con 'attack', scende con 'release' (frazioni per frame)."""
    return cur + (target - cur) * (attack if target > cur else release)


class BtInfo(threading.Thread):
    """Legge ogni secondo da D-Bus: telefono connesso, brano (AVRCP), batteria, codec e volume."""

    def __init__(self):
        super().__init__(daemon=True)
        self.state = {'connected': False}

    def run(self):
        import dbus
        bus = None
        while True:
            try:
                bus = bus or dbus.SystemBus()
                self.state = self.read(bus, dbus)
            except Exception:
                self.state, bus = {'connected': False}, None
            time.sleep(1)

    @staticmethod
    def read(bus, dbus):
        om = 'org.freedesktop.DBus.ObjectManager'
        objs = dbus.Interface(bus.get_object('org.bluez', '/'), om).GetManagedObjects()
        st = {'connected': False}
        for path, ifs in objs.items():
            d = ifs.get('org.bluez.Device1')
            if d and d.get('Connected'):
                st.update(connected=True, device=str(d.get('Alias', d.get('Name', 'Telefono'))), dev=str(path))
                break
        if not st['connected']:
            return st
        for path, ifs in objs.items():
            if not str(path).startswith(st['dev']):
                continue
            if 'org.bluez.Battery1' in ifs:
                st['battery'] = int(ifs['org.bluez.Battery1'].get('Percentage', -1))
            p = ifs.get('org.bluez.MediaPlayer1')
            if p:
                tr = p.get('Track', {})
                st.update(title=str(tr.get('Title', '')), artist=str(tr.get('Artist', '')),
                          album=str(tr.get('Album', '')), duration=int(tr.get('Duration', 0)),
                          status=str(p.get('Status', '')), position=int(p.get('Position', 0)))
        try:
            ba = dbus.Interface(bus.get_object('org.bluealsa', '/org/bluealsa'), om).GetManagedObjects()
            for path, ifs in ba.items():
                pcm = ifs.get('org.bluealsa.PCM1')
                if pcm and 'a2dpsnk' in str(path):
                    st['codec'] = str(pcm.get('Codec', ''))
                    st['rate'] = int(pcm.get('Rate', pcm.get('Sampling', 0)))
                    st['volume'] = (int(pcm.get('Volume', 0)) >> 8) & 0x7F   # canale sinistro, 0-127
        except dbus.DBusException:
            pass
        return st


def fmt_ms(ms):
    s = max(0, int(ms // 1000))
    return '%d:%02d' % (s // 60, s % 60) if s < 3600 else '%d:%02d:%02d' % (s // 3600, s // 60 % 60, s % 60)


def estimate_pos(pos, pos_time, playing, now, duration):
    """AVRCP aggiorna la posizione solo agli eventi: in riproduzione la facciamo avanzare noi."""
    p = pos + ((now - pos_time) * 1000 if playing else 0)
    return min(p, duration) if duration > 0 else p


def data_it(t):
    return '%s %d %s' % (GIORNI[t.tm_wday], t.tm_mday, MESI[t.tm_mon - 1])


# ---------------------------------------------------------------- aurora
def hsv(h, s, v):
    return np.array(colorsys.hsv_to_rgb(h % 1.0, s, v), np.float32) * 255


class AuroraField:
    BASE = (4.0, 8.0, 22.0)

    def __init__(self):
        self.x = np.linspace(0, 16 / 9 * 1.6, AW, dtype=np.float32)[:, None]
        self.y = np.linspace(0, 1, AH, dtype=np.float32)[None, :]
        # alone di fondo separabile: sin(ax+by+c) = sin(ax+c)cos(by) + cos(ax+c)sin(by)
        self.sy, self.cy = np.sin(self.y * 2.3), np.cos(self.y * 2.3)
        self.fade_y = 0.12 * (1.0 - self.y * 0.5)
        self.out = np.empty((AW, AH, 3), np.uint8)

    def frame(self, T, intensity, hue):
        x, y = self.x, self.y
        # tutto ciò che dipende solo da x si calcola su una riga (economico su Pi 3)
        warp = np.sin(x * 1.3 + T * 0.7) * 0.22 + np.sin(x * 3.1 - T * 0.4) * 0.07
        inv_w = 1.0 / (0.12 + 0.04 * np.sin(x * 2.0 + T))
        rays = 0.55 + 0.45 * np.sin(x * 9.0 + np.sin(x * 2.3 + T) * 2.0 + T * 1.1)
        off2 = 0.56 + warp * 0.6 + 0.05 * np.sin(x * 2.7 + T * 0.9)
        d1 = (y - (0.36 + warp)) * inv_w
        a = np.exp(-d1 * d1) * (rays * intensity)
        d2 = (y - off2) * (1 / 0.17)
        b = np.exp(-d2 * d2) * (intensity * 0.65)
        ph = x * 1.7 + T * 0.3
        h = (0.5 + 0.5 * (np.sin(ph) * self.cy + np.cos(ph) * self.sy)) * self.fade_y
        c1, c2, c3 = hsv(hue, 0.65, 0.85), hsv(hue + 0.18, 0.6, 0.7), hsv(hue + 0.42, 0.5, 0.5)
        for ch in range(3):
            v = a * c1[ch] + b * c2[ch] + h * c3[ch] + self.BASE[ch]
            np.minimum(v, 255, out=v)
            self.out[..., ch] = v
        return self.out


def palette(*stops):
    """Tabella 256 colori interpolando i punti dati (dal buio al chiaro)."""
    s = np.array(stops, np.float32)
    pos = np.linspace(0, 1, len(s))
    t = np.linspace(0, 1, 256)
    return np.stack([np.interp(t, pos, s[:, c]) for c in range(3)], 1).astype(np.uint8)


PALETTES = {
    'cosmo': palette((3, 4, 16), (28, 14, 70), (90, 30, 140), (200, 90, 190), (255, 220, 245)),
    'oceano': palette((1, 8, 22), (4, 34, 70), (8, 80, 130), (50, 160, 195), (190, 240, 255)),
    'tramonto': palette((8, 4, 26), (60, 16, 70), (180, 50, 70), (255, 130, 60), (255, 225, 160)),
    'brace': palette((4, 0, 0), (50, 6, 0), (140, 34, 0), (240, 110, 10), (255, 225, 120)),
    'notte': palette((2, 3, 12), (12, 16, 44)),
}

# id: (nome, sfondo, tavolozza, decorazioni, tinta base, luminosità)
STYLES = {
    'aurora':   ('Aurora boreale', 'aurora', None, ('silk', 'bokeh'), 0.52, 1.0),
    'notturna': ('Aurora notturna', 'aurora', None, ('silk',), 0.80, 0.55),
    'nebulosa': ('Nebulosa', 'plasma', 'cosmo', ('stars',), 0.80, 1.0),
    'oceano':   ('Oceano', 'waves', 'oceano', ('bubbles',), 0.55, 1.0),
    'tramonto': ('Tramonto', 'sunset', 'tramonto', ('silk',), 0.05, 1.0),
    'spettro':  ('Spettro classico', 'gradient', 'notte', ('bars',), 0.55, 1.0),
    'anello':   ('Anello sonoro', 'plasma', 'cosmo', ('ring',), 0.55, 0.35),
    'stelle':   ('Viaggio stellare', 'black', None, ('warp',), 0.60, 1.0),
    'brace':    ('Brace', 'plasma', 'brace', ('embers',), 0.06, 0.8),
    'minimale': ('Minimale', 'black', None, ('line',), 0.55, 1.0),
}
STYLE_FILE = '/etc/impianto/display.json'
KEYS_FILE = '/run/impianto/cec-bus.json'      # tasti del telecomando TV (cec-bus.py); serve il gruppo impianto
KEY_REPEAT = 0.4                              # la Philips manda ogni tasto due volte: le doppie entro 0,4 s si scartano


def next_style(cur, key):
    """Freccia destra/sinistra del telecomando TV -> stile successivo/precedente (in giro)."""
    ids = list(STYLES)
    return ids[(ids.index(cur) + (1 if key == 'right' else -1)) % len(ids)]


def save_style(sid):
    """Salva lo stile tramite la pagina web: così lo vedono anche pagina e Home Assistant."""
    import urllib.request
    req = urllib.request.Request('http://127.0.0.1/api/config', json.dumps({'tv_style': sid}).encode(),
                                 {'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req, timeout=5).close()
    except OSError as e:
        print('salvataggio stile:', e, flush=True)


class Fields:
    """Sfondi a bassa risoluzione (AW x AH) per gli stili diversi dall'aurora: valore 0-1 -> tavolozza."""

    def __init__(self):
        self.x = np.linspace(0, 16 / 9, AW, dtype=np.float32)[:, None]
        self.y = np.linspace(0, 1, AH, dtype=np.float32)[None, :]
        self.grad = np.broadcast_to(0.15 + 0.85 * self.y ** 1.4, (AW, AH)).astype(np.float32)

    def plasma(self, T, e):
        x, y = self.x, self.y
        a = np.sin(x * 3.0 + T)
        sy, cy = np.sin(y * 2.4 - T * 0.6), np.cos(y * 2.4 - T * 0.6)
        b = np.sin(x * 2.2 + T * 1.3) * cy + np.cos(x * 2.2 + T * 1.3) * sy   # sin(2.2x + 2.4y + ...)
        v = (a + np.sin(y * 4.0 - T * 0.8) + b + 3) / 6
        return np.clip(v * v * (0.55 + 0.7 * e), 0, 1)

    def waves(self, T, e):
        x, y = self.x, self.y
        v = 0.25 * y
        for i in range(5):
            yc = 0.3 + 0.11 * i + 0.035 * np.sin(x * (2 + 0.7 * i) + T * (0.6 + 0.2 * i) + i) * (1 + 1.5 * e)
            d = (y - yc) * (1 / 0.03)
            v = v + np.exp(-d * d) * (0.55 - 0.07 * i)
        return np.clip(v, 0, 1)

    def sunset(self, T, e):
        x, y = self.x, self.y
        sky = 0.12 + 0.55 * y
        dx, dy = x - 1.25, y - 0.6
        glow = np.exp(-(dx * dx + dy * dy) * (1 / 0.035)) * (0.55 + 0.45 * e)
        v = sky + glow
        sea = y > 0.68                                   # riflesso sul mare: più scuro e tremolante
        v = np.where(sea, v * 0.55 + 0.06 * np.sin(x * 40 + T * 6) * glow * 3, v)
        return np.clip(v, 0, 1)

    def gradient(self, T, e):
        return self.grad * (0.8 + 0.2 * e)


def soft_disc(pygame, size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2
    for r in range(int(c), 0, -1):
        k = (1 - r / c) ** 1.8
        pygame.draw.circle(s, (255, 255, 255, int(255 * k)), (c, c), r)
    return s


def find_font(name):
    hits = glob.glob('/usr/share/fonts/**/%s' % name, recursive=True)
    return hits[0] if hits else None


# ---------------------------------------------------------------- programma
def run(bench=0, forced_style=None):
    os.environ.setdefault('SDL_VIDEODRIVER', 'kmsdrm')
    os.environ.setdefault('SDL_RENDER_DRIVER', 'opengles2')  # il renderer "opengl" di default su vc4/kmsdrm disegna nero
    os.environ['SDL_RENDER_SCALE_QUALITY'] = '1'      # ingrandimento lineare (morbido) sulla GPU
    import pygame
    from pygame._sdl2 import video
    pygame.display.init()
    pygame.font.init()
    SW, SH = pygame.display.get_desktop_sizes()[0]
    win = video.Window('Impianto 5.1', size=(SW, SH), position=(0, 0), fullscreen=True, borderless=True)
    ren = video.Renderer(win, accelerated=1, vsync=False)
    pygame.mouse.set_visible(False)
    clock = pygame.time.Clock()
    k = SH / 1080                                       # scala del layout

    light, regular = find_font('Roboto-Light.ttf'), find_font('Roboto-Regular.ttf')
    fonts = {name: pygame.font.Font(path, int(size * k)) for name, path, size in (
        ('clock', light, 96), ('date', light, 34), ('title', regular, 66), ('artist', light, 46),
        ('album', light, 32), ('small', regular, 28), ('idle', light, 110), ('idle2', light, 40))}

    cache = {}

    def text(font, s, color=(240, 244, 255), maxw=None):
        key = (font, s, color, maxw)
        if key not in cache:
            if len(cache) > 80:
                cache.clear()
            f = fonts[font]
            if maxw and f.size(s)[0] > maxw:          # taglia con i puntini
                while s and f.size(s + '…')[0] > maxw:
                    s = s[:-1]
                s += '…'
            cache[key] = video.Texture.from_surface(ren, f.render(s, True, color))
        return cache[key]

    def draw_text(tex, x, y, alpha=235, anchor='topleft'):
        r = tex.get_rect()
        setattr(r, anchor, (int(x), int(y)))
        tex.alpha = int(max(0, min(255, alpha)))
        tex.draw(dstrect=r)
        return r

    field, fields = AuroraField(), Fields()
    bg_surf = pygame.Surface((AW, AH))
    bg_tex = video.Texture(ren, (AW, AH), streaming=True)
    bokeh = video.Texture.from_surface(ren, soft_disc(pygame, 128))
    bokeh.blend_mode = BLEND_ADD
    bar_s = pygame.Surface((4, 4))
    bar_s.fill((255, 255, 255))
    bar = video.Texture.from_surface(ren, bar_s)
    bar.blend_mode = BLEND_ADD

    def new_light(spawn_bottom=True):
        return {'x': random.uniform(0, SW), 'y': SH + 120 if spawn_bottom else random.uniform(0, SH),
                'size': random.uniform(SH * 0.02, SH * 0.1), 'speed': random.uniform(8, 30) * k,
                'sway': random.uniform(10, 40), 'phase': random.uniform(0, 6.3),
                'hue': random.uniform(-0.1, 0.25), 'base': random.uniform(25, 75)}
    lights = [new_light(False) for _ in range(40)]
    stars = [(random.uniform(0, SW), random.uniform(0, SH), random.uniform(1, 3) * k, random.uniform(0, 6.3))
             for _ in range(160)]
    warp = [[random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.05, 1)] for _ in range(260)]
    peaks = np.zeros(BANDS, np.float32)
    style_id, eq_name, style_mtime, style_check = forced_style or 'aurora', '', None, 0.0
    key_mtime, key_ts, key_last, key_check, toast_at = None, None, ('', 0.0), 0.0, -10.0

    def floaters(dt, now, level, high, bass, hue, calm, size_mul, speed_mul, hue_fix, flicker):
        """Luci che salgono: bokeh (aurora), bolle (oceano), braci (brace)."""
        for L in lights:
            L['y'] -= L['speed'] * speed_mul * dt * (1 + level)
            if L['y'] < -L['size']:
                L.update(new_light())
            x = L['x'] + math.sin(now * 0.3 + L['phase']) * L['sway']
            tw = 0.7 + 0.3 * math.sin(now * (0.8 + 6 * flicker) + L['phase'])
            col = hsv((hue_fix if hue_fix is not None else hue) + L['hue'] * (0.3 if hue_fix is not None else 1), 0.5, 1.0)
            bokeh.color = (int(col[0]), int(col[1]), int(col[2]))
            bokeh.alpha = int(min(255, L['base'] * tw * (0.6 + 1.2 * high) * calm))
            s = L['size'] * size_mul * (1 + 0.25 * bass)
            bokeh.draw(dstrect=(x - s / 2, L['y'] - s / 2, s, s))

    def silk_lines(now, hue, n, alpha):
        curve = np.interp(u, band_pos, silk) * np.sin(np.pi * u)
        xs = u * SW
        for j in range(n):
            col = hsv(hue + 0.1 * j, 0.4, 1.0)
            ren.draw_color = (int(col[0]), int(col[1]), int(col[2]), alpha)
            ys = SH * 0.6 + SH * 0.012 * np.sin(u * 7 + now * 0.5 + j * 1.7) - curve * SH * 0.2 * (1 - 0.15 * j)
            pts = list(zip(xs.tolist(), ys.tolist()))
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)

    def deco(name, dt, now, v, level, high, bass, hue, calm):
        nonlocal peaks
        if name == 'silk':
            silk_lines(now, hue, 3, 60)
        elif name == 'line':
            silk_lines(now, hue, 1, 45)
        elif name == 'bokeh':
            floaters(dt, now, level, high, bass, hue, calm, 1.0, 1.0, None, 0)
        elif name == 'bubbles':
            floaters(dt, now, level, high, bass, hue, calm, 0.35, 2.2, 0.55, 0)
        elif name == 'embers':
            floaters(dt, now, level, high, bass, hue, calm, 0.22, 3.0, 0.06, 1)
        elif name == 'stars':
            for sx, sy, sz, ph in stars:
                bar.color = (235, 225, 255)
                bar.alpha = int((90 + 120 * high) * (0.5 + 0.5 * math.sin(now * 1.3 + ph)) * calm)
                bar.draw(dstrect=(sx, sy, sz, sz))
        elif name == 'warp':
            cx, cy, f = SW / 2, SH / 2, SH * 0.5
            speed = (0.06 + 1.2 * level) * dt
            for s in warp:
                z0 = s[2]
                s[2] -= speed
                if s[2] <= 0.04:
                    s[0], s[1], s[2] = random.uniform(-1, 1), random.uniform(-1, 1), 1.0
                    continue
                x0, y0 = cx + s[0] / z0 * f, cy + s[1] / z0 * f
                x1, y1 = cx + s[0] / s[2] * f, cy + s[1] / s[2] * f
                b = int(min(255, (1.1 - s[2]) * 230 * calm))
                ren.draw_color = (200, 220, 255, b)
                ren.draw_line((x0, y0), (x1, y1))
                d = (1.2 - s[2]) * 4 * k                   # testa della stella, più grande quando è vicina
                bar.color, bar.alpha = (220, 230, 255), b
                bar.draw(dstrect=(x1 - d / 2, y1 - d / 2, d, d))
        elif name == 'bars':
            peaks = np.maximum(peaks - dt * 0.35, v)
            n, base, maxh = BANDS, SH * 0.62, SH * 0.32
            w = (SW - 2 * 70 * k) / n
            for i in range(n):
                col = hsv(0.55 + 0.35 * i / n, 0.6, 1.0)
                x, h = 70 * k + i * w + w * 0.15, max(2.0, float(v[i]) * maxh)
                bar.color = (int(col[0]), int(col[1]), int(col[2]))
                bar.alpha = int(200 * calm)
                bar.draw(dstrect=(x, base - h, w * 0.7, h))
                bar.alpha = int(50 * calm)                # riflesso
                bar.draw(dstrect=(x, base + 4 * k, w * 0.7, h * 0.35))
                bar.alpha = int(230 * calm)               # picco
                bar.draw(dstrect=(x, base - float(peaks[i]) * maxh - 6 * k, w * 0.7, 3 * k))
        elif name == 'ring':
            cx, cy, r0, n = SW / 2, SH * 0.42, SH * 0.16, 96
            g = SH * 0.5 * (0.6 + 0.6 * bass)
            col = hsv(hue, 0.5, 1.0)
            bokeh.color = (int(col[0]), int(col[1]), int(col[2]))
            bokeh.alpha = int(120 * calm)
            bokeh.draw(dstrect=(cx - g / 2, cy - g / 2, g, g))
            half = np.interp(np.linspace(0, 1, n // 2), band_pos, v)
            vals = np.concatenate([half, half[::-1]])        # simmetrico: bassi in alto, acuti in basso
            for i in range(n):
                ang = 360.0 * i / n
                L = r0 * 0.08 + float(vals[i]) * SH * 0.11
                col = hsv(hue + 0.25 * vals[i], 0.55, 1.0)
                bar.color = (int(col[0]), int(col[1]), int(col[2]))
                bar.alpha = int(210 * calm)
                w = 4 * k
                bar.draw(dstrect=(cx - w / 2, cy - r0 - L, w, L), angle=ang, origin=(w / 2, r0 + L))

    spec, info = Spectrum(), BtInfo()
    info.start()
    silk = np.zeros(BANDS, np.float32)
    bass = high = level = 0.0
    T, hue = 0.0, 0.5
    track_key, pos_val, pos_time, track_shown = None, 0, 0.0, 0.0
    last_vol, vol_shown, sound_at = None, -10.0, -10.0
    frames, t_start, prev = 0, time.monotonic(), time.monotonic()
    u = np.linspace(0, 1, 120, dtype=np.float32)
    band_pos = np.linspace(0, 1, BANDS, dtype=np.float32)

    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                return
        now = time.monotonic()
        dt, prev = min(now - prev, 0.1), now
        st = info.state
        connected = st.get('connected', False)
        playing = st.get('status') == 'playing'

        v = spec.poll()
        bass = follow(bass, float(v[:5].mean()), 0.08, 0.02)
        high = follow(high, float(v[18:].mean()), 0.15, 0.04)
        level = follow(level, float(v.mean()), 0.1, 0.02)
        silk = silk * 0.9 + v * 0.1
        T += dt * (0.05 + level * 0.15)
        if not forced_style and now - style_check > 2:     # stile scelto dalla pagina web / Home Assistant
            style_check = now
            try:
                mt = os.stat(STYLE_FILE).st_mtime
                if mt != style_mtime:
                    style_mtime = mt
                    with open(STYLE_FILE) as f:
                        d = json.load(f)
                    style_id = d.get('tv_style') if d.get('tv_style') in STYLES else 'aurora'
                    eq_name = str(d.get('eq', ''))
            except (OSError, ValueError):
                pass
        if not forced_style and now - key_check > 0.1:       # telecomando della TV
            key_check = now
            try:
                mt = os.stat(KEYS_FILE).st_mtime
                if mt != key_mtime:
                    key_mtime = mt
                    with open(KEYS_FILE) as f:
                        d = json.load(f)
                    if key_ts is not None and d.get('key_ts', 0) > key_ts:
                        key = d.get('key', '')
                        if key in ('left', 'right') and not (key == key_last[0] and d['key_ts'] - key_last[1] < KEY_REPEAT):
                            style_id = next_style(style_id, key)
                            toast_at = now
                            threading.Thread(target=save_style, args=(style_id,), daemon=True).start()
                        key_last = (key, d['key_ts'])
                    key_ts = d.get('key_ts', 0)
            except (OSError, ValueError):
                pass
        _, bg_kind, pal, decos, hue0, bright = STYLES[style_id]
        hue = hue0 + 0.14 * math.sin(now / 90.0) + 0.05 * math.sin(now / 23.0)
        calm = 1.0 if connected else 0.55                # senza telefono tutto più tenue
        energy = (0.45 + 0.65 * bass) * calm * bright

        # --- sfondo
        ren.draw_blend_mode = BLEND_NONE
        if bg_kind == 'black':
            ren.draw_color = (0, 0, 0, 255)
            ren.clear()
        else:
            if bg_kind == 'aurora':
                img = field.frame(T, energy, hue)
            else:
                img = PALETTES[pal][(getattr(fields, bg_kind)(T, energy) * (255 * bright)).astype(np.uint8)]
            pygame.surfarray.blit_array(bg_surf, img)
            bg_tex.update(bg_surf)
            bg_tex.draw(dstrect=(0, 0, SW, SH))

        # --- decorazioni a tempo di musica
        ren.draw_blend_mode = BLEND_ADD
        for name in decos:
            deco(name, dt, now, v, level, high, bass, hue, calm)

        # --- informazioni (spostamento lento di pochi pixel contro il "burn-in")
        ren.draw_blend_mode = BLEND_ALPHA
        ox, oy = 14 * k * math.sin(now / 97), 10 * k * math.sin(now / 131)
        M = 70 * k
        lt = time.localtime()
        accent = tuple(int(c) for c in hsv(hue, 0.35, 1.0))
        dim = (200, 210, 230)

        if not connected:
            draw_text(text('idle', time.strftime('%H:%M', lt)), SW / 2 + ox, SH * 0.36 + oy, 230, 'center')
            draw_text(text('idle2', data_it(lt), dim), SW / 2 + ox, SH * 0.36 + 85 * k + oy, 200, 'center')
            a = 150 + 60 * math.sin(now * 0.8)
            draw_text(text('idle2', 'Impianto 5.1 · in attesa di un telefono Bluetooth', dim),
                      SW / 2 + ox, SH * 0.78 + oy, a, 'center')
        else:
            # in alto a sinistra: ora e data
            r = draw_text(text('clock', time.strftime('%H:%M', lt)), M + ox, M * 0.6 + oy, 220)
            draw_text(text('date', data_it(lt), dim), M + ox, r.bottom + oy * 0, 190)
            # in alto a destra: telefono, codec, batteria
            r = draw_text(text('date', st.get('device', 'Telefono')), SW - M + ox, M + oy, 220, 'topright')
            details = ['Bluetooth']
            if st.get('codec'):
                details.append(st['codec'])
            if st.get('rate'):
                details.append(('%.1f kHz' % (st['rate'] / 1000)).replace('.', ','))
            r = draw_text(text('small', ' · '.join(details), dim), SW - M + ox, r.bottom + 6 * k, 190, 'topright')
            if st.get('battery', -1) >= 0:
                draw_text(text('small', 'Batteria telefono %d%%' % st['battery'], dim),
                          SW - M + ox, r.bottom + 6 * k, 190, 'topright')

            # brano: titolo, artista, album, avanzamento
            key = (st.get('title'), st.get('artist'), st.get('album'))
            if key != track_key:
                track_key, track_shown = key, now
            if st.get('position', 0) != pos_val:
                pos_val, pos_time = st.get('position', 0), now
            fade_in = min(1.0, (now - track_shown) / 1.5)
            maxw = SW - 2 * M
            base_y = SH - M - 150 * k + oy
            if st.get('title'):
                if st.get('status') in ('paused', 'stopped'):
                    draw_text(text('small', 'IN PAUSA', accent), M + ox, base_y - 150 * k, 220)
                draw_text(text('title', st['title'], maxw=maxw), M + ox, base_y - 110 * k, 245 * fade_in)
                draw_text(text('artist', st.get('artist', ''), dim, maxw), M + ox, base_y - 30 * k, 220 * fade_in)
                if st.get('album'):
                    draw_text(text('album', st['album'], (170, 180, 205), maxw), M + ox, base_y + 28 * k, 190 * fade_in)
                dur = st.get('duration', 0)
                if dur > 0:
                    pos = estimate_pos(pos_val, pos_time, playing, now, dur)
                    by, bw, bh = base_y + 95 * k, maxw, max(3, int(4 * k))
                    ren.draw_color = (255, 255, 255, 50)
                    ren.fill_rect((M + ox, by, bw, bh))
                    ren.draw_color = accent + (220,)
                    ren.fill_rect((M + ox, by, bw * pos / dur, bh))
                    draw_text(text('small', fmt_ms(pos), dim), M + ox, by + 14 * k, 200)
                    draw_text(text('small', fmt_ms(dur), dim), M + bw + ox, by + 14 * k, 200, 'topright')
            else:
                # il telefono non manda il titolo: diciamo se la musica sta arrivando davvero (dallo spettro)
                if level > 0.05:
                    sound_at = now
                on_air = now - sound_at < 3
                draw_text(text('title', 'In riproduzione' if on_air else 'In pausa', (240, 244, 255) if on_air else dim),
                          M + ox, base_y - 70 * k, 245 if on_air else 200)
                draw_text(text('artist', 'dal %s' % st.get('device', 'telefono') if on_air
                               else 'Avvia la musica su %s' % st.get('device', 'telefono'), dim, maxw), M + ox, base_y + 10 * k, 215)
                draw_text(text('album', 'Equalizzatore %s · Yamaha 5.1' % eq_name if eq_name else 'Yamaha 5.1',
                               (170, 180, 205), maxw), M + ox, base_y + 68 * k, 185)

            # volume del telefono: compare per qualche secondo quando cambia
            vol = st.get('volume')
            if vol is not None and vol != last_vol:
                if last_vol is not None:
                    vol_shown = now
                last_vol = vol
            if now - vol_shown < 2.5:
                a = 235 * min(1.0, (2.5 - (now - vol_shown)) / 0.6)
                pct = round(vol / 127 * 100)
                cx, cy, w = SW / 2, SH * 0.3, 420 * k
                draw_text(text('artist', 'Volume telefono %d%%' % pct), cx, cy, a, 'center')
                ren.draw_color = (255, 255, 255, int(a * 0.25))
                ren.fill_rect((cx - w / 2, cy + 45 * k, w, 6 * k))
                ren.draw_color = accent + (int(a),)
                ren.fill_rect((cx - w / 2, cy + 45 * k, w * pct / 100, 6 * k))

        # nome dello stile scelto col telecomando: compare per qualche secondo
        if now - toast_at < 3:
            a = 235 * min(1.0, (3 - (now - toast_at)) / 0.6)
            ids = list(STYLES)
            cx, cy = SW / 2, SH * 0.42
            draw_text(text('idle2', '‹   %s   ›' % STYLES[style_id][0]), cx, cy, a, 'center')
            draw_text(text('small', 'Stile %d di %d · frecce del telecomando' % (ids.index(style_id) + 1, len(ids)), dim),
                      cx, cy + 50 * k, a * 0.8, 'center')

        ren.present()
        clock.tick(FPS)
        frames += 1
        if bench and now - t_start >= bench:
            print('fps medi: %.1f' % (frames / (now - t_start)))
            return


def selftest():
    rec = lambda base: struct.pack('<%dI' % BANDS, *[base + i for i in range(BANDS)])
    vals, rest = parse_latest(rec(0) + rec(50) + rec(10)[:60])
    assert vals[0] == 0.5 and len(rest) == 60
    assert parse_latest(b'\x00' * 10) == (None, b'\x00' * 10)
    assert follow(0.0, 1.0, 0.5, 0.1) == 0.5 and follow(1.0, 0.0, 0.5, 0.1) == 0.9
    assert fmt_ms(65000) == '1:05' and fmt_ms(3723000) == '1:02:03' and fmt_ms(-5) == '0:00'
    assert estimate_pos(10000, 100.0, True, 102.5, 200000) == 12500
    assert estimate_pos(10000, 100.0, False, 150.0, 200000) == 10000
    assert estimate_pos(199000, 100.0, True, 110.0, 200000) == 200000
    assert data_it(time.struct_time((2026, 12, 8, 0, 0, 0, 1, 342, 0))) == 'martedì 8 dicembre'
    img = AuroraField().frame(1.0, 1.0, 0.5)
    assert img.shape == (AW, AH, 3) and img.dtype == np.uint8 and img.max() > 60
    f = Fields()
    for sid, (_, kind, pal, _, _, bright) in STYLES.items():
        if kind in ('aurora', 'black'):
            continue
        val = getattr(f, kind)(2.0, 0.8)
        assert val.shape == (AW, AH) and 0 <= val.min() and val.max() <= 1, sid
        out = PALETTES[pal][(val * (255 * bright)).astype(np.uint8)]
        assert out.shape == (AW, AH, 3) and out.max() > 40, sid
    assert len(STYLES) == 10
    ids = list(STYLES)
    assert next_style(ids[0], 'right') == ids[1] and next_style(ids[0], 'left') == ids[-1]
    assert next_style(ids[-1], 'right') == ids[0]
    print('selftest OK')


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    else:
        a = sys.argv
        run(int(a[a.index('--bench') + 1]) if '--bench' in a else 0, a[a.index('--style') + 1] if '--style' in a else None)
