"""Tests for the CLI module."""

import argparse
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from algo_atlas.cli import (
    BatchItem,
    BatchResult,
    _parse_json_batch,
    _parse_text_batch,
    parse_args,
    parse_batch_file,
)
from algo_atlas.cli.workflows import run_workflow
from algo_atlas.core.verifier import VerificationResult


class TestParseArgs:
    """Tests for parse_args function."""

    def test_no_args(self):
        """Test default behavior with no arguments."""
        with patch.object(sys, "argv", ["algo-atlas"]):
            args = parse_args()
            assert args.dry_run is False

    def test_dry_run_flag(self):
        """Test --dry-run flag."""
        with patch.object(sys, "argv", ["algo-atlas", "--dry-run"]):
            args = parse_args()
            assert args.dry_run is True

    def test_help_flag(self):
        """Test --help flag exits cleanly."""
        with patch.object(sys, "argv", ["algo-atlas", "--help"]):
            try:
                parse_args()
            except SystemExit as e:
                assert e.code == 0

    def test_batch_command(self):
        """Test batch command parsing."""
        with patch.object(sys, "argv", ["algo-atlas", "batch", "batch.txt"]):
            args = parse_args()
            assert args.command == "batch"
            assert args.file == "batch.txt"
            assert args.dry_run is False
            assert args.skip_verification is False
            assert args.continue_on_error is False

    def test_batch_with_flags(self):
        """Test batch command with all flags."""
        with patch.object(
            sys,
            "argv",
            [
                "algo-atlas",
                "batch",
                "batch.json",
                "--dry-run",
                "--skip-verification",
                "--continue-on-error",
            ],
        ):
            args = parse_args()
            assert args.command == "batch"
            assert args.file == "batch.json"
            assert args.dry_run is True
            assert args.skip_verification is True
            assert args.continue_on_error is True

    def test_search_command(self):
        """Test search command parsing."""
        with patch.object(sys, "argv", ["algo-atlas", "search", "two-sum"]):
            args = parse_args()
            assert args.command == "search"
            assert args.query == "two-sum"

    def test_url_positional(self):
        """Test URL-only positional arg."""
        with patch.object(
            sys, "argv", ["algo-atlas", "https://leetcode.com/problems/two-sum/"]
        ):
            args = parse_args()
            assert args.url == "https://leetcode.com/problems/two-sum/"
            assert args.file is None
            assert args.command is None

    def test_url_and_file_positionals(self):
        """Test both URL and file positional args."""
        with patch.object(
            sys,
            "argv",
            ["algo-atlas", "https://leetcode.com/problems/two-sum/", "solution.py"],
        ):
            args = parse_args()
            assert args.url == "https://leetcode.com/problems/two-sum/"
            assert args.file == "solution.py"

    def test_no_args_has_url_none(self):
        """Test no args gives url=None, file=None."""
        with patch.object(sys, "argv", ["algo-atlas"]):
            args = parse_args()
            assert args.url is None
            assert args.file is None

    def test_url_does_not_consume_batch(self):
        """Test batch subcommand is not consumed as url positional."""
        with patch.object(sys, "argv", ["algo-atlas", "batch", "batch.txt"]):
            args = parse_args()
            assert args.command == "batch"

    def test_url_does_not_consume_search(self):
        """Test search subcommand is not consumed as url positional."""
        with patch.object(sys, "argv", ["algo-atlas", "search", "foo"]):
            args = parse_args()
            assert args.command == "search"
            assert args.query == "foo"

    def test_status_command(self):
        """Test status subcommand still works with positional args on root."""
        with patch.object(sys, "argv", ["algo-atlas", "status"]):
            args = parse_args()
            assert args.command == "status"

    def test_url_with_dry_run(self):
        """Test positional args alongside --dry-run flag."""
        with patch.object(
            sys,
            "argv",
            [
                "algo-atlas",
                "--dry-run",
                "https://leetcode.com/problems/two-sum/",
                "sol.py",
            ],
        ):
            args = parse_args()
            assert args.dry_run is True
            assert args.url == "https://leetcode.com/problems/two-sum/"
            assert args.file == "sol.py"

    def test_partial_save_flag_default_false(self):
        """Test --partial-save defaults to False."""
        with patch.object(sys, "argv", ["algo-atlas"]):
            args = parse_args()
            assert args.partial_save is False

    def test_partial_save_flag(self):
        """Test --partial-save flag sets partial_save to True."""
        with patch.object(sys, "argv", ["algo-atlas", "--partial-save"]):
            args = parse_args()
            assert args.partial_save is True

    def test_batch_partial_save_flag(self):
        """Test --partial-save flag on batch subcommand."""
        with patch.object(
            sys, "argv", ["algo-atlas", "batch", "file.txt", "--partial-save"]
        ):
            args = parse_args()
            assert args.partial_save is True


class TestBatchItem:
    """Tests for BatchItem dataclass."""

    def test_create_batch_item(self):
        """Test creating a BatchItem."""
        item = BatchItem(
            url="https://leetcode.com/problems/two-sum/",
            solution_path=Path("/path/to/solution.py"),
        )
        assert item.url == "https://leetcode.com/problems/two-sum/"
        assert item.solution_path == Path("/path/to/solution.py")


class TestBatchResult:
    """Tests for BatchResult dataclass."""

    def test_success_result(self):
        """Test successful BatchResult."""
        result = BatchResult(
            url="https://leetcode.com/problems/two-sum/",
            success=True,
            problem_title="1. Two Sum",
        )
        assert result.success is True
        assert result.error is None

    def test_failure_result(self):
        """Test failed BatchResult."""
        result = BatchResult(
            url="https://leetcode.com/problems/two-sum/",
            success=False,
            error="Failed to scrape",
        )
        assert result.success is False
        assert result.error == "Failed to scrape"


class TestParseTextBatch:
    """Tests for _parse_text_batch function."""

    def test_parse_basic_text(self, tmp_path):
        """Test parsing basic text format."""
        content = """https://leetcode.com/problems/two-sum/, solution1.py
https://leetcode.com/problems/valid-parentheses/, solution2.py"""

        items = _parse_text_batch(content, tmp_path)

        assert len(items) == 2
        assert items[0].url == "https://leetcode.com/problems/two-sum/"
        assert items[0].solution_path == tmp_path / "solution1.py"
        assert items[1].url == "https://leetcode.com/problems/valid-parentheses/"
        assert items[1].solution_path == tmp_path / "solution2.py"

    def test_parse_with_comments(self, tmp_path):
        """Test parsing text with comment lines."""
        content = """# This is a comment
https://leetcode.com/problems/two-sum/, solution.py
# Another comment"""

        items = _parse_text_batch(content, tmp_path)

        assert len(items) == 1
        assert items[0].url == "https://leetcode.com/problems/two-sum/"

    def test_parse_with_empty_lines(self, tmp_path):
        """Test parsing text with empty lines."""
        content = """https://leetcode.com/problems/two-sum/, solution1.py

https://leetcode.com/problems/valid-parentheses/, solution2.py

"""

        items = _parse_text_batch(content, tmp_path)

        assert len(items) == 2

    def test_parse_with_absolute_path(self, tmp_path):
        """Test parsing text with absolute path."""
        content = f"https://leetcode.com/problems/two-sum/, {tmp_path / 'solution.py'}"

        items = _parse_text_batch(content, tmp_path)

        assert len(items) == 1
        assert items[0].solution_path == tmp_path / "solution.py"

    def test_parse_invalid_format(self, tmp_path):
        """Test parsing invalid format raises error."""
        content = "https://leetcode.com/problems/two-sum/"  # Missing solution path

        with pytest.raises(ValueError, match="Expected 'URL, solution_path' format"):
            _parse_text_batch(content, tmp_path)

    def test_parse_empty_url(self, tmp_path):
        """Test parsing with empty URL raises error."""
        content = ", solution.py"

        with pytest.raises(ValueError, match="Missing URL"):
            _parse_text_batch(content, tmp_path)


class TestParseJsonBatch:
    """Tests for _parse_json_batch function."""

    def test_parse_basic_json(self, tmp_path):
        """Test parsing basic JSON format."""
        content = json.dumps(
            [
                {
                    "url": "https://leetcode.com/problems/two-sum/",
                    "solution": "solution1.py",
                },
                {
                    "url": "https://leetcode.com/problems/valid-parentheses/",
                    "solution": "solution2.py",
                },
            ]
        )

        items = _parse_json_batch(content, tmp_path)

        assert len(items) == 2
        assert items[0].url == "https://leetcode.com/problems/two-sum/"
        assert items[0].solution_path == tmp_path / "solution1.py"

    def test_parse_invalid_json(self, tmp_path):
        """Test parsing invalid JSON raises error."""
        content = "not valid json"

        with pytest.raises(ValueError, match="Invalid JSON format"):
            _parse_json_batch(content, tmp_path)

    def test_parse_not_array(self, tmp_path):
        """Test parsing non-array JSON raises error."""
        content = json.dumps({"url": "...", "solution": "..."})

        with pytest.raises(ValueError, match="must contain an array"):
            _parse_json_batch(content, tmp_path)

    def test_parse_missing_url(self, tmp_path):
        """Test parsing with missing URL raises error."""
        content = json.dumps([{"solution": "solution.py"}])

        with pytest.raises(ValueError, match="missing 'url' field"):
            _parse_json_batch(content, tmp_path)

    def test_parse_missing_solution(self, tmp_path):
        """Test parsing with missing solution raises error."""
        content = json.dumps([{"url": "https://leetcode.com/problems/two-sum/"}])

        with pytest.raises(ValueError, match="missing 'solution' field"):
            _parse_json_batch(content, tmp_path)


class TestParseBatchFile:
    """Tests for parse_batch_file function."""

    def test_parse_text_file(self, tmp_path):
        """Test parsing .txt batch file."""
        batch_file = tmp_path / "batch.txt"
        batch_file.write_text("https://leetcode.com/problems/two-sum/, solution.py\n")

        items = parse_batch_file(batch_file)

        assert len(items) == 1
        assert items[0].url == "https://leetcode.com/problems/two-sum/"

    def test_parse_json_file(self, tmp_path):
        """Test parsing .json batch file."""
        batch_file = tmp_path / "batch.json"
        batch_file.write_text(
            json.dumps(
                [
                    {
                        "url": "https://leetcode.com/problems/two-sum/",
                        "solution": "solution.py",
                    }
                ]
            )
        )

        items = parse_batch_file(batch_file)

        assert len(items) == 1
        assert items[0].url == "https://leetcode.com/problems/two-sum/"

    def test_parse_nonexistent_file(self, tmp_path):
        """Test parsing nonexistent file raises error."""
        batch_file = tmp_path / "nonexistent.txt"

        with pytest.raises(ValueError, match="Batch file not found"):
            parse_batch_file(batch_file)

    def test_parse_csv_as_text(self, tmp_path):
        """Test parsing .csv file as text format."""
        batch_file = tmp_path / "batch.csv"
        batch_file.write_text("https://leetcode.com/problems/two-sum/, solution.py\n")

        items = parse_batch_file(batch_file)

        assert len(items) == 1


class TestRunWorkflowNonInteractive:
    """Tests for run_workflow() non-interactive mode."""

    @patch("algo_atlas.cli.workflows.save_to_vault")
    @patch("algo_atlas.cli.workflows.generate_docs_with_progress")
    @patch(
        "algo_atlas.cli.workflows.verify_solution_with_progress",
        return_value=VerificationResult(
            syntax_valid=True, tests_run=1, tests_passed=1
        ),
    )
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    @patch("algo_atlas.cli.workflows.get_leetcode_url")
    def test_skips_url_prompt(
        self, mock_get_url, mock_get_code, mock_scrape, mock_verify, mock_gen, mock_save
    ):
        """URL positional bypasses get_leetcode_url prompt."""
        mock_scrape.return_value = MagicMock(number=1, title="Two Sum")
        mock_gen.return_value = "# Doc"
        mock_save.return_value = True
        logger = MagicMock()

        run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            file=None,
            non_interactive=True,
        )
        mock_get_url.assert_not_called()

    def test_file_not_found_returns_false(self, tmp_path):
        """Non-interactive mode with nonexistent file returns False."""
        logger = MagicMock()

        with patch("algo_atlas.cli.workflows.scrape_problem_with_progress") as mock_scrape:
            mock_scrape.return_value = MagicMock(number=1, title="Two Sum")
            result = run_workflow(
                logger,
                tmp_path,
                url="https://leetcode.com/problems/two-sum/",
                file=str(tmp_path / "nonexistent.py"),
                non_interactive=True,
            )
        assert result is False

    @patch("algo_atlas.cli.workflows.generate_docs_with_progress", return_value="# Doc")
    @patch(
        "algo_atlas.cli.workflows.verify_solution_with_progress",
        return_value=VerificationResult(
            syntax_valid=False, syntax_error="SyntaxError"
        ),
    )
    @patch(
        "algo_atlas.cli.workflows.get_solution_code", return_value="def solution(): pass"
    )
    @patch("algo_atlas.cli.workflows.scrape_problem_with_progress")
    def test_confirm_suppressed_on_verification_failure(
        self, mock_scrape, mock_get_code, mock_verify, mock_gen
    ):
        """Non-interactive mode returns False on verification failure without confirm."""
        mock_scrape.return_value = MagicMock(number=1, title="Two Sum")
        logger = MagicMock()

        result = run_workflow(
            logger,
            Path("/fake/vault"),
            url="https://leetcode.com/problems/two-sum/",
            file=None,
            non_interactive=True,
        )
        assert result is False
        logger.confirm.assert_not_called()


class TestMainNonInteractive:
    """Tests for main() non-interactive mode (CLI-03, D-02)."""

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=True)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_success_no_loop(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """Non-interactive success: single call, no loop, clean exit."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url="https://leetcode.com/problems/two-sum/",
            file="solution.py",
            dry_run=False,
            verbose=False,
            language=None,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))

        main()  # should not raise

        mock_run.assert_called_once()
        call_kwargs = mock_run.call_args
        assert (
            call_kwargs[1].get("url")
            == "https://leetcode.com/problems/two-sum/"
            or call_kwargs.kwargs.get("url")
            == "https://leetcode.com/problems/two-sum/"
        )

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=False)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_failure_exits_1(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """Non-interactive failure: sys.exit(1) per D-02."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url="https://leetcode.com/problems/two-sum/",
            file="solution.py",
            dry_run=False,
            verbose=False,
            language=None,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))

        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 1

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=True)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_url_only_bypasses_loop(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """URL-only invocation still bypasses loop per D-05."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url="https://leetcode.com/problems/two-sum/",
            file=None,
            dry_run=False,
            verbose=False,
            language=None,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))

        main()

        mock_run.assert_called_once()
        logger_instance = mock_log.return_value
        # confirm("Process another problem?") should NOT have been called
        for call in logger_instance.confirm.call_args_list:
            assert "Process another" not in str(call)


class TestMainInteractive:
    """Tests for main() interactive mode (CLI-04)."""

    @patch("algo_atlas.cli.workflows.parse_args")
    @patch("algo_atlas.cli.workflows.startup_checks")
    @patch("algo_atlas.cli.workflows.run_workflow", return_value=True)
    @patch("algo_atlas.cli.workflows.get_language_choice", return_value="python3")
    @patch("algo_atlas.cli.workflows.get_logger")
    def test_interactive_enters_loop(
        self, mock_log, mock_lang, mock_run, mock_startup, mock_args
    ):
        """Interactive mode (no positional args) enters while loop with confirm."""
        from algo_atlas.cli.workflows import main

        mock_args.return_value = argparse.Namespace(
            command=None,
            url=None,
            file=None,
            dry_run=False,
            verbose=False,
            language=None,
        )
        mock_startup.return_value = (True, Path("/fake/vault"))
        logger_instance = mock_log.return_value
        logger_instance.confirm.return_value = False  # Exit loop after first iter

        main()

        mock_run.assert_called_once()
        logger_instance.confirm.assert_called_with(
            "Process another problem?", default=True
        )
