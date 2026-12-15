# Contributing

> **Deprecated:** Claude Sleek is no longer maintained, so new issues and pull requests will not be reviewed. The notes below are kept for anyone working on a fork.

Thanks for taking a look. Claude Sleek is a small project, so this is short.

## Reporting a color that looks off

Open an issue with the "A color looks off" form. It asks for the theme, the language and the token. For code colors, the most useful thing you can add is the result of **Developer: Inspect Editor Tokens and Scopes** (`Ctrl+Shift+P`, then click the token). It shows the scope names and which theme rule colored the token.

## Changing a color

The theme files in `themes/` are generated, so do not edit them by hand. All colors live in the palettes at the top of `tools/generate_themes.py`, and the syntax rules are in the `token_colors` function there.

```
python tools/generate_themes.py     # rebuild themes/ after editing
```

Then run the checks. CI runs the same ones on every push and pull request:

```
python tools/generate_themes.py --check
python tools/generate_terminals.py --check
python tools/check_contrast.py
python tools/check_parity.py
python tools/check_keys.py
python tools/check_colorblind.py --strict
python tools/check_release.py
```

Two more checks need a copy of the VS Code source (`git clone --depth 1 https://github.com/microsoft/vscode.git ../vscode`) and are run by hand before a release:

```
python tools/update_vscode_keys.py ../vscode   # refresh the list of color keys VS Code knows
python tools/check_scopes.py ../vscode         # find syntax rules whose scope names VS Code never emits
```

## Things to know

- Contrast targets are 4.5:1 for text and 7:1 in the High Contrast themes. `check_contrast.py` enforces them.
- `check_colorblind.py` reports colors that become hard to tell apart with color blindness. `--strict` fails only on near-identical pairs.
- A scope name that is not exactly what a language grammar emits matches nothing and fails silently. Check new scopes with the Inspect command, or with `check_scopes.py`.
- Each theme has a No Italics twin that is built automatically. `check_parity.py` makes sure they stay in sync.
