"""
Module 4: Git Commit Checker.

Checks recent commits and deployment history to identify code changes related to
the error. Real implementation hits the GitHub REST API via PyGithub, using
GITHUB_TOKEN/GITHUB_REPO; without credentials configured (or if the API call fails)
it returns deterministic mock data so the rest of the pipeline keeps working.

"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Deployment

logger = logging.getLogger(__name__)

# How many recent commits to consider per GitHub API call.
_MAX_COMMITS = 10


def get_recent_deployments(db: Session, service_name: str, lookback_hours: int = 24) -> list[Deployment]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    cached = (
        db.query(Deployment)
        .filter(Deployment.service_name == service_name, Deployment.deployed_at >= cutoff)
        .order_by(Deployment.deployed_at.desc())
        .all()
    )
    if cached:
        return cached

    if settings.GITHUB_TOKEN and settings.GITHUB_REPO:
        fetched = _fetch_from_github(service_name, cutoff)
        if fetched:
            for d in fetched:
                db.add(d)
            db.commit()
            for d in fetched:
                db.refresh(d)
            return fetched
        # _fetch_from_github already logs the reason; an empty real result (no
        # commits in the window) is meaningfully different from "not configured",
        # so we return [] rather than masking it with mock data.
        return []

    return [_mock_deployment(service_name)]


def _fetch_from_github(service_name: str, since: datetime) -> list[Deployment]:
    """Returns [] on any failure (caller decides what that means) rather than
    raising, so a GitHub outage never breaks the incident pipeline."""
    try:
        from github import Github, Auth
    except ImportError:
        logger.warning("PyGithub not installed; falling back to mock git context.")
        return []

    try:
        auth = Auth.Token(settings.GITHUB_TOKEN)
        gh = Github(auth=auth)
        repo = gh.get_repo(settings.GITHUB_REPO)
        commits = repo.get_commits(since=since)

        deployments = []
        for commit in commits[:_MAX_COMMITS]:
            author_name = (
                commit.author.login if commit.author else
                (commit.commit.author.name if commit.commit and commit.commit.author else "unknown")
            )
            commit_date = (
                commit.commit.author.date if commit.commit and commit.commit.author
                else datetime.now(timezone.utc)
            )
            message = (commit.commit.message or "").splitlines()[0][:500] if commit.commit else ""

            deployments.append(Deployment(
                service_name=service_name,
                commit_sha=commit.sha,
                author=author_name,
                message=message,
                deployed_at=commit_date,
            ))
        return deployments

    except Exception as exc:  # noqa: BLE001 -- intentional outer safety net for any GitHub/network error
        logger.warning("GitHub API call failed for repo %s (%s); falling back to mock git context.",
                        settings.GITHUB_REPO, exc)
        return []


def _mock_deployment(service_name: str) -> Deployment:
    return Deployment(
        service_name=service_name,
        commit_sha="mock1234abcd",
        author="unknown",
        message="(mock) No GITHUB_TOKEN/GITHUB_REPO configured -- placeholder commit data",
        deployed_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
