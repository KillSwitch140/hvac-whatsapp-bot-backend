-- Supabase/Postgres schema for deterministic WhatsApp HVAC backend.
-- Apply in Supabase SQL editor or via psql.

create extension if not exists pgcrypto;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  channel text not null,
  phone_number text not null,
  provider text not null,
  status text not null,
  outcome text null,
  started_at timestamptz not null default now(),
  ended_at timestamptz null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.chat_sessions (
  id uuid primary key default gen_random_uuid(),
  phone_number text not null unique,
  conversation_id uuid null references public.conversations(id) on delete set null,
  state text not null,
  intent text null,
  slots jsonb not null default '{}'::jsonb,
  available_slots jsonb not null default '[]'::jsonb,
  slot_offer_index integer not null default 0,
  is_emergency boolean not null default false,
  last_inbound_at timestamptz null,
  customer_service_window_expires_at timestamptz null,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.conversation_turns (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  direction text not null,
  actor text not null,
  message_type text not null,
  body text null,
  payload jsonb null,
  provider_message_id text null,
  created_at timestamptz not null default now()
);

create table if not exists public.customers (
  id uuid primary key default gen_random_uuid(),
  phone_number text not null unique,
  customer_name text null,
  city text null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.bookings (
  id uuid primary key default gen_random_uuid(),
  booking_id text not null unique,
  phone_number text not null,
  customer_name text null,
  city text null,
  issue_description text null,
  preferred_date date not null,
  preferred_start_time text not null,
  preferred_end_time text not null,
  pricing_tier text not null,
  status text not null default 'confirmed',
  active boolean not null default true,
  cancelled_at timestamptz null,
  conversation_id uuid null references public.conversations(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.escalations (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid null references public.conversations(id) on delete set null,
  phone_number text not null,
  reason text not null,
  transcript_summary text null,
  emergency boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.processed_messages (
  provider text not null,
  provider_message_id text not null,
  phone_number text not null,
  processed_at timestamptz not null default now(),
  primary key (provider, provider_message_id)
);

-- Optional lightweight domain checks.
do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'conversation_turns_direction_chk'
  ) then
    alter table public.conversation_turns
      add constraint conversation_turns_direction_chk
      check (direction in ('inbound', 'outbound'));
  end if;
end;
$$;

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'bookings_status_chk'
  ) then
    alter table public.bookings
      add constraint bookings_status_chk
      check (status in ('confirmed', 'booked', 'rescheduled', 'cancelled'));
  end if;
end;
$$;

-- Booking conflict protection.
create unique index if not exists uq_bookings_active_slot
  on public.bookings (preferred_date, preferred_start_time, preferred_end_time)
  where status <> 'cancelled';

-- Useful indexes.
create index if not exists idx_conversations_phone_number
  on public.conversations (phone_number);

create index if not exists idx_conversation_turns_conversation_created
  on public.conversation_turns (conversation_id, created_at);

create index if not exists idx_bookings_preferred_date
  on public.bookings (preferred_date);

create index if not exists idx_bookings_booking_id
  on public.bookings (booking_id);

create index if not exists idx_escalations_phone_number
  on public.escalations (phone_number);

create index if not exists idx_chat_sessions_conversation_id
  on public.chat_sessions (conversation_id);

-- updated_at triggers.
drop trigger if exists trg_conversations_set_updated_at on public.conversations;
create trigger trg_conversations_set_updated_at
before update on public.conversations
for each row execute function public.set_updated_at();

drop trigger if exists trg_chat_sessions_set_updated_at on public.chat_sessions;
create trigger trg_chat_sessions_set_updated_at
before update on public.chat_sessions
for each row execute function public.set_updated_at();

drop trigger if exists trg_customers_set_updated_at on public.customers;
create trigger trg_customers_set_updated_at
before update on public.customers
for each row execute function public.set_updated_at();

drop trigger if exists trg_bookings_set_updated_at on public.bookings;
create trigger trg_bookings_set_updated_at
before update on public.bookings
for each row execute function public.set_updated_at();
