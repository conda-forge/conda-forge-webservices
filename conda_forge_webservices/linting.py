import logging
from typing import TypedDict

from conda_forge_webservices.tokens import get_gh_client
from conda_forge_webservices.utils import (
    log_title_and_message_at_level,
)
from ._version import __version__

LOGGER = logging.getLogger("conda_forge_webservices.linting")
SKIP_MSGS = [
    "[ci skip]",
    "[skip ci]",
    "[lint skip]",
    "[skip lint]",
]


class LintInfo(TypedDict):
    message: str
    status: str
    sha: str


def lint_via_github_actions(
    full_name: str, pr_num: int, sha: str | None = None
) -> bool:
    gh = get_gh_client()
    repo = gh.get_repo(full_name)
    repo_owner, repo_name = full_name.split("/")
    pr = repo.get_pull(pr_num)
    sha_to_use = sha or pr.head.sha
    commit = gh.get_repo(pr.head.repo.full_name).get_git_commit(sha_to_use)
    commit_msg = commit.message

    should_skip = any([msg in commit_msg for msg in SKIP_MSGS])
    # the sha is only not None if a PR is in a merge queue
    # we never skip linting in the merge queue
    if should_skip and sha is None:
        return False

    ref = __version__.replace("+", ".")
    workflow = gh.get_repo("conda-forge/conda-forge-webservices").get_workflow(
        "webservices-workflow-dispatch.yml"
    )
    running = workflow.create_dispatch(
        ref=ref,
        inputs={
            "task": "lint",
            "repo": repo_name,
            "pr_number": str(pr_num),
            "container_tag": ref,
            "sha": sha_to_use,
            "merge_queue": "true" if sha is not None else "false",
        },
        return_run_details=True,
    )

    if running:
        msg = f"linting job dispatched: {running.html_url}"
        retval = True
        target_url = running.html_url
        _set_pr_status(
            repo_owner, repo_name, sha_to_use, "pending", target_url=target_url
        )
    else:
        retval = False
        msg = "linting job dispatch failed"

    log_title_and_message_at_level(
        level="info",
        title=f"linting: {full_name}#{pr_num}",
        msg=msg,
    )

    return retval


def _set_pr_status(
    owner: str, repo_name: str, sha: str, status: str, target_url: str | None = None
):
    if target_url is not None:
        kwargs = {"target_url": target_url}
    else:
        kwargs = {}

    gh = get_gh_client()
    user = gh.get_user(owner)
    repo = user.get_repo(repo_name)
    commit = repo.get_commit(sha)
    commit.create_status(
        status,
        description="Linting in progress...",
        context="conda-forge-linter",
        **kwargs,
    )
