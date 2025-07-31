#!/usr/bin/env python3

CONFIG_YAML = '/etc/ha_mqtt_lwrf/configuration.yaml'

DEVICE_ID = 'mqtt-lwrf:B'
VERSION = '0.1-SNAPSHOT'

import json
from ha_mqtt_discoverable import Settings, DeviceInfo
from ha_mqtt_discoverable.sensors import Light, LightInfo
from paho.mqtt.client import Client, MQTTMessage

import yaml
import yaml_include

from pathlib import Path
from dataclasses import dataclass
from sys import argv

from lwrf.v1.hub import Hub
from lwrf.v1.light import Light as LwrfLightImpl

import argparse
import logging

j_pretty = lambda o: json.dumps(o, indent=2)

@dataclass
class LwrfLight:
    code: tuple
    name: str
    norm: str
    dimmable: bool = True

class Config:

    delete_mode = False
    config_yaml = CONFIG_YAML

    mqtt_host = 'localhost'

    def __init__(self):

        parser = argparse.ArgumentParser(
            description='HA-MQTT-LWRF Bridge Configuration')

        parser.add_argument('config', nargs='?',
                            help='Configuration file path')
        parser.add_argument('--delete', action='store_true',
                            help='Delete MQTT configurations')
        parser.add_argument('--test', action='store_true',
                            help='Test configuration and exit')
        parser.add_argument('--verbose', '-v', action='store_true',
                            help='Verbose output')

        args = parser.parse_args()

        # Setup logging
        log_level = logging.DEBUG if args.verbose else logging.INFO
        logging.basicConfig(
            level=log_level,
#            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            format='%(name)-9s %(message)s'
        )

        # Suppress noisy third-party modules
        logging.getLogger('ha_mqtt_discoverable').setLevel(logging.WARNING)

        logger = logging.getLogger('CONFIG')

        self.delete_mode = args.delete
        self.config_yaml = args.config or CONFIG_YAML

        logger.debug('delete %s', self.delete_mode)
        logger.debug('config yaml %s', self.config_yaml)

        cy_path = Path(self.config_yaml)

        data = yaml.load(cy_path.read_text(), Loader=yaml.Loader)

        lightwave_data = data['lightwave']

        self.lightwave_host, self.lw_lights_raw = (lightwave_data['host'],
                                                   lightwave_data['lights'])

        self.mqtt_host = lightwave_data.get('mqtt_host', self.mqtt_host)

        logger.debug('MQTT Host: %s', self.mqtt_host)
        logger.debug(f'Lightwave Host: %s', self.lightwave_host)

        # Configure the required parameters for the MQTT broker
        self.mqtt_settings = Settings.MQTT(host=self.mqtt_host)

def main():

    conf = Config()
    configure(conf)

    if not conf.delete_mode:
        serve()
    else:
        import time
        # TODO wait for final transaction to clear
        time.sleep(1)

def norm_name(name):

    return name.lower().replace(' ', '_').replace('.', '_')

def split_code(code_s):

    import re

    room_id, device_id = re.match(r'(R\d+)(D\d+)', code_s).groups()

    return room_id, device_id

def configure_light(my_hub, conf, lw_light, device_info):

    # Information about the light
    light_info = LightInfo(
        name=lw_light.name,
        object_id=lw_light.norm,
        brightness=lw_light.dimmable,
        unique_id=f'{DEVICE_ID}-{lw_light.code}',
        device=device_info
        # color_mode=False,
        # supported_color_modes=[],
        # effect=False,
        # effect_list=[])
    )

    settings = Settings(mqtt=conf.mqtt_settings, entity=light_info)

    lamp = LwrfLightImpl(my_hub,
                         room_id=lw_light.code[0],
                         device_id=lw_light.code[1])

    # To receive state commands from HA, define a callback function:
    def my_callback(client: Client, user_data, message: MQTTMessage):

        logger = logging.getLogger('LWRF')

        # Make sure received payload is JSON
        try:
            payload = json.loads(message.payload.decode())
        except ValueError:
            logger.error("Ony JSON schema is supported for light entities!")
            return

        logger.debug('%s received %s', user_data, payload)

        # Parse received dictionary
        if "brightness" in payload:

            lwrf_brightness = 1 + (int(payload["brightness"]) >> 3)
            logger.debug('brightness %s', lwrf_brightness)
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
                logger.warn("Unknown state", p_state)
        else:
            logger.warn("Unknown payload", payload)

    # Instantiate the light

    if conf.delete_mode:
        my_light = Light(settings, None, lw_light.name)
        my_light.delete()

    else:
        # Set the initial state of the light, which also makes it discoverable
        my_light = Light(settings, my_callback, lw_light.name)
        my_light.write_config()

def configure(conf:Config):

    logger = logging.getLogger('CONFIGURE')

    my_hub = Hub(conf.lightwave_host, 9760)
    my_hub.link_hub()

    device_info = DeviceInfo(
        name="MQTT Lightwave RF",
        manufacturer="RR",
        sw_version=VERSION,
        model='MQTT to Lightwave RF Bridge',
        suggested_area='Control Plane',
        #    hw_version='rpi-4',
        identifiers=[
            f'{DEVICE_ID}-{VERSION}'
        ]
#        via_device='MQTT'
    )

    lw_lights = [LwrfLight(split_code(code), name, norm_name(name), dimmable) for code, name, dimmable in [
        (k, v.get('name'), v.get('dimmable', True)) for k, v in conf.lw_lights_raw.items()]
    ]

    logger.info(f'Configuring %s Lights', len(lw_lights))

    for n in lw_lights:
        logger.debug('Configuring %s', n)
        configure_light(my_hub, conf, n, device_info)

def serve():

    import time

    logger = logging.getLogger('SERVE')

    while True:
        logger.debug('polling')
        time.sleep(60)

if __name__ == '__main__':
    main()

