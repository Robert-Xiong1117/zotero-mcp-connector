"""CA certificates for HTTPS made with urllib (ngrok download and API, public-IP lookup, provider lists).

The packaged macOS app's Python does not read the macOS Keychain and its built-in default CA file does
not exist on the user's machine, so every HTTPS request failed with
"CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate". Point OpenSSL at the certifi bundle
shipped inside the app. Set as an environment variable, so the server child process inherits it too.
"""
import os
import ssl

from .paths import IS_WIN


def _system_cas_present() -> bool:
    paths = ssl.get_default_verify_paths()
    if paths.cafile and os.path.isfile(paths.cafile):
        return True
    return bool(paths.capath and os.path.isdir(paths.capath) and os.listdir(paths.capath))


def ensure_ca_bundle():
    """Use certifi's CA file when Python has none of its own. Returns the path set, or None if nothing changed."""
    if IS_WIN:                                    # urllib loads the Windows certificate store itself
        return None
    if os.environ.get("SSL_CERT_FILE"):           # the user (or a corporate setup) chose one: respect it
        return None
    if _system_cas_present():
        return None
    try:
        import certifi
    except ImportError:
        return None
    path = certifi.where()
    if not os.path.isfile(path):
        return None
    os.environ["SSL_CERT_FILE"] = path
    return path
