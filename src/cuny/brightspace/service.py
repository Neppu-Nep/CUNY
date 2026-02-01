import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from cuny.base import AsyncBaseService
from cuny.brightspace.models import (
    ActivityFeedItem,
    Enrollment,
    Grade,
    GradeComment,
    NewsItem,
    OrgUnitType,
    WhoAmI
)
from cuny.constants import BRIGHTSPACE

logger = logging.getLogger(__name__)


class AsyncBrightspaceService(AsyncBaseService):
    """
    Asynchronous service for interacting with CUNY Brightspace (D2L).
    """

    def response_indicates_auth_failure(self, response: httpx.Response) -> bool:
        """Check for 401/403 status codes."""
        return response.status_code in (401, 403)

    async def refresh_service_session(self) -> None:
        """Refresh the Brightspace access token via the main client auth."""
        await self.client.auth.refresh_brightspace_session()

    def _inject_auth_header(self, kwargs: dict[str, Any]) -> None:
        """Inject the Authorization header into the request kwargs."""
        headers = kwargs.get("headers", {})
        headers["Authorization"] = f"Bearer {self.client.auth.brightspace_token}"
        kwargs["headers"] = headers

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        """Execute a GET request with the Brightspace bearer token."""
        self._inject_auth_header(kwargs)
        return await super().get(url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        """Execute a POST request with the Brightspace bearer token."""
        self._inject_auth_header(kwargs)
        return await super().post(url, **kwargs)

    async def whoami(self) -> WhoAmI:
        """Retrieve the current user's profile information."""
        response = await self.get(BRIGHTSPACE.WHOAMI_URL)
        return WhoAmI.model_validate(response.json())

    async def get_my_enrollments(
        self, org_type_id: OrgUnitType = OrgUnitType.CourseOffering
    ) -> list["Enrollment"]:
        """Retrieve the current user's enrollments."""
        response = await self.get(BRIGHTSPACE.MY_ENROLLMENTS_URL)
        data = response.json()

        return [
            Enrollment.model_validate(item)
            for item in data["Items"]
            if item["OrgUnit"]["Type"]["Id"] == org_type_id.value
        ]

    async def get_course_grades(self, org_unit_id: int) -> list["Grade"]:
        """
        Retrieve grades for a specific course/org unit.

        Args:
            org_unit_id: The ID of the course/org unit.
        """
        all_grades_url = BRIGHTSPACE.ALL_GRADES_URL_TEMPLATE.format(
            org_unit_id=org_unit_id
        )
        all_grades_response = await self.get(all_grades_url)
        all_grades_data = all_grades_response.json()

        my_grades_url = BRIGHTSPACE.MY_GRADES_URL_TEMPLATE.format(
            org_unit_id=org_unit_id
        )
        my_grades_response = await self.get(my_grades_url)
        my_grades_data = my_grades_response.json()

        # Parse initial grades
        my_grades = [Grade.model_validate(g) for g in my_grades_data]
        existing_ids = {g.id for g in my_grades}

        # Add missing grades (Assume 0 points)
        for grade_info in all_grades_data:
            if grade_info["Id"] not in existing_ids:
                my_grades.append(
                    Grade(
                        GradeObjectIdentifier=grade_info["Id"],
                        GradeObjectName=grade_info["Name"],
                        PointsNumerator=0.0,
                        PointsDenominator=grade_info["MaxPoints"],
                        DisplayedGrade=None,
                        Comments=GradeComment(
                            Text="",
                            Html="",
                        ),
                    )
                )

        return my_grades

    async def get_course_news(self, org_unit_id: int) -> list["NewsItem"]:
        """
        Retrieve news/announcements for a specific course/org unit.

        Args:
            org_unit_id: The ID of the course/org unit.
        """
        url = BRIGHTSPACE.COURSE_NEWS_URL_TEMPLATE.format(org_unit_id=org_unit_id)
        response = await self.get(url)
        return [NewsItem.model_validate(item) for item in response.json()]

    async def get_activity_feed(
        self, since: datetime, until: datetime
    ) -> list["ActivityFeedItem"]:
        """
        Retrieve the activity feed for the user within a date range.

        Args:
            since: Start datetime.
            until: End datetime.

        Returns:
            list[ActivityFeedItem]: List of activity feed items.
        """
        def format_dt(dt: datetime) -> str:
            # Convert to UTC if timezone info is present
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

        params = {
            "since": format_dt(since),
            "until": format_dt(until),
        }

        response = await self.get(BRIGHTSPACE.ACTIVITY_FEED_URL, params=params)
        return [ActivityFeedItem.model_validate(item) for item in response.json()]
