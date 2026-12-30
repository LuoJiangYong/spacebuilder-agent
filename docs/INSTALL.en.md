[简体中文](INSTALL.md) · **English**　 /　 [README](../README.en.md) · [Gallery](GALLERY.en.md)

# Install, update and roll back SpaceBuilder Agent

These instructions cover the local source candidate. The maintenance tool acts on the Codex home directory you specify. For a first trial, use a separate, empty home directory. For everyday use, confirm which home your host actually loads. A project can also have its own copy of the skill.

Installing the skill leaves Blender, automatic execution settings and existing projects unchanged.

## Before you start

Build a candidate using the commands in the [English README](../README.en.md). Keep the ZIP, `manifest.json`, `local_skill.py` and the bundled `INSTALL.md` together. Keep this English guide alongside your records. Verify the full SHA-256 hashes of the maintenance tool and the archive against a trusted build or delivery record. A manifest checks consistency. Establish the source independently before you run any tool.

Run the commands below **from the candidate directory**. Substitute these values, including the angle brackets, before running a command.

- `<home>` and `<workspace>` are existing absolute paths to the chosen Codex home and project directory.
- `<candidate>` is the absolute path to the directory containing the ZIP. Keep project files outside this directory.
- `<zip-sha256>` is the full archive digest for the actual build on your platform. Archives with the same name and version can differ. On Windows, use `Get-FileHash -Algorithm SHA256 -LiteralPath "path-to-file"` to check each file.

The maintenance tool uses the Python 3.11+ standard library.

```text
python -B local_skill.py --home "<home>" --workspace "<workspace>" inspect --candidate "<candidate>" --archive <zip-sha256>
```

Review `path`, `tree` and `conflicts`. If several copies share the same name, first identify the version intended for the project. Preserve project-specific copies. To maintain a user installation, repeat the check in a workspace without a naming conflict. The tool checks common locations in the selected workspace and its ancestors. Confirm the actual selection in your host.

## First installation

Proceed only if `tree` is `absent`. On Windows, a short local path can help with tools that struggle with deep directory trees.

```text
python -B local_skill.py --home "<home>" --workspace "<workspace>" install --candidate "<candidate>" --archive <zip-sha256>
```

Run `inspect` again. Check that `matches` is true. A blank version means an older installation lacks a recognizable version file.

Change to `<home>/skills/spacebuilder-agent` and use the Python environment you plan to work in. If dependencies are missing, create a separate virtual environment and run `python -m pip install -r scripts/requirements.txt` there. Keep these dependencies out of Blender’s Python environment.

```text
python -B scripts/skill_info.py
python -B scripts/skill_info.py --blender "<path-to-blender-executable>"
```

The first command checks the workbench and runtime identity. The second verifies the selected Blender version and build for native work. Full 3D viewing needs WebGL 2. Open **功能导航** (feature menu) to check the version and available tools. If an older project includes an independent launcher, follow that project's instructions and keep its original panel and source files.

Start a **new host session** in your project. Existing sessions may keep their previous selection. Try either request.

> Continue this interior modeling project. Check the whole-home source in read-only mode and report the instance count and actual script path.

> Use `$spacebuilder-agent` to review the delivered stills and walkthrough. Identify the source version of each and list unresolved items.

For a new project, provide a plan and a known measurement. Ask for a list of missing dimensions and leave them unresolved. Check that the path reported by the host matches `inspect`. A workspace copy may take precedence.

## Update or uninstall

Stop services using the selected installation. Run `inspect` with the original package to check for local edits, then inspect the intended replacement. If the original does not match, preserve the files and investigate first.

Use the complete `tree` digest of the **current installed directory** for `<current-tree>`. The ZIP digest goes in `--archive`. Choose **one** operation.

**Update**

```text
python -B local_skill.py --home "<home>" --workspace "<workspace>" update --current <current-tree> --candidate "<candidate>" --archive <new-zip-sha256>
```

**Uninstall**

```text
python -B local_skill.py --home "<home>" --workspace "<workspace>" uninstall --current <current-tree>
```

Keep the returned `record`, `previous` and `target` values. The tool makes a full backup before switching and moves the previous installation outside discovery paths. Uninstall removes only the selected installation. Backups, projects, user data and other workspaces remain available.

After an update, repeat `inspect`, the dependency checks and the read-only project query. After uninstall, expect `absent`.

## Restore and recover

Use `uninstall` to undo a first installation. To reverse an update or uninstall, use the receipt for that specific operation. Check `skill-backups/spacebuilder-agent/<record>/backup` against the original digest first.

```text
python -B local_skill.py --home "<home>" --workspace "<workspace>" restore --current <current-tree-or-absent> --restore <record> --backup-id <previous>
```

Verify that the restored `tree` matches `previous` on that receipt. Stop and preserve the files if the working directory changes, permissions fail or the backup is damaged.

If a switch was interrupted, inspect the current directory, `plan.json` and the backup. Use `absent` only when the target is confirmed missing and you know the full previous digest. Restore from a verified backup. Avoid combining directories or overwriting unknown files.

When opening older records, let source checks finish. If something looks wrong, check the original files, manifest, project root and chosen candidate. Changing the skill cannot restore missing assets, render new media or approve a version.
