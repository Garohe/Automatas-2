-- =====================================================
-- MiniBank - Esquema inicial
-- =====================================================

CREATE TYPE tipo_cuenta   AS ENUM ('AHORRO', 'CORRIENTE', 'INVERSION');
CREATE TYPE estado_cuenta AS ENUM ('ACTIVA', 'BLOQUEADA');

-- Tabla de símbolos persistente: cada fila es un símbolo (cuenta)
CREATE TABLE cuentas (
    identificador          VARCHAR(30) PRIMARY KEY
                           CHECK (identificador ~ '^[A-Za-z][A-Za-z0-9_]*$'),
    titular                VARCHAR(100)  NOT NULL,
    tipo                   tipo_cuenta   NOT NULL,
    saldo                  NUMERIC(14,2) NOT NULL DEFAULT 0,
    estado                 estado_cuenta NOT NULL DEFAULT 'ACTIVA',
    limite_sobregiro       NUMERIC(14,2) NOT NULL DEFAULT 0
                           CHECK (limite_sobregiro >= 0),
    operaciones_permitidas TEXT[]        NOT NULL,
    creado_en              TIMESTAMPTZ   NOT NULL DEFAULT now(),
    actualizado_en         TIMESTAMPTZ   NOT NULL DEFAULT now(),
    -- Última barrera de integridad: el saldo nunca baja del sobregiro permitido
    CONSTRAINT chk_saldo_sobregiro CHECK (saldo >= -limite_sobregiro),
    CONSTRAINT chk_ops_validas CHECK (
        operaciones_permitidas <@ ARRAY['DEPOSITAR','RETIRAR','TRANSFERIR_ORIGEN','TRANSFERIR_DESTINO']
    )
);

-- Cada vez que se ejecuta un programa del DSL
CREATE TABLE ejecuciones (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo_fuente TEXT        NOT NULL,
    estado        VARCHAR(10) NOT NULL CHECK (estado IN ('OK', 'ERROR')),
    traza         JSONB,
    error         TEXT,
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Log de transacciones financieras
CREATE TABLE transacciones (
    id               BIGSERIAL PRIMARY KEY,
    ejecucion_id     UUID REFERENCES ejecuciones(id) ON DELETE SET NULL,
    tipo             VARCHAR(20) NOT NULL
                     CHECK (tipo IN ('DEPOSITO', 'RETIRO', 'TRANSFERENCIA', 'BLOQUEO', 'ACTIVACION')),
    cuenta_origen    VARCHAR(30) REFERENCES cuentas(identificador),
    cuenta_destino   VARCHAR(30) REFERENCES cuentas(identificador),
    monto            NUMERIC(14,2) CHECK (monto IS NULL OR monto > 0),
    saldo_origen     NUMERIC(14,2),  -- saldo resultante de la cuenta origen
    saldo_destino    NUMERIC(14,2),  -- saldo resultante de la cuenta destino
    creado_en        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Notificaciones (panel) y correos enviados
CREATE TABLE notificaciones (
    id            BIGSERIAL PRIMARY KEY,
    ejecucion_id  UUID REFERENCES ejecuciones(id) ON DELETE SET NULL,
    canal         VARCHAR(10) NOT NULL CHECK (canal IN ('PANEL', 'EMAIL')),
    destinatario  VARCHAR(255),
    mensaje       TEXT        NOT NULL,
    estado_envio  VARCHAR(10) NOT NULL DEFAULT 'PENDIENTE'
                  CHECK (estado_envio IN ('PENDIENTE', 'ENVIADO', 'FALLIDO')),
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tx_creado   ON transacciones (creado_en DESC);
CREATE INDEX idx_tx_origen   ON transacciones (cuenta_origen);
CREATE INDEX idx_tx_destino  ON transacciones (cuenta_destino);
CREATE INDEX idx_notif_creado ON notificaciones (creado_en DESC);

-- Mantiene actualizado_en
CREATE OR REPLACE FUNCTION set_actualizado_en() RETURNS TRIGGER AS $$
BEGIN
    NEW.actualizado_en = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_cuentas_actualizado
BEFORE UPDATE ON cuentas
FOR EACH ROW EXECUTE FUNCTION set_actualizado_en();

-- =====================================================
-- Datos precargados
-- =====================================================
INSERT INTO cuentas
    (identificador, titular, tipo, saldo, estado, limite_sobregiro, operaciones_permitidas)
VALUES
    ('cuenta1', 'Ana López',    'AHORRO',    5000.00,  'ACTIVA',    0.00,
        ARRAY['DEPOSITAR','RETIRAR','TRANSFERIR_ORIGEN','TRANSFERIR_DESTINO']),
    ('cuenta2', 'Luis Pérez',   'CORRIENTE', 2500.00,  'ACTIVA',    1000.00,
        ARRAY['DEPOSITAR','RETIRAR','TRANSFERIR_ORIGEN','TRANSFERIR_DESTINO']),
    ('cuenta3', 'María Gómez',  'INVERSION', 10000.00, 'ACTIVA',    0.00,
        ARRAY['DEPOSITAR','TRANSFERIR_DESTINO']),
    ('cuenta4', 'Carlos Ruiz',  'AHORRO',    300.00,   'BLOQUEADA', 0.00,
        ARRAY['DEPOSITAR','RETIRAR','TRANSFERIR_ORIGEN','TRANSFERIR_DESTINO']);
