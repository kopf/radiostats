from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest

from scraper import scrapers
from scraper.management.commands import scrape
from scraper.models import Play, Station


@pytest.mark.django_db
def test_bytefm_runner_deduplicates_plays_and_skips_news(settings, monkeypatch):
    day = date(2020, 1, 15)
    settings.BYTEFM_DB = {}
    station = Station.objects.create(
        name="ByteFM",
        country="DE",
        timezone="Europe/Berlin",
        class_name="ByteFMScraper",
        start_date=day,
    )
    monkeypatch.setattr(scrape.GenericRunner, "date_range", [day])
    track = ("Artist", "Track", 11, 10, 5)
    with (
        patch.object(scrapers.psycopg2, "connect") as connect,
        patch.object(scrape, "logbook"),
    ):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            ("ByteFM", "Nachrichten", 11, 0, 0),
            track,
            track,
        ]
        scrape.GenericRunner(station).run()

    assert cursor.execute.call_args.args[1] == (2020, 1, 15)
    connect.return_value.close.assert_called_once_with()
    play = Play.objects.get(station=station)
    assert (play.song.artist, play.song.title) == ("Artist", "Track")
    assert play.time == datetime(2020, 1, 15, 10, 10, 5, tzinfo=UTC)
