# Alfred Multi-Paste

An Alfred workflow for selecting a range of recent text-only clipboard history items and pasting them as one combined block.

![Alfred Multi-Paste separator selection in action](assets/readme/workflow-in-action.png)

## What It Does

Alfred Multi-Paste lets you:

- Pick a start item from Alfred's clipboard history.
- Pick an older end item from the same history.
- Choose paste order: newest first or oldest first.
- Choose a separator: newline, comma, space, semicolon, Markdown Horizontal Rule, or custom.
- See the source app icon beside each start and end clipboard item when Alfred has a usable app path.
- Use custom PNG icons for workflow, order, and separator options.
- Paste the selected range into the currently focused app.

The workflow stays inside Alfred while you make the intermediate choices. It only closes Alfred for the final paste.

## Install

Download the workflow file from `dist/` or from the latest GitHub release:

[`dist/Clipboard Multi-Paste.alfredworkflow`](dist/Clipboard%20Multi-Paste.alfredworkflow)

Open the `.alfredworkflow` file and import it into Alfred.

## Usage

Trigger the workflow with any of these Alfred keywords:

- `paste`
- `mp`
- `mpaste`
- `multi-paste`
- `clipboard multi-paste`

Then:

1. Select the start clipboard item.
2. Select the older end clipboard item.
3. Choose `Newest first` or `Oldest first`.
4. Choose a separator, or choose `Custom...` and type the separator directly in Alfred.

Built-in separators:

- New line
- Comma
- Space
- Semicolon
- Markdown Horizontal Rule, rendered as two newlines, `---`, then two newlines
- Custom

For custom separators, these escapes are supported:

- `\n` for newline
- `\t` for tab
- `\r` for carriage return
- `\s` for a literal space

Example custom separator with spaces around a pipe:

```text
\s|\s
```

## State Tokens

While moving through the steps, Alfred's search field will show compact state tokens such as:

```text
mp s:5 e:11 o:oldest sep:custom
```

Those numbers are clipboard positions, not database IDs:

- `1` is the newest text clipboard item.
- `2` is the second newest text clipboard item.
- `5` is the fifth newest text clipboard item.

## Clipboard Filtering

The workflow reads Alfred's clipboard database at:

```text
~/Library/Application Support/Alfred/Databases/clipboard.alfdb
```

It only uses rows where:

- `dataType = 0`
- `typeof(item) = 'text'`
- `length(item) > 0`

Images, files, and rich clipboard objects are skipped.

## App Icons

Start and end item rows use Alfred's stored `apppath` value to show the source app icon via Alfred's `fileicon` Script Filter icon type.

If the app path is missing or no longer exists on disk, Alfred falls back to the workflow's default icon.

Order and separator options use project PNG assets from `assets/icons/`.

## Result Limit

By default, each selection list shows up to 1000 text entries.

To change that, set the Alfred workflow environment variable:

```text
MPASTE_MAX_RESULTS=300
```

or any other positive number.

## Requirements

- macOS
- Alfred with Powerpack and Clipboard History enabled
- `/usr/bin/python3`
- Alfred access to paste into the frontmost app

## Development

The Alfred workflow runtime files are:

- `info.plist`
- `multi_paste.py`
- `icon.png`
- `assets/icons/*.png`
- `README.md`

The generated source images for the cropped icons are kept in the repository at:

- `assets/source/workflow-icon-magenta.png`
- `assets/source/option-sprite-magenta.png`

Build the distributable workflow with:

```bash
./scripts/build.sh
```

The packaged workflow is written to:

```text
dist/Clipboard Multi-Paste.alfredworkflow
```

Run local validation:

```bash
/usr/bin/python3 -m py_compile multi_paste.py
plutil -lint info.plist
```

## License

MIT
