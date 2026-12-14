CREATE TABLE tenants(id TEXT PRIMARY KEY, name TEXT NOT NULL, sector TEXT NOT NULL, config JSONB NOT NULL);
CREATE TABLE tenant_channels(id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
  phone_number_id TEXT NOT NULL UNIQUE, business_account_id TEXT, status TEXT NOT NULL DEFAULT 'active');
CREATE TABLE inbound(tenant_id TEXT NOT NULL REFERENCES tenants(id), wamid TEXT NOT NULL,
  sender TEXT NOT NULL, body TEXT NOT NULL, received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY(tenant_id,wamid));
CREATE TABLE outbox(id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
  recipient TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
  attempts INT NOT NULL DEFAULT 0, locked_until TIMESTAMPTZ, worker_id TEXT, last_error TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX outbox_pending_idx ON outbox(tenant_id,status,id);
CREATE TABLE appointments(id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
  resource TEXT NOT NULL, customer TEXT NOT NULL, starts_at TIMESTAMPTZ NOT NULL, service TEXT,
  status TEXT NOT NULL DEFAULT 'confirmed', idempotency_key TEXT NOT NULL,
  UNIQUE(tenant_id,idempotency_key));
CREATE UNIQUE INDEX appointments_no_double ON appointments(tenant_id,resource,starts_at)
  WHERE status='confirmed';
