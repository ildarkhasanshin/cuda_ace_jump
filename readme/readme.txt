Plugin for CudaText
Allows you to instantly move the cursor to any visible point in the code using the keyboard without using the mouse

1. In Command palette enter command "Jump char" or assign hotkey
2. Enter the letter or number you see on the screen
3.1. Red blocks will appear for quick navigation - press the corresponding letter on the keyboard to switch
3.2. If only one object is found, then an automatic transition occurs

Options / Setting - plugins / Ace Jump / Config
- "numbers_first", by default "0"
  - "0" - letters are displayed first, then numbers
  - "1" - numbers are displayed first, then letters
- "color_font", by default "EdTextFont" from your theme-file (.cuda-theme-ui)
- "color_bg", by default "EdStateSaved" from your theme-file (.cuda-theme-ui)

Notes:
- After changing config - restart of CudaText is required
- For a more familiar color conversion, you can use online services, for example, https://www.checkyourmath.com/convert/color/hexadecimal_decimal.php

Author: ildar r. khasanshin (@ildarkhasanshin)
License: MIT