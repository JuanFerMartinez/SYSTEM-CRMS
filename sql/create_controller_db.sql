CREATE DATABASE IF NOT EXISTS crms_controller;
USE crms_controller;

CREATE TABLE IF NOT EXISTS routers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    ip_address VARCHAR(45) NOT NULL,
    management_ip VARCHAR(45) NOT NULL,
    udp_host VARCHAR(45) NOT NULL,
    udp_port INT NOT NULL,
    status ENUM('up','down') NOT NULL,
    last_seen DATETIME NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS router_interfaces (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    ip_address VARCHAR(45) NOT NULL,
    subnet VARCHAR(45) NOT NULL,
    interface_name VARCHAR(50) NOT NULL,
    interface_type VARCHAR(20) NOT NULL,
    is_active TINYINT(1) NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_router_interfaces_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS neighbors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    interface_id INT NULL,
    interface_name VARCHAR(50) NOT NULL,
    neighbor_router_name VARCHAR(100) NOT NULL,
    neighbor_ip VARCHAR(45) NOT NULL,
    udp_host VARCHAR(45) NOT NULL,
    udp_port INT NOT NULL,
    cost INT NOT NULL,
    status ENUM('up','down') NOT NULL,
    last_hello DATETIME NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_neighbors_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE,
    CONSTRAINT fk_neighbors_interface FOREIGN KEY (interface_id) REFERENCES router_interfaces(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS links (
    id INT AUTO_INCREMENT PRIMARY KEY,
    source_router_id INT NOT NULL,
    source_interface_id INT NULL,
    target_router_id INT NULL,
    target_interface_id INT NULL,
    cost INT NOT NULL,
    status ENUM('up','down') NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_links_source_router FOREIGN KEY (source_router_id) REFERENCES routers(id) ON DELETE CASCADE,
    CONSTRAINT fk_links_source_interface FOREIGN KEY (source_interface_id) REFERENCES router_interfaces(id) ON DELETE SET NULL,
    CONSTRAINT fk_links_target_router FOREIGN KEY (target_router_id) REFERENCES routers(id) ON DELETE SET NULL,
    CONSTRAINT fk_links_target_interface FOREIGN KEY (target_interface_id) REFERENCES router_interfaces(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS routes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    source_router_id INT NOT NULL,
    destination_router_id INT NOT NULL,
    path TEXT NOT NULL,
    cost INT NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_routes_source_router FOREIGN KEY (source_router_id) REFERENCES routers(id) ON DELETE CASCADE,
    CONSTRAINT fk_routes_destination_router FOREIGN KEY (destination_router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forwarding_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    destination VARCHAR(45) NOT NULL,
    next_hop VARCHAR(45) NOT NULL,
    interface_id INT NOT NULL,
    metric INT NOT NULL,
    created_at DATETIME NOT NULL,
    is_active TINYINT(1) NOT NULL,
    CONSTRAINT fk_forwarding_rules_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE,
    CONSTRAINT fk_forwarding_rules_interface FOREIGN KEY (interface_id) REFERENCES router_interfaces(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS router_status (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    cpu_usage DECIMAL(5,2) NOT NULL,
    memory_usage DECIMAL(5,2) NOT NULL,
    latency_ms INT NOT NULL,
    packet_loss DECIMAL(5,2) NOT NULL,
    timestamp DATETIME NOT NULL,
    CONSTRAINT fk_router_status_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    type VARCHAR(50) NOT NULL,
    severity ENUM('info','warning','error') NOT NULL,
    message TEXT NOT NULL,
    router_id INT NULL,
    created_at DATETIME NOT NULL,
    is_resolved TINYINT(1) NOT NULL,
    CONSTRAINT fk_events_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    event_id INT NOT NULL,
    message TEXT NOT NULL,
    acknowledged TINYINT(1) NOT NULL,
    created_at DATETIME NOT NULL,
    ack_at DATETIME NULL,
    CONSTRAINT fk_alerts_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS policies (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT NOT NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS topology_snapshots (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS controller_sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    controller_ip VARCHAR(45) NOT NULL,
    controller_port INT NOT NULL,
    session_token VARCHAR(255) NULL,
    connected_at DATETIME NOT NULL,
    last_seen DATETIME NOT NULL,
    status ENUM('active','closed') NOT NULL,
    CONSTRAINT fk_controller_sessions_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS local_metrics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    session_token VARCHAR(255) NULL,
    cpu_usage DECIMAL(5,2) NOT NULL,
    memory_usage DECIMAL(5,2) NOT NULL,
    latency_ms INT NOT NULL,
    packet_loss DECIMAL(5,2) NOT NULL,
    timestamp DATETIME NOT NULL,
    CONSTRAINT fk_local_metrics_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS packet_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    src_ip VARCHAR(45) NOT NULL,
    dst_ip VARCHAR(45) NOT NULL,
    protocol ENUM('UDP','Other') NOT NULL,
    size_bytes INT NOT NULL,
    in_interface_name VARCHAR(50) NULL,
    out_interface_name VARCHAR(50) NULL,
    result ENUM('forwarded','dropped') NOT NULL,
    timestamp DATETIME NOT NULL,
    CONSTRAINT fk_packet_log_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS routing_table (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    destination VARCHAR(45) NOT NULL,
    prefix_length INT NOT NULL,
    next_hop VARCHAR(45) NOT NULL,
    metric INT NOT NULL,
    source ENUM('controller','static') NOT NULL,
    installed_at DATETIME NOT NULL,
    is_active TINYINT(1) NOT NULL,
    CONSTRAINT fk_routing_table_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forwarding_table (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    destination VARCHAR(45) NOT NULL,
    prefix_length INT NOT NULL,
    next_hop VARCHAR(45) NOT NULL,
    interface_name VARCHAR(50) NOT NULL,
    action ENUM('forward','drop') NOT NULL,
    installed_at DATETIME NOT NULL,
    is_active TINYINT(1) NOT NULL,
    CONSTRAINT fk_forwarding_table_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS received_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    rule_id_controller VARCHAR(100) NOT NULL,
    type ENUM('route','rule') NOT NULL,
    payload JSON NOT NULL,
    received_at DATETIME NOT NULL,
    installed TINYINT(1) NOT NULL,
    CONSTRAINT fk_received_rules_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS status_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    router_id INT NOT NULL,
    status ENUM('up','down') NOT NULL,
    message TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    CONSTRAINT fk_status_log_router FOREIGN KEY (router_id) REFERENCES routers(id) ON DELETE CASCADE
);
