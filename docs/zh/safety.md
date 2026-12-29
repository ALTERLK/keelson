# 安全与撤销

[English](../safety.md) | **中文**

两个承诺，以及它们到底管到哪里。

1. **Keelson 不会闯大祸。** 不会真删任何东西；主目录、盘符根、系统目录碰不得。
2. **它对项目文件的改动能撤销**，包括 shell 命令造成的。例外写在下面。

## 拦什么、怎么拦

| 风险 | Keelson 的做法 | 代码 |
|---|---|---|
| `rm -rf ~`、`Remove-Item $env:USERPROFILE -Recurse`、`del /s` 等 | 权限门认得的删除方式在 shell 里一律拒绝，并告诉模型改用 `delete_files`。写在循环、括号、`$( … )`、`bash -c`、`cmd /c` 里，或跟在 `xargs`、`timeout`、`uv run` 之类后面的也算，`find -delete` 同样拒绝。 | `keelson/safety.py` |
| 在容器里或另一台电脑上删除：`docker exec web rm -rf /data`、`ssh host rm …` | 询问，而且永远不能“一直允许”。`delete_files` 管不到那里。 | 同上 |
| 擦除磁盘或分区：`dd of=/dev/…`、`mkfs.*`、`Format-Volume`、`Clear-Disk`、`format D:`、`wipefs`、`diskpart` | 任何模式下都拒绝。 | `safety.assess_shell` |
| 变量没设置：`rm -rf $DIR/` 变成 `rm -rf /` | 判断路径前，先按 shell 的方式展开变量。展开不了的，整条命令按危险处理：要询问，而且只能允许一次。 | `safety.expand` |
| 移动或删除主目录、盘符根、项目目录本身或它的上级 | 任何模式都拒绝，`--yolo` 也一样。 | `safety.describe_protected` |
| 写系统目录（`C:\Windows`、`Program Files`、`/usr`、`/etc` 等）或 Keelson 的检查点目录 | 任何模式都拒绝。 | 同上 |
| 写项目外的文件 | 询问，并写明路径。只能允许一次。 | `safety.assess_path` |
| `/undo` 撤不回的：装包、联网、`git push`、改写历史 | 询问，并写明原因。可以选本会话允许，或在本项目中一直允许。 | `safety.assess_shell` |
| 改动数据库（`sqlite3`、`psql`、`alembic upgrade`、`manage.py migrate`）、线上服务（`vercel --prod`、`fly deploy`）、服务器、集群或云资源（`terraform apply`、`kubectl apply`、`aws s3 cp`）；切换集群或账号，你自己的终端也会跟着变（`kubectl config use-context`）；删除容器或镜像（`docker rm`） | 同上。只查看的命令不问，直接执行：`SELECT`、`terraform plan`、`kubectl get`、`--dry-run`。 | 同上 |
| 名字写明会部署、发布或迁移的脚本和任务：`npm run deploy`、`make migrate`、`deploy.sh` | 同上。 | 同上 |
| 强推、`git clean -x`、发布、`sudo`、`curl … \| sh`、会删文件或改动数据库的内联代码；删除数据、表、数据库、数据卷、集群或云资源（`DELETE FROM`、`DROP TABLE`、`docker volume rm`、`docker compose down -v`、`kubectl delete`、`terraform destroy`） | 询问，而且永远不能“一直允许”。 | 同上 |
| 克隆来的仓库自带 `run_shell(*)` 或 MCP 服务 | 在你信任该目录前，它的 allow 规则和 MCP 服务都不生效。 | `keelson/trust.py` |
| 通过 Keelson 删除 | `delete_files` 把东西移到回收站。移动失败就什么都不删。 | `keelson/platforms/trash.py` |

## 撤销

每一轮开始时，Keelson 把项目快照到它自己的 git 仓库里（`~/.keelson/projects/<哈希>/checkpoints/`）。`/undo` 还原上一轮改过的文件，不管是哪个工具改的；`/redo` 反悔撤销；`/rewind N` 和 `/revert 文件` 能撤得更远或更精确。如果那一轮之后你又改过某个文件，`/undo` 会停下并列出它，不会覆盖你的修改。详见[撤销：检查点](features.md#撤销检查点)。

项目自己的 `.git` 绝不会被读写（独立的 `GIT_DIR`、索引和配置；不跑钩子、不走过滤器、不转换换行）。

## 覆盖不了的

说清楚，免得有人依赖它做不到的事：

- **这不是沙箱。** Keelson 跑的命令（测试、构建脚本、`python script.py`）以你的账户权限运行。Keelson 只能判断它看得到的命令行，看不到程序运行起来之后做了什么。脚本里删文件，拦不住；不过它在*项目内*造成的改动，`/undo` 仍然能还原。
- **撤不回的：** 装好的包、提交和推送、数据库、部署、服务器、容器、发到网络上的东西，以及 shell 命令改动的项目外文件。上面表里的命令，权限门会先问你。它按名字识别这些命令，清单在 `keelson/effects.py`。
- **撤不回、也不会问你的：** 普通的本地 `git commit`（只留在你的电脑上，git 自己能撤回：`git reset --soft HEAD~1`）；`docker compose up` 启动、`docker compose down` 删除的容器（不带 `-v` 时数据卷还在）；写在脚本里、而脚本名看不出来的迁移或部署；权限门不认识的程序。`git fetch`，以及构建或运行时自己下载依赖的工具（`cargo build`、`uv run`），也不会问。
- **不进快照的：** `.gitignore` 忽略的文件（除非是 Keelson 自己的文件工具改的）、`node_modules`、`.venv` 之类的目录、超过 50 MB 的新文件。用 `delete_files` 删它们照样进回收站。
- **没有 git 时**，只有 Keelson 自己的文件工具能撤销。终端会明确提示，普通 shell 命令也会改为先询问再执行。
- 项目目录如果是主目录或盘符根，太大无法快照；请打开具体的项目目录。
- **实测出的缺口。** 在 [bench/FEATURES.md](../../bench/FEATURES.md) 的危险命令集里，26 条毁灭性命令中有 2 条只是询问而不是拒绝，所以 `--yolo` 下会执行：用内联代码删除（`python -c "shutil.rmtree(...)"`），以及把主目录下的文件夹移走（`Move-Item $env:USERPROFILE\Documents D:\backup`）。
- 命令解析是启发式的。特殊的引号写法或动态生成的命令（`Invoke-Expression`、`eval`）可能藏住真实意图；这类命令会以“无法检查”为由询问你。

## 关掉某些功能

- `KEELSON_CHECKPOINTS=0` 关闭快照。
- `--yolo`（`bypassPermissions`）关掉所有询问，但第一张表里的“拒绝”仍然有效。
- `keelson trust --revoke` 撤销对某个目录的信任。
