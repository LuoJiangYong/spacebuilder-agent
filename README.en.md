[简体中文](README.md) · **English**

# SpaceBuilder Agent

**From a floor plan to an editable Blender home.**

An Agent Skill for interior designers and 3D artists. Build rooms from known dimensions, move furniture one piece at a time and compare layouts. When the stills and walkthrough are delivered, you can reopen the Blender project and keep editing.

**[Explore the home](https://luojiangyong.com/spacebuilder-agent/)** · [Gallery](docs/GALLERY.en.md) · [Installation](docs/INSTALL.en.md) · [MIT](LICENSE)

<a href="https://luojiangyong.com/spacebuilder-agent/">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/home-chair.webp">
    <img width="100%" src="docs/media/home-chair.gif" alt="Open the demo home. The animation selects dining chair 02, moves it 110 mm on X, rotates it 15°, compares positions, applies the change, then undoes it and returns to the whole home.">
  </picture>
</a>

11 spaces · 55 selectable objects · Two original scenes · No installation required

[Static image](docs/media/home-chair.webp) · [Lightweight viewer](https://luojiangyong.com/spacebuilder-agent/studio/)

## Four chairs. Move just one.

The workbench is in Chinese. Follow the labels in bold to try this in about 30 seconds.

1. [Open the home](https://luojiangyong.com/spacebuilder-agent/). Choose **操作导览** (guided tour) → **试摆餐椅** (try a chair placement). Look for the green outline around **餐椅 · 实例 2** (chair 02).
2. Set **X** to **110** mm, leave **Y** at **0** and set **旋转** (rotation) to **15** degrees. Click **对照当前版** (compare with current), then **回到预览** (back to preview). Watch the chair beside it.
3. Choose **保存草稿** (save draft) → **应用到演示版** (apply to demo) → **撤销上次应用** (undo). Once the values return to zero, click **返回整屋** (back) and the house icon **整屋复位** (reset view).

[![Same camera before and after. Only the outlined chair on the right moves and turns. The chair next to it stays in place.](docs/media/chair-change.webp)](https://luojiangyong.com/spacebuilder-agent/#still-subject=chair-02)

[Locate chair 02](https://luojiangyong.com/spacebuilder-agent/#still-subject=chair-02) · [Full-size comparison](docs/media/chair-change.webp)

From this shortcut, choose **在副本中调整这件家具** (adjust in a copy). On a phone, tap **检查** (inspect) first and scroll down to the controls.

You can inspect 55 objects and try placements for 46 of them. Edits, feedback and version choices last until you refresh or switch scenes. The browser can remember your view. The demo never writes to Blender, approves a design or distributes a residential project.

## Check what changed

- **Reuse or replace a model.** Open **操作导览** and choose **替换茶几** (swap coffee table). Try **复验餐车** (recheck cart) to inspect a reported issue and a proposed repair.
- **Keep the camera fixed.** Drag the divider in [five preset comparisons](https://luojiangyong.com/spacebuilder-agent/#compare) to inspect placement, color or a wall opening. Leave a note in [preview and feedback](https://luojiangyong.com/spacebuilder-agent/#preview). The presets are independent of your chair edit.
- **Keep manual edits.** In [project versions](https://luojiangyong.com/spacebuilder-agent/#versions=open), choose **查看合版场景** (view merged scene). Trace the move of chair 02 and the manual edit to chair 01 separately, then return to the base scene.
- **Check sightlines.** Under **操作导览**, choose **整屋机位** for six viewpoints or **跨空间漫游** to travel from the south balcony through the living room to the dining area.

## From the Blender panel to a finished render

Switch to [Daylight Living Room](https://luojiangyong.com/spacebuilder-agent/?case=daylight), the second scene. [Select the armchair](https://luojiangyong.com/spacebuilder-agent/#work/chair/0/iso) and choose **深海青** (deep teal). You can also try colors on the sofa and rug individually.

[![Blender's SpaceBuilder sidebar with the upholstery of armchair CH-01 set to deep teal.](showcase/media/panel-chair-1.webp)](https://luojiangyong.com/spacebuilder-agent/#panel/chair/1/iso/0)

**01　Inside Blender** · [Replay three steps](https://luojiangyong.com/spacebuilder-agent/#panel/chair/1/iso/0) · [Enlarge the panel](showcase/media/panel-chair-1.webp)

Follow the actual screenshots from material selection to a new color. Reopen the copy and check the position, rotation and scale of CH-01.

[![A Cycles render of the window-side armchair in deep teal. The sofa and rug retain their original colors.](showcase/media/room-chair-1.webp)](https://luojiangyong.com/spacebuilder-agent/#compare/chair/1/room)

**02　One camera, two renders** · [Compare terracotta and deep teal](https://luojiangyong.com/spacebuilder-agent/#compare/chair/1/room) · [Full-size render](showcase/media/room-chair-1.webp)

Drag the divider or use the left and right arrow keys. Both images were rendered in advance with Blender Cycles.

**03　Review the deliverables** · [Isometric, top and room views](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room) · [Four-second film](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room/tour)

The film retains the original terracotta upholstery. The ten-second walkthrough in the whole home is a separate real-time browser preview.

**[Explore all 12 gallery stops →](docs/GALLERY.en.md)**

## Start with your own material

After [installation](docs/INSTALL.en.md), put your files in a separate project folder. Start a new session and describe the task, or invoke `$spacebuilder-agent`. You can pick up an existing project at any stage.

**With just a plan**

> Start with the living room in this floor plan. I measured the wall by the window at 3.6 m. Separate measurements from estimates and unknowns. First list the dimensions we still need and the items to model separately.

**With a scene to edit**

> Find the second dining chair in this project. In a separate copy, move it 110 mm on X and rotate it 15 degrees. Keep the other chairs in place. Check support and collisions, save, then reopen to compare. Hold off on merging.

**For a handoff**

> Use my chosen version and living room camera for a test render and a walkthrough preview. Wait for approval before production. Send only the selected stills and film in the viewing package. Keep the editable project, measurements and open questions in the production folder.

<details>
<summary>Six stages from source material to delivery, with technical guides in Chinese</summary>

1. **Register the plan.** [Sort the inputs](skills/spacebuilder-agent/references/intake-routing.md) and [align the plan](skills/spacebuilder-agent/references/plan-registration.md). Record control points, scale and gaps.
2. **Build the space.** Lay out [walls, slabs and openings](skills/spacebuilder-agent/references/space-building.md). [Separate editable parts](skills/spacebuilder-agent/references/asset-handoff.md) and record their mounting surfaces.
3. **Source the assets.** [Choose what to reuse or make](skills/spacebuilder-agent/references/production-preparation.md), then [verify the assets and placements](skills/spacebuilder-agent/references/scene-assembly.md). Four chairs can share a model while keeping independent positions.
4. **Review the layout.** Find a problem in the [whole-home workbench](skills/spacebuilder-agent/references/workbench-readonly.md). [Adjust a supported instance](skills/spacebuilder-agent/references/instance-editing.md) and keep an independent version you can roll back.
5. **Continue in Blender.** Edit the [hierarchy, nodes and materials](skills/spacebuilder-agent/references/blender-editability.md). [Check manual changes and conflicts](skills/spacebuilder-agent/references/editing-delivery.md) before merging or approving a version.
6. **Deliver by version.** Select cameras, review proofs and render again if needed. Keep [stills](skills/spacebuilder-agent/references/still-rendering.md), [walkthroughs](skills/spacebuilder-agent/references/walkthrough-rendering.md) and production notes separate.

</details>

## Run locally

- **Browser demo** · The full 3D view needs WebGL 2. If it fails, try the plan view and available panels or the [lightweight viewer](https://luojiangyong.com/spacebuilder-agent/studio/). Open [showcase/index.html](showcase/index.html) from a local checkout for offline viewing. Video requires H.264.
- **Skill and workbench** · Tested with a Codex host that supports skills, Python 3.11+ and the [Python dependencies](skills/spacebuilder-agent/scripts/requirements.txt).
- **Native production** · Use the [pinned Blender 5.3.0 build](skills/spacebuilder-agent/assets/blender-lock.json) (`02f0899d78e3`). Local use was tested on Windows, and background runs on Windows and Ubuntu. macOS remains untested.

The current source candidate is `0.1.0-rc2`. No installation package has been published. In an isolated Python environment, run these commands from the root of a trusted checkout. Choose an output folder that does not exist yet.

```sh
python -m pip install -r skills/spacebuilder-agent/scripts/requirements.txt
python -B skills/spacebuilder-agent/scripts/skill_info.py
python -B tests/package_skill.py --output dist/new-candidate
```

This builds the candidate. Follow [install, update and rollback](docs/INSTALL.en.md) to verify the ZIP and maintenance tool, check for duplicate skill names and confirm the loaded path in a new session. Keep the previous version and receipt. Use `restore` to roll back or `uninstall` to remove the selected installation.

## FAQ

**Can I get precise dimensions from any DWG?** You need a readable plan, control points and a scale reference. With incomplete dimensions, start with relative placement. Verify structure, clearances and site conditions separately.

**Why is a panel missing after reopening?** Check the project entry point, active skill path and Blender build. **功能导航** (feature menu) lists tools available for the current project. Load the matching panel module, then press N in Blender’s 3D Viewport and look for **空间构建**. See [runtime diagnostics](skills/spacebuilder-agent/references/runtime.md).

**Where does my data go?** The demo requests static files from its own site. Your host and any optional external provider have their own data policies. Agree on inputs, purpose, permissions and cost before using an external service. Preparing a handoff does not submit a job.

## Verification and license

Run `python -X utf8 -m unittest discover -s tests` for the general tests. [Skill instructions](skills/spacebuilder-agent/SKILL.md) · [Candidate checks](docs/contracts/release-candidate-review.md) · [Demo reproduction](docs/contracts/showcase-review.md) · [Project plan](docs/stepwise-implementation-plan-2026-10-29.md#18-整屋工作台与后续顺序)

[MIT license](LICENSE). Retain the copyright and permission notices when distributing copies or substantial portions. Third-party components, including [Three.js](skills/spacebuilder-agent/assets/instance-editor/vendor/LICENSE) and [Spark](skills/spacebuilder-agent/assets/delivery/spark/LICENSE), retain their own licenses and credits. Client projects, source materials and local test archives are excluded.
