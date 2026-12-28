-- Identidad, acceso y notificaciones (07b-esquema-de-datos.md; Diseño 4.2 y 4.6).

create table public.negocios (
    id                 uuid primary key default gen_random_uuid(),
    nombre             varchar(120) not null,
    tipo_rubro         varchar(20)  not null,
    cuit_rut           varchar(13),
    moneda_defecto     char(3)      not null default 'ARS',
    plan               varchar(10)  not null check (plan in ('BASICO', 'AVANZADO')),
    umbral_aumento_pct numeric(5,2) not null default 5 check (umbral_aumento_pct between 0 and 100),
    resumen_diario     boolean      not null default true,
    alerta_precio      boolean      not null default true,
    alerta_margen      boolean      not null default true,
    alerta_stock       boolean      not null default true,
    created_at         timestamptz  not null default now()
);

-- El id es el que asigna Supabase Auth: no tiene valor por defecto.
create table public.usuarios (
    id                uuid primary key,
    email             varchar(254) not null unique,
    nombre            varchar(120) not null,
    foto_url          text,
    consentimiento_at timestamptz  not null,
    recibe_resumen    boolean      not null default true,
    created_at        timestamptz  not null default now()
);

create table public.usuario_negocios (
    id         uuid primary key default gen_random_uuid(),
    usuario_id uuid        not null references public.usuarios (id),
    negocio_id uuid        not null references public.negocios (id),
    rol        varchar(10) not null check (rol in ('DUENO', 'ENCARGADO', 'COCINERO')),
    created_at timestamptz not null default now(),
    unique (usuario_id, negocio_id)
);
create index usuario_negocios_negocio_idx on public.usuario_negocios (negocio_id);

create table public.invitaciones (
    id           uuid primary key default gen_random_uuid(),
    negocio_id   uuid         not null references public.negocios (id),
    email        varchar(254) not null,
    rol          varchar(10)  not null check (rol in ('DUENO', 'ENCARGADO', 'COCINERO')),
    token        varchar(64)  not null unique,
    estado       varchar(10)  not null default 'PENDIENTE'
                 check (estado in ('PENDIENTE', 'ACEPTADA', 'VENCIDA', 'CANCELADA')),
    vence_at     timestamptz  not null default (now() + interval '7 days'),
    invitado_por uuid         not null references public.usuarios (id),
    created_at   timestamptz  not null default now()
);
create index invitaciones_negocio_idx on public.invitaciones (negocio_id, estado);

-- Tabla técnica del bloqueo por intentos fallidos (SG-3.1, Arquitectura 2.3).
create table public.intentos_ingreso (
    id                uuid primary key default gen_random_uuid(),
    email             varchar(254) not null unique,
    intentos_fallidos smallint     not null default 0 check (intentos_fallidos >= 0),
    bloqueado_hasta   timestamptz,
    ultimo_intento_at timestamptz  not null default now()
);

-- usuario_id nulo = alerta para todos los roles habilitados (AN-5).
create table public.alertas (
    id              uuid primary key default gen_random_uuid(),
    negocio_id      uuid         not null references public.negocios (id),
    usuario_id      uuid         references public.usuarios (id),
    tipo_alerta     varchar(20)  not null
                    check (tipo_alerta in ('AUMENTO_PRECIO', 'MARGEN_EN_RIESGO', 'STOCK_BAJO', 'OCR_PENDIENTE')),
    nivel_severidad varchar(10)  not null check (nivel_severidad in ('INFO', 'WARNING', 'CRITICAL')),
    titulo          varchar(120) not null,
    mensaje         text         not null,
    entidad_tipo    varchar(12)  not null check (entidad_tipo in ('INGREDIENTE', 'PLATO', 'COMPROBANTE')),
    entidad_id      uuid         not null,
    leida           boolean      not null default false,
    resuelta        boolean      not null default false,
    created_at      timestamptz  not null default now()
);
create index alertas_negocio_idx on public.alertas (negocio_id, resuelta, created_at desc);

-- Procesamiento OCR, compras y proveedores (07b-esquema-de-datos.md; Diseño 4.3 y 4.6).

-- Cola de lectura: se toma con SELECT ... FOR UPDATE SKIP LOCKED (Diseño 2.3).
create table public.tareas_ocr (
    id             uuid primary key default gen_random_uuid(),
    negocio_id     uuid        not null references public.negocios (id),
    usuario_id     uuid        not null references public.usuarios (id),
    tipo_documento varchar(12) not null check (tipo_documento in ('COMPROBANTE', 'MENU')),
    ruta_archivo   text        not null,
    estado         varchar(12) not null default 'PENDIENTE'
                   check (estado in ('PENDIENTE', 'EN_PROCESO', 'TERMINADA', 'ERROR')),
    intentos       smallint    not null default 0 check (intentos between 0 and 3),
    texto_extraido text,
    resultado      jsonb,
    error          text,
    created_at     timestamptz not null default now(),
    updated_at     timestamptz not null default now()
);
create index tareas_ocr_cola_idx on public.tareas_ocr (estado, created_at);
create index tareas_ocr_negocio_idx on public.tareas_ocr (negocio_id, created_at desc);

-- Un proveedor con comprobantes no se borra: se desactiva (PP-1).
create table public.proveedores (
    id                uuid primary key default gen_random_uuid(),
    negocio_id        uuid         not null references public.negocios (id),
    razon_social      varchar(150) not null,
    cuit              varchar(13)  not null,
    telefono_whatsapp varchar(20),
    email_pedidos     varchar(254),
    rubro             varchar(60),
    observaciones     varchar(300),
    activo            boolean      not null default true
);
create index proveedores_negocio_idx on public.proveedores (negocio_id, razon_social);

create table public.ingredientes (
    id                    uuid primary key default gen_random_uuid(),
    negocio_id            uuid          not null references public.negocios (id),
    nombre                varchar(120)  not null,
    categoria             varchar(20)   not null default 'OTROS'
                          check (categoria in ('CARNES', 'PESCADOS', 'LACTEOS', 'VERDURAS', 'HUEVOS', 'ACEITES',
                                               'DESPENSA', 'BEBIDAS', 'OTROS')),
    unidad_medida         varchar(6)    not null check (unidad_medida in ('KG', 'G', 'L', 'ML', 'UNIDAD')),
    costo_unitario_actual numeric(14,2) not null default 0 check (costo_unitario_actual >= 0),
    stock_actual          numeric(12,3) not null default 0,
    stock_minimo          numeric(12,3) check (stock_minimo >= 0),
    stock_deseado_optimo  numeric(12,3) check (stock_deseado_optimo >= 0),
    unique (negocio_id, nombre)
);
create index ingredientes_negocio_categoria_idx on public.ingredientes (negocio_id, categoria);

create table public.proveedores_ingredientes (
    id             uuid primary key default gen_random_uuid(),
    proveedor_id   uuid    not null references public.proveedores (id),
    ingrediente_id uuid    not null references public.ingredientes (id),
    activo         boolean not null default true,
    unique (proveedor_id, ingrediente_id)
);
create index proveedores_ingredientes_ingrediente_idx on public.proveedores_ingredientes (ingrediente_id);

-- Mientras se lee, los datos pueden faltar; un comprobante confirmado los tiene todos (ID-3).
create table public.comprobantes (
    id                 uuid primary key default gen_random_uuid(),
    negocio_id         uuid          not null references public.negocios (id),
    proveedor_id       uuid          references public.proveedores (id),
    tarea_ocr_id       uuid          references public.tareas_ocr (id),
    pedido_id          uuid,
    tipo               varchar(8)    not null check (tipo in ('FACTURA', 'REMITO')),
    numero_comprobante varchar(30),
    fecha_emision      date,
    monto_total        numeric(14,2) check (monto_total >= 0),
    estado             varchar(12)   not null default 'EN_PROCESO'
                       check (estado in ('EN_PROCESO', 'POR_REVISAR', 'CONFIRMADO', 'CON_ERROR', 'ANULADO')),
    origen             varchar(6)    not null check (origen in ('OCR', 'MANUAL')),
    ruta_archivo       text,
    confirmado_por     uuid          references public.usuarios (id),
    confirmado_at      timestamptz,
    created_at         timestamptz   not null default now(),
    constraint comprobantes_confirmado_completo check (
        estado <> 'CONFIRMADO'
        or (proveedor_id is not null and numero_comprobante is not null
            and fecha_emision is not null and monto_total is not null)
    )
);
create index comprobantes_negocio_idx on public.comprobantes (negocio_id, estado, created_at desc);
-- Rechaza confirmar dos veces el mismo comprobante, aunque se haya subido dos veces (ID-3.1).
create unique index comprobantes_confirmado_unico_idx
    on public.comprobantes (negocio_id, proveedor_id, tipo, numero_comprobante)
    where estado = 'CONFIRMADO';

-- ingrediente_id nulo hasta la revisión; se borran con su comprobante.
create table public.comprobante_items (
    id              uuid primary key default gen_random_uuid(),
    comprobante_id  uuid          not null references public.comprobantes (id) on delete cascade,
    ingrediente_id  uuid          references public.ingredientes (id),
    descripcion     varchar(200)  not null,
    cantidad        numeric(12,3),
    unidad          varchar(6)    check (unidad in ('KG', 'G', 'L', 'ML', 'UNIDAD')),
    precio_unitario numeric(14,2),
    subtotal        numeric(14,2),
    dudoso          boolean       not null default false
);
create index comprobante_items_comprobante_idx on public.comprobante_items (comprobante_id);

-- Solo se agregan filas; anulado = true cuando se anula el comprobante (RNF-12, ID-5).
create table public.historial_precios (
    id              uuid primary key default gen_random_uuid(),
    ingrediente_id  uuid          not null references public.ingredientes (id),
    comprobante_id  uuid          references public.comprobantes (id),
    precio_unitario numeric(14,2) not null check (precio_unitario >= 0),
    fecha_registro  timestamptz   not null default now(),
    origen          varchar(14)   not null check (origen in ('FACTURA', 'AJUSTE_MANUAL')),
    usuario_id      uuid          references public.usuarios (id),
    anulado         boolean       not null default false
);
create index historial_precios_ingrediente_idx on public.historial_precios (ingrediente_id, fecha_registro desc);

-- Costeo, inventario y pedidos (07b-esquema-de-datos.md; Diseño 4.4 y 4.6).

create table public.platos (
    id                    uuid primary key default gen_random_uuid(),
    negocio_id            uuid          not null references public.negocios (id),
    nombre                varchar(120)  not null,
    categoria             varchar(20)   not null default 'OTROS'
                          check (categoria in ('ENTRADAS', 'PRINCIPALES', 'GUARNICIONES', 'POSTRES', 'BEBIDAS', 'OTROS')),
    activo                boolean       not null default true,
    ruta_foto             text,
    rendimiento_porciones integer       not null check (rendimiento_porciones > 0),
    costo_base_calculado  numeric(14,2) not null default 0,
    margen_objetivo_pct   numeric(5,2)  not null check (margen_objetivo_pct between 0 and 95),
    precio_venta_sugerido numeric(14,2) not null default 0,
    precio_carta          numeric(14,2) check (precio_carta >= 0),
    unique (negocio_id, nombre)
);
create index platos_negocio_categoria_idx on public.platos (negocio_id, categoria);

-- Renglones de la receta: se borran con su plato; el ingrediente usado no se borra (IN-1).
create table public.plato_items (
    id                   uuid primary key default gen_random_uuid(),
    plato_id             uuid          not null references public.platos (id) on delete cascade,
    ingrediente_id       uuid          not null references public.ingredientes (id),
    cantidad_bruta       numeric(12,3) not null check (cantidad_bruta > 0),
    unidad               varchar(6)    not null check (unidad in ('KG', 'G', 'L', 'ML', 'UNIDAD')),
    porcentaje_merma     numeric(5,2)  not null default 0 check (porcentaje_merma between 0 and 99),
    costo_calculado_item numeric(14,2) not null default 0
);
create index plato_items_plato_idx on public.plato_items (plato_id);
create index plato_items_ingrediente_idx on public.plato_items (ingrediente_id);

-- Solo se agregan filas (RD-2).
create table public.historial_costos_plato (
    id              uuid primary key default gen_random_uuid(),
    plato_id        uuid          not null references public.platos (id),
    costo_porcion   numeric(14,2) not null,
    precio_carta    numeric(14,2),
    margen_real_pct numeric(5,2),
    fecha_registro  timestamptz   not null default now()
);
create index historial_costos_plato_idx on public.historial_costos_plato (plato_id, fecha_registro desc);

-- canal_envio es nulo mientras el pedido es borrador.
create table public.pedidos_proveedor (
    id              uuid primary key default gen_random_uuid(),
    negocio_id      uuid          not null references public.negocios (id),
    proveedor_id    uuid          not null references public.proveedores (id),
    estado          varchar(10)   not null default 'BORRADOR' check (estado in ('BORRADOR', 'ENVIADO', 'COMPLETADO')),
    canal_envio     varchar(8)    check (canal_envio in ('WHATSAPP', 'EMAIL')),
    total_estimado  numeric(14,2) not null default 0,
    fecha_entrega   date,
    forma_pago      varchar(20)   check (forma_pago in ('EFECTIVO', 'TRANSFERENCIA', 'CUENTA_CORRIENTE', 'OTRA')),
    observaciones   varchar(300),
    fecha_envio     timestamptz,
    fecha_recepcion timestamptz,
    creado_por      uuid          not null references public.usuarios (id),
    created_at      timestamptz   not null default now(),
    constraint pedidos_enviado_con_canal check (estado = 'BORRADOR' or canal_envio is not null)
);
create index pedidos_proveedor_negocio_idx on public.pedidos_proveedor (negocio_id, estado, created_at desc);

create table public.pedido_items (
    id                       uuid primary key default gen_random_uuid(),
    pedido_id                uuid          not null references public.pedidos_proveedor (id) on delete cascade,
    ingrediente_id           uuid          not null references public.ingredientes (id),
    cantidad_solicitada      numeric(12,3) not null check (cantidad_solicitada > 0),
    cantidad_recibida        numeric(12,3) check (cantidad_recibida >= 0),
    precio_unitario_estimado numeric(14,2)
);
create index pedido_items_pedido_idx on public.pedido_items (pedido_id);

alter table public.comprobantes
    add constraint comprobantes_pedido_fk foreign key (pedido_id) references public.pedidos_proveedor (id);

create table public.ventas (
    id         uuid primary key default gen_random_uuid(),
    negocio_id uuid        not null references public.negocios (id),
    plato_id   uuid        not null references public.platos (id),
    fecha      date        not null default current_date,
    cantidad   integer     not null check (cantidad > 0),
    usuario_id uuid        not null references public.usuarios (id),
    created_at timestamptz not null default now()
);
create index ventas_negocio_fecha_idx on public.ventas (negocio_id, fecha);

-- Solo se agregan filas; cada movimiento tiene exactamente un origen (RNF-12).
create table public.movimientos_stock (
    id               uuid primary key default gen_random_uuid(),
    negocio_id       uuid          not null references public.negocios (id),
    ingrediente_id   uuid          not null references public.ingredientes (id),
    comprobante_id   uuid          references public.comprobantes (id),
    venta_id         uuid          references public.ventas (id),
    tipo_movimiento  varchar(16)   not null
                     check (tipo_movimiento in ('ENTRADA_COMPRA', 'SALIDA_VENTA', 'AJUSTE_MERMA', 'AJUSTE_RECUENTO',
                                                'REVERSION_COMPRA')),
    cantidad         numeric(12,3) not null check (cantidad <> 0),
    stock_resultante numeric(12,3) not null,
    motivo           varchar(120),
    usuario_id       uuid          references public.usuarios (id),
    fecha            timestamptz   not null default now(),
    constraint movimientos_un_origen check (num_nonnulls(comprobante_id, venta_id, motivo) = 1)
);
create index movimientos_stock_negocio_idx on public.movimientos_stock (negocio_id, ingrediente_id, fecha desc);

-- RLS activado y sin políticas: la API pública de Supabase no lee ni escribe ninguna tabla
-- (Diseño 4.7, Arquitectura 2.4, CP-12.3). El Backend Core usa su propio rol, que saltea RLS.

do $$
declare
    t text;
begin
    for t in select tablename from pg_tables where schemaname = 'public' loop
        execute format('alter table public.%I enable row level security', t);
    end loop;
end $$;

-- Sin ingreso: el usuario le da LOGIN y contraseña desde el editor SQL (docs/SERVICIOS.md).
do $$
begin
    if not exists (select from pg_roles where rolname = 'scandalo_backend') then
        create role scandalo_backend nologin bypassrls;
    end if;
end $$;

grant usage on schema public to scandalo_backend;
grant select, insert, update, delete on all tables in schema public to scandalo_backend;
alter default privileges in schema public grant select, insert, update, delete on tables to scandalo_backend;

-- Acceso a la versión de prueba publicada (cambio acceso-desarrolladores, pedido del usuario del
-- 2026-12-22). Dos tablas técnicas que no están en Diseño: no son parte del producto ni llevan negocio.
-- Los correos se cargan desde el panel de Supabase, nunca en git.

create table public.desarrolladores_aut (
    id         uuid primary key default gen_random_uuid(),
    email      varchar(254) not null unique check (email = lower(btrim(email))),
    nombre     varchar(120),
    activo     boolean      not null default true,
    created_at timestamptz  not null default now()
);

-- sesion_id: sesión de Supabase, para anotar cada ingreso una sola vez.
create table public.log_desarrolladores (
    id         uuid primary key default gen_random_uuid(),
    email      varchar(254) not null,
    evento     varchar(20)  not null check (evento in ('PASO', 'RECHAZADO', 'INGRESO', 'SOLICITUD_RECHAZADA')),
    navegador  varchar(300),
    sesion_id  uuid unique,
    created_at timestamptz  not null default now()
);
create index log_desarrolladores_created_at_idx on public.log_desarrolladores (created_at);

-- V4 activó RLS en las tablas que existían en ese momento.
alter table public.desarrolladores_aut enable row level security;
alter table public.log_desarrolladores enable row level security;

-- La lista de desarrolladores se maneja desde el panel de Supabase, que usa el rol postgres. Las tablas de
-- V5 las creó el rol del backend, así que postgres no las podía ver. El log queda de solo lectura.
-- En las pruebas el rol postgres no existe.
do $$
begin
    if exists (select from pg_roles where rolname = 'postgres') then
        grant select, insert, update, delete on public.desarrolladores_aut to postgres;
        grant select on public.log_desarrolladores to postgres;
    end if;
end $$;

-- Un proveedor se identifica por su CUIT dentro del negocio, también si está inactivo (PP-1).
create unique index proveedores_negocio_cuit_idx on public.proveedores (negocio_id, cuit);

-- Lo mínimo para que el servicio OCR lea la cola y guarde lo leído (CU-09, ID-2).
-- El rol se crea aparte, con su contraseña (docs/rol-ocr.sql); donde no existe, no hace nada.
do $$
begin
    if exists (select from pg_roles where rolname = 'scandalo_ocr') then
        grant usage on schema public to scandalo_ocr;
        grant select, update on public.tareas_ocr, public.comprobantes to scandalo_ocr;
        grant select, insert, delete on public.comprobante_items to scandalo_ocr;
        grant select on public.proveedores to scandalo_ocr;
    end if;
end
$$;

-- Revisión y confirmación de comprobantes (CU-10, ID-3).

-- El renglón que no es un insumo (limpieza, por ejemplo) queda para controlar el total, pero no cuenta para los costos.
alter table public.comprobante_items add column excluido boolean not null default false;

-- Un remito casi nunca trae el total: solo se exige en las facturas.
alter table public.comprobantes drop constraint comprobantes_confirmado_completo;
alter table public.comprobantes add constraint comprobantes_confirmado_completo check (
    estado <> 'CONFIRMADO'
    or (proveedor_id is not null and numero_comprobante is not null and fecha_emision is not null
        and (monto_total is not null or tipo = 'REMITO'))
);

-- Anulación de comprobantes: quién y cuándo, igual que al confirmar (CU-12, ID-5, RNF-12).
alter table public.comprobantes add column anulado_por uuid references public.usuarios (id);
alter table public.comprobantes add column anulado_at timestamptz;
alter table public.comprobantes add constraint comprobantes_anulacion check (
    estado = 'ANULADO' or (anulado_por is null and anulado_at is null)
);

-- Fecha del último cambio del precio de carta, que muestra el escandallo (CU-23, PC-5).
alter table public.platos add column precio_carta_at timestamptz;

-- Categorías propias de cada negocio (cambio mejoras-del-equipo, pedido del usuario del 2026-12-22).
-- Una categoría propia se guarda con el nombre que escribió el negocio y existe mientras un insumo la use.
alter table public.ingredientes drop constraint ingredientes_categoria_check;
alter table public.ingredientes alter column categoria type varchar(40);
alter table public.ingredientes add constraint ingredientes_categoria_check
    check (categoria <> '' and categoria = btrim(categoria));

-- Una sola alerta sin resolver por tipo y entidad (AN-1, cambio generar-alertas).
create unique index alertas_abierta_idx on public.alertas (negocio_id, tipo_alerta, entidad_id) where not resuelta;

-- El servicio OCR avisa cuando termina de leer un comprobante (CU-09, paso 7; AN-1). No puede borrar alertas.
-- Igual que en V8: donde el rol no existe, no hace nada.
do $$
begin
    if exists (select from pg_roles where rolname = 'scandalo_ocr') then
        grant select, insert, update on public.alertas to scandalo_ocr;
    end if;
end
$$;

-- Hasta cuándo cubrió el último resumen diario de cada persona, para mandar uno por día (AN-3).
alter table public.usuarios add column resumen_enviado_at timestamptz;

-- Una sola invitación pendiente por persona y negocio, también con dos solicitudes a la vez (SG-6).
create unique index invitaciones_pendiente_uq on public.invitaciones (negocio_id, lower(email))
    where estado = 'PENDIENTE';

-- Una fila por plato y día, con el total; 0 corrige un plato que no se vendió (IN-5, cambio ventas-del-dia).
alter table public.ventas drop constraint ventas_cantidad_check;
alter table public.ventas add constraint ventas_cantidad_check check (cantidad >= 0);
alter table public.ventas add constraint ventas_una_por_dia unique (negocio_id, plato_id, fecha);
