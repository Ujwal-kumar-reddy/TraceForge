"""Named signatures are diagnostic rules, never model probabilities."""

import re

# pattern, category, title, plausible mechanism, verification, alternative
RULES = [
    (
        r"cannot find module|MODULE_NOT_FOUND|ERR_MODULE_NOT_FOUND",
        "Node.js",
        "Module resolution failed",
        "The runtime could not locate the requested module.",
        "Check the exact import path, capitalization and dependencies installed in the running release.",
        "The build may exclude a runtime dependency.",
    ),
    (
        r"deploy(?:ment)? failed|build failed|no open ports detected",
        "Deployment",
        "Deployment failure",
        "A build or startup step may have failed.",
        "Locate the first failed build step and compare the start command and port with the service configuration.",
        "A required environment variable may be missing.",
    ),
    (
        r"(?<!postgresql )(?<!postgres )\bdeadlock\b(?!.*(?:postgres|40p01))",
        "Database",
        "Database deadlock",
        "Transactions may be waiting on each other.",
        "Compare lock acquisition order between transactions.",
        "Long transactions can increase contention.",
    ),
    (
        r"deadlock|40p01",
        "PostgreSQL",
        "Database deadlock",
        "Transactions may acquire locks in conflicting orders.",
        "Compare lock order and transaction boundaries in both sessions.",
        "A long-running transaction can increase contention.",
    ),
    (
        r"(?:mongo|27017).*(?:refused|selection|timeout)|(?:refused|selection).*?(?:mongo|27017)",
        "MongoDB",
        "MongoDB connection failure",
        "The driver could not establish a connection to the selected server.",
        "Check the host, port and listener from the application container.",
        "DNS resolution or an incorrect replica set configuration may prevent server selection.",
    ),
    (
        r"(?:postgres|psycopg|5432).*(?:timeout|timed out)|(?:timeout|timed out).*(?:postgres|5432)",
        "PostgreSQL",
        "PostgreSQL connection timeout",
        "The client may be unable to reach PostgreSQL before its deadline.",
        "Check reachability and compare pool wait time against connection time.",
        "Pool exhaustion can resemble network latency.",
    ),
    (
        r"nullpointerexception",
        "Java",
        "Null reference access",
        "The JVM encountered a null reference where an object was required.",
        "Inspect the first application frame and identify which reference is null.",
        "An upstream deserializer may have omitted a field.",
    ),
    (
        r"modulenotfounderror|no module named",
        "Python",
        "Python module unavailable",
        "The active interpreter could not resolve an import.",
        "Compare the running interpreter, package installation and import path.",
        "A local module may have been renamed or excluded from packaging.",
    ),
    (
        r"invalid hook call|too many re-renders|objects are not valid as a react child|maximum update depth",
        "React",
        "React render failure",
        "Component state, hook usage or rendered values may violate the render contract.",
        "Inspect the named component and isolate the first failing render.",
        "Dependency version mismatches can also affect hooks.",
    ),
    (
        r"typeerror|cannot read propert",
        "Runtime",
        "Type mismatch",
        "An operation received a value with an unexpected type or shape.",
        "Inspect the value and its producer at the first application frame.",
        "An asynchronous value may still be unavailable.",
    ),
    (
        r"outofmemory|out of memory|oomkilled|memoryerror",
        "Operating system",
        "Memory exhaustion",
        "The process may have exceeded a heap or container memory limit.",
        "Compare memory usage and configured limits around termination.",
        "A burst of legitimate work may have exceeded capacity.",
    ),
    (
        r"crashloopbackoff|docker.*(?:fail|exit)|container.*(?:exit|fail)",
        "Docker",
        "Container startup failure",
        "The container process exited or failed a startup check.",
        "Read the first startup exception and inspect the exit status and mount configuration.",
        "A missing environment variable may prevent startup.",
    ),
    (
        r"enotfound|eai_again|dns.*fail|name or service not known",
        "Networking",
        "DNS resolution failure",
        "The resolver could not return a usable address.",
        "Resolve the same hostname from the affected runtime and inspect resolver settings.",
        "The hostname may be misspelled.",
    ),
    (
        r"econnrefused|connection refused",
        "Networking",
        "Connection refused",
        "The destination rejected the connection attempt.",
        "Verify the listening address and port from the caller.",
        "A network policy may reject the connection.",
    ),
    (
        r"timeout|timed out|etimedout",
        "Networking",
        "Operation timed out",
        "The operation exceeded its configured deadline.",
        "Compare client timing with upstream latency and connection pool usage.",
        "Queueing can consume the timeout before a request is sent.",
    ),
    (
        r"invalid api key|authentication failed|unauthenticated",
        "Authentication",
        "Authentication failure",
        "Credentials may be missing, expired or invalid.",
        "Check the credential source and expiry without printing its value.",
        "An incorrect token audience can also cause rejection.",
    ),
]
for code, name, cause, step in [
    (
        401,
        "Unauthorized",
        "Authentication credentials were missing or rejected.",
        "Inspect authentication headers and token expiry.",
    ),
    (
        403,
        "Forbidden",
        "The server denied access to this resource.",
        "Check the caller role and resource permissions.",
    ),
    (
        404,
        "Resource missing",
        "The requested route or resource could not be located.",
        "Compare the URL and method with registered routes.",
    ),
    (
        429,
        "Rate limit reached",
        "The endpoint is limiting request frequency.",
        "Inspect Retry-After and retry policy across callers.",
    ),
    (
        500,
        "Internal server error",
        "The server encountered an internal failure.",
        "Follow the request ID to the first server-side exception.",
    ),
    (
        503,
        "Service unavailable",
        "The upstream service may be unavailable or overloaded.",
        "Inspect readiness and recent deployments.",
    ),
]:
    RULES.append(
        (
            rf"(?:http(?:/\d(?:\.\d)?)?|status(?:_code)?|response)[\s:=\"]+{code}\b|\b{code}\s+{name}",
            "HTTP",
            f"HTTP {code} · {name}",
            cause,
            step,
            "The response might originate outside the application handler.",
        )
    )
RULES = [(re.compile(p, re.I), *rest) for p, *rest in RULES]


def match(text):
    return next((r[1:] for r in RULES if r[0].search(text)), None)
