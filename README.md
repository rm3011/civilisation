# Project Civilization (core build)
Needs Python 3.10+ and Node 18+.

Backend:
    cd backend
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn main:app --port 8000

Frontend (second terminal):
    cd frontend
    npm install
    npm run dev

Open http://localhost:5173 and press Play. Tests: `pip install pytest && pytest -s` in backend.

Networks learn by Q-learning on top of a fixed innate reflex bias. Only load civilization.db files you made yourself.
