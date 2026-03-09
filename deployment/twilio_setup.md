# Twilio WhatsApp Setup

This backend is webhook-driven. Twilio must call your public `/whatsapp/inbound` endpoint.

## 1. Prerequisites

1. Create or log in to a Twilio account.
2. Configure a WhatsApp sender:
   - Sandbox for testing, or
   - A production WhatsApp-enabled sender for go-live.
3. Deploy this API publicly (for example on Render).

## 2. Configure the inbound webhook

Set Twilio inbound webhook URL to:

`https://<your-render-service>.onrender.com/whatsapp/inbound`

Use HTTP `POST`.

## 3. Required environment variables

Set these in Render:

- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_WHATSAPP_NUMBER`
- Optional for clickable buttons (Twilio Content SIDs):
  - `TWILIO_CONTENT_SID_MENU_PRIMARY`
  - `TWILIO_CONTENT_SID_MENU_OTHER`
  - `TWILIO_CONTENT_SID_YES_NO`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_SCHEMA`
- `OPENAI_API_KEY`

## 4. Clickable button setup (optional but recommended)

This app can send real clickable WhatsApp quick-reply buttons via Twilio Content templates.

Create these Content templates in Twilio Content Template Builder:

1. Primary menu template with quick replies:
   - Label `Book new`, payload `menu_book_new`
   - Label `Cancel`, payload `menu_cancel`
   - Label `Other`, payload `menu_other`
2. Other menu template with quick replies:
   - Label `Reschedule`, payload `menu_reschedule`
   - Label `Pricing`, payload `menu_pricing`
   - Label `Back`, payload `menu_back`
3. Yes/No template with quick replies:
   - Label `Yes`, payload `yes`
   - Label `No`, payload `no`
   - Recommended: include one body variable (for example `{{1}}`) so the app can inject dynamic confirmation text.

After creating each template, copy its `HX...` Content SID into `.env`/Render env vars.

If these SIDs are not configured, the app automatically falls back to numbered text menus.

## 5. Signature verification behavior

- When Twilio credentials are configured, request signature verification is enforced.
- Invalid or missing signatures return `403`.
- Keep server time and public URL correct to avoid false validation failures.

## 6. Local testing notes

- `/simulate` is usually the easiest way to test deterministic orchestration logic locally.
- If you need live Twilio webhook tests from local machine, use a tunnel (for example ngrok) and point Twilio webhook to the tunnel URL.
- If signature validation mismatches tunnel host/proxy host, set:
  - `TWILIO_SIGNATURE_VALIDATION_URL=https://<your-ngrok-host>/whatsapp/inbound`
- For short local debugging only, you can temporarily set:
  - `TWILIO_SKIP_SIGNATURE_VERIFICATION=true`

## 7. Sandbox vs production

- Sandbox is suitable for internal QA and message-flow testing.
- Production sender setup is required before public launch and usually requires Meta/Twilio approval steps.
