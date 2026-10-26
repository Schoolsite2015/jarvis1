"""Export the code-native JARVIS monogram to the Windows icon format."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

output = Path(sys.argv[1]) / "jarvis.ico"
image = Image.new("RGBA", (512, 512), "#11110f")
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((2, 2, 510, 510), radius=100, fill="#11110f", outline="#494332", width=7)
draw.ellipse((64, 64, 448, 448), outline="#d9b878", width=12)
draw.line((312, 144, 312, 312, 256, 376, 176, 312), fill="#d9b878", width=33, joint="curve")
image.save(output, format="ICO", sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])
print(f"Windows icon: {output}")
