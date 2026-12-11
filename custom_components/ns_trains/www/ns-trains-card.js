/*
 * NS card
 *
 * Train journeys per route: the next departure with delay and platform, the following journeys, the journey
 * step by step with stops, platforms and disruptions, and a map. Admins can add, change and remove routes.
 *
 *   type: custom:ns-trains-card
 *   show_map: true         # map next to / under the list
 *   show_upcoming: true    # list of the following journeys
 *   max_upcoming: 3        # how many following journeys
 *   show_person: true      # name and picture of the person linked to the route
 *   show_details: true     # button that expands the journey: stops, platforms, transfers, disruptions
 *   show_edit: true        # admins: add / edit / remove routes
 *   show_routes: true      # the list of routes (off: only who is in a train and/or the boards, handy for a boards-only card)
 *   show_boards: true      # the departure boards of the stations you added
 *   max_board: 5           # departures per board
 *   show_riders: true      # who is in a train now (or about to board), which train and where; tap to follow it live
 *   person: person.vincent # only routes of this person
 *   my_routes_only: false  # only routes of the person linked to the logged-in user
 *   height: 520            # card height in px on wide screens
 *
 * Data comes from the NS integration over a websocket subscription.
 */

const BASE = "/ns_trains/";
const NETHERLANDS = [[50.75, 3.3], [53.55, 7.25]];
const WIDE_BREAKPOINT = 860;
const NS_BLUE = "#0063d3";
const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const WORKDAYS = ["mon", "tue", "wed", "thu", "fri"];
const TIME_ENTITY_DOMAINS = ["input_datetime", "time", "calendar"];
const SEARCH_DELAY_MS = 250;
const MIN_SEARCH_LENGTH = 2;

const TEXT = {
  nl: {
    loading: "NS-gegevens laden…",
    not_loaded: "De NS-integratie is niet geladen. Is ze toegevoegd en werkt de API-sleutel?",
    no_routes: "Nog geen routes. Voeg een route toe via Instellingen › Apparaten en diensten › NS.",
    no_trips: "Geen reizen gevonden",
    waiting: "Wacht op een tijd om voor te plannen",
    unavailable: "Gegevens niet beschikbaar",
    cancelled: "Geannuleerd",
    all_cancelled: "Alle reizen vervallen",
    disrupted: "Verstoord",
    platform: "spoor",
    transfers: (n) => (n === 0 ? "Rechtstreeks" : `${n} overstap${n > 1 ? "pen" : ""}`),
    minutes: "min",
    details: "Reisdetails",
    hide_details: "Verberg details",
    stops: (n) => `${n} tussenstop${n === 1 ? "" : "s"}`,
    walk: "Lopen",
    wait: (n) => `${n} min overstaptijd`,
    crowd: { low: "Rustig", medium: "Gemiddeld druk", high: "Druk" },
    timing_departure: "Vertrekken om",
    timing_arrival: "Aankomen om",
    today: "vandaag",
    tomorrow: "morgen",
    add: "Route toevoegen",
    edit: "Route aanpassen",
    delete: "Verwijderen",
    confirm_delete: (name) => `Route "${name}" verwijderen?`,
    save: "Opslaan",
    cancel: "Annuleren",
    name: "Naam",
    person: "Persoon",
    none: "Geen",
    from: "Van",
    to: "Naar",
    via: "Via (optioneel)",
    search_station: "Zoek een station…",
    when: "Wanneer",
    now: "Live: de eerstvolgende treinen",
    departure: "Vertrekken om",
    arrival: "Aankomen om",
    time: "Tijd",
    days: "Dagen",
    entity: "Tijd van een entiteit (optioneel)",
    offset: "Afwijking (min)",
    weekday: { mon: "ma", tue: "di", wed: "wo", thu: "do", fri: "vr", sat: "za", sun: "zo" },
    pick_station: "Kies een station uit de lijst",
    save_failed: "Opslaan mislukt",
    on_train: (name, train) => `${name} zit in de ${train}`,
    boarding: (name, train) => `${name} gaat instappen in de ${train}`,
    towards: "richting",
    next_stop: "Volgende halte",
    final_stop: "Eindstation",
    leaves_at: (time, station) => `vertrekt ${time} van ${station}`,
    live: "Live",
    last_seen: "Laatst gezien",
    follow: "Tik om de trein te volgen",
    close_rider: "Sluiten",
    late: (n) => `${n} min vertraagd`,
    on_time: "op tijd",
    boards: "Vertrekborden",
    no_departures: "Geen vertrekkende treinen",
    routes_tab: "Routes",
    no_boards: "Nog geen vertrekborden. Voeg er een toe via Instellingen › Apparaten en diensten › NS.",
    exit_label: "Uitstappen",
    exit_side: { left: "Deuren links", right: "Deuren rechts" },
  },
  en: {
    loading: "Loading NS data…",
    not_loaded: "The NS integration is not loaded. Is it added and does the API key work?",
    no_routes: "No routes yet. Add one in Settings › Devices & services › NS.",
    no_trips: "No journeys found",
    waiting: "Waiting for a time to plan around",
    unavailable: "Data not available",
    cancelled: "Cancelled",
    all_cancelled: "All journeys are cancelled",
    disrupted: "Disrupted",
    platform: "platform",
    transfers: (n) => (n === 0 ? "Direct" : `${n} transfer${n > 1 ? "s" : ""}`),
    minutes: "min",
    details: "Journey details",
    hide_details: "Hide details",
    stops: (n) => `${n} stop${n === 1 ? "" : "s"}`,
    walk: "Walk",
    wait: (n) => `${n} min to change`,
    crowd: { low: "Quiet", medium: "Moderately busy", high: "Busy" },
    timing_departure: "Leave at",
    timing_arrival: "Arrive by",
    today: "today",
    tomorrow: "tomorrow",
    add: "Add route",
    edit: "Edit route",
    delete: "Delete",
    confirm_delete: (name) => `Delete route "${name}"?`,
    save: "Save",
    cancel: "Cancel",
    name: "Name",
    person: "Person",
    none: "None",
    from: "From",
    to: "To",
    via: "Via (optional)",
    search_station: "Search a station…",
    when: "When",
    now: "Live: the next trains",
    departure: "Leave at",
    arrival: "Arrive by",
    time: "Time",
    days: "Days",
    entity: "Time from an entity (optional)",
    offset: "Offset (min)",
    weekday: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" },
    pick_station: "Pick a station from the list",
    save_failed: "Saving failed",
    on_train: (name, train) => `${name} is on the ${train}`,
    boarding: (name, train) => `${name} is about to board the ${train}`,
    towards: "towards",
    next_stop: "Next stop",
    final_stop: "Final stop",
    leaves_at: (time, station) => `leaves ${time} from ${station}`,
    live: "Live",
    last_seen: "Last seen",
    follow: "Tap to follow the train",
    close_rider: "Close",
    late: (n) => `${n} min late`,
    on_time: "on time",
    boards: "Departure boards",
    no_departures: "No departing trains",
    routes_tab: "Routes",
    no_boards: "No departure boards yet. Add one in Settings › Devices & services › NS.",
    exit_label: "Get off",
    exit_side: { left: "Doors on the left", right: "Doors on the right" },
  },
};

const STYLE = `
  :host { display: block; color: var(--primary-text-color); }
  * { box-sizing: border-box; }
  ha-card { overflow: hidden; }
  .wrap { display: grid; grid-template-columns: 1fr; position: relative; }
  .wrap.wide { grid-template-columns: minmax(340px, 480px) 1fr; height: var(--card-height, 520px); }
  .panel { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
  .wide .panel { border-right: 1px solid var(--divider-color); }
  .wrap.nomap { grid-template-columns: 1fr; height: auto; }
  .nomap .panel { border-right: 0; }
  .nomap .mapbox { display: none; }
  .list { flex: 1; overflow-y: auto; min-height: 0; }
  .nomap .list { max-height: var(--card-height, 520px); }
  .mapbox { position: relative; min-height: 260px; }
  .wide .mapbox { min-height: 0; }
  .map { position: absolute; inset: 0; z-index: 0; }
  .status { padding: 24px 16px; text-align: center; color: var(--secondary-text-color); }
  .route { padding: 12px 16px; border-bottom: 1px solid var(--divider-color); cursor: pointer; }
  .route:last-child { border-bottom: 0; }
  .route.selected { background: color-mix(in srgb, var(--primary-color) 8%, transparent); }
  .head { display: flex; align-items: center; gap: 12px; }
  .avatar { width: 36px; height: 36px; border-radius: 50%; flex: none; object-fit: cover; background: var(--secondary-background-color);
    display: flex; align-items: center; justify-content: center; font-weight: 500; color: var(--secondary-text-color); }
  .titles { flex: 1; min-width: 0; }
  .name { font-size: 1.05em; font-weight: 500; }
  .ends, .timing { font-size: 0.85em; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .iconbtn { background: none; border: 0; padding: 6px; cursor: pointer; color: var(--secondary-text-color); border-radius: 50%; }
  .iconbtn:hover { background: var(--secondary-background-color); }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 12px; font-size: 0.8em; font-weight: 500;
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .chip.bad { background: var(--error-color, #db4437); color: #fff; }
  .chip.warn { background: var(--warning-color, #f5a623); color: #1c1c1c; }
  .chip.line { background: ${NS_BLUE}; color: #fff; }
  .main { display: flex; align-items: baseline; gap: 12px; margin-top: 10px; flex-wrap: wrap; }
  .big { font-size: 1.9em; font-weight: 500; line-height: 1; }
  .big s, .t s { font-size: 0.55em; color: var(--secondary-text-color); margin-left: 4px; font-weight: 400; }
  .late { color: var(--error-color, #db4437); }
  .badge { font-weight: 500; }
  .track { padding: 1px 8px; border-radius: 6px; border: 1px solid var(--divider-color); font-size: 0.85em; white-space: nowrap; }
  .track.changed { background: var(--warning-color, #f5a623); border-color: transparent; color: #1c1c1c; font-weight: 500; }
  .meta { margin-top: 6px; display: flex; gap: 12px; flex-wrap: wrap; font-size: 0.85em; color: var(--secondary-text-color); align-items: center; }
  .meta .chips { display: flex; gap: 4px; flex-wrap: wrap; }
  .crowd-low { color: var(--success-color, #43a047); } .crowd-medium { color: var(--warning-color, #f5a623); } .crowd-high { color: var(--error-color, #db4437); }
  .upcoming { margin-top: 8px; display: grid; gap: 2px; }
  .up { display: grid; grid-template-columns: 4.5em 1fr auto auto; gap: 8px; align-items: center; padding: 4px 6px; border-radius: 8px; font-size: 0.9em; }
  .up:hover { background: var(--secondary-background-color); }
  .up.picked { background: color-mix(in srgb, var(--primary-color) 14%, transparent); }
  .up.cancelled { text-decoration: line-through; opacity: 0.6; }
  .up .t { font-weight: 500; }
  .alert { margin-top: 8px; padding: 6px 10px; border-radius: 8px; font-size: 0.85em; background: color-mix(in srgb, var(--warning-color, #f5a623) 22%, transparent); }
  .linkbtn { background: none; border: 0; padding: 4px 0; margin-top: 6px; color: var(--primary-color); cursor: pointer; font: inherit; font-size: 0.85em; }
  .timeline { margin-top: 8px; }
  .leg { display: grid; grid-template-columns: 1fr; padding-left: 16px; border-left: 4px solid ${NS_BLUE}; margin-left: 4px; }
  .leg.walk { border-left-style: dotted; border-left-color: var(--secondary-text-color); }
  .leg.cancelled { border-left-color: var(--error-color, #db4437); }
  .node { display: flex; gap: 8px; align-items: baseline; padding: 4px 0; }
  .node .t { width: 4.5em; flex: none; font-weight: 500; }
  .node .n { flex: 1; min-width: 0; }
  .mid { padding: 4px 0 4px 4.5em; font-size: 0.85em; color: var(--secondary-text-color); }
  .stoplist { margin: 4px 0 0; padding: 0 0 0 4px; list-style: none; }
  .stoplist li { display: flex; gap: 8px; padding: 1px 0; }
  .stoplist .t { width: 4.5em; flex: none; }
  .change { margin: 2px 0 2px 20px; font-size: 0.8em; color: var(--secondary-text-color); }
  .addbar { padding: 8px 16px; border-top: 1px solid var(--divider-color); }
  .btn { padding: 6px 14px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); cursor: pointer; font: inherit; }
  .btn.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: transparent; }
  .btn.danger { color: var(--error-color, #db4437); }
  .editor { position: absolute; inset: 0; z-index: 5; background: var(--card-background-color); overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px; }
  .editor h3 { margin: 0; font-weight: 500; }
  .field { display: grid; gap: 4px; font-size: 0.9em; }
  .field > span { color: var(--secondary-text-color); }
  .field input, .field select { padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); font: inherit; width: 100%; }
  .suggestions { border: 1px solid var(--divider-color); border-radius: 8px; overflow: hidden; }
  .suggestions button { display: block; width: 100%; text-align: left; padding: 8px; border: 0; background: var(--card-background-color); color: var(--primary-text-color); cursor: pointer; font: inherit; }
  .suggestions button:hover { background: var(--secondary-background-color); }
  .days { display: flex; gap: 4px; flex-wrap: wrap; }
  .days label { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border: 1px solid var(--divider-color); border-radius: 12px; cursor: pointer; }
  .days input { width: auto; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .error { color: var(--error-color, #db4437); font-size: 0.9em; }
  .chosen { font-size: 0.85em; color: var(--secondary-text-color); }
  .seg { display: flex; gap: 4px; padding: 8px 16px 0; }
  .seg button { flex: 1; padding: 6px 10px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); cursor: pointer; font: inherit; }
  .seg button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: transparent; }
  .boards { padding: 12px 16px; }
  .boardhead { font-size: 0.85em; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 6px; }
  .board { margin-bottom: 12px; }
  .board:last-child { margin-bottom: 0; }
  .board .name { font-weight: 500; margin-bottom: 2px; }
  .dep { display: grid; grid-template-columns: 4.5em 1fr auto auto; gap: 8px; align-items: center; padding: 4px 0; font-size: 0.9em; }
  .dep.cancelled { text-decoration: line-through; opacity: 0.6; }
  .dep .to { display: flex; flex-direction: column; min-width: 0; }
  .dep .to small { color: var(--secondary-text-color); }
  .riders { border-bottom: 1px solid var(--divider-color); }
  .rider { padding: 12px 16px; cursor: pointer; background: color-mix(in srgb, ${NS_BLUE} 10%, transparent); border-bottom: 1px solid var(--divider-color); }
  .rider:last-child { border-bottom: 0; }
  .rider.open { background: color-mix(in srgb, ${NS_BLUE} 18%, transparent); }
  .rider .what { font-weight: 500; }
  .rider .sub { font-size: 0.85em; color: var(--secondary-text-color); }
  .rider .line { margin-top: 6px; font-size: 0.9em; display: flex; gap: 8px; flex-wrap: wrap; align-items: baseline; }
  .rider .line b { font-weight: 500; }
  .pulse { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--success-color, #43a047); margin-right: 4px; animation: pulse 1.6s infinite; }
  .pulse.stale { background: var(--warning-color, #f5a623); animation: none; }
  @keyframes pulse { 0% { opacity: 1; } 50% { opacity: 0.3; } 100% { opacity: 1; } }
  .progress { margin-top: 8px; }
  .ps { display: grid; grid-template-columns: 4.5em 14px 1fr auto; gap: 8px; align-items: center; padding: 3px 0; font-size: 0.9em; }
  .ps.passed { color: var(--secondary-text-color); }
  .ps.next { font-weight: 500; }
  .ps .dot { width: 10px; height: 10px; border-radius: 50%; border: 2px solid ${NS_BLUE}; background: var(--card-background-color); }
  .ps.passed .dot { background: var(--secondary-text-color); border-color: var(--secondary-text-color); }
  .ps.next .dot { background: ${NS_BLUE}; }
    .trainicon { width: 34px; height: 34px; border-radius: 50%; background: ${NS_BLUE}; color: #fff; border: 3px solid #fff; box-shadow: 0 2px 8px rgba(0,0,0,.5); display: flex; align-items: center; justify-content: center; }
  .trainicon svg { width: 20px; height: 20px; fill: #fff; }
  .endpoint { width: 26px; height: 26px; border-radius: 50%; color: #fff; font-weight: 700; display: flex; align-items: center; justify-content: center; border: 2px solid #fff; box-shadow: 0 1px 4px rgba(0,0,0,.4); font-size: 13px; }
`;

let leafletPromise = null;

function loadLeaflet() {
  if (!leafletPromise) {
    leafletPromise = (async () => {
      const css = await (await fetch(`${BASE}leaflet.css`)).text();
      if (!window.L) {
        await new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = `${BASE}leaflet.js`;
          script.onload = resolve;
          script.onerror = () => reject(new Error("leaflet.js could not be loaded"));
          document.head.appendChild(script);
        });
      }
      return { L: window.L, css };
    })().catch((err) => {
      leafletPromise = null;
      throw err;
    });
  }
  return leafletPromise;
}

const esc = (text) =>
  String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const minutesBetween = (from, to) => Math.round((new Date(to) - new Date(from)) / 60000);

class NsTrainsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._routes = [];
    this._selected = null; // route id shown on the map
    this._picked = new Map(); // route id -> index in route.trips chosen by the user
    this._open = new Set(); // route ids whose journey details are expanded
    this._opened = new Set(); // route ids that were opened by default once
    this._stopsShown = new Set(); // `${route id}:${leg index}` whose intermediate stops are shown
    this._tab = "routes"; // what the list shows: the routes or the departure boards
    this._boards = []; // departure boards of the stations
    this._riders = []; // people who travel by train, from the integration
    this._rider = null; // person whose ride is followed on the map
    this._editor = null; // draft of the route being edited, null when closed
    this._status = "loading";
  }

  setConfig(config) {
    this._config = {
      show_map: true,
      show_upcoming: true,
      max_upcoming: 3,
      show_person: true,
      show_details: true,
      show_edit: true,
      show_riders: true,
      show_routes: true,
      show_boards: true,
      max_board: 5,
      my_routes_only: false,
      height: 520,
      ...config,
    };
    this.style.setProperty("--card-height", `${this._config.height}px`);
    this._build();
  }

  getCardSize() {
    return 6;
  }

  static getStubConfig() {
    return { show_map: true };
  }

  static getConfigElement() {
    return document.createElement("ns-trains-card-editor");
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._subscribe();
    const dark = !!hass.themes?.darkMode;
    if (dark !== this._dark) {
      this._dark = dark;
      this._applyTiles();
    }
  }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    this._resizeObserver = new ResizeObserver(() => {
      this._root?.classList.toggle("wide", this.clientWidth >= WIDE_BREAKPOINT);
      this._map?.invalidateSize();
    });
    this._resizeObserver.observe(this);
  }

  disconnectedCallback() {
    this._resizeObserver?.disconnect();
    this._unsubscribe();
  }

  /* ---------- helpers ---------- */

  get _lang() {
    return (this._hass?.language || "en").startsWith("nl") ? "nl" : "en";
  }

  _t(key, ...args) {
    const value = TEXT[this._lang][key];
    return typeof value === "function" ? value(...args) : value;
  }

  _clock(iso) {
    return iso ? new Date(iso).toLocaleTimeString(this._hass?.language || "en", { hour: "2-digit", minute: "2-digit" }) : "";
  }

  _dayLabel(iso) {
    const date = new Date(iso);
    const today = new Date();
    const days = Math.round((new Date(date.toDateString()) - new Date(today.toDateString())) / 86400000);
    if (days === 0) return this._t("today");
    if (days === 1) return this._t("tomorrow");
    return date.toLocaleDateString(this._hass?.language || "en", { weekday: "long", day: "numeric", month: "short" });
  }

  _timeHtml(planned, actual, big = false) {
    const real = actual || planned;
    // Late by whole minutes only: a few seconds is the same minute on the clock
    const late = this._clock(real) !== this._clock(planned);
    const cls = big ? "big" : "t";
    return `<span class="${cls}${late ? " late" : ""}">${esc(this._clock(real))}${late ? `<s>${esc(this._clock(planned))}</s>` : ""}</span>`;
  }

  _trackHtml(planned, actual, changedHint = false) {
    const track = actual || planned;
    if (!track) return "";
    const changed = changedHint || (planned && actual && planned !== actual);
    return `<span class="track${changed ? " changed" : ""}">${esc(this._t("platform"))} ${esc(track)}</span>`;
  }

  _crowdHtml(level) {
    const key = (level || "").toLowerCase();
    if (!["low", "medium", "high"].includes(key)) return "";
    return `<span class="crowd-${key}" title="${esc(this._t("crowd")[key])}"><ha-icon icon="mdi:account-multiple" style="--mdc-icon-size:16px"></ha-icon> ${esc(this._t("crowd")[key])}</span>`;
  }

  /* ---------- data ---------- */

  async _subscribe() {
    if (this._subscribing || this._unsub || !this.isConnected) return;
    this._subscribing = true;
    try {
      this._unsub = await this._hass.connection.subscribeMessage((data) => this._onData(data), {
        type: "ns_trains/subscribe",
      });
    } catch (err) {
      this._status = "not_loaded";
      this._renderList();
    } finally {
      this._subscribing = false;
    }
  }

  _unsubscribe() {
    if (this._unsub) this._unsub();
    this._unsub = null;
  }

  _onData(data) {
    this._routes = data.routes || [];
    this._riders = data.riders || [];
    this._boards = data.boards || [];
    this._status = null;
    if (this._selected && !this._routes.some((r) => r.id === this._selected)) this._selected = null;
    // The details of every route are open from the start; a route the user closes stays closed
    for (const route of this._visibleRoutes()) {
      if (this._opened.has(route.id)) continue;
      this._opened.add(route.id);
      if (this._config.show_details) this._open.add(route.id);
    }
    this._renderList();
    this._drawRoute();
  }

  /** Routes to show: all, those of one person, or those of the logged-in user's person. */
  _visibleRoutes() {
    const wanted = this._wantedPerson();
    return wanted ? this._routes.filter((route) => route.person === wanted) : this._routes;
  }

  /** The one person the card is limited to (by config, or the logged-in user's), or null for everyone. */
  _wantedPerson() {
    let wanted = this._config.person || null;
    if (this._config.my_routes_only) {
      const userId = this._hass?.user?.id;
      const mine = Object.values(this._hass?.states || {}).find(
        (s) => s.entity_id.startsWith("person.") && userId && s.attributes.user_id === userId
      );
      wanted = mine ? mine.entity_id : "none";
    }
    return wanted;
  }

  /** People who are in a train or about to board one. Standing at a station is not worth a line. */
  _visibleRiders() {
    if (!this._config.show_riders) return [];
    const wanted = this._wantedPerson();
    return this._riders.filter(
      (rider) => ["on_train", "boarding"].includes(rider.status) && rider.train && (!wanted || rider.person === wanted)
    );
  }

  /** Index of the journey shown for a route: the one the user picked, else the first that is not cancelled. */
  _tripIndex(route) {
    const picked = this._picked.get(route.id);
    return picked != null && route.trips[picked] ? picked : route.next;
  }

  _canEdit() {
    return !!this._config.show_edit && !!this._hass?.user?.is_admin;
  }

  /* ---------- skeleton ---------- */

  _build() {
    this._map?.remove();
    this._map = null;
    this._mapObserver?.disconnect();
    this._fitted = false;
    this._viewSet = false;
    this._trainMarker = null;
    this._trainShown = false;
    const showMap = this._config.show_map;
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="wrap ${showMap ? "" : "nomap"}">
          <div class="panel"><div class="list"></div><div class="addbar" hidden></div></div>
          <div class="mapbox"><div class="map"></div></div>
        </div>
      </ha-card>`;
    this._root = this.shadowRoot.querySelector(".wrap");
    this._root.classList.toggle("wide", showMap && this.clientWidth >= WIDE_BREAKPOINT);
    this._list = this.shadowRoot.querySelector(".list");
    this._list.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.querySelector(".addbar").addEventListener("click", (event) => this._onClick(event));
    this._renderList();
    if (showMap) this._initMap();
  }

  /* ---------- list ---------- */

  _personHtml(entityId) {
    if (!entityId || !this._config.show_person) return "";
    const state = this._hass?.states?.[entityId];
    const picture = state?.attributes?.entity_picture;
    const name = state?.attributes?.friendly_name || entityId.split(".")[1];
    return picture
      ? `<img class="avatar" src="${esc(picture)}" alt="${esc(name)}" title="${esc(name)}">`
      : `<div class="avatar" title="${esc(name)}">${esc(name.slice(0, 1).toUpperCase())}</div>`;
  }

  _timingText(route) {
    if (route.timing === "now") return "";
    if (!route.target) return this._t("waiting");
    return `${this._t(route.timing === "arrival" ? "timing_arrival" : "timing_departure")} ${this._clock(route.target)} · ${this._dayLabel(route.target)}`;
  }

  _statusChips(route) {
    if (!route.available) return `<span class="chip warn">${esc(this._t("unavailable"))}</span>`;
    if (route.trips.length && route.next == null) return `<span class="chip bad">${esc(this._t("all_cancelled"))}</span>`;
    const trip = route.trips[this._tripIndex(route)];
    if (trip && trip.status !== "NORMAL") return `<span class="chip warn">${esc(this._t("disrupted"))}</span>`;
    return "";
  }

  _mainHtml(route) {
    const index = this._tripIndex(route);
    if (!route.available) return "";
    if (route.waiting_for_time) return "";
    if (index == null) return `<div class="meta">${esc(this._t(route.trips.length ? "all_cancelled" : "no_trips"))}</div>`;
    const trip = route.trips[index];
    const lines = trip.lines.map((line) => `<span class="chip line">${esc(line)}</span>`).join("");
    return `
      <div class="main">
        ${this._timeHtml(trip.planned_departure, trip.departure, true)}
        ${trip.delay_min > 0 ? `<span class="badge late">+${trip.delay_min} ${esc(this._t("minutes"))}</span>` : ""}
        ${this._trackHtml(null, trip.track, trip.platform_changed)}
      </div>
      <div class="meta">
        <span>→ ${esc(this._clock(trip.arrival))}</span>
        <span>${trip.duration_min} ${esc(this._t("minutes"))}</span>
        <span>${esc(this._t("transfers", trip.transfers))}</span>
        ${this._crowdHtml(trip.crowd)}
        <span class="chips">${lines}</span>
      </div>
      ${trip.messages.map((message) => `<div class="alert">${esc(message)}</div>`).join("")}`;
  }

  _upcomingHtml(route) {
    if (!this._config.show_upcoming || !route.available || route.waiting_for_time) return "";
    const current = this._tripIndex(route);
    const rows = route.trips
      .map((trip, index) => ({ trip, index }))
      .filter(({ index }) => index !== route.next || this._picked.has(route.id))
      .slice(0, this._config.max_upcoming + (this._picked.has(route.id) ? 1 : 0));
    if (!rows.length) return "";
    return `<div class="upcoming">${rows
      .map(
        ({ trip, index }) => `
        <div class="up${trip.cancelled ? " cancelled" : ""}${index === current ? " picked" : ""}" data-action="pick" data-route="${esc(route.id)}" data-index="${index}">
          ${this._timeHtml(trip.planned_departure, trip.departure)}
          <span>${esc(trip.lines.join(" · "))}</span>
          ${trip.delay_min > 0 ? `<span class="late badge">+${trip.delay_min}</span>` : "<span></span>"}
          ${this._trackHtml(null, trip.track)}
        </div>`
      )
      .join("")}</div>`;
  }

  _legHtml(route, leg, index, legs) {
    const walking = leg.travel_type !== "PUBLIC_TRANSIT";
    const key = `${route.id}:${index}`;
    const middle = (leg.stops || []).slice(1, -1);
    const shown = this._stopsShown.has(key);
    const label = walking
      ? this._t("walk")
      : `<span class="chip line">${esc(leg.name)}</span> ${esc(leg.direction ? "→ " + leg.direction : "")}`;
    const wait = index > 0 ? minutesBetween(legs[index - 1].actual_arrival || legs[index - 1].planned_arrival, leg.actual_departure || leg.planned_departure) : null;
    return `
      ${wait != null && wait >= 0 ? `<div class="change">${esc(this._t("wait", wait))}</div>` : ""}
      <div class="leg${walking ? " walk" : ""}${leg.cancelled ? " cancelled" : ""}">
        <div class="node">${this._timeHtml(leg.planned_departure, leg.actual_departure)}<span class="n">${esc(leg.from)}</span>${walking ? "" : this._trackHtml(leg.planned_track, leg.actual_track)}</div>
        <div class="mid">${label}
          ${middle.length ? `<button class="linkbtn" data-action="stops" data-key="${esc(key)}">${esc(this._t("stops", middle.length))} ${shown ? "▴" : "▾"}</button>` : ""}
          ${shown ? `<ul class="stoplist">${middle.map((stop) => `<li><span class="t">${esc(this._clock(stop.actual_departure || stop.planned_departure || stop.actual_arrival || stop.planned_arrival))}</span><span>${esc(stop.name)}</span></li>`).join("")}</ul>` : ""}
          ${leg.messages.map((message) => `<div class="alert">${esc(message)}</div>`).join("")}
        </div>
        <div class="node">${this._timeHtml(leg.planned_arrival, leg.actual_arrival)}<span class="n">${esc(leg.to)}</span>${walking ? "" : this._trackHtml(null, leg.arrival_track)}${leg.exit_side ? `<span class="chip warn">${esc(this._t("exit_side")[leg.exit_side])}</span>` : ""}</div>
      </div>`;
  }

  _detailsHtml(route) {
    if (!this._config.show_details || !route.available) return "";
    const index = this._tripIndex(route);
    if (index == null) return "";
    const open = this._open.has(route.id);
    const trip = route.trips[index];
    return `
      <button class="linkbtn" data-action="details" data-route="${esc(route.id)}">${esc(this._t(open ? "hide_details" : "details"))}</button>
      ${open ? `<div class="timeline">${trip.legs.map((leg, i) => this._legHtml(route, leg, i, trip.legs)).join("")}</div>` : ""}`;
  }

  _routeHtml(route) {
    const edit = this._canEdit()
      ? `<button class="iconbtn" title="${esc(this._t("edit"))}" data-action="edit" data-route="${esc(route.id)}"><ha-icon icon="mdi:pencil"></ha-icon></button>`
      : "";
    return `
      <div class="route${route.id === this._selected ? " selected" : ""}" data-action="select" data-route="${esc(route.id)}">
        <div class="head">
          ${this._personHtml(route.person)}
          <div class="titles">
            <div class="name">${esc(route.name)}</div>
            <div class="ends">${esc(route.from.name)} → ${esc(route.to.name)}</div>
            ${this._timingText(route) ? `<div class="timing">${esc(this._timingText(route))}</div>` : ""}
          </div>
          ${this._statusChips(route)}
          ${edit}
        </div>
        ${this._mainHtml(route)}
        ${this._upcomingHtml(route)}
        ${this._detailsHtml(route)}
      </div>`;
  }

  _riderHtml(rider) {
    const open = this._rider === rider.person;
    const train = rider.train;
    const onTrain = rider.status === "on_train";
    const person = this._personHtml(rider.person) || "";
    const late = train.delay_min > 0 ? `<span class="chip bad">+${train.delay_min} ${esc(this._t("minutes"))}</span>` : "";
    const live = onTrain
      ? `<span class="chip"><span class="pulse${rider.position?.live ? "" : " stale"}"></span>${esc(this._t(rider.position?.live ? "live" : "last_seen"))}</span>`
      : "";
    const direction = train.direction ? `${this._t("towards")} ${train.direction}` : "";
    let lines = "";
    if (onTrain) {
      const next = rider.next;
      const last = rider.last;
      lines = `
        ${next ? `<div class="line"><span>${esc(this._t("next_stop"))}</span><b>${esc(next.name)}</b>${this._timeHtml(next.planned_arrival, next.arrival)}${this._trackHtml(null, next.track)}</div>` : ""}
        ${last && (!next || last.name !== next.name) ? `<div class="line"><span>${esc(this._t("final_stop"))}</span><b>${esc(last.name)}</b>${this._timeHtml(last.planned_arrival, last.arrival)}</div>` : ""}`;
      if (rider.exit) lines += this._exitHtml(rider.exit);
    } else if (rider.boarding) {
      lines = `<div class="line">${esc(this._t("leaves_at", this._clock(rider.boarding.departure), rider.boarding.from))}</div>`;
    }
    return `
      <div class="rider${open ? " open" : ""}" data-action="rider" data-person="${esc(rider.person)}" title="${esc(this._t("follow"))}">
        <div class="head">
          ${person}
          <div class="titles">
            <div class="what">${esc(this._t(onTrain ? "on_train" : "boarding", rider.name, train.name))}</div>
            <div class="sub">${esc(direction)}</div>
          </div>
          ${late}${live}
        </div>
        ${lines}
        ${open ? this._progressHtml(rider) : ""}
      </div>`;
  }

  /** Where to get off, and on which side the doors open. */
  _exitHtml(exit) {
    const side = exit.side ? `<span class="chip warn">${esc(this._t("exit_side")[exit.side])}</span>` : "";
    return `<div class="line"><span>${esc(this._t("exit_label"))}</span><b>${esc(exit.station)}</b>${this._timeHtml(exit.arrival, exit.arrival)}${this._trackHtml(null, exit.track)}${side}</div>`;
  }

  /** Every stop of the train: the ones behind it dimmed, the next one highlighted. */
  _progressHtml(rider) {
    const stops = (rider.stops || []).filter((stop) => stop.stopping);
    if (!stops.length) return "";
    const nextIndex = rider.next ? stops.findIndex((stop) => stop.name === rider.next.name) : stops.length;
    return `<div class="progress">${stops
      .map((stop, i) => {
        const cls = i < nextIndex ? "passed" : i === nextIndex ? "next" : "";
        return `<div class="ps ${cls}">${this._timeHtml(stop.planned_arrival || stop.planned_departure, stop.arrival || stop.departure)}<span class="dot"></span><span>${esc(stop.name)}</span>${this._trackHtml(null, stop.track)}</div>`;
      })
      .join("")}</div>`;
  }

  _boardsHtml() {
    if (!this._config.show_boards || !this._boards.length) return "";
    return `
      <div class="boards">
        <div class="boardhead">${esc(this._t("boards"))}</div>
        ${this._boards.map((board) => this._boardHtml(board)).join("")}
      </div>`;
  }

  _boardHtml(board) {
    const rows = board.departures.slice(0, this._config.max_board);
    const body = !board.available
      ? `<div class="meta">${esc(this._t("unavailable"))}</div>`
      : rows.length
        ? rows
            .map(
              (d) => `
        <div class="dep${d.cancelled ? " cancelled" : ""}">
          ${this._timeHtml(d.planned_departure, d.departure)}
          <span class="to">${esc(d.direction)}<small>${esc(d.name)}</small></span>
          ${d.delay_min > 0 ? `<span class="late badge">+${d.delay_min}</span>` : "<span></span>"}
          ${this._trackHtml(null, d.track, d.platform_changed)}
        </div>`
            )
            .join("")
        : `<div class="meta">${esc(this._t("no_departures"))}</div>`;
    return `<div class="board"><div class="name">${esc(board.name)}</div>${body}</div>`;
  }

  _renderList() {
    if (!this._list) return;
    const routes = this._config.show_routes ? this._visibleRoutes() : [];
    const riders = this._visibleRiders();
    const ridersHtml = riders.length ? `<div class="riders">${riders.map((rider) => this._riderHtml(rider)).join("")}</div>` : "";
    const addbar = this.shadowRoot.querySelector(".addbar");
    addbar.hidden = !this._canEdit();
    addbar.innerHTML = `<button class="btn primary" data-action="add">${esc(this._t("add"))}</button>`;
    if (this._status) {
      this._list.innerHTML = `<div class="status">${esc(this._t(this._status))}</div>`;
    } else if (!routes.length && !riders.length && !this._boards.length) {
      this._list.innerHTML = `<div class="status">${esc(this._t(this._config.show_routes ? "no_routes" : "no_boards"))}</div>`;
    } else {
      const scroll = this._list.scrollTop;
      const hasBoards = !!this._config.show_boards && this._boards.length > 0;
      const tab = !hasBoards ? "routes" : !routes.length ? "boards" : this._tab;
      const seg =
        hasBoards && routes.length
          ? `<div class="seg"><button data-action="tab" data-tab="routes" class="${tab === "routes" ? "on" : ""}">${esc(this._t("routes_tab"))}</button><button data-action="tab" data-tab="boards" class="${tab === "boards" ? "on" : ""}">${esc(this._t("boards"))}</button></div>`
          : "";
      const body = tab === "boards" ? this._boardsHtml() : routes.map((route) => this._routeHtml(route)).join("");
      this._list.innerHTML = ridersHtml + seg + body;
      this._list.scrollTop = scroll;
    }
  }

  _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    const { action, route: routeId, index, key, person, tab } = target.dataset;
    if (action === "tab") {
      event.stopPropagation();
      this._tab = tab;
    } else if (action === "rider") {
      event.stopPropagation();
      this._rider = this._rider === person ? null : person;
      this._selected = null;
      this._trainShown = false;
    } else if (action === "details") {
      event.stopPropagation();
      if (this._open.has(routeId)) this._open.delete(routeId);
      else this._open.add(routeId);
    } else if (action === "pick") {
      event.stopPropagation();
      this._picked.set(routeId, Number(index));
      this._selected = routeId;
    } else if (action === "stops") {
      event.stopPropagation();
      if (this._stopsShown.has(key)) this._stopsShown.delete(key);
      else this._stopsShown.add(key);
    } else if (action === "edit") {
      event.stopPropagation();
      this._openEditor(this._routes.find((route) => route.id === routeId));
      return;
    } else if (action === "add") {
      this._openEditor(null);
      return;
    } else if (action === "select") {
      this._selected = this._selected === routeId ? null : routeId;
      this._rider = null;
    }
    this._renderList();
    this._drawRoute({ fit: true });
  }

  /* ---------- editor ---------- */

  _persons() {
    return Object.values(this._hass?.states || {})
      .filter((s) => s.entity_id.startsWith("person."))
      .map((s) => ({ id: s.entity_id, name: s.attributes.friendly_name || s.entity_id }));
  }

  _timeEntities() {
    return Object.values(this._hass?.states || {})
      .filter(
        (s) =>
          TIME_ENTITY_DOMAINS.includes(s.entity_id.split(".")[0]) ||
          (s.entity_id.startsWith("sensor.") && s.attributes.device_class === "timestamp")
      )
      .map((s) => ({ id: s.entity_id, name: s.attributes.friendly_name || s.entity_id }));
  }

  _openEditor(route) {
    this._editor = {
      id: route?.id || null,
      name: route?.name || "",
      person: route?.person || "",
      from: route ? { code: route.from.code, name: route.from.name } : null,
      to: route ? { code: route.to.code, name: route.to.name } : null,
      via: route?.via ? { code: route.via, name: route.via } : null,
      timing: route?.timing || "now",
      time: (route?.config?.time || "08:00:00").slice(0, 5),
      weekdays: route?.config?.weekdays || WEEKDAYS,
      time_entity: route?.config?.time_entity || "",
      time_offset: route?.config?.time_offset || 0,
    };
    this._renderEditor();
  }

  _closeEditor() {
    this._editor = null;
    this.shadowRoot.querySelector(".editor")?.remove();
  }

  _stationFieldHtml(field, label, required) {
    const chosen = this._editor[field];
    return `
      <div class="field" data-station="${field}">
        <span>${esc(label)}</span>
        <input type="text" data-search="${field}" placeholder="${esc(this._t("search_station"))}" autocomplete="off" ${required ? "required" : ""}>
        <div class="chosen">${chosen ? esc(chosen.name) : ""}</div>
        <div class="suggestions" data-suggestions="${field}" hidden></div>
      </div>`;
  }

  _renderEditor() {
    this.shadowRoot.querySelector(".editor")?.remove();
    const draft = this._editor;
    const persons = this._persons();
    const entities = this._timeEntities();
    const editor = document.createElement("div");
    editor.className = "editor";
    editor.innerHTML = `
      <h3>${esc(this._t(draft.id ? "edit" : "add"))}</h3>
      <label class="field"><span>${esc(this._t("name"))}</span><input type="text" data-field="name" value="${esc(draft.name)}"></label>
      <label class="field"><span>${esc(this._t("person"))}</span>
        <select data-field="person"><option value="">${esc(this._t("none"))}</option>
          ${persons.map((p) => `<option value="${esc(p.id)}"${p.id === draft.person ? " selected" : ""}>${esc(p.name)}</option>`).join("")}
        </select></label>
      ${this._stationFieldHtml("from", this._t("from"), true)}
      ${this._stationFieldHtml("to", this._t("to"), true)}
      ${this._stationFieldHtml("via", this._t("via"), false)}
      <label class="field"><span>${esc(this._t("when"))}</span>
        <select data-field="timing">
          ${["now", "departure", "arrival"].map((mode) => `<option value="${mode}"${mode === draft.timing ? " selected" : ""}>${esc(this._t(mode))}</option>`).join("")}
        </select></label>
      <div class="timed" ${draft.timing === "now" ? "hidden" : ""}>
        <label class="field"><span>${esc(this._t("time"))}</span><input type="time" data-field="time" value="${esc(draft.time)}"></label>
        <div class="field"><span>${esc(this._t("days"))}</span><div class="days">
          ${WEEKDAYS.map((day) => `<label><input type="checkbox" data-day="${day}"${draft.weekdays.includes(day) ? " checked" : ""}>${esc(this._t("weekday")[day])}</label>`).join("")}
        </div></div>
        <label class="field"><span>${esc(this._t("entity"))}</span>
          <select data-field="time_entity"><option value="">${esc(this._t("none"))}</option>
            ${entities.map((e) => `<option value="${esc(e.id)}"${e.id === draft.time_entity ? " selected" : ""}>${esc(e.name)}</option>`).join("")}
          </select></label>
        <label class="field"><span>${esc(this._t("offset"))}</span><input type="number" min="-240" max="240" data-field="time_offset" value="${Number(draft.time_offset)}"></label>
      </div>
      <div class="error" data-error></div>
      <div class="row">
        <button class="btn primary" data-editor="save">${esc(this._t("save"))}</button>
        <button class="btn" data-editor="cancel">${esc(this._t("cancel"))}</button>
        ${draft.id ? `<button class="btn danger" data-editor="delete">${esc(this._t("delete"))}</button>` : ""}
      </div>`;
    this._root.appendChild(editor);
    editor.addEventListener("click", (event) => this._onEditorClick(event));
    editor.addEventListener("input", (event) => this._onEditorInput(event));
    editor.addEventListener("change", (event) => this._onEditorInput(event));
  }

  _onEditorInput(event) {
    const target = event.target;
    const draft = this._editor;
    if (target.dataset.search) {
      this._searchStations(target.dataset.search, target.value);
    } else if (target.dataset.day) {
      const days = new Set(draft.weekdays);
      if (target.checked) days.add(target.dataset.day);
      else days.delete(target.dataset.day);
      draft.weekdays = WEEKDAYS.filter((day) => days.has(day));
    } else if (target.dataset.field) {
      draft[target.dataset.field] = target.type === "number" ? Number(target.value) : target.value;
      if (target.dataset.field === "timing") {
        this.shadowRoot.querySelector(".timed").hidden = target.value === "now";
      }
    }
  }

  _searchStations(field, query) {
    clearTimeout(this._searchTimer);
    const box = this.shadowRoot.querySelector(`[data-suggestions="${field}"]`);
    if (query.trim().length < MIN_SEARCH_LENGTH) {
      box.hidden = true;
      return;
    }
    this._searchTimer = setTimeout(async () => {
      try {
        const found = await this._hass.callWS({ type: "ns_trains/stations", query });
        box.innerHTML = found.map((s) => `<button type="button" data-pick="${field}" data-code="${esc(s.code)}" data-name="${esc(s.name)}">${esc(s.name)}</button>`).join("");
        box.hidden = !found.length;
      } catch (err) {
        box.hidden = true;
      }
    }, SEARCH_DELAY_MS);
  }

  async _onEditorClick(event) {
    const pick = event.target.closest("[data-pick]");
    if (pick) {
      const field = pick.dataset.pick;
      this._editor[field] = { code: pick.dataset.code, name: pick.dataset.name };
      const container = this.shadowRoot.querySelector(`[data-station="${field}"]`);
      container.querySelector(".chosen").textContent = pick.dataset.name;
      container.querySelector("input").value = "";
      container.querySelector(".suggestions").hidden = true;
      return;
    }
    const action = event.target.closest("[data-editor]")?.dataset.editor;
    if (action === "cancel") this._closeEditor();
    else if (action === "save") await this._saveEditor();
    else if (action === "delete") await this._deleteRoute();
  }

  _editorError(message) {
    const box = this.shadowRoot.querySelector("[data-error]");
    if (box) box.textContent = message || "";
  }

  async _saveEditor() {
    const draft = this._editor;
    if (!draft.name.trim() || !draft.from || !draft.to) {
      this._editorError(this._t("pick_station"));
      return;
    }
    const route = {
      name: draft.name.trim(),
      person: draft.person || null,
      from_station: draft.from.code,
      to_station: draft.to.code,
      via_station: draft.via?.code || null,
      timing: draft.timing,
      time: `${draft.time}:00`,
      weekdays: draft.weekdays,
      time_entity: draft.time_entity || null,
      time_offset: Math.round(draft.time_offset || 0),
    };
    if (draft.id) route.id = draft.id;
    try {
      await this._hass.callWS({ type: "ns_trains/save_route", route });
      this._closeEditor();
    } catch (err) {
      this._editorError(`${this._t("save_failed")}: ${err.message || err.code || ""}`);
    }
  }

  async _deleteRoute() {
    const draft = this._editor;
    if (!window.confirm(this._t("confirm_delete", draft.name))) return;
    try {
      await this._hass.callWS({ type: "ns_trains/delete_route", route_id: draft.id });
      this._closeEditor();
    } catch (err) {
      this._editorError(`${this._t("save_failed")}: ${err.message || err.code || ""}`);
    }
  }

  /* ---------- map ---------- */

  async _initMap() {
    const container = this.shadowRoot.querySelector(".map");
    try {
      const { L, css } = await loadLeaflet();
      if (!container.isConnected) return; // card was rebuilt meanwhile
      this._L = L;
      const style = document.createElement("style");
      style.textContent = css;
      this.shadowRoot.appendChild(style);
      this._map = L.map(container, { zoomControl: true, attributionControl: true });
      this._map.attributionControl.setPrefix(false);
      this._routeLayer = L.layerGroup().addTo(this._map);
      this._applyTiles();
      // Fit once the container has a real size, otherwise Leaflet picks a wrong zoom
      this._mapObserver = new ResizeObserver(() => {
        this._map.invalidateSize();
        if (!this._fitted && container.clientWidth > 0) {
          this._fitted = true;
          this._drawRoute({ fit: true });
        }
      });
      this._mapObserver.observe(container);
      this._drawRoute();
    } catch (err) {
      this._status = this._status || null;
    }
  }

  _applyTiles() {
    if (!this._map || !this._L) return;
    this._tiles?.remove();
    this._labels?.remove();
    // Esri basemaps need no API key and no referrer (OpenStreetMap blocks the Home Assistant app)
    const esri = (path) => `https://server.arcgisonline.com/ArcGIS/rest/services/${path}/MapServer/tile/{z}/{y}/{x}`;
    const options = { maxZoom: 19, maxNativeZoom: this._dark ? 16 : 19, attribution: "Tiles © Esri" };
    this._tiles = this._L.tileLayer(esri(this._dark ? "Canvas/World_Dark_Gray_Base" : "World_Street_Map"), options).addTo(this._map);
    this._tiles.bringToBack();
    if (this._dark) {
      this._labels = this._L.tileLayer(esri("Canvas/World_Dark_Gray_Reference"), { ...options, pane: "shadowPane" }).addTo(this._map);
    }
  }

  /** The points of a leg: its stops when they have positions, else a straight line from start to end. */
  _legPath(leg) {
    const stops = (leg.stops || []).filter((s) => s.lat != null && s.lng != null).map((s) => [s.lat, s.lng]);
    if (stops.length >= 2) return stops;
    if (leg.from_lat != null && leg.to_lat != null) return [[leg.from_lat, leg.from_lng], [leg.to_lat, leg.to_lng]];
    return [];
  }

  /** The shown journey of the selected route, or of every visible route when none is selected. */
  _drawRoute({ fit = false } = {}) {
    if (!this._map || !this._L) return;
    if (this._rider && this._riders.some((rider) => rider.person === this._rider && rider.stops?.length)) {
      this._drawRider({ fit });
      return;
    }
    this._rider = null;
    this._trainMarker?.remove();
    this._trainMarker = null;
    const L = this._L;
    this._routeLayer.clearLayers();
    const visible = this._visibleRoutes();
    const routes = this._selected ? visible.filter((r) => r.id === this._selected) : visible;
    const points = [];

    const endpoint = (point, letter, color, label) =>
      L.marker(point, {
        icon: L.divIcon({ className: "", html: `<div class="endpoint" style="background:${color}">${letter}</div>`, iconSize: [26, 26], iconAnchor: [13, 13] }),
        keyboard: false,
        zIndexOffset: 500,
      })
        .bindTooltip(esc(label), { direction: "top", offset: [0, -12] })
        .addTo(this._routeLayer);

    for (const route of routes) {
      const index = this._tripIndex(route);
      const legs = index != null ? route.trips[index].legs : [];
      for (const leg of legs) {
        const path = this._legPath(leg);
        if (path.length < 2) continue;
        const walking = leg.travel_type !== "PUBLIC_TRANSIT";
        L.polyline(path, { color: "#fff", weight: walking ? 6 : 9, opacity: 0.9, lineCap: "round", interactive: false }).addTo(this._routeLayer);
        L.polyline(path, { color: walking ? "#78909c" : NS_BLUE, weight: walking ? 4 : 6, dashArray: walking ? "1 8" : null, lineCap: "round", interactive: false }).addTo(this._routeLayer);
        points.push(...path);
      }
      const first = legs[0];
      const last = legs[legs.length - 1];
      if (first?.from_lat != null) endpoint([first.from_lat, first.from_lng], "A", "#2e7d32", route.from.name);
      if (last?.to_lat != null) endpoint([last.to_lat, last.to_lng], "B", "#c62828", route.to.name);
    }
    if (fit) {
      const bounds = points.length ? L.latLngBounds(points) : L.latLngBounds(NETHERLANDS);
      const options = { padding: [60, 60], maxZoom: 13 };
      // Leaflet can only animate from a view it already has: the first fit jumps there
      if (this._viewSet) this._map.flyToBounds(bounds, { ...options, duration: 0.7 });
      else this._map.fitBounds(bounds, options);
      this._viewSet = true;
    }
  }

  /** The line of the followed train with its stops, and the train itself where it is now. */
  _drawRider({ fit = false } = {}) {
    const L = this._L;
    const rider = this._riders.find((r) => r.person === this._rider);
    this._routeLayer.clearLayers();
    const path = rider.stops.map((stop) => [stop.lat, stop.lng]);
    L.polyline(path, { color: "#fff", weight: 9, opacity: 0.9, lineCap: "round", interactive: false }).addTo(this._routeLayer);
    L.polyline(path, { color: NS_BLUE, weight: 6, lineCap: "round", interactive: false }).addTo(this._routeLayer);
    const nextName = rider.next?.name;
    for (const stop of rider.stops.filter((s) => s.stopping)) {
      const isNext = stop.name === nextName;
      L.circleMarker([stop.lat, stop.lng], {
        radius: isNext ? 9 : 5,
        color: NS_BLUE,
        weight: 3,
        fillColor: isNext ? NS_BLUE : "#fff",
        fillOpacity: 1,
      })
        .bindTooltip(`${esc(stop.name)} ${esc(this._clock(stop.arrival || stop.departure))}`, { direction: "top" })
        .addTo(this._routeLayer);
    }
    if (rider.position) this._moveTrain([rider.position.lat, rider.position.lng]);
    if (fit || !this._trainShown) {
      this._trainShown = true;
      const points = rider.position ? [...path, [rider.position.lat, rider.position.lng]] : path;
      const bounds = L.latLngBounds(points);
      const options = { padding: [50, 50], maxZoom: 12 };
      if (this._viewSet) this._map.flyToBounds(bounds, { ...options, duration: 0.7 });
      else this._map.fitBounds(bounds, options);
      this._viewSet = true;
    }
  }

  /** The train marker glides to its new position instead of jumping (the position comes every few seconds). */
  _moveTrain(point) {
    const L = this._L;
    if (!this._trainMarker) {
      const icon = L.divIcon({
        className: "trainmark",
        html: `<div class="trainicon"><svg viewBox="0 0 24 24"><path d="${TRAIN_ICON_PATH}"/></svg></div>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17],
      });
      this._trainMarker = L.marker(point, { icon, keyboard: false, zIndexOffset: 1000 }).addTo(this._map);
      return;
    }
    // Moved by hand, frame by frame: a CSS transition would make the marker lag behind the map while zooming
    const from = this._trainMarker.getLatLng();
    const started = performance.now();
    cancelAnimationFrame(this._glide);
    const step = (now) => {
      const f = Math.min(1, (now - started) / GLIDE_MS);
      this._trainMarker?.setLatLng([from.lat + (point[0] - from.lat) * f, from.lng + (point[1] - from.lng) * f]);
      if (f < 1) this._glide = requestAnimationFrame(step);
    };
    this._glide = requestAnimationFrame(step);
  }
}

const GLIDE_MS = 1200;
const TRAIN_ICON_PATH =
  "M12,2C8,2 4,2.5 4,6V15.5A3.5,3.5 0 0,0 7.5,19L6,20.5V21H8.23L10.23,19H14L16,21H18V20.5L16.5,19A3.5,3.5 0 0,0 20,15.5V6C20,2.5 16,2 12,2M7.5,17A1.5,1.5 0 0,1 6,15.5A1.5,1.5 0 0,1 7.5,14A1.5,1.5 0 0,1 9,15.5A1.5,1.5 0 0,1 7.5,17M11,10H6V6H11V10M13,10V6H18V10H13M16.5,17A1.5,1.5 0 0,1 15,15.5A1.5,1.5 0 0,1 16.5,14A1.5,1.5 0 0,1 18,15.5A1.5,1.5 0 0,1 16.5,17Z";

const EDITOR_SCHEMA = [
  { name: "show_map", selector: { boolean: {} } },
  { name: "show_upcoming", selector: { boolean: {} } },
  { name: "max_upcoming", selector: { number: { min: 1, max: 5, step: 1, mode: "slider" } } },
  { name: "show_person", selector: { boolean: {} } },
  { name: "show_details", selector: { boolean: {} } },
  { name: "show_edit", selector: { boolean: {} } },
  { name: "show_riders", selector: { boolean: {} } },
  { name: "show_routes", selector: { boolean: {} } },
  { name: "show_boards", selector: { boolean: {} } },
  { name: "max_board", selector: { number: { min: 1, max: 10, step: 1, mode: "slider" } } },
  { name: "my_routes_only", selector: { boolean: {} } },
  { name: "person", selector: { entity: { domain: "person" } } },
  { name: "height", selector: { number: { min: 300, max: 1400, step: 10, mode: "slider", unit_of_measurement: "px" } } },
];
const EDITOR_LABELS = {
  nl: {
    show_map: "Kaart tonen (uit = alleen de lijst)",
    show_upcoming: "Volgende reizen tonen",
    max_upcoming: "Aantal volgende reizen",
    show_person: "Persoon bij de route tonen",
    show_details: "Reisdetails tonen (haltes, sporen, overstappen, storingen)",
    show_edit: "Routes toevoegen en aanpassen in de kaart (alleen voor beheerders)",
    show_riders: "Tonen wie er in de trein zit, met de trein live op de kaart",
    show_routes: "Lijst met routes tonen (uit = alleen wie in de trein zit en/of de borden)",
    show_boards: "Vertrekborden van de toegevoegde stations tonen",
    max_board: "Aantal vertrekkende treinen per bord",
    my_routes_only: "Alleen mijn routes (de persoon die bij jouw gebruiker hoort)",
    person: "Alleen routes van deze persoon (leeg = alle routes)",
    height: "Hoogte van de kaart op brede schermen",
  },
  en: {
    show_map: "Show the map (off = list only)",
    show_upcoming: "Show the following journeys",
    max_upcoming: "Number of following journeys",
    show_person: "Show the person of the route",
    show_details: "Show journey details (stops, platforms, transfers, disruptions)",
    show_edit: "Add and edit routes in the card (admins only)",
    show_riders: "Show who is in a train, with the train live on the map",
    show_routes: "Show the list of routes (off = only who is in a train and/or the boards)",
    show_boards: "Show the departure boards of the stations you added",
    max_board: "Departures per board",
    my_routes_only: "Only my routes (the person linked to your user)",
    person: "Only routes of this person (empty = all routes)",
    height: "Card height on wide screens",
  },
};
const EDITOR_DEFAULTS = {
  show_map: true,
  show_upcoming: true,
  max_upcoming: 3,
  show_person: true,
  show_details: true,
  show_edit: true,
  show_riders: true,
  show_routes: true,
  show_boards: true,
  max_board: 5,
  my_routes_only: false,
  height: 520,
};

class NsTrainsCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    // Home Assistant hands back what we just emitted: keep the form as it is then, otherwise
    // clearing a field (to type a new number) would snap back to the default straight away.
    if (JSON.stringify(config) !== this._emitted) this._data = { ...EDITOR_DEFAULTS, ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.schema = EDITOR_SCHEMA;
      this._form.computeLabel = (schema) => EDITOR_LABELS[(this._hass?.language || "en").startsWith("nl") ? "nl" : "en"][schema.name] || schema.name;
      this._form.addEventListener("value-changed", (event) => {
        this._data = event.detail.value;
        this._emitted = JSON.stringify(this._data);
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._data }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._data;
  }
}

customElements.define("ns-trains-card", NsTrainsCard);
customElements.define("ns-trains-card-editor", NsTrainsCardEditor);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "ns-trains-card",
  name: "NS",
  description: "Train journeys per route with delay, platform, stops and a map.",
  preview: false,
  documentationURL: "https://github.com/vinnie1234/HomeAssistantNS",
});
