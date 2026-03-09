-- Optional dev seed data for local/staging validation.
-- Safe to run multiple times.

insert into public.conversations (
  id,
  channel,
  phone_number,
  provider,
  status,
  outcome
) values (
  '11111111-1111-1111-1111-111111111111',
  'whatsapp',
  'whatsapp:+14165550000',
  'twilio',
  'active',
  null
)
on conflict (id) do nothing;

insert into public.customers (
  phone_number,
  customer_name,
  city
) values (
  'whatsapp:+14165550000',
  'Seed Customer',
  'Toronto'
)
on conflict (phone_number) do update
set
  customer_name = excluded.customer_name,
  city = excluded.city;

insert into public.bookings (
  booking_id,
  phone_number,
  customer_name,
  city,
  issue_description,
  preferred_date,
  preferred_start_time,
  preferred_end_time,
  pricing_tier,
  status,
  active,
  conversation_id
) values (
  'bk_seed001',
  'whatsapp:+14165550000',
  'Seed Customer',
  'Toronto',
  'AC not cooling',
  current_date + 1,
  '10:00',
  '12:00',
  'STANDARD',
  'booked',
  true,
  '11111111-1111-1111-1111-111111111111'
)
on conflict (booking_id) do nothing;

insert into public.chat_sessions (
  phone_number,
  conversation_id,
  state,
  intent,
  slots,
  available_slots,
  slot_offer_index,
  is_emergency,
  active
) values (
  'whatsapp:+14165550000',
  '11111111-1111-1111-1111-111111111111',
  'INTENT_DETECTION',
  null,
  '{"customer_name":"Seed Customer","city":"Toronto"}'::jsonb,
  '[]'::jsonb,
  0,
  false,
  true
)
on conflict (phone_number) do update
set
  conversation_id = excluded.conversation_id,
  state = excluded.state,
  slots = excluded.slots,
  active = excluded.active;
