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
import time

j_pretty = lambda o: json.dumps(o, indent=2)

@dataclass
class LwrfLight:
    code: tuple
    name: str
    norm: str
    dimmable: bool = True

    def __post_init__(self):
        """Initialize after dataclass creation"""
        self.lamp = None
        self.my_light = None

    def configure(self, ctx):
        """Configure this light for MQTT discovery"""
        logger = logging.getLogger('LIGHT')

        # Information about the light
        light_info = LightInfo(
            name=self.name,
            object_id=self.norm,
            brightness=self.dimmable,
            unique_id=f'{DEVICE_ID}-{self.code}',
            device=ctx.device_info
            # color_mode=False,
            # supported_color_modes=[],
            # effect=False,
            # effect_list=[])
        )

        settings = Settings(mqtt=ctx.mqtt_settings, entity=light_info)

        self.lamp = LwrfLightImpl(ctx.my_hub,
                         room_id=self.code[0],
                         device_id=self.code[1])

        if ctx.delete_mode:
            logger.info('Deleting: %s', self.name)
            my_light = Light(settings, None, self.name)
            my_light.delete()

        else:
            logger.info('Adding: %s (%s)', self.name,
                        'dimmable' if self.dimmable else 'on/off')
            my_light = Light(settings, self.mqtt_callback, self.name)
            my_light.write_config()

            self.my_light = my_light

    # To receive state commands from HA, define a callback function:
    def mqtt_callback(self, client: Client, user_data, message: MQTTMessage):

        logger = logging.getLogger('LWRF')

        # Make sure received payload is JSON
        try:
            payload = json.loads(message.payload.decode())
        except ValueError:
            logger.error("Ony JSON schema is supported for light entities!")
            return

        logger.info('%s received %s', user_data, payload)

        # Parse received dictionary
        if "brightness" in payload:

            lwrf_brightness = 1 + (int(payload["brightness"]) >> 3)
            logger.debug('brightness %s', lwrf_brightness)
            self.lamp.change_state('DIM', lwrf_brightness)
            self.my_light.brightness(payload["brightness"])

        elif "state" in payload:

            p_state = payload["state"]

            if p_state == "ON":
                self.lamp.change_state('ON')
                self.my_light.on()

            elif p_state == "OFF":
                self.lamp.change_state('OFF')
                self.my_light.off()

            else:
                logger.warn("Unknown state", p_state)

        else:
            logger.warn("Unknown payload", payload)

    @classmethod
    def from_config(cls, code: str, config: dict):
        """Create LwrfLight from configuration entry"""

        name = config.get('name', code)
        dimmable = config.get('dimmable', True)

        return cls(
            code=split_code(code),
            name=name,
            norm=norm_name(name),
            dimmable=dimmable
        )


class Context:
    """Application context and configuration"""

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

        self.logger = logging.getLogger('CONTEXT')

        self.delete_mode = args.delete
        self.config_yaml = args.config or CONFIG_YAML

        self.logger.debug('delete %s', self.delete_mode)
        self.logger.debug('config yaml %s', self.config_yaml)

        cy_path = Path(self.config_yaml)

        data = yaml.load(cy_path.read_text(), Loader=yaml.Loader)

        lightwave_data = data['lightwave']

        self.lightwave_host, self.lw_lights_cfg = (lightwave_data['host'],
                                                   lightwave_data['lights'])

        self.mqtt_host = lightwave_data.get('mqtt_host', self.mqtt_host)

        self.logger.debug('MQTT Host: %s', self.mqtt_host)
        self.logger.debug(f'Lightwave Host: %s', self.lightwave_host)

        # Configure the required parameters for the MQTT broker
        self.mqtt_settings = Settings.MQTT(host=self.mqtt_host)

    def connect(self):

        self.my_hub = Hub(self.lightwave_host, 9760)
        self.my_hub.link_hub()

        self.device_info = DeviceInfo(
            name="MQTT Lightwave RF",
            manufacturer="RR",
            sw_version=VERSION,
            model='MQTT to Lightwave RF Bridge',
            suggested_area='Control Plane',
            # hw_version='rpi-4',
            identifiers=[
                f'{DEVICE_ID}-{VERSION}'
            ]
            # via_device='MQTT'
        )

    def config(self):

        lw_lights = [LwrfLight.from_config(code, cfg)
                     for code, cfg in self.lw_lights_cfg.items()]

        self.logger.info(f'Configuring %s Lights', len(lw_lights))

        for n in lw_lights:
            self.logger.debug('Configuring %s', n)
            n.configure(self)


def main():

    ctx = Context()

    logger = logging.getLogger('MAIN')

    ctx.connect()
    ctx.config()

    if not ctx.delete_mode:
        while True:
            logger.debug('polling')
            time.sleep(60)

    else:
        # TODO wait for final transaction to clear
        time.sleep(1)

def norm_name(name):

    return name.lower().replace(' ', '_').replace('.', '_')

def split_code(code_s):

    import re

    room_id, device_id = re.match(r'(R\d+)(D\d+)', code_s).groups()

    return room_id, device_id

if __name__ == '__main__':
    main()

