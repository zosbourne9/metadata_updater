"""
Integration helper to swap out the old complex system with the simplified one.

This provides a drop-in replacement that maintains the same interface
but uses the new simplified backend.
"""
import logging

logger = logging.getLogger(__name__)


from simplified_metadata_searcher import SimplifiedMetadataSearcher

class SimplifiedMetadataIntegration:
    """
    Drop-in replacement for the old MusicBrainzIntegration and SpotifyIntegration classes.
    Maintains compatibility with existing code while using the new simplified backend.
    """
    
    def __init__(self, parent=None, status_update_callback=None, cache_manager=None, **kwargs):
        """Initialize with the same interface as the old classes."""
        self.parent = parent
        self.cache_manager = cache_manager
        
        # Create the simplified searcher
        self.searcher = SimplifiedMetadataSearcher(
            parent=parent,
            status_update_callback=status_update_callback,
            cache_manager=cache_manager
        )

        # Expose artist_normalizer for compatibility
        self.artist_normalizer = self.searcher.artist_normalizer

        logger.info("✅ Simplified metadata integration loaded")

    def search_metadata(self, artist_name, track_title, riddim_mode=None):
        """Main search method - same interface as old system.

        Args:
            artist_name: Name of the artist
            track_title: Title of the track
            riddim_mode: Dict with riddim mode flags (isDancehall, isReggae)
        """
        return self.searcher.search_metadata(artist_name, track_title, riddim_mode=riddim_mode)
    
    def get_artist_genres_from_mb(self, artist_name):
        """Get artist genres - same interface as old MusicBrainz integration."""
        return self.searcher.musicbrainz.get_artist_genres_from_mb(artist_name)
    
    def clear_cache(self):
        """Clear cache - same interface as old system."""
        self.searcher.clear_all_caches()
    
    def test_connection(self):
        """Test connections - same interface as old system.""" 
        results = self.searcher.test_connections()
        return results.get('musicbrainz', False) or results.get('spotify', False)

    # Legacy method names for compatibility
    def search_track_metadata(self, artist_name, track_title, riddim_mode=None):
        """Legacy method name support."""
        return self.search_metadata(artist_name, track_title, riddim_mode=riddim_mode)
    
    def get_metadata(self, artist_name, track_title):
        """Legacy method name support."""
        return self.search_metadata(artist_name, track_title)
    
    def extract_metadata_from_spotify(self, artist_name, track_title, *args, **kwargs):
        """Legacy method for Spotify extraction - now uses unified search."""
        return self.search_metadata(artist_name, track_title)
