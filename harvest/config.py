"""Settings. Everything can be overridden with environment variables."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("HARVEST_DATA", ROOT / "data"))
SAMPLE_DIR = ROOT / "sample_docs"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")

# One model per agent, from three different model families.
PROFILES = {
    # About 9 GB of downloads. Suits a machine with 16 GB of memory.
    "standard": {
        "retrieval": "llama3.2:3b",
        "reasoning": "qwen2.5:7b",
        "response": "gemma3:4b",
        "embedding": "nomic-embed-text",
    },
    # About 4 GB of downloads. Suits a machine with 8 GB of memory.
    "light": {
        "retrieval": "llama3.2:1b",
        "reasoning": "qwen2.5:3b",
        "response": "gemma3:1b",
        "embedding": "nomic-embed-text",
    },
}

MAX_ROUNDS = 2          # how many times the reasoning agent may be served
PASSAGES_PER_ROUND = 5  # passages handed over per round
CONTEXT_TOKENS = int(os.getenv("HARVEST_CONTEXT", "4096"))  # prompts stay under this; more uses more memory


def load_models() -> dict[str, str]:
    """Saved choice first, then the profile named in HARVEST_PROFILE."""
    models = dict(PROFILES[os.getenv("HARVEST_PROFILE", "standard")])
    path = DATA_DIR / "models.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        models.update({k: v for k, v in saved.items() if k in models})
    return models


def save_models(models: dict[str, str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "models.json").write_text(json.dumps(models, indent=2), encoding="utf-8")
