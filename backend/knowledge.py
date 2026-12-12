"""Offline lexical embeddings and exact cosine retrieval over overlapping chunks."""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

SEEDS = [
    (
        "Python import exceptions",
        "https://docs.python.org/3/library/exceptions.html",
        "ModuleNotFoundError is raised when Python cannot locate an imported module. Inspect the import name, active interpreter and module search path. ImportError can also refer to a missing name inside an available module.",
    ),
    (
        "Node.js system errors",
        "https://nodejs.org/api/errors.html",
        "ECONNREFUSED indicates the target actively refused a connection. ENOTFOUND indicates DNS lookup failure. ETIMEDOUT indicates a connection or send operation timed out. Inspect the error code and the address and port associated with the failure.",
    ),
    (
        "MongoDB driver connections",
        "https://www.mongodb.com/docs/drivers/node/current/connect/connection-troubleshooting/",
        "MongoDB connection failures can involve authentication, network access or hostname resolution. For ECONNREFUSED inspect the address family and whether a process is listening on the configured port.",
    ),
    (
        "PostgreSQL locking",
        "https://www.postgresql.org/docs/current/explicit-locking.html",
        "A PostgreSQL deadlock occurs when transactions wait on locks held by each other. PostgreSQL aborts one transaction. Acquiring locks in a consistent order reduces deadlock risk.",
    ),
    (
        "HTTP response status codes",
        "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status",
        "HTTP 401 concerns authentication. HTTP 403 indicates access is forbidden. HTTP 404 means the resource could not be found. HTTP 429 indicates too many requests. HTTP 500 is an internal server error and HTTP 503 indicates service unavailability.",
    ),
]


def retrieve(query, docs, k=3):
    chunks = []
    for d in docs:
        words = d["body"].split()
        for i in range(0, len(words), 95):
            chunks.append(
                dict(
                    id=f"{d['id']}:{i // 95 + 1}",
                    title=d["title"],
                    url=d["url"],
                    text=" ".join(words[i : i + 120]),
                )
            )
            if i + 120 >= len(words):
                break
    if not chunks or not query.strip():
        return []
    vec = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), max_features=30000, sublinear_tf=True
    )
    matrix = vec.fit_transform([c["title"] + " " + c["text"] for c in chunks])
    sims = linear_kernel(vec.transform([query]), matrix)[0]
    selected = []
    words = set(re.findall(r"[a-z0-9_]{4,}", query.lower())) - {
        "error",
        "failure",
        "unclassified",
        "unknown",
        "failed",
    }
    for i in sims.argsort()[::-1]:
        c = chunks[int(i)]
        topic = TOPICS.get(c["url"])
        if topic:
            if not re.search(topic, query, re.I) or sims[i] < 0.065:
                continue
        elif sims[i] < 0.16 or not words.intersection(
            re.findall(r"[a-z0-9_]{4,}", (c["title"] + " " + c["text"]).lower())
        ):
            continue
        selected.append(dict(c, similarity=round(float(sims[i]), 3)))
    return selected[:k]


SEEDS.extend(
    [
        (
            "Java null references",
            "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/NullPointerException.html",
            "Java throws NullPointerException when an operation requires an object and receives null. Examples include invoking an instance method or accessing a field on a null reference. Inspect the first failing application frame.",
        ),
        (
            "React hook call rules",
            "https://react.dev/reference/rules/rules-of-hooks",
            "An invalid hook call may occur when a React hook is invoked outside a function component or custom hook. Hooks must be called at the top level so render calls preserve their order.",
        ),
        (
            "Docker memory limits",
            "https://docs.docker.com/engine/containers/resource_constraints/",
            "A Docker container can be terminated by the kernel when memory is exhausted. Compare configured memory limits with measured usage and inspect the OOMKilled state. An exit code alone cannot establish memory exhaustion.",
        ),
    ]
)
SEEDS.append(
    (
        "Scikit-learn train_test_split import",
        "https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.train_test_split.html",
        "Import train_test_split from sklearn.model_selection to split arrays into training and test subsets. An outdated sklearn.cross_validation import in older examples can trigger ModuleNotFoundError.",
    )
)

SEEDS.extend(
    [
        (
            "Socket timeouts",
            "https://docs.python.org/3/library/socket.html",
            "A connection timeout means a socket operation may have exceeded its deadline. Compare elapsed time with the configured timeout. Check connectivity separately from server response time. Python socket settings illustrate this distinction.",
        ),
        (
            "Node.js modules",
            "https://nodejs.org/api/modules.html",
            "Cannot find module or MODULE_NOT_FOUND in Node.js can point to an incorrect relative path or missing package. Check the resolution starting from the importing file and the installed node_modules tree.",
        ),
        (
            "HTTP authentication",
            "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Authentication",
            "For HTTP authentication failure or a 401 challenge, inspect the requested authentication scheme and verify credentials privately. Check access rights separately for a 403.",
        ),
        (
            "Docker process exit",
            "https://docs.docker.com/engine/containers/run/",
            "When a Docker container exited during startup, check the command and exit status. Codes 125, 126 and 127 on docker run can indicate invocation problems. Other codes can come from the container process.",
        ),
        (
            "JavaScript type errors",
            "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/TypeError",
            "JavaScript TypeError can occur when code cannot read properties of undefined or calls a value that is not a function. Inspect the value before the failing operation.",
        ),
        (
            "PostgreSQL connection parameters",
            "https://www.postgresql.org/docs/current/libpq-connect.html",
            "A PostgreSQL connection timeout may involve multiple host attempts. Inspect connect_timeout, host and port for the client environment. Check application pool wait separately.",
        ),
        (
            "Render deployment checks",
            "https://render.com/docs/troubleshooting-deploys",
            "For a failed deployment or build failure on Render, compare the build and start commands, runtime, environment variables and listening port with the deployment logs.",
        ),
    ]
)
# Positive topic gates for curated material only. User runbooks compete on text.
import re

TOPICS = dict(
    zip(
        [seed[1] for seed in SEEDS],
        [
            r"modulenotfounderror|no module named|importerror|python module",
            r"econnrefused|etimedout|\benotfound\b|eai_again|dns resolution",
            r"mongo|27017",
            r"(?:postgres|40p01).*deadlock|40p01|deadlock.*postgres",
            r"\bhttp\b|status.code|response status",
            r"nullpointerexception|java null",
            r"hook call|rules of hooks",
            r"oomkilled|docker.*memory|container.*memory",
            r"sklearn|train_test_split|scikit-learn",
            r"timeout|timed out",
            r"cannot find module|module_not_found|module resolution failed",
            r"authentication|unauthenticated|invalid api key|http.*40[13]",
            r"docker|container.*exit",
            r"cannot read propert|javascript|is not a function",
            r"(?:postgres|psycopg|5432).*?(?:timeout|connect)|timeout.*postgres",
            r"deploy|build failed|no open ports",
        ],
        strict=True,
    )
)
