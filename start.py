"""
Standalone startup script.
Run:  python start.py
Opens the FastAPI server on port 8000.
Neo4j must be running separately (see docker-compose.yml or Neo4j Desktop).
"""
import subprocess, sys, os

BASE = os.path.dirname(os.path.abspath(__file__))

# ── check .env ────────────────────────────────────────────────────────────────
env_file = os.path.join(BASE, ".env")
if not os.path.exists(env_file):
    import shutil
    shutil.copy(os.path.join(BASE, ".env.example"), env_file)
    print("[setup] .env created from .env.example — edit NEO4J_* if needed.")

print("Starting FastAPI on http://localhost:8000 ...")
subprocess.run(
    [sys.executable, "-m", "uvicorn", "app.main:app",
     "--host", "0.0.0.0", "--port", "8000", "--reload"],
    cwd=BASE,
)
