from enum import IntEnum

from pydantic import BaseModel, Field


class WhoAmI(BaseModel):
    """User profile information from Brightspace."""

    identifier: str = Field(alias="Identifier")
    first_name: str = Field(alias="FirstName")
    last_name: str = Field(alias="LastName")
    pronouns: str | None = Field(alias="Pronouns", default=None)
    unique_name: str = Field(alias="UniqueName")
    profile_identifier: str = Field(alias="ProfileIdentifier")


class OrgUnitType(IntEnum):
    Organization = 1
    CourseOffering = 3
    Group = 4
    College = 103


class OrgUnitTypeInfo(BaseModel):
    id: OrgUnitType = Field(alias="Id")
    name: str = Field(alias="Name")


class OrgUnitInfo(BaseModel):
    id: int = Field(alias="Id")
    type_info: OrgUnitTypeInfo = Field(alias="Type")
    name: str = Field(alias="Name")
    code: str = Field(alias="Code")
    url: str = Field(alias="HomeUrl")


class EnrollmentAccess(BaseModel):
    is_active: bool = Field(alias="IsActive")
    can_access: bool = Field(alias="CanAccess")
    start_date: str | None = Field(alias="StartDate")
    end_date: str | None = Field(alias="EndDate")
    last_accessed: str | None = Field(alias="LastAccessed")


class Enrollment(BaseModel):
    org_unit: OrgUnitInfo = Field(alias="OrgUnit")
    access: EnrollmentAccess = Field(alias="Access")


class GradeComment(BaseModel):
    text: str = Field(alias="Text")
    html: str = Field(alias="Html")


class Grade(BaseModel):
    id: int = Field(alias="GradeObjectIdentifier")
    points_numerator: float | None = Field(0.0, alias="PointsNumerator")
    points_denominator: float | None = Field(None, alias="PointsDenominator")
    grade_name: str = Field(alias="GradeObjectName")
    displayed_grade: str | None = Field(None, alias="DisplayedGrade")
    comments: GradeComment = Field(alias="Comments")


class RichText(BaseModel):
    text: str = Field(alias="Text")
    html: str = Field(alias="Html")


class NewsItem(BaseModel):
    id: int = Field(alias="Id")
    title: str = Field(alias="Title")
    body: RichText = Field(alias="Body")
    created_date: str = Field(alias="CreatedDate")
    modified_date: str = Field(alias="ModifiedDate")


class Attachment(BaseModel):
    file_id: int = Field(alias="FileId")
    file_name: str = Field(alias="FileName")
    size: int = Field(alias="Size")


class ActivityResource(BaseModel):
    id: int = Field(alias="Id")
    attachments: list[Attachment] = Field(default_factory=list, alias="Attachments")
    title: str = Field(alias="Title")
    body: RichText = Field(alias="Body")


class ActivityMetadata(BaseModel):
    date: str = Field(alias="Date")
    api_view_url: str = Field(alias="ApiViewUrl")
    web_view_url: str = Field(alias="WebViewUrl")


class ActivityFeedItem(BaseModel):
    resource: ActivityResource = Field(alias="Resource")
    type: str = Field(alias="Type")
    metadata: ActivityMetadata = Field(alias="Metadata")
