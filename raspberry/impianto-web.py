#!/usr/bin/python3
"""Impianto 5.1 - pagina web di configurazione, equalizzatore CamillaDSP e integrazione Home Assistant (MQTT).

- http://<raspberry>/          pagina (web/index.html)
- GET/POST /api/config         impostazioni (/etc/impianto/config.json); la password MQTT non viene mai restituita
- GET /api/state               telefono, brano, codec, ampli, TV
- POST /api/cmd                {"cmd": "amp on"} ecc. -> coda letta da cec-autoon (unico proprietario del bus CEC)
"""
import copy
import json
import math
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONF = '/etc/impianto/config.json'
CDSP_YML = '/etc/impianto/camilladsp.yml'
CMD = '/run/impianto/cmd'
CEC_STATE = '/run/impianto/cec-state.json'
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web', 'index.html')
FS = 44100
TV_STYLES = {'aurora': 'Aurora boreale', 'notturna': 'Aurora notturna', 'nebulosa': 'Nebulosa', 'oceano': 'Oceano',
             'tramonto': 'Tramonto', 'spettro': 'Spettro classico', 'anello': 'Anello sonoro', 'stelle': 'Viaggio stellare',
             'brace': 'Brace', 'minimale': 'Minimale', 'respiro': 'Respiro',
             'vortice': 'Vortice', 'supernova': 'Supernova', 'onda': 'Onda neon', 'magneto': 'Magnetosfera',
             'fuochi': "Fuochi d'artificio", 'spirale': 'Spirale ipnotica', 'profondita': 'Spettro in profondità',
             'tunnelluce': 'Tunnel di luce', 'seta': 'Nastri di seta'}   # stessi id di impianto-display.py
DISPLAY = '/etc/impianto/display.json'   # leggibile dallo schermo (config.json no: contiene la password MQTT)
PAIR_WINDOW = 180
MAX_BODY = 64 * 1024
BAND_TYPES = ('Peaking', 'Lowshelf', 'Highshelf', 'Highpass', 'Lowpass', 'Notch')
CEC_BUS = '/run/impianto/cec-bus.json'          # scritti da cec-bus.py (root)
CEC_DEVICES = '/run/impianto/cec-devices.json'
AUDIO_FROM = {'pi': 'Raspberry', 'tv': 'TV tramite Yamaha', 'tvspk': 'Altoparlanti TV'}
TV_KEYS = {'up': 'Su', 'down': 'Giù', 'left': 'Sinistra', 'right': 'Destra', 'select': 'OK', 'exit': 'Indietro',
           'root-menu': 'Home'}
KEY_EVENTS = ['select', 'up', 'down', 'left', 'right', 'exit', 'root-menu', 'setup-menu', 'contents-menu', 'play', 'pause',
              'stop', 'forward', 'backward', 'rewind', 'fast-forward', 'pause-play-function', 'play-function',
              'channel-up', 'channel-down', 'f1-blue', 'f2-red', 'f3-green', 'f4-yellow'] + [f'number-{i}' for i in range(10)] + ['altro']
BUTTONS = {'vol_su': ('Volume +', 'volume up', 'mdi:volume-plus'), 'vol_giu': ('Volume −', 'volume down', 'mdi:volume-minus'),
           'mostra': ('Mostra impianto sulla TV', 'tv show', 'mdi:television-play'),
           'riprendi': ('Riprendi ingresso', 'reclaim', 'mdi:import'),
           'standby_tutto': ('Standby di tutto', 'standby', 'mdi:power-sleep'),
           'rileggi': ('Rileggi dispositivi CEC', 'scan', 'mdi:refresh'),
           'brano_prec': ('Brano precedente', 'player prev', 'mdi:skip-previous'),
           'play': ('Play', 'player play', 'mdi:play'), 'pausa': ('Pausa', 'player pause', 'mdi:pause'),
           'brano_succ': ('Brano successivo', 'player next', 'mdi:skip-next'),
           **{f'tasto_{k.replace("-", "_")}': (f'TV tasto {n}', f'tvkey {k}', 'mdi:remote-tv') for k, n in TV_KEYS.items()}}
TV_BRIGHT = {'normale': 'Normale', 'attenuata': 'Attenuata', 'testo': 'Solo testo'}   # luminosità dell'animazione
SLEEP = {0: 'Nessuno', 15: '15 minuti', 30: '30 minuti', 60: '1 ora', 90: '1 ora e mezza'}   # timer di spegnimento
RAW = __import__('re').compile(r'[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){1,15}')

DEFAULTS = {
    'bt_pairing': 'always',   # always: nuovi telefoni sempre accettati; window: solo per PAIR_WINDOW s dal pulsante
    'pair_until': 0,
    'tv_mode': 'on',          # on: TV accesa alla connessione; off: spenta (resta solo l'ampli)
    'vol_bt': 60,             # volume Yamaha (scala CEC 0-100) alla connessione
    'tv_style': 'aurora',     # stile dello schermo TV
    'tv_bright': 'normale',   # luminosità dell'animazione (TV_BRIGHT)
    'screen': 'normale',      # livello dello schermo dal tasto GIÙ: normale, giro (automatico), riposo
    'eq': {
        'preset': 'Piatto',
        'presets': {
            'Piatto': [],
            'Musica': [
                {'type': 'Lowshelf', 'freq': 80, 'gain': 3.0, 'q': 0.7},
                {'type': 'Peaking', 'freq': 3000, 'gain': -1.5, 'q': 1.2},
                {'type': 'Highshelf', 'freq': 10000, 'gain': 2.0, 'q': 0.7},
            ],
            'Notte': [
                {'type': 'Lowshelf', 'freq': 100, 'gain': -6.0, 'q': 0.7},
                {'type': 'Peaking', 'freq': 2500, 'gain': 2.0, 'q': 1.0},
            ],
        },
    },
    'mqtt': {'host': '', 'port': 1883, 'user': '', 'password': ''},
}

lock = threading.Lock()


# ---------------------------------------------------------------- configurazione
def merge(base, new):
    out = copy.deepcopy(base)
    for k, v in (new or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) and k != 'presets' else v
    return out


def load_conf():
    try:
        with open(CONF) as f:
            return merge(DEFAULTS, json.load(f))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


def save_conf(c):
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    tmp = CONF + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(c, f, indent=1, ensure_ascii=False)
    os.chmod(tmp, 0o600)                                # contiene la password MQTT
    os.replace(tmp, CONF)
    with open(DISPLAY + '.tmp', 'w') as f:
        json.dump({'tv_style': c['tv_style'], 'tv_bright': c['tv_bright'], 'screen': c['screen'], 'eq': c['eq']['preset'], 'eq_list': list(c['eq']['presets'])}, f)
    os.chmod(DISPLAY + '.tmp', 0o644)
    os.replace(DISPLAY + '.tmp', DISPLAY)


def clean_band(b):
    """Valida una banda arrivata dalla rete (pagina o Home Assistant)."""
    t = b.get('type') if b.get('type') in BAND_TYPES else 'Peaking'
    return {'type': t,
            'freq': min(max(float(b.get('freq', 1000)), 10.0), 20000.0),
            'gain': min(max(float(b.get('gain', 0)), -24.0), 24.0),
            'q': min(max(float(b.get('q', 1)), 0.1), 20.0)}


def validate(c):
    c['tv_mode'] = 'off' if c.get('tv_mode') == 'off' else 'on'
    c['bt_pairing'] = 'window' if c.get('bt_pairing') == 'window' else 'always'
    c['pair_until'] = float(c.get('pair_until') or 0)
    c['tv_style'] = c.get('tv_style') if c.get('tv_style') in TV_STYLES else 'aurora'
    c['tv_bright'] = c.get('tv_bright') if c.get('tv_bright') in TV_BRIGHT else 'normale'
    c['screen'] = c.get('screen') if c.get('screen') in ('normale', 'giro', 'riposo') else 'normale'
    c['vol_bt'] = int(min(max(int(c.get('vol_bt', 60)), 0), 100))
    presets = {str(k)[:40]: [clean_band(b) for b in v][:20] for k, v in c['eq']['presets'].items()} or {'Piatto': []}
    c['eq']['presets'] = presets
    if c['eq'].get('preset') not in presets:
        c['eq']['preset'] = next(iter(presets))
    m = c['mqtt']
    m['port'] = int(m.get('port') or 1883)
    for k in ('host', 'user', 'password'):
        m[k] = str(m.get(k) or '')
    return c


# ---------------------------------------------------------------- equalizzatore
def biquad_db(b, f):
    """Risposta in dB di una banda (formule RBJ, come CamillaDSP) alla frequenza f."""
    A = 10 ** (b['gain'] / 40)
    w0 = 2 * math.pi * b['freq'] / FS
    al = math.sin(w0) / (2 * b['q'])
    cw = math.cos(w0)
    t = b['type']
    if t == 'Peaking':
        bb, aa = [1 + al * A, -2 * cw, 1 - al * A], [1 + al / A, -2 * cw, 1 - al / A]
    elif t in ('Lowshelf', 'Highshelf'):
        s = 1 if t == 'Lowshelf' else -1
        sq = 2 * math.sqrt(A) * al
        bb = [A * ((A + 1) - s * (A - 1) * cw + sq), s * 2 * A * ((A - 1) - s * (A + 1) * cw), A * ((A + 1) - s * (A - 1) * cw - sq)]
        aa = [(A + 1) + s * (A - 1) * cw + sq, -s * 2 * ((A - 1) + s * (A + 1) * cw), (A + 1) + s * (A - 1) * cw - sq]
    elif t == 'Notch':
        bb, aa = [1, -2 * cw, 1], [1 + al, -2 * cw, 1 - al]
    else:
        s = 1 if t == 'Lowpass' else -1
        k = (1 - cw) / 2 if t == 'Lowpass' else (1 + cw) / 2
        bb, aa = [k, s * 2 * k, k], [1 + al, -2 * cw, 1 - al]
    w = 2 * math.pi * f / FS
    z1, z2 = complex(math.cos(-w), math.sin(-w)), complex(math.cos(-2 * w), math.sin(-2 * w))
    h = (bb[0] + bb[1] * z1 + bb[2] * z2) / (aa[0] + aa[1] * z1 + aa[2] * z2)
    return 20 * math.log10(max(abs(h), 1e-9))


def preamp_db(bands):
    """Attenuazione che evita la saturazione: il picco della curva complessiva riportato a 0 dB."""
    if not bands:
        return 0.0
    peak = max(sum(biquad_db(b, 20 * 1000 ** (i / 299)) for b in bands) for i in range(300))
    return -round(max(peak, 0.0), 2)


def camilla_yaml(bands):
    """Config CamillaDSP (YAML è un superset di JSON: la scriviamo come JSON)."""
    filters = {'preamp': {'type': 'Gain', 'parameters': {'gain': preamp_db(bands)}}}
    for i, b in enumerate(bands):
        p = {'type': b['type'], 'freq': b['freq'], 'q': b['q']}
        if b['type'] in ('Peaking', 'Lowshelf', 'Highshelf'):
            p['gain'] = b['gain']
        filters[f'b{i}'] = {'type': 'Biquad', 'parameters': p}
    return {
        'devices': {
            'samplerate': FS, 'chunksize': 1024,
            'enable_rate_adjust': True, 'target_level': 2048, 'adjust_period': 10,
            'capture': {'type': 'Alsa', 'channels': 2, 'device': 'hw:Loopback,1', 'format': 'S32_LE'},
            'playback': {'type': 'Alsa', 'channels': 2, 'device': 'dsp_out', 'format': 'S32_LE'},
        },
        'filters': filters,
        'pipeline': [{'type': 'Filter', 'channels': [0, 1], 'names': list(filters)}],
    }


def apply_eq(c):
    bands = c['eq']['presets'][c['eq']['preset']]
    with open(CDSP_YML + '.tmp', 'w') as f:
        json.dump(camilla_yaml(bands), f, indent=1)
    os.replace(CDSP_YML + '.tmp', CDSP_YML)
    try:
        import websocket
        ws = websocket.create_connection('ws://127.0.0.1:1234', timeout=3)
        ws.send(json.dumps('Reload'))
        ok = '"Ok"' in ws.recv()
        ws.close()
        return ok
    except Exception as e:                              # CamillaDSP non attivo: la config verrà letta al prossimo avvio
        print('reload CamillaDSP:', e, flush=True)
        return False


# ---------------------------------------------------------------- stato
def bt_state():
    st = {'connected': False, 'device': '', 'codec': '', 'title': '', 'artist': '', 'album': '', 'status': ''}
    try:
        import dbus
        bus = dbus.SystemBus()
        objs = dbus.Interface(bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager').GetManagedObjects()
        for path, ifs in objs.items():
            d = ifs.get('org.bluez.Device1')
            if d and d.get('Connected'):
                st.update(connected=True, device=str(d.get('Alias', d.get('Name', ''))))
            p = ifs.get('org.bluez.MediaPlayer1')
            if p:
                tr = p.get('Track', {})
                st.update(title=str(tr.get('Title', '')), artist=str(tr.get('Artist', '')),
                          album=str(tr.get('Album', '')), status=str(p.get('Status', '')))
        objs = dbus.Interface(bus.get_object('org.bluealsa', '/org/bluealsa'), 'org.freedesktop.DBus.ObjectManager').GetManagedObjects()
        for ifs in objs.values():
            pcm = ifs.get('org.bluealsa.PCM1')
            if pcm and pcm.get('Running'):
                st['codec'] = str(pcm.get('Codec', ''))
    except Exception:
        pass
    return st


def state():
    st = bt_state()
    try:
        with open(CEC_STATE) as f:
            st.update(json.load(f))
    except (OSError, ValueError):
        st.update(amp='unknown', volume=None, tv='unknown')
    st['cec'] = read_json(CEC_BUS, {'log': [], 'active': '', 'key': '', 'key_ts': 0})
    st['cec']['devices'] = read_json(CEC_DEVICES, [])
    return st


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def audio_from(s):
    if s.get('sys_audio') == 'off':
        return AUDIO_FROM['tvspk']
    # lo Yamaha si annuncia lui stesso attivo (4.0.0.0) anche quando suona il Raspberry: conta solo la TV
    return AUDIO_FROM['tv'] if s['cec'].get('active') == 'TV' else AUDIO_FROM['pi']


def open_pairing():
    with lock:
        c = load_conf()
        c['pair_until'] = time.time() + PAIR_WINDOW
        save_conf(validate(c))


def send_cmd(cmd):
    if cmd == 'pair':                                    # gestito dall'agente Bluetooth tramite config
        open_pairing()
        return True
    allowed = {'amp on', 'amp off', 'tv on', 'tv off', 'tv show', 'disconnect', 'mute on', 'mute off', 'volume up',
               'volume down', 'reclaim', 'standby', 'scan'} | {f'audio {a}' for a in AUDIO_FROM}         | {f'player {p}' for p in ('play', 'pause', 'next', 'prev')} | {f'sleep {m}' for m in SLEEP} | {f'tvkey {k}' for k in TV_KEYS}
    parts = cmd.split()
    if cmd in allowed or (len(parts) == 2 and parts[0] == 'volume' and parts[1].isdigit() and int(parts[1]) <= 100) \
            or (len(parts) == 2 and parts[0] == 'raw' and RAW.fullmatch(parts[1])):
        with open(CMD, 'a') as f:
            f.write(cmd + '\n')
        return True
    return False


# ---------------------------------------------------------------- Home Assistant (MQTT discovery)
class Mqtt:
    BASE = 'impianto51'
    DEV = {'identifiers': ['impianto51'], 'name': 'Impianto 5.1', 'manufacturer': 'Raspberry Pi', 'model': 'Pi 3 Bluetooth → Yamaha'}

    def __init__(self):
        self.client = None
        self.error = ''
        self.last = None
        self.last_bus = None
        self.key_ts = None
        self.raw_last = ''

    def restart(self, c):
        if self.client:
            try:
                self.client.publish(f'{self.BASE}/status', 'offline', retain=True)
                self.client.loop_stop()
                self.client.disconnect()
            except Exception:
                pass
            self.client = None
        m = c['mqtt']
        if not m['host']:
            self.error = 'non configurato'
            return
        import paho.mqtt.client as mqtt
        cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='impianto51')
        if m['user']:
            cl.username_pw_set(m['user'], m['password'])
        cl.will_set(f'{self.BASE}/status', 'offline', retain=True)
        cl.on_connect = self.on_connect
        cl.on_message = self.on_message
        cl.on_disconnect = lambda *a: setattr(self, 'error', 'disconnesso, riprovo')
        self.error = 'connessione in corso'
        try:
            cl.connect_async(m['host'], m['port'], keepalive=30)
            cl.loop_start()
            self.client = cl
        except Exception as e:
            self.error = str(e)

    def on_connect(self, cl, userdata, flags, rc, props=None):
        if rc != 0:
            self.error = f'rifiutato dal broker: {rc}'
            return
        self.error = ''
        cl.subscribe(f'{self.BASE}/cmd/#')
        cl.subscribe('homeassistant/status')
        self.discovery()
        cl.publish(f'{self.BASE}/status', 'online', retain=True)
        self.last = self.last_bus = None

    def discovery(self):
        c = load_conf()
        b, st = self.BASE, f'{self.BASE}/state'
        common = {'device': self.DEV, 'availability_topic': f'{b}/status', 'state_topic': st}
        ents = {
            ('binary_sensor', 'connesso'): {'name': 'Telefono connesso', 'value_template': '{{ value_json.connected }}',
                                            'payload_on': 'ON', 'payload_off': 'OFF', 'device_class': 'connectivity'},
            ('sensor', 'telefono'): {'name': 'Telefono', 'value_template': '{{ value_json.device }}', 'icon': 'mdi:cellphone'},
            ('sensor', 'codec'): {'name': 'Codec', 'value_template': '{{ value_json.codec }}', 'icon': 'mdi:bluetooth-audio'},
            ('sensor', 'brano'): {'name': 'Brano', 'value_template': '{{ value_json.track }}', 'icon': 'mdi:music'},
            ('switch', 'ampli'): {'name': 'Ampli', 'value_template': '{{ value_json.amp }}', 'state_on': 'ON', 'state_off': 'OFF',
                                  'command_topic': f'{b}/cmd/amp', 'icon': 'mdi:amplifier'},
            ('number', 'volume'): {'name': 'Volume ampli', 'value_template': '{{ value_json.volume }}', 'min': 0, 'max': 100,
                                   'command_topic': f'{b}/cmd/volume', 'icon': 'mdi:volume-high'},
            ('select', 'stile_tv'): {'name': 'Stile schermo TV', 'value_template': '{{ value_json.tv_style }}',
                                     'options': list(TV_STYLES.values()), 'command_topic': f'{b}/cmd/tv_style', 'icon': 'mdi:palette'},
            ('number', 'volume_iniziale'): {'name': 'Volume alla connessione', 'value_template': '{{ value_json.vol_bt }}',
                                            'min': 0, 'max': 100, 'command_topic': f'{b}/cmd/vol_bt',
                                            'entity_category': 'config', 'icon': 'mdi:volume-plus'},
            ('select', 'modalita_tv'): {'name': 'TV alla connessione', 'value_template': '{{ value_json.tv_mode }}',
                                        'options': ['Accesa', 'Spenta'], 'command_topic': f'{b}/cmd/tv_mode',
                                        'entity_category': 'config', 'icon': 'mdi:television'},
            ('select', 'luminosita_tv'): {'name': 'Luminosità schermo TV', 'value_template': '{{ value_json.tv_bright }}',
                                          'options': list(TV_BRIGHT.values()), 'command_topic': f'{b}/cmd/tv_bright', 'icon': 'mdi:brightness-6'},
            ('select', 'timer'): {'name': 'Timer di spegnimento', 'value_template': '{{ value_json.sleep }}',
                                  'options': list(SLEEP.values()), 'command_topic': f'{b}/cmd/timer', 'icon': 'mdi:timer-sand'},
            ('select', 'equalizzatore'): {'name': 'Equalizzatore', 'value_template': '{{ value_json.preset }}',
                                          'options': list(c['eq']['presets']), 'command_topic': f'{b}/cmd/preset', 'icon': 'mdi:equalizer'},
            ('button', 'accoppia'): {'name': 'Accoppia nuovo telefono', 'command_topic': f'{b}/cmd/pair', 'icon': 'mdi:bluetooth-connect'},
            ('select', 'accoppiamento'): {'name': 'Nuovi telefoni', 'value_template': '{{ value_json.bt_pairing }}',
                                          'options': ['Sempre accettati', 'Solo su richiesta'], 'command_topic': f'{b}/cmd/bt_pairing',
                                          'entity_category': 'config', 'icon': 'mdi:shield-lock'},
            ('button', 'scollega'): {'name': 'Scollega telefono', 'command_topic': f'{b}/cmd/disconnect', 'icon': 'mdi:bluetooth-off'},
            # ---- HDMI-CEC
            ('switch', 'tv'): {'name': 'TV', 'value_template': '{{ value_json.tv_on }}', 'state_on': 'ON', 'state_off': 'OFF',
                               'command_topic': f'{b}/cmd/tv', 'icon': 'mdi:television'},
            ('switch', 'muto'): {'name': 'Muto', 'value_template': '{{ value_json.mute }}', 'state_on': 'ON', 'state_off': 'OFF',
                                 'command_topic': f'{b}/cmd/muto', 'icon': 'mdi:volume-off'},
            ('select', 'audio_da'): {'name': 'Audio da', 'value_template': '{{ value_json.audio_from }}',
                                     'options': list(AUDIO_FROM.values()), 'command_topic': f'{b}/cmd/audio_da', 'icon': 'mdi:audio-input-rca'},
            ('sensor', 'ingresso'): {'name': 'Ingresso attivo', 'value_template': '{{ value_json.active }}', 'icon': 'mdi:video-input-hdmi'},
            ('sensor', 'cec'): {'name': 'Ultimo messaggio CEC', 'state_topic': f'{b}/cec', 'icon': 'mdi:message-text-clock',
                                'value_template': '{{ (value_json.log | last).msg if value_json.log else "-" }}',
                                'json_attributes_topic': f'{b}/cec'},
            ('sensor', 'dispositivi'): {'name': 'Dispositivi CEC', 'state_topic': f'{b}/cec', 'icon': 'mdi:devices',
                                        'value_template': '{{ value_json.devices | length }}', 'json_attributes_topic': f'{b}/cec',
                                        'json_attributes_template': '{{ {"dispositivi": value_json.devices} | tojson }}'},
            ('text', 'comando_cec'): {'name': 'Comando CEC', 'value_template': '{{ value_json.raw_last }}', 'command_topic': f'{b}/cmd/raw', 'pattern': RAW.pattern,
                                      'min': 5, 'max': 47, 'icon': 'mdi:console', 'entity_category': 'config'},
            ('event', 'tasto'): {'name': 'Tasto telecomando TV', 'state_topic': f'{b}/event/tasto', 'event_types': KEY_EVENTS,
                                 'icon': 'mdi:remote-tv'},
            **{('button', oid): {'name': n, 'command_topic': f'{b}/cmd/btn/{oid}', 'icon': i} for oid, (n, _, i) in BUTTONS.items()},
        }
        for (comp, oid), cfg in ents.items():
            cfg = {**common, **cfg, 'unique_id': f'impianto51_{oid}', 'object_id': f'impianto51_{oid}'}
            if comp == 'button':
                cfg.pop('state_topic')
            self.client.publish(f'homeassistant/{comp}/impianto51/{oid}/config', json.dumps(cfg), retain=True)

    def on_message(self, cl, userdata, msg):
        try:
            self.handle(msg)
        except (ValueError, TypeError, KeyError, OSError) as e:      # messaggio malformato: lo ignoro
            print('mqtt messaggio ignorato:', msg.topic, e, flush=True)

    def handle(self, msg):
        p = msg.payload.decode(errors='ignore').strip()
        if msg.topic == 'homeassistant/status':
            if p == 'online':                           # Home Assistant riavviato: ripubblico tutto
                self.discovery()
                self.last = None
            return
        what = msg.topic.rsplit('/', 1)[-1]
        if msg.topic.startswith(f'{self.BASE}/cmd/btn/') and what in BUTTONS:
            send_cmd(BUTTONS[what][1])
        elif what == 'tv':
            send_cmd('tv on' if p == 'ON' else 'tv off')
        elif what == 'muto':
            send_cmd('mute on' if p == 'ON' else 'mute off')
        elif what == 'audio_da':
            send_cmd(next((f'audio {k}' for k, n in AUDIO_FROM.items() if n == p), ''))
        elif what == 'timer':
            send_cmd(next((f'sleep {m}' for m, n in SLEEP.items() if n == p), ''))
        elif what == 'raw':
            if send_cmd(f'raw {p}'):
                self.raw_last = p                        # la casella mostra l'ultimo comando inviato
        elif what == 'amp':
            send_cmd('amp on' if p == 'ON' else 'amp off')
        elif what == 'volume':
            send_cmd(f'volume {int(float(p))}')
        elif what == 'disconnect':
            send_cmd('disconnect')
        elif what == 'pair':
            open_pairing()
        elif what in ('vol_bt', 'tv_mode', 'preset', 'tv_style', 'tv_bright', 'bt_pairing'):
            with lock:
                c = load_conf()
                if what == 'vol_bt':
                    c['vol_bt'] = int(float(p))
                elif what == 'bt_pairing':
                    c['bt_pairing'] = 'window' if p == 'Solo su richiesta' else 'always'
                elif what == 'tv_style':
                    c['tv_style'] = next((sid for sid, n in TV_STYLES.items() if n == p), c['tv_style'])
                elif what == 'tv_bright':
                    c['tv_bright'] = next((k for k, n in TV_BRIGHT.items() if n == p), c['tv_bright'])
                elif what == 'tv_mode':
                    c['tv_mode'] = 'off' if p == 'Spenta' else 'on'
                elif p in c['eq']['presets']:
                    c['eq']['preset'] = p
                c = validate(c)
                save_conf(c)
                if what == 'preset':
                    apply_eq(c)
        self.last = None

    def publish_state(self):
        if not self.client or self.error:
            return
        c, s = load_conf(), state()
        track = ' - '.join(x for x in (s['artist'], s['title']) if x)
        out = {'connected': 'ON' if s['connected'] else 'OFF', 'device': s['device'] or 'nessuno',
               'codec': s['codec'] or '-', 'track': track or '-', 'amp': 'ON' if s.get('amp') == 'on' else 'OFF',
               'volume': s.get('volume'), 'vol_bt': c['vol_bt'], 'tv_mode': 'Spenta' if c['tv_mode'] == 'off' else 'Accesa',
               'preset': c['eq']['preset'], 'tv_style': TV_STYLES[c['tv_style']], 'tv_bright': TV_BRIGHT[c['tv_bright']],
               'sleep': SLEEP.get(s.get('sleep_set', 0), SLEEP[0]),
               'bt_pairing': 'Solo su richiesta' if c['bt_pairing'] == 'window' else 'Sempre accettati',
               'tv_on': 'ON' if s.get('tv') == 'on' else 'OFF', 'mute': 'ON' if s.get('mute') == 'on' else 'OFF',
               'audio_from': audio_from(s), 'active': s['cec'].get('active') or '-', 'raw_last': self.raw_last}
        if out != self.last:
            self.client.publish(f'{self.BASE}/state', json.dumps(out), retain=True)
            self.last = out
        bus = {'log': s['cec']['log'], 'devices': s['cec']['devices']}
        if bus != self.last_bus:
            self.client.publish(f'{self.BASE}/cec', json.dumps(bus, ensure_ascii=False), retain=True)
            self.last_bus = bus
        kt = s['cec'].get('key_ts', 0)
        if self.key_ts is not None and kt > self.key_ts:   # tasto del telecomando TV -> evento Home Assistant
            k = s['cec']['key']
            self.client.publish(f'{self.BASE}/event/tasto', json.dumps({'event_type': k if k in KEY_EVENTS else 'altro'}))
        self.key_ts = kt                                 # al primo giro: non ripubblico tasti vecchi


mq = Mqtt()


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def public_conf(self):
        c = load_conf()
        c['mqtt']['password'] = ''
        c['mqtt']['has_password'] = bool(load_conf()['mqtt']['password'])
        c['mqtt_status'] = mq.error or 'connesso'
        c['tv_styles'] = TV_STYLES
        c['pair_left'] = max(0, int(c['pair_until'] - time.time()))
        return c

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            with open(WEB, 'rb') as f:
                self.send(200, f.read(), 'text/html')
        elif self.path == '/api/config':
            self.send(200, self.public_conf())
        elif self.path == '/api/state':
            self.send(200, state())
        else:
            self.send(404, {'error': 'non trovato'})

    def do_POST(self):
        # solo JSON: un altro sito non può inviarlo senza permesso CORS (che non diamo) -> niente CSRF
        if not self.headers.get('Content-Type', '').startswith('application/json'):
            return self.send(415, {'error': 'serve Content-Type: application/json'})
        try:
            n = int(self.headers.get('Content-Length', 0) or 0)
            if n > MAX_BODY:
                return self.send(413, {'error': 'richiesta troppo grande'})
            body = json.loads(self.rfile.read(n) or b'{}')
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.send(400, {'error': 'JSON non valido'})
        if self.path == '/api/cmd':
            return self.send(200 if send_cmd(str(body.get('cmd', ''))) else 400, {})
        if self.path != '/api/config':
            return self.send(404, {'error': 'non trovato'})
        with lock:
            old = load_conf()
            new = body
            if 'mqtt' in new and not new['mqtt'].get('password'):    # password vuota = lascia quella salvata
                new['mqtt'].pop('password', None)
            new.pop('mqtt_status', None)
            new.pop('tv_styles', None)
            new.pop('pair_left', None)
            new.pop('pair_until', None)                 # si apre solo con il comando 'pair'
            if 'mqtt' in new:
                new['mqtt'].pop('has_password', None)
            try:
                c = validate(merge(old, new))
            except (ValueError, TypeError, KeyError) as e:
                return self.send(400, {'error': f'valore non valido: {e}'})
            save_conf(c)
            eq_ok = apply_eq(c) if c['eq'] != old['eq'] else True
        if c['mqtt'] != old['mqtt']:
            mq.restart(c)
        elif c['eq']['presets'].keys() != old['eq']['presets'].keys() and mq.client:
            mq.discovery()                              # nuova lista di preset per Home Assistant
        mq.last = None
        self.send(200, {'ok': True, 'eq_applied': eq_ok, 'config': self.public_conf()})


def selftest():
    b = {'type': 'Peaking', 'freq': 1000, 'gain': 6.0, 'q': 1.0}
    assert abs(biquad_db(b, 1000) - 6.0) < 0.05, biquad_db(b, 1000)
    assert abs(biquad_db(b, 20)) < 0.1
    assert abs(biquad_db({'type': 'Lowshelf', 'freq': 100, 'gain': -6.0, 'q': 0.7}, 20) + 6.0) < 0.3
    assert biquad_db({'type': 'Highpass', 'freq': 100, 'gain': 0, 'q': 0.707}, 20) < -20
    assert preamp_db([b]) <= -5.9 and preamp_db([]) == 0.0
    c = validate(merge(DEFAULTS, {'vol_bt': 300, 'tv_mode': 'x', 'eq': {'preset': 'nessuno', 'presets': {'A': [{'type': 'zz', 'freq': 1e9}]}}}))
    assert c['vol_bt'] == 100 and c['tv_mode'] == 'on' and c['eq']['preset'] == 'A'
    assert c['eq']['presets']['A'][0] == {'type': 'Peaking', 'freq': 20000.0, 'gain': 0.0, 'q': 1.0}
    assert validate(merge(DEFAULTS, {'tv_style': 'boh'}))['tv_style'] == 'aurora'
    assert validate(merge(DEFAULTS, {'tv_bright': 'x'}))['tv_bright'] == 'normale'
    assert validate(merge(DEFAULTS, {'screen': 'x'}))['screen'] == 'normale'
    c = validate(merge(DEFAULTS, {'bt_pairing': 'x', 'pair_until': None}))
    assert c['bt_pairing'] == 'always' and c['pair_until'] == 0.0
    assert RAW.fullmatch('45:44:41') and not RAW.fullmatch('45') and not RAW.fullmatch('45:44;rm')
    assert audio_from({'sys_audio': 'off', 'cec': {}}) == 'Altoparlanti TV'
    assert audio_from({'sys_audio': 'on', 'cec': {'active': 'Yamaha'}}) == 'Raspberry'
    assert all(v[1].split()[0] in ('volume', 'tv', 'reclaim', 'standby', 'scan', 'tvkey', 'player') for v in BUTTONS.values())
    print('selftest ok')


def main():
    c = validate(load_conf())
    save_conf(c)
    apply_eq(c)
    mq.restart(c)

    def pub():
        while True:
            try:
                mq.publish_state()
            except Exception as e:
                print('mqtt:', e, flush=True)
            time.sleep(3)
    threading.Thread(target=pub, daemon=True).start()
    print('pagina web su porta 80', flush=True)
    ThreadingHTTPServer(('', 80), Handler).serve_forever()


if __name__ == '__main__':
    selftest() if '--selftest' in sys.argv else main()
