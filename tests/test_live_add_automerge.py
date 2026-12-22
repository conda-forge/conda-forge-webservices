import os
import uuid

import github
from conda_forge_webservices.commands import (
    add_bot_automerge,
    remove_bot_automerge,
    _get_yaml_parser,
    make_admin_feedstock_branch_via_api,
)
from flaky import flaky

DEBUG = False


@flaky
def test_live_add_automerge(skip_if_no_tokens):
    gh = github.Github(auth=github.Auth.Token(os.environ["GH_TOKEN"]))
    gh_repo = gh.get_repo("conda-forge/cf-autotick-bot-test-package-feedstock")
    pr_gh_repo = gh.get_repo("conda-forge-admin/cf-autotick-bot-test-package-feedstock")

    del_branch = f"test-add-bot-automerge-h{uuid.uuid4().hex[:6]}"
    add_branch = f"test-add-bot-automerge-h{uuid.uuid4().hex[:6]}"

    make_admin_feedstock_branch_via_api(
        gh, "conda-forge", "cf-autotick-bot-test-package-feedstock", "main", del_branch
    )
    make_admin_feedstock_branch_via_api(
        gh, "conda-forge", "cf-autotick-bot-test-package-feedstock", "main", add_branch
    )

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

        assert not add_bot_automerge(
            gh_repo=gh_repo,
            pr_gh_repo=pr_gh_repo,
            branch=add_branch,
            gh=gh,
        )
    finally:
        if not DEBUG:
            for branch in [del_branch, add_branch]:
                try:
                    ref = pr_gh_repo.get_git_ref(f"heads/{branch}")
                    ref.delete()
                except Exception:
                    pass
