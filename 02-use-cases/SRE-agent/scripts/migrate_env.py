#!/usr/bin/env python3
"""
Helper script to migrate AWS-based .env configuration to GCP-based configuration.

This script reads an existing .env file configured for AWS (Bedrock) and helps
users convert it to use GCP (Vertex AI) by mapping AWS variables to their GCP
equivalents and providing guidance on required changes.

Usage:
    python scripts/migrate_env.py [OPTIONS]

Examples:
    python scripts/migrate_env.py                                    # Migrate sre_agent/.env
    python scripts/migrate_env.py --input-file custom.env            # Migrate custom file
    python scripts/migrate_env.py --output-file .env.gcp             # Write to custom output
    python scripts/migrate_env.py --dry-run                          # Preview changes without writing
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)

logger = logging.getLogger(__name__)

# Mapping of AWS variables to GCP equivalents
AWS_TO_GCP_MAPPING = {
    "AWS_DEFAULT_REGION": ("GOOGLE_CLOUD_REGION", "us-central1"),
    "AWS_PROFILE": (None, None),  # Not needed in GCP
}

# Variables that should be removed
DEPRECATED_VARIABLES = [
    "GATEWAY_ACCESS_TOKEN",
    "AWS_PROFILE",
    "AWS_DEFAULT_REGION",
]

# Required GCP variables that must be added
REQUIRED_GCP_VARIABLES = [
    ("GOOGLE_CLOUD_PROJECT", "your-gcp-project-id", "# Your GCP project ID"),
    (
        "GOOGLE_CLOUD_REGION",
        "us-central1",
        "# GCP region for Cloud services (e.g., us-central1, europe-west1)",
    ),
    (
        "GOOGLE_APPLICATION_CREDENTIALS",
        "/path/to/your/credentials.json",
        "# Path to your GCP service account credentials JSON file\n# Download from GCP Console: IAM & Admin > Service Accounts > Keys",
    ),
    (
        "VERTEX_AI_LOCATION",
        "us-central1",
        "# Vertex AI location for model deployment (often same as GOOGLE_CLOUD_REGION)",
    ),
    (
        "AGENT_ENGINE_ID",
        "your-agent-engine-id",
        "# Agent Engine ID for your deployed agent\n# Create via: gcloud agent-engine agents create",
    ),
]

# Memory Bank configuration (Public Preview)
MEMORY_BANK_VARIABLES = [
    (
        "MEMORY_BANK_ENABLED",
        "false",
        "# Memory Bank Configuration (Public Preview - use with caution in production)\n# WARNING: Memory Bank is in Public Preview. Features may change without notice.\n# Enable Memory Bank for long-term memory storage (default: false for Preview)",
    ),
    (
        "MEMORY_BANK_FALLBACK",
        "firestore",
        "# Fallback memory storage when Memory Bank is disabled or unavailable\n# Options: firestore, local",
    ),
]


def parse_env_file(file_path: Path) -> List[Tuple[str, Optional[str], Optional[str]]]:
    """Parse .env file into list of (key, value, comment) tuples.

    Args:
        file_path: Path to .env file

    Returns:
        List of tuples containing (key, value, comment) for each line
        Comment is None if line has no comment
    """
    lines = []

    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        return lines

    with open(file_path, "r") as f:
        for line_num, line in enumerate(f, 1):
            line = line.rstrip()

            # Empty line
            if not line:
                lines.append((None, None, None))
                continue

            # Comment-only line
            if line.startswith("#"):
                lines.append((None, None, line))
                continue

            # Variable assignment
            if "=" in line:
                # Split on first = to handle values with = in them
                key, value = line.split("=", 1)
                key = key.strip()

                # Check if line is commented out
                if key.startswith("#"):
                    key = key[1:].strip()
                    lines.append((key, value, f"# {key}={value}"))
                else:
                    lines.append((key, value, None))
            else:
                logger.warning(f"Line {line_num} could not be parsed: {line}")
                lines.append((None, None, f"# {line}"))

    return lines


def migrate_env_content(
    parsed_lines: List[Tuple[str, Optional[str], Optional[str]]],
) -> List[str]:
    """Migrate parsed .env content from AWS to GCP.

    Args:
        parsed_lines: List of (key, value, comment) tuples from parse_env_file

    Returns:
        List of output lines for new .env file
    """
    output_lines = []
    found_variables = set()
    skip_next_empty_line = False

    for key, value, comment in parsed_lines:
        # Skip empty line if we just removed a deprecated variable
        if skip_next_empty_line:
            if key is None and value is None and comment is None:
                skip_next_empty_line = False
                continue
            skip_next_empty_line = False

        # Preserve empty lines
        if key is None and value is None and comment is None:
            output_lines.append("")
            continue

        # Preserve comment-only lines
        if key is None and comment is not None:
            # Skip comments related to deprecated variables
            if any(
                dep_var.lower() in comment.lower() for dep_var in DEPRECATED_VARIABLES
            ):
                skip_next_empty_line = True
                continue
            output_lines.append(comment)
            continue

        # Track which variables we've seen
        if key:
            found_variables.add(key)

        # Remove deprecated AWS-specific variables
        if key in DEPRECATED_VARIABLES:
            logger.info(f"Removing deprecated variable: {key}")
            skip_next_empty_line = True
            continue

        # Update LLM_PROVIDER
        if key == "LLM_PROVIDER":
            if value == "bedrock":
                output_lines.append("")
                output_lines.append("# LLM Provider Configuration")
                output_lines.append("# Options: anthropic, vertex-ai")
                output_lines.append("LLM_PROVIDER=vertex-ai")
                logger.info("Updated LLM_PROVIDER from 'bedrock' to 'vertex-ai'")
                continue
            else:
                # Keep existing value if not bedrock
                if comment:
                    output_lines.append(comment)
                else:
                    output_lines.append(f"{key}={value}")
                continue

        # Map AWS variables to GCP equivalents
        if key in AWS_TO_GCP_MAPPING:
            gcp_key, default_value = AWS_TO_GCP_MAPPING[key]
            if gcp_key:
                logger.info(f"Mapping {key}={value} to {gcp_key}={default_value}")
                output_lines.append(f"{gcp_key}={default_value}")
                found_variables.add(gcp_key)
            continue

        # Keep all other variables
        if comment:
            output_lines.append(comment)
        else:
            output_lines.append(f"{key}={value}")

    # Add GCP configuration section if not present
    if "GOOGLE_CLOUD_PROJECT" not in found_variables:
        output_lines.append("")
        output_lines.append(
            "# GCP Configuration (required when using vertex-ai provider)"
        )

        for var_name, default_value, var_comment in REQUIRED_GCP_VARIABLES:
            if var_name not in found_variables:
                # Add multi-line comments
                for comment_line in var_comment.split("\n"):
                    output_lines.append(comment_line)
                output_lines.append(f"{var_name}={default_value}")
                output_lines.append("")
                logger.info(f"Added GCP variable: {var_name}")

    # Add Memory Bank configuration if not present
    if "MEMORY_BANK_ENABLED" not in found_variables:
        for var_name, default_value, var_comment in MEMORY_BANK_VARIABLES:
            # Add multi-line comments
            for comment_line in var_comment.split("\n"):
                output_lines.append(comment_line)
            output_lines.append(f"{var_name}={default_value}")
            output_lines.append("")
            logger.info(f"Added Memory Bank variable: {var_name}")

    return output_lines


def main():
    """Main entry point for the migration script."""
    parser = argparse.ArgumentParser(
        description="Migrate AWS-based .env to GCP-based .env configuration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--input-file",
        type=Path,
        default=Path("sre_agent/.env"),
        help="Input .env file to migrate (default: sre_agent/.env)",
    )

    parser.add_argument(
        "--output-file",
        type=Path,
        default=None,
        help="Output file for migrated configuration (default: overwrites input file)",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without writing to output file",
    )

    args = parser.parse_args()

    # Resolve paths relative to script location
    script_dir = Path(__file__).parent
    project_root = script_dir.parent

    input_file = args.input_file
    if not input_file.is_absolute():
        input_file = project_root / input_file

    # Default output is to overwrite input file
    output_file = args.output_file if args.output_file else input_file
    if not output_file.is_absolute():
        output_file = project_root / output_file

    logger.info(f"Migrating environment configuration from: {input_file}")

    if not input_file.exists():
        logger.error(f"Input file not found: {input_file}")
        logger.info(
            "If this is a new installation, copy sre_agent/.env.example to sre_agent/.env"
        )
        sys.exit(1)

    # Parse input file
    parsed_lines = parse_env_file(input_file)
    if not parsed_lines:
        logger.error("Failed to parse input file")
        sys.exit(1)

    # Migrate content
    output_lines = migrate_env_content(parsed_lines)

    # Display or write output
    if args.dry_run:
        logger.info("\n=== DRY RUN MODE - No files will be modified ===\n")
        logger.info("Migrated configuration:\n")
        print("\n".join(output_lines))
        logger.info("\n=== End of migrated configuration ===")
    else:
        with open(output_file, "w") as f:
            f.write("\n".join(output_lines))
            f.write("\n")  # Ensure trailing newline

        logger.info(f"Successfully wrote migrated configuration to: {output_file}")
        logger.info("\nNext steps:")
        logger.info("1. Review the migrated .env file and update placeholder values")
        logger.info("2. Set GOOGLE_CLOUD_PROJECT to your GCP project ID")
        logger.info(
            "3. Create a service account and download credentials JSON to the path specified in GOOGLE_APPLICATION_CREDENTIALS"
        )
        logger.info("4. Deploy your Agent Engine instance and update AGENT_ENGINE_ID")
        logger.info("5. Test the configuration with: sre-agent --provider vertex-ai")

    return 0


if __name__ == "__main__":
    sys.exit(main())
