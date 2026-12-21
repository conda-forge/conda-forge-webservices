import os
import uuid

import github
from conda_forge_webservices.commands import (
    add_bot_automerge,
    remove_bot_automerge,
    _get_yaml_parser,
)
from flaky import flaky

TEST_BASE_BRANCH = "automerge-live-test-base-branch"
TEST_HEAD_BRANCH = f"automerge-live-test-head-branch-h{uuid.uuid4().hex[:6]}"
DEBUG = False

WAIT_TIME = 720  # seconds


@flaky
def test_live_add_automerge(skip_if_no_tokens):
    gh = github.Github(auth=github.Auth.Token(os.environ["GH_TOKEN"]))
    gh_repo = gh.get_repo("conda-forge/cf-autotick-bot-test-package-feedstock")
    pr_gh_repo = gh.get_repo("conda-forge-admin/cf-autotick-bot-test-package-feedstock")

    del_branch = f"test-add-bot-automerge-h{uuid.uuid4().hex[:6]}"
    add_branch = f"test-add-bot-automerge-h{uuid.uuid4().hex[:6]}"

    try:
        assert remove_bot_automerge(
            gh_repo=gh_repo,
            pr_gh_repo=pr_gh_repo,
            branch=del_branch,
            gh=gh,
        )

        yaml = _get_yaml_parser()
        cfg = yaml.load(
            pr_gh_repo.get_contents(
                "conda-forge.yml", ref=del_branch
            ).decoded_content.decode("utf-8")
        )

        bot = cfg.get("bot", {})
        assert "automerge" not in bot

        assert add_bot_automerge(
            gh_repo=gh_repo,
            pr_gh_repo=pr_gh_repo,
            branch=add_branch,
            gh=gh,
        )

        yaml = _get_yaml_parser()
        cfg = yaml.load(
            pr_gh_repo.get_contents(
                "conda-forge.yml", ref=add_branch
            ).decoded_content.decode("utf-8")
        )

        assert cfg.get("bot", {}).get("automerge")
    finally:
        if not DEBUG:
            for branch in [del_branch, add_branch]:
                try:
                    ref = pr_gh_repo.get_git_ref(f"heads/{branch}")
                    ref.delete()
                except Exception:
                    pass
