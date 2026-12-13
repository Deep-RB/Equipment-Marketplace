"""Static files in production: hashed names and compressed copies (WhiteNoise)."""
import logging

from whitenoise.storage import CompressedManifestStaticFilesStorage

log = logging.getLogger("makron.static")


class StaticStorage(CompressedManifestStaticFilesStorage):
    """Some static paths come from the database (stock machine photos, page banners). If one names
    a file that is not there, link the plain name (a missing image) and log it, rather than fail the
    whole page. collectstatic still stops on a broken reference inside a stylesheet."""

    manifest_strict = False

    def stored_name(self, name):
        try:
            return super().stored_name(name)
        except ValueError:
            log.warning("Static file not found: %s (run collectstatic?)", name)
            return name
