# Energía XXI para Home Assistant

[![Versión](https://img.shields.io/github/manifest-json/v/kerojohan/energia-xxi-home-assistant?filename=custom_components%2Fenergia_xxi%2Fmanifest.json)](https://github.com/kerojohan/energia-xxi-home-assistant/releases/latest)
[![Descargas](https://img.shields.io/github/downloads/kerojohan/energia-xxi-home-assistant/total)](https://github.com/kerojohan/energia-xxi-home-assistant/releases)
[![Issues](https://img.shields.io/github/issues/kerojohan/energia-xxi-home-assistant)](https://github.com/kerojohan/energia-xxi-home-assistant/issues)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)

Integración personalizada y no oficial para importar en Home Assistant los datos disponibles en el área de cliente de [Energía XXI](https://www.energiaxxi.com/).

Permite consultar el consumo eléctrico diario registrado por la comercializadora y los importes de las facturas recientes. Los datos históricos se incorporan a las estadísticas de Home Assistant para poder representarlos y compararlos con medidores locales.

> Esta integración no proporciona consumo en tiempo real. Energía XXI publica los consumos con varios días de retraso.

## Funciones

- Configuración completa desde la interfaz de Home Assistant.
- Inicio de sesión con las credenciales del área de cliente de Energía XXI.
- Selección del contrato cuando la cuenta tiene varios contratos disponibles.
- Importación del consumo diario disponible, expresado en kWh.
- Importación de las facturas más recientes de la primera página del área de cliente, expresadas en EUR.
- Estadísticas externas de larga duración para consumo y facturación.
- Actualización automática cada 12 horas.
- Botón para solicitar una actualización manual.
- Renovación de credenciales desde Home Assistant si la sesión deja de ser válida.
- Soporte para español e inglés.
- Logotipo oficial en temas claro y oscuro.

## Requisitos

- Una instalación de Home Assistant compatible con integraciones personalizadas.
- Una cuenta activa en el área de cliente de Energía XXI.
- Al menos un contrato con datos de consumo disponibles.
- Acceso a Internet desde Home Assistant.

La integración se ha probado con Home Assistant 2026.7.

## Instalación

### Método 1: HACS

Añade este repositorio personalizado directamente a HACS:

[![Abrir repositorio en HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=kerojohan&repository=energia-xxi-home-assistant)

También puedes hacerlo manualmente:

1. Abre **HACS**.
2. Entra en **Integraciones**.
3. Abre el menú de la esquina superior derecha y selecciona **Repositorios personalizados**.
4. Añade `https://github.com/kerojohan/energia-xxi-home-assistant`.
5. Selecciona la categoría **Integración**.
6. Busca **Energía XXI** e instala el repositorio.
7. Reinicia Home Assistant.

### Método 2: instalación manual

1. Descarga la última versión desde [Releases](https://github.com/kerojohan/energia-xxi-home-assistant/releases).
2. Copia la carpeta `custom_components/energia_xxi` dentro de la carpeta `custom_components` de tu configuración de Home Assistant.
3. La estructura resultante debe ser:

```text
/config/custom_components/energia_xxi/
├── __init__.py
├── api.py
├── button.py
├── config_flow.py
├── const.py
├── coordinator.py
├── diagnostics.py
├── manifest.json
├── sensor.py
├── strings.json
├── brand/
└── translations/
```

4. Reinicia Home Assistant.

## Configuración

Después de instalar y reiniciar Home Assistant, pulsa el siguiente botón:

[![Añadir integración a Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=energia_xxi)

O sigue estos pasos:

1. Abre **Ajustes → Dispositivos y servicios**.
2. Pulsa **Añadir integración**.
3. Busca **Energía XXI**.
4. Introduce el usuario y la contraseña del área de cliente.
5. Selecciona el contrato que quieres importar.

El contrato se muestra con su dirección solo durante la selección, para distinguir varios suministros. La entrada se crea con el nombre `Contrato ••••1234` (últimos cuatro dígitos del contrato), no con la dirección. Consulta [Privacidad y seguridad](#privacidad-y-seguridad).

## Entidades creadas

La integración crea un dispositivo por contrato seleccionado con estas entidades:

| Entidad | Descripción |
| --- | --- |
| **Última energía diaria** | Último consumo diario completo publicado por Energía XXI, en kWh. |
| **Última factura** | Importe de la factura más reciente disponible, en EUR. |
| **Actualizar Energía** | Solicita una nueva consulta de consumos y facturas. Aparece en la sección **Diagnóstico** del dispositivo. |

Los identificadores de las entidades se generan a partir del nombre de la entrada (por ejemplo, empiezan por `sensor.contrato_1234_`). Las instalaciones creadas con versiones anteriores conservan sus identificadores, que pueden incluir la dirección: consulta [Privacidad y seguridad](#privacidad-y-seguridad) para cambiarlos.

## Estadísticas históricas

Los sensores visibles muestran únicamente el último valor descargado. El histórico completo no aparece en el historial normal de esas entidades: se guarda como **estadísticas externas de larga duración** para conservar la fecha original de cada consumo y factura.

La integración crea dos identificadores estadísticos por contrato:

| Estadística | Contenido | Unidad |
| --- | --- | --- |
| `energia_xxi:<contrato>_daily_energy` | Consumo de cada día publicado por Energía XXI | kWh |
| `energia_xxi:<contrato>_bill_amount` | Importe de cada factura reciente | EUR |

`<contrato>` se sustituye automáticamente por el número interno del contrato. No necesitas conocerlo de antemano.

### Cómo encontrar el identificador

1. Abre **Ajustes → Dispositivos y servicios → Entidades**.
2. Busca **Última energía diaria** o **Última factura**.
3. Abre la entidad y despliega sus atributos.
4. Copia el valor del atributo `statistics_id`.

También puedes encontrar las estadísticas desde **Herramientas para desarrolladores → Estadísticas** buscando `energia_xxi`.

### Crear un gráfico desde la interfaz

1. Edita un panel de Home Assistant.
2. Pulsa **Añadir tarjeta**.
3. Selecciona **Gráfico de estadísticas**.
4. En **Entidades**, busca `energia_xxi` y selecciona la estadística deseada.
5. Para consumo elige periodo **Día** y tipo estadístico **Cambio**.
6. Para facturas elige periodo **Mes** y tipo estadístico **Media**.

Si el selector visual no muestra estadísticas externas, abre el editor YAML de la tarjeta y utiliza uno de los ejemplos siguientes.

### Consumo diario de Energía XXI

Sustituye `<contrato>` por el valor mostrado en el atributo `statistics_id`:

```yaml
type: statistics-graph
title: Consumo diario de Energía XXI
chart_type: bar
period: day
days_to_show: 30
stat_types:
  - change
entities:
  - entity: energia_xxi:<contrato>_daily_energy
    name: Energía XXI
hide_legend: false
```

### Consumo mensual de Energía XXI

La misma estadística diaria puede agruparse por meses:

```yaml
type: statistics-graph
title: Consumo mensual de Energía XXI
chart_type: bar
period: month
days_to_show: 365
stat_types:
  - change
entities:
  - entity: energia_xxi:<contrato>_daily_energy
    name: Energía XXI
hide_legend: false
```

### Importe de facturas

```yaml
type: statistics-graph
title: Facturas de Energía XXI
chart_type: bar
period: month
days_to_show: 365
stat_types:
  - mean
entities:
  - entity: energia_xxi:<contrato>_bill_amount
    name: Factura Energía XXI
hide_legend: false
```

Los datos conservan la fecha original del consumo o de emisión de la factura, no la fecha en la que Home Assistant los descargó.

## Actualización de datos

La integración consulta Energía XXI automáticamente cada 12 horas. No es necesario crear una automatización adicional.

Para actualizar manualmente:

1. Abre el dispositivo de Energía XXI.
2. Pulsa la entidad **Actualizar Energía**, en la sección **Diagnóstico**. El botón permanece disponible aunque falle la conexión.

Para no saturar el área de cliente (y evitar CAPTCHA o bloqueos de la cuenta), el botón admite **una pulsación cada 5 minutos**; si lo pulsas antes, Home Assistant indica cuánto falta. La sesión existente se reutiliza y solo se inicia sesión de nuevo si el portal la ha caducado o si la última actualización falló.

También puedes usar el botón en paneles y automatizaciones mediante la acción `button.press`.

```yaml
service: button.press
target:
  entity_id: button.mi_contrato_actualizar_datos
```

Sustituye el identificador del ejemplo por el creado en tu instalación.

## Ejemplo de panel

La integración proporciona los datos, pero no instala un panel porque cada usuario dispone de medidores locales y entidades diferentes. Algunas comparaciones útiles son:

- Consumo diario de un contador local frente al consumo diario de Energía XXI.
- Consumo mensual acumulado de ambas fuentes.
- Importe de las últimas facturas.
- Retraso entre la fecha del último consumo publicado y la fecha actual.
- Diferencia porcentual entre el contador local y el dato oficial.

Para representar el histórico utiliza las estadísticas externas explicadas en la sección anterior. Los sensores visibles no contienen esa serie histórica.

### Comparación con un contador local

Para comparar ambas fuentes, añade a la misma tarjeta la estadística de Energía XXI y tu sensor local acumulativo. Ejemplo:

```yaml
type: statistics-graph
title: Consumo diario: Home Assistant vs Energía XXI
chart_type: bar
period: day
days_to_show: 30
stat_types:
  - change
entities:
  - entity: sensor.mi_contador_local_total
    name: Home Assistant
  - entity: energia_xxi:<contrato>_daily_energy
    name: Energía XXI
hide_legend: false
```

El sensor local debe tener estadísticas de larga duración y comportarse como un contador acumulativo (`total` o `total_increasing`). Sustituye los identificadores de ejemplo por los de tu instalación.

## Limitaciones conocidas

- No existe una API pública documentada para estos datos.
- La integración utiliza endpoints privados del área de cliente que Energía XXI puede modificar sin previo aviso.
- Los consumos aparecen con el retraso aplicado por Energía XXI, normalmente de varios días.
- Solo se importan las facturas mostradas en la primera página del área de cliente.
- CAPTCHA, autenticación multifactor o cambios en el proceso de acceso pueden impedir temporalmente el funcionamiento.
- Los periodos disponibles dependen de los datos que Energía XXI muestre para cada contrato.

## Solución de problemas

### La integración no aparece

1. Comprueba que existe `/config/custom_components/energia_xxi/manifest.json`.
2. Reinicia Home Assistant después de instalarla.
3. Fuerza la recarga del navegador.
4. Revisa **Ajustes → Sistema → Registros**.

### No se aceptan las credenciales

- Comprueba que puedes iniciar sesión en el área de cliente desde un navegador.
- Utiliza el mismo usuario y contraseña en Home Assistant.
- Comprueba si Energía XXI solicita CAPTCHA, código SMS o una verificación adicional.

### Los datos no están actualizados

Energía XXI no publica los consumos en tiempo real. Pulsa **Actualizar Energía** para comprobar si hay información nueva, pero Home Assistant no puede importar datos que todavía no estén disponibles en la web.

Si el área de cliente no responde o devuelve un error del servidor, la integración lo trata como un fallo temporal y vuelve a intentarlo; no pide de nuevo las credenciales. Solo se solicita volver a autenticarse cuando el portal rechaza el usuario o la contraseña.

## Registro de depuración

Para obtener información adicional, añade temporalmente lo siguiente a `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.energia_xxi: debug
```

Reinicia Home Assistant, reproduce el problema y revisa **Ajustes → Sistema → Registros**.

La integración no registra credenciales, cookies, formularios ni el contenido de las páginas, y los errores solo incluyen el tipo de error y el código HTTP. Aun así, revisa el registro antes de publicarlo en GitHub y elimina cualquier dato personal, dirección, número de contrato o CUPS que pueda aparecer en mensajes de otros componentes.

Siempre que sea posible, adjunta el **diagnóstico** en lugar del registro: abre **Ajustes → Dispositivos y servicios → Energía XXI**, pulsa el menú **⋮** de la entrada y elige **Descargar diagnóstico**. Ese archivo oculta automáticamente los datos personales (ver [Privacidad y seguridad](#privacidad-y-seguridad)).

## Informar de errores

Utiliza el [gestor de incidencias de GitHub](https://github.com/kerojohan/energia-xxi-home-assistant/issues).

Incluye:

- Versión de Home Assistant.
- Versión de la integración.
- Descripción del problema.
- El diagnóstico descargado o registros relevantes previamente anonimizados.

No publiques nunca tu usuario, contraseña, CUPS, número de contrato ni documentos de facturación. Para informar de un problema de seguridad, sigue [SECURITY.md](SECURITY.md) en lugar de abrir una incidencia pública.

## Privacidad y seguridad

### Qué se guarda

- **Usuario y contraseña** del área de cliente, en la entrada de configuración de Home Assistant (`.storage/core.config_entries`). Se guardan en texto plano, como en la mayoría de integraciones en la nube, porque el portal no ofrece tokens de acceso: protege las copias de seguridad de Home Assistant. No los añadas a `configuration.yaml` ni al repositorio.
- **Número de contrato**: identifica la entrada y forma parte de los identificadores de las estadísticas (`energia_xxi:<contrato>_daily_energy` y `energia_xxi:<contrato>_bill_amount`).
- **Consumo diario e importes de facturas**, como estadísticas de larga duración en la base de datos de Home Assistant.

La integración solo se comunica con `https://www.energiaxxi.com`, usa endpoints privados no documentados del área de cliente, no solicita una sesión persistente ("recordarme") y no envía telemetría.

### Qué oculta el diagnóstico

El diagnóstico descargable sustituye por `**REDACTED**`:

- usuario y contraseña;
- número de contrato y nombre de la entrada;
- CUPS, dirección y titular;
- cookies y tokens.

De los datos importados solo incluye el número de días y facturas y el rango de fechas, no los consumos diarios.

### Instalaciones anteriores con la dirección en el nombre

Las entradas creadas antes de esta versión conservan su nombre (la dirección del suministro), y con él el nombre del dispositivo, el de las estadísticas y los identificadores de entidad. Para eliminar la dirección:

1. En **Ajustes → Dispositivos y servicios → Energía XXI**, usa **⋮ → Renombrar** en la entrada y pon, por ejemplo, `Contrato 1234`. El dispositivo y las estadísticas toman el nuevo nombre al recargar la integración.
2. Si los identificadores de entidad incluyen la dirección, cámbialos en la configuración de cada entidad. Revisa después tus automatizaciones y paneles.

Los identificadores de las estadísticas no cambian, así que el histórico se conserva.

## Desarrollo

Las pruebas usan `pytest-homeassistant-custom-component`, que requiere Python 3.14:

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

## Aviso legal

Este proyecto es una integración comunitaria no oficial. No está afiliado, respaldado ni mantenido por Energía XXI.

El usuario es responsable de utilizar sus propias credenciales y de cumplir las condiciones aplicables al área de cliente. La integración puede dejar de funcionar si Energía XXI modifica su web, sus endpoints privados o su sistema de autenticación.
