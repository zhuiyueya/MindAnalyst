"""Resolve a three-part release version from Git tags supplied on stdin."""

import re
import sys

PATTERN = re.compile(r"v?((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))")


def resolve(requested: str, tags: list[str]) -> str:
    versions = {m[1] for tag in tags if (m := PATTERN.fullmatch(tag))}
    if requested:
        match = PATTERN.fullmatch(requested)
        if not match:
            raise ValueError("版本格式应为 X.Y.Z，例如 1.2.3")
        if match[1] in versions:
            raise ValueError("版本号已发布")
        return match[1]
    major, minor, patch = max(
        (tuple(map(int, version.split("."))) for version in versions),
        default=(0, 0, 0),
    )
    return f"{major}.{minor}.{patch + 1}"


if __name__ == "__main__":
    try:
        print(resolve(sys.argv[1], sys.stdin.read().splitlines()))
    except ValueError as error:
        sys.exit(str(error))
