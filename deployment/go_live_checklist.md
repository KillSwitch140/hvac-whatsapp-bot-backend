# Go-Live Checklist

## Environment

- [ ] `APP_ENV=production`
- [ ] `LOG_LEVEL` set appropriately (`INFO` or `WARNING`)
- [ ] `OPENAI_API_KEY` set for production
- [ ] `OPENAI_MODEL` verified
- [ ] `TWILIO_ACCOUNT_SID` set
- [ ] `TWILIO_AUTH_TOKEN` set
- [ ] `TWILIO_WHATSAPP_NUMBER` set
- [ ] `SUPABASE_URL` set
- [ ] `SUPABASE_SERVICE_ROLE_KEY` set
- [ ] `SUPABASE_SCHEMA` set (usually `public`)
- [ ] Render service URL confirmed

## Database

- [ ] `deployment/supabase_schema.sql` applied successfully
- [ ] `updated_at` triggers created
- [ ] booking slot conflict unique index tested
- [ ] `processed_messages` composite primary key tested for idempotency
- [ ] optional `deployment/seed.sql` applied only in non-production environments

## Twilio

- [ ] WhatsApp sender (sandbox or production) is active
- [ ] inbound webhook configured to `/whatsapp/inbound`
- [ ] signature verification tested with valid request
- [ ] invalid signature path verified returns `403`

## App behavior

- [ ] `/health` returns `200`
- [ ] `/simulate` returns expected scripted responses
- [ ] real WhatsApp inbound message reaches the app
- [ ] emergency phrase path escalates and ends session
- [ ] out-of-area flow verified
- [ ] new booking happy path verified
- [ ] reschedule path verified
- [ ] cancellation path verified
- [ ] invalid booking reference path re-prompts
- [ ] slot conflict path refreshes availability and re-offers slots

## Logging and operations

- [ ] Render logs visible to on-call team
- [ ] no secrets or auth headers appear in logs
- [ ] basic monitoring plan in place (availability + error rate)
- [ ] escalation follow-up process documented for operations team

## Launch caution

- [ ] start with sandbox or internal pilot users first
- [ ] validate with real phone numbers before wider rollout
- [ ] keep a rollback plan ready (disable webhook or redeploy known-good version)
