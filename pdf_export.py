#!/usr/bin/env python3
"""
MintPad PDF Export
==================

Exports rich text documents to PDF using Cairo and Pango.
Supports text formatting, images, and tables.

Author: MintPad Project
License: MIT
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, Pango, PangoCairo, GdkPixbuf

import cairo
from typing import Optional, List, Tuple
from dataclasses import dataclass


# ============================================================================
# Page Constants (A4)
# ============================================================================

# A4 size in points (72 points = 1 inch)
A4_WIDTH = 595.0   # 210mm
A4_HEIGHT = 842.0  # 297mm

# Margins
MARGIN_LEFT = 50
MARGIN_RIGHT = 50
MARGIN_TOP = 50
MARGIN_BOTTOM = 50

# Content area
CONTENT_WIDTH = A4_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
CONTENT_HEIGHT = A4_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM


# ============================================================================
# PDF Exporter
# ============================================================================

class PDFExporter:
    """Exports RichTextBuffer content to PDF."""
    
    def __init__(self, buffer):
        """
        Initialize exporter.
        
        Args:
            buffer: RichTextBuffer to export
        """
        self.buffer = buffer
        self.surface = None
        self.context = None
        self.current_y = MARGIN_TOP
        self.page_num = 1
    
    def export(self, filename: str) -> bool:
        """
        Export buffer content to PDF file.
        
        Args:
            filename: Output PDF file path
        
        Returns:
            True on success, False on failure
        """
        try:
            # Create PDF surface
            self.surface = cairo.PDFSurface(filename, A4_WIDTH, A4_HEIGHT)
            self.context = cairo.Context(self.surface)
            
            # Reset state
            self.current_y = MARGIN_TOP
            self.page_num = 1
            
            # Process buffer content
            self._render_content()
            
            # Finish PDF
            self.surface.finish()
            
            return True
            
        except Exception as e:
            print(f"PDF export error: {e}")
            return False
    
    def _render_content(self):
        """Render buffer content to PDF."""
        start = self.buffer.get_start_iter()
        end = self.buffer.get_end_iter()
        
        # Split into paragraphs
        current = start.copy()
        para_start = start.copy()
        
        while current.compare(end) < 0:
            # Check for child anchor (image)
            anchor = current.get_child_anchor()
            if anchor:
                # Render any text before the anchor
                if para_start.compare(current) < 0:
                    self._render_paragraph(para_start, current)
                
                # Render image
                self._render_image_anchor(anchor)
                
                current.forward_char()
                para_start = current.copy()
                continue
            
            # Check for paragraph break
            char = current.get_char()
            if char == '\n':
                # Render paragraph
                if para_start.compare(current) < 0:
                    self._render_paragraph(para_start, current)
                
                current.forward_char()
                para_start = current.copy()
            else:
                current.forward_char()
        
        # Render remaining text
        if para_start.compare(end) < 0:
            self._render_paragraph(para_start, end)
    
    def _render_paragraph(self, start: Gtk.TextIter, end: Gtk.TextIter):
        """Render a paragraph of text."""
        text = self.buffer.get_text(start, end, True)
        
        if not text.strip():
            self.current_y += 12  # Empty line spacing
            return
        
        # Get formatting from tags
        tags = start.get_tags()
        
        # Create Pango layout
        layout = PangoCairo.create_layout(self.context)
        layout.set_width(int(CONTENT_WIDTH * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        
        # Build font description
        font_desc = Pango.FontDescription()
        font_size = 11  # Default size in points
        
        for tag in tags:
            name = tag.get_property("name")
            if not name:
                continue
            
            # Font weight
            if name == "bold" or (name and name.startswith("h")):
                font_desc.set_weight(Pango.Weight.BOLD)
            
            # Font style
            if name == "italic":
                font_desc.set_style(Pango.Style.ITALIC)
            
            # Heading sizes
            if name == "h1":
                font_size = 24
            elif name == "h2":
                font_size = 20
            elif name == "h3":
                font_size = 16
            elif name == "h4":
                font_size = 14
            elif name == "h5":
                font_size = 12
            elif name == "h6":
                font_size = 11
            
            # Custom size
            if name and name.startswith("size-"):
                try:
                    font_size = int(name[5:])
                except ValueError:
                    pass
            
            # Font family
            if name and name.startswith("font-"):
                family = name[5:].replace("-", " ").title()
                font_desc.set_family(family)
            
            # Alignment
            if name == "align-center":
                layout.set_alignment(Pango.Alignment.CENTER)
            elif name == "align-right":
                layout.set_alignment(Pango.Alignment.RIGHT)
            elif name == "align-justify":
                layout.set_justify(True)
        
        font_desc.set_size(font_size * Pango.SCALE)
        layout.set_font_description(font_desc)
        
        # Set text with markup for inline formatting
        layout.set_text(text, -1)
        
        # Apply inline formatting via Pango attributes
        attrs = self._get_pango_attributes(start, end, text)
        if attrs:
            layout.set_attributes(attrs)
        
        # Check if we need a new page
        layout_height = layout.get_pixel_size()[1]
        if self.current_y + layout_height > A4_HEIGHT - MARGIN_BOTTOM:
            self._new_page()
        
        # Render text
        self.context.move_to(MARGIN_LEFT, self.current_y)
        
        # Set text color (default black)
        self.context.set_source_rgb(0, 0, 0)
        
        # Check for color tag
        for tag in tags:
            name = tag.get_property("name")
            if name and name.startswith("fg-"):
                color = name[3:]
                r = int(color[0:2], 16) / 255.0
                g = int(color[2:4], 16) / 255.0
                b = int(color[4:6], 16) / 255.0
                self.context.set_source_rgb(r, g, b)
                break
        
        PangoCairo.show_layout(self.context, layout)
        
        self.current_y += layout_height + 4  # Line spacing
    
    def _get_pango_attributes(self, start: Gtk.TextIter, end: Gtk.TextIter, text: str) -> Optional[Pango.AttrList]:
        """Get Pango attributes for inline formatting."""
        attrs = Pango.AttrList()
        has_attrs = False
        
        current = start.copy()
        char_index = 0
        
        while current.compare(end) < 0:
            tags = current.get_tags()
            
            for tag in tags:
                name = tag.get_property("name")
                if not name:
                    continue
                
                # Find span end for this tag
                span_end = current.copy()
                while span_end.compare(end) < 0 and span_end.has_tag(tag):
                    span_end.forward_char()
                
                span_length = span_end.get_offset() - current.get_offset()
                
                if name == "bold":
                    attr = Pango.attr_weight_new(Pango.Weight.BOLD)
                    attr.start_index = char_index
                    attr.end_index = char_index + span_length
                    attrs.insert(attr)
                    has_attrs = True
                
                elif name == "italic":
                    attr = Pango.attr_style_new(Pango.Style.ITALIC)
                    attr.start_index = char_index
                    attr.end_index = char_index + span_length
                    attrs.insert(attr)
                    has_attrs = True
                
                elif name == "underline":
                    attr = Pango.attr_underline_new(Pango.Underline.SINGLE)
                    attr.start_index = char_index
                    attr.end_index = char_index + span_length
                    attrs.insert(attr)
                    has_attrs = True
                
                elif name == "strikethrough":
                    attr = Pango.attr_strikethrough_new(True)
                    attr.start_index = char_index
                    attr.end_index = char_index + span_length
                    attrs.insert(attr)
                    has_attrs = True
            
            current.forward_char()
            char_index += 1
        
        return attrs if has_attrs else None
    
    def _render_image_anchor(self, anchor):
        """Render an image from a text anchor."""
        # Find the image data
        for obj_id, obj_data in self.buffer._embedded_objects.items():
            if obj_data.get("anchor") == anchor and obj_data["type"] == "image":
                self._render_image(obj_data)
                break
    
    def _render_image(self, obj_data: dict):
        """Render an image to PDF."""
        pixbuf = obj_data.get("pixbuf")
        if not pixbuf:
            return
        
        width = obj_data.get("width", pixbuf.get_width())
        height = obj_data.get("height", pixbuf.get_height())
        
        # Scale image to fit content width if needed
        max_width = CONTENT_WIDTH
        max_height = 300  # Max image height
        
        scale = 1.0
        if width > max_width:
            scale = max_width / width
        if height * scale > max_height:
            scale = max_height / height
        
        render_width = width * scale
        render_height = height * scale
        
        # Check for new page
        if self.current_y + render_height > A4_HEIGHT - MARGIN_BOTTOM:
            self._new_page()
        
        # Convert pixbuf to Cairo surface
        surface = self._pixbuf_to_surface(pixbuf)
        
        if surface:
            self.context.save()
            
            # Position and scale
            self.context.translate(MARGIN_LEFT, self.current_y)
            self.context.scale(scale, scale)
            
            # Paint image
            self.context.set_source_surface(surface, 0, 0)
            self.context.paint()
            
            self.context.restore()
        
        self.current_y += render_height + 10
    
    def _pixbuf_to_surface(self, pixbuf) -> Optional[cairo.ImageSurface]:
        """Convert GdkPixbuf to Cairo surface."""
        try:
            width = pixbuf.get_width()
            height = pixbuf.get_height()
            
            # Create surface
            if pixbuf.get_has_alpha():
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            else:
                surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
            
            # Get pixel data using Gdk
            context = cairo.Context(surface)
            Gdk.cairo_set_source_pixbuf(context, pixbuf, 0, 0)
            context.paint()
            
            return surface
            
        except Exception as e:
            print(f"Error converting pixbuf: {e}")
            return None
    
    def _new_page(self):
        """Start a new page."""
        self.surface.show_page()
        self.page_num += 1
        self.current_y = MARGIN_TOP


# ============================================================================
# Convenience Function
# ============================================================================

def export_to_pdf(buffer, filename: str) -> bool:
    """
    Export a RichTextBuffer to PDF.
    
    Args:
        buffer: RichTextBuffer to export
        filename: Output PDF file path
    
    Returns:
        True on success, False on failure
    """
    exporter = PDFExporter(buffer)
    return exporter.export(filename)
