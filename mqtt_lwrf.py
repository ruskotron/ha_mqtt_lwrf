#!/usr/bin/env python3

CONFIG_YAML = '/etc/ha_mqtt_lwrf/configuration.yaml'

import json
from ha_mqtt_discoverable import Settings, DeviceInfo
from ha_mqtt_discoverable.sensors import Light, LightInfo
from paho.mqtt.client import Client, MQTTMessage

import yaml
from yaml import load, dump
import yaml_include
from pathlib import Path
from dataclasses import dataclass
from sys import argv

from lwrf.v1.hub import Hub
from lwrf.v1.light import Light as LwrfLightImpl

debug = print

j_pretty = json.dumps

@dataclass
class LwrfLight:
    code: tuple
    name: str
    norm: str

    def dimmable(self):

        return self.code not in [
            ('R9', 'D1')
        ]

delete_mode = False
config_file = CONFIG_FILE

while argv:
    arg = argv.pop()
    if '--delete' == arg:
        delete_mode = True
    else:
        config_file = arg
        break

cy_path = Path(config_yaml)

# add some custom tags
yaml.add_constructor("!include", yaml_include.Constructor(base_dir=cy_path.parent))
yaml.add_constructor("!secret", lambda x, s: f'sEcRet (#{s}) #{s}')

try:
    from yaml import CLoader as Loader, CDumper as Dumper
except ImportError:
    from yaml import Loader, Dumper

data = load(cy_path.read_text(), Loader=Loader)

lightwave_data = data['lightwave']

lightwave_host, lw_lights_raw=lightwave_data.values()

my_hub = Hub(lightwave_host, 9760)
my_hub.link_hub()

def norm_name(name):

    return name.lower().replace(' ', '_').replace('.', '_')

def split_code(code_s):

    import re

    room_id, device_id = re.match(r'(R\d+)(D\d+)', code_s).groups()

    return room_id, device_id

lw_lights = [LwrfLight(split_code(code), name, norm_name(name)) for code, name in [
    (n, lw_lights_raw[n].get('name')) for n in lw_lights_raw]
]

print(f'Lightwave Host: {lightwave_host}')
print(f'Configuring {len(lw_lights)} Lights')

# Configure the required parameters for the MQTT broker
mqtt_settings = Settings.MQTT(host="localhost")

VERSION_CODE = 'lwrf-C'

device_info = DeviceInfo(
    name="RR LWRF/MQTT Adapter",
    manufacturer="RR",
    sw_version='0.1',
    hw_version='rpi-4',
    identifiers=[
        f'{VERSION_CODE}-mqtt-adapter-01'
    ],
    via_device='MQTT'
)

def configure_light(lw_light):

    # Information about the light
    light_info = LightInfo(
        name=lw_light.name,
        object_id=lw_light.norm,
        brightness=lw_light.dimmable(),
        unique_id=f'{VERSION_CODE}-{lw_light.code}',
        device=device_info
        # color_mode=False,
        # supported_color_modes=[],
        # effect=False,
        # effect_list=[])
        )

    settings = Settings(mqtt=mqtt_settings, entity=light_info)

    lamp = LwrfLightImpl(my_hub, room_id=lw_light.code, device_id=lw_light.code)

    # To receive state commands from HA, define a callback function:
    def my_callback(client: Client, user_data, message: MQTTMessage):

        # Make sure received payload is JSON
        try:
            payload = json.loads(message.payload.decode())
        except ValueError:
            print("Ony JSON schema is supported for light entities!")
            return

        print('x', user_data, payload, 'x')
            
        # Parse received dictionary
        if "brightness" in payload:

            lwrf_brightness = 1 + (int(payload["brightness"]) >> 3)
            print('y', lwrf_brightness)
            lamp.change_state('DIM', lwrf_brightness)
            my_light.brightness(payload["brightness"])

        elif "state" in payload:

            p_state = payload["state"]

            if p_state == "ON":
                lamp.change_state('ON')
                my_light.on()
            elif p_state == "OFF":
                lamp.change_state('OFF')
                my_light.off()
            else:
                print("Unknown state", p_state)
        else:
            print("Unknown payload", payload)

    # Instantiate the light
    my_light = Light(settings, my_callback, n.code)

    # Set the initial state of the light, which also makes it discoverable
    my_light.off()

for n in lw_lights:
    debug(f'Configuring: {n}')
    configure_light(n)

import time

while True:
    print('polling')
    time.sleep(60)


