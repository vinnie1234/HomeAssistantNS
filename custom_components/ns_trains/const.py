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
# Suggested times of the work day template (arrive by 09:00, leave at 17:30), which the user changes in the form
WORKDAY_ARRIVE_TIME = "09:00:00"
WORKDAY_LEAVE_TIME = "17:30:00"
# Form fields of the work day step: one time, entity and offset for the way there and for the way back
CONF_ARRIVE_TIME = "arrive_time"
CONF_ARRIVE_ENTITY = "arrive_entity"
CONF_ARRIVE_OFFSET = "arrive_offset"
CONF_LEAVE_TIME = "leave_time"
CONF_LEAVE_ENTITY = "leave_entity"
CONF_LEAVE_OFFSET = "leave_offset"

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

# --- Riders: who is in a train, and who is about to board one ---
# Someone is "at a station" within this distance of it
STATION_RADIUS_M = 300
# A person moves with a train when a train within this distance (or twice the GPS accuracy) goes about as fast
VEHICLE_MATCH_M = 300
# Slower than this is walking or waiting, not riding
MIN_RIDE_SPEED_KMH = 20
# Someone who just arrived at a station may be about to board; someone who has been there for hours works there
RECENT_ARRIVAL_MIN = 25
# A departure counts as "about to board" from this long before it leaves until a few minutes after
BOARDING_BEFORE_MIN = 12
BOARDING_AFTER_MIN = 2
# A train that is lost from the feed for this long (tunnel, no GPS) is still ridden
TRAIN_HOLD_MIN = 4
# Consecutive matches with the same train before an unexpected train counts
MATCH_STREAK = 2
# Habit: boarded at a station at least this often, and at least this share of the visits, means they board there
HABIT_MIN_BOARDINGS = 2
HABIT_MIN_SHARE = 0.5
# Habit: this many visits with (almost) never boarding means they are there for something else
HABIT_BLOCK_VISITS = 5
HABIT_BLOCK_SHARE = 0.2
# Live position of the ridden train: how often it is asked while someone watches, and otherwise
LIVE_POLL_SECONDS = 10
RIDER_POLL_SECONDS = 60
VEHICLE_SEARCH_RADIUS_M = 3000
VEHICLE_LIMIT = 50
STORE_KEY = "ns_trains_riders"
STORE_VERSION = 1
