#!/usr/bin/python3
"""Impianto 5.1 - lettura del bus HDMI-CEC (lanciato da cec-autoon.sh, come root).

  cec-ctl -M | cec-bus.py monitor   messaggi in ingresso/uscita -> /run/impianto/cec-bus.json (ultimi 20),
                                    ingresso attivo, tasti del telecomando TV (play/pausa/brano -> telefono)
  cec-ctl -S | cec-bus.py scan      elenco dispositivi -> /run/impianto/cec-devices.json
  cec-bus.py --selftest
"""
import json
import os
import re
import subprocess
import sys
import time

OUT = '/run/impianto/cec-bus.json'
DEVICES = '/run/impianto/cec-devices.json'
NAMES = {'TV': 'TV', 'Audio System': 'Yamaha', 'Playback Device 1': 'Raspberry', 'all': 'tutti'}
PHYS = {'0.0.0.0': 'TV', '4.0.0.0': 'Yamaha', '4.1.0.0': 'Raspberry'}
# polling periodico di cec-autoon: riempirebbe il registro senza dire nulla
NOISE = {'GIVE_DEVICE_POWER_STATUS', 'REPORT_POWER_STATUS', 'GIVE_AUDIO_STATUS', 'REPORT_AUDIO_STATUS',
         'GIVE_SYSTEM_AUDIO_MODE_STATUS', 'SYSTEM_AUDIO_MODE_STATUS', 'USER_CONTROL_RELEASED', 'POLL'}
OPS = {'STANDBY': 'Standby', 'IMAGE_VIEW_ON': 'Accendi schermo', 'TEXT_VIEW_ON': 'Accendi schermo',
       'ACTIVE_SOURCE': 'Ingresso attivo', 'INACTIVE_SOURCE': 'Ingresso lasciato', 'REQUEST_ACTIVE_SOURCE': 'Chi è attivo?',
       'ROUTING_CHANGE': 'Cambio ingresso', 'ROUTING_INFORMATION': 'Percorso ingresso', 'SET_STREAM_PATH': 'Seleziona ingresso',
       'USER_CONTROL_PRESSED': 'Tasto', 'SET_SYSTEM_AUDIO_MODE': 'Audio di sistema',
       'SYSTEM_AUDIO_MODE_REQUEST': 'Richiesta audio di sistema', 'FEATURE_ABORT': 'Comando rifiutato',
       'REPORT_PHYSICAL_ADDR': 'Indirizzo', 'DEVICE_VENDOR_ID': 'Marca', 'SET_OSD_NAME': 'Nome',
       'GIVE_OSD_NAME': 'Chiede il nome', 'GIVE_PHYSICAL_ADDR': 'Chiede indirizzo', 'GIVE_DEVICE_VENDOR_ID': 'Chiede marca',
       'MENU_REQUEST': 'Menu', 'MENU_STATUS': 'Stato menu', 'CEC_VERSION': 'Versione CEC', 'GET_CEC_VERSION': 'Chiede versione',
       'REPORT_SHORT_AUDIO_DESCRIPTOR': 'Formati audio', 'REQUEST_SHORT_AUDIO_DESCRIPTOR': 'Chiede formati audio',
       'INITIATE_ARC': 'Avvia ARC', 'REPORT_ARC_INITIATED': 'ARC avviato', 'TERMINATE_ARC': 'Chiudi ARC',
       'REQUEST_ARC_INITIATION': 'Chiede ARC', 'SET_MENU_LANGUAGE': 'Lingua menu', 'VENDOR_COMMAND_WITH_ID': 'Comando del produttore',
       'GIVE_FEATURES': 'Chiede funzioni', 'REPORT_FEATURES': 'Funzioni', 'GET_MENU_LANGUAGE': 'Chiede lingua',
       'VENDOR_COMMAND': 'Comando del produttore', 'GIVE_DECK_STATUS': 'Chiede stato lettore'}
# tasti del telecomando TV che comandano il telefono (AVRCP via BlueZ)
PHONE = {'play': 'Play', 'pause': 'Pause', 'pause-play-function': None, 'play-function': 'Play',
         'pause-play': None, 'stop': 'Stop', 'stop-function': 'Stop', 'forward': 'Next', 'backward': 'Previous',
         'fast-forward': 'Next', 'rewind': 'Previous'}
HEAD = re.compile(r'^(Received from|Transmitted by) (.+?) to (.+?) \(\d+ to \d+\): ([A-Z_]+)')


def parse(lines):
    """Raggruppa l'output di cec-ctl -M in messaggi {dir, from, to, op, params}."""
    msg = None
    for line in lines:
        m = HEAD.match(line)
        if m:
            if msg:
                yield msg
            msg = {'dir': 'in' if m[1] == 'Received from' else 'out', 'from': NAMES.get(m[2], m[2]),
                   'to': NAMES.get(m[3], m[3]), 'op': m[4], 'params': {}}
        elif msg and ':' in line and line.startswith('\t') and not line.startswith('\tSequence'):
            k, v = line.strip().split(':', 1)
            if not k.startswith(('Tx', 'Approximate')):
                msg['params'][k.strip()] = value(v.strip())
    if msg:
        yield msg


def value(v):
    """'0x00a0de (Yamaha)' -> 'Yamaha', '165 (0xa5, GIVE_FEATURES)' -> 'GIVE_FEATURES', 'on (0x00)' -> 'on'"""
    m = re.match(r'(.*?) \((?:0x[0-9a-f]+, )?(.+)\)$', v)
    if not m:
        return v
    return m[1] if re.fullmatch(r'0x[0-9a-f]+', m[2]) else m[2]


def describe(m):
    p = m['params']
    detail = ', '.join(p.values())
    if 'abort-msg' in p:
        detail = OPS.get(p['abort-msg'], p['abort-msg'].replace('_', ' ').lower()) + ': non supportato'
    elif 'cec-version' in p:
        detail = p['cec-version'].replace('version-', '').replace('-', '.')
    elif 'phys-addr' in p:
        detail = PHYS.get(p['phys-addr'], p['phys-addr'])
    elif 'ui-cmd' in p:
        detail = p['ui-cmd']
    elif 'sys-aud-status' in p:
        detail = 'acceso' if p['sys-aud-status'] == 'on' else 'spento'
    return {'t': time.strftime('%H:%M:%S'), 'dir': m['dir'], 'from': m['from'], 'to': m['to'],
            'msg': OPS.get(m['op'], m['op'].replace('_', ' ').lower()), 'detail': detail[:60]}


def phone(method):
    """Comando play/pausa/brano al telefono collegato."""
    if method is None:          # tasto play/pausa unico: decide in base allo stato
        method = 'Pause' if bus_state.get('playing') else 'Play'
    out = subprocess.run(['bluetoothctl', 'devices', 'Connected'], capture_output=True, text=True).stdout.split()
    for mac in out[1::3] if out else []:
        path = '/org/bluez/hci0/dev_' + mac.replace(':', '_')
        subprocess.run(['busctl', '--system', 'call', 'org.bluez', path, 'org.bluez.MediaControl1', method],
                       capture_output=True, timeout=5)
    bus_state['playing'] = method in ('Play', 'Next', 'Previous')


def save(path, data):
    with open(path + '.tmp', 'w') as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(path + '.tmp', 0o644)
    os.replace(path + '.tmp', path)


bus_state = {'log': [], 'active': '', 'key': '', 'key_ts': 0, 'playing': True}


def handle(m, act=True):
    if m['op'] == 'ACTIVE_SOURCE':
        bus_state['active'] = PHYS.get(m['params'].get('phys-addr', ''), m['params'].get('phys-addr', ''))
    elif m['op'] in ('ROUTING_CHANGE', 'SET_STREAM_PATH'):
        dst = m['params'].get('new-phys-addr') or m['params'].get('phys-addr', '')
        bus_state['active'] = PHYS.get(dst, dst)
    elif m['op'] == 'USER_CONTROL_PRESSED' and m['dir'] == 'in':
        key = m['params'].get('ui-cmd', '')
        bus_state.update(key=key, key_ts=time.time())
        if act and key in PHONE:
            phone(PHONE[key])
    if m['op'] in NOISE:
        return False
    bus_state['log'] = (bus_state['log'] + [describe(m)])[-20:]
    return True


def scan(lines):
    """cec-ctl -S -> [{nome, tipo, indirizzo, marca, acceso}]"""
    devs, d = [], None
    for line in lines:
        m = re.match(r'\s*System Information for device \d+ \((.+?)\)', line)
        if m:
            d = {'tipo': NAMES.get(m[1], m[1]), 'nome': '', 'indirizzo': '', 'marca': '', 'stato': ''}
            devs.append(d)
        elif d and ':' in line:
            k, v = (x.strip() for x in line.split(':', 1))
            v = v.strip("'")
            if k == 'OSD Name' and 'Timeout' not in v:
                d['nome'] = v
            elif k == 'Physical Address' and 'Timeout' not in v:
                d['indirizzo'] = v
            elif k == 'Vendor ID':
                d['marca'] = v.split('(')[-1].rstrip(')')
            elif k == 'Power Status' and 'Timeout' not in v:
                d['stato'] = v
    return devs


def selftest():
    sample = """Received from TV to all (0 to 15): ACTIVE_SOURCE (0x82):
\tphys-addr: 0.0.0.0
\tSequence: 1 Rx Timestamp: 1.0s
Transmitted by Playback Device 1 to Audio System (4 to 5): GIVE_AUDIO_STATUS (0x71)
Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_PRESSED (0x44):
\tui-cmd: select (0x00)
Received from Audio System to all (5 to 15): SET_SYSTEM_AUDIO_MODE (0x72):
\tsys-aud-status: off (0x00)
""".splitlines()
    msgs = list(parse(sample))
    assert [m['op'] for m in msgs] == ['ACTIVE_SOURCE', 'GIVE_AUDIO_STATUS', 'USER_CONTROL_PRESSED', 'SET_SYSTEM_AUDIO_MODE']
    shown = [handle(m, act=False) for m in msgs]
    assert shown == [True, False, True, True]
    assert bus_state['active'] == 'TV' and bus_state['key'] == 'select'
    assert bus_state['log'][0]['msg'] == 'Ingresso attivo' and bus_state['log'][0]['from'] == 'TV'
    assert bus_state['log'][2]['detail'] == 'spento'
    assert value('0x00a0de (Yamaha)') == 'Yamaha' and value('165 (0xa5, GIVE_FEATURES)') == 'GIVE_FEATURES'
    assert value('on (0x00)') == 'on' and value("'TV Sala'") == "'TV Sala'"
    ab = describe({'dir': 'in', 'from': 'TV', 'to': 'Raspberry', 'op': 'FEATURE_ABORT',
                   'params': {'abort-msg': 'GIVE_FEATURES', 'reason': 'unrecognized-op'}})
    assert ab['detail'] == 'Chiede funzioni: non supportato', ab
    devs = scan("""\tSystem Information for device 0 (TV) from device 4 (Playback Device 1):
\t\tPhysical Address           : 0.0.0.0
\t\tVendor ID                  : 0x00903e (Philips)
\t\tOSD Name                   : 'TV Sala'
\t\tPower Status               : On
\tSystem Information for device 5 (Audio System) from device 4 (Playback Device 1):
\t\tOSD Name                   : Tx, OK, Rx, Timeout
""".splitlines())
    assert devs[0] == {'tipo': 'TV', 'nome': 'TV Sala', 'indirizzo': '0.0.0.0', 'marca': 'Philips', 'stato': 'On'}
    assert devs[1]['tipo'] == 'Yamaha' and devs[1]['nome'] == ''
    print('selftest ok')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
    elif sys.argv[1:] == ['scan']:
        save(DEVICES, scan(sys.stdin))
    else:
        for m in parse(line.rstrip('\n') for line in sys.stdin):
            if handle(m):
                save(OUT, {k: bus_state[k] for k in ('log', 'active', 'key', 'key_ts')})
