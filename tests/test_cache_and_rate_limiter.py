import time
from concurrent.futures import ThreadPoolExecutor

from unified_cache_manager import UnifiedCacheManager
from rate_limiter import UnifiedRateLimiter
from settings_manager import SettingsManager


def test_cache_fast_no_artificial_sleep(tmp_path):
    cache = UnifiedCacheManager(cache_dir=str(tmp_path))
    t0 = time.monotonic()
    cache.set_metadata("Drake", "God's Plan", {
        "artist": "Drake",
        "title": "God's Plan",
        "album": "Scorpion",
        "year": "2018",
        "genre": "Hip-Hop",
    })
    hit = cache.get_metadata("Drake", "God's Plan")
    elapsed = time.monotonic() - t0

    assert hit is not None
    assert hit["album"] == "Scorpion"
    # Previously had 2x time.sleep(1) = 2s+
    assert elapsed < 1.0


def test_cache_key_matches_symbol_leetspeak_artist(tmp_path):
    cache = UnifiedCacheManager(cache_dir=str(tmp_path))
    assert cache.generate_metadata_key("A$AP Rocky", "PLAYA") == cache.generate_metadata_key("ASAP Rocky", "PLAYA")


def test_cache_thread_safety(tmp_path):
    cache = UnifiedCacheManager(cache_dir=str(tmp_path))

    def worker(i: int):
        cache.set("metadata", f"artist{i}_song{i}", {"artist": f"Artist {i}", "title": f"Song {i}"})
        val = cache.get("metadata", f"artist{i}_song{i}", fuzzy_match=True)
        assert val is not None
        assert val["artist"] == f"Artist {i}"

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(30)))

    stats = cache.get_cache_stats()
    assert stats["metadata"]["total_entries"] == 30


def test_rate_limiter_idle_decay():
    limiter = UnifiedRateLimiter()
    limiter.reset_service("spotify")
    limiter.service_gaps["spotify"] = 0.0
    limiter.idle_reset_seconds = 0.05

    for _ in range(12):
        limiter.wait_if_needed("spotify")
    assert limiter.get_service_status("spotify")["consecutive_calls"] == 12

    time.sleep(0.08)
    limiter.wait_if_needed("spotify")
    assert limiter.get_service_status("spotify")["consecutive_calls"] == 1
    # Restore default
    limiter.service_gaps["spotify"] = 0.1
    limiter.idle_reset_seconds = 5.0
    limiter.reset_service("spotify")


def test_settings_manager_utf8_atomic(tmp_path):
    settings_file = tmp_path / "settings.json"
    mgr = SettingsManager(settings_file=settings_file)
    mgr.set_serato_library_path("/Música/Café/_Serato_")
    mgr.set_max_workers(6)

    reloaded = SettingsManager(settings_file=settings_file)
    assert reloaded.get_serato_library_path() == "/Música/Café/_Serato_"
    assert reloaded.get_max_workers() == 6
