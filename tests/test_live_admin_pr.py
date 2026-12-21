"""Live test of the pull request plumbing shared by the admin commands.

The unit tests mock Repo and get_gh_client, so nothing else covers the fork,
clone, branch, push and pull request creation against a real feedstock.
"""

import os
import uuid

import github
from flaky import flaky

from conda_forge_webservices.commands import (
    open_admin_pr,
)
from conda_forge_webservices.commands import (
    make_admin_feedstock_branch_via_api,
    make_rerender_dummy_commit_via_api,
)

REPO_OWNER = "conda-forge"
REPO_NAME = "cf-autotick-bot-test-package-feedstock"
REPO = f"{REPO_OWNER}/{REPO_NAME}"

# the feedstock builds on every push, so keep this off its CI
SKIP_CI = "[ci skip] [skip ci] [cf admin skip] ***NO_CI***"


@flaky
def test_live_admin_pr(skip_if_no_tokens):
    gh = github.Github(auth=github.Auth.Token(os.environ["GH_TOKEN"]))
    repo = gh.get_repo(REPO)
    default_branch = repo.default_branch
    branch = f"conda_forge_admin_live_test_{uuid.uuid4().hex[:8]}"

    pr = None
    forked_user = None
    work_dir = None
    try:
        forked_user_gh_repo, forked_user = make_admin_feedstock_branch_via_api(
            gh, REPO_OWNER, REPO_NAME, default_branch, branch
        )

        make_rerender_dummy_commit_via_api(forked_user_gh_repo, branch)

        # the clone is removed when the context manager exits, so the push
        # this does has to happen inside it
        pr = open_admin_pr(
            repo,
            None,
            forked_user,
            branch,
            base=default_branch,
            title=f"{SKIP_CI} live test of the admin pull request plumbing",
            body=("Opened by the conda-forge-webservices live tests. Safe to close."),
            draft=True,
            push_branch_to_origin=True,
        )

        assert not os.path.exists(work_dir)

        assert pr.state == "open"
        assert pr.draft
        assert pr.base.ref == default_branch
        assert pr.head.label == f"{forked_user}:{branch}"
    finally:
        if pr is not None:
            pr.edit(state="closed")
        if forked_user is not None:
            try:
                fork = gh.get_repo(f"{forked_user}/{REPO_NAME}")
                fork.get_git_ref(f"heads/{branch}").delete()
            except github.GithubException:
                pass
