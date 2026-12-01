"""Structural validation for academic imports.

These schemas enforce shape, types and size limits (unknown columns, oversized strings, too many
rows -> HTTP 422). Field values stay permissive on purpose: semantic rules (unknown student, score
range, dates, duplicates, conflicts) are checked per row by `academic_service.import_records`, which
returns a row-by-row report instead of failing the whole request on the first problem.
"""
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr

MAX_SUBJECTS, MAX_ROWS = 500, 5000
MAX_IMPORT_BYTES = 5 * 1024 * 1024

Number = StrictInt | StrictFloat | StrictStr


class Row(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, str_max_length=200)


class SubjectRow(Row):
    code: StrictStr | None = Field(default=None, max_length=40)
    name: StrictStr | None = Field(default=None, max_length=200)
    programme: StrictStr | None = Field(default=None, max_length=200)
    semester: StrictInt | StrictStr | None = Field(default=None)


class MarkRow(Row):
    student_email: StrictStr | None = Field(default=None, max_length=255)
    subject_code: StrictStr | None = Field(default=None, max_length=40)
    assessment_name: StrictStr | None = Field(default=None, max_length=200)
    assessment_type: StrictStr | None = Field(default=None, max_length=30)
    score: Number | None = Field(default=None)
    max_score: Number | None = Field(default=None)
    assessed_on: StrictStr | None = Field(default=None, max_length=32)


class AttendanceRow(Row):
    student_email: StrictStr | None = Field(default=None, max_length=255)
    subject_code: StrictStr | None = Field(default=None, max_length=40)
    period_start: StrictStr | None = Field(default=None, max_length=32)
    period_end: StrictStr | None = Field(default=None, max_length=32)
    sessions_held: StrictInt | StrictStr | None = Field(default=None)
    sessions_attended: StrictInt | StrictStr | None = Field(default=None)


class EnrolmentRow(Row):
    student_email: StrictStr | None = Field(default=None, max_length=255)
    subject_code: StrictStr | None = Field(default=None, max_length=40)
    term: StrictStr | None = Field(default=None, max_length=60)


class ImportWrite(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    dry_run: bool = True
    source_reference: str | None = Field(default=None, max_length=200)
    subjects: list[SubjectRow] = Field(default_factory=list, max_length=MAX_SUBJECTS)
    marks: list[MarkRow] = Field(default_factory=list, max_length=MAX_ROWS)
    attendance: list[AttendanceRow] = Field(default_factory=list, max_length=MAX_ROWS)
    enrolments: list[EnrolmentRow] = Field(default_factory=list, max_length=MAX_ROWS)
