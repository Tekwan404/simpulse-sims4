# -*- coding: utf-8 -*-
import ctypes
import os


def get_ts4_docs_dir():
    """Returns the exact Windows MyDocuments\\Electronic Arts\\The Sims 4 path on any PC/locale/OneDrive."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5 (My Documents, automatically resolves OneDrive redirection)
        if ctypes.windll.shell32.SHGetFolderPathW(0, 5, 0, 0, buf) == 0 and buf.value:
            cand = os.path.join(buf.value, "Electronic Arts", "The Sims 4")
            if os.path.isdir(cand):
                return cand
    except Exception:
        pass
    for p in [
        os.path.join(os.path.expanduser("~"), "OneDrive", "Документы", "Electronic Arts", "The Sims 4"),
        os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Electronic Arts", "The Sims 4"),
        os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4"),
    ]:
        if os.path.isdir(p):
            return p
    return os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4")
