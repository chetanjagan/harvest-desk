# Harvest Desk

Ask questions about grain-trade documents and get answers you can check. Three Ollama models work as agents: one finds passages, one decides what they prove, and one writes the answer. Everything runs on your own computer.

Built for the RootsGoods internship assignment, *Multi-Agentic RAG with Ollama (Local Setup)*.

## How it works

```mermaid
flowchart LR
    Q([Question]) --> R["Retrieval agent<br/>llama3.2:3b"]
    R -->|search queries| L[("Library<br/>meaning + keywords")]
    L -->|passages| T["Reasoning agent<br/>qwen2.5:7b"]
    T -->|sentences and sums| C{"Checks<br/>plain code"}
    C -->|something is missing| R
    C -->|checked evidence| W["Response agent<br/>gemma3:4b"]
    W --> A([Answer with citations])
```

| Agent | Job | What it never does |
|---|---|---|
| Retrieval | Plans 1 to 3 searches, and turns questions in other languages into English | Answer the question |
| Reasoning | Picks the sentences that matter, sets up any arithmetic, and says what is missing | Retype a quote, or do the arithmetic |
| Response | Writes a short answer with citations | See the raw passages |

If the reasoning agent says something is missing, the question goes back to the retrieval agent for one more search. That loop is what lets it answer questions whose parts sit in different documents.

## What keeps the answers honest

Small models misquote and get sums wrong, so ordinary code does those parts (`harvest/checks.py`):

- **Quotes can't be invented.** Code numbers every sentence and the reasoning agent picks numbers, so the evidence is always the document's own words.
- **Code compares limits.** It works out that 11.5% moisture is inside "12.0% or lower", and drops rules that don't apply. The 3B model got this wrong.
- **Code does the arithmetic.** The reasoning agent writes an expression such as `2200 - (15.5 - 14.0) * 30`. Code works it out, and only accepts numbers from the question or a cited sentence.
- **The final answer is checked.** A figure with no source, a false citation or a missing result gets the answer rewritten once. If that fails too, code writes the answer from the checked results.
- **Code remembers the conversation.** A follow-up such as "How long can I store that maize?" gets the details from your earlier message added to it. The 1B model kept losing them.
- **No evidence, no answer.** If nothing passes the checks, the app says so and the response model is never called.

## Run it

You need Python 3.10 or newer and [Ollama](https://ollama.com/download), with Ollama running.

```bash
pip install -r requirements.txt
python setup_models.py          # 16 GB of memory: about 9 GB of downloads
python setup_models.py light    # or this, for 8 GB of memory: about 4 GB
python run.py
```

Open http://localhost:8000 and choose **Load the sample documents**. You can add your own PDF, Markdown or text files, and change the model behind each agent in the sidebar.

## Features

- **Live view** of each agent's work, with the time it took
- **Clickable citations** that open the source with the exact sentence highlighted
- **Follow-up questions** in saved chats, which reopen with all their evidence
- **Answers in English, Hindi, Kannada or Marathi**, with figures and citations still checked
- **Compare with a single model** on any question, using the same documents
- **Download a report** with the answer, quotes and calculations
- **Read any document** in the side panel, and swap any agent's model

Answer quality in Indian languages depends on the response model. A larger one helps.

## Tests and evaluation

```bash
python -m pytest        # no models needed: uses a scripted stand-in for Ollama
python -m eval.run      # uses your real models and writes eval/results.md
```

The evaluation asks 20 questions, four of which the documents can't answer. Six are marked "new" because they weren't used while improving the agents. It compares the three agents with a single model that uses the same documents and search. GitHub runs the tests on Windows and Linux after every push.

### Results on a MacBook with an M3 chip and 8 GB of memory

Light models, 20 questions, checked by hand:

| | Three agents | Single model |
|---|---|---|
| Questions used while improving the agents (14) | 14 | 11 |
| New questions (6) | 3 | 4 |
| Average time | 21.9 s | 3.8 s |

The agents did better on the questions they were improved on, but not on new ones, and they were slower. The set is too small to say which is better in general. The automatic score was 16 to 15, because it missed one correct agent answer that said "seven days" instead of "7 days". One wrong agent answer, about maize at 19% moisture, came from a misleading note in the code. The note has since been reworded, and a check for missing totals was added, but the evaluation has not been run again.

## Design choices

- **Three model families.** Each job suits a different model: a small quick one for planning, the strongest one for reasoning, and a fluent one for writing.
- **Hybrid search.** Vectors match meaning, and BM25 matches exact terms such as "Grade B". Reciprocal rank fusion merges the two rankings.
- **Structured hand-offs.** Agents pass JSON that Ollama constrains to a schema, so each step can be checked and shown.
- **No agent framework.** The loop is one function in `harvest/agents.py`, so every step is easy to follow.
- **No vector database.** A NumPy array is enough for a few thousand passages.

## Limits

- The checks prove that quotes and figures are real. They can't prove that the reasoning agent chose the right rule, so important answers still need a look at the source.
- Scanned PDFs need text recognition first.
- The app serves one person on one computer and has no login.

## Files

```
harvest/agents.py    the three agents and the loop
harvest/checks.py    sentence numbering, arithmetic and answer checks
harvest/library.py   splitting, storing and searching documents
harvest/chats.py     saved chats (SQLite)
harvest/ollama.py    a small Ollama client
harvest/server.py    web server that streams each step to the page
harvest/static/      the page
sample_docs/         invented documents for the demo
tests/  eval/        tests, and the comparison with a single model
```

The sample documents describe an invented organisation, and all their figures are made up. The typeface is Anek by Ek Type, under the SIL Open Font License.
