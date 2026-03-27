"""
Launcher script (API-first).

We removed the legacy Gradio frontend; the React UI now talks to the FastAPI ledger API.
"""

from __future__ import annotations

import argparse
import sys

import os


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch IPD prototype services.")
    parser.add_argument("--api", action="store_true", help="Start FastAPI server (recommended).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--reload", action="store_true", help="Enable autoreload (dev mode).")
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    if args.api:
        try:
            import uvicorn
        except ImportError as e:
            print("Missing dependency: uvicorn. Install/upgrade dependencies and retry.")
            raise e
        uvicorn.run("api.main:app", host=args.host, port=args.port, reload=args.reload)
        return

    print("Nothing selected. Try: python launch_app.py --api --reload")


if __name__ == "__main__":
    main()
