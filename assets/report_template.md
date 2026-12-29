# Audit del flusso di lavoro: <NOME PROGETTO>

**Data**: <AAAA-MM-GG> · **Sessioni misurate**: <N> · **Formato del referto**: v2 ·
**Numeri completi**: `<file-allegato>.md`

**Controlli sul formato**: <copiati dalla testa del file dei numeri, oppure «nessuno»>

## Numero di partenza

> Da citare alla prossima rimisura, altrimenti il confronto è impossibile. Si confronta solo
> con referti dello stesso formato.

| Voce | Adesso |
|---|---:|
| Contesto iniettato per sessione (peso stimato) | **<N> token** |
| Contesto iniettato sul periodo (peso stimato) | **<N> token** |
| Skill nell'elenco / mai usate | **<N> / <N>** |
| Letture ripetute identiche | **<N>** |
| Percorso caldo, totale moltiplicato | **<N> token** |
| Lettura cache per richiesta (sezione 8, contata dall'API) | **<N> token** |

## Azioni, in ordine di token risparmiabili

> Ogni azione porta il suo numero. Il risparmio è una **previsione**: solo la rimisura la conferma.

### 1. <azione>: stima ~<N> token/sessione

- **Misurato**: <il numero dal referto, con la sezione da cui viene>
- **Perché**: <cosa non va, in una frase; il codice del principio solo se `workflow-principles` è installata, es. P8 costo fisso d'avvio>
- **Come**: <passi concreti>
- **Rischio**: <cosa si perde, o "nessuno">

### 2. <azione>: stima ~<N> token/sessione

<idem>

### 3. <azione>: stima ~<N> token/sessione

<idem>

## Visto e lasciato stare

> Serve tanto quanto l'elenco sopra: dice che è stato guardato e scartato, non dimenticato.

| Voce | Numero | Perché non intervengo |
|---|---:|---|
| <voce> | <N> | <volume troppo basso / non azionabile / il rimedio costa più del male> |

## Memoria di progetto

- File: **<N>** · `MEMORY.md`: **<N> char**, <N> righe (oppure: non misurata, <motivo dato dallo script>)
- <un rigo per ogni file problematico, con cosa ci va fatto>
- Sano: <elenco dei file che vanno bene>

## Percorso caldo

| File | Char | Oltre soglia? | Intervento |
|---|---:|---|---|
| `<file>` | <N> | <sì/no> | <cosa> |

**Prosa contro hook**: <quali regole del CLAUDE.md dovrebbero essere hook perché devono valere
davvero, e quali possono restare prosa perché servono solo a far capire>

## Sottoagenti

<file, chiamate, contesto iniettato dalla sezione 7; "nessuno" se la sezione manca>

## Sovrapposizioni contate una volta sola

> Dichiara quali risparmi si sommano e quali no, altrimenti il totale è gonfiato.

<es. "le azioni 1 e 2 agiscono sullo stesso plugin: il risparmio combinato è ~N token, non la somma">

## Cosa rimisurare

```bash
python "<cartella della skill workflow-audit>/scripts/workflow_audit.py" <slug> --project <cartella> --out AUDIT-<data>.md
```

Il file finisce in `<config>/workflow-audit/`, accanto ai referti precedenti. Confronta la riga
**TOTALE** della sezione 1 e, nella sezione 8, i numeri **per richiesta**. Cadenza: ogni ~20 sessioni.

---

**Limiti di questo referto**: i «pesi» sono stime a ~4 char per token; solo la sezione 8 è letta
dall'API. Copre i transcript rimasti (di norma gli ultimi 30 giorni), in un formato interno a
Claude Code che può cambiare. Le soglie della rubrica sono tarature su un campione, non verità.
Il risparmio previsto non è un risparmio misurato. <altri limiti specifici del caso>
