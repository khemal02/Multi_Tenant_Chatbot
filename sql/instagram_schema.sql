-- Run this once against the existing Neon database before enabling Instagram DMs.
CREATE TABLE IF NOT EXISTS instagram_connections (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    instagram_user_id varchar(150) NOT NULL UNIQUE,
    page_id varchar(150),
    username varchar(255),
    status varchar(30) NOT NULL,
    created_at timestamp,
    updated_at timestamp,
    CONSTRAINT instagram_connections_tenant_id_id_key UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS instagram_credentials (
    id uuid PRIMARY KEY,
    connection_id uuid NOT NULL UNIQUE REFERENCES instagram_connections(id),
    access_token_encrypted text NOT NULL,
    created_at timestamp,
    updated_at timestamp
);

CREATE TABLE IF NOT EXISTS instagram_contacts (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    instagram_scoped_id varchar(150) NOT NULL,
    username varchar(255),
    created_at timestamp,
    CONSTRAINT instagram_contacts_connection_id_user_key UNIQUE (connection_id, instagram_scoped_id),
    CONSTRAINT instagram_contacts_tenant_id_id_key UNIQUE (tenant_id, id),
    CONSTRAINT instagram_contacts_connection_tenant_fkey
        FOREIGN KEY (tenant_id, connection_id)
        REFERENCES instagram_connections (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS instagram_messages (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    contact_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    message_id varchar(255) UNIQUE,
    direction message_direction NOT NULL,
    content text,
    status message_status,
    error_message text,
    created_at timestamp,
    updated_at timestamp,
    CONSTRAINT instagram_messages_connection_fkey
        FOREIGN KEY (tenant_id, connection_id)
        REFERENCES instagram_connections (tenant_id, id),
    CONSTRAINT instagram_messages_contact_fkey
        FOREIGN KEY (tenant_id, contact_id)
        REFERENCES instagram_contacts (tenant_id, id),
    CONSTRAINT instagram_messages_conversation_fkey
        FOREIGN KEY (tenant_id, conversation_id)
        REFERENCES conversations (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS instagram_webhook_events (
    id uuid PRIMARY KEY,
    connection_id uuid REFERENCES instagram_connections(id),
    event_type varchar(100),
    payload jsonb NOT NULL,
    processed boolean NOT NULL,
    processed_at timestamp,
    created_at timestamp
);
