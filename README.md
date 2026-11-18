# OpsPilot Full Prototype

## SECURITY
The Gemini key pasted into chat is exposed. Revoke/delete it in Google AI Studio immediately, create a NEW key, and use only the new key in your local `.env`. Never share it in chat or commit it to Git.

## Run on Windows
1. Extract ZIP and open the `OpsPilot-Full-Prototype` folder in VS Code.
2. Terminal:
   `python -m venv .venv`
3. Activate PowerShell environment:
   `.\.venv\Scripts\Activate.ps1`
   If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process Bypass` and retry.
4. Install dependencies:
   `pip install -r requirements.txt`
5. Copy `.env.example` to `.env`, then put your NEW key after `GEMINI_API_KEY=`.
   It can also run without a key in rules mode.
6. Start:
   `uvicorn main:app --reload`
7. Open `http://127.0.0.1:8000`; API docs at `http://127.0.0.1:8000/docs`.

## What works
Responsive dashboard; FastAPI backend; SQLite order/workflow persistence; optional Gemini planning; order lookup; sample refund policy; backend risk gate; pending approval/reject; execution trace; recent workflow history; report data endpoint via API; simulated retry scenario.

Sample orders: #1008 ₹2,000 (safe), #1042 ₹7,500 (approval), #1055 ₹4,200 (retry demo), #1099 ₹1,200 (outside window, blocked).

## Honest prototype limitations
This is a local hackathon prototype, not production-ready. Orders are sample data; notifications are simulated and no real refunds are executed. Approval endpoints are not authenticated, so do not expose publicly. Add authentication/roles, authorization, rate limiting, secure deployment config, and audit identity before public deployment. The ₹5,000 threshold is a demo rule, not a universal refund policy. Gemini suggests a plan; backend policy code controls approval/blocking.
