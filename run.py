"""Start Harvest Desk:  python run.py"""
import logging
import os

import uvicorn

from harvest.server import create_app

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    port = int(os.getenv("PORT", "8000"))
    print(f"\n  Harvest Desk is at http://localhost:{port}\n")
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
