"""Prepara gli orari di tram e filobus di Milano, un file per palina, dal GTFS del Comune di Milano.

    python3 orari.py gtfs.zip CARTELLA      converte un GTFS già scaricato
    python3 orari.py --aggiorna CARTELLA    scarica il GTFS solo se ne è uscito uno nuovo

Ogni file contiene il periodo di validità e, per ogni linea/direzione, quale elenco
vale in ciascun giorno. Gli elenchi sono minuti dalla mezzanotte: il primo orario,
poi gli intervalli. I valori oltre 1440 sono corse dopo mezzanotte.
"""

import csv
import io
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATASET = ("https://dati.comune.milano.it/api/3/action/package_show"
           "?id=ds929-orari-del-trasporto-pubblico-locale-nel-comune-di-milano-in-formato-gtfs")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
TROLLEYBUSES = {"90", "91", "92", "93"}


def records(feed, name):
    if name + ".txt" not in feed.namelist():
        return
    with feed.open(name + ".txt") as member:
        yield from csv.DictReader(io.TextIOWrapper(member, encoding="utf-8-sig"))


def parse(day):
    return date(int(day[:4]), int(day[4:6]), int(day[6:]))


def active_days(feed, first, last):
    """Positions, from the first day of validity, on which each service runs."""
    count = (last - first).days + 1
    services = defaultdict(set)
    for row in records(feed, "calendar"):
        start, end = parse(row["start_date"]), parse(row["end_date"])
        for position in range(count):
            day = first + timedelta(position)
            if start <= day <= end and row[WEEKDAYS[day.weekday()]] == "1":
                services[row["service_id"]].add(position)
    for row in records(feed, "calendar_dates"):
        position = (parse(row["date"]) - first).days
        if 0 <= position < count:
            change = services[row["service_id"]].add if row["exception_type"] == "1" else services[row["service_id"]].discard
            change(position)
    return services


def convert(source):
    with zipfile.ZipFile(source) as feed:
        info = next(records(feed, "feed_info"))
        first = parse(info["feed_start_date"])
        end = info.get("surface_end_date") or info.get("feed_end_date")
        last = parse(end) if end else first + timedelta(13)
        count = (last - first).days + 1
        if not 7 <= count <= 400:
            raise ValueError(f"Validità inattesa: {first} - {last}")
        services = active_days(feed, first, last)
        lines = {
            row["route_id"]: row["route_short_name"] for row in records(feed, "routes")
            if row["route_type"] in {"0", "11"} or row["route_short_name"] in TROLLEYBUSES
        }
        trips = {
            row["trip_id"]: (f"{lines[row['route_id']]}/{row['direction_id']}", services[row["service_id"]])
            for row in records(feed, "trips")
            if row["route_id"] in lines and row["direction_id"] and services.get(row["service_id"])
        }
        calls = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
        with feed.open("stop_times.txt") as member:
            reader = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig"))
            header = next(reader)
            trip_at, time_at, stop_at = map(header.index, ("trip_id", "departure_time", "stop_id"))
            for row in reader:
                trip = trips.get(row[trip_at])
                if not trip or not row[time_at]:
                    continue
                hours, minutes, _ = row[time_at].split(":")
                for day in trip[1]:
                    calls[row[stop_at]][trip[0]][day].add(int(hours) * 60 + int(minutes))

    result = {}
    for stop, by_line in calls.items():
        if not (stop.isascii() and stop.isdigit()):
            raise ValueError(f"Palina inattesa: {stop!r}")
        output = {}
        for key, by_day in sorted(by_line.items()):
            lists, days = [], []
            for day in range(count):
                times = sorted(by_day.get(day, ()))
                gaps = [time - previous for previous, time in zip([0, *times], times)]
                if gaps not in lists:
                    lists.append(gaps)
                days.append(lists.index(gaps))
            output[key] = {"days": days, "lists": lists}
        result[stop] = {"first": first.isoformat(), "last": last.isoformat(), "lines": output}
    found = {key.split("/")[0] for value in result.values() for key in value["lines"]}
    if len(result) < 600 or len(found) < 15:
        raise ValueError(f"Dati incompleti: {len(result)} paline, {len(found)} linee")
    return result


def save(result, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for stop, value in result.items():
        (folder / f"{stop}.json").write_text(json.dumps(value, separators=(",", ":")) + "\n", encoding="utf-8")
    sample = next(iter(result.values()))
    print(f"{len(result)} paline, valide dal {sample['first']} al {sample['last']}")


def fetch(url, target=None):
    request = urllib.request.Request(url, headers={"User-Agent": "orari-milano"})
    with urllib.request.urlopen(request, timeout=120) as response:
        if target is None:
            return response.read()
        shutil.copyfileobj(response, target)


def update(folder):
    """The weekly note of the last check also keeps GitHub's schedule active."""
    status_file = folder.parent / "stato.json"
    status = json.loads(status_file.read_text()) if status_file.exists() else {}
    package = json.loads(fetch(DATASET))["result"]
    resource = next(item for item in package["resources"] if item["format"].upper() == "GTFS")
    version = resource.get("last_modified") or resource.get("created")
    now = datetime.now(timezone.utc)
    if status.get("versione") == version:
        if now - datetime.fromisoformat(status["controllato"]) < timedelta(days=6, hours=12):
            print("Nessun orario nuovo.")
            return
    else:
        if not resource["url"].startswith("https://dati.comune.milano.it/"):
            raise ValueError("Indirizzo inatteso: " + resource["url"])
        with tempfile.TemporaryFile() as download:
            fetch(resource["url"], download)
            save(convert(download), folder)
        status["versione"] = version
    status["controllato"] = now.isoformat(timespec="seconds")
    status_file.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if sys.argv[1] == "--aggiorna":
        update(Path(sys.argv[2]))
    else:
        save(convert(sys.argv[1]), Path(sys.argv[2]))
