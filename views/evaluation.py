"""evaluation page. Shows an honest status notice until its phase is built."""

from ui.components import page_header, phase_notice
from ui.pages_registry import get_page

page = get_page("views/evaluation.py")
page_header(page)
phase_notice(page)
