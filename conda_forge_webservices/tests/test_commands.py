import os
import unittest.mock as mock
from pathlib import Path

from git import Repo
import github
import pytest
from requests.exceptions import RequestException

from conda_forge_webservices.commands import (
    dispatch_version_update,
    update_version,
    pr_detailed_comment as _pr_detailed_comment,
    issue_comment as _issue_comment,
    _find_reactable_comment,
    add_user,
    remove_user,
    _determine_recipe_path,
)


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
        pytest.param(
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
            marks=pytest.mark.xfail(reason="make noarch command is disabled"),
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
@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_pr_command_triggers(
    repo,
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
    get_app_token_for_webservices_only,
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


@pytest.mark.parametrize(
    "command,should,should_not",
    [
        pytest.param(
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
            marks=pytest.mark.xfail(reason="add bot automerge command is disabled"),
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
        pytest.param(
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
            marks=pytest.mark.xfail(reason="make noarch command is disabled"),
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
        pytest.param(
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
            marks=pytest.mark.xfail(reason="add user command is disabled"),
        ),
        pytest.param(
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
            marks=pytest.mark.xfail(reason="remove user command is disabled"),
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
@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.add_user")
@mock.patch("conda_forge_webservices.commands.remove_user")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit")
@mock.patch("conda_forge_webservices.commands.add_bot_automerge")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_issue_command_triggers(
    git_repo,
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
    get_app_token_for_webservices_only,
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
            command.assert_called_with(git_repo.clone_from.return_value, "blah")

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
            command.assert_called_with(git_repo.clone_from.return_value, "blah")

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


@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_rerender_failure(
    repo,
    gh,
    update_team,
    relint,
    make_noarch,
    rerender,
    get_app_token_for_webservices_only,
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
@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit")
@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("github.Github")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_update_version_failure(
    repo,
    gh,
    gh_app,
    update_team,
    relint,
    make_noarch,
    update_version,
    rrdc,
    gatfwo,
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
@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("github.Github")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_convert_to_v1_failure(
    repo,
    gh,
    gh_app,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rrdc,
    gatfwo,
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
    gh = github.Github()
    repo = gh.get_repo("conda-forge/conda-pypi-feedstock")
    comment = _find_reactable_comment(repo, number, comment_id, review_id)
    assert hasattr(comment, "create_reaction")


@pytest.fixture
def pillow_feedstock(tmp_path):
    yield Repo.clone_from(
        "https://github.com/conda-forge/pillow-feedstock.git",
        tmp_path,
        depth=1,
    )


def _read_codeowners_words(repo):
    return Path(repo.working_dir, ".github", "CODEOWNERS").read_text().split()


def _read_recipe_stripped_lines(repo):
    recipe_path = _determine_recipe_path(repo)
    if recipe_path:
        return [line.strip() for line in Path(recipe_path).read_text().splitlines()]
    return []


def test_add_and_remove_user(pillow_feedstock):
    assert remove_user(pillow_feedstock, "doesnotexist") is False
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)

    assert add_user(pillow_feedstock, "doesnotexist") is True
    assert "@doesnotexist" in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" in _read_recipe_stripped_lines(pillow_feedstock)

    assert remove_user(pillow_feedstock, "doesnotexist") is True
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)

    os.rename(
        os.path.join(pillow_feedstock.working_dir, "recipe"),
        os.path.join(pillow_feedstock.working_dir, "recipe-moved"),
    )
    assert remove_user(pillow_feedstock, "doesnotexist") is None
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)


@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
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
    repo,
    gh,
    update_team,
    relint,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
    get_app_token_for_webservices_only,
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


@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.update_version")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_a_command_asks_for_the_newest_version(
    git_repo,
    gh_app,
    gh,
    rerender_dummy_commit,
    update_version,
    get_app_token_for_webservices_only,
    set_dummy_gh_token,
):
    update_version.return_value = False
    rerender_dummy_commit.return_value = True
    gh.return_value.get_repo.return_value.default_branch = "main"

    issue_comment(title="hi", comment="@conda-forge-admin, please update version")

    assert update_version.call_args.args[2] is None


@pytest.mark.parametrize(
    "msg",
    [
        "@conda-forge-admin, please rerender",
        "@conda-forge-admin, please restart ci",
        "@conda-forge-admin, please add noarch python",
        "@conda-forge-admin, please convert to v1",
        "@conda-forge-admin, please rerun bot",
        # commands that don't exist (yet) are refused too
        "@conda-forge-admin, please do something new",
        "@conda-forge-admin hi",
        # an allowed command doesn't make the others pass
        "@conda-forge-admin, please ping team\n@conda-forge-admin, please rerender",
        "@conda-forge-admin, please rerender\n@conda-forge-admin, please ping team",
    ],
)
@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.restart_pull_request_ci")
@mock.patch("conda_forge_webservices.commands.add_bot_rerun_label")
@mock.patch("conda_forge_webservices.commands.rerender")
@mock.patch("conda_forge_webservices.commands.convert_v1")
@mock.patch("conda_forge_webservices.commands.make_noarch")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_pr_commands_blocked_on_maintenance_team_feedstocks(
    repo,
    gh,
    make_noarch,
    convert_v1,
    rerender,
    add_bot_rerun_label,
    restart_pull_request_ci,
    get_app_token_for_webservices_only,
    msg,
):
    pr_detailed_comment(msg, repo_name="perl-packagers-feedstock", comment_id=10)

    for command in (
        make_noarch,
        convert_v1,
        rerender,
        add_bot_rerun_label,
        restart_pull_request_ci,
    ):
        command.assert_not_called()
    issue = gh.return_value.get_repo.return_value.get_issue.return_value
    (message,) = [call[1][0] for call in issue.create_comment.mock_calls]
    assert "conda-forge/perl-packagers" in message
    assert "@conda-forge-admin" not in message


@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_pr_ping_team_allowed_on_maintenance_team_feedstocks(gh):
    pr_detailed_comment(
        "@conda-forge-admin, please ping team", repo_name="perl-packagers-feedstock"
    )

    pull = gh.return_value.get_repo.return_value.get_pull.return_value
    (message,) = [call[1][0] for call in pull.create_issue_comment.mock_calls]
    assert "@conda-forge/perl-packagers" in message


@pytest.mark.parametrize(
    "title",
    [
        "@conda-forge-admin, please rerender",
        "@conda-forge-admin, please update version",
        "@conda-forge-admin, please add bot automerge",
        "@conda-forge-admin, please remove bot automerge",
        "@conda-forge-admin, please add noarch python",
        "@conda-forge-admin, please convert to v1",
        "@conda-forge-admin, please do something new",
    ],
)
@mock.patch("conda_forge_webservices.commands.admin_feedstock_branch")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_issue_commands_blocked_on_maintenance_team_feedstocks(
    gh_app, gh, admin_feedstock_branch, title, set_dummy_gh_token
):
    issue_comment(title=title, comment="", repo_name="perl-packagers-feedstock")

    admin_feedstock_branch.assert_not_called()
    issue = gh_app.return_value.get_repo.return_value.get_issue.return_value
    (message,) = [call[1][0] for call in issue.create_comment.mock_calls]
    assert "conda-forge/perl-packagers" in message
    assert "@conda-forge-admin" not in message


@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.admin_feedstock_branch")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
def test_issue_mixed_commands_blocked_on_maintenance_team_feedstocks(
    gh_app, gh, admin_feedstock_branch, update_team, set_dummy_gh_token
):
    # the title is allowed, but the comment asks for something else
    issue_comment(
        title="@conda-forge-admin, please update team",
        comment="@conda-forge-admin, please rerender",
        repo_name="perl-packagers-feedstock",
    )

    update_team.assert_not_called()
    admin_feedstock_branch.assert_not_called()


@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.relint")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_pr_lint_allowed_on_maintenance_team_feedstocks(
    repo, gh, relint, get_app_token_for_webservices_only
):
    pr_detailed_comment(
        "@conda-forge-linter, please lint", repo_name="perl-packagers-feedstock"
    )

    relint.assert_called()


@mock.patch("conda_forge_webservices.commands.get_app_token_for_webservices_only")
@mock.patch("conda_forge_webservices.commands.make_rerender_dummy_commit")
@mock.patch("conda_forge_webservices.commands.add_user")
@mock.patch("conda_forge_webservices.commands.update_team")
@mock.patch("conda_forge_webservices.commands.github.Github")
@mock.patch("conda_forge_webservices.commands.get_gh_client")
@mock.patch("conda_forge_webservices.commands.Repo")
def test_issue_team_commands_allowed_on_maintenance_team_feedstocks(
    git_repo,
    gh_app,
    gh,
    update_team,
    add_user,
    rerender_dummy_commit,
    get_app_token_for_webservices_only,
    set_dummy_gh_token,
):
    gh.return_value.get_repo.return_value.default_branch = "main"
    add_user.return_value = True

    issue_comment(
        title="@conda-forge-admin, please add user @some-user",
        comment="",
        repo_name="perl-packagers-feedstock",
    )
    add_user.assert_called()

    issue_comment(
        title="@conda-forge-admin, please update team",
        comment="",
        repo_name="perl-packagers-feedstock",
    )
    update_team.assert_called_with("conda-forge", "perl-packagers-feedstock")


@pytest.mark.parametrize(
    "repo_name, expected",
    [
        ("perl-packagers-feedstock", True),
        ("Perl-Packagers-feedstock", True),
        ("perl-feedstock", False),
        ("packagers-feedstock", False),
        ("perl-packagers", False),
    ],
)
def test_is_maintenance_team_feedstock(repo_name, expected):
    from conda_forge_webservices.utils import is_maintenance_team_feedstock

    assert is_maintenance_team_feedstock(repo_name) is expected
