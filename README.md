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

Las credenciales se guardan en la entrada de configuración de Home Assistant. No deben añadirse a `configuration.yaml`, al repositorio ni a los registros de diagnóstico.

## Entidades creadas

La integración crea un dispositivo por contrato seleccionado con estas entidades:

| Entidad | Descripción |
| --- | --- |
| **Última energía diaria** | Último consumo diario completo publicado por Energía XXI, en kWh. |
| **Última factura** | Importe de la factura más reciente disponible, en EUR. |
| **Actualizar datos** | Solicita inmediatamente una nueva consulta de consumos y facturas. |

Los identificadores exactos de las entidades dependen del nombre y dirección asociados al contrato.

## Estadísticas históricas

Además de las entidades visibles, la integración registra estadísticas externas:

- Consumo diario de Energía XXI en kWh.
- Importe individual de las facturas recientes en EUR.

Estas estadísticas pueden utilizarse en tarjetas como **Gráfico de estadísticas** y compararse con sensores locales de energía. Los datos de Energía XXI conservan la fecha original del consumo o de emisión de la factura, no la fecha en la que Home Assistant los descargó.

## Actualización de datos

La integración consulta Energía XXI automáticamente cada 12 horas. No es necesario crear una automatización adicional.

Para actualizar manualmente:

1. Abre el dispositivo de Energía XXI.
2. Pulsa la entidad **Actualizar datos**.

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

Para representar el histórico de Energía XXI puede utilizarse una tarjeta nativa **Gráfico de estadísticas**.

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

Energía XXI no publica los consumos en tiempo real. Pulsa **Actualizar datos** para comprobar si hay información nueva, pero Home Assistant no puede importar datos que todavía no estén disponibles en la web.

## Registro de depuración

Para obtener información adicional, añade temporalmente lo siguiente a `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.energia_xxi: debug
```

Reinicia Home Assistant, reproduce el problema y revisa **Ajustes → Sistema → Registros**.

Antes de publicar un registro en GitHub, elimina cualquier dato personal, dirección, número de contrato, CUPS, cookie o token de sesión.

## Informar de errores

Utiliza el [gestor de incidencias de GitHub](https://github.com/kerojohan/energia-xxi-home-assistant/issues).

Incluye:

- Versión de Home Assistant.
- Versión de la integración.
- Descripción del problema.
- Registros relevantes previamente anonimizados.

No publiques nunca tu usuario, contraseña, CUPS, número de contrato ni documentos de facturación.

## Desarrollo

```bash
python -m venv .venv
.venv/bin/pip install ruff pytest aiohttp
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

## Aviso legal

Este proyecto es una integración comunitaria no oficial. No está afiliado, respaldado ni mantenido por Energía XXI.

El usuario es responsable de utilizar sus propias credenciales y de cumplir las condiciones aplicables al área de cliente. La integración puede dejar de funcionar si Energía XXI modifica su web, sus endpoints privados o su sistema de autenticación.
