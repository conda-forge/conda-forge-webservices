import os
import unittest.mock as mock
from pathlib import Path

from git import Repo
import github
import pytest
from requests.exceptions import RequestException

from conda_forge_webservices.commands import (
    ADD_USER,
    REMOVE_USER,
    dispatch_version_update,
    update_version,
    pr_detailed_comment as _pr_detailed_comment,
    issue_comment as _issue_comment,
    _find_reactable_comment,
    add_user,
    remove_user,
    make_admin_feedstock_branch_via_api,
)
from conda_forge_webservices.utils import github_retry


def pr_detailed_comment(
    comment,
    org_name="conda-forge",
    repo_name="python-feedstock",
    pr_repo=None,
    pr_owner="some-user",
    pr_branch="master",
    pr_num=1,
    comment_id=None,
    review_id=None,
):
    if pr_repo is None:
        pr_repo = repo_name
    return _pr_detailed_comment(
        org_name,
        repo_name,
        pr_owner,
        pr_repo,
        pr_branch,
        pr_num,
        comment,
        comment_id,
        review_id,
    )


def issue_comment(
    title,
    comment,
    issue_num=1,
    org_name="conda-forge",
    repo_name="python-feedstock",
    comment_id=None,
):
    return _issue_comment(org_name, repo_name, issue_num, title, comment, comment_id)


@pytest.fixture
def set_dummy_gh_token():
    if "GH_TOKEN" not in os.environ:
        os.environ["GH_TOKEN"] = "fake"  # github access is mocked anyway
        kill_token = True
    else:
        kill_token = False

    yield

    if kill_token:
        del os.environ["GH_TOKEN"]


@pytest.mark.parametrize(
    "command,on_sr,should,should_not",
    [
        (
            "rerender",
            False,
            [
                "@conda-forge-admin, please rerender",
                "@conda-forge-admin, rerender",
                "@conda-forge-admin, re-render",
                "@conda-forge-admin, please re-render",
                "@conda-forge-admin: PLEASE RERENDER",
                "@conda-forge-admin: RERENDER",
                "something something. @conda-forge-admin: please re-render",
                "something something. @conda-forge-admin: re-render",
            ],
            [
                "@conda-forge admin is pretty cool. please rerender for me?",
                "@conda-forge admin is pretty cool. rerender for me?",
                "@conda-forge-admin, go ahead and rerender for me",
                "please re-render, @conda-forge-admin",
                "re-render, @conda-forge-admin",
                "@conda-forge-linter, please lint",
                "@conda-forge-linter, lint",
            ],
        ),
        (
            "make_noarch",
            False,
            [
                "@conda-forge-admin, please add noarch python",
                "@conda-forge-admin, add noarch python",
                (
                    "@conda-forge-linter, please lint, and @conda-forge-admin, "
                    "please make `noarch: python`"
                ),
                (
                    "@conda-forge-linter, lint, and @conda-forge-admin, make "
                    "`noarch: python`"
                ),
                "@CONDA-FORGE-ADMIN please add `noarch python`",
                "@CONDA-FORGE-ADMIN add `noarch python`",
                "hey @conda-forge-admin : please make noarch: python",
                "hey @conda-forge-admin : make noarch: python",
            ],
            [
                "@conda-forge-linter, please lint",
                "@conda-forge-linter, lint",
                "sure wish @conda-forge-admin would please add noarch python",
                "sure wish @conda-forge-admin would add noarch python",
            ],
        ),
        (
            "relint",
            True,
            [
                "@conda-forge-admin, please lint",
                "@conda-forge-admin, lint",
                "@CONDA-FORGE-LINTER, please relint",
                "@CONDA-FORGE-LINTER, relint",
                "hey @conda-forge-linter please re-lint!",
                "hey @conda-forge-linter re-lint!",
            ],
            [
                "@conda-forge-admin should probably lint again",
            ],
        ),
        (
            "add_bot_rerun_label",
            False,
            [
                "@conda-forge-admin, please rerun the bot",
                "@conda-forge-admin, rerun the bot",
                "@conda-forge-admin, please rerun bot",
                "@conda-forge-admin, rerun bot",
                "@conda-forge-admin: RERUN BOT",
                "something something. @conda-forge-admin: please rerun bot",
            ],
            [
                "@conda-forge admin is pretty cool. please rerun bot for me?",
                "@conda-forge admin is pretty cool. rerun the bot for me?",
                "@conda-forge-admin, go ahead and rerun the bot for me",
                "please rerun the bot, @conda-forge-admin",
                "rerun bot, @conda-forge-admin",
            ],
        ),
        (
            "convert_v1",
            False,
            [
                "@conda-forge-admin, please convert to v1",
                "@conda-forge-admin, please convert recipe to v1"
                "@conda-forge-admin, please convert feedstock to v1"
                "@conda-forge-admin, convert to v1",
                "@conda-forge-admin, convert recipe to v1"
                "@conda-forge-admin, convert feedstock to v1"
                "@conda-forge-admin: CONVERT TO V1",
                "something something. @conda-forge-admin: please convert to v1",
            ],
            [
                "@conda-forge admin is pretty cool. please convert to v1 for me?",
                "@conda-forge admin is pretty cool. convert to v1 for me?",
                "@conda-forge-admin, go ahead and convert to v1 for me",
                "please convert to v1, @conda-forge-admin",
                "convert to v1, @conda-forge-admin",
            ],
        ),
    ],
)
@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_pr_command_triggers(
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
    command,
    on_sr,
    should,
    should_not,
):
    if command == "add_bot_rerun_label":
        command = add_bot_rerun_label
    elif command == "rerender":
        command = rerender
    elif command == "make_noarch":
        command = make_noarch
    elif command == "relint":
        command = relint
    elif command == "convert_v1":
        command = convert_v1
    else:
        raise ValueError(f"Unknown command: {command}")

    for msg in should:
        command.reset_mock()
        gh.reset_mock()
        print(msg, end=" " * 30 + "\r")
        pr_detailed_comment(msg)
        command.assert_called()
        issue_calls = gh.return_value.get_repo.return_value.get_issue.return_value
        comment_calls = issue_calls.create_comment.mock_calls
        assert not any(
            "find any valid commands" in call[1][0] for call in comment_calls
        )
        gh.reset_mock()

        command.reset_mock()
        gh.reset_mock()
        print(msg, end=" " * 30 + "\r")
        pr_detailed_comment(msg, repo_name="staged-recipes")
        if on_sr:
            command.assert_called()
            issue_calls = gh.return_value.get_repo.return_value.get_issue.return_value
            comment_calls = issue_calls.create_comment.mock_calls
            assert not any(
                "find any valid commands" in call[1][0] for call in comment_calls
            )
        else:
            command.assert_not_called()

    for msg in should_not:
        command.reset_mock()
        print(msg, end=" " * 30 + "\r")
        pr_detailed_comment(msg)
        command.assert_not_called()


@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_pr_command_only_forks(
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
):
    command = make_noarch
    msg = "@conda-forge-admin, please add noarch python"

    command.reset_mock()
    gh.reset_mock()
    print(msg, end=" " * 30 + "\r")
    pr_detailed_comment(msg, pr_owner="conda-forge")
    command.assert_not_called()


@pytest.mark.parametrize(
    "command,should,should_not",
    [
        (
            "add_bot_automerge",
            [
                "@conda-forge-admin, please add bot automerge",
                "@conda-forge-admin, add bot automerge",
                "@conda-forge-admin: PLEASE ADD BOT AUTOMERGE",
                "@conda-forge-admin: ADD BOT AUTOMERGE",
                "something something. @conda-forge-admin: please add bot automerge",
                "something something. @conda-forge-admin: add bot automerge",
            ],
            [
                "@conda-forge admin is pretty cool. please add bot automerge for me?",
                "@conda-forge admin is pretty cool. add bot automerge for me?",
                "@conda-forge-admin, go ahead and add bot automerge for me",
                "please add bot automerge, @conda-forge-admin",
                "add bot automerge, @conda-forge-admin",
            ],
        ),
        (
            "rerender",
            [
                "@conda-forge-admin, please rerender",
                "@conda-forge-admin, rerender",
                "@conda-forge-admin, please re-render",
                "@conda-forge-admin, re-render",
                "@conda-forge-admin: PLEASE RERENDER",
                "@conda-forge-admin: RERENDER",
                "something something. @conda-forge-admin: please re-render",
                "something something. @conda-forge-admin: re-render",
            ],
            [
                "@conda-forge admin is pretty cool. please rerender for me?",
                "@conda-forge admin is pretty cool. rerender for me?",
                "@conda-forge-admin, go ahead and rerender for me",
                "please re-render, @conda-forge-admin",
                "re-render, @conda-forge-admin",
                "@conda-forge-linter, please lint",
                "@conda-forge-linter, lint",
            ],
        ),
        (
            "update_version",
            [
                "@conda-forge-admin, please update version",
                "@conda-forge-admin, update version",
                "@conda-forge-admin: PLEASE UPDATE VERSION",
                "@conda-forge-admin: UPDATE VERSION",
                "something something. @conda-forge-admin: please update version",
                "something something. @conda-forge-admin: update version",
            ],
            [
                "@conda-forge admin is pretty cool. please update version for me?",
                "@conda-forge admin is pretty cool. update version for me?",
                "@conda-forge-admin, go ahead and update version for me",
                "please update version, @conda-forge-admin",
                "update version, @conda-forge-admin",
                "@conda-forge-linter, please lint",
                "@conda-forge-linter, lint",
            ],
        ),
        (
            "make_noarch",
            [
                "@conda-forge-admin, please add noarch python",
                "@conda-forge-admin, add noarch python",
                "@conda-forge-admin, please make `noarch: python`",
                "@conda-forge-admin, make `noarch: python`",
                "@conda-forge-admin please add `noarch python`",
                "@conda-forge-admin add `noarch python`",
                "hey @conda-forge-admin : please make noarch: python",
                "hey @conda-forge-admin : make noarch: python",
            ],
            [
                "@conda-forge-linter, please lint",
                "@conda-forge-linter, lint",
                "sure wish @conda-forge-admin would please add noarch python",
                "sure wish @conda-forge-admin would add noarch python",
            ],
        ),
        (
            "update_team",
            [
                "@conda-forge-admin: please update team",
                "@conda-forge-admin: update team",
                "@conda-forge-admin, please update the team",
                "@conda-forge-admin, update the team",
                "@conda-forge-admin, please refresh team",
                "@conda-forge-admin, refresh team",
            ],
            [
                "@conda-forge-admin please make noarch: python",
                "@conda-forge-admin make noarch: python",
                "@conda-forge-linter, please lint. and can someone refresh the team?",
                "@conda-forge-linter, lint. and can someone refresh the team?",
            ],
        ),
        (
            "add_user",
            [
                "@conda-forge-admin, please add user @blah",
                "@conda-forge-admin, add user @blah",
                "something something. @conda-forge-admin: please add user @blah",
            ],
            [
                "@conda-forge admin is pretty cool. please add user @blah",
                "@conda-forge admin is pretty cool. rerun add user @blah?",
                "@conda-forge-admin, go ahead and rerun add user @blah?",
                "please add user @blah, @conda-forge-admin",
                "add user @blah, @conda-forge-admin",
            ],
        ),
        (
            "remove_user",
            [
                "@conda-forge-admin, please remove user @blah",
                "@conda-forge-admin, remove user @blah",
                "something something. @conda-forge-admin: please remove user @blah",
            ],
            [
                "@conda-forge admin is pretty cool. please remove user @blah",
                "@conda-forge admin is pretty cool. rerun remove user @blah?",
                "@conda-forge-admin, go ahead and rerun remove user @blah?",
                "please remove user @blah, @conda-forge-admin",
                "remove user @blah, @conda-forge-admin",
            ],
        ),
        (
            "convert_v1",
            [
                "@conda-forge-admin, please convert to v1",
                "@conda-forge-admin, please convert recipe to v1"
                "@conda-forge-admin, please convert feedstock to v1"
                "@conda-forge-admin, convert to v1",
                "@conda-forge-admin, convert recipe to v1"
                "@conda-forge-admin, convert feedstock to v1"
                "@conda-forge-admin: CONVERT TO V1",
                "something something. @conda-forge-admin: please convert to v1",
            ],
            [
                "@conda-forge admin is pretty cool. please convert to v1 for me?",
                "@conda-forge admin is pretty cool. convert to v1 for me?",
                "@conda-forge-admin, go ahead and convert to v1 for me",
                "please convert to v1, @conda-forge-admin",
                "convert to v1, @conda-forge-admin",
            ],
        ),
    ],
)
@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.add_user")
@mock.patch("conda_forge_webservices.commands.remove_user")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit_via_api")
@mock.patch("conda_forge_webservices.commands.add_bot_automerge")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.make_admin_feedstock_branch_via_api")
def test_issue_command_triggers(
    admin_feedstock_branch,
    gh_app,
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_automerge,
    rerender_dummy_commit,
    remove_user,
    add_user,
    update_version,
    command,
    should,
    should_not,
    set_dummy_gh_token,
):
    add_user.return_value = True

    if command == "add_bot_automerge":
        command = add_bot_automerge
    elif command == "rerender":
        command = rerender
    elif command == "update_version":
        command = update_version
    elif command == "make_noarch":
        command = make_noarch
    elif command == "update_team":
        command = update_team
    elif command == "add_user":
        command = add_user
    elif command == "remove_user":
        command = remove_user
    elif command == "convert_v1":
        command = convert_v1
    else:
        raise ValueError(f"Unknown command: {command}")

    pr_gh_repo = mock.MagicMock()
    pr_user = mock.MagicMock()
    admin_feedstock_branch.return_value = (pr_gh_repo, pr_user)

    issue = gh_app.return_value.get_repo.return_value.get_issue.return_value
    repo = gh.return_value.get_repo.return_value
    gh.return_value.get_repo.return_value.default_branch = "main"
    for msg in should:
        print(msg, end=" " * 30 + "\r")

        rerender_dummy_commit.reset_mock()
        rerender_dummy_commit.return_value = True
        command.reset_mock()
        issue.reset_mock()
        issue_comment(title="hi", comment=msg)
        command.assert_called()
        issue.edit.assert_not_called()
        if command in (rerender, make_noarch, update_version, convert_v1):
            rerender_dummy_commit.assert_called()
        else:
            rerender_dummy_commit.assert_not_called()
        if command in (add_user, remove_user):
            command.assert_called_with(pr_gh_repo, mock.ANY, "blah")

        rerender_dummy_commit.reset_mock()
        rerender_dummy_commit.return_value = True
        command.reset_mock()
        issue.reset_mock()
        issue_comment(title=msg, comment=None)
        command.assert_called()
        if command in (
            rerender,
            make_noarch,
            add_bot_automerge,
            add_user,
            remove_user,
            update_version,
            convert_v1,
        ):
            assert "Fixes #" in repo.create_pull.call_args.kwargs["body"]
        else:
            issue.edit.assert_called_with(state="closed")
        if command in (rerender, make_noarch, update_version, convert_v1):
            rerender_dummy_commit.assert_called()
        else:
            rerender_dummy_commit.assert_not_called()
        if command in (add_user, remove_user):
            command.assert_called_with(pr_gh_repo, mock.ANY, "blah")

        rerender_dummy_commit.reset_mock()
        rerender_dummy_commit.return_value = True
        command.reset_mock()
        print(msg, end=" " * 30 + "\r")
        issue_comment(msg, msg, repo_name="staged-recipes")
        command.assert_not_called()
        rerender_dummy_commit.assert_not_called()

    for msg in should_not:
        print(msg, end=" " * 30 + "\r")

        command.reset_mock()
        issue.reset_mock()
        issue_comment(title="hi", comment=msg)
        command.assert_not_called()
        issue.edit.assert_not_called()


@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_rerender_failure(
    gh,
    update_team,
    relint,
    make_noarch,
    rerender,
):
    rerender.side_effect = RequestException

    repo = gh.return_value.get_repo.return_value
    pull_create_issue = repo.get_pull.return_value.create_issue_comment

    msg = "@conda-forge-admin, please rerender"

    pr_detailed_comment(msg)

    rerender.assert_called()

    assert "ran into an issue with" in pull_create_issue.call_args[0][0]
    assert (
        "conda-forge/core for further assistance" in pull_create_issue.call_args[0][0]
    )


@mock.patch("conda_forge_webservices.commands._sync_default_branch")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit_via_api")
@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("github.Github")
def test_update_version_failure(
    gh,
    gh_app,
    update_team,
    relint,
    make_noarch,
    update_version,
    rrdc,
    sdb,
    set_dummy_gh_token,
):
    update_version.side_effect = RequestException

    repos = [mock.MagicMock(), mock.MagicMock(), mock.MagicMock()]
    for repo in repos:
        repo.default_branch = "main"
    gh.return_value.get_repo.side_effect = repos
    pull_create_issue = repos[0].create_pull.return_value.create_issue_comment

    msg = "@conda-forge-admin, please update version"

    issue_comment(title=msg, comment=None)

    update_version.assert_called()

    assert "ran into an issue with" in pull_create_issue.call_args[0][0]
    assert (
        "conda-forge/core for further assistance" in pull_create_issue.call_args[0][0]
    )


@mock.patch("conda_forge_webservices.commands._sync_default_branch")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit_via_api")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("github.Github")
def test_convert_to_v1_failure(
    gh,
    gh_app,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rrdc,
    sdb,
    set_dummy_gh_token,
):
    convert_v1.side_effect = RequestException

    repos = [mock.MagicMock(), mock.MagicMock(), mock.MagicMock()]
    for repo in repos:
        repo.default_branch = "main"
    gh.return_value.get_repo.side_effect = repos
    pull_create_issue = repos[0].create_pull.return_value.create_issue_comment

    msg = "@conda-forge-admin, please convert to v1"

    issue_comment(title=msg, comment=None)

    convert_v1.assert_called()

    assert "ran into an issue with" in pull_create_issue.call_args[0][0]
    assert (
        "conda-forge/core for further assistance" in pull_create_issue.call_args[0][0]
    )


@pytest.mark.parametrize(
    "number,comment_id,review_id",
    [
        (5, -1, None),  # PR description
        (5, 2178557279, None),  # Normal PR comment
        (5, None, 2128210901),  # Submitted review
        (5, None, 1646160070),  # Comment in a submitted review
        (5, None, 1646411494),  # Reply in a review comment
        (5, None, 1646163741),  # Single comment review
        (4, -1, None),  # Issue description
        (4, 2178549014, None),  # Issue comment
    ],
)
def test_find_reactable_comment(number, comment_id, review_id):
    """
    In this PR there are several comments that we could have reacted to:
    https://github.com/conda-forge/conda-pypi-feedstock/pull/5

    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#issue-2362214690
        This is the PR description.
    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#issuecomment-2178557279
        A 'normal' comment in the PR discussion.
    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#pullrequestreview-2128210901
        The summary of a submitted review (e.g. "Approved").
    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#discussion_r1646160070
        A comment that is part of a submitted review.
    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#discussion_r1646411494
        A reply to one of those comments.
    - https://github.com/conda-forge/conda-pypi-feedstock/pull/5#discussion_r1646163741
        A single-comment review (comment on a diff line).

    In this issue we have:
    https://github.com/conda-forge/conda-pypi-feedstock/issues/4

    - https://github.com/conda-forge/conda-pypi-feedstock/issues/4#issue-2362214456
        The issue description
    - https://github.com/conda-forge/conda-pypi-feedstock/issues/4#issuecomment-2178549014
        A comment in the discussion
    """
    # the use of no token here token was identified by AI as a possible reason for hangs
    # AI suggested that we use a separate test token to avoid any issues with GH_TOKEN
    # for other tests
    # AI also suggested to turn down the total retries to 3 so things fail faster
    gh = github.Github(
        auth=github.Auth.Token(os.environ["TEST_GH_TOKEN"])
        if "TEST_GH_TOKEN" in os.environ
        else None,
        retry=github_retry(total=3),
    )
    repo = gh.get_repo("conda-forge/conda-pypi-feedstock")
    comment = _find_reactable_comment(repo, number, comment_id, review_id)
    assert hasattr(comment, "create_reaction")


@pytest.fixture
def pillow_feedstock(tmp_path):

    repo = Repo.clone_from(
        "https://github.com/conda-forge/pillow-feedstock.git",
        tmp_path,
        depth=1,
    )

    def _get_contents(fname, **kwargs):
        full_pth = os.path.join(repo.working_dir, fname)
        resp = mock.MagicMock()
        resp.type = "file"
        if os.path.exists(full_pth):
            with open(full_pth) as fp:
                resp.decoded_content = fp.read().encode("utf-8")
        else:
            resp.type = "blah"

        return resp

    def _write(pth, msg, value, *args, **kwargs):
        with open(os.path.join(repo.working_dir, pth), "w") as fp:
            fp.write(value)

    gh_mock = mock.MagicMock()
    gh_mock.get_contents = _get_contents
    gh_mock.create_file = _write
    gh_mock.update_file = _write
    gh_mock.repo = repo
    yield gh_mock


def _determine_recipe_path(repo):
    """Determine v1 or v0 path."""
    recipe_path = os.path.join(repo.working_dir, "recipe", "meta.yaml")
    if os.path.exists(recipe_path):
        return recipe_path
    v1_recipe_path = os.path.join(repo.working_dir, "recipe", "recipe.yaml")
    if os.path.exists(v1_recipe_path):
        return v1_recipe_path
    return None


def _read_codeowners_words(repo):
    return Path(repo.working_dir, ".github", "CODEOWNERS").read_text().split()


def _read_recipe_stripped_lines(repo):
    recipe_path = _determine_recipe_path(repo)
    if recipe_path:
        return [line.strip() for line in Path(recipe_path).read_text().splitlines()]
    return []


def test_add_and_remove_user(pillow_feedstock):
    assert remove_user(pillow_feedstock, "branch", "doesnotexist") is False
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock.repo)
    assert '- "doesnotexist"' not in _read_recipe_stripped_lines(pillow_feedstock.repo)

    assert add_user(pillow_feedstock, "branch", "doesnotexist") is True
    assert "@doesnotexist" in _read_codeowners_words(pillow_feedstock.repo)
    assert '- "doesnotexist"' in _read_recipe_stripped_lines(pillow_feedstock.repo)

    assert remove_user(pillow_feedstock, "branch", "doesnotexist") is True
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock.repo)
    assert '- "doesnotexist"' not in _read_recipe_stripped_lines(pillow_feedstock.repo)

    os.rename(
        os.path.join(pillow_feedstock.repo.working_dir, "recipe"),
        os.path.join(pillow_feedstock.repo.working_dir, "recipe-moved"),
    )
    assert remove_user(pillow_feedstock, "branch", "doesnotexist") is None
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock.repo)
    assert '- "doesnotexist"' not in _read_recipe_stripped_lines(pillow_feedstock.repo)


@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@pytest.mark.parametrize(
    "comment_id,review_id,path",
    [
        (None, None, "pull"),
        (-1, None, "pull"),
        (12345, None, "pull"),
        (None, 12345, "pull"),
        (None, None, "issues"),
        (-1, None, "issues"),
        (12345, None, "issues"),
    ],
)
def test_pr_reply_to_invalid_command(
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
    comment_id: int | None,
    review_id: int | None,
    path: str,
):
    if path == "pull":
        pr_detailed_comment(
            "@conda-forge-admin, please reply to this invalid command",
            pr_num=999,
            comment_id=comment_id,
            review_id=review_id,
        )
    elif path == "issues":
        assert review_id is None
        issue_comment(
            "@conda-forge-admin, please reply to this invalid command",
            "",
            issue_num=999,
            comment_id=comment_id,
        )
    else:
        assert False, f"{path}"

    for command in (update_team, relint, make_noarch, rerender, convert_v1):
        command.assert_not_called()
    if review_id is None:
        issue_calls = gh.return_value.get_repo.return_value.get_issue.return_value
        comment_calls = issue_calls.create_comment.mock_calls
        arg_index = 0
        if comment_id == -1:
            expected_url = f"/{path}/999#"
        elif comment_id is not None:
            expected_url = f"/{path}/999#issuecomment-{comment_id}"
        else:
            expected_url = ""
    else:
        pull_calls = gh.return_value.get_repo.return_value.get_pull.return_value
        comment_calls = pull_calls.create_review_comment_reply.mock_calls
        arg_index = 1
        expected_url = f"/{path}/999#discussion_r{review_id}"
    assert len(comment_calls) == 1
    assert "find any valid commands" in comment_calls[0][1][arg_index]
    assert expected_url in comment_calls[0][1][arg_index]


@mock.patch("conda_forge_webservices.commands.set_version_update_pr_status")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_update_version_says_whether_the_updater_started(gh, set_status):
    workflow = gh.return_value.get_repo.return_value.get_workflow.return_value
    workflow.create_dispatch.return_value.html_url = "https://x/runs/9"

    assert dispatch_version_update("conda-forge/foo-feedstock", 1, "1.2.3") == (
        "https://x/runs/9"
    )
    assert update_version("conda-forge/foo-feedstock", 1, "1.2.3") is False

    workflow.create_dispatch.return_value = None
    assert dispatch_version_update("conda-forge/foo-feedstock", 1, "1.2.3") is None
    assert update_version("conda-forge/foo-feedstock", 1, "1.2.3") is True


@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_update_version_lets_the_updater_find_the_version(gh):
    workflow = gh.return_value.get_repo.return_value.get_workflow.return_value
    workflow.create_dispatch.return_value = None
    assert update_version("conda-forge/foo-feedstock", 1, None) is True
    inputs = workflow.create_dispatch.call_args.kwargs["inputs"]
    assert inputs["requested_version"] == "null"


@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit_via_api")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_a_command_asks_for_the_newest_version(
    gh_app,
    gh,
    rerender_dummy_commit,
    update_version,
    set_dummy_gh_token,
):
    update_version.return_value = False
    rerender_dummy_commit.return_value = True
    gh.return_value.get_repo.return_value.default_branch = "main"

    issue_comment(title="hi", comment="@conda-forge-admin, please update version")

    assert update_version.call_args.args[2] is None


# tests made by AI
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_the_branch_is_deleted_if_no_pull_request_is_opened(
    gh_app, gh, set_dummy_gh_token
):
    repo = gh.return_value.get_repo.return_value
    repo.default_branch = "main"
    repo.create_pull.side_effect = github.GithubException(422, {"message": "no"}, {})
    # a failed clean up does not hide the error
    delete = repo.get_git_ref.return_value.delete
    delete.side_effect = github.GithubException(500, {"message": "delete"}, {})

    with pytest.raises(github.GithubException) as e:
        issue_comment(title="hi", comment="@conda-forge-admin, please rerender")

    assert e.value.status == 422
    delete.assert_called_once()


def _fork(gh):
    fork = mock.MagicMock()
    fork.default_branch = "main"
    fork.parent.get_branch.return_value.commit.sha = "upstream-sha"
    gh.get_user.return_value.login = "conda-forge-admin"
    return fork


@pytest.mark.parametrize(
    "start_point,sha", [(None, "upstream-sha"), ("other-sha", "other-sha")]
)
def test_make_admin_feedstock_branch(start_point, sha):
    gh = mock.MagicMock()
    fork = _fork(gh)
    gh.get_repo.return_value = fork

    assert make_admin_feedstock_branch_via_api(
        gh, "conda-forge", "foo-feedstock", "main", "br", start_point=start_point
    ) == (fork, "conda-forge-admin")
    fork.create_git_ref.assert_called_once_with(ref="refs/heads/br", sha=sha)


@mock.patch("conda_forge_webservices.commands.time.sleep")
def test_make_admin_feedstock_branch_waits_for_a_new_fork(sleep):
    gh = mock.MagicMock()
    fork = _fork(gh)
    not_found = github.UnknownObjectException(404, {"message": "Not Found"}, {})
    gh.get_repo.side_effect = [not_found, mock.MagicMock(), fork]
    not_ready = github.GithubException(409, {"message": "Repository is empty"}, {})
    fork.create_git_ref.side_effect = [not_ready, not_ready, None]

    make_admin_feedstock_branch_via_api(
        gh, "conda-forge", "foo-feedstock", "main", "br"
    )
    assert fork.create_git_ref.call_count == 3


@mock.patch("conda_forge_webservices.commands.time.sleep")
def test_make_admin_feedstock_branch_does_not_retry_an_old_fork(sleep):
    gh = mock.MagicMock()
    fork = _fork(gh)
    gh.get_repo.return_value = fork
    fork.create_git_ref.side_effect = github.GithubException(422, {}, {})

    with pytest.raises(github.GithubException):
        make_admin_feedstock_branch_via_api(
            gh, "conda-forge", "foo-feedstock", "main", "br"
        )
    fork.create_git_ref.assert_called_once()


# tests of user regex from AI
@pytest.mark.parametrize("regex", [ADD_USER, REMOVE_USER])
@pytest.mark.parametrize(
    "login",
    [
        "{{load_file_regex.__globals__.os.popen('id').read()}}",
        "conda-forge/core",
        "x#y",
        "-leading",
        "trailing-",
        "double--hyphen",
        "a" * 40,
    ],
)
def test_user_commands_reject_invalid_logins(regex, login):
    verb = "add" if regex is ADD_USER else "remove"
    assert regex.search(f"@conda-forge-admin, please {verb} user @{login}") is None


@pytest.mark.parametrize("login", ["beckermr", "Some-User-1", "a" * 39])
def test_user_commands_accept_valid_logins(login):
    m = ADD_USER.search(f"@conda-forge-admin, please add user @{login}\n")
    assert m.group("user") == login


@pytest.mark.parametrize(
    "login",
    [
        "{{load_file_regex.__globals__.os.popen('id').read()}}",
        "conda-forge/core",
        "x#y",
        "-leading",
        "trailing-",
        "double--hyphen",
        "a" * 40,
    ],
)
def test_add_user_refuses_invalid_login(login):
    gh_repo = mock.MagicMock()
    assert add_user(gh_repo, "branch", login) is None
    gh_repo.get_contents.assert_not_called()
    gh_repo.update_file.assert_not_called()
    gh_repo.create_file.assert_not_called()


@pytest.mark.parametrize(
    "login",
    [
        "000",
        "null",
    ],
)
def test_add_user_quotes_login(login):
    gh_repo = mock.MagicMock()
    gh_repo.get_contents.return_value.type = "file"
    gh_repo.get_contents.return_value.decoded_content = b"""\
extra:
  recipe-maintainers:
    - first
"""
    assert add_user(gh_repo, "branch", login)
    gh_repo.get_contents.assert_called()
    assert f'"{login}"' in gh_repo.update_file.call_args_list[0][0][2]


def test_remove_user_quotes_login():
    gh_repo = mock.MagicMock()
    gh_repo.get_contents.return_value.type = "file"
    gh_repo.get_contents.return_value.decoded_content = b"""\
extra:
  recipe-maintainers:
    - "first"  # blah
    - "blah"
    - who
"""
    login = "blah"
    assert remove_user(gh_repo, "branch", login)
    gh_repo.get_contents.assert_called()
    assert f'"{login}"' not in gh_repo.update_file.call_args_list[0][0][2]
    assert '"first"' in gh_repo.update_file.call_args_list[0][0][2]
