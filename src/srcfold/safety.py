"""Rules that keep sensitive, generated and binary files out of context packages.

These rules reduce risk; they cannot prove that a file contains no secret.
"""

from __future__ import annotations

import re
from fnmatch import fnmatchcase

MARKDOWN_MARKER = "<!-- srcfold:context"
JSON_SCHEMA = "srcfold.context/1"

EXCLUDED_DIRECTORIES = frozenset({
    # Version control and dependencies
    ".git", ".hg", ".svn", "node_modules", "bower_components", "site-packages",
    "venv", ".venv", "virtualenv", "pods",
    # Caches and build output
    "__pycache__", "__pypackages__", ".tox", ".nox", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".cache", ".gradle", ".terraform", ".next", ".nuxt", ".svelte-kit",
    ".parcel-cache", ".turbo", "dist", "build", "coverage", "htmlcov", ".nyc_output", ".eggs",
    # Editors, and directories that hold credentials
    ".idea", ".vs", ".ssh", ".gnupg", ".aws", ".azure", ".kube",
})  # fmt: skip

_SENSITIVE_NAMES = (
    ".env", ".env.*", "*.env", ".envrc",
    "*.pem", "*.key", "*.p8", "*.p12", "*.pfx", "*.pkcs12", "*.jks", "*.keystore", "*.ppk",
    "*.crt", "*.cer", "*.der", "*.csr", "*.p7b", "*.asc", "*.gpg", "*.kdbx",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*",
    ".netrc", "_netrc", ".npmrc", ".yarnrc.yml", ".pypirc", ".pgpass", ".my.cnf",
    ".htpasswd", ".git-credentials", ".dockercfg", ".dockerconfigjson", ".vault-token",
    "credentials", "service-account*.json", "service_account*.json", "client_secret*.json",
    "*.tfstate", "*.tfstate.*", "*.tfvars", "*.tfvars.json",
)  # fmt: skip
# Data files with these names are excluded, but code such as credentials.py is not.
_SENSITIVE_STEM = re.compile(
    r"(?:.*[._-])?(?:credentials?|secrets?|passwords?)(?:[._-].*)?"
    r"\.(?:json|ya?ml|toml|ini|cfg|conf|txt|xml|properties|csv)"
)

_GENERATED_NAMES = (
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "uv.lock", "pipfile.lock", "cargo.lock", "composer.lock", "gemfile.lock", "go.sum",
    "*.min.js", "*.min.css", "*.bundle.js", "*.map", "*_pb2.py", "*_pb2_grpc.py", "*_pb2.pyi",
    "*.pb.go", "*.g.dart", "*.designer.cs",
)  # fmt: skip
_GENERATED_HEADER = re.compile(
    r"@generated\b|(?:code|automatically) generated .{0,80}do not (?:edit|modify)",
    re.IGNORECASE,
)

_BINARY_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff", ".psd", ".pdf",
    ".zip", ".gz", ".bz2", ".xz", ".zst", ".7z", ".rar", ".tar", ".tgz", ".jar", ".war",
    ".class", ".o", ".obj", ".a", ".lib", ".so", ".dylib", ".dll", ".exe", ".bin", ".pyc",
    ".pyo", ".pyd", ".whl", ".wasm", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4",
    ".wav", ".ogg", ".flac", ".avi", ".mov", ".mkv", ".webm", ".sqlite", ".sqlite3", ".db",
    ".parquet", ".npy", ".npz", ".pkl", ".pickle", ".pt", ".pth", ".onnx", ".gguf",
    ".safetensors", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".dmg", ".iso",
})  # fmt: skip

# Formats with a distinctive prefix only, to keep false positives rare.
_SECRETS = (
    ("private key",
     re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\\nr\"'+]*[A-Za-z0-9+/=]{20}")),
    ("AWS access key ID", re.compile(r"\b(?:AKIA|ASIA)(?![A-Z0-9]*EXAMPLE)[A-Z0-9]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60})")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9]{8,}-[A-Za-z0-9-]{10}")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{20}")),
    ("Google API key", re.compile(r"\bAIza[A-Za-z0-9_-]{35}\b")),
)  # fmt: skip


def is_sensitive_name(name: str) -> bool:
    lower = name.lower()
    return _matches(lower, _SENSITIVE_NAMES) or _SENSITIVE_STEM.fullmatch(lower) is not None


def is_generated_name(name: str) -> bool:
    return _matches(name.lower(), _GENERATED_NAMES)


def is_binary_name(name: str) -> bool:
    _, dot, suffix = name.lower().rpartition(".")
    return bool(dot) and f".{suffix}" in _BINARY_SUFFIXES


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def find_secret(text: str) -> str | None:
    """Name the first recognised kind of secret in ``text``, without returning its value."""
    return next((label for label, pattern in _SECRETS if pattern.search(text)), None)


def is_srcfold_output(text: str) -> bool:
    if text.startswith(MARKDOWN_MARKER):
        return True
    return text.startswith("{") and f'"schema": "{JSON_SCHEMA}"' in text[:200]


def is_generated_text(text: str, language: str) -> bool:
    """Detect generator headers, and minified scripts and style sheets."""
    if _GENERATED_HEADER.search(text[:1000]):
        return True
    if language in {"javascript", "css"} and len(text) > 5000:
        return len(text) / (text.count("\n") + 1) > 500
    return False


def decode(data: bytes) -> str | None:
    """Decode file contents, or return ``None`` when they look binary.

    UTF-8 is tried first, then UTF-16 with a byte order mark, then Windows-1252, which
    covers most older source files. Line endings are normalised.
    """
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    elif b"\0" in data:
        return None
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
            control = sum(1 for char in text if char < " " and char not in "\t\n\r\f\x1b")
            if control > len(text) * 0.02:
                return None
    return text.replace("\r\n", "\n").replace("\r", "\n")
