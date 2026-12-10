# Impianto 5.1 — il tuo vecchio ampli diventa un impianto Bluetooth intelligente

![Aurora boreale sulla TV mentre suona un brano](docs/img/tv-aurora.jpg)

## A cosa serve

Hai un amplificatore home theater 5.1 (nel nostro caso uno Yamaha) collegato alla TV.
Suona benissimo, ma **non ha il Bluetooth**. Per ascoltare la musica del telefono
servirebbero cavi, telecomandi e l'accensione manuale di tutto.

Questo progetto risolve il problema con un **Raspberry Pi** (un piccolo computer da circa
40 €) collegato all'ampli con un cavo HDMI. Una volta installato:

- **Prendi il telefono e ti colleghi via Bluetooth a "Impianto-5.1"**: fine.
- L'**ampli si accende da solo** e si porta al volume che hai scelto.
- La **TV si accende** e mostra un'animazione rilassante che **si muove a ritmo di musica**,
  con titolo, artista, ora e barra di avanzamento del brano.
  Se preferisci, la TV può restare spenta: suona solo l'ampli.
- Quando ti scolleghi (o esci di casa col telefono), **dopo pochi secondi si spegne tutto**.
- Da una **pagina web** (dal telefono o dal PC) regoli l'**equalizzatore**, il volume, lo stile
  dello schermo e chi può collegarsi.
- Tutto è comandabile anche da **Home Assistant**, la domotica di casa.

Nessun telecomando, nessun cavo da collegare, nessuna app da installare.

---

## Come si usa (per tutti i giorni)

| Vuoi… | Fai così |
|---|---|
| Ascoltare musica | Sul telefono apri il Bluetooth e tocca **Impianto-5.1**. Poi avvia la musica in qualsiasi app. |
| Smettere | Scollega il Bluetooth (o spegnilo). Dopo ~5 secondi ampli e TV vanno in standby. |
| Alzare/abbassare | Usa i tasti del volume del telefono, oppure il cursore "Volume ampli" nella pagina web o in Home Assistant. |
| Spegnere la TV ma continuare ad ascoltare | Spegni la TV col suo telecomando: l'ampli resta acceso. Se si spegnesse, l'impianto lo riaccende da solo finché il telefono è collegato. |
| Accendere la TV mentre ascolti | Accendila col suo telecomando: anche se all'avvio la TV passa ai canali, entro pochi secondi l'impianto riporta TV e ampli sulla musica. |
| Cambiare l'animazione sulla TV | Pagina web → **Schermo della TV** → scegli uno dei 10 stili. Cambia in 2 secondi. |
| Regolare il suono | Pagina web → **Equalizzatore**. Scegli un preset (Piatto, Musica, Notte) o crea il tuo. |
| Collegare un telefono nuovo | Con "Sempre accettati" basta collegarsi. Con "Solo su richiesta" premi prima **Accoppia nuovo telefono**: hai 3 minuti. |

La prima volta che un telefono si collega non c'è nessun codice da confermare.
I telefoni già collegati in passato vengono riconosciuti sempre.

---

## Lo schermo della TV: 10 stili

Ogni stile reagisce alla musica: i colori pulsano coi bassi, le linee seguono la forma
dell'onda sonora. In basso a sinistra compaiono titolo, artista e album; in basso c'è la
barra di avanzamento; in alto ora, data, nome del telefono e qualità audio.
Se il telefono non invia il titolo, compare "In riproduzione dal …" oppure "In pausa".

| | |
|---|---|
| **Aurora boreale** — veli di luce che ondeggiano ![](docs/img/tv-aurora.jpg) | **Aurora notturna** — la stessa aurora, più tenue per la sera ![](docs/img/tv-notturna.jpg) |
| **Nebulosa** — nubi cosmiche e stelle che brillano ![](docs/img/tv-nebulosa.jpg) | **Oceano** — onde blu e bolle che salgono ![](docs/img/tv-oceano.jpg) |
| **Tramonto** — cielo caldo che sfuma ![](docs/img/tv-tramonto.jpg) | **Spettro classico** — le barre dell'equalizzatore, come nei vecchi stereo ![](docs/img/tv-spettro.jpg) |
| **Anello sonoro** — un cerchio di barre che ruota ![](docs/img/tv-anello.jpg) | **Viaggio stellare** — stelle che corrono verso di te, più veloci coi bassi ![](docs/img/tv-stelle.jpg) |
| **Brace** — fuoco lento e scintille che salgono ![](docs/img/tv-brace.jpg) | **Minimale** — solo una linea sottile sul nero ![](docs/img/tv-minimale.jpg) |

---

## La pagina web

Apri il browser e vai su **http://impianto51.local** (oppure sull'indirizzo IP del Raspberry,
per esempio `http://192.168.1.50`). Funziona solo dalla rete di casa.

![La pagina web sul computer](docs/img/web-desktop.png)

Cosa trovi, dall'alto in basso:

1. **Stato** — quale telefono è collegato, che brano suona, se ampli e TV sono accesi.
   Pulsanti per spegnere tutto, spegnere solo la TV o scollegare il telefono, e il volume dell'ampli.
2. **Alla connessione del telefono** — se la TV deve accendersi o restare spenta, e a che
   volume deve partire l'ampli (consigliato 50–60).
3. **Nuovi telefoni Bluetooth** — "Sempre accettati" (comodo) oppure "Solo su richiesta"
   (più sicuro: l'impianto è invisibile ai vicini finché non premi "Accoppia nuovo telefono").
4. **Schermo della TV** — i 10 stili qui sopra.
5. **Equalizzatore** — vedi sotto.
6. **Home Assistant** — indirizzo e credenziali del server MQTT (solo se usi Home Assistant).

Ogni modifica si salva da sola e si sente subito.

<img src="docs/img/web-telefono.png" alt="La pagina web sul telefono" width="320">

### L'equalizzatore, spiegato semplice

L'equalizzatore serve a **dare più o meno forza a certe "zone" del suono**: i bassi (a sinistra
del grafico), le voci (al centro), gli alti brillanti (a destra).

- **Trascina un pallino** in su per rinforzare quella zona, in giù per attenuarla.
- **Rotella del mouse** (o due dita sul telefono) sopra un pallino: allarga o stringe la zona.
- **+ Aggiungi banda** per un pallino in più, la **X** per toglierlo, **Azzera** per ripartire da piatto.
- **Salva come…** per conservare la tua regolazione con un nome.

Il volume generale viene abbassato in automatico quanto serve per non distorcere mai
(la scritta "preamp" ti dice di quanto). Dietro c'è
[CamillaDSP](https://github.com/HEnquist/camilladsp), un motore audio professionale che lavora a
64 bit: anche con molte bande il suono resta pulito.

---

## Home Assistant

Se in casa usi [Home Assistant](https://www.home-assistant.io/), l'impianto compare **da solo**
come dispositivo "Impianto 5.1" (serve l'integrazione MQTT con Mosquitto). Basta inserire
indirizzo, utente e password del server MQTT nella pagina web.

<img src="docs/img/homeassistant.png" alt="La sezione Impianto 5.1 nella plancia di Home Assistant" width="390">

Cosa ottieni:

| Entità | A cosa serve |
|---|---|
| Telefono connesso | sì/no, utile per le automazioni ("quando arrivo a casa e mi collego, abbassa le luci") |
| Telefono, Codec, Brano | chi è collegato e cosa sta suonando |
| Ampli | interruttore acceso/spento |
| Volume ampli | cursore del volume |
| Equalizzatore | scegli il preset |
| Schermo TV | scegli lo stile dell'animazione |
| TV alla connessione | accesa o spenta quando ti colleghi |
| Volume alla connessione | volume di partenza |
| Nuovi telefoni | sempre accettati / solo su richiesta |
| Scollega telefono, Accoppia nuovo telefono | pulsanti |

### La pagina HDMI-CEC

HDMI-CEC è il "linguaggio" con cui TV, ampli e Raspberry si parlano attraverso il cavo HDMI
(è quello che permette a un telecomando di accendere tutto). Dalla sezione Impianto 5.1, il
pulsante con l'icona HDMI apre una pagina dedicata con **tutti i comandi** e **tutto quello che passa sul cavo**:

| Gruppo | Cosa c'è |
|---|---|
| Stato | TV accesa/spenta, ampli acceso/spento, muto, chi ha l'ingresso attivo, volume |
| Audio da | **Raspberry**, **TV tramite Yamaha** (l'audio della TV esce dall'ampli) oppure **Altoparlanti TV** (ampli escluso) |
| Comandi | Volume +/−, Mostra impianto sulla TV, Riprendi ingresso, Standby di tutto, Rileggi dispositivi |
| Telecomando della TV | frecce, OK, Indietro, Home inviati alla TV (dipende dalla TV se li accetta) |
| Comando libero | per esperti: un comando CEC in esadecimale, per esempio `45:44:41` (tasto volume su allo Yamaha) |
| Messaggi sul bus | gli ultimi 20 messaggi in ingresso (⬅) e in uscita (➡), tradotti in italiano |
| Dispositivi collegati | nome, indirizzo HDMI, marca e stato di ogni apparecchio |
| Ultimo tasto del telecomando TV | i tasti premuti sul telecomando della TV quando mostra l'impianto: utili nelle automazioni |

**Il telecomando della TV comanda il telefono:** quando la TV mostra l'impianto, i tasti
▶ ⏸ ⏹ ⏭ ⏮ del telecomando della TV mettono in pausa, riprendono o cambiano brano sul telefono.

Il file [homeassistant-sezione.json](homeassistant-sezione.json) contiene la sezione della
plancia mostrata sopra (usa le card `button-card` e `card-mod`, installabili da HACS).

---

## Cosa serve

- **Raspberry Pi 3** (o più recente) con alimentatore e scheda microSD da 16 GB
- Cavo **HDMI** dal Raspberry all'**ingresso HDMI dell'ampli**
- Ampli e TV con **HDMI-CEC** attivo (Yamaha lo chiama "Controllo HDMI", Philips "EasyLink",
  Samsung "Anynet+", LG "SimpLink", Sony "Bravia Sync")
- Rete Wi-Fi di casa

---

## Installazione (per chi ha un po' di dimestichezza)

Partendo da **Raspberry Pi OS Lite 64 bit** (Debian 13 "trixie"), con SSH attivo.

```bash
# 1. pacchetti
sudo apt install bluez bluez-alsa-utils v4l-utils jq python3-pygame python3-dbus \
  python3-gi python3-paho-mqtt python3-websocket libegl1 libegl-mesa0 libgles2 \
  libasound2-plugins nftables unattended-upgrades

# 2. CamillaDSP (binario aarch64 da https://github.com/HEnquist/camilladsp/releases)
sudo install -m755 camilladsp /usr/local/bin/

# 3. file del progetto
sudo mkdir -p /opt/impianto/web /etc/impianto
sudo install -m755 raspberry/*.py /opt/impianto/
sudo install -m644 raspberry/web/index.html /opt/impianto/web/
sudo install -m755 raspberry/cec-autoon.sh /usr/local/bin/
sudo install -m644 raspberry/asound.conf /etc/asound.conf
sudo install -m644 raspberry/nftables.conf /etc/nftables.conf
sudo install -m644 raspberry/config/tmpfiles-impianto.conf /etc/tmpfiles.d/impianto.conf
sudo cp -r raspberry/systemd/* /etc/systemd/system/
# copia anche le righe di raspberry/config/bluetooth-main.conf in /etc/bluetooth/main.conf

# 4. utente di servizio per la pagina web
sudo useradd -r -s /usr/sbin/nologin -G audio,bluetooth impianto
sudo chown impianto:impianto /etc/impianto

# 5. avvio
echo snd-aloop | sudo tee /etc/modules-load.d/aloop.conf
sudo systemctl daemon-reload
sudo systemctl enable --now nftables camilladsp bluealsa bluealsa-aplay \
  impianto-bt-agent cec-autoon impianto-display impianto-web
```

In `systemd/impianto-display.service` cambia `User=pi` col tuo utente.

### Come funziona dentro

```
Telefono ──Bluetooth──▶ bluealsa ──▶ CamillaDSP (equalizzatore) ──▶ analizzatore ──▶ HDMI ──▶ Ampli 5.1 ──▶ TV
                                                                          │
                                                                          └──▶ animazione sulla TV
cec-autoon.sh  ── accende/spegne ampli e TV via HDMI-CEC, tiene acceso l'ampli, regola il volume
cec-bus.py     ── ascolta i messaggi HDMI-CEC, tasti del telecomando TV → telefono
bt-agent.py    ── accetta i telefoni, gestisce "Solo su richiesta"
impianto-web.py── pagina web + ponte MQTT verso Home Assistant
impianto-display.py ── i 10 stili animati (pygame, accelerazione grafica)
```

| File | Ruolo |
|---|---|
| `raspberry/bt-agent.py` | accoppiamento Bluetooth senza codice, modalità "solo su richiesta" |
| `raspberry/cec-autoon.sh` | unico programma che parla con ampli e TV via HDMI-CEC |
| `raspberry/cec-bus.py` | registro dei messaggi CEC, elenco dispositivi, tasti del telecomando TV (`--selftest`) |
| `raspberry/impianto-display.py` | animazioni sulla TV (`--style nome` per provarne uno, `--selftest`) |
| `raspberry/impianto-web.py` | pagina web sulla porta 80 e MQTT (`--selftest`) |
| `raspberry/web/index.html` | la pagina web |
| `raspberry/asound.conf` | percorso dell'audio (ALSA) |
| `raspberry/nftables.conf` | firewall: SSH e pagina web solo dalla rete di casa |
| `raspberry/systemd/` | i servizi che partono all'accensione |

### Sicurezza

- La pagina web e SSH rispondono **solo alla rete di casa** (firewall).
- La pagina web gira con un utente senza privilegi e in un ambiente isolato.
- La password MQTT è salvata solo sul Raspberry e non viene mai mostrata nella pagina.
- Con "Solo su richiesta" l'impianto non è visibile ai vicini via Bluetooth.
- Aggiornamenti di sicurezza automatici e watchdog che riavvia il Raspberry se si blocca.

### Problemi comuni

| Problema | Soluzione |
|---|---|
| La TV resta nera | Controlla che sia sull'ingresso HDMI dell'ampli. Alcune TV si svegliano lente: riprova a ricollegarti. |
| Non compare il titolo | Dipende dall'app/telefono: alcune app non inviano titolo e artista via Bluetooth. |
| L'ampli non si accende | Attiva HDMI-CEC ("Controllo HDMI") nel menu dell'ampli. |
| Non trovo "Impianto-5.1" nel Bluetooth | Probabilmente è su "Solo su richiesta": premi "Accoppia nuovo telefono". |
