# Rubrica: dal numero all'azione

Ogni voce del referto ha una soglia e un intervento. Le soglie sono **tarature, non verità**:
servono a ordinare le azioni, non a promuoverle da sole. Nessuna azione si propone senza
il numero che la giustifica.

**Il criterio che governa tutto: dimensione × frequenza.** Un corpo skill da 13 000 char non è
un problema; 13 000 × 119 caricamenti sì. Ordina sempre per prodotto, mai per singolo costo.

**Da dove vengono le soglie.** Da un solo progetto dell'autore: 94 sessioni misurate entro
dicembre 2026, dove il contesto iniettato da solo pesava ~1,26 milioni di token stimati, più
di metà per l'elenco skill. È un caso, non una media: nel referto vanno dichiarate come tarature.

**I codici P1-P12** rimandano ai principi della skill `workflow-principles`
(`../workflow-principles/references/principles.md`, se è installata accanto). Se non c'è, non
serve: ogni riga qui sotto dice l'intervento per esteso, il codice è solo un rimando.

Le sezioni hanno lo stesso numero di quelle del referto prodotto dallo script.

---

## 1. Contesto iniettato automaticamente

Questa è la voce che di solito domina, e l'unica che non si vede lavorando: nessuno la chiede,
arriva a ogni sessione. Si legge sulla colonna **Per sessione**, perché quello è il moltiplicatore.

| Voce | Soglia | Intervento |
|---|---|---|
| `skill_listing` | > 2 000 tok/sessione | Troppe skill visibili. Si disattivano **per plugin**, non per skill: la tabella "mai usate" è già raggruppata così. È quasi sempre l'intervento con il rapporto resa/sforzo più alto. Vedi la nota sul tetto qui sotto. |
| `deferred_tools_delta` | > 1 500 tok/sessione | Troppi server MCP collegati. Ogni server porta il suo elenco di tool. Scollega quelli che non usi su questo progetto. |
| `agent_listing_delta` | > 1 000 tok/sessione | Troppi subagent definiti dai plugin. Cade da sé disattivando i plugin del punto sopra. |
| `mcp_instructions_delta` | > 800 tok/sessione | Le istruzioni dei server MCP. Stesso rimedio: scollegare. |
| `hook_additional_context` | > 800 tok/sessione | Le regole iniettate dai tuoi hook. Se sono lunghe, stanno facendo il lavoro della prosa: taglia al minimo utile e rendi deterministico ciò che deve valere (P1: un controllo automatico al posto della regola da ricordare). |
| `task_reminder` | nessuna | Rumore di sistema, pesa poco. Non è azionabile: non proporre nulla. |
| `edited_text_file` | > 1 500 tok/sessione | Stai facendo modifiche a mano nell'editor che rientrano in contesto. Non è un difetto, è un dato di contesto. |

**Il tetto dell'elenco skill.** Claude Code limita da sé l'elenco a una frazione della finestra
(`skillListingBudgetFraction`, 1 % se non la cambi: ~2 000 token su una finestra da 200k, e ogni
descrizione è tagliata a 1 536 caratteri). Quindi oltre quel punto **non paghi di più: perdi
descrizioni**, a partire dalle skill meno invocate, che smettono di attivarsi da sole. Un
`skill_listing` fermo vicino al tetto con molte skill in elenco si legge così: il problema non
è il costo, sono i trigger persi. `/skill-doctor` lo mostra skill per skill.

**Trappola**: non sommare questa voce con i risparmi del punto 2 come se fossero indipendenti.
Disattivare un plugin abbassa `skill_listing`, `agent_listing_delta` e `mcp_instructions_delta`
insieme. Conta il risparmio una volta.

## 2. Skill: costo contro uso

Tre colonne dicono come una skill è entrata in contesto. **Caricata** = quante volte il corpo
è arrivato. **Via tool `Skill`** = l'ha fatta partire il modello. **A mano** = la differenza:
l'ha scritta l'utente come comando `/nome`.

| Situazione | Come si legge | Intervento |
|---|---|---|
| Molte skill "mai usate" | pesano solo nell'elenco | Disattiva i plugin interi. La colonna dei nomi serve a controllare che non stai buttando qualcosa che ti serve. |
| Corpo grande × molti caricamenti | il prodotto è il costo vero | Se il corpo serve solo al **primo** giro (setup, discovery, bootstrap) → spezza in una skill `-setup` invocata a mano (P8: ciò che si carica a ogni sessione va ridotto al minimo). Sul progetto dell'autore questo intervento valeva ~400 000 token stimati. |
| «Via tool `Skill`» alto, «A mano» 0 | la fa partire il modello | Non è un difetto: la `description` sta funzionando. Lo diventa solo se parte su task che non le competono → restringi la `description`, e mettici un eval negativo. |
| «A mano» alto, «Via tool `Skill`» 0 | la chiami sempre tu | Se **dovrebbe** partire da sola, la `description` non contiene le parole che usi davvero. Se è una skill da lanciare apposta (setup, rilascio), va bene così. |
| Nell'elenco ma mai caricata | paghi la riga, non la usi | Se non c'entra col progetto: disattiva. Se dovrebbe c'entrare e non parte mai, il problema è la `description`. |

Dopo una compattazione Claude Code riattacca l'ultima versione di ogni skill invocata (fino a
5 000 token l'una, 25 000 in tutto): una skill grossa pesa anche dopo che ha finito il suo lavoro.

## 3. Round-trip persi

| Numero | Soglia | Intervento |
|---|---|---|
| `% a vuoto` su un tool | > 30 % con volume rilevante | Quel tool non è la fonte giusta per quel dato. Fissa la fonte autorevole e degrada il tool comodo a semplice conferma (P3: una sola fonte di verità). Attenzione: un `Grep` che non trova è lavoro legittimo: guarda il volume prima di concludere. Per i tool fuori da `Grep`, `Glob`, `Read`, `Bash` la colonna è `-`: una risposta corta lì è normale. |
| `has not been read yet` | > 0,5 per sessione | Modifiche tentate prima della lettura. Tutte evitabili, tutte round-trip pagati. Va reso deterministico, non scritto in prosa. Nelle versioni recenti il numero tende a zero da solo: dentro la cartella di lavoro la modifica senza lettura è stata osservata passare (osservazione dell'autore, non documentazione). Zero non vuol dire disciplina. |
| Durata media turno | > 90 s | Guarda insieme le riletture e le chiamate a vuoto: di solito è lì che sta il tempo, non nel modello. |

## 4. File più riletti

| Numero | Soglia | Intervento |
|---|---|---|
| Per sessione | > 2 | Candidato al percorso caldo, o da spezzare. File grosso e riletto → una parte **calda** piccola sempre in contesto e una **on-demand** (P6: contesto a strati). |
| Ripetute identiche | > 0 con volume | Stesso file, stesso intervallo, stessa sessione: rilettura difensiva, contesto pagato due volte. Leggi prima di modificare, una volta sola (P9). Letture dello stesso file a intervalli diversi **non** contano: sono pagine diverse. Dopo una compattazione una rilettura è legittima: controlla quante compattazioni ci sono state. |

Conta le sole chiamate `Read`. Contare anche `Grep` ed `Edit` dà un valore più alto e non
confrontabile: dichiara sempre quale criterio stai usando.

## 5. Percorso caldo

Solo le righe con un valore nella colonna «× sessioni» sono in contesto a ogni sessione: la riga
**TOTALE moltiplicato** somma quelle.

| File | Soglia | Intervento |
|---|---|---|
| `CLAUDE.md` (anche `.claude/CLAUDE.md`, `CLAUDE.local.md`, quello dell'utente) | ~4 000 char; la documentazione indica 200 righe per file | È prosa: una richiesta, non una garanzia, e più è lungo meno viene seguito. La parte che deve *valere* va in un hook; il resto è contesto pagato a ogni sessione. |
| `.claude/rules/*.md` senza `paths:` | come `CLAUDE.md` | Si carica sempre. Se riguarda solo certi file, aggiungi `paths:`: entra in contesto solo quando servono. |
| `pmap/INDEX.md` | ~4 000 char | Il più stretto: è letto a ogni sessione. Oltre → housekeeping, pota la riga "DA QUI". |
| `pmap/STATUS.md` | ~26 000 char | Cruscotto volatile, può essere ricco. Oltre → sposta i blocchi chiusi nel CHANGELOG lasciando un puntatore. |
| `pmap/CHANGELOG.md` | ~20 000 char | Non moltiplicato: **non si pota e non si legge intero**, append in testa e `Grep`. Oltre → 2-tier con `CHANGELOG.archive.md`. Se compare tra i file più riletti (sezione 4), qualcuno lo sta leggendo intero. |
| `AGENTS.md` | come `CLAUDE.md` | Claude Code lo legge da solo soltanto quando manca un `CLAUDE.md`: lo script lo moltiplica solo in quel caso. |
| `settings*.json` | nessuna | Non entra in contesto: compare per dire che c'è. Guarda gli hook che contiene, non il peso. |

Le righe `pmap/` esistono solo nei progetti con la mappa (skill `project-mapper` o
`unity-project-mapper`). Gli `@import` dentro un `CLAUDE.md` non sono seguiti: il peso vero può
essere più alto.

## 6. Memoria di progetto

| Situazione | Intervento |
|---|---|
| `MEMORY.md` oltre ~4 000 char | È in contesto a ogni sessione: stessa soglia di `INDEX.md`. Pota le righe, non i fatti. Limite duro di Claude Code: ne carica le prime 200 righe o 25 KB, il resto non arriva. |
| Un file di memoria contiene **stato** di progetto | Lo stato duplica la knowledge base, diverge e invecchia in silenzio (P12). Sposta nella mappa, o nel file di stato che usi, e lascia in memoria solo il fatto con il perché. |
| Un file di memoria contiene riferimenti tecnici voluminosi | Appartengono alla documentazione del progetto, non alla memoria. |
| Un fatto che il repo già registra (struttura, git, CLAUDE.md) | Non va in memoria. Cancella. |
| «Sezione saltata» | Lo script non ha trovato la cartella e dice perché. Non scrivere «memoria vuota»: scrivi «non misurata», con il motivo. |

## 7. Sottoagenti

Contati a parte, mai sommati alle sessioni: hanno una finestra loro.

| Numero | Come si legge | Intervento |
|---|---|---|
| Molti file, poche chiamate ciascuno | deleghe piccole | Ogni sottoagente riparte da zero e ricarica il suo contesto: sotto una manciata di chiamate conviene farle in linea. |
| Contesto iniettato alto | l'elenco skill arriva anche a loro | Stesso rimedio della sezione 1: vale per ogni sottoagente lanciato. |
| `% a vuoto` alto | ricerche al buio | Il compito affidato era vago: nel brief vanno i file da cui partire. |

## 8. Token contati dall'API

L'unica sezione con numeri **letti**, non stimati. Serve a due cose, non a fatturare.

| Numero | Come si legge |
|---|---|
| «Lettura cache» molto più alta di tutto il resto | Normale: è il contesto riletto a ogni richiesta. Cresce con la lunghezza delle sessioni: sessioni più corte, o `/clear` tra un compito e l'altro, la abbassano. |
| «Scrittura cache» alta rispetto alle richieste | Ogni sessione nuova, e ogni ripresa dopo una pausa lunga, riscrive la base: molte sessioni brevi la alzano. |
| Rimisura | Confronta **per richiesta** o per sessione, non il totale: il totale cresce con il lavoro fatto. |

Non sommare questi numeri ai «pesi» delle altre sezioni: misurano cose diverse (quante volte
è stato riletto il contesto, contro cosa c'è dentro). Nessun prezzo: dipende da modello e piano.

---

## Come si scrive il referto

1. **Ordina per token risparmiabili**, non per gravità percepita. La prima azione dell'elenco
   deve essere quella che vale più token, anche se è la più banale.
2. **Ogni azione porta il suo numero.** "Disattiva i plugin che non usi" non è un'azione;
   "disattiva 9 plugin per 98 skill mai usate = ~4 900 token/sessione" lo è.
3. **Distingui misurato da stimato.** Il risparmio di un intervento è una *previsione*: scrivila
   come tale. Il valore della skill è il **delta**, e il delta si vede solo rimisurando dopo.
4. **Segna il numero di partenza** in testa al referto, così il confronto dopo è possibile.
   Segna anche il formato del referto (v2): numeri di formati diversi non si confrontano.
5. **Non toccare codice di prodotto.** Questo è un audit del metodo, non del software.
6. **Riporta i controlli sul formato.** Se il file dei numeri ne ha in testa, vanno nel referto
   prima delle azioni: dicono quali sezioni non sono affidabili. Su una sezione non affidabile
   non si costruisce un'azione. Se lo script esce con codice 3 non c'è referto: lo si dice.

## Cosa non fare

- Non proporre un intervento senza il numero: diventa una preferenza travestita da misura.
- Non sommare risparmi che si sovrappongono (vedi trappola al punto 1).
- Non trasformare una soglia in un verdetto: sono tarature su un campione, dichiarale.
- Non proporre un divieto che si sa già di dover scavalcare: allena l'abitudine a scavalcare
  e indebolisce anche i gate che devono reggere. Se serve, la forma giusta è un contatore
  informativo, non un blocco.
