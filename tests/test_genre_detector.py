from unittest.mock import patch

from enhanced_genre_detector import EnhancedGenreDetector


class TestEnhancedGenreDetector:
    def setup_method(self):
        self.detector = EnhancedGenreDetector(api_key=None)

    def test_no_false_positive_from_kes_mas_dub_rap_substrings(self):
        # Previously "kes" matched "Makes", "mas" matched "Christmas", "dub" matched "Dubstep"
        genre, score = self.detector.detect_genre("John Doe", "Makes Christmas Wishes")
        assert score == 0.0

        genre_dubstep, _ = self.detector.detect_genre("Skrillex", "Dubstep Anthem")
        assert genre_dubstep == "electronic"

    def test_ghanaian_matches_afrobeats(self):
        genre, score = self.detector.detect_genre("Ghanaian Artist", "Lagos Nights")
        assert genre == "afrobeats"
        assert score >= 0.4

    def test_ai_soul_jazz_blues_are_not_discarded(self):
        self.detector.ai_client = object()  # non-None sentinel
        for expected in ("soul", "jazz", "blues"):
            with patch.object(self.detector, "_analyze_with_ai", return_value=(expected, 0.9)):
                genre, score = self.detector.detect_genre(f"Artist {expected}", f"Track {expected}")
                assert genre == expected
                assert score >= 0.9

    def test_cache_key_distinguishes_album_name(self):
        g1, _ = self.detector.detect_genre("Unknown Artist", "Party Track", album_name="Get Soca 2024")
        g2, _ = self.detector.detect_genre("Unknown Artist", "Party Track", album_name="Electronic Hits")
        assert g1 == "soca"
        assert g2 == "electronic"
