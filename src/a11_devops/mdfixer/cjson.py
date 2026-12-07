"""B11 7b45b9c04686f3aefe861bb1d8a17aa63c969f23 cJSON repair adaptation; cJSON_Utils.o scope only."""
import difflib,re,subprocess
from pathlib import Path
from a11_devops.echecker.cjson import TARGET,run,scan

def patch(project, report):
    project = Path(project)
    if report["commit"] != run(["git", "rev-parse", "HEAD"], project).strip():
        raise ValueError("STALE_REPORT")
    original = (project / "Makefile").read_text()
    changed = original
    edits = []
    for finding in report["findings"]:
        if finding["type"] != "MISSING":
            continue
        target, dependency = finding["target"], finding["dependency"]
        if target != TARGET:
            raise ValueError("UNSUPPORTED_TARGET")
        if not re.fullmatch(r"[\w./-]+", dependency) or ".." in Path(dependency).parts or Path(dependency).is_absolute():
            raise ValueError("UNSAFE_PATH")
        if not (project / dependency).is_file():
            raise ValueError("MISSING_INPUT")
        matches = list(re.finditer(r"^(?:\$\(UTILS_OBJ\)|cJSON_Utils\.o):[ \t]*([^\n]*)$", changed, re.M))
        if len(matches) != 1:
            raise ValueError("UNSUPPORTED_RULE")
        match = matches[0]
        changed = changed[:match.end()] + " " + dependency + changed[match.end():]
        edits.append({"target": target, "dependency": dependency, "style": "variable-target"})
    diff = "".join(difflib.unified_diff(original.splitlines(True), changed.splitlines(True),
                                         fromfile="a/Makefile", tofile="b/Makefile"))
    return diff, edits

def validate(project, patchfile, evidence, fail_test=False):
    import shutil
    project, patchfile, evidence = Path(project), Path(patchfile).resolve(), Path(evidence)
    evidence.mkdir(parents=True)
    before = (project / "Makefile").read_bytes()
    sandbox = evidence / "sandbox"
    shutil.copytree(project, sandbox, ignore=shutil.ignore_patterns(".git", "*.o", "cJSON_test"))
    run(["git", "init", "-q", "-b", "main"], sandbox)
    run(["git", "config", "user.name", "ValidationSandbox"], sandbox)
    run(["git", "config", "user.email", "fixture@localhost"], sandbox)
    run(["git", "add", "."], sandbox)
    run(["git", "commit", "-qm", "sandbox input"], sandbox)
    checks, error = {}, None
    try:
        (evidence / "unpatched-build.log").write_text(
            run(["make", "clean"], sandbox) + run(["make", TARGET], sandbox))
        original_query = subprocess.run(["make", "-q", "-W", "cJSON.h", TARGET],
                                       cwd=sandbox, text=True, capture_output=True, timeout=60)
        run(["git", "apply", "--check", str(patchfile)], sandbox)
        run(["git", "apply", str(patchfile)], sandbox)
        checks["patch_applies"] = True
        log = run(["make", "clean"], sandbox) + run(["make", TARGET], sandbox)
        (evidence / "build.log").write_text(log)
        checks["build"] = True
        (evidence / "test.log").write_text(run(["make", "test"], sandbox))
        checks["test"] = not fail_test
        query = subprocess.run(["make", "-q", "-W", "cJSON.h", TARGET],
                               cwd=sandbox, text=True, capture_output=True, timeout=60)
        if query.returncode not in (0, 1):
            raise ValueError("MAKE_QUERY_FAILED " + query.stderr)
        checks["header_change"] = original_query.returncode == 0 and query.returncode == 1
        if checks["header_change"]:
            (evidence / "incremental.log").write_text(run(["make", "-W", "cJSON.h", TARGET], sandbox))
        (evidence / "header-change.json").write_text(__import__("json").dumps({
            "method": "GNU Make -W cJSON.h: simulate a newer header, then actually rebuild",
            "query_exit_code": query.returncode,
            "original_query_exit_code": original_query.returncode,
            "rebuild_command": ["make", "-W", "cJSON.h", TARGET],
        }, indent=2) + "\n")
        recheck = scan(sandbox)
        (evidence / "recheck.json").write_text(__import__("json").dumps(recheck, indent=2) + "\n")
        checks["no_missing"] = not any(f["type"] == "MISSING" for f in recheck["findings"])
    except (ValueError, subprocess.TimeoutExpired) as exc:
        error = str(exc)
    accepted = bool(checks) and all(checks.values()) and error is None
    if accepted:
        (project / "Makefile").write_bytes((sandbox / "Makefile").read_bytes())
    unchanged = (project / "Makefile").read_bytes() == before
    result = {"accepted": accepted, "checks": checks, "error": error,
              "source_unchanged": unchanged, "rollback": not accepted and unchanged}
    (evidence / "validation.json").write_text(__import__("json").dumps(result, indent=2) + "\n")
    return result
