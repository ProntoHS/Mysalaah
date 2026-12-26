"""Mosques near you. See BRIEF-local-mosques.md.
    page = LocalMosques(Places('assets/content/local/places.json')); page.set_place(lat, lon); panel = Panel(page)"""
from .places import Places, Place
from .page import LocalMosques
from .panel import Panel
