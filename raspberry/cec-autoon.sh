#!/bin/bash
# Gestione automatica di ampli 5.1 e TV via HDMI-CEC (unico proprietario del bus CEC):
#  - telefono Bluetooth connesso    -> accende l'ampli, TV accesa o spenta secondo config, volume iniziale da config
#  - durante la connessione         -> l'ampli resta acceso e sull'ingresso del Raspberry anche se la TV si spegne
#  - telefono Bluetooth disconnesso -> standby di ampli e TV
#  - comandi da pagina web / Home Assistant: righe in $CMD ("amp on|off", "volume N|up|down", "mute on|off",
#    "tv on|off|show", "audio pi|tv|tvspk", "tvkey TASTO", "reclaim", "standby", "scan", "raw XX:XX..", "disconnect")
#  - messaggi del bus e tasti del telecomando TV: cec-bus.py (in background)
#  - stato per pagina web / Home Assistant in $STATE
LOG=/var/log/cec-autoon.log
CONF=/etc/impianto/config.json
CMD=/run/impianto/cmd
STATE=/run/impianto/cec-state.json
GRACE=5            # secondi di tolleranza prima dello standby (riconnessioni rapide)
WAKE=60            # secondi in cui, dopo la connessione, si insiste ad accendere la TV
RECLAIM=90         # secondi in cui, dopo l accensione della TV, si riprende l'ingresso (avvio lento delle smart TV)

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
conf() { jq -r "$1 // empty" "$CONF" 2>/dev/null; }
vol_bt()  { local v; v=$(conf .vol_bt); echo "${v:-60}"; }
tv_mode() { local v; v=$(conf .tv_mode); echo "${v:-on}"; }

cec() {
	local out
	out=$(cec-ctl -d /dev/cec0 -t5 "$@" 2>&1)
	# adattatore non ancora configurato (avvio, riconnessione HDMI): ci registriamo come playback
	if grep -q unconfigured <<<"$out"; then
		cec-ctl -d /dev/cec0 --playback --osd-name Impianto-5.1 >/dev/null 2>&1
		out=$(cec-ctl -d /dev/cec0 -t5 "$@" 2>&1)
	fi
	echo "$out"
}
key()    { cec --user-control-pressed ui-cmd="$1" --user-control-released >/dev/null; }
power()  { cec --give-device-power-status | grep -o 'pwr-state: [a-z-]*' | cut -d' ' -f2; }
tvpower(){ local p; p=$(cec --to 0 --give-device-power-status | grep -o 'pwr-state: [a-z-]*' | cut -d' ' -f2); echo "${p:-standby}"; }
volume() { cec --give-audio-status | grep -o 'aud-vol-status: [0-9]*' | grep -o '[0-9]*$'; }
phys()   { cec-ctl -d /dev/cec0 | awk '/Physical Address/ {print $NF}'; }
to_pi()  {   # ampli sull'ingresso del Raspberry
	cec --active-source phys-addr="$(phys)" >/dev/null
	cec --system-audio-mode-request phys-addr="$(phys)" >/dev/null
}
wait_amp_on() { for _ in $(seq 10); do sleep 1; [ "$(power)" = on ] && break; done; }

tv_on() {
	# subito dopo l'accensione dell'ampli la TV a volte ignora il comando: riprovo finché risulta accesa
	for _ in $(seq 4); do
		[ "$(tvpower)" = on ] && break
		cec --to 0 --image-view-on >/dev/null
		cec --active-source phys-addr="$(phys)" >/dev/null
		sleep 4
	done
}
tv_off() { cec --to 0 --standby >/dev/null; sleep 2; to_pi; }

amp_on() {
	local before; before=$(power)
	if [ "$before" != on ]; then key power-on-function; wait_amp_on; fi
	to_pi
	[ "$before" != on ] && sleep 3   # attesa aggancio handshake audio HDMI
	if [ "$(tv_mode)" = off ]; then tv_off; wake_until=0; else tv_on; wake_until=$((SECONDS + WAKE)); fi
	tv_prev=$(tvpower)
	log "trigger=$1 ampli: ${before:-?} -> $(power), TV -> $tv_prev"
}

set_volume() {
	local target=$1 v d k
	# lo Yamaha perde pressioni se troppo ravvicinate: premo, rileggo e correggo (max 6 giri)
	for _ in $(seq 6); do
		v=$(volume); [ -z "$v" ] && break
		d=$((target - v)); [ ${d#-} -le 1 ] && break
		k=volume-up; [ $d -lt 0 ] && k=volume-down
		for _ in $(seq ${d#-}); do key $k; done
		sleep 0.5
	done
	log "volume -> $(volume) (richiesto $target)"
}

all_off() {
	key power-off-function
	cec --to 0 --standby >/dev/null   # la TV non segue l'ampli in standby: la spegniamo noi
	sleep 3
	log "trigger=$1 ampli -> $(power), TV -> $(tvpower)"
}

# Bluetooth connesso: l'ampli deve restare acceso e sull'ingresso del Raspberry anche se la TV si spegne
# (lo Yamaha alla TV in standby va in standby o cambia ingresso). La TV non viene riaccesa,
# tranne nel primo minuto dopo la connessione: dal freddo la TV ignora i primi comandi di accensione.
# Se la TV viene accesa durante la riproduzione, all'avvio passa al proprio tuner e lo Yamaha la segue:
# per RECLAIM secondi riportiamo TV e ampli sull'ingresso del Raspberry.
keep_amp() {
	local tv; tv=$(tvpower)
	if [ "$(power)" != on ]; then
		key power-on-function; wait_amp_on
		to_pi
		sleep 2
		# dopo la riaccensione lo Yamaha non si riaggancia al flusso HDMI già aperto: lo riapro
		systemctl restart camilladsp
		log "ampli spento con Bluetooth connesso: riacceso -> $(power), audio HDMI riaperto"
		set_volume "$(vol_bt)"
	elif [ "$tv" = on ]; then
		if [ "$tv_prev" != on ]; then
			wake_until=0   # accesa: da qui in poi se la spegni resta spenta
			reclaim_until=$((SECONDS + RECLAIM))
			log "TV $tv_prev -> on: riporto TV e ampli sul Raspberry per $RECLAIM s"
		fi
		[ $SECONDS -lt $reclaim_until ] && to_pi
	elif [ $SECONDS -lt $wake_until ]; then
		cec --to 0 --image-view-on >/dev/null
		to_pi
		log "TV ancora $tv dopo la connessione: riprovo ad accenderla"
	elif [ "$tv" != "$tv_prev" ]; then
		to_pi
		log "TV $tv_prev -> $tv: ampli riportato sul Raspberry"
	fi
	tv_prev=$tv
}

write_state() {
	local p a v m s; p=$(power); a=$(cec --give-audio-status)
	v=$(grep -o 'aud-vol-status: [0-9]*' <<<"$a" | grep -o '[0-9]*$')
	m=$(grep -o 'aud-mute-status: [a-z]*' <<<"$a" | cut -d' ' -f2)
	s=$(cec --to 5 --give-system-audio-mode-status | grep -o 'sys-aud-status: [a-z]*' | cut -d' ' -f2)
	local left=0; [ $sleep_until -gt 0 ] && left=$((sleep_until - SECONDS))
	printf '{"amp":"%s","volume":%s,"mute":"%s","sys_audio":"%s","tv":"%s","sleep_set":%s,"sleep_left":%s,"ts":%s}\n' \
		"${p:-unknown}" "${v:-null}" "${m:-unknown}" "${s:-unknown}" "$(tvpower)" "$sleep_set" "$left" "$(date +%s)" > "$STATE.tmp" \
		&& mv "$STATE.tmp" "$STATE"
}

run_cmds() {
	[ -s "$CMD" ] || return
	local lines; lines=$(cat "$CMD"); : > "$CMD"
	while read -r c a; do
		case "$c" in
			amp)        if [ "$a" = on ]; then amp_on comando; else   # spegnere con il telefono connesso: lo scollego, altrimenti keep_amp riaccende
			            bluetoothctl devices Connected | awk '{print $2}' | xargs -r -n1 bluetoothctl disconnect >/dev/null; all_off comando; prev=""; fi ;;
			volume)     case "$a" in up) key volume-up ;; down) key volume-down ;; *) [[ "$a" =~ ^[0-9]+$ ]] && set_volume "$a" ;; esac ;;
			mute)       cur=$(cec --give-audio-status | grep -o 'aud-mute-status: [a-z]*' | cut -d' ' -f2)
			            [ "$cur" != "$a" ] && key mute; log "comando muto -> $a" ;;
			tv)         case "$a" in on) tv_on ;; show) cec --to 0 --image-view-on >/dev/null; to_pi ;; *) tv_off ;; esac
			            wake_until=0; tv_prev=$(tvpower); log "comando TV $a -> $tv_prev" ;;
			audio)      case "$a" in   # da dove prende l'audio lo Yamaha
			              pi)    to_pi ;;
			              tv)    cec --to 5 --system-audio-mode-request phys-addr=0.0.0.0 >/dev/null ;;
			              tvspk) cec --to 5 --custom-command cmd=0x70 >/dev/null ;;   # audio di sistema spento: altoparlanti TV
			            esac; log "comando audio da $a" ;;
			tvkey)      [[ "$a" =~ ^[a-z-]+$ ]] && cec --to 0 --user-control-pressed ui-cmd="$a" --user-control-released >/dev/null ;;
			reclaim)    to_pi; reclaim_until=$((SECONDS + RECLAIM)); log "comando: riprendo l'ingresso" ;;
			standby)    bluetoothctl devices Connected | awk '{print $2}' | xargs -r -n1 bluetoothctl disconnect >/dev/null
			            cec --to 15 --standby >/dev/null; all_off comando-standby; prev="" ;;
			scan)       scan ;;
			raw)        raw "$a" ;;
			player)     case "$a" in play) m=Play ;; pause) m=Pause ;; next) m=Next ;; prev) m=Previous ;; *) continue ;; esac
			            for mac in $(bluetoothctl devices Connected | awk '{print $2}'); do   # comandi AVRCP al telefono
			              busctl --system call org.bluez "/org/bluez/hci0/dev_${mac//:/_}" org.bluez.MediaControl1 $m >/dev/null 2>&1
			            done; log "comando lettore: $a" ;;
			sleep)      [[ "$a" =~ ^[0-9]+$ ]] && [ "$a" -le 240 ] || continue   # timer di spegnimento in minuti, 0 = nessuno
			            sleep_set=$a; sleep_until=0; [ "$a" -gt 0 ] && sleep_until=$((SECONDS + a * 60))
			            log "timer di spegnimento: $a min" ;;
			disconnect) bluetoothctl devices Connected | awk '{print $2}' | xargs -r -n1 bluetoothctl disconnect >/dev/null
			            log "comando: telefono scollegato" ;;
		esac
	done <<<"$lines"
	write_state
}

scan() { cec-ctl -d /dev/cec0 -S 2>&1 | python3 /opt/impianto/cec-bus.py scan; log "dispositivi CEC riletti"; }

# comando libero in notazione CEC standard: "45:44:41" = da 4 a 5, opcode 0x44, parametro 0x41 (il mittente è sempre il Raspberry)
raw() {
	[[ "$1" =~ ^[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){1,15}$ ]] || { log "comando CEC non valido: $1"; return; }
	local b args; IFS=: read -ra b <<<"$1"
	args="cmd=0x${b[1]}"
	[ ${#b[@]} -gt 2 ] && args+=",payload=$(printf '0x%s:' "${b[@]:2}" | sed 's/:$//')"
	cec --to $((16#${b[0]:1:1})) --custom-command "$args" >/dev/null
	log "comando CEC libero: $1"
}

mkdir -p /run/impianto; touch "$CMD"; chgrp impianto /run/impianto "$CMD"; chmod 750 /run/impianto; chmod 660 "$CMD"   # solo il servizio web (gruppo impianto) può dare comandi
log "avvio servizio"
# ascolto continuo del bus (stdbuf: senza, cec-ctl in una pipe consegna le righe a blocchi)
( while true; do stdbuf -oL cec-ctl -d /dev/cec0 -M 2>/dev/null | python3 /opt/impianto/cec-bus.py; sleep 2; done ) &
scan &
prev=""; tv_prev=on; n=0; t=0; wake_until=0; reclaim_until=0; sleep_set=0; sleep_until=0
while sleep 0.5; do
	run_cmds                                       # comandi (menu sulla TV, pagina, Home Assistant) ogni mezzo secondo
	t=$((t + 1)); [ $((t % 4)) = 0 ] || continue   # tutto il resto ogni 2 s
	n=$((n + 1))
	now=$(bluetoothctl devices Connected 2>/dev/null)
	if [ $sleep_until -gt 0 ] && [ $SECONDS -ge $sleep_until ]; then
		log "timer di spegnimento scaduto"
		bluetoothctl devices Connected | awk '{print $2}' | xargs -r -n1 bluetoothctl disconnect >/dev/null
		now=""                                     # così sotto scatta lo spegnimento di ampli e TV
	fi
	if [ -n "$now" ] && [ -z "$prev" ]; then
		amp_on bluetooth-connesso
		set_volume "$(vol_bt)"
		write_state
	elif [ -n "$now" ] && [ $((n % 3)) = 0 ]; then
		keep_amp   # ogni ~6 s
	elif [ -z "$now" ] && [ -n "$prev" ]; then
		sleep $GRACE
		now=$(bluetoothctl devices Connected 2>/dev/null)
		[ -z "$now" ] && { all_off bluetooth-disconnesso; sleep_set=0; sleep_until=0; }
		write_state
	fi
	[ $((n % 5)) = 0 ] && write_state   # ogni ~10 s per pagina web e Home Assistant
	prev=$now
done
