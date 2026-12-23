"""Live test of the feedstocks submodule update."""

import glob
import os
import subprocess
import tempfile
from contextlib import contextmanager

import github
import pytest
from flaky import flaky

from conda_forge_webservices.feedstocks_service import update_feedstock
from conda_forge_webservices.utils import pushd


def _run_git_cmd(*args, verbose=False):
    subprocess.run(
        ["git", *list(args)],
        check=True,
        capture_output=not verbose,
    )


@contextmanager
def _clone_repo_and_pushd(verbose=False):
    with tempfile.TemporaryDirectory() as tmpdir:
        with pushd(tmpdir):
            if verbose:
                print("cloning...", flush=True)
            _run_git_cmd(
                "clone",
                f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/conda-forge/"
                "cf-autotick-bot-test-package-feedstock.git",
                verbose=verbose,
            )

            with pushd("cf-autotick-bot-test-package-feedstock"):
                yield


def _add_submodule_at_old_sha(feedstock_name, verbose=False):
    smod_pth = f"feedstocks/{feedstock_name}"
    with _clone_repo_and_pushd(verbose=verbose):
        os.makedirs("feedstocks", exist_ok=True)
        _run_git_cmd(
            "submodule",
            "add",
            "-f",
            f"https://github.com/conda-forge/{feedstock_name}-feedstock",
            smod_pth,
            verbose=verbose,
        )
        with pushd(smod_pth):
            _run_git_cmd(
                "checkout",
                "f57c7e6908304842ee71f705e973aad0cc5e463d",
                verbose=verbose,
            )
        _run_git_cmd(
            "add",
            "-f",
            smod_pth,
            ".gitmodules",
            verbose=verbose,
        )
        _run_git_cmd(
            "commit",
            "-m",
            "[ci skip] add old submodule to update",
            verbose=verbose,
        )
        _run_git_cmd(
            "push",
            verbose=verbose,
        )


def _remove_any_submodules(verbose=False):
    with _clone_repo_and_pushd(verbose=verbose):
        snames = glob.glob("feedstocks/*")
        for sname in snames:
            _run_git_cmd("rm", "-f", sname, verbose=verbose)
            _run_git_cmd(
                "commit",
                "-a",
                "-m",
                "[ci skip] removed submodule " + sname,
                verbose=verbose,
            )
            _run_git_cmd("push", verbose=verbose)


def _assert_submodule_exists(sname, curr_sha, verbose=False):
    with _clone_repo_and_pushd(verbose=verbose):
        assert os.path.exists(sname)
        with open(".gitmodules") as fp:
            gitmods = fp.read()
        assert sname in gitmods

        sha = subprocess.check_output(
            ["git", "rev-parse", f"HEAD:{sname}"],
            text=True,
        ).strip()
        assert sha == curr_sha


@pytest.mark.parametrize("update", [False, True])
@flaky
def test_live_feedstocks(skip_if_no_tokens, update):
    org_name = "conda-forge"
    repo_name = "ngmix-feedstock"
    # we make the link into this repo for testing
    feedstocks_name = "cf-autotick-bot-test-package-feedstock"

    feedstock_name = repo_name[: -len("-feedstock")]

    gh = github.Github(auth=github.Auth.Token(os.environ["GH_TOKEN"]))
    repo = gh.get_repo(f"{org_name}/{repo_name}")
    curr_sha = repo.get_branch(repo.default_branch).commit.sha

    verbose = True
    try:
        _remove_any_submodules(verbose=verbose)
        if update:
            _add_submodule_at_old_sha(feedstock_name, verbose=verbose)
        update_feedstock(
            org_name, repo_name, ref=None, after=None, feedstocks_name=feedstocks_name
        )
        _assert_submodule_exists(f"feedstocks/{feedstock_name}", curr_sha, verbose=True)
    finally:
        _remove_any_submodules(verbose=verbose)
