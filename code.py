"""Animate a trail map"""

import json
import os
import time

import adafruit_connection_manager
import adafruit_datetime
import adafruit_logging
import adafruit_requests
import board
import busio
import neopixel
import random
import rtc
import supervisor
import wifi
from adafruit_datetime import datetime
from adafruit_led_animation.animation.SparklePulse import SparklePulse
from adafruit_led_animation.group import AnimationGroup
from adafruit_requests import OutOfRetries
from circuitpython_parse import urlencode
from uart_handler import UartHandler


logger = adafruit_logging.getLogger('code.py')
logger.setLevel(adafruit_logging.INFO)
console_handler = adafruit_logging.StreamHandler()
logger.addHandler(console_handler)


SECONDS_BETWEEN_API_CALLS = 60
MOUNTAIN_STATUS_URL = "https://digital-gw.azmtn.com/uiservice/api/v1/resorts"
CURRENT_TIME_BASE_URL = "https://timeapi.io/api/v1/time/current/zone"


RED = (255, 0, 0)
DIM_RED = (10, 0, 0)
GREEN = (0, 255, 0)
DIM_GREEN = (0, 10, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 125, 0)
BLUE_PURPLE = (147, 112, 219)
PURPLE = (128, 0, 128)
DIM_PURPLE = (10, 0, 6)
CYAN = (0, 150, 150)
GREEN_CYAN = (0, 255, 50)
TEAL = (0, 128, 128)
ORANGE = (255, 40, 0)
DIM_ORANGE = (64, 10, 0)
PINK = (152, 12, 90)
WHITE = (255, 255, 255)
FLESH_OCHRE = (64, 14, 5)
GOLD_SEVEN = (100, 67, 0)
BROWN = (65, 16, 16)
CORAL = (255, 127, 79)
RED_ORANGE = (64, 6, 0)
ORANGE_RED_THREE = (80, 22, 0)
OFF = (0, 0, 0)

UNKNOWN = PURPLE

TRAIL_COLORS = {
    "OUT_OF_PERIOD": DIM_ORANGE,
    "FORECAST": YELLOW,
    "DELAYED": FLESH_OCHRE,
    "CLOSED": DIM_ORANGE,
    "STOPPED": FLESH_OCHRE,  # closed for racing
    "OPEN": CYAN,
}

HIGHLIGHTED_TRAIL_COLORS = {
    "OUT_OF_PERIOD": PINK,
    "FORECAST": YELLOW,
    "CLOSED": PINK,
    "STOPPED": PURPLE,  # closed for racing
    "OPEN": BLUE,
}

LIFT_COLORS = {
    "OUT_OF_PERIOD": RED,
    "FORECAST": YELLOW,
    "SCHEDULED": YELLOW,
    "ON_HOLD": YELLOW,
    "CLOSED": RED,
    "STOPPED": YELLOW,
    "OPEN": GREEN,
}

def load_board_definition(board_definition_file):
    with open(board_definition_file) as fp:
        return json.load(fp)

class TrailMap:
    def __init__(self):
        # Get WiFi details, ensure these are setup in settings.toml
        self._wifi_ssid = os.getenv("WIFI_SSID")
        self._wifi_password = os.getenv("WIFI_PASSWORD")
        # Initalize Wifi, Socket Pool, Request Session
        pool = adafruit_connection_manager.get_radio_socketpool(wifi.radio)
        ssl_context = adafruit_connection_manager.get_radio_ssl_context(wifi.radio)
        self._requests = adafruit_requests.Session(pool, ssl_context)

        # get info for setting time
        self._turn_on_time = adafruit_datetime.time.fromisoformat(os.getenv("TURN_ON_TIME"))
        self._turn_off_time = adafruit_datetime.time.fromisoformat(os.getenv("TURN_OFF_TIME"))
        self._timezone = os.getenv("TIMEZONE")
        self._rtc = rtc.RTC()
        self._last_time_update = None

        # get info for status API
        self._api_client_id = os.getenv("API_CLIENT_ID")
        self._api_client_secret = os.getenv("API_CLIENT_SECRET")

        # set up the pixel strand.  auto_write is false to avoid lots of extraneous writes
        trails_to_highlight = os.getenv("TRAILS_TO_HIGHLIGHT")
        if trails_to_highlight:
            self._trails_to_highlight = trails_to_highlight.split(",")
        else:
            self._trails_to_highlight = []
        brightness = float(os.getenv("BRIGHTNESS"))
        board_definition_file = os.getenv("BOARD_DEFINITION_FILE")
        
        self._board = load_board_definition(board_definition_file)

        # set up the UART logger for debug purposes
        if "uart" in self._board:
            uart_config = self._board["uart"]
            tx_pin = getattr(board, uart_config["tx_pin"])
            rx_pin = getattr(board, uart_config["rx_pin"])
            baudrate = uart_config["baudrate"]
            logger.info(f"Adding UART logger on pin {tx_pin}, baud={baudrate}")
            uart = busio.UART(tx_pin, rx_pin, baudrate=baudrate)
            logger.addHandler(UartHandler(uart))

        self._map_name = self._board["api_info"]["map_name"]
        mountain_id = self._board["api_info"]["mountain_id"]
        self._status_url = f"{MOUNTAIN_STATUS_URL}/{mountain_id}/maps"
        
        # set up the pixel strands to match the board definition
        self._pixels = {}
        for pin_name, leds in self._board["led_strands"].items():
            pin = getattr(board, pin_name)
            pixels = neopixel.NeoPixel(pin, len(leds), brightness=brightness, auto_write=False)
            self._pixels[pin_name] = pixels


    def run(self):
        logger.info("Running TrailMap")
        self.play_startup_animation()

        connected = self.connect_to_wifi()
        if not connected:
            logger.error("Could not connect to WiFi, exiting and rebooting")
            # consider microcontroller.reset() instead
            supervisor.reload()

        # we only want to animate the first time we startup or shutdown
        should_play_startup_animation = False
        should_play_shutdown_animation = True
        loop_count = 0
        logging_frequency = 1
        while True:
            # every hour, we call the time API again, to check for daylight savings updates
            self.set_time_if_needed()
            if self.in_display_hours():
                if should_play_startup_animation:
                    logger.info("First time in display hours today, playing startup animation.")
                    should_play_startup_animation = False
                    self.play_startup_animation()

                if loop_count % logging_frequency == 0:
                    logger.info(f"Fetching mountain status on loop iteration {loop_count}")
                current_status = self.get_mountain_status()
                self.display_status(current_status)
                
                should_play_shutdown_animation = True
            else:
                if should_play_shutdown_animation:
                    logger.info("First time outside display hours today, playing shutdown animation")
                    should_play_shutdown_animation = False
                    self.play_shutdown_animation()

                if loop_count % logging_frequency == 0:
                    logger.info(f"Keeping LEDs dark on loop iteration {loop_count}")
                self.display_dark()

                should_play_startup_animation = True
            time.sleep(SECONDS_BETWEEN_API_CALLS)
            loop_count += 1
    

    def connect_to_wifi(self):
        for attempt in range(1, 11):
            logger.info(f"Connecting to WIFI, attempt {attempt} of 10: {self._wifi_ssid}...")
            try:
                # Connect to the Wi-Fi network
                wifi.radio.connect(self._wifi_ssid, self._wifi_password)
                rssi = wifi.radio.ap_info.rssi
                logger.info(f"✅ Connected to Wifi {self._wifi_ssid} with rssi {rssi}")
                return True
            except OSError as e:
                logger.error(f"❌ OSError: {e}")
        return False

    def set_time(self):
        params = {
            "timezone": self._timezone,
        }
        encoded_params = urlencode(params)
        time_url = f"{CURRENT_TIME_BASE_URL}?{encoded_params}"
        for attempt in range(1, 11):
            logger.info(f"Fetching time from {time_url}, attempt {attempt} of 10")
            try:
                # TODO recreate the requests session here, since we do this every hour?
                with self._requests.get(time_url) as response:
                    logger.info(f"Got response from {time_url}")
                    status_code = response.status_code
                    if status_code == 200:
                        try:
                            current_time_str = response.json()["date_time"]
                            current_datetime = datetime.fromisoformat(current_time_str)
                            logger.info(f"Setting time to {current_datetime}")
                            self._rtc.datetime = current_datetime.timetuple()
                            self._last_time_update = time.monotonic()
                            return True
                        except ValueError as e:
                            logger.error(f"Could not fetch current time, {status_code} response: {response.content}")
                            logger.exception(e)
                    else:
                        logger.error(f"Could not fetch current time, {status_code} response: {response.content}")
            except OutOfRetries as e:
                logger.error(f"Connection error while fetching current time, retrying")
            except Exception as e:
                logger.error(f"Unknown error fetching curring time: {e}, retrying")
                logger.exception(e)
            time.sleep(5)
        return False
            

    def set_time_if_needed(self):
        current_time = datetime.now()
        if self._last_time_update is None or time.monotonic() - self._last_time_update >= 3600:
            logger.info(f"Current time is {current_time}, checking time API again")
            self.set_time()
        

    def get_mountain_status(self):
        logger.debug(f" | GET {self._map_name} Status: {self._status_url}")
        headers = {
            "client_id": self._api_client_id,
            "client_secret": self._api_client_secret,
            "User-Agent": None,
        }
        with self._requests.get(self._status_url, headers=headers) as response:
            full_data = response.json()
            simplified_status = self.simplify_mountain_status(full_data)
            logger.debug(f" | ✅ Current {self._map_name} status: {simplified_status}")
        logger.debug("-" * 80)
        return simplified_status

    def simplify_mountain_status(self, full_status: dict) -> dict:
        lifts = dict()
        trails = dict()
        for mountain in full_status:
            if mountain["mapName"] != self._map_name:
                continue

            trails = status_list_to_status_map(mountain["trails"])
            lifts = status_list_to_status_map(mountain["lifts"])

            return {"lifts": lifts, "trails": trails}

        return None


    def display_status(self, status):
        """
        Light up the LEDS according to status
        """
        for pin_name in self._board["led_strands"].keys():
            leds = self._board["led_strands"][pin_name]
            pixels = self._pixels[pin_name]
            for i in range(len(leds)):
                item = leds[i]
                name = item["name"]
                # debugging help when trail names change
                if item["type"] == "TRAIL" and name not in status["trails"]:
                    logger.error(f"Unknown trail {name}")
                if item["type"] == "LIFT" and name not in status["lifts"]:
                    logger.error(f"Unknown lift {name}")

                # check the status
                if item["type"] == "TRAIL" and name in self._trails_to_highlight:
                    item_status = status["trails"].get(name)
                    color = HIGHLIGHTED_TRAIL_COLORS.get(item_status, UNKNOWN)
                elif item["type"] == "TRAIL":
                    item_status = status["trails"].get(name)
                    color = TRAIL_COLORS.get(item_status, UNKNOWN)
                elif item["type"] == "LIFT":
                    item_status = status["lifts"].get(name)
                    color = LIFT_COLORS.get(item_status, UNKNOWN)
                # the non-PCB boards have some LEDs dangling in the back that should never be illuminated
                elif item["type"] == "BLANK":
                    color = OFF
                else:
                    logger.error(f"Unknown type for {name}: {item["type"]}")
                    color = UNKNOWN
                pixels[i] = color
            logger.debug(f"Lighting up pixel strand {pin_name} to {pixels}")
            pixels.show()

    def display_dark(self):
        """
        Turn off all the LEDs
        """
        for pin_name, pixels in self._pixels.items():
            pixels.fill(OFF)
            pixels.show()

    def in_display_hours(self):
        """
        Return true if the current time is between the ON and OFF times
        """
        current_time = datetime.now().time()
        return self._turn_on_time <= current_time <= self._turn_off_time

    def play_startup_animation(self):
        logger.info("Playing startup animation")
        return self.animate_random_to_color(BLUE)
        #return self.animate_snowflakes()

    def play_shutdown_animation(self):
        logger.info("Playing shutdown animation")
        # TODO better animation would get dimmer over time, perhaps last longer than the startup
        return self.animate_random_to_color(OFF)
        #return self.animate_snowflakes()

    def animate_random_to_color(self, color):
        all_leds = []
        for pin, pixels in self._pixels.items():
            for pixel_index in range(0, len(pixels)):
                all_leds.append((pin, pixel_index))
        shuffle(all_leds)
        for pin, pixel_index in all_leds:
            self._pixels[pin][pixel_index] = color
            self._pixels[pin].show()
            time.sleep(0.03)


    def animate_snowflakes(self):
        all_animations = [SparklePulse(pixels, speed=0.05, color=BLUE) for pixels in self._pixels.values()]
        all_strands = AnimationGroup(
            *all_animations,
            sync=True,
        )
        animation_end = time.monotonic() + 5
        while time.monotonic() < animation_end:
            all_strands.animate()

def status_list_to_status_map(object_list):
    result = {}
    for object in object_list:
        if "data" not in object or "name" not in object["data"] or "openingStatus" not in object["data"]:
            logger.warning(f"Could not find lift/trail name or status in {object}")
            continue
        name = object["data"]["name"]
        status = object["data"]["openingStatus"]
        result[name] = status
    return result

def shuffle(the_list):
    """
    The CircuitPython random module does not include shuffle(), so we implement the Fischer-Yates algorithm
    (mostly sourced from Wikipedia)
    """
    for i in range(1, len(the_list)):
        j = random.randrange(0, i + 1)
        original_i = the_list[i]
        the_list[i] = the_list[j]
        the_list[j] = original_i

try:
    TrailMap().run()
except Exception as e:
    logger.error(f"Unknown error running trailmap ({e}), exiting and rebooting")
    logger.exception(e)
    # consider microcontroller.reset() instead
    supervisor.reload()