import logging

import httpx

from cuny.base import AsyncBaseService
from cuny.constants import SCHEDULE_BUILDER
from cuny.schedulebuilder.models import (
    ClassAction,
    ClassSectionData,
    SearchResult,
    Term
)
from cuny.schedulebuilder.utils import (
    generate_time_window_params,
    parse_class_data_html,
    parse_college_data,
    parse_enrollment_data,
    parse_search_results,
    parse_terms
)

logger = logging.getLogger(__name__)


class AsyncScheduleBuilderService(AsyncBaseService):
    """
    Asynchronous service for interacting with CUNY Schedule Builder.
    """

    def response_indicates_auth_failure(self, response: httpx.Response) -> bool:
        if (
            "Oops, you must log into this application before loading that link."
            in response.text
        ):
            return True
        return False

    async def refresh_service_session(self) -> None:
        await self.client.auth.refresh_schedule_builder_session()

    async def get_terms(self) -> list[Term]:
        """Fetch all available terms."""
        resp = await self.get(SCHEDULE_BUILDER.PAGE_URL)
        return parse_terms(resp.text)

    async def get_colleges(self, term: str, course_names: list[str]) -> dict[str, str]:
        """Fetch college data for specified courses."""
        logging.debug(f"Fetching colleges for courses: {course_names}")
        data = {"term": term, "itemnames": ",".join(course_names)}
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        response = await self.post(
            SCHEDULE_BUILDER.SEARCH_URL, data=data, headers=headers
        )
        return parse_college_data(response.json())

    async def get_enrollment_status(self, term: str) -> set[str]:
        """Fetch enrollment status for a term, returning a set of enrolled course keys."""
        logging.debug(f"Fetching enrollment status for term {term}...")
        response = await self.get(
            SCHEDULE_BUILDER.ENROLLMENT_STATE_URL, params={"term": term}
        )
        return parse_enrollment_data(response.json())

    async def change_enrollment_state(
        self, term: str, actions: list[ClassAction]
    ) -> bool:
        """
        Change the enrollment state for one or more classes.

        Args:
            term: The term ID.
            actions: List of enrollment actions to perform.

        Returns:
            bool: True if actions were successful.
        """
        if not actions:
            return False

        logger.info(
            f"Attempting to change enrollment state for {len(actions)} classes in term {term}"
        )

        # 1. Check/Validate enrollment options
        first = actions[0]
        resp = await self.get(
            SCHEDULE_BUILDER.ENROLL_OPTIONS_URL,
            params={
                "statea": first.state_from,
                "keya": first.class_key,
                "stateb": first.state_to,
                "keyb": first.class_key,
            },
        )

        if "You do not have a valid enrollment appointment at this time." in resp.text:
            logger.warning("No valid enrollment appointment detected.")
            return False

        # 2. Perform the enrollment action
        params = {"schoolTermId": term}
        for idx, action in enumerate(actions):
            params[f"statea{idx}"] = action.state_from
            params[f"keya{idx}"] = action.class_key
            params[f"vaa{idx}"] = action.class_va
            params[f"stateb{idx}"] = action.state_to
            params[f"keyb{idx}"] = action.class_key
            params[f"vab{idx}"] = action.class_va
            params[f"stateb{idx}"] = action.state_to
            params[f"keyb{idx}"] = action.class_key
            params[f"vab{idx}"] = action.class_va

        resp = await self.get(SCHEDULE_BUILDER.PERFORM_ACTION_URL, params=params)
        success = resp.status_code == 200 and "Failed" not in resp.text

        if success:
            logger.info("Enrollment action reported success.")
        else:
            logger.error(f"Enrollment action failed: {resp.text[:200]}")

        return success

    async def enroll(
        self, classes: list[ClassSectionData], from_cart: bool = False
    ) -> bool:
        """Enroll in classes."""
        if not classes:
            return False
        state_from = "C" if from_cart else "T"
        actions = [
            ClassAction(
                class_key=c.section_key,
                class_va=c.section_va,
                state_from=state_from,
                state_to="E",
            )
            for c in classes
        ]
        return await self.change_enrollment_state(classes[0].term_id, actions)

    async def add_to_cart(self, classes: list[ClassSectionData]) -> bool:
        """Add classes to cart."""
        if not classes:
            return False
        actions = [
            ClassAction(
                class_key=c.section_key,
                class_va=c.section_va,
                state_from="T",
                state_to="C",
            )
            for c in classes
        ]
        return await self.change_enrollment_state(classes[0].term_id, actions)

    async def remove_from_cart(self, classes: list[ClassSectionData]) -> bool:
        """Remove classes from cart."""
        if not classes:
            return False
        actions = [
            ClassAction(
                class_key=c.section_key,
                class_va=c.section_va,
                state_from="C",
                state_to="G",
            )
            for c in classes
        ]
        return await self.change_enrollment_state(classes[0].term_id, actions)

    async def drop(self, classes: list[ClassSectionData]) -> bool:
        """Drop classes."""
        if not classes:
            return False
        actions = [
            ClassAction(
                class_key=c.section_key,
                class_va=c.section_va,
                state_from="E",
                state_to="T",
            )
            for c in classes
        ]
        return await self.change_enrollment_state(classes[0].term_id, actions)

    async def get_courses_data(
        self, term: str, course_names: list[str], course_codes: list[str]
    ) -> list[ClassSectionData]:
        """Fetch class section data for specified courses in a given term."""
        logging.debug(
            f"Getting class data for courses {course_names} (sections {course_codes}) in term {term}..."
        )

        parameters = {"term": term}
        parameters.update(generate_time_window_params())

        course_college_map = await self.get_colleges(term, course_names)
        if not course_college_map:
            logging.warning("No valid courses found for the specified term.")
            return []

        for index, course in enumerate(course_names):
            if course not in course_college_map:
                continue
            parameters[f"course_{index}_0"] = course
            parameters[f"va_{index}_0"] = course_college_map[course]

        response = await self.get(SCHEDULE_BUILDER.CLASS_DATA_URL, params=parameters)

        # Fetch terms map to resolve term name
        terms_list = await self.get_terms()
        terms_map = {t.id: t.name for t in terms_list}
        term_name = terms_map.get(term, "Unknown Term")

        # Fetch enrollment status once for the whole term
        enrolled_courses = await self.get_enrollment_status(term)

        return parse_class_data_html(
            html_content=response.text,
            term_name=term_name,
            term_id=term,
            course_codes=course_codes,
            enrolled_courses=enrolled_courses,
        )

    async def search_courses(
        self, term: str, college: str, search_term: str
    ) -> list[SearchResult]:
        """Search for courses."""
        logging.debug(
            f"Searching for courses {search_term} in term {term}..."
        )
        page_num = 0
        results = []
        while True:
            response = await self.get(
                SCHEDULE_BUILDER.SUGGESTION_URL,
                params={"term": term, "cams": college, "course_add": search_term, "page": page_num, "sco": 1, "sio": 1},
            )
            total_results, page_results = parse_search_results(response.text, term, college)
            results.extend(page_results)
            if len(results) < total_results:
                break
            page_num += 1
        return results
