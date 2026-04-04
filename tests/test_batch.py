"""Tests for batch processing with partial-save support (SAVE-05)."""

import argparse
import sys
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from algo_atlas.cli.batch import (
    BatchResult,
    display_batch_summary,
    process_batch_item,
    run_batch,
    BatchItem,
)
from algo_atlas.core.scraper import ProblemData
from algo_atlas.core.verifier import VerificationResult


def _make_problem(**kwargs) -> MagicMock:
    """Create a minimal ProblemData mock for testing."""
    problem = MagicMock(spec=ProblemData)
    problem.number = kwargs.get("number", 1)
    problem.title = kwargs.get("title", "Two Sum")
    problem.difficulty = kwargs.get("difficulty", "Easy")
    problem.slug = kwargs.get("slug", "two-sum")
    problem.topic_tags = kwargs.get("topic_tags", ["Array"])
    return problem


def _make_logger():
    """Create a mock logger."""
    logger = MagicMock()
    # Support context manager for progress
    cm = MagicMock()
    cm.__enter__ = MagicMock(return_value=(MagicMock(), MagicMock()))
    cm.__exit__ = MagicMock(return_value=False)
    logger.progress.return_value = cm
    return logger


class TestBatchResultPartialSave:
    """Tests for BatchResult.partial_save field."""

    def test_batch_result_partial_save_default_false(self):
        """BatchResult.partial_save defaults to False."""
        result = BatchResult(url="https://leetcode.com/problems/two-sum/", success=True)
        assert result.partial_save is False

    def test_batch_result_partial_save_set(self):
        """BatchResult.partial_save can be explicitly set to True."""
        result = BatchResult(
            url="https://leetcode.com/problems/two-sum/",
            success=True,
            partial_save=True,
        )
        assert result.partial_save is True


class TestProcessBatchItem:
    """Tests for process_batch_item with partial_save parameter."""

    @patch("algo_atlas.cli.batch.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.batch.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.batch.verify_solution_with_progress")
    @patch("algo_atlas.cli.batch.scrape_problem_with_progress")
    def test_process_batch_item_test_failure_without_flag(
        self, mock_scrape, mock_verify, mock_gen_docs, mock_save, tmp_path
    ):
        """Without --partial-save, test failure returns success=False."""
        problem = _make_problem()
        mock_scrape.return_value = problem
        mock_verify.return_value = VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=1
        )

        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(nums, target): pass")
        item = BatchItem(url="https://leetcode.com/problems/two-sum/", solution_path=solution_file)

        logger = _make_logger()
        result = process_batch_item(
            logger=logger,
            vault_path=tmp_path,
            item=item,
            item_num=1,
            total=1,
            partial_save=False,
        )

        assert result.success is False
        assert "Tests failed" in result.error

    @patch("algo_atlas.cli.batch.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.batch.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.batch.verify_solution_with_progress")
    @patch("algo_atlas.cli.batch.scrape_problem_with_progress")
    def test_process_batch_item_test_failure_with_flag(
        self, mock_scrape, mock_verify, mock_gen_docs, mock_save, tmp_path
    ):
        """With --partial-save, test failure returns success=True, partial_save=True."""
        problem = _make_problem()
        mock_scrape.return_value = problem
        mock_verify.return_value = VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=1
        )

        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(nums, target): pass")
        item = BatchItem(url="https://leetcode.com/problems/two-sum/", solution_path=solution_file)

        logger = _make_logger()
        result = process_batch_item(
            logger=logger,
            vault_path=tmp_path,
            item=item,
            item_num=1,
            total=1,
            partial_save=True,
        )

        assert result.success is True
        assert result.partial_save is True

    @patch("algo_atlas.cli.batch.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.batch.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.batch.verify_solution_with_progress")
    @patch("algo_atlas.cli.batch.scrape_problem_with_progress")
    def test_process_batch_item_syntax_error_with_flag(
        self, mock_scrape, mock_verify, mock_gen_docs, mock_save, tmp_path
    ):
        """With --partial-save, syntax error still returns success=False (SAVE-04)."""
        problem = _make_problem()
        mock_scrape.return_value = problem
        mock_verify.return_value = VerificationResult(
            syntax_valid=False,
            syntax_error="SyntaxError: invalid syntax at line 1",
        )

        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(: pass")
        item = BatchItem(url="https://leetcode.com/problems/two-sum/", solution_path=solution_file)

        logger = _make_logger()
        result = process_batch_item(
            logger=logger,
            vault_path=tmp_path,
            item=item,
            item_num=1,
            total=1,
            partial_save=True,
        )

        assert result.success is False
        assert "Syntax error" in result.error

    @patch("algo_atlas.cli.batch.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.batch.generate_docs_with_progress", return_value="# Doc")
    @patch("algo_atlas.cli.batch.verify_solution_with_progress")
    @patch("algo_atlas.cli.batch.scrape_problem_with_progress")
    def test_process_batch_item_full_success(
        self, mock_scrape, mock_verify, mock_gen_docs, mock_save, tmp_path
    ):
        """Full success (all tests pass) returns success=True, partial_save=False."""
        problem = _make_problem()
        mock_scrape.return_value = problem
        mock_verify.return_value = VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=3
        )

        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(nums, target): return [0, 1]")
        item = BatchItem(url="https://leetcode.com/problems/two-sum/", solution_path=solution_file)

        logger = _make_logger()
        result = process_batch_item(
            logger=logger,
            vault_path=tmp_path,
            item=item,
            item_num=1,
            total=1,
            partial_save=False,
        )

        assert result.success is True
        assert result.partial_save is False

    @patch("algo_atlas.cli.batch.save_to_vault", return_value=True)
    @patch("algo_atlas.cli.batch.generate_docs_with_progress")
    @patch("algo_atlas.cli.batch.verify_solution_with_progress")
    @patch("algo_atlas.cli.batch.scrape_problem_with_progress")
    def test_process_batch_item_partial_save_calls_generate_with_counts(
        self, mock_scrape, mock_verify, mock_gen_docs, mock_save, tmp_path
    ):
        """With --partial-save and test failure, generate_docs called with tests_passed/tests_run."""
        problem = _make_problem()
        mock_scrape.return_value = problem
        mock_verify.return_value = VerificationResult(
            syntax_valid=True, tests_run=3, tests_passed=1
        )
        mock_gen_docs.return_value = "# Doc"

        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(nums, target): pass")
        item = BatchItem(url="https://leetcode.com/problems/two-sum/", solution_path=solution_file)

        logger = _make_logger()
        process_batch_item(
            logger=logger,
            vault_path=tmp_path,
            item=item,
            item_num=1,
            total=1,
            partial_save=True,
        )

        mock_gen_docs.assert_called_once()
        call_kwargs = mock_gen_docs.call_args
        assert call_kwargs.kwargs.get("tests_passed") == 1
        assert call_kwargs.kwargs.get("tests_run") == 3


class TestDisplayBatchSummary:
    """Tests for display_batch_summary three-bucket output."""

    def test_display_batch_summary_three_buckets(self):
        """display_batch_summary shows all three categories when present."""
        results = [
            BatchResult(url="u1", success=True, partial_save=False, problem_title="1. Two Sum"),
            BatchResult(url="u2", success=True, partial_save=True, problem_title="2. Add Two Numbers"),
            BatchResult(url="u3", success=False, error="Tests failed: 0/3 passed", problem_title="3. LRU Cache"),
        ]
        logger = _make_logger()

        display_batch_summary(logger, results, 3)

        # success
        logger.success.assert_any_call("Successful: 1")
        # partial
        logger.warning.assert_any_call("Partial saves: 1")
        # failed
        logger.error.assert_any_call("Failed: 1")

    def test_display_batch_summary_partial_count(self):
        """display_batch_summary shows 'Partial saves: N' via logger.warning."""
        results = [
            BatchResult(url="u1", success=True, partial_save=True, problem_title="1. Two Sum"),
        ]
        logger = _make_logger()

        display_batch_summary(logger, results, 1)

        warning_calls = [str(c) for c in logger.warning.call_args_list]
        assert any("Partial saves:" in c for c in warning_calls)

    def test_display_batch_summary_no_partial_omits_section(self):
        """display_batch_summary does NOT show partial section when none present."""
        results = [
            BatchResult(url="u1", success=True, partial_save=False, problem_title="1. Two Sum"),
        ]
        logger = _make_logger()

        display_batch_summary(logger, results, 1)

        warning_calls = [str(c) for c in logger.warning.call_args_list]
        assert not any("Partial saves:" in c for c in warning_calls)


class TestRunBatchThreading:
    """Tests for run_batch threading partial_save from args to process_batch_item."""

    @patch("algo_atlas.cli.batch.display_batch_summary")
    @patch("algo_atlas.cli.batch.process_batch_item")
    @patch("algo_atlas.cli.batch.parse_batch_file")
    @patch("algo_atlas.cli.input_handlers.get_language_choice", return_value="python3")
    def test_run_batch_threads_partial_save(
        self, mock_lang, mock_parse, mock_process, mock_display, tmp_path
    ):
        """run_batch passes partial_save=True from args to process_batch_item."""
        solution_file = tmp_path / "solution.py"
        solution_file.write_text("def twoSum(nums, target): return [0, 1]")

        mock_parse.return_value = [
            BatchItem(
                url="https://leetcode.com/problems/two-sum/",
                solution_path=solution_file,
            )
        ]
        mock_process.return_value = BatchResult(url="https://leetcode.com/problems/two-sum/", success=True)

        args = argparse.Namespace(
            file=str(tmp_path / "batch.txt"),
            language="python3",
            skip_verification=False,
            dry_run=False,
            continue_on_error=False,
            partial_save=True,
            verbose=False,
        )

        logger = _make_logger()
        run_batch(logger, tmp_path, args)

        mock_process.assert_called_once()
        call_kwargs = mock_process.call_args
        assert call_kwargs.kwargs.get("partial_save") is True
