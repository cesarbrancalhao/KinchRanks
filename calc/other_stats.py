import os
import sys
import json
from datetime import date, datetime
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SQL_PATH = os.environ.get("SQL_PATH", "/home/brancalhao/Desktop/KinchRanks/WCA_export.sql")
OUTPUT_PATH = os.environ.get("OUTPUT_PATH", os.path.join(SCRIPT_DIR, "..", "otherstatistics.js"))

# Retired events are excluded from "currently held" world records
# (matches RETIRED_EVENTS in build.py)
RETIRED_EVENTS = {"333ft", "magic", "mmagic"}


def parse_values_line(line):
    line = line.strip()
    if line.startswith("INSERT INTO") or not line.startswith("("):
        return None
    if line.endswith(";"):
        line = line[:-1]
    result = []
    current = ""
    i = 1
    while i < len(line):
        c = line[i]
        if c == "'":
            j = i + 1
            while j < len(line):
                if line[j] == "\\" and j + 1 < len(line) and line[j + 1] == "'":
                    j += 2
                elif line[j] == "'":
                    break
                else:
                    j += 1
            result.append(line[i + 1:j])
            i = j + 1
        elif c == ",":
            if current:
                result.append(current)
            current = ""
            i += 1
        elif c == ")":
            if current:
                result.append(current)
            break
        elif c in (" ", "\t"):
            i += 1
            continue
        else:
            j = i
            while j < len(line) and line[j] not in (",", ")"):
                j += 1
            val = line[i:j].strip()
            if val == "NULL":
                result.append(None)
            else:
                result.append(val)
            current = ""
            i = j
            continue

    return result


def main():
    country_names = {}
    person_info = {}
    comp_dates = {}
    comp_country = {}
    final_rounds = {"c", "f"}

    person_podiums = defaultdict(int)
    person_wr_events = defaultdict(set)
    person_wr_ever = defaultdict(int)
    person_solves = defaultdict(int)
    person_comps = defaultdict(set)
    person_country_comps = defaultdict(set)
    person_year_comps = defaultdict(set)
    attempts_per_result = defaultdict(int)

    mode = None
    line_count = 0

    print("Parsing SQL dump...", flush=True)
    with open(SQL_PATH, "r", encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, 1):
            line_count = line_no
            if line_no % 1000000 == 0:
                print(f"  Line {line_no // 1000000}M...", flush=True)

            if "INSERT INTO `countries` VALUES" in line:
                mode = "countries"
                continue
            if "INSERT INTO `persons` VALUES" in line:
                mode = "persons"
                continue
            if "INSERT INTO `competitions` VALUES" in line:
                mode = "competitions"
                continue
            if "INSERT INTO `round_types` VALUES" in line:
                mode = "round_types"
                continue
            if "INSERT INTO `ranks_single` VALUES" in line:
                mode = "ranks_single"
                continue
            if "INSERT INTO `ranks_average` VALUES" in line:
                mode = "ranks_average"
                continue
            if "INSERT INTO `result_attempts` VALUES" in line:
                mode = "result_attempts"
                continue
            if "INSERT INTO `results` VALUES" in line:
                mode = "results"
                continue
            if line.startswith("/*") or "UNLOCK TABLES" in line:
                mode = None
                continue

            if mode == "countries":
                row = parse_values_line(line)
                if row and len(row) >= 2 and row[0] is not None:
                    country_names[row[0]] = row[1]
            elif mode == "persons":
                row = parse_values_line(line)
                if row and len(row) >= 5 and row[0] is not None:
                    person_info[row[0]] = (row[2], row[3], row[4])
            elif mode == "competitions":
                row = parse_values_line(line)
                if row and len(row) >= 8 and row[0] is not None:
                    comp_id = row[0]
                    try:
                        y = int(row[5])
                        m = int(row[6])
                        d = int(row[7])
                    except (ValueError, IndexError, TypeError):
                        continue
                    comp_dates[comp_id] = date(y, m, d)
                    if row[3] is not None:
                        comp_country[comp_id] = row[3]
            elif mode == "round_types":
                row = parse_values_line(line)
                if row and len(row) >= 5 and row[0] is not None:
                    if row[4] == "1":
                        final_rounds.add(row[0])
            elif mode == "ranks_single":
                row = parse_values_line(line)
                if row and len(row) >= 4 and row[0] is not None:
                    if row[3] == "1" and row[1] not in RETIRED_EVENTS:
                        person_wr_events[row[0]].add((row[1], "single"))
            elif mode == "ranks_average":
                row = parse_values_line(line)
                if row and len(row) >= 4 and row[0] is not None:
                    if row[3] == "1" and row[1] not in RETIRED_EVENTS:
                        person_wr_events[row[0]].add((row[1], "average"))
            elif mode == "result_attempts":
                row = parse_values_line(line)
                if row and len(row) >= 3 and row[2] is not None:
                    try:
                        result_id = int(row[2])
                        attempts_per_result[result_id] += 1
                    except (ValueError, TypeError):
                        pass
            elif mode == "results":
                row = parse_values_line(line)
                if row and len(row) > 8 and row[8] is not None and row[8] != "":
                    person_id = row[8]
                    comp_id = row[1]
                    round_type_id = row[3]
                    pos = row[4]
                    result_id = int(row[0])

                    person_solves[person_id] += attempts_per_result.get(result_id, 0)
                    if result_id in attempts_per_result:
                        del attempts_per_result[result_id]

                    if comp_id and comp_id in comp_dates:
                        person_comps[person_id].add(comp_id)

                        comp_country_id = comp_country.get(comp_id)
                        if comp_country_id:
                            person_country_comps[(person_id, comp_country_id)].add(comp_id)

                        comp_date = comp_dates[comp_id]
                        person_year_comps[(person_id, comp_date.year)].add(comp_id)

                    if round_type_id and pos and round_type_id in final_rounds and pos in ("1", "2", "3"):
                        person_podiums[person_id] += 1

                    if len(row) > 12:
                        if row[11] == "WR":
                            person_wr_ever[person_id] += 1
                        if row[12] == "WR":
                            person_wr_ever[person_id] += 1
    print(f"Parsed {line_count} lines.", flush=True)
    print(f"  countries: {len(country_names)}", flush=True)
    print(f"  persons: {len(person_info)}", flush=True)
    print(f"  competitions: {len(comp_dates)}", flush=True)
    print(f"  final round types: {final_rounds}", flush=True)

    print("Computing statistics...", flush=True)

    def get_person_display(wca_id):
        info = person_info.get(wca_id)
        if info:
            name, country_id, gender = info
            country_name = country_names.get(country_id, country_id)
            return name, country_name
        return wca_id, "Unknown"

    def assign_ranks(items):
        if not items:
            return
        items.sort(key=lambda x: x['value'], reverse=True)
        rank = 1
        prev_val = None
        skip = 0
        for i, item in enumerate(items):
            if prev_val is not None and item['value'] != prev_val:
                rank += skip
                skip = 1
            else:
                if prev_val is not None:
                    skip += 1
                else:
                    skip = 1
            item['rank'] = rank
            prev_val = item['value']

    # 1. Most podiums
    podium_sorted = sorted(person_podiums.items(), key=lambda x: x[1], reverse=True)[:10]
    podiums_out = []
    for wca_id, count in podium_sorted:
        name, country = get_person_display(wca_id)
        podiums_out.append({"wca_id": wca_id, "name": name, "country": country, "value": count})
    assign_ranks(podiums_out)

    # 2. Most world records
    wr_counts = {pid: len(events) for pid, events in person_wr_events.items()}
    wr_sorted = sorted(wr_counts.items(), key=lambda x: x[1], reverse=True)[:20]
    wr_out = []
    for wca_id, count in wr_sorted:
        name, country = get_person_display(wca_id)
        wr_out.append({"wca_id": wca_id, "name": name, "country": country, "value": count})
    assign_ranks(wr_out)

    # 2b. Most world records ever held
    wr_ever_sorted = sorted(person_wr_ever.items(), key=lambda x: x[1], reverse=True)[:20]
    wr_ever_out = []
    for wca_id, count in wr_ever_sorted:
        name, country = get_person_display(wca_id)
        wr_ever_out.append({"wca_id": wca_id, "name": name, "country": country, "value": count})
    assign_ranks(wr_ever_out)

    # 3. Most solves
    solves_sorted = sorted(person_solves.items(), key=lambda x: x[1], reverse=True)[:10]
    solves_out = []
    for wca_id, count in solves_sorted:
        name, country = get_person_display(wca_id)
        solves_out.append({"wca_id": wca_id, "name": name, "country": country, "value": count})
    assign_ranks(solves_out)

    # 4. Most competitions
    comp_counts = {pid: len(comps) for pid, comps in person_comps.items()}
    comp_sorted = sorted(comp_counts.items(), key=lambda x: x[1], reverse=True)[:15]
    comp_out = []
    for wca_id, count in comp_sorted:
        name, country = get_person_display(wca_id)
        comp_out.append({"wca_id": wca_id, "name": name, "country": country, "value": count})
    assign_ranks(comp_out)

    # 5. Most comps per country
    pcc_counts = defaultdict(lambda: defaultdict(int))
    for (person_id, ctry_id), comps in person_country_comps.items():
        pcc_counts[ctry_id][person_id] = len(comps)

    comps_by_country_out = {}
    for ctry_id, person_counts in pcc_counts.items():
        country_name = country_names.get(ctry_id, ctry_id)
        filtered = [(pid, cnt) for pid, cnt in person_counts.items() if cnt >= 20]
        if not filtered:
            continue
        filtered.sort(key=lambda x: x[1], reverse=True)
        top10 = filtered[:10]
        entries = []
        for wca_id, count in top10:
            name, _ = get_person_display(wca_id)
            entries.append({"wca_id": wca_id, "name": name, "value": count})
        assign_ranks(entries)
        comps_by_country_out[country_name] = entries

    # Sort countries by max value
    comps_by_country_out = dict(sorted(comps_by_country_out.items(),
                                       key=lambda kv: max(e["value"] for e in kv[1]), reverse=True))

    # 6. Busiest year
    py_counts = defaultdict(lambda: defaultdict(int))
    for (person_id, year), comps in person_year_comps.items():
        py_counts[person_id][year] = len(comps)

    busiest_year_list = []
    for person_id, year_counts in py_counts.items():
        best_year = max(year_counts.items(), key=lambda x: x[1])
        busiest_year_list.append((person_id, best_year[1], best_year[0]))

    busiest_year_sorted = sorted(busiest_year_list, key=lambda x: x[1], reverse=True)[:10]
    busiest_out = []
    for wca_id, count, year in busiest_year_sorted:
        name, country = get_person_display(wca_id)
        busiest_out.append({"wca_id": wca_id, "name": name, "country": country,
                            "value": count, "detail": str(year)})
    assign_ranks(busiest_out)

    # 7. Longest active career
    career_spans = {}
    for wca_id, comps in person_comps.items():
        if len(comps) < 2:
            continue
        dates = sorted(comp_dates[cid] for cid in comps if cid in comp_dates)
        if len(dates) < 2:
            continue
        if dates[0] < date(2003, 1, 1):
            continue
        span = (dates[-1] - dates[0]).days
        career_spans[wca_id] = (span, dates[0], dates[-1])

    career_sorted = sorted(career_spans.items(), key=lambda x: x[1][0], reverse=True)[:10]
    career_out = []
    for wca_id, (span, first, last) in career_sorted:
        name, country = get_person_display(wca_id)
        career_out.append({"wca_id": wca_id, "name": name, "country": country,
                           "value": span, "detail": f"{first} to {last}"})
    assign_ranks(career_out)

    data = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "podiums": podiums_out,
        "world_records": wr_out,
        "world_records_ever": wr_ever_out,
        "most_solves": solves_out,
        "most_comps": comp_out,
        "comps_by_country": comps_by_country_out,
        "busiest_year": busiest_out,
        "longest_career": career_out,
    }

    print("Writing output...", flush=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write("var STATS_DATA = ")
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write(";\n")

    print(f"Written to {OUTPUT_PATH}", flush=True)

    # Print preview
    print()
    print("=== PREVIEW ===")
    print("Podiums:")
    for p in podiums_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']}")
    print("World Records:")
    for p in wr_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']}")
    print("World Records Ever:")
    for p in wr_ever_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']}")
    print("Most Solves:")
    for p in solves_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']}")
    print("Most Comps:")
    for p in comp_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']}")
    print("Busiest Year:")
    for p in busiest_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']} comps in {p['detail']}")
    print("Longest Career:")
    for p in career_out:
        print(f"  {p['rank']}. {p['wca_id']} {p['name']} ({p['country']}) - {p['value']} days ({p['detail']})")
    print("Comps by Country (sample):")
    for country, entries in list(comps_by_country_out.items())[:5]:
        print(f"  {country}: {len(entries)} entries")


if __name__ == "__main__":
    main()
