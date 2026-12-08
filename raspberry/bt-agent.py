#!/usr/bin/python3
"""Agente Bluetooth "Just Works": accoppiamento senza conferma, dispositivi resi fidati
(così si ricollegano da soli), adattatore sempre visibile e accoppiabile."""
import json
import time

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

AGENT_PATH = '/impianto/agent'
PROPS = 'org.freedesktop.DBus.Properties'
CONF = '/etc/impianto/config.json'


def pairing_open(now=None):
    """Nuovi telefoni accettati? Sempre, oppure solo fino a 'pair_until' in modalità 'window'."""
    try:
        with open(CONF) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return True                                     # nessuna config: comportamento di sempre
    if c.get('bt_pairing') != 'window':
        return True
    return (now or time.time()) < float(c.get('pair_until') or 0)


class Rejected(dbus.DBusException):
    _dbus_error_name = 'org.bluez.Error.Rejected'


def trust(bus, path):
    try:
        dbus.Interface(bus.get_object('org.bluez', path), PROPS).Set('org.bluez.Device1', 'Trusted', True)
    except dbus.DBusException:
        pass


class Agent(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, AGENT_PATH)
        self.bus = bus

    @dbus.service.method('org.bluez.Agent1', in_signature='', out_signature='')
    def Release(self):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='os', out_signature='')
    def AuthorizeService(self, device, uuid):
        trust(self.bus, device)

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='s')
    def RequestPinCode(self, device):
        if not pairing_open():
            raise Rejected('accoppiamento chiuso')
        return '0000'

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='u')
    def RequestPasskey(self, device):
        if not pairing_open():
            raise Rejected('accoppiamento chiuso')
        return dbus.UInt32(0)

    @dbus.service.method('org.bluez.Agent1', in_signature='ouq', out_signature='')
    def DisplayPasskey(self, device, passkey, entered):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='os', out_signature='')
    def DisplayPinCode(self, device, pincode):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='ou', out_signature='')
    def RequestConfirmation(self, device, passkey):
        if not pairing_open():
            raise Rejected('accoppiamento chiuso')
        trust(self.bus, device)

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='')
    def RequestAuthorization(self, device):
        trust(self.bus, device)

    @dbus.service.method('org.bluez.Agent1', in_signature='', out_signature='')
    def Cancel(self):
        pass


def main():
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    Agent(bus)
    mgr = dbus.Interface(bus.get_object('org.bluez', '/org/bluez'), 'org.bluez.AgentManager1')
    mgr.RegisterAgent(AGENT_PATH, 'NoInputNoOutput')
    mgr.RequestDefaultAgent(AGENT_PATH)
    adapter = dbus.Interface(bus.get_object('org.bluez', '/org/bluez/hci0'), PROPS)
    # bluetoothd all'avvio a volte risponde "Failed" se l'adattatore si sta ancora accendendo
    for prop, val in (('Alias', 'Impianto-5.1'), ('Powered', True)):
        for _ in range(10):
            try:
                if adapter.Get('org.bluez.Adapter1', prop) != val:
                    adapter.Set('org.bluez.Adapter1', prop, val)
                break
            except dbus.DBusException as e:
                print(f'{prop}: {e}, riprovo', flush=True)
                time.sleep(1)

    # accoppiamento sempre aperto oppure solo per qualche minuto dal pulsante (config.json, impostato dalla pagina web)
    def sync_pairing():
        want = pairing_open()
        for prop in ('Pairable', 'Discoverable'):
            try:
                if bool(adapter.Get('org.bluez.Adapter1', prop)) != want:
                    adapter.Set('org.bluez.Adapter1', prop, want)
                    print(f'{prop} -> {want}', flush=True)
            except dbus.DBusException as e:
                print(f'{prop}: {e}', flush=True)
        return True                                     # GLib: continua a richiamarmi
    sync_pairing()
    GLib.timeout_add_seconds(3, sync_pairing)

    # un dispositivo appena accoppiato o connesso diventa fidato (riconnessione automatica)
    def on_props(iface, changed, invalidated, path=None):
        if iface == 'org.bluez.Device1' and (changed.get('Paired') or changed.get('Connected')):
            trust(bus, path)
    bus.add_signal_receiver(on_props, 'PropertiesChanged', PROPS, 'org.bluez', path_keyword='path')
    print('agente Just Works registrato', flush=True)
    GLib.MainLoop().run()


if __name__ == '__main__':
    main()
