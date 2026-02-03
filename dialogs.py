#!/usr/bin/env python3
"""
MintPad Dialogs
===============

Insert dialogs for images, tables, links, and other rich content.

Author: MintPad Project
License: MIT
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, GdkPixbuf

from pathlib import Path
from typing import Optional, Tuple


# ============================================================================
# Insert Link Dialog
# ============================================================================

class InsertLinkDialog(Gtk.Dialog):
    """Dialog for inserting or editing a hyperlink."""
    
    def __init__(self, parent, url: str = "", text: str = ""):
        super().__init__(
            title="Insert Link",
            parent=parent,
            flags=Gtk.DialogFlags.MODAL | Gtk.DialogFlags.DESTROY_WITH_PARENT
        )
        
        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OK, Gtk.ResponseType.OK
        )
        
        self.set_default_size(400, -1)
        
        # Content area
        content = self.get_content_area()
        content.set_spacing(10)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        
        # URL entry
        url_label = Gtk.Label(label="URL:", xalign=0)
        content.pack_start(url_label, False, False, 0)
        
        self.url_entry = Gtk.Entry()
        self.url_entry.set_text(url)
        self.url_entry.set_placeholder_text("https://example.com")
        content.pack_start(self.url_entry, False, False, 0)
        
        # Text entry
        text_label = Gtk.Label(label="Link Text (optional):", xalign=0)
        content.pack_start(text_label, False, False, 0)
        
        self.text_entry = Gtk.Entry()
        self.text_entry.set_text(text)
        self.text_entry.set_placeholder_text("Click here")
        content.pack_start(self.text_entry, False, False, 0)
        
        self.show_all()
    
    def get_link_data(self) -> Tuple[str, str]:
        """Get the URL and text from the dialog."""
        url = self.url_entry.get_text().strip()
        text = self.text_entry.get_text().strip()
        
        if not text:
            text = url
        
        return url, text


# ============================================================================
# Insert Image Dialog
# ============================================================================

class InsertImageDialog(Gtk.FileChooserDialog):
    """Dialog for selecting an image to insert."""
    
    def __init__(self, parent):
        super().__init__(
            title="Insert Image",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN
        )
        
        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN, Gtk.ResponseType.OK
        )
        
        # Image filter
        filter_images = Gtk.FileFilter()
        filter_images.set_name("Images")
        filter_images.add_mime_type("image/png")
        filter_images.add_mime_type("image/jpeg")
        filter_images.add_mime_type("image/gif")
        filter_images.add_mime_type("image/svg+xml")
        filter_images.add_pattern("*.png")
        filter_images.add_pattern("*.jpg")
        filter_images.add_pattern("*.jpeg")
        filter_images.add_pattern("*.gif")
        filter_images.add_pattern("*.svg")
        self.add_filter(filter_images)
        
        # All files filter
        filter_all = Gtk.FileFilter()
        filter_all.set_name("All Files")
        filter_all.add_pattern("*")
        self.add_filter(filter_all)
        
        # Preview widget
        self.preview = Gtk.Image()
        self.set_preview_widget(self.preview)
        self.connect("update-preview", self._on_update_preview)
    
    def _on_update_preview(self, chooser):
        """Update image preview when selection changes."""
        filename = chooser.get_preview_filename()
        
        if filename and Path(filename).is_file():
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(filename, 200, 200)
                self.preview.set_from_pixbuf(pixbuf)
                chooser.set_preview_widget_active(True)
            except Exception:
                chooser.set_preview_widget_active(False)
        else:
            chooser.set_preview_widget_active(False)
    
    def get_image_path(self) -> Optional[str]:
        """Run dialog and return selected image path."""
        response = self.run()
        
        if response == Gtk.ResponseType.OK:
            return self.get_filename()
        
        return None


# ============================================================================
# Insert Table Dialog
# ============================================================================

class InsertTableDialog(Gtk.Dialog):
    """Dialog for inserting a table."""
    
    def __init__(self, parent):
        super().__init__(
            title="Insert Table",
            parent=parent,
            flags=Gtk.DialogFlags.MODAL | Gtk.DialogFlags.DESTROY_WITH_PARENT
        )
        
        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OK, Gtk.ResponseType.OK
        )
        
        self.set_default_size(300, -1)
        
        content = self.get_content_area()
        content.set_spacing(10)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        
        # Grid for inputs
        grid = Gtk.Grid()
        grid.set_row_spacing(10)
        grid.set_column_spacing(10)
        content.pack_start(grid, False, False, 0)
        
        # Rows
        rows_label = Gtk.Label(label="Rows:", xalign=0)
        grid.attach(rows_label, 0, 0, 1, 1)
        
        self.rows_spin = Gtk.SpinButton.new_with_range(1, 20, 1)
        self.rows_spin.set_value(3)
        grid.attach(self.rows_spin, 1, 0, 1, 1)
        
        # Columns
        cols_label = Gtk.Label(label="Columns:", xalign=0)
        grid.attach(cols_label, 0, 1, 1, 1)
        
        self.cols_spin = Gtk.SpinButton.new_with_range(1, 10, 1)
        self.cols_spin.set_value(3)
        grid.attach(self.cols_spin, 1, 1, 1, 1)
        
        # Header row option
        self.header_check = Gtk.CheckButton(label="Include header row")
        self.header_check.set_active(True)
        content.pack_start(self.header_check, False, False, 0)
        
        self.show_all()
    
    def get_table_dimensions(self) -> Tuple[int, int, bool]:
        """Get rows, columns, and header flag."""
        rows = int(self.rows_spin.get_value())
        cols = int(self.cols_spin.get_value())
        has_header = self.header_check.get_active()
        
        return rows, cols, has_header


# ============================================================================
# Find/Replace Dialog
# ============================================================================

class FindReplaceDialog(Gtk.Dialog):
    """Dialog for find and replace operations."""
    
    def __init__(self, parent, replace_mode: bool = False):
        title = "Find and Replace" if replace_mode else "Find"
        
        super().__init__(
            title=title,
            parent=parent,
            flags=Gtk.DialogFlags.DESTROY_WITH_PARENT  # Not modal
        )
        
        self.replace_mode = replace_mode
        
        # Buttons
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self.find_next_btn = self.add_button("Find Next", 1)
        
        if replace_mode:
            self.replace_btn = self.add_button("Replace", 2)
            self.replace_all_btn = self.add_button("Replace All", 3)
        
        self.set_default_size(400, -1)
        
        content = self.get_content_area()
        content.set_spacing(10)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        
        # Find entry
        find_label = Gtk.Label(label="Find:", xalign=0)
        content.pack_start(find_label, False, False, 0)
        
        self.find_entry = Gtk.Entry()
        self.find_entry.connect("activate", lambda w: self.response(1))
        content.pack_start(self.find_entry, False, False, 0)
        
        # Replace entry (if in replace mode)
        if replace_mode:
            replace_label = Gtk.Label(label="Replace with:", xalign=0)
            content.pack_start(replace_label, False, False, 0)
            
            self.replace_entry = Gtk.Entry()
            content.pack_start(self.replace_entry, False, False, 0)
        
        # Options
        options_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        content.pack_start(options_box, False, False, 0)
        
        self.case_check = Gtk.CheckButton(label="Match case")
        options_box.pack_start(self.case_check, False, False, 0)
        
        self.whole_word_check = Gtk.CheckButton(label="Whole words only")
        options_box.pack_start(self.whole_word_check, False, False, 0)
        
        self.show_all()
    
    def get_find_text(self) -> str:
        """Get the search text."""
        return self.find_entry.get_text()
    
    def get_replace_text(self) -> str:
        """Get the replacement text."""
        if self.replace_mode:
            return self.replace_entry.get_text()
        return ""
    
    def is_case_sensitive(self) -> bool:
        """Check if case-sensitive search is enabled."""
        return self.case_check.get_active()
    
    def is_whole_word(self) -> bool:
        """Check if whole word matching is enabled."""
        return self.whole_word_check.get_active()


# ============================================================================
# Color Chooser Dialog
# ============================================================================

class ColorChooserDialog(Gtk.ColorChooserDialog):
    """Simple wrapper for color selection."""
    
    def __init__(self, parent, title: str = "Choose Color"):
        super().__init__(title=title, parent=parent)
    
    def get_hex_color(self) -> Optional[str]:
        """Run dialog and return hex color string."""
        response = self.run()
        
        if response == Gtk.ResponseType.OK:
            rgba = self.get_rgba()
            r = int(rgba.red * 255)
            g = int(rgba.green * 255)
            b = int(rgba.blue * 255)
            return f"#{r:02x}{g:02x}{b:02x}"
        
        return None


# ============================================================================
# Export PDF Dialog
# ============================================================================

class ExportPDFDialog(Gtk.FileChooserDialog):
    """Dialog for exporting to PDF."""
    
    def __init__(self, parent, default_name: str = "document.pdf"):
        super().__init__(
            title="Export to PDF",
            parent=parent,
            action=Gtk.FileChooserAction.SAVE
        )
        
        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_SAVE, Gtk.ResponseType.OK
        )
        
        self.set_do_overwrite_confirmation(True)
        self.set_current_name(default_name)
        
        # PDF filter
        filter_pdf = Gtk.FileFilter()
        filter_pdf.set_name("PDF Documents")
        filter_pdf.add_mime_type("application/pdf")
        filter_pdf.add_pattern("*.pdf")
        self.add_filter(filter_pdf)
    
    def get_pdf_path(self) -> Optional[str]:
        """Run dialog and return selected PDF path."""
        response = self.run()
        
        if response == Gtk.ResponseType.OK:
            path = self.get_filename()
            if not path.lower().endswith('.pdf'):
                path += '.pdf'
            return path
        
        return None


# ============================================================================
# Font Selector Popover
# ============================================================================

class FontSelectorPopover(Gtk.Popover):
    """Popover for selecting font family and size."""
    
    def __init__(self, relative_to):
        super().__init__()
        self.set_relative_to(relative_to)
        
        # Container
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        self.add(box)
        
        # Font family combo
        family_label = Gtk.Label(label="Font Family:", xalign=0)
        box.pack_start(family_label, False, False, 0)
        
        self.family_combo = Gtk.ComboBoxText()
        for family in ["Sans", "Serif", "Monospace", "Arial", "Times New Roman", "Courier New"]:
            self.family_combo.append_text(family)
        self.family_combo.set_active(0)
        box.pack_start(self.family_combo, False, False, 0)
        
        # Font size spin
        size_label = Gtk.Label(label="Font Size:", xalign=0)
        box.pack_start(size_label, False, False, 0)
        
        self.size_spin = Gtk.SpinButton.new_with_range(6, 72, 1)
        self.size_spin.set_value(11)
        box.pack_start(self.size_spin, False, False, 0)
        
        # Apply button
        apply_btn = Gtk.Button(label="Apply")
        apply_btn.connect("clicked", lambda w: self.emit("closed"))
        box.pack_start(apply_btn, False, False, 5)
        
        box.show_all()
    
    def get_font_family(self) -> str:
        """Get selected font family."""
        return self.family_combo.get_active_text() or "Sans"
    
    def get_font_size(self) -> int:
        """Get selected font size."""
        return int(self.size_spin.get_value())
