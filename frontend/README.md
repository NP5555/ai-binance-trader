# Dashboard Frontend (Vercel)

This is a static frontend. It calls the bot backend API (`/api/status`).

## Deploy on Vercel
1. Push this repo to GitHub (or import folder).
2. In Vercel, create a new project and set **Root Directory** to `frontend`.
3. Deploy (no build command needed).
4. Open the deployed URL and set **API URL** to your Oracle VPS backend, e.g. `http://YOUR_VPS_IP:8000`.

## Backend requirement
The backend (`dashboard.py`) must be running on Oracle VPS and reachable from the browser.
For production, prefer HTTPS (Nginx + Let's Encrypt) and restrict CORS.
