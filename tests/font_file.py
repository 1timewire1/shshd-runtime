"""The smallest file an import takes for a font (staged_import.is_font): a table directory with one table. No face draws it."""
import struct

FONT_FILE = struct.pack('>IHHHH', 0x10000, 1, 16, 0, 0) + struct.pack('>4sIII', b'cmap', 0, 28, 4) + b'data'
