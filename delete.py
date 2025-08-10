
import paho.mqtt.client as mqtt

import json

DEBUG = False

debug = print if DEBUG else lambda *x: None
info = print
warn = print
error = print

j_pretty = lambda o: json.dumps(o, indent=2)

def on_connect(mqttc, obj, flags, reason_code, properties=None):
    debug("reason_code: " + str(reason_code))

def on_message(mqttc, obj, msg):

    if msg.retain == 0:
        debug('none: ' + msg.topic)
        return

    info(msg.topic + " " + str(msg.qos)) #  + " " + str(msg.payload

    mqttc.publish(msg.topic, None, 1, True)

def on_subscribe(mqttc, obj, mid, reason_code_list, properties=None):
    info("Subscribed: " + str(mid) + " " + str(reason_code_list))

def on_log(mqttc, obj, level, string):
    info(string)

def do_delete(broker_host):

    info('connecting for delete', broker_host)
    mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def filter_on_msg(c, o, msg):

#        if msg.topic.split('/')[2] != selector:
#            debug(f'skipping {msg.topic}')
#            return

        on_message(c, o, msg)

    mqttc.on_message = filter_on_msg
    mqttc.on_connect = on_connect
    mqttc.on_subscribe = on_subscribe
    # Uncomment to enable debug messages
    # mqttc.on_log = on_log
    mqttc.connect(broker_host, 1883, 60)
    info('connected')
    mqttc.subscribe("homeassistant/light/#")
    mqttc.subscribe("hmd/light/#")
    debug('subscribed')

    # todo: until
    mqttc.loop_start()
    debug('looping')

    import time
    time.sleep(2)
    info('disconnect')
    mqttc.disconnect()
    time.sleep(1)
    debug('done')


do_delete('localhost')

