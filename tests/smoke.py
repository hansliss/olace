#!/usr/bin/env python3
"""Exercise the compiled ROMs on actual emulated GB/CGB hardware, headlessly.

Function entry hooks keep memory probes/injections out of partially executed
physics updates. Symbols are read from the build, never hardcoded addresses.
"""
from pathlib import Path
import hashlib
import json
import struct

from pyboy import PyBoy

PROJECT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT / "build/test-results"
ITEM = struct.Struct("<BBBHHii")  # item_coords, packed by SDCC/sm83
FP = 128


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def symbols_for(rom):
    symbols = {}
    for line in rom.with_suffix(".sym").read_text().splitlines():
        parts = line.split()
        if len(parts) == 2 and ":" in parts[0]:
            symbols[parts[1]] = int(parts[0].split(":")[1], 16)
    return symbols


def state(memory, address):
    _, _, _, x, y, vx, vy = ITEM.unpack(bytes(memory[address:address + ITEM.size]))
    return {"x": x, "y": y, "vx": vx, "vy": vy}


class Probe:
    def __init__(self, emulator, symbols):
        self.emulator = emulator
        self.address = symbols["_ship"]
        self.history = []
        self.pending = None
        emulator.hook_register(0, symbols["_move_ship"], self.on_move, None)

    def on_move(self, _):
        memory = self.emulator.memory
        if self.pending is not None:
            x, y, vx, vy = self.pending
            data = ITEM.pack(0, 0, 0, x * FP, y * FP, vx, vy)
            memory[self.address:self.address + ITEM.size] = data
            self.pending = None
        self.history.append(state(memory, self.address))

    def scenario(self, x, y, vx, vy, frames=5):
        self.pending = (x, y, vx, vy)
        self.history.clear()
        self.emulator.tick(frames)
        require(self.pending is None and len(self.history) >= 3, "physics loop stalled")
        return self.history[-1]


def start_game(emulator):
    emulator.button_press("start")
    emulator.tick(2)
    emulator.button_release("start")
    # The historical implementation clears the map one tile per API call.
    emulator.tick(90)
    require(emulator.memory[0xFF40] & 0x82 == 0x82, "game did not enable LCD and sprites")


def graphics(emulator):
    return {
        "background_tiles": bytes(emulator.memory[0x8800:0x8C20]).hex(),
        "sprite_tiles": bytes(emulator.memory[0x8000:0x8420]).hex(),
        "background_map": bytes(emulator.memory[0x9800:0x9C00]).hex(),
    }


def check_header(rom, expected):
    data = rom.read_bytes()
    require(len(data) == 32768, f"unexpected ROM size: {rom}")
    require(data[0x143] == expected, f"wrong CGB flag: {rom}")
    require(data[0x147:0x14A] == bytes(3), "expected ROM-only cartridge without SRAM")
    checksum = 0
    for value in data[0x134:0x14D]:
        checksum = (checksum - value - 1) & 255
    require(checksum == data[0x14D], "invalid header checksum")
    require((sum(data[:0x14E]) + sum(data[0x150:])) & 65535 ==
            int.from_bytes(data[0x14E:0x150], "big"), "invalid global checksum")


def test_rom(filename, cgb, expected_header, reference=None):
    rom = PROJECT / "build" / filename
    check_header(rom, expected_header)
    label = rom.stem + ("-cgb" if cgb else "-dmg")
    emulator = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    emulator.set_emulation_speed(0)
    try:
        symbols = symbols_for(rom)
        emulator.tick(180)
        splash = emulator.screen.image.copy()
        splash.save(OUTPUT / f"{label}-title.png")
        require(len(splash.getcolors()) > 1, "blank title screen")
        require(emulator.memory[0xFF40] & 2 == 0, "title unexpectedly enabled sprites")
        if reference is not None and cgb and expected_header != 0:
            require(splash.tobytes() == reference["splash"], "CGB title differs from reference")
        if not cgb or expected_header == 0:
            require(emulator.memory[0x9989] == 88, "DMG title flip was not replaced")
            require(bytes(emulator.memory[0x9580:0x9590]) ==
                    bytes([0] * 12 + [0x80, 0x80, 0x40, 0x40]), "wrong flipped tile")

        probe = Probe(emulator, symbols)
        start_game(emulator)
        emulator.screen.image.save(OUTPUT / f"{label}-arena.png")
        initial = probe.history[-1]
        require((initial["x"], initial["y"], initial["vx"], initial["vy"]) ==
                (145 * FP, 40 * FP, 0, 0), "ship drifted without input")
        require(any(emulator.memory[0xFE04:0xFE08]), "enemy is missing")
        if reference is not None:
            require(graphics(emulator) == reference["graphics"], "arena graphics differ from reference")

        # A game update should fit within a frame on the slower original GB.
        before = len(probe.history)
        emulator.tick(120)
        updates = len(probe.history) - before
        require(updates == 120, f"only {updates} game updates in 120 frames")

        # Initial direction is left. B and Up are equivalent thrust controls.
        emulator.button_press("b")
        emulator.tick(30)
        emulator.button_release("b")
        emulator.tick(2)
        require(probe.history[-1]["x"] < initial["x"] - 20 * FP, "B did not thrust left")
        require(-210 <= probe.history[-1]["vx"] < 0, "negative speed cap failed")
        tile = emulator.memory[0xFE02]
        emulator.button_press("right")
        emulator.tick(5)
        emulator.button_release("right")
        emulator.tick(2)
        require(emulator.memory[0xFE02] != tile, "right rotation failed")
        tile = emulator.memory[0xFE02]
        emulator.button_press("left")
        emulator.tick(4)
        emulator.button_release("left")
        emulator.tick(2)
        require(emulator.memory[0xFE02] != tile, "left rotation failed")

        # Exercise Up at all four cardinal headings, including both speed caps.
        for direction, axis, sign in [(0, "vy", -1), (4, "vx", 1),
                                      (8, "vy", 1), (12, "vx", -1)]:
            for _ in range(16):
                if emulator.memory[0xFE02] == 23 + direction:
                    break
                emulator.button_press("right")
                emulator.tick(5)
                emulator.button_release("right")
                emulator.tick(2)
            require(emulator.memory[0xFE02] == 23 + direction, "could not turn to heading")
            # Horizontal flight above the inner box; vertical flight to its left.
            x, y = (88, 40) if axis == "vx" else (16, 88)
            probe.scenario(x, y, 0, 0)
            emulator.button_press("up")
            emulator.tick(30)
            emulator.button_release("up")
            emulator.tick(2)
            require(180 <= probe.history[-1][axis] * sign <= 210,
                    f"Up thrust/speed cap failed at direction {direction}")

        # Seed controlled starting states at function entry to isolate physics.
        for velocity in (-210, 210):
            coasting = probe.scenario(80, 40, velocity, 0)
            require(150 <= abs(coasting["vx"]) < 210,
                    f"coasting accelerates instead of slowing: {coasting}")
        for x, y, vx, vy, axis, sign in [
            (8, 40, -210, 0, "vx", 1),
            (160, 40, 210, 0, "vx", -1),
            (80, 16, 0, -210, "vy", 1),
            (80, 152, 0, 210, "vy", -1),
            (80, 55, 0, 210, "vy", -1),
            (23, 80, 210, 0, "vx", -1),
            (80, 105, 0, -210, "vy", 1),
            (145, 80, -210, 0, "vx", 1),
            # Exactly touching the inner wall must also prevent penetration.
            (80, 56, 0, 210, "vy", -1),
            (24, 80, 210, 0, "vx", -1),
            (80, 104, 0, -210, "vy", 1),
            (144, 80, -210, 0, "vx", 1),
        ]:
            bounced = probe.scenario(x, y, vx, vy)
            require(bounced[axis] * sign > 0 and abs(bounced[axis]) <= 105,
                    f"wall collision failed at {(x, y)}: {bounced}")

        enemy_address = symbols["_enemies"]
        enemy_before = state(emulator.memory, enemy_address)
        enemy_tiles = set()
        for _ in range(20):
            emulator.tick()
            enemy_tiles.add(emulator.memory[0xFE06])
        require(len(enemy_tiles) > 1, "enemy does not animate")
        require(state(emulator.memory, enemy_address) != enemy_before, "enemy does not move")

        # Select's flash should finish and restore the background.
        background_before = emulator.screen.image.getpixel((0, 0))
        emulator.button_press("select")
        emulator.tick(1)
        emulator.button_release("select")
        emulator.tick(1)
        require(emulator.memory[symbols["_color"]] > 0, "Select did not trigger fade")
        emulator.tick(40)
        require(emulator.screen.image.getpixel((0, 0)) != background_before,
                "fade did not visibly change background palette")
        emulator.tick(110)
        require(emulator.memory[symbols["_color"]] == 0, "fade did not finish")
        require(emulator.screen.image.getpixel((0, 0)) == background_before,
                "fade did not restore background palette")
        if not cgb or expected_header == 0:
            require(emulator.memory[0xFF47] == 0x1B, "fade did not restore DMG palette")

        for _ in range(8):
            emulator.button_press("up")
            emulator.button_press("right")
            emulator.tick(120)
            emulator.button_release("up")
            emulator.button_release("right")
        final = probe.history[-1]
        require(8 * FP <= final["x"] <= 160 * FP and
                16 * FP <= final["y"] <= 152 * FP, "ship escaped the screen")
        require(abs(final["vx"]) <= 210 and abs(final["vy"]) <= 210, "speed cap failed")
        emulator.screen.image.save(OUTPUT / f"{label}-flight.png")
        return {"mode": label, "updates_per_120_frames": updates,
                "rom_sha256": hashlib.sha256(rom.read_bytes()).hexdigest(),
                "status": "passed"}
    finally:
        emulator.stop(save=False)


def load_reference():
    rom = PROJECT.parent / "lace.gb"
    if not rom.exists():
        return None
    emulator = PyBoy(str(rom), window="null", cgb=True, sound_emulated=False)
    emulator.set_emulation_speed(0)
    try:
        emulator.tick(180)
        image = emulator.screen.image.copy()
        image.save(OUTPUT / "reference-title.png")
        start_game(emulator)
        emulator.screen.image.save(OUTPUT / "reference-arena.png")
        original_x = emulator.memory[0xFE01]
        emulator.button_press("b")
        emulator.tick(30)
        emulator.button_release("b")
        emulator.tick(2)
        require(emulator.memory[0xFE01] < original_x - 20, "reference ship does not thrust")
        return {"splash": image.tobytes(), "graphics": graphics(emulator),
                "sha256": hashlib.sha256(rom.read_bytes()).hexdigest()}
    finally:
        emulator.stop(save=False)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    reference = load_reference()
    results = []
    for args in [("lace.gb", True, 0x80), ("lace.gb", False, 0x80),
                 ("lace-color.gbc", True, 0xC0), ("lace-dmg.gb", False, 0),
                 ("lace-dmg.gb", True, 0)]:
        result = test_rom(*args, reference=reference)
        results.append(result)
        print(f"PASS {result['mode']}", flush=True)
    report = {"results": results, "reference_sha256": reference["sha256"] if reference else None}
    (OUTPUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Screenshots and report: {OUTPUT}")


if __name__ == "__main__":
    main()
