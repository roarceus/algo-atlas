"""Tests for partial-save functionality (SAVE-01 through SAVE-04)."""

import argparse
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from algo_atlas.cli.workflows import (
    generate_docs_with_progress,
    run_workflow,
    verify_solution_with_progress,
)
from algo_atlas.core.generator import build_readme_content
from algo_atlas.core.scraper import ProblemData
from algo_atlas.core.verifier import VerificationResult


def _make_problem(**kwargs) -> ProblemData:
    """Create a minimal ProblemData for testing."""
    defaults = dict(
        number=1,
        title="Two Sum",
        difficulty="Easy",
        slug="two-sum",
        description="Given an array...",
        examples=[],
        constraints=[],
        test_cases=[],
        code_snippet="",
        topic_tags=["Array", "Hash Table"],
        hints=[],
    )
    defaults.update(kwargs)
    return ProblemData(**defaults)


class TestVerifyReturnsVerificationResult:
    """verify_solution_with_progress must return VerificationResult (not bool)."""

    @patch("algo_atlas.cli.workflows.verify_solution")
    @patch("algo_atlas.cli.workflows.generate_expected_outputs", return_value=None)
    def test_verify_returns_verification_result(self, mock_gen_out, mock_verify):
        """verify_solution_with_progress returns VerificationResult instance."""
        mock_verify.return_value = VerificationResult(
            syntax_valid=True, tests_run=2, tests_passed=2
        )
        logger = MagicMock()
        logger.status.return_value.__enter__ = MagicMock(return_value=None)
        logger.status.return_value.__exit__ = MagicMock(return_value=False)
        problem = _make_problem()

        result = verify_solution_with_progress(logger, "def solution(): pass", problem)

        assert isinstance(result, VerificationResult)
        assert result.syntax_valid is True

    @patch("algo_atlas.cli.workflows.verify_solution")
    @patch("algo_atlas.cli.workflows.generate_expected_outputs", return_value=None)
    def test_verify_returns_result_on_syntax_failure(self, mock_gen_out, mock_verify):
        """verify_solution_with_progress returns VerificationResult even on failure."""
        mock_verify.return_value = VerificationResult(
            syntax_valid=False, syntax_error="SyntaxError: invalid syntax"
        )
        logger = MagicMock()
        logger.status.return_value.__enter__ = MagicMock(return_value=None)
        logger.status.return_value.__exit__ = MagicMock(return_value=False)
        problem = _make_problem()

        result = verify_solution_with_progress(logger, "def bad(: pass", problem)

        assert isinstance(result, VerificationResult)
        assert result.syntax_valid is False


class TestRunWorkflowPartialSave:
    """Tests for run_workflow branching on partial_save flag (SAVE-01, SAVE-02, SAVE-04)."""

    def _make_failing_verification(self):
        """VerificationResult with tests failing but syntax valid."""
        return VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=1
        )

    def _make_syntax_error_verification(self):
        """VerificationResult with syntax error."""
        return VerificationResult(
            syntax_valid=False, syntax_error="SyntaxError: invalid syntax"
        )

    def _make_passing_verification(self):
        """VerificationResult with all tests passing."""
        return VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=3
        )

    @patch("algo_atlas.cli.workflows.verify_solution_with_progress")
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    def test_hard_aborts_on_test_failure_without_flag(
        self, mock_code, mock_scrape, mock_verify
    ):
        """SAVE-01: run_workflow returns False on test failure without --partial-save."""
        mock_scrape.return_value = _make_problem()
        mock_verify.return_value = self._make_failing_verification()
        logger = MagicMock()

        result = run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            non_interactive=True,
            partial_save=False,
        )

        assert result is False

    @patch("algo_atlas.cli.workflows.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.workflows.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.workflows.verify_solution_with_progress")
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    def test_continues_on_test_failure_with_flag(
        self, mock_code, mock_scrape, mock_verify, mock_gen, mock_save
    ):
        """SAVE-02: run_workflow returns True on test failure with --partial-save."""
        mock_scrape.return_value = _make_problem()
        mock_verify.return_value = self._make_failing_verification()
        logger = MagicMock()

        result = run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            non_interactive=True,
            partial_save=True,
        )

        assert result is True

    @patch("algo_atlas.cli.workflows.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.workflows.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.workflows.verify_solution_with_progress")
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    def test_warning_logged_on_partial_save(
        self, mock_code, mock_scrape, mock_verify, mock_gen, mock_save
    ):
        """SAVE-02: logger.warning called with 'Partial save' when --partial-save active."""
        mock_scrape.return_value = _make_problem()
        mock_verify.return_value = self._make_failing_verification()
        logger = MagicMock()

        run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            non_interactive=True,
            partial_save=True,
        )

        warning_calls = [str(c) for c in logger.warning.call_args_list]
        assert any("Partial save" in c or "partial save" in c.lower() for c in warning_calls)

    @patch("algo_atlas.cli.workflows.verify_solution_with_progress")
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    def test_hard_aborts_on_syntax_error_with_flag(
        self, mock_code, mock_scrape, mock_verify
    ):
        """SAVE-04: run_workflow returns False on syntax error even with --partial-save."""
        mock_scrape.return_value = _make_problem()
        mock_verify.return_value = self._make_syntax_error_verification()
        logger = MagicMock()

        result = run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            non_interactive=True,
            partial_save=True,
        )

        assert result is False

    @patch("algo_atlas.cli.workflows.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.workflows.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.workflows.verify_solution_with_progress")
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    def test_full_success_does_not_warn(
        self, mock_code, mock_scrape, mock_verify, mock_gen, mock_save
    ):
        """Full success (all tests pass) does not log partial-save warning."""
        mock_scrape.return_value = _make_problem()
        mock_verify.return_value = self._make_passing_verification()
        logger = MagicMock()

        result = run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            non_interactive=True,
            partial_save=True,
        )

        assert result is True
        warning_calls = [str(c) for c in logger.warning.call_args_list]
        assert not any("Partial save" in c for c in warning_calls)


class TestBuildReadmeBanner:
    """Tests for build_readme_content banner (SAVE-03)."""

    def _make_problem_data(self) -> ProblemData:
        return _make_problem()

    def test_banner_present_when_counts_provided(self):
        """SAVE-03: Banner starts with '> ...Partial Save...' when counts provided."""
        problem = self._make_problem_data()
        result = build_readme_content(
            problem, "Some documentation", tests_passed=2, tests_run=5
        )
        assert result.startswith("> ")
        assert "Partial Save" in result
        assert "2/5" in result

    def test_banner_absent_when_no_counts(self):
        """SAVE-03: No banner when no counts are provided (full success)."""
        problem = self._make_problem_data()
        result = build_readme_content(problem, "Some documentation")
        assert "Partial Save" not in result
        assert not result.startswith("> ")

    def test_banner_with_hash_documentation(self):
        """Pitfall 4: Banner is first line even when documentation starts with '#'."""
        problem = self._make_problem_data()
        result = build_readme_content(
            problem,
            "# Title\ncontent here",
            tests_passed=1,
            tests_run=3,
        )
        assert result.startswith("> ")
        assert "Partial Save" in result
        # The '#' documentation should still appear after the banner
        assert "# Title" in result

    def test_banner_absent_with_hash_documentation_no_counts(self):
        """Full success with '#' documentation: no banner, documentation returned."""
        problem = self._make_problem_data()
        result = build_readme_content(problem, "# Title\ncontent here")
        assert result.startswith("# Title")
        assert "Partial Save" not in result

    def test_banner_counts_appear_in_message(self):
        """Banner message includes the correct fraction of tests passed."""
        problem = self._make_problem_data()
        result = build_readme_content(
            problem, "doc", tests_passed=0, tests_run=5
        )
        assert "0/5" in result


class TestMainThreadsPartialSave:
    """Tests for main() threading partial_save to run_workflow."""

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=True)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_main_threads_partial_save_non_interactive(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """main() passes partial_save=True to run_workflow in non-interactive path."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url="https://leetcode.com/problems/two-sum/",
            file="solution.py",
            dry_run=False,
            verbose=False,
            language=None,
            partial_save=True,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))

        main()

        mock_run.assert_called_once()
        call_kwargs = mock_run.call_args
        partial_save_val = call_kwargs[1].get("partial_save") or call_kwargs.kwargs.get(
            "partial_save"
        )
        assert partial_save_val is True

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=True)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_main_threads_partial_save_interactive(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """main() passes partial_save to run_workflow in interactive loop."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url=None,
            file=None,
            dry_run=False,
            verbose=False,
            language=None,
            partial_save=True,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))
        logger_instance = mock_log.return_value
        logger_instance.confirm.return_value = False  # exit loop after first iter

        main()

        mock_run.assert_called_once()
        call_kwargs = mock_run.call_args
        partial_save_val = call_kwargs[1].get("partial_save") or call_kwargs.kwargs.get(
            "partial_save"
        )
        assert partial_save_val is True
