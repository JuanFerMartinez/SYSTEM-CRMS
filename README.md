# CRMS (Centralized Routing Management System)

CRMS implementa un sistema SDN centralizado con:

- `Controller App` como `Control Plane`
- `Router App` como `Data Plane`
- `Monitoring App` como `Management Plane`
- `Traffic Client App` para simulacion de trafico UDP

La arquitectura mantiene `MVC + DAO + SERVICES`, con esta regla clave:

- `controller_app` usa `DAO` y MySQL
- `router_app` no usa base de datos y opera solo en memoria
- `monitoring_app` consume REST del Controller
- `traffic_client_app` envia trafico UDP y no persiste nada

## Estructura

- [controller_app](/e:/Infoteleco/CRMS/CRMS/controller_app): TCP server, REST API, Dijkstra, reglas y persistencia centralizada.
- [router_app](/e:/Infoteleco/CRMS/CRMS/router_app): cliente TCP, servidor UDP, forwarding real y estado local en memoria.
- [monitoring_app](/e:/Infoteleco/CRMS/CRMS/monitoring_app): consultas REST al Controller.
- [traffic_client_app](/e:/Infoteleco/CRMS/CRMS/traffic_client_app): generacion de `DATA_PACKET`.
- [shared](/e:/Infoteleco/CRMS/CRMS/shared): protocolo JSON, config loader, utilidades de red y MySQL compartidas.
- [sql](/e:/Infoteleco/CRMS/CRMS/sql): script SQL del `controller_db`.

## Configuracion

Cada app tiene su propio archivo:

- [controller_app/config.json](/e:/Infoteleco/CRMS/CRMS/controller_app/config.json)
- [router_app/configs/R1.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R1.json)
- [router_app/configs/R2.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R2.json)
- [router_app/configs/R3.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R3.json)
- [router_app/configs/R4.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R4.json)
- [router_app/configs/R5.json](/e:/Infoteleco/CRMS/CRMS/router_app/configs/R5.json)
- [monitoring_app/config.json](/e:/Infoteleco/CRMS/CRMS/monitoring_app/config.json)
- [traffic_client_app/config.json](/e:/Infoteleco/CRMS/CRMS/traffic_client_app/config.json)

No se hardcodean IPs, puertos, IDs, vecinos, costos, credenciales MySQL ni endpoints REST en el flujo operativo.

## Topologia

La topologia implementada es `MESH` con 5 routers:

- `R1`
- `R2`
- `R3`
- `R4`
- `R5`

El Controller tiene la configuracion global de la topologia y cada Router tiene su configuracion local con:

- `id`
- `management_ip`
- `controller_host`
- `controller_tcp_port`
- `udp_host`
- `udp_port`
- `interfaces`
- `neighbors`
- `cost`

## Base de Datos

La unica base de datos del sistema es la del Controller.

Script:

- [sql/create_controller_db.sql](/e:/Infoteleco/CRMS/CRMS/sql/create_controller_db.sql)

Tablas incluidas:

- `routers`
- `router_interfaces`
- `neighbors`
- `links`
- `routes`
- `forwarding_rules`
- `router_status`
- `events`
- `alerts`
- `policies`
- `topology_snapshots`
- `controller_sessions`
- `local_metrics`
- `packet_log`
- `routing_table`
- `forwarding_table`
- `received_rules`
- `status_log`

Las tablas de estado local llevan `router_id` y se llenan desde el Controller cuando recibe `ROUTE_RULES_ACK`, `HEARTBEAT` y `STATUS_REPORT`.

Advertencia MySQL/XAMPP:

- Si usas XAMPP, revisa el password real de MySQL antes de ejecutar el proyecto.
- Ajusta `controller_app/config.json` con las credenciales correctas de `crms_controller`.

## Router App Sin DB

Cada Router mantiene su estado en memoria:

- `self.routing_table = []`
- `self.forwarding_table = []`
- `self.received_rules = []`
- `self.packet_log = []`
- `self.local_metrics = {}`

Cuando recibe `ROUTE_RULES`:

1. Guarda reglas en memoria
2. Construye `routing_table` en memoria
3. Construye `forwarding_table` en memoria
4. Responde `ROUTE_RULES_ACK`

El Controller centraliza la persistencia de ese estado.

## Protocolo JSON

El formato se mantiene en [shared/json_protocol.py](/e:/Infoteleco/CRMS/CRMS/shared/json_protocol.py):

```json
{
  "type": "MESSAGE_TYPE",
  "source": "entity_id",
  "destination": "entity_id",
  "timestamp": "...",
  "payload": {}
}
```

Mensajes implementados:

- TCP control plane: `REGISTER_ROUTER`, `TOPOLOGY_UPDATE`, `REGISTER_ACK`, `ROUTE_RULES`, `ROUTE_RULES_ACK`, `HEARTBEAT`, `STATUS_REPORT`, `LINK_COST_UPDATE`, `ERROR`
- UDP data plane: `DATA_PACKET`, `FORWARD_PACKET`, `PACKET_DELIVERED`

Separacion de protocolos:

- `TCP + JSON` para control plane entre Controller y Routers
- `UDP + JSON` para data plane entre Routers y Traffic Client
- `HTTP/REST + JSON` para Monitoring App
- `HTTP/REST + HTML/CSS/JS (Flask)` para la web del Controller
- `MySQL` solo en `controller_app`

## Instalacion

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Inicializacion de MySQL

Crear solo la base del Controller:

```sql
SOURCE sql/create_controller_db.sql;
```

## Ejecucion

Controller:

```powershell
python -m controller_app.main --config controller_app/config.json
```

Dashboard web del Controller:

- URL base: `http://127.0.0.1:8080/`
- Dashboard: `http://127.0.0.1:8080/web/dashboard`
- Routers: `http://127.0.0.1:8080/web/routers`
- Topology: `http://127.0.0.1:8080/web/topology`
- Routes: `http://127.0.0.1:8080/web/routes`
- Forwarding: `http://127.0.0.1:8080/web/forwarding`
- Events: `http://127.0.0.1:8080/web/events`
- Metrics: `http://127.0.0.1:8080/web/metrics`

Routers:

```powershell
python -m router_app.main --config router_app/configs/R1.json
python -m router_app.main --config router_app/configs/R2.json
python -m router_app.main --config router_app/configs/R3.json
python -m router_app.main --config router_app/configs/R4.json
python -m router_app.main --config router_app/configs/R5.json
```

Monitoring:

```powershell
python -m monitoring_app.main --config monitoring_app/config.json
```

Traffic Client:

```powershell
python -m traffic_client_app.main --config traffic_client_app/config.json
```

Actualizar costo de enlace desde Controller:

- REST:

```http
POST /links/update-cost
Content-Type: application/json

{
  "source_router": "R1",
  "target_router": "R2",
  "new_cost": 7
}
```

- CLI del Controller:

```text
link-cost R1 R2 7
```

## Dashboard Web

La interfaz web del Controller actua como `VIEW` y no contiene logica de negocio ni SQL.

- [controller_app/web/web_controller.py](/e:/Infoteleco/CRMS/CRMS/controller_app/web/web_controller.py) renderiza HTML y expone `/api/*`
- los `Services` siguen concentrando la logica
- los `DAO` siguen siendo el unico acceso a `crms_controller`

Que muestra cada seccion:

- `Dashboard`: resumen global, estado del sistema, eventos recientes y metricas recientes
- `Routers`: inventario y estado operativo de routers
- `Topology`: links, costos y vista mesh
- `Routes`: rutas calculadas por Dijkstra
- `Forwarding`: reglas distribuidas por router
- `Events`: eventos y alertas
- `Metrics`: metricas mas recientes por router

Como probar con 5 routers:

1. Crear solo `crms_controller` con `sql/create_controller_db.sql`
2. Iniciar `controller_app`
3. Iniciar `R1`, `R2`, `R3`, `R4` y `R5`
4. Abrir `http://127.0.0.1:8080/web/dashboard`
5. Ejecutar `traffic_client_app`
6. Verificar routers, topologia, rutas, forwarding y metricas en la web

Como verificar registros:

- routers registrados: `Routers`
- enlaces y costos: `Topology`
- rutas Dijkstra: `Routes`
- reglas distribuidas: `Forwarding`
- heartbeat y metricas: `Metrics`
- eventos y alertas: `Events`

## Flujo

1. El Controller inicia TCP y REST.
2. Cada Router se registra automaticamente con interfaces y vecinos.
3. El Controller construye la topologia global.
4. El Controller ejecuta Dijkstra.
5. El Controller genera `routes` y `forwarding_rules`.
6. El Controller distribuye reglas a cada Router por TCP.
7. Cada Router instala reglas en memoria.
8. Los Routers hacen forwarding real por UDP.
9. Los Routers reportan estado y logs al Controller.
10. Monitoring consulta solo al Controller.

## Validacion esperada

- 5 routers en mesh
- Dijkstra centralizado en el Controller
- Routers sin MySQL
- Persistencia total en `controller_db`
- Forwarding UDP real
- Configuracion separada por app
