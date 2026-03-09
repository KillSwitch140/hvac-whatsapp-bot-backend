# HVAC WhatsApp Automation Backend

Deterministic, safety-first WhatsApp HVAC automation backend built with FastAPI.

## What this project is

This service processes inbound WhatsApp messages and runs a deterministic orchestration flow for:
- new bookings
- reschedules
- cancellations
- pricing
- escalation and emergency safety handling

It is a webhook backend, not a generic chat UI app.

## Core architecture

- `LLM extracts, Python decides`
- scripted responses are generated in Python
- booking writes only happen in `CLOSING`
- emergency and escalation override normal flow states
- deterministic parsing runs before LLM extraction
- Supabase/Postgres is the persistence source of truth
- Twilio provides WhatsApp transport

## Local development

1. Create and activate virtual environment.

```bash
python -m venv .venv
source .venv/bin/activate
```

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

2. Install dependencies.

```bash
pip install -r requirements.txt
```

3. Copy environment file and configure values.

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

4. Run API locally.

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

5. Test flow logic quickly with `/simulate` (requires Supabase config).

## Local Twilio via ngrok

If you want to test Twilio inbound webhooks while running locally:

1. Run API locally on port `8000`.
2. Start ngrok:

```bash
ngrok http 8000
```

3. Copy the HTTPS forwarding URL (example: `https://abc123.ngrok-free.app`).
4. In Twilio, set inbound webhook to:
   - `https://abc123.ngrok-free.app/whatsapp/inbound`
5. Set one of these local options:
   - Preferred: `TWILIO_SIGNATURE_VALIDATION_URL=https://abc123.ngrok-free.app/whatsapp/inbound`
   - Debug-only fallback: `TWILIO_SKIP_SIGNATURE_VERIFICATION=true`

Never keep signature verification disabled in production.

## Deployment

### Render

- Use [`deployment/render.yaml`](deployment/render.yaml) as the baseline config.
- Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

- Health check path: `/health`

### Supabase schema setup

1. Apply [`deployment/supabase_schema.sql`](deployment/supabase_schema.sql).
2. Optionally apply [`deployment/seed.sql`](deployment/seed.sql) in non-production.

### Twilio webhook setup

- Follow [`deployment/twilio_setup.md`](deployment/twilio_setup.md).
- Inbound webhook target:
  - `https://<your-render-service>.onrender.com/whatsapp/inbound`
- Twilio signature verification is enforced when Twilio credentials are configured.

### Launch readiness

- Use [`deployment/go_live_checklist.md`](deployment/go_live_checklist.md) before switching traffic to production.

## Environment variables

Key variables:

- App: `APP_ENV`, `APP_HOST`, `APP_PORT`, `LOG_LEVEL`
- OpenAI: `OPENAI_API_KEY`, `OPENAI_MODEL`
- Twilio: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_NUMBER`
  - optional clickable quick replies: `TWILIO_CONTENT_SID_MENU_PRIMARY`, `TWILIO_CONTENT_SID_MENU_OTHER`, `TWILIO_CONTENT_SID_YES_NO`
  - local helpers: `TWILIO_SKIP_SIGNATURE_VERIFICATION`, `TWILIO_SIGNATURE_VALIDATION_URL`
- Supabase: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_SCHEMA`

Reference file: [`.env.example`](.env.example)

## Testing

Run automated tests:

```bash
pytest -q
```

For fast logic validation during development, use `/simulate` without external WhatsApp traffic.

## Local vs production notes

- Local: use `/simulate` and optional seed data for fast iteration.
- Production: use public Render URL, real Twilio webhook, strict signature verification, and production Supabase project.

## Safety note

Emergency detection is always treated as priority and overrides normal booking flows.
