"""
Settings manager for Metadata Updater
Handles persistence of user settings like Serato library path
"""
import logging

logger = logging.getLogger(__name__)


import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Dict, Any, Optional


class SettingsManager:
    """Manages persistent application settings"""
    
    def __init__(self, settings_file: Optional[Path] = None):
        """Initialize settings manager"""
        self._lock = threading.RLock()
        self._home_dir = Path.home()
        self._settings_file = Path(settings_file) if settings_file else (self._home_dir / '.metadata_updater_settings')
        self._settings: Dict[str, Any] = {}
        self.load_settings()
    
    def load_settings(self) -> None:
        """Load settings from file"""
        with self._lock:
            try:
                if self._settings_file.exists():
                    with open(self._settings_file, 'r', encoding='utf-8') as f:
                        self._settings = json.load(f)
                    logger.info(f"✓ Settings loaded from {self._settings_file}")
                else:
                    self._settings = {}
                    logger.info("No existing settings file found, starting with defaults")
            except Exception as e:
                logger.error(f"Error loading settings: {e}")
                self._settings = {}
    
    def save_settings(self) -> None:
        """Save settings to file atomically"""
        with self._lock:
            tmp_path = None
            try:
                parent_dir = self._settings_file.parent
                parent_dir.mkdir(parents=True, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(dir=str(parent_dir), prefix='.settings_', suffix='.tmp')
                try:
                    with os.fdopen(fd, 'w', encoding='utf-8') as f:
                        json.dump(self._settings, f, indent=2)
                    os.replace(tmp_path, self._settings_file)
                    tmp_path = None
                finally:
                    if tmp_path and os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
                logger.info(f"✓ Settings saved to {self._settings_file}")
            except Exception as e:
                logger.error(f"Error saving settings: {e}")
                raise
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a setting value"""
        return self._settings.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Set a setting value and save to disk"""
        self._settings[key] = value
        self.save_settings()
    
    def get_serato_library_path(self) -> Optional[str]:
        """Get the cached Serato library path (primary/first library)"""
        library_paths = self.get_serato_library_paths()
        return library_paths[0] if library_paths else None

    def get_serato_library_paths(self) -> list:
        """Get all cached Serato library paths"""
        return self.get('serato_library_paths', [])

    def set_serato_library_path(self, path: Optional[str]) -> None:
        """Set and cache the Serato library path (maintains backward compatibility)"""
        if path:
            # If setting a single path, store it as the first in the list
            self.set('serato_library_paths', [path])
        else:
            # Clear the settings if None or empty string
            if 'serato_library_paths' in self._settings:
                del self._settings['serato_library_paths']
            if 'serato_library_path' in self._settings:
                del self._settings['serato_library_path']
            self.save_settings()

    def set_serato_library_paths(self, paths: list) -> None:
        """Set and cache multiple Serato library paths"""
        if paths:
            self.set('serato_library_paths', paths)
        else:
            if 'serato_library_paths' in self._settings:
                del self._settings['serato_library_paths']
            self.save_settings()
    
    def get_max_workers(self) -> int:
        """Get the maximum number of worker threads for parallel processing"""
        return self.get('max_workers', 4)

    def set_max_workers(self, count: int) -> None:
        """Set the maximum number of worker threads (1-8)"""
        count = max(1, min(8, count))
        self.set('max_workers', count)
    
    def get_all_settings(self) -> Dict[str, Any]:
        """Get all settings as a dictionary"""
        return self._settings.copy()
