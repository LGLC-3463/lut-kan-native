# Confronto fra LUT-KAN e metodi classici con pochi punti di calibrazione

Luca Guerri La Costa, tesi triennale L-8, relatore prof. Oleksandr Kuznetsov.

Il confronto applica il protocollo approvato in `docs/protocollo_ntc.md` (commit `0fb8837`). Impostazioni e seed sono in `configs/ntc02.json`, il codice in `src/lut_native/ntc_fewpoint.py` e negli script `scripts/ntc02_run.py` e `scripts/ntc02_report.py`, i test in `tests/test_ntc_fewpoint.py`. I risultati originali del repository non sono stati modificati.

## Riproduzione

```bash
PYTHONPATH=src python scripts/ntc02_run.py --stage controllo
PYTHONPATH=src python scripts/ntc02_run.py --stage matrice
PYTHONPATH=src python scripts/ntc02_report.py
```

Il controllo è stato eseguito dal commit `7623763` e la matrice dal commit `b750d1a`, con Python 3.14.10, numpy 2.5.5, torch 2.15.0 (CPU), scipy 1.18.1 e matplotlib 3.11.2 su Linux. I seed sono 2026 per i sensori, 12 per le campagne di misura, 0, 1 e 2 per l'ottimizzazione e 7 per il bootstrap; ogni cartella di risultati contiene un file `ambiente.json` con commit, versioni e seed. I dati grezzi sono in `results/ntc02/matrice/risultati.csv`, una riga per sensore, N, campagna, metodo e seed, e in `punti_calibrazione.csv`, che riporta tutte le misure di calibrazione; sintesi, confronti appaiati, variabilità e grafico sono in `results/ntc02/matrice/sintesi/`.

Il protocollo non fissava il rumore iniziale della LUT-KAN. Il codice del repository aggiunge per default un rumore pari all'1% dell'escursione della tabella iniziale, che nel run NTC originale era nullo perché la tabella partiva da zero, mentre partendo dalla curva nominale sarebbe stato di circa 0,6 °C per cella. Prima di eseguire le prove l'ho posto a zero per entrambe le varianti, così differiscono solo per la tabella di partenza.

## Controllo a 50 punti

Il controllo usa i sensori S01, S02 e S03 con cinque campagne da 50 punti. La curva nominale deve sbagliare quanto prevede la formula ricavata da B e R25 del sensore, e Steinhart-Hart deve restare vicino al limite di rumore, che vale circa σ·√(3/N) ≈ 0,032 °C con σ ≈ 0,13 °C, il rumore di un punto dovuto al termometro e a 1 LSB.

| Sensore | B (K) | R25 (Ω) | Nominale, MAE in zona (simulato / atteso) | Nominale, MAE fuori (simulato / atteso) | Steinhart-Hart, RMSE in zona | Steinhart-Hart, MAE fuori |
|---|---|---|---|---|---|---|
| S01 | 3873,9 | 10005,2 | 0,077 / 0,077 | 0,315 / 0,315 | 0,034 | 0,275 |
| S02 | 3983,2 | 9986,2 | 0,033 / 0,033 | 0,144 / 0,144 | 0,036 | 0,368 |
| S03 | 3942,2 | 10032,6 | 0,067 / 0,067 | 0,078 / 0,078 | 0,026 | 0,251 |

Valori in °C. Il controllo è superato: la curva nominale coincide con la formula e Steinhart-Hart resta entro il doppio del limite di rumore. Fuori zona Steinhart-Hart sbaglia già più della curva nominale.

## Risultati

L'errore di ogni sensore è mediato prima su campagne e seed, poi descritto sui venti sensori; gli intervalli sono bootstrap al 95% sui sensori. La tabella riporta l'errore medio assoluto in °C nella zona calibrata, fra 15 e 30 °C.

| Metodo | N = 3 | N = 5 | N = 10 | N = 20 | N = 50 |
|---|---|---|---|---|---|
| Curva nominale | 0,105 [0,078; 0,136] | 0,105 [0,078; 0,134] | 0,105 [0,078; 0,134] | 0,105 [0,078; 0,135] | 0,105 [0,078; 0,134] |
| Correzione a un punto | 0,123 [0,109; 0,136] | 0,119 [0,106; 0,132] | 0,122 [0,107; 0,137] | 0,132 [0,122; 0,142] | 0,110 [0,101; 0,119] |
| Polinomio | 0,091 [0,079; 0,104] | 0,091 [0,082; 0,099] | 0,064 [0,060; 0,067] | 0,045 [0,042; 0,049] | 0,030 [0,028; 0,031] |
| Steinhart-Hart | 0,102 [0,093; 0,111] | 0,076 [0,068; 0,083] | 0,055 [0,051; 0,059] | 0,038 [0,035; 0,041] | 0,026 [0,024; 0,028] |
| LUT lineare | 0,095 [0,085; 0,106] | 0,090 [0,083; 0,097] | 0,086 [0,083; 0,090] | 0,096 [0,087; 0,108] | 0,096 [0,091; 0,101] |
| LUT-KAN (nominale) | 0,102 [0,093; 0,111] | 0,092 [0,084; 0,100] | 0,066 [0,063; 0,070] | 0,047 [0,044; 0,050] | 0,037 [0,035; 0,038] |
| LUT-KAN (da zero) | 0,374 [0,365; 0,383] | 0,110 [0,102; 0,117] | 0,076 [0,072; 0,080] | 0,065 [0,062; 0,068] | 0,045 [0,044; 0,047] |

Fuori dalla zona, fra 0 e 15 °C e fra 30 e 50 °C, riporto la mediana sui sensori dell'errore medio assoluto, perché alcune distribuzioni hanno code molto lunghe.

| Metodo | N = 3 | N = 5 | N = 10 | N = 20 | N = 50 |
|---|---|---|---|---|---|
| Curva nominale | 0,22 | 0,22 | 0,22 | 0,22 | 0,22 |
| Correzione a un punto | 0,22 | 0,23 | 0,21 | 0,24 | 0,22 |
| Polinomio | 0,94 | 2,27 | 1,91 | 1,75 | 1,00 |
| Steinhart-Hart | 0,63 | 0,65 | 0,46 | 0,37 | 0,28 |
| LUT lineare | 0,90 | 0,82 | 1,16 | 3,11 | 18,9 |
| LUT-KAN (nominale) | 0,23 | 0,30 | 0,30 | 0,26 | 0,45 |
| LUT-KAN (da zero) | 8,89 | 8,11 | 8,15 | 8,35 | 5,24 |

![MAE, RMSE ed errore massimo al variare di N](../results/ntc02/matrice/sintesi/metriche.png)

Rispetto ai metodi classici la LUT-KAN nominale non risulta utile per nessun N secondo il criterio del protocollo: nella zona calibrata il suo vantaggio resta sempre sotto 0,1 °C. Contro la curva nominale guadagna da 0,04 a 0,07 °C da dieci punti in su, contro la correzione a un punto fino a 0,09 °C, sempre sotto soglia; con il polinomio la differenza non supera 0,011 °C. Steinhart-Hart da cinque punti in su è migliore della LUT-KAN su 19 o 20 sensori, ma solo di 0,009 a 0,016 °C. Va considerato che la curva nominale stessa sbaglia in zona in media 0,105 °C, per cui la soglia era difficile da superare per qualsiasi metodo.

Il confronto fra le due inizializzazioni della LUT-KAN è distinto da quello con i metodi classici: a N = 3 la LUT-KAN inizializzata sulla curva nominale sbaglia in zona 0,272 °C in meno della stessa LUT-KAN inizializzata da zero, su tutti i venti sensori.

La correzione a un punto è leggermente peggiore della curva nominale: il rumore della singola lettura usata, circa 0,13 °C, è grande quanto l'errore dovuto alla tolleranza su R25 che dovrebbe correggere. La LUT lineare passa per i punti e ne conserva il rumore, quindi non migliora oltre i cinque punti.

Fuori zona la curva nominale e la correzione a un punto restano le più affidabili. La LUT-KAN nominale fino a 20 punti rimane vicina a loro, perché le celle senza dati conservano la forma iniziale, mentre polinomio, LUT lineare e Steinhart-Hart estrapolano peggio. Con 50 punti l'errore della LUT-KAN fuori zona sale a 0,45 °C: il batch di 32 punti raddoppia i passi di ottimizzazione e la regolarizzazione ha più tempo per appiattire le celle senza dati. Il comportamento fuori zona dipende quindi dalla tabella iniziale e dalla durata dell'allenamento, non da una capacità di estrapolare.

## Variabilità

La deviazione standard fra i venti sensori dell'errore medio in zona vale 0,067 °C per la curva nominale e scende per i metodi che usano i punti da circa 0,02 a 0,03 °C con tre punti a circa 0,004 °C con 50, tranne per la LUT lineare e la correzione a un punto (0,011 e 0,021 °C). Fra le cinque campagne dello stesso sensore la deviazione è di 0,04 a 0,07 °C con tre punti e di circa 0,01 °C con 50, tranne per gli stessi due metodi (0,02 e 0,05 °C). Fra i seed della LUT-KAN è nulla fino a dieci punti, perché con batch completo e senza rumore iniziale l'allenamento è deterministico; a venti punti resta sotto 0,001 °C, effetto dell'ordine delle somme in virgola mobile, e solo a 50 punti, con due mini-batch per epoca, arriva a 0,008 °C. I seed dello stesso sensore non sono trattati come sensori indipendenti.

## Casi falliti e configurazioni al limite

Nessun fit è fallito. Alcune configurazioni sono però al limite dell'identificabilità. Steinhart-Hart con tre punti ha tre coefficienti e tre equazioni, quindi interpola il rumore e fuori zona ha un errore massimo mediano di 1,7 °C. Il polinomio di terzo grado con cinque punti ha un solo grado di libertà residuo. La LUT-KAN ha 32 celle, ma solo 6 ricevono dati con tre punti e al massimo 11 da dieci punti in su; le altre dipendono soltanto da inizializzazione e regolarizzazione. Partendo da zero, con tre punti la LUT-KAN non è addestrabile in 400 passi: sbaglia di 0,37 °C in zona e di oltre 8 °C fuori.

## Discussione e limiti

Nella zona domestica le differenze fra la LUT-KAN nominale e i metodi classici restano sotto 0,1 °C. Il vantaggio sistematico di Steinhart-Hart è coerente con il simulatore, che genera i dati con il modello β, caso particolare della stessa equazione: il modello contiene la funzione vera e resta solo l'errore dovuto al rumore. Su un termistore reale il vantaggio potrebbe essere minore. Lo stesso esperimento mostra però che il terzo coefficiente, stimato fra 15 e 30 °C, porta Steinhart-Hart a estrapolare peggio della curva nominale.

I risultati valgono per il simulatore: modello β esatto, tolleranze uniformi e indipendenti, resistenza del partitore esatta, conversione continua con rumore gaussiano di 1 LSB e senza quantizzazione, letture di prova senza rumore, termometro senza errore sistematico, nessun autoriscaldamento, ritardo termico o deriva, e convertitore a 10 bit diverso da quello a 12 bit dell'ESP32-C3. Inoltre la zona calibrata contiene 25 °C, dove la curva nominale è più precisa.

In conclusione, con questi dati la LUT-KAN partita dalla curva nominale è precisa quanto il polinomio nella zona calibrata e poco meno di Steinhart-Hart, senza un vantaggio rilevante secondo il criterio fissato; fuori zona la sua tenuta deriva dalla curva nominale da cui parte.
