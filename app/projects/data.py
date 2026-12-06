"""DIY projects shown under /projects.

Each project is a plain dict so the templates can render it without a database.
Add a project by appending to PROJECTS with a unique slug. `flasher_type`
decides the flash popup: "esp8266" uses the built-in Web Serial (esptool-js)
flasher; "external" links out to that project's own browser flasher.
"""

# Shared shop pages (reused across builds); we never quote prices we can't verify.
BUY_BREADBOARD = "https://robocraze.com/products/half-breadboard"
BUY_JUMPERS = "https://robocraze.com/products/m2m-jumper-wires-20cm-40pcs"
BUY_BUTTONS = "https://robocraze.com/products/4-pins-dip-momentary-square-tactile-push-button-switch-10-pieces-6x6x5mm"

# ── WiFi Pentesting Device (ESP8266) ─────────────────────────────
WB_REPO = "https://github.com/gamkers/WIFI_BlueTeaming"
WB_FLASHER = "https://gamkers.github.io/WIFI_BlueTeaming/"
FW_RED = "https://raw.githubusercontent.com/gamkers/WIFI_BlueTeaming/main/firmware/ESP8266%20Deauther%20%2B%20OLED.bin"
FW_BLUE = "https://raw.githubusercontent.com/gamkers/WIFI_BlueTeaming/main/firmware/esp8266_deauth_detector_buttons.bin"

WIFI_PENTEST = {
    "slug": "wifi-pentest-device",
    "title": "WiFi Pentesting Device",
    "hero": {"pre": "Build a", "accent": "WiFi", "post": "pentesting device."},
    "eyebrow": "ESP8266 · DIY build",
    "tagline": "Build a pocket ESP8266 that can attack or defend 2.4 GHz WiFi, with an OLED and three buttons.",
    "summary": (
        "A hands-on build: solder nothing, just wire a NodeMCU ESP8266, a 0.96\" OLED "
        "and three buttons on a breadboard, then flash it in the browser. Pick the "
        "red-team firmware (a WiFi deauther) or the blue-team firmware (a passive attack "
        "detector) and watch it come alive."
    ),
    "level": "Beginner",
    "time": "About 1 hour",
    "cost": "Low cost · all parts from one shop",
    "tags": ["ESP8266", "WiFi", "Red team", "Blue team", "Hardware"],
    "repo": WB_REPO,
    "web_flasher": WB_FLASHER,
    "warning": (
        "The red-team deauther transmits and can knock devices off WiFi. Only use it on "
        "your own network, or one you have written permission to test. The blue-team "
        "detector is fully passive and legal to run anywhere."
    ),
    "components": [
        {"name": "NodeMCU ESP8266 V3 (LoLin, CH340)", "qty": "× 1",
         "role": "The brain and WiFi radio. Flashes over USB.",
         "url": "https://robocraze.com/products/nodemcu-esp8266-v3-wifi-development-board-lolin-ch340"},
        {"name": "0.96\" OLED display (SSD1306, I2C, 4-pin)", "qty": "× 1",
         "role": "The screen: radar UI, alerts and the pet face.",
         "url": "https://robocraze.com/products/0-96in-oled-display-module-4pin"},
        {"name": "Half breadboard", "qty": "× 1", "role": "Holds everything together, no soldering.", "url": BUY_BREADBOARD},
        {"name": "Male-to-male jumper wires (20 cm, 40 pcs)", "qty": "× 1 pack",
         "role": "Wires the OLED and buttons to the board.", "url": BUY_JUMPERS},
        {"name": "Tactile push buttons (6×6×5 mm, 4-pin)", "qty": "× 3 (pack of 10)",
         "role": "UP, OK and DOWN to drive the menu.", "url": BUY_BUTTONS},
    ],
    "diagram": "wifi",
    "board_label": "NodeMCU",
    "wiring": [
        {"part": "OLED VCC", "pin": "3V3", "gpio": "", "group": "oled"},
        {"part": "OLED GND", "pin": "GND", "gpio": "", "group": "oled"},
        {"part": "OLED SDA", "pin": "D1", "gpio": "GPIO5", "group": "oled"},
        {"part": "OLED SCL", "pin": "D2", "gpio": "GPIO4", "group": "oled"},
        {"part": "Button UP → GND", "pin": "D5", "gpio": "GPIO14", "group": "btn"},
        {"part": "Button OK → GND", "pin": "D6", "gpio": "GPIO12", "group": "btn"},
        {"part": "Button DOWN → GND", "pin": "D7", "gpio": "GPIO13", "group": "btn"},
        {"part": "Status LED (built-in)", "pin": "D4", "gpio": "GPIO2", "group": "led"},
    ],
    "wire_note": (
        "The OLED's <b>GND</b> and all three button grounds join the same <b>GND rail</b> "
        "back to the NodeMCU's <code>GND</code> pin (the dots show the junctions). Without "
        "that shared ground the screen stays blank and the buttons do nothing. "
        "The OLED talks I2C at address <code>0x3C</code>."
    ),
    "flasher_type": "esp8266",
    "flash_offset": "0x0",
    "default_baud": 230400,
    "firmwares": [
        {"key": "red", "team": "Red team", "name": "WiFi Deauther + OLED",
         "file": "ESP8266_Deauther_OLED.bin", "url": FW_RED, "size": "866 KB",
         "desc": "Offensive. Scans, then deauthenticates and jams target WiFi. For authorized testing only."},
        {"key": "blue", "team": "Blue team", "name": "Deauth Detector (buttons + settings)",
         "file": "esp8266_deauth_detector_buttons.bin", "url": FW_BLUE, "size": "330 KB",
         "desc": "Defensive and fully passive. Detects deauth, evil-twin, floods and more, with a settings menu and pet mode."},
    ],
}

# ── BW16 Specter (RTL8720DN, dual-band) ──────────────────────────
BW_REPO = "https://github.com/gamkers/BW16-Specter"
BW_FLASHER = "https://gamkers.github.io/BW16-Specter/"
BW_FW = "https://raw.githubusercontent.com/gamkers/BW16-Specter/main/firmware/"

BW16_SPECTER = {
    "slug": "bw16-specter",
    "title": "BW16 Specter",
    "hero": {"pre": "Build the", "accent": "BW16", "post": "Specter sniffer."},
    "eyebrow": "RTL8720DN · DIY build",
    "tagline": "Build a dual-band 2.4 / 5 GHz WiFi pentesting device on the Ai-Thinker BW16, with a colour TFT and three buttons.",
    "summary": (
        "A step up from 2.4 GHz: the Ai-Thinker BW16 (Realtek RTL8720DN) does both "
        "2.4 GHz and 5 GHz. Wire it to an ST7735 colour TFT and three buttons, then flash "
        "BW16 Specter — dual-band deauth, autonomous target tracking, WPA/WPA2 handshake "
        "capture and a cyberpunk TFT interface — from your browser."
    ),
    "level": "Intermediate",
    "time": "About 1–2 hours",
    "cost": "Low cost · dual-band board",
    "tags": ["RTL8720DN", "Dual-band", "WiFi", "TFT", "Hardware"],
    "repo": BW_REPO,
    "web_flasher": BW_FLASHER,
    "warning": (
        "BW16 Specter transmits: dual-band deauth and packet injection can knock devices "
        "off 2.4 GHz and 5 GHz WiFi, and the captive portal collects credentials. Only use "
        "it on networks you own or have written permission to test. Many countries restrict "
        "5 GHz transmission — know your local rules."
    ),
    "components": [
        {"name": "Ai-Thinker BW16 (RTL8720DN) module", "qty": "× 1",
         "role": "Dual-band 2.4 / 5 GHz WiFi brain. Flashes over USB (UART).",
         "url": "https://robocraze.com/search?q=BW16%20RTL8720DN"},
        {"name": "ST7735 1.8\" 128×160 SPI TFT display", "qty": "× 1",
         "role": "The colour screen: cyberpunk UI, RF waterfall and menus.",
         "url": "https://robocraze.com/search?q=ST7735%20TFT%20display"},
        {"name": "Half breadboard", "qty": "× 1", "role": "Holds everything together, no soldering.", "url": BUY_BREADBOARD},
        {"name": "Jumper wires (male-to-male + male-to-female)", "qty": "× 1 pack",
         "role": "Wires the TFT and buttons to the module.", "url": BUY_JUMPERS},
        {"name": "Tactile push buttons (6×6×5 mm, 4-pin)", "qty": "× 3 (pack of 10)",
         "role": "UP, OK and DOWN to drive the menu.", "url": BUY_BUTTONS},
    ],
    "diagram": "bw16",
    "board_label": "BW16",
    # Pinout from the repo README. Buttons are active-LOW with internal pull-ups.
    "wiring": [
        {"part": "TFT VCC", "pin": "3.3V", "gpio": "", "group": "oled"},
        {"part": "TFT GND", "pin": "GND", "gpio": "", "group": "oled"},
        {"part": "TFT SCLK", "pin": "PA14", "gpio": "SPI CLK", "group": "oled"},
        {"part": "TFT MOSI", "pin": "PA12", "gpio": "SPI data", "group": "oled"},
        {"part": "TFT CS", "pin": "PA27", "gpio": "chip select", "group": "oled"},
        {"part": "TFT DC", "pin": "PA25", "gpio": "data/command", "group": "oled"},
        {"part": "TFT RST", "pin": "PA26", "gpio": "reset", "group": "oled"},
        {"part": "TFT BLK", "pin": "PA30", "gpio": "backlight", "group": "oled"},
        {"part": "Button UP → GND", "pin": "PB1", "gpio": "", "group": "btn"},
        {"part": "Button OK → GND", "pin": "PB3", "gpio": "", "group": "btn"},
        {"part": "Button DOWN → GND", "pin": "PB2", "gpio": "", "group": "btn"},
    ],
    "wire_note": (
        "The TFT's <b>GND</b> and all three button grounds join the same <b>GND rail</b> "
        "back to the BW16's <code>GND</code>. <code>BLK</code> can also go straight to "
        "<code>3.3V</code> to keep the backlight on."
    ),
    "flasher_type": "external",
    "flash_offset": "multi-image (handled by the flasher)",
    # Put the board in download mode first, then flash.
    "flash_steps": [
        "Press and <b>hold</b> the <b>BURN</b> button on the BW16.",
        "Press and release <b>RST</b>, then let go of <b>BURN</b> — it's now in UART download mode.",
        "Open the flasher below, click <b>Connect Serial Device</b> and pick the USB COM port.",
        "Click <b>Flash Firmware to BW16</b> and wait for it to finish.",
    ],
    "firmwares": [
        {"key": "specter", "team": "Firmware", "name": "BW16 Specter image (km0_km4_image2.bin)",
         "file": "km0_km4_image2.bin", "url": BW_FW + "km0_km4_image2.bin", "size": "788 KB",
         "desc": "The main application image. The browser flasher also writes the boot loaders for you."},
    ],
}

PROJECTS = [WIFI_PENTEST, BW16_SPECTER]
PROJECTS_BY_SLUG = {p["slug"]: p for p in PROJECTS}
