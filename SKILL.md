---
name: workflow-audit
description: >-
  Audit del MODO DI LAVORARE su un progetto, non del suo codice: misura dai transcript di Claude Code dove vanno token e round-trip (contesto iniettato a ogni sessione, elenco skill, corpo delle skill × caricamenti, chiamate a vuoto, file riletti, memoria, percorso caldo) e scrive un referto .md con azioni ordinate per token risparmiabili. Usala per «fai una retro», «consumo troppi token», «l'avvio sessione costa troppo», «ho troppe skill», «quali file rileggo di continuo», «questa skill vale quello che costa», e come misura prima/dopo di un intervento di ottimizzazione. NON è per il codice del progetto (→ cleanup-discipline) né per mapparne l'architettura (→ project-mapper).
---

# Workflow audit

Un audit del metodo. Produce un file `.md` con le azioni, ognuna col suo numero accanto.

> **La regola che rende utile questa skill**: nessuna azione si propone senza il numero che la
> giustifica. Senza numeri escono raccomandazioni generiche, e quelle non cambiano nulla.

## Cosa aggiunge agli strumenti già integrati

Quando bastano i comandi di Claude Code, si usano quelli: `/context` dice cosa riempie la
finestra **adesso**; `/skill-doctor` quanto pesa ogni skill e quali restano in elenco senza
partire mai; `/insights` racconta come lavori, non i token.

Questa skill copre ciò che resta: **un progetto intero su tutte le sessioni rimaste**,
incrociando transcript, memoria e percorso caldo; conta anche tool differiti, istruzioni MCP,
chiamate a vuoto e file riletti; e lascia **un file**, così il confronto prima/dopo si può fare.

## Procedura

### Step 1 - Misura

```bash
# senza argomenti: elenca gli slug e le loro sessioni
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py"

# retro veloce: i numeri su stdout, niente file
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py" <slug>

# audit completo: il referto dei numeri su file
python "${CLAUDE_SKILL_DIR}/scripts/workflow_audit.py" <slug> --project <cartella-progetto> --out AUDIT.md
```

`${CLAUDE_SKILL_DIR}` è la cartella di questa skill: lo script non sta nel progetto, quindi
un percorso relativo non lo troverebbe. Dove `python` non esiste si chiama `python3`.

- **Slug**: il percorso del progetto con ogni carattere non alfanumerico cambiato in `-`
  (`C:\demo\shop` → `C--demo-shop`), sotto `~/.claude/projects/` o `$CLAUDE_CONFIG_DIR/projects/`.
  Non indovinarlo: elencali.
- **`--project`** aggiunge il percorso caldo (`CLAUDE.md`, `.claude/rules/`, `pmap/`) e aiuta
  a trovare la memoria. Senza, quella sezione salta e il resto funziona.
- **`--out`** con un nome relativo scrive in `<config>/workflow-audit/`: dentro il progetto
  il referto finirebbe nel percorso che misura. `--in-project` se lo vuoi proprio lì.
- **Uscita 1** = nessun record. **Uscita 3** = formato dei transcript non riconosciuto, nessun
  numero: riporta il messaggio e rimanda a `/context` e `/skill-doctor`, non stimare a occhio.

Serve **almeno una decina di sessioni** perché i numeri dicano qualcosa. Sotto, il rumore
supera il segnale: dillo, invece di produrre un referto che sembra solido.

**Retro veloce o audit completo?** «Fai una retro», «dove se ne va il contesto», «ha
funzionato l'intervento?» → basta lo Step 1 su stdout: riporta i conteggi (non impressioni)
e fermati lì. Il referto con le azioni (Step 2-4) serve quando l'utente chiede cosa cambiare.
Un numero si legge sempre come **dimensione × frequenza**: un corpo skill da 13 000 char
caricato una volta è irrilevante, caricato 119 volte pesa ~400 000 token.

### Step 2 - Leggi le altre due fonti

Queste due le leggi tu, perché richiedono giudizio:

- **La memoria**: la cartella la indica la sezione 6 del referto (o spiega perché non l'ha
  trovata). Apri i file, non solo le dimensioni: cerca stato di progetto travestito da fatto,
  riferimenti tecnici voluminosi, fatti che il repo già registra.
- **Il percorso caldo** (`CLAUDE.md`, regole, hook in `settings*.json`, `pmap/INDEX.md`): guarda
  **cosa c'è scritto**, non quanto pesa. Questa regola scatta da sola, o è prosa che qualcuno
  deve ricordarsi di applicare?

### Step 3 - Diagnostica

Leggi `references/rubric.md`: ogni voce del referto ha soglia e intervento. Ordina per
**token risparmiabili**, non per gravità percepita. Due trappole rendono sbagliato un referto:
i **risparmi che si sovrappongono** (un plugin disattivato abbassa più voci insieme: si conta
una volta) e le **percentuali senza volume** (75 % a vuoto su 4 chiamate non è un problema).

### Step 4 - Scrivi il referto

Parti da `assets/report_template.md`. Il file dei numeri dello Step 1 è l'allegato: si cita,
non si riscrive a mano, e il referto si salva accanto a lui, non nel progetto. In testa va il **numero di partenza**, altrimenti il
confronto dopo è impossibile.

### Step 5 - Rimisura

Il valore è il **delta**: dopo gli interventi, stesso comando e confronto della riga TOTALE.
Cadenza: ogni ~20 sessioni.

## Confini

- **Non è un audit del codice**: niente qualità, bug, architettura (→ `cleanup-discipline`,
  `project-mapper`, se installate).
- **Non tocca il progetto e non applica gli interventi.** Disattivare plugin, scollegare server MCP, spezzare skill
  sono decisioni dell'utente, e alcune cambiano l'ambiente di tutti i progetti.

## Con le altre skill del sistema

Funziona da sola. La rubrica cita i principi P1-P12 di `workflow-principles`: se è installata
accanto, il testo è in `../workflow-principles/references/principles.md`; se manca, ogni voce
della rubrica dice comunque l'intervento per esteso.

## Limiti

- Il formato dei transcript è **interno** a Claude Code e può cambiare a ogni versione (script
  provato sulla 2.1.358). Se in testa al referto ci sono «controlli sul formato», riportali
  prima dei numeri: dicono quali sezioni non sono affidabili.
- I transcript oltre i 30 giorni vengono cancellati (`cleanupPeriodDays`): il referto copre
  ciò che resta.
- «Peso» = caratteri ÷ 4, una stima di ciò che entra in contesto. I token contati dall'API
  stanno nella sezione 8.
- I sottoagenti sono contati a parte (sezione 7), mai sommati alle sessioni.
- Referto **formato v2**: turni utente, chiamate a vuoto ed errori di lettura non si
  confrontano con referti fatti prima.
- Soglie = tarature su un campione; risparmio = **previsione**: lo conferma solo la rimisura.

## File della skill

- `scripts/workflow_audit.py`: misura e scrive il referto dei numeri
- `references/rubric.md`: da aprire allo Step 3, numero → soglia → intervento
- `assets/report_template.md`: da aprire allo Step 4, struttura del referto finale
