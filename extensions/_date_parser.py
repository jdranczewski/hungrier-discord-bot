from xmlrpc.client import DateTime
import dateutil
import datetime
import re
from dataclasses import dataclass

# Date dataclasses
@dataclass
class Day:
    day: int

@dataclass
class Month:
    month: int

@dataclass
class Year:
    year: int

@dataclass
class Date:
    year: int | None
    month: int
    day: int

    @property
    def date(self) -> datetime.date:
        if self.year is None:
            raise Exception("No year set")
        return datetime.date(self.year, self.month, self.day)

_uk_tz = dateutil.tz.tzstr("Europe/London")

# Time dataclasses
@dataclass
class Time:
    hour: int
    minute: int

    @property
    def time(self) -> datetime.time:
        return datetime.time(self.hour, self.minute, tzinfo=_uk_tz)

@dataclass
class TimeRange:
    start: Time
    end: Time

# Datetime dataclasses
@dataclass
class DateTimeRange:
    date: Date
    time_range: TimeRange

# Helper for dashes in the string
class Ranger:
    def __repr__(self):
        return "Ranger()"

months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
sub_months = [x[:3] for x in months]
separators = ".,;" # handling - and / separately
brackets = "()[]"
number_ends = ["th", "st", "nd", "rd"]

_time_regex = re.compile("((?:[0-9])?[0-9])[:.]([0-9]{2})([ap]m)?")
_hour_regex = re.compile("((?:[0-9])?[0-9])([ap]m)")
def _handle_time_components(hour:int, minute:int, ampm: str) -> Time:
    if ampm == "pm" and hour != 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour -= 12
    return Time(hour, minute)

def parse_time(string) -> Time | None:
    if (match := _time_regex.match(string)):
        hour, minute = (int(match.group(i)) for i in range(1, 3))
        ampm = match.group(3)
        return _handle_time_components(hour, minute, ampm)
    elif (match := _hour_regex.match(string)):
        hour = int(match.group(1))
        ampm = match.group(2)
        return _handle_time_components(hour, 0, ampm)


def parse_month(string) -> Month | None:
    if string in months:
        return Month(months.index(string) + 1)
    elif string in sub_months:
        return Month(sub_months.index(string) + 1)
    elif string == "sept":
        # the only month with a 4-letter short variant
        return Month(9)
    return None

def parse_day(string) -> Day | None:
    try:
        for number_end in number_ends:
            string = string.replace(number_end, "")
        return Day(int(string))
    except ValueError:
        return None

def _regex_search(string) -> tuple[int | None, int, int, str] | None:
    if (match := re.search(r"([0-9]{4})[\/.]([0-9]{2})[\/.]([0-9]{2})", string)) is not None:
        year, month, day = (int(match.group(i)) for i in range(1, 4))
        return year, month, day, string.replace(match.group(0), "DATEFOUND")
    if (match := re.search(r"([0-9]{2})[\/.]([0-9]{2})[\/.]([0-9]{4})", string)) is not None:
        day, month, year = (int(match.group(i)) for i in range(1, 4))
        return year, month, day, string.replace(match.group(0), "DATEFOUND")
    if (match := re.search(r"([0-9]{2})[\/.]([0-9]{2})[\/.]([0-9]{2})", string)) is not None:
        day, month, year = (int(match.group(i)) for i in range(1, 4))
        year += 2000
        return year, month, day, string.replace(match.group(0), "DATEFOUND")
    if (match := re.search(r"([0-9]{2})\/([0-9]{2})", string)) is not None:
        day, month = (int(match.group(i)) for i in range(1, 3))
        return None, month, day, string.replace(match.group(0), "DATEFOUND")

def _parse_part(part: str):
    if "/" in part:
        match = _regex_search(part)
        if match is None:
            subparts = part.split("/")
            if len(subparts) > 1:
                return [
                    y
                    for x in subparts
                    for y in _parse_part(x)
                ]
            else:
                return [None]
        year, month, day, _ = match
        return [Date(year, month, day)]
    if part == "-":
        return [Ranger()]
    if (time := parse_time(part)) is not None:
        return [time]
    if (month := parse_month(part)) is not None:
        return [month]
    if (day := parse_day(part)) is not None:
        return [day] if day.day < 32 else [None]
    return [None]

def _set_years(parts, past_reference):
    for part in parts:
        if isinstance(part, Date) and part.year is None:
            part.year = past_reference.year
            if part.date < past_reference:
                part.year += 1

def _set_dangling_times(parsed_parts):
    for i, part in enumerate(parsed_parts):
        if isinstance(part, Time):
            hour_b = (part.hour + 2) % 24
            time_b = Time(hour_b, part.minute)
            parsed_parts[i] = TimeRange(part, time_b)

def _handle_rangers(parsed_parts):
    i = 1
    while i < len(parsed_parts) - 1:
        if not isinstance(parsed_parts[i], Ranger):
            i += 1
            continue
        a, b = parsed_parts[i-1], parsed_parts[i+1]
        if isinstance(a, Day) and isinstance(b, Day):
            del parsed_parts[i]
            for j, k in enumerate(range(a.day+1, parsed_parts[i].day)):
                parsed_parts.insert(i, Day(k))
                i += 1
        elif isinstance(a, Date) and isinstance(b, Date):
            # figure out a daterange thing?
            # need to deal with years before this point to account for leap years
            delta = b.date - a.date
            del parsed_parts[i]
            for j in range(delta.days-1):
                new_day = a.date + datetime.timedelta(days=j+1)
                parsed_parts.insert(i, Date(new_day.year, new_day.month, new_day.day))
                i += 1
        elif isinstance(a, Time) and isinstance(b, Time):
            if b.time < a.time:
                b = Time(23, 59)
            timerange = TimeRange(a, b)
            del parsed_parts[i-1:i+2]
            parsed_parts.insert(i-1, timerange)
            i -= 1
        i += 1
    if (N_days := sum(isinstance(x, (Day, Date)) for x in parsed_parts)) > 20:
        # oops, something got messed up somewhere and a lot of days were added, abort
        raise Exception(f"Significantly too many days! ({N_days})")

def parse_dates(string, past_reference) -> list[Date | DateTimeRange]:
    # Normalising to a standard format
    # Time should always use ":"
    string = re.sub(R"[0-9]\.[0-9][0-9]", lambda x: x.group(0).replace(".", ":"), string)
    # am or pm shouldn't be separated by a space from the preceding number
    string = re.sub(
        "[0-9]( [ap]m)",
        lambda x: x.group(0).replace(x.group(1), x.group(1).replace(" ", "")),
        string
    )
    # Date ranges should have spaces:
    string = string.replace("-", " - ")
    # Everything lowercase
    adapted_string = string.lower()
    
    # Split the string using the separator characters
    for separator in separators:
        adapted_string = adapted_string.replace(separator, " ")
    for bracket in brackets:
        adapted_string = adapted_string.replace(bracket, " bracket ")        
    parts = adapted_string.split(" ")
    # Remove empty parts
    parts = [x for x in parts if len(x)]
    parsed_parts = []
    
    # Parse parts into objects
    for part in parts:
        parsed_parts.extend(_parse_part(part))
    # Set years on any Date objects parsed so far
    _set_years(parsed_parts, past_reference)

    # Deal with Rangers
    _handle_rangers(parsed_parts)

    # Collapse Months and Days into Dates
    month = None
    days_todo = []
    for i, part in enumerate(parsed_parts):
        if isinstance(part, Month):
            if len(days_todo):
                for day_i in days_todo:
                    day = parsed_parts[day_i]
                    if isinstance(day, Day):
                        parsed_parts[day_i] = Date(None, part.month, day.day)
                month = None
            else:
                month = part
            days_todo = []
        elif isinstance(part, Day):
            if month is not None:
                parsed_parts[i] = Date(None, month.month, part.day)
            else:
                days_todo.append(i)
        else:
            month = None
            days_todo = []
    parsed_parts = [x for x in parsed_parts if not isinstance(x, Month)]
    _set_years(parsed_parts, past_reference)
    _handle_rangers(parsed_parts)
    _set_dangling_times(parsed_parts)

    # Collapse Dates and Times into DateTimes
    time: None | TimeRange = None
    dates_todo = []
    for i, part in enumerate(parsed_parts):
        if isinstance(part, TimeRange):
            if len(dates_todo):
                for date_i in dates_todo:
                    date = parsed_parts[date_i]
                    if isinstance(date, Date):
                        parsed_parts[date_i] = DateTimeRange(date, part)
                time = None
            else:
                time = part
            dates_todo = []
        elif isinstance(part, Date):
            if time is not None:
                parsed_parts[i] = DateTimeRange(part, time)
            else:
                dates_todo.append(i)
        else:
            time = None
            dates_todo = []

    # for part in parsed_parts:
    #     if isinstance(part, Date):
    #         print("  ", part)
    time_list: list[TimeRange] = [x for x in parsed_parts if isinstance(x, TimeRange)]
    time = time_list[0] if len(time_list) == 1 else None
    return [x for x in parsed_parts if isinstance(x, (Date, DateTimeRange))]
