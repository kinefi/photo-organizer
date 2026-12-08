import math
import re

try:
    import reverse_geocoder as rg

    RG_AVAILABLE = True
except ImportError:
    RG_AVAILABLE = False


# Harici kütüphane kurulmadığında dahi çevrimdışı çalışan yerleşik dünya şehir merkezi kataloğu
BUILTIN_CITIES: list[tuple[str, str, float, float]] = [
    ("Turkey", "Istanbul", 41.0082, 28.9784),
    ("Turkey", "Ankara", 39.9334, 32.8597),
    ("Turkey", "Izmir", 38.4237, 27.1428),
    ("Turkey", "Antalya", 36.8969, 30.7133),
    ("Turkey", "Bursa", 40.1885, 29.0610),
    ("Turkey", "Mugla", 37.2153, 28.3636),
    ("Turkey", "Nevsehir", 38.6244, 34.7239),
    ("Turkey", "Trabzon", 41.0027, 39.7168),
    ("Austria", "Vienna", 48.2082, 16.3738),
    ("Austria", "Salzburg", 47.8095, 13.0550),
    ("Austria", "Innsbruck", 47.2692, 11.4041),
    ("Germany", "Berlin", 52.5200, 13.4050),
    ("Germany", "Munich", 48.1351, 11.5820),
    ("Germany", "Frankfurt", 50.1109, 8.6821),
    ("Germany", "Hamburg", 53.5511, 9.9937),
    ("France", "Paris", 48.8566, 2.3522),
    ("France", "Lyon", 45.7640, 4.8357),
    ("France", "Nice", 43.7102, 7.2620),
    ("Italy", "Rome", 41.9028, 12.4964),
    ("Italy", "Milan", 45.4642, 9.1900),
    ("Italy", "Venice", 45.4408, 12.3155),
    ("Italy", "Florence", 43.7696, 11.2558),
    ("Spain", "Madrid", 40.4168, -3.7038),
    ("Spain", "Barcelona", 41.3874, 2.1686),
    ("United_Kingdom", "London", 51.5072, -0.1276),
    ("United_Kingdom", "Edinburgh", 55.9533, -3.1883),
    ("Netherlands", "Amsterdam", 52.3676, 4.9041),
    ("Switzerland", "Zurich", 47.3769, 8.5417),
    ("Switzerland", "Geneva", 46.2044, 6.1432),
    ("Czechia", "Prague", 50.0755, 14.4378),
    ("Hungary", "Budapest", 47.4979, 19.0402),
    ("Greece", "Athens", 37.9838, 23.7275),
    ("Greece", "Thessaloniki", 40.6401, 22.9444),
    ("Portugal", "Lisbon", 38.7223, -9.1393),
    ("United_States", "New_York", 40.7128, -74.0060),
    ("United_States", "San_Francisco", 37.7749, -122.4194),
    ("United_States", "Los_Angeles", 34.0522, -118.2437),
    ("United_States", "Chicago", 41.8781, -87.6298),
    ("Canada", "Toronto", 43.6532, -79.3832),
    ("Canada", "Vancouver", 49.2827, -123.1207),
    ("Japan", "Tokyo", 35.6762, 139.6503),
    ("Japan", "Kyoto", 35.0116, 135.7681),
    ("South_Korea", "Seoul", 37.5665, 126.9780),
    ("United_Arab_Emirates", "Dubai", 25.2048, 55.2708),
    ("Australia", "Sydney", -33.8688, 151.2093),
]


def _sanitize_location_token(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^\w\-. ]+", "", value).strip()
    return re.sub(r"\s+", "_", cleaned) or fallback


def _dms_to_decimal(dms_tuple, ref: str) -> float | None:
    try:
        deg = float(dms_tuple[0])
        minutes = float(dms_tuple[1])
        sec = float(dms_tuple[2])
        decimal = deg + (minutes / 60.0) + (sec / 3600.0)
        if ref in ("S", "W", b"S", b"W"):
            decimal = -decimal
        return round(decimal, 6)
    except Exception:
        return None


def parse_exif_gps_ifd(gps_ifd: dict) -> tuple[float | None, float | None]:
    """PIL GPS IFD sözlüğünden ondalık enlem (latitude) ve boylam (longitude) döndürür."""
    if not gps_ifd:
        return None, None
    lat_val = gps_ifd.get(2)
    lat_ref = gps_ifd.get(1)
    lon_val = gps_ifd.get(4)
    lon_ref = gps_ifd.get(3)
    if not (lat_val and lat_ref and lon_val and lon_ref):
        return None, None

    if isinstance(lat_ref, bytes):
        lat_ref = lat_ref.decode("ascii", errors="ignore")
    if isinstance(lon_ref, bytes):
        lon_ref = lon_ref.decode("ascii", errors="ignore")

    lat = _dms_to_decimal(lat_val, lat_ref.strip())
    lon = _dms_to_decimal(lon_val, lon_ref.strip())
    return lat, lon


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def reverse_geocode_offline(lat: float | None, lon: float | None) -> tuple[str, str]:
    """
    Enlem/boylam bilgisini tamamen çevrimdışı olarak (Ülke, Şehir) ikilisine dönüştürür.
    Öncelik: reverse_geocoder paketi -> yerleşik Haversine şehir kataloğu (150 km yarıçap).
    """
    if lat is None or lon is None:
        return "UnknownCountry", "UnknownCity"

    if RG_AVAILABLE:
        try:
            res = rg.search((lat, lon), mode=1)[0]
            country = _sanitize_location_token(res.get("cc", "UnknownCountry"), "UnknownCountry")
            city = _sanitize_location_token(res.get("name", "UnknownCity"), "UnknownCity")
            return country, city
        except Exception:
            pass

    best_dist = float("inf")
    best_country = "UnknownCountry"
    best_city = "UnknownCity"
    for country, city, c_lat, c_lon in BUILTIN_CITIES:
        dist = _haversine_km(lat, lon, c_lat, c_lon)
        if dist < best_dist:
            best_dist = dist
            best_country = country
            best_city = city

    if best_dist <= 150.0:
        return best_country, best_city
    return "UnknownCountry", "UnknownCity"


def cluster_geotagged_records(records: list[dict], radius_km: float = 75.0) -> list[dict]:
    """GPS koordinatlarına göre fotoğrafları basit çevrimdışı kümelere ayırır."""
    clusters: list[dict] = []

    for record in records:
        lat = record.get("latitude")
        lon = record.get("longitude")
        if lat is None or lon is None:
            continue
        try:
            lat = float(lat)
            lon = float(lon)
        except (TypeError, ValueError):
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            continue

        match_index = None
        for index, cluster in enumerate(clusters):
            distance = _haversine_km(lat, lon, cluster["latitude"], cluster["longitude"])
            if distance <= radius_km:
                match_index = index
                break

        if match_index is None:
            clusters.append(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "records": [record],
                }
            )
            continue

        cluster = clusters[match_index]
        cluster["records"].append(record)
        count = len(cluster["records"])
        cluster["latitude"] = (cluster["latitude"] * (count - 1) + lat) / count
        cluster["longitude"] = (cluster["longitude"] * (count - 1) + lon) / count

    return sorted(clusters, key=lambda cluster: len(cluster["records"]), reverse=True)
