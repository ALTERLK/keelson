"""What a shell command changes that no checkpoint holds: databases, deployments, servers, containers, registries.

``safety.assess_shell`` asks before these. Programs are recognised by name, also behind ``uv run``, ``npx``,
``docker compose exec`` and the like. The patterns below are matched against the words after the program's name,
options left out. What a script does inside stays unseen; only its name can tell.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from .platforms import IS_WINDOWS
from .safety import _INLINE, _INSTALLERS, _LAUNCHERS, _READ_ONLY, _SUBSHELLS, _verb, expand, tokens

EFFECTS = {      # (zh, en), shown after the command
    "database": ("可能改动数据库，/undo 撤不回来", "can change a database; /undo cannot take that back"),
    "deploy": ("会部署或改动线上服务，/undo 撤不回来", "deploys or changes an online service; /undo cannot take that back"),
    "servers": ("会改动服务器、集群或云资源，/undo 撤不回来",
                "changes servers, a cluster or cloud resources; /undo cannot take that back"),
    "context": ("会切换之后的命令作用于哪个集群、项目或账号，你自己的终端也会跟着变，/undo 撤不回来",
                "changes which cluster, project or account later commands act on, in your own terminal too; /undo cannot "
                "take that back"),
    "containers": ("会删除容器、镜像或数据卷，/undo 撤不回来",
                   "removes containers, images or volumes; /undo cannot take that back"),
    "publish": ("会发布到公共仓库，发出去就收不回", "publishes to a public registry; it cannot be taken back"),
    "script": ("从名字看会部署、发布或改动数据库，/undo 撤不回来",
               "deploys, publishes or changes a database, going by its name; /undo cannot take that back"),
}

# ─── programs ────────────────────────────────────────────────

# Asked about for these subcommands only: the rest of the program works on files. Last, where there is one: the
# options without which it is harmless.
_CHANGES = [
    ("database", "manage.py django-admin django", r"migrate|flush|loaddata|dbshell"),
    ("database", "alembic", r"upgrade|downgrade|stamp"),
    ("database", "aerich", r"upgrade|downgrade|init-db"),
    ("database", "flask", r"db (upgrade|downgrade|stamp)"),
    ("database", "prisma", r"migrate (dev|deploy|reset|resolve)|db (push|execute|seed)"),
    ("database", "sequelize sequelize-cli", r"db:(?!migrate:status)\S+"),
    ("database", "knex", r"migrate:(latest|up|down|rollback)|seed:run"),
    ("database", "typeorm typeorm-ts-node-commonjs typeorm-ts-node-esm", r"migration:(run|revert)|schema:(sync|drop)|query"),
    ("database", "mikro-orm", r"migration:(up|down|fresh)|schema:(create|update|drop|fresh)|seeder:run"),
    ("database", "drizzle-kit", r"(push|migrate)(:\S+)?"),
    ("database", "payload", r"migrate(:(down|fresh|refresh|reset))?"),
    ("database", "rails rake", r"db(console)?|db:(?!migrate:status|version|schema:dump|structure:dump|test:)\S+"),
    ("database", "artisan", r"migrate(:(fresh|refresh|reset|rollback|install))?|db:(seed|wipe)"),
    ("database", "ace", r"migration:(fresh|refresh|reset|rollback|run)|db:(seed|truncate|wipe)"),
    ("database", "console", r"doctrine:(migrations:(migrate|execute)|(schema|database):(create|update|drop)|fixtures:load)"
     r"|d:(m:[em]|[ds]:[cdu]|f:l)"),
    ("database", "mix", r"ecto\.(create|drop|load|migrate|reset|rollback|setup)"),
    ("database", "dotnet", r"ef database (update|drop)"),
    ("database", "flyway", r"migrate|clean|undo|baseline|repair"),
    ("database", "liquibase", r"(update|rollback)(?!\S*sql)\S*|drop-?all"),
    ("database", "gradle gradlew mvn mvnw",
     r"(\S+ )*?\S*(flyway:?(baseline|clean|migrate|repair|undo)|liquibase:?(drop|rollback|update)(?!sql))\S*"),
    ("database", "dbmate", r"up|down|migrate|rollback|create|drop|load"),
    ("database", "goose migrate migrate-mongo", r"(\S+ ){0,2}?(up|up-to|up-by-one|down|down-to|redo|reset|drop|goto|force)"),
    ("database", "atlas", r"schema (apply|clean)|migrate (apply|down|set)"),
    ("database", "diesel", r"setup|migration (run|revert|redo)|database (setup|reset|drop)"),
    ("database", "sqlx", r"migrate (run|revert)|database (create|drop|reset|setup)"),
    ("database", "sea-orm-cli", r"migrate( (up|down|fresh|refresh|reset)|$)"),
    ("database", "supabase", r"db (push|reset)|migration (up|down|repair|squash)"),
    ("database", "airflow", r"db (clean|downgrade|init|migrate|reset|upgrade)"),
    ("database", "dbt", r"build|clone|run(-operation)?|seed|snapshot"),
    ("database", "neonctl pscale turso", r"\S+ (create|delete|destroy|promote|reset|restore)"),
    ("deploy", "supabase", r"functions (deploy|delete)|secrets (set|unset)|projects (create|delete)"),
    ("deploy", "netlify netlify-cli ntl", r"deploy|api|env:(set|unset|import|clone)|sites:(create|delete)"),
    ("deploy", "firebase firebase-tools",
     r"deploy|\S+:(clone|create|delete|deploy|disable|import|push|remove|rollback|set|unset|update)"),
    ("deploy", "railway", r"up|down|deploy|redeploy|restart|delete"),
    ("deploy", "railway", r"variables", "--set"),
    ("deploy", "serverless sls", r"deploy|remove|rollback"),
    ("deploy", "sam", r"deploy|delete|sync|publish"),
    ("deploy", "azd", r"deploy|down|provision|up"),
    ("deploy", "func", r"azure (functionapp|containerapps?) (deploy|publish)|kubernetes deploy"),
    ("deploy", "eb", r"abort|clone|create|deploy|restart|restore|scale|setenv|swap|terminate|upgrade"),
    ("deploy", "cap kamal", r"(\S+ )?(deploy|redeploy|remove|rollback|setup)(:\S+)?"),
    ("deploy", "eas", r"build|deploy|submit|update"),
    ("deploy", "devspace helmfile okteto skaffold tilt werf",
     r"apply|converge|delete|deploy|destroy|dev|down|purge|run|sync|up"),
    ("deploy", "amplify arc chalice convex copilot deployctl modal ng prefect shuttle swa zappa",
     r"((app|env|job|svc) )?(delete|deploy|publish|push|rollback|undeploy)"),
    ("deploy", "mkdocs", r"gh-deploy"),
    ("servers", "cdk cdktf", r"bootstrap|deploy|destroy|import|rollback|watch"),
    ("servers", "pulumi", r"cancel|destroy|down|import|refresh|state|up|update|watch|stack (import|init|rename|rm)"),
    ("servers", "sst", r"deploy|dev|refresh|remove"),
    ("servers", "argocd consul flux istioctl nomad packer vault velero",
     r"(\S+ ){0,2}?(apply|build|create|delete|deploy|destroy|install|purge|put|reconcile|rollback|run|set|stop|sync|"
     r"uninstall|write)"),
    ("servers", "colima kind k3d limactl minikube multipass", r"(cluster )?(delete|purge)"),
    ("servers", "vagrant", r"destroy"),
    ("servers", "wsl", r"\S+", "--unregister"),
    ("servers", "docker podman",
     r"(config|machine|secret|service|stack) (create|deploy|down|reset|rm|rollback|scale|up|update)|swarm \S+"),
    ("context", "k kubecolor kubectl oc", r"config (delete-\S+|rename-context|set(-\S+)?|unset|use(-context)?)|project \S+"),
    ("context", "kubectx kubens", r"\S+"),
    ("context", "docker", r"context (rm|use)"),
    ("context", "aws", r"configure( (import|set|sso\S*)|$)|eks update-kubeconfig"),
    ("context", "az", r"account (clear|set)|aks get-credentials"),
    ("context", "gcloud", r"config (set|unset|configurations (activate|create|delete))|container clusters get-credentials"),
    ("containers", "docker podman nerdctl",
     r"rmi?|(builder|buildx|container|image|network|pod|system|volume) (prune|reset|rm)|compose rm"),
    ("containers", "docker podman nerdctl", r"compose down", "-v", "--volumes", "--rmi"),
    ("publish", "docker podman nerdctl", r"((buildx|compose|image) )?(bake|build)", "--push"),
    ("publish", "docker podman nerdctl", r"(compose |image |manifest )?push"),
    ("publish", "bun cargo changeset deno flit hatch jsr lerna npm ovsx pdm pnpm poetry rye uv vsce yarn",
     r"(npm )?publish"),
    ("publish", "buildah crane oras skopeo", r"copy|push"),
    ("publish", "dart flutter", r"pub publish"),
    ("publish", "pod", r"trunk push"),
    ("publish", "twine", r"upload"),
    ("publish", "mvn mvnw", r"(\S+ )*?(deploy|release:perform)"),
    ("publish", "gradle gradlew", r"(\S+ )*?(\S*:)?[^\s:]*publish(?!\S*tomavenlocal)[^\s:]*"),
    ("publish", "goreleaser", r"release"),
    ("publish", "choco dotnet nuget", r"(nuget )?push"),
    ("publish", "mix", r"hex\.publish"),
]

# Asked about for everything except these subcommands, which only look. An empty alternative: called without a
# subcommand it prints help. The number: how many words an "always allow" rule keeps after the program's name.
_LOOKS = [
    ("database", "createdb createuser dropdb dropuser mongoimport mongorestore mysqlimport pg_restore", 0, r"(?!)"),
    ("database", "mariadb-admin mysqladmin", 1, r"|extended-status|ping|processlist|status|variables|version"),
    ("database", "redis-cli valkey-cli", 1,
     r"m?get|getrange|keys|[hsz]?scan|p?ttl|type|exists|info|ping|dbsize|strlen|time|monitor|l(range|len|index)"
     r"|s(members|card|ismember)|h(get|getall|mget|keys|vals|len|exists)|z(card|count|score|rank|range\S*|rev\S+)"
     r"|x(len|range|info)|config get|client list|cluster (info|nodes)|memory (stats|usage)|object \S+|slowlog (get|len)"
     r"|acl (list|whoami)|command|echo|lastsave|pubsub|randomkey|role|subscribe|json\.get|ft\.(info|search)"),
    ("deploy", "gh-pages", 0, r"(?!)"),
    ("publish", "np release-it semantic-release", 0, r"(?!)"),
    ("deploy", "surge", 1, r"list|login|logout|whoami"),
    ("deploy", "vercel", 2,
     r"build|dev|help|init|inspect|link|list|log(in|out|s)|ls|pull|whoami|\S+ (inspect|list|ls|pull)"),
    ("deploy", "fly flyctl", 2, r"|auth|doctor|info|logs|status|version|(\S+ ){1,2}(list|show|status)"),
    ("deploy", "heroku", 1,
     r"|apps(:info)?|auth:\S+|config(:get)?|help|local\S*|log(in|out|s)|pg(:info)?|ps|releases(:info)?|status|version"),
    ("deploy", "wrangler", 3, r"|build|check|dev|init|login|logout|pages dev|tail|types|whoami|(\S+ ){1,2}(get|info|list)"),
    ("servers", "ansible ansible-playbook ansible-pull", 0, r"(?!)"),
    ("servers", "terraform tofu terragrunt", 2,
     r"|(run(-all)? )?(console|fmt|get|graph|hclfmt|init|log(in|out)|output|plan|providers|show|validate|version)(-all)?"
     r"|state (list|pull|show)|workspace (list|select|show)"),
    ("servers", "k kubecolor kubectl oc", 1,
     r"|api-(resources|versions)|auth (can-i|whoami)|cluster-info|completion|config|describe|diff|events|explain|get|help"
     r"|kustomize|log(in|out|s)|options|plugin|port-forward|project|proxy|rollout (history|status)|top|version|wait|whoami"),
    ("servers", "helm", 1,
     r"|completion|create|dep|dependency|diff|env|get|help|history|inspect|lint|list|ls|package|plugin list|pull|repo|search"
     r"|show|status|template|unittest|verify|version"),
    ("servers", "aws aws-cli", 2,
     r"|configure|help|sso log(in|out)|\S+ (get|help|list|ls|presign|query|scan|tail|wait"
     r"|(batch-get|check|describe|detect|estimate|filter|get|head|list|lookup|search|select|simulate|test|validate)-\S+)"),
    ("servers", "aliyun tccli", 2,
     r"|configure|help|version|\S+ (help|ls|stat|(check|describe|get|list|lookup|query|search)\w*)"),
    ("servers", "gcloud", 3, r"|auth|config|help|info|version|storage (cat|du|ls)|(\S+ ){1,4}?(describe|list|log|read)"),
    ("servers", "az doctl eksctl hcloud kops linode-cli oci", 3,
     r"|auth|help|log(in|out)|validate|version|account get-\S+|(\S+ ){0,4}?(describe|exists|get|list|show|view)"),
    ("servers", "bq gsutil ossutil rclone s3cmd", 1,
     r"|about|cat|check|config|du|head|help|info|la|listremotes|ls\w*|show|size|stat|tree|version"),
]

# Words after which an "always allow" rule is not offered: they throw away data or whole resources.
_FOR_GOOD = re.compile(
    r"\b(data-loss|(flyway)?clean|del|delete|destroy|down|drop(-?all|db|user)?|flush(all|db)?|fresh|prune|purge|rb|"
    r"rclone (bi)?sync|refresh|remove|reset|rm|teardown|terminate|truncate|undeploy|uninstall|unregister|wipe|zero)\b",
    re.IGNORECASE)
_NOT_FOR_GOOD = re.compile(r"-refresh|--reset-(then|values)|--rm$")

# With one of these options a command changes nothing.
_ONLY_TRIES = {"--help", "-help", "--dry-run", "--dryrun", "--dry-run=client", "--dry-run=server"}
_ONLY_TRIES_IN = {
    "alembic": {"--sql"}, "flask": {"--sql"}, "artisan": {"--pretend"}, "goreleaser": {"--snapshot"},
    "manage.py": {"--check", "--plan"}, "django-admin": {"--check", "--plan"}, "django": {"--check", "--plan"},
    "ansible": {"--check", "-C", "--list-hosts"},
    "ansible-playbook": {"--check", "-C", "--list-hosts", "--list-tags", "--list-tasks", "--syntax-check"},
    "redis-cli": {"--bigkeys", "--hotkeys", "--latency", "--memkeys", "--scan", "--stat"},
    "make": {"-n", "--just-print"}, "just": {"-n"}, "task": {"-n", "--dry"}, "gradle": {"-m"}, "gradlew": {"-m"},
}
_CHECKS_SYNTAX = {"bash": "-n", "sh": "-n", "zsh": "-n", "node": "--check", "php": "-l", "ruby": "-c"}

# ─── queries ─────────────────────────────────────────────────

_DB_CLIENTS = {"sqlite3", "psql", "pgcli", "mysql", "mysqlsh", "mariadb", "mycli", "litecli", "usql", "sqlcmd",
               "invoke-sqlcmd", "invoke-sqlitequery", "sqlplus", "snowsql", "duckdb", "clickhouse-client", "cqlsh",
               "mongosh", "mongo"}
_READS = re.compile(
    r"[\s(]*(?:(?:select|show|explain|describe|desc|values|with|use|pragma|from|summarize|table)\b"
    r"|\.(?:changes|databases|dbinfo|dump|echo|eqp|fullschema|headers?|help|indexes|indices|mode|nullvalue|print|schema|"
    r"separator|show|stats|tables|timer|width)(?=\s|$)|\\(?:conninfo|l|z|d\w*)[+S]*(?=\s|$)"
    r"|(?:(?:EJSON\.|JSON\.)?\w+\()?db(?:\.\w+|\.getCollection\([^)]*\))*?"
    r"\.(?:aggregate|count\w*|distinct|estimated\w+|find(?:One)?|get\w+|stats|version)\()", re.IGNORECASE)
_WRITES = re.compile(
    r"\b(?:alter|attach|call|copy|create|delete|drop|exec|execute|grant|insert|into|merge|reindex|revoke|truncate|"
    r"update|upsert|vacuum)\b|^\s*pragma\b.*="
    r"|\.(?:adminCommand|bulkWrite|create|delete|drop|findAndModify|findOneAnd|insert|remove|rename|replace|runCommand|"
    r"save|shutdown|update)\w*\(|\$out\b", re.IGNORECASE)
# These never write to the database, whatever words are in them.
_ONLY_SHOWS = re.compile(r"\s*(?:(?:desc|describe|show)\b|\\?copy\s*(?:\(\s*select\b.*\)|[\w.]+)\s*to\s+(?:'|stdout))",
                         re.IGNORECASE | re.DOTALL)
_DROPS = re.compile(r"\b(?:delete(?!d)|drop|truncate)", re.IGNORECASE)
_SQL_TEXT = re.compile(r"'[^']*'|\"[^\"]*\"|--\s[^\n]*|/\*(?!!).*?(?:\*/|\Z)", re.DOTALL)

# The same for code passed to an interpreter, where most words are not SQL, and to the shell of a web framework.
_CODE_WRITES_DB = re.compile(
    r"\b(?:insert\s+(?:or\s+\w+\s+)?into|replace\s+into|delete\s+from|update\s+\S+\s+set|truncate\s+table|"
    r"(?:alter|create|drop)\s+(?:\w+\s+){0,2}?(?:column|database|index|schema|table|view))\b|\.drop_all\(", re.IGNORECASE)
_CODE_USES_DB = re.compile(r"connect|cursor|\bdb\b|drop_all|engine|execute|quer(?:y|ies)|session", re.IGNORECASE)
_APP_SHELLS = {"manage.py": {"shell", "shell_plus"}, "flask": {"shell"}, "rails": {"r", "runner"}, "artisan": {"tinker"}}
_APP_WRITES_DB = re.compile(
    r"(?:\.|::|->)(?:bulk_|force_?)?(?:create|delete|destroy|drop|insert|save|truncate|update|upsert)(?!d|ed)",
    re.IGNORECASE)

# ─── programs that run others, and scripts ───────────────────

_OPTION_VALUES = set(
    "-C -F -a -c -dir -e -f -h -l -n -p -path -database -source -u -v -w -x --app --config --context --cwd --dir "
    "--directory --endpoint-url --entrypoint --env --env-file --extra --file --filter --group --index --knexfile "
    "--kube-context --kubeconfig --mount --name --namespace --network --output --package --platform --prefix --profile "
    "--project --project-directory --project-name --publish --python --region --schema --settings --stack --stage "
    "--subscription --url --user --volume --with --workdir --workspace".split())
_INTERPRETER_VALUES = set("-I -P -W -X -c -command -ep -eval -executionpolicy -o -p -r --env-file --eval --import --loader "
                          "--print --project --require --tsconfig".split())
# Where a program means something else by an option: here it takes no value, there it does.
_FLAGS = {"mariadb-admin": {"-f"}, "mvn": {"-e"}, "mvnw": {"-e"}, "mysqladmin": {"-f"}, "pnpm": {"-w"},
          "redis-cli": {"-c", "-x"}, "tox": {"-e"}}
_VALUES = {"flask": {"-A"}, "gradle": {"--configuration", "--tests"}, "gradlew": {"--configuration", "--tests"},
           "mvn": {"-P", "-pl"}, "mvnw": {"-P", "-pl"}, "cargo": {"--features", "--manifest-path", "--target"},
           "typeorm": {"-d"}}

# Programs that run the command line after them: what comes in between (matched like the patterns above).
_RUNNERS = [
    ("bash cmd sh zsh powershell pwsh", r"", _INTERPRETER_VALUES),
    ("babel-node node perl php python ruby ts-node ts-node-dev tsx vite-node", r"", _INTERPRETER_VALUES | {"-e"}),
    ("bunx cross-env npx pnpx symfony uvx winpty", r"", _OPTION_VALUES),
    ("cargo", r"((run|xtask) )?", _OPTION_VALUES),
    ("go", r"run ", {"-C", "-exec", "-ldflags", "-mod", "-tags"}),
    ("wsl", r"", {"-d", "--distribution", "-u", "--user", "--cd"}),
    ("dotenv", r"(run )?", _OPTION_VALUES),
    ("k3s microk8s minikube", r"(?=kubectl )", _OPTION_VALUES),
    ("aws-vault chamber direnv", r"exec \S+ ", _OPTION_VALUES),
    ("mise", r"(exec|run|x) ", _OPTION_VALUES),
    ("conda devbox doppler dotenvx hatch infisical mamba micromamba op pdm pipenv pipx pixi poetry railway rye uv", r"run ",
     _OPTION_VALUES),
    ("bundle", r"exec ", _OPTION_VALUES),
    ("npm", r"(exec|run|run-script|x) ", _OPTION_VALUES),
    ("bun pnpm yarn", r"((workspace \S+|workspaces foreach) )?((dlx|exec|run|x) )?", _OPTION_VALUES),
    ("composer deno lerna", r"((run|run-script|task) )?", _OPTION_VALUES),
    ("docker nerdctl podman", r"(compose |container )?(exec|run) \S+ ", _OPTION_VALUES),
]
# Programs whose words are the names of tasks, each of which runs; and those whose first word may be a command of the
# project's own, such as `flask init-db`.
_TASK_RUNNERS = {"ant", "doit", "fab", "fastlane", "gmake", "gradle", "gradlew", "grunt", "gulp", "inv", "invoke",
                 "just", "make", "mingw32-make", "mvn", "mvnw", "nmake", "nox", "nx", "poe", "rake", "task", "tox",
                 "turbo"}
_FRAMEWORKS = {"ace", "artisan", "console", "flask", "manage.py", "rails"}
# "migrate" can also be about code, and "release" also names a kind of build: `migrate_config.py`, `assembleRelease`.
_NAME_ACTS = re.compile(
    r"\b(?:(?:re|un)?deploy|destroy|promote|provision|(?:un)?publish|rollback|rollout|ship)\b"
    r"|\bmigrate(?=$| (?:all|data|database|db|deploy|dev|down|fresh|latest|live|prod|production|reset|rollback|run|schemas?|"
    r"staging|tables?|tenants?|undo|up)\b)"
    r"|\bmigrations? (?:apply|down|revert|run|up)\b|\b(?:apply|run) (?:\w+ )?migrations?\b"
    r"|(?:^|\b(?:ci|create|cut|do|gh|github|npm|tag) )release\b"
    r"|\b(?:docker|images?) push\b|\bpush images?\b|\b(?:push|upload) (?:live|prod|production|staging)\b"
    r"|\b(?:database|db|prisma) (?:clean|clear|create|delete|downgrade|drop|fresh|import|init|load|nuke|populate|push|"
    r"rebuild|recreate|refresh|reset|restore|seed|setup|sync|truncate|upgrade|wipe)\b"
    r"|\b(?:clean|clear|create|drop|init|nuke|populate|recreate|reset|restore|seed|setup|truncate|wipe) (?:\w+ )?"
    r"(?:database|db|tables)\b|^seed(?: data)?$"
    r"|\b(?:helm|infra|k8s|kube|terraform|tf) (?:apply|down|up|upgrade)\b")
_NAME_LOOKS = re.compile(
    r"^(?:check|lint|tests?|validate|verify)\b"
    r"|\b(?:build|changelog|check|config|diff|dry(?: run)?|generate|guide|helpers?|info|lint|list|local(?:host)?|make|new|"
    r"notes|plan|settings|snapshot|status|utils?|validate)$|(?<!database )(?<!db )\bcreate$")

_BEFORE_COMMAND = _LAUNCHERS | {"!", "caffeinate", "do", "elif", "else", "if", "parallel", "setsid", "source", "stdbuf",
                                "then", "unbuffer", "until", "while"}


# ─── judging one command ─────────────────────────────────────

class Effect(NamedTuple):
    what: str                             # key of EFFECTS
    key: str                              # what an "always allow" rule would cover; "" where none could
    once: bool                            # may only be allowed once


class _Rule(NamedTuple):
    effect: str
    words: re.Pattern
    looks: bool = False                   # `words` is what is not asked about
    keep: int = 0
    only_with: tuple[str, ...] = ()


def _build_rules() -> dict[str, list[_Rule]]:
    rules: dict[str, list[_Rule]] = {}
    for effect, programs, words, *options in _CHANGES:
        for program in programs.split():
            rules.setdefault(program, []).append(
                _Rule(effect, re.compile(rf"(?:{words})(?=\s|$)"), only_with=tuple(options)))
    for effect, programs, keep, words in _LOOKS:
        for program in programs.split():
            rules.setdefault(program, []).append(_Rule(effect, re.compile(rf"(?:{words})(?=\s|$)"), True, keep))
    return rules


_RULES = _build_rules()
_RUNS = {program: (between, values) for programs, between, values in _RUNNERS for program in programs.split()}


def _program(word: str) -> str:
    """The name to look up: `node_modules/.bin/prisma`, `prisma@5`, `@railway/cli`, `npm:prisma`, `python3.12`."""
    package = re.match(r"(?:.*node_modules[\\/](?:\.bin[\\/])?|(?:npm|jsr):)((?:@[\w.-]+[\\/])?[\w.-]+)", word)
    name = _verb(re.sub(r"^@([\w-]+)[\\/]cli\b", r"\1", package.group(1) if package else word))
    name = re.sub(r"(?<=.)@.*", "", name)
    return "python" if re.fullmatch(r"py|i?python[\d.]*w?|pypy\d?", name) else name


def _plain(words: list[str], values: set[str]) -> list[int]:
    """Indexes of the words that are not options, values of options (``values``) or redirections."""
    found, skip = [], False
    for i, w in enumerate(words):
        if skip and not w.startswith("-"):
            skip = False
        elif re.match(r"[\d*&]?[<>]", w):
            skip = w[-1] in "<>"
        elif w.startswith("-"):
            skip = w in values or (len(w) > 2 and w.lower() in values)
        else:
            found.append(i)
            skip = False
    return found


def _for_good(words: list[str]) -> bool:
    """Do these words throw away data or whole resources: `-destroy`, `rm`, `DeleteInstance`?"""
    text = " ".join(w for w in words if not _NOT_FOR_GOOD.match(w))
    return bool(_FOR_GOOD.search(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)))


def _only_reads(client: str, words: list[str]) -> bool:
    """Do the queries on a database client's command line only read? Without one (a file, a pipe): unknown, so no."""
    if ":memory:" in words or any(w in ("--help", "-help", "--version", "-version", "-V", "--list") for w in words):
        return True
    if client == "psql" and any(re.fullmatch(r"-[Aqtx]*l[Aqtx]*", w) for w in words):
        return True
    if any(re.match(r"-[fi]$|-init$|--?(?!-?defaults)[\w-]*file\b", w, re.IGNORECASE) for w in words):
        return False
    queries: list[str] = []
    for w in words:
        text = re.sub(r"^-(?:-[\w-]+=|[a-zA-Z](?=\S+\s))", "", w)      # --command=…, -e"…"
        if re.match(r"\w+=|\w+://|(?!\.[a-z]+\s).*\.(?:db|sqlite\d?|duckdb)$", text):
            continue                                                  # where the database is
        if re.search(r"\s", text) or _READS.match(text):
            if "\\" not in text:          # what a backslash does to a quote differs between databases
                text = _SQL_TEXT.sub(lambda m: "''" if m.group()[0] in "'\"" else " ", text)
            queries += [q for q in re.split(r";|\n(?=\s*[.\\])", text) if q.strip()]
    return bool(queries) and all(
        _ONLY_SHOWS.match(q) or (_READS.match(q) and not _WRITES.search(q)) for q in queries)


def _spaced(name: str) -> str:
    """`deployProd`, `db:reset`, `drop_tables.py` → `deploy prod`, `db reset`, `drop tables`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|[^A-Za-z0-9]+", " ", re.sub(r"\.\w{1,4}$", "", name)).strip().lower()


def _acts(word: str) -> bool:
    """Does the name of a script or task say that it changes such a thing: `scripts/deploy_prod.sh`, `db:reset`?"""
    *folders, name = re.split(r"[\\/]", word)
    if not re.fullmatch(r"(?!\$)[\w.:@+~-]+", name):                  # a text or a variable, in PowerShell
        return False
    if re.search(r"[._](?:spec|test)\.\w+$", name) or {"__tests__", "spec", "test", "tests"}.intersection(folders):
        return False
    return bool(_NAME_ACTS.search(_spaced(name))) and not _NAME_LOOKS.search(_spaced(name))


def _code(program: str, words: list[str], script: int) -> str | None:
    """The code on the command line of an interpreter or a shell; "\\n" marks the text of a here-document. What comes
    after the word ``script`` belongs to a script: `python manage.py shell -c "…"`."""
    for i, word in enumerate(words[:script + 2]):
        flag = words[i - 1] if i else ""
        if program in _INLINE and (flag in _INLINE[program] or "\n" in word):
            return word
        if flag.lower() in _SUBSHELLS.get(program, ()) or (
                program in _SUBSHELLS and re.fullmatch(r"-\w*c(?:ommand)?", flag.lower())):
            return " ".join(words[i:])
    return None


def _by_rule(rule: _Rule, program: str, rest: list[str], named: list[str]) -> Effect | None:
    """What ``rule`` says about a call of ``program``: ``named`` are the words of ``rest`` that count."""
    match = rule.words.match(" ".join(re.sub(r"\s+", "_", w) for w in named).lower())
    if rule.looks:
        if match or (not named and any(w.lower() in ("--version", "-version", "-v") for w in rest)):
            return None
        return Effect(rule.effect, " ".join([program, *named[:rule.keep]]),
                      rule.effect == "publish" or _for_good([program, *rest]))
    if not match or (rule.only_with and not any(w.startswith(rule.only_with) for w in rest)):
        return None
    if rule.effect == "containers":       # a container is made to be thrown away, its volumes are not
        once = bool(re.search(r"down|prune|reset|volume", match.group())) or any(
            re.fullmatch(r"-\w*v\w*|--volumes", w) for w in rest)
    else:
        once = rule.effect == "publish" or _for_good([match.group(), *rest])
    return Effect(rule.effect, f"{program} {match.group()}", once)


def _by_name(before: list[str], first: str, rest: list[str], named: list[str]) -> tuple[str, str]:
    """(rule key, name) of a script, a task or a command of the project's own whose name says what it changes."""
    program = _program(first)
    if program in _TASK_RUNNERS or program in _FRAMEWORKS:
        names = [*named, *(w.partition("=")[2] for w in rest if re.match(r"--targets?=", w))]       # nx --target=deploy
        if program in ("gradle", "gradlew"):
            names = [w.rsplit(":", 1)[-1] for w in names]             # :app:deploy
        name = next((w for w in names[:1 if program in _FRAMEWORKS else None] if "=" not in w and _acts(w)), "")
        return (" ".join([*before, first, name]), name) if name else ("", "")
    if _acts(first) and (program not in _RULES or (before and not named)):
        return " ".join([*before, first]), first
    own = (re.search(r"[\\/.]", first) and "node_modules" not in first) or before[-2:] in (["cargo", "run"], ["go", "run"])
    if named and (own or ":" in named[0]) and program not in _READ_ONLY:                            # python cli.py migrate
        word = " ".join(named[:2] if named[0] in ("database", "db") else named[:1])
        if re.fullmatch(r"(?!release$)[\w: -]+", word) and _acts(word.replace(" ", ":")):
            return " ".join([*before, first, word]), word
    return "", ""


def _effects(words: list[str], depth: int) -> list[Effect]:
    """What one command changes, looking through the programs that only run another one."""
    before: list[str] = []                # `uv run python`: the words before the program that does the work
    for _ in range(9):                    # one round per runner
        words = words[next((i for i, w in enumerate(words) if not re.match(r"\w+=", w)), len(words)):]     # cross-env A=1 …
        if not words:
            return []
        first, *rest = words
        program = _program(first)
        if program == "docker-compose":
            program, rest = "docker", ["compose", *rest]

        if program in _DB_CLIENTS:
            reads = _only_reads(program, rest)
            return [] if reads else [Effect("database", program, bool(_DROPS.search(" ".join(rest))))]
        if re.match(r"(?!(?:connect|find|get|select|test)-)\w+-az[a-z]", program):    # Azure PowerShell
            return [Effect("servers", program, _for_good([program]))]
        if program == "sls" and IS_WINDOWS and not before:            # Select-String in PowerShell
            return []

        between, values = _RUNS.get(program, (None, _OPTION_VALUES))
        plain = _plain(rest, (values | _VALUES.get(program, set())) - _FLAGS.get(program, set()))
        named = [rest[i] for i in plain]
        tries = (_ONLY_TRIES | _ONLY_TRIES_IN.get(program, set())).intersection(rest) or rest[-1:] == ["-h"]
        if named and named[0] in _APP_SHELLS.get(program, ()):
            text = " ".join(rest)
            return [Effect("database", "", False)] if _APP_WRITES_DB.search(text) or _CODE_WRITES_DB.search(text) else []
        if named[:1] == ["exec"] and program in ("k", "kubecolor", "kubectl", "oc"):
            inside = rest[rest.index("--") + 1:] if "--" in rest else [rest[i] for i in plain[2:]]
            if all(_verb(c[0]) in _READ_ONLY for c in _commands_in(" ".join(inside))) and not _for_good(inside):
                return []                                             # kubectl exec web -- ls /app
        for rule in _RULES.get(program, ()):
            effect = _by_rule(rule, program, rest, named)
            if effect or rule.looks:
                return [effect] if effect and not tries else []
        if between is None or (named and named[0].lower() in _INSTALLERS.get(program, ())):
            break                                                     # `yarn add`: judged as an installer

        code = _code(program, rest, plain[0] if plain else len(rest))
        if code is not None and program in _INLINE:
            changes = _CODE_WRITES_DB.search(code) and _CODE_USES_DB.search(code) and ":memory:" not in code
            return [Effect("database", "", False)] if changes else []
        if code is not None:
            return [effect for _, effect in effects_of(code, depth=depth + 1)] if depth < 4 else []

        inner = re.match(between, " ".join([*(re.sub(r"\s+", "_", w) for w in named), ""]).lower())
        n = inner.group().count(" ") if inner else len(plain)
        image = _program(named[n - 1]).split(":")[0] if n > 1 and "run" in named[:n - 1] else ""
        if image in _RULES:                                           # docker run hashicorp/terraform:1.9 apply
            before += [first, *named[:n - 1]]
            words = [image, *rest[plain[n - 1] + 1:]]
            continue
        if n >= len(plain) or _CHECKS_SYNTAX.get(program) in rest[:plain[0]]:
            return []
        before += [first, *named[:n]]
        words = rest[plain[n]:]
    else:
        return []

    if tries and (program in _TASK_RUNNERS or program in _FRAMEWORKS):
        return []
    key, name = _by_name(before, first, rest, named)
    return [Effect("script", key, _for_good([_spaced(name)]))] if key else []


# ─── the command line ────────────────────────────────────────

_CUT = re.compile(r"""(?:"[^"]*(?:"|$)|'[^']*(?:'|$)|&(?!&)|[^"'&;|\n]+)+|&&|\|\|?|[;\n]""")
_HERE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1|@(['\"])$")
_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")
_SUBSTITUTION = re.compile(r"\$\(([^()]*)(?:\)|$)|`([^`]+)`")
_PIECES = re.compile(r"""(?:"[^"]*(?:"|$)|'[^']*(?:'|$)|\$\{[^}\s]{0,99}\}|\{\}|[^\s"'(){}])+|[(){}]""")


def _unrun(text: str) -> str:
    """``text`` without what would run a command inside it."""
    return re.sub(r"`|\$(?=\()", " ", text)


def _flat(command: str) -> str:
    """One command per line: lines that go on in the next one are joined, and a here-document or here-string becomes one
    quoted word, since its text is no command (unless a shell reads it)."""
    sign = "`" if IS_WINDOWS else "\\"
    lines, text = [""], []
    end, literal, goes_on = "", False, True
    for line in command.split("\n"):
        if IS_WINDOWS:
            line = line.rstrip("\r")
        if end:
            if line.strip() != end and not (end[1:] == "@" and line.startswith(end)):
                text.append(line)
                continue
            quote = "" if lines[-1].count('"') % 2 else '"'           # git commit -m "$(cat <<EOF …
            body = "\n".join([*text, ""]).replace('"', "'" if quote else " ")
            lines[-1] += f" {quote}{_unrun(body) if literal else body}{quote}{line.strip()[len(end):]}"
            text, end = [], ""
            continue
        here = _HERE.search(line)
        if here and not re.search(r"(?:^|[\s|;&(/])(?:ba|z)?sh(?=\s|$)", line):
            end, literal = here.group(2) or here.group(3) + "@", "'" in here.group() or here.group(1) == '"'
            line = line[:here.start()] + line[here.end():]
        if goes_on:
            lines[-1] += line
        else:
            lines.append(line)
        goes_on = "#" not in line and line[-1:] == sign and line[-2:-1].isspace()        # a comment ends with its line
        if goes_on:
            lines[-1] = lines[-1][:-1]
    return "\n".join([*lines, *text])


def _printed(part: str) -> list[str]:
    """What `echo "…"`, or a bare text in PowerShell, hands to the next command."""
    words = tokens(part)
    if words and words[0].lower() in ("echo", "printf", "write-output"):
        return [" ".join(words[1:])]
    return words[:1] if part[:1] in ("'", '"') else []


def _commands_in(part: str) -> list[list[str]]:
    """The commands in one part of a command line, as words: also those in `{ … }`, `( … )` and `$( … )`, behind `&`,
    `$out =` or `-exec`, and behind launchers such as `time`, `env A=1`, `xargs -n 1` and `then`."""
    if IS_WINDOWS:
        part = part.replace("`", " ")     # it escapes a character there and runs nothing
    texts = [_QUOTED.sub(lambda m: m.group() if m.group()[0] == '"' else _unrun(m.group()), part)]
    for _ in range(3):                    # innermost first
        inside = _SUBSTITUTION.findall(texts[0])
        texts[0] = _SUBSTITUTION.sub("_", texts[0])
        texts += [a or b for a, b in inside]
    commands: list[list[str]] = []
    for text in texts:
        first = words = []
        commands.append(first)
        runs, called = True, False        # not the arguments of a method, nor what follows a closing bracket
        for match in _PIECES.finditer(text):
            piece = match.group()
            if piece in ("(", "{", "&"):
                words, called = [], piece == "&"
                runs = piece != "(" or not re.match(r"\w", text[match.start() - 1:match.start()])
                commands.append(words)
            elif piece in (")", "}"):
                runs = False
            elif IS_WINDOWS and not words and not called and re.fullmatch(r"(['\"])[^'\"\\/]*\1", piece):
                runs = False              # a text, in PowerShell
            elif runs and piece != "`":
                words += tokens(piece)
        if first[1:2] == ["="] and first[0].startswith("$"):
            del first[:len(first) if re.match(r"\s*\S+\s*=\s*['\"@]", text) else 2]           # a string, a list
    for command in commands[:]:
        at = next((i for i, w in enumerate(command) if w in ("-exec", "-execdir", "-ok")), None)
        if at is not None:
            commands.append(command[at + 1:])
    for command in commands:
        launched = False
        while command and (_verb(command[0]) in _BEFORE_COMMAND or launched and (
                not _verb(command[0]) or re.match(r"-|\w+=|\d+\w?$", command[0]))):
            launched = True
            del command[0]
    return [command for command in commands if command]


def effects_of(command: str, local: dict[str, str] | None = None, *, depth: int = 0) -> Iterator[tuple[str, Effect]]:
    """(part of the command line, what it changes). ``local``: variables set earlier in the same command line;
    ``depth``: how many `sh -c "…"` it stands in."""
    part = source = ""
    drops = bool(_DROPS.search(command))                              # cat drop.sql | psql
    for match in _CUT.finditer(_flat(command)):
        if match.group() in ("&&", "||", "|", ";", "\n"):
            source = part if match.group() == "|" else ""
            continue
        part = match.group().strip()
        for words in _commands_in(part) if part[:1] != "#" else ():
            words[0] = expand(words[0], local)[0]                     # & $psql -c "…"
            names = {_verb(w) for w in words}
            if source and (names & _DB_CLIENTS or names & _APP_SHELLS.keys()):
                words += _printed(source)
            for effect in _effects(words, depth):
                if effect.key in _DB_CLIENTS and drops:
                    effect = effect._replace(once=True)
                yield re.sub(r"\s*\n.*", " …", part, flags=re.DOTALL), effect
