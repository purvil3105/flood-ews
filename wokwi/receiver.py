"""MQTT alert subscriber demonstrating recipient routing (Engineer vs Highway Patrol).

Requires optional `paho-mqtt` (`pip install paho-mqtt`) when running live against Wokwi.
"""

from __future__ import annotations

import sys


def main() -> None:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        print("Install paho-mqtt to run live MQTT listener: pip install paho-mqtt")
        sys.exit(1)

    last_state = {"val": None}

    def on_connect(client, userdata, flags, rc, properties=None):
        print(f"Connected to broker.hivemq.com (rc={rc}). Listening on flood/bridge/# ...")
        client.subscribe("flood/bridge/#")

    def on_message(client, userdata, msg):
        payload = msg.payload.decode("utf-8", errors="replace").strip()
        if msg.topic == "flood/bridge/state" and payload != last_state["val"]:
            last_state["val"] = payload
            if payload == "1":
                print("[ALERT L1 WATCH]   -> SMS to Site Engineer: Check River Wharfe bridge readings.")
            elif payload == "2":
                print("[ALERT L2 WARNING] -> SMS to Highway Patrol + Engineer: Bridge sign CAUTION active.")
            elif payload == "3":
                print("[ALERT L3 CLOSE]   -> SMS to Highway Patrol + Engineer: Red lights & barriers CLOSED.")
            elif payload == "0":
                print("[CLEAR L0 NORMAL]  -> SMS to Site Engineer: Hysteresis cleared; ready for authorised reset.")
        elif msg.topic == "flood/bridge/fault" and payload != "OK":
            print(f"[DEVICE FAULT]     -> SMS to Site Engineer: Sensor status = {payload} (virtual fallback active).")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect("broker.hivemq.com", 1883, 60)
    client.loop_forever()


if __name__ == "__main__":
    main()
