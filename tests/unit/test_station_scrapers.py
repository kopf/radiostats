from datetime import UTC, date, datetime, time
from unittest.mock import Mock, patch

import pytest

from scraper import scrapers

DAY = date(2020, 1, 15)


@pytest.mark.parametrize(
    ("station", "location"),
    [
        (scrapers.FluxFMBerlinScraper, "berlin"),
        (scrapers.FluxFMBremenScraper, "bremen"),
        (scrapers.FluxFMWorldwideScraper, "world"),
    ],
)
def test_fluxfm_selects_region_and_skips_incomplete_rows(station, location):
    page = """
    <table id="songs">
      <tr><td>Header</td></tr>
      <tr><td class="time"><div>08:05</div></td>
          <td><span class="artist">A &amp; B</span>
              <span class="song"> - Track </span></td></tr>
    </table>
    """
    scraper = station(DAY)
    with patch.object(scrapers, "http_get", return_value=Mock(text=page)) as get:
        scraper.scrape()
    get.assert_called_once_with(
        "http://www.fluxfm.de/fluxfm-playlist/?date=2020-01-15",
        cookies={"mfmloc": location},
    )
    assert scraper.tracks == [("A & B", "Track", datetime.combine(DAY, time(8, 5)))]


@pytest.mark.parametrize(
    ("station", "method"),
    [(scrapers.SWR1Scraper, "http_get"), (scrapers.SWR3Scraper, "http_post")],
)
def test_swr_hourly_playlists(station, method):
    def playlist(hour):
        return Mock(
            text=f"""
            <div class="list-playlist-item">
              <time datetime="2020-01-15T{hour:02d}:15"></time>
              <dl><dd class="playlist-item-song">Track</dd>
                  <dd class="playlist-item-artist">Artist</dd></dl>
            </div>
        """
        )

    scraper = station(DAY)
    with patch.object(
        scrapers, method, side_effect=map(playlist, range(24))
    ) as request:
        scraper.scrape()
    assert request.call_count == 24
    if method == "http_get":
        assert request.call_args.args[0].endswith(
            "swx_time=23%3A00&swx_date=2020-01-15"
        )
    else:
        assert request.call_args.kwargs["data"] == {
            "time": "23:00",
            "date": "2020-01-15",
        }
    assert scraper.tracks == [
        ("Artist", "Track", datetime.combine(DAY, time(hour, 15))) for hour in range(24)
    ]


def test_kexp_ignores_non_music_and_missing_metadata():
    when = datetime(2020, 1, 15, 10, 30, tzinfo=UTC)
    play = {
        "playtype": {"name": "Media play"},
        "artist": {"name": "Artist"},
        "track": {"name": "Title"},
        "epoch_airdate": int(when.timestamp()) * 1000,
    }
    scraper = scrapers.KEXPScraper(DAY)
    with patch.object(scrapers.requests, "get") as get:
        get.return_value.json.return_value = {
            "results": [{"playtype": {"name": "Break"}}, {**play, "track": None}, play]
        }
        scraper.scrape()
    assert scraper.tracks == [
        ("Artist", "Title", when.astimezone().replace(tzinfo=None))
    ]


def test_antenne1_reads_escaped_hourly_html():
    page = (
        r"<div class=\"track\"><p class=\"playtime\">23:47 Uhr<\/p>"
        r"<p class=\"artist\">Artist<\/p><p class=\"title\">Track<\/p><\/div>"
    )
    scraper = scrapers.Antenne1Scraper(DAY)
    with patch.object(scrapers.requests, "get") as get:
        get.side_effect = [Mock(text="<div></div>")] * 23 + [Mock(text=page)]
        scraper.scrape()
    assert get.call_count == 24
    assert get.call_args.args[0].endswith("playstunde=23&playdatum=15.01.2020")
    assert scraper.tracks == [("Artist", "Track", datetime.combine(DAY, time(23, 47)))]


def test_sunshine_live_handles_unordered_dates_and_stops_on_another_day():
    other_day = '<article><div class="date">14.01.2020</div></article>'
    entry = """
        <article><div class="date">15.01.2020</div><div class="time">11:25 UHR</div>
          <h4>Titel:Track</h4><h5>Artist:Artist</h5></article>
    """
    scraper = scrapers.SunshineLiveScraper(DAY)
    with patch.object(scrapers, "http_get") as get:
        get.side_effect = [Mock(text=other_day + entry), Mock(text=other_day)]
        scraper.scrape()
    assert get.call_args.args[0].endswith("zcmlimitstart=25&ax=ok")
    assert scraper.tracks == [("Artist", "Track", datetime.combine(DAY, time(11, 25)))]
