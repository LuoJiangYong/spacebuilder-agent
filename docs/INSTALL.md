# SpaceBuilder 安装、升级与回退

适用于本地候选。维护工具仅操作明确选定的 Codex 主目录。第一次试用可创建一个独立空目录作为主目录，在其中完成以下演练。日常使用要核对实际宿主的主目录，同名项目候选需另行指定。安装 Skill 不会安装 Blender、启用自动执行或修改已有工程。

## 开始前

保留同一批的 ZIP、manifest.json、local_skill.py 和本说明。先从可信交付记录核对维护工具和 ZIP 各自的 SHA-256。清单便于检查文件一致性，无法单独证明来源。不要运行来源不明的工具或把含工程资料的目录当作安装包。

以下命令在候选目录执行。将 `<主目录>` 和 `<项目目录>` 换成已存在的真实绝对目录，`<候选目录>` 是包含 ZIP 的目录，`<包摘要>` 取本次实际平台的完整 ZIP SHA-256。维护工具使用 Python 3.11 或更新版的标准库。Windows 可先用 `Get-FileHash -Algorithm SHA256 -LiteralPath 文件路径` 逐项核对。包名和版本号相同也可能有不同字节。

```text
python -B local_skill.py --home "<主目录>" --workspace "<项目目录>" inspect --candidate "<候选目录>" --archive <包摘要>
```

看 `path`、`tree` 和 `conflicts`。发现其他同名入口时，先明确项目使用哪个版本。不要直接删除项目候选。确需维护用户安装时，选择无同名入口的工作目录复核。维护工具只查指定项目目录及上级常见位置，仍以宿主实际发现为准。

## 首次安装

仅在 `tree` 为 `absent` 时执行。随后重跑上面的 inspect，核对 `matches` 为 true。版本为空表示旧安装没有可识别的版本文件。Windows 上建议选较短的本地目录，避免部分宿主或外部工具无法打开过深路径。

```text
python -B local_skill.py --home "<主目录>" --workspace "<项目目录>" install --candidate "<候选目录>" --archive <包摘要>
```

打开 `<主目录>/skills/spacebuilder-agent`。在希望使用的 Python 环境中执行检查。工作台缺少依赖时，可在单独虚拟环境按 `python -m pip install -r scripts/requirements.txt` 补齐。不要将依赖安装进 Blender。

```text
python -B scripts/skill_info.py
python -B scripts/skill_info.py --blender "<选定的 Blender 可执行程序>"
```

第一条只检查工作台和运行身份。第二条用于需要原生制作的场景，核对明确选择的 Blender 版本及构建。打开整屋还需要支持 WebGL 2 的浏览器。工作台从「功能导航」查看版本与可用入口。旧工程自带独立启动器时，按该工程说明接续，保留原面板和原生来源。

新开宿主会话并指定项目。可以说“继续这个住宅空间建模项目，按项目入口只读核对整屋来源，告诉我实例数和实际脚本路径”。也可以说“使用 $spacebuilder-agent，检查这个工程已交付的静帧与漫游，分别说明来源和未完成项”。首次使用可先提供一份户型图和已知尺寸，请求整理缺口，未知尺寸保留待核。检查实际命中路径与 inspect 一致。同名工作区可能仍选用项目版。不要假定已打开会话热更新。

## 升级和卸载

先关闭使用该安装的服务。用原包执行 inspect 检查本地改动，再用目标包核对差异。如果原版不符，先保留现场并查明原因。以下命令使用当前目录完整 `tree`，不是压缩包摘要。一次只做一项操作。

```text
python -B local_skill.py --home "<主目录>" --workspace "<项目目录>" update --current <当前目录摘要> --candidate "<候选目录>" --archive <新包摘要>
python -B local_skill.py --home "<主目录>" --workspace "<项目目录>" uninstall --current <当前目录摘要>
```

保存返回的 `record`、`previous` 和 `target`。工具先完整备份再切换，旧目录移到发现目录外。卸载只撤出所选安装，保留备份、项目、用户资料及其他工作区入口。升级后重做 inspect、依赖检查和项目只读查询。卸载后预期为 absent。

## 回退和异常

```text
python -B local_skill.py --home "<主目录>" --workspace "<项目目录>" restore --current <现在的目录摘要或absent> --restore <备份记录编号> --backup-id <该记录的previous>
```

首次安装前没有旧版，撤回首次安装用 uninstall。升级回退选升级回执，撤销卸载选卸载回执。恢复前核对 `skill-backups/spacebuilder-agent/<编号>/backup` 和原始摘要。恢复后检查实际 `tree` 与该记录的 `previous` 相同。工作目录变化、权限不足或备份损坏时停止，保留原文件。若进程在切换时被中断，先核对当前目录、plan.json 和备份。确认目标确实缺失且已知完整旧摘要时，可用 absent 从已核备份恢复。不要合并目录或盲目覆盖。

工作台加载旧记录时，等来源核对完成后再判断可用性。显示异常先查原件、清单、工程根与所选候选。更换 Skill 不会自动修复缺失资产、重渲图影或改变采用状态。
