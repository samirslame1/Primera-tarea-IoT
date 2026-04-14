import uasyncio as asyncio
import ujson
import dht, machine
import network
import ubinascii
from mqtt_as import MQTTClient
from mqtt_local import config

# ── Hardware ──────────────────────────────────────────────────────────────────
d = dht.DHT22(machine.Pin(15))
relay_pin = machine.Pin(16, machine.Pin.OUT, value=1)
led_pin = machine.Pin('LED', machine.Pin.OUT, value=0)

# ── Device ID (MAC sin separadores) ──────────────────────────────────────────
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
ID = ubinascii.hexlify(wlan.config("mac")).decode()
print("Device ID:", ID)

# ── Parámetros no volátiles (JSON en flash) ───────────────────────────────────
PARAMS_FILE = "params.json"
DEFAULTS = {'setpoint': '25.0', 'periodo': '20', 'modo': 'manual', 'rele': '1'}

def load_params():
    p = {k: v for k, v in DEFAULTS.items()}
    try:
        with open(PARAMS_FILE, 'r') as f:
            stored = ujson.load(f)
        for k, v in stored.items():
            p[k] = v
    except OSError:
        pass
    return p

def save_param(key, value):
    params[key] = value
    with open(PARAMS_FILE, 'w') as f:
        ujson.dump(params, f)

params = load_params()
print("Params:", params)

# ── Estado en memoria ─────────────────────────────────────────────────────────
state = {'temperatura': 0.0, 'humedad': 0.0}
blink_event = asyncio.Event()

# ── Tópicos ───────────────────────────────────────────────────────────────────
TOPICS = [
    f'{ID}/setpoint',
    f'{ID}/periodo',
    f'{ID}/destello',
    f'{ID}/modo',
    f'{ID}/rele',
]

# ── Tareas ────────────────────────────────────────────────────────────────────
async def connection_task(client):
    """Re-suscribe a los tópicos cada vez que se (re)conecta al broker."""
    while True:
        await client.up.wait()
        client.up.clear()
        for t in TOPICS:
            await client.subscribe(t, 1)
        print("Suscripto a", TOPICS)

async def messages_task(client):
    """Procesa mensajes entrantes desde la queue (patrón evento)."""
    async for topic, msg, retained in client.queue:
        try:
            t = topic.decode()
            m = msg.decode().strip()
            suffix = t.split('/')[-1]
            print("MSG recibido | topico:", t, "| valor:", m, "| sufijo:", suffix)

            if suffix == 'setpoint':
                try:
                    params['setpoint'] = str(float(m))
                    save_param('setpoint', params['setpoint'])
                    print("setpoint actualizado:", params['setpoint'])
                except ValueError:
                    print("setpoint invalido:", m)

            elif suffix == 'periodo':
                try:
                    params['periodo'] = str(max(1, int(m)))
                    save_param('periodo', params['periodo'])
                    print("periodo actualizado:", params['periodo'])
                except ValueError:
                    print("periodo invalido:", m)

            elif suffix == 'modo':
                if m in ('auto', 'manual'):
                    params['modo'] = m
                    save_param('modo', params['modo'])
                    print("modo actualizado:", params['modo'])
                else:
                    print("modo invalido:", m)

            elif suffix == 'rele':
                if params['modo'] == 'manual':
                    val = '1' if m in ('1', 'on', 'ON', 'true', 'True') else '0'
                    params['rele'] = val
                    save_param('rele', params['rele'])
                    relay_pin(int(val))
                    print("rele:", val)
                else:
                    print("rele ignorado (modo auto)")

            elif suffix == 'destello':
                print("destello recibido, activando blink_event")
                blink_event.set()

            else:
                print("sufijo desconocido:", suffix)

        except Exception as e:
            print("ERROR en messages_task:", e)

async def publish_task(client):
    """Publica JSON con todos los parámetros periódicamente."""
    while True:
        try:
            d.measure()
            state['temperatura'] = d.temperature()
            state['humedad'] = d.humidity()
        except OSError:
            print("Error leyendo sensor")

        payload = ujson.dumps({
            'temperatura': state['temperatura'],
            'humedad':     state['humedad'],
            'setpoint':    float(params['setpoint']),
            'periodo':     int(params['periodo']),
            'modo':        params['modo'],
        })
        try:
            await client.publish(ID, payload, qos=1)
        except Exception as e:
            print("Error publish:", e)

        await asyncio.sleep(int(params['periodo']))

async def relay_task():
    """Modo automático: activa el relé si temperatura > setpoint."""
    while True:
        if params['modo'] == 'auto':
            on = state['temperatura'] > float(params['setpoint'])
            relay_pin(0 if on else 1)
        await asyncio.sleep(1)

async def blink_task():
    """Destella el LED ~5 s al recibir la orden 'destello'."""
    while True:
        await blink_event.wait()
        blink_event.clear()
        print("blink_task: iniciando destello")
        for i in range(10):
            led_pin(1)
            await asyncio.sleep_ms(250)
            led_pin(0)
            await asyncio.sleep_ms(250)
        print("blink_task: destello terminado")

async def main(client):
    # Restaurar estado del relé desde flash
    if params['modo'] == 'manual':
        relay_pin(int(params['rele']))

    await client.connect()
    asyncio.create_task(connection_task(client))
    asyncio.create_task(messages_task(client))
    asyncio.create_task(relay_task())
    asyncio.create_task(blink_task())
    await publish_task(client)

# ── Configuración MQTT ────────────────────────────────────────────────────────
config['queue_len'] = 20   # habilita modo evento (client.up / client.queue)
config['ssl'] = True

MQTTClient.DEBUG = True
client = MQTTClient(config)
try:
    asyncio.run(main(client))
finally:
    client.close()
    asyncio.new_event_loop()
