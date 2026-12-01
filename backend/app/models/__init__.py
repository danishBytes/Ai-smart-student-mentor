from app.models.user import User
from app.models.role import Role
from app.models.email_verification import EmailVerification
from app.models.refresh_session import RefreshSession
from app.models.password_reset import PasswordReset
from app.models.student_profile import StudentProfile
from app.models.intelligence import Skill, CareerRole, CareerSkillRequirement, Assessment, AssessmentQuestion, AssessmentAttempt, AssessmentResponse, StudentSkillEvidence
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.mentor import KnowledgeDocument, KnowledgeChunk, Conversation, Message, MentorRequest
from app.models.learning_progress import LearningRoadmap, LearningMilestone, ResourceProgress
from app.models.campus import AcademicSubject, AcademicMark, AttendanceRecord, AcademicEnrolment, ConsentRecord, AuditEvent, RoadmapShareLink, MentorReferral
from app.models.organization import InstitutionSettings, Department, FacultyDepartment, KioskDevice
from app.models.learner import AcademicDocument, ContactMessage
from app.models.skill_practice import SkillPracticeEvidence
