import json
import logging
import math
import time
from typing import Any

import bs4
from bs4.element import Tag

from cuny.exceptions import ScheduleBuilderError
from cuny.schedulebuilder.models import ClassSectionData, SearchResult, Term

logger = logging.getLogger(__name__)


def parse_terms(html: str) -> list[Term]:
    """
    Parse Schedule Builder HTML and return a list of Term objects.

    Args:
        html: The HTML content.

    Returns:
        list[Term]: A list of available terms.
    """
    try:
        # Extract the JSON object passed to EE.initEntrance(...)
        js_data_str = html.split("return EE.initEntrance(")[1].split(");")[0]
        term_json: dict[str, Any] = json.loads(js_data_str)
    except (IndexError, json.JSONDecodeError) as exc:
        logger.exception("Failed to parse ScheduleBuilder terms from HTML")
        raise ScheduleBuilderError("Failed to parse ScheduleBuilder terms") from exc

    terms: list[Term] = []
    for term_id, term_data in term_json.items():
        term_data["id"] = term_id
        terms.append(Term.model_validate(term_data))

    logger.debug(f"Parsed {len(terms)} terms")
    return terms


def generate_time_window_params() -> dict[str, int]:
    """Generate time-based parameters required for the class data API request."""
    t = math.floor(time.time() / 60) % 1000
    e = t % 3 + t % 39 + t % 42
    return {"t": int(t), "e": int(e)}


def get_day_abbr(day: str) -> str:
    """Convert numeric day representation (from HTML) to abbreviated day name."""
    mapping = {
        "1": "Mon",
        "2": "Tue",
        "3": "Wed",
        "4": "Thu",
        "5": "Fri",
        "6": "Sat",
        "7": "Sun",
    }
    return mapping.get(day, "Unk")


def build_time_string(
    timeblock_ids: list[str], timeblocks: dict[str, Tag], hour_12: bool = True
) -> str:
    """
    Construct a human-readable time string from timeblock data.

    Args:
        timeblock_ids: List of timeblock IDs associated with a section.
        timeblocks: Map of timeblock IDs to their HTML Tags.
        hour_12: Whether to use 12-hour format.

    Returns:
        str: Formatted time string (e.g., "Mon, Wed: 10:00 AM to 11:15 AM").
    """
    days_by_time: dict[str, list[str]] = {}

    for timeblock_id in timeblock_ids:
        if timeblock_id not in timeblocks:
            continue

        timeblock = timeblocks[timeblock_id]
        day_abbr = get_day_abbr(str(timeblock.attrs.get("day", "")))

        try:
            t1 = int(str(timeblock.attrs.get("t1", "0")))
            t2 = int(str(timeblock.attrs.get("t2", "0")))
        except ValueError:
            continue

        h1, m1 = divmod(t1, 60)
        h2, m2 = divmod(t2, 60)

        if hour_12:
            a1 = "AM" if h1 < 12 else "PM"
            h1 = h1 % 12 or 12
            a2 = "AM" if h2 < 12 else "PM"
            h2 = h2 % 12 or 12
            time_str = f"{h1:02d}:{m1:02d} {a1} to {h2:02d}:{m2:02d} {a2}"
        else:
            time_str = f"{h1:02d}:{m1:02d} to {h2:02d}:{m2:02d}"

        if time_str not in days_by_time:
            days_by_time[time_str] = []
        days_by_time[time_str].append(day_abbr)

    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Unk"]
    time_parts = []

    for time_str, days in days_by_time.items():
        # Dedup and sort days
        unique_days = sorted(
            list(set(days)), key=lambda d: day_order.index(d) if d in day_order else 999
        )
        time_parts.append(f"{', '.join(unique_days)}: {time_str}")

    return "\n".join(time_parts) if time_parts else "TBA"


def parse_college_data(response_json: list[dict[str, Any]]) -> dict[str, str]:
    """Parse college data from the search API response."""
    return {
        course["cnKey"]: course["va"] for course in response_json if "cnKey" in course
    }


def parse_enrollment_data(response_json: dict[str, Any]) -> set[str]:
    """Parse enrollment data to return a set of enrolled course keys."""
    return {
        course.get("cnKey", "")
        for course in response_json.get("cnfs", [])
        if course.get("cnKey")
    }


def parse_class_data_html(
    html_content: str,
    term_name: str,
    term_id: str,
    course_codes: list[str],
    enrolled_courses: set[str],
) -> list[ClassSectionData]:
    """
    Parse the class data HTML and return structured section data.

    Args:
        html_content: The HTML response text.
        term_name: Name of the term (e.g., "Spring 2024").
        term_id: ID of the term.
        course_codes: List of course codes to filter/look for. If None, return all.
        enrolled_courses: Set of courses the user is already enrolled in.

    Returns:
        list[ClassSectionData]: Parsed section data.
    """
    soup = bs4.BeautifulSoup(html_content, "html.parser")
    all_timeblocks = soup.find_all("timeblock")
    timeblocks_map = {
        str(tb.attrs.get("id")): tb for tb in all_timeblocks if tb.attrs.get("id")
    }

    results = []

    for course_section in soup.find_all("block"):
        section_code = str(course_section.attrs.get("key"))
        if section_code in course_codes or course_codes is None:
            parent_course = course_section.find_parent("course")
            campus_tag = (
                parent_course.parent.find("campus")
                if parent_course and parent_course.parent
                else None
            )
            college = str(campus_tag.attrs.get("v", "N/A")) if campus_tag else "N/A"
            course_number = (
                str(parent_course.attrs.get("key", "N/A")) if parent_course else "N/A"
            )

            # Extract selection key and VA
            selection_block = course_section.find_parent("selection")
            selection_key = (
                str(selection_block.attrs.get("key", "N/A"))
                if selection_block
                else "N/A"
            )
            selection_va = (
                str(selection_block.attrs.get("va", "N/A"))
                if selection_block
                else "N/A"
            )

            timeblock_ids = str(course_section.attrs.get("timeblockids", "")).split(",")
            valid_timeblock_ids = [tid for tid in timeblock_ids if tid]

            try:
                waitlist_cap = int(str(course_section.attrs.get("wc", "0")))
                waitlist_students = int(str(course_section.attrs.get("ws", "0")))
                max_enrollment = int(str(course_section.attrs.get("me", "0")))
                open_seats_val = int(str(course_section.attrs.get("os", "0")))

                waitlist_available = waitlist_cap - waitlist_students
                seats_available = open_seats_val
                is_open = waitlist_students > 0 or seats_available > 0
            except ValueError:
                logger.warning(
                    f"Could not parse seat/waitlist numbers for section {section_code}"
                )
                waitlist_str = "Err/Err"
                seats_str = "Err/Err"
                available = -1
            else:
                waitlist_str = f"{waitlist_available}/{waitlist_cap}"
                seats_str = f"{max_enrollment - seats_available}/{max_enrollment}"
                available = 1 if is_open else 0

            # Determine enrollment status based on the pre-fetched set
            enrolled = course_number in enrolled_courses

            class_data = ClassSectionData(
                course_number=course_number,
                course_code=section_code,
                term=term_name,
                term_id=term_id,
                college=college,
                instructor=str(course_section.attrs.get("teacher", "N/A")),
                time=build_time_string(valid_timeblock_ids, timeblocks_map),
                waitlist=waitlist_str,
                seats=seats_str,
                available=available,
                enrolled=enrolled,
                section_key=selection_key,
                section_va=selection_va,
            )

            results.append(class_data)

    return results


def parse_search_results(xml_content: str, term: str, college: str) -> tuple[int, list[SearchResult]]:
    """
    Parse the search results XML and return structured section data.

    Args:
        xml_content: The XML response text.

    Returns:
        list[SearchResult]: Parsed section data.
    """
    soup = bs4.BeautifulSoup(xml_content, "xml")
    results = []
    total_results = int(soup.add_suggest.contents[0].text) if soup.add_suggest else 0
    
    for item in soup.find('results').find_all('rs'):
        reason = item.get('reason')

        # Only accept results that are course codes and numbers
        if reason != "CODE_NUMBER" and reason != "CLASS_NUMBER":
            continue

        info = item.get('info')
        course_number = item.text
        results.append(SearchResult(info=info, course_number=course_number, college=college, term=term))
    
    return (total_results, results)