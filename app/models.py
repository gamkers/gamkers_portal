from app.auth.models import Invitation, PasswordReset, RolePermission, User
from app.challenges.models import Challenge, ChallengeFeedback, ChallengeParticipant
from app.certificates.models import CertificateBatch, CertificateRecord, CertificateUpload
from app.extensions import db, login_manager
from app.forms.models import Form, Submission
from app.organization.models import Organization
from app.team_profiles.models import TeamProfile, TeamProfileToken
from app.utils import utcnow


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


__all__ = [
    "CertificateBatch",
    "Challenge",
    "ChallengeFeedback",
    "ChallengeParticipant",
    "CertificateRecord",
    "CertificateUpload",
    "Form",
    "Invitation",
    "Organization",
    "PasswordReset",
    "RolePermission",
    "Submission",
    "TeamProfile",
    "TeamProfileToken",
    "User",
    "utcnow",
]
