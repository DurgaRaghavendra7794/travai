# Nexgile-TravAI (core version)
Needs Python 3.9+ and Node 18+. Use two terminals.

Terminal 1 (backend)
    cd backend
    python -m venv venv
    venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
    pip install -r requirements.txt
    python app.py

Terminal 2 (frontend)
    cd frontend
    npm install
    npm run dev                  # open http://localhost:5173

The database (backend/travai.db) is created automatically. Delete it to reset.

Flow to try: Book > Front desk > Check in > Check out > Housekeeping > Mark done.

Not included: login/roles, payments, real OTA/GDS connections, flights/cars/tours,
AI forecasting (rate suggestion is a simple occupancy rule), messaging, maps/AR, mobile app.
