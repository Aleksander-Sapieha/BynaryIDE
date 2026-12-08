# Bynary IDE 1.0.0

A graphical binary editor and decoder for Bynary, built with Python and Tkinter.

## Requirements

- Python 3.10+
- Tkinter (`sudo apt install python3-tk` on Debian)
- Your Bynary interpreter executable, `runb`, available on PATH or selectable in the IDE

## Start

```sh
python3 main.py
```

## Interpreter integration

The IDE invokes the CLI syntax supplied for Bynary:

```sh
runb run program.tbin
runb compile program.tbin
runb run program.tbinc
```

The executable defaults to `runb`. If it is not on PATH or has another name/location,
use **Program → Set interpreter executable…**.

- **Run** runs the currently open `.tbin` or `.tbinc`.
- **Compile** compiles the currently open `.tbin`.
- **Run .tbinc** lets you select a compiled file and runs it.

The compile action assumes the compiler writes the compiled file beside the source using
the same basename and `.tbinc` extension. The IDE reports this expected path; it does not
move or rename compiler output.

## Binary format understood by the IDE

Each block is exactly 32 bits: 8-bit opcode followed by an unsigned 24-bit operand.
The IDE recognizes the supplied 29 instruction opcodes. `STRING` consumes the following
`operand` blocks as raw character values, matching the provided VM implementation.

## Features

- Binary `.tbin` editor, one 32-bit block per line
- Open and save `.tbin`
- Live opcode and operand coloring
- Decoder table with instruction names and decimal operands
- STRING data-block recognition and ASCII preview
- Validation for bit characters, 32-bit alignment, and unknown opcodes
- Built-in instruction reference
- Direct subprocess integration with `runb`

## Notes and limitations

- The IDE does not implement a separate compiler; it invokes your `runb compile` command.
- Validation checks block structure and opcode recognition, not runtime stack or control-flow correctness.
- VM programs may perform file operations through their instructions. Only run programs you trust.
