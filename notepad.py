#!/usr/bin/env python3
"""
MintPad - A lightweight, rich text notepad for Linux Mint
==========================================================

A persistent scratchpad with tabbed documents, rich text formatting,
and automatic saving. Features: WYSIWYG editing, images, tables, PDF export.

Author: MintPad Project
License: MIT
Version: 3.0.0
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Pango', '1.0')
from gi.repository import Gtk, Gdk, GLib, Gio, Pango

import os
import json
import sys
import uuid
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Dict

# Import rich text modules
from rich_text import RichTextBuffer, HTMLSerializer, deserialize_html, TextAlign
from clipboard_handler import paste_from_clipboard, ClipboardHandler
from pdf_export import export_to_pdf
from dialogs import (
    InsertLinkDialog, InsertImageDialog, InsertTableDialog,
    FindReplaceDialog, ColorChooserDialog, ExportPDFDialog,
    FontSelectorPopover
)


# ============================================================================
# Document Class
# ============================================================================

@dataclass
class Document:
    """Represents a single rich text document with its own state."""
    
    doc_uuid: str
    file_path: Optional[Path] = None
    text_buffer: RichTextBuffer = field(default_factory=RichTextBuffer)
    is_modified: bool = False
    save_timeout_id: Optional[int] = None
    cursor_offset: int = 0
    zoom_level: float = 1.0
    
    def get_title(self) -> str:
        """Get display title for tab."""
        if self.file_path:
            name = self.file_path.name
        else:
            name = "Untitled"
        
        if self.is_modified:
            return f"● {name}"
        return name
    
    def get_content_html(self) -> str:
        """Get document content as HTML."""
        return HTMLSerializer.serialize(self.text_buffer)
    
    def get_content_plain(self) -> str:
        """Get document content as plain text."""
        start = self.text_buffer.get_start_iter()
        end = self.text_buffer.get_end_iter()
        return self.text_buffer.get_text(start, end, True)
    
    def set_content_html(self, html_content: str):
        """Set document content from HTML."""
        self.text_buffer.set_text("")  # Clear
        deserialize_html(self.text_buffer, html_content)
        self.is_modified = False


# ============================================================================
# Formatting Toolbar
# ============================================================================

class FormattingToolbar(Gtk.Toolbar):
    """Rich text formatting toolbar with fallback icons."""
    
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.set_style(Gtk.ToolbarStyle.BOTH_HORIZ)
        
        self._setup_buttons()
    
    def _create_tool_button(self, icon_name: str, fallback_label: str, tooltip: str) -> Gtk.ToolButton:
        """Create a tool button with icon fallback to label."""
        btn = Gtk.ToolButton()
        btn.set_tooltip_text(tooltip)
        
        # Try to use icon, fall back to label
        icon_theme = Gtk.IconTheme.get_default()
        if icon_theme.has_icon(icon_name):
            btn.set_icon_name(icon_name)
        else:
            btn.set_label(fallback_label)
            btn.set_is_important(True)
        
        return btn
    
    def _create_toggle_button(self, icon_name: str, fallback_label: str, tooltip: str) -> Gtk.ToggleToolButton:
        """Create a toggle tool button with icon fallback to label."""
        btn = Gtk.ToggleToolButton()
        btn.set_tooltip_text(tooltip)
        
        icon_theme = Gtk.IconTheme.get_default()
        if icon_theme.has_icon(icon_name):
            btn.set_icon_name(icon_name)
        else:
            btn.set_label(fallback_label)
            btn.set_is_important(True)
        
        return btn
    
    def _setup_buttons(self):
        """Create toolbar buttons."""
        # Heading dropdown
        heading_btn = Gtk.ToolButton()
        heading_btn.set_label("H▾")
        heading_btn.set_is_important(True)
        heading_btn.set_tooltip_text("Heading (click to select)")
        heading_btn.connect("clicked", self._on_heading_clicked)
        self.insert(heading_btn, -1)
        self.heading_btn = heading_btn
        
        self.insert(Gtk.SeparatorToolItem(), -1)
        
        # Bold
        self.bold_btn = self._create_toggle_button("format-text-bold-symbolic", "B", "Bold (Ctrl+B)")
        self.bold_btn.connect("toggled", self._on_format_toggle, "bold")
        self.insert(self.bold_btn, -1)
        
        # Italic
        self.italic_btn = self._create_toggle_button("format-text-italic-symbolic", "I", "Italic (Ctrl+I)")
        self.italic_btn.connect("toggled", self._on_format_toggle, "italic")
        self.insert(self.italic_btn, -1)
        
        # Underline
        self.underline_btn = self._create_toggle_button("format-text-underline-symbolic", "U", "Underline (Ctrl+U)")
        self.underline_btn.connect("toggled", self._on_format_toggle, "underline")
        self.insert(self.underline_btn, -1)
        
        # Strikethrough
        self.strike_btn = self._create_toggle_button("format-text-strikethrough-symbolic", "S̶", "Strikethrough")
        self.strike_btn.connect("toggled", self._on_format_toggle, "strikethrough")
        self.insert(self.strike_btn, -1)
        
        self.insert(Gtk.SeparatorToolItem(), -1)
        
        # Text color
        color_btn = self._create_tool_button("gtk-select-color", "A̲", "Text Color")
        color_btn.connect("clicked", self._on_text_color)
        self.insert(color_btn, -1)
        
        # Background color (highlight)
        bg_color_btn = self._create_tool_button("gtk-select-color", "🖍", "Highlight Color")
        bg_color_btn.connect("clicked", self._on_bg_color)
        self.insert(bg_color_btn, -1)
        
        self.insert(Gtk.SeparatorToolItem(), -1)
        
        # Alignment buttons
        align_left = self._create_tool_button("format-justify-left-symbolic", "⫷", "Align Left (Ctrl+L)")
        align_left.connect("clicked", self._on_align, TextAlign.LEFT)
        self.insert(align_left, -1)
        
        align_center = self._create_tool_button("format-justify-center-symbolic", "☰", "Align Center (Ctrl+E)")
        align_center.connect("clicked", self._on_align, TextAlign.CENTER)
        self.insert(align_center, -1)
        
        align_right = self._create_tool_button("format-justify-right-symbolic", "⫸", "Align Right (Ctrl+R)")
        align_right.connect("clicked", self._on_align, TextAlign.RIGHT)
        self.insert(align_right, -1)
        
        align_justify = self._create_tool_button("format-justify-fill-symbolic", "☰", "Justify (Ctrl+J)")
        align_justify.connect("clicked", self._on_align, TextAlign.JUSTIFY)
        self.insert(align_justify, -1)
        
        self.insert(Gtk.SeparatorToolItem(), -1)
        
        # List buttons
        bullet_btn = self._create_tool_button("view-list-symbolic", "• List", "Bullet List")
        bullet_btn.connect("clicked", self._on_bullet_list)
        self.insert(bullet_btn, -1)
        
        numbered_btn = self._create_tool_button("view-list-ordered-symbolic", "1. List", "Numbered List")
        numbered_btn.connect("clicked", self._on_numbered_list)
        self.insert(numbered_btn, -1)
        
        check_btn = self._create_tool_button("checkbox-checked-symbolic", "☑ Check", "Checklist")
        check_btn.connect("clicked", self._on_checklist)
        self.insert(check_btn, -1)
        
        self.insert(Gtk.SeparatorToolItem(), -1)
        
        # Insert buttons
        link_btn = self._create_tool_button("emblem-web-symbolic", "🔗 Link", "Insert Link")
        link_btn.connect("clicked", self._on_insert_link)
        self.insert(link_btn, -1)
        
        image_btn = self._create_tool_button("image-x-generic-symbolic", "🖼 Image", "Insert Image")
        image_btn.connect("clicked", self._on_insert_image)
        self.insert(image_btn, -1)
        
        table_btn = self._create_tool_button("x-office-spreadsheet-symbolic", "▦ Table", "Insert Table")
        table_btn.connect("clicked", self._on_insert_table)
        self.insert(table_btn, -1)
        
        hr_btn = self._create_tool_button("zoom-original-symbolic", "― HR", "Insert Horizontal Rule")
        hr_btn.connect("clicked", self._on_insert_hr)
        self.insert(hr_btn, -1)
    
    def _get_buffer(self) -> Optional[RichTextBuffer]:
        """Get current document's buffer."""
        doc = self.window._get_current_document()
        return doc.text_buffer if doc else None
    
    def _on_heading_clicked(self, btn):
        """Show heading selection menu."""
        menu = Gtk.Menu()
        for level in range(7):
            if level == 0:
                item = Gtk.MenuItem(label="Normal Text")
            else:
                item = Gtk.MenuItem(label=f"Heading {level}")
            item.connect("activate", self._on_heading_selected, level)
            menu.append(item)
        menu.show_all()
        menu.popup_at_widget(btn, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)
    
    def _on_heading_selected(self, item, level):
        buf = self._get_buffer()
        if buf:
            buf.set_heading(level)
    
    def _on_format_toggle(self, btn, tag_name):
        buf = self._get_buffer()
        if buf:
            buf.toggle_tag(tag_name)
    
    def _on_text_color(self, btn):
        dialog = ColorChooserDialog(self.window, "Text Color")
        color = dialog.get_hex_color()
        dialog.destroy()
        
        if color:
            buf = self._get_buffer()
            if buf:
                buf.set_text_color(color)
    
    def _on_bg_color(self, btn):
        dialog = ColorChooserDialog(self.window, "Highlight Color")
        color = dialog.get_hex_color()
        dialog.destroy()
        
        if color:
            buf = self._get_buffer()
            if buf:
                buf.set_background_color(color)
    
    def _on_align(self, btn, align):
        buf = self._get_buffer()
        if buf:
            buf.set_alignment(align)
    
    def _on_bullet_list(self, btn):
        buf = self._get_buffer()
        if buf:
            buf.toggle_bullet_list()
    
    def _on_numbered_list(self, btn):
        buf = self._get_buffer()
        if buf:
            buf.toggle_numbered_list()
    
    def _on_checklist(self, btn):
        buf = self._get_buffer()
        if buf:
            buf.toggle_checklist()
    
    def _on_insert_link(self, btn):
        self.window._on_insert_link()
    
    def _on_insert_image(self, btn):
        self.window._on_insert_image()
    
    def _on_insert_table(self, btn):
        self.window._on_insert_table()
    
    def _on_insert_hr(self, btn):
        buf = self._get_buffer()
        if buf:
            buf.insert_horizontal_rule()
    
    def update_state(self, format_dict: Dict[str, bool]):
        """Update toggle button states based on cursor position."""
        self.bold_btn.handler_block_by_func(self._on_format_toggle)
        self.italic_btn.handler_block_by_func(self._on_format_toggle)
        self.underline_btn.handler_block_by_func(self._on_format_toggle)
        self.strike_btn.handler_block_by_func(self._on_format_toggle)
        
        self.bold_btn.set_active(format_dict.get("bold", False))
        self.italic_btn.set_active(format_dict.get("italic", False))
        self.underline_btn.set_active(format_dict.get("underline", False))
        self.strike_btn.set_active(format_dict.get("strikethrough", False))
        
        self.bold_btn.handler_unblock_by_func(self._on_format_toggle)
        self.italic_btn.handler_unblock_by_func(self._on_format_toggle)
        self.underline_btn.handler_unblock_by_func(self._on_format_toggle)
        self.strike_btn.handler_unblock_by_func(self._on_format_toggle)


# ============================================================================
# Status Bar
# ============================================================================

class StatusBar(Gtk.Box):
    """Status bar showing document info."""
    
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.set_margin_start(10)
        self.set_margin_end(10)
        self.set_margin_top(2)
        self.set_margin_bottom(2)
        
        # Line/Column
        self.pos_label = Gtk.Label(label="Line 1, Column 1")
        self.pack_start(self.pos_label, False, False, 0)
        
        self.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        
        # Character count
        self.char_label = Gtk.Label(label="0 characters")
        self.pack_start(self.char_label, False, False, 0)
        
        self.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        
        # Encoding
        self.encoding_label = Gtk.Label(label="UTF-8")
        self.pack_start(self.encoding_label, False, False, 0)
        
        self.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        
        # Line ending
        self.line_ending_label = Gtk.Label(label="LF")
        self.pack_start(self.line_ending_label, False, False, 0)
        
        # Spacer
        spacer = Gtk.Label()
        self.pack_start(spacer, True, True, 0)
        
        # Zoom
        self.zoom_label = Gtk.Label(label="100%")
        self.pack_end(self.zoom_label, False, False, 0)
    
    def update(self, line: int, column: int, char_count: int, zoom: float = 1.0):
        """Update status bar values."""
        self.pos_label.set_text(f"Line {line}, Column {column}")
        self.char_label.set_text(f"{char_count:,} characters")
        self.zoom_label.set_text(f"{int(zoom * 100)}%")


# ============================================================================
# Main Application Window
# ============================================================================

class MintPad(Gtk.ApplicationWindow):
    """Main application window with tabbed rich text document interface."""
    
    APP_NAME = "mintpad"
    DATA_DIR = Path.home() / ".local" / "share" / APP_NAME
    AUTOSAVE_DIR = DATA_DIR / "autosave"
    SESSION_FILE = DATA_DIR / "session.json"
    STATE_FILE = DATA_DIR / "state.json"
    
    SAVE_DELAY_MS = 500
    
    def __init__(self, application):
        super().__init__(application=application, title="MintPad")
        
        self.documents: Dict[str, Document] = {}
        self.find_dialog = None
        self.toolbar_visible = True
        self.statusbar_visible = True
        
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.AUTOSAVE_DIR.mkdir(parents=True, exist_ok=True)
        
        self._setup_window()
        self._setup_ui()
        self._setup_keyboard_shortcuts()
        
        self._load_state()
        self._load_session()
        
        if self.notebook.get_n_pages() == 0:
            self._on_new()
        
        self.connect("delete-event", self._on_delete_event)
    
    def _setup_window(self):
        """Configure main window."""
        self.set_default_size(1000, 700)
        self.set_resizable(True)
        self.set_size_request(400, 300)
        
        # Set window icon
        icon_paths = [
            "/usr/share/icons/hicolor/256x256/apps/mintpad.png",
            "/usr/local/share/icons/hicolor/256x256/apps/mintpad.png",
            str(Path(__file__).parent / "mintpad.png"),
        ]
        for icon_path in icon_paths:
            if os.path.exists(icon_path):
                try:
                    self.set_icon_from_file(icon_path)
                    break
                except Exception:
                    pass
    
    def _setup_ui(self):
        """Create main UI with menu, toolbar, notebook, and status bar."""
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(vbox)
        
        # Menu bar
        self._setup_menu_bar(vbox)
        
        # Formatting toolbar
        self.toolbar = FormattingToolbar(self)
        vbox.pack_start(self.toolbar, False, False, 0)
        
        # Notebook (tabs)
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.set_show_border(False)
        self.notebook.connect("switch-page", self._on_tab_switched)
        vbox.pack_start(self.notebook, True, True, 0)
        
        # Status bar
        self.statusbar = StatusBar()
        vbox.pack_start(self.statusbar, False, False, 0)
    
    def _setup_menu_bar(self, container):
        """Create enhanced menu bar."""
        menubar = Gtk.MenuBar()
        
        # ===== File Menu =====
        file_menu = Gtk.Menu()
        file_item = Gtk.MenuItem(label="_File")
        file_item.set_use_underline(True)
        file_item.set_submenu(file_menu)
        
        self._add_menu_item(file_menu, "_New", self._on_new, "<Control>n")
        self._add_menu_item(file_menu, "_Open...", self._on_open, "<Control>o")
        file_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(file_menu, "_Save", self._on_save, "<Control>s")
        self._add_menu_item(file_menu, "Save _As...", self._on_save_as, "<Control><Shift>s")
        file_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(file_menu, "Export to _PDF...", self._on_export_pdf, "<Control>p")
        file_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(file_menu, "_Close Tab", self._on_close_tab, "<Control>w")
        file_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(file_menu, "_Quit", lambda: self.close(), "<Control>q")
        
        menubar.append(file_item)
        
        # ===== Edit Menu =====
        edit_menu = Gtk.Menu()
        edit_item = Gtk.MenuItem(label="_Edit")
        edit_item.set_use_underline(True)
        edit_item.set_submenu(edit_menu)
        
        self._add_menu_item(edit_menu, "_Undo", self._on_undo, "<Control>z")
        self._add_menu_item(edit_menu, "_Redo", self._on_redo, "<Control>y")
        edit_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(edit_menu, "Cu_t", self._on_cut, "<Control>x")
        self._add_menu_item(edit_menu, "_Copy", self._on_copy, "<Control>c")
        self._add_menu_item(edit_menu, "_Paste", self._on_paste, "<Control>v")
        self._add_menu_item(edit_menu, "Paste as Plain Text", self._on_paste_plain, "<Control><Shift>v")
        edit_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(edit_menu, "Select _All", self._on_select_all, "<Control>a")
        edit_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(edit_menu, "_Find...", self._on_find, "<Control>f")
        self._add_menu_item(edit_menu, "Find and _Replace...", self._on_replace, "<Control>h")
        
        menubar.append(edit_item)
        
        # ===== Format Menu =====
        format_menu = Gtk.Menu()
        format_item = Gtk.MenuItem(label="F_ormat")
        format_item.set_use_underline(True)
        format_item.set_submenu(format_menu)
        
        self._add_menu_item(format_menu, "_Bold", lambda: self._toggle_format("bold"), "<Control>b")
        self._add_menu_item(format_menu, "_Italic", lambda: self._toggle_format("italic"), "<Control>i")
        self._add_menu_item(format_menu, "_Underline", lambda: self._toggle_format("underline"), "<Control>u")
        self._add_menu_item(format_menu, "_Strikethrough", lambda: self._toggle_format("strikethrough"))
        format_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(format_menu, "Align _Left", lambda: self._set_align(TextAlign.LEFT), "<Control>l")
        self._add_menu_item(format_menu, "Align _Center", lambda: self._set_align(TextAlign.CENTER), "<Control>e")
        self._add_menu_item(format_menu, "Align _Right", lambda: self._set_align(TextAlign.RIGHT), "<Control>r")
        self._add_menu_item(format_menu, "_Justify", lambda: self._set_align(TextAlign.JUSTIFY), "<Control>j")
        
        menubar.append(format_item)
        
        # ===== Insert Menu =====
        insert_menu = Gtk.Menu()
        insert_item = Gtk.MenuItem(label="_Insert")
        insert_item.set_use_underline(True)
        insert_item.set_submenu(insert_menu)
        
        self._add_menu_item(insert_menu, "_Link...", self._on_insert_link)
        self._add_menu_item(insert_menu, "_Image...", self._on_insert_image)
        self._add_menu_item(insert_menu, "_Table...", self._on_insert_table)
        insert_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(insert_menu, "_Horizontal Rule", self._on_insert_hr)
        self._add_menu_item(insert_menu, "_Code Block", self._on_insert_code)
        self._add_menu_item(insert_menu, "_Blockquote", self._on_insert_blockquote)
        
        menubar.append(insert_item)
        
        # ===== View Menu =====
        view_menu = Gtk.Menu()
        view_item = Gtk.MenuItem(label="_View")
        view_item.set_use_underline(True)
        view_item.set_submenu(view_menu)
        
        toolbar_item = Gtk.CheckMenuItem(label="_Toolbar")
        toolbar_item.set_active(True)
        toolbar_item.connect("toggled", self._on_toggle_toolbar)
        view_menu.append(toolbar_item)
        
        statusbar_item = Gtk.CheckMenuItem(label="_Status Bar")
        statusbar_item.set_active(True)
        statusbar_item.connect("toggled", self._on_toggle_statusbar)
        view_menu.append(statusbar_item)
        
        view_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(view_menu, "Zoom _In", self._on_zoom_in, "<Control>plus")
        self._add_menu_item(view_menu, "Zoom _Out", self._on_zoom_out, "<Control>minus")
        self._add_menu_item(view_menu, "_Reset Zoom", self._on_zoom_reset, "<Control>0")
        
        view_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(view_menu, "_About MintPad", self._on_about)
        
        menubar.append(view_item)
        
        container.pack_start(menubar, False, False, 0)
    
    def _add_menu_item(self, menu, label, callback, accel=None):
        """Helper to add menu item."""
        item = Gtk.MenuItem(label=label)
        item.set_use_underline(True)
        item.connect("activate", lambda w: callback())
        menu.append(item)
        return item
    
    def _setup_keyboard_shortcuts(self):
        """Configure keyboard shortcuts."""
        accel_group = Gtk.AccelGroup()
        self.add_accel_group(accel_group)
        
        shortcuts = [
            ("<Control>n", self._on_new),
            ("<Control>o", self._on_open),
            ("<Control>s", self._on_save),
            ("<Control><Shift>s", self._on_save_as),
            ("<Control>w", self._on_close_tab),
            ("<Control>q", lambda: self.close()),
            ("<Control>Tab", self._next_tab),
            ("<Control><Shift>Tab", self._prev_tab),
            ("<Control>b", lambda: self._toggle_format("bold")),
            ("<Control>i", lambda: self._toggle_format("italic")),
            ("<Control>u", lambda: self._toggle_format("underline")),
            ("<Control>l", lambda: self._set_align(TextAlign.LEFT)),
            ("<Control>e", lambda: self._set_align(TextAlign.CENTER)),
            ("<Control>r", lambda: self._set_align(TextAlign.RIGHT)),
            ("<Control>j", lambda: self._set_align(TextAlign.JUSTIFY)),
            ("<Control>f", self._on_find),
            ("<Control>h", self._on_replace),
            ("<Control>p", self._on_export_pdf),
            ("<Control><Shift>v", self._on_paste_plain),
            ("<Control>plus", self._on_zoom_in),
            ("<Control>minus", self._on_zoom_out),
            ("<Control>0", self._on_zoom_reset),
        ]
        
        for accel, callback in shortcuts:
            key, mod = Gtk.accelerator_parse(accel)
            if key:
                accel_group.connect(key, mod, Gtk.AccelFlags.VISIBLE,
                                   lambda *args, cb=callback: (cb(), True)[1])
    
    # =========================================================================
    # Document Management
    # =========================================================================
    
    def _create_document(self, file_path: Optional[Path] = None) -> Document:
        """Create a new Document with rich text buffer."""
        doc_uuid = str(uuid.uuid4())[:8]
        doc = Document(doc_uuid=doc_uuid, file_path=file_path)
        
        doc.text_buffer.connect("changed", self._on_text_changed, doc)
        doc.text_buffer.connect("mark-set", self._on_cursor_moved, doc)
        
        self.documents[doc_uuid] = doc
        return doc
    
    def _add_tab(self, doc: Document) -> int:
        """Add a new tab for the document."""
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        
        text_view = Gtk.TextView(buffer=doc.text_buffer)
        text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        text_view.set_left_margin(15)
        text_view.set_right_margin(15)
        text_view.set_top_margin(15)
        text_view.set_bottom_margin(15)
        
        # Connect key handler for list continuation and undo/redo
        text_view.connect("key-press-event", self._on_text_view_key_press, doc)
        
        scrolled.add(text_view)
        
        scrolled.text_view = text_view
        scrolled.doc_uuid = doc.doc_uuid
        
        # Tab label with close button
        tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        
        label = Gtk.Label(label=doc.get_title())
        label.set_xalign(0)
        tab_box.pack_start(label, True, True, 0)
        
        close_btn = Gtk.Button()
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.set_focus_on_click(False)
        close_btn.add(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
        close_btn.connect("clicked", self._on_tab_close_clicked, doc.doc_uuid)
        close_btn.set_size_request(20, 20)
        tab_box.pack_end(close_btn, False, False, 0)
        
        tab_box.show_all()
        scrolled.tab_label = label
        
        page_num = self.notebook.append_page(scrolled, tab_box)
        self.notebook.set_tab_reorderable(scrolled, True)
        
        scrolled.show_all()
        return page_num
    
    def _on_text_view_key_press(self, text_view, event, doc):
        """Handle key presses for list continuation and special shortcuts."""
        keyval = event.keyval
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        
        # Ctrl+Z = Undo
        if state == Gdk.ModifierType.CONTROL_MASK and keyval == Gdk.KEY_z:
            if doc.text_buffer.can_undo():
                doc.text_buffer.undo()
                return True
        
        # Ctrl+Y or Ctrl+Shift+Z = Redo
        if (state == Gdk.ModifierType.CONTROL_MASK and keyval == Gdk.KEY_y) or \
           (state == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK) and keyval == Gdk.KEY_z):
            if doc.text_buffer.can_redo():
                doc.text_buffer.redo()
                return True
        
        # Enter key - handle list continuation
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state == 0:
            if doc.text_buffer.handle_enter_key():
                return True  # Handled by list continuation
        
        # Backspace - handle list prefix removal
        if keyval == Gdk.KEY_BackSpace and state == 0:
            if doc.text_buffer.handle_backspace_key():
                return True  # Handled by list backspace
        
        return False  # Let default handling proceed
    
    def _get_current_document(self) -> Optional[Document]:
        """Get the currently active document."""
        page_num = self.notebook.get_current_page()
        if page_num < 0:
            return None
        
        scrolled = self.notebook.get_nth_page(page_num)
        if scrolled and hasattr(scrolled, 'doc_uuid'):
            return self.documents.get(scrolled.doc_uuid)
        return None
    
    def _get_page_for_document(self, doc: Document) -> int:
        """Get notebook page number for a document."""
        for i in range(self.notebook.get_n_pages()):
            page = self.notebook.get_nth_page(i)
            if hasattr(page, 'doc_uuid') and page.doc_uuid == doc.doc_uuid:
                return i
        return -1
    
    def _update_tab_title(self, doc: Document):
        """Update tab title for a document."""
        page_num = self._get_page_for_document(doc)
        if page_num >= 0:
            page = self.notebook.get_nth_page(page_num)
            if hasattr(page, 'tab_label'):
                page.tab_label.set_text(doc.get_title())
    
    # =========================================================================
    # File Operations
    # =========================================================================
    
    def _on_new(self):
        """Create new empty document."""
        doc = self._create_document()
        page_num = self._add_tab(doc)
        self.notebook.set_current_page(page_num)
        
        page = self.notebook.get_nth_page(page_num)
        GLib.idle_add(page.text_view.grab_focus)
    
    def _on_open(self):
        """Open file into new tab."""
        dialog = Gtk.FileChooserDialog(
            title="Open File", parent=self,
            action=Gtk.FileChooserAction.OPEN
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN, Gtk.ResponseType.OK
        )
        
        # Filters
        filter_mpd = Gtk.FileFilter()
        filter_mpd.set_name("MintPad Documents")
        filter_mpd.add_pattern("*.mpd")
        dialog.add_filter(filter_mpd)
        
        filter_text = Gtk.FileFilter()
        filter_text.set_name("Text files")
        filter_text.add_mime_type("text/plain")
        filter_text.add_mime_type("text/html")
        dialog.add_filter(filter_text)
        
        filter_all = Gtk.FileFilter()
        filter_all.set_name("All files")
        filter_all.add_pattern("*")
        dialog.add_filter(filter_all)
        
        response = dialog.run()
        
        if response == Gtk.ResponseType.OK:
            file_path = Path(dialog.get_filename())
            dialog.destroy()
            
            try:
                content = file_path.read_text(encoding='utf-8')
                doc = self._create_document(file_path)
                
                doc.text_buffer.handler_block_by_func(self._on_text_changed)
                
                if file_path.suffix.lower() in ('.mpd', '.html', '.htm'):
                    deserialize_html(doc.text_buffer, content)
                else:
                    doc.text_buffer.set_text(content)
                
                doc.text_buffer.handler_unblock_by_func(self._on_text_changed)
                doc.is_modified = False
                
                page_num = self._add_tab(doc)
                self.notebook.set_current_page(page_num)
                self._autosave_document(doc)
                
                page = self.notebook.get_nth_page(page_num)
                GLib.idle_add(page.text_view.grab_focus)
                
            except Exception as e:
                self._show_error(f"Could not open file:\n{e}")
        else:
            dialog.destroy()
    
    def _on_save(self):
        """Save current document."""
        doc = self._get_current_document()
        if not doc:
            return
        
        if doc.file_path:
            self._save_to_file(doc, doc.file_path)
        else:
            self._on_save_as()
    
    def _on_save_as(self):
        """Save document to new location."""
        doc = self._get_current_document()
        if not doc:
            return
        
        dialog = Gtk.FileChooserDialog(
            title="Save As", parent=self,
            action=Gtk.FileChooserAction.SAVE
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_SAVE, Gtk.ResponseType.OK
        )
        dialog.set_do_overwrite_confirmation(True)
        
        if doc.file_path:
            dialog.set_current_name(doc.file_path.name)
        else:
            dialog.set_current_name("Untitled.mpd")
        
        response = dialog.run()
        
        if response == Gtk.ResponseType.OK:
            file_path = Path(dialog.get_filename())
            dialog.destroy()
            
            doc.file_path = file_path
            self._save_to_file(doc, file_path)
            self._update_tab_title(doc)
        else:
            dialog.destroy()
    
    def _save_to_file(self, doc: Document, file_path: Path):
        """Write document to file."""
        try:
            if file_path.suffix.lower() in ('.mpd', '.html', '.htm'):
                content = doc.get_content_html()
            else:
                content = doc.get_content_plain()
            
            temp_path = file_path.with_suffix(file_path.suffix + '.tmp')
            with open(temp_path, 'w', encoding='utf-8') as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            
            os.replace(temp_path, file_path)
            
            doc.is_modified = False
            self._update_tab_title(doc)
            
        except Exception as e:
            self._show_error(f"Could not save file:\n{e}")
    
    def _on_close_tab(self):
        """Close current tab."""
        page_num = self.notebook.get_current_page()
        if page_num < 0:
            return
        
        doc = self._get_current_document()
        if doc:
            self._close_document(doc, page_num)
    
    def _on_tab_close_clicked(self, button, doc_uuid: str):
        """Handle tab close button click."""
        doc = self.documents.get(doc_uuid)
        if doc:
            page_num = self._get_page_for_document(doc)
            if page_num >= 0:
                self._close_document(doc, page_num)
    
    def _close_document(self, doc: Document, page_num: int):
        """Close document and its tab."""
        if doc.save_timeout_id:
            GLib.source_remove(doc.save_timeout_id)
            doc.save_timeout_id = None
        self._autosave_document(doc)
        
        self.notebook.remove_page(page_num)
        
        if self.notebook.get_n_pages() == 0:
            self._on_new()
    
    def _on_export_pdf(self):
        """Export to PDF."""
        doc = self._get_current_document()
        if not doc:
            return
        
        default_name = "document.pdf"
        if doc.file_path:
            default_name = doc.file_path.stem + ".pdf"
        
        dialog = ExportPDFDialog(self, default_name)
        path = dialog.get_pdf_path()
        dialog.destroy()
        
        if path:
            success = export_to_pdf(doc.text_buffer, path)
            if success:
                self._show_info(f"Exported to:\n{path}")
            else:
                self._show_error("Failed to export PDF")
    
    # =========================================================================
    # Edit Operations
    # =========================================================================
    
    def _on_undo(self):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.undo()
    
    def _on_redo(self):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.redo()
    
    def _on_cut(self):
        page_num = self.notebook.get_current_page()
        if page_num >= 0:
            page = self.notebook.get_nth_page(page_num)
            page.text_view.emit("cut-clipboard")
    
    def _on_copy(self):
        page_num = self.notebook.get_current_page()
        if page_num >= 0:
            page = self.notebook.get_nth_page(page_num)
            page.text_view.emit("copy-clipboard")
    
    def _on_paste(self):
        doc = self._get_current_document()
        if doc:
            paste_from_clipboard(doc.text_buffer, as_plain_text=False)
    
    def _on_paste_plain(self):
        doc = self._get_current_document()
        if doc:
            paste_from_clipboard(doc.text_buffer, as_plain_text=True)
    
    def _on_select_all(self):
        doc = self._get_current_document()
        if doc:
            start = doc.text_buffer.get_start_iter()
            end = doc.text_buffer.get_end_iter()
            doc.text_buffer.select_range(start, end)
    
    def _on_find(self):
        if not self.find_dialog:
            self.find_dialog = FindReplaceDialog(self, replace_mode=False)
            self.find_dialog.connect("response", self._on_find_response)
            self.find_dialog.connect("destroy", lambda w: setattr(self, 'find_dialog', None))
        self.find_dialog.present()
    
    def _on_replace(self):
        if not self.find_dialog:
            self.find_dialog = FindReplaceDialog(self, replace_mode=True)
            self.find_dialog.connect("response", self._on_find_response)
            self.find_dialog.connect("destroy", lambda w: setattr(self, 'find_dialog', None))
        self.find_dialog.present()
    
    def _on_find_response(self, dialog, response_id):
        if response_id == Gtk.ResponseType.CLOSE:
            dialog.destroy()
            return
        
        doc = self._get_current_document()
        if not doc:
            return
        
        find_text = dialog.get_find_text()
        if not find_text:
            return
        
        if response_id == 1:  # Find Next
            self._find_next(doc, find_text, dialog.is_case_sensitive())
        elif response_id == 2:  # Replace
            self._replace_current(doc, find_text, dialog.get_replace_text(), dialog.is_case_sensitive())
        elif response_id == 3:  # Replace All
            self._replace_all(doc, find_text, dialog.get_replace_text(), dialog.is_case_sensitive())
    
    def _find_next(self, doc, text, case_sensitive):
        """Find next occurrence."""
        buf = doc.text_buffer
        cursor = buf.get_iter_at_mark(buf.get_insert())
        
        if case_sensitive:
            flags = Gtk.TextSearchFlags.TEXT_ONLY
        else:
            flags = Gtk.TextSearchFlags.TEXT_ONLY | Gtk.TextSearchFlags.CASE_INSENSITIVE
        
        result = cursor.forward_search(text, flags, None)
        
        if not result:
            # Wrap around
            start = buf.get_start_iter()
            result = start.forward_search(text, flags, None)
        
        if result:
            match_start, match_end = result
            buf.select_range(match_start, match_end)
            
            page = self.notebook.get_nth_page(self.notebook.get_current_page())
            page.text_view.scroll_to_mark(buf.get_insert(), 0.1, False, 0, 0)
    
    def _replace_current(self, doc, find_text, replace_text, case_sensitive):
        """Replace current selection if it matches."""
        buf = doc.text_buffer
        
        if buf.get_has_selection():
            start, end = buf.get_selection_bounds()
            selected = buf.get_text(start, end, True)
            
            if case_sensitive:
                matches = selected == find_text
            else:
                matches = selected.lower() == find_text.lower()
            
            if matches:
                buf.begin_user_action()
                buf.delete(start, end)
                buf.insert(start, replace_text)
                buf.end_user_action()
        
        self._find_next(doc, find_text, case_sensitive)
    
    def _replace_all(self, doc, find_text, replace_text, case_sensitive):
        """Replace all occurrences."""
        buf = doc.text_buffer
        
        if case_sensitive:
            flags = Gtk.TextSearchFlags.TEXT_ONLY
        else:
            flags = Gtk.TextSearchFlags.TEXT_ONLY | Gtk.TextSearchFlags.CASE_INSENSITIVE
        
        buf.begin_user_action()
        
        count = 0
        start = buf.get_start_iter()
        
        while True:
            result = start.forward_search(find_text, flags, None)
            if not result:
                break
            
            match_start, match_end = result
            buf.delete(match_start, match_end)
            buf.insert(match_start, replace_text)
            
            start = buf.get_iter_at_offset(match_start.get_offset() + len(replace_text))
            count += 1
        
        buf.end_user_action()
        
        if count > 0:
            self._show_info(f"Replaced {count} occurrence(s)")
    
    # =========================================================================
    # Format Operations
    # =========================================================================
    
    def _toggle_format(self, tag_name: str):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.toggle_tag(tag_name)
    
    def _set_align(self, align: TextAlign):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.set_alignment(align)
    
    # =========================================================================
    # Insert Operations
    # =========================================================================
    
    def _on_insert_link(self):
        dialog = InsertLinkDialog(self)
        response = dialog.run()
        
        if response == Gtk.ResponseType.OK:
            url, text = dialog.get_link_data()
            if url:
                doc = self._get_current_document()
                if doc:
                    doc.text_buffer.insert_link(url, text)
        
        dialog.destroy()
    
    def _on_insert_image(self):
        dialog = InsertImageDialog(self)
        path = dialog.get_image_path()
        dialog.destroy()
        
        if path:
            doc = self._get_current_document()
            if doc:
                anchor_id = doc.text_buffer.insert_image_from_file(path)
                if anchor_id:
                    # Add image widget to text view
                    page = self.notebook.get_nth_page(self.notebook.get_current_page())
                    obj_data = doc.text_buffer._embedded_objects.get(anchor_id)
                    if obj_data and obj_data.get("anchor"):
                        image = Gtk.Image.new_from_pixbuf(obj_data["pixbuf"])
                        page.text_view.add_child_at_anchor(image, obj_data["anchor"])
                        image.show()
    
    def _on_insert_table(self):
        dialog = InsertTableDialog(self)
        response = dialog.run()
        
        if response == Gtk.ResponseType.OK:
            rows, cols, has_header = dialog.get_table_dimensions()
            doc = self._get_current_document()
            if doc:
                # Insert a simple ASCII table
                table_text = self._generate_ascii_table(rows, cols, has_header)
                cursor = doc.text_buffer.get_iter_at_mark(doc.text_buffer.get_insert())
                doc.text_buffer.insert(cursor, table_text)
        
        dialog.destroy()
    
    def _generate_ascii_table(self, rows: int, cols: int, has_header: bool) -> str:
        """Generate a simple ASCII table."""
        cell_width = 10
        sep = "+" + (("-" * cell_width) + "+") * cols + "\n"
        
        lines = ["\n", sep]
        
        for r in range(rows):
            row = "|"
            for c in range(cols):
                if r == 0 and has_header:
                    cell = f" Col {c+1}".ljust(cell_width)
                else:
                    cell = " ".ljust(cell_width)
                row += cell + "|"
            lines.append(row + "\n")
            
            if r == 0 and has_header:
                lines.append(sep.replace("-", "="))
            else:
                lines.append(sep)
        
        return "".join(lines)
    
    def _on_insert_hr(self):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.insert_horizontal_rule()
    
    def _on_insert_code(self):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.insert_code_block()
    
    def _on_insert_blockquote(self):
        doc = self._get_current_document()
        if doc:
            doc.text_buffer.insert_blockquote()
    
    # =========================================================================
    # View Operations
    # =========================================================================
    
    def _on_toggle_toolbar(self, item):
        self.toolbar_visible = item.get_active()
        self.toolbar.set_visible(self.toolbar_visible)
    
    def _on_toggle_statusbar(self, item):
        self.statusbar_visible = item.get_active()
        self.statusbar.set_visible(self.statusbar_visible)
    
    def _on_zoom_in(self):
        doc = self._get_current_document()
        if doc:
            doc.zoom_level = min(3.0, doc.zoom_level + 0.1)
            self._apply_zoom(doc)
    
    def _on_zoom_out(self):
        doc = self._get_current_document()
        if doc:
            doc.zoom_level = max(0.5, doc.zoom_level - 0.1)
            self._apply_zoom(doc)
    
    def _on_zoom_reset(self):
        doc = self._get_current_document()
        if doc:
            doc.zoom_level = 1.0
            self._apply_zoom(doc)
    
    def _apply_zoom(self, doc: Document):
        """Apply zoom level to current view."""
        page_num = self._get_page_for_document(doc)
        if page_num >= 0:
            page = self.notebook.get_nth_page(page_num)
            
            # Scale font
            font_desc = Pango.FontDescription()
            base_size = 11 * Pango.SCALE
            font_desc.set_size(int(base_size * doc.zoom_level))
            page.text_view.override_font(font_desc)
        
        self.statusbar.update(1, 1, 0, doc.zoom_level)
    
    def _on_about(self):
        """Show About dialog with setup and usage instructions."""
        # Create custom About dialog
        about_win = Gtk.Dialog(
            title="About MintPad",
            parent=self,
            modal=True,
            destroy_with_parent=True
        )
        about_win.set_default_size(550, 550)
        about_win.add_button("Close", Gtk.ResponseType.CLOSE)
        
        content = about_win.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(15)
        content.set_margin_bottom(10)
        content.set_margin_start(20)
        content.set_margin_end(20)
        
        # Title
        title = Gtk.Label()
        title.set_markup("<span size='xx-large' weight='bold'>📝 MintPad</span>")
        content.pack_start(title, False, False, 5)
        
        version = Gtk.Label()
        version.set_markup("<span size='large'>Version 3.0 - Rich Text Editor</span>")
        content.pack_start(version, False, False, 5)
        
        desc = Gtk.Label()
        desc.set_markup("<i>A lightweight, native GTK3 rich text editor for Linux</i>")
        content.pack_start(desc, False, False, 10)
        
        # Create scrolled window with text view
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        
        text_view = Gtk.TextView()
        text_view.set_editable(False)
        text_view.set_cursor_visible(False)
        text_view.set_wrap_mode(Gtk.WrapMode.WORD)
        text_view.set_left_margin(10)
        text_view.set_right_margin(10)
        text_view.set_top_margin(10)
        text_view.set_bottom_margin(10)
        
        buffer = text_view.get_buffer()
        buffer.set_text("""📋 FEATURES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Rich text formatting (bold, italic, underline, strikethrough)
• Headings (H1-H6)
• Bullet lists, numbered lists, and checklists
• Text color and highlight color
• Insert images, tables, links, horizontal rules
• PDF export
• Auto-save and session restore
• Tabbed document interface

⌨️ KEYBOARD SHORTCUTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FILE:
  Ctrl+N        New document
  Ctrl+O        Open file
  Ctrl+S        Save
  Ctrl+Shift+S  Save As
  Ctrl+W        Close tab
  Ctrl+P        Export to PDF

EDIT:
  Ctrl+Z        Undo
  Ctrl+Y        Redo
  Ctrl+F        Find
  Ctrl+H        Find & Replace
  Ctrl+V        Paste (with formatting)
  Ctrl+Shift+V  Paste as plain text

FORMAT:
  Ctrl+B        Bold
  Ctrl+I        Italic
  Ctrl+U        Underline

VIEW:
  Ctrl++        Zoom in
  Ctrl+-        Zoom out
  Ctrl+0        Reset zoom

📝 USAGE TIPS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• LISTS: Click list button, type content, press Enter to auto-continue
• PASTE FROM AI: Markdown (**bold**, *bullets) auto-converts to rich text
• CHECKLISTS: Click checkbox to toggle ☐ ↔ ☑
• AUTO-SAVE: Content saved automatically every 5 seconds

💾 INSTALLATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Run:  sudo ./install.sh
Launch:  mintpad  (or from application menu)

🗑️ UNINSTALL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Run:  sudo ./uninstall.sh
User data remains in:  ~/.local/share/mintpad/
""")
        
        scrolled.add(text_view)
        content.pack_start(scrolled, True, True, 0)
        
        # Copyright
        copyright_label = Gtk.Label()
        copyright_label.set_markup("<small>© 2024 MintPad Project • MIT License</small>")
        content.pack_start(copyright_label, False, False, 5)
        
        about_win.show_all()
        about_win.run()
        about_win.destroy()
    
    # =========================================================================
    # Auto-Save & Session
    # =========================================================================
    
    def _on_text_changed(self, buffer, doc: Document):
        """Handle text changes with debounced auto-save."""
        if not doc.is_modified:
            doc.is_modified = True
            self._update_tab_title(doc)
        
        if doc.save_timeout_id:
            GLib.source_remove(doc.save_timeout_id)
        
        doc.save_timeout_id = GLib.timeout_add(
            self.SAVE_DELAY_MS,
            self._autosave_document,
            doc
        )
    
    def _on_cursor_moved(self, buffer, location, mark, doc: Document):
        """Handle cursor movement - update status bar and toolbar."""
        if mark.get_name() != "insert":
            return
        
        line = location.get_line() + 1
        column = location.get_line_offset() + 1
        
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        char_count = end.get_offset()
        
        self.statusbar.update(line, column, char_count, doc.zoom_level)
        
        # Update toolbar state
        format_state = buffer.get_format_at_cursor()
        self.toolbar.update_state(format_state)
    
    def _autosave_document(self, doc: Document) -> bool:
        """Save document to autosave directory."""
        try:
            content = doc.get_content_html()
            
            autosave_path = self.AUTOSAVE_DIR / f"{doc.doc_uuid}.mpd"
            temp_path = autosave_path.with_suffix('.tmp')
            
            with open(temp_path, 'w', encoding='utf-8') as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            
            os.replace(temp_path, autosave_path)
            
        except Exception as e:
            print(f"Autosave error: {e}", file=sys.stderr)
        
        doc.save_timeout_id = None
        return False
    
    def _save_session(self):
        """Save all tabs state."""
        tabs = []
        
        for i in range(self.notebook.get_n_pages()):
            page = self.notebook.get_nth_page(i)
            if not hasattr(page, 'doc_uuid'):
                continue
            
            doc = self.documents.get(page.doc_uuid)
            if not doc:
                continue
            
            cursor_mark = doc.text_buffer.get_insert()
            cursor_iter = doc.text_buffer.get_iter_at_mark(cursor_mark)
            
            tabs.append({
                "uuid": doc.doc_uuid,
                "file_path": str(doc.file_path) if doc.file_path else None,
                "is_modified": doc.is_modified,
                "cursor_offset": cursor_iter.get_offset(),
                "zoom_level": doc.zoom_level
            })
        
        session = {
            "tabs": tabs,
            "active_tab": self.notebook.get_current_page(),
            "toolbar_visible": self.toolbar_visible,
            "statusbar_visible": self.statusbar_visible
        }
        
        try:
            with open(self.SESSION_FILE, 'w', encoding='utf-8') as f:
                json.dump(session, f, indent=2)
        except Exception as e:
            print(f"Error saving session: {e}", file=sys.stderr)
    
    def _load_session(self):
        """Restore tabs from session file."""
        if not self.SESSION_FILE.exists():
            return
        
        try:
            with open(self.SESSION_FILE, 'r', encoding='utf-8') as f:
                session = json.load(f)
            
            self.toolbar_visible = session.get("toolbar_visible", True)
            self.statusbar_visible = session.get("statusbar_visible", True)
            self.toolbar.set_visible(self.toolbar_visible)
            self.statusbar.set_visible(self.statusbar_visible)
            
            active_tab = session.get("active_tab", 0)
            
            for tab_data in session.get("tabs", []):
                doc_uuid = tab_data.get("uuid")
                if not doc_uuid:
                    continue
                
                autosave_path = self.AUTOSAVE_DIR / f"{doc_uuid}.mpd"
                if not autosave_path.exists():
                    continue
                
                file_path_str = tab_data.get("file_path")
                file_path = Path(file_path_str) if file_path_str else None
                
                doc = Document(
                    doc_uuid=doc_uuid,
                    file_path=file_path,
                    is_modified=tab_data.get("is_modified", False),
                    zoom_level=tab_data.get("zoom_level", 1.0)
                )
                
                doc.text_buffer.connect("changed", self._on_text_changed, doc)
                doc.text_buffer.connect("mark-set", self._on_cursor_moved, doc)
                
                try:
                    content = autosave_path.read_text(encoding='utf-8')
                    doc.text_buffer.handler_block_by_func(self._on_text_changed)
                    deserialize_html(doc.text_buffer, content)
                    doc.text_buffer.handler_unblock_by_func(self._on_text_changed)
                except Exception as e:
                    print(f"Error loading autosave: {e}", file=sys.stderr)
                    continue
                
                self.documents[doc_uuid] = doc
                page_num = self._add_tab(doc)
                
                cursor_offset = tab_data.get("cursor_offset", 0)
                page = self.notebook.get_nth_page(page_num)
                GLib.idle_add(self._restore_cursor, doc, page.text_view, cursor_offset)
            
            if self.notebook.get_n_pages() > 0:
                active_tab = min(active_tab, self.notebook.get_n_pages() - 1)
                self.notebook.set_current_page(active_tab)
                
        except Exception as e:
            print(f"Error loading session: {e}", file=sys.stderr)
    
    def _restore_cursor(self, doc, text_view, offset):
        """Restore cursor position."""
        try:
            text_iter = doc.text_buffer.get_iter_at_offset(offset)
            doc.text_buffer.place_cursor(text_iter)
            text_view.scroll_to_mark(doc.text_buffer.get_insert(), 0.0, True, 0.5, 0.5)
        except Exception:
            pass
        return False
    
    def _save_state(self):
        """Save window geometry."""
        try:
            position = self.get_position()
            size = self.get_size()
            
            state = {
                "window": {
                    "x": position.root_x,
                    "y": position.root_y,
                    "width": size.width,
                    "height": size.height
                }
            }
            
            with open(self.STATE_FILE, 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2)
                
        except Exception as e:
            print(f"Error saving state: {e}", file=sys.stderr)
    
    def _load_state(self):
        """Load window geometry."""
        if not self.STATE_FILE.exists():
            return
        
        try:
            with open(self.STATE_FILE, 'r', encoding='utf-8') as f:
                state = json.load(f)
            
            if "window" in state:
                w = state["window"]
                if "width" in w and "height" in w:
                    self.set_default_size(w["width"], w["height"])
                if "x" in w and "y" in w:
                    self.move(w["x"], w["y"])
                    
        except Exception as e:
            print(f"Error loading state: {e}", file=sys.stderr)
    
    # =========================================================================
    # Event Handlers
    # =========================================================================
    
    def _on_tab_switched(self, notebook, page, page_num):
        """Handle tab switch."""
        if hasattr(page, 'text_view'):
            GLib.idle_add(page.text_view.grab_focus)
        
        if hasattr(page, 'doc_uuid'):
            doc = self.documents.get(page.doc_uuid)
            if doc:
                self._apply_zoom(doc)
    
    def _on_delete_event(self, widget, event):
        """Handle window close."""
        for doc in self.documents.values():
            if doc.save_timeout_id:
                GLib.source_remove(doc.save_timeout_id)
                doc.save_timeout_id = None
            self._autosave_document(doc)
        
        self._save_session()
        self._save_state()
        
        return False
    
    def _next_tab(self):
        current = self.notebook.get_current_page()
        total = self.notebook.get_n_pages()
        if total > 0:
            self.notebook.set_current_page((current + 1) % total)
    
    def _prev_tab(self):
        current = self.notebook.get_current_page()
        total = self.notebook.get_n_pages()
        if total > 0:
            self.notebook.set_current_page((current - 1) % total)
    
    def _show_error(self, message: str):
        dialog = Gtk.MessageDialog(
            parent=self, flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.OK,
            message_format=message
        )
        dialog.run()
        dialog.destroy()
    
    def _show_info(self, message: str):
        dialog = Gtk.MessageDialog(
            parent=self, flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK,
            message_format=message
        )
        dialog.run()
        dialog.destroy()


# ============================================================================
# Application
# ============================================================================

class MintPadApplication(Gtk.Application):
    """GTK Application wrapper."""
    
    def __init__(self):
        super().__init__(
            application_id="org.mintpad.MintPad",
            flags=Gio.ApplicationFlags.FLAGS_NONE
        )
        self.window = None
    
    def do_activate(self):
        if not self.window:
            self.window = MintPad(self)
        
        self.window.present()
        self.window.show_all()
    
    def do_startup(self):
        Gtk.Application.do_startup(self)


def main():
    app = MintPadApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
