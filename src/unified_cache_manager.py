import logging

logger = logging.getLogger(__name__)

import os
import json
import time
import re
import sys
import tempfile
import threading
from datetime import datetime
import shutil
from typing import Any, Dict, Optional, Tuple
from rapidfuzz import fuzz


def _normalize_key_part(s: str) -> str:
    """Normalize artist/title tokens (remove punctuation/spaces for robust matching)."""
    if not s:
        return ''
    return re.sub(r'[^a-z0-9]', '', s.lower())


def _normalize_artist_for_featuring(s: str) -> str:
    """Normalize artist string while preserving word boundaries for featuring check."""
    normalized = re.sub(r'[^a-z0-9\s]', '', s.lower())
    normalized = re.sub(r'\b(ft|feat|featuring|f\.?)\b', 'feat', normalized)
    return re.sub(r'\s+', ' ', normalized).strip()

class UnifiedCacheManager:
    """Centralized cache manager for the metadata updater application."""
    
    CACHE_TYPES = {
        'spotify': 'spotify_cache.json',
        'musicbrainz': 'musicbrainz_cache.json',
        'metadata': 'metadata_cache.json',
        'genre': 'genre_cache.json',
        'artist_genre': 'artist_genre_cache.json'
    }

    def __init__(self, cache_dir: Optional[str] = None):
        # Get cache directory from argument, environment, or default
        self.cache_dir = cache_dir or os.environ.get('CACHE_DIR', os.path.expanduser('~/Library/Application Support/Metadata Updater'))
        
        # Create cache directory if it doesn't exist
        os.makedirs(self.cache_dir, exist_ok=True)
        
        self._lock = threading.RLock()
        self.caches: Dict[str, Dict] = {}
        self.last_backup = time.time()
        self.backup_frequency = 12 * 60 * 60  # 12 hours
        self.max_cache_age = 24 * 60 * 60  # 24 hours (for metadata/API caches)
        self.max_artist_genre_age = 365 * 24 * 60 * 60  # 1 year for artist genres
        self.max_cache_size = 10000  # entries per cache type
        
        # Load all caches
        for cache_type in self.CACHE_TYPES:
            self.caches[cache_type] = self._load_cache(cache_type)
    
    def _get_cache_path(self, cache_type: str) -> str:
        """Get the full path for a specific cache file."""
        if cache_type not in self.CACHE_TYPES:
            raise ValueError(f"Invalid cache type: {cache_type}")
        return os.path.join(self.cache_dir, self.CACHE_TYPES[cache_type])

    def _load_cache(self, cache_type: str) -> Dict:
        """Load a specific cache from disk."""
        try:
            cache_path = self._get_cache_path(cache_type)
            if os.path.exists(cache_path):
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    
                # Clean expired entries
                current_time = time.time()
                cache_age_limit = self.max_artist_genre_age if cache_type == 'artist_genre' else self.max_cache_age
                
                cache_data = {
                    k: v for k, v in cache_data.items()
                    if v.get('timestamp', 0) + cache_age_limit > current_time
                }
                
                # Limit cache size
                if len(cache_data) > self.max_cache_size:
                    sorted_items = sorted(
                        cache_data.items(),
                        key=lambda x: x[1].get('timestamp', 0),
                        reverse=True
                    )
                    cache_data = dict(sorted_items[:self.max_cache_size])
                
                return cache_data
        except Exception as e:
            logger.error(f"Error loading {cache_type} cache: {e}")
        return {}

    def _save_cache(self, cache_type: str) -> None:
        """Save a specific cache to disk atomically (caller should hold self._lock)."""
        tmp_path = None
        try:
            cache_path = self._get_cache_path(cache_type)
            with self._lock:
                snapshot = dict(self.caches[cache_type])
            fd, tmp_path = tempfile.mkstemp(dir=self.cache_dir, prefix=f".{cache_type}_", suffix=".tmp")
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(snapshot, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, cache_path)
                tmp_path = None
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

            # Create backup if needed
            current_time = time.time()
            if current_time - self.last_backup >= self.backup_frequency:
                self._create_backup(cache_type)
                self.last_backup = current_time
        except Exception as e:
            logger.error(f"Error saving {cache_type} cache: {e}")

    def _create_backup(self, cache_type: str) -> None:
        """Create a backup of a specific cache file."""
        try:
            source_path = self._get_cache_path(cache_type)
            if os.path.exists(source_path):
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_path = f"{source_path}.{timestamp}.bak"
                shutil.copy2(source_path, backup_path)
                
                # Clean old backups (keep last 5)
                backup_files = [
                    f for f in os.listdir(self.cache_dir)
                    if f.startswith(os.path.basename(source_path)) and f.endswith('.bak')
                ]
                if len(backup_files) > 5:
                    backup_files.sort()
                    for old_backup in backup_files[:-5]:
                        try:
                            os.remove(os.path.join(self.cache_dir, old_backup))
                        except Exception:
                            pass
        except Exception as e:
            logger.error(f"Error creating backup for {cache_type}: {e}")

    # Metadata-specific methods
    def generate_metadata_key(self, artist_name: str, title: str) -> str:
        """Generate cache key using primary artist (first artist only) and cleaned title.

        This is much simpler and more reliable:
        - "Artist1, Artist2, Artist3" → "artist1"
        - "YAYA (SheMix) (Clean)" → "yaya"
        - Result: "artist1_yaya"
        """
        logger.info(f"\nGenerating cache key:")
        logger.info(f"Input artist: {artist_name}")
        logger.info(f"Input title: {title}")

        # Extract PRIMARY ARTIST ONLY (first artist before any separator)
        # Handles: "Artist1, Artist2", "Artist1 & Artist2", "Artist1 feat Artist2", etc.
        # Convert symbol leetspeak ($ → s, @ → a) before stripping punctuation so "A$AP Rocky" → "asap rocky"
        from title_normalizer import TitleNormalizer
        primary_artist = re.sub(r'[A-Za-z0-9$@!]+', TitleNormalizer._deleet_token, artist_name).lower()

        # Split by common separators and take the first part
        for separator in [',', '&', '|', '/']:
            if separator in primary_artist:
                primary_artist = primary_artist.split(separator)[0].strip()
                break

        # Remove featuring/feat keywords and everything after
        primary_artist = re.sub(r'\s+(feat|ft|featuring|f\.?)\s+.*$', '', primary_artist)

        # Clean special characters
        primary_artist = re.sub(r"[^a-z0-9\s\-']", '', primary_artist)
        primary_artist = re.sub(r'\s+', ' ', primary_artist).strip()

        logger.info(f"Primary artist: {primary_artist}")

        # CLEAN TITLE: Remove all version indicators and extra info
        base_title = title.lower()

        # Remove ALL version indicators and extra info (comprehensive pattern)
        # Handles: (Clean), (Dirty), (Intro Clean), (Intro Dirty), (Radio Edit), (Album Version), (SheMix), etc.
        version_keywords = r'(intro|clean|dirty|explicit|radio\s+edit|album\s+version|mix|remix|version|edit|audio|video|hd|4k|remaster)'
        base_title = re.sub(rf'\s*[\(\[].*?{version_keywords}.*?[\)\]]', '', base_title, flags=re.IGNORECASE)

        # Also remove standalone version indicators that might not be in parentheses
        base_title = re.sub(r'\s*-\s*(clean|dirty|explicit|remix|remaster|version|mix|edit).*$', '', base_title, flags=re.IGNORECASE)

        # Clean special characters from title
        normalized_title = re.sub(r'[^\w\s\-]', '', base_title)
        normalized_title = re.sub(r'\s+', ' ', normalized_title).strip()

        # Create simple title key (just use the cleaned title as-is)
        title_key = normalized_title if normalized_title else 'unknown'

        logger.info(f"Cleaned title: {base_title}")
        logger.info(f"Title key: {title_key}")

        # Combine for final key: "artist_title"
        key = f"{primary_artist}_{title_key}"
        logger.info(f"Generated cache key: {key}")
        return key

    def get_metadata(self, artist_name: str, title: str) -> Optional[Dict]:
        """Get metadata for artist/title pair with enhanced validation and flexible matching."""
        key = self.generate_metadata_key(artist_name, title)
        data = self.get('metadata', key, fuzzy_match=True)
        
        # If we got data from cache, validate it
        if data:
            logger.info("\n=== Cache Metadata Validation ===")
            # Must be a dictionary
            if not isinstance(data, dict):
                logger.warning(f"Invalid data type: {type(data)}")
                return None
                
            # Check required fields (relaxed requirements)
            required_fields = ['artist', 'album', 'year', 'genre']
            missing = [field for field in required_fields if field not in data or not data[field]]
            
            if missing:
                logger.warning(f"Missing required fields: {missing}")
                # Only return None if critical fields are missing
                critical_fields = ['artist', 'title']
                critical_missing = [field for field in critical_fields if field in missing]
                if critical_missing:
                    logger.warning(f"Critical fields missing: {critical_missing}")
                    return None
                # For non-critical fields, we'll add defaults
                
            # Ensure all required metadata fields are present
            validated_data = data.copy()

            # Add missing optional fields with defaults
            if 'comments' not in validated_data:
                validated_data['comments'] = ''
            if 'rating' not in validated_data:
                validated_data['rating'] = ''
            if 'title' not in validated_data:
                validated_data['title'] = title  # Use the requested title
            if 'original_title' not in validated_data:
                validated_data['original_title'] = validated_data.get('title', title)

            # Fill in any missing required fields with sensible defaults
            if 'album' not in validated_data or not validated_data['album']:
                validated_data['album'] = 'Unknown Album'
            if 'year' not in validated_data or not validated_data['year']:
                validated_data['year'] = ''
            if 'genre' not in validated_data or not validated_data['genre']:
                validated_data['genre'] = 'No Genre'

            logger.debug("Cache metadata validated and enhanced successfully")
            return validated_data
        
        return None
    
    def set_metadata(self, artist_name: str, title: str, metadata: Dict) -> None:
        """Set metadata using improved cache key with enhanced validation."""
        logger.info(f"\nAttempting to set metadata in cache for: {artist_name} - {title}")
        if not isinstance(metadata, dict):
            logger.warning(f"Warning: Expected dict for metadata, got {type(metadata)}")
            return

        # Enhanced metadata validation - allow partial metadata
        validated_metadata = metadata.copy()
        
        # Ensure essential fields exist (but allow empty values for some)
        if 'artist' not in validated_metadata:
            validated_metadata['artist'] = artist_name
        if 'title' not in validated_metadata:
            validated_metadata['title'] = title
            
        # Fill in missing fields with defaults if needed
        if 'album' not in validated_metadata:
            validated_metadata['album'] = ''
        if 'year' not in validated_metadata:
            validated_metadata['year'] = ''
        if 'genre' not in validated_metadata:
            validated_metadata['genre'] = 'No Genre'
        if 'comments' not in validated_metadata:
            validated_metadata['comments'] = ''

        logger.info(f"Validated metadata keys: {list(validated_metadata.keys())}")
        # Use the artist from the metadata dict for cache key generation to ensure consistency
        # This is especially important when the metadata contains a full artist name (e.g., "Cardi B feat. Tyla")
        # but we're searching with a normalized name (e.g., "cardi b")
        cache_artist = validated_metadata.get('artist', artist_name)
        key = self.generate_metadata_key(cache_artist, title)
        self.set('metadata', key, validated_metadata, preserve_existing=True)

    # General cache methods
    def get(self, cache_type: str, key: str, fuzzy_match: bool = False) -> Optional[Dict]:
        """Get a value from a specific cache (thread-safe)."""
        start_time = time.time()
        logger.debug(f"Cache GET: type={cache_type}, key={key}, fuzzy={fuzzy_match}")
        
        try:
            with self._lock:
                if cache_type not in self.caches:
                    logger.warning(f"Cache type '{cache_type}' not found in available caches: {list(self.caches.keys())}")
                    return None
                
                cache = self.caches[cache_type]
                cache_age_limit = self.max_artist_genre_age if cache_type == 'artist_genre' else self.max_cache_age
                current_time = time.time()

                # Try exact match first
                if key in cache:
                    data = cache[key]
                    cache_age = current_time - data.get('timestamp', 0)
                    if cache_age <= cache_age_limit:
                        return data.get('value')
                    else:
                        logger.debug(f"Cache entry expired for key: {key}")

                if not fuzzy_match:
                    return None

                # Snapshot items under lock so iteration is thread-safe
                items_snapshot = list(cache.items())

            # Perform fuzzy matching outside the lock on the snapshot
            best_match = None
            best_score = 0
            if '_' in key:
                target_artist, target_title = key.split('_', 1)
            else:
                target_artist, target_title = key, ''

            normalized_target = _normalize_artist_for_featuring(target_artist)
            target_words = set(normalized_target.split())
            norm_target_artist_part = _normalize_key_part(target_artist)
            norm_target_title_part = _normalize_key_part(target_title)
            key_lower = key.lower()

            for cached_key, data in items_snapshot:
                if data.get('timestamp', 0) + cache_age_limit <= current_time:
                    continue

                if '_' in cached_key:
                    cached_artist, cached_title = cached_key.split('_', 1)
                else:
                    cached_artist, cached_title = cached_key, ''

                cached_value = data.get('value') if isinstance(data, dict) else None
                cached_artist_field = cached_value.get('artist', '') if isinstance(cached_value, dict) else ''
                artist_to_compare = cached_artist_field if cached_artist_field else cached_artist

                normalized_cached = _normalize_artist_for_featuring(artist_to_compare)
                cached_words = set(normalized_cached.split())

                if target_words and target_words.issubset(cached_words) and target_words != {'feat'}:
                    artist_score = 90
                else:
                    artist_score = fuzz.token_set_ratio(norm_target_artist_part, _normalize_key_part(artist_to_compare))

                if artist_score < 75:
                    continue

                title_score = fuzz.token_set_ratio(norm_target_title_part, _normalize_key_part(cached_title))
                cached_key_lower = cached_key.lower()
                score = fuzz.ratio(key_lower, cached_key_lower)
                partial_score = fuzz.partial_ratio(key_lower, cached_key_lower)
                token_score = fuzz.token_set_ratio(key_lower, cached_key_lower)
                max_score = max(score, partial_score, token_score)

                is_good_match = False
                if max_score >= 80 and artist_score >= 75:
                    is_good_match = True
                elif partial_score >= 75 and (len(key) < len(cached_key) or len(cached_key) < len(key)) and artist_score >= 78:
                    is_good_match = True
                    max_score = partial_score
                elif token_score >= 85 and artist_score >= 72:
                    is_good_match = True
                    max_score = token_score
                elif artist_score >= 85 and title_score >= 65:
                    is_good_match = True
                    max_score = (artist_score + title_score) // 2

                if is_good_match and max_score > best_score:
                    best_score = max_score
                    best_match = data.get('value')

            if best_match is not None:
                logger.debug(f"Returning best fuzzy match (score: {best_score})")
                return best_match
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving from {cache_type} cache: {e}")
            return None
            
        finally:
            elapsed_time = time.time() - start_time
            logger.debug(f"Cache GET operation completed in {elapsed_time:.3f} seconds")

    def set(self, cache_type: str, key: str, value: Any, preserve_existing: bool = True) -> None:
        """Set a value in a specific cache (thread-safe)."""
        start_time = time.time()
        try:
            with self._lock:
                if cache_type not in self.caches:
                    logger.warning(f"Invalid cache type '{cache_type}'. Available types: {list(self.caches.keys())}")
                    return

                if preserve_existing and key in self.caches[cache_type]:
                    existing_data = self.caches[cache_type][key].get('value', {})
                    if isinstance(existing_data, dict) and isinstance(value, dict):
                        merged_value = existing_data.copy()
                        merged_value.update(value)
                        value = merged_value

                current_time = time.time()
                self.caches[cache_type][key] = {
                    'value': value,
                    'timestamp': current_time,
                    'last_accessed': current_time
                }

                # Enforce max cache size
                if len(self.caches[cache_type]) > self.max_cache_size:
                    sorted_items = sorted(
                        self.caches[cache_type].items(),
                        key=lambda x: x[1].get('timestamp', 0),
                        reverse=True
                    )
                    self.caches[cache_type] = dict(sorted_items[:self.max_cache_size])

                self._save_cache(cache_type)
        except Exception as e:
            logger.error(f"Error setting {cache_type} cache: {e}")
        finally:
            elapsed_time = time.time() - start_time
            logger.debug(f"Cache SET operation completed in {elapsed_time:.3f} seconds")


    def get_cache_stats(self) -> Dict[str, Dict]:
        """Get statistics about cache usage and performance."""
        stats = {}
        with self._lock:
            for cache_type, cache in self.caches.items():
                values = list(cache.values())
                stats[cache_type] = {
                    'total_entries': len(values),
                    'size_bytes': sum(len(str(v).encode('utf-8')) for v in values),
                    'oldest_entry': min((v.get('timestamp', 0) for v in values), default=0),
                    'newest_entry': max((v.get('timestamp', 0) for v in values), default=0),
                }

                current_time = time.time()
                ages = [(current_time - v.get('timestamp', 0)) / 3600 for v in values]
                if ages:
                    stats[cache_type]['avg_age_hours'] = sum(ages) / len(ages)
                    stats[cache_type]['expired_entries'] = sum(1 for age in ages if age * 3600 > self.max_cache_age)

        return stats

    def clear(self, cache_type: Optional[str] = None) -> None:
        """Clear specific or all caches."""
        try:
            with self._lock:
                if cache_type:
                    if cache_type in self.caches:
                        self.caches[cache_type] = {}
                        cache_path = self._get_cache_path(cache_type)
                        if os.path.exists(cache_path):
                            os.remove(cache_path)
                else:
                    for ct in self.CACHE_TYPES:
                        self.caches[ct] = {}
                        cache_path = self._get_cache_path(ct)
                        if os.path.exists(cache_path):
                            os.remove(cache_path)

            logger.info(f"Cleared {'all caches' if cache_type is None else f'{cache_type} cache'}")

        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
