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
AUTO_GAIN = 0.45             # livello medio a cui il guadagno automatico porta lo spettro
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
        self.values += (target - self.values) * 0.6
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
    'yoga': palette((8, 5, 12), (30, 14, 26), (62, 28, 30)),     # crepuscolo caldo
    'gioiello': palette((4, 2, 14), (60, 10, 90), (20, 120, 160), (240, 180, 60), (255, 245, 220)),
    'lava': palette((10, 2, 20), (70, 8, 60), (200, 40, 60), (255, 140, 40), (255, 235, 150)),
    'bosco': palette((1, 5, 6), (10, 44, 40)),
    'indaco': palette((4, 3, 16), (26, 20, 64)),
    'neon': palette((0, 0, 6), (20, 0, 60), (0, 120, 200), (120, 255, 240), (255, 255, 255)),
    'pioggia': palette((3, 5, 9), (24, 34, 48)),
    'synth': palette((2, 0, 8), (56, 10, 70)),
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
    'respiro':  ('Respiro', 'gradient', 'yoga', ('motes', 'ripples', 'threads'), 0.08, 1.0),
    'caleido':  ('Caleidoscopio', 'kaleido', 'gioiello', (), 0.0, 1.0),
    'lava':     ('Lampada di lava', 'lava', 'lava', (), 0.9, 1.0),
    'lucciole': ('Lucciole', 'gradient', 'bosco', ('fireflies',), 0.25, 1.0),
    'oscillo':  ('Oscilloscopio', 'black', None, ('scope',), 0.4, 1.0),
    'mandala':  ('Mandala', 'gradient', 'indaco', ('mandala',), 0.75, 1.0),
    'tunnel':   ('Tunnel', 'tunnel', 'neon', (), 0.6, 0.6),
    'pioggia':  ('Pioggia', 'gradient', 'pioggia', ('rain',), 0.58, 1.0),
    'galassia': ('Galassia', 'black', None, ('galaxy',), 0.7, 1.0),
    'paesaggio': ('Paesaggio sonoro', 'gradient', 'synth', ('terrain',), 0.85, 1.0),
}
# fili dello stile Respiro (idea: un filo che segue il cursore del mouse): colore, fase
FILI = (((188, 90, 52), 0.0), ((230, 170, 80), 1.3), ((140, 175, 135), 2.6), ((215, 140, 150), 3.9), ((165, 145, 205), 5.2))
FILO_PUNTI = 36
RIPPLE_LIFE = 2.5                             # secondi di vita dei cerchi sull'acqua (Respiro)
BREATH = 10.0                                 # secondi di un respiro (alone al centro)


def filo_step(pts, target, dt, head=0.35, tail=0.08):
    """La testa va verso il bersaglio, ogni punto verso il precedente: indipendente dai fps."""
    kh, kc = 1 - math.exp(-dt / head), 1 - math.exp(-dt / tail)
    pts[0][0] += (target[0] - pts[0][0]) * kh
    pts[0][1] += (target[1] - pts[0][1]) * kh
    for i in range(1, len(pts)):
        pts[i][0] += (pts[i - 1][0] - pts[i][0]) * kc
        pts[i][1] += (pts[i - 1][1] - pts[i][1]) * kc
STYLE_FILE = '/etc/impianto/display.json'
KEYS_FILE = '/run/impianto/cec-bus.json'      # tasti del telecomando TV (cec-bus.py); serve il gruppo impianto
KEY_REPEAT = 0.4                              # la Philips manda ogni tasto due volte: le doppie entro 0,4 s si scartano


def next_style(cur, key):
    """Freccia destra/sinistra del telecomando TV -> stile successivo/precedente (in giro)."""
    ids = list(STYLES)
    return ids[(ids.index(cur) + (1 if key == 'right' else -1)) % len(ids)]


CEC_STATE = '/run/impianto/cec-state.json'   # timer di spegnimento (cec-autoon.sh)
BRIGHT = {'normale': 'Normale', 'attenuata': 'Attenuata', 'testo': 'Solo testo'}   # come TV_BRIGHT di impianto-web.py
SLEEP_STEPS = (0, 15, 30, 60, 90)                                                  # come SLEEP di impianto-web.py
MENU_ROWS = ('style', 'eq', 'sleep', 'bright', 'info', 'close')
PLAYER = ('prev', 'toggle', 'next')
MENU_IDLE = 10                                # secondi senza tasti: menu e lettore si chiudono da soli


def step(options, cur, d):
    options = list(options)
    return options[((options.index(cur) if cur in options else 0) + d) % len(options)]


class Remote:
    """Telecomando TV. Menu chiuso: OK apre il menu, SU il lettore, frecce laterali cambiano stile.
    key() aggiorna lo stato e restituisce l'azione da eseguire (tipo, valore) oppure None."""

    def __init__(self):
        self.mode, self.row, self.btn, self.info, self.at = None, 0, 1, False, 0.0

    def tick(self, now):
        if self.mode and now - self.at > MENU_IDLE:
            self.mode = None

    def key(self, k, now, cur):
        self.tick(now)
        self.at = now
        d = 1 if k in ('right', 'down') else -1
        if self.mode is None:
            if k == 'select':
                self.mode, self.row, self.info = 'menu', 0, False
            elif k == 'up':
                self.mode, self.btn = 'player', 1
            elif k in ('left', 'right'):
                return 'style', next_style(cur['style'], k)
        elif self.mode == 'player':
            if k in ('left', 'right'):
                self.btn = max(0, min(len(PLAYER) - 1, self.btn + d))
            elif k == 'select':
                return 'player', PLAYER[self.btn]
            else:                                   # su o giù: chiude
                self.mode = None
        else:
            row = MENU_ROWS[self.row]
            if k in ('up', 'down'):
                self.row, self.info = (self.row + d) % len(MENU_ROWS), False
            elif k in ('left', 'right'):
                if row == 'style':
                    return 'style', next_style(cur['style'], k)
                if row == 'eq':
                    return 'eq', step(cur['eqs'], cur['eq'], d)
                if row == 'sleep':
                    return 'sleep', step(SLEEP_STEPS, cur['sleep'], d)
                if row == 'bright':
                    return 'bright', step(BRIGHT, cur['bright'], d)
            elif k == 'select':
                if row == 'info':
                    self.info = not self.info
                else:
                    self.mode = None
        return None


def api(path, data):
    """Passa dalla pagina web (che salva e avvisa Home Assistant): config o comando per cec-autoon."""
    import urllib.request
    req = urllib.request.Request('http://127.0.0.1' + path, json.dumps(data).encode(), {'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req, timeout=5).close()
    except OSError as e:
        print('api', path, e, flush=True)


def sys_info():
    """Righe del pannello Informazioni."""
    import socket
    out = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('192.0.2.1', 9))                 # nessun pacchetto inviato: serve solo a sapere l'IP locale
        out.append('Pagina web: http://%s.local  ·  %s' % (socket.gethostname(), s.getsockname()[0]))
        s.close()
    except OSError:
        out.append('Rete non collegata')
    try:
        with open('/proc/net/wireless') as f:
            q = float(f.read().splitlines()[2].split()[2])
        out.append('Wi-Fi: segnale %d%%' % min(100, q / 70 * 100))
    except (OSError, IndexError, ValueError):
        pass
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            out.append('Temperatura Raspberry: %d °C' % (int(f.read()) / 1000))
    except (OSError, ValueError):
        pass
    return out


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
            yc = 0.3 + 0.11 * i + 0.035 * np.sin(x * (2 + 0.7 * i) + T * (0.6 + 0.2 * i) + i) * (0.5 + 4.0 * e)
            d = (y - yc) * (1 / 0.03)
            v = v + np.exp(-d * d) * (0.55 - 0.07 * i)
        return np.clip(v, 0, 1)

    def sunset(self, T, e):
        x, y = self.x, self.y
        sky = 0.12 + 0.55 * y
        dx, dy = x - 1.25, y - 0.6
        glow = np.exp(-(dx * dx + dy * dy) * (1 / (0.022 + 0.03 * min(e, 1.5)))) * (0.35 + 0.9 * e)
        v = sky + glow
        sea = y > 0.68                                   # riflesso sul mare: più scuro e tremolante
        v = np.where(sea, v * 0.55 + 0.06 * np.sin(x * 40 + T * 6) * glow * (2 + 6 * e), v)
        return np.clip(v, 0, 1)

    def kaleido(self, T, e):
        dx, dy = self.x - 8 / 9, self.y - 0.5
        r = np.sqrt(dx * dx + dy * dy)
        a = np.abs((np.arctan2(dy, dx) + T * 0.2) % (np.pi / 3) - np.pi / 6)   # 6 spicchi a specchio
        u, w = r * np.cos(a), r * np.sin(a)
        v = np.sin(u * 14 - T * 2) + np.sin(w * 18 + T * 1.3) + np.sin((u + w) * 9 + T)
        return np.clip((v + 3) / 6 * (0.5 + 0.8 * e) * (1.2 - r), 0, 1)

    def lava(self, T, e):
        v = np.zeros((AW, AH), np.float32)
        for i in range(6):                              # sei bolle che si fondono (metaball)
            cx = 8 / 9 + 0.6 * math.sin(T * 0.3 * (1 + 0.17 * i) + i * 1.7)
            cy = 0.5 + 0.38 * math.sin(T * 0.23 * (1 + 0.11 * i) + i * 2.3)
            rr = (0.008 + 0.01 * min(e, 1.5)) * (1 + 0.3 * (i % 3))
            v = v + rr / ((self.x - cx) ** 2 + (self.y - cy) ** 2 + 1e-3)
        return 0.9 * (1 - np.exp(-np.maximum(v - 0.4, 0) * 0.45))   # bordo morbido, centro non bruciato

    def tunnel(self, T, e):
        dx, dy = self.x - 8 / 9, self.y - 0.5
        r = np.sqrt(dx * dx + dy * dy) + 1e-3
        depth = 0.25 / r + T * 1.5                      # avanza con la musica (T accelera col livello)
        v = 0.5 + 0.5 * np.sin(depth * 6) * np.sin(np.arctan2(dy, dx) * 8 + T * 0.5 + depth)
        return np.clip(v * np.minimum(r * 3, 1) * (0.5 + 0.7 * e), 0, 1)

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

    def icon(kind, cx, cy, sz, color):
        """Icone del lettore disegnate a mano: Roboto non ha i simboli ▶ ◀ (escono rettangoli con la X)."""
        ren.draw_color = color

        def tri(x0, w, flip=False):             # triangolo pieno a strisce verticali, punta a destra (o a sinistra)
            for i in range(0, int(w), 2):
                hh = sz * (1 - i / w)
                ren.fill_rect((x0 - i - 3 if flip else x0 + i, cy - hh / 2, 3, hh))
        if kind == 'play':
            tri(cx - sz * 0.35, sz * 0.8)
        elif kind == 'pause':
            ren.fill_rect((cx - sz * 0.3, cy - sz / 2, sz * 0.2, sz))
            ren.fill_rect((cx + sz * 0.1, cy - sz / 2, sz * 0.2, sz))
        elif kind == 'next':
            tri(cx - sz * 0.55, sz * 0.5)
            tri(cx - sz * 0.05, sz * 0.5)
            ren.fill_rect((cx + sz * 0.45, cy - sz / 2, sz * 0.1, sz))
        else:
            tri(cx + sz * 0.55, sz * 0.5, True)
            tri(cx + sz * 0.05, sz * 0.5, True)
            ren.fill_rect((cx - sz * 0.55, cy - sz / 2, sz * 0.1, sz))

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
    line_v, fili_t = np.zeros(BANDS, np.float32), 0.0
    fili = [[[SW / 2, SH * 0.45] for _ in range(FILO_PUNTI)] for _ in FILI]
    flies = [[random.uniform(0, SW), random.uniform(0, SH), random.uniform(0, 6.3), random.uniform(0, 6.3)] for _ in range(70)]
    scope_hist = []
    drops = [[random.uniform(0, SW), random.uniform(-SH, SH), random.uniform(0.6, 1.4), random.uniform(0.7, 1.0) * SH]
             for _ in range(160)]
    splashes = []
    gstars = []
    for i in range(520):                                 # galassia a tre bracci
        t = random.random()
        gstars.append((0.04 + 0.42 * t, (i % 3) * 2.094 + t * 4.5 + random.gauss(0, 0.25), random.uniform(2, 5), random.random()))
    galaxy_rot, terrain_acc = 0.0, 0.0
    terrain_rows = [np.zeros(BANDS, np.float32) for _ in range(18)]
    style_id, eq_name, style_mtime, style_check = forced_style or 'aurora', '', None, 0.0
    key_mtime, key_ts, key_last, key_check, toast_at = None, None, ('', 0.0), 0.0, -10.0
    remote, bright_mode, eq_list, sleep_set, sleep_left, cec_check = Remote(), 'normale', [], 0, 0, 0.0
    info_lines, flash = [], ('', -10.0)          # flash: pulsante del lettore appena premuto

    def floaters(dt, now, level, high, bass, hue, calm, size_mul, speed_mul, hue_fix, flicker):
        """Luci che salgono: bokeh (aurora), bolle (oceano), braci (brace)."""
        for L in lights:
            L['y'] -= L['speed'] * speed_mul * dt * (1 + 4 * level)
            if L['y'] < -L['size']:
                L.update(new_light())
            x = L['x'] + math.sin(now * 0.3 + L['phase']) * L['sway']
            tw = 0.7 + 0.3 * math.sin(now * (0.8 + 6 * flicker) + L['phase'])
            col = hsv((hue_fix if hue_fix is not None else hue) + L['hue'] * (0.3 if hue_fix is not None else 1), 0.5, 1.0)
            bokeh.color = (int(col[0]), int(col[1]), int(col[2]))
            bokeh.alpha = int(min(255, L['base'] * tw * (0.6 + 1.2 * high) * calm))
            s = L['size'] * size_mul * (1 + 0.9 * min(bass, 1.2) + 0.5 * kick)
            bokeh.draw(dstrect=(x - s / 2, L['y'] - s / 2, s, s))

    def glow_line(now, v, hue, bass, calm):
        """Minimale: una linea spessa e luminosa, più reattiva della seta."""
        nonlocal line_v
        line_v = line_v * 0.6 + v * 0.4
        curve = np.interp(u, band_pos, line_v) * np.sin(np.pi * u)
        xs = (u * SW).tolist()
        ys = SH * 0.55 + SH * 0.02 * np.sin(u * 6 + now * 0.7) - curve * SH * (0.32 + 0.25 * bass + 0.2 * kick)
        col = hsv(hue, 0.45, 1.0)
        for off, a in ((0, 235), (1.5, 160), (-1.5, 160), (3.5, 70), (-3.5, 70)):
            ren.draw_color = (int(col[0]), int(col[1]), int(col[2]), int(a * calm))
            pts = list(zip(xs, (ys + off * k).tolist()))
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)

    def threads(dt, now, level, bass, calm):
        """Respiro: alone che respira e fili colorati che si inseguono."""
        nonlocal fili_t
        fili_t += dt * (0.1 + 1.6 * level)            # la musica accelera i fili
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * now / BREATH)
        bokeh.color = (235, 170, 120)
        bokeh.alpha = int(min(255, 20 + 35 * breath + 120 * bass) * calm)
        r = SH * (0.2 + 0.08 * breath + 0.12 * min(bass, 1.2))
        bokeh.draw(dstrect=(SW / 2 - r, SH * 0.45 - r, 2 * r, 2 * r))
        amp = 0.2 + 0.3 * min(bass, 1.0)
        for (col, ph), pts in zip(FILI, fili):
            t = fili_t + ph
            filo_step(pts, (SW / 2 + SW * amp * math.sin(t * 0.9 + ph) * math.cos(t * 0.31),
                            SH * 0.45 + SH * amp * math.sin(t * 1.3 + ph * 0.7)), dt, head=0.35 / (1 + 3 * bass))
            bokeh.color = col
            n = len(pts)
            for i in range(n - 1):
                fi = i / (n - 1)
                size = (26 - 20 * fi) * k * (1 + 1.5 * min(bass, 1.2))
                bokeh.alpha = int(min(255, 130 + 120 * level) * (1 - fi) * calm)
                (x1, y1), (x2, y2) = pts[i], pts[i + 1]
                size *= 1 + 0.6 * kick
                for sub in (0.0, 0.5):
                    bokeh.draw(dstrect=(x1 + (x2 - x1) * sub - size / 2, y1 + (y2 - y1) * sub - size / 2, size, size))
            core = tuple(min(255, c + 70) for c in col)          # anima luminosa del filo
            for i in range(n - 1):
                ren.draw_color = core + (int(230 * (1 - i / (n - 1)) * calm),)
                ren.draw_line(pts[i], pts[i + 1])
                ren.draw_line((pts[i][0], pts[i][1] + k), (pts[i + 1][0], pts[i + 1][1] + k))

    def fireflies(dt, now, level, high, calm):
        for f in flies:
            f[2] += dt * random.uniform(-2, 2)              # direzione che vaga
            sp = (25 + 160 * level) * k
            f[0] = (f[0] + math.cos(f[2]) * sp * dt) % SW
            f[1] = (f[1] + math.sin(f[2]) * sp * dt * 0.6) % SH
            blink = max(0.0, math.sin(now * 2.2 + f[3])) ** 3
            bokeh.color = (190, 255, 120)
            bokeh.alpha = int(min(255, 40 + 220 * blink * (0.4 + high) + 80 * kick) * calm)
            sz = (22 + 55 * blink + 25 * kick) * k
            bokeh.draw(dstrect=(f[0] - sz / 2, f[1] - sz / 2, sz, sz))

    def scope(now, v, bass, calm):
        ren.draw_color = (60, 255, 150, int(16 * calm))      # griglia dello strumento
        for i in range(1, 8):
            ren.fill_rect((0, SH * i / 8, SW, 1))
        for i in range(1, 14):
            ren.fill_rect((SW * i / 14, 0, 1, SH))
        t = np.linspace(0, 2 * np.pi, 161)
        amp = 1 + 0.3 * np.interp(np.abs(np.sin(t * 1.5)), band_pos, v)
        g = SH * 0.26 * (0.8 + 0.3 * min(bass, 1.2) + 0.15 * kick)
        xs = SW / 2 + g * np.sin(3 * t + now * 0.6) * amp
        ys = SH * 0.47 + g * np.sin(2 * t + now * 0.37) * amp
        scope_hist.append(list(zip(xs.tolist(), ys.tolist())))
        del scope_hist[:-4]                               # scia del fosforo: le ultime 4 curve
        for j, pts in enumerate(scope_hist):
            ren.draw_color = (90, 255, 160, int((30 + 200 * (j + 1) / len(scope_hist)) * calm))
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)
        for p1, p2 in zip(pts, pts[1:]):                  # la curva nuova più spessa
            ren.draw_line((p1[0], p1[1] + k), (p2[0], p2[1] + k))

    def mandala(now, v, level, hue, calm):
        cx, cy = SW / 2, SH * 0.45
        for ring in range(5):
            n = 6 + ring * 4
            val = float(v[min(BANDS - 1, ring * 6)])
            r = SH * (0.07 + 0.075 * ring) * (1 + 0.15 * kick)
            L = SH * (0.03 + 0.09 * min(val, 1.2))
            rot = now * (0.15 if ring % 2 else -0.12) * (1 + level)
            col = tuple(int(c) for c in hsv(hue + 0.12 * ring + 0.2 * val, 0.55, 1.0))
            w = (5 + 7 * val) * k
            bar.color, bar.alpha = col, int(min(255, 110 + 140 * val) * calm)
            for i in range(n):
                bar.draw(dstrect=(cx - w / 2, cy - r - L, w, L), angle=math.degrees(rot) + 360 * i / n, origin=(w / 2, r + L))
            bokeh.color, bokeh.alpha = col, int(min(255, 40 + 120 * val) * calm)
            sz = (18 + 45 * val) * k
            for i in range(n):
                a = rot + 2 * math.pi * i / n
                bokeh.draw(dstrect=(cx + (r + L) * math.sin(a) - sz / 2, cy - (r + L) * math.cos(a) - sz / 2, sz, sz))

    def rain(dt, now, level, calm):
        nonlocal splashes
        if kick > 0.6:                                    # lampo sul colpo forte
            ren.draw_color = (200, 210, 255, int(30 * kick * calm))
            ren.fill_rect((0, 0, SW, SH))
        sp = (600 + 1400 * level) * k
        ren.draw_color = (180, 210, 240, int(180 * calm))
        for d in drops:
            d[1] += sp * d[2] * dt
            if d[1] > d[3]:
                if len(splashes) < 40:
                    splashes.append((d[0], d[3], now))
                d[0], d[1] = random.uniform(0, SW), random.uniform(-SH * 0.3, 0)
            ln = 18 * k * d[2] * (1 + level)
            ren.draw_line((d[0], d[1]), (d[0] - ln * 0.15, d[1] - ln))
            ren.draw_line((d[0] + 1, d[1]), (d[0] + 1 - ln * 0.15, d[1] - ln))
        splashes = [p for p in splashes if now - p[2] < 0.6]
        for x, y, t0 in splashes:                         # cerchi schiacciati dove la goccia tocca terra
            a = (now - t0) / 0.6
            r = (6 + 40 * a) * k
            ren.draw_color = (170, 200, 230, int(150 * (1 - a) * calm))
            pts = [(x + r * math.cos(t), y + r * 0.3 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 17).tolist()]
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)

    def galaxy(dt, level, high, bass, calm):
        nonlocal galaxy_rot
        galaxy_rot += dt * (0.04 + 0.5 * level)
        cx, cy = SW / 2, SH * 0.47
        g = SH * (0.25 + 0.15 * min(bass, 1.2) + 0.1 * kick)
        bokeh.color, bokeh.alpha = (255, 210, 160), int(min(255, 120 + 100 * bass) * calm)
        bokeh.draw(dstrect=(cx - g, cy - g * 0.6, 2 * g, 1.2 * g))
        bar.alpha = int(min(255, 120 + 110 * high) * calm)
        for r, a0, sz, c in gstars:
            a = a0 + galaxy_rot * 0.6 / (r + 0.15)          # il centro gira più in fretta
            bar.color = (int(170 + 85 * c), int(190 + 30 * c), int(255 - 60 * c))
            ss = sz * k * (1 + 0.6 * kick)
            bar.draw(dstrect=(cx + r * SH * 1.2 * math.cos(a), cy + r * SH * 0.55 * math.sin(a), ss, ss))

    def terrain(dt, v, hue, calm):
        nonlocal terrain_acc
        terrain_acc += dt
        if terrain_acc > 0.08:                            # una nuova fila di montagne ogni 80 ms
            terrain_acc = 0.0
            terrain_rows.insert(0, v.copy())
            terrain_rows.pop()
        horizon = SH * 0.52
        bokeh.color, bokeh.alpha = (255, 90, 160), int(min(255, 120 + 120 * bass + 60 * kick) * calm)
        g = SH * 0.42
        bokeh.draw(dstrect=(SW / 2 - g / 2, horizon - g * 0.75, g, g))
        xs = np.linspace(-1, 1, 33)
        prof_x = np.abs(xs)                               # simmetrico: bassi al centro
        n = len(terrain_rows)
        for j in range(n - 1, -1, -1):                    # dal fondo verso chi guarda
            z = 1 + (j + terrain_acc / 0.08) * 0.55
            prof = np.interp(prof_x, band_pos, terrain_rows[j])
            px = SW / 2 + xs * SW * 1.2 / z
            py = horizon + SH * 0.48 / z - prof * SH * 0.7 / z
            col = hsv(hue + 0.12 * j / n, 0.75, 1.0)
            ren.draw_color = (int(col[0]), int(col[1]), int(col[2]), int(230 * (1 - j / n) * calm))
            pts = list(zip(px.tolist(), py.tolist()))
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)

    def silk_lines(now, hue, n, alpha):
        curve = np.interp(u, band_pos, silk) * np.sin(np.pi * u)
        xs = u * SW
        for j in range(n):
            col = hsv(hue + 0.1 * j, 0.4, 1.0)
            ren.draw_color = (int(col[0]), int(col[1]), int(col[2]), alpha)
            ys = SH * 0.6 + SH * 0.012 * np.sin(u * 7 + now * 0.5 + j * 1.7) - curve * SH * 0.34 * (1 - 0.15 * j)
            pts = list(zip(xs.tolist(), ys.tolist()))
            for p1, p2 in zip(pts, pts[1:]):
                ren.draw_line(p1, p2)

    def deco(name, dt, now, v, level, high, bass, hue, calm):
        nonlocal peaks
        if name == 'silk':
            silk_lines(now, hue, 3, 60)
        elif name == 'line':
            glow_line(now, v, hue, bass, calm)
        elif name == 'motes':                    # piccole luci calde che fluttuano
            floaters(dt, now, level, high, bass, hue, calm, 0.3, 0.6, 0.08, 0)
        elif name == 'ripples':                  # cerchi sull'acqua a ogni colpo
            cx, cy = SW / 2, SH * 0.45
            for t0 in ripples:
                a = (now - t0) / RIPPLE_LIFE
                if a >= 1:
                    continue
                r = SH * (0.08 + 0.55 * (1 - (1 - a) ** 2))
                ren.draw_color = (240, 175, 120, int(150 * (1 - a) * calm))
                pts = [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 97).tolist()]
                for p1, p2 in zip(pts, pts[1:]):
                    ren.draw_line(p1, p2)
        elif name == 'fireflies':
            fireflies(dt, now, level, high, calm)
        elif name == 'scope':
            scope(now, v, bass, calm)
        elif name == 'mandala':
            mandala(now, v, level, hue, calm)
        elif name == 'rain':
            rain(dt, now, level, calm)
        elif name == 'galaxy':
            galaxy(dt, level, high, bass, calm)
        elif name == 'terrain':
            terrain(dt, v, hue, calm)
        elif name == 'threads':
            threads(dt, now, level, bass, calm)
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
            speed = (0.04 + 2.5 * level + 2.0 * min(bass, 1.2) + 3.0 * kick) * dt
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
            cx, cy, n = SW / 2, SH * 0.42, 96
            r0 = SH * 0.16 * (0.9 + 0.3 * min(bass, 1.2))
            g = SH * 0.5 * (0.5 + 1.4 * min(bass, 1.2) + 0.6 * kick)
            col = hsv(hue, 0.5, 1.0)
            bokeh.color = (int(col[0]), int(col[1]), int(col[2]))
            bokeh.alpha = int(min(255, 70 + 150 * bass) * calm)
            bokeh.draw(dstrect=(cx - g / 2, cy - g / 2, g, g))
            half = np.interp(np.linspace(0, 1, n // 2), band_pos, v)
            vals = np.concatenate([half, half[::-1]])        # simmetrico: bassi in alto, acuti in basso
            for i in range(n):
                ang = 360.0 * i / n
                L = r0 * 0.08 + float(vals[i]) * SH * 0.2
                col = hsv(hue + 0.25 * vals[i], 0.55, 1.0)
                bar.color = (int(col[0]), int(col[1]), int(col[2]))
                bar.alpha = int(210 * calm)
                w = 4 * k * (1 + kick)
                bar.draw(dstrect=(cx - w / 2, cy - r0 - L, w, L), angle=ang, origin=(w / 2, r0 + L))

    spec, info = Spectrum(), BtInfo()
    info.start()
    silk = np.zeros(BANDS, np.float32)
    bass = high = level = 0.0
    peak_lvl = 0.2                                     # livello di riferimento per il guadagno automatico
    bass_avg, beat_at, kick, ripples = 0.0, -10.0, 0.0, []   # colpi di cassa: spinta istantanea a tutti gli stili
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
        # guadagno automatico: a volume basso o alto le animazioni si muovono allo stesso modo
        peak_lvl = max(float(v.mean()), peak_lvl * 0.998)
        v = np.minimum(v * (AUTO_GAIN / max(peak_lvl, 0.05)), 1.5)
        bass = follow(bass, float(v[:5].mean()), 0.4, 0.1)
        high = follow(high, float(v[18:].mean()), 0.5, 0.15)
        level = follow(level, float(v.mean()), 0.4, 0.1)
        silk = silk * 0.7 + v * 0.3
        bass_avg = follow(bass_avg, bass, 0.05, 0.05)
        if bass > bass_avg * 1.3 + 0.05 and now - beat_at > 0.25:
            beat_at = now
            ripples = [r for r in ripples if now - r < RIPPLE_LIFE] + [now]
        kick = math.exp(-(now - beat_at) / 0.25)
        T += dt * (0.05 + level * 0.4)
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
                    eq_list = [str(x) for x in d.get('eq_list', [])] or [eq_name]
                    bright_mode = d.get('tv_bright') if d.get('tv_bright') in BRIGHT else 'normale'
            except (OSError, ValueError):
                pass
        if now - cec_check > 1:
            cec_check = now
            try:
                with open(CEC_STATE) as f:
                    d = json.load(f)
                sleep_set, sleep_left = int(d.get('sleep_set', 0)), int(d.get('sleep_left', 0))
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
                        if not (key == key_last[0] and d['key_ts'] - key_last[1] < KEY_REPEAT):
                            act = remote.key(key, now, {'style': style_id, 'eq': eq_name, 'eqs': eq_list,
                                                        'sleep': sleep_set, 'bright': bright_mode})
                            if remote.mode == 'menu' and remote.info and not info_lines:
                                info_lines = sys_info()
                            elif not remote.info:
                                info_lines = []
                            kind, val = act or ('', None)
                            if kind == 'style':
                                style_id = val
                                toast_at = now if remote.mode is None else -10.0
                                threading.Thread(target=api, args=('/api/config', {'tv_style': val}), daemon=True).start()
                            elif kind == 'eq':
                                eq_name = val
                                threading.Thread(target=api, args=('/api/config', {'eq': {'preset': val}}), daemon=True).start()
                            elif kind == 'bright':
                                bright_mode = val
                                threading.Thread(target=api, args=('/api/config', {'tv_bright': val}), daemon=True).start()
                            elif kind == 'sleep':
                                sleep_set, sleep_left = val, val * 60
                                threading.Thread(target=api, args=('/api/cmd', {'cmd': 'sleep %d' % val}), daemon=True).start()
                            elif kind == 'player':
                                if val == 'toggle':        # alcuni telefoni non dicono se suonano: lo capisco dal suono che arriva
                                    val = 'pause' if playing or now - sound_at < 3 else 'play'
                                flash = (val, now)
                                threading.Thread(target=api, args=('/api/cmd', {'cmd': 'player ' + val}), daemon=True).start()
                        key_last = (key, d['key_ts'])
                    key_ts = d.get('key_ts', 0)
            except (OSError, ValueError):
                pass
        _, bg_kind, pal, decos, hue0, bright = STYLES[style_id]
        if bright_mode == 'testo':
            bg_kind, decos = 'black', ()
        remote.tick(now)
        if level > 0.05:
            sound_at = now
        hue = hue0 + 0.14 * math.sin(now / 90.0) + 0.05 * math.sin(now / 23.0)
        calm = 1.0 if connected else 0.55                # senza telefono tutto più tenue
        energy = (0.35 + 0.9 * bass + 0.6 * kick) * calm * bright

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
        if bright_mode == 'attenuata':
            ren.draw_color = (0, 0, 0, 150)
            ren.fill_rect((0, 0, SW, SH))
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

        # --- menu (OK) e lettore (SU) del telecomando TV
        if remote.mode:
            ren.draw_color = (0, 0, 0, 120)                  # velo: il pannello si legge sopra le scritte del brano
            ren.fill_rect((0, 0, SW, SH))
            if remote.mode == 'menu':
                vals = {'style': STYLES[style_id][0], 'eq': eq_name or '-',
                        'sleep': ('no' if not sleep_set else '%d min' % sleep_set),
                        'bright': BRIGHT[bright_mode], 'info': '', 'close': ''}
                if sleep_set and sleep_left > 0:
                    vals['sleep'] += ' · restano %d' % max(1, round(sleep_left / 60))
                labels = {'style': 'Stile schermo', 'eq': 'Equalizzatore', 'sleep': 'Timer di spegnimento',
                          'bright': 'Luminosità animazione', 'info': 'Informazioni', 'close': 'Chiudi'}
                rows_h, w = 74 * k, 900 * k
                extra = (len(info_lines) * 44 + 20) * k if remote.info else 0
                h = 130 * k + rows_h * len(MENU_ROWS) + extra + 70 * k
                x, y = (SW - w) / 2, (SH - h) / 2
                ren.draw_color = (8, 12, 28, 242)
                ren.fill_rect((x, y, w, h))
                ren.draw_color = accent + (90,)
                ren.fill_rect((x, y, w, max(2, int(3 * k))))
                draw_text(text('date', 'Impianto 5.1'), x + 50 * k, y + 40 * k, 240)
                ry = y + 120 * k
                for i, row in enumerate(MENU_ROWS):
                    sel = i == remote.row
                    if sel:
                        ren.draw_color = accent + (60,)
                        ren.fill_rect((x + 24 * k, ry - 8 * k, w - 48 * k, rows_h - 8 * k))
                    draw_text(text('small', labels[row], (255, 255, 255) if sel else dim), x + 50 * k, ry + 6 * k, 240 if sel else 170)
                    if vals[row]:
                        v = ('‹  %s  ›' if sel else '%s') % vals[row]
                        draw_text(text('small', v, accent if sel else dim), x + w - 50 * k, ry + 6 * k, 240 if sel else 170, 'topright')
                    ry += rows_h
                    if row == 'info' and remote.info:
                        for line in info_lines:
                            draw_text(text('small', line, dim), x + 80 * k, ry, 210)
                            ry += 44 * k
                        ry += 20 * k
                draw_text(text('small', 'Su/Giù scegli  ·  Sinistra/Destra cambia  ·  OK conferma', (150, 160, 185)), SW / 2, y + h - 50 * k, 180, 'midtop')
            else:
                w, h = 700 * k, 220 * k
                x, y = (SW - w) / 2, SH * 0.5 - h / 2
                ren.draw_color = (8, 12, 28, 242)
                ren.fill_rect((x, y, w, h))
                draw_text(text('small', st.get('title') or 'Lettore del telefono', dim, w - 80 * k), SW / 2, y + 30 * k, 210, 'midtop')
                is_on = playing or now - sound_at < 3
                icons = ('prev', 'pause' if is_on else 'play', 'next')
                for i, ic in enumerate(icons):
                    cx = x + w * (i + 1) / 4
                    pressed = flash[1] > now - 0.3 and i == remote.btn
                    if i == remote.btn:
                        ren.draw_color = accent + (140 if pressed else 70,)
                        ren.fill_rect((cx - 60 * k, y + 85 * k, 120 * k, 100 * k))
                    icon(ic, cx, y + 135 * k, 50 * k, (255, 255, 255, 240) if i == remote.btn else dim + (200,))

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
    assert len(STYLES) == 20
    pts = [[0.0, 0.0] for _ in range(5)]
    for _ in range(300):
        filo_step(pts, (100.0, 50.0), 0.033)
    assert abs(pts[-1][0] - 100) < 1 and abs(pts[-1][1] - 50) < 1
    ids = list(STYLES)
    assert next_style(ids[0], 'right') == ids[1] and next_style(ids[0], 'left') == ids[-1]
    assert next_style(ids[-1], 'right') == ids[0]
    r, cur = Remote(), {'style': ids[0], 'eq': 'Piatto', 'eqs': ['Piatto', 'Musica'], 'sleep': 0, 'bright': 'normale'}
    assert r.key('right', 0, cur) == ('style', ids[1]) and r.mode is None
    assert r.key('up', 1, cur) is None and r.mode == 'player'
    assert r.key('right', 2, cur) is None and r.key('select', 3, cur) == ('player', 'next')
    assert r.key('down', 4, cur) is None and r.mode is None
    assert r.key('select', 5, cur) is None and r.mode == 'menu' and r.row == 0
    r.key('down', 6, cur)
    assert r.key('right', 7, cur) == ('eq', 'Musica')
    r.key('down', 8, cur)
    assert r.key('left', 9, cur) == ('sleep', 90) and r.key('right', 10, cur) == ('sleep', 15)
    r.key('down', 11, cur); r.key('down', 12, cur)
    r.key('select', 13, cur)
    assert r.info and r.mode == 'menu'
    r.tick(13 + MENU_IDLE + 1)
    assert r.mode is None
    print('selftest OK')


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    else:
        a = sys.argv
        run(int(a[a.index('--bench') + 1]) if '--bench' in a else 0, a[a.index('--style') + 1] if '--style' in a else None)
