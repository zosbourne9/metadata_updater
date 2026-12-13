import logging

logger = logging.getLogger(__name__)

import os
import re
import time
import threading
from typing import Dict, Optional, Tuple
from constants import MAX_FILENAME_LENGTH

_WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})


def _decode_mp4_value(val) -> str:
    """Decode MP4 atom value (str, bytes, or MP4FreeForm) to str."""
    if isinstance(val, (bytes, bytearray)):
        return val.decode("utf-8", errors="replace")
    return str(val) if val is not None else ""


class AudioUtilities:
    """Lightweight audio file utilities for MP3/M4A metadata handling."""
    
    def __init__(self, status_update_callback=None):
        self.status_update_callback = status_update_callback
        self._rename_lock = threading.Lock()
    
    def emit_status(self, message):
        """Emit status update through callback."""
        if self.status_update_callback:
            self.status_update_callback(message)
        else:
            logger.info(message)
    
    def load_audio_file(self, file_path, retries=3, delay=1):
        """Load MP3 or M4A audio file."""
        from mutagen.mp3 import MP3
        from mutagen.mp4 import MP4
        from mutagen.id3 import ID3
        
        for attempt in range(retries):
            try:
                if not file_path or not isinstance(file_path, str):
                    self.emit_status(f"Invalid file path: {file_path}")
                    return None
                
                if not os.path.exists(file_path):
                    self.emit_status(f"File does not exist: {file_path}")
                    return None
                    
                if not os.access(file_path, os.R_OK):
                    self.emit_status(f"File is not readable: {file_path}")
                    return None
                
                file_extension = os.path.splitext(file_path)[1].lower()
                
                if file_extension == ".mp3":
                    audio = MP3(file_path, ID3=ID3)
                    return audio
                elif file_extension == ".m4a":
                    audio = MP4(file_path)
                    return audio
                else:
                    self.emit_status(f"Unsupported file format: {file_extension}")
                    return None
                    
            except Exception as e:
                error_msg = f"Error loading file (attempt {attempt + 1}/{retries}): {str(e)}"
                logger.info(error_msg)
                
                if attempt < retries - 1:
                    logger.info(f"Retrying in {delay} seconds...")
                    time.sleep(delay)
                    continue
                else:
                    self.emit_status(error_msg)
                    return None
                    
        return None
    
    def get_metadata(self, audio) -> Dict:
        """Extract metadata from audio file."""
        from mutagen.mp3 import MP3
        from mutagen.mp4 import MP4

        metadata = {}
        try:
            if isinstance(audio, MP3):
                if "TIT2" in audio and audio["TIT2"].text:
                    metadata["title"] = str(audio["TIT2"].text[0])
                if "TPE1" in audio and audio["TPE1"].text:
                    metadata["artist"] = str(audio["TPE1"].text[0])
                if "TALB" in audio and audio["TALB"].text:
                    metadata["album"] = str(audio["TALB"].text[0])
                if "TCON" in audio and audio["TCON"].text:
                    metadata["genre"] = str(audio["TCON"].text[0])
                if "TDRC" in audio and audio["TDRC"].text:
                    metadata["year"] = str(audio["TDRC"].text[0])
                if "TCOM" in audio and getattr(audio["TCOM"], "text", None):
                    metadata["composer"] = str(audio["TCOM"].text[0])
                # Look for COMM frames - prefer empty description (standard) over others
                comm_frame = None
                for key in audio.keys():
                    if key.startswith("COMM"):
                        frame = audio[key]
                        # Prefer COMM frame with empty description for Serato compatibility
                        if frame.desc == "":
                            comm_frame = frame
                            break
                        elif comm_frame is None:
                            # Fallback to any COMM frame if no standard one found
                            comm_frame = frame
                if comm_frame and getattr(comm_frame, "text", None):
                    metadata["comments"] = str(comm_frame.text[0])

                # Read rating from POPM frame (Serato DJ Pro 4.0 uses this for ratings)
                metadata["rating"] = self._read_popm_rating(audio)

            elif isinstance(audio, MP4):
                subgenres_atom = audio.get("----:com.apple.iTunes:subgenres")
                comments_val = (
                    _decode_mp4_value(subgenres_atom[0])
                    if subgenres_atom
                    else _decode_mp4_value(audio.get("©cmt", [""])[0])
                )
                rating_atom = audio.get("----:com.apple.iTunes:RATING")
                rating_val = _decode_mp4_value(rating_atom[0]) if rating_atom else ""

                metadata = {
                    "title": _decode_mp4_value(audio.get("©nam", [""])[0]),
                    "artist": _decode_mp4_value(audio.get("©ART", [""])[0]),
                    "album": _decode_mp4_value(audio.get("©alb", [""])[0]),
                    "genre": _decode_mp4_value(audio.get("©gen", [""])[0]),
                    "year": _decode_mp4_value(audio.get("©day", [""])[0]) if "©day" in audio else "",
                    "composer": _decode_mp4_value(audio.get("©wrt", [""])[0]),
                    "comments": comments_val,
                    "rating": rating_val,
                }
                for field in ["title", "artist", "album", "genre", "year", "composer", "comments", "rating"]:
                    if field not in metadata:
                        metadata[field] = ""
            return metadata

        except Exception as e:
            error_message = f"Error getting metadata: {e}"
            logger.info(error_message)
            self.emit_status(error_message)
            return {}
    
    def set_metadata(self, audio, metadata: Dict, file_path=None) -> bool:
        """Set metadata on audio file."""
        from mutagen.mp3 import MP3
        from mutagen.mp4 import MP4
        from mutagen.id3 import TPE1, TCON, COMM, TALB, TYER, TDRC, TCOM

        try:
            logger.info(f"set_metadata called with metadata keys: {list(metadata.keys())}")
            logger.info(f"Full metadata: {metadata}")
            logger.info(f"File path: {file_path}")
            if 'rating' in metadata:
                logger.info(f"!!! RATING FOUND IN METADATA: {metadata['rating']} !!!")

            if isinstance(audio, MP3):
                if audio.tags is None or hasattr(audio.tags, "__class__") and "ID3NoHeaderError" in str(type(audio.tags)):
                    logger.info("Adding ID3 tags to MP3 file")
                    audio.add_tags()
                for key, value in metadata.items():
                    # Skip empty values, but allow '0' for ratings and numeric strings
                    if value == '' or value is None:
                        continue

                    try:
                        if key == "composer":
                            try:
                                audio.tags.delall("TCOM")
                            except Exception:
                                pass
                            audio.tags.add(TCOM(encoding=3, text=value))
                        elif key == "artist":
                            audio["TPE1"] = TPE1(encoding=3, text=value)
                        elif key == "album":
                            audio["TALB"] = TALB(encoding=3, text=value)
                        elif key == "genre":
                            # Clean up old genre tags and write fresh one for Serato DJ compatibility
                            try:
                                audio.tags.delall("TCON")
                            except Exception:
                                pass
                            audio["TCON"] = TCON(encoding=3, text=value)
                        elif key == "year":
                            # Clean up old year tags first
                            try:
                                audio.tags.delall("TYER")
                                audio.tags.delall("TDRC")
                            except Exception:
                                pass
                            # Write both TYER (for backward compatibility) and TDRC (ID3v2.4 standard)
                            year_str = str(value).strip()
                            audio["TYER"] = TYER(encoding=3, text=year_str)
                            # TDRC can be full date or just year, use year format for Serato DJ v4.0
                            audio["TDRC"] = TDRC(encoding=3, text=year_str)
                        elif key == "comments":
                            # Clean up all existing COMM frames
                            try:
                                audio.tags.delall("COMM")
                            except Exception:
                                pass
                            # Add new COMM frame using tags.add() for proper handling
                            # Use empty description for better Serato DJ v4.0 compatibility
                            audio.tags.add(COMM(encoding=3, lang="eng", desc="", text=value))
                        elif key == "rating":
                            # Write POPM rating for Serato DJ Pro 4.0 compatibility
                            logger.info(f"Writing MP3 rating: {value}")
                            self._write_popm_rating(audio, value)
                    except Exception as field_error:
                        logger.error(f"Warning: Error setting MP3 field {key}: {field_error}")
                        continue

            elif isinstance(audio, MP4):
                for key, value in metadata.items():
                    # Skip empty values, but allow '0' for ratings and numeric strings
                    if value == '' or value is None:
                        continue

                    try:
                        if key == "composer":
                            audio["©wrt"] = [value]
                        elif key == "title":
                            audio["©nam"] = [value]
                        elif key == "artist":
                            audio["©ART"] = [value]
                        elif key == "album":
                            audio["©alb"] = [value]
                        elif key == "genre":
                            # Clean up old genre atoms for Serato DJ compatibility
                            if "©gen" in audio:
                                del audio["©gen"]
                            audio["©gen"] = [value]
                        elif key == "year":
                            # Clean up old year atoms
                            if "©day" in audio:
                                del audio["©day"]
                            audio["©day"] = [str(value)]
                        elif key == "comments":
                            # Clean up old comment atoms
                            if "©cmt" in audio:
                                del audio["©cmt"]
                            audio["©cmt"] = [value]
                        elif key == "rating":
                            # Write rating to M4A iTunes freeform atom as MP4FreeForm (bytes)
                            from mutagen.mp4 import MP4FreeForm
                            logger.info(f"Writing M4A rating: {value}")
                            if "----:com.apple.iTunes:RATING" in audio:
                                del audio["----:com.apple.iTunes:RATING"]
                            audio["----:com.apple.iTunes:RATING"] = [
                                MP4FreeForm(str(value).encode("utf-8"))
                            ]
                    except Exception as field_error:
                        logger.error(f"Warning: Error setting MP4 field {key}: {field_error}")
                        continue

            if file_path:
                audio.save(file_path)
                # Touch the file to update modification time
                # This helps Serato DJ recognize the file has been modified
                self._touch_file(file_path)
            else:
                audio.save()
            return True

        except Exception as e:
            error_message = f"Error setting metadata: {e}"
            logger.info(error_message)
            self.emit_status(error_message)
            return False
    
    def get_artist_and_title(self, audio, filename) -> Tuple[str, str]:
        """Get artist and title from audio metadata or filename."""
        try:
            metadata = self.get_metadata(audio)
            artist_name = metadata.get("artist", "").strip()
            title = metadata.get("title", "").strip()

            # Parse filename if missing metadata
            if not artist_name or not title:
                logger.warning("Missing metadata, attempting to parse from filename...")
                parsed_artist, parsed_title = self._parse_filename(filename)
                artist_name = artist_name or parsed_artist
                title = title or parsed_title

            # Set defaults if still missing
            if not artist_name:
                artist_name = "Unknown Artist"
            if not title:
                title = "Unknown Title"

            return artist_name, title

        except Exception as e:
            error_message = f"Error getting artist and title: {e}"
            logger.info(error_message)
            return "Unknown Artist", "Unknown Title"
    
    def _parse_filename(self, filename: str) -> Tuple[str, str]:
        """Parse filename to extract artist and title."""
        try:
            base = os.path.basename(filename)
            name_without_extension = os.path.splitext(base)[0]
            
            # Try common patterns: "Artist - Title"
            if " - " in name_without_extension:
                parts = name_without_extension.split(" - ", 1)
                artist = parts[0].strip()
                title = parts[1].strip()
                return artist, title
            
            # Try underscore separator
            if "_" in name_without_extension:
                parts = name_without_extension.split("_", 1)
                artist = parts[0].strip()
                title = parts[1].strip()
                return artist, title
            
            # Default: use filename as title
            return "", name_without_extension
            
        except Exception as e:
            logger.error(f"Error parsing filename: {e}")
            return "", ""
    
    def sanitize_filename(self, name: str) -> str:
        """Sanitize filename for safety."""
        import string
        valid_chars = f"-_.() {string.ascii_letters}{string.digits}"
        sanitized_name = "".join(c for c in name if c in valid_chars)
        return sanitized_name.strip()
    
    def extract_version_marker(self, original_filename: str) -> str:
        """Extract a version marker like (Clean), (Dirty), (Remix) from the original filename.

        Returns the marker wrapped in parentheses (e.g. "(Radio Edit)") or "" if none found.
        """
        import re
        try:
            base = os.path.splitext(os.path.basename(original_filename))[0]
            version_keywords = (
                r'clean|dirty|explicit|radio\s*edit|radio|edit|extended|intro|outro|'
                r'acapella|instrumental|dub|bonus|remaster(?:ed)?|live|version|remix|'
                r'vip|bootleg|flip|refix|blend|transition|quick(?:ie)?|short|snippet|'
                r'club\s*mix|club|original|album\s*version'
            )
            matches = re.findall(
                r'[\(\[]([^\(\)\[\]]*(?:' + version_keywords + r')[^\(\)\[\]]*)[\)\]]',
                base,
                flags=re.IGNORECASE,
            )
            if matches:
                return f"({matches[-1].strip()})"
            return ""
        except Exception as e:
            logger.error(f"Error extracting version marker: {e}")
            return ""

    def _sanitize_for_rename(self, name: str, max_length: int = MAX_FILENAME_LENGTH - 10) -> str:
        """Remove filesystem-illegal characters, control chars, and Windows reserved names."""
        invalid = '<>:"/\\|?*'
        cleaned = "".join(
            "" if (c in invalid or ord(c) < 32) else c
            for c in name
        )
        # Collapse whitespace and strip trailing dots/spaces (illegal on Windows)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip().strip('.')
        if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
            cleaned = f"_{cleaned}"
        if max_length and len(cleaned) > max_length:
            cleaned = cleaned[:max_length].rstrip(' .')
        return cleaned

    def rename_file(self, file_path: str, artist: str, title: str) -> Optional[str]:
        """Rename a file to 'Main Artist - Title (Version).ext'.

        Uses only the primary artist. Preserves a version marker (e.g. "(Clean)")
        from the original filename if the title doesn't already contain it.
        Returns the new path on success, the unchanged path if no rename was needed,
        or None on failure.
        """
        try:
            if not artist or not title:
                return None

            directory = os.path.dirname(file_path)
            ext = os.path.splitext(file_path)[1]
            original_name = os.path.basename(file_path)

            # Primary artist only: drop "feat" markers, then take first of comma/&-separated list
            primary = re.sub(
                r'\s*(?:ft\.?|feat\.?|featuring)\s+.+$',
                '',
                artist,
                flags=re.IGNORECASE,
            ).strip()
            main_artist = re.split(r'[,&]', primary)[0].strip()

            clean_title = title.strip()

            # Preserve version marker from the original filename if not already in the title
            version = self.extract_version_marker(original_name)
            if version and version.lower() not in clean_title.lower():
                new_base = f"{main_artist} - {clean_title} {version}"
            else:
                new_base = f"{main_artist} - {clean_title}"

            max_base_len = max(1, MAX_FILENAME_LENGTH - len(ext) - 10)
            new_base = self._sanitize_for_rename(new_base, max_length=max_base_len)
            if not new_base:
                return None

            new_path = os.path.join(directory, new_base + ext)

            # Nothing to do if the name is already exact
            if os.path.normpath(new_path) == os.path.normpath(file_path):
                return file_path

            with self._rename_lock:
                # Handle case-only rename on case-insensitive filesystems (Windows/macOS)
                is_case_only_rename = (
                    os.path.normcase(os.path.normpath(new_path))
                    == os.path.normcase(os.path.normpath(file_path))
                )
                if is_case_only_rename:
                    tmp_path = os.path.join(directory, f".__tmp_rename_{os.getpid()}_{threading.get_ident()}{ext}")
                    os.rename(file_path, tmp_path)
                    os.rename(tmp_path, new_path)
                else:
                    # Avoid clobbering a different existing file
                    candidate = new_path
                    counter = 1
                    while os.path.exists(candidate):
                        candidate = os.path.join(directory, f"{new_base} ({counter}){ext}")
                        counter += 1
                    new_path = candidate
                    os.rename(file_path, new_path)

            self.emit_status(f"Renamed to: {os.path.basename(new_path)}")
            return new_path

        except Exception as e:
            self.emit_status(f"Error renaming file: {e}")
            return None

    def format_genre(self, genre: str) -> str:
        """Format genre with proper capitalization."""
        if not genre:
            return ""

        special_cases = {
            "r&b": "R&B",
            "rnb": "R&B",
            "rap": "Hip-Hop",
            "hip hop": "Hip-Hop",
            "hip-hop": "Hip-Hop"
        }

        genre_lower = genre.lower().strip()
        if genre_lower in special_cases:
            return special_cases[genre_lower]

        return " ".join(word.capitalize() for word in genre_lower.split())

    def _read_popm_rating(self, audio) -> str:
        """Read POPM (Popularimeter) rating from MP3 ID3 tags.

        Returns rating as string (0-255 scale for Serato DJ Pro 4.0).
        Serato uses POPM frame with email='Serato' for ratings.
        """
        try:
            for key in audio.keys():
                if key.startswith("POPM"):
                    frame = audio[key]
                    # Check if this is Serato's POPM frame
                    if hasattr(frame, 'email') and frame.email == 'Serato':
                        # Rating is 0-255, convert to string
                        return str(frame.rating)
            # If no Serato POPM found, try generic POPM
            if "POPM:Serato" in audio:
                frame = audio["POPM:Serato"]
                return str(frame.rating)
            return ""
        except Exception as e:
            logger.error(f"Error reading POPM rating: {e}")
            return ""

    def _write_popm_rating(self, audio, rating_value) -> bool:
        """Write POPM (Popularimeter) rating to MP3 ID3 tags.

        Args:
            audio: MP3 audio object
            rating_value: Rating as string or int (0-255 for Serato DJ Pro 4.0)

        Returns:
            True if successful, False otherwise
        """
        try:
            from mutagen.id3 import POPM

            # Convert rating to int if it's a string
            try:
                rating = int(rating_value) if isinstance(rating_value, str) else int(float(rating_value))
                # Clamp to valid range (0-255)
                rating = max(0, min(255, rating))
                logger.info(f"POPM: Converting rating value {rating_value} to {rating}")
            except (ValueError, TypeError):
                logger.warning(f"Invalid rating value: {rating_value}, skipping")
                return False

            # Remove any existing POPM frames with Serato email
            frames_to_remove = []
            for key in list(audio.tags.keys()):
                if key.startswith("POPM"):
                    frame = audio.tags[key]
                    if hasattr(frame, 'email') and frame.email == 'Serato':
                        frames_to_remove.append(key)
                        logger.info(f"Removing existing POPM frame: {key}")

            for key in frames_to_remove:
                del audio.tags[key]

            # Create new POPM frame with Serato email identifier
            # POPM frame format: email, rating (0-255), count (play counter)
            popm_frame = POPM(email='Serato', rating=rating, count=0)
            logger.info(f"Created POPM frame: email='{popm_frame.email}', rating={popm_frame.rating}, count={popm_frame.count}")

            # Add using the proper key format for Serato
            audio.tags.add(popm_frame)
            logger.info(f"Added POPM frame to audio.tags")

            # Verify it was added
            found = False
            for key in audio.tags.keys():
                if key.startswith("POPM"):
                    frame = audio.tags[key]
                    if hasattr(frame, 'email') and frame.email == 'Serato':
                        logger.info(f"Verified POPM frame added: {key} with rating {frame.rating}")
                        found = True
                        break

            if not found:
                logger.error("WARNING: POPM frame was added but cannot be verified!")

            return True

        except Exception as e:
            logger.error(f"Error writing POPM rating: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _touch_file(self, file_path: str) -> None:
        """Update file's modification time to current time.

        This helps DJ software like Serato recognize that the file has been modified
        and needs to re-read metadata from the tags.

        Args:
            file_path: Path to the audio file
        """
        try:
            import os
            import time
            # Update file modification time to now
            os.utime(file_path, None)
            logger.info(f"Updated file mtime: {file_path}")
        except Exception as e:
            logger.error(f"Warning: Could not update file modification time: {e}")
