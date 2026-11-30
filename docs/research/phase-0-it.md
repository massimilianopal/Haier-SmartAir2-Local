> **Nota editoriale (30 novembre 2026):** questa relazione archivia l'analisi della Fase 0. Dopo la ricognizione il progetto ha assunto il nome **Haier SmartAir2 Local**, repository `massimilianopal/Haier-SmartAir2-Local`, domain `haier_smartair2_local`. Le denominazioni provvisorie e le verifiche di naming nel testo originale sono conservate per tracciabilità. Le proposte tecniche rimangono da approvare; nessun test hardware della nuova integrazione è stato ancora effettuato.

# Haier SmartAir Local — Fase 0
## Relazione tecnica comparativa e proposta di architettura

**Data:** 30 novembre 2026 · **Stato:** ricognizione tecnica, proposta da approvare prima della Fase 1  
**Repository previsto:** `massimilianopal/haier-smartair-local` · **Domain previsto:** `haier_smartair_local`

## Sintesi decisionale

È tecnicamente ragionevole realizzare un'integrazione Python autonoma, dedicata al controllo TCP locale dei moduli legacy SmartAir2 che accettano frame in chiaro. Non serve ripartire da zero nel reverse engineering: le tre implementazioni analizzate concordano su gran parte del trasporto e, nel caso del dialetto a parole di 16 bit, anche sui principali campi di controllo.

La base migliore è **il protocollo e l'esperienza di affidabilità di bstuff/haier-ac-remote 0.3.0**, verificati contro il comportamento già osservato con ddnlv. Il codice Python di bwitosze è utile per separare codec, trasporto e coordinatore HA e rivela un secondo dialetto, ma il suo setup è dipendente dal cloud e la riconnessione non è sufficientemente robusta. Nessuno dei tre client è da copiare integralmente.

La priorità di 0.1.0 deve essere la stabilità: connessione persistente supervisionata, stato confermato dal dispositivo, recupero automatico dopo EOF/RST, comandi serializzati, protocollo validato, disattivazione e ricaricamento senza risorse residue. Un dispositivo offline non deve consumare una CPU logica, apparire disponibile con dati inventati o accendersi spontaneamente al ritorno della rete.

### Convenzioni di evidenza

- **S** — verificato nei sorgenti o nei metadati GitHub acquisiti.
- **H** — osservazione sul climatizzatore/HA di Massimiliano, comunicata nel brief o nella issue; non ripetuta in questa sessione.
- **R** — risultato dichiarato da altri sviluppatori; non è una nostra certificazione.
- **P** — proposta progettuale o rischio dedotto staticamente, da verificare con test.
- **E** — piccola prova eseguita in ambiente isolato durante questa ricognizione.

Non sono stati installati componenti sul server HA, aperte connessioni al climatizzatore, create issue o pubblicati repository. I sorgenti sono stati acquisiti in sola lettura. Non è stata rieseguita la suite upstream TypeScript completa: conteggio e contenuti dei test sono verificati nel sorgente, esito positivo e stress test derivano dal resoconto dell'autore.

## 1. Repository esaminati

| Progetto | Versione nei sorgenti | Revisione analizzata | Ruolo |
|---|---|---|---|
| [ddnlv/haier-kzw-w002-local](https://github.com/ddnlv/haier-kzw-w002-local) | release 1.0.2; manifest 1.0.1 | [be77785](https://github.com/ddnlv/haier-kzw-w002-local/commit/be7778522c396280fab815c41c66a599c4a41568), main, 31/07/2026 | Implementazione HA locale collaudata dall'utente |
| [bstuff/haier-ac-remote](https://github.com/bstuff/haier-ac-remote) | libreria 0.3.0; Homebridge 0.4.1 | [204967c](https://github.com/bstuff/haier-ac-remote/commit/204967c4886c828570a0d89a32c8ea2d43ccd98d), master, 22/07/2026 | Riferimento principale protocollo e affidabilità |
| [bwitosze/haier-smartair2-cloud-for-homeassistant](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant) | 0.1.4 | [56e6695](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/commit/56e6695626512f60a6aeddabd7f493c8344bb966), main, 24/10/2026 | Riferimento complementare codec, HA e varianti hardware |

### Discrepanza 1.0.1 / 1.0.2 risolta (S)

La [release 1.0.2](https://github.com/ddnlv/haier-kzw-w002-local/releases/tag/1.0.2) esiste ed è stata pubblicata il 29/07/2026. Il file [manifest.json del tag 1.0.2](https://github.com/ddnlv/haier-kzw-w002-local/blob/1.0.2/custom_components/haier_kzw_w002/manifest.json) riporta però 1.0.1, esattamente come main; SHA del blob identico. Anche il blob haier_ac.py coincide tra tag e main. Il numero mostrato da HACS e quello interno possono quindi differire senza indicare necessariamente un'installazione sbagliata. Il confronto non certifica che tutti i file locali coincidano con upstream, tanto più dopo la patch del 29/11. Per il nuovo progetto sincronizzare tag, manifest, changelog e release in CI.

### Nome e domain (S/P)

Ricerca GitHub per nome `haier-smartair-local`: nessun repository restituito. Ricerca nel codice per `haier_smartair_local`: nessun risultato. La richiesta diretta del repository previsto sotto massimilianopal restituisce 404. Nome e domain appaiono quindi utilizzabili; non è una prenotazione né una garanzia rispetto a repository privati, codice non indicizzato o future registrazioni. Ripetere il controllo su GitHub, HACS e HA Core prima della creazione/pubblicazione.

## 2. Architetture esistenti

### ddnlv — integrazione minima, direttamente legata a Home Assistant

- Il file [haier_ac.py](https://github.com/ddnlv/haier-kzw-w002-local/blob/be7778522c396280fab815c41c66a599c4a41568/custom_components/haier_kzw_w002/haier_ac.py) concentra socket, protocollo, stato e invio. Usa socket bloccante con timeout di 5 s; connessione e scritture sono delegate a executor; due thread daemon per ricezione e interrogazioni periodiche.
- [climate.py](https://github.com/ddnlv/haier-kzw-w002-local/blob/be7778522c396280fab815c41c66a599c4a41568/custom_components/haier_kzw_w002/climate.py) legge direttamente i campi del client; i setter mutano il medesimo stato. Il listener pianifica callback HA.
- Il config flow crea una entry per MAC, host e nome; verifica essenzialmente il formato del MAC dopo aver filtrato caratteri, non una risposta valida dal dispositivo. L'identificativo climate è basato sul MAC, quindi non dipende dall'IP.
- Nessuna libreria esterna richiesta. Integrazione compatta, facile da leggere e installabile tramite custom repository HACS.
- Mancano test automatici, diagnostica, un modello esplicito di disponibilità, reconfigure e traduzioni separate nel main esaminato. Non viene predisposto DeviceInfo. L'autore dichiara manutenzione non continuativa.

**Valutazione:** ottimo punto di partenza per identificare i byte che funzionano sul Nebula, inadeguato come struttura per un servizio long-running affidabile.

### bstuff — libreria TypeScript e adattatore Homebridge

Monorepo npm con due package. La libreria `haier-ac-remote` contiene:

| File | Responsabilità |
|---|---|
| [HaierAC.ts](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/HaierAC.ts) | Socket Node.js, connessione, coda, correlazione risposte, stato RxJS |
| [_types.ts](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/_types.ts) | Enumerazioni modalità, fan, swing; modello State e telemetria |
| [commands.ts](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/lib/commands.ts) | Composizione dell'envelope LAN |
| [raw-commands.ts](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/lib/raw-commands.ts) | Costruzione payload interni, MAC ASCII, checksum, sequenza/lunghezza |
| [parsers.ts](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/lib/parsers.ts) | Framing TCP, parser envelope, decodifica status |
| src/examples/index.ts | Demo terminale: on/off, incremento e decremento temperatura |
| src/__tests__/ | Unit test, snapshot, server TCP fittizio |

Il secondo package `homebridge-haier-ac` consuma la libreria, espone un accessorio HeaterCooler e uno switch Health, aggiorna le characteristic HomeKit mediante sottoscrizione a state$. Supporta configurazione IP/MAC e mapping configurabile del modo AUTO. Il package core usa binary-parser, debug, hexy e RxJS. Non è necessario introdurre Node.js o queste dipendenze in HA: Python dispone di asyncio, struct, dataclass ed enum.

**Evoluzione importante:** nella [PR #54 del 22 luglio 2026](https://github.com/bstuff/haier-ac-remote/pull/54) il progetto ha riscritto la gestione della connessione per correggere blocchi del controllo, timeout gestiti come disconnessione e frame TCP spezzati. Il precedente [#53](https://github.com/bstuff/haier-ac-remote/pull/53) correggeva rejection non gestite. L'autore riferisce 19 test positivi e un test reale di 150 s con 35 comandi, tre disconnessioni forzate e quattro burst, senza fallimenti; recuperi attorno a 1,1–1,4 s (R). Non è una misurazione sul nostro Nebula. Il problema Node (riconnessione su socket già vivo) è diverso dal busy loop Python, ma conferma la necessità di progettare il ciclo di vita della connessione.

### bwitosze — integrazione ibrida cloud/LAN

- [codec.py](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/codec.py): dataclass HaierState, interfaccia Codec, CodecV2 e CodecV3, envelope indipendente dal codec.
- [local.py](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/local.py): asyncio streams su 56800, lock sulla connessione, loop lettura, keepalive 12 s, reconnect temporizzato.
- cloud.py: login REST, gateway master, MQTT 3.1, credenziali firmate AES e rinnovo token; frame interni veicolati dal gateway. Il client disabilita verifica TLS in più punti: ulteriore ragione per escludere totalmente quella parte dalla nuova soluzione.
- [coordinator.py](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/coordinator.py): DataUpdateCoordinator per dispositivo, poll nominale 30 s e aggiornamenti push.
- `__init__.py`, climate.py, sensor.py, config_flow.py: modello HA moderno rispetto a ddnlv, runtime_data tipizzato, DeviceInfo, options flow, sensore ambiente separato, traduzioni EN/PL.
- Il config flow esige account e password ed effettua login. Durante il setup viene sempre chiesta la lista dispositivi al cloud, anche con tutti gli indirizzi LAN configurati. Se il controllo locale non parte, tenta fallback cloud.

**Valutazione:** separazione dei livelli da prendere come riferimento, non l'implementazione cloud né il suo lifecycle. Il caso di indisponibilità del servizio SmartAir2 osservato a novembre spiega concretamente perché la nuova integrazione deve poter essere configurata e riavviata senza account né Internet.

## 3. Protocollo — ciò che è documentato nei sorgenti

Le tabelle seguenti riguardano il dialetto legacy con status a 12 parole (word layout, V2 nella nomenclatura bwitosze). Non costituiscono un protocollo ufficiale Haier, né una prova di compatibilità universale. Gli offset partono da zero. Esiste una differenza tra envelope LAN, frame interno e blocco dati del climatizzatore.

### 3.1 Trasporto e framing esterno

TCP persistente su porta 56800. Un frame di risposta non coincide necessariamente con un recv/read: TCP è un flusso di byte. Tutti e tre i progetti concordano sull'envelope di 80 byte precedente il payload.

| Offset envelope | Campo osservato |
|---|---|
| 0–3 | Direzione: richiesta 00 00 27 14, risposta 00 00 27 15 |
| 4–39 | Zone a zero nei frame di riferimento |
| 40–51 | MAC a 12 caratteri ASCII esadecimali, maiuscoli, senza separatori |
| 52–74 | Zone riservate/padding nei riferimenti |
| 75 | Sequenza modulo 256 |
| 76–78 | Zero nei frame ordinari |
| 79 | Lunghezza payload (byte); i costruttori rappresentano sequenza e lunghezza anche come campi di 4 byte, con byte alti zero |
| 80… | Frame interno |

La sequenza viene incrementata e il client TS abbina la risposta per seq. Il comportamento di tutti i firmware, i frame spontanei e gli ACK effettivamente significativi vanno verificati; un seq uguale da solo non prova che un comando sia stato eseguito. Il MAC in chiaro è un identificatore, non autenticazione crittografica; non esporre TCP 56800 su Internet, limitare l'accesso nel firewall UniFi alla HA e ai client autorizzati. Un test netcat positivo prova soltanto che si può aprire un TCP, non che una sessione applicativa precedente sia sana.

### 3.2 Frame interno (variante word, flags 0)

| Offset interno | Campo |
|---|---|
| 0–1 | Prefisso FF FF |
| 2 | Lunghezza logica di header interno senza prefisso + dati, senza checksum: i frame ordinari di questa variante hanno lunghezza totale byte[2] + 3 |
| 3 | Flags; 00 negli esempi usati qui |
| 4–8 | Riservati nei costruttori, non assumere zero sempre in ricezione |
| 9 | Tipo: 01 nei comandi; 06 nella cattura status di bstuff; altri tipi richiedono classificazione |
| 10–11 | Subcomando big endian |
| 12… | Dati, se presenti |
| ultimo byte (flags 0) | Somma degli offset 2 fino al byte precedente al checksum, modulo 256 |

Il sorgente e i test concordano sui seguenti comandi, già utilizzati dall'integrazione funzionante:

| Operazione | Subcomando | Lunghezza interna tipica | Evidenza |
|---|---|---:|---|
| Richiesta stato (hello/query status) | 4D01 | 13 byte | S, H (interrogazioni ddnlv) |
| Accensione | 4D02 | 13 byte | S, H |
| Spegnimento | 4D03 | 13 byte | S, H |
| Impostazione gruppo | 4D5F | 37 byte | S, H, formato comune |
| Risposta stato | 6D01 | 37 byte | S, fixture upstream; H per lettura generale |

La fixture reale inclusa in HaierAC.test.ts ha 37 byte di payload (length 0x22) e checksum 0x45; ricalcolato in questa sessione: coincide (E). È un esempio, non una cattura del Nebula. Per evitare copia di dati personali, nelle fixture nuove usare MAC sintetici e sostituire qualsiasi identificativo domestico.

### 3.3 Stato a parole da 16 bit big endian e mappa comandi

| Campo | Offset payload | Mappa/verdetto |
|---|---|---|
| Temperatura ambiente | 12–13 (word6) | TS e CodecV2: intero BE. ddnlv: byte13 se >10, altrimenti byte15. Divergenza da risolvere su letture reali (anche ≤10 °C, valori sentinella). |
| Temperatura esterna / qualità aria | 14–15 | TS: byte alto qualità, basso temperatura; da verificare disponibilità/signedness/sentinelle. |
| Consumo | 16–17 | TS legge la parola ma non la pubblica nello stato; unità/scaling ignoti. |
| Particolato | 18–19 | TS: valore PM grezzo; non certificato. |
| Modalità | 22–23 | 0 SMART, 1 COOL, 2 HEAT, 3 FAN, 4 DRY (S). |
| Ventola | 24–25 | 0 HIGH, 1 MED, 2 LOW, 3 AUTO (S). |
| Swing | 26–27 | bit0 verticale; bit1 orizzontale nelle descrizioni codec, non verificato sul Nebula. ddnlv tratta ogni valore non zero come verticale: da correggere. |
| Flags gruppo 9 | 28–29 | bit0 power, bit3 health/ionizzatore, bit1 aux heat, bit2 auto, bit6 dehumidify, bit10 eco, bit15 child lock secondo TS (S come decodifica, non certificazione hardware). |
| Flags gruppo 10 | 30–31 | bit0 fresh air, bit1 turbo, bit2 quiet secondo TS e in parte bwitosze; non equivalgono a health. |
| Umidità | 32–33 | TS: byte basso corrente; byte alto setpoint descritto nei commenti. |
| Setpoint | 34–35 | valore BE + 16 °C; ddnlv usa byte35; limiti comuni 16–30 °C, passi di 1 °C. |
| Checksum | 36 | Somma additiva nel formato ordinario. |

I word indices usati da TS includono l'header interno; i gruppi di bwitosze sono numerati da 1. Da non confondere con offset dell'envelope LAN.

La PR #54 corregge una precedente confusione health/fresh-air: health va in grp9 bit3, non grp10 bit0. La nuova integrazione non deve associare funzioni avanzate a valori non confermati dal modello fisico. Il comando gruppo consente di modificare più campi, ma scrivere zeri in campi non gestiti potrebbe disattivare funzioni attivate col telecomando. La nuova strategia di read-modify-write deve preservare i flag scrivibili documentati non modificati; non ricopiare in blocco campi di sola lettura o ignoti come se fossero scrivibili. Durante la Fase 1/3 serviranno fixture e prove differenziali sul telecomando per validare maschere e comportamento dei campi riservati. Nessuna scrittura esplorativa di opcode sconosciuti.

### 3.4 Variante byte/nibble (V3 secondo bwitosze)

Il terzo progetto documenta un secondo layout, calibrato su un singolo esemplare (R). Usa lo stesso envelope TCP e query 4D01, ma con un comando 6001 basato sui primi dieci byte del blocco stato. Nel blocco (dal payload[12]):

- byte0: setpoint +16 °C;
- byte2: nibble alto modalità con mapping diverso dal word; nibble basso fan;
- byte5: bit0 power e bit4 quiet;
- byte10: corrente in mezzi gradi, se presente e valido per quella implementazione.

Il codec V3 non abilita swing o turbo. La selezione nel repository ibrido dipende dalla lunghezza del typeIdentifier restituito dal cloud. Non avendolo in una configurazione totalmente offline, non si deve classificare in modo arbitrario né inviare il comando 6001 al Nebula. Proposta: in 0.1.0 supportare esclusivamente il word layout validato con query di sola lettura; classificazione esplicita e verificabile, eventuale V3 in una release futura dopo acquisizione di fixture e hardware idoneo. La nomenclatura V2/V3 è quella del repository complementare e non va confusa con le sigle KZW-W001/KZW-W002 del modulo.

### 3.5 Checksum, escaping, CRC e limiti della conoscenza

Dell'envelope e del payload ordinario sono noti lunghezze, direzioni e checksum attraverso codice e fixture. [HaierProtocol, protocol reference](https://github.com/paveldn/HaierProtocol/blob/main/doc/protocol_reference.rst) descrive inoltre il livello seriale UART: escaping FF 55 e CRC-16/ARC opzionale indicato dal bit 0x40. È una fonte utile per progettare il validatore, ma non è prova che l'envelope TCP trasporti sempre la stessa rappresentazione seriale, con identico escaping/CRC. Non implementare alla cieca algoritmi seriali per il percorso LAN. Acquisire campioni reali flags != 0 e byte FF interni; fino a validazione, rifiutare esplicitamente varianti non supportate. Non inventare checksum o sequenze.

## 4. Capacità funzionali e compatibilità

| Funzione | ddnlv | bstuff core | bwitosze | Stato proposto 0.1.0 |
|---|---|---|---|---|
| Power on/off | S/H | S | S | Sì, verifica stato dopo comando |
| Ambiente e setpoint | S/H | S | S, due codec | Sì, risolvere divergenza lettura ambiente |
| Heat/cool | S; H | S | S | Sì, ripetere test di entrambe |
| Fan low/medium/high/auto | S/H (fan in generale) | S | S | Sì, verificare ciascun valore, vincolo fan-only |
| Swing verticale off/on | S/H | S | V2 sì; V3 no | Sì |
| SMART, DRY, FAN_ONLY | S, non tutti verificati H | S (HomeKit espone sottoinsieme) | S | Da validare prima di esporre |
| Aggiornamento da telecomando | H, polling/receive | S, dichiarato R | S, push/poll | Sì, misurare latenza acceso e spento |
| Health | Non esposto; gruppo azzera flag | S, correzione #54 | Non esposto | Non esporre finché verificato |
| Quiet/turbo | Non esposti | Lettura | V2 controllo; V3 quiet | Posticipare |
| Telemetria extra | No | Lettura parziale | Ambiente | Posticipare |
| Multi-device | Entry per MAC, problemi lifecycle | Istanze indipendenti | Coordinatore per device | Sì, test di concorrenza |
| Modifica indirizzo IP | Non implementata | Config esterna | Options flow | Sì, reconfigure UI |

**Hardware:**
- **H — Nebula AS15NS1HRA-WF**, DC Inverter, WN4616A / 0011800292B / KZW-W001, V98533 Y1 / GB20150105. Modulo originale. [Issue #1](https://github.com/ddnlv/haier-kzw-w002-local/issues/1) conferma power, setpoint, ambiente, ventola, swing, riscaldamento, sync IR e recupero dopo restart HA. Il brief indica anche raffrescamento; la checklist pubblica non lo cita esplicitamente: test di accettazione separato. Supportato dall'integrazione precedente, candidato primario, non ancora certificato per il nuovo software.
- **R — HSU-09HNH103/R2 Lightera**, On/Off, KZW-W002 / 0011800292M, MK-QTWIFI-03 / LS20160119, firmware G_1.0.00 / e_1.2.03. Dichiarato funzionante nel README ddnlv. Non testato da noi.
- **R — modelli/firmware terzi:** [issue bstuff #48](https://github.com/bstuff/haier-ac-remote/issues/48) riferisce comportamento diverso tra e_2.3.12 (funzionante) ed e_2.5.14 (problemi). Porta aperta o nome modulo non bastano per confermare supporto.
- Seconda unità senza modulo originale: fuori perimetro della prima release; nessun nuovo hardware.
- Dispositivi crittografati, hOn, Haismart/U+, altre piattaforme o moduli solo UART: fuori perimetro.

La matrice pubblica dovrà distinguere supporto testato sul nuovo software, segnalazioni su altri progetti e non verificato; aggiungere modello, part number, firmware se disponibile, versione dell'integrazione, funzioni collaudate e fonte.

## 5. Analisi delle connessioni e dei difetti

### 5.1 ddnlv: causa del consumo anomalo

La [segnalazione del 28/11](https://github.com/ddnlv/haier-kzw-w002-local/issues/1#issuecomment-7235872160) descrive modulo raggiungibile e controllo ripristinato riavviando HA. Il 29/11 il brief riporta profiler con listener/heartbeat, CPU Core circa 12,58% su otto CPU logiche, consumi 40–50 W anziché 20–30 W. Dopo patch e riavvio CPU Core circa 0,18%. Successivo RST reale alle 11:50:55, CPU ancora circa 0,14%, controllo recuperato con il solo Reload. La causa della disconnessione originaria resta sconosciuta; non attribuirla a VLAN, AP o cloud senza prova.

Nel loop listener (haier_ac.py righe 68–85), EOF produce b''; il controllo lunghezza esegue continue, ma la recv successiva restituisce subito ancora EOF. Un errore permanente è anch'esso intercettato e ignorato facendo immediatamente continue. Non c'è alcuna pausa né uscita. Il timeout di 5 s non protegge da EOF/RST immediati. È coerente con saturazione di un core logico (100/8 = 12,5% su una metrica normalizzata a otto CPU; non per tutte le metriche).

**Prova E:** importato il solo haier_ac.py upstream, senza Home Assistant o rete, in un ambiente isolato. Una socket fittizia ha restituito EOF o sollevato ConnectionResetError ad ogni recv, con interruzione esterna obbligatoria al tentativo 10.000. Il listener ha effettuato tutti i 10.000 tentativi in entrambi i casi senza uscita autonoma (circa 0,8 ms e 1,8 ms nel mock; tempi non confrontabili con server e socket reali). Un payload di esattamente 35 byte ha provocato analogamente 10.000 tentativi, perché l'eccezione dell'indice è mascherata. È una dimostrazione controllata del percorso logico, non una misura del carico di HA.

| Difetto verificato staticamente (S) | Conseguenza / priorità |
|---|---|
| EOF ignorato; catch indiscriminato in ricezione | P0: busy loop su errore persistente |
| Nessun supervisore di riconnessione; _connect solo da start | P0: device resta inutilizzabile |
| Unload rimuove riferimento senza stop; callback non rimossa; thread daemon non attesi | P0: thread/socket/callback possono sopravvivere a reload |
| len >= 35 poi accesso [35] | P0: IndexError; 36 basta solo per leggere, 37 serve per frame status ordinario completo |
| recv(1024) usata come pacchetto | P0: frammentazione scartata, frame concatenati ignorati; TCP non conserva confini |
| Errori di send soppressi | P0: impossibile distinguere successo/errore |
| Startup cattura l'errore senza propagazione, stato predefinito | P0: integrazione appare configurata con stato non verificato |
| Nessun controllo checksum/opcode/MAC/seq o lunghezza effettiva | P1: dati malformati possono alterare stato o provocare errori |
| Heartbeat a intervalli misurati con time.time e più fonti di invio | P1: query iniziale duplicabile; seq e stato condivisi senza lock |
| Setter mutano stato prima dell'esito, flag inutilizzati azzerati | P0/P1: race, perdita aggiornamenti IR, effetti collaterali possibili |
| Nessun available basato sulla comunicazione | P0: entità stale |
| Config flow non prova il protocollo / IP reconfigure assente | P1: configurazione errata accettata |

La patch diagnostica elimina il sintomo di CPU e consente shutdown migliore, ma non è un gestore di connessione. Conservare il backup, non intervenire ulteriormente sulla produzione prima di definire test e rollback.

### 5.2 bstuff: miglioramenti reali da sfruttare, limiti da correggere

In HaierAC.ts:
- Unico socket, promise di connect condivisa, stati idle/connecting/connected.
- Socket nuovo quando si stabilisce una nuova connessione; on close risolve richiesta pendente e pianifica reconnect. Backoff 1,2,4… s con cap base 30 s e jitter additivo fino a 499 ms; reset tentativi al connect. Timeout default 3 s.
- Coda a un comando in volo, gap default 150 ms (tra job). Seq modulo 256, pending slot, timeout risposta distinto da guasto TCP. La ricezione applica lo stato prima di risolvere il comando.
- Riavvio/riconnessione richiede status 4D01; extractFrames conserva frammenti, divide concatenati e cerca marker dopo byte spuri.
- destroy ferma il timer di reconnect, elimina socket corrente e risolve richiesta in volo.

Rischi/difetti aggiuntivi riscontrati (S = percorso nel codice; effetti P se non testati):
1. **Checksum RX errato.** TheParser assegna il byte corrente a checkSum prima di confrontarlo col byte finale (parsers.ts, 251–257). Il confronto al termine è sempre uguale; non somma i byte. Frame con checksum alterato possono superare tale controllo. Il parser stato controlla FF FF e word 0x2200, ma non il subcomando 6D01 né tutti gli identificatori.
2. **State iniziale inventato** (21 °C, FAN, OFF ecc.). La proprietà state$ è inizializzata prima del primo frame valido. Non esiste disponibilità/freschezza separata dalla connessione.
3. **Distruzione incompleta durante connect.** Il socket in fase di apertura è una variabile locale, non ancora _socket; destroy non lo chiude e la callback di connect non verifica _destroyed. Coda svuotata senza risolvere le Promise dei job scartati. Una chiamata successiva alla distruzione può lasciare un job pendente. Test indispensabili.
4. **Reconnect e stato stale.** _ensureConnected risolve il socket prima della query di risincronizzazione, che viene inserita in fondo alla coda. Un comando accodato potrebbe partire prima del primo stato fresco; il backoff può essere aggirato da nuove richieste che invocano _ensureConnected direttamente.
5. **Silenzio prolungato.** Manca heartbeat periodico nel core corrente: refresh all'avvio/riconnessione e su richiesta; uno stream vivo ma muto può rimanere indefinitamente senza comunicazione utile. Non prendere il timeout di un solo comando come prova di socket morto, ma introdurre soglia di freschezza e sonde distanziate.
6. **Semantica on implicita.** changeState accende se power falso; non verifica l'esito di on prima del comando gruppo; encoder gruppo forza power bit0. Anche l'errore di connessione può produrre undefined a fronte di Promise dichiarate boolean. Tipizzare errori e risultati, non eseguire comandi successivi dopo un fallimento ambiguo.
7. **Preservazione flag limitata.** Encoder gruppo azzera grp10 e altri campi; health viene preservato tramite lo stato tipizzato, non tutte le opzioni. La frase “left untouched” nei commenti non è prova che la scrittura di zero lasci intatto l'hardware.
8. **Validazione/ACK.** L'ACK è correlato dal solo seq tra risultati parsati; un frame spontaneo correlato accidentalmente non è conferma. Validare marker, tipo, opcode, destinazione, checksum, sessione, sequenza e, dove possibile, effetto sullo stato. La normalizzazione MAC non ne impone la lunghezza; parser estrae MAC, ma non lo confronta col device. Frame incompleti dichiarati con lunghezza falsa possono consumare frame successivi: recovery e deadline.
9. **Gap applicato tra job e non tra tutte le scritture interne.** changeState può inviare on + group nella stessa unità di coda; prevedere il gap anche tra i due telegrammi.
10. **Lifecycle Homebridge.** L'adattatore si sottoscrive a state$ ma non risulta una chiamata a destroy nel suo codice; utile come esempio di presentazione, non come modello cleanup HA.

### 5.3 bwitosze: asyncio sì, reconnect e disponibilità da riscrivere

Nel local client readexactly(80) e readexactly(plen) gestiscono frammentazione e concatenazione se il flusso resta allineato; non risincronizzano su marker corrotto. Lo stream reader esce su EOF/ConnectionError e pianifica reconnect dopo 3 s; fallimenti riprovano dopo 5 s, senza backoff esponenziale. Il keepalive attende 12 s fra query.

Problemi desunti dal sorgente:
- _read_loop non chiude/azzera writer nel finally; _reconnect può uscire se is_online valuta un writer non ancora in closing anche con reader finito: possibile riconnessione mancata.
- Handle call_later non conservati/cancellati; async_stop cancella task e chiude writer senza attenderli o wait_closed. _connect può essere chiamato da write/reconnect contemporanei: lock aiuta ma non coordina stop e non protegge l'intera transazione.
- Keepalive può interrompersi quando fallisce una write; recovery dipende dal reader. Occorre tenere separata la connessione TCP da risposta protocollo.
- _frame è cache non invalidata su disconnessione; _async_update_data può restituire subito uno stato vecchio dopo poll, oppure data esistente / HaierState() anche senza risposta nuova. CoordinatorEntity.available non garantisce che la sessione sia effettivamente viva. Il listener push non conserva la funzione di unsubscribe.
- La ricezione controlla marker, lunghezza minima e tipo parziale; estrae payload senza verificare subcmd/checksum. extract_block rimuove dati a seconda di length/flags ma non verifica integrità o CRC.
- Il coordinatore esegue read-modify-write senza un lock transazionale comune ai setter; due operazioni concorrenti possono sovrascrivere modifiche. Impostare temperatura/ventola forza power=True; non è la semantica desiderata per tutte le operazioni.
- In CodecV2 le parole swing/flags10/11 sono preservate selettivamente ma la word flags9 è ricostruita dal solo power, quindi health/altri flag possono essere perduti. CodecV3 costruisce su raw_block o zeri in assenza di stato, e un valore non valido può essere mascherato.
- Setup che fallisce dopo aver avviato uno o più endpoint locali potrebbe non liberarli: serve cleanup anche su eccezione o cancellazione nel setup.
- L'implementazione ibrida effettua polling a più livelli (keepalive più coordinator); non replicare questo doppio meccanismo.

## 6. Test esistenti e qualità dell'evidenza

| Progetto | Test presenti nella revisione | Valutazione |
|---|---|---|
| ddnlv | Nessuna directory/suite di test nel tree, nessuna GitHub Actions | Evidenza soprattutto prova manuale; regressioni non protette |
| bstuff | 6 file *.test.ts; 19 casi it() con Vitest, snapshot; script npm per typecheck, test, coverage e formatting | Riferimento prezioso, ma copertura non misurata qui e nuovi rischi aperti |
| bwitosze | Nessuna suite o workflow CI nel tree | Calibrazione manuale per V2/V3; codice non coperto da regressioni automatiche pubbliche |

Dettaglio dei 19 test TypeScript (directory [__tests__](https://github.com/bstuff/haier-ac-remote/tree/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/__tests__)):
- HaierAC.test (1): feed di fixture catturata e snapshot dello stato.
- commands.test (1): snapshot comando on.
- raw-commands.test (1): snapshot MAC ASCII.
- protocol.test (6): posizioni campi, encoding checksum, health separato da fresh air, lettura flag/telemetria.
- extractFrames.test (5): frame unico, split, concatenazione, junk iniziale, header parziale finale.
- connection.test (5): server TCP localhost, ACK, concorrenza serializzata su unica connessione, timeout senza reconnect, dedup on, stato. Il server del test assume a sua volta un evento data per richiesta, quindi è un buon smoke test ma non un simulatore completo.

La suite non dimostra automaticamente EOF/RST, reconnect dopo interruzione, offline lungo, teardown durante connect, coda cancellata, wrap seq, ACK tardivi/spontanei, checksum RX errato, varie lunghezze, corruzione, controllo da IR concorrente, availability o lifecycle HA. I tre drop nello stress test dell'autore non sostituiscono test automatici ripetibili. Non risultano percentuali di copertura verificate: non inventarle.

## 7. Componenti riutilizzabili e cosa riscrivere

| Area | Prendere come riferimento | Riscrivere/estendere |
|---|---|---|
| Protocollo | Costanti, mappa word, query/on/off/group e checksum TX; fixture sintetizzate; separazione codec bwitosze | Framing bounded, validazione RX completa, tipi e capability, maschere scrivibili, differenze firmware |
| Connessione | Single-flight/backoff/queue TS; asyncio streams bwitosze | Un unico supervisore asincrono, gestione EOF/RST, timeout, freshness, shutdown strutturato |
| Stato | RxJS come concetto push; HaierState come concetto di dataclass | Modello immutabile/esplicito unknown, timestamp monotono, stato confermato distinto da richiesta |
| Home Assistant | Config entry per MAC ddnlv; runtime_data, DeviceInfo e coordinator bwitosze | Configflow con prova protocollo, reconfigure, API native temperature, cleanup e availability |
| Test | Idee di fixture e mock TCP di TS, casi di regressione | Simulatore Python indipendente e suite completa HA |

Evitare un porting riga per riga. Preferire implementazione nativa Python con dipendenze standard; riutilizzare concetti e test vectors con provenienza documentata. Non includere cloud, AES MQTT, login, SDK proprietario, Node, bridging Android, UART o modalità generiche non verificate.

## 8. Altri progetti pertinenti e documentazione

- [roeij/py-haier-ac-remote](https://github.com/roeij/py-haier-ac-remote): precedente porting Python basato su bstuff e construct; README WIP, principalmente parsing dello stato e osservazione che AC acceso invia dati periodici. Priorità come confronto delle temperature/protocolli e del push, non client produttivo.
- [filippobenozzi/hass-haier-smartair](https://github.com/filippobenozzi/hass-haier-smartair): integrazione HA domain haier_ac_bridge con bridge Android oppure LAN sperimentale. In [api.py](https://github.com/filippobenozzi/hass-haier-smartair/blob/main/custom_components/haier_ac_bridge/api.py) si trovano client asyncio, buffer limitato, lock I/O e comando, wait_closed, retry una volta; interessante anche reconfigure e CI. Non è completamente equivalente a un client push: polling include init non documentato, re-invio in caso di errore e stato ottimistico, da evitare. Il progetto offre spunti, non va confuso con l'obiettivo nuovo.
- [oxystin/homebridge-haier-air-conditioner](https://github.com/oxystin/homebridge-haier-air-conditioner): derivato Homebridge, controlli simili e lista di modelli dichiarati funzionanti; non estendere automaticamente la matrice della nuova integrazione.
- [fastfend/HaierACBridge](https://github.com/fastfend/HaierACBridge) e [plugin Homebridge](https://github.com/fastfend/homebridge-haieracbridge-platform): evidenze storiche relative al cloud SmartAir2, richiedono bridge/app/account. Esclusi dal runtime.
- [paveldn/HaierProtocol](https://github.com/paveldn/HaierProtocol): libreria C++ e simulatore SmartAir2, reference di frame/escaping/checksum/CRC e architettura transazionale. Il simulatore esistente opera sul protocollo seriale, non sull'envelope TCP che serve a noi.
- [paveldn/haier-esphome](https://github.com/paveldn/haier-esphome/blob/master/docs/haier_modules.rst) e [ESPHome Haier](https://esphome.io/components/climate/haier/): documentazione sui moduli e protocolli seriali SmartAir2/hOn; sostituzione modulo fuori scope.
- [enapt/haismart-local](https://github.com/enapt/haismart-local): usa anche port 56800, ma è la piattaforma Haismart/U+ con chiave recuperata tramite account. Il README distingue chiaramente SmartAir2 dal suo protocollo. Non è alternativa local-only senza account per questo hardware.

Il codice di ulteriori progetti è stato letto a campione dove indicato; non costituisce un audit esaustivo di tutti i progetti dell'ecosistema. Le specifiche vendor richiamate nei commenti TS/codec cloud non risultano incluse nei tree dei tre repository acquisiti: considerare le mappe come reverse engineering da corroborare, non documentazione ufficiale.

## 9. Licenze e attribuzioni

- ddnlv: file [LICENSE](https://github.com/ddnlv/haier-kzw-w002-local/blob/main/LICENSE) MIT, copyright 2026 ddnlv. Conservare integralmente avviso e licenza per qualsiasi porzione sostanziale riutilizzata.
- bwitosze: [LICENSE](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/main/LICENSE) MIT, copyright 2026 bwitosze. Stessa condizione; mantenere attribuzioni alla genealogia di reverse engineering (fastfend ed ESPHome/paveldn).
- bstuff: entrambi i file package.json dichiarano MIT e autore Andrew Lavrentev (vedi [core](https://github.com/bstuff/haier-ac-remote/blob/master/packages/haier-ac-remote/package.json) e [plugin](https://github.com/bstuff/haier-ac-remote/blob/master/packages/homebridge-haier-ac/package.json)). Nel tree master esaminato non è presente un file LICENSE completo. La dichiarazione SPDX è evidenza dell'intento, ma prima di distribuire un porting copiato o fixture sostanziali occorre recuperare il testo di licenza e notice applicabili, o chiarire con l'autore. Fino a quel momento descrivere il protocollo e implementare autonomamente senza trascrivere codice/translitterare funzioni. Non inventare anni/copyright. Non è un parere legale.
- paveldn/HaierProtocol: LICENSE MIT, copyright 2022 Pavlo Dudnytskyi. Se si riutilizza codice o documentazione, riportare notice e licenza; non necessario dipendere dalla libreria C++.

Raccomandazione: scegliere MIT anche per il codice originale, mantenere LICENSE, THIRD_PARTY_NOTICES.md e una sezione Credits nel README con commit analizzati; distinguere esplicitamente codice copiato/portato da documentazione consultata. Per altri repository verificare licenza concreta prima del riuso. Usare nome Haier per indicare compatibilità, con disclaimer di progetto non ufficiale; non usare logo o elementi di branding proprietari senza autorizzazione. Diagnostica/fixture pubbliche prive di MAC reali, IP, token e dump personali.

## 10. Architettura raccomandata

### Separazione dei livelli

Proposta iniziale: un solo repository con una libreria pura Python contenuta sotto la directory dell'integrazione (HACS installa i file del component). Rimandare package PyPI separato a quando API e protocollo saranno stabilizzati. Questo evita dipendenza da pubblicazione coordinata, ma mantiene la libreria testabile separatamente senza Home Assistant. Un eventuale package esterno futuro richiederebbe versioning e gestione requirements, utile con altri consumer ma prematuro ora.

```
custom_components/haier_smartair_local/
    __init__.py           # setup/unload; runtime_data
    manifest.json         # domain, version, local_push se confermato
    const.py
    config_flow.py        # user, reconfigure
    climate.py            # ClimateEntity dal solo stato confermato
    coordinator.py        # ponte stato/availability → HA
    diagnostics.py        # dati redatti e contatori
    strings.json
    translations/{en,it}.json
    protocol/
        __init__.py
        framing.py        # envelope, decoder streaming con limiti
        codec.py          # word dialect, mappe e checksum
        models.py         # state, capabilities, request/result
        client.py         # connessione, transazioni, lifecycle
        errors.py
tests/
    unit/                 # framing, checksum, codec, mapping
    integration/          # server TCP fittizio e client
    homeassistant/        # config flow, climate e reload/unload
    fixtures/             # frame sintetici + provenienza
docs/
    protocol.md
    compatibility.md
    test-plan.md
    migration.md
README.md  LICENSE  THIRD_PARTY_NOTICES.md
CHANGELOG.md  CONTRIBUTING.md  SECURITY.md  ROADMAP.md
hacs.json  .github/workflows/  .github/ISSUE_TEMPLATE/
```

Tutti i file runtime devono risiedere sotto l'unico component; verificare requisiti HACS aggiornati inclusi asset brand originali. La libreria interna non importa HA, neppure per poter leggere modelli o parser.

### Macchina a stati e confini di sessione

```
STOPPED → CONNECTING → SYNCING → READY
             │            │       │
             └────────────┴───────┴──→ DISCONNECTED/BACKOFF
                                            │
                                            └──→ CONNECTING
              (da ogni stato: STOPPING → STOPPED)
```

- Un supervisore per device è l'unico autorizzato ad aprire/rimpiazzare il socket. Usa asyncio.open_connection con deadline esplicita; gestisce reader unico, writer e health check. In ogni sessione incrementa un generation ID, reset buffer e pending request. Mai riusare writer morto.
- Al connect eseguire esclusivamente una query status non mutante; passare a READY solo dopo frame valido e identificazione attendibile del device/codec. Nessun comando on automatico durante sincronizzazione/reconnect.
- Stream parser limitato per dimensione e timeout; marker, lunghezza envelope, prefisso, lunghezza interna, checksum, tipo/subcmd, MAC/seq dove verificati. Gestire junk, pacchetti parziali e concatenati. Frame non validi non aggiornano stato/availability.
- Supervisor su EOF/RST: segnalare unavailable immediatamente, chiudere writer e attendere wait_closed con timeout; annullare reader, lavoro in corso e futures, riprovare con backoff + jitter. Il loop attende realmente, niente CPU spin. Reset backoff solo dopo sync valido, non dopo la sola apertura TCP. Distingue connessione riuscita, protocollo valido e stato fresco.
- Una richiesta in-flight per device (coda limitata o lock transazionale con deadline). Gap per telegramma, seq modulo 256, matching a sessione/tipo/seq e controllo stato dopo il comando quando possibile. La coda non deve conservare richieste obsolete: rifiutare o invalidare su indisponibilità/perdita connessione. Timeout dopo invio significa esito incerto: interrogare stato, non ritrasmettere automaticamente mutazioni, soprattutto ON.
- Ricezione asincrona aggiorna snapshot atomico immutabile e notifica listener; no I/O nell'accesso alle proprietà HA.
- Heartbeat unico, basato su stato/freschezza e tempo monotono; se il device continua a inviare frame spontanei, evitare richieste ridondanti. Dopo silenzio, query innocua; dopo più fallimenti consecutivi dichiarare unavailable e riaprire controllatamente anche se TCP non segnala errore.
- Stop idempotente, anche se in connect/backoff/sync: cancellare e attendere tutti i task, timers/futures, unsubscribe, close/wait_closed bounded. Assicurare cleanup anche su setup parziale o cancellato.

Parametri da valutare sperimentalmente (P, non valori protocollo): connect timeout 5 s, response timeout 3 s, write/close bounded, gap 150 ms minimo, query indicativa ogni 15 s se non arrivano update, stale circa 45 s o tre sonde fallite, backoff base 1 s raddoppiato con jitter fino a un massimo totale 30 s. Regolare in base a tracce reali, modulo e comportamento in off; inizialmente tenere valori interni, non esporre molte opzioni avanzate. Deadline end-to-end anche per attesa in coda; usare monotonic.

### Semantica di controllo

Distinguere desired/confirmed e stato di connessione. Richiedere uno stato fresco prima di ogni read-modify-write che ne dipende, dentro la stessa transazione. Non aggiornare il confirmed state finché non arriva uno status valido. Esporre errori HA traducibili (timeout, unavailable, unsupported) e, dopo esito incerto, refresh senza replay. Un comando esplicito ON o selezione modalità non-OFF può accendere; setpoint/fan/swing a dispositivo spento non devono accendere implicitamente. Prima di implementare invio in off, verificare se l'hardware lo consente senza auto-on; in alternativa non inviare e mostrare errore chiaro. Evitare cache non confermate persistenti o auto-ripristino all'avvio. Spegnimento dedicato. Non deriva hvac_action da hvac_mode: il compressore può essere fermo quando la modalità è HEAT/COOL.

### Home Assistant moderno

Valutazione delle [API climate correnti](https://contributors.home-assistant.io/core/entities/climate/): la documentazione aggiornata il 13/11/2026 conferma che `temperature_unit`, `current_temperature`, `target_temperature` e corrispondenti attributi senza native_ saranno rimossi in 2027.11. Usare `_attr_native_temperature_unit = UnitOfTemperature.CELSIUS`, native_current_temperature, native_target_temperature e coerenti setter; HA gestisce conversioni. Stabilire minimum supported Core in Fase 1 in base alla versione realmente installata e verificare una matrice CI; non assumere compatibilità indiscriminata con versioni anteriori alle API native.

- Config flow con IP/host, MAC strettamente validato (dodici hex), nome opzionale. Non interrogare contemporaneamente lo stesso climatizzatore da due client. Validazione query read-only e timeout; rifiutare unsupported protocol e mismatch identità. Unique ID MAC normalizzato, DeviceInfo con identifiers domain+MAC e connessione MAC; non usare IP come identità, niente default fittizi.
- Reconfigure permette modifica indirizzo, verifica stesso MAC, ricarica dopo successo, gestisce endpoint offline senza duplicare entry; consultare [config flow](https://contributors.home-assistant.io/core/integrations/config-flow/).
- `ConfigEntry.runtime_data` tipizzato; setup fallito iniziale con ConfigEntryNotReady per problema temporaneo, cleanup completo. Dopo setup riuscito, il supervisore gestisce indisponibilità senza ricaricare l'entry.
- Coordinator push per device (senza polling duplicato) e CoordinatorEntity; usare async_set_updated_data su frame validi, stato diagnostico di error/disconnect esplicito, refresh unico gestito dal client. Classificazione local_push se la verifica conferma notifiche spontanee, altrimenti local_polling. [HA Fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/).
- Device capability gate per swing, fan, modes e optional. SMART non va equiparato automaticamente ad AUTO HA o HEAT_COOL: verificare la semantica e i vincoli setpoint. Manteniamo separate le scelte sulla modalità automatica.
- EN/IT, identificativi stabili per installazioni multiple. Diagnostica redatta tramite async_get_config_entry_diagnostics e async_redact_data, test snapshot; includere connessione, uptime sessione, ultimo frame valido, età stato, numero reconnect/timeout/errori, ultimo errore sanificato, versione, variante protocollo. Evitare raw dump di default e MAC/IP nei log condivisi.
- Migrazione documentata: nuovo domain implica nuove entità; backup, annotare entity_id/automazioni, disabilitare vecchia entry prima di prova, riassegnare entity_id se coerente e aggiornare automazioni/dashboard, conservare possibilità rollback. Non manipolare direttamente storage HA e non inviare comandi dopo auto-restore.

Fonti HA ulteriori: [diagnostics](https://contributors.home-assistant.io/core/integrations/diagnostics/), [requisiti HACS](https://www.hacs.xyz/docs/publish/integration/). HACS richiede una sola integrazione e manifest con domain, documentation, issue_tracker, codeowners, name, version; prevede asset brand. CI hassfest e HACS validation insieme a lint, typing e test. La prima release non è automaticamente inclusa nel catalogo.

## 11. Strategia di test e criteri di rilascio

Il simulatore TCP locale deve implementare framing sia RX sia TX e risposte di stato deterministiche, non un semplice echo. Simula le proprietà note del word codec; non usarlo per inventare comportamenti proprietari. Serve capacità di inviare frame spontanei (emula IR), spezzati o aggregati; ritardare, scartare, corrompere, chiudere/reset connessioni, non rispondere pur tenendo il TCP aperto; registrare numero di sessioni, comandi ricevuti, seq e stato power. Fixture sintetiche e campioni reali anonimizzati con riferimento a modello e contesto.

| Gruppo | Test necessari | Criterio misurabile |
|---|---|---|
| Framing/codec | Query/on/off/group; checksum RX/TX; ogni split point, frame concatenati, junk/header/len corrotti, payload corto 35/36, tipo/MAC/seq errati, FF interni, flags CRC non supportati | Accettazione dei soli frame supportati validi; nessuna lettura fuori limite; memoria bounded; niente transizioni di stato da pacchetto invalido |
| Connessione | Connessione riuscita, rifiutata, timeout connect/read/write, EOF, RST, perdita dopo query e dopo comando, rete silente e ritorno | Auto-reconnect senza reload; una sola sessione per device; backoff rispettato; query prima di mutazioni |
| Regressione CPU | Server chiude ordinatamente e poi resetta; trasporto resta offline | Nessun loop di recv/read su socket morto; contare tentativi in finestre di tempo, controllare task e CPU del processo; non usare solo sleep o timeout di test |
| Concorrenza | Burst di setter, heartbeat + comandi, IR nel mezzo, seq wrap e risposta tardiva; due device indipendenti | Una transazione in-flight/device; gap; stati aggiornati in ordine; input non perduto/sovrascritto; no false ACK |
| Safety | Disconnect con ON o cambio accodato, timeout ON seguito da sync, riavvio con device off, comandi non supportati | Nessuna accensione implicita/replay di mutazione; future risolte oppure errore deterministico |
| Lifecycle | stop durante connect/backoff/read/command, reload ripetuti, shutdown, setup parziale fallito | Zero task/timer/socket/listener residui, coda risolta; cleanup idempotente |
| HA | Config/duplicate/MAC error/reconfigure, availability immediata/stale, feature gate, temperature native, multi-device, traduzioni | Entry create solo con risposta valida; identificatori stabili dopo IP change; diagnostica senza dati sensibili |
| Stabilità reale | IR, tutte le funzioni target, ACL/no cloud, spegnimento Wi-Fi o isolamento TCP, recupero, permanenza offline, reload e riposo | 48–72 h iniziali, successivi 7 giorni prima di raccomandare uso stabile; verifica comparativa CPU/load/temp/W |

Proposta CI GitHub Actions: ruff lint/format, typing (mypy o pyright), pytest+pytest-asyncio, coverage con soglia sulle parti protocollo e lifecycle (es. 90% iniziale obiettivo, non metrica attuale), pytest-homeassistant-custom-component con versioni pin compatibili, hassfest e HACS validate. Test PR/push e controlli versione release; workflow in sola lettura per PR non fidate. Prima di HACS release, controllare assenza di segreti e tracce private; testare artifact installabile.

### Test reale sul server di riferimento e rollback

Nessuna modifica ora. Dopo approvazione Fase 1/2 e test automatici:
1. Definire finestra di test concordata, backup HA e copia del component patchato, annotare versione Core, entità e automazioni; iniziare col solo Nebula.
2. Disabilitare integrazione precedente e verificare che socket/thread siano chiusi; niente app SmartAir2 in parallelo per evitare contendere la sessione. Se necessario usare prima istanza di test isolata; non avviare due client contro il medesimo device.
3. Baseline riproducibile di almeno un intervallo di riposo (W, Core CPU, CPU totale, temp, load, RAM), condizioni confrontabili (Frigate stessa configurazione/carico). Per valori noti: normale 20–30 W e load circa 0,5; l'anomalia 40–50 W e load 1,5. Distingui metriche, considera altre attività del server e misurazione su intera macchina.
4. Collaudare round-trip ON/OFF, setpoint, heat/cool, fan e swing; confermare fisicamente/pannello/telecomando, update da IR, nessuno switch spontaneo. Bloccare temporaneamente il solo traffico HA-to-clima con una regola reversibile o simulare una perdita di connessione, previa approvazione, evitando impatti su rete/altre automazioni. Verificare unavailable, tempo di recupero, stato letto fresco e assenza di comandi spuri.
5. Eseguire test prolungato, disconnessioni ripetute e reload; accettare solo assenza di plateau CPU tipo 12,5%, crescita task/memoria o consumi persistenti attribuibili al nuovo client. Confrontare mediana e picchi su condizioni equivalenti; tolleranze da fissare con misure baseline.
6. Rollback in caso di errore: unload/disable nuova entry, verificare cleanup; ripristinare component vecchio patchato dalla copia concordata e riabilitare; se necessario riavvio Core dopo ripristino, non ripristinare direttamente file interni storage. Rimuovere regole firewall temporanee; non pubblicare dati privati.

## 12. Proposta per il perimetro 0.1.0 (da concordare)

**Obbligatorio:** controllo LAN senza credenziali e senza Internet anche in setup e reload; supporto della sola variante word comprovata sul Nebula; on/off, temperatura ambiente e desiderata, riscaldamento/raffrescamento, quattro velocità ove valide, swing verticale, sync telecomando; config flow e reconfigure IP, multi-device con unique ID MAC, availability, EN/IT, diagnostica e debug, teardown pulito; simulatore, test e documentazione di migrazione/rollback; sviluppo inizialmente privato.

**Condizionato a prova reale:** AUTO/SMART, DRY e FAN_ONLY; dettagli della temperatura ambiente e semantica dei setter a clima spento. Esposizione solo se confermata. Il KZW-W002 dell'autore precedente è candidato, non certificato per noi.

**Escluso da 0.1.0:** V3/6001, quiet/turbo/health/eco, umidità/temperatura esterna/PM/consumi, swing orizzontale, discovery automatica, supporto hOn/crypto/cloud, firmware/UART, libreria PyPI separata, catalogo HACS ufficiale. Potranno entrare in roadmap dopo riscontro hardware e fixture.

### Decisioni da approvare prima della Fase 1

1. Confermare word layout come unico obiettivo iniziale e separazione in libreria Python interna.
2. Confermare policy comandi: non accendere per modifica parametro a dispositivo spento; nessun replay delle mutazioni dopo perdita connessione; richiedere stato fresco.
3. Confermare priorità diagnosi e affidabilità rispetto a modalità e sensori opzionali; 0.1.0 sperimentale con criteri di rilascio sopra indicati.
4. Dopo approvazione definire piano protocollo e struttura repository, verificare versione effettiva HA e acquisire frame anonimi del Nebula con procedura concordata. Chiarire notice MIT bstuff prima di qualsiasi riuso sostanziale o pubblicazione. Nessun codice di produzione è stato scritto in questa fase.

**Raccomandazione conclusiva:** proseguire con un progetto autonomo asincrono. La novità rispetto agli upstream non è semplicemente l'accesso locale, già realizzato; è un comportamento dimostrabilmente robusto, leggibile e testabile durante le disconnessioni e nel ciclo di vita HA, con compatibilità e semantica dei comandi dichiarate solo sulla base di prove.
