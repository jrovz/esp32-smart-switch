#!/usr/bin/env python3
"""
Simulador de la estación central para probar el interruptor sin la placa ESP32-P4.

Habla el protocolo plc/v1 (docs/protocolo.md del repo esp32-estacion-central) contra un
broker Mosquitto en el PC. Requisitos:

    sudo apt install mosquitto            # broker
    pip install "paho-mqtt>=2"            # cliente para este script
    mosquitto -c tools/mosquitto-dev.conf # broker de desarrollo, sin autenticación

Para que el interruptor encuentre el broker por mDNS, anúncialo como la central:

    avahi-publish -s plc-central _mqtt._tcp 1883 role=plc-central

(o escribe mqtt://<IP del PC>:1883 en "Broker MQTT fijo" de la red de configuración).

Uso:
    python3 tools/sim_central.py monitor
    python3 tools/sim_central.py adopt a1b2c3d4e5f6 --name Sala --room sala
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 set on
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 toggle
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 identify 10
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 reboot
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 unadopt
    python3 tools/sim_central.py cmd a1b2c3d4e5f6 raw '{"cid":"x1","op":"explotar"}'

Nota: el broker de desarrollo acepta cualquier usuario, así que NO comprueba el token como lo
hará la central real; sirve para probar el flujo, no la seguridad.
"""
from __future__ import annotations

import argparse
import json
import queue
import secrets
import sys
import time

try:
    import paho.mqtt.client as mqtt
except ImportError:
    sys.exit('Falta paho-mqtt: pip install "paho-mqtt>=2"')

PREFIX = "plc/v1"


def connect(host: str, port: int) -> tuple[mqtt.Client, queue.Queue]:
    inbox: queue.Queue = queue.Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim-central-{secrets.token_hex(3)}")
    client.username_pw_set("central", "central")
    client.on_message = lambda c, u, msg: inbox.put((msg.topic, msg.payload.decode(errors="replace"), msg.retain))
    try:
        client.connect(host, port, keepalive=30)
    except OSError as e:
        sys.exit(f"No se pudo conectar al broker {host}:{port} ({e}). ¿Está corriendo mosquitto -c tools/mosquitto-dev.conf?")
    client.loop_start()
    return client, inbox


def wait_for(inbox: queue.Queue, topic: str, timeout: float, match=None):
    """Espera un mensaje en `topic` que cumpla `match(payload_dict)`. Devuelve el dict o None."""
    deadline = time.monotonic() + timeout
    while (left := deadline - time.monotonic()) > 0:
        try:
            t, payload, _ = inbox.get(timeout=left)
        except queue.Empty:
            break
        if t != topic:
            continue
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            print(f"  JSON inválido en {t}: {payload!r}")
            continue
        if match is None or match(data):
            return data
    return None


def cmd_monitor(args) -> int:
    client, inbox = connect(args.host, args.port)
    client.subscribe(f"{PREFIX}/#", qos=1)
    print(f"Escuchando {PREFIX}/# en {args.host}:{args.port} (Ctrl-C para salir)")
    try:
        while True:
            t, payload, retained = inbox.get()
            stamp = time.strftime("%H:%M:%S")
            print(f"{stamp} {'[R] ' if retained else ''}{t}  {payload}")
    except KeyboardInterrupt:
        return 0
    finally:
        client.loop_stop()
        client.disconnect()


def cmd_adopt(args) -> int:
    client, inbox = connect(args.host, args.port)
    topic = f"{PREFIX}/adopt/{args.id}"
    client.subscribe(topic, qos=1)
    time.sleep(0.5)

    print(f"1/3 Aprobando el alta de {args.id}...")
    client.publish(f"{topic}/reply", json.dumps({"op": "confirm"}), qos=1)
    print(f"2/3 Toca la tapa del interruptor (tienes {args.timeout} s)...")
    if wait_for(inbox, topic, args.timeout, lambda d: d.get("confirmed") is True) is None:
        print("    No llegó la confirmación física: alta cancelada.")
        return 1

    token = secrets.token_hex(16)
    reply = {"op": "credentials", "token": token, "name": args.name, "room": args.room}
    client.publish(f"{topic}/reply", json.dumps(reply), qos=1)
    print("3/3 Credenciales enviadas. El interruptor se reconectará con su id como usuario.")
    print(f"    token = {token}")
    print("    (guárdalo si luego activas autenticación en el broker de pruebas)")

    status = f"{PREFIX}/dev/{args.id}/status"
    client.subscribe(status, qos=1)
    if wait_for(inbox, status, 30, lambda d: d.get("online") is True):
        print("    ✔ El interruptor está en línea con alta.")
        return 0
    print("    El interruptor no apareció en línea en 30 s.")
    return 1


def build_cmd(args) -> dict:
    cid = secrets.token_hex(4)
    if args.op == "set":
        if args.value not in ("on", "off"):
            sys.exit("set necesita on u off")
        return {"cid": cid, "op": "set", "on": args.value == "on"}
    if args.op == "identify":
        return {"cid": cid, "op": "identify", "seconds": int(args.value or 10)}
    if args.op == "raw":
        return json.loads(args.value)
    return {"cid": cid, "op": args.op}


def cmd_cmd(args) -> int:
    client, inbox = connect(args.host, args.port)
    base = f"{PREFIX}/dev/{args.id}"
    client.subscribe(f"{base}/ack", qos=1)
    time.sleep(0.5)
    msg = build_cmd(args)
    client.publish(f"{base}/cmd", json.dumps(msg), qos=1)
    print(f"→ {base}/cmd  {json.dumps(msg)}")
    ack = wait_for(inbox, f"{base}/ack", 5, lambda d: d.get("cid") == msg.get("cid", ""))
    if ack is None:
        print("✘ Sin ack en 5 s (¿interruptor sin alta o desconectado?)")
        return 1
    print(f"← ack  {json.dumps(ack)}")
    return 0 if ack.get("ok") else 2


def main() -> int:
    p = argparse.ArgumentParser(description="Simulador de la estación central (protocolo plc/v1)")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=1883)
    sub = p.add_subparsers(dest="action", required=True)

    sub.add_parser("monitor", help="mostrar todos los mensajes plc/v1")

    a = sub.add_parser("adopt", help="dar de alta un interruptor")
    a.add_argument("id", help="id del interruptor (MAC en hex, 12 caracteres)")
    a.add_argument("--name", default="")
    a.add_argument("--room", default="")
    a.add_argument("--timeout", type=int, default=65)

    c = sub.add_parser("cmd", help="enviar una orden y esperar el ack")
    c.add_argument("id")
    c.add_argument("op", choices=["set", "toggle", "identify", "reboot", "unadopt", "ota", "raw"])
    c.add_argument("value", nargs="?")

    args = p.parse_args()
    return {"monitor": cmd_monitor, "adopt": cmd_adopt, "cmd": cmd_cmd}[args.action](args)


if __name__ == "__main__":
    sys.exit(main())
