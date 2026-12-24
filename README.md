# Meslo Glow

A macOS monospace font family derived from [Meslo LG v1.2.1](https://github.com/andreberg/Meslo-Font), engineered with 5-tier two-tone RGBA `sbix` **Halo** strikes, a **Knockout Moat** and painted `#141A28` **Surface Moat**, and `GSUB` `calt` contextual alternates for [Blade Runner for Zed](https://github.com/alibi85/blade-runner-zed).

## Download & Install (macOS)

1. Download [**MesloGlow.zip**](https://github.com/alibi85/meslo-glow/releases/latest/download/MesloGlow.zip)
2. Unzip and install all 17 `.ttf` files (via Font Book or `~/Library/Fonts/`)
3. Restart Zed (<kbd>Cmd</kbd>+<kbd>Q</kbd>) and select **Meslo Glow** as your Buffer Font

## Weight Slots (17 Faces)

| Weight | Face | Purpose |
| :---: | :--- | :--- |
| `400` | `Regular` / `Italic` | Crisp vector text for **Edged Tokens** (identifiers, properties, comments, delimiters) |
| `450` | `Strong Pink Decl` | `#FF83A8` / `#FF627B` `STRONG` **Halo** for `keyword.declaration` (`GSUB` `calt` shifts `const` to `#55A2FF` `SHIMMER`) |
| `455` | `SQL` | Crisp vector text + `GSUB` `calt` auto-bolding for whole-word SQL keywords in strings |
| `460` | `Shimmer Blue` / `Shimmer Red Italic` | Tight `SHIMMER` **Halo** for operators, brackets, and italic emphasis |
| `465` | `Subtle Yellow` / `Subtle Yellow Italic` | `SUBTLE` **Halo** for inline code, escapes, regexes, attributes, and decorators |
| `470` | `Balanced Amber` / `Subtle Red Italic` | `BALANCED` **Halo** for types/modules/enums and `SUBTLE` italic red for special variables |
| `475` | `Strong Pink` | `#FF83A8` / `#FF627B` `STRONG` **Halo** for keywords and imports (`GSUB` `calt` shifts modifiers to `#55A2FF` `SHIMMER`) |
| `480` | `Strong Red` | `#FF5266` / `#FF3745` `STRONG` **Halo** for numbers |
| `485` | `Strong Coral` | `#FF876D` / `#FF664A` `STRONG` **Halo** for built-in types and strong emphasis |
| `490` | `Strong Yellow` | `#FEF998` / `#FFEB6D` `STRONG` **Halo** for booleans and built-in constants/functions |
| `495` | `Widest Teal` | `#72E7CC` / `#65FFBC` `WIDEST` **Halo** for functions, methods, headings, tags, and list markers |
| `700` | `Bold` / `Bold Italic` | Crisp vector bold for Markdown strong text and emphasis |

Each RGBA `sbix` face includes Retina bitmap strikes at `24`, `26`, `28`, `30`, `32`, `36`, and `48` ppem (`12`, `13`, `14`, `15`, `16`, `18`, and `24` pt at 2x Retina) with a tight `#141A28` **Surface Moat** for diff/selection legibility, while preserving all 2,684 Meslo LG vector outlines for full Unicode coverage.

## Building from Source (macOS)

Requires Xcode Command Line Tools (`swiftc`) and [`uv`](https://docs.astral.sh/uv/):

```bash
curl -fsSL -o /tmp/MesloLG.zip \
  "https://github.com/andreberg/Meslo-Font/raw/master/dist/v1.2.1/Meslo%20LG%20v1.2.1.zip"
unzip -q -o /tmp/MesloLG.zip -d /tmp/meslo

uv run --with numpy --with scipy --with pillow --with fonttools \
  python3 scripts/build_meslo_glow.py "/tmp/meslo/Meslo LG v1.2.1" fonts/
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for upstream attribution and modification details.
