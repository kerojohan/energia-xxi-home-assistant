from homeassistant.const import Platform

DOMAIN = "energia_xxi"
CONF_CONTRACT = "contract"
DEFAULT_SCAN_INTERVAL = 43200
PLATFORMS: tuple[Platform, ...] = (Platform.BUTTON, Platform.SENSOR)
