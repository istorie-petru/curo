"""The GTK apps. Their words are English, so their dates are too: under a Romanian LC_TIME the day and month names came out
Romanian beside English labels ("Tasks due today ... vineri"). Set before GTK reads the locale; LC_ALL, when set, still wins."""

import os

if not os.environ.get("LC_ALL"):
    os.environ["LC_TIME"] = "C.UTF-8"
