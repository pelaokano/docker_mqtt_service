# RL MQTT Service — Deployment Guide

IEEE 118-bus + HVDC SAC agent deployment via Docker and MQTT.

**Machine A** monitors a folder for new `.raw` files and sends them via MQTT.  
**Machine B** receives the files, runs the SAC agent, and saves results to disk.

---

## Prerequisites

- Docker Desktop installed and running
- Python 3.10+ (only needed for the statistics script)
- Both machines on the same network (local or VPN)

---

## Folder Structure

```
docker_mqtt_service/
├── machine_a/          ← Watcher container (sender)
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── requirements.txt
│   ├── .env
│   └── src/
├── machine_b/          ← Receiver + Processor + Broker containers
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── requirements.txt
│   ├── .env
│   ├── mosquitto/
│   │   ├── mosquitto.conf
│   │   └── passwd
│   └── src/
├── project_deps/       ← Model dependencies (copied into machine_b image)
└── estadisticas_resultados.py
```

---

## Deployment — Same Machine (Testing)

### Step 1 — Create host folders

```powershell
New-Item -ItemType Directory -Force "C:\RL_data\input_raw"
New-Item -ItemType Directory -Force "C:\RL_data\output"
```

### Step 2 — Create the shared Docker network

```powershell
docker network create rl_mqtt_net
```

### Step 3 — Start Machine B (broker + receiver + processor)

```powershell
cd docker_mqtt_service\machine_b
docker compose build
docker compose up -d
```

Verify all three containers are running:

```powershell
docker compose ps
docker logs machine_b-mosquitto-1 --tail 5
docker logs machine_b-receiver-1 --tail 5
```

The receiver log should show:
```
Connected to broker. Subscribed to: rl118hvdc/raw/+/manifest
```

### Step 4 — Start Machine A (watcher)

```powershell
cd docker_mqtt_service\machine_a
docker compose build
docker compose up -d
docker logs machine_a-watcher-1 --tail 5
```

Should show:
```
Watching: /data/input (poll every 2.0s)
```

### Step 5 — Send RAW files

Copy one or more `.raw` files to:
```
C:\RL_data\input_raw\
```

Results will appear automatically in:
```
C:\RL_data\output\results\<scenario_id>\
```

Each scenario folder contains:
- `<scenario_id>_actions.json` — agent actions and episode summary
- `<scenario_id>_final.raw` — output power grid state
- `<scenario_id>_result.txt` — human-readable summary

### Step 6 — Monitor processing

```powershell
docker logs machine_a-watcher-1 -f
docker logs machine_b-processor-1 -f
```

### Step 7 — Statistics (optional)

```powershell
python estadisticas_resultados.py C:\RL_data\output\results
```

---

## Deployment — Two Separate Machines (Production)

When Machine A and Machine B are on **different physical computers**, the shared Docker network is not used. Machine A connects to Machine B's broker directly over the network.

### Machine B setup (receiver side)

Follow Steps 1–3 above. Mosquitto is already exposed on port `1883`.

Find Machine B's IP address:
```powershell
ipconfig
```

### Machine A setup (sender side)

Edit `machine_a\.env` and set `MQTT_BROKER_HOST` to Machine B's IP address:

```env
MQTT_BROKER_HOST=192.168.1.XX   ← replace with Machine B's actual IP
```

Remove the network section from `machine_a\docker-compose.yml` (not needed cross-machine):

```yaml
# networks:         ← comment out or remove
#   - rl_mqtt_net
```

Then follow Step 4 above on Machine A.

### Firewall

Open port `1883` (TCP) on Machine B's firewall:

```powershell
New-NetFirewallRule -DisplayName "Mosquitto MQTT" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow
```

---

## VPN Network Configuration

When both machines are connected via VPN (e.g., OpenVPN, WireGuard, Cisco AnyConnect):

### 1. Find the VPN IP of Machine B

On Machine B, run:
```powershell
ipconfig
```
Look for the VPN adapter (e.g., `TAP-Windows`, `WireGuard`, `Ethernet adapter VPN`) and note its IPv4 address (e.g., `10.8.0.2`).

### 2. Configure Machine A to use the VPN IP

Edit `machine_a\.env`:
```env
MQTT_BROKER_HOST=10.8.0.2    ← Machine B's VPN IP
MQTT_BROKER_PORT=1883
```

### 3. Verify connectivity from Machine A

```powershell
Test-NetConnection -ComputerName 10.8.0.2 -Port 1883
```

Should return `TcpTestSucceeded: True`.

### 4. No shared Docker network needed

When machines are separate, remove `rl_mqtt_net` references from `machine_a\docker-compose.yml`. The Docker network is only required when both containers run on the same host.

### 5. VPN firewall note

Some VPN configurations block non-standard ports. If the connection test fails, verify that port `1883` is allowed in the VPN policy or ask your network administrator.

---

## Changing Input and Output Folders

By default the application uses `C:\RL_data\input_raw\` and `C:\RL_data\output\`.  
To use different paths, edit two files on Machine A and Machine B.

### Machine A — input folder

Edit `machine_a\.env`:
```env
WATCH_FOLDER=/data/input       ← do not change (internal container path)
```

Edit `machine_a\docker-compose.yml`, change the volume bind mount:
```yaml
volumes:
  - C:/MY_CUSTOM_PATH/input_raw:/data/input   ← left side is the host path
```

### Machine B — output folder

Edit `machine_b\docker-compose.yml`, change the volume bind mount for both `receiver` and `processor`:
```yaml
volumes:
  - C:/MY_CUSTOM_PATH/output:/data/output    ← left side is the host path
```

The internal paths (`/data/input`, `/data/output`) must stay as they are — only the host path on the left side of `:` changes.

After any change to docker-compose.yml, restart the affected machine:
```powershell
docker compose down
docker compose up -d
```

---

## Credentials

| Parameter       | Value       |
|----------------|-------------|
| MQTT Username   | scada_user  |
| MQTT Password   | scada_pass  |
| MQTT Port       | 1883        |
| Input folder    | C:\RL_data\input_raw\ |
| Output folder   | C:\RL_data\output\    |

---

## Full Reset

To stop and remove everything:

```powershell
cd docker_mqtt_service\machine_b
docker compose down --volumes --rmi all

cd docker_mqtt_service\machine_a
docker compose down --rmi all

docker network rm rl_mqtt_net
docker volume prune -f
docker system prune -f
```
