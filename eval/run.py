"""Compare the three agents with one model doing everything:  python -m eval.run

Both sides use the same documents and the same search. The single model is the one the
reasoning agent uses, so the difference comes from the way the work is organised.
Scoring looks for the expected words or figures. Questions with no answer in the
documents count as correct only when the system says so. Read the answers too: word
matching is a rough measure, and this is a small set. The first 14 questions were used while
improving the agents, so the score on the "new" questions is the fairer one.
"""
import asyncio
import json
import re
import time
from pathlib import Path

from harvest import agents, config
from harvest.library import Library
from harvest.ollama import Ollama

HERE = Path(__file__).parent
DECLINED = re.compile(r"none of the|(?:is|are)(?:n.t| not) (?:specified|stated|given|listed|covered)|couldn.t find|could not find|not (?:\w+ )?(?:mention|contain|cover|provide|specif|include|found|available)|no information|(?:do|does)(?:n.t| not) (?:\w+ )?(?:mention|contain|cover|provide|specify|include|have|give|say)", re.I)


trace: list[dict] = []  # every step of every answer, for finding out what went wrong


def correct(text: str, expect: list[str] | None) -> bool:
    if expect is None:
        return bool(DECLINED.search(text))
    plain = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    return all(any(option in plain for option in e.split("|")) for e in expect)


async def three_agents(question: str, library: Library, ollama: Ollama, models: dict) -> str:
    text, steps = "", []
    async for e in agents.answer(question, [], library, ollama, models):
        if e["type"] == "token":
            text += e["text"]
        else:
            text = "" if e["type"] == "rewrite" else text
            steps.append(e)
    trace.append({"question": question, "answer": text, "steps": steps})
    return text


async def single_model(question: str, library: Library, ollama: Ollama, models: dict) -> str:
    events = agents.single_model(question, library, ollama, models["reasoning"])
    return "".join([e["text"] async for e in events if e["type"] == "token"])


async def main() -> None:
    ollama, models = Ollama(), config.load_models()
    library = Library(config.DATA_DIR / "eval", ollama)
    for name in [d["name"] for d in library.documents()]:
        library.remove(name)
    for path in sorted(config.SAMPLE_DIR.glob("*.md")):
        await library.add(path.name, path.read_bytes(), models["embedding"])

    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    systems = {"Three agents": three_agents, "Single model": single_model}
    score, seconds = dict.fromkeys(systems, 0), dict.fromkeys(systems, 0.0)
    fresh = dict.fromkeys(systems, 0)
    rows, details = [], []
    for item in questions:
        marks = []
        details.append(f"\n### {item['question']}\n")
        for name, system in systems.items():
            started = time.perf_counter()
            try:
                text = await system(item["question"], library, ollama, models)
                ok = correct(text, item["expect"])
            except RuntimeError as e:
                text, ok = f"Failed: {e}", False
            seconds[name] += time.perf_counter() - started
            score[name] += ok
            fresh[name] += ok and item.get("new", False)
            marks.append("yes" if ok else "no")
            details.append(f"**{name}** ({marks[-1]}): {' '.join(text.split())}\n")
        rows.append(f"| {item['question']} | {marks[0]} | {marks[1]} |")
        print(rows[-1], flush=True)

    n = len(questions)
    report = ["# Results", "", f"Models: {', '.join(f'{k} {v}' for k, v in models.items())}", "",
              "| | Three agents | Single model |", "|---|---|---|",
              "| Correct | " + " | ".join(f"{score[s]} of {n}" for s in systems) + " |",
              "| Correct on new questions | " + " | ".join(f"{fresh[s]} of {sum('new' in q for q in questions)}" for s in systems) + " |",
              "| Average time | " + " | ".join(f"{seconds[s] / n:.1f} s" for s in systems) + " |", "",
              "| Question | Three agents | Single model |", "|---|---|---|", *rows, "", "## Answers", *details]
    (HERE / "results.md").write_text("\n".join(report), encoding="utf-8")
    (HERE / "trace.json").write_text(json.dumps(trace, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n".join(report[4:9]), "\nSaved to eval/results.md and eval/trace.json")


if __name__ == "__main__":
    asyncio.run(main())
