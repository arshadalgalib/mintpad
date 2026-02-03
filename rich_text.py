#!/usr/bin/env python3
"""
MintPad Rich Text Engine
========================

Provides rich text formatting support using GTK's GtkTextBuffer tag system.
Handles HTML serialization/deserialization for persistent storage.

Author: MintPad Project
License: MIT
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Pango', '1.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gdk, Pango, GdkPixbuf, GLib

import re
import base64
import html
from html.parser import HTMLParser
from io import BytesIO
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass
from enum import Enum


class TextAlign(Enum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"
    JUSTIFY = "justify"


class ListType(Enum):
    NONE = "none"
    BULLET = "bullet"
    NUMBERED = "numbered"
    CHECKLIST = "checklist"


# ============================================================================
# Tag Definitions
# ============================================================================

# Standard formatting tags
FORMATTING_TAGS = {
    "bold": {"weight": Pango.Weight.BOLD},
    "italic": {"style": Pango.Style.ITALIC},
    "underline": {"underline": Pango.Underline.SINGLE},
    "strikethrough": {"strikethrough": True},
    "subscript": {"rise": -5000, "scale": 0.8},
    "superscript": {"rise": 8000, "scale": 0.8},
}

# Heading tags with scale factors
HEADING_TAGS = {
    "h1": {"scale": 2.0, "weight": Pango.Weight.BOLD, "pixels-above-lines": 16, "pixels-below-lines": 8},
    "h2": {"scale": 1.75, "weight": Pango.Weight.BOLD, "pixels-above-lines": 14, "pixels-below-lines": 6},
    "h3": {"scale": 1.5, "weight": Pango.Weight.BOLD, "pixels-above-lines": 12, "pixels-below-lines": 4},
    "h4": {"scale": 1.25, "weight": Pango.Weight.BOLD, "pixels-above-lines": 10, "pixels-below-lines": 4},
    "h5": {"scale": 1.1, "weight": Pango.Weight.BOLD, "pixels-above-lines": 8, "pixels-below-lines": 2},
    "h6": {"scale": 1.0, "weight": Pango.Weight.BOLD, "pixels-above-lines": 6, "pixels-below-lines": 2},
}

# Alignment tags
ALIGN_TAGS = {
    "align-left": {"justification": Gtk.Justification.LEFT},
    "align-center": {"justification": Gtk.Justification.CENTER},
    "align-right": {"justification": Gtk.Justification.RIGHT},
    "align-justify": {"justification": Gtk.Justification.FILL},
}

# List and special block tags
BLOCK_TAGS = {
    "blockquote": {"left-margin": 30, "style": Pango.Style.ITALIC, "foreground": "#555555"},
    "code": {"family": "monospace", "background": "#f0f0f0", "foreground": "#333333"},
    "indent-1": {"left-margin": 30},
    "indent-2": {"left-margin": 60},
    "indent-3": {"left-margin": 90},
}

# Common font sizes
FONT_SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72]

# Common font families
FONT_FAMILIES = [
    "Sans", "Serif", "Monospace",
    "Arial", "Helvetica", "Times New Roman", "Courier New",
    "Ubuntu", "Noto Sans", "DejaVu Sans"
]


# ============================================================================
# Rich Text Buffer
# ============================================================================

class RichTextBuffer(Gtk.TextBuffer):
    """Extended TextBuffer with rich text formatting support and undo/redo."""
    
    MAX_UNDO_LEVELS = 100
    
    def __init__(self):
        super().__init__()
        self._setup_tags()
        self._embedded_objects: Dict[str, Any] = {}  # anchor_id -> object data
        
        # Undo/redo stacks
        self._undo_stack: List[Tuple[str, Any]] = []  # (action_type, data)
        self._redo_stack: List[Tuple[str, Any]] = []
        self._undo_in_progress = False
        self._user_action_count = 0
        self._pending_action: Optional[Tuple[str, Any]] = None
        
        # Connect signals for undo tracking
        self.connect("insert-text", self._on_insert_text_before)
        self.connect_after("insert-text", self._on_insert_text_after)
        self.connect("delete-range", self._on_delete_range_before)
    
    def _on_insert_text_before(self, buffer, location, text, length):
        """Track text insertion for undo."""
        if self._undo_in_progress:
            return
        
        offset = location.get_offset()
        self._pending_action = ("insert", {"offset": offset, "text": text})
    
    def _on_insert_text_after(self, buffer, location, text, length):
        """Finalize insert tracking."""
        if self._undo_in_progress or not self._pending_action:
            return
        
        if self._pending_action[0] == "insert":
            self._push_undo(self._pending_action)
            self._redo_stack.clear()
        self._pending_action = None
    
    def _on_delete_range_before(self, buffer, start, end):
        """Track text deletion for undo."""
        if self._undo_in_progress:
            return
        
        offset = start.get_offset()
        text = buffer.get_text(start, end, True)
        self._push_undo(("delete", {"offset": offset, "text": text}))
        self._redo_stack.clear()
    
    def _push_undo(self, action: Tuple[str, Any]):
        """Push action to undo stack."""
        self._undo_stack.append(action)
        if len(self._undo_stack) > self.MAX_UNDO_LEVELS:
            self._undo_stack.pop(0)
    
    def can_undo(self) -> bool:
        """Check if undo is available."""
        return len(self._undo_stack) > 0
    
    def can_redo(self) -> bool:
        """Check if redo is available."""
        return len(self._redo_stack) > 0
    
    def undo(self):
        """Undo last action."""
        if not self._undo_stack:
            return
        
        self._undo_in_progress = True
        try:
            action_type, data = self._undo_stack.pop()
            
            if action_type == "insert":
                # Undo insert = delete the text
                start = self.get_iter_at_offset(data["offset"])
                end = self.get_iter_at_offset(data["offset"] + len(data["text"]))
                self.delete(start, end)
                self._redo_stack.append(("insert", data))
                
            elif action_type == "delete":
                # Undo delete = insert the text back
                pos = self.get_iter_at_offset(data["offset"])
                self.insert(pos, data["text"])
                self._redo_stack.append(("delete", data))
                
        finally:
            self._undo_in_progress = False
    
    def redo(self):
        """Redo last undone action."""
        if not self._redo_stack:
            return
        
        self._undo_in_progress = True
        try:
            action_type, data = self._redo_stack.pop()
            
            if action_type == "insert":
                # Redo insert = insert the text
                pos = self.get_iter_at_offset(data["offset"])
                self.insert(pos, data["text"])
                self._undo_stack.append(("insert", data))
                
            elif action_type == "delete":
                # Redo delete = delete the text
                start = self.get_iter_at_offset(data["offset"])
                end = self.get_iter_at_offset(data["offset"] + len(data["text"]))
                self.delete(start, end)
                self._undo_stack.append(("delete", data))
                
        finally:
            self._undo_in_progress = False
        
    def _setup_tags(self):
        """Create all formatting tags."""
        tag_table = self.get_tag_table()
        
        # Standard formatting
        for name, props in FORMATTING_TAGS.items():
            tag = Gtk.TextTag(name=name)
            for prop, value in props.items():
                tag.set_property(prop, value)
            tag_table.add(tag)
        
        # Headings
        for name, props in HEADING_TAGS.items():
            tag = Gtk.TextTag(name=name)
            for prop, value in props.items():
                tag.set_property(prop, value)
            tag_table.add(tag)
        
        # Alignment
        for name, props in ALIGN_TAGS.items():
            tag = Gtk.TextTag(name=name)
            for prop, value in props.items():
                tag.set_property(prop, value)
            tag_table.add(tag)
        
        # Block formatting
        for name, props in BLOCK_TAGS.items():
            tag = Gtk.TextTag(name=name)
            for prop, value in props.items():
                tag.set_property(prop, value)
            tag_table.add(tag)
        
        # Link tag (special handling)
        link_tag = Gtk.TextTag(name="link")
        link_tag.set_property("foreground", "#0066cc")
        link_tag.set_property("underline", Pango.Underline.SINGLE)
        tag_table.add(link_tag)
    
    def _get_or_create_tag(self, name: str, **props) -> Gtk.TextTag:
        """Get existing tag or create new one with properties."""
        tag_table = self.get_tag_table()
        tag = tag_table.lookup(name)
        
        if not tag:
            tag = Gtk.TextTag(name=name)
            for prop, value in props.items():
                tag.set_property(prop, value)
            tag_table.add(tag)
        
        return tag
    
    # =========================================================================
    # Formatting Operations
    # =========================================================================
    
    def toggle_tag(self, tag_name: str):
        """Toggle a formatting tag on the selection or at cursor."""
        if self.get_has_selection():
            start, end = self.get_selection_bounds()
            if self._has_tag_in_range(tag_name, start, end):
                self.remove_tag_by_name(tag_name, start, end)
            else:
                self.apply_tag_by_name(tag_name, start, end)
        # If no selection, the tag will be applied to next typed text
    
    def apply_format(self, tag_name: str):
        """Apply a tag to the current selection."""
        if self.get_has_selection():
            start, end = self.get_selection_bounds()
            self.apply_tag_by_name(tag_name, start, end)
    
    def remove_format(self, tag_name: str):
        """Remove a tag from the current selection."""
        if self.get_has_selection():
            start, end = self.get_selection_bounds()
            self.remove_tag_by_name(tag_name, start, end)
    
    def set_heading(self, level: int):
        """Set heading level (0 = normal, 1-6 = heading)."""
        if not self.get_has_selection():
            return
        
        start, end = self.get_selection_bounds()
        
        # Remove all heading tags first
        for h in HEADING_TAGS:
            self.remove_tag_by_name(h, start, end)
        
        # Apply new heading if not 0
        if 1 <= level <= 6:
            self.apply_tag_by_name(f"h{level}", start, end)
    
    def set_alignment(self, align: TextAlign):
        """Set text alignment for current selection/paragraph."""
        if not self.get_has_selection():
            # Get current line
            cursor = self.get_iter_at_mark(self.get_insert())
            start = cursor.copy()
            start.set_line_offset(0)
            end = cursor.copy()
            if not end.ends_line():
                end.forward_to_line_end()
        else:
            start, end = self.get_selection_bounds()
        
        # Remove existing alignment
        for a in ALIGN_TAGS:
            self.remove_tag_by_name(a, start, end)
        
        # Apply new alignment
        tag_name = f"align-{align.value}"
        self.apply_tag_by_name(tag_name, start, end)
    
    def set_font_family(self, family: str):
        """Set font family for selection."""
        if not self.get_has_selection():
            return
        
        start, end = self.get_selection_bounds()
        tag_name = f"font-{family.lower().replace(' ', '-')}"
        tag = self._get_or_create_tag(tag_name, family=family)
        self.apply_tag(tag, start, end)
    
    def set_font_size(self, size: int):
        """Set font size in points for selection."""
        if not self.get_has_selection():
            return
        
        start, end = self.get_selection_bounds()
        tag_name = f"size-{size}"
        tag = self._get_or_create_tag(tag_name, **{"size-points": float(size)})
        self.apply_tag(tag, start, end)
    
    def set_text_color(self, color: str):
        """Set text foreground color (hex format)."""
        if not self.get_has_selection():
            return
        
        start, end = self.get_selection_bounds()
        tag_name = f"fg-{color.lstrip('#')}"
        tag = self._get_or_create_tag(tag_name, foreground=color)
        self.apply_tag(tag, start, end)
    
    def set_background_color(self, color: str):
        """Set text background/highlight color (hex format)."""
        if not self.get_has_selection():
            return
        
        start, end = self.get_selection_bounds()
        tag_name = f"bg-{color.lstrip('#')}"
        tag = self._get_or_create_tag(tag_name, background=color)
        self.apply_tag(tag, start, end)
    
    def insert_link(self, url: str, text: Optional[str] = None):
        """Insert a hyperlink at cursor position."""
        if text is None:
            text = url
        
        cursor = self.get_iter_at_mark(self.get_insert())
        start_offset = cursor.get_offset()
        
        self.insert(cursor, text)
        
        start = self.get_iter_at_offset(start_offset)
        end = self.get_iter_at_offset(start_offset + len(text))
        
        # Apply link tag
        self.apply_tag_by_name("link", start, end)
        
        # Store URL in embedded objects
        link_id = f"link-{start_offset}"
        self._embedded_objects[link_id] = {"type": "link", "url": url, "offset": start_offset}
    
    # =========================================================================
    # List Operations - Windows 11 Notepad Style
    # =========================================================================
    
    # List pattern detection
    BULLET_PATTERN = re.compile(r'^(\s*)(•|[-*])\s')
    NUMBER_PATTERN = re.compile(r'^(\s*)(\d+)\.\s')
    CHECK_PATTERN = re.compile(r'^(\s*)([☐☑])\s')
    
    def toggle_bullet_list(self):
        """Toggle bullet list for current line(s)."""
        self._toggle_list_type("bullet")
    
    def toggle_numbered_list(self):
        """Toggle numbered list for current line(s)."""
        self._toggle_list_type("numbered")
    
    def toggle_checklist(self):
        """Toggle checklist for current line(s)."""
        self._toggle_list_type("checklist")
    
    def _toggle_list_type(self, list_type: str):
        """Toggle a specific list type on current selection or line."""
        # Get selection or current line
        if self.get_has_selection():
            start, end = self.get_selection_bounds()
        else:
            cursor = self.get_iter_at_mark(self.get_insert())
            start = cursor.copy()
            start.set_line_offset(0)
            end = cursor.copy()
            if not end.ends_line():
                end.forward_to_line_end()
        
        # Process each line in selection
        start_line = start.get_line()
        end_line = end.get_line()
        
        self.begin_user_action()
        try:
            # Check if any line already has this list type
            has_list = False
            for line_num in range(start_line, end_line + 1):
                line_start = self.get_iter_at_line(line_num)
                line_end = line_start.copy()
                if not line_end.ends_line():
                    line_end.forward_to_line_end()
                line_text = self.get_text(line_start, line_end, True)
                
                if self._get_list_type(line_text) == list_type:
                    has_list = True
                    break
            
            # Toggle: remove if present, add if not
            number = 1
            for line_num in range(start_line, end_line + 1):
                line_start = self.get_iter_at_line(line_num)
                line_end = line_start.copy()
                if not line_end.ends_line():
                    line_end.forward_to_line_end()
                line_text = self.get_text(line_start, line_end, True)
                
                if has_list:
                    # Remove list formatting
                    self._remove_list_prefix(line_num)
                else:
                    # First remove any existing list formatting
                    self._remove_list_prefix(line_num)
                    # Then add new list formatting
                    line_start = self.get_iter_at_line(line_num)
                    if list_type == "bullet":
                        self.insert(line_start, "• ")
                    elif list_type == "numbered":
                        self.insert(line_start, f"{number}. ")
                        number += 1
                    elif list_type == "checklist":
                        self.insert(line_start, "☐ ")
        finally:
            self.end_user_action()
    
    def _get_list_type(self, line_text: str) -> Optional[str]:
        """Detect list type from line text."""
        if self.BULLET_PATTERN.match(line_text):
            return "bullet"
        if self.NUMBER_PATTERN.match(line_text):
            return "numbered"
        if self.CHECK_PATTERN.match(line_text):
            return "checklist"
        return None
    
    def _remove_list_prefix(self, line_num: int):
        """Remove any list prefix from a line."""
        line_start = self.get_iter_at_line(line_num)
        line_end = line_start.copy()
        if not line_end.ends_line():
            line_end.forward_to_line_end()
        line_text = self.get_text(line_start, line_end, True)
        
        # Check for bullet
        match = self.BULLET_PATTERN.match(line_text)
        if match:
            prefix_len = match.end()
            prefix_end = self.get_iter_at_line_offset(line_num, prefix_len)
            self.delete(line_start, prefix_end)
            return
        
        # Check for number
        match = self.NUMBER_PATTERN.match(line_text)
        if match:
            prefix_len = match.end()
            prefix_end = self.get_iter_at_line_offset(line_num, prefix_len)
            self.delete(line_start, prefix_end)
            return
        
        # Check for checklist
        match = self.CHECK_PATTERN.match(line_text)
        if match:
            prefix_len = match.end()
            prefix_end = self.get_iter_at_line_offset(line_num, prefix_len)
            self.delete(line_start, prefix_end)
            return
    
    def handle_enter_key(self) -> bool:
        """
        Handle Enter key press for list continuation.
        Returns True if handled (list continued), False otherwise.
        """
        cursor = self.get_iter_at_mark(self.get_insert())
        line_num = cursor.get_line()
        
        line_start = self.get_iter_at_line(line_num)
        line_end = line_start.copy()
        if not line_end.ends_line():
            line_end.forward_to_line_end()
        
        line_text = self.get_text(line_start, line_end, True)
        
        # Check for bullet list
        match = self.BULLET_PATTERN.match(line_text)
        if match:
            indent = match.group(1)
            content_start = match.end()
            content = line_text[content_start:]
            
            if not content.strip():
                # Empty list item - remove bullet and exit list
                self.delete(line_start, line_end)
                return True
            
            # Insert new line with bullet
            self.insert(cursor, f"\n{indent}• ")
            return True
        
        # Check for numbered list
        match = self.NUMBER_PATTERN.match(line_text)
        if match:
            indent = match.group(1)
            number = int(match.group(2))
            content_start = match.end()
            content = line_text[content_start:]
            
            if not content.strip():
                # Empty list item - remove number and exit list
                self.delete(line_start, line_end)
                return True
            
            # Insert new line with next number
            self.insert(cursor, f"\n{indent}{number + 1}. ")
            return True
        
        # Check for checklist
        match = self.CHECK_PATTERN.match(line_text)
        if match:
            indent = match.group(1)
            content_start = match.end()
            content = line_text[content_start:]
            
            if not content.strip():
                # Empty list item - remove checkbox and exit list
                self.delete(line_start, line_end)
                return True
            
            # Insert new line with unchecked box
            self.insert(cursor, f"\n{indent}☐ ")
            return True
        
        return False
    
    def handle_backspace_key(self) -> bool:
        """
        Handle Backspace key at start of list item.
        Returns True if handled (list prefix removed), False otherwise.
        """
        if self.get_has_selection():
            return False
        
        cursor = self.get_iter_at_mark(self.get_insert())
        
        # Only handle if at beginning of content (after list prefix)
        line_num = cursor.get_line()
        line_start = self.get_iter_at_line(line_num)
        line_end = line_start.copy()
        if not line_end.ends_line():
            line_end.forward_to_line_end()
        
        line_text = self.get_text(line_start, line_end, True)
        cursor_offset = cursor.get_line_offset()
        
        # Check if cursor is right after list prefix
        for pattern in [self.BULLET_PATTERN, self.NUMBER_PATTERN, self.CHECK_PATTERN]:
            match = pattern.match(line_text)
            if match and cursor_offset == match.end():
                # Remove the list prefix
                prefix_end = self.get_iter_at_line_offset(line_num, match.end())
                self.delete(line_start, prefix_end)
                return True
        
        return False
    
    def toggle_checklist_item(self, iter_at_click: Gtk.TextIter = None):
        """Toggle checkbox state at the given position or cursor."""
        if iter_at_click is None:
            iter_at_click = self.get_iter_at_mark(self.get_insert())
        
        line_num = iter_at_click.get_line()
        line_start = self.get_iter_at_line(line_num)
        line_end = line_start.copy()
        if not line_end.ends_line():
            line_end.forward_to_line_end()
        
        line_text = self.get_text(line_start, line_end, True)
        
        match = self.CHECK_PATTERN.match(line_text)
        if match:
            checkbox_pos = len(match.group(1))
            checkbox_iter = self.get_iter_at_line_offset(line_num, checkbox_pos)
            checkbox_end = self.get_iter_at_line_offset(line_num, checkbox_pos + 1)
            
            current_char = self.get_text(checkbox_iter, checkbox_end, True)
            
            self.begin_user_action()
            try:
                self.delete(checkbox_iter, checkbox_end)
                checkbox_iter = self.get_iter_at_line_offset(line_num, checkbox_pos)
                if current_char == "☐":
                    self.insert(checkbox_iter, "☑")
                else:
                    self.insert(checkbox_iter, "☐")
            finally:
                self.end_user_action()
    
    # =========================================================================
    # Rich Objects (Images, Tables, etc.)
    # =========================================================================
    
    def insert_image(self, pixbuf: GdkPixbuf.Pixbuf, anchor_id: Optional[str] = None) -> str:
        """Insert an image at the cursor position. Returns anchor ID."""
        cursor = self.get_iter_at_mark(self.get_insert())
        anchor = self.create_child_anchor(cursor)
        
        if anchor_id is None:
            anchor_id = f"img-{id(anchor)}"
        
        # Store image data
        self._embedded_objects[anchor_id] = {
            "type": "image",
            "pixbuf": pixbuf,
            "anchor": anchor,
            "width": pixbuf.get_width(),
            "height": pixbuf.get_height()
        }
        
        return anchor_id
    
    def insert_image_from_file(self, filepath: str) -> Optional[str]:
        """Insert image from file path."""
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(filepath)
            return self.insert_image(pixbuf)
        except Exception as e:
            print(f"Error loading image: {e}")
            return None
    
    def insert_image_from_base64(self, data: str, mime_type: str = "image/png") -> Optional[str]:
        """Insert image from base64 data."""
        try:
            image_data = base64.b64decode(data)
            loader = GdkPixbuf.PixbufLoader()
            loader.write(image_data)
            loader.close()
            pixbuf = loader.get_pixbuf()
            return self.insert_image(pixbuf)
        except Exception as e:
            print(f"Error loading base64 image: {e}")
            return None
    
    def insert_horizontal_rule(self):
        """Insert a horizontal rule."""
        cursor = self.get_iter_at_mark(self.get_insert())
        
        # Insert newlines if needed
        if cursor.get_line_offset() > 0:
            self.insert(cursor, "\n")
        
        # Insert a line of dashes with special tag
        hr_text = "─" * 50
        start_offset = cursor.get_offset()
        self.insert(cursor, hr_text + "\n")
        
        start = self.get_iter_at_offset(start_offset)
        end = self.get_iter_at_offset(start_offset + len(hr_text))
        
        # Create HR tag if needed
        hr_tag = self._get_or_create_tag("horizontal-rule", 
                                         foreground="#888888",
                                         justification=Gtk.Justification.CENTER)
        self.apply_tag(hr_tag, start, end)
    
    def insert_code_block(self, code: str = ""):
        """Insert a code block."""
        cursor = self.get_iter_at_mark(self.get_insert())
        
        if cursor.get_line_offset() > 0:
            self.insert(cursor, "\n")
        
        start_offset = cursor.get_offset()
        self.insert(cursor, code if code else " ")
        
        start = self.get_iter_at_offset(start_offset)
        end = self.get_iter_at_mark(self.get_insert())
        
        self.apply_tag_by_name("code", start, end)
    
    def insert_blockquote(self):
        """Insert a blockquote at cursor."""
        cursor = self.get_iter_at_mark(self.get_insert())
        start = cursor.copy()
        start.set_line_offset(0)
        
        end = cursor.copy()
        if not end.ends_line():
            end.forward_to_line_end()
        
        self.apply_tag_by_name("blockquote", start, end)
    
    # =========================================================================
    # Query Methods
    # =========================================================================
    
    def _has_tag_in_range(self, tag_name: str, start: Gtk.TextIter, end: Gtk.TextIter) -> bool:
        """Check if a tag is applied anywhere in the range."""
        tag = self.get_tag_table().lookup(tag_name)
        if not tag:
            return False
        
        iter = start.copy()
        while iter.compare(end) < 0:
            if iter.has_tag(tag):
                return True
            if not iter.forward_char():
                break
        return False
    
    def get_format_at_cursor(self) -> Dict[str, bool]:
        """Get formatting state at cursor position."""
        cursor = self.get_iter_at_mark(self.get_insert())
        tags = cursor.get_tags()
        
        result = {name: False for name in FORMATTING_TAGS}
        result.update({name: False for name in HEADING_TAGS})
        
        for tag in tags:
            name = tag.get_property("name")
            if name in result:
                result[name] = True
        
        return result
    
    def get_embedded_objects(self) -> Dict[str, Any]:
        """Get all embedded objects (images, etc.)."""
        return self._embedded_objects.copy()


# ============================================================================
# HTML Serialization
# ============================================================================

class HTMLSerializer:
    """Serialize RichTextBuffer to HTML."""
    
    @staticmethod
    def serialize(buffer: RichTextBuffer) -> str:
        """Convert buffer content to HTML string."""
        html_parts = []
        
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        
        current_tags = set()
        current_iter = start.copy()
        
        while current_iter.compare(end) < 0:
            # Check for child anchors (images)
            anchor = current_iter.get_child_anchor()
            if anchor:
                # Find image data
                for obj_id, obj_data in buffer._embedded_objects.items():
                    if obj_data.get("anchor") == anchor:
                        if obj_data["type"] == "image":
                            html_parts.append(HTMLSerializer._serialize_image(obj_data))
                        break
                current_iter.forward_char()
                continue
            
            # Get tags at this position
            tags = set(tag.get_property("name") for tag in current_iter.get_tags() if tag.get_property("name"))
            
            # Close tags that are no longer active
            for tag in current_tags - tags:
                html_parts.append(HTMLSerializer._get_close_tag(tag))
            
            # Open new tags
            for tag in tags - current_tags:
                html_parts.append(HTMLSerializer._get_open_tag(tag))
            
            current_tags = tags
            
            # Get character
            next_iter = current_iter.copy()
            next_iter.forward_char()
            char = buffer.get_text(current_iter, next_iter, True)
            
            # Escape HTML special characters
            if char == '\n':
                html_parts.append('<br>\n')
            else:
                html_parts.append(html.escape(char))
            
            current_iter = next_iter
        
        # Close remaining tags
        for tag in current_tags:
            html_parts.append(HTMLSerializer._get_close_tag(tag))
        
        return ''.join(html_parts)
    
    @staticmethod
    def _get_open_tag(tag_name: str) -> str:
        """Get HTML opening tag for a format tag."""
        tag_map = {
            "bold": "<b>",
            "italic": "<i>",
            "underline": "<u>",
            "strikethrough": "<s>",
            "superscript": "<sup>",
            "subscript": "<sub>",
            "code": "<code>",
            "blockquote": "<blockquote>",
            "link": "<a>",
        }
        
        if tag_name in tag_map:
            return tag_map[tag_name]
        
        if tag_name.startswith("h") and len(tag_name) == 2:
            return f"<{tag_name}>"
        
        if tag_name.startswith("align-"):
            align = tag_name.split("-")[1]
            return f'<p style="text-align:{align}">'
        
        if tag_name.startswith("fg-"):
            color = tag_name[3:]
            return f'<span style="color:#{color}">'
        
        if tag_name.startswith("bg-"):
            color = tag_name[3:]
            return f'<span style="background-color:#{color}">'
        
        if tag_name.startswith("size-"):
            size = tag_name[5:]
            return f'<span style="font-size:{size}pt">'
        
        if tag_name.startswith("font-"):
            font = tag_name[5:].replace("-", " ")
            return f'<span style="font-family:{font}">'
        
        return ""
    
    @staticmethod
    def _get_close_tag(tag_name: str) -> str:
        """Get HTML closing tag for a format tag."""
        tag_map = {
            "bold": "</b>",
            "italic": "</i>",
            "underline": "</u>",
            "strikethrough": "</s>",
            "superscript": "</sup>",
            "subscript": "</sub>",
            "code": "</code>",
            "blockquote": "</blockquote>",
            "link": "</a>",
        }
        
        if tag_name in tag_map:
            return tag_map[tag_name]
        
        if tag_name.startswith("h") and len(tag_name) == 2:
            return f"</{tag_name}>"
        
        if tag_name.startswith("align-"):
            return "</p>"
        
        if tag_name.startswith(("fg-", "bg-", "size-", "font-")):
            return "</span>"
        
        return ""
    
    @staticmethod
    def _serialize_image(obj_data: dict) -> str:
        """Serialize image to base64 data URI."""
        pixbuf = obj_data["pixbuf"]
        success, data = pixbuf.save_to_bufferv("png", [], [])
        
        if success:
            b64 = base64.b64encode(data).decode('ascii')
            return f'<img src="data:image/png;base64,{b64}" width="{obj_data["width"]}" height="{obj_data["height"]}">'
        
        return ""


# ============================================================================
# HTML Parser/Deserializer
# ============================================================================

class HTMLDeserializer(HTMLParser):
    """Parse HTML and apply to RichTextBuffer."""
    
    TAG_MAPPING = {
        'b': 'bold', 'strong': 'bold',
        'i': 'italic', 'em': 'italic',
        'u': 'underline',
        's': 'strikethrough', 'strike': 'strikethrough', 'del': 'strikethrough',
        'sup': 'superscript',
        'sub': 'subscript',
        'code': 'code',
        'blockquote': 'blockquote',
        'h1': 'h1', 'h2': 'h2', 'h3': 'h3', 'h4': 'h4', 'h5': 'h5', 'h6': 'h6',
    }
    
    def __init__(self, buffer: RichTextBuffer):
        super().__init__()
        self.buffer = buffer
        self.tag_stack: List[str] = []
        self.style_stack: List[Dict[str, str]] = []
    
    def deserialize(self, html_content: str):
        """Parse HTML and insert into buffer."""
        # Clean up HTML
        html_content = html_content.strip()
        self.feed(html_content)
    
    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str]]):
        """Handle opening HTML tag."""
        attrs_dict = dict(attrs)
        
        # Map HTML tag to buffer tag
        if tag in self.TAG_MAPPING:
            self.tag_stack.append(self.TAG_MAPPING[tag])
        elif tag == 'br':
            self._insert_text('\n')
        elif tag == 'p':
            style = attrs_dict.get('style', '')
            align = self._parse_style_alignment(style)
            if align:
                self.tag_stack.append(f'align-{align}')
        elif tag == 'span':
            style = attrs_dict.get('style', '')
            style_tags = self._parse_style_to_tags(style)
            for st in style_tags:
                self.tag_stack.append(st)
            self.style_stack.append({"count": len(style_tags)})
        elif tag == 'img':
            src = attrs_dict.get('src', '')
            if src.startswith('data:image'):
                # Extract base64 data
                match = re.match(r'data:image/(\w+);base64,(.+)', src)
                if match:
                    mime_type, b64_data = match.groups()
                    self.buffer.insert_image_from_base64(b64_data, f"image/{mime_type}")
        elif tag == 'hr':
            self.buffer.insert_horizontal_rule()
        elif tag == 'a':
            self.tag_stack.append('link')
            # Store URL for later
            self._current_link_url = attrs_dict.get('href', '')
        elif tag == 'li':
            # Handle list items
            self._insert_text('• ')
    
    def handle_endtag(self, tag: str):
        """Handle closing HTML tag."""
        if tag in self.TAG_MAPPING:
            if self.tag_stack and self.tag_stack[-1] == self.TAG_MAPPING[tag]:
                self.tag_stack.pop()
        elif tag == 'p':
            self._insert_text('\n')
            if self.tag_stack and self.tag_stack[-1].startswith('align-'):
                self.tag_stack.pop()
        elif tag == 'span':
            if self.style_stack:
                style_info = self.style_stack.pop()
                for _ in range(style_info.get("count", 0)):
                    if self.tag_stack:
                        self.tag_stack.pop()
        elif tag == 'a':
            if self.tag_stack and self.tag_stack[-1] == 'link':
                self.tag_stack.pop()
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self._insert_text('\n')
            if self.tag_stack and self.tag_stack[-1] == tag:
                self.tag_stack.pop()
        elif tag == 'br':
            pass  # Already handled in starttag
        elif tag in ('ul', 'ol', 'li'):
            self._insert_text('\n')
    
    def handle_data(self, data: str):
        """Handle text content."""
        # Normalize whitespace
        data = re.sub(r'\s+', ' ', data)
        if data.strip():
            self._insert_text(data)
    
    def _insert_text(self, text: str):
        """Insert text with current tag stack."""
        cursor = self.buffer.get_iter_at_mark(self.buffer.get_insert())
        start_offset = cursor.get_offset()
        
        self.buffer.insert(cursor, text)
        
        # Apply tags
        start = self.buffer.get_iter_at_offset(start_offset)
        end = self.buffer.get_iter_at_mark(self.buffer.get_insert())
        
        for tag_name in self.tag_stack:
            tag = self.buffer.get_tag_table().lookup(tag_name)
            if tag:
                self.buffer.apply_tag(tag, start, end)
    
    def _parse_style_alignment(self, style: str) -> Optional[str]:
        """Extract text-align from style string."""
        match = re.search(r'text-align:\s*(\w+)', style)
        if match:
            align = match.group(1).lower()
            if align in ('left', 'center', 'right', 'justify'):
                return align
        return None
    
    def _parse_style_to_tags(self, style: str) -> List[str]:
        """Parse inline style to tag names."""
        tags = []
        
        # Color
        match = re.search(r'color:\s*#?([0-9a-fA-F]{6})', style)
        if match:
            self.buffer._get_or_create_tag(f"fg-{match.group(1)}", foreground=f"#{match.group(1)}")
            tags.append(f"fg-{match.group(1)}")
        
        # Background color
        match = re.search(r'background-color:\s*#?([0-9a-fA-F]{6})', style)
        if match:
            self.buffer._get_or_create_tag(f"bg-{match.group(1)}", background=f"#{match.group(1)}")
            tags.append(f"bg-{match.group(1)}")
        
        # Font size
        match = re.search(r'font-size:\s*(\d+)(?:pt|px)?', style)
        if match:
            size = int(match.group(1))
            self.buffer._get_or_create_tag(f"size-{size}", **{"size-points": float(size)})
            tags.append(f"size-{size}")
        
        # Font family
        match = re.search(r'font-family:\s*([^;]+)', style)
        if match:
            family = match.group(1).strip().strip('"\'')
            tag_name = f"font-{family.lower().replace(' ', '-')}"
            self.buffer._get_or_create_tag(tag_name, family=family)
            tags.append(tag_name)
        
        # Font weight
        if 'font-weight: bold' in style or 'font-weight:bold' in style:
            tags.append('bold')
        
        # Font style
        if 'font-style: italic' in style or 'font-style:italic' in style:
            tags.append('italic')
        
        return tags


def deserialize_html(buffer: RichTextBuffer, html_content: str):
    """Helper function to deserialize HTML into buffer."""
    parser = HTMLDeserializer(buffer)
    parser.deserialize(html_content)
