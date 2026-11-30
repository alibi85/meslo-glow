# Meslo Glow

A macOS monospace font family derived from [Meslo LG v1.2.1](https://github.com/andreberg/Meslo-Font), engineered with multi-tier optical neon glow (`sbix` grayscale-mask strikes) and SQL-in-string contextual alternates (`GSUB` `calt`) for [Blade Runner for Zed](https://github.com/alibi85/blade-runner-zed).

## Download & Install (macOS)

1. Download [**MesloGlow.zip**](https://github.com/alibi85/meslo-glow/releases/latest/download/MesloGlow.zip)
2. Unzip and install all 12 `.ttf` files (via Font Book or `~/Library/Fonts/`)
3. Restart Zed (<kbd>Cmd</kbd>+<kbd>Q</kbd>) and select **Meslo Glow** as your Buffer Font

## Weight Slots

| Weight | Face | Purpose |
| :---: | :--- | :--- |
| `400` | `Regular` / `Italic` | Standard crisp vector text, identifiers, properties, comments |
| `455` | `SQL` | Crisp vector text + `GSUB` `calt` bolding for whole-word SQL keywords in strings |
| `460` | `Shimmer` / `Shimmer Italic` | Tight shimmer bloom for operators and brackets |
| `465` | `Subtle` / `Subtle Italic` | Subtle neon bloom for attributes, booleans, builtins, regexes, escapes |
| `470` | `Balanced` | Balanced neon bloom for types, interfaces, modules |
| `475` | `Strong` | Strong neon bloom for keywords, built-in types, numbers |
| `490` | `Widest` | Widest neon bloom for functions, methods, headings, tags |
| `700` | `Bold` / `Bold Italic` | Crisp vector bold for Markdown strong text and emphasis |

Each `sbix` glow face includes exact Retina bitmap strikes at `24`, `26`, `28`, `30`, `32`, `36`, and `48` ppem (`12`, `13`, `14`, `15`, `16`, `18`, and `24` pt at 2x Retina) and preserves all 2,684 Meslo LG vector outlines for full Unicode coverage.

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
