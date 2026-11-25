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
    return [
        dict(chunks[int(i)], similarity=round(float(sims[i]), 3))
        for i in sims.argsort()[::-1][:k]
        if sims[i] >= 0.08
    ]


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
