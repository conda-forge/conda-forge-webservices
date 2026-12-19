import os
import shutil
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


# the fixture feedstock tree is checked in next to the tests and copied
# into a tmp repo in the fixtures below, mirroring how the repo builds
# feedstock test fixtures from checked-in files in tests/test_live_rerender.py
_FIXTURE_FEEDSTOCK_DIR = os.path.join(os.path.dirname(__file__), "fixture-feedstock")


@pytest.fixture
def pillow_feedstock(tmp_path):
    repo = Repo.clone_from(
        "https://github.com/conda-forge/pillow-feedstock.git",
        tmp_path,
        depth=1,
    )
    # upstream pillow-feedstock does not commit templates/README.md.tmpl, so
    # its README is treated as hand-written and rendering would be skipped;
    # give it the feedstock-owned template (the maintainer-relevant portion
    # of conda-smithy's packaged template) the render path below needs
    templates_dir = Path(repo.working_dir, "templates")
    templates_dir.mkdir()
    shutil.copy(
        os.path.join(_FIXTURE_FEEDSTOCK_DIR, "templates", "README.md.tmpl"),
        templates_dir / "README.md.tmpl",
    )
    yield repo


@pytest.fixture
def minimal_feedstock(tmp_path):
    # a small v0 feedstock checkout that conda-smithy can render locally
    repo = Repo.init(tmp_path)
    with repo.config_writer() as config_writer:
        config_writer.set_value("user", "name", "test")
        config_writer.set_value("user", "email", "test@example.com")
    for rel_path in [
        "conda-forge.yml",
        "recipe/meta.yaml",
        ".github/CODEOWNERS",
        "templates/README.md.tmpl",
        "README.md",
    ]:
        src = os.path.join(_FIXTURE_FEEDSTOCK_DIR, *rel_path.split("/"))
        dst = tmp_path.joinpath(*rel_path.split("/"))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)
    repo.index.add(
        [
            "conda-forge.yml",
            "recipe/meta.yaml",
            ".github/CODEOWNERS",
            "templates/README.md.tmpl",
            "README.md",
        ]
    )
    repo.index.commit("initial commit")
    yield repo


def _read_codeowners_words(repo):
    return Path(repo.working_dir, ".github", "CODEOWNERS").read_text().split()


def _read_recipe_stripped_lines(repo):
    recipe_path = _determine_recipe_path(repo)
    if recipe_path:
        return [line.strip() for line in Path(recipe_path).read_text().splitlines()]
    return []


def _read_readme_text(repo):
    return Path(repo.working_dir, "README.md").read_text()


def test_add_and_remove_user(pillow_feedstock):
    assert remove_user(pillow_feedstock, "doesnotexist") is False
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)
    assert "@doesnotexist" not in _read_readme_text(pillow_feedstock)

    assert add_user(pillow_feedstock, "doesnotexist") is True
    assert "@doesnotexist" in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" in _read_recipe_stripped_lines(pillow_feedstock)
    assert "@doesnotexist" in _read_readme_text(pillow_feedstock)

    assert remove_user(pillow_feedstock, "doesnotexist") is True
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)
    assert "@doesnotexist" not in _read_readme_text(pillow_feedstock)

    # if rendering the README fails, the recipe and CODEOWNERS edits still
    # happen and the README is left untouched; a different user is used
    # here so the assertions below stay valid
    cf_yml_path = Path(pillow_feedstock.working_dir, "conda-forge.yml")
    readme_before = _read_readme_text(pillow_feedstock)
    cf_yml_path.write_text("bot: [\n")
    try:
        assert add_user(pillow_feedstock, "renderfail") is True
        assert "- renderfail" in _read_recipe_stripped_lines(pillow_feedstock)
        assert "@renderfail" in _read_codeowners_words(pillow_feedstock)
        assert _read_readme_text(pillow_feedstock) == readme_before
    finally:
        pillow_feedstock.git.checkout("conda-forge.yml")

    os.rename(
        os.path.join(pillow_feedstock.working_dir, "recipe"),
        os.path.join(pillow_feedstock.working_dir, "recipe-moved"),
    )
    assert remove_user(pillow_feedstock, "doesnotexist") is None
    assert "@doesnotexist" not in _read_codeowners_words(pillow_feedstock)
    assert "- doesnotexist" not in _read_recipe_stripped_lines(pillow_feedstock)


def test_minimal_feedstock_readme_render(minimal_feedstock):
    # the README is regenerated with conda-smithy and picks up the
    # new maintainer
    assert add_user(minimal_feedstock, "newuser") is True
    readme = _read_readme_text(minimal_feedstock)
    assert "@alice" in readme
    assert "@newuser" in readme
    assert "@doesnotexist" not in readme

    assert remove_user(minimal_feedstock, "newuser") is True
    readme = _read_readme_text(minimal_feedstock)
    assert "@alice" in readme
    assert "@newuser" not in readme


def test_minimal_feedstock_readme_skip_render(minimal_feedstock):
    # feedstocks that skip README rendering are left alone; use the checked-in
    # skip_render conda-forge.yml variant as the minimal in-test variation
    shutil.copy(
        os.path.join(_FIXTURE_FEEDSTOCK_DIR, "conda-forge-skip-render.yml"),
        Path(minimal_feedstock.working_dir, "conda-forge.yml"),
    )
    readme_before = _read_readme_text(minimal_feedstock)
    assert add_user(minimal_feedstock, "newuser") is True
    assert "- newuser" in _read_recipe_stripped_lines(minimal_feedstock)
    assert _read_readme_text(minimal_feedstock) == readme_before


def test_minimal_feedstock_handwritten_readme_untouched(minimal_feedstock):
    # a hand-written README with no templates/README.md.tmpl and no
    # skip_render is left byte-identical while the recipe and CODEOWNERS
    # edits still land in the commit
    (Path(minimal_feedstock.working_dir) / "templates" / "README.md.tmpl").unlink()
    readme_before = _read_readme_text(minimal_feedstock)
    assert add_user(minimal_feedstock, "newuser") is True
    assert "- newuser" in _read_recipe_stripped_lines(minimal_feedstock)
    assert "@newuser" in _read_codeowners_words(minimal_feedstock)
    assert _read_readme_text(minimal_feedstock) == readme_before

    head_tree = minimal_feedstock.head.commit.tree
    assert b"newuser" in (head_tree / "recipe" / "meta.yaml").data_stream.read()
    assert b"newuser" in (head_tree / ".github" / "CODEOWNERS").data_stream.read()
    assert (head_tree / "README.md").data_stream.read() == readme_before.encode()


def test_minimal_feedstock_last_maintainer_removed(minimal_feedstock, monkeypatch):
    # removing the last maintainer makes a successful render delete
    # .github/CODEOWNERS; that deletion must be staged so it lands in the
    # commit instead of leaving a stale CODEOWNERS behind. The real render
    # is emulated here because conda-smithy's render_readme currently fails
    # on v0 recipes whose recipe-maintainers list becomes empty (upstream
    # bug), in which case the render falls back safely.
    from conda_forge_webservices import commands

    def fake_render(forge_dir):
        # what render_readme does when maintainers == []
        Path(forge_dir, ".github", "CODEOWNERS").unlink()

    monkeypatch.setattr(commands, "_render_feedstock_readme", fake_render)
    assert remove_user(minimal_feedstock, "alice") is True
    assert not Path(minimal_feedstock.working_dir, ".github", "CODEOWNERS").exists()
    head_tree = minimal_feedstock.head.commit.tree
    try:
        github_blobs = [blob.name for blob in (head_tree / ".github").blobs]
    except KeyError:
        # the whole .github directory is gone from the commit tree
        github_blobs = []
    assert "CODEOWNERS" not in github_blobs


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
