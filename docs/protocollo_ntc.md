# Protocollo per la calibrazione di un termistore NTC con pochi punti

Luca Guerri La Costa, tesi triennale L-8, relatore prof. Oleksandr Kuznetsov.
Account GitHub LGLC-3463, fork https://github.com/LGLC-3463/lut-kan-native.

Parto dal repository lut-kan-native al commit `1a33e7c299937c5ad0a11b022da70805aa657420`, su cui ho rieseguito `run_quick.py` e `ntc_run.py`. Commento, versioni e log sono conservati senza modifiche in `docs/riproduzione_iniziale/`. Questa riproduzione dimostra solo che l'ambiente funziona e non è un risultato della tesi. Il fork oggi è allineato al commit `4969523` dell'originale; fra i file NTC da allora è cambiato soltanto `sensors.py`, proprio nella baseline a un punto.

Il repository contiene già uno studio con 5, 10, 15 e 20 punti (`results/sensor_calib/ncal_sweep.json`), ma usa un solo sensore, aggiunge punti di validazione oltre a quelli di calibrazione, copre da 0 a 100 °C e confronta solo polinomio e LUT. La mia domanda è più vicina a una casa reale: se una persona riesce a misurare pochi punti nell'intervallo in cui vive, quale metodo conviene, contando tutti i punti e confrontando la LUT-KAN anche con i metodi fisici e con la correzione a un punto? E cosa succede quando la temperatura esce dalla zona calibrata?

## Sensore e simulazione

Il sensore è un NTC MF52-103 in un partitore con una resistenza fissa da 10 kΩ, descritto con il modello β del simulatore. Come riferimento uso la scheda tecnica del modello MF52A103F3950 di Semiware, che dichiara 10 kΩ ± 1% a 25 °C e un coefficiente B25/50 di 3950 K ± 1%. Oggi i sensori simulati differiscono solo per B, che varia del 3%, mentre la resistenza a 25 °C è sempre esatta. Mantengo la variazione di B, che è tre volte quella dichiarata e quindi pessimistica, e aggiungo la tolleranza dell'1% sulla resistenza a 25 °C: senza di essa ogni sensore leggerebbe giusto proprio a 25 °C e la correzione a un punto risulterebbe inutile per costruzione. La resistenza fissa la considero esatta. Non modello l'autoriscaldamento: con un'alimentazione di 3,3 V il termistore dissipa al massimo circa 0,27 mW e, con il coefficiente di dissipazione di almeno 2 mW/°C dichiarato in aria ferma, si scalda meno di 0,14 °C, ancora meno in acqua durante la calibrazione.

Il convertitore resta quello del simulatore, da 0 a 1023 (10 bit), con rumore gaussiano di 1 LSB sulle letture di calibrazione. Non è il convertitore a 12 bit dell'ESP32-C3, i cui difetti non sono modellati: l'ESP32-C3 mi serve come riferimento per l'architettura e per stimare memoria e calcolo, non per questi numeri.

## Temperature di riferimento

Immagino una procedura alla portata di chiunque. Il termistore e la sonda di un buon termometro digitale vengono immersi insieme in un recipiente d'acqua, e mescolando acqua fredda e calda si raggiungono le temperature volute, registrando ogni punto quando la lettura è stabile. Prima si controlla il termometro in acqua e ghiaccio a 0 °C; questo serve a verificare lo strumento e non è un punto di calibrazione del termistore, quindi non entra nel conteggio. Nella simulazione la temperatura effettiva di ogni punto si scosta da quella prevista fino a mezzo grado e il termometro ha un errore gaussiano di 0,1 °C.

La calibrazione avviene fra 15 e 30 °C, l'intervallo domestico. Le prove coprono invece da 0 a 50 °C, per vedere anche cosa accade fuori.

## Budget dei punti e separazione dal test

Confronto N uguale a 3, 5, 10 e 20, più 50 come riferimento. N comprende tutti i punti con temperatura nota che un metodo usa, sia per adattarsi sia per scegliere i parametri, e non esistono punti di validazione aggiuntivi. Per questo tutte le impostazioni sono fissate qui e non verranno scelte guardando i risultati.

Le temperature previste per la calibrazione sono equidistanti fra 15 e 30 °C, estremi compresi, e sono le stesse per tutti i sensori e tutte le campagne. A ogni campagna la temperatura effettiva si scosta da quella prevista di una quantità uniforme fra −0,5 e +0,5 °C, limitata in modo da restare dentro l'intervallo. Il punto per la correzione a un punto si sceglie sulla temperatura prevista, non su quella misurata, quindi è deciso prima di qualsiasi misura. Quando N è pari due temperature previste sono alla stessa distanza da 22,5 °C, e in quel caso prendo la più bassa.

| N | Temperature previste (°C) | Punto per la correzione a un punto (°C) |
|---|---|---|
| 3 | 15; 22,5; 30 | 22,5 |
| 5 | 15; 18,75; 22,5; 26,25; 30 | 22,5 |
| 10 | da 15 a 30 con passo 15/9 ≈ 1,67 | 21,67 (pari merito con 23,33) |
| 20 | da 15 a 30 con passo 15/19 ≈ 0,79 | 22,11 (pari merito con 22,89) |
| 50 | da 15 a 30 con passo 15/49 ≈ 0,31 | 22,35 (pari merito con 22,65) |

Con 50 punti il passo è più piccolo dello scarto, per cui l'ordine effettivo dei punti può cambiare da una campagna all'altra; nessun metodo dipende dall'ordine in cui i punti vengono raccolti.

Il test non serve mai a decidere qualcosa. Per ogni sensore uso 201 temperature equidistanti da 0 a 50 °C, con letture senza rumore come nel codice di partenza, e riporto gli errori separatamente dentro la zona calibrata e fuori.

Anche la normalizzazione è fissata in anticipo e uguale per tutti: la ricavo dalla curva nominale fra −5 e 55 °C, cioè da informazioni del datasheet, e non dai valori veri del singolo sensore. Lo stesso intervallo definisce il dominio della LUT, così tutte le prove cadono dentro la tabella e l'errore fuori calibrazione non si confonde con la saturazione ai bordi, che studierò a parte in NTC-03.

## Metodi  

Tutti i metodi ricevono gli stessi sensori e le stesse misure. La curva nominale usa per tutti i sensori lo stesso riferimento di datasheet, cioè 10 kΩ a 25 °C e B di 3950 K, e nessun punto di calibrazione; lo stesso riferimento serve alla correzione a un punto e all'inizializzazione della LUT-KAN. La correzione a un punto aggiunge alla curva nominale lo scostamento misurato in un solo punto, scelto in anticipo come quello previsto più vicino a 22,5 °C, e ignora gli altri. Il polinomio è una retta con tre punti e di terzo grado da cinque in su, così i coefficienti restano sempre meno dei punti. Steinhart-Hart stima i suoi tre coefficienti con i minimi quadrati sugli stessi punti rumorosi. La LUT lineare unisce con segmenti i punti misurati e prolunga il primo e l'ultimo segmento.

Per la LUT-KAN uso la configurazione NTC del repository: un segmento da 32 celle, regolarizzazione sulla derivata seconda pari a 1, learning rate 0,01, 400 epoche e batch pari al minimo fra N e 32. A differenza del codice originale la tabella parte dalla curva nominale, un'informazione sempre disponibile e usata anche dagli altri metodi basati sul datasheet, e alla fine prendo la tabella finale perché non c'è validazione da cui scegliere l'epoca. Con pochi punti molte celle non vedono dati e dipendono solo da inizializzazione e regolarizzazione: è uno degli aspetti che voglio osservare. Per capire quanto pesa l'inizializzazione, alleno anche una LUT-KAN che parte da zero come nel repository, con le stesse impostazioni, gli stessi punti e gli stessi seed; il metodo principale resta quello che parte dalla curva nominale.

## Seed e metriche

Le fonti di casualità sono tre, con seed indipendenti: la generazione dei venti sensori, sempre gli stessi; le misure, con cinque campagne di calibrazione per sensore e per N; l'ottimizzazione della LUT-KAN, con tre seed per campagna. I valori saranno scritti nella configurazione di NTC-02.

Calcolo errore medio assoluto, errore quadratico medio ed errore massimo in °C. L'unità statistica è il sensore: prima medio campagne e seed dello stesso sensore, poi descrivo i venti sensori con mediana, quartili e media con intervallo bootstrap. La variabilità fra seed di ottimizzazione la riporto a parte.

## Lettura dei risultati

Prima della matrice completa faccio un controllo su pochi sensori: con 50 punti Steinhart-Hart dovrebbe avvicinarsi al limite del rumore e la curva nominale sbagliare quanto previsto dalle tolleranze. Se non succede, cerco l'errore nel codice prima di proseguire.

Considero la LUT-KAN utile per un certo N se, nella zona calibrata, il suo errore medio è più basso di quello del metodo confrontato di almeno 0,1 °C e la differenza sensore per sensore ha un intervallo di confidenza che esclude lo zero. La soglia corrisponde circa alla risoluzione di un buon termometro di casa. Il confronto è fatto con ogni metodo separatamente. Se la LUT-KAN non vince, il risultato è comunque valido; non proverò altre configurazioni dopo aver visto il test, e un metodo che fallisce, come Steinhart-Hart con tre punti ravvicinati, resta registrato come fallimento.

C'è anche un limite da dichiarare subito: il simulatore genera i dati con il modello β, che è un caso particolare di Steinhart-Hart. Se questo metodo risulterà il migliore lo discuterò come conseguenza del modello del sensore.

## Modifiche al codice di partenza

`scripts/ntc_run.py` usa 25 punti di validazione oltre ai 50 di calibrazione e sceglie il grado del polinomio sull'errore di test: qui non ci saranno punti extra e il grado è fissato. Nel commit di partenza `fit_onepoint_offset_baseline` adatta un polinomio a tutti i punti, quindi non è una correzione a un punto; nella versione più recente del repository è già stata riscritta correttamente e partirò da quella. `ntc_calibration_data` normalizza con i valori veri del sensore agli estremi e la sostituisco con la normalizzazione nominale. Infine `core.py` limita gli ingressi ai bordi della tabella, motivo per cui tengo separati test fuori calibrazione e ingressi fuori dominio. Il nuovo codice sarà in file separati e i risultati originali resteranno intatti.

Una correzione è già inclusa in questa PR. In `sensors.py` il metodo `T_from_adc_nominal` calcolava la curva nominale con la resistenza a 25 °C del singolo sensore simulato: finché questa valeva sempre 10 kΩ non cambiava nulla, ma con la tolleranza dell'1% avrebbe dato ai metodi basati sul datasheet il valore vero di ogni sensore. Ora la curva nominale usa soltanto costanti di datasheet uguali per tutti, raccolte nella funzione `ntc_T_from_adc_nominal`. Per i sensori già presenti nel repository i risultati non cambiano, perché avevano tutti 10 kΩ esatti. In `tests/test_sensor_v14.py` ho aggiunto tre test che verificano che due sensori con R25 e B diversi abbiano la stessa curva nominale, che la curva ricostruisca la temperatura di un sensore con i valori nominali e che un sensore con R25 spostata dell'1% legga sbagliato anche a 25 °C. L'intera suite di test del repository passa (162 test).

## Indice della tesi

L'indice segue il template L-8 progettuale/sperimentale, con un corpo entro 2500 parole; dettagli tecnici, codice e tabelle complete vanno negli allegati. Rispetto alla prima bozza i capitoli sono stati ricondotti alle quattro sezioni del template, con più spazio per l'architettura e per la parte di sicurezza.

### 1. Introduzione (circa 500 parole)

1.1 Sensori economici nella casa connessa e il problema della calibrazione

1.2 Elaborazione locale sul nodo e rischi connessi

1.3 Obiettivo e domanda sperimentale

### 2. Materiali e metodi (circa 500 parole)

2.1 Architettura di riferimento: nodo sensore, elaborazione locale e gateway domestico

2.2 Termistore NTC e simulatore

2.3 Metodi di calibrazione: dalla curva nominale alla LUT-KAN

2.4 Protocollo sperimentale: punti di calibrazione, test e metriche

2.5 Sicurezza della calibrazione: punti errati e verifica della tabella memorizzata

### 3. Analisi dei risultati (circa 750 parole)

3.1 Errore al variare del numero di punti nell'intervallo domestico

3.2 Comportamento fuori dall'intervallo di calibrazione

3.3 Effetto dei punti di calibrazione errati e verifica della tabella

3.4 Stima di memoria e calcolo sull'ESP32-C3

### 4. Discussione e conclusioni (circa 750 parole)

4.1 Confronto fra LUT-KAN e metodi classici

4.2 Implicazioni per la smart home

4.3 Limiti della simulazione e delle stime

4.4 Sviluppi futuri

### Allegati

A. Protocollo sperimentale completo

B. Codice, configurazioni e istruzioni per riprodurre i risultati

C. Riproduzione iniziale del repository lut-kan-native

D. Tabelle complete dei risultati per sensore, metodo e numero di punti

## Bibliografia essenziale

Bellare, M., Canetti, R., Krawczyk, H. Keying Hash Functions for Message Authentication. Advances in Cryptology, CRYPTO '96, Lecture Notes in Computer Science, vol. 1109, pp. 1–15, Springer, 1996.

Espressif Systems. ESP32-C3 Series Datasheet. Versione da indicare al momento della consultazione.

Kuznetsov, O. LUT-KAN: Segment-wise LUT Quantization for Fast KAN Inference. Preprint arXiv:2601.03332, 2026.

Kuznetsov, O. lut-kan-native. Repository software, GitHub, https://github.com/KuznetsovKarazin/lut-kan-native, commit 1a33e7c.

Liu, Z., Wang, Y., Vaidya, S., Ruehle, F., Halverson, J., Soljačić, M., Hou, T. Y., Tegmark, M. KAN: Kolmogorov-Arnold Networks. International Conference on Learning Representations (ICLR), 2025. Preprint arXiv:2404.19756.

National Institute of Standards and Technology. The Keyed-Hash Message Authentication Code (HMAC). FIPS PUB 198-1, 2008.

Shi, W., Cao, J., Zhang, Q., Li, Y., Xu, L. Edge Computing: Vision and Challenges. IEEE Internet of Things Journal, vol. 3, n. 5, pp. 637–646, 2016. DOI 10.1109/JIOT.2016.2579198.

Semiware. MF52A103F3950: Specifications for Chip NTC thermistor. Product Datasheet, Rev. A2.0. https://en.semiware.com/uploads/datasheet/MF52A103F3950.pdf, consultato il 4 dicembre 2026.

Somvanshi, S., Javed, S. A., Islam, M. M., Pandit, D., Das, S. A Survey on Kolmogorov-Arnold Network. ACM Computing Surveys, vol. 58, n. 2, 2025. DOI 10.1145/3743128.

Steinhart, J. S., Hart, S. R. Calibration curves for thermistors. Deep-Sea Research and Oceanographic Abstracts, vol. 15, n. 4, pp. 497–503, 1968. DOI 10.1016/0011-7471(68)90057-0.
