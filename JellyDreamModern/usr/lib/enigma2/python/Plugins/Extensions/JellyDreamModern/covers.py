# -*- coding: utf-8 -*-

import json
import urllib.parse
import urllib.request

from .constants import (
    JELLYDREAM_TMDB_API_KEY,
    JELLYDREAM_USER_AGENT,
    TIMEOUT_IMAGE
)
from .http import jellydream_urlopen
from .log import jd_log


ITUNES_COUNTRY_BY_LANGUAGE = {
    "de": "DE",
    "en": "US",
    "fr": "FR",
    "it": "IT",
    "es": "ES",
    "pl": "PL",
    "nl": "NL",
    "tr": "TR",
    "ar": "SA",
    "ru": "RU",
}

TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"

MUSIC_TYPES = (
    "MusicAlbum",
    "Audio",
)

VIDEO_TYPES = (
    "Movie",
    "Series",
    "Season",
    "Episode",
    "BoxSet",
)


def jellydream_cover_text(value):
    return "".join(
        character
        for character in str(value or "").casefold()
        if character.isalnum()
    )


def jellydream_cover_names_match(left, right):
    left_key = jellydream_cover_text(left)
    right_key = jellydream_cover_text(right)

    if not left_key or not right_key:
        return False

    if left_key == right_key:
        return True

    shorter, longer = sorted(
        (left_key, right_key),
        key=len
    )

    return len(shorter) >= 4 and shorter in longer


def jellydream_cover_artist(item):
    artist = item.get("AlbumArtist")

    if isinstance(artist, list):
        artist = artist[0] if artist else ""

    artist = str(artist or "").strip()

    if artist:
        return artist

    for key in ("AlbumArtists", "Artists"):
        artists = item.get(key) or []

        if isinstance(artists, list) and artists:
            first = artists[0]

            if isinstance(first, dict):
                first = first.get("Name")

            first = str(first or "").strip()

            if first:
                return first

        elif artists:
            return str(artists).strip()

    return ""


def jellydream_cover_year(item):
    try:
        year = int(item.get("ProductionYear") or 0)
    except Exception:
        year = 0

    if year > 0:
        return year

    premiere = str(item.get("PremiereDate") or "")

    if len(premiere) >= 4 and premiere[:4].isdigit():
        return int(premiere[:4])

    return 0


def jellydream_json_get(url):
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": JELLYDREAM_USER_AGENT
        }
    )

    with jellydream_urlopen(request, TIMEOUT_IMAGE) as response:
        raw = response.read().decode("utf-8")

    data = json.loads(raw) if raw else {}

    if isinstance(data, dict):
        return data

    return {}


def jellydream_download_cover_bytes(url):
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "image/jpeg,image/*;q=0.8",
            "User-Agent": JELLYDREAM_USER_AGENT
        }
    )

    with jellydream_urlopen(request, TIMEOUT_IMAGE) as response:
        data = response.read()

    if data and len(data) > 500:
        return data

    return b""


def jellydream_itunes_country():
    try:
        from .library import jellydream_metadata_language

        language = jellydream_metadata_language()
    except Exception:
        language = "de"

    return ITUNES_COUNTRY_BY_LANGUAGE.get(language, "DE")


def jellydream_itunes_artwork_url(item):
    item_type = str(item.get("Type") or "").strip()
    album_name = str(item.get("Name") or "").strip()

    if item_type == "Audio":
        album_name = str(
            item.get("Album") or album_name
        ).strip()

    artist = jellydream_cover_artist(item)

    if not album_name:
        return ""

    term = " ".join(
        part
        for part in (artist, album_name)
        if part
    )

    url = "https://itunes.apple.com/search?%s" % urllib.parse.urlencode(
        {
            "term": term,
            "entity": "album",
            "limit": 15,
            "country": jellydream_itunes_country()
        }
    )

    data = jellydream_json_get(url)
    results = data.get("results")

    if not isinstance(results, list):
        return ""

    year = jellydream_cover_year(item)
    fallback_url = ""

    for result in results:
        if not isinstance(result, dict):
            continue

        if not jellydream_cover_names_match(
            result.get("collectionName"),
            album_name
        ):
            continue

        if artist and not jellydream_cover_names_match(
            result.get("artistName"),
            artist
        ):
            continue

        artwork = str(
            result.get("artworkUrl100") or ""
        ).strip()

        if not artwork:
            continue

        artwork = artwork.replace(
            "100x100bb",
            "600x600bb"
        )

        release = str(result.get("releaseDate") or "")
        release_year = 0

        if len(release) >= 4 and release[:4].isdigit():
            release_year = int(release[:4])

        if year and release_year == year:
            return artwork

        if not fallback_url:
            fallback_url = artwork

    return fallback_url


def jellydream_tmdb_get(path, extra_query=None):
    from .library import (
        jellydream_metadata_language,
        jellydream_tmdb_json_get
    )

    query = {
        "api_key": JELLYDREAM_TMDB_API_KEY,
        "language": jellydream_metadata_language()
    }

    if isinstance(extra_query, dict):
        query.update(extra_query)

    return jellydream_tmdb_json_get(path, query)


def jellydream_tmdb_poster_url(path):
    poster_path = str(path or "").strip()

    if not poster_path:
        return ""

    if not poster_path.startswith("/"):
        poster_path = "/" + poster_path

    return TMDB_IMAGE_BASE + poster_path


def jellydream_tmdb_search_id(kind, title, year):
    if not title:
        return ""

    query = {
        "query": title
    }

    if year:
        if kind == "movie":
            query["year"] = year
        else:
            query["first_air_date_year"] = year

    data = jellydream_tmdb_get(
        "search/%s" % kind,
        query
    )
    results = data.get("results")

    if not isinstance(results, list):
        return ""

    for result in results:
        if not isinstance(result, dict):
            continue

        result_title = (
            result.get("title")
            or result.get("name")
            or result.get("original_title")
            or result.get("original_name")
            or ""
        )

        if not jellydream_cover_names_match(result_title, title):
            continue

        date_text = str(
            result.get("release_date")
            or result.get("first_air_date")
            or ""
        )
        result_year = 0

        if len(date_text) >= 4 and date_text[:4].isdigit():
            result_year = int(date_text[:4])

        if year and result_year and abs(result_year - year) > 1:
            continue

        tmdb_id = str(result.get("id") or "").strip()

        if tmdb_id:
            return tmdb_id

    return ""


def jellydream_series_tmdb_id(item, auth_snapshot):
    from .library import (
        jellydream_item_series_tmdb_id,
        jellydream_item_tmdb_id
    )

    tmdb_id = jellydream_item_series_tmdb_id(
        item,
        auth_snapshot
    )

    if tmdb_id:
        return tmdb_id

    series_name = str(
        item.get("SeriesName") or item.get("Name") or ""
    ).strip()

    return jellydream_tmdb_search_id(
        "tv",
        series_name,
        jellydream_cover_year(item)
    ) or jellydream_item_tmdb_id(item)


def jellydream_tmdb_artwork_url(item, auth_snapshot):
    from .library import jellydream_item_tmdb_id

    item_type = str(item.get("Type") or "").strip()
    title = str(item.get("Name") or "").strip()
    year = jellydream_cover_year(item)

    if item_type == "Movie":
        tmdb_id = jellydream_item_tmdb_id(item) or jellydream_tmdb_search_id(
            "movie",
            title,
            year
        )

        if not tmdb_id:
            return ""

        data = jellydream_tmdb_get(
            "movie/%s" % urllib.parse.quote(tmdb_id, safe="")
        )
        return jellydream_tmdb_poster_url(data.get("poster_path"))

    if item_type == "Series":
        tmdb_id = jellydream_item_tmdb_id(item) or jellydream_tmdb_search_id(
            "tv",
            title,
            year
        )

        if not tmdb_id:
            return ""

        data = jellydream_tmdb_get(
            "tv/%s" % urllib.parse.quote(tmdb_id, safe="")
        )
        return jellydream_tmdb_poster_url(data.get("poster_path"))

    if item_type in ("Season", "Episode"):
        tmdb_id = jellydream_series_tmdb_id(item, auth_snapshot)

        if not tmdb_id:
            return ""

        try:
            season_number = int(item.get("ParentIndexNumber") or 0)
        except Exception:
            season_number = 0

        if item_type == "Season":
            try:
                season_number = int(
                    item.get("IndexNumber")
                    or item.get("ParentIndexNumber")
                    or 0
                )
            except Exception:
                season_number = 0

            if season_number > 0:
                data = jellydream_tmdb_get(
                    "tv/%s/season/%s" % (
                        urllib.parse.quote(tmdb_id, safe=""),
                        season_number
                    )
                )
                poster = jellydream_tmdb_poster_url(
                    data.get("poster_path")
                )

                if poster:
                    return poster

        if item_type == "Episode":
            try:
                episode_number = int(item.get("IndexNumber") or 0)
            except Exception:
                episode_number = 0

            if season_number > 0 and episode_number > 0:
                data = jellydream_tmdb_get(
                    "tv/%s/season/%s/episode/%s" % (
                        urllib.parse.quote(tmdb_id, safe=""),
                        season_number,
                        episode_number
                    )
                )
                still = jellydream_tmdb_poster_url(
                    data.get("still_path")
                )

                if still:
                    return still

        data = jellydream_tmdb_get(
            "tv/%s" % urllib.parse.quote(tmdb_id, safe="")
        )
        return jellydream_tmdb_poster_url(data.get("poster_path"))

    if item_type == "BoxSet":
        tmdb_id = jellydream_item_tmdb_id(item)

        if not tmdb_id:
            data = jellydream_tmdb_get(
                "search/collection",
                {"query": title}
            )
            results = data.get("results")

            if isinstance(results, list):
                for result in results:
                    if not isinstance(result, dict):
                        continue

                    if jellydream_cover_names_match(
                        result.get("name"),
                        title
                    ):
                        tmdb_id = str(result.get("id") or "").strip()
                        break

        if not tmdb_id:
            return ""

        data = jellydream_tmdb_get(
            "collection/%s" % urllib.parse.quote(tmdb_id, safe="")
        )
        return jellydream_tmdb_poster_url(data.get("poster_path"))

    return ""


def jellydream_online_cover_bytes(item_id, auth_snapshot=None):
    """
    Lädt ein Ersatzcover, wenn Jellyfin kein Primary-Bild hat.

    Musik kommt von der iTunes-Suche, Filme, Serien, Staffeln,
    Folgen und Sammlungen von TMDb. Ohne passenden Treffer bleibt
    das Ergebnis leer.
    """
    try:
        from .library import jellyfin_get_item_details

        item = jellyfin_get_item_details(
            item_id,
            auth_snapshot=auth_snapshot
        ) or {}

        if not isinstance(item, dict) or not item:
            return b""

        item_type = str(item.get("Type") or "").strip()
        artwork_url = ""

        if item_type in MUSIC_TYPES:
            artwork_url = jellydream_itunes_artwork_url(item)
        elif item_type in VIDEO_TYPES:
            artwork_url = jellydream_tmdb_artwork_url(
                item,
                auth_snapshot
            )

        if not artwork_url:
            jd_log(
                "No online cover match for item %s (%s)"
                % (item_id, item_type or "unknown"),
                level="DEBUG"
            )
            return b""

        data = jellydream_download_cover_bytes(artwork_url)

        if data:
            jd_log(
                "Online cover loaded for item %s from %s"
                % (item_id, artwork_url),
                level="DEBUG"
            )

        return data

    except Exception as e:
        jd_log(
            "Online cover lookup failed for item %s: %s"
            % (item_id, e),
            level="DEBUG"
        )
        return b""
