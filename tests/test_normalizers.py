import pytest

from title_normalizer import TitleNormalizer
from artist_normalizer import ArtistNormalizer
from simplified_mb_integration import escape_lucene_query


class TestTitleNormalizer:
    def setup_method(self):
        self.normalizer = TitleNormalizer()

    def test_preserves_real_numbers_and_punctuation(self):
        assert self.normalizer.normalize_title("7 Rings") == "7 Rings"
        assert self.normalizer.normalize_title("1999") == "1999"
        assert self.normalizer.normalize_title("Yeah!") == "Yeah!"
        assert self.normalizer.normalize_title("Part 2") == "Part 2"
        assert self.normalizer.normalize_title("3rd Eye") == "3rd Eye"

    def test_normalizes_leetspeak_and_accents(self):
        assert self.normalizer.normalize_title("$ave Dat Money") == "Save Dat Money"
        assert self.normalizer.normalize_title("Bi@ & Bop") == "Bia & Bop"
        assert self.normalizer.normalize_title("N@T!0N") == "NATION"
        assert self.normalizer.normalize_title("H3llo") == "Hello"
        assert self.normalizer.normalize_title("Café") == "Cafe"

    def test_remove_version_qualifiers_keeps_remixes(self):
        assert self.normalizer.remove_version_qualifiers("YAYA (SheMix) (Dirty)") == "YAYA (SheMix)"
        assert self.normalizer.remove_version_qualifiers("Song (Clean)") == "Song"
        assert self.normalizer.remove_version_qualifiers("Track [Radio Edit]") == "Track"
        assert self.normalizer.remove_version_qualifiers("Song (Artist Remix)") == "Song (Artist Remix)"


class TestArtistNormalizer:
    def setup_method(self):
        self.normalizer = ArtistNormalizer()

    def test_preserves_numeric_artist_names(self):
        assert self.normalizer.clean_artist_name("50 Cent") == "50 cent"
        assert self.normalizer.clean_artist_name("21 Savage") == "21 savage"
        assert self.normalizer.clean_artist_name("Maroon 5") == "maroon 5"
        assert self.normalizer.clean_artist_name("Blink-182") == "blink-182"

    def test_removes_featured_artists_and_normalizes_symbols(self):
        assert self.normalizer.clean_artist_name("A$AP Rocky feat. Drake") == "asap rocky"
        assert self.normalizer.clean_artist_name("Beyoncé ft. Jay-Z") == "beyonce"


def test_escape_lucene_query():
    assert escape_lucene_query('AC/DC: (Live) "Test"!') == r'AC\/DC\: \(Live\) \"Test\"\!'
    assert escape_lucene_query("") == ""
