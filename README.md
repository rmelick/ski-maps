# ski-maps
Welcome to the `ski-maps` repository.  This contains the code that runs on your
trail map, fetches the trail and lift status from the mountain APIs, and updates
the display.

# Initial Setup
Please follow these instructions to setup your board the first time you receive it.

1. Make sure your trail map is not plugged into the wall power.
1. Connect a USB cable to the back of your trail map.  It should appear similar to a flash drive on your computer, named CIRCUITPY.
1. On the CIRCUITPY drive will be a file called `settings.toml`.  Open that file and set these required settings
    * `WIFI_SSID` should be set to the name of the WiFi network you want
      your map to connect to
    * `WIFI_PASSWORD` should be set to the password of that WiFi network
1. You may also be interested to modify other settings, but the defaults
  should be usable
    * `TRAILS_TO_HIGHLIGHT` allows you to set your favorite trails.  They
    will use a special set of colors when Open or Closed, so they are easier
    to pick out from a distance.
    * `BRIGHTNESS` allows you to control the brightness.  Full brightness
    can be very bright.
    * `TURN_ON_TIME` and `TURN_OFF_TIME` control when the map is lit. 
    Outside those times it will be dark. 
    * `TIMEZONE` should be set to your timezone, so the map can react
    correctly to Daylight Savings Time.  Values must be in the 
    [IANA timezone database](https://www.iana.org/time-zones).
    * Read through the rest of the `settings.toml` file for other settings
    that may interest you.
1. "Eject" or "Safely Remove" the CIRCUITPY drive from your operating system.
1. Unplug the USB cable, and plug in the 5 Volt power adapter.  Make sure the
small switch below the 5V power input is down in the "ON" position

# Updating board software
Occassionally, you may be asked to update the software running on your trail map.
This will usually happen because someone else has had a problem with their map,
and a software update was required to fix the problem or prevent it from happening
to your map.

You can find the latest software here in Github, on the 
[Releases](https://github.com/rmelick/ski-maps/releases) page.

1. Download the "Source Code (zip)" from the release, and extract it somewhere on your computer.
1. Unplug your trail map from wall power.
1. Connect a USB cable to the back of your trail map.  It should appear similar to a flash drive on your computer, named CIRCUITPY.
1. Open the CIRCUITPY folder, and copy all the files from the Source Code zip you downloaded in step 1.
1. If any new settings were added (read the Release Notes), you will need to open the `settings.toml` 
    on the CIRCUITPYTHON drive and add the new settings.  You can find default values for those settings in
    `default_settings.toml`.
1. Once all files have finished copying, and `settings.toml` has been 
updated if necessary, "eject" the CIRCUITPY drive, unplug the USB cable, 
and plug the trail map back into wall power.
1. You are done!  Congratulations, you are running the latest software :).

# Questions and Support
If you have questions or need support, please do the following:
1. Take a picture of your trail map while it is in the bad state.
1. Note down the time (and timezone) of when you first noticed the error.
1. Send an email with the picture and time, and any other information you think might be useful


# Details for Advanced Users
## How it works
### The hardware
#### Brains
The "brains" of this board is an ESP32-S3 development board called the Xiao ESP32-S3.
There are many ESP32-S3 boards out there, this one is available from 
[Seeed Studio](https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html).
The ESP32-S3 was chosen for two main reasons:
* It has a large amount of additional memory (`PSRAM`) built into the chip,
so it is able to download the large API response from the mountain and parse it
to extract the trail and lift status.
* It includes good USB support, which allows the trail map to appear like a flash
drive, making it easy for users to configure

#### LEDs
The LEDs are "Neopixel" style individually addressable LEDs, connected in a long
chain.  Each LED is actually made up of three LEDS (a Red, Green, and Blue).
The ESP32 sets the brightness of each R, G, and B of each LED.  The exact model
of LED used is the `SK6803MINI-E-001` by OPSCO Optoelectronics.  They were chosen
because they are "reverse mount" (they mount to the underside of the board and so do
not obscure the map), and because they are able to be set to a very low brightness
if needed.  To learn more about Neopixel style LEDs, 
[Adafruit has a nice website](https://learn.adafruit.com/adafruit-neopixel-uberguide/the-magic-of-neopixels).

#### PCB
The board was manufactured by a company called JLCPCB, based in Hong Kong.  Design
files should be accessible at [this link](https://oshwlab.com/reginaldthebutler/project_wodaeyid), but there have been some permissions issues.  JLCPCB was chosen
because they offer the multi-color silkscreen printing used to reproduce the trail
map picture on the front.

### The Software
#### "Operating System"
The ESP32 uses [CircuitPython](https://circuitpython.org/), so that the main program
can be written in python.  [MicroPython](https://micropython.org/) would have been
the preferred choice, but CircuitPython was chosen because it had much better
support for having the ESP32 show up just like a flash drive, making it much easier
for users to modify their configuration

#### code.py
The main program is all written in `code.py`, which runs every time the ESP32 powers
up.  I encourage you to read through `code.py` or modify it to suit your needs.  I
also welcome new feature by making a Pull Request here in Github.

## How to set up a board from scratch
These instructions should not be needed by a regular user, but are useful if you
ever need to do a complete reset.  They are also useful to me, as I set up boards
after I get them from the factory.

1. Install the latest [CircuitPython for the XIAO ESP32-S3](https://circuitpython.org/board/seeed_xiao_esp32s3/).
The recommended way is to use the Installer Wizard, and choose the "Full Install"
1. Install the latest `ski-maps` release (as detailed at the top of this README).
1. Copy the `default_settings.toml` to `settings.toml` on the CIRCUITPY device.
1. Set the `API_CLIENT_ID` and `API_CLIENT_SECRET` in `settings.toml`
1. Test by setting `WIFI_SSID` and `WIFI_PASSWORD` and rebooting
1. Clear  `WIFI_SSID` and `WIFI_PASSWORD`.
1. The board should now be ready to give to an end user!

## How to listen to the serial port
1. The serial port settings can be found in the board definition, in "uart".
1. Connect your USB<>Serial adapter to your laptop, and to the correct pins on the ESP32.
1. You can use a terminal program like [tio](https://github.com/tio/tio)
```
tio --timestamp --timestamp-format iso8601 --log /dev/ttyUSB0
```