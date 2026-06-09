"""Workflow orchestration for AlgoAtlas CLI."""

import argparse
import sys
from pathlib import Path
from typing import Optional

from algo_atlas.config.settings import get_settings
from algo_atlas.core.generator import (
    build_readme_content,
    generate_documentation,
    generate_expected_outputs,
)
from algo_atlas.core.scraper import ProblemData, scrape_problem
from algo_atlas.core.verifier import VerificationResult, verify_solution
from algo_atlas.utils.file_manager import (
    check_gh_installed,
    check_problem_exists,
    checkout_main,
    commit_changes,
    create_and_checkout_branch,
    create_problem_folder,
    create_pull_request,
    ensure_labels_exist,
    generate_branch_name,
    get_pr_labels,
    list_all_topics,
    push_branch,
    save_markdown,
    save_solution_file,
    search_problems,
    stage_files,
    update_vault_readme,
    validate_vault_repo,
)
from algo_atlas.cli.args import parse_args
from algo_atlas.cli.input_handlers import (
    get_language_choice,
    get_leetcode_url,
    get_solution_code,
    startup_checks,
)
from algo_atlas.utils.logger import get_logger


def scrape_problem_with_progress(
    logger,
    url: str,
    language: Optional[str] = None,
    no_cache: bool = False,
) -> Optional[ProblemData]:
    """Scrape problem with progress indication.

    Args:
        logger: Logger instance.
        url: LeetCode problem URL.
        language: Language slug. Defaults to Python when None.
        no_cache: When True, bypass cache read (still re-caches after scrape).

    Returns:
        ProblemData or None if failed.
    """
    logger.blank()

    with logger.status("Scraping problem from LeetCode..."):
        problem = scrape_problem(url, language=language, no_cache=no_cache)

    if problem:
        logger.success(
            f"Found: {problem.number}. {problem.title} ({problem.difficulty})"
        )
        logger.info(f"Topics: {', '.join(problem.topic_tags)}")
        return problem
    else:
        logger.error("Failed to scrape problem")
        logger.info("Check URL and try again")
        return None


def verify_solution_with_progress(
    logger,
    solution_code: str,
    problem: ProblemData,
    language: Optional[str] = None,
) -> "VerificationResult":
    """Verify solution with progress indication.

    Args:
        logger: Logger instance.
        solution_code: Solution code.
        problem: Scraped problem data.
        language: Language slug. Defaults to Python when None.

    Returns:
        VerificationResult with complete verification status.
    """
    logger.blank()

    # Try to get expected outputs from Claude for additional test cases
    expected_outputs = None
    if problem.test_cases:
        with logger.status("Generating expected outputs for test cases..."):
            expected_outputs = generate_expected_outputs(problem, problem.test_cases)

    with logger.status("Verifying solution..."):
        result = verify_solution(
            solution_code,
            problem.test_cases,
            problem.examples,
            expected_outputs,
            language=language,
        )

    if not result.syntax_valid:
        logger.error(f"Syntax error: {result.syntax_error}")

    if result.syntax_valid:
        logger.success("Syntax valid")

    if result.tests_run > 0:
        if result.all_passed:
            logger.success(
                f"All tests passed ({result.tests_passed}/{result.tests_run})"
            )
        else:
            logger.warning(f"Tests: {result.tests_passed}/{result.tests_run} passed")
            for i, tr in enumerate(result.test_results):
                if not tr.passed:
                    logger.error(
                        f"  Test {i+1}: expected {tr.expected}, got {tr.actual}"
                    )
                    if tr.error:
                        logger.error(f"    Error: {tr.error}")

    return result


def generate_docs_with_progress(
    logger,
    problem: ProblemData,
    solution_code: str,
    tests_passed: Optional[int] = None,
    tests_run: Optional[int] = None,
) -> Optional[str]:
    """Generate documentation with progress indication.

    Args:
        logger: Logger instance.
        problem: Problem data.
        solution_code: Solution code.
        tests_passed: Number of tests passed (for partial-save banner).
        tests_run: Total tests run (for partial-save banner).

    Returns:
        Generated markdown or None if failed.
    """
    logger.blank()

    with logger.status("Generating documentation with Claude..."):
        result = generate_documentation(problem, solution_code)

    if result.success and result.content:
        logger.success("Documentation generated")
        return build_readme_content(
            problem, result.content, tests_passed=tests_passed, tests_run=tests_run
        )
    else:
        logger.error(f"Generation failed: {result.error}")
        return None


def save_to_vault(
    logger,
    vault_path: Path,
    problem: ProblemData,
    solution_code: str,
    documentation: str,
    leetcode_url: str,
    language: Optional[str] = None,
) -> bool:
    """Save solution and documentation to vault with git workflow.

    Creates a new branch, saves files, commits, pushes, and creates PR.

    Args:
        logger: Logger instance.
        vault_path: Path to vault.
        problem: Problem data.
        solution_code: Solution code.
        documentation: Generated documentation.
        leetcode_url: URL to the LeetCode problem.
        language: Language slug. Defaults to Python when None.

    Returns:
        True if saved successfully.
    """
    logger.blank()
    logger.step("Saving to vault...")

    # Resolve solution filename from language
    from algo_atlas.languages import default_language
    from algo_atlas.languages import get_language as _get_lang

    lang = _get_lang(language) if language else default_language()
    solution_filename = lang.info().solution_filename

    # Check if problem already exists (used for labels and info)
    existing = check_problem_exists(vault_path, problem.number)
    is_new_solution = existing is None
    if existing:
        logger.info(f"Note: Problem exists at {existing}")
        logger.info("Creating new branch for alternative solution...")

    # Generate and create branch
    branch_name = generate_branch_name(problem.number, problem.title)
    logger.step(f"Creating branch: {branch_name}")

    success, msg = create_and_checkout_branch(vault_path, branch_name)
    if not success:
        logger.error(msg)
        return False
    logger.success(msg)

    # Create problem folder
    folder = create_problem_folder(
        vault_path,
        problem.number,
        problem.title,
        problem.difficulty,
    )

    if not folder:
        logger.error("Failed to create problem folder")
        checkout_main(vault_path)
        return False

    # Save solution
    solution_path = folder / solution_filename
    if save_solution_file(folder, solution_code, filename=solution_filename):
        logger.success(f"Saved: {solution_path}")
    else:
        logger.error(f"Failed to save {solution_filename}")
        checkout_main(vault_path)
        return False

    # Save documentation
    readme_path = folder / "README.md"
    if save_markdown(folder, documentation):
        logger.success(f"Saved: {readme_path}")
    else:
        logger.error("Failed to save README.md")
        checkout_main(vault_path)
        return False

    # Update vault stats
    vault_readme_path = vault_path / "README.md"
    success, msg = update_vault_readme(vault_path)
    if success:
        logger.success(msg)
    else:
        logger.warning(msg)

    # Stage files (include vault README if it exists)
    files_to_stage = [solution_path, readme_path]
    if vault_readme_path.exists():
        files_to_stage.append(vault_readme_path)
    success, msg = stage_files(vault_path, files_to_stage)
    if not success:
        logger.error(msg)
        checkout_main(vault_path)
        return False

    # Commit changes
    success, msg = commit_changes(vault_path, problem.number, problem.title)
    if not success:
        logger.error(msg)
        checkout_main(vault_path)
        return False
    logger.success(msg)

    # Push branch
    with logger.status("Pushing to remote..."):
        push_success, msg = push_branch(vault_path, branch_name)
    if not push_success:
        logger.error(msg)
        logger.info("Files saved locally. Push manually with:")
        logger.info(f"  cd {vault_path} && git push -u origin {branch_name}")
    else:
        logger.success(msg)

    # Switch back to main
    checkout_main(vault_path)

    # Create PR if push was successful and gh is available
    pr_url = None
    if push_success and check_gh_installed():
        # Ensure labels exist in the repo
        ensure_labels_exist(vault_path)

        # Get labels for this PR
        labels = get_pr_labels(problem.difficulty, is_new_solution)

        with logger.status("Creating pull request..."):
            success, result = create_pull_request(
                vault_path,
                branch_name,
                problem.number,
                problem.title,
                problem.difficulty,
                problem.topic_tags,
                leetcode_url,
                labels=labels,
            )
        if success:
            pr_url = result
            logger.success(f"PR created: {pr_url}")
            logger.info(f"Labels: {', '.join(labels)}")
        else:
            logger.warning(f"Could not create PR: {result}")
            logger.info("Create PR manually at your vault repository")

    logger.blank()
    logger.success(f"Problem saved to: {folder}")
    logger.info(f"Branch: {branch_name}")
    if pr_url:
        logger.info(f"PR: {pr_url}")
    elif push_success:
        logger.info("Create a PR to merge into main")

    return True


def display_dry_run_output(
    logger,
    problem: ProblemData,
    solution_code: str,
    documentation: str,
    language: Optional[str] = None,
) -> None:
    """Display generated documentation in dry-run mode.

    Args:
        logger: Logger instance.
        problem: Problem data.
        solution_code: Solution code.
        documentation: Generated documentation.
        language: Language slug. Defaults to Python when None.
    """
    from algo_atlas.languages import default_language
    from algo_atlas.languages import get_language as _get_lang

    lang = _get_lang(language) if language else default_language()
    solution_filename = lang.info().solution_filename

    logger.blank()
    logger.header("DRY RUN OUTPUT")
    logger.blank()

    logger.info(
        f"Would save to: {problem.difficulty}/{problem.number}. {problem.title}/"
    )
    logger.blank()

    logger.step(f"{solution_filename}:")
    logger.blank()
    print(solution_code)
    logger.blank()

    logger.step("README.md:")
    logger.blank()
    print(documentation)
    logger.blank()

    logger.success("Dry run complete - no files were saved")


def run_workflow(
    logger,
    vault_path: Optional[Path],
    dry_run: bool = False,
    language: Optional[str] = None,
    url: Optional[str] = None,
    file: Optional[str] = None,
    non_interactive: bool = False,
    partial_save: bool = False,
    no_cache: bool = False,
) -> bool:
    """Run the main workflow for one problem.

    Args:
        logger: Logger instance.
        vault_path: Path to vault (None if dry-run).
        dry_run: If True, preview output without saving.
        language: Language slug. Defaults to Python when None.
        url: Pre-supplied URL (bypasses prompt). None for interactive.
        file: Pre-supplied solution file path (bypasses prompt).
            None for interactive.
        non_interactive: If True, suppress confirm() prompts and auto-fail.
        partial_save: If True, save docs with warning when tests fail (SAVE-01/02).
        no_cache: If True, bypass cache for this run (CACHE-03).

    Returns:
        True if workflow completed successfully.
    """
    # Get URL — skip prompt if pre-supplied
    if url is None:
        url = get_leetcode_url(logger)
    if not url:
        return False

    # Scrape problem
    problem = scrape_problem_with_progress(
        logger, url, language=language, no_cache=no_cache
    )
    if not problem:
        return False

    # Get solution code — skip prompt if file pre-supplied
    if file is not None:
        path = Path(file)
        if not path.exists():
            logger.error(f"File not found: {path}")
            return False
        try:
            solution_code = path.read_text(encoding="utf-8")
            logger.success(f"Loaded from: {path}")
        except Exception as e:
            logger.error(f"Failed to read file: {e}")
            return False
    else:
        solution_code = get_solution_code(logger)
    if not solution_code:
        return False

    # Verify solution
    verification = verify_solution_with_progress(
        logger, solution_code, problem, language=language
    )

    if not verification.syntax_valid:
        # Syntax errors ALWAYS hard-abort regardless of --partial-save (SAVE-04)
        if non_interactive:
            return False
        if not logger.confirm(
            "Continue despite syntax errors?", default=False
        ):
            return False

    if not verification.all_passed and verification.tests_run > 0:
        if not partial_save:
            # Default: hard-abort on test failure (SAVE-01)
            if non_interactive:
                return False
            if not logger.confirm(
                "Continue despite test failures?", default=False
            ):
                return False
        else:
            # --partial-save active: continue with warning (SAVE-02)
            logger.warning(
                f"Partial save: {verification.tests_passed}/{verification.tests_run} "
                f"test cases passed \u2014 saving with warning"
            )

    # Determine if partial save counts should be threaded to README banner
    is_partial = (
        partial_save
        and verification.syntax_valid
        and not verification.all_passed
        and verification.tests_run > 0
    )

    # Generate documentation
    documentation = generate_docs_with_progress(
        logger,
        problem,
        solution_code,
        tests_passed=verification.tests_passed if is_partial else None,
        tests_run=verification.tests_run if is_partial else None,
    )
    if not documentation:
        if dry_run:
            logger.error("Cannot complete dry run without documentation")
            return False
        if non_interactive:
            return False
        if not logger.confirm("Save without documentation?", default=False):
            return False
        documentation = (
            f"# {problem.number}. {problem.title}\n\nDocumentation pending."
        )

    # Dry run: display output and exit
    if dry_run:
        display_dry_run_output(
            logger, problem, solution_code, documentation, language=language
        )
        return True

    # Save to vault
    save_to_vault(
        logger,
        vault_path,
        problem,
        solution_code,
        documentation,
        url,
        language=language,
    )

    return True


def run_status(logger) -> None:
    """Display current configuration and runtime status.

    Args:
        logger: Logger instance.
    """
    import shutil

    from algo_atlas.config.settings import Settings
    from algo_atlas.core.generator import check_claude_installed
    from algo_atlas.languages import list_languages
    from algo_atlas.utils.vault_files import validate_vault_repo

    logger.header("AlgoAtlas Status")

    # Config file
    logger.blank()
    logger.step("Configuration")
    config_path = Settings._find_config_file()
    if config_path:
        logger.success(f"Config file: {config_path}")
    else:
        logger.warning("No config file found (using defaults)")
        logger.info(
            "Create one at: ~/.config/algo-atlas/config.yaml" " or ./config/config.yaml"
        )

    settings = get_settings()

    # Vault
    logger.blank()
    logger.step("Vault")
    if settings.vault_path:
        vault_path = Path(settings.vault_path)
        if validate_vault_repo(vault_path):
            logger.success(f"Path: {vault_path}")
        else:
            logger.error(f"Path invalid or missing subdirs: {vault_path}")
    else:
        logger.error("Vault path not configured")
        logger.info("Set vault_path in config.yaml")

    # Settings
    logger.blank()
    logger.step("Settings")
    logger.info(f"Default language:    {settings.language.default}")
    logger.info(f"Execution timeout:   {settings.verifier.execution_timeout}s")
    logger.info(f"LeetCode timeout:    {settings.leetcode.timeout}s")
    logger.info(f"Cache TTL:           {settings.leetcode.cache_ttl_days} days")
    if settings.claude.model:
        logger.info(f"Claude model:        {settings.claude.model}")

    # Cache (CACHE-06)
    logger.blank()
    logger.step("Cache")
    cache_dir = Path.home() / ".cache" / "algo-atlas" / "problems"
    logger.info(f"Cache directory:   {cache_dir}")
    if cache_dir.exists():
        cached_count = len(list(cache_dir.glob("*.json")))
        logger.info(f"Cached problems:   {cached_count}")
    else:
        logger.info("Cached problems:   0 (directory not yet created)")

    # Claude CLI
    logger.blank()
    logger.step("Claude CLI")
    if check_claude_installed():
        claude_path = shutil.which("claude")
        logger.success(f"Installed: {claude_path}")
    else:
        logger.error("Not found")
        logger.info("Install with: npm install -g @anthropic-ai/claude-code")

    # Language runtimes
    logger.blank()
    logger.step("Language Runtimes")
    for info in sorted(list_languages(), key=lambda i: i.name):
        from algo_atlas.languages import get_language

        lang = get_language(info.slug)
        if lang and lang.can_run_tests():
            logger.success(info.name)
        else:
            logger.warning(f"{info.name} (runtime not found)")

    logger.blank()


def run_search(logger, vault_path: Path, args: argparse.Namespace) -> None:
    """Run search command and display results.

    Args:
        logger: Logger instance.
        vault_path: Path to vault directory.
        args: Parsed command-line arguments.
    """
    logger.header("AlgoAtlas Search")

    # If --list-topics flag, show all topics
    if args.list_topics:
        topics = list_all_topics(vault_path)
        if topics:
            logger.info(f"Found {len(topics)} topics in vault:")
            logger.blank()
            for topic in topics:
                logger.info(f"  - {topic}")
        else:
            logger.warning("No topics found in vault")
        return

    # Run search with filters
    results = search_problems(
        vault_path,
        query=args.query,
        topic=args.topic,
        difficulty=args.difficulty,
    )

    if not results:
        logger.warning("No problems found matching your search")
        return

    logger.success(f"Found {len(results)} problem(s):")
    logger.blank()

    # Group by difficulty for display
    by_difficulty = {"Easy": [], "Medium": [], "Hard": []}
    for p in results:
        by_difficulty[p["difficulty"]].append(p)

    for difficulty in ["Easy", "Medium", "Hard"]:
        problems = by_difficulty[difficulty]
        if not problems:
            continue

        logger.info(f"[{difficulty}]")
        for p in problems:
            topics_str = ", ".join(p["topics"]) if p["topics"] else "No topics"
            logger.info(f"  {p['number']}. {p['title']}")
            logger.info(f"     Topics: {topics_str}")
            logger.info(f"     Path: {p['folder_path']}")
        logger.blank()


def main():
    """Main entry point for AlgoAtlas CLI."""
    from algo_atlas.cli.batch import run_batch

    args = parse_args()
    logger = get_logger(verbose=getattr(args, "verbose", False))

    # Resolve language (CLI flag > config > default)
    cli_language = getattr(args, "language", None)
    language = get_language_choice(logger, cli_language)

    # Handle status command
    if args.command == "status":
        run_status(logger)
        return

    # Handle search command
    if args.command == "search":
        # Get vault path for search
        settings = get_settings()
        if not settings.vault_path:
            logger.error("Vault path not configured")
            sys.exit(1)

        vault_path = Path(settings.vault_path)
        if not validate_vault_repo(vault_path):
            logger.error(f"Vault path invalid: {vault_path}")
            sys.exit(1)

        run_search(logger, vault_path, args)
        return

    # Handle batch command
    if args.command == "batch":
        dry_run = getattr(args, "dry_run", False)

        # Run startup checks
        checks_passed, vault_path = startup_checks(logger, dry_run=dry_run)

        if not checks_passed:
            logger.error("Startup checks failed. Please fix issues above.")
            sys.exit(1)

        run_batch(logger, vault_path, args)
        return

    # Default: run documentation workflow
    # Run startup checks
    checks_passed, vault_path = startup_checks(logger, dry_run=args.dry_run)

    if not checks_passed:
        logger.error("Startup checks failed. Please fix issues above.")
        sys.exit(1)

    # Non-interactive mode: positional args supplied
    if args.url is not None:
        success = run_workflow(
            logger,
            vault_path,
            dry_run=args.dry_run,
            language=language,
            url=args.url,
            file=getattr(args, "file", None),
            non_interactive=True,
            partial_save=getattr(args, "partial_save", False),
            no_cache=getattr(args, "no_cache", False),
        )
        if not success:
            sys.exit(1)
        logger.blank()
        logger.info("Goodbye!")
        return

    # Main loop
    while True:
        try:
            run_workflow(
                logger,
                vault_path,
                dry_run=args.dry_run,
                language=language,
                partial_save=getattr(args, "partial_save", False),
                no_cache=getattr(args, "no_cache", False),
            )

            logger.blank()
            if not logger.confirm("Process another problem?", default=True):
                break

            logger.blank()

        except KeyboardInterrupt:
            logger.blank()
            logger.info("Interrupted")
            break

    logger.blank()
    logger.info("Goodbye!")
