# Omega Lace

An unfinished Omega Race clone for Game Boy Color and Game Boy, based on the
VIC-20 version. Ship controls and one pursuing, animated enemy work; shooting,
scoring, damage, waves, and sound are still unimplemented.

## Development setup

Use the **GBDK-2020 4.6.0 release distribution**, which includes its matching
SDCC compiler, libraries, and tools. The sibling `gbdk-2020/` Git clone contains
SDK sources, not an installed compiler. The sibling `gbdk/` is the historical
SDK; do not put it on the new build's PATH or mix its objects/libraries with
modern GBDK.

On Linux x86-64 or macOS (Intel/Apple Silicon), install Python 3.12 or newer,
its `venv` module, and GNU Make, then run from this directory:

```sh
make setup
make test
```

`make setup` downloads the pinned SDK into `../toolchains/gbdk-4.6.0/` and
installs the pinned PyBoy/Pillow versions into `.venv/`. It needs internet
access on first use and does not change system packages. An existing archive
at `../toolchains/gbdk-linux64-4.6.0.tar.gz` can be used offline on Linux;
Python packages must also already be installed or available locally.

To use an SDK installed elsewhere:

```sh
make GBDK_HOME=/absolute/path/to/gbdk all color dmg
make PYTHON=/absolute/path/to/python-with-pyboy test
```

Linux ARM users should install an appropriate SDK release manually; the setup
script does not select an ARM archive. On Windows, extract the 4.6.0 Windows
release, set `GBDK_HOME` to its `gbdk` directory, and use `make.bat`,
`make.bat color`, or `make.bat dmg`. The batch wrapper is provided but has not
been run on Windows. The Python test script also runs directly on Windows
once PyBoy and Pillow are installed and all three ROMs have been built.

## Build and play

| Command | Output | Cartridge header / hardware |
| --- | --- | --- |
| `make` | `build/lace.gb` | `0x80`: color on GBC, grayscale on GB/Pocket/SGB |
| `make color` | `build/lace-color.gbc` | `0xC0`: GBC only |
| `make dmg` | `build/lace-dmg.gb` | `0x00`: monochrome; also runs on GBC in compatibility mode |
| `make test` | All three ROMs and `build/test-results/` | Headless tests and PNG screenshots |
| `make clean` | Removes `build/` | Keeps the SDK, venv, and original reference ROM |

All ROMs are 32 KiB ROM-only cartridges without external RAM or an MBC.
Builds include `.sym`, `.noi`, `.map`, and SDCC debug output beside the ROM.
Warnings are errors. Changing the SDK or compiler options requires a clean
rebuild (`make clean` before building again).

`lace.c` is the complete build input and contains the graphics used by the
game. The other `.c`/`.h`, `.gst`, `.gsm`, and bitmap files are retained
graphics exports/editor files; editing those exports alone does not change
the embedded artwork in `lace.c`.

For interactive play:

```sh
.venv/bin/pyboy build/lace.gb
```

Game controls: **Start** leaves the title; **Left/Right** rotate;
**Up or B** applies thrust; **Select** flashes the background. A, Down, and
shooting are not implemented. Rotation retains the original repeat timing:
one step per four frames left, per five frames right.

## Migration and hardware details

* Include `<gb/cgb.h>` explicitly for `RGB()` and CGB palette functions;
  `<gb/gb.h>` alone no longer declares those functions.
* Use the `sm83:gb` target and modern ROM header switches: `-Wm-yc` or
  `-Wm-yC` replaces the old direct linker write to header byte `0x143`.
* Use `<stdint.h>` types and `(void)` prototypes. Positions retain seven
  fractional bits (128 units/pixel), unsigned 16-bit storage, and signed
  32-bit velocity/intermediate arithmetic. This preserves the old motion
  scale and avoids changing signedness during the migration. `vsync()`
  replaces the older `wait_vbl_done()` name.
* Mark fixed graphics, maps, palettes, animation tables, and thrust vectors
  `const`, so they live in ROM rather than consuming scarce work RAM.
  The dual build uses about 700 bytes of static RAM, plus shadow OAM and
  stack. No additional CGB work RAM banks are required.
* Detect color hardware with `_cpu == CGB_TYPE` before using CGB palettes
  or VRAM bank 1. A pure monochrome build compiles those accesses out.
  The same game logic runs at normal CPU speed on both machines; CGB double
  speed is not enabled. Initialization keeps the LCD off while loading VRAM;
  gameplay uses GBDK's safe VRAM functions and shadow OAM.
* GB has one background palette, two sprite palettes, and no background tile
  attributes. `BGP/OBP0/OBP1 = 0x1B` maps the existing artwork to a dark
  backdrop and bright outlines. The title's single horizontally flipped tile
  is supplied pre-flipped in tile 88 on GB, at map cell `(9,12)`; update this
  fallback if the title artwork changes. CGB retains its original colors.
* The Select fade now updates CGB background palette 0 as well as the GB
  grayscale register. The original code only wrote `BGP`, which does not
  control colors in CGB mode. Gameplay currently uses background palette 0;
  if more palettes are used later, extend the fade accordingly.
* Fixed a separate arithmetic bug: the original `sign_l` conditional
  expression returned `+1` for negative values, causing negative velocity
  to grow during coasting. Drag now reduces either sign toward 150/128
  pixels/frame, with thrust capped at 210/128 per axis. The old `sc` counter
  was reset on every idle frame and never actually delayed drag; removing
  it retains that per-frame cadence.
* Fixed inner-wall entry when an object starts exactly touching the wall.
  Inclusive comparisons now bounce both the ship and enemies in that case.

The hardware limit remains 40 sprites total and 10 visible sprites per
scanline on both consoles. The arrays reserve room for 45 objects, but only
two hardware sprites are currently assigned. Allocate/reuse sprite slots
explicitly when implementing shots and explosions. Extra enemies also need
per-enemy animation timers: the current prototype shares one counter.

## Headless testing

[PyBoy](https://docs.pyboy.dk/api/pyboy.html) supports `window="null"`, forced
GB/CGB hardware, frame stepping, button input, screenshots, memory access,
and symbol-based execution hooks. The suite uses normal emulation, with sound
disabled; it does not enable the less accurate `fast_mode` option.

`make test` runs the dual ROM on both GB and CGB, the color ROM on CGB, and
the monochrome ROM on both. It checks cartridge checksums, title startup,
Start, thrust, both rotation directions, signed coasting, speed caps, all
outer/inner walls (including exact contact), enemy movement/animation, fade
completion, and sustained turning/thrust. It measures one update per frame
over 120 frames and saves screenshots plus `report.json`. Physics scenarios
seed state using an entry hook and generated symbols, avoiding writes in the
middle of a CPU instruction sequence. These are emulator integration tests;
real GB/GBC hardware has not been tested.

If `../lace.gb` exists, the suite also boots it, exercises thrust, compares
the new CGB title pixel for pixel, and compares arena tile graphics and map
bytes. Without that optional file, the normal tests still run. Recorded
reference SHA-256:

```text
c52efe158d6eb5b79e033ed292526c5f0fccd7d5a0f926ad4473e242959548a7
```

## Historical binary

The preserved `../lace.gb` has a CGB-only flag (`0xC0`), title `LACE`, and
the same title/arena graphics as this source. It is not overwritten by any
build target. No byte-for-byte reconstruction has been established.

The old README's movement warning predates commit `7a2a0c6` (2018-08-15,
"Fixed movement bug"), which added long constants and rewrote speed clamping
around old compiler arithmetic issues. The original Windows script names
GBDK **2.1.0**, while the README names **2.96a**; neither proves which compiler
produced the preserved ROM. An earlier committed `lace.map` is recoverable
with `git show 34c9950:lace.map` and records a macOS build under `/opt/gbdk`.
The bundled old Linux SDK uses 32-bit i386 executables; running its `lcc` was
blocked by this session's sandbox. That SDK was not used for the port.

The new compiler, runtime, ROM-resident assets, and intentional bug fixes
produce different machine code. Recreating the old bytes would be a separate
historical-toolchain investigation. Keep the preserved ROM as a behavioral
and graphics reference.

SDK references: [releases](https://github.com/gbdk-2020/gbdk-2020/releases/tag/4.6.0),
[migration notes](https://gbdk.org/docs/api/docs_migrating_versions.html),
[ROM header flags](https://gbdk.org/docs/api/docs_faq.html).
