from PIL import Image, ImageDraw
import os

img = Image.new('RGBA', (40, 40), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Su sıçraması efekti (Mavi halka ve damla)
draw.ellipse([8, 8, 32, 32], outline=(173, 216, 230, 255), width=3)
draw.ellipse([16, 16, 24, 24], fill=(135, 206, 235, 255))

img.save('iska.png')
