"""Constants of the NS integration."""

DOMAIN = "ns_trains"

API_BASE_URL = "https://gateway.apiportal.ns.nl"
API_KEY_HEADER = "Ocp-Apim-Subscription-Key"
API_TIMEOUT_SECONDS = 15
# Where a user gets an API key; shown in the config flow
API_PORTAL_URL = "https://apiportal.ns.nl/product#product=NsApp"

# --- Config entry ---
CONF_API_KEY = "api_key"

# --- Subentry types ---
SUBENTRY_ROUTE = "route"
SUBENTRY_STATION = "station"

# --- Route (subentry data) ---
CONF_NAME = "name"
CONF_PERSON = "person"
CONF_FROM = "from_station"
CONF_TO = "to_station"
CONF_VIA = "via_station"
CONF_EXTRA_CHANGE_TIME = "extra_change_time"
CONF_LOCAL_TRAINS_ONLY = "local_trains_only"
CONF_EXCLUDE_HIGH_SPEED = "exclude_high_speed"
CONF_EXCLUDE_RESERVATION = "exclude_reservation"
CONF_ACCESSIBLE = "accessible"
CONF_ADD_RETURN = "add_return"
CONF_WORKDAY_TEMPLATE = "workday_template"

# --- Station board (subentry data) ---
CONF_STATION = "station"

# --- When a route travels ---
CONF_TIMING = "timing"
CONF_TIME = "time"
CONF_WEEKDAYS = "weekdays"
CONF_TIME_ENTITY = "time_entity"
CONF_TIME_OFFSET = "time_offset"
TIMING_NOW = "now"
TIMING_DEPARTURE = "departure"
TIMING_ARRIVAL = "arrival"
TIMINGS = [TIMING_NOW, TIMING_DEPARTURE, TIMING_ARRIVAL]
DEFAULT_TIME = "08:00:00"
# Index = datetime.weekday()
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WORKDAYS = WEEKDAYS[:5]
TIME_ENTITY_DOMAINS = ["input_datetime", "sensor", "calendar", "time"]
# A departure time stays the target this long after it has passed, then the next day takes over
DEPARTURE_GRACE_MIN = 30
# Defaults of the work day template: arrive by 09:00, leave at 17:30
WORKDAY_ARRIVE_TIME = "09:00:00"
WORKDAY_LEAVE_TIME = "17:30:00"

# --- Refresh ---
# The NS allows 300 requests per 5 minutes per key
SCAN_INTERVAL_LIVE_MIN = 2
SCAN_INTERVAL_PLANNED_MIN = 5
SCAN_INTERVAL_BOARD_MIN = 2
SCAN_INTERVAL_DISRUPTIONS_MIN = 5
# How long a station list and a trip detail are reused
STATIONS_TTL_HOURS = 24
TRIP_DETAIL_TTL_SECONDS = 60

# Upcoming journeys kept as an attribute and shown in the card
UPCOMING_LIMIT = 5
# Departures kept per station board
BOARD_LIMIT = 10
STATION_COUNTRIES = ("NL",)

# --- Entities ---
SIGNAL_READY = f"{DOMAIN}_ready"
