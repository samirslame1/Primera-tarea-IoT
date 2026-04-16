# Termostato con Raspberry Pi Pico W

Termostato implementado en MicroPython con sensor DHT22 y relé. Se comunica por MQTT sobre TLS y puede operar en modo manual o automático.

---

## Hardware

| Componente | Pin |
|------------|-----|
| DHT22 | GP15 |
| Relé | GP16 |
| LED onboard | LED |

---

## Funcionalidades

### Modos de operación

**Automático:** el relé se activa cuando la temperatura supera el setpoint configurado.

**Manual:** el relé se controla directamente mediante MQTT.

### Publicación periódica

Cada `periodo` segundos publica en el tópico `{ID}` un JSON con el estado completo del dispositivo:

```json
{
  "temperatura": 23.5,
  "humedad": 60.0,
  "setpoint": 25.0,
  "periodo": 20,
  "modo": "manual"
}
```

### Suscripciones

| Tópico | Descripción |
|--------|-------------|
| `{ID}/setpoint` | Cambia la temperatura objetivo (ej: `25.5`) |
| `{ID}/periodo` | Cambia el intervalo de publicación en segundos |
| `{ID}/modo` | Cambia el modo: `auto` o `manual` |
| `{ID}/rele` | Controla el relé en modo manual: `1`, `on`, `true` o `0`, `off`, `false` |
| `{ID}/destello` | Hace destellar el LED por ~5 segundos |

El ID del dispositivo es la dirección MAC sin separadores, por ejemplo: `2462abcd1234`.

### Persistencia

Los parámetros `setpoint`, `periodo`, `modo` y `rele` se guardan en la flash del dispositivo (`params.json`). Al reiniciar, se restauran automáticamente los últimos valores configurados, incluyendo el estado del relé en modo manual.

---

## Implementación

- **MicroPython** con `uasyncio` para concurrencia sin hilos
- **mqtt_as** con el patrón basado en eventos (`client.queue`, `client.up`), sin callbacks
- Comunicación **MQTTS** (MQTT sobre TLS, puerto 8883)
- El ID del dispositivo se genera a partir de la MAC address via `ubinascii`

### Tareas asyncio

| Tarea | Función |
|-------|---------|
| `connection_task` | Se resuscribe a los tópicos en cada reconexión |
| `messages_task` | Procesa los mensajes entrantes desde `client.queue` |
| `publish_task` | Lee el DHT22 y publica el JSON periódicamente |
| `relay_task` | Controla el relé en modo automático (evalúa cada 1s) |
| `blink_task` | Espera el evento `destello` y parpadea el LED |

---

## Configuración

Editar `settings.py` con los datos de la red y el broker:

```python
SSID = "nombre_de_la_red"
password = "contraseña"
BROKER = "direccion.del.broker"
```

---

## Archivos

```
main.py         logica principal
boot.py         se ejecuta al arrancar
settings.py     configuracion de red y broker
lib/
  mqtt_as.py    cliente mqtt asincrono
  mqtt_local.py configuracion del cliente mqtt
params.json     parametros persistentes (se crea automaticamente)
```
