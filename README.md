# Project Civilization

An artificial-life sandbox: watch an autonomous population learn, form relationships, raise families, and develop shelters while the environment changes around them.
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

Open http://localhost:5173 and press Play. Seasons, local humidity, rainfall, wind, temperature, water, and seasonal food growth shape the climate over time. Surface water flows downhill and evaporates; land reappears as it dries, and people cannot walk through flooded tiles. Adding water also puts out fire on that tile. Lightning and fire are placed on the tile you click; use Extinguish to stop a fire immediately. Fire spreads according to fuel, humidity, rain, and wind rather than igniting the whole map at once.

The Story panel is a live, scrollable chronicle: new events appear at the bottom, and scrolling to the top loads earlier messages back to the beginning. Use the separate History tab to search and filter the same journal. Player actions are described as actions You take. Nearby humans can perceive danger and flee. Shelters, graves, climate, tile hazards, relationships, and neural-network state are included in saves.

Tests: `cd backend && pip install -r requirements.txt && pip install pytest && pytest -q`.

Each human has an independently trained NumPy Q-network, inherited genes and weights, memories, personality, and relationships. Food can be gathered and stored; greed affects hoarding and can lead to theft, while social ties influence consensual relationships, jealousy, betrayal, family care, and conflict. Shelters are built through repeated work, and deaths leave graves. The story panel shows simulation-generated events and can focus the map on their location. Saved worlds are local in `backend/civilization.db`; only load save files you made yourself.
