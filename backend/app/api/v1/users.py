from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.models.student_profile import StudentProfile
from app.services import learner_service as learners
from app.schemas.user import (
    UserResponse,
    UserNameUpdate,
    StudentProfileUpdate,
    StudentProfileResponse,
    StudentProfileCompletion,
)

router = APIRouter(prefix="/users", tags=["Users"])


@contextmanager
def profile_transaction(db, user_id):
    # Auth has already begun a transaction. Lock the owner even if no profile
    # exists, so creation, editing, deletion and completion serialize per user.
    try:
        db.query(User).filter(User.id == user_id).with_for_update().one()
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Student profile already exists") from None
        raise
    except Exception:
        db.rollback()
        raise


def load_profile(db, user_id, required=True):
    profile = db.query(StudentProfile).filter(
        StudentProfile.user_id == user_id
    ).populate_existing().first()
    if profile is None and required:
        raise HTTPException(404, "Student profile not found")
    return profile


TYPED_REQUIREMENTS = {
    "college": (("institution", "Institution"), ("qualification", "Course or degree"),
                ("field_of_study", "Department or branch"), ("current_year", "Current year")),
    "school": (("grade_level", "Class or grade"),),
    "self": (),
}


def typed_completion_errors(profile):
    """Learner-category rules. Academic details are required only for college learners."""
    errors = []

    def missing(field, label):
        errors.append({"loc": ["body", field], "msg": f"{label} is required", "type": "missing"})

    for field, label in (("age_band", "Age range"), ("preferred_language", "Preferred language"),
                         ("learning_goal", "Learning goal")):
        if not getattr(profile, field):
            missing(field, label)
    if not profile.learning_interests:
        missing("learning_interests", "At least one interest or skill")
    for field, label in TYPED_REQUIREMENTS[profile.learner_type]:
        if not getattr(profile, field):
            missing(field, label)
    return errors


def completion_errors(profile):
    if profile.learner_type:
        return typed_completion_errors(profile)
    data = {name: getattr(profile, name) for name in StudentProfileUpdate.model_fields}
    try:
        StudentProfileCompletion.model_validate(data)
    except ValidationError as exc:
        return [
            {"loc": ["body", *e["loc"]], "msg": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
    return []


def save_fields(profile, data):
    for field, value in data.items():
        setattr(profile, field, value)
    learners.sync_guardian_status(profile)
    if profile.onboarding_status == "completed" and not completion_errors(profile):
        return
    profile.onboarding_status = "in_progress"
    profile.profile_completed_at = None


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_my_name(
    payload: UserNameUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        current_user.full_name = payload.full_name
    db.refresh(current_user)
    return current_user


@router.get("/me/profile", response_model=StudentProfileResponse)
def get_student_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(
        StudentProfile.user_id == current_user.id
    ).first()

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found",
        )

    return profile



@router.put("/me/profile", response_model=StudentProfileResponse)
def update_student_profile(
    payload: StudentProfileUpdate,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        profile = load_profile(db, current_user.id)
        save_fields(profile, payload.model_dump())
    db.refresh(profile)
    return profile


@router.post("/me/profile", response_model=StudentProfileResponse, status_code=201)
def create_student_profile(
    payload: StudentProfileUpdate,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        if load_profile(db, current_user.id, required=False) is not None:
            raise HTTPException(409, "Student profile already exists")
        profile = StudentProfile(user_id=current_user.id, **payload.model_dump(exclude_unset=True))
        learners.sync_guardian_status(profile)
        db.add(profile)
    db.refresh(profile)
    return profile


@router.patch("/me/profile", response_model=StudentProfileResponse)
def partial_update_student_profile(
    payload: StudentProfileUpdate,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        profile = load_profile(db, current_user.id)
        data = payload.model_dump(exclude_unset=True)
        if data:  # Empty PATCH remains a no-op.
            save_fields(profile, data)
    db.refresh(profile)
    return profile


@router.put("/me/profile/draft", response_model=StudentProfileResponse)
def save_student_profile_draft(
    payload: StudentProfileUpdate, response: Response,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        profile = load_profile(db, current_user.id, required=False)
        if profile is None:
            profile = StudentProfile(user_id=current_user.id, onboarding_status="not_started")
            db.add(profile)
            response.status_code = status.HTTP_201_CREATED
        save_fields(profile, payload.model_dump(exclude_unset=True))
    db.refresh(profile)
    return profile


@router.post("/me/profile/complete", response_model=StudentProfileResponse)
def complete_student_profile(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        profile = load_profile(db, current_user.id)
        errors = completion_errors(profile)
        if errors:
            raise HTTPException(422, detail=errors)
        if profile.onboarding_status != "completed" or profile.profile_completed_at is None:
            profile.onboarding_status = "completed"
            profile.profile_completed_at = datetime.now(timezone.utc)
    db.refresh(profile)
    return profile


@router.delete("/me/profile", status_code=204)
def delete_student_profile(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    with profile_transaction(db, current_user.id):
        db.delete(load_profile(db, current_user.id))
    return None
