<div align="center">

# 🎵 Impianto 5.1

### Il tuo vecchio home theater diventa un impianto Bluetooth intelligente<br>e il Raspberry diventa **il telecomando di tutta la casa audio-video**

<p>
<img alt="Raspberry Pi" src="https://img.shields.io/badge/Raspberry%20Pi-3-C51A4A?logo=raspberrypi&logoColor=white">
<img alt="Bluetooth" src="https://img.shields.io/badge/Bluetooth-aptX%20HD%20%C2%B7%20aptX%20%C2%B7%20SBC-0082FC?logo=bluetooth&logoColor=white">
<img alt="HDMI-CEC" src="https://img.shields.io/badge/HDMI--CEC-controllo%20completo-8B5CF6">
<img alt="Home Assistant" src="https://img.shields.io/badge/Home%20Assistant-MQTT%20discovery-18BCF2?logo=homeassistant&logoColor=white">
<img alt="CamillaDSP" src="https://img.shields.io/badge/Equalizzatore-CamillaDSP%2064%20bit-4FE0B0">
<img alt="Lingua" src="https://img.shields.io/badge/lingua-italiano-009246">
</p>

<img src="docs/img/tv-aurora.jpg" alt="Aurora boreale sulla TV mentre suona un brano" width="100%">

**Ti colleghi col telefono → si accende tutto → la TV balla con la musica → ti scolleghi → si spegne tutto.**<br>
Nessun telecomando, nessun cavo, nessuna app da installare.

</div>

---

## ✨ In breve

<table>
<tr>
<td width="33%" valign="top">

### 📱 Un tocco e suona
Ti colleghi via Bluetooth a **Impianto-5.1**. L'ampli si accende da solo, si porta al volume che preferisci e suona la musica del telefono su tutto il 5.1.

</td>
<td width="33%" valign="top">

### 🌌 La TV si accende e danza
Venti animazioni che **si muovono a ritmo di musica**, con titolo, artista, ora e barra di avanzamento del brano.

</td>
<td width="33%" valign="top">

### 💤 Ti scolleghi e si spegne tutto
Esci di casa o spegni il Bluetooth: dopo 5 secondi ampli e TV vanno in standby. Zero sprechi.

</td>
</tr>
<tr>
<td valign="top">

### 🎛️ Equalizzatore da studio
Una curva che **trascini col dito**, motore professionale a 64 bit, protezione automatica dalla distorsione.

</td>
<td valign="top">

### 🕹️ Un telecomando per tutto
Il Raspberry comanda **TV e ampli via HDMI-CEC**: accensione, volume, muto, ingressi, sorgente audio, tasti della TV. Tutto da Home Assistant, oppure dal **telecomando della TV** con un menu sullo schermo.

</td>
<td valign="top">

### 🏠 Domotica integrata
Compare **da solo** in Home Assistant con 34 comandi e sensori, pronti per plance e automazioni.

</td>
</tr>
</table>

---

## 🤔 A cosa serve

Hai un **amplificatore home theater 5.1** collegato alla TV (qui uno Yamaha HTR-2071 con una TV Philips).
Suona benissimo, ma **non ha il Bluetooth**. Ascoltare la musica del telefono vorrebbe dire cavi,
tre telecomandi, scegliere l'ingresso giusto e ricordarsi di spegnere tutto.

Questo progetto risolve il problema con un **Raspberry Pi** (un computer grande come un mazzo di carte,
circa 40 €) collegato all'ampli con **un solo cavo HDMI**. Da lì il Raspberry:

- 🎧 **riceve la musica** dal telefono via Bluetooth, in alta qualità (aptX HD, aptX o SBC);
- 🔊 **la manda all'ampli** attraverso l'HDMI, passando per un equalizzatore preciso;
- 📺 **disegna sulla TV** un'animazione che reagisce alla musica;
- 🕹️ **diventa il telecomando di tutto l'impianto**: grazie all'HDMI-CEC, il "linguaggio"
  con cui TV e ampli si parlano nel cavo HDMI, accende, spegne, alza il volume, cambia ingresso
  e sorgente audio di TV e ampli, e ascolta tutto quello che si dicono;
- 🏠 **mette tutti questi comandi in Home Assistant**, così li usi dalla plancia di casa,
  dal telefono o nelle automazioni ("quando arrivo a casa, fai partire la musica").

---

## 📅 Come si usa tutti i giorni

| Vuoi… | Fai così |
|---|---|
| 🎵 **Ascoltare musica** | Sul telefono apri il Bluetooth e tocca **Impianto-5.1**. Avvia la musica in qualsiasi app. |
| ⏹️ **Smettere** | Scollega il Bluetooth (o spegnilo). Dopo ~5 secondi ampli e TV vanno in standby. |
| 🔉 **Alzare o abbassare** | Tasti del volume del telefono, oppure il cursore "Volume" nella pagina web o in Home Assistant. |
| 🌙 **Spegnere la TV e continuare ad ascoltare** | Spegni la TV col suo telecomando: l'ampli resta acceso. Se si spegnesse, l'impianto lo riaccende finché il telefono è collegato. |
| 📺 **Accendere la TV mentre ascolti** | Accendila col suo telecomando: anche se all'avvio passa ai canali, entro pochi secondi l'impianto riporta TV e ampli sulla musica. |
| 🎨 **Cambiare l'animazione** | Dal divano: **frecce ◀ ▶ del telecomando della TV**, il nome dello stile compare a schermo. Oppure pagina web o Home Assistant → **Schermo TV**. |
| 📋 **Aprire il menu sulla TV** | Premi **OK** sul telecomando della TV (vedi sotto). |
| ⏯️ **Pausa o brano successivo dal divano** | Premi **SU** sul telecomando della TV: compare il lettore «« ▶ »». |
| 😴 **Addormentarti con la musica** | Menu → **Timer di spegnimento**: 15, 30, 60 o 90 minuti e poi si spegne tutto. |
| 🎚️ **Regolare il suono** | Pagina web → **Equalizzatore**: preset Piatto, Musica, Notte o il tuo. |
| 🔐 **Collegare un telefono nuovo** | Con "Sempre accettati" basta collegarsi. Con "Solo su richiesta" premi prima **Accoppia nuovo telefono**: hai 3 minuti. |

> La prima volta che un telefono si collega non c'è nessun codice da confermare.
> I telefoni già collegati vengono riconosciuti sempre.

---

## 🌌 Lo schermo della TV: 20 stili

<img src="docs/img/tv-mosaico.jpg" alt="Gli 11 stili originali dello schermo TV" width="100%">

Ogni stile **reagisce alla musica**: i colori pulsano coi bassi, le linee seguono l'onda sonora e ogni
**colpo di cassa** dà una spinta all'animazione. Un guadagno automatico le fa muovere bene anche a volume basso.

**Nuovo: Respiro** 🧘, uno stile yoga ispirato al filo che segue il mouse su un sito di yoga:
cinque fili color terracotta, zafferano, salvia, rosa e lavanda
che si inseguono lasciando una scia, un alone al centro che respira lentamente (un respiro ogni 10 secondi)
e cerchi che si allargano come onde sull'acqua a ogni colpo della musica.
In basso titolo, artista, album e avanzamento del brano; in alto ora, data, telefono e qualità audio.
Se l'app del telefono non invia il titolo compare "In riproduzione dal …" oppure "In pausa".
Gira a **30 fotogrammi al secondo** in Full HD, con l'accelerazione grafica del Raspberry.

### ✨ Nove stili da visualizzatore musicale

<img src="docs/img/tv-mosaico-nuovi.jpg" alt="I nove stili da visualizzatore musicale" width="100%">

Ispirati ai visualizzatori classici dei lettori musicali per PC: ogni fotogramma riprende il precedente
**ingrandito, ruotato e sfumato**, così ogni forma lascia una scia che vola via e il disegno non è mai uguale.
Vortice, Spirale ipnotica e Tunnel di luce **invertono il verso di rotazione** su un colpo forte della musica,
al massimo ogni 12-25 secondi: il giro rallenta e riparte dall'altra parte.

| Stile | Com'è | Come reagisce alla musica |
|---|---|---|
| 🌀 **Vortice** | un anello d'onda che gira e viene risucchiato in un vortice di luce | più bassi, più forte il risucchio |
| 💥 **Supernova** | una stella al centro che esplode in nuvole di scintille | un'esplosione a ogni colpo |
| 〰️ **Onda neon** | l'onda del suono che sale lasciando una scia a strati | ogni banda del suono piega l'onda |
| 🧲 **Magnetosfera** | centinaia di particelle che orbitano attorno a tre poli in movimento | i bassi stringono le orbite, i colpi le sparpagliano |
| 🎆 **Fuochi d'artificio** | razzi che salgono ed esplodono in corolle colorate | un razzo a ogni colpo |
| 🍥 **Spirale ipnotica** | sei bracci di luci colorate avvolti a spirale | girano più in fretta col volume |
| 📊 **Spettro in profondità** | le barre dello spettro, a specchio, che volano verso di te | ogni barra è una banda del suono |
| ⬡ **Tunnel di luce** | un esagono luminoso che diventa un tunnel ondeggiante | si allarga e si accende a ogni colpo |
| 🎀 **Nastri di seta** | tre nastri colorati che si avvolgono nello spazio | più musica, più veloci e più ampi |

<details>
<summary><b>👀 Guarda gli stili uno per uno</b></summary>
<br>

| | |
|---|---|
| **Aurora boreale** — veli di luce che ondeggiano ![](docs/img/tv-aurora.jpg) | **Aurora notturna** — più tenue, per la sera ![](docs/img/tv-notturna.jpg) |
| **Nebulosa** — nubi cosmiche e stelle che brillano ![](docs/img/tv-nebulosa.jpg) | **Oceano** — onde di luce e bolle che salgono ![](docs/img/tv-oceano.jpg) |
| **Tramonto** — un sole caldo sull'orizzonte ![](docs/img/tv-tramonto.jpg) | **Spettro classico** — le barre dei vecchi stereo ![](docs/img/tv-spettro.jpg) |
| **Anello sonoro** — un cerchio di barre che respira ![](docs/img/tv-anello.jpg) | **Viaggio stellare** — stelle che accelerano coi bassi ![](docs/img/tv-stelle.jpg) |
| **Brace** — fuoco lento e scintille ![](docs/img/tv-brace.jpg) | **Minimale** — una linea luminosa che danza sul nero ![](docs/img/tv-minimale.jpg) |

</details>


---

## 📺 Il telecomando della TV comanda anche l'impianto

Non serve il telefono né un'app: **il telecomando che usi già per la TV** comanda anche la musica e lo schermo.
I tasti viaggiano dalla TV al Raspberry dentro il cavo HDMI (HDMI-CEC), e il Raspberry risponde disegnando
menu e pannelli sopra l'animazione. La musica non si interrompe mai.

Funziona quando sulla TV si vede l'animazione dell'impianto. Bastano **cinque tasti**:

| Tasto | Con nessun menu aperto | Nel menu | Nel lettore |
|:---:|---|---|---|
| **◀ ▶** | cambia animazione | cambia il valore della riga scelta | sceglie il pulsante |
| **▲ ▼** | **▼** giro automatico, poi riposo · **▲** torna indietro, poi apre il lettore | sceglie la riga | chiude il lettore |
| **OK** | apre il menu | conferma e chiude (su *Informazioni* apre i dettagli) | preme il pulsante scelto |

Menu e lettore **si chiudono da soli dopo 10 secondi** senza tasti premuti.

### 🎨 Cambiare animazione con le frecce

<img src="docs/img/tv-cambio-stile.jpg" alt="Il nome dello stile compare al centro dopo aver premuto una freccia" width="100%">

Premi **◀** o **▶** e passi allo stile precedente o successivo, in giro: dopo l'ultimo torna il primo.
Al centro compaiono per 3 secondi il **nome dello stile** e la sua posizione, per esempio "Stile 1 di 20".
La scelta resta salvata anche dopo lo spegnimento, e la vedi aggiornata nella pagina web e in Home Assistant.

### 📋 Il menu: tasto OK

<img src="docs/img/tv-menu.jpg" alt="Il menu dell'impianto sulla TV" width="100%">

Premi **OK** e al centro dello schermo si apre il menu, mentre lo sfondo si scurisce un po'.
Con **▲ ▼** scegli la riga, evidenziata in colore. Con **◀ ▶** cambi il valore, indicato tra ‹ ›,
e la modifica **si sente o si vede subito**, senza dover confermare.

| Voce | A cosa serve | Valori |
|---|---|---|
| 🎨 **Stile schermo** | sceglie l'animazione, come le frecce ma vedendo l'elenco | i 20 stili |
| 🎚️ **Equalizzatore** | cambia il "carattere" del suono | Piatto, Musica, Notte e i preset creati nella pagina web |
| 😴 **Timer di spegnimento** | per addormentarsi con la musica: allo scadere scollega il telefono e spegne ampli e TV. Il menu mostra i minuti che restano | no, 15, 30, 60, 90 minuti |
| 🌙 **Luminosità animazione** | per la sera o per non disturbare: *Attenuata* scurisce l'animazione, *Solo testo* lascia lo sfondo nero con titolo e ora | Normale, Attenuata, Solo testo |
| ℹ️ **Informazioni** | con OK mostra i dettagli tecnici, utili se qualcosa non va | vedi sotto |
| ✖️ **Chiudi** | con OK chiude subito il menu | |

Il timer si annulla da solo quando scolleghi il telefono. Per toglierlo prima, rimettilo su "no".

<img src="docs/img/tv-menu-info.jpg" alt="Il menu con le informazioni aperte" width="100%">

**Informazioni** mostra l'**indirizzo della pagina web** da aprire nel browser, il **segnale Wi-Fi**
del Raspberry e la sua **temperatura**. Se il Wi-Fi è basso, la musica può interrompersi; se la temperatura
supera gli 80 °C, il Raspberry rallenta.

### ⏯️ Il lettore: tasto SU

<img src="docs/img/tv-lettore.jpg" alt="Il pannello del lettore con precedente, play e successivo" width="100%">

Premi **▲** e compare il pannello del lettore, con in alto il titolo del brano (se il telefono lo invia):

| Pulsante | Cosa fa sul telefono |
|:---:|---|
| ⏮ | torna al **brano precedente** |
| ▶ / ⏸ | **play o pausa**: l'icona mostra cosa succede premendo OK |
| ⏭ | passa al **brano successivo** |

Si apre col pulsante centrale già scelto: per mettere in pausa basta **▲** e poi **OK**.
Con **◀ ▶** ti sposti sugli altri pulsanti. Il pannello resta aperto, così puoi saltare più brani di fila.
Lo chiudi con **▲** o **▼**, oppure si chiude da solo.

> **Perché questi tasti e non quelli del telecomando?** Non tutte le TV inoltrano tutti i tasti.
> La Philips di questo impianto manda OK e le quattro frecce, ma tiene per sé Indietro e Play/Pausa.
> Per questo il lettore sta nel pannello del tasto SU, e i menu si chiudono da soli invece di usare Indietro.
> Il comando play/pausa usa il Bluetooth standard (AVRCP): funziona con la gran parte dei telefoni e delle app,
> ma qualche app potrebbe ignorarlo.


### 🌙 Giro automatico e riposo: tasto GIÙ

| Giro automatico (▼ una volta) | Schermo a riposo (▼ due volte) |
|:---:|:---:|
| <img src="docs/img/tv-giro.jpg" alt="Giro automatico delle animazioni" width="100%"> | <img src="docs/img/tv-riposo.jpg" alt="Schermo a riposo" width="100%"> |

Il tasto **▼** porta lo schermo su tre livelli, e **▲** li ripercorre all'indietro:

| Livello | Cosa si vede | ▼ | ▲ |
|---|---|---|---|
| **Uso normale** | l'animazione scelta | → giro automatico | apre il lettore |
| **Giro automatico** | l'animazione **cambia da sola a ogni brano** (ogni 5 minuti se il telefono non manda i titoli) | → riposo | → uso normale |
| **Schermo a riposo** | schermo nero con un piccolo orologio che si sposta piano; la musica continua | — | → giro automatico |

A ogni cambio compare per 3 secondi il nome del livello. Le frecce ◀ ▶ e il menu OK funzionano a ogni livello,
e il livello scelto resta anche dopo un riavvio.

---

## 🕹️ Il telecomando di tutto l'impianto

Il Raspberry non si limita a suonare: attraverso l'**HDMI-CEC** parla direttamente con TV e ampli,
e Home Assistant può usarlo come **telecomando universale** di tutto il soggiorno.

<p align="center">
<img src="docs/img/homeassistant-cec.jpg" alt="La pagina HDMI-CEC in Home Assistant" width="100%">
</p>

| | Cosa puoi fare | Dove |
|---|---|---|
| 📺 | Accendere e spegnere la TV, portarla sull'impianto | Stato · Comandi |
| 🔊 | Accendere e spegnere l'ampli, volume a cursore o a scatti, **muto** | Stato |
| 🔀 | Scegliere **da dove suona l'audio**: Raspberry, TV tramite l'ampli, oppure solo gli altoparlanti della TV | Audio da |
| ↩️ | **Riprendere l'ingresso** se qualcuno ha cambiato sorgente, **standby di tutto** con un tocco | Comandi |
| 🎮 | Muoversi nei menu della TV: frecce, OK, Indietro, Home | Telecomando della TV |
| 🧪 | Inviare **qualsiasi comando CEC** a mano, per esempio `45:44:41` (volume su allo Yamaha) | Comando libero |
| 📜 | Vedere **dal vivo** i messaggi che passano nel cavo HDMI, tradotti in italiano (⬅ ricevuti, ➡ inviati) | Messaggi sul bus |
| 🔎 | L'elenco degli apparecchi collegati con nome, indirizzo, marca e stato | Dispositivi collegati |
| ⚡ | I tasti premuti sul **telecomando della TV** diventano eventi per le automazioni | Ultimo tasto |

E tutto funziona anche **in automatico**, senza che tu tocchi niente:

- dal freddo, se la TV non risponde al primo colpo, l'impianto **insiste per un minuto** finché si accende;
- se l'ampli si spegne mentre ascolti, **lo riaccende** e ripristina volume e audio;
- se accendi la TV e lei prova a "rubare" l'ingresso, **lo riprende** per riportarti sulla musica.

---

## 🏠 Home Assistant

Se in casa usi [Home Assistant](https://www.home-assistant.io/), l'impianto compare **da solo**
come dispositivo **"Impianto 5.1"** (serve l'integrazione MQTT con Mosquitto): basta inserire
indirizzo, utente e password del server MQTT nella pagina web.

<table>
<tr>
<td width="45%" valign="top">
<img src="docs/img/homeassistant.png" alt="La sezione Impianto 5.1 nella plancia" width="100%">
</td>
<td valign="top">

**Nella plancia di casa**, la sezione *Impianto 5.1* mostra cosa suona e da quale telefono,
più i comandi di tutti i giorni. Il pulsante con l'icona HDMI in alto apre la
**pagina HDMI-CEC** con il telecomando completo.

**40 entità pronte all'uso:**

- 📱 telefono connesso, nome, codec, brano
- 🔊 ampli, volume, muto, volume iniziale
- 📺 TV, TV alla connessione, stile e luminosità dello schermo, timer di spegnimento
- 🎚️ equalizzatore (i tuoi preset compaiono da soli)
- 🔀 audio da, ingresso attivo
- 🕹️ 17 pulsanti: volume ±, play, pausa, brano precedente e successivo, tasti della TV, standby…
- 📜 ultimo messaggio CEC (con gli ultimi 20 come attributi), dispositivi
- ⚡ evento *Tasto telecomando TV*
- 🔐 nuovi telefoni, accoppia, scollega

</td>
</tr>
</table>

Il file [homeassistant-sezione.json](homeassistant-sezione.json) contiene la sezione della
plancia (usa `button-card` e `card-mod`, installabili da HACS o dal Marketplace).

**Idee per le automazioni**

- 🌅 *Buongiorno*: alle 7:30, se il telefono è collegato, equalizzatore "Musica" e volume 45.
- 🌙 *Dopo le 22*: equalizzatore "Notte" e schermo "Aurora notturna".
- 🎬 *Serata film*: con un pulsante, "Audio da: TV tramite Yamaha" e volume 55.
- 🔴 *Tasto rosso del telecomando TV*: abbassa le luci del soggiorno.
- 🚪 *Esco di casa*: "Standby di tutto".

---

## 🌐 La pagina web

Apri il browser su **http://impianto51.local** (o sull'indirizzo IP del Raspberry). Funziona solo dalla rete di casa.

<table>
<tr>
<td width="68%"><img src="docs/img/web-desktop.png" alt="La pagina web sul computer"></td>
<td width="32%"><img src="docs/img/web-telefono.png" alt="La pagina web sul telefono"></td>
</tr>
</table>

1. **Stato**: quale telefono è collegato, cosa suona, ampli e TV; pulsanti e volume.
2. **Alla connessione del telefono**: TV accesa o spenta, volume di partenza (consigliato 50–60).
3. **Nuovi telefoni Bluetooth**: "Sempre accettati" (comodo) o "Solo su richiesta" (invisibile ai vicini).
4. **Schermo della TV**: i 20 stili.
5. **Equalizzatore**: vedi sotto.
6. **Home Assistant**: indirizzo e credenziali del server MQTT.

Ogni modifica si salva da sola e si sente subito.

### 🎚️ L'equalizzatore, spiegato semplice

L'equalizzatore **dà più o meno forza a certe "zone" del suono**: i bassi a sinistra del grafico,
le voci al centro, gli alti brillanti a destra.

- **Trascina un pallino** in su per rinforzare, in giù per attenuare.
- **Rotella del mouse** o **due dita** sopra un pallino: allarga o stringe la zona.
- **+ Aggiungi banda**, la **X** per toglierla, **Azzera** per ripartire.
- **Salva come…** per conservare la tua regolazione con un nome.

Il volume viene abbassato in automatico quanto basta per **non distorcere mai** (lo dice la
scritta "preamp"). Dietro c'è [CamillaDSP](https://github.com/HEnquist/camilladsp), un motore audio
professionale a 64 bit.

---

## ⚙️ Come funziona dentro

```mermaid
flowchart LR
    T["📱 Telefono"] -- Bluetooth --> B["bluealsa"]
    B --> C["🎚️ CamillaDSP<br>equalizzatore"]
    C --> V["📊 analizzatore"]
    V --> H["HDMI"]
    V -.-> D["🌌 impianto-display<br>animazioni"]
    D --> H
    H --> A["🔊 Ampli 5.1"]
    A --> TV["📺 TV"]
    CEC["🕹️ cec-autoon + cec-bus<br>HDMI-CEC"] <-.-> A
    CEC <-.-> TV
    W["🌐 impianto-web<br>pagina + MQTT"] --> CEC
    W <--> HA["🏠 Home Assistant"]
```

| File | Ruolo |
|---|---|
| `raspberry/bt-agent.py` | accoppiamento Bluetooth senza codice, modalità "solo su richiesta" |
| `raspberry/cec-autoon.sh` | l'unico programma che parla con ampli e TV via HDMI-CEC: accensioni, volume, ingressi, comandi |
| `raspberry/cec-bus.py` | ascolta il cavo HDMI: registro dei messaggi, dispositivi, tasti del telecomando TV → telefono (`--selftest`) |
| `raspberry/impianto-display.py` | le animazioni sulla TV (`--style nome` per provarne uno, `--selftest`) |
| `raspberry/impianto-web.py` | pagina web sulla porta 80 e ponte MQTT verso Home Assistant (`--selftest`) |
| `raspberry/web/index.html` | la pagina web |
| `raspberry/asound.conf` | il percorso dell'audio (ALSA) |
| `raspberry/nftables.conf` | firewall: SSH e pagina web solo dalla rete di casa |
| `raspberry/systemd/` | i servizi che partono all'accensione |

---

## 🛒 Cosa serve

- **Raspberry Pi 3** (o più recente) con un **buon alimentatore** (5,1 V 2,5 A) e una microSD da 16 GB
- Un cavo **HDMI** dal Raspberry a un **ingresso HDMI dell'ampli**
- Ampli e TV con **HDMI-CEC** attivo: Yamaha lo chiama "Controllo HDMI", Philips "EasyLink",
  Samsung "Anynet+", LG "SimpLink", Sony "Bravia Sync"
- La rete Wi-Fi di casa

<details>
<summary><b>🔧 Installazione passo passo (per chi ha un po' di dimestichezza)</b></summary>
<br>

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

</details>

---

## 🔒 Sicurezza

- 🧱 Pagina web e SSH rispondono **solo alla rete di casa** (firewall).
- 👤 La pagina web gira con un utente senza privilegi, in un ambiente isolato.
- 🔑 La password MQTT resta sul Raspberry e non viene mai mostrata.
- 🧪 I comandi CEC liberi accettano solo il formato esadecimale: niente comandi strani.
- 👻 Con "Solo su richiesta" l'impianto è invisibile ai vicini via Bluetooth.
- 🔄 Aggiornamenti di sicurezza automatici e watchdog che riavvia il Raspberry se si blocca.

---

## 🩺 Problemi comuni

| Problema | Soluzione |
|---|---|
| La TV resta nera | Premi **Mostra impianto** nella pagina HDMI-CEC. Controlla che la TV sia sull'ingresso dell'ampli: alcune TV dal freddo sono lente, l'impianto riprova per un minuto. |
| Non compare il titolo | Dipende dall'app e dal telefono: alcune non inviano titolo e artista via Bluetooth. |
| L'ampli non si accende | Attiva HDMI-CEC ("Controllo HDMI") nel menu dell'ampli. |
| Non trovo "Impianto-5.1" nel Bluetooth | Probabilmente è su "Solo su richiesta": premi **Accoppia nuovo telefono**. |
| I tasti del telecomando TV non fanno nulla | Non tutte le TV inoltrano i tasti via CEC: guarda in "Messaggi sul bus" se arrivano. |
| Il Raspberry si riavvia o fa scatti | Spesso è l'alimentatore: usane uno ufficiale da 2,5 A. |

<div align="center">
<br>

**Fatto con ❤️, un Raspberry Pi e un vecchio ampli che meritava una seconda vita.**

</div>
