"""Download the models through Ollama and remember the choice.

    python setup_models.py            16 GB of memory or more (about 9 GB of downloads)
    python setup_models.py light      8 GB of memory (about 4 GB of downloads)
"""
import json
import sys

import httpx

from harvest.config import OLLAMA_URL, PROFILES, save_models

profile = sys.argv[1] if len(sys.argv) > 1 else "standard"
if profile not in PROFILES:
    sys.exit(f"Choose one of: {', '.join(PROFILES)}")

try:
    for agent, model in PROFILES[profile].items():
        print(f"{agent}: {model}")
        with httpx.stream("POST", f"{OLLAMA_URL}/api/pull", json={"model": model}, timeout=None) as reply:
            for line in filter(None, reply.iter_lines()):
                step = json.loads(line)
                if "error" in step:
                    sys.exit(f"\nCould not download {model}: {step['error']}")
                total, done = step.get("total"), step.get("completed", 0)
                progress = f"{done / total:.0%}" if total else ""
                print(f"\r  {step.get('status', '')[:40]:<40} {progress:>5}", end="", flush=True)
        print()
except httpx.ConnectError:
    sys.exit("Ollama is not running. Start the Ollama app, or run: ollama serve")

save_models(PROFILES[profile])
print("\nReady. Start the app with: python run.py")
