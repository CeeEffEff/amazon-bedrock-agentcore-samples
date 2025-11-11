#!/usr/bin/env python3
"""
Log Analysis Script

Analyzes ADK Web logs and groups errors by type into separate files.
Creates an organized structure for error analysis and debugging.
"""

import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple


class LogEntry:
    """Represents a single log entry with context."""

    def __init__(self, line_num: int, timestamp: str, level: str, content: str):
        self.line_num = line_num
        self.timestamp = timestamp
        self.level = level
        self.content = content

    def __repr__(self):
        return f"LogEntry(line={self.line_num}, level={self.level}, time={self.timestamp})"


class ErrorPattern:
    """Represents a distinct error pattern with all occurrences."""

    def __init__(self, error_type: str, description: str):
        self.error_type = error_type
        self.description = description
        self.occurrences: List[Tuple[LogEntry, List[LogEntry], List[LogEntry]]] = []

    def add_occurrence(
        self,
        error_entry: LogEntry,
        before_context: List[LogEntry],
        after_context: List[LogEntry]
    ):
        """Add an occurrence with context."""
        self.occurrences.append((error_entry, before_context, after_context))

    @property
    def count(self) -> int:
        return len(self.occurrences)

    @property
    def first_timestamp(self) -> str:
        if self.occurrences:
            return self.occurrences[0][0].timestamp
        return "Unknown"

    @property
    def last_timestamp(self) -> str:
        if self.occurrences:
            return self.occurrences[-1][0].timestamp
        return "Unknown"


class LogAnalyzer:
    """Analyzes log files and extracts error patterns."""

    def __init__(self, log_file_path: str):
        self.log_file_path = Path(log_file_path)
        self.entries: List[LogEntry] = []
        self.error_patterns: Dict[str, ErrorPattern] = {}

    def parse_log_file(self):
        """Parse the log file into structured entries."""
        print(f"Parsing log file: {self.log_file_path}")

        with open(self.log_file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        for i, line in enumerate(lines, start=1):
            line = line.rstrip('\n')

            # Parse timestamp and level if present
            timestamp_match = re.match(
                r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s+-\s+(\w+)\s+-',
                line
            )

            if timestamp_match:
                timestamp = timestamp_match.group(1)
                level = timestamp_match.group(2)
                content = line
            else:
                # Continuation line or stack trace
                timestamp = ""
                level = ""
                content = line

            entry = LogEntry(i, timestamp, level, content)
            self.entries.append(entry)

        print(f"Parsed {len(self.entries)} log lines")

    def identify_errors(self):
        """Identify and categorize errors from log entries."""
        print("Identifying error patterns...")

        i = 0
        while i < len(self.entries):
            entry = self.entries[i]

            # Check for various error patterns
            error_info = self._classify_error(entry)

            if error_info:
                error_type, description = error_info

                # Get or create error pattern
                if error_type not in self.error_patterns:
                    self.error_patterns[error_type] = ErrorPattern(error_type, description)

                # Collect context
                before_context = self._get_context_before(i, lines=10)
                after_context = self._get_context_after(i, lines=10)

                self.error_patterns[error_type].add_occurrence(
                    entry, before_context, after_context
                )

            i += 1

        print(f"Identified {len(self.error_patterns)} distinct error patterns")

    def _classify_error(self, entry: LogEntry) -> Tuple[str, str] | None:
        """Classify a log entry as a specific error type."""
        content = entry.content

        # Error level messages
        if entry.level == "ERROR":
            if "planning agent with memory tools" in content:
                return ("planning_agent_memory_error", "Planning agent memory tool invocation failed")
            if "EnumStringValueParseError" in content:
                return ("protobuf_enum_parse_error", "Protobuf enum parsing error (NULL value)")

        # Warning level messages
        if entry.level == "WARNING":
            if "Failed to load" in content and "tools:" in content:
                if "kubernetes" in content:
                    return ("k8s_tools_load_failed", "Failed to load Kubernetes tools (authType validation)")
                elif "logs" in content:
                    return ("logs_tools_load_failed", "Failed to load logs tools (authType validation)")
                elif "metrics" in content:
                    return ("metrics_tools_load_failed", "Failed to load metrics tools (authType validation)")
                elif "runbooks" in content:
                    return ("runbooks_tools_load_failed", "Failed to load runbooks tools (authType validation)")

            if "Memory Bank initialization failed" in content:
                return ("memory_bank_init_failed", "Memory Bank initialization failed (missing imports)")

            if "Memory Bank not initialized" in content:
                return ("memory_bank_not_initialized", "Memory Bank not initialized for actor")

            if "additionalProperties" in content and "not supported" in content:
                return ("schema_additional_properties_warning", "Schema additionalProperties not supported")

        # Stack traces
        if "Traceback (most recent call last):" in content:
            return ("traceback_start", "Python exception stack trace")

        # Pydantic validation errors
        if "validation error for" in content:
            return ("pydantic_validation_error", "Pydantic model validation error")

        # Specific exceptions in stack traces
        if "ValueError:" in content or "EnumStringValueParseError:" in content:
            return ("exception_line", "Exception raised in code")

        return None

    def _get_context_before(self, index: int, lines: int = 10) -> List[LogEntry]:
        """Get context lines before an error."""
        start = max(0, index - lines)
        return self.entries[start:index]

    def _get_context_after(self, index: int, lines: int = 10) -> List[LogEntry]:
        """Get context lines after an error."""
        end = min(len(self.entries), index + 1 + lines)
        return self.entries[index + 1:end]

    def generate_reports(self, output_dir: str):
        """Generate error report files."""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        print(f"Generating reports in: {output_path}")

        # Sort error patterns by count (most frequent first)
        sorted_patterns = sorted(
            self.error_patterns.items(),
            key=lambda x: x[1].count,
            reverse=True
        )

        # Generate individual error files
        for idx, (error_type, pattern) in enumerate(sorted_patterns, start=1):
            filename = f"error_{idx:02d}_{error_type}.txt"
            filepath = output_path / filename

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write("=" * 80 + "\n")
                f.write(f"ERROR TYPE: {pattern.error_type}\n")
                f.write("=" * 80 + "\n")
                f.write(f"Description: {pattern.description}\n")
                f.write(f"Total Occurrences: {pattern.count}\n")
                f.write(f"First Occurrence: {pattern.first_timestamp}\n")
                f.write(f"Last Occurrence: {pattern.last_timestamp}\n")
                f.write("=" * 80 + "\n\n")

                for occ_idx, (error_entry, before, after) in enumerate(pattern.occurrences, start=1):
                    f.write(f"\n{'─' * 80}\n")
                    f.write(f"OCCURRENCE #{occ_idx}\n")
                    f.write(f"{'─' * 80}\n\n")

                    # Context before
                    if before:
                        f.write("CONTEXT BEFORE:\n")
                        f.write("-" * 40 + "\n")
                        for entry in before:
                            f.write(f"Line {entry.line_num}: {entry.content}\n")
                        f.write("\n")

                    # Error line
                    f.write("ERROR LINE:\n")
                    f.write("-" * 40 + "\n")
                    f.write(f"Line {error_entry.line_num}: {error_entry.content}\n\n")

                    # Context after
                    if after:
                        f.write("CONTEXT AFTER:\n")
                        f.write("-" * 40 + "\n")
                        for entry in after:
                            f.write(f"Line {entry.line_num}: {entry.content}\n")
                        f.write("\n")

            print(f"  Created: {filename}")

        # Generate index file
        self._generate_index(output_path, sorted_patterns)

    def _generate_index(self, output_path: Path, sorted_patterns: List[Tuple[str, ErrorPattern]]):
        """Generate the index markdown file."""
        index_path = output_path / "errors_index.md"

        with open(index_path, 'w', encoding='utf-8') as f:
            f.write("# ADK Web Log Error Analysis\n\n")
            f.write(f"**Analysis Date:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"**Source Log:** {self.log_file_path}\n\n")
            f.write(f"**Total Log Lines:** {len(self.entries)}\n\n")
            f.write(f"**Distinct Error Types:** {len(self.error_patterns)}\n\n")

            f.write("## Error Summary\n\n")
            f.write("| # | Error Type | Count | Description | File |\n")
            f.write("|---|------------|-------|-------------|------|\n")

            for idx, (error_type, pattern) in enumerate(sorted_patterns, start=1):
                filename = f"error_{idx:02d}_{error_type}.txt"
                f.write(f"| {idx} | `{error_type}` | {pattern.count} | {pattern.description} | [{filename}]({filename}) |\n")

            f.write("\n## Error Details\n\n")

            for idx, (error_type, pattern) in enumerate(sorted_patterns, start=1):
                filename = f"error_{idx:02d}_{error_type}.txt"
                f.write(f"### {idx}. {error_type}\n\n")
                f.write(f"**File:** [{filename}]({filename})\n\n")
                f.write(f"**Description:** {pattern.description}\n\n")
                f.write(f"**Occurrences:** {pattern.count}\n\n")
                f.write(f"**First Seen:** {pattern.first_timestamp}\n\n")
                f.write(f"**Last Seen:** {pattern.last_timestamp}\n\n")
                f.write("---\n\n")

        print(f"  Created: errors_index.md")


def main():
    """Main execution function."""
    log_file = "/Users/conor.fehilly/Documents/repos/cline-scratchpad/memory_bank/adk-web-logs.txt"
    output_dir = "/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/logs/adk-web-errors"

    print("=" * 80)
    print("ADK Web Log Analysis")
    print("=" * 80)
    print()

    analyzer = LogAnalyzer(log_file)
    analyzer.parse_log_file()
    analyzer.identify_errors()
    analyzer.generate_reports(output_dir)

    print()
    print("=" * 80)
    print("Analysis Complete!")
    print("=" * 80)
    print(f"Output directory: {output_dir}")


if __name__ == "__main__":
    main()
