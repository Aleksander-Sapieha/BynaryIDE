from dataclasses import dataclass
from bynary_ide.language import decode

@dataclass
class Block:
    index: int
    bits: str
    kind: str
    instruction: str = ""
    operand: int = 0
    data_value: int | None = None
    note: str = ""

def split_blocks(source):
    compact = "".join(source.split())
    invalid = sorted(set(c for c in compact if c not in "01"))
    if invalid:
        raise ValueError("Only 0 and 1 are allowed. Invalid character(s): " + ", ".join(repr(c) for c in invalid))
    if len(compact) % 32:
        raise ValueError(f"Program has {len(compact)} bits; total bit count must be divisible by 32.")
    return [compact[i:i + 32] for i in range(0, len(compact), 32)]

def analyze(source):
    bits = split_blocks(source)
    result = []
    i = 0
    while i < len(bits):
        block_bits = bits[i]
        try:
            opcode, operand = decode(block_bits)
        except ValueError as exc:
            result.append(Block(i, block_bits, "invalid", note=str(exc)))
            i += 1
            continue

        result.append(Block(i, block_bits, "instruction", opcode, operand))
        i += 1

        if opcode == "STRING":
            for offset in range(operand):
                if i >= len(bits):
                    result[-1].note = (
                        f"STRING expects {operand} data block(s), "
                        f"but only {offset} remain."
                    )
                    break
                data_bits = bits[i]
                value = int(data_bits, 2)
                try:
                    char = chr(value)
                    note = repr(char)
                    if value > 127:
                        note += " (outside 7-bit ASCII)"
                except ValueError:
                    note = "Invalid Unicode code point"
                result.append(Block(i, data_bits, "string-data", data_value=value, note=note))
                i += 1

    return result

def format_ascii(value):
    if value == 0:
        return r"\0"
    if value == 10:
        return r"\n"
    if value == 13:
        return r"\r"
    if value == 9:
        return r"\t"
    if 32 <= value <= 126:
        return chr(value)
    return f"\\x{value:02X}"
