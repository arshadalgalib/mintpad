#!/usr/bin/env python3
"""
MintPad Clipboard Handler
=========================

Handles clipboard paste operations with format detection and normalization.
Supports HTML, RTF, and plain text paste sources.

Author: MintPad Project
License: MIT
"""

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

import re
import html
from html.parser import HTMLParser
from typing import Optional, Dict, List, Tuple


# ============================================================================
# Clipboard Format Constants
# ============================================================================

ATOM_HTML = Gdk.Atom.intern("text/html", False)
ATOM_RTF = Gdk.Atom.intern("text/rtf", False)
ATOM_PLAIN = Gdk.Atom.intern("text/plain", False)
ATOM_UTF8 = Gdk.Atom.intern("UTF8_STRING", False)


# ============================================================================
# HTML Sanitizer
# ============================================================================

class HTMLSanitizer(HTMLParser):
    """
    Sanitizes HTML from clipboard, keeping only supported formatting.
    Strips scripts, styles, unsupported attributes, and normalizes content.
    """
    
    # Tags we support and preserve
    ALLOWED_TAGS = {
        'b', 'strong', 'i', 'em', 'u', 's', 'strike', 'del',
        'sup', 'sub', 'br', 'p', 'div', 'span',
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        'ul', 'ol', 'li',
        'a', 'img', 'hr',
        'blockquote', 'code', 'pre',
        'table', 'tr', 'td', 'th', 'thead', 'tbody',
    }
    
    # Attributes we keep
    ALLOWED_ATTRS = {
        'a': {'href'},
        'img': {'src', 'width', 'height', 'alt'},
        'span': {'style'},
        'p': {'style'},
        'div': {'style'},
        'td': {'colspan', 'rowspan'},
        'th': {'colspan', 'rowspan'},
    }
    
    # Style properties we preserve
    ALLOWED_STYLES = {
        'color', 'background-color', 'background',
        'font-weight', 'font-style', 'font-size', 'font-family',
        'text-decoration', 'text-align',
    }
    
    def __init__(self):
        super().__init__()
        self.result = []
        self.tag_stack = []
    
    def sanitize(self, html_content: str) -> str:
        """Clean HTML and return sanitized version."""
        self.result = []
        self.tag_stack = []
        
        # Pre-processing
        html_content = self._preprocess(html_content)
        
        try:
            self.feed(html_content)
        except Exception:
            # If parsing fails, return plain text
            return html.escape(self._strip_tags(html_content))
        
        return ''.join(self.result)
    
    def _preprocess(self, content: str) -> str:
        """Pre-process HTML before parsing."""
        # Remove script and style blocks
        content = re.sub(r'<script[^>]*>.*?</script>', '', content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r'<style[^>]*>.*?</style>', '', content, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove HTML comments
        content = re.sub(r'<!--.*?-->', '', content, flags=re.DOTALL)
        
        # Normalize line endings
        content = content.replace('\r\n', '\n').replace('\r', '\n')
        
        return content
    
    def _strip_tags(self, content: str) -> str:
        """Remove all HTML tags."""
        return re.sub(r'<[^>]+>', '', content)
    
    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str]]):
        """Handle opening tag."""
        tag = tag.lower()
        
        if tag not in self.ALLOWED_TAGS:
            return
        
        # Filter attributes
        attrs_dict = dict(attrs)
        allowed = self.ALLOWED_ATTRS.get(tag, set())
        
        filtered_attrs = {}
        for attr in allowed:
            if attr in attrs_dict:
                if attr == 'style':
                    # Filter style properties
                    filtered_attrs['style'] = self._filter_style(attrs_dict['style'])
                elif attr == 'src' and tag == 'img':
                    # Keep data URIs, remove external URLs
                    src = attrs_dict['src']
                    if src.startswith('data:image'):
                        filtered_attrs['src'] = src
                elif attr == 'href' and tag == 'a':
                    # Keep safe URLs
                    href = attrs_dict['href']
                    if self._is_safe_url(href):
                        filtered_attrs['href'] = href
                else:
                    filtered_attrs[attr] = attrs_dict[attr]
        
        # Build tag string
        if filtered_attrs:
            attr_str = ' '.join(f'{k}="{html.escape(str(v))}"' for k, v in filtered_attrs.items())
            self.result.append(f'<{tag} {attr_str}>')
        else:
            self.result.append(f'<{tag}>')
        
        if tag not in ('br', 'hr', 'img'):
            self.tag_stack.append(tag)
    
    def handle_endtag(self, tag: str):
        """Handle closing tag."""
        tag = tag.lower()
        
        if tag not in self.ALLOWED_TAGS:
            return
        
        if tag in ('br', 'hr', 'img'):
            return
        
        if self.tag_stack and self.tag_stack[-1] == tag:
            self.tag_stack.pop()
            self.result.append(f'</{tag}>')
    
    def handle_data(self, data: str):
        """Handle text content."""
        # Normalize whitespace (but preserve line breaks for <pre>)
        if 'pre' not in self.tag_stack and 'code' not in self.tag_stack:
            data = re.sub(r'[ \t]+', ' ', data)
        
        # Normalize smart quotes and special characters
        data = self._normalize_text(data)
        
        self.result.append(html.escape(data))
    
    def handle_entityref(self, name: str):
        """Handle named entities like &nbsp;"""
        entities = {
            'nbsp': ' ',
            'lt': '<',
            'gt': '>',
            'amp': '&',
            'quot': '"',
            'apos': "'",
            'ndash': '–',
            'mdash': '—',
            'lsquo': "'",
            'rsquo': "'",
            'ldquo': '"',
            'rdquo': '"',
        }
        char = entities.get(name, f'&{name};')
        self.result.append(html.escape(char))
    
    def handle_charref(self, name: str):
        """Handle numeric character references."""
        try:
            if name.startswith('x'):
                char = chr(int(name[1:], 16))
            else:
                char = chr(int(name))
            self.result.append(html.escape(char))
        except ValueError:
            pass
    
    def _filter_style(self, style: str) -> str:
        """Keep only allowed CSS properties."""
        result = []
        
        for prop in style.split(';'):
            prop = prop.strip()
            if ':' in prop:
                name, value = prop.split(':', 1)
                name = name.strip().lower()
                value = value.strip()
                
                if name in self.ALLOWED_STYLES:
                    # Sanitize value (no url(), no javascript)
                    if 'url(' not in value.lower() and 'javascript' not in value.lower():
                        result.append(f'{name}:{value}')
        
        return ';'.join(result)
    
    def _is_safe_url(self, url: str) -> bool:
        """Check if URL is safe to keep."""
        url_lower = url.lower().strip()
        
        # Block javascript and data (except images)
        if url_lower.startswith('javascript:'):
            return False
        if url_lower.startswith('data:') and not url_lower.startswith('data:image'):
            return False
        
        return True
    
    def _normalize_text(self, text: str) -> str:
        """Normalize special characters."""
        replacements = {
            '\u00a0': ' ',      # Non-breaking space
            '\u2018': "'",      # Left single quote
            '\u2019': "'",      # Right single quote
            '\u201c': '"',      # Left double quote
            '\u201d': '"',      # Right double quote
            '\u2013': '-',      # En dash
            '\u2014': '--',     # Em dash
            '\u2026': '...',    # Ellipsis
            '\u00ad': '',       # Soft hyphen
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        return text


# ============================================================================
# RTF Parser (Basic)
# ============================================================================

class RTFParser:
    """Basic RTF parser to extract text and simple formatting."""
    
    def parse(self, rtf_content: str) -> str:
        """Parse RTF and return HTML-ish content."""
        # Very basic RTF parsing - extract text content
        # Remove RTF header
        text = re.sub(r'^\{\\rtf[^}]*', '', rtf_content)
        
        # Replace common RTF commands
        replacements = [
            (r'\\par\s*', '\n'),
            (r'\\line\s*', '\n'),
            (r'\\tab\s*', '\t'),
            (r'\\b\s+', '<b>'),
            (r'\\b0\s*', '</b>'),
            (r'\\i\s+', '<i>'),
            (r'\\i0\s*', '</i>'),
            (r'\\ul\s+', '<u>'),
            (r'\\ulnone\s*', '</u>'),
            (r'\{[^}]*\}', ''),  # Remove groups
            (r'\\[a-z]+\d*\s*', ''),  # Remove other commands
            (r'\}', ''),
            (r'\{', ''),
        ]
        
        for pattern, replacement in replacements:
            text = re.sub(pattern, replacement, text)
        
        return text.strip()


# ============================================================================
# Markdown to HTML Converter (for AI text)
# ============================================================================

class MarkdownConverter:
    """
    Converts markdown-style text (common in AI outputs) to HTML.
    Handles bold, italic, headers, lists, code blocks, etc.
    """
    
    def convert(self, text: str) -> str:
        """Convert markdown text to HTML."""
        lines = text.split('\n')
        result = []
        in_code_block = False
        in_list = False
        list_type = None
        
        for line in lines:
            # Code blocks
            if line.strip().startswith('```'):
                if in_code_block:
                    result.append('</code></pre>')
                    in_code_block = False
                else:
                    result.append('<pre><code>')
                    in_code_block = True
                continue
            
            if in_code_block:
                result.append(html.escape(line))
                continue
            
            # Close list if we're out of list items
            if in_list and not self._is_list_item(line):
                if list_type == 'ul':
                    result.append('</ul>')
                else:
                    result.append('</ol>')
                in_list = False
                list_type = None
            
            # Headers (# text, ## text, or ## alone for section break)
            header_match = re.match(r'^(#{1,6})\s*(.*)$', line)
            if header_match:
                level = len(header_match.group(1))
                content = header_match.group(2).strip()
                if content:
                    content = self._convert_inline(content)
                    result.append(f'<h{level}>{content}</h{level}>')
                else:
                    # Empty header, just add a break
                    result.append('<br>')
                continue
            
            # Bullet lists (* item, - item, + item)
            bullet_match = re.match(r'^[\s]*([-*+])\s+(.*)$', line)
            if bullet_match:
                if not in_list or list_type != 'ul':
                    if in_list:
                        result.append('</ol>' if list_type == 'ol' else '</ul>')
                    result.append('<ul>')
                    in_list = True
                    list_type = 'ul'
                content = self._convert_inline(bullet_match.group(2))
                result.append(f'<li>{content}</li>')
                continue
            
            # Numbered lists (1. item, 1) item)
            num_match = re.match(r'^[\s]*(\d+)[.)]\s+(.*)$', line)
            if num_match:
                if not in_list or list_type != 'ol':
                    if in_list:
                        result.append('</ul>' if list_type == 'ul' else '</ol>')
                    result.append('<ol>')
                    in_list = True
                    list_type = 'ol'
                content = self._convert_inline(num_match.group(2))
                result.append(f'<li>{content}</li>')
                continue
            
            # Blockquotes
            if line.strip().startswith('>'):
                content = self._convert_inline(line.strip()[1:].strip())
                result.append(f'<blockquote>{content}</blockquote>')
                continue
            
            # Horizontal rule
            if re.match(r'^[-*_]{3,}\s*$', line.strip()):
                result.append('<hr>')
                continue
            
            # Regular paragraph
            if line.strip():
                content = self._convert_inline(line)
                result.append(f'<p>{content}</p>')
            else:
                result.append('<br>')
        
        # Close any open list
        if in_list:
            result.append('</ul>' if list_type == 'ul' else '</ol>')
        
        return '\n'.join(result)
    
    def _is_list_item(self, line: str) -> bool:
        """Check if line is a list item."""
        return bool(re.match(r'^[\s]*[-*+]\s+', line) or 
                    re.match(r'^[\s]*\d+[.)]\s+', line))
    
    def _convert_inline(self, text: str) -> str:
        """Convert inline markdown formatting."""
        # Escape HTML first
        text = html.escape(text)
        
        # Bold: **text** or __text__
        text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
        text = re.sub(r'__(.+?)__', r'<b>\1</b>', text)
        
        # Italic: *text* or _text_
        text = re.sub(r'\*(.+?)\*', r'<i>\1</i>', text)
        text = re.sub(r'(?<![_\w])_(.+?)_(?![_\w])', r'<i>\1</i>', text)
        
        # Strikethrough: ~~text~~
        text = re.sub(r'~~(.+?)~~', r'<s>\1</s>', text)
        
        # Inline code: `code`
        text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
        
        # Links: [text](url)
        text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)
        
        return text
    
    def is_markdown(self, text: str) -> bool:
        """Detect if text appears to be markdown formatted."""
        # Count indicators found
        indicator_count = 0
        
        indicators = [
            (r'\*\*.+?\*\*', 2),              # Bold (**text**) - strong indicator
            (r'(?<!\*)\*[^*\n]+\*(?!\*)', 1), # Italic (*text*) - weak indicator
            (r'^#{1,6}\s*\S', 2),             # Headers (# text or ##text)
            (r'^\s*[-*+]\s+\S', 2),           # Bullet lists (- item, * item)
            (r'^\s*\d+[.)]\s+\S', 2),         # Numbered lists (1. item)
            (r'^>\s*\S', 1),                  # Blockquotes (> text)
            (r'```', 2),                      # Code blocks
            (r'`[^`\n]+`', 1),                # Inline code
            (r'\[[^\]]+\]\([^)]+\)', 2),      # Links [text](url)
            (r'^\s*[-*_]{3,}\s*$', 1),        # Horizontal rules
        ]
        
        for pattern, weight in indicators:
            if re.search(pattern, text, re.MULTILINE):
                indicator_count += weight
                if indicator_count >= 2:  # Need at least 2 weighted indicators
                    return True
        
        return False


# ============================================================================
# Clipboard Handler
# ============================================================================

class ClipboardHandler:
    """
    Handles clipboard operations for rich text editor.
    Detects format, sanitizes content, and prepares for insertion.
    """
    
    def __init__(self):
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.sanitizer = HTMLSanitizer()
        self.rtf_parser = RTFParser()
        self.markdown_converter = MarkdownConverter()
    
    def get_paste_content(self, as_plain_text: bool = False) -> Tuple[str, str]:
        """
        Get clipboard content ready for pasting.
        
        Returns:
            Tuple of (content, format) where format is 'html', 'plain', or 'none'
        """
        if as_plain_text:
            text = self.clipboard.wait_for_text()
            if text:
                return self._normalize_plain_text(text), 'plain'
            return '', 'none'
        
        # Try HTML first
        html_content = self._get_html()
        if html_content:
            sanitized = self.sanitizer.sanitize(html_content)
            return sanitized, 'html'
        
        # Try RTF
        rtf_content = self._get_rtf()
        if rtf_content:
            parsed = self.rtf_parser.parse(rtf_content)
            return parsed, 'html'
        
        # Fall back to plain text - check for markdown (common in AI outputs)
        text = self.clipboard.wait_for_text()
        if text:
            # Check if it looks like markdown (from AI like ChatGPT, Claude, etc.)
            if self.markdown_converter.is_markdown(text):
                converted = self.markdown_converter.convert(text)
                return converted, 'html'
            
            return self._normalize_plain_text(text), 'plain'
        
        return '', 'none'
    
    def _get_html(self) -> Optional[str]:
        """Try to get HTML from clipboard."""
        selection = self.clipboard.wait_for_contents(ATOM_HTML)
        if selection:
            data = selection.get_data()
            if data:
                # Try different encodings
                for encoding in ['utf-8', 'utf-16', 'latin-1']:
                    try:
                        return data.decode(encoding)
                    except UnicodeDecodeError:
                        continue
        return None
    
    def _get_rtf(self) -> Optional[str]:
        """Try to get RTF from clipboard."""
        selection = self.clipboard.wait_for_contents(ATOM_RTF)
        if selection:
            data = selection.get_data()
            if data:
                try:
                    return data.decode('utf-8')
                except UnicodeDecodeError:
                    try:
                        return data.decode('latin-1')
                    except:
                        pass
        return None
    
    def _normalize_plain_text(self, text: str) -> str:
        """Normalize plain text content."""
        # Normalize line endings
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # Normalize whitespace
        text = re.sub(r'[ \t]+', ' ', text)
        
        # Normalize special characters
        replacements = {
            '\u00a0': ' ',
            '\u2018': "'",
            '\u2019': "'",
            '\u201c': '"',
            '\u201d': '"',
            '\u2013': '-',
            '\u2014': '--',
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        return text
    
    def copy_rich_text(self, html_content: str, plain_text: str):
        """Copy rich text to clipboard in multiple formats."""
        # This is complex with GTK - for now, just set plain text
        self.clipboard.set_text(plain_text, -1)
    
    def has_content(self) -> bool:
        """Check if clipboard has any pasteable content."""
        return (self.clipboard.wait_is_text_available() or 
                self.clipboard.wait_is_target_available(ATOM_HTML) or
                self.clipboard.wait_is_target_available(ATOM_RTF))


# ============================================================================
# Convenience Functions
# ============================================================================

def paste_from_clipboard(buffer, as_plain_text: bool = False) -> bool:
    """
    Paste clipboard content into a RichTextBuffer.
    
    Args:
        buffer: RichTextBuffer to paste into
        as_plain_text: If True, paste as plain text regardless of format
    
    Returns:
        True if content was pasted, False otherwise
    """
    handler = ClipboardHandler()
    content, fmt = handler.get_paste_content(as_plain_text)
    
    if not content:
        return False
    
    # Begin undo group
    buffer.begin_user_action()
    
    try:
        # Delete selection if any
        if buffer.get_has_selection():
            buffer.delete_selection(True, True)
        
        if fmt == 'html':
            # Import and use deserializer
            from rich_text import deserialize_html
            deserialize_html(buffer, content)
        else:
            # Plain text insert
            cursor = buffer.get_iter_at_mark(buffer.get_insert())
            buffer.insert(cursor, content)
        
        return True
        
    finally:
        buffer.end_user_action()


def copy_to_clipboard(buffer) -> bool:
    """
    Copy selection from RichTextBuffer to clipboard.
    
    Args:
        buffer: RichTextBuffer to copy from
    
    Returns:
        True if content was copied, False otherwise
    """
    if not buffer.get_has_selection():
        return False
    
    start, end = buffer.get_selection_bounds()
    
    # Get plain text
    plain_text = buffer.get_text(start, end, True)
    
    # Get HTML (simplified - just the selection)
    # For full HTML, we'd need to serialize the selection with tags
    
    handler = ClipboardHandler()
    handler.copy_rich_text("", plain_text)
    
    return True
