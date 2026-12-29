<p align="center"><img src=".github/banner.svg" alt="workflow-audit: Misura dove finiscono i token nelle sessioni" width="100%"></p>

# workflow-audit

**Scopri dove finiscono i token nelle tue sessioni di Claude Code.** Uno script legge le sessioni salvate sul tuo computer e misura; Claude trasforma i numeri in azioni ordinate per risparmio.

> **In English:** audits how you work with Claude Code, not your code. A local script measures injected context, skill costs, wasted calls and re-read files from your transcripts, then Claude turns the numbers into ranked actions. The skill is written in Italian.

## La regola

Nessun consiglio senza il numero che lo giustifica. Senza numeri escono raccomandazioni generiche, e quelle non cambiano nulla.

## Cosa misura

| Voce | La domanda a cui risponde |
|---|---|
| Contesto iniettato | Quanto pesa ogni sessione prima ancora di iniziare? |
| Skill | Quali carichi spesso, e quali non usi mai? |
| Chiamate a vuoto | Quante ricerche non hanno trovato niente? |
| File riletti | Quali file apre di continuo? |
| Percorso caldo | Quanto costano `CLAUDE.md` e gli altri file letti ogni volta? |
| Memoria | Cosa si porta dietro, e quanto pesa? |
| Sottoagenti e token API | Quanto ha contato davvero l'API? |

Un estratto del referto, su 12 sessioni **di prova con dati finti**:

| Skill | Corpo (char) | Caricata | Via tool `Skill` | A mano | Peso (~token) |
|---|---:|---:|---:|---:|---:|
| `big-setup` | 12,000 | 12 | 12 | 0 | 36,000 |
| `house-style` | 300 | 3 | 0 | 3 | 225 |

> **Mai usate su questo progetto: 38 su 40.** Pesano solo nell'elenco.

Un numero si legge sempre come **dimensione × frequenza**: una skill grande caricata una volta non è un problema, caricata a ogni sessione sì.

## Come funziona

```mermaid
flowchart LR
    A[Misura] --> B[Legge memoria e regole]
    B --> C[Confronta con le soglie]
    C --> D[Referto con le azioni]
    D --> E[Tu decidi cosa cambiare]
    E --> F[Rimisura]
    F --> A
```

La skill **non applica nulla da sola**: disattivare un plugin o una skill resta una tua scelta.

## Installazione

I comandi sono gli stessi su Windows (PowerShell), macOS e Linux:

```bash
git clone https://github.com/MarcoLavoro/workflow-audit "$HOME/.claude/skills/workflow-audit"
```

Poi apri una sessione nuova di Claude Code. Per averla in un solo progetto, usa `.claude/skills/` dentro il progetto al posto di `$HOME/.claude/skills/`.

Per aggiornarla: `git -C "$HOME/.claude/skills/workflow-audit" pull`. Il nome della cartella deve restare `workflow-audit`.

## Come si usa

Scrivi `/workflow-audit`, oppure:

- «fai una retro»
- «consumo troppi token»
- «ho troppe skill»
- «quali file rileggo di continuo?»

Per una risposta veloce bastano i numeri. Se chiedi cosa cambiare, Claude scrive il referto completo.

Lo script funziona anche da solo:

```bash
# elenca i progetti
python "$HOME/.claude/skills/workflow-audit/scripts/workflow_audit.py"

# misura un progetto
python "$HOME/.claude/skills/workflow-audit/scripts/workflow_audit.py" <progetto>
```

## Cosa c'è dentro

| File | A cosa serve |
|---|---|
| [`SKILL.md`](SKILL.md) | La procedura |
| [`scripts/workflow_audit.py`](scripts/workflow_audit.py) | Misura e scrive i numeri |
| [`references/rubric.md`](references/rubric.md) | Dal numero alla soglia, dalla soglia all'intervento |
| [`assets/report_template.md`](assets/report_template.md) | Il modello del referto |

## Requisiti e limiti

- Python 3, solo libreria standard. Lo script lavora sul tuo computer e non invia nulla in rete.
- Serve almeno una decina di sessioni. Claude Code cancella quelle più vecchie di 30 giorni, se non cambi l'impostazione.
- Il formato delle sessioni è interno a Claude Code e può cambiare. Lo script è stato provato sulla versione 2.1.358: se non riconosce il formato si ferma, invece di dare numeri sbagliati.
- I pesi sono stime (caratteri ÷ 4) e le soglie vengono da un solo progetto dell'autore.
- Provata su Windows, non ancora su macOS e Linux.

## Le altre skill

| Skill | Cosa fa |
|---|---|
| [`cleanup-discipline`](https://github.com/MarcoLavoro/cleanup-discipline) | Pulizia di fine lavoro e controllo dei segreti nei commit |
| [`precision`](https://github.com/MarcoLavoro/precision) | Una fonte per ogni dato, niente «funziona» senza averlo eseguito |
| [`project-mapper`](https://github.com/MarcoLavoro/project-mapper) | Usa e aggiorna la mappa di un progetto |
| [`project-mapper-setup`](https://github.com/MarcoLavoro/project-mapper-setup) | Crea la mappa di un progetto |
| [`unity-project-mapper`](https://github.com/MarcoLavoro/unity-project-mapper) | Usa e aggiorna la mappa di un progetto Unity |
| [`unity-project-mapper-setup`](https://github.com/MarcoLavoro/unity-project-mapper-setup) | Crea la mappa di un progetto Unity |
| [`doc-distiller`](https://github.com/MarcoLavoro/doc-distiller) | Da PDF, Word, Excel e immagini a specifiche con le fonti |
| [`workflow-principles`](https://github.com/MarcoLavoro/workflow-principles) | Dodici regole per impostare il lavoro |

## Licenza

Copyright (c) 2026 MarcoLavoro. [PolyForm Strict 1.0.0](LICENSE.md): puoi usare la skill per scopi non commerciali. Non puoi ridistribuirla, modificarla né crearne opere derivate.
