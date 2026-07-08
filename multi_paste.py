#!/usr/bin/env python3
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


DB_PATH = Path.home() / "Library/Application Support/Alfred/Databases/clipboard.alfdb"
COCOA_EPOCH_OFFSET = 978307200
MAX_RESULTS = int(os.environ.get("MPASTE_MAX_RESULTS", "1000"))
ORDER_ICONS = {
    "newest": "assets/icons/order-newest-first.png",
    "oldest": "assets/icons/order-oldest-first.png",
}
SEPARATOR_ICONS = {
    "newline": "assets/icons/separator-new-line.png",
    "comma": "assets/icons/separator-comma.png",
    "space": "assets/icons/separator-space.png",
    "semicolon": "assets/icons/separator-semicolon.png",
    "markdown_horizontal_rule": "assets/icons/separator-markdown-horizontal-rule.png",
    "custom": "assets/icons/separator-custom.png",
}


@dataclass
class ClipEntry:
    rowid: int
    ts: float
    app: str
    apppath: str
    preview: str
    length: int
    position: int


def clipboard_db_path():
    override = os.environ.get("MPASTE_DB_PATH")
    if override:
        return Path(override).expanduser()
    return DB_PATH


def connect_db():
    db_path = clipboard_db_path()
    if not db_path.exists():
        raise FileNotFoundError(f"Alfred clipboard database not found: {db_path}")
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)


def normalize_preview(value):
    value = re.sub(r"\s+", " ", value or "").strip()
    if not value:
        return "(whitespace)"
    if len(value) > 110:
        return f"{value[:107]}..."
    return value


def pluralize(count, singular, plural=None):
    if count == 1:
        return f"1 {singular}"
    return f"{count} {plural or singular + 's'}"


def format_ts(ts):
    try:
        return datetime.fromtimestamp(float(ts) + COCOA_EPOCH_OFFSET).strftime(
            "%Y-%m-%d %H:%M"
        )
    except Exception:
        return str(ts)


def load_entries():
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT
              rowid,
              ts,
              COALESCE(app, ''),
              COALESCE(apppath, ''),
              substr(item, 1, 300),
              length(item)
            FROM clipboard
            WHERE dataType = 0
              AND typeof(item) = 'text'
              AND length(item) > 0
            ORDER BY ts DESC, rowid DESC
            """
        ).fetchall()

    return [
        ClipEntry(
            rowid=int(row[0]),
            ts=float(row[1]),
            app=row[2] or "Unknown app",
            apppath=row[3] or "",
            preview=normalize_preview(row[4]),
            length=int(row[5] or 0),
            position=index + 1,
        )
        for index, row in enumerate(rows)
    ]


def load_full_items(rowids):
    if not rowids:
        return []

    placeholders = ",".join("?" for _ in rowids)
    with connect_db() as connection:
        rows = connection.execute(
            f"""
            SELECT rowid, item
            FROM clipboard
            WHERE rowid IN ({placeholders})
              AND dataType = 0
              AND typeof(item) = 'text'
            """,
            tuple(rowids),
        ).fetchall()

    by_rowid = {int(row[0]): row[1] for row in rows}
    return [by_rowid[rowid] for rowid in rowids if rowid in by_rowid]


def decode_separator(value):
    return (
        value.replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace("\\r", "\r")
        .replace("\\s", " ")
    )


def separator_from_kind(kind, value=""):
    if kind == "newline":
        return "\n"
    if kind == "comma":
        return ","
    if kind == "space":
        return " "
    if kind == "semicolon":
        return ";"
    if kind == "markdown_horizontal_rule":
        return "\n\n---\n\n"
    if kind == "custom":
        return decode_separator(value)
    raise ValueError(f"Unknown separator: {kind}")


def parse_state(query):
    remaining = query or ""
    state = {}

    while True:
        remaining = remaining.lstrip()
        match = re.match(r"^(s|e|o|sep):(\S*)(?:\s+|$)", remaining)
        if not match:
            break

        key, value = match.group(1), match.group(2)
        state[key] = value
        remaining = remaining[match.end() :]

        if key == "sep" and value == "custom":
            return state, remaining

    return state, remaining.strip()


def entry_matches(entry, filter_text):
    if not filter_text:
        return True
    haystack = f"{entry.preview} {entry.app} {entry.position}".lower()
    return all(part in haystack for part in filter_text.lower().split())


def entry_subtitle(entry, prefix):
    return (
        f"{prefix} item {entry.position} from {entry.app} "
        f"at {format_ts(entry.ts)} - {pluralize(entry.length, 'character')}"
    )


def entry_icon(entry):
    if entry.apppath and Path(entry.apppath).expanduser().exists():
        return {
            "type": "fileicon",
            "path": entry.apppath,
        }
    return None


def asset_icon(path):
    return {"path": path}


def state_query(**parts):
    order = ["s", "e", "o", "sep"]
    tokens = [f"{key}:{parts[key]}" for key in order if parts.get(key)]
    return " ".join(tokens) + " "


def item(
    title,
    subtitle="",
    arg="",
    valid=True,
    autocomplete=None,
    variables=None,
    icon=None,
):
    output = {
        "title": title,
        "subtitle": subtitle,
        "arg": arg,
        "valid": bool(valid),
    }
    if autocomplete is not None:
        output["autocomplete"] = autocomplete
    if variables:
        output["variables"] = variables
    if icon:
        output["icon"] = icon
    return output


def empty_item(title, subtitle, icon=None):
    return item(title, subtitle=subtitle, valid=False, icon=icon)


def final_variables(start_position, end_position, order, separator_kind, separator_value=""):
    return {
        "MPASTE_START_POSITION": str(start_position),
        "MPASTE_END_POSITION": str(end_position),
        "MPASTE_ORDER": order,
        "MPASTE_SEPARATOR_KIND": separator_kind,
        "MPASTE_SEPARATOR_VALUE": separator_value,
    }


def separator_choice_item(title, subtitle, start_position, end_position, order, kind):
    return item(
        title,
        subtitle=subtitle,
        arg="paste",
        valid=True,
        variables=final_variables(start_position, end_position, order, kind),
        icon=asset_icon(SEPARATOR_ICONS[kind]),
    )


def render_start(entries, filter_text):
    matches = [entry for entry in entries if entry_matches(entry, filter_text)]
    matches = matches[:MAX_RESULTS]

    if not matches:
        return [empty_item("No matching text clipboard items", "Try a different filter")]

    return [
        item(
            f"Start: {entry.preview}",
            subtitle=entry_subtitle(entry, "Select start"),
            valid=False,
            autocomplete=state_query(s=entry.position),
            icon=entry_icon(entry),
        )
        for entry in matches
    ]


def render_end(entries, state, filter_text):
    start_position = int(state["s"])
    start_index = start_position - 1
    if start_index < 0 or start_index >= len(entries):
        return [empty_item("Start item is no longer in clipboard history", "Run mpaste again")]

    older_entries = entries[start_index + 1 :]
    matches = [entry for entry in older_entries if entry_matches(entry, filter_text)]
    matches = matches[:MAX_RESULTS]

    if not matches:
        return [
            empty_item(
                "No older text clipboard items",
                "Choose a newer start item or run mpaste again",
            )
        ]

    return [
        item(
            f"End: {entry.preview}",
            subtitle=entry_subtitle(entry, "Select end"),
            valid=False,
            autocomplete=state_query(s=start_position, e=entry.position),
            icon=entry_icon(entry),
        )
        for entry in matches
    ]


def render_order(state):
    start_position = int(state["s"])
    end_position = int(state["e"])
    return [
        item(
            "Newest first",
            "Paste from the selected start item down to the selected end item",
            valid=False,
            autocomplete=state_query(s=start_position, e=end_position, o="newest"),
            icon=asset_icon(ORDER_ICONS["newest"]),
        ),
        item(
            "Oldest first",
            "Paste from the selected end item back up to the selected start item",
            valid=False,
            autocomplete=state_query(s=start_position, e=end_position, o="oldest"),
            icon=asset_icon(ORDER_ICONS["oldest"]),
        ),
    ]


def render_separator(state):
    start_position = int(state["s"])
    end_position = int(state["e"])
    order = state["o"]
    base = {"s": start_position, "e": end_position, "o": order}

    return [
        separator_choice_item(
            "New line",
            "Separate each clipboard item with a line break",
            start_position,
            end_position,
            order,
            "newline",
        ),
        separator_choice_item(
            "Comma",
            "Separate each clipboard item with ,",
            start_position,
            end_position,
            order,
            "comma",
        ),
        separator_choice_item(
            "Space",
            "Separate each clipboard item with a single space",
            start_position,
            end_position,
            order,
            "space",
        ),
        separator_choice_item(
            "Semicolon",
            "Separate each clipboard item with ;",
            start_position,
            end_position,
            order,
            "semicolon",
        ),
        separator_choice_item(
            "Markdown Horizontal Rule",
            "Separate each clipboard item with two newlines, ---, and two newlines",
            start_position,
            end_position,
            order,
            "markdown_horizontal_rule",
        ),
        item(
            "Custom...",
            "Enter the custom separator directly in Alfred; supports \\n, \\t, \\r, and \\s",
            valid=False,
            autocomplete=state_query(**base, sep="custom"),
            icon=asset_icon(SEPARATOR_ICONS["custom"]),
        ),
    ]


def render_custom_separator(state, custom_text):
    start_position = int(state["s"])
    end_position = int(state["e"])
    order = state["o"]

    if custom_text == "":
        return [
            empty_item(
                "Type a custom separator",
                "Use \\n for newline, \\t for tab, \\r for carriage return, and \\s for space",
                icon=asset_icon(SEPARATOR_ICONS["custom"]),
            )
        ]

    display = (
        custom_text.replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    return [
        item(
            f"Use custom separator: {display}",
            "Press Enter to paste the selected clipboard range",
            arg="paste",
            valid=True,
            variables=final_variables(
                start_position,
                end_position,
                order,
                "custom",
                custom_text,
            ),
            icon=asset_icon(SEPARATOR_ICONS["custom"]),
        )
    ]


def render_filter(query):
    state, filter_or_custom_text = parse_state(query)
    entries = load_entries()

    if "s" not in state:
        items = render_start(entries, filter_or_custom_text)
    elif "e" not in state:
        items = render_end(entries, state, filter_or_custom_text)
    elif "o" not in state:
        items = render_order(state)
    elif "sep" not in state:
        items = render_separator(state)
    elif state["sep"] == "custom":
        items = render_custom_separator(state, filter_or_custom_text)
    else:
        items = [
            empty_item(
                "Unknown multi-paste state",
                "Run mpaste again to start over",
            )
        ]

    return {
        "skipknowledge": True,
        "items": items,
    }


def selected_range_rowids(entries, start_position, end_position):
    start_index = start_position - 1
    end_index = end_position - 1
    if start_index < 0 or start_index >= len(entries):
        raise ValueError("Selected start item is no longer in Alfred clipboard history")
    if end_index < 0 or end_index >= len(entries):
        raise ValueError("Selected end item is no longer in Alfred clipboard history")

    if end_index < start_index:
        start_index, end_index = end_index, start_index

    return [entry.rowid for entry in entries[start_index : end_index + 1]]


def paste_output():
    start_position = int(os.environ["MPASTE_START_POSITION"])
    end_position = int(os.environ["MPASTE_END_POSITION"])
    order = os.environ.get("MPASTE_ORDER", "newest")
    separator_kind = os.environ.get("MPASTE_SEPARATOR_KIND", "newline")
    separator_value = os.environ.get("MPASTE_SEPARATOR_VALUE", "")

    rowids = selected_range_rowids(load_entries(), start_position, end_position)
    if order == "oldest":
        rowids.reverse()

    separator = separator_from_kind(separator_kind, separator_value)
    sys.stdout.write(separator.join(load_full_items(rowids)))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "filter"

    if mode == "filter":
        query = sys.argv[2] if len(sys.argv) > 2 else ""
        try:
            feedback = render_filter(query)
        except Exception as error:
            feedback = {
                "items": [
                    empty_item(
                        "Clipboard Multi-Paste error",
                        str(error),
                    )
                ]
            }
        print(json.dumps(feedback, ensure_ascii=False))
        return 0

    if mode == "paste":
        paste_output()
        return 0

    print(f"Unknown mode: {mode}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
