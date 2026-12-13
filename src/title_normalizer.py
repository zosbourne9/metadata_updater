"""
Title normalization for handling special characters and leetspeak in song titles.

Examples:
  "$ave Dat Money" → "Save Dat Money"
  "Bi@ & Bop" → "Bia & Bop"
  "Café" → "Cafe"
  "N@T!0N" → "NATION"
"""

import re
import unicodedata
import logging

logger = logging.getLogger(__name__)


class TitleNormalizer:
    """Normalizes song titles by handling leetspeak and special characters."""

    # Symbol leetspeak mappings (safe whenever inside a word containing letters)
    SYMBOL_LEET_MAP = {
        '$': 'S',    # $ → S (e.g., "$ave" → "Save")
        '@': 'A',    # @ → A (e.g., "B@d" → "Bad")
    }

    # Digit/exclamation leetspeak mappings (only applied inside alphabetic words)
    EMBEDDED_LEET_MAP = {
        '!': 'I',    # ! → I (e.g., "N@T!0N" → "NATION")
        '3': 'E',    # 3 → E (e.g., "H3llo" → "Hello")
        '4': 'A',    # 4 → A (e.g., "M4d" → "Mad")
        '5': 'S',    # 5 → S (e.g., "L1st3n" → "Listen")
        '7': 'T',    # 7 → T (e.g., "L1st3n" → "Listen")
        '0': 'O',    # 0 → O (e.g., "H0use" → "House")
        '1': 'I',    # 1 → I (e.g., "L1st" → "List")
        '8': 'B',    # 8 → B (e.g., "Gr8" → "GrB" avoided; only when >=2 letters)
        '9': 'G',    # 9 → G (e.g., "L09" → "LOG")
    }

    # Backward-compatible combined map
    LEETSPEAK_MAP = {**SYMBOL_LEET_MAP, **EMBEDDED_LEET_MAP}

    _ORDINAL_OR_UNIT_RE = re.compile(r'^(?:\d+(?:st|nd|rd|th|k|pm|am)|mp3|m4a|4k|8d|3d|2d)$', re.IGNORECASE)

    def __init__(self):
        """Initialize the title normalizer."""
        self.logger = logging.getLogger(__name__)

    @classmethod
    def _deleet_token(cls, match: re.Match) -> str:
        """Convert leetspeak inside a single word token without mangling real numbers."""
        token = match.group(0)

        # Separate trailing '!' punctuation (e.g. "Yeah!" stays "Yeah!")
        trailing_bangs = ''
        while token.endswith('!'):
            trailing_bangs += '!'
            token = token[:-1]

        if not token:
            return trailing_bangs

        # Never touch pure numbers, ordinals (1st/2nd/3rd), or media tokens (mp3/4k)
        letter_count = sum(1 for c in token if c.isalpha())
        if letter_count == 0 or cls._ORDINAL_OR_UNIT_RE.match(token):
            return token + trailing_bangs

        # Apply symbol replacements ($ → S, @ → A) in words that contain letters
        result = token
        for sym, rep in cls.SYMBOL_LEET_MAP.items():
            if sym in result:
                # Preserve lowercase if surrounding letters are lowercase
                is_lower = any(c.islower() for c in result) and not result.isupper()
                result = result.replace(sym, rep.lower() if is_lower and not result.startswith(sym) else rep)

        # Recompute letter count after symbol replacement (e.g., "N@T!0N" → "NAT!0N")
        letter_count = sum(1 for c in result if c.isalpha())

        # Apply digit / internal '!' replacements only when embedded in a word with >= 2 letters
        # (protects "50 Cent", "21 Savage", "Maroon 5", "Blink-182", "7 Rings", "1999", "Yeah!")
        if letter_count >= 2:
            is_lower = any(c.islower() for c in result) and not result.isupper()
            chars = list(result)
            for idx, ch in enumerate(chars):
                if ch in cls.EMBEDDED_LEET_MAP:
                    prev_is_alpha = idx > 0 and chars[idx - 1].isalpha()
                    next_is_alpha = idx + 1 < len(chars) and chars[idx + 1].isalpha()
                    if prev_is_alpha or next_is_alpha:
                        rep = cls.EMBEDDED_LEET_MAP[ch]
                        chars[idx] = rep.lower() if is_lower else rep
            result = ''.join(chars)

        return result + trailing_bangs

    def normalize_title(self, title: str) -> str:
        """
        Normalize a song title by handling special characters and leetspeak.

        Applies transformations in order:
        1. Replace leetspeak characters inside alphabetic words ($ → S, @ → A, etc.)
           while preserving real numbers ("50 Cent", "7 Rings", "1999") and trailing "!".
        2. Remove or normalize accented characters (é → e, ñ → n, etc.)
        3. Clean up extra whitespace
        4. Preserve case for readability
        """
        if not title:
            return title

        # Step 1: Word-aware leetspeak normalization
        normalized = re.sub(r'[A-Za-z0-9$@!]+', self._deleet_token, title)

        # Step 2: Remove accents and normalize unicode characters
        normalized = self._remove_accents(normalized)

        # Step 3: Clean up extra whitespace
        normalized = ' '.join(normalized.split())

        # Only log if something changed
        if normalized != title:
            self.logger.debug(f"Title normalized: '{title}' → '{normalized}'")

        return normalized

    @staticmethod
    def _remove_accents(text: str) -> str:
        """
        Remove accents from unicode characters while preserving the base character.

        Examples:
            "Café" → "Cafe"
            "Señorita" → "Senirita"
            "Naïve" → "Naive"

        Args:
            text: Text with potential accented characters

        Returns:
            Text with accents removed
        """
        # Decompose unicode characters into base + accent
        nfd_form = unicodedata.normalize('NFD', text)
        # Filter out combining characters (accents)
        return ''.join(char for char in nfd_form if unicodedata.category(char) != 'Mn')

    def normalize_for_comparison(self, title: str) -> str:
        """
        Normalize title for fuzzy matching (more aggressive).

        Also converts to lowercase and removes special punctuation
        for better comparison.

        Args:
            title: Original song title

        Returns:
            Normalized lowercase title for comparison
        """
        normalized = self.normalize_title(title)
        # Convert to lowercase
        normalized = normalized.lower()
        # Remove punctuation but keep spaces and basic characters
        normalized = re.sub(r'[^\w\s]', '', normalized)
        # Clean up whitespace
        normalized = ' '.join(normalized.split())
        return normalized

    def remove_version_qualifiers(self, title: str) -> str:
        """
        Remove version qualifiers from song titles for better matching.

        Removes version markers like (Clean), (Dirty), (Explicit), (Radio Edit),
        (Album Version), (Intro Clean), etc. that indicate the VERSION of the song.

        KEEPS remix versions like (SheMix), (Remix), (Artist Remix) because these
        represent substantively different recordings with potentially different
        featured artists.

        Args:
            title: Original song title with potential version qualifiers

        Returns:
            Title with version qualifiers removed, but remixes preserved

        Examples:
            "YAYA (SheMix) (Dirty)" → "YAYA (SheMix)"
            "Song (Clean)" → "Song"
            "Track [Radio Edit]" → "Track"
            "Song (Artist Remix)" → "Song (Artist Remix)"
        """
        if not title:
            return title

        # Only remove version markers, NOT remix designations
        # Version markers we remove: Clean, Dirty, Explicit, Radio Edit, Album Version, etc.
        version_markers = [
            r'\s*\(\s*clean\s*\)',
            r'\s*\(\s*dirty\s*\)',
            r'\s*\(\s*explicit\s*\)',
            r'\s*\(\s*radio\s+edit\s*\)',
            r'\s*\(\s*album\s+version\s*\)',
            r'\s*\(\s*extended\s+mix\s*\)',
            r'\s*\(\s*intro\s+clean\s*\)',
            r'\s*\(\s*intro\s+dirty\s*\)',
            r'\s*\(\s*version\s*\)',
            r'\s*\[\s*clean\s*\]',
            r'\s*\[\s*dirty\s*\]',
            r'\s*\[\s*explicit\s*\]',
            r'\s*\[\s*radio\s+edit\s*\]',
            r'\s*\[\s*album\s+version\s*\]',
        ]

        normalized = title
        for pattern in version_markers:
            normalized = re.sub(pattern, '', normalized, flags=re.IGNORECASE)

        # Clean up extra whitespace
        normalized = ' '.join(normalized.split())

        return normalized.strip()


# Singleton instance
_normalizer = None


def get_title_normalizer() -> TitleNormalizer:
    """Get or create the singleton TitleNormalizer instance."""
    global _normalizer
    if _normalizer is None:
        _normalizer = TitleNormalizer()
    return _normalizer
