from pydantic import BaseModel, ConfigDict, Field


class Term(BaseModel):
    """A Schedule Builder term."""

    id: str
    name: str = Field(default="Unknown Term")
    enrollable: bool = False


class ClassSectionData(BaseModel):
    """Section data for a class."""

    course_number: str
    course_code: str
    term: str
    term_id: str = Field(default="N/A", description="The term ID (e.g., 3202610)")
    college: str
    instructor: str
    time: str
    waitlist: str
    seats: str
    available: int
    enrolled: bool

    # Internal keys for enrollment actions
    section_key: str = Field(
        default="N/A", description="The selection key for enrollment"
    )
    section_va: str = Field(
        default="N/A", description="The selection VA for enrollment"
    )

    model_config = ConfigDict(populate_by_name=True)


class ClassAction(BaseModel):
    """An action to perform on a class (enroll, drop, etc)."""

    class_key: str
    class_va: str
    state_from: str
    state_to: str


class SearchResult(BaseModel):
    """Search result for a class."""
    info: str
    course_number: str
    college: str
    term: str
