"""Run real container checks against explicit, small teaching oracles."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess

EXPECTED = {("MISSING", "main.o", "config.h"), ("REDUNDANT", "main.o", "unused.h")}

def evaluate(name, code, report):
    if not report.get("trace_id"):
        raise ValueError("Missing trace_id")
    if name.startswith("original-") or name == "fixed":
        if report.get("status") != "SUCCEEDED" or report.get("build_exit_code") != 0 or report.get("clean_exit_code") != 0:
            raise ValueError("Expected successful clean-build detection")
        findings = report.get("findings")
        if not isinstance(findings, list):
            raise ValueError("Missing findings list")
        rows = [(f["type"], f["target"], f["dependency"]) for f in findings]
        expected = EXPECTED if name.startswith("original-") else set()
        if len(rows) != len(expected) or set(rows) != expected:
            raise ValueError(f"Oracle mismatch: expected {sorted(expected)}, got {rows}")
        if code != (1 if expected else 0):
            raise ValueError("CLI exit code does not enforce findings gate")
        for finding in findings:
            if not finding.get("evidence"):
                raise ValueError("Finding has no evidence anchor")
    elif name == "build-failed":
        if code != 1 or report.get("status") != "FAILED" or report.get("error_code") != "CHECK_FAILED" or report.get("build_exit_code") in (None, 0):
            raise ValueError("Failed build was not reported correctly")
    elif name == "unsupported":
        if code != 1 or report.get("status") != "FAILED" or report.get("error_code") != "UNSUPPORTED" or report.get("build_exit_code") != 0:
            raise ValueError("Multiple outputs were not explicitly rejected")
    elif name == "timeout":
        if code != 1 or report.get("status") != "TIMED_OUT" or report.get("error_code") != "TIMEOUT":
            raise ValueError("Timeout was not reported correctly")
    else:
        raise ValueError(f"Unknown oracle: {name}")
